from __future__ import annotations

import shutil
from pathlib import Path

import pytest

from slagersor import db, game
from slagersor.collector import clips
from slagersor.models import Song, SongClip
from tests.test_game import migrate, seed_catalog


def _deezerless_catalog(tmp_path, db_env) -> Path:
    """A catalog song without any Deezer track (the clip fallback case)."""
    from slagersor.config import get_settings

    path = Path(get_settings().data_dir) / "databases" / "nodz.db"
    path.parent.mkdir(parents=True, exist_ok=True)
    seed_catalog(
        f"sqlite:///{path}",
        [
            dict(title="Only YouTube", artist="Clip Band", year=1985, chart_year=1985, rank=2),
            dict(title="Has Deezer", artist="Deezer Band", year=1990, deezer_id=77, chart_year=1990, rank=1),
        ],
    )
    db.configure_engine(db_env)
    return path


def test_clip_tool_detection_and_video_scoring():
    tools = clips.tools_available()
    assert set(tools) == {"ffmpeg", "ffprobe", "yt_dlp"}
    candidate = clips.YouTubeCandidate(
        video_id="abc123def45",
        title="Queen - Bohemian Rhapsody (Official Video)",
        duration=355,
        view_count=1_500_000_000,
    )
    score = clips.score_video(candidate, title="Bohemian Rhapsody", artist="Queen", instrumental=False)
    assert score > 0.9
    karaoke = clips.YouTubeCandidate(
        video_id="kkk123", title="Bohemian Rhapsody (Karaoke Version)", duration=355
    )
    assert clips.score_video(karaoke, title="Bohemian Rhapsody", artist="Queen", instrumental=False) < score
    assert clips.extract_video_id("https://youtu.be/abc123def45?t=3") == "abc123def45"
    assert clips.extract_video_id("https://www.youtube.com/watch?v=abc123def45") == "abc123def45"


def test_pick_video_uses_yt_dlp_search(monkeypatch):
    captured = {}

    def fake_search(query, *, limit=5):
        captured["query"] = query
        return [
            clips.YouTubeCandidate(video_id="v1", title="Other Artist - Something Else", duration=200),
            clips.YouTubeCandidate(
                video_id="v2", title="Bee Gees - Night Fever", duration=209, view_count=1000
            ),
        ]

    monkeypatch.setattr(clips, "search_youtube", fake_search)
    video, ranking = clips.pick_video("Night Fever", "Bee Gees")
    assert captured["query"] == "Night Fever Bee Gees official audio" or "Night Fever" in captured["query"]
    assert video.video_id == "v2"
    assert ranking[0]["video_id"] == "v2"


@pytest.mark.skipif(not shutil.which("ffmpeg"), reason="ffmpeg is required")
def test_cut_clip_and_best_start(tmp_path):
    source = tmp_path / "source.wav"
    # 60 s of a simple tone with a louder middle section.
    command = [
        "ffmpeg",
        "-hide_banner",
        "-v",
        "error",
        "-y",
        "-f",
        "lavfi",
        "-i",
        "sine=frequency=440:duration=60",
        "-af",
        "volume='0.2+0.8*between(t,20,40)':eval=frame",
        str(source),
    ]
    import subprocess

    assert subprocess.run(command, check=False).returncode == 0
    duration = clips._ffprobe_duration(source)
    assert duration and 59 <= duration <= 61
    start, score = clips.best_start(source, duration=duration)
    assert 0 <= start <= duration - 30
    target = tmp_path / "out.m4a"
    clips.cut_clip(source, target, start_s=start)
    assert target.exists() and target.stat().st_size > 1000
    assert 29 <= (clips._ffprobe_duration(target) or 0) <= 31


def test_clip_upload_api_search_build_and_stream(client, db_env, monkeypatch, tmp_path):
    catalogs = _deezerless_catalog(tmp_path, db_env)
    from sqlalchemy import select

    # Read the game catalog directly (the console engine points elsewhere).
    import sqlite3

    connection = sqlite3.connect(str(catalogs))
    try:
        song_id = int(
            connection.execute(
                "SELECT id FROM songs WHERE title = 'Only YouTube'"
            ).fetchone()[0]
        )
    finally:
        connection.close()
    db.configure_engine(f"sqlite:///{catalogs}")

    # Clip files live outside the database; use the shared data dir.
    from slagersor.config import get_settings

    clip_dir = Path(get_settings().data_dir) / "clips"
    clip_dir.mkdir(parents=True, exist_ok=True)
    clip_file = clip_dir / "clip.m4a"
    clip_file.write_bytes(b"\x00" * 4096)
    with db.session_scope() as session:
        session.add(
            SongClip(
                song_id=song_id,
                provider="youtube",
                status="ready",
                video_id="vid123",
                video_title="Clip Band - Only YouTube",
                start_s=12.0,
                length_s=30.0,
                path=str(clip_file),
            )
        )
        session.flush()

    assert client.get("/api/clips/tools").json()["ffmpeg"] in (True, False)

    def fake_pick(title, artist, *, instrumental=False, limit=5):
        video = clips.YouTubeCandidate(video_id="vid999", title=f"{artist} - {title}", duration=200)
        return video, [video.as_dict()]

    monkeypatch.setattr(clips, "pick_video", fake_pick)
    found = client.post(f"/api/songs/{song_id}/clip/search", json={})
    assert found.status_code == 200
    assert found.json()["chosen"]["video_id"] == "vid999"

    def fake_build(song_id_value, title, artist, *, database, **kwargs):
        path = clip_dir / "built.m4a"
        path.write_bytes(b"\x00" * 4096)
        return clips.ClipResult(
            song_id=song_id_value,
            video=clips.YouTubeCandidate(video_id="vid999", title=f"{artist} - {title}"),
            start_s=44.0,
            length_s=30.0,
            path=str(path),
            score={"score": 0.8},
        )

    monkeypatch.setattr(clips, "build_clip", fake_build)
    db.configure_engine(f"sqlite:///{catalogs}")
    built = client.post(f"/api/songs/{song_id}/clip", json={"video_url": "https://youtu.be/vid999"})
    assert built.status_code == 200, built.text
    payload = built.json()
    assert payload["status"] == "ready"
    assert payload["url"] == f"/api/songs/{song_id}/clip"

    streamed = client.get(f"/api/songs/{song_id}/clip")
    assert streamed.status_code == 200
    assert len(streamed.content) == 4096
    detail = client.get(f"/api/songs/{song_id}").json()
    assert detail["clip"]["video_url"] == "https://www.youtube.com/watch?v=vid999"
    assert detail["has_preview"] is True

    # The game can play the clip through its opaque token.
    session = client.post(
        "/api/game/sessions",
        json={
            "databases": ["nodz"],
            "year_from": 1900,
            "year_to": 2100,
            "scopes": ["intl"],
            "charts": [{"source": None, "top": 10}],
            "rounds": 2,
            "seed_mode": "year",
            "seed_year": 1990,
        },
    ).json()
    pool = game.build_pool(session["config"])
    assert any(song["title"] == "Only YouTube" for song in pool)

    deleted = client.delete(f"/api/songs/{song_id}/clip")
    assert deleted.status_code == 200
    assert client.get(f"/api/songs/{song_id}/clip").status_code == 404
