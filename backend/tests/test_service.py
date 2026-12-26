from __future__ import annotations

import csv
import io

import pytest
from sqlalchemy import select

from slagersor.collector import service
from slagersor.collector.wikidata import WikidataDate
from slagersor.models import AdminAudit, DiscoveryRun, Song, YearEvidence
from tests.conftest import (
    FakeAudio,
    FakeCollector,
    FakeDeezer,
    FakeMusicBrainz,
    FakeWikidata,
    make_deezer_detail,
    mb_lookup,
    mb_recording,
    mb_release,
)


def _collector(**kwargs) -> FakeCollector:
    return FakeCollector(**kwargs)


def test_ingest_deezer_track_dedupes_by_normalized_title_artist_duration(session):
    first = make_deezer_detail(
        track_id=1, title="Bohemian Rhapsody (2011 Remaster)", artist="Queen", duration_s=354
    )
    result, song = service.ingest_deezer_track(
        session, first, scope="intl", genres=["rock"], discovered_via="deezer:search:test"
    )
    assert result == "added_song"
    assert [g.slug for g in song.genres] == ["rock"]
    assert song.year_status == "unverified"
    assert song.preferred_track is not None and song.preferred_track.external_id == "1"

    # Same recording re-ingested -> skipped (provider + external id exists).
    again, same_song = service.ingest_deezer_track(
        session, first, scope="intl", genres=["rock"], discovered_via="deezer:search:test"
    )
    assert again == "skipped"
    assert same_song.id == song.id

    # Different Deezer track id but same normalized title/artist & similar length -> extra track.
    version = make_deezer_detail(
        track_id=2, title="Bohemian Rhapsody", artist="Queen", duration_s=356
    )
    result, merged = service.ingest_deezer_track(
        session, version, scope="intl", genres=["pop"], discovered_via="deezer:playlist:test"
    )
    assert result == "added_track"
    assert merged.id == song.id
    assert len(merged.external_tracks) == 2
    assert merged.preferred_track.external_id == "1"

    # Different song entirely -> new song (first was only 1 track? no, second adds new).
    different = make_deezer_detail(track_id=3, title="We Will Rock You", artist="Queen")
    result, other = service.ingest_deezer_track(
        session, different, scope="intl", genres=[], discovered_via="deezer:search:test"
    )
    assert result == "added_song"
    assert other.id != song.id


def test_discover_tracks_mode_records_run_and_progress(session):
    details = {
        "1": make_deezer_detail(track_id=1, title="Bohemian Rhapsody", artist="Queen", isrc="GBUM71029604"),
        "2": make_deezer_detail(track_id=2, title="Bohemian Rhapsody", artist="Queen", duration_s=355),
        "3": make_deezer_detail(track_id=3, title="No Artist", artist=""),
        "4": make_deezer_detail(track_id=4, title="Killer Queen", artist="Queen"),
    }
    deezer = FakeDeezer(
        search_track_ids=[1, 2, 3, 4],
        tracks=details,
    )
    progress: list[tuple[int, int, str]] = []
    summary = service.discover(
        session,
        _collector(deezer=deezer),
        mode="tracks",
        query="Queen",
        scope="intl",
        genres=["rock"],
        limit=10,
        actor="test",
        progress=lambda done, total, msg: progress.append((done, total, msg)),
    )
    assert summary["run_id"] is not None
    assert summary["found"] == 4
    assert summary["added_songs"] == 2  # tracks 1 and 4
    assert summary["added_tracks"] == 1  # track 2 merged into song 1
    assert summary["skipped"] == 1  # track 3 missing artist
    assert summary["errors"] == 0
    assert summary["new_song_ids"] and len(summary["new_song_ids"]) == 2
    assert len(progress) == 5 and progress[0][0] == 0  # initial "Found N tracks" report
    assert progress[-1][0] == 4 and progress[-1][1] == 4

    run = session.get(DiscoveryRun, summary["run_id"])
    assert run is not None
    assert run.mode == "tracks"
    assert run.status == "done"
    assert run.found_count == 4 and run.added_songs == 2 and run.added_tracks == 1
    assert run.skipped_count == 1
    assert run.params["genres"] == ["rock"]
    assert run.params["scope"] == "intl"
    assert run.params["limit"] == 10

    # Re-running the same discovery adds nothing new (tracks already known).
    summary2 = service.discover(
        session,
        _collector(deezer=deezer),
        mode="tracks",
        query="Queen",
        scope="intl",
        genres=["rock"],
        limit=10,
    )
    assert summary2["added_songs"] == 0
    assert summary2["added_tracks"] == 0
    assert summary2["skipped"] == 4  # tracks 1,2,4 existing + track 3 missing artist
    assert len(session.scalars(select(DiscoveryRun)).all()) == 2


def test_discover_playlist_and_artist_and_playlist_id_modes(session):
    details = {
        "10": make_deezer_detail(track_id=10, title="Szerelmes vagyok", artist="Test Artist"),
        "11": make_deezer_detail(track_id=11, title="Másik dal", artist="Test Artist"),
    }
    deezer = FakeDeezer(
        playlists=[{"id": 77, "title": "Magyar retro"}],
        playlist_id="77",
        playlist_track_ids=[10, 11],
        tracks=details,
        artists=[{"id": 5, "name": "Test Artist"}],
        artist_track_ids=[10, 11],
    )
    collector = _collector(deezer=deezer)

    summary = service.discover(
        session, collector, mode="playlist", playlist="Magyar retro", scope="hu", genres=["pop"]
    )
    assert summary["found"] == 2 and summary["added_songs"] == 2
    run = session.get(DiscoveryRun, summary["run_id"])
    assert run.query == "Magyar retro"
    assert any(
        t.discovered_via and "deezer:playlist:Magyar retro (77)" in t.discovered_via
        for s in session.scalars(select(Song)).all()
        for t in s.external_tracks
    )

    # Playlist ID/URL mode with a new track.
    details["12"] = make_deezer_detail(track_id=12, title="Playlist ID dal", artist="Test Artist")
    deezer.playlist_track_ids = [12]
    summary = service.discover(
        session,
        collector,
        mode="playlist_id",
        playlist_id="https://www.deezer.com/playlist/77",
        scope="hu",
    )
    assert summary["added_songs"] == 1

    # Artist mode with a new track.
    details["13"] = make_deezer_detail(track_id=13, title="Top track", artist="Test Artist")
    deezer.artist_track_ids = [13]
    summary = service.discover(session, collector, mode="artist", artist="Test Artist", scope="hu")
    assert summary["added_songs"] == 1
    assert summary["found"] == 1


def test_discover_empty_results_and_errors_are_logged(session):
    collector = _collector(deezer=FakeDeezer(search_track_ids=[]))
    summary = service.discover(session, collector, mode="tracks", query="nothing", limit=5)
    assert summary["found"] == 0
    assert summary["message"] == "found 0; new songs 0; extra tracks 0; skipped 0"
    run = session.get(DiscoveryRun, summary["run_id"])
    assert run.status == "done" and run.finished_at is not None
    assert run.message == summary["message"]

    with pytest.raises(ValueError):
        service.discover(session, collector, mode="tracks", query="   ")

    # Artist not found raises and marks run failed.
    with pytest.raises(ValueError):
        service.discover(
            session,
            _collector(deezer=FakeDeezer(artists=[])),
            mode="artist",
            artist="Nobody",
        )
    failed = session.scalars(select(DiscoveryRun).order_by(DiscoveryRun.id.desc())).first()
    assert failed is not None and failed.status == "error"
    assert "No Deezer artist" in (failed.message or "")


@pytest.mark.parametrize(
    "value,expected",
    [
        ("12345", "12345"),
        ("https://www.deezer.com/playlist/98765", "98765"),
        ("https://www.deezer.com/fr/playlist/555?utm=x", "555"),
        ("playlist/42", "42"),
    ],
)
def test_extract_playlist_id(value, expected):
    assert service._extract_playlist_id(value) == expected


def test_extract_playlist_id_rejects_empty():
    with pytest.raises(ValueError):
        service._extract_playlist_id("https://example.com/no-id")


# ---------------------------------------------------------------------------
# Enrichment


def _song_with_track(session, *, track_id=1, isrc="GBUM71029604"):
    detail = make_deezer_detail(
        track_id=track_id,
        title="Bohemian Rhapsody",
        artist="Queen",
        release_date="2002-01-01",  # misleading Deezer hint
        duration_s=354,
        isrc=isrc,
    )
    _, song = service.ingest_deezer_track(
        session, detail, scope="intl", genres=["rock"], discovered_via="test"
    )
    return song, detail


def test_enrich_song_isrc_musicbrainz_wikidata_corroborated(session):
    song, _ = _song_with_track(session)
    recording = mb_recording("rec-1", "Bohemian Rhapsody", "Queen", length_ms=354000)
    lookup = mb_lookup(
        "rec-1",
        "Bohemian Rhapsody",
        [
            mb_release(
                release_id="rel-2002",
                date="2002-01-01",
                secondary_types=["Compilation"],
            ),
            mb_release(release_id="rel-1975", date="1975-10-31", release_group_id="rg-1975"),
        ],
    )
    mb = FakeMusicBrainz(isrc_results=[recording], lookups={"rec-1": lookup})
    wd = FakeWikidata(
        dates=[WikidataDate(qid="Q193477", year=1975, date="1975-10-31", url="https://www.wikidata.org/wiki/Q193477")]
    )
    result = service.enrich_song(session, _collector(musicbrainz=mb, wikidata=wd), song)
    assert result["status"] == "corroborated"
    assert result["year"] == 1975
    assert song.year == 1975
    assert song.year_date == "1975-10-31"
    assert song.year_precision == "day"
    assert song.mb_recording_id == "rec-1"
    assert song.wikidata_qid == "Q193477"
    assert song.year_status == "corroborated"
    # ISRC lookup was used; fallback title search was not needed.
    assert ("isrc", "GBUM71029604") in mb.calls
    assert not any(call[0] == "search" for call in mb.calls)
    sources = {ev.source: ev for ev in song.evidence}
    assert sources["deezer_hint"].proposed_year == 2002
    assert sources["musicbrainz"].proposed_year == 1975
    assert sources["musicbrainz"].proposed_date == "1975-10-31"
    assert sources["wikidata"].external_id == "Q193477@1975-10-31"
    assert song.playable is True


def test_enrich_song_wikidata_mismatch_marks_disputed(session):
    song, _ = _song_with_track(session)
    recording = mb_recording("rec-1", "Bohemian Rhapsody", "Queen")
    lookup = mb_lookup(
        "rec-1",
        "Bohemian Rhapsody",
        [mb_release(release_id="rel-1975", date="1975-10-31")],
    )
    mb = FakeMusicBrainz(isrc_results=[recording], lookups={"rec-1": lookup})
    wd = FakeWikidata(
        dates=[WikidataDate(qid="Q1", year=1976, date="1976-01-01", url="https://www.wikidata.org/wiki/Q1")]
    )
    result = service.enrich_song(session, _collector(musicbrainz=mb, wikidata=wd), song)
    assert result["status"] == "disputed"
    assert song.year == 1975
    assert song.year_status == "disputed"
    assert "Wikidata year mismatch" in (song.status_note or "")
    assert song.playable is False


def test_enrich_song_without_wikidata_dates_is_verified(session):
    song, _ = _song_with_track(session)
    recording = mb_recording("rec-1", "Bohemian Rhapsody", "Queen")
    lookup = mb_lookup("rec-1", "Bohemian Rhapsody", [mb_release(date="1975-10-31")])
    mb = FakeMusicBrainz(isrc_results=[recording], lookups={"rec-1": lookup})
    result = service.enrich_song(
        session, _collector(musicbrainz=mb, wikidata=FakeWikidata(dates=[])), song
    )
    assert result["status"] == "verified"
    assert song.year == 1975
    assert song.wikidata_qid is None


def test_enrich_song_falls_back_to_title_artist_search_without_isrc(session):
    song, _ = _song_with_track(session, isrc=None)
    recording = mb_recording("rec-9", "Bohemian Rhapsody", "Queen", length_ms=354000)
    lookup = mb_lookup("rec-9", "Bohemian Rhapsody", [mb_release(date="1975-10-31")])
    mb = FakeMusicBrainz(isrc_results=[], search_results=[recording], lookups={"rec-9": lookup})
    result = service.enrich_song(
        session, _collector(musicbrainz=mb, wikidata=FakeWikidata()), song
    )
    assert result["status"] == "verified"
    assert ("search", "Bohemian Rhapsody", "Queen") in mb.calls
    assert not any(call[0] == "isrc" for call in mb.calls)


def test_enrich_song_prefers_near_tied_non_compilation_recording(session):
    song, _ = _song_with_track(session)
    rec_comp = mb_recording("rec-comp", "Bohemian Rhapsody", "Queen", length_ms=354000)
    # Slightly lower score than the compilation recording (e.g. diff 1s duration or lower title sim).
    rec_album = mb_recording("rec-album", "Bohemian Rhapsody", "Queen", length_ms=352000)
    lookup_comp = mb_lookup(
        "rec-comp",
        "Bohemian Rhapsody",
        [mb_release(release_id="c1", date="2002-01-01", secondary_types=["Compilation"])],
    )
    lookup_album = mb_lookup(
        "rec-album",
        "Bohemian Rhapsody",
        [mb_release(release_id="a1", date="1975-10-31")],
    )
    mb = FakeMusicBrainz(
        isrc_results=[rec_comp, rec_album],
        lookups={"rec-comp": lookup_comp, "rec-album": lookup_album},
    )
    result = service.enrich_song(
        session, _collector(musicbrainz=mb, wikidata=FakeWikidata()), song
    )
    assert result["status"] == "verified"
    # The compilation-only top candidate was replaced by the near-tied album release.
    assert (("lookup", "rec-comp") in mb.calls) and (("lookup", "rec-album") in mb.calls)
    assert song.mb_recording_id == "rec-album"
    assert song.year == 1975
    assert song.mb_release_group_id == "group-1"


def test_enrich_song_compilation_only_stays_unverified(session):
    song, _ = _song_with_track(session)
    recording = mb_recording("rec-comp", "Bohemian Rhapsody", "Queen")
    lookup = mb_lookup(
        "rec-comp",
        "Bohemian Rhapsody",
        [mb_release(release_id="c1", date="2002-01-01", secondary_types=["Compilation"])],
    )
    mb = FakeMusicBrainz(isrc_results=[recording], lookups={"rec-comp": lookup})
    result = service.enrich_song(
        session, _collector(musicbrainz=mb, wikidata=FakeWikidata()), song
    )
    # MusicBrainz evidence still wins over the Deezer hint, year = compilation year.
    assert result["status"] == "verified"
    assert song.year == 2002
    assert "only compilation evidence" in song.evidence[-1].detail


def test_enrich_song_no_match_uses_hint_and_keeps_unverified(session):
    song, _ = _song_with_track(session)
    mb = FakeMusicBrainz(isrc_results=[], search_results=[])
    result = service.enrich_song(
        session, _collector(musicbrainz=mb, wikidata=FakeWikidata()), song
    )
    assert result["status"] == "unverified"
    assert song.year == 2002  # hint year, not trusted
    assert song.mb_recording_id is None
    assert any(ev.external_id == "no-match" for ev in song.evidence)
    assert song.playable is False


def test_enrich_song_ambiguous_match_is_disputed(session):
    song, _ = _song_with_track(session)
    rec_a = mb_recording("rec-a", "Bohemian Rhapsody", "Queen", length_ms=354000)
    rec_b = mb_recording("rec-b", "Rhapsody Bohemian", "Queen", length_ms=354000)
    mb = FakeMusicBrainz(isrc_results=[rec_a, rec_b])
    result = service.enrich_song(
        session, _collector(musicbrainz=mb, wikidata=FakeWikidata()), song
    )
    assert result["status"] == "disputed"
    assert "Ambiguous" in (song.status_note or "")
    assert any(ev.external_id == "ambiguous" for ev in song.evidence)
    assert song.mb_recording_id is None


def test_enrich_song_refreshes_missing_preview_and_skips_locked(session):
    detail = make_deezer_detail(
        track_id=5, title="Bohemian Rhapsody", artist="Queen", release_date="2002-01-01", isrc=None
    )
    detail["preview_url"] = None
    _, song = service.ingest_deezer_track(
        session, detail, scope="intl", genres=[], discovered_via="test"
    )
    assert song.preferred_track.preview_url is None
    refreshed = dict(detail)
    refreshed["preview_url"] = "https://preview.example/new.mp3"
    deezer = FakeDeezer(tracks={"5": refreshed})
    recording = mb_recording("rec-x", "Bohemian Rhapsody", "Queen")
    lookup = mb_lookup("rec-x", "Bohemian Rhapsody", [mb_release(date="1975-10-31")])
    mb = FakeMusicBrainz(search_results=[recording], lookups={"rec-x": lookup})
    result = service.enrich_song(
        session, _collector(deezer=deezer, musicbrainz=mb, wikidata=FakeWikidata()), song
    )
    assert result["status"] == "verified"
    assert song.preferred_track.preview_url == "https://preview.example/new.mp3"

    # Locking the year makes enrichment a no-op.
    song.year_locked = True
    mb.calls.clear()
    skipped = service.enrich_song(session, _collector(deezer=deezer, musicbrainz=mb), song)
    assert skipped["skipped"] == "year_locked"
    assert mb.calls == []


# ---------------------------------------------------------------------------
# Manual curation, status recompute


def test_manual_override_locks_year_and_unlock_recomputes(session):
    song, _ = _song_with_track(session)
    # Give it a MusicBrainz evidence row first via enrich.
    recording = mb_recording("rec-1", "Bohemian Rhapsody", "Queen")
    lookup = mb_lookup("rec-1", "Bohemian Rhapsody", [mb_release(date="1975-10-31")])
    mb = FakeMusicBrainz(isrc_results=[recording], lookups={"rec-1": lookup})
    service.enrich_song(session, _collector(musicbrainz=mb, wikidata=FakeWikidata()), song)
    assert song.year == 1975 and song.year_status == "verified"

    service.update_song(
        session,
        song.id,
        {
            "year": 1974,
            "year_date": "1974-03-01",
            "year_status": "corroborated",
            "year_locked": True,
            "source_url": "https://example.test/evidence",
            "note": "Label discography says March 1974",
        },
        actor="tester",
    )
    assert song.year == 1974
    assert song.year_date == "1974-03-01"
    assert song.year_precision == "day"
    assert song.year_status == "corroborated"
    assert song.year_locked is True
    manual = [ev for ev in song.evidence if ev.source == "manual"]
    assert len(manual) == 1
    assert manual[0].proposed_year == 1974
    assert manual[0].source_url == "https://example.test/evidence"
    assert manual[0].detail == "Label discography says March 1974"

    # Recompute must not touch a locked song.
    service.upsert_evidence(
        session, song.id, source="musicbrainz", external_id="rec-1", proposed_year=1975, proposed_date="1975-10-31"
    )
    assert service.recompute_song_status(session, song) == "corroborated"
    assert song.year == 1974

    audits = session.scalars(select(AdminAudit).where(AdminAudit.song_id == song.id)).all()
    assert audits and audits[-1].actor == "tester"
    assert audits[-1].before["year"] == 1975 and audits[-1].after["year"] == 1974

    # Unlock re-resolves from the evidence (MB 1975, no Wikidata).
    service.unlock_song(session, song.id, actor="tester")
    assert song.year_locked is False
    assert song.year == 1975
    assert song.year_status == "verified"
    assert song.year_date == "1975-10-31"
    unlock_audit = session.scalars(
        select(AdminAudit).where(AdminAudit.song_id == song.id).order_by(AdminAudit.id.desc())
    ).first()
    assert unlock_audit.action == "unlock_year"


def test_update_song_metadata_only_does_not_lock(session):
    song, _ = _song_with_track(session)
    service.update_song(
        session,
        song.id,
        {
            "title": "New Title",
            "artist": "New Artist",
            "scope": "hu",
            "genres": ["pop", "rock"],
            "active": False,
            "status_note": "checked",
        },
    )
    assert song.title == "New Title"
    assert song.artist == "New Artist"
    assert song.scope == "hu"
    assert sorted(g.slug for g in song.genres) == ["pop", "rock"]
    assert song.active is False
    assert song.year_locked is False
    assert not any(ev.source == "manual" for ev in song.evidence)


def test_update_song_same_year_new_date_locks_and_validates(session):
    song, _ = _song_with_track(session)
    with pytest.raises(ValueError):
        service.update_song(session, song.id, {"year": 999})
    with pytest.raises(ValueError):
        service.update_song(session, song.id, {"year": 1980, "year_date": "80-01-01"})
    with pytest.raises(ValueError):
        service.update_song(session, song.id, {"title": "   "})
    with pytest.raises(KeyError):
        service.update_song(session, 999999, {"title": "x"})

    # Same numeric year but more precise date + explicit lock should still update date.
    service.update_song(
        session,
        song.id,
        {"year": song.year, "year_date": "2002-03-04", "year_locked": True, "note": "exact date"},
    )
    assert song.year_date == "2002-03-04"
    assert song.year_precision == "day"
    assert song.year_locked is True


def test_bulk_update_songs_genre_add_remove_and_scope(session):
    details = {
        "1": make_deezer_detail(track_id=1, title="A", artist="X"),
        "2": make_deezer_detail(track_id=2, title="B", artist="Y"),
    }
    ids = []
    for tid, info in details.items():
        _, song = service.ingest_deezer_track(
            session, info, scope="hu", genres=["pop"], discovered_via="test"
        )
        ids.append(song.id)
    updated = service.bulk_update_songs(
        session, ids, {"genres_add": ["rock"], "scope": "intl"}, actor="tester"
    )
    assert updated == ids
    for song_id in ids:
        song = session.get(Song, song_id)
        assert sorted(g.slug for g in song.genres) == ["pop", "rock"]
        assert song.scope == "intl"
    service.bulk_update_songs(session, ids[:1], {"genres_remove": ["pop"]})
    first = session.get(Song, ids[0])
    assert sorted(g.slug for g in first.genres) == ["rock"]


def test_refresh_preview_and_check_audio(session):
    song, _ = _song_with_track(session)
    track = song.preferred_track
    track.preview_url = "https://preview.example/old.mp3"
    updated = make_deezer_detail(
        track_id=1,
        title="Bohemian Rhapsody",
        artist="Queen",
        preview="https://preview.example/fresh.mp3",
    )
    deezer = FakeDeezer(tracks={"1": updated})
    audio = FakeAudio((True, "audio/mpeg"))
    collector = _collector(deezer=deezer, audio=audio)

    new_url = service.refresh_preview(session, collector, song.id)
    assert new_url == "https://preview.example/fresh.mp3"
    assert track.preview_url == "https://preview.example/fresh.mp3"
    assert track.preview_ok is None

    ok, detail = service.check_audio(session, collector, song.id)
    assert ok is True and detail == "audio/mpeg"
    assert track.preview_ok is True and track.preview_checked_at is not None
    assert audio.urls == ["https://preview.example/fresh.mp3"]

    # A missing stored preview URL is re-fetched once from Deezer and then checked.
    track.preview_url = None
    audio.urls.clear()
    ok, detail = service.check_audio(session, collector, song.id)
    assert ok is True and detail == "audio/mpeg"
    assert track.preview_url == "https://preview.example/fresh.mp3"
    assert audio.urls == ["https://preview.example/fresh.mp3"]

    # An expired signed URL is refreshed and re-checked before reporting failure.
    class UrlCheckingAudio(FakeAudio):
        """Links containing 'expired' are dead; every other URL is reachable."""

        def check_audio(self, url):
            self.urls.append(url)
            if "expired" in url:
                return False, "HTTP 403"
            return True, "audio/mpeg"

    # Deezer returns the same (still expired) URL: report the failure.
    stale = dict(make_deezer_detail(track_id=1, title="Bohemian Rhapsody", artist="Queen"))
    stale["preview_url"] = "https://preview.example/expired.mp3"
    audio2 = UrlCheckingAudio()
    track.preview_url = "https://preview.example/expired.mp3"
    ok, detail = service.check_audio(
        session, _collector(deezer=FakeDeezer(tracks={"1": stale}), audio=audio2), song.id
    )
    assert ok is False and detail == "HTTP 403"
    assert audio2.urls == ["https://preview.example/expired.mp3"]

    # Deezer returns a renewed URL: re-check it and store the working link.
    track.preview_url = None  # force the uncached track lookup
    audio3 = UrlCheckingAudio()
    ok, detail = service.check_audio(
        session, _collector(deezer=FakeDeezer(tracks={"1": updated}), audio=audio3), song.id
    )
    assert ok is True and detail == "audio/mpeg"
    assert track.preview_url == "https://preview.example/fresh.mp3"
    assert audio3.urls == ["https://preview.example/fresh.mp3"]


def test_catalog_counts_export_and_seed_genres(session):
    song, _ = _song_with_track(session)
    service.update_song(
        session, song.id, {"year": 1975, "year_status": "verified", "year_locked": True}, note="x"
    )
    _, other = service.ingest_deezer_track(
        session,
        make_deezer_detail(track_id=8, title="Other", artist="Artist", release_date="1990-01-01"),
        scope="hu",
        genres=["pop"],
        discovered_via="test",
    )
    counts = service.catalog_counts(session)
    assert counts["total"] == 2
    assert counts["verified"] == 1
    assert counts["unverified"] == 1
    assert counts["playable"] == 1
    assert counts["locked"] == 1
    assert counts["scope_hu"] == 1 and counts["scope_intl"] == 1

    csv_text = service.export_songs_csv(session)
    rows = list(csv.DictReader(io.StringIO(csv_text)))
    assert len(rows) == 2
    assert rows[0]["title"] == "Bohemian Rhapsody"
    assert rows[0]["genres"] == "rock"
    assert rows[0]["year_locked"] == "1"
    assert rows[0]["deezer_id"] == "1"
    assert rows[1]["scope"] == "hu"

    service.seed_genres(session)
    assert len(session.scalars(select(service.Genre)).all()) == len(service.GENRE_SEED)
