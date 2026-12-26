from __future__ import annotations

import json
from pathlib import Path

import pytest
from sqlalchemy import select

from slagersor import databases, global_store
from slagersor.collector import charts, local_lists, service
from slagersor.db import session_scope
from slagersor.models import ChartEntry, ExternalTrack, Song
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


def _write_json(path: Path, items: list[dict]) -> Path:
    path.write_text(json.dumps(items, ensure_ascii=False), encoding="utf-8")
    return path


def _billboard_item(year: int, rank: int, artist: str, title: str) -> dict:
    return {
        "year": year,
        "rank": rank,
        "artist": artist,
        "title": title,
        "source": "billboard_year_end",
    }


def test_billboard_loader_allows_numeric_artist_names_and_merges_same_year_duplicates(
    tmp_path,
):
    path = _write_json(
        tmp_path / "billboard_top20_1959_2026.json",
        [
            _billboard_item(1959, 1, "Johnny Horton", "The Battle of New Orleans"),
            _billboard_item(1959, 3, "Johnny Horton", "The Battle of New Orleans"),
            _billboard_item(1999, 11, "702", "Where My Girls At?"),
            _billboard_item(1999, 5, "Artist", "1959"),  # numeric title is invalid
            _billboard_item("not-a-year", 1, "Artist", "Song"),
        ],
    )
    loaded = local_lists.load_billboard(path)
    report = loaded.report
    assert loaded.kind == "billboard"
    assert [row.external_key for row in loaded.rows] == [
        "billboard_year_end:1959:johnny horton:the battle of new orleans",
        "billboard_year_end:1999:702:where my girls at",
    ]
    # Duplicate rank 3 is dropped, rank 1 kept; the numeric artist is valid.
    assert loaded.rows[0].rank == 1
    assert loaded.rows[1].artist == "702"
    assert report["rows_read"] == 5
    assert report["valid_rows"] == 2
    assert report["invalid_rows"] == 2
    assert report["duplicates_removed"] == 1
    coverage = report["coverage"]
    source = coverage["sources"][charts.BILLBOARD_SOURCE]
    assert source["fetched_years"] == [1959, 1999]
    assert source["entry_count"] == 2
    assert 1960 in source["missing_years"]
    assert coverage["missing_years"] == [
        year for year in range(1959, 2027) if year not in {1959, 1999}
    ]


def test_de_loader_rejects_corrupted_album_scrape_and_accepts_valid_rows(tmp_path):
    corrupted = _write_json(
        tmp_path / "de_top20_1960_2026.json",
        [
            {"year": 1972, "rank": 1, "artist": "10", "title": "Pop Tops"},
            {"year": 1972, "rank": 2, "artist": "1", "title": "Tony Christie"},
            {"year": 1972, "rank": 3, "artist": "4", "title": "Daisy Door"},
            {"year": 1972, "rank": 4, "artist": "3", "title": "Middle of the Road"},
        ],
    )
    loaded = local_lists.load_de(corrupted)
    assert loaded.rows == []
    assert loaded.report["rejected"] is True
    assert "not a usable singles chart" in loaded.report["reason"]
    assert loaded.report["coverage"]["errors"]

    valid = _write_json(
        tmp_path / "de_valid.json",
        [
            {
                "year": 1990,
                "rank": 1,
                "artist": "Matthias Reim",
                "title": "Verdammt, ich lieb' dich",
                "source": "de_year_end",
            },
            {
                "year": 1990,
                "rank": 2,
                "artist": "123",
                "title": "Numeric artist is not valid for DE",
                "source": "de_year_end",
            },
            {
                "year": 1990,
                "rank": 3,
                "artist": "Peter Maffay",
                "title": "Weil es dich gibt",
                "source": "de_year_end",
            },
            {
                "year": 1990,
                "rank": 4,
                "artist": "Phil Collins",
                "title": "Something Happened on the Way to Heaven",
                "source": "de_year_end",
            },
            {
                "year": 1990,
                "rank": 5,
                "artist": "Snap!",
                "title": "The Power",
                "source": "de_year_end",
            },
        ],
    )
    loaded_valid = local_lists.load_de(valid, {"filename": "de_valid.json"})
    assert loaded_valid.rows
    assert len(loaded_valid.rows) == 4
    assert loaded_valid.report["valid_rows"] == 4
    assert loaded_valid.report["invalid_rows"] == 1
    assert loaded_valid.rows[0].chart_source == charts.DE_SOURCE
    assert loaded_valid.rows[0].rank == 1
    assert loaded_valid.rows[0].chart_rank == 1
    assert loaded_valid.rows[0].artist == "Matthias Reim"
    assert loaded_valid.report["rank_kind"] == "de_year_end"


def test_de_number_one_file_keeps_duration_order_and_real_year_end_rows(tmp_path):
    path = _write_json(
        tmp_path / "de_top20_1960_2026.json",
        [
            {
                "year": 1971,
                "rank": 1,
                "artist": "Danyel Gérard",
                "title": "Butterfly",
                "source": "de_year_end_old",
            },
            {
                "year": 1972,
                "rank": 1,
                "artist": "Tony Christie",
                "title": "(Is This the Way to) Amarillo",
                "source": "de_number_ones",
            },
            {
                "year": 1972,
                "rank": 2,
                "artist": "Middle of the Road",
                "title": "Sacramento",
                "source": "de_number_ones",
            },
            {
                "year": 1985,
                "rank": 8,
                "artist": "Paul Hardcastle",
                "title": "19",
                "source": "de_number_ones",
            },
        ],
    )
    loaded = local_lists.load_de(path, {"filename": path.name})
    report = loaded.report
    assert report["rejected"] is False
    assert report["rank_kind"] == "de_number_ones"
    assert report["valid_rows"] == 4
    assert report["invalid_rows"] == 0
    by_key = {(row.chart_year, row.title): row for row in loaded.rows}
    # Real year-end rows keep their official position.
    year_end = by_key[(1971, "Butterfly")]
    assert year_end.chart_source == charts.DE_SOURCE
    assert year_end.chart_rank == 1
    # Duration-ordered rows are not year-end ranks: place only in list order.
    duration = by_key[(1972, "(Is This the Way to) Amarillo")]
    assert duration.chart_source == charts.DE_NUMBER_ONES_SOURCE
    assert duration.chart_rank is None
    assert duration.rank == 1
    assert "weeks at number one" in duration.raw["rank_note"]
    # Numeric song titles are legitimate ("19", "90-60-111").
    assert by_key[(1985, "19")].chart_source == charts.DE_NUMBER_ONES_SOURCE
    coverage = report["coverage"]
    assert coverage["sources"][charts.DE_SOURCE]["fetched_years"] == [1971]
    assert coverage["sources"][charts.DE_NUMBER_ONES_SOURCE]["fetched_years"] == [1972, 1985]
    # Global missing years are the union of the covered years, not per-source gaps.
    assert 1971 not in coverage["missing_years"]
    assert 1972 not in coverage["missing_years"]
    assert 1960 in coverage["missing_years"]


def test_uk_loader_cleans_titles_skips_album_blocks_and_drops_malformed_rows(tmp_path):
    path = _write_json(
        tmp_path / "uk_top20_1960_2026.json",
        [
            {
                "year": 1960,
                "rank": 1,
                "artist": "Elvis Presley",
                "title": ' It\'s Now or Never " (#1)',
                "source": "uk_top10_ranked",
            },
            {
                "year": 1960,
                "rank": 2,
                "artist": "Elvis Presley",
                "title": "It's Now or Never ‡",
                "source": "uk_top10_ranked",
            },
            {
                "year": 1960,
                "rank": 18,
                "artist": "5",
                "title": "The Shadows",
                "source": "uk_top10_ranked",
            },
            {
                "year": 1970,
                "rank": 1,
                "artist": "Led Zeppelin",
                "title": "Whole Lotta Love",
                "source": "uk_year_end",
            },
            {
                "year": 2010,
                "rank": 1,
                "artist": "Adele",
                "title": "Rolling in the Deep ♦",
                "source": "uk_year_end",
            },
        ],
    )
    loaded = local_lists.load_uk(path)
    report = loaded.report
    assert loaded.kind == "uk"
    assert [row.title for row in loaded.rows] == ["It's Now or Never", "Rolling in the Deep"]
    assert loaded.rows[0].chart_source == charts.UK_TOP10_SOURCE
    assert loaded.rows[1].chart_source == charts.UK_YEAR_END_SOURCE
    assert loaded.rows[0].external_key.startswith("uk_top10_ranked:1960:")
    assert report["rows_read"] == 5
    assert report["valid_rows"] == 2
    assert report["invalid_rows"] == 2
    assert report["duplicates_removed"] == 1
    assert report["skipped_blocks"] == {"1970:uk_year_end": 1}
    coverage = report["coverage"]
    assert coverage["sources"][charts.UK_TOP10_SOURCE]["fetched_years"] == [1960]
    assert coverage["sources"][charts.UK_YEAR_END_SOURCE]["fetched_years"] == [2010]
    assert any("1970:uk_year_end" in error for error in coverage["errors"])
    assert any("skipped invalid rows: 2" in error for error in coverage["errors"])


def test_hungarian_loader_dedupes_conflicts_and_reports_missing_years(tmp_path):
    path = tmp_path / "hungarian.txt"
    path.write_text(
        "# comment\n"
        "1980;Első Együttes;Első dal\n"
        "1980; Első Együttes ; Első dal \n"
        "1981;Első Együttes;Első dal\n"
        "1990;Második Előadó;Második dal\n"
        "not a valid line\n"
        "1999;123;Szám cím\n",
        encoding="utf-8",
    )
    loaded = local_lists.load_hungarian(path)
    report = loaded.report
    assert loaded.kind == "hungarian"
    assert len(loaded.rows) == 3
    assert {row.chart_year for row in loaded.rows} == {1980, 1981, 1990}
    assert all(row.rank is None and row.chart_source == charts.HUNGARIAN_SOURCE for row in loaded.rows)
    assert report["rows_read"] == 6
    assert report["valid_rows"] == 3
    assert report["invalid_rows"] == 2
    assert report["duplicates_removed"] == 1
    assert report["conflicting_songs"] == 1
    conflict = report["conflicts"][0]
    assert conflict["years"] == [1980, 1981]
    assert conflict["artist"] == "Első Együttes"
    coverage = report["coverage"]
    source = coverage["sources"][charts.HUNGARIAN_SOURCE]
    assert source["fetched_years"] == [1980, 1981, 1990]
    assert 1960 in coverage["missing_years"]
    assert 1982 in coverage["missing_years"]
    assert 1980 not in coverage["missing_years"]


def test_local_file_resolution_and_kind_inference(tmp_path):
    path = _write_json(
        tmp_path / "billboard_example.json",
        [_billboard_item(1959, 1, "Johnny Horton", "The Battle of New Orleans")],
    )
    loaded = local_lists.load_local_file(path)
    assert loaded.kind == "billboard"
    assert len(loaded.rows) == 1

    with pytest.raises(ValueError):
        local_lists.resolve_local_file("unknown-file")
    with pytest.raises(ValueError):
        local_lists.infer_kind(tmp_path / "mystery.bin")


def _two_db_fixture(tmp_path: Path):
    """A local list file plus fake providers for cross-database cache tests."""
    path = tmp_path / "hungarian_cross_db.txt"
    path.write_text("1975;Queen;Bohemian Rhapsody\n", encoding="utf-8")
    deezer_detail = make_deezer_detail(
        track_id=701,
        title="Bohemian Rhapsody",
        artist="Queen",
        release_date="2002-01-01",
        duration_s=354,
        isrc="GBUM71029604",
        preview="https://preview.example/701.mp3",
        album="A Night At The Opera",
    )
    deezer = FakeDeezer(search_track_ids=[701], tracks={"701": deezer_detail})
    recording = mb_recording("rec-1", "Bohemian Rhapsody", "Queen", length_ms=354000)
    lookup = mb_lookup(
        "rec-1",
        "Bohemian Rhapsody",
        [mb_release(release_id="rel-1975", date="1975-10-31", release_group_id="rg-1975")],
    )
    return path, deezer, recording, lookup


def test_global_song_database_reuses_enrichment_across_databases(db_env, tmp_path):
    path, deezer, recording, lookup = _two_db_fixture(tmp_path)

    first_mb = FakeMusicBrainz(isrc_results=[recording], lookups={"rec-1": lookup})
    first_collector = FakeCollector(
        deezer=deezer, musicbrainz=first_mb, wikidata=FakeWikidata()
    )
    with session_scope() as session:
        result1 = local_lists.import_local_lists(
            session,
            first_collector,
            [path],
            genres=["rock"],
            enrich=True,
            database_name=global_store.current_database_label(),
        )
    assert result1["import"]["entries_created"] == 1
    assert result1["import"]["songs_created"] == 1
    assert result1["import"]["deezer_matched"] == 1
    assert result1["enrich"]["processed"] == 1
    assert result1["enrich"]["summary"].get("verified") == 1
    assert first_mb.calls == [("isrc", "GBUM71029604"), ("lookup", "rec-1")]

    with session_scope() as session:
        first_song = session.scalar(select(Song))
        assert first_song is not None
        assert first_song.year_status == "verified"
        assert first_song.year == 1975
        assert first_song.mb_recording_id == "rec-1"
        assert session.scalar(select(ChartEntry).where(ChartEntry.song_id == first_song.id))
    stats = global_store.stats()
    assert stats["total_songs"] == 1
    assert stats["enriched_songs"] == 1
    assert stats["songs_with_deezer"] == 1
    assert stats["statuses"].get("verified") == 1

    # Switch to a second catalog and import the same list. The cached global
    # record is applied locally; no Deezer/MusicBrainz calls are repeated.
    databases.activate_database("second")
    assert global_store.current_database_label() == "second"
    second_mb = FakeMusicBrainz(
        isrc_results=[recording], lookups={"rec-1": lookup}
    )
    class CountingDeezer(FakeDeezer):
        def __init__(self):
            super().__init__(search_track_ids=[701], tracks={"701": deezer.tracks["701"]})
            self.search_calls: list[str] = []

        def search_tracks(self, query, *, limit=25, index=0):
            self.search_calls.append(query)
            return super().search_tracks(query, limit=limit, index=index)

    second_deezer = CountingDeezer()
    second_collector = FakeCollector(
        deezer=second_deezer, musicbrainz=second_mb, wikidata=FakeWikidata()
    )
    with session_scope() as session:
        result2 = local_lists.import_local_lists(
            session,
            second_collector,
            [path],
            genres=["rock"],
            enrich=True,
            database_name=global_store.current_database_label(),
        )
        assert result2["import"]["entries_created"] == 1
        assert result2["import"]["songs_created"] == 1
        # Cached Deezer metadata reuses the track id, but never a signed
        # preview URL (those expire); enrichment starts from the global cache
        # without repeating the MusicBrainz/Deezer search.
        assert result2["import"]["global_cache_hits"] >= 1
        assert result2["enrich"]["processed"] == 1
        assert result2["enrich"]["summary"].get("verified") == 1
        second_song = session.scalar(select(Song))
        assert second_song is not None
        assert second_song.year_status == "verified"
        assert second_song.year == 1975
        assert second_song.mb_recording_id == "rec-1"
        assert second_song.preferred_track is not None
        assert second_song.preferred_track.external_id == "701"
        # Preview links are short-lived signed URLs: the cached global record
        # carries the Deezer track id but no reusable preview URL.
        assert second_song.preferred_track.preview_url is None
        assert any(ev.source == "musicbrainz" for ev in second_song.evidence)
        assert len(session.scalars(select(ExternalTrack)).all()) == 1
        report = global_store.check_database(
            session, database="second", record_check=False
        )
        assert report["local_songs"] == 1
        assert report["matched_global"] == 1
        assert report["missing_from_global"] == 0
        assert report["local_duplicate_groups"] == 0
        assert report["global_enriched_matches"] == 1
        assert report["chart_sources"] == {"hungarian_song_list": 1}
    assert second_mb.calls == []
    assert second_deezer.search_calls == []

    # Global sync still sees the second database as a registered source.
    stats2 = global_store.stats()
    assert stats2["total_songs"] == 1
    assert stats2["enriched_songs"] == 1
    assert {item["database"] for item in stats2["sources"]} >= {"test", "second"}


def test_global_record_infers_checked_for_existing_enriched_songs(db_env):
    from slagersor.models import YearEvidence

    with session_scope() as session:
        song = Song(
            title="Legacy Verified",
            artist="Legacy Artist",
            year=1980,
            year_status="verified",
            year_locked=False,
            scope="intl",
            active=True,
        )
        session.add(song)
        session.flush()
        session.add(
            YearEvidence(
                song_id=song.id,
                source="musicbrainz",
                external_id="rec-legacy",
                proposed_year=1980,
                proposed_date="1980-05-01",
                detail="legacy analysis",
            )
        )
        session.flush()
        # Simulate a pre-existing local catalog where enrichment already ran:
        # global sync must infer checked=True instead of queueing a re-check.
        result = global_store.record_many_songs(
            session, [song], database="legacy"
        )
        assert result == {"recorded": 1, "failed": 0, "database": "legacy"}
        stats = global_store.stats()
        assert stats["total_songs"] == 1
        assert stats["enriched_songs"] == 1
        assert stats["statuses"].get("verified") == 1
        # Default record_song also keeps a chart import placeholder unchecked.
        placeholder = Song(
            title="Fresh Placeholder",
            artist="Nobody",
            year_status="unverified",
            year_locked=False,
            scope="hu",
            active=True,
        )
        session.add(placeholder)
        session.flush()
        global_store.record_song(session, placeholder, database="legacy")
        stats2 = global_store.stats()
        assert stats2["total_songs"] == 2
        assert stats2["enriched_songs"] == 1
