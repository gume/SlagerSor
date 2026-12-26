from __future__ import annotations

import pytest

from slagersor.collector import discogs, service
from slagersor.collector.discogs import DiscogsLookup
from slagersor.collector.wikidata import WikidataDate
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


def _collector(wikidata=None):
    recording = mb_recording("rec-1", "Bohemian Rhapsody", "Queen", length_ms=354000)
    lookup = mb_lookup(
        "rec-1",
        "Bohemian Rhapsody",
        [mb_release(release_id="rel-1975", date="1975-10-31", release_group_id="rg-1975")],
    )
    return FakeCollector(
        deezer=FakeDeezer(),
        musicbrainz=FakeMusicBrainz(isrc_results=[recording], lookups={"rec-1": lookup}),
        wikidata=wikidata or FakeWikidata(),
    )


def _song(session, track_id=1):
    detail = make_deezer_detail(
        track_id=track_id,
        title="Bohemian Rhapsody",
        artist="Queen",
        release_date="2002-01-01",
        duration_s=354,
        isrc="GBUM71029604",
    )
    _, song = service.ingest_deezer_track(
        session, detail, scope="intl", genres=["rock"], discovered_via="test"
    )
    return song


def _discogs(year, *, released=None):
    return DiscogsLookup(
        title="Queen - Bohemian Rhapsody",
        artists=["Queen"],
        release_id=123,
        formats=['Vinyl', '7"'],
        year=year,
        released=released if released is not None else str(year),
        country="UK",
    )


@pytest.fixture()
def fake_discogs(monkeypatch):
    state = {"lookup": None, "calls": []}

    def fake_find(title, artist, settings=None, *, year_hint=None, fetch_details=True):
        state["calls"].append((title, artist, year_hint, fetch_details))
        return state["lookup"]

    monkeypatch.setattr(discogs, "has_token", lambda settings=None: True, raising=False)
    monkeypatch.setattr(discogs, "find", fake_find, raising=True)
    return state


def test_discogs_agreeing_year_makes_the_song_corroborated(session, fake_discogs):
    fake_discogs["lookup"] = _discogs(1975)
    song = _song(session)
    result = service.enrich_song(
        session, _collector(), song, cross_check_discogs=True
    )
    assert result["year"] == 1975
    assert song.year_status == "corroborated"
    sources = {item.source for item in song.evidence}
    assert {"musicbrainz", "discogs"} <= sources
    discogs_row = next(item for item in song.evidence if item.source == "discogs")
    assert discogs_row.proposed_year == 1975
    assert discogs_row.source_url == "https://www.discogs.com/release/123"
    # Discogs is asked with the known year as a hint and without a detail fetch.
    assert fake_discogs["calls"][0][2] == 1975
    assert fake_discogs["calls"][0][3] is False


def test_discogs_disagreeing_year_disputes_the_song(session, fake_discogs):
    fake_discogs["lookup"] = _discogs(1976)
    song = _song(session)
    service.enrich_song(session, _collector(), song, cross_check_discogs=True)
    assert song.year_status == "disputed"
    assert "Discogs year mismatch" in (song.status_note or "")
    assert song.year == 1975  # the MusicBrainz year stays provisional


def test_discogs_outvotes_a_lonely_wikidata_mismatch(session, fake_discogs):
    fake_discogs["lookup"] = _discogs(1975)
    comment = "Wikipedia lists the single as 1976"
    wd = FakeWikidata(
        dates=[WikidataDate(qid="Q1", year=1976, date="1976-01-01", url=None)]
    )
    song = _song(session)
    service.enrich_song(
        session, _collector(wikidata=wd), song, cross_check_discogs=True
    )
    assert song.year_status == "corroborated"
    assert "Discogs confirms 1975" in (song.status_note or "")


def test_discogs_crosscheck_can_be_switched_off(session, fake_discogs):
    fake_discogs["lookup"] = _discogs(1975)
    song = _song(session)
    service.enrich_song(session, _collector(), song, cross_check_discogs=False)
    assert song.year_status == "verified"
    assert fake_discogs["calls"] == []
    assert all(item.source != "discogs" for item in song.evidence)


def test_discogs_crosscheck_respects_the_setting(monkeypatch, session, fake_discogs):
    from slagersor import config

    config.reset_settings()
    monkeypatch.setenv("SLAGERSOR_DISCOGS_CROSSCHECK", "0")
    config.reset_settings()
    fake_discogs["lookup"] = _discogs(1975)
    song = _song(session)
    service.enrich_song(session, _collector(), song)
    assert song.year_status == "verified"
    assert fake_discogs["calls"] == []
    monkeypatch.delenv("SLAGERSOR_DISCOGS_CROSSCHECK", raising=False)
    config.reset_settings()


def test_discogs_lookup_prefers_the_matching_year(monkeypatch):
    class Client(discogs.DiscogsClient):
        def __init__(self):
            pass

        def search_releases(self, query, *, limit=5):
            return [
                {"id": 1, "title": "Queen - Bohemian Rhapsody", "year": "1991", "format": ["CD"]},
                {"id": 2, "title": "Queen - Bohemian Rhapsody", "year": "1975", "format": ['Vinyl', '7"']},
            ]

    client = Client()
    lookup = client.lookup("Bohemian Rhapsody", "Queen", year_hint=1975, fetch_details=False)
    assert lookup is not None
    assert lookup.release_id == 2
    assert lookup.year == 1975
    assert lookup.year_date() == "1975"
