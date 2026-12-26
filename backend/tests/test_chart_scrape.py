from __future__ import annotations

from pathlib import Path

from slagersor.collector import charts
from slagersor.collector.http import ProviderError

FIXTURES = Path(__file__).parent / "fixtures" / "charts"


def read_fixture(name: str) -> str:
    return (FIXTURES / name).read_text(encoding="utf-8")


class FakeChartClient:
    def __init__(self, *, fail_radio_year: int | None = None):
        self.fail_radio_year = fail_radio_year
        self.radio_requests: list[int] = []
        self.wiki_requests: list[str] = []
        self.pages = {
            "Táncdalfesztivál ’66": read_fixture("tancdal_1966.txt"),
            "Metronóm ’77": read_fixture("tancdal_metronom_77.txt"),
            "Interpop Fesztivál": read_fixture("tancdal_interpop.txt"),
            "Fesztivál ’94": read_fixture("tancdal_fesztival_94.txt"),
        }

    def radio_chart_url(self, year: int) -> str:
        return f"https://slagerlistak.hu/archivum/eves-osszesitett-slagerlistak/radios/{year}"

    def radio_chart_html(self, year: int, *, refresh: bool = False):
        self.radio_requests.append(year)
        if self.fail_radio_year == year:
            raise ProviderError("simulated outage")
        if year == 2004:
            return read_fixture("slagerlistak_2004.html")
        if year == 2026:
            return "<html><body><table></table></body></html>"
        return None

    def wikipedia_url(self, page: str) -> str:
        return f"https://hu.wikipedia.org/wiki/{page.replace(' ', '_')}"

    def wikipedia_wikitext(self, page: str, *, refresh: bool = False):
        self.wiki_requests.append(page)
        return self.pages.get(page)


def test_scrape_charts_reports_missing_years_and_errors():
    client = FakeChartClient()
    result = charts.scrape_charts(
        client,
        sources=list(charts.CHART_SOURCES),
        years=[1965, 1966, 1977, 1986, 1988, 1994, 2004, 2005, 2026],
    )
    coverage = result["coverage"]
    rows = result["rows"]
    assert [row.chart_year for row in rows if row.chart_source == charts.SLAGERLISTAK_SOURCE] == [
        2004,
        2004,
    ]
    tancdal_years = sorted(
        {row.chart_year for row in rows if row.chart_source == charts.TANCDAL_SOURCE}
    )
    assert tancdal_years == [1966, 1977, 1986, 1988, 1994]
    assert coverage["years_with_data"] == [1966, 1977, 1986, 1988, 1994, 2004]
    assert coverage["missing_years"] == [1965, 2005, 2026]
    radio = coverage["sources"][charts.SLAGERLISTAK_SOURCE]
    assert radio["fetched_years"] == [2004]
    assert radio["missing_years"] == [1994, 2005, 2026]
    assert radio["entry_count"] == 2
    assert radio["errors"] == []
    assert coverage["sources"][charts.TANCDAL_SOURCE]["fetched_years"] == [
        1966,
        1977,
        1986,
        1988,
        1994,
    ]
    assert coverage["sources"][charts.TANCDAL_SOURCE]["missing_years"] == [1965]
    # Years not requested or outside a source's nominal range are not stripped from rows.
    assert 1986 in client.wiki_requests or "Interpop Fesztivál" in client.wiki_requests


def test_scrape_charts_captures_provider_errors_and_continues():
    client = FakeChartClient(fail_radio_year=2004)
    result = charts.scrape_charts(
        client,
        sources=[charts.SLAGERLISTAK_SOURCE],
        years=[2004],
    )
    report = result["coverage"]["sources"][charts.SLAGERLISTAK_SOURCE]
    assert report["fetched_years"] == []
    assert report["missing_years"] == [2004]
    assert report["entry_count"] == 0
    assert any("simulated outage" in error for error in report["errors"])
    assert result["coverage"]["missing_years"] == [2004]


def test_scrape_charts_rejects_unknown_source():
    try:
        charts.scrape_charts(FakeChartClient(), sources=["bogus"], years=[2004])
    except ValueError as exc:
        assert "bogus" in str(exc)
    else:
        raise AssertionError("expected ValueError")
