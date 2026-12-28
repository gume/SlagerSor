from __future__ import annotations

from pathlib import Path

from slagersor import db
from slagersor.config import get_settings
from tests.test_game import seed_catalog


def _catalog(tmp_path) -> tuple[str, int]:
    path = Path(get_settings().data_dir) / "databases" / "clips.db"
    path.parent.mkdir(parents=True, exist_ok=True)
    seed_catalog(
        f"sqlite:///{path}",
        [dict(title="Unknown Song", artist="Nobody", year=1981, chart_year=1981, source="hungarian_song_list")],
    )
    from slagersor import databases

    databases.activate_database("clips", persist=False)
    from sqlalchemy import select

    from slagersor.models import Song

    with db.session_scope() as session:
        return "clips", session.scalar(select(Song.id).where(Song.title == "Unknown Song"))


def test_ready_clip_makes_the_song_playable_without_deezer(client, db_env, tmp_path):
    from slagersor.models import SongClip

    _database, song_id = _catalog(tmp_path)
    clip_dir = Path(get_settings().data_dir) / "clips"
    clip_dir.mkdir(parents=True, exist_ok=True)
    clip_file = clip_dir / f"{song_id}.m4a"
    clip_file.write_bytes(b"\x00" * 4096)
    with db.session_scope() as session:
        session.add(
            SongClip(
                song_id=song_id,
                provider="youtube",
                status="ready",
                video_id="vid1",
                video_title="Unknown Song (official audio)",
                start_s=12.0,
                length_s=30.0,
                path=str(clip_file),
            )
        )
    detail = client.get(f"/api/songs/{song_id}").json()
    assert detail["preview_url"] is None  # no Deezer track
    assert detail["has_preview"] is True
    assert detail["stream_url"] == f"/api/songs/{song_id}/clip"
    assert detail["clip"]["status"] == "ready"
    streamed = client.get(detail["stream_url"])
    assert streamed.status_code == 200 and len(streamed.content) == 4096


def test_candidate_clip_is_not_playable_and_keeps_its_title(client, db_env, tmp_path):
    from slagersor.models import SongClip

    _database, song_id = _catalog(tmp_path)
    with db.session_scope() as session:
        session.add(
            SongClip(
                song_id=song_id,
                provider="youtube",
                status="candidate",
                video_id="vid2",
                video_title="Unknown Song (HD)",
            )
        )
    detail = client.get(f"/api/songs/{song_id}").json()
    assert detail["has_preview"] is False
    assert detail["stream_url"] is None
    assert detail["clip"]["status"] == "candidate"
    assert detail["clip"]["video_title"] == "Unknown Song (HD)"


def test_second_source_endpoint_documents_without_changing_the_year(client, db_env, tmp_path):
    _database, song_id = _catalog(tmp_path)
    response = client.post(
        f"/api/songs/{song_id}/second-source",
        json={
            "source": "Wikipedia",
            "url": "https://hu.wikipedia.org/wiki/Példa",
            "detail": "single released 1981",
        },
    )
    assert response.status_code == 200, response.text
    payload = response.json()
    row = next(item for item in payload["evidence"] if item["source"] == "second:Wikipedia")
    assert row["is_second_source"] is True
    assert row["source_url"] == "https://hu.wikipedia.org/wiki/Példa"
    assert payload["year"] == 1981 and payload["year_status"] == "verified"
    assert payload["year_locked"] is False
    assert any(item["action"] == "second_source" for item in payload["audits"])
