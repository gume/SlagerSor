from __future__ import annotations

import json
import time
from pathlib import Path

from slagersor.collector import local_lists
from tests.conftest import (
    FakeCollector,
    FakeDeezer,
    FakeMusicBrainz,
    FakeWikidata,
    make_deezer_detail,
    mb_lookup,
    mb_recording,
    mb_release,
)


def wait_job(client, job_id: str, timeout: float = 10.0):
    deadline = time.time() + timeout
    while time.time() < deadline:
        data = client.get(f"/api/jobs/{job_id}").json()
        if data["status"] in ("done", "error"):
            return data
        time.sleep(0.05)
    raise AssertionError(f"Job {job_id} did not finish")


def install_fakes(monkeypatch, list_file: Path):
    import slagersor.server.jobs as jobs_module

    specs = [
        {
            "key": "billboard",
            "filename": list_file.name,
            "kind": "billboard",
            "label_en": "Test Billboard list",
            "label_hu": "Teszt Billboard lista",
            "default_scope": "intl",
            "path": str(list_file),
            "exists": True,
            "size_bytes": list_file.stat().st_size,
        },
        {
            "key": "de",
            "filename": "missing_de.json",
            "kind": "de",
            "label_en": "Missing DE list",
            "label_hu": "Hiányzó DE lista",
            "default_scope": "intl",
            "path": str(list_file.parent / "missing_de.json"),
            "exists": False,
            "size_bytes": 0,
        },
    ]
    monkeypatch.setattr(local_lists, "available_local_files", lambda root=None: list(specs))
    monkeypatch.setattr(
        local_lists,
        "resolve_local_file",
        lambda value, root=None, allow_path=False: list_file,
    )

    deezer = FakeDeezer(
        search_track_ids=[801],
        tracks={
            "801": make_deezer_detail(
                track_id=801,
                title="Bohemian Rhapsody",
                artist="Queen",
                release_date="2002-01-01",
                duration_s=354,
                isrc="GBUM71029604",
                preview="https://preview.example/801.mp3",
                album="A Night At The Opera",
            )
        },
    )
    recording = mb_recording("rec-1", "Bohemian Rhapsody", "Queen", length_ms=354000)
    lookup = mb_lookup(
        "rec-1",
        "Bohemian Rhapsody",
        [mb_release(release_id="rel-1975", date="1975-10-31", release_group_id="rg-1975")],
    )
    mb = FakeMusicBrainz(isrc_results=[recording], lookups={"rec-1": lookup})
    monkeypatch.setattr(
        jobs_module,
        "Collector",
        lambda: FakeCollector(deezer=deezer, musicbrainz=mb, wikidata=FakeWikidata()),
    )
    return specs, mb


def test_local_import_job_global_stats_check_and_sync(client, monkeypatch, tmp_path):
    list_file = tmp_path / "billboard_top20_1959_2026.json"
    list_file.write_text(
        json.dumps(
            [
                {
                    "year": 1959,
                    "rank": 1,
                    "artist": "Queen",
                    "title": "Bohemian Rhapsody",
                    "source": "billboard_year_end",
                }
            ]
        ),
        encoding="utf-8",
    )
    specs, mb = install_fakes(monkeypatch, list_file)

    listing = client.get("/api/lists").json()
    assert [item["key"] for item in listing["items"]] == ["billboard", "de"]
    assert listing["items"][0]["exists"] is True
    assert listing["items"][1]["exists"] is False

    # Validation: unknown or missing files are rejected synchronously.
    assert client.post("/api/lists/import", json={"files": ["unknown"]}).status_code == 400
    assert client.post("/api/lists/import", json={"files": ["de"]}).status_code == 400
    assert (
        client.post("/api/lists/import", json={"files": ["billboard"], "scope": "mars"}).status_code
        == 422
    )

    queued = client.post(
        "/api/lists/import",
        json={
            "files": ["billboard"],
            "scope": "intl",
            "genres": ["rock"],
            "enrich": True,
        },
    ).json()
    assert queued["kind"] == "local_import"
    assert queued["params"]["files"] == ["billboard_top20_1959_2026.json"]
    assert queued["params"]["scope"] == "intl"
    job = wait_job(client, queued["id"])
    assert job["status"] == "done", job
    assert job["done"] == job["total"] == 1
    result = job["result"]
    assert result["files"][0]["report"]["rows_read"] == 1
    assert result["files"][0]["report"]["valid_rows"] == 1
    assert result["import"]["entries_created"] == 1
    assert result["import"]["songs_created"] == 1
    assert result["import"]["deezer_matched"] == 1
    assert result["enrich"]["processed"] == 1
    assert result["enrich"]["summary"].get("verified") == 1
    assert ("isrc", "GBUM71029604") in mb.calls
    assert any("billboard_year_end" in line for line in job["log"])
    assert any("missing years:" in line for line in job["log"])

    overview = client.get("/api/charts?limit=10").json()
    assert overview["total"] == 1
    billboard = next(
        item for item in overview["sources"] if item["source"] == "billboard_year_end"
    )
    assert billboard["present_years"] == [1959]
    assert billboard["entry_count"] == 1
    assert 1960 in billboard["missing_years"]
    assert overview["entries"][0]["rank"] == 1
    assert overview["entries"][0]["title"] == "Bohemian Rhapsody"

    stats = client.get("/api/global").json()
    assert stats["total_songs"] == 1
    assert stats["enriched_songs"] == 1
    assert stats["songs_with_deezer"] == 1
    assert stats["statuses"].get("verified") == 1

    check = client.post("/api/global/check", json={}).json()
    assert check["local_songs"] == 1
    assert check["matched_global"] == 1
    assert check["missing_from_global"] == 0
    assert check["local_duplicate_groups"] == 0
    assert check["chart_sources"] == {"billboard_year_end": 1}

    sync_queued = client.post("/api/global/sync", json={}).json()
    assert sync_queued["kind"] == "global_sync"
    sync_job = wait_job(client, sync_queued["id"])
    assert sync_job["status"] == "done", sync_job
    assert sync_job["result"]["recorded"] == 1
    assert sync_job["result"]["total"] == 1

    # Ensure the specs variable is used (guards against accidental edits).
    assert len(specs) == 2


def test_console_controls_are_wired(client):
    index = client.get("/").text
    for marker in (
        # Removed: chart scraping and local list imports are external tooling.
        'id="global-title"',
        'id="global-summary"',
        'id="global-sync-btn"',
        'id="global-check-btn"',
        # Database management (new database, rename, export/import).
        'id="db-manage"',
        'id="db-create-form"',
        'id="db-manage-list"',
        'id="db-import-file"',
        'id="db-export-btn"',
        # Recompute year status with a scope.
        'id="verify-scope"',
        'id="verify-result"',
        # Removed/moved markers (asserted as absent below).
        'id="collect-title"',
        'id="discover-form"',
        'id="db-select"',
        'id="chart-meta-form"',
        'id="runs-list"',
        'data-i18n="verifyScopeAll"',
        # Catalog filters: preview by source, links, chart year + top list.
        'id="f-preview"',
        'id="f-link"',
        'id="f-chart-year"',
        'id="f-chart-top"',
        'id="f-chart-source"',
        'id="f-playable"',
        'id="f-active"',
        'id="chart-import-btn"',
        'id="local-import-btn"',
    ):
        if marker.startswith('data-'):
            assert marker in index, marker
        else:
            present = f'{marker} ' in index or f'{marker}>' in index
            removed = marker in {
                'id="f-chart-source"',
                'id="f-playable"',
                'id="f-active"',
                'id="chart-import-btn"',
                'id="local-import-btn"',
                # The database list replaces the empty top-bar picker, the
                # chart metadata editor and the runs log moved/removed; the
                # Deezer collection form moved to the scrape page.
                'id="db-select"',
                'id="collect-title"',
                'id="discover-form"',
                'id="chart-meta-form"',
                'id="runs-list"',
            }
            assert (not present) if removed else present, marker
    js = client.get("/assets/app.js").text
    for marker in (
        "/api/global",
        "/api/global/sync",
        "/api/global/check",
        "renderGlobal",
        "syncGlobal",
        "checkGlobal",
        "jobGlobalSync",
        "globalTitle",
        # Database management + missing-link sections.
        "/api/databases",
        "/api/databases/import",
        "/api/databases/rename",
        "/api/links/",
        "/scrape",
        "renderDatabaseManagement",
        "renderLinkSection",
        "verify-scope",
        # Chart filters: top 3/5/10/20/50 + chart year, no chart-name filter.
        "f-chart-year",
        "f-chart-top",
        "chart_top",
        "chartPlacementBadges",
        "thChart",
        "chartTop3",
        "thLinks",
        "linkBadges",
    ):
        assert marker in js, marker
    assert "/api/charts/import" not in js
    assert "/api/lists/import" not in js
    for marker in (
        'data-i18n="thChart"',
        'data-i18n="chartFilters"',
        'data-i18n="thLinks"',
    ):
        assert marker in index


def test_scrape_page_has_the_deezer_collection_form(client):
    page = client.get("/scrape")
    assert page.status_code == 200
    html = page.text
    for marker in (
        'id="discover-form"',
        'id="disc-query"',
        'id="disc-mode"',
        'id="disc-submit"',
        'id="presets"',
        'id="db-manage-list"',
        'id="collect-target"',
        'id="job-panel"',
    ):
        assert marker in html, marker
    js = client.get("/assets/scrape.js").text
    for marker in ("/api/databases/select", "/api/databases/import", "/api/discover", "/api/presets/run"):
        assert marker in js, marker
    # The console links to the scrape page.
    assert 'href="/scrape"' in client.get("/").text
