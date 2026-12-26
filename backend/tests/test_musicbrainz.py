from __future__ import annotations

from slagersor.collector.musicbrainz import date_precision, extract_earliest_release
from tests.conftest import mb_lookup, mb_release


def test_date_precision():
    assert date_precision("1975-11-21") == (1975, "day")
    assert date_precision("1975-11") == (1975, "month")
    assert date_precision("1975") == (1975, "year")
    assert date_precision("") is None
    assert date_precision("unknown") is None
    # Partial placeholder dates from upstream must not crash sorting or
    # produce invalid stored dates.
    assert date_precision("1994-10-??") is None
    assert date_precision("1994-10-29T00:00:00") is None


def test_earliest_release_skips_bootleg_and_live():
    lookup = mb_lookup(
        "rec-1",
        "Bohemian Rhapsody",
        [
            mb_release(release_id="boot", date="1973-01-01", status="Bootleg"),
            mb_release(
                release_id="live",
                date="1974-01-01",
                secondary_types=["Live"],
            ),
            mb_release(
                release_id="remix",
                date="1974-06-01",
                secondary_types=["Remix"],
            ),
            mb_release(release_id="single", date="1975-10-31"),
        ],
    )
    release = extract_earliest_release(lookup)
    assert release is not None
    assert release.year == 1975
    assert release.date == "1975-10-31"
    assert release.precision == "day"
    assert release.release_id == "single"
    assert release.compilation_only is False


def test_earliest_release_prefers_earliest_year_then_precision():
    lookup = mb_lookup(
        "rec-1",
        "Song",
        [
            mb_release(release_id="reissue", date="1985-05-05"),
            mb_release(release_id="album-1975", date="1975-11-21"),
            mb_release(release_id="single-1975", date="1975-10-31"),
        ],
    )
    release = extract_earliest_release(lookup)
    assert release is not None
    assert release.release_id == "single-1975"
    assert release.date == "1975-10-31"


def test_earliest_release_prefers_non_compilation_on_same_year():
    lookup = mb_lookup(
        "rec-1",
        "Song",
        [
            mb_release(
                release_id="comp",
                date="1975-01-01",
                secondary_types=["Compilation"],
            ),
            mb_release(release_id="album", date="1975-11-21"),
        ],
    )
    release = extract_earliest_release(lookup)
    assert release is not None
    assert release.release_id == "album"
    assert release.compilation_only is False


def test_earliest_release_marks_compilation_only_when_no_alternative():
    lookup = mb_lookup(
        "rec-1",
        "Song",
        [mb_release(release_id="comp", date="2002-04-01", secondary_types=["Compilation"])],
    )
    release = extract_earliest_release(lookup)
    assert release is not None
    assert release.release_id == "comp"
    assert release.compilation_only is True


def test_earliest_release_uses_release_date_when_group_date_missing():
    release_payload = mb_release(release_id="rel", date="1975-11-21")
    release_payload["release-group"]["first-release-date"] = ""
    lookup = mb_lookup("rec-1", "Song", [release_payload])
    release = extract_earliest_release(lookup)
    assert release is not None
    assert release.date == "1975-11-21"
    assert release.date_source == "release date"


def test_earliest_release_falls_back_to_recording_first_release_date():
    lookup = {"id": "rec-1", "title": "Song", "releases": [], "first-release-date": "1969"}
    release = extract_earliest_release(lookup)
    assert release is not None
    assert release.year == 1969
    assert release.precision == "year"
    assert release.date_source == "recording first-release-date"


def test_earliest_release_returns_none_without_dates():
    assert extract_earliest_release({"id": "rec-1", "title": "Song", "releases": []}) is None
    assert extract_earliest_release({"releases": [mb_release(date="")]}) is None


def test_earliest_release_skips_malformed_placeholder_dates():
    lookup = mb_lookup(
        "rec-1",
        "Song",
        [
            mb_release(release_id="bad", date="1994-10-??"),
            mb_release(release_id="good", date="1994-10-29"),
        ],
    )
    release = extract_earliest_release(lookup)
    assert release is not None
    assert release.release_id == "good"
    assert release.date == "1994-10-29"
    assert release.precision == "day"
