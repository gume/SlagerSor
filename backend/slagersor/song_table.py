"""Plain table export/import for batch review outside the admin page.

``export_songs`` writes a friendly CSV (and/or JSON) with one row per song and a
compact overview of its chart placements. ``import_songs`` reads the same
format back: a row is applied by ``id`` first, otherwise matched on normalized
artist+title (never inventing new songs), and only the fields that were edited
change. An empty cell means "no change"; ``year_status``/``year_locked`` are the
exceptions (empty locked = false, like the export writes it).

The import writes the year as a *manual* decision: a changed year or status is
stored locked (with a citing comment row), exactly like editing it in the song
dialog, so a later automatic verification does not undo the reviewed value.
"""

from __future__ import annotations

import csv
import io
import json
import re
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from . import global_store
from .models import ChartEntry, Song, utcnow
from .collector import service

CSV_COLUMNS = [
    "id",
    "artist",
    "title",
    "year",
    "year_date",
    "year_status",
    "year_locked",
    "scope",
    "genres",
    "active",
    "chart",
    "chart_placements",
    "deezer_id",
    "mb_recording_id",
    "discogs_release_id",
    "status_note",
    "note",
]

_YEAR_RE = re.compile(r"^\d{4}$")


def _rows(session: Session) -> list[Song]:
    return list(
        session.scalars(
            select(Song)
            .options(
                selectinload(Song.external_tracks),
                selectinload(Song.genres),
                selectinload(Song.chart_entries),
            )
            .order_by(Song.id)
        ).all()
    )


def _chart_text(song: Song) -> str:
    names = {
        (entry.chart_name or entry.chart_source)
        for entry in song.chart_entries
        if entry.chart_name or entry.chart_source
    }
    return "; ".join(sorted(names))


def _placement_text(song: Song) -> str:
    parts: list[str] = []
    for entry in sorted(
        song.chart_entries,
        key=lambda item: (item.chart_year, item.rank is None, item.rank or 0, item.id),
    ):
        year = entry.chart_year
        date = f" {entry.chart_date}" if getattr(entry, "chart_date", None) else ""
        if entry.rank is not None:
            parts.append(f"{year}{date}:{entry.rank}")
        else:
            label = entry.placement_label or "–"
            parts.append(f"{year}{date}:{label}")
    return " · ".join(parts)


def song_record(song: Song) -> dict[str, Any]:
    track = song.preferred_track
    return {
        "id": song.id,
        "artist": song.artist,
        "title": song.title,
        "year": song.year,
        "year_date": song.year_date,
        "year_status": song.year_status,
        "year_locked": bool(song.year_locked),
        "scope": song.scope,
        "genres": sorted(genre.slug for genre in song.genres),
        "active": bool(song.active),
        "chart": _chart_text(song),
        "chart_placements": _placement_text(song),
        "deezer_id": track.external_id if track and track.provider == "deezer" else None,
        "mb_recording_id": song.mb_recording_id,
        "discogs_release_id": getattr(song, "discogs_release_id", None),
        "status_note": song.status_note or "",
        "note": "",
    }


def export_songs(
    session: Session,
    *,
    fmt: str = "csv",
    database: str | None = None,
    database_chart: dict[str, Any] | None = None,
) -> tuple[str, str]:
    """(filename, content) of the song table for a batch review."""
    records = [song_record(song) for song in _rows(session)]
    stamp = utcnow().strftime("%Y%m%d-%H%M")
    name = (database or "songs").replace("/", "-")
    if fmt == "json":
        payload = {
            "database": database,
            "chart": database_chart or {},
            "exported_at": utcnow().isoformat(timespec="seconds") + "Z",
            "format": "slagersor-songs/1",
            "columns": CSV_COLUMNS,
            "hint": (
                "Edit year/year_date/year_status (and note) and import the same file: "
                "rows are matched by id (then artist+title), empty cells mean no change."
            ),
            "songs": records,
        }
        return (
            f"slagersor-{name}-{stamp}.json",
            json.dumps(payload, ensure_ascii=False, indent=1) + "\n",
        )
    buffer = io.StringIO()
    writer = csv.DictWriter(buffer, fieldnames=CSV_COLUMNS, extrasaction="ignore")
    writer.writeheader()
    for record in records:
        writer.writerow(
            {
                **record,
                "year": "" if record["year"] is None else record["year"],
                "year_date": record["year_date"] or "",
                "year_locked": "1" if record["year_locked"] else "0",
                "active": "1" if record["active"] else "0",
                "genres": ";".join(record["genres"]),
                "deezer_id": record["deezer_id"] or "",
                "mb_recording_id": record["mb_recording_id"] or "",
                "discogs_release_id": record["discogs_release_id"] or "",
            }
        )
    return f"slagersor-{name}-{stamp}.csv", buffer.getvalue()


# ---------------------------------------------------------------------------
# Import


class ImportReport(dict):
    pass


def _parse_rows(path_text: str, fmt: str | None) -> list[dict[str, Any]]:
    text = path_text.lstrip("\ufeff")
    stripped = text.lstrip()
    if (fmt or "").lower() == "json" or stripped.startswith(("{", "[")):
        data = json.loads(stripped)
        if isinstance(data, dict):
            data = data.get("songs", [])
        if not isinstance(data, list):
            raise ValueError("The JSON file has no song list ('songs').")
        return [dict(item) for item in data if isinstance(item, dict)]
    reader = csv.DictReader(io.StringIO(text))
    if not reader.fieldnames:
        raise ValueError("The CSV file has no header row.")
    if not {"title", "artist"} <= {name.strip() for name in reader.fieldnames if name}:
        raise ValueError("The CSV must have 'title' and 'artist' columns.")
    return [dict(row) for row in reader]


def _text(value: Any) -> str:
    return "" if value is None else str(value).strip()


def _truthy(value: Any, *, default: bool = False) -> bool:
    if value is None or value == "":
        return default
    if isinstance(value, bool):
        return value
    return str(value).strip().lower() in ("1", "true", "yes", "y", "igen", "da")


def _year_value(value: Any) -> int | None:
    raw = _text(value)
    if not raw:
        return None
    if not _YEAR_RE.match(raw):
        raise ValueError(f"Invalid year: {value!r} (use YYYY or leave it empty)")
    return int(raw)


def _date_value(value: Any) -> str | None:
    raw = _text(value)
    if not raw:
        return None
    if not re.match(r"^\d{4}(?:-\d{2}(?:-\d{2})?)?$", raw):
        raise ValueError(f"Invalid date: {value!r} (use YYYY, YYYY-MM or YYYY-MM-DD)")
    return raw


def _find_song(session: Session, row: dict[str, Any], by_key: dict[str, Song]) -> Song | None:
    raw_id = _text(row.get("id"))
    if raw_id.isdigit():
        song = session.get(Song, int(raw_id))
        if song is not None:
            return song
    key = global_store.song_key(_text(row.get("title")), _text(row.get("artist")))
    if key and key != "|":
        song = by_key.get(key)
        if song is not None:
            return song
    return None


def import_songs(
    session: Session,
    rows: list[dict[str, Any]],
    *,
    actor: str = "import",
    database: str | None = None,
) -> ImportReport:
    by_key: dict[str, Song] = {}
    for candidate in session.scalars(select(Song).order_by(Song.id)).all():
        key = global_store.song_key(candidate.title, candidate.artist)
        if key and key != "|":
            by_key.setdefault(key, candidate)
    report: ImportReport = ImportReport(
        rows=len(rows),
        updated=0,
        unchanged=0,
        not_found=[],
        invalid=[],
        changes=[],
    )
    for index, row in enumerate(rows, start=2):  # row 1 is the CSV header
        try:
            title = _text(row.get("title"))
            artist = _text(row.get("artist"))
            if not title and not artist:
                continue
            song = _find_song(session, row, by_key)
            if song is None:
                report["not_found"].append(
                    {"line": index, "artist": artist, "title": title}
                )
                continue
            payload: dict[str, Any] = {}
            # The review's purpose: the corrected artist/title are written back
            # too (a row found by id may have been renamed in the file).
            has_title = "title" in row and row.get("title") is not None
            has_artist = "artist" in row and row.get("artist") is not None
            if has_title and title and title != song.title:
                payload["title"] = title
            if has_artist and artist and artist != song.artist:
                payload["artist"] = artist
            year = _year_value(row.get("year"))
            date = _date_value(row.get("year_date"))
            status = _text(row.get("year_status"))
            locked_raw = _text(row.get("year_locked"))
            locked = _truthy(locked_raw)
            note = _text(row.get("note"))
            if year is not None and year != song.year:
                payload["year"] = year
            if date is not None and date != song.year_date:
                payload["year_date"] = date
            if status and status != song.year_status:
                payload["year_status"] = status
            # year_locked is always explicit in the export (0/1): a reviewed
            # file is a manual decision, so a value change locks the year.
            if (year is not None and year != song.year) or (
                status and status != song.year_status
            ):
                payload["year_locked"] = True
            elif locked != bool(song.year_locked) and locked and song.year is not None:
                payload["year_locked"] = locked
            scope = _text(row.get("scope")).lower()
            if scope and scope != song.scope:
                payload["scope"] = scope
            genres_raw = row.get("genres")
            if isinstance(genres_raw, list):
                genres = [str(item).strip() for item in genres_raw if str(item).strip()]
            else:
                genres = [
                    item.strip()
                    for item in re.split(r"[;,]", _text(genres_raw))
                    if item.strip()
                ]
            if genres and set(genres) != {genre.slug for genre in song.genres}:
                payload["genres"] = genres
            if _text(row.get("active")) != "":
                active = _truthy(row.get("active"), default=True)
                if active != bool(song.active):
                    payload["active"] = active
            status_note = _text(row.get("status_note"))
            if status_note and status_note != (song.status_note or ""):
                payload["status_note"] = status_note
            if note:
                payload["note"] = note
            if not payload:
                report["unchanged"] += 1
                continue
            if "year" in payload or "year_date" in payload or "year_status" in payload:
                if "note" not in payload:
                    payload["note"] = "Reviewed in a batch import"
            elif "note" not in payload:
                payload["note"] = "Changed by a batch import"
            before = {
                key: getattr(song, key)
                for key in (
                    "title",
                    "artist",
                    "year",
                    "year_date",
                    "year_status",
                    "year_locked",
                    "scope",
                    "active",
                )
            }
            service.update_song(session, song.id, payload, actor=actor, note=payload["note"])
            if "title" in payload or "artist" in payload:
                # The same file may contain the old and the new spelling.
                new_key = global_store.song_key(song.title, song.artist)
                if new_key and new_key != "|":
                    by_key[new_key] = song
            report["updated"] += 1
            report["changes"].append(
                {
                    "id": song.id,
                    "artist": song.artist,
                    "title": song.title,
                    "fields": sorted(key for key in payload if key != "note"),
                    "year": before["year"],
                    "new_year": song.year,
                    "old_title": before["title"],
                    "old_artist": before["artist"],
                }
            )
        except ValueError as exc:
            report["invalid"].append({"line": index, "error": str(exc)})
        except KeyError as exc:  # pragma: no cover - defensive
            report["invalid"].append({"line": index, "error": str(exc)})
    session.flush()
    report["message"] = (
        f"Import: {report['updated']} updated, {report['unchanged']} unchanged, "
        f"{len(report['not_found'])} not found, {len(report['invalid'])} invalid"
    )
    return report
