from __future__ import annotations

from pathlib import Path

from slagersor.collector import charts

FIXTURES = Path(__file__).parent / "fixtures" / "charts"


def read_fixture(name: str) -> str:
    return (FIXTURES / name).read_text(encoding="utf-8")


def test_parse_slagerlistak_radio_html():
    html = read_fixture("slagerlistak_2004.html")
    rows = charts.parse_slagerlistak_radio_html(
        html, 2004, source_url="https://slagerlistak.hu/radios/2004"
    )
    assert len(rows) == 2
    first, second = rows
    assert first.chart_source == charts.SLAGERLISTAK_SOURCE
    assert first.chart_year == 2004
    assert first.chart_name == "Rádiós Top 100 - hallgatottsági adatok alapján - 2004"
    assert first.rank == 1
    assert first.placement_label == "1."
    assert first.weeks_on_chart == 52
    assert first.peak_rank == 1
    assert first.artist == "Ray Dalton"
    assert first.title == "Do It Again"
    assert first.raw["label"] == "Sony Music"
    assert first.external_key == "slagerlistak_radio:2004:1"
    assert first.source_url == "https://slagerlistak.hu/radios/2004"

    assert second.rank == 2
    assert second.artist == "Kovács Kati & Fiúk"
    assert second.title == "Szerelem & más"
    assert second.raw["label"] == "Magneoton"
    assert charts.parse_slagerlistak_radio_html("<html></html>", 2026) == []


def test_parse_tancdalfesztival_1966_strips_refs_and_wiki_links():
    rows = charts.parse_tancdalfesztival_wikitext(
        read_fixture("tancdal_1966.txt"),
        page="Táncdalfesztivál ’66",
        expected_year=1966,
    )
    assert len(rows) == 2
    first, second = rows
    assert first.chart_year == 1966
    assert first.rank == 1
    assert first.placement_label == "1."
    assert first.artist == "Bakacsi Béla"
    assert first.title == "Bizony így van ez szívem"
    assert "ref text" not in first.raw["rank_text"]
    assert first.raw["section"] == "Döntő (augusztus 20.)"
    assert first.category is None
    assert second.rank == 2
    assert second.placement_label == "2."
    assert second.artist == "Tárkányi Tamara"
    assert second.raw["bgcolor"] == "silver"
    assert first.external_key != second.external_key


def test_parse_metronom_rowspan_category_and_category_placement():
    rows = charts.parse_tancdalfesztival_wikitext(
        read_fixture("tancdal_metronom_77.txt"),
        page="Metronóm ’77",
        expected_year=1977,
    )
    assert len(rows) == 3
    assert [(row.rank, row.placement_label, row.category) for row in rows] == [
        (1, "2.", "Szólisták"),
        (3, "7.", "Szólisták"),
        (1, "1.", "Együttesek"),
    ]
    assert rows[0].artist == "Máté Péter"
    assert rows[0].title == "Együttlét"
    assert rows[2].artist == "Piramis"


def test_parse_interpop_multiple_editions_and_missing_rank():
    rows = charts.parse_tancdalfesztival_wikitext(
        read_fixture("tancdal_interpop.txt"), page="Interpop Fesztivál"
    )
    assert len(rows) == 4
    assert [row.chart_year for row in rows] == [1986, 1986, 1988, 1988]
    first, second, third, fourth = rows
    # 1986 finalist table has no rank column and "n.a." international rows skipped.
    assert first.rank is None and first.placement_label is None
    assert first.artist == "Bagány Anikó"
    assert first.title == "A csönd éve"
    assert first.category == "Magyar"
    assert second.artist == "Balogh Ferenc"
    assert second.category == "Magyar"
    # 1988 edition has numeric ranks and placement labels.
    assert third.rank == 1 and third.placement_label == "1."
    assert third.artist == "Anita (Sárközi Anita)"
    assert third.title == "Maradj meg nekem!"
    assert third.raw["bgcolor"] == "gold"
    assert third.category == "Magyar"
    assert fourth.rank == 2 and fourth.category == "Magyar"
    assert len({row.external_key for row in rows}) == 4


def test_parse_fesztival_94_different_rank_and_placement_columns():
    rows = charts.parse_tancdalfesztival_wikitext(
        read_fixture("tancdal_fesztival_94.txt"),
        page="Fesztivál ’94",
        expected_year=1994,
    )
    assert len(rows) == 3
    assert [(row.rank, row.placement_label) for row in rows] == [
        (1, "14."),
        (2, "2."),
        (3, "1."),
    ]
    assert rows[2].title == "Kinek mondjam el vétkeimet?"
    assert rows[2].raw["bgcolor"] == "gold"
    assert rows[1].raw["bgcolor"] == "silver"


def test_parse_page_without_donto_returns_no_rows():
    rows = charts.parse_tancdalfesztival_wikitext(
        read_fixture("tancdal_egri_no_donto.txt"),
        page="Egri Táncdalfesztivál",
        expected_year=1992,
    )
    assert rows == []
