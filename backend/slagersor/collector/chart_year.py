"""Use an existing chart entry's year for a song that has no date yet.

Older songs in the catalog often have a chart placement (for example the
Hungarian song list) but no MusicBrainz/Deezer year. The chart year is already
in the database, so the console offers it as a one-click locked manual year
instead of making the reviewer retype it. An optional Discogs lookup acts as a
second source: an agreeing release year marks the song corroborated, a
different year is recorded and flagged without silently discarding the chart
information.
"""

from __future__ import annotations

import logging
from typing import Any

from sqlalchemy.orm import Session

from . import discogs
from .service import _song_snapshot, add_audit, upsert_evidence

logger = logging.getLogger(__name__)


def chart_years(song: Any) -> list[int]:
    """Distinct chart years present on a song, oldest first."""
    years: set[int] = set()
    for entry in getattr(song, "chart_entries", None) or []:
        if entry.chart_year is None:
            continue
        try:
            years.add(int(entry.chart_year))
        except (TypeError, ValueError):
            continue
    return sorted(years)


def _entry_for_year(song: Any, year: int):
    entries = [
        entry
        for entry in (getattr(song, "chart_entries", None) or [])
        if entry.chart_year is not None and int(entry.chart_year) == year
    ]
    if not entries:
        return None
    return sorted(
        entries,
        key=lambda entry: (
            entry.rank is None,
            entry.rank if entry.rank is not None else 10**9,
            entry.chart_source,
            entry.id or 0,
        ),
    )[0]


def _chart_note(entry: Any, *, other_years: list[int]) -> str:
    parts = [entry.chart_name or entry.chart_source, f"chart year {entry.chart_year}"]
    if entry.rank is not None:
        parts.append(f"rank #{entry.rank}")
    if entry.placement_label:
        parts.append(str(entry.placement_label))
    if entry.category:
        parts.append(str(entry.category))
    note = ", ".join(parts)
    if other_years:
        note += f" (other chart years: {', '.join(str(y) for y in other_years)})"
    return note


def apply_chart_year(
    session: Session,
    song: Any,
    *,
    year: int | None = None,
    crosscheck: bool = True,
    settings: Any = None,
    actor: str = "web",
) -> dict[str, Any]:
    """Lock ``year`` (or the earliest chart year) from the song's chart entries."""
    years = chart_years(song)
    result: dict[str, Any] = {
        "song_id": int(song.id),
        "applied": False,
        "year": None,
        "chart_years": years,
        "chart_entry_id": None,
        "discogs": None,
        "warnings": [],
    }
    if not years:
        raise ValueError("This song has no chart entries to take a year from")
    chosen_year = int(year) if year is not None else years[0]
    if chosen_year not in years:
        raise ValueError(
            f"Chart year {chosen_year} is not present on this song "
            f"(available: {', '.join(str(item) for item in years)})"
        )
    if song.year_locked and song.year not in (None, chosen_year):
        message = (
            f"A year is already locked ({song.year}); the chart year "
            f"{chosen_year} was not applied"
        )
        result["warnings"].append(message)
        return result
    entry = _entry_for_year(song, chosen_year)
    if entry is None:
        raise ValueError(f"Chart entry for {chosen_year} not found")

    before = _song_snapshot(song)
    other_years = [item for item in years if item != chosen_year]
    note = _chart_note(entry, other_years=other_years)

    discogs_agrees = False
    discogs_mismatch: int | None = None
    if crosscheck and discogs.has_token(settings):
        try:
            try:
                found = discogs.find(
                    song.title,
                    song.artist,
                    settings=settings,
                    year_hint=chosen_year,
                    fetch_details=False,
                )
            except TypeError:
                # Lightweight test/client doubles may not accept the hints.
                found = discogs.find(song.title, song.artist, settings=settings)
        except Exception as exc:  # noqa: BLE001 - Discogs is an optional helper
            found = None
            message = f"Discogs cross-check failed: {exc}"
            result["warnings"].append(message)
            logger.warning(
                "Discogs chart-year cross-check failed song=%s year=%s: %s",
                song.id,
                chosen_year,
                exc,
                exc_info=True,
            )
        if found is not None:
            url = (
                f"https://www.discogs.com/release/{found.release_id}"
                if found.release_id
                else None
            )
            result["discogs"] = {
                "release_id": found.release_id,
                "release_url": url,
                "title": found.title,
                "artists": found.artists,
                "year": found.year,
            }
            upsert_evidence(
                session,
                song.id,
                source="discogs",
                external_id=f"release:{found.release_id or found.title}",
                source_url=url,
                proposed_year=found.year,
                proposed_date=(found.year_date() if found.year else None),
                detail=(
                    f"Discogs cross-check for chart year {chosen_year}: "
                    f"{found.title} ({', '.join(found.formats[:3]) or 'release'})"
                    + (f", year {found.year}" if found.year else ", no year")
                ),
                kind="identification",
            )
            if found.year is not None:
                if int(found.year) == chosen_year:
                    discogs_agrees = True
                else:
                    discogs_mismatch = int(found.year)
                    message = (
                        f"Discogs lists {found.year}, while the chart year is "
                        f"{chosen_year}"
                    )
                    result["warnings"].append(message)
                    logger.info(
                        "Discogs disagrees with chart year song=%s chart=%s discogs=%s",
                        song.id,
                        chosen_year,
                        found.year,
                    )

    status_note = note
    if discogs_agrees:
        status_note += f"; Discogs release confirms {chosen_year}"
    elif discogs_mismatch is not None:
        status_note += (
            f"; warning: Discogs release is dated {discogs_mismatch} "
            "(chart year kept, review if needed)"
        )

    song.year = chosen_year
    song.year_date = str(chosen_year)
    song.year_precision = "year"
    song.year_locked = True
    song.year_status = (
        "corroborated"
        if discogs_agrees or song.year_status == "corroborated"
        else "verified"
    )
    song.status_note = status_note[:1000]

    upsert_evidence(
        session,
        song.id,
        source="manual",
        external_id=f"chart-year-{chosen_year}",
        source_url=entry.source_url,
        proposed_year=chosen_year,
        proposed_date=str(chosen_year),
        detail=(
            f"{note} — applied and locked from the chart entry"
            + (
                f"; Discogs confirms {chosen_year}"
                if discogs_agrees
                else f"; Discogs lists {discogs_mismatch}"
                if discogs_mismatch is not None
                else ""
            )
        )[:1000],
        kind="year",
    )
    upsert_evidence(
        session,
        song.id,
        source="second:Chart",
        external_id=f"chart-year-{chosen_year}",
        source_url=entry.source_url,
        proposed_year=chosen_year,
        proposed_date=str(chosen_year),
        detail=note[:1000],
        kind="identification",
    )
    add_audit(
        session,
        actor=actor,
        action="chart_year",
        song_id=song.id,
        before=before,
        after=_song_snapshot(song),
        note=status_note[:500],
    )
    session.flush()
    result["applied"] = True
    result["year"] = {
        "year": chosen_year,
        "date": str(chosen_year),
        "source": "Chart",
        "note": status_note,
        "status": song.year_status,
        "chart_entry_id": entry.id,
    }
    logger.info(
        "Applied chart year song=%s year=%s chart_source=%s discogs=%s",
        song.id,
        chosen_year,
        entry.chart_source,
        "agree" if discogs_agrees else discogs_mismatch if discogs_mismatch else "none",
    )
    return result
