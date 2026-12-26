from __future__ import annotations

import time

import pytest

from slagersor.collector import service
from slagersor.db import session_scope
from slagersor.models import Song
from tests.conftest import (
    FakeAudio,
    FakeCollector,
    FakeDeezer,
    FakeMusicBrainz,
    FakeWikidata,
    make_deezer_detail,
)


@pytest.fixture()
def seeded(db_env):
    """Seed a small catalog through the service layer (committed)."""
    with session_scope() as session:
        info1 = make_deezer_detail(
            track_id=101,
            title="Bohemian Rhapsody",
            artist="Queen",
            duration_s=354,
            album="A Night At The Opera",
            preview="https://preview.example/101.mp3",
        )
        _, song1 = service.ingest_deezer_track(
            session, info1, scope="intl", genres=["rock"], discovered_via="deezer:search:queen"
        )
        service.upsert_evidence(
            session,
            song1.id,
            source="musicbrainz",
            external_id="rec-1",
            proposed_year=1975,
            proposed_date="1975-10-31",
            match_score=0.99,
            source_url="https://musicbrainz.org/recording/rec-1",
            detail="MB recording rec-1",
        )
        service.upsert_evidence(
            session,
            song1.id,
            source="wikidata",
            external_id="Q193477@1975-10-31",
            proposed_year=1975,
            proposed_date="1975-10-31",
            source_url="https://www.wikidata.org/wiki/Q193477",
            detail="Wikidata Q193477",
        )
        service.recompute_song_status(session, song1)
        song1.mb_recording_id = "rec-1"
        song1.mb_release_group_id = "rg-1"
        song1.wikidata_qid = "Q193477"

        info2 = make_deezer_detail(
            track_id=102,
            title="Szomorú szamár",
            artist="Kati és a kutyák",
            release_date="1990-05-01",
            duration_s=180,
            preview="https://preview.example/102.mp3",
            album="Magyar Pop",
        )
        _, song2 = service.ingest_deezer_track(
            session, info2, scope="hu", genres=["pop"], discovered_via="deezer:playlist:magyar"
        )

        info3 = make_deezer_detail(
            track_id=103,
            title="No Preview Song",
            artist="Unknown Band",
            release_date="1985",
            duration_s=200,
            album="Legacy Demo",
        )
        info3["preview_url"] = None
        _, song3 = service.ingest_deezer_track(
            session, info3, scope="hu", genres=[], discovered_via="legacy"
        )
        song3.active = False
        song3.year_locked = True
        ids = {"bohemian": song1.id, "hungarian": song2.id, "hidden": song3.id}
        return ids


@pytest.fixture()
def db_client(seeded, client):
    """TestClient plus seeded IDs."""
    return client, seeded


def test_health_meta_stats(db_client):
    client, ids = db_client
    assert client.get("/api/health").json() == {"status": "ok", "db": True}

    meta = client.get("/api/meta").json()
    assert meta["app"] == "SlágerSor"
    assert [s["value"] for s in meta["statuses"]] == [
        "unverified", "verified", "corroborated", "disputed", "rejected",
    ]
    assert [s["value"] for s in meta["scopes"]] == ["hu", "intl"]
    assert len(meta["genres"]) == 11
    assert "rock" in [g["slug"] for g in meta["genres"]]
    preset_names = [p["name"] for p in meta["presets"]]
    assert set(preset_names) == {
        "hu-retro", "hu-60s-70s", "hu-80s", "hu-90s-00s", "intl-classics", "intl-90s-00s",
    }
    for preset in meta["presets"]:
        assert preset["playlist_queries"], preset["name"]

    stats = client.get("/api/stats").json()
    assert stats["total"] == 3
    assert stats["corroborated"] == 1
    assert stats["unverified"] == 2
    assert stats["playable"] == 1
    assert stats["locked"] == 1
    assert stats["inactive"] == 1
    assert stats["missing_preview"] == 1
    assert stats["scope_hu"] == 2 and stats["scope_intl"] == 1


def test_songs_listing_filters_sorting_and_pagination(db_client):
    client, ids = db_client
    all_songs = client.get("/api/songs").json()
    assert all_songs["total"] == 3
    assert [item["title"] for item in all_songs["items"]] == [
        "Bohemian Rhapsody", "Szomorú szamár", "No Preview Song",
    ]

    def ids_for(**params):
        data = client.get("/api/songs", params=params).json()
        return [item["id"] for item in data["items"]]

    assert ids_for(q="queen") == [ids["bohemian"]]
    assert ids_for(q="night at the opera") == [ids["bohemian"]]  # matches album title
    assert ids_for(q="magyar pop") == [ids["hungarian"]]  # matches track album
    assert ids_for(q="szamár") == [ids["hungarian"]]
    assert ids_for(status="unverified") == [ids["hungarian"], ids["hidden"]]
    assert ids_for(status="unverified,corroborated") == [
        ids["bohemian"], ids["hungarian"], ids["hidden"],
    ]
    assert ids_for(scope="intl") == [ids["bohemian"]]
    assert ids_for(genre="rock") == [ids["bohemian"]]
    assert ids_for(genre="pop") == [ids["hungarian"]]
    assert ids_for(preview="yes") == [ids["bohemian"], ids["hungarian"]]
    assert ids_for(preview="no") == [ids["hidden"]]
    assert ids_for(playable="yes") == [ids["bohemian"]]
    assert ids_for(playable="no") == [ids["hungarian"], ids["hidden"]]
    assert ids_for(active="true") == [ids["bohemian"], ids["hungarian"]]
    assert ids_for(active="false") == [ids["hidden"]]
    assert ids_for(locked="true") == [ids["hidden"]]
    assert ids_for(locked="false") == [ids["bohemian"], ids["hungarian"]]

    assert ids_for(sort="id_desc") == [ids["hidden"], ids["hungarian"], ids["bohemian"]]
    # lower(artist): kati… < queen < unknown band
    assert ids_for(sort="artist_asc") == [ids["hungarian"], ids["bohemian"], ids["hidden"]]
    assert ids_for(sort="year_desc") == [ids["hungarian"], ids["hidden"], ids["bohemian"]]
    assert ids_for(sort="title_asc") == [ids["bohemian"], ids["hidden"], ids["hungarian"]]

    page1 = client.get("/api/songs", params={"per_page": 2, "page": 1, "sort": "id_asc"}).json()
    assert page1["total"] == 3 and page1["pages"] == 2 and page1["page"] == 1
    assert [item["id"] for item in page1["items"]] == [ids["bohemian"], ids["hungarian"]]
    page2 = client.get("/api/songs", params={"per_page": 2, "page": 2}).json()
    assert [item["id"] for item in page2["items"]] == [ids["hidden"]]
    # Out-of-range page clamps to the last page.
    clamped = client.get("/api/songs", params={"per_page": 2, "page": 99}).json()
    assert clamped["page"] == 2 and len(clamped["items"]) == 1

    bohemian = page1["items"][0]
    assert bohemian["year_status"] == "corroborated"
    assert bohemian["playable"] is True
    assert bohemian["genres"] == ["rock"]
    assert bohemian["has_preview"] is True
    assert bohemian["preview_url"] == "https://preview.example/101.mp3"
    assert bohemian["deezer_id"] == "101"
    assert bohemian["deezer_url"] == "https://www.deezer.com/track/101"
    assert bohemian["evidence_count"] >= 3

    # Invalid query parameters are rejected by FastAPI validation.
    assert client.get("/api/songs", params={"per_page": 0}).status_code == 422
    assert client.get("/api/songs", params={"page": 0}).status_code == 422


def test_song_detail_patch_override_unlock_and_errors(db_client):
    client, ids = db_client
    b_id = ids["bohemian"]
    detail = client.get(f"/api/songs/{b_id}").json()
    assert detail["title"] == "Bohemian Rhapsody"
    assert detail["tracks"][0]["deezer_id"] == "101"
    assert detail["tracks"][0]["is_preferred"] is True
    assert detail["tracks"][0]["isrc"] is None
    assert len(detail["evidence"]) == 3
    assert detail["audits"] == []

    assert client.get("/api/songs/99999").status_code == 404

    # Metadata-only edit does not lock the year.
    patched = client.patch(
        f"/api/songs/{b_id}",
        json={"title": "Bohemian Rhapsody (Remastered)", "genres": ["rock", "pop"], "scope": "intl"},
    )
    assert patched.status_code == 200
    body = patched.json()
    assert body["title"] == "Bohemian Rhapsody (Remastered)"
    assert body["genres"] == ["pop", "rock"]
    assert body["year_locked"] is False
    assert len(body["audits"]) == 1
    assert body["audits"][0]["action"] == "update_song"

    # Validation errors.
    assert client.patch(f"/api/songs/{b_id}", json={"year": 999}).status_code == 422
    assert client.patch(f"/api/songs/{b_id}", json={"year_status": "bogus"}).status_code == 422
    assert client.patch(f"/api/songs/{b_id}", json={"scope": "mars"}).status_code == 422
    assert client.patch(f"/api/songs/{b_id}", json={"year": 1980, "year_date": "bad"}).status_code == 400
    assert client.patch("/api/songs/99999", json={"title": "x"}).status_code == 404

    # Manual year override + lock with note/source.
    override = client.patch(
        f"/api/songs/{b_id}",
        json={
            "year": 1974,
            "year_date": "1974-02-03",
            "year_status": "verified",
            "year_locked": True,
            "note": "Manual check against label discography",
            "source_url": "https://example.test/label",
        },
    )
    assert override.status_code == 200
    body = override.json()
    assert body["year"] == 1974
    assert body["year_precision"] == "day"
    assert body["year_status"] == "verified"
    assert body["year_locked"] is True
    manual = [ev for ev in body["evidence"] if ev["source"] == "manual"]
    assert len(manual) == 1
    assert manual[0]["detail"] == "Manual check against label discography"
    assert manual[0]["source_url"] == "https://example.test/label"
    assert body["audits"][0]["after"]["year"] == 1974

    # /api/verify must skip locked songs.
    verify = client.post("/api/verify", json={})
    assert verify.status_code == 200
    assert verify.json()["checked"] == 3
    assert verify.json()["changed"] == 0
    still = client.get(f"/api/songs/{b_id}").json()
    assert still["year"] == 1974 and still["year_locked"] is True

    # Unlock re-resolves from evidence.
    unlocked = client.post(f"/api/songs/{b_id}/unlock")
    assert unlocked.status_code == 200
    body = unlocked.json()
    assert body["year_locked"] is False
    assert body["year"] == 1975
    assert body["year_status"] == "corroborated"
    assert body["audits"][0]["action"] == "unlock_year"
    assert client.post("/api/songs/99999/unlock").status_code == 404

    # Detail now includes all audit entries, newest first.
    assert [a["action"] for a in body["audits"]] == ["unlock_year", "update_song", "update_song"]


def test_bulk_update_verify_and_export(db_client):
    client, ids = db_client
    b_id, h_id = ids["bohemian"], ids["hungarian"]
    r = client.post(
        "/api/songs/bulk",
        json={"song_ids": [b_id, h_id], "patch": {"genres_add": ["rock"], "scope": "hu"}},
    )
    assert r.status_code == 200
    assert r.json() == {"updated": [b_id, h_id], "count": 2}
    detail = client.get(f"/api/songs/{h_id}").json()
    assert detail["genres"] == ["pop", "rock"]
    assert detail["scope"] == "hu"
    assert any(a["action"] == "update_song" for a in detail["audits"])

    # genres_remove and active toggle through bulk.
    r = client.post(
        "/api/songs/bulk",
        json={"song_ids": [h_id], "patch": {"genres_remove": ["pop"], "active": False}},
    )
    assert r.status_code == 200
    detail = client.get(f"/api/songs/{h_id}").json()
    assert detail["genres"] == ["rock"] and detail["active"] is False

    # Bulk with unknown song IDs skips missing rows.
    r = client.post("/api/songs/bulk", json={"song_ids": [h_id, 999999], "patch": {"active": True}})
    assert r.json() == {"updated": [h_id], "count": 1}
    assert client.post("/api/songs/bulk", json={"song_ids": [], "patch": {"active": True}}).status_code == 422
    assert client.post(
        "/api/songs/bulk", json={"song_ids": [h_id], "patch": {"year": 900}}
    ).status_code == 422

    # /api/verify recomputes unlocked songs only.
    res = client.post("/api/verify", json={"song_ids": [h_id]})
    assert res.status_code == 200
    assert res.json() == {"checked": 1, "changed": 0}

    csv_resp = client.get("/api/export.csv")
    assert csv_resp.status_code == 200
    assert csv_resp.headers["content-type"].startswith("text/csv")
    assert "attachment" in csv_resp.headers["content-disposition"]
    assert "slagersor-catalog-" in csv_resp.headers["content-disposition"]
    lines = csv_resp.text.strip().splitlines()
    assert len(lines) == 4
    assert lines[0] == (
        "id,title,artist,year,year_status,year_locked,scope,genres,active,"
        "deezer_id,album,preview_url,status_note,mb_recording_id,wikidata_qid"
    )
    # The earlier bulk update moved this song to scope=hu.
    assert lines[1].startswith(
        f'{b_id},Bohemian Rhapsody,Queen,1975,corroborated,0,hu,rock,1,101,A Night At The Opera,'
    )
    assert "No Preview Song" in lines[3]


def test_runs_endpoint(db_client):
    client, _ = db_client
    assert client.get("/api/runs").json() == {"items": []}
    with session_scope() as session:
        service.discover(
            session,
            FakeCollector(deezer=FakeDeezer(search_track_ids=[])),
            mode="tracks",
            query="nothing",
            limit=5,
        )
    runs = client.get("/api/runs", params={"limit": 5}).json()["items"]
    assert len(runs) == 1
    run = runs[0]
    assert run["mode"] == "tracks" and run["query"] == "nothing"
    assert run["status"] == "done"
    assert run["message"] == "found 0; new songs 0; extra tracks 0; skipped 0"
    assert run["params"]["limit"] == 5
    assert run["created_at"].endswith("Z")
    assert client.get("/api/runs", params={"limit": 0}).status_code == 422


def test_discover_endpoint_validation(db_client):
    client, _ = db_client

    def post(body):
        return client.post("/api/discover", json=body)

    assert post({"mode": "tracks"}).status_code == 400
    assert post({"mode": "playlist"}).status_code == 400
    assert post({"mode": "playlist_id"}).status_code == 400
    assert post({"mode": "artist"}).status_code == 400
    assert post({"mode": "bogus", "query": "x"}).status_code == 422
    assert post({"mode": "tracks", "query": "x", "limit": 0}).status_code == 422
    assert post({"mode": "tracks", "query": "x", "limit": 101}).status_code == 422
    assert post({"mode": "tracks", "query": "x", "scope": "mars"}).status_code == 422
    assert post({"mode": "tracks", "query": "x", "max_playlists": 9}).status_code == 422


def test_jobs_lifecycle_with_fake_collector(db_client, monkeypatch):
    import slagersor.server.jobs as jobs_module

    client, ids = db_client
    deezer = FakeDeezer(
        playlists=[],
        tracks={},
    )
    refreshed = make_deezer_detail(
        track_id=101, title="Bohemian Rhapsody", artist="Queen", preview="https://preview.example/101-v2.mp3"
    )
    deezer.tracks["101"] = refreshed
    audio = FakeAudio((True, "audio/mpeg"))
    mb = FakeMusicBrainz(isrc_results=[])

    def fake_collector():
        return FakeCollector(deezer=deezer, musicbrainz=mb, wikidata=FakeWikidata(), audio=audio)

    monkeypatch.setattr(jobs_module, "Collector", fake_collector)

    def wait_job(job_id: str, timeout: float = 10.0):
        deadline = time.time() + timeout
        while time.time() < deadline:
            data = client.get(f"/api/jobs/{job_id}").json()
            if data["status"] in ("done", "error"):
                return data
            time.sleep(0.05)
        raise AssertionError(f"Job {job_id} did not finish")

    # check_audio job
    queued = client.post("/api/check-audio", json={"song_ids": [ids["bohemian"]]}).json()
    assert queued["kind"] == "check_audio" and queued["status"] in ("queued", "running")
    job = wait_job(queued["id"])
    assert job["status"] == "done", job
    assert job["done"] == 1 and job["total"] == 1
    assert job["result"]["ok"] == 1 and job["result"]["checked"] == 1
    assert "Preview check: 1 OK" in job["message"]
    assert job["log"]
    listed = client.get("/api/jobs").json()["items"]
    assert any(item["id"] == job["id"] for item in listed)

    # preset job (fake Deezer returns no playlists -> completed with 0 added)
    preset = client.post("/api/presets/run", json={"preset": "hu-retro"}).json()
    pjob = wait_job(preset["id"])
    assert pjob["status"] == "done", pjob
    assert pjob["result"]["preset"] == "hu-retro"
    assert pjob["done"] == pjob["total"] == len(pjob["result"]["runs"]) == 3
    assert pjob["result"]["added"] == 0

    # enrich job over unverified, unlocked songs (locked song is skipped by the job)
    enrich = client.post("/api/enrich", json={"statuses": ["unverified"], "limit": 5}).json()
    ejob = wait_job(enrich["id"])
    assert ejob["status"] == "done", ejob
    assert ejob["result"]["processed"] == 1
    assert ejob["result"]["summary"] == {"unverified": 1}

    # enrich job with explicit song_ids can include the locked song, but enrichment skips it
    enrich_locked = client.post("/api/enrich", json={"song_ids": [ids["hidden"]]}).json()
    ljob = wait_job(enrich_locked["id"])
    assert ljob["status"] == "done", ljob
    assert ljob["result"]["processed"] == 1
    assert ljob["result"]["summary"] == {"year_locked": 1}

    # toggling active through bulk updates the stats counts
    r = client.post("/api/songs/bulk", json={"song_ids": [ids["hungarian"]], "patch": {"active": False}})
    assert r.status_code == 200
    assert client.get("/api/stats").json()["inactive"] == 2

    assert client.get("/api/jobs/does-not-exist").status_code == 404
    assert client.post("/api/presets/run", json={"preset": "nope"}).status_code == 404
    assert client.post("/api/enrich", json={"statuses": ["bogus"]}).status_code == 400


def test_sync_preview_endpoints_use_collector(db_client, monkeypatch):
    import slagersor.server.main as main_module

    client, ids = db_client
    refreshed = make_deezer_detail(
        track_id=101,
        title="Bohemian Rhapsody",
        artist="Queen",
        preview="https://preview.example/fresh.mp3",
    )
    audio = FakeAudio((True, "audio/mpeg"))
    fake = FakeCollector(deezer=FakeDeezer(tracks={"101": refreshed}), audio=audio)
    monkeypatch.setattr(main_module, "Collector", lambda: fake)

    r = client.post(f"/api/songs/{ids['bohemian']}/refresh-preview")
    assert r.status_code == 200
    assert r.json() == {"song_id": ids["bohemian"], "preview_url": "https://preview.example/fresh.mp3"}
    detail = client.get(f"/api/songs/{ids['bohemian']}").json()
    assert detail["preview_url"] == "https://preview.example/fresh.mp3"
    assert detail["tracks"][0]["preview_ok"] is None

    r = client.post(f"/api/songs/{ids['bohemian']}/check-audio")
    assert r.status_code == 200
    assert r.json() == {"song_id": ids["bohemian"], "ok": True, "detail": "audio/mpeg"}
    detail = client.get(f"/api/songs/{ids['bohemian']}").json()
    assert detail["preview_url"] == "https://preview.example/fresh.mp3"
    assert detail["tracks"][0]["preview_ok"] is True
    assert detail["tracks"][0]["preview_checked_at"].endswith("Z")

    assert client.post("/api/songs/99999/refresh-preview").status_code == 404
    assert client.post("/api/songs/99999/check-audio").status_code == 404


def test_check_audio_refreshes_expired_preview_url_before_reporting_failure(
    db_client, monkeypatch
):
    import slagersor.server.main as main_module

    client, ids = db_client
    refreshed = make_deezer_detail(
        track_id=101,
        title="Bohemian Rhapsody",
        artist="Queen",
        preview="https://preview.example/renewed.mp3",
    )

    class FlakyAudio(FakeAudio):
        def check_audio(self, url):
            self.urls.append(url)
            if "expired" in url:
                return False, "HTTP 403"
            return True, "audio/mpeg"

    class FreshDeezer(FakeDeezer):
        def track(self, track_id, *, refresh=False, fresh_preview=False):
            if not fresh_preview:
                raise AssertionError("expired preview must be re-fetched without the cache")
            return super().track(track_id, refresh=refresh)

    audio = FlakyAudio()
    fake = FakeCollector(deezer=FreshDeezer(tracks={"101": refreshed}), audio=audio)
    monkeypatch.setattr(main_module, "Collector", lambda: fake)

    # Simulate a stored, expired signed preview URL.
    from slagersor.db import session_scope
    from slagersor.models import ExternalTrack

    with session_scope() as session:
        track = session.query(ExternalTrack).filter_by(external_id="101").one()
        track.preview_url = "https://expired.example/101.mp3"
    detail = client.get(f"/api/songs/{ids['bohemian']}").json()
    assert detail["preview_url"] == "https://expired.example/101.mp3"

    r = client.post(f"/api/songs/{ids['bohemian']}/check-audio")
    assert r.status_code == 200
    assert r.json() == {"song_id": ids["bohemian"], "ok": True, "detail": "audio/mpeg"}
    assert audio.urls == [
        "https://expired.example/101.mp3",
        "https://preview.example/renewed.mp3",
    ]
    detail = client.get(f"/api/songs/{ids['bohemian']}").json()
    assert detail["preview_url"] == "https://preview.example/renewed.mp3"
    assert detail["tracks"][0]["preview_ok"] is True


def test_static_console_assets_served(client):
    index = client.get("/")
    assert index.status_code == 200
    assert "SlágerSor" in index.text
    assert "/assets/app.js" in index.text
    assert "/assets/styles.css" in index.text

    css = client.get("/assets/styles.css")
    assert css.status_code == 200
    assert css.headers["content-type"].startswith("text/css")
    js = client.get("/assets/app.js")
    assert js.status_code == 200
    assert "javascript" in js.headers["content-type"]
    # Expired Deezer previews trigger one automatic refresh + retry.
    assert "handleAudioError" in js.text
    assert "refreshPreviewForSong" in js.text
    assert "previewAutoRetryFor" in js.text
    assert client.get("/favicon.ico").status_code == 204
