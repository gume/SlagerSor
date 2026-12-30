from __future__ import annotations

from pathlib import Path

from slagersor.collector import clips
from slagersor.db import session_scope
from slagersor.models import Song, SongClip
from tests.test_admin_overhaul import wait_job
from tests.test_game import seed_catalog


def _catalog(tmp_path) -> Path:
    from slagersor.config import get_settings

    path = Path(get_settings().data_dir) / "test.db"
    path.parent.mkdir(parents=True, exist_ok=True)
    seed_catalog(
        f"sqlite:///{path}",
        [
            dict(title="Known Video", artist="Clip Band", year=1979, chart_year=1979, rank=3),
            dict(title="No Video", artist="Clip Band", year=1980, chart_year=1980, rank=5),
        ],
    )
    return path


def test_clip_files_are_named_by_song_id_not_database(client):
    from slagersor.config import get_settings

    path = clips.clip_path(7)
    assert path == Path(get_settings().data_dir) / "clips" / "7.m4a"
    # The database name is accepted for older callers but does not matter.
    assert clips.clip_path(7, database="anything") == path


def test_random_offset_fits_the_video():
    import random

    random.seed(3)
    for duration in (45.0, 60.0, 200.0, 31.0, 20.0):
        start = clips.random_start(duration)
        assert start >= 0
        assert clips.length_fits_offset(duration, start) or duration < clips.CLIP_LENGTH_S
    assert clips.length_fits_offset(45.0, 10.0) is True
    assert clips.length_fits_offset(45.0, 20.0) is False


def test_redownload_job_uses_the_stored_video_and_offset(client, db_env, monkeypatch, tmp_path):
    _catalog(tmp_path)
    with session_scope() as session:
        song = session.query(Song).filter_by(title="Known Video").one()
        song_id = song.id
        other = session.query(Song).filter_by(title="No Video").one()
        session.add(
            SongClip(
                song_id=song_id,
                provider="youtube",
                status="error",
                video_id="abc123",
                video_title="Clip Band - Known Video",
                start_s=12.5,
                length_s=30.0,
                error="download broke",
            )
        )
        session.add(
            SongClip(song_id=other.id, provider="youtube", status="candidate")
        )

    calls: list[tuple] = []

    def fake_download(song_id_value, video_id, *, start_s, length_s=30.0, video_title=None, **kwargs):
        calls.append((song_id_value, video_id, start_s, length_s))
        target = clips.clip_path(song_id_value)
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(b"\x00" * 2048)
        return clips.ClipResult(
            song_id=song_id_value,
            video=clips.YouTubeCandidate(video_id=video_id, title="x"),
            start_s=start_s,
            length_s=length_s,
            path=str(target),
        )

    monkeypatch.setattr(clips, "download_known_video", fake_download)
    scan = client.get("/api/clips/redownload/scan").json()
    assert scan["missing"] == 1
    assert scan["missing_rows"][0]["video_id"] == "abc123"

    queued = client.post("/api/clips/redownload", json={"only_missing_clips": True}).json()
    assert queued["kind"] == "clip_redownload"
    job = wait_job(client, queued["id"])
    assert job["status"] == "done", job
    assert calls == [(song_id, "abc123", 12.5, 30.0)]
    detail = client.get(f"/api/songs/{song_id}").json()
    assert detail["clip"]["status"] == "ready"
    assert detail["clip"]["start_s"] == 12.5
    assert detail["has_local_preview"] is True
    # A song without a stored video is never guessed again by this job.
    assert len(job["result"]["downloaded"]) == 1


def test_exported_database_picks_up_the_local_clip_file(client, db_env, tmp_path):
    # A database copied from another machine keeps the old absolute path; the
    # file with this server's id-based name must still be recognised.
    from slagersor.collector import clips as clips_module
    from slagersor.db import session_scope
    from slagersor.models import Song, SongClip

    _catalog(tmp_path)
    with session_scope() as session:
        song = session.query(Song).filter_by(title="Known Video").one()
        session.add(
            SongClip(
                song_id=song.id,
                provider="youtube",
                status="ready",
                video_id="abc123",
                start_s=5.0,
                length_s=30.0,
                path="/srv/other-machine/data/clips/%d.m4a" % song.id,
            )
        )
        song_id = song.id
    assert client.get(f"/api/songs/{song_id}").json()["has_local_preview"] is False

    local = clips_module.clip_path(song_id)
    local.parent.mkdir(parents=True, exist_ok=True)
    local.write_bytes(b"\x00" * 2048)
    detail = client.get(f"/api/songs/{song_id}").json()
    assert detail["has_local_preview"] is True
    assert detail["clip"]["url"] == f"/api/clips/{song_id}"
    assert client.get(f"/api/clips/{song_id}").status_code == 200
    local.unlink()
