from __future__ import annotations

from dataclasses import replace

from sqlalchemy import select

from slagersor.collector import chart_import, charts, service
from slagersor.db import session_scope
from slagersor.models import ChartEntry, ExternalTrack, Song
from tests.conftest import FakeCollector, FakeDeezer, make_deezer_detail


def chart_row(**overrides):
    defaults = {
        "chart_source": charts.SLAGERLISTAK_SOURCE,
        "chart_name": "Rádiós Top 100 - hallgatottsági adatok alapján - 2004",
        "chart_year": 2004,
        "artist": "Queen",
        "title": "Bohemian Rhapsody",
        "external_key": "slagerlistak_radio:2004:1",
        "rank": 1,
        "placement_label": "1.",
        "weeks_on_chart": 52,
        "peak_rank": 1,
        "source_url": "https://slagerlistak.hu/archivum/eves-osszesitett-slagerlistak/radios/2004",
        "raw": {"label": "EMI"},
        "chart_rank": 1,
    }
    defaults.update(overrides)
    return charts.ChartRow(**defaults)


def test_import_chart_row_matches_deezer_and_is_idempotent(db_env):
    deezer = FakeDeezer(
        search_track_ids=[201],
        tracks={
            "201": make_deezer_detail(
                track_id=201,
                title="Bohemian Rhapsody",
                artist="Queen",
                release_date="1975-10-31",
                preview="https://preview.example/201.mp3",
                album="A Night At The Opera",
            )
        },
    )
    collector = FakeCollector(deezer=deezer)
    row = chart_row()
    with session_scope() as session:
        stats = chart_import.import_chart_rows(
            session, collector, [row], scope="hu", genres=["pop"]
        )
        assert stats["entries_created"] == 1
        assert stats["entries_updated"] == 0
        assert stats["songs_created"] == 1
        assert stats["deezer_matched"] == 1
        assert stats["unmatched_entries"] == 0
        assert stats["warnings"] == []

        song = session.scalar(select(Song))
        assert song is not None
        assert song.title == "Bohemian Rhapsody"
        assert song.artist == "Queen"
        assert song.scope == "hu"
        # The chart year is source evidence, not a gameplay year.
        assert song.year == 1975
        assert song.year != row.chart_year
        assert song.year_status == "unverified"
        assert [genre.slug for genre in song.genres] == ["pop"]
        track = song.preferred_track
        assert track is not None
        assert track.external_id == "201"
        assert track.preview_url == "https://preview.example/201.mp3"
        assert track.discovered_via == "chart:slagerlistak_radio:2004"
        assert any(
            item.source == "deezer_hint" and item.external_id == "201"
            for item in song.evidence
        )
        entry = session.scalar(select(ChartEntry))
        assert entry is not None
        assert entry.song_id == song.id
        assert entry.chart_source == charts.SLAGERLISTAK_SOURCE
        assert entry.chart_year == 2004
        assert entry.rank == 1
        assert entry.placement_label == "1."
        assert entry.weeks_on_chart == 52
        assert entry.peak_rank == 1
        assert entry.external_key == row.external_key
        assert entry.raw == {"label": "EMI", "list_position": 1}
        song_id, entry_id = song.id, entry.id

    # Re-import updates the same entry in place and does not duplicate the song/track.
    updated_row = replace(
        row, rank=2, chart_rank=2, weeks_on_chart=50, raw={"label": "EMI"}
    )
    with session_scope() as session:
        stats2 = chart_import.import_chart_rows(
            session, collector, [updated_row], scope="hu", genres=["pop"]
        )
        assert stats2["entries_created"] == 0
        assert stats2["entries_updated"] == 1
        assert stats2["songs_created"] == 0
        assert stats2["deezer_matched"] == 0
        songs = session.scalars(select(Song)).all()
        assert len(songs) == 1 and songs[0].id == song_id
        tracks = session.scalars(select(ExternalTrack)).all()
        assert len(tracks) == 1
        entry = session.scalar(select(ChartEntry))
        assert entry is not None and entry.id == entry_id
        assert entry.rank == 2 and entry.weeks_on_chart == 50


def test_import_chart_placeholder_and_retry_missing_match(db_env):
    deezer = FakeDeezer()
    collector = FakeCollector(deezer=deezer)
    row = chart_row(
        artist="Ismeretlen Együttes",
        title="Elveszett dal",
        external_key="slagerlistak_radio:2004:99",
    )
    with session_scope() as session:
        stats = chart_import.import_chart_rows(session, collector, [row], genres=["rock"])
        assert stats["entries_created"] == 1
        assert stats["songs_created"] == 1
        assert stats["deezer_matched"] == 0
        assert stats["unmatched_entries"] == 1
        song = session.scalar(select(Song))
        assert song is not None
        assert song.title == "Elveszett dal"
        assert song.year is None
        assert song.year_status == "unverified"
        assert song.external_tracks == []
        assert not song.playable
        assert [genre.slug for genre in song.genres] == ["rock"]
        entry = session.scalar(select(ChartEntry))
        assert entry is not None and entry.song_id == song.id
        song_id, entry_id = song.id, entry.id

    # Retry disabled: still idempotent and no network search.
    with session_scope() as session:
        stats2 = chart_import.import_chart_rows(
            session, collector, [row], genres=["rock"], retry_missing=False
        )
        assert stats2["entries_created"] == 0
        assert stats2["entries_updated"] == 1
        assert stats2["songs_created"] == 0
        assert stats2["tracks_added"] == 0
        assert len(session.scalars(select(Song)).all()) == 1
        assert len(session.scalars(select(ChartEntry)).all()) == 1

    # Now Deezer has the track: retry attaches it to the same placeholder song.
    deezer.search_track_ids = [301]
    deezer.tracks["301"] = make_deezer_detail(
        track_id=301,
        title="Elveszett dal",
        artist="Ismeretlen Együttes",
        release_date="2004-04-01",
        preview="https://preview.example/301.mp3",
    )
    with session_scope() as session:
        stats3 = chart_import.import_chart_rows(
            session, collector, [row], genres=["rock"], retry_missing=True
        )
        assert stats3["entries_created"] == 0
        assert stats3["entries_updated"] == 1
        assert stats3["songs_created"] == 0
        assert stats3["tracks_added"] == 1
        assert stats3["deezer_matched"] == 1
        assert stats3["unmatched_entries"] == 0
        songs = session.scalars(select(Song)).all()
        assert len(songs) == 1 and songs[0].id == song_id
        assert songs[0].preferred_track is not None
        assert songs[0].preferred_track.external_id == "301"
        assert songs[0].year_status == "unverified"
        entries = session.scalars(select(ChartEntry)).all()
        assert len(entries) == 1 and entries[0].id == entry_id
        assert entries[0].song_id == song_id


def test_chart_entry_survives_mb_evidence_and_recompute(db_env):
    deezer = FakeDeezer(
        search_track_ids=[401],
        tracks={
            "401": make_deezer_detail(
                track_id=401,
                title="Dal",
                artist="Előadó",
                release_date="1975-01-01",
                preview="https://preview.example/401.mp3",
            )
        },
    )
    row = chart_row(
        artist="Előadó",
        title="Dal",
        external_key="tancdalfesztival:1975:1",
        chart_source=charts.TANCDAL_SOURCE,
        chart_name="Táncdalfesztivál ’75",
        chart_year=1975,
        rank=1,
        placement_label="1.",
        weeks_on_chart=None,
        peak_rank=None,
    )
    with session_scope() as session:
        chart_import.import_chart_rows(
            session, FakeCollector(deezer=deezer), [row], genres=["pop"]
        )
        song = session.scalar(select(Song))
        assert song is not None
        service.upsert_evidence(
            session,
            song.id,
            source="musicbrainz",
            external_id="mb-1",
            proposed_year=1975,
            proposed_date="1975-01-01",
            match_score=0.99,
        )
        service.upsert_evidence(
            session,
            song.id,
            source="wikidata",
            external_id="Q1@1975-01-01",
            proposed_year=1975,
            proposed_date="1975-01-01",
        )
        service.recompute_song_status(session, song)
        assert song.year_status == "corroborated"
        session.flush()
        entry = session.scalar(select(ChartEntry))
        assert entry is not None
        assert entry.chart_source == charts.TANCDAL_SOURCE
        assert entry.chart_year == 1975
        assert len(song.chart_entries) == 1


def test_import_merges_duplicate_into_existing_song(db_env):
    deezer = FakeDeezer(
        search_track_ids=[501],
        tracks={
            "501": make_deezer_detail(
                track_id=501,
                title="Közös dal",
                artist="Közös előadó",
                release_date="2000-01-01",
                preview="https://preview.example/501.mp3",
            )
        },
    )
    with session_scope() as session:
        existing_info = make_deezer_detail(
            track_id=500,
            title="Közös dal",
            artist="Közös előadó",
            duration_s=354,
            release_date="2000-01-01",
            preview="https://preview.example/500.mp3",
        )
        result, existing = service.ingest_deezer_track(
            session, existing_info, scope="hu", genres=["pop"], discovered_via="test"
        )
        assert result == "added_song"
        existing_id = existing.id
    row = chart_row(
        artist="Közös előadó",
        title="Közös dal",
        external_key="slagerlistak_radio:2004:5",
    )
    with session_scope() as session:
        stats = chart_import.import_chart_rows(
            session, FakeCollector(deezer=deezer), [row], genres=["pop"]
        )
        assert stats["songs_created"] == 0
        assert stats["tracks_added"] == 1
        songs = session.scalars(select(Song)).all()
        assert len(songs) == 1 and songs[0].id == existing_id
        assert len(songs[0].external_tracks) == 2
        entry = session.scalar(select(ChartEntry))
        assert entry is not None and entry.song_id == existing_id


def test_find_deezer_match_scores_search_stubs_before_fetching_track(db_env):
    class StubDeezer(FakeDeezer):
        def __init__(self):
            super().__init__(
                tracks={
                    "201": make_deezer_detail(
                        track_id=201,
                        title="Bohemian Rhapsody",
                        artist="Queen",
                        release_date="1975-10-31",
                        preview="https://preview.example/201.mp3",
                        album="A Night At The Opera",
                    ),
                    "202": make_deezer_detail(
                        track_id=202,
                        title="Bohemian Rhapsody",
                        artist="Cover Band",
                    ),
                    "203": make_deezer_detail(
                        track_id=203,
                        title="Unrelated Song",
                        artist="Queen",
                    ),
                }
            )
            self.track_calls: list[str] = []

        def search_tracks(self, query: str, *, limit: int = 25, index: int = 0):
            return [
                {"id": 202, "title": "Bohemian Rhapsody", "artist": {"name": "Cover Band"}},
                {"id": 203, "title": "Unrelated Song", "artist": {"name": "Queen"}},
                {
                    "id": 201,
                    "title": "Bohemian Rhapsody",
                    "artist": {"name": "Queen"},
                    "duration": 354,
                },
            ]

        def track(self, track_id, *, refresh: bool = False):
            self.track_calls.append(str(track_id))
            return super().track(track_id, refresh=refresh)

    deezer = StubDeezer()
    info, warning = chart_import.find_deezer_match(
        FakeCollector(deezer=deezer), chart_row()
    )
    assert warning is None
    assert info is not None
    assert info["deezer_id"] == "201" or info["deezer_id"] == 201
    assert deezer.track_calls == ["201"]


def test_import_duration_order_entry_has_no_rank_but_keeps_list_position(db_env):
    deezer = FakeDeezer(
        search_track_ids=[301],
        tracks={
            "301": make_deezer_detail(
                track_id=301, title="Sacramento", artist="Middle of the Road"
            )
        },
    )
    row = chart_row(
        chart_source=charts.DE_NUMBER_ONES_SOURCE,
        chart_name="German number-one hits by chart duration",
        chart_year=1972,
        artist="Middle of the Road",
        title="Sacramento",
        external_key="de_number_ones:1972:middle of the road:sacramento",
        rank=2,
        placement_label="2.",
        chart_rank=None,
        weeks_on_chart=None,
        peak_rank=None,
        raw={"rank_note": "ordered by weeks at number one"},
    )
    with session_scope() as session:
        stats = chart_import.import_chart_rows(
            session, FakeCollector(deezer=deezer), [row], scope="intl"
        )
        assert stats["entries_created"] == 1
        entry = session.scalar(select(ChartEntry))
        assert entry is not None
        assert entry.chart_source == charts.DE_NUMBER_ONES_SOURCE
        assert entry.rank is None
        assert entry.raw["list_position"] == 2
        assert entry.raw["rank_note"].startswith("ordered by weeks")

    ranked = chart_row(chart_rank=7, rank=7, external_key="billboard_year_end:1975:queen:bohemian rhapsody")
    ranked = replace(ranked, chart_source=charts.BILLBOARD_SOURCE, chart_year=1975)
    with session_scope() as session:
        chart_import.import_chart_rows(
            session, FakeCollector(deezer=deezer), [ranked], scope="intl"
        )
        entry = session.scalar(
            select(ChartEntry).where(ChartEntry.chart_source == charts.BILLBOARD_SOURCE)
        )
        assert entry is not None
        assert entry.rank == 7
        assert entry.placement_label == "7."


def test_find_deezer_match_uses_fallback_queries_and_requires_preview(db_env):
    tracks = {
        "301": make_deezer_detail(
            track_id=301, title="Night Fever (From \"Saturday Night Fever\" Soundtrack)", artist="Bee Gees"
        ),
        "302": make_deezer_detail(track_id=302, title="Night Fever", artist="Karaoke Band", preview=None),
    }

    class StagedDeezer(FakeDeezer):
        def __init__(self):
            super().__init__(tracks=tracks)
            self.queries = []

        def search_tracks(self, query, *, limit=25, index=0):
            self.queries.append(query)
            # The chart credit differs from Deezer's credit: only the
            # title-only round finds the real track.
            if query.strip().lower() in {"the bee gees night fever!", "bee gees night fever"}:
                return []
            if query.strip().lower() == "night fever":
                return [
                    {"id": 302, "title": "Night Fever", "artist": {"name": "Karaoke Band"}, "preview": ""},
                    {"id": 301, "title": "Night Fever (From \"Saturday Night Fever\" Soundtrack)", "artist": {"name": "Bee Gees"}, "preview": "x"},
                ]
            return []

    row = chart_row(artist="The Bee Gees", title="Night Fever!")
    deezer = StagedDeezer()
    info, warning = chart_import.find_deezer_match(FakeCollector(deezer=deezer), row)
    assert warning is None
    assert deezer.queries[0] == "The Bee Gees Night Fever!"
    assert "Night Fever" in deezer.queries
    assert info is not None
    assert info["deezer_id"] in ("301", 301)
    assert info["match_method"] in ("clean", "loose", "title only")


def test_find_deezer_match_survives_provider_errors(db_env):
    class BrokenDeezer(FakeDeezer):
        def search_tracks(self, query, *, limit=25, index=0):
            raise RuntimeError("deezer down")

    info, warning = chart_import.find_deezer_match(
        FakeCollector(deezer=BrokenDeezer()), chart_row()
    )
    assert info is None
    assert warning and "Deezer search failed" in warning


def test_search_scores_combined_credits(db_env):
    from slagersor.collector.normalization import artist_similarity, clean_for_search, title_similarity

    assert artist_similarity("Patti Austin and James Ingram", ["Patti Austin"]) >= 0.95
    assert artist_similarity("Beyoncé & Shakira", ["Beyoncé"]) >= 0.95
    assert artist_similarity("Azahriah & DESH", ["Azahriah"]) >= 0.95
    assert artist_similarity("No Angels", ["Eurythmics"]) < 0.5
    assert title_similarity("Night Fever", 'Night Fever (From "Saturday Night Fever" Soundtrack)') >= 0.9
    assert title_similarity("Some Song", "Some Song (Live)") >= 0.9
    assert clean_for_search("(Sittin’ On) The Dock Of The Bay!") == "The Dock Of The Bay"
