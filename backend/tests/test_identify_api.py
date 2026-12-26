from pathlib import Path

from slagersor import db
from tests.test_game import seed_catalog


def _setup(client, db_env, tmp_path):
    from slagersor.config import get_settings

    path = Path(get_settings().data_dir) / "databases" / "identapi.db"
    path.parent.mkdir(parents=True, exist_ok=True)
    seed_catalog(
        f"sqlite:///{path}",
        [dict(title="Carolina", artist="Szécsi Pál", year=1969, chart_year=1969, source="hungarian_song_list")],
    )
    from slagersor import databases

    info = databases.activate_database("identapi", persist=False)
    from sqlalchemy import select

    from slagersor.models import Song

    with db.session_scope() as session:
        song_id = session.scalar(select(Song.id).where(Song.title == "Carolina"))
    return song_id


def test_identify_api_end_to_end(client, db_env, tmp_path, monkeypatch):
    from slagersor.collector import clips, discogs, llm
    from slagersor.collector.discogs import DiscogsLookup

    song_id = _setup(client, db_env, tmp_path)
    monkeypatch.setattr(discogs, "has_token", lambda settings=None: True)
    monkeypatch.setattr(
        discogs,
        "find",
        lambda title, artist, settings=None: DiscogsLookup(
            title=f"{artist} - {title}", artists=[artist], release_id=99, formats=['7"'],
            title_spellings=[f"{artist} - {title}"],
        ),
        raising=True,
    )
    chosen = clips.YouTubeCandidate(video_id="vID", title="Szécsi Pál - Carolina", duration=210)
    monkeypatch.setattr(
        clips, "pick_video", lambda *a, **k: (chosen, [{**chosen.as_dict(), "score": 0.9}])
    )
    monkeypatch.setattr(llm, "is_configured", lambda settings=None: True)
    monkeypatch.setattr(
        llm,
        "check_identification",
        lambda **kwargs: llm.LLMVerdict(choice="vID", confidence=0.88, reason="match", model="m"),
    )
    response = client.post(f"/api/songs/{song_id}/identify", json={"use_llm": True})
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["discogs"]["release_id"] == 99
    assert body["llm"]["choice"] == "vID"
    assert body["clip"]["status"] == "candidate"
    assert body["song"]["clip"]["discogs_url"].endswith("/99")
    # Dismissing an identification row changes nothing about the year.
    identification = [item for item in body["song"]["evidence"] if item["kind"] == "identification"]
    assert len(identification) >= 3
    dismissed = client.patch(
        f"/api/evidence/{identification[0]['id']}", json={"status": "dismissed"}
    )
    assert dismissed.status_code == 200
    assert dismissed.json()["status"] == "dismissed"
    assert dismissed.json()["song"]["year"] == 1969
    assert client.patch("/api/evidence/999999", json={"status": "dismissed"}).status_code == 404


def test_clip_build_uses_identified_video(client, db_env, tmp_path, monkeypatch):
    from slagersor.collector import clips, discogs, llm
    from slagersor.collector.discogs import DiscogsLookup

    song_id = _setup(client, db_env, tmp_path)
    monkeypatch.setattr(discogs, "has_token", lambda settings=None: True)
    monkeypatch.setattr(
        discogs, "find",
        lambda title, artist, settings=None: DiscogsLookup(
            title=f"{artist} - {title}", artists=[artist], release_id=77, formats=['7"'],
        ),
    )
    chosen = clips.YouTubeCandidate(video_id="zzz", title="Carolina", duration=200)
    monkeypatch.setattr(
        clips, "pick_video", lambda *a, **k: (chosen, [{**chosen.as_dict(), "score": 0.9}])
    )
    monkeypatch.setattr(llm, "is_configured", lambda settings=None: True)
    monkeypatch.setattr(
        llm, "check_identification",
        lambda **kwargs: llm.LLMVerdict(choice="zzz", confidence=0.9, reason="ok", model="m"),
    )
    built = []

    def fake_build(song_id_value, title, artist, *, database, video_url=None, **kwargs):
        built.append(video_url)
        clip = clips.clip_path(song_id_value, database=database)
        clip.parent.mkdir(parents=True, exist_ok=True)
        clip.write_bytes(b"\x00" * 2048)
        return clips.ClipResult(
            song_id=song_id_value,
            video=clips.YouTubeCandidate(video_id="zzz", title="Carolina"),
            start_s=30.0,
            length_s=30.0,
            path=str(clip),
        )

    monkeypatch.setattr(clips, "build_clip", fake_build)
    response = client.post(f"/api/songs/{song_id}/clip", json={})
    assert response.status_code == 200, response.text
    assert built == ["https://www.youtube.com/watch?v=zzz"]
    clip = response.json()
    assert clip["status"] == "ready"
    assert clip["discogs_release_id"] == "77"
    assert clip["llm_model"] == "m"
    detail = client.get(f"/api/songs/{song_id}").json()
    assert detail["has_preview"] is True
    assert any(row["action"] == "clip_built" for row in detail["audits"])
