from __future__ import annotations

from pathlib import Path

from slagersor import db
from slagersor.config import get_settings
from tests.test_game import seed_catalog


def _ready_clip(tmp_path) -> int:
    from slagersor import databases
    from slagersor.models import Song, SongClip

    path = Path(get_settings().data_dir) / "databases" / "delivery.db"
    path.parent.mkdir(parents=True, exist_ok=True)
    seed_catalog(
        f"sqlite:///{path}",
        [dict(title="Clip Song", artist="X", year=1980, chart_year=1980, source="hungarian_song_list")],
    )
    databases.activate_database("delivery", persist=False)
    clip_dir = Path(get_settings().data_dir) / "clips"
    clip_dir.mkdir(parents=True, exist_ok=True)
    file = clip_dir / "clip.m4a"
    file.write_bytes(bytes(range(256)) * 40)
    with db.session_scope() as session:
        song_id = session.query(Song).one().id
        session.add(
            SongClip(
                song_id=song_id,
                provider="youtube",
                status="ready",
                video_id="v",
                path=str(file),
                length_s=30.0,
            )
        )
    return song_id


def test_clip_delivery_handles_whole_file_and_range_requests(client, db_env, tmp_path):
    song_id = _ready_clip(tmp_path)
    url = f"/api/clips/{song_id}"
    whole = client.get(url)
    assert whole.status_code == 200
    assert whole.headers["content-type"] == "audio/mp4"
    assert len(whole.content) == 256 * 40
    # "bytes=0-" means the whole file (players start with it).
    open_ended = client.get(url, headers={"Range": "bytes=0-"})
    assert open_ended.status_code == 206
    assert len(open_ended.content) == 256 * 40
    # A real sub-range works too.
    partial = client.get(url, headers={"Range": "bytes=0-1023"})
    assert partial.status_code == 206 and len(partial.content) == 1024
    assert partial.headers["content-range"] == f"bytes 0-1023/{256 * 40}"
    past_end = client.get(url, headers={"Range": f"bytes={256 * 40 + 10}-"})
    assert past_end.status_code == 416
    detail = client.get(f"/api/songs/{song_id}").json()
    assert detail["stream_url"] == url
    assert detail["clip"]["url"] == url
    assert client.get("/api/clips/999999").status_code == 404
