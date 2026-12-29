from __future__ import annotations

import time
from pathlib import Path

from tests.conftest import FakeCollector, FakeDeezer

FIXTURES = Path(__file__).parent / "fixtures" / "charts"


def read_fixture(name: str) -> str:
    return (FIXTURES / name).read_text(encoding="utf-8")


class FakeChartSourceClient:
    """Duck-typed ChartSourceClient backed by local fixtures."""

    def __init__(self):
        self.radio_html = {2004: read_fixture("slagerlistak_2004.html"), 2005: None}
        self.pages = {
            "Táncdalfesztivál ’66": read_fixture("tancdal_1966.txt"),
        }

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False

    def close(self):
        pass

    def radio_chart_url(self, year: int) -> str:
        return f"https://slagerlistak.hu/archivum/eves-osszesitett-slagerlistak/radios/{year}"

    def radio_chart_html(self, year: int, *, refresh: bool = False):
        return self.radio_html.get(year)

    def wikipedia_url(self, page: str) -> str:
        return f"https://hu.wikipedia.org/wiki/{page.replace(' ', '_')}"

    def wikipedia_wikitext(self, page: str, *, refresh: bool = False):
        return self.pages.get(page)


def install_fakes(monkeypatch):
    import slagersor.server.jobs as jobs_module

    monkeypatch.setattr(jobs_module, "ChartSourceClient", FakeChartSourceClient)
    monkeypatch.setattr(
        jobs_module,
        "Collector",
        lambda: FakeCollector(deezer=FakeDeezer()),
    )


def wait_job(client, job_id: str, timeout: float = 10.0):
    deadline = time.time() + timeout
    while time.time() < deadline:
        data = client.get(f"/api/jobs/{job_id}").json()
        if data["status"] in ("done", "error"):
            return data
        time.sleep(0.05)
    raise AssertionError(f"Job {job_id} did not finish")


def test_chart_import_job_coverage_entries_and_idempotency(client, monkeypatch):
    install_fakes(monkeypatch)

    response = client.post(
        "/api/charts/import",
        json={
            "sources": ["radio", "wikipedia"],
            "years": [1966, 2004, 2005],
            "scope": "hu",
            "genres": ["pop"],
        },
    )
    assert response.status_code == 200
    queued = response.json()
    assert queued["kind"] == "charts_import"
    assert queued["params"]["sources"] == ["slagerlistak_radio", "tancdalfesztival"]
    assert queued["params"]["years"] == [1966, 2004, 2005]

    job = wait_job(client, queued["id"])
    assert job["status"] == "done", job
    result = job["result"]
    assert result["coverage"]["years_with_data"] == [1966, 2004]
    assert result["coverage"]["missing_years"] == [2005]
    assert result["coverage"]["sources"]["slagerlistak_radio"]["fetched_years"] == [2004]
    assert result["coverage"]["sources"]["slagerlistak_radio"]["missing_years"] == [2005]
    assert result["coverage"]["sources"]["tancdalfesztival"]["fetched_years"] == [1966]
    assert result["import"]["entries_created"] == 4
    assert result["import"]["songs_created"] == 4
    assert result["import"]["deezer_matched"] == 0
    assert "missing years: 2005" in job["message"]
    assert job["done"] == job["total"] == 4

    overview = client.get("/api/charts").json()
    assert overview["total"] == 4
    by_source = {item["source"]: item for item in overview["sources"]}
    radio = by_source["slagerlistak_radio"]
    assert radio["entry_count"] == 2
    assert radio["present_years"] == [2004]
    assert 1994 in radio["missing_years"]
    assert 2005 in radio["missing_years"]
    assert 1966 not in radio["missing_years"]
    tancdal = by_source["tancdalfesztival"]
    assert tancdal["entry_count"] == 2
    assert tancdal["present_years"] == [1966]
    assert 1966 not in tancdal["missing_years"]
    assert 1965 in tancdal["missing_years"]
    assert len(overview["entries"]) == 4
    first_entry = overview["entries"][0]
    assert first_entry["source"] in {"slagerlistak_radio", "tancdalfesztival"}
    assert first_entry["title"] and first_entry["artist"]

    limited = client.get("/api/charts", params={"limit": 2}).json()
    assert limited["total"] == 4 and len(limited["entries"]) == 2
    assert client.get("/api/charts", params={"limit": 0}).status_code == 422

    stats = client.get("/api/stats").json()
    assert stats["chart_entries"] == 4
    assert stats["songs_with_charts"] == 4

    songs = client.get("/api/songs").json()["items"]
    assert {song["title"] for song in songs} == {
        "Do It Again",
        "Szerelem & más",
        "Bizony így van ez szívem",
        "Idegen utakon",
    }
    assert all(song["year_status"] == "unverified" for song in songs)
    assert all(song["chart_count"] == 1 for song in songs)
    detail = client.get(f"/api/songs/{songs[0]['id']}").json()
    assert len(detail["charts"]) == 1
    assert detail["charts"][0]["external_key"]

    # Re-running the same import updates entries in place and creates no duplicates.
    again = client.post(
        "/api/charts/import",
        json={"sources": ["slagerlistak_radio"], "years": [2004]},
    ).json()
    again_job = wait_job(client, again["id"])
    assert again_job["status"] == "done", again_job
    assert again_job["result"]["import"]["entries_created"] == 0
    assert again_job["result"]["import"]["entries_updated"] == 2
    assert again_job["result"]["import"]["songs_created"] == 0
    assert client.get("/api/charts").json()["total"] == 4
    assert client.get("/api/stats").json()["total"] == 4


def test_chart_import_job_with_no_rows_reports_missing_years(client, monkeypatch):
    import slagersor.server.jobs as jobs_module

    class EmptyChartSourceClient(FakeChartSourceClient):
        def __init__(self):
            self.radio_html = {}
            self.pages = {}

    install_fakes(monkeypatch)
    monkeypatch.setattr(jobs_module, "ChartSourceClient", EmptyChartSourceClient)
    queued = client.post(
        "/api/charts/import",
        json={"sources": ["slagerlistak_radio"], "years": [2005]},
    ).json()
    job = wait_job(client, queued["id"])
    assert job["status"] == "done", job
    assert job["result"]["import"] is None
    assert job["result"]["coverage"]["missing_years"] == [2005]
    assert "No chart rows scraped" in job["message"]
    assert "2005" in job["message"]
    assert client.get("/api/charts").json()["total"] == 0


def test_chart_import_endpoint_validation(client, monkeypatch):
    import slagersor.server.jobs as jobs_module

    class EmptyChartSourceClient(FakeChartSourceClient):
        def __init__(self):
            self.radio_html = {}
            self.pages = {}

    install_fakes(monkeypatch)
    monkeypatch.setattr(jobs_module, "ChartSourceClient", EmptyChartSourceClient)

    def post(body):
        return client.post("/api/charts/import", json=body)

    assert post({"sources": ["nope"]}).status_code == 400
    assert post({"sources": []}).status_code == 400
    assert post({"sources": ["radio"], "years": []}).status_code == 400
    assert post({"sources": ["radio"], "years": [1964]}).status_code == 400
    assert post({"sources": ["radio"], "years": [2027]}).status_code == 400
    assert post({"sources": ["radio"], "years": [2004], "scope": "mars"}).status_code == 422
    # Valid default payload: sources default to all, years default to the full range.
    ok = post({})
    assert ok.status_code == 200
    queued = ok.json()
    assert queued["kind"] == "charts_import"
    assert queued["params"]["sources"] == ["slagerlistak_radio", "tancdalfesztival"]
    assert queued["params"]["years"][0] == 1965
    assert queued["params"]["years"][-1] == 2026
    job = wait_job(client, queued["id"])
    assert job["status"] == "done", job
    assert job["result"]["coverage"]["missing_years"] == job["params"]["years"]


def test_static_console_has_database_list_and_universal_chart_controls(client):
    index = client.get("/").text
    # The database list (select/rename/export/import) replaces the top picker.
    assert 'id="db-manage-list"' in index
    assert 'id="db-select"' not in index
    # Deezer collection moved to its own scrape page.
    assert 'href="/scrape"' in index
    assert 'id="discover-form"' not in index
    assert 'id="discover-form"' in client.get("/scrape").text
    # Chart scraping and chart metadata editing are not on the admin page:
    # a database holds one chart, prepared by external tooling (docs 08).
    assert 'id="chart-import-btn"' not in index
    assert 'id="chart-sources"' not in index
    assert 'id="chart-meta-form"' not in index
    assert 'id="f-chart-year"' in index
    assert 'id="f-chart-top"' in index
    js = client.get("/assets/app.js").text
    assert "/api/databases/select" in js
    assert "/api/databases/rename" in js
    assert "/api/charts/import" not in js
    assert "db-manage-list" in js


def test_songs_api_filters_and_reports_chart_placements(client, monkeypatch):
    from slagersor.collector import chart_import, charts
    from slagersor.db import session_scope
    from slagersor.models import ChartEntry
    from slagersor.collector.charts import ChartRow
    from tests.conftest import make_deezer_detail

    deezer = FakeDeezer(
        tracks={
            "401": make_deezer_detail(track_id=401, title="Mack the Knife", artist="Bobby Darin"),
            "402": make_deezer_detail(track_id=402, title="Dream Lover", artist="Bobby Darin"),
            "403": make_deezer_detail(track_id=403, title="Venus", artist="Frankie Avalon"),
        },
        search_track_ids=[401, 402, 403],
    )

    class PerQueryDeezer(FakeDeezer):
        def search_tracks(self, query, *, limit=25, index=0):
            if "Mack" in query:
                return [{"id": 401}]
            if "Dream" in query:
                return [{"id": 402}]
            if "Venus" in query:
                return [{"id": 403}]
            return []

    deezer = PerQueryDeezer(tracks=deezer.tracks)

    rows = [
        ChartRow(
            chart_source=charts.BILLBOARD_SOURCE,
            chart_name="Billboard Year-End Hot 100 (top 20)",
            chart_year=1959,
            artist="Bobby Darin",
            title="Mack the Knife",
            external_key="billboard_year_end:1959:bobby darin:mack the knife",
            rank=2,
            chart_rank=2,
            placement_label="2.",
            raw={},
        ),
        ChartRow(
            chart_source=charts.BILLBOARD_SOURCE,
            chart_name="Billboard Year-End Hot 100 (top 20)",
            chart_year=1959,
            artist="Frankie Avalon",
            title="Venus",
            external_key="billboard_year_end:1959:frankie avalon:venus",
            rank=4,
            chart_rank=4,
            placement_label="4.",
            raw={},
        ),
        ChartRow(
            chart_source=charts.BILLBOARD_SOURCE,
            chart_name="Billboard Year-End Hot 100 (top 20)",
            chart_year=1959,
            artist="Bobby Darin",
            title="Dream Lover",
            external_key="billboard_year_end:1959:bobby darin:dream lover",
            rank=6,
            chart_rank=6,
            placement_label="6.",
            raw={},
        ),
        ChartRow(
            chart_source=charts.DE_NUMBER_ONES_SOURCE,
            chart_name="German number-one hits by chart duration",
            chart_year=1959,
            artist="Bobby Darin",
            title="Dream Lover",
            external_key="de_number_ones:1959:bobby darin:dream lover",
            rank=1,
            chart_rank=None,
            placement_label="1.",
            raw={"rank_note": "ordered by weeks at number one"},
        ),
    ]
    with session_scope() as session:
        summary = chart_import.import_chart_rows(
            session, FakeCollector(deezer=deezer), rows, scope="intl", genres=["pop"]
        )
    assert summary["entries_created"] == 4

    # Top 2 of Billboard 1959: only the #2 entry (not the duration-ordered one).
    response = client.get(
        "/api/songs",
        params={
            "chart_year": 1959,
            "chart_rank": 1,
            "chart_rank_max": 2,
            "chart_source": charts.BILLBOARD_SOURCE,
            "sort": "chart_year_desc",
        },
    )
    assert response.status_code == 200
    payload = response.json()
    assert payload["total"] == 1
    item = payload["items"][0]
    assert item["title"] == "Mack the Knife"
    assert item["chart_best_rank"] == 2
    assert item["chart_best"]["rank"] == 2
    assert {entry["source"] for entry in item["chart_placements"]} == {charts.BILLBOARD_SOURCE}

    # Without a chart year the song keeps its overall best rank.
    plain = client.get("/api/songs", params={"q": "Mack"}).json()["items"][0]
    assert plain["chart_best_rank"] == 2
    assert plain["chart_count"] == 1
    assert plain["charts"][0]["year"] == 1959
    assert plain["charts"][0]["rank"] == 2
    assert "duration_order" in plain["charts"][0]

    # Top-5 without a source includes all ranked year-end entries, not the
    # duration-ordered German list (rank is NULL there).
    top5 = client.get(
        "/api/songs",
        params={"chart_year": 1959, "chart_rank": 1, "chart_rank_max": 5},
    ).json()
    assert {item["title"] for item in top5["items"]} == {"Mack the Knife", "Venus"}

    # The 1959 scene lists every song of that year with its placements.
    scene = client.get("/api/songs", params={"chart_year": 1959}).json()
    assert scene["total"] == 3
    dream = next(item for item in scene["items"] if item["title"] == "Dream Lover")
    placements = {entry["source"]: entry for entry in dream["chart_placements"]}
    assert placements[charts.BILLBOARD_SOURCE]["rank"] == 6
    assert placements[charts.DE_NUMBER_ONES_SOURCE]["rank"] is None
    assert placements[charts.DE_NUMBER_ONES_SOURCE]["list_position"] == 1
    assert placements[charts.DE_NUMBER_ONES_SOURCE]["duration_order"] is True
    assert dream["chart_best_rank"] == 6

    bad = client.get(
        "/api/songs",
        params={"chart_year": 1959, "chart_rank": 5, "chart_rank_max": 1},
    )
    assert bad.status_code == 400

    assert session_entries_count() == 4


def session_entries_count() -> int:
    from sqlalchemy import func, select

    from slagersor.db import session_scope
    from slagersor.models import ChartEntry

    with session_scope() as session:
        return int(session.scalar(select(func.count(ChartEntry.id))) or 0)
