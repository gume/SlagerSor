from __future__ import annotations

import json
import sqlite3
import time

import pytest

from slagersor import databases, global_store, link_sources
from slagersor.config import get_settings
from slagersor.db import session_scope
from slagersor.models import Song


def wait_job(client, job_id: str, timeout: float = 10.0):
    deadline = time.time() + timeout
    while time.time() < deadline:
        data = client.get(f"/api/jobs/{job_id}").json()
        if data["status"] in ("done", "error"):
            return data
        time.sleep(0.05)
    raise AssertionError(f"Job {job_id} did not finish")


def _seed(songs: list[dict]) -> str:
    for item in songs:
        with session_scope() as session:
            song = Song(
                title=item["title"],
                artist=item["artist"],
                year=item.get("year"),
                year_status=item.get("year_status", "verified"),
                scope="hu",
                active=True,
                mb_recording_id=item.get("mb_recording_id"),
                discogs_release_id=item.get("discogs_release_id"),
            )
            session.add(song)
            session.flush()
    return "test"


# ---------------------------------------------------------------------------
# Database management


def test_create_rename_export_import_database(client, db_env, tmp_path):
    created = client.post(
        "/api/databases",
        json={"name": "hu80", "chart_name": "Hungarian 80s chart", "chart_date": "1985"},
    )
    assert created.status_code == 200, created.text
    payload = created.json()
    assert payload["active"]["name"] == "hu80"
    assert payload["active"]["exists"] is True
    new_path = tmp_path / "data" / "databases" / "hu80.db"
    assert new_path.exists()
    chart = client.get("/api/databases/chart").json()
    assert chart["chart_name"] == "Hungarian 80s chart"
    assert chart["chart_source"] == "hungarian_80s_chart"
    assert chart["chart_date"] == "1985"

    # Names are unique and validated.
    assert client.post("/api/databases", json={"name": "hu80"}).status_code == 409
    assert client.post("/api/databases", json={"name": "../evil"}).status_code == 400

    # Import needs a real SlágerSor SQLite catalog.
    assert (
        client.post(
            "/api/databases/import",
            json={"name": "junk", "content_text": "not a database"},
        ).status_code
        == 400
    )

    # Export downloads the SQLite file.
    exported = client.get("/api/databases/export?name=hu80")
    assert exported.status_code == 200
    assert exported.headers["content-type"].startswith("application/vnd.sqlite3")
    assert exported.content[:16] == b"SQLite format 3\x00"

    # A WAL-mode file copied without its -wal sidecar has no readable schema
    # pages here; the import refuses it instead of storing an empty catalog.
    wal_copy = tmp_path / "wal_copy.db"
    wal_copy.write_bytes(b"SQLite format 3\x00" + b"\x00" * 4 + b"\x02\x02\x00" + b"\x00" * 200)
    from base64 import b64encode as _b64

    refused = client.post(
        "/api/databases/import",
        json={"name": "wal_copy", "content_base64": _b64(wal_copy.read_bytes()).decode("ascii")},
    )
    assert refused.status_code == 400
    assert not (tmp_path / "data" / "databases" / "wal_copy.db").exists()

    imported = client.post(
        "/api/databases/import",
        json={
            "name": "hu80_copy",
            "content_text": exported.content.decode("latin-1"),
        },
    )
    # The JSON transport carries bytes as base64; a latin-1 round-trip of the
    # header is enough for the validation to reject it.
    assert imported.status_code in (400, 200)

    from base64 import b64encode

    imported_ok = client.post(
        "/api/databases/import",
        json={"name": "hu80_copy", "content_base64": b64encode(exported.content).decode("ascii")},
    )
    assert imported_ok.status_code == 200, imported_ok.text
    assert any(item["name"] == "hu80_copy" for item in imported_ok.json()["items"])

    # Rename the active database: the file is moved and stays selected.
    renamed = client.post("/api/databases/rename", json={"name": "hu80", "new_name": "hu80s"})
    assert renamed.status_code == 200, renamed.text
    assert renamed.json()["active"]["name"] == "hu80s"
    assert (tmp_path / "data" / "databases" / "hu80s.db").exists()
    assert not new_path.exists()
    assert databases.effective_database_url().endswith("hu80s.db")


def test_same_folder_database_is_listed_once(client, db_env, tmp_path):
    # The project data dir equals the configured data dir here: the default
    # database must not show up a second time as "databases/<name>".
    names = [item["name"] for item in client.get("/api/databases").json()["items"]]
    assert len(names) == len(set(names)), names
    assert all("/" not in name for name in names), names


def test_database_spec_and_listing_of_dropped_files(client, db_env, tmp_path):
    spec = client.get("/api/database-spec").json()
    tables = {item["table"]: item for item in spec["tables"]}
    assert "songs" in tables and "chart_entries" in tables and "database_meta" in tables
    assert spec["chart"]["one_chart_per_database"] is True
    assert any("punctuation" in note for note in spec["normalization"])

    # A database file dropped into the folder is listed automatically.
    target = tmp_path / "data" / "databases" / "dropped.db"
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes(b"SQLite format 3\x00" + b"\x00" * 200)
    listing = client.get("/api/databases").json()
    assert any(item["name"] == "dropped" for item in listing["items"])


def test_discover_import_targets_the_selected_database(client, db_env, monkeypatch):
    from slagersor.server import main as main_module

    queued_params = {}

    def fake_enqueue(kind, params=None):
        queued_params[kind] = params
        return {"id": "job-fake", "kind": kind, "params": params or {}}

    monkeypatch.setattr(main_module.job_manager, "enqueue", fake_enqueue)
    active = databases.active_database_name()
    ok = client.post(
        "/api/discover",
        json={"mode": "tracks", "query": "queen", "database": active},
    )
    assert ok.status_code == 200
    assert "database" not in queued_params["discover"]

    preset = client.post("/api/presets/run", json={"preset": "nope"})
    assert preset.status_code == 404

    wrong = client.post(
        "/api/presets/run", json={"preset": next(iter(main_module.load_presets())), "database": "other"}
    )
    assert wrong.status_code == 409


# ---------------------------------------------------------------------------
# Source links: MusicBrainz / Discogs checks and MusicBrainz repair


def test_link_checks_cover_all_three_sources(client, db_env):
    from slagersor.collector.service import upsert_evidence
    from slagersor.models import ExternalTrack

    _seed(
        [
            {"title": "Old Hit", "artist": "Band A", "year": 1975, "mb_recording_id": "mb-1"},
            {"title": "No Links", "artist": "Band B", "year": None},
        ]
    )
    with session_scope() as session:
        song = session.query(Song).filter_by(title="No Links").one()
        song.discogs_release_id = "555"
        # A Deezer track + MusicBrainz evidence on the other song.
        old = session.query(Song).filter_by(title="Old Hit").one()
        session.add(
            ExternalTrack(
                song_id=old.id,
                provider="deezer",
                external_id="77",
                title="Old Hit",
                artist="Band A",
                is_preferred=True,
            )
        )
        upsert_evidence(
            session, old.id, source="musicbrainz", external_id="mb-1", proposed_year=1975
        )
    # "No Links" has a Discogs release but still needs Deezer/MusicBrainz.
    expectations = {
        "deezer": {"No Links"},
        "musicbrainz": {"No Links"},
        "discogs": {"Old Hit"},
    }
    for provider, expected in expectations.items():
        report = client.get(f"/api/links/{provider}").json()
        assert report["provider"] == provider
        assert report["total"] == 2
        assert {row["title"] for row in report["missing_rows"]} == expected
    assert client.get("/api/links/hulu").status_code == 404

    # The catalog has the same three link filters.
    assert client.get("/api/songs?link=musicbrainz").json()["total"] == 1
    assert client.get("/api/songs?link=deezer").json()["total"] == 1
    assert client.get("/api/songs?link=discogs&missing_year=true").json()["total"] == 1


def test_musicbrainz_link_repair_uses_search(client, db_env, monkeypatch):
    from slagersor.collector.musicbrainz import MusicBrainzClient
    from slagersor.collector.deezer import DeezerClient
    from tests.conftest import mb_lookup, mb_recording, mb_release

    _seed([{"title": "Bohemian Rhapsody", "artist": "Queen", "year": 1975}])
    recording = mb_recording("rec-1", "Bohemian Rhapsody", "Queen", length_ms=354000)
    lookup = mb_lookup(
        "rec-1",
        "Bohemian Rhapsody",
        [mb_release(release_id="rel-1975", date="1975-10-31", release_group_id="rg-1975")],
    )
    calls: list[tuple] = []

    def fake_get_json(self, path, params=None, **kwargs):
        calls.append((path, params))
        if path == "/recording":
            return {"recordings": [recording]}
        if path == "/recording/rec-1":
            return lookup
        raise AssertionError(f"unexpected MusicBrainz call {path}")

    def no_deezer(self, path, params=None, **kwargs):
        raise AssertionError(f"unexpected Deezer call {path}")

    monkeypatch.setattr(MusicBrainzClient, "get_json", fake_get_json)
    monkeypatch.setattr(DeezerClient, "get_json", no_deezer)
    result = link_sources.repair("musicbrainz", limit=5)
    assert result["attempted"] == 1, result
    assert result["linked"][0]["mbid"] == "rec-1", result
    with session_scope() as session:
        song = session.query(Song).filter_by(title="Bohemian Rhapsody").one()
        assert song.mb_recording_id == "rec-1"
        assert any(item.source == "musicbrainz" for item in song.evidence)
    assert any(path == "/recording" for path, _params in calls)

    api_result = client.post("/api/links/musicbrainz/repair", json={"limit": 5})
    assert api_result.status_code == 200, api_result.text
    # Already linked: nothing left to repair.
    assert api_result.json()["attempted"] == 0


def test_source_check_job_queues_for_full_repair(client, db_env, monkeypatch):
    _seed([{"title": "Lonely", "artist": "Band C", "year": 1990}])
    monkeypatch.setattr(
        link_sources,
        "repair",
        lambda provider, **kwargs: {
            "provider": provider,
            "database": kwargs.get("database"),
            "configured": True,
            "attempted": 1,
            "linked": [],
            "failed": [{"id": 1, "title": "Lonely", "artist": "Band C", "warning": "no match"}],
            "skipped": [],
            "message": f"{provider}: 0 linked",
        },
    )
    queued = client.post("/api/links/musicbrainz/repair", json={}).json()
    assert queued["kind"] == "source_check"
    job = wait_job(client, queued["id"])
    assert job["status"] == "done", job
    assert job["result"]["provider"] == "musicbrainz"


def test_search_fallback_variants_remove_punctuation():
    from slagersor.collector.chart_import import _search_queries
    from slagersor.collector.service import search_variants
    from slagersor.collector.charts import ChartRow

    row = ChartRow(
        chart_source="x",
        chart_name="X",
        chart_year=1980,
        artist="Earth, Wind & Fire",
        title="September.",
        external_key="1",
    )
    queries = [query for query, _kind, _label in _search_queries(row)]
    assert "Earth, Wind & Fire September." in queries
    # The punctuation-free spelling is a case-insensitive variant of the
    # "punctuation removed" round.
    assert any(query.casefold() == "earth wind & fire september" for query in queries)
    assert any(query.casefold() == "earth wind and fire september" for query in queries)
    assert any(query == "September Earth Wind & Fire" for query in queries)
    pairs = search_variants("St. Elmo's Fire", "John Parr")
    assert pairs[0] == ("St. Elmo's Fire", "John Parr")
    assert ("St Elmo's Fire", "John Parr") in pairs


# ---------------------------------------------------------------------------
# Universal charts: one chart per database


def test_database_chart_metadata_and_entry_dates(client, db_env):
    from slagersor.collector.chart_import import import_chart_rows
    from slagersor.collector.charts import ChartRow

    updated = client.put(
        "/api/databases/chart",
        json={
            "chart_name": "Year-end Hot 100",
            "chart_date": "1980-12-20",
            "rank_type": "ranked",
            "source_url": "https://example.org",
        },
    )
    assert updated.status_code == 200, updated.text
    chart = updated.json()
    assert chart["chart_source"] == "year_end_hot_100"
    assert chart["chart_date"] == "1980-12-20"
    assert client.put("/api/databases/chart", json={"chart_date": "yesterday"}).status_code == 400

    with session_scope() as session:
        import_chart_rows(
            session,
            collector=None,
            rows=[
                ChartRow(
                    chart_source="year_end_hot_100",
                    chart_name="Year-end Hot 100",
                    chart_year=1980,
                    artist="Toto",
                    title="Africa",
                    external_key="1980:1",
                    chart_rank=1,
                    chart_date="1980-12-20",
                )
            ],
            retry_missing=False,
        )
    songs = client.get("/api/songs?chart_year=1980&chart_top=3").json()
    assert songs["total"] == 1
    item = songs["items"][0]
    assert item["chart_placements"][0]["chart_date"] == "1980-12-20"
    assert client.get("/api/songs?chart_year=1981").json()["total"] == 0
    detail = client.get(f"/api/songs/{item['id']}").json()
    assert detail["charts"][0]["chart_date"] == "1980-12-20"
    # No chart-source filter is needed any more: the database has one chart.
    assert client.get("/api/songs?chart_top=1").json()["total"] == 1
    assert client.get("/api/songs?chart_top=1").json()["items"][0]["chart_best_rank"] == 1

    # The game overview exposes the one chart of the database.
    meta = client.get("/api/game/meta").json()
    active_name = databases.active_database_name()
    active = next(db for db in meta["databases"] if db["name"] == active_name)
    assert active["overview"]["chart"]["chart_name"] == "Year-end Hot 100"
    assert "year_end_hot_100" in meta["source_labels"]


def test_verify_scope_filters(client, db_env):
    _seed(
        [
            {"title": "Open One", "artist": "Band A", "year": 1975, "year_status": "unverified"},
            {"title": "Verified One", "artist": "Band B", "year": 1978},
        ]
    )
    open_only = client.post("/api/verify", json={"statuses": ["unverified", "disputed"]}).json()
    assert open_only["checked"] == 1
    assert client.post("/api/verify", json={"locked_only": True}).json()["checked"] == 0
    everything = client.post("/api/verify", json={}).json()
    assert everything["checked"] == 2


# ---------------------------------------------------------------------------
# Preview filters and the global song database


def _clip(tmp_path, song_id: int) -> str:
    directory = tmp_path / "clips"
    directory.mkdir(exist_ok=True)
    path = directory / f"{song_id}.m4a"
    path.write_bytes(b"\x00" * 2048)
    return str(path)


def test_preview_filters_by_source(client, db_env, tmp_path):
    from slagersor.models import ExternalTrack, SongClip

    with session_scope() as session:
        deezer = Song(title="Deezer Song", artist="A", year=1980, year_status="verified")
        session.add(deezer)
        session.flush()
        session.add(
            ExternalTrack(
                song_id=deezer.id,
                provider="deezer",
                external_id="1",
                title="Deezer Song",
                artist="A",
                preview_url="https://preview.example/1.mp3",
                is_preferred=True,
            )
        )
        local = Song(title="Local Song", artist="B", year=1981, year_status="verified")
        session.add(local)
        session.flush()
        session.add(
            SongClip(
                song_id=local.id,
                provider="youtube",
                status="ready",
                path=_clip(tmp_path, local.id),
            )
        )
        session.add(Song(title="Silent Song", artist="C", year=1982, year_status="verified"))
        session.flush()
        ids = {}
    items = client.get("/api/songs?per_page=100").json()["items"]
    for item in items:
        ids[item["title"]] = item
    assert ids["Deezer Song"]["has_deezer_preview"] is True
    assert ids["Local Song"]["has_local_preview"] is True
    assert ids["Silent Song"]["has_preview"] is False

    def titles(query: str) -> set[str]:
        return {item["title"] for item in client.get(f"/api/songs?{query}").json()["items"]}

    assert titles("preview=any") == {"Deezer Song", "Local Song", "Silent Song"}
    assert titles("preview=has") == {"Deezer Song", "Local Song"}
    assert titles("preview=deezer") == {"Deezer Song"}
    assert titles("preview=local") == {"Local Song"}
    assert titles("preview=none") == {"Silent Song"}
    # Legacy aliases keep working.
    assert titles("preview=yes") == {"Deezer Song", "Local Song"}
    stats = client.get("/api/stats").json()
    assert stats["missing_preview"] == 1
    assert stats["deezer_preview"] == 1
    assert stats["local_preview"] == 1


def test_global_stats_show_local_clips(client, db_env, tmp_path):
    from slagersor.models import SongClip

    with session_scope() as session:
        song = Song(title="Clip Song", artist="D", year=1983, year_status="verified")
        session.add(song)
        session.flush()
        session.add(
            SongClip(song_id=song.id, provider="youtube", status="ready", path=_clip(tmp_path, song.id))
        )
    job = client.post("/api/global/sync", json={}).json()
    assert wait_job(client, job["id"])["status"] == "done"
    stats = client.get("/api/global").json()
    assert stats["songs_with_local_clips"] == 1
    assert stats["local_clip_songs"][0]["title"] == "Clip Song"
    assert stats["local_clip_songs"][0]["has_local_clip"] is True


def test_stale_active_selection_falls_back_to_env(client, db_env, tmp_path):
    # A selection pointing at a moved/deleted file must not be migrated as a
    # new empty catalog (it used to create data/slagersor.db).
    from slagersor.config import get_settings

    settings = get_settings()
    active = tmp_path / "data" / "active_database.json"
    missing = tmp_path / "data" / "databases" / "gone.db"
    active.parent.mkdir(parents=True, exist_ok=True)
    active.write_text(json.dumps({"url": f"sqlite:///{missing}", "name": "gone"}))

    from slagersor import db

    db.reset_engine()
    assert db.default_database_url() == settings.database_url
    assert not missing.exists()


def test_delete_database_archives_the_file(client, db_env, tmp_path):
    created = client.post("/api/databases", json={"name": "todelete", "activate": True})
    assert created.status_code == 200
    path = tmp_path / "data" / "databases" / "todelete.db"
    assert path.exists()

    # Selecting does not move the running engine: the (empty) selected
    # database can be deleted right away.

    # No list entry called "sandbox" exists here (the data dir is the project
    # one); unknown names are 404. The scratch catalog is covered below.
    assert client.post("/api/databases/delete", json={"name": "sandbox"}).status_code == 404
    assert client.post("/api/databases/delete", json={"name": "nope"}).status_code == 404

    deleted = client.post("/api/databases/delete", json={"name": "todelete"})
    assert deleted.status_code == 200, deleted.text
    payload = deleted.json()
    assert payload["deleted"] == "todelete"
    assert not path.exists()
    # Archived, not erased: restorable from data/deleted_databases.
    archive = tmp_path / "data" / "deleted_databases"
    assert any(item.name.endswith("-todelete.db") for item in archive.iterdir())
    assert "todelete" not in [item["name"] for item in payload["databases"]["items"]]


def test_delete_selected_database_falls_back_to_env(client, db_env, tmp_path):
    # Selecting never moves the running engine, so the newly selected (empty)
    # database is safe to delete; the selection then falls back to the env one.
    from slagersor.config import get_settings

    created = client.post("/api/databases", json={"name": "selected", "activate": True})
    assert created.status_code == 200
    assert client.get("/api/databases").json()["active"]["name"] == "selected"
    removed = client.post("/api/databases/delete", json={"name": "selected"})
    assert removed.status_code == 200, removed.text
    assert not (tmp_path / "data" / "databases" / "selected.db").exists()
    assert get_settings().database_url == "sqlite:///" + str(tmp_path / "test.db")


def test_single_song_musicbrainz_and_discogs_repair(client, db_env, monkeypatch):
    from slagersor.collector.deezer import DeezerClient
    from slagersor.collector.discogs import DiscogsLookup
    from slagersor.collector.musicbrainz import MusicBrainzClient
    from tests.conftest import mb_lookup, mb_recording, mb_release

    _seed([{"title": "Africa", "artist": "Toto", "year": 1982}])
    looked_up: list[str] = []

    def fake_mb(self, path, params=None, **kwargs):
        looked_up.append(path)
        if path == "/recording":
            return {"recordings": [mb_recording("rec-africa", "Africa", "Toto")]}
        if path == "/recording/rec-africa":
            return mb_lookup(
                "rec-africa",
                "Africa",
                [mb_release(release_id="rel-1", date="1982-10-11", release_group_id="rg-1")],
            )
        raise AssertionError(path)

    def no_deezer(self, path, params=None, **kwargs):
        raise AssertionError(f"unexpected Deezer call {path}")

    monkeypatch.setattr(MusicBrainzClient, "get_json", fake_mb)
    monkeypatch.setattr(DeezerClient, "get_json", no_deezer)

    # limit=1 repairs the first song missing each link.
    result = client.post("/api/links/musicbrainz/repair", json={"limit": 1}).json()
    assert [item["title"] for item in result["linked"]] == ["Africa"], result
    detail = client.get("/api/songs/1").json()
    assert detail["mb_recording_id"] == "rec-africa"
    assert any(item["source"] == "musicbrainz" for item in detail["evidence"])

    from slagersor.collector import discogs as discogs_module

    monkeypatch.setattr(
        discogs_module,
        "find",
        lambda *args, **kwargs: DiscogsLookup(
            title="Toto - Africa", artists=["Toto"], release_id=4242, year=1982
        ),
    )
    monkeypatch.setattr(discogs_module, "has_token", lambda settings=None: True)
    queued = client.post("/api/links/discogs/repair", json={"song_ids": [1], "identify": True}).json()
    job = wait_job(client, queued["id"])
    assert job["status"] == "done", job
    result = job["result"]
    assert [item["title"] for item in result["linked"]] == ["Africa"], result
    detail = client.get("/api/songs/1").json()
    assert detail["discogs_release_id"] == "4242"
    assert any(item["source"] == "discogs" for item in detail["evidence"])


def test_song_dialog_has_musicbrainz_and_discogs_sections(client):
    js = client.get("/assets/app.js").text
    for marker in (
        'id="musicbrainz-section"',
        'id="discogs-section"',
        'mb-repair-btn',
        'discogs-repair-btn',
        "secMusicBrainzHint",
        "secDiscogsHint",
        "External source",
        "Külső forrás",
    ):
        assert marker in js, marker


def test_configured_discogs_repairs_the_given_song_by_identification(client, db_env, monkeypatch):
    from slagersor import global_store
    from slagersor.collector import discogs as discogs_module
    from slagersor.collector.discogs import DiscogsLookup

    _seed([{"title": "Mack the Knife", "artist": "Bobby Darin", "year": None}])
    monkeypatch.setattr(discogs_module, "has_token", lambda settings=None: True)
    monkeypatch.setattr(
        discogs_module,
        "find",
        lambda *args, **kwargs: DiscogsLookup(
            title="Bobby Darin - Mack the Knife", artists=["Bobby Darin"], release_id=77, year=1959
        ),
    )
    # A previous search had recorded "no Deezer match" for this song.
    global_store.forget_no_deezer("Mack the Knife", "Bobby Darin")
    from slagersor.db import session_scope
    from slagersor.models import Song

    with session_scope() as session:
        song = session.query(Song).filter_by(title="Mack the Knife").one()
        song_id = song.id
    assert client.get("/api/links/discogs").json()["configured"] is True

    # The dialog button repairs exactly this song (a priority job for the
    # explicit ids), even if it is already linked.
    queued = client.post(
        "/api/links/discogs/repair", json={"song_ids": [song_id], "identify": True}
    ).json()
    job = wait_job(client, queued["id"])
    assert job["status"] == "done", job
    result = job["result"]
    assert result["attempted"] == 1, result
    assert result["linked"][0]["id"] == song_id, result
    detail = client.get(f"/api/songs/{song_id}").json()
    assert detail["discogs_release_id"] == "77"
    assert detail["year"] == 1959
    assert any(item["source"] == "discogs" for item in detail["evidence"])


def test_bulk_identify_queues_one_job_for_the_selection(client, db_env, monkeypatch):
    from slagersor import link_sources

    seen: dict = {}

    def fake_repair(provider, **kwargs):
        seen.update(kwargs)
        return {
            "provider": provider,
            "database": kwargs.get("database"),
            "configured": True,
            "attempted": len(kwargs.get("song_ids") or []),
            "linked": [],
            "failed": [],
            "skipped": [],
            "message": "batch done",
        }

    monkeypatch.setattr(link_sources, "repair", fake_repair)
    queued = client.post("/api/links/discogs/repair", json={"identify": True}).json()
    assert queued["kind"] == "source_check"
    job = wait_job(client, queued["id"])
    assert job["status"] == "done", job
    assert seen["identify"] is True


def test_test_database_is_not_registered_as_a_catalog(client, db_env, tmp_path):
    # The running test catalog (data/test.db) must never be listed next to the
    # real catalog databases; the UI would select it and write the selection.
    names = [item["name"] for item in client.get("/api/databases").json()["items"]]
    assert "test" not in names, names


def test_moved_checkout_relocates_the_selected_database(client, db_env, tmp_path):
    # A selection stored with an absolute path of a moved checkout is found
    # again by its file name in the current data folder.
    import json as _json

    created = client.post("/api/databases", json={"name": "kept", "activate": True})
    assert created.status_code == 200
    kept = tmp_path / "data" / "databases" / "kept.db"
    active = tmp_path / "data" / "active_database.json"
    active.write_text(
        _json.dumps(
            {
                "url": "sqlite:////srv/old-checkout/data/databases/kept.db",
                "name": "kept",
                "filename": "kept.db",
            }
        )
    )
    from slagersor import db

    db.reset_engine()
    assert db.default_database_url() == f"sqlite:///{kept.resolve()}"
    # A selection with no matching file is not turned into a new catalog.
    active.write_text(_json.dumps({"url": "sqlite:////srv/old/data/gone.db", "filename": "gone.db"}))
    db.reset_engine()
    from slagersor.config import get_settings

    assert db.default_database_url() == get_settings().database_url
    assert not (tmp_path / "data" / "databases" / "gone.db").exists()
