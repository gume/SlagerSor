from __future__ import annotations

from slagersor.collector.matching import rank_candidates, select_candidate
from slagersor.collector.normalization import (
    artist_similarity,
    has_reject_marker,
    normalize_text,
    strip_cosmetic_annotations,
    title_similarity,
    version_tags,
    versions_compatible,
)
from tests.conftest import mb_recording


def test_normalize_text_handles_accents_punctuation_and_apostrophes():
    assert normalize_text("Így szólt hozzám a dédapám") == "igy szolt hozzam a dedapam"
    assert normalize_text("Rock & Roll — Don't Stop!") == "rock and roll dont stop"
    assert normalize_text("  A  B  ") == "a b"
    assert normalize_text("") == ""


def test_strip_cosmetic_annotations_keeps_version_tags():
    assert strip_cosmetic_annotations("Bohemian Rhapsody (2011 Remaster)") == "Bohemian Rhapsody"
    assert strip_cosmetic_annotations("Song [Deluxe Edition]") == "Song"
    assert strip_cosmetic_annotations("Song - 2011 Remaster") in ("Song", "Song ")
    assert "Live" in strip_cosmetic_annotations("Song (Live at Wembley)")
    assert strip_cosmetic_annotations("Song (Radio Edit)") == "Song (Radio Edit)"


def test_version_tags_and_compatibility():
    assert version_tags("Song (Live)")[0] == {"live"}
    assert version_tags("Song (Radio Edit)")[1] == {"radio_edit"}
    assert versions_compatible("Song", "Song (Live)") == (False, False)
    assert versions_compatible("Song", "Song (Radio Edit)") == (True, True)
    assert versions_compatible("Song", "Song") == (True, False)


def test_reject_marker_detection():
    assert has_reject_marker("Karaoke Version of Song")
    assert has_reject_marker("Tribute to Queen")
    assert not has_reject_marker("Bohemian Rhapsody", "Queen")


def test_title_and_artist_similarity():
    assert title_similarity("Bohemian Rhapsody (Remastered 2011)", "Bohemian Rhapsody") == 1.0
    assert title_similarity("Bohemian Rhapsody", "Bohemian Rapsody") > 0.6
    assert artist_similarity("Queen feat. David Bowie", ["Queen", "David Bowie"]) == 1.0
    assert artist_similarity("The Beatles", ["Beatles"]) == 1.0
    assert artist_similarity("Totally Different", ["Queen"]) < 0.5


def test_rank_candidates_gates_and_selection():
    records = [
        mb_recording("rec-1", "Bohemian Rhapsody", "Queen", length_ms=354000),
        mb_recording("rec-karaoke", "Bohemian Rhapsody (Karaoke)", "Karaoke Hits", length_ms=354000),
        mb_recording("rec-cover", "Totally Different Song", "Queen", length_ms=354000),
    ]
    scored = rank_candidates("Bohemian Rhapsody", "Queen", 350000, records)
    by_id = {item.mbid: item for item in scored}
    assert by_id["rec-1"].passed_gates is True
    assert by_id["rec-1"].match_score > 0.95
    assert by_id["rec-karaoke"].passed_gates is False
    assert by_id["rec-cover"].passed_gates is False
    selected, ambiguous = select_candidate(scored)
    assert selected is not None and selected.mbid == "rec-1"
    assert ambiguous is False


def test_select_candidate_flags_close_runner_up_as_ambiguous():
    records = [
        mb_recording("rec-1", "Song Title", "Artist", length_ms=200000),
        mb_recording("rec-2", "Song Title (Live)", "Artist", length_ms=200000),
    ]
    # Live version is rejected by version gate, so not ambiguous:
    scored = rank_candidates("Song Title", "Artist", 200000, records)
    selected, ambiguous = select_candidate(scored)
    assert selected and selected.mbid == "rec-1"
    assert ambiguous is False

    # Same tokens in a different word order -> score/eligibility stay identical,
    # but the normalized titles differ, so selection is ambiguous.
    records = [
        mb_recording("rec-1", "Song Title", "Artist", length_ms=200000),
        mb_recording("rec-2", "Title Song", "Artist", length_ms=200000),
    ]
    scored = rank_candidates("Song Title", "Artist", 200000, records)
    assert all(item.passed_gates for item in scored)
    assert scored[0].match_score == scored[1].match_score
    selected, ambiguous = select_candidate(scored)
    assert selected and selected.mbid == "rec-1"
    assert ambiguous is True
    assert scored[1].ambiguous is True


def test_duration_gate_rejects_far_off_recordings():
    records = [mb_recording("rec-1", "Song Title", "Artist", length_ms=60000)]
    scored = rank_candidates("Song Title", "Artist", 300000, records)
    assert scored[0].passed_gates is False
    assert "duration differs" in (scored[0].reject_reason or "")
