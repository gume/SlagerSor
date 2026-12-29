"""Shared global song database.

The per-list databases stay independent SQLite catalogs, but MusicBrainz /
Wikidata / Deezer enrichment is expensive and must not be repeated when the
same song appears in several databases.  This module keeps a small shared
SQLite index keyed by normalized title+artist, Deezer track ID, ISRC and
MusicBrainz recording ID.  Enrichment results are written here after the
first check and copied into any other database that needs the same song.
"""

from __future__ import annotations

import json
import re
import sqlite3
import threading
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterable

from . import databases
from .collector.normalization import normalize_text, strip_cosmetic_annotations
from .config import Settings, get_settings

GLOBAL_DB_FILENAME = "global_songs.db"
_LOCK = threading.RLock()
_INITIALIZED: set[str] = set()
AUTO_EVIDENCE_SOURCES = ("musicbrainz", "wikidata", "deezer_hint")
STATUS_RANK = {
    "verified": 4,
    "corroborated": 4,
    "disputed": 2,
    "unverified": 1,
    "rejected": 0,
}

_SCHEMA = """
CREATE TABLE IF NOT EXISTS global_songs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    dedupe_key TEXT NOT NULL UNIQUE,
    title TEXT NOT NULL,
    artist TEXT NOT NULL,
    year INTEGER,
    year_date TEXT,
    year_precision TEXT,
    year_status TEXT NOT NULL DEFAULT 'unverified',
    status_note TEXT,
    mb_recording_id TEXT,
    mb_release_group_id TEXT,
    wikidata_qid TEXT,
    genres_json TEXT NOT NULL DEFAULT '[]',
    deezer_id TEXT,
    deezer_title TEXT,
    deezer_artist TEXT,
    deezer_album TEXT,
    deezer_release_date TEXT,
    deezer_duration_ms INTEGER,
    deezer_bpm REAL,
    deezer_preview_url TEXT,
    deezer_isrc TEXT,
    deezer_raw_json TEXT,
    evidence_json TEXT NOT NULL DEFAULT '[]',
    charts_json TEXT NOT NULL DEFAULT '[]',
    clips_json TEXT NOT NULL DEFAULT '[]',
    discogs_release_id TEXT,
    discogs_url TEXT,
    enriched_at TEXT,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS global_song_keys (
    key_type TEXT NOT NULL,
    key_value TEXT NOT NULL,
    global_song_id INTEGER NOT NULL REFERENCES global_songs(id) ON DELETE CASCADE,
    PRIMARY KEY (key_type, key_value)
);
CREATE INDEX IF NOT EXISTS ix_global_song_keys_song ON global_song_keys(global_song_id);
CREATE TABLE IF NOT EXISTS global_song_sources (
    global_song_id INTEGER NOT NULL REFERENCES global_songs(id) ON DELETE CASCADE,
    database_name TEXT NOT NULL,
    chart_source TEXT NOT NULL DEFAULT '',
    first_seen_at TEXT NOT NULL,
    last_seen_at TEXT NOT NULL,
    PRIMARY KEY (global_song_id, database_name, chart_source)
);
CREATE TABLE IF NOT EXISTS global_checks (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    checked_at TEXT NOT NULL,
    database_name TEXT NOT NULL,
    total_songs INTEGER NOT NULL,
    matched_songs INTEGER NOT NULL,
    duplicate_groups INTEGER NOT NULL,
    missing_songs INTEGER NOT NULL,
    details_json TEXT
);
"""


def desktop_path(settings: Settings | None = None) -> Path:
    current = settings or get_settings()
    return Path(current.data_dir) / GLOBAL_DB_FILENAME


def _now() -> str:
    return datetime.now(timezone.utc).replace(tzinfo=None).isoformat(timespec="seconds")


def _connect(settings: Settings | None = None) -> sqlite3.Connection:
    path = desktop_path(settings)
    path.parent.mkdir(parents=True, exist_ok=True)
    connection = sqlite3.connect(str(path), timeout=30)
    connection.row_factory = sqlite3.Row
    connection.execute("PRAGMA foreign_keys=ON")
    connection.execute("PRAGMA journal_mode=WAL")
    key = str(path.resolve())
    if key not in _INITIALIZED:
        with _LOCK:
            if key not in _INITIALIZED:
                connection.executescript(_SCHEMA)
                _ensure_columns(connection)
                _INITIALIZED.add(key)
    else:
        _ensure_columns(connection)
    return connection


def _ensure_columns(connection: sqlite3.Connection) -> None:
    """Add columns introduced after the first global-store schema."""
    existing = {
        str(row[1])
        for row in connection.execute("PRAGMA table_info(global_songs)").fetchall()
    }
    additions = {
        "charts_json": "TEXT NOT NULL DEFAULT '[]'",
        "clips_json": "TEXT NOT NULL DEFAULT '[]'",
        "discogs_release_id": "TEXT",
        "discogs_url": "TEXT",
    }
    changed = False
    for name, ddl in additions.items():
        if name not in existing:
            connection.execute(f"ALTER TABLE global_songs ADD COLUMN {name} {ddl}")
            changed = True
    if changed:
        connection.commit()


def rename_database_source(old_name: str, new_name: str, settings: Settings | None = None) -> None:
    if not old_name or not new_name or old_name == new_name:
        return
    with _LOCK:
        connection = _connect(settings)
        try:
            row = connection.execute(
                "SELECT 1 FROM global_song_sources WHERE database_name = ? LIMIT 1",
                (old_name,),
            ).fetchone()
            if row is None:
                return
            connection.execute(
                "UPDATE OR IGNORE global_song_sources SET database_name = ? "
                "WHERE database_name = ?",
                (new_name, old_name),
            )
            connection.execute(
                "DELETE FROM global_song_sources WHERE database_name = ?", (old_name,)
            )
            connection.commit()
        finally:
            connection.close()


def forget_no_deezer(title: str, artist: str, settings: Settings | None = None) -> None:
    """Drop the "Deezer searched, nothing found" marker for a song.

    The marker is what makes later chart imports and repairs skip the song;
    the "Repair now" buttons clear it so a fresh search really happens.
    """
    key = song_key(title, artist)
    with _LOCK:
        connection = _connect(settings)
        try:
            connection.execute(
                "UPDATE global_songs SET enriched_at = NULL, updated_at = ? "
                "WHERE dedupe_key = ? AND deezer_id IS NULL",
                (_now(), key),
            )
            connection.commit()
        finally:
            connection.close()


def song_present_in(title: str, artist: str, path: Path, settings: Settings | None = None) -> bool:
    """True when the global index has a source row for this song in ``path``.

    Path-based on purpose: naming the database goes through the registry,
    which takes the process state lock (the background worker holds it).
    """
    key = song_key(title, artist)
    try:
        expected = Path(path).resolve()
    except OSError:
        return False
    with _LOCK:
        connection = _connect(settings)
        try:
            row = connection.execute(
                "SELECT id, enriched_at, deezer_id FROM global_songs WHERE dedupe_key = ?",
                (key,),
            ).fetchone()
            if row is None or not row["enriched_at"] or row["deezer_id"]:
                return False
            for source in connection.execute(
                "SELECT database_name FROM global_song_sources WHERE global_song_id = ?",
                (int(row["id"]),),
            ).fetchall():
                try:
                    source_path = databases._database_path_by_name(str(source["database_name"]))
                except (KeyError, ValueError):
                    continue
                if source_path.resolve() == expected:
                    return True
            return False
        finally:
            connection.close()


def lookup_source_paths(title: str, artist: str, settings: Settings | None = None) -> list[Path]:
    """Catalog files where this song was searched and no Deezer track was found.

    A later successful lookup clears the marker (the record then has a Deezer
    id), so only still-missing songs count as "already tried".
    """
    key = song_key(title, artist)
    with _LOCK:
        connection = _connect(settings)
        try:
            row = connection.execute(
                "SELECT id, enriched_at, deezer_id FROM global_songs WHERE dedupe_key = ?",
                (key,),
            ).fetchone()
            if row is None or not row["enriched_at"] or row["deezer_id"]:
                return []
            paths: list[Path] = []
            for source in connection.execute(
                "SELECT database_name FROM global_song_sources WHERE global_song_id = ?",
                (int(row["id"]),),
            ).fetchall():
                try:
                    paths.append(databases._database_path_by_name(str(source["database_name"])))
                except (KeyError, ValueError):
                    continue
            return paths
        finally:
            connection.close()


def reset_for_tests() -> None:
    """Forget initialized paths (used when tests change SLAGERSOR_DATA_DIR)."""
    with _LOCK:
        _INITIALIZED.clear()


def song_key(title: str | None, artist: str | None) -> str:
    title_norm = normalize_text(strip_cosmetic_annotations(title or "")) or normalize_text(title or "")
    artist_norm = normalize_text(artist or "")
    return f"{artist_norm}|{title_norm}"


def _normalize_isrc(value: str | None) -> str:
    return re.sub(r"[^A-Za-z0-9]", "", value or "").upper()


def _json_loads(value: str | None, default: Any) -> Any:
    if not value:
        return default
    try:
        return json.loads(value)
    except (TypeError, ValueError):
        return default


def _row_to_dict(row: sqlite3.Row) -> dict[str, Any]:
    data = dict(row)
    data["genres"] = _json_loads(data.pop("genres_json", "[]"), [])
    data["evidence"] = _json_loads(data.pop("evidence_json", "[]"), [])
    data["charts"] = _json_loads(data.pop("charts_json", "[]"), [])
    data["clips"] = _json_loads(data.pop("clips_json", "[]"), [])
    raw_json = data.pop("deezer_raw_json", None)
    data["deezer_raw"] = _json_loads(raw_json, None) if raw_json else None
    return data


def _keys_for_record(record: dict[str, Any]) -> list[tuple[str, str]]:
    keys: list[tuple[str, str]] = []
    norm = record.get("dedupe_key") or song_key(record.get("title"), record.get("artist"))
    if norm and norm != "|":
        keys.append(("norm", norm))
    if record.get("deezer_id"):
        keys.append(("deezer", str(record["deezer_id"])))
    isrc = _normalize_isrc(record.get("deezer_isrc"))
    if isrc:
        keys.append(("isrc", isrc))
    if record.get("mb_recording_id"):
        keys.append(("mbid", str(record["mb_recording_id"])))
    return keys


def _quality(record: dict[str, Any]) -> tuple[int, int, int, int]:
    return (
        1 if record.get("enriched_at") else 0,
        STATUS_RANK.get(str(record.get("year_status") or ""), 0),
        1 if record.get("deezer_id") else 0,
        len(record.get("evidence") or []),
    )


def _find_by_key(conn: sqlite3.Connection, key_type: str, key_value: str) -> dict[str, Any] | None:
    if not key_value:
        return None
    row = conn.execute(
        "SELECT gs.* FROM global_song_keys k "
        "JOIN global_songs gs ON gs.id = k.global_song_id "
        "WHERE k.key_type = ? AND k.key_value = ?",
        (key_type, key_value),
    ).fetchone()
    return _row_to_dict(row) if row else None


def _lookup_candidates(
    conn: sqlite3.Connection,
    *,
    title: str | None = None,
    artist: str | None = None,
    deezer_id: str | None = None,
    isrc: str | None = None,
    mb_recording_id: str | None = None,
) -> list[dict[str, Any]]:
    checks: list[tuple[str, str]] = []
    if mb_recording_id:
        checks.append(("mbid", str(mb_recording_id)))
    if isrc and _normalize_isrc(isrc):
        checks.append(("isrc", _normalize_isrc(isrc)))
    if deezer_id:
        checks.append(("deezer", str(deezer_id)))
    if title or artist:
        checks.append(("norm", song_key(title, artist)))
    found: dict[int, dict[str, Any]] = {}
    for key_type, value in checks:
        record = _find_by_key(conn, key_type, value)
        if record is not None:
            found.setdefault(int(record["id"]), record)
    # Fallback for databases written before the key table existed / partial writes.
    if deezer_id:
        row = conn.execute(
            "SELECT * FROM global_songs WHERE deezer_id = ?", (str(deezer_id),)
        ).fetchone()
        if row:
            record = _row_to_dict(row)
            found.setdefault(int(record["id"]), record)
    return sorted(found.values(), key=lambda item: _quality(item), reverse=True)


def lookup(
    *,
    title: str | None = None,
    artist: str | None = None,
    deezer_id: str | None = None,
    isrc: str | None = None,
    mb_recording_id: str | None = None,
    settings: Settings | None = None,
) -> dict[str, Any] | None:
    """Return the best matching global song, checking IDs before normalized names."""
    with _LOCK:
        conn = _connect(settings)
        try:
            candidates = _lookup_candidates(
                conn,
                title=title,
                artist=artist,
                deezer_id=deezer_id,
                isrc=isrc,
                mb_recording_id=mb_recording_id,
            )
            return candidates[0] if candidates else None
        finally:
            conn.close()


def _merge_evidence(existing: list[dict], incoming: list[dict], *, prefer_incoming: bool) -> list[dict]:
    merged: dict[tuple[str, str], dict] = {}
    for item in existing:
        merged[(str(item.get("source")), str(item.get("external_id")))] = dict(item)
    for item in incoming:
        key = (str(item.get("source")), str(item.get("external_id")))
        if prefer_incoming or key not in merged:
            merged[key] = dict(item)
    return list(merged.values())


def _merge_records(conn: sqlite3.Connection, keep_id: int, drop_id: int, now: str) -> None:
    if keep_id == drop_id:
        return
    keep_row = conn.execute("SELECT * FROM global_songs WHERE id = ?", (keep_id,)).fetchone()
    drop_row = conn.execute("SELECT * FROM global_songs WHERE id = ?", (drop_id,)).fetchone()
    if keep_row is None or drop_row is None:
        return
    keep = _row_to_dict(keep_row)
    drop = _row_to_dict(drop_row)

    merged_evidence = _merge_evidence(keep.get("evidence") or [], drop.get("evidence") or [], prefer_incoming=False)
    merged_genres = list(dict.fromkeys([*(keep.get("genres") or []), *(drop.get("genres") or [])]))
    fields: dict[str, Any] = {
        "evidence_json": json.dumps(merged_evidence, ensure_ascii=False),
        "genres_json": json.dumps(merged_genres, ensure_ascii=False),
        "updated_at": now,
    }
    for field in (
        "year", "year_date", "year_precision", "year_status", "status_note",
        "mb_recording_id", "mb_release_group_id", "wikidata_qid",
        "deezer_id", "deezer_title", "deezer_artist", "deezer_album",
        "deezer_release_date", "deezer_duration_ms", "deezer_bpm",
        "deezer_preview_url", "deezer_isrc", "deezer_raw_json", "enriched_at",
    ):
        if keep.get(field) in (None, "", []) and drop.get(field) not in (None, "", []):
            fields[field] = drop.get(field)
    assignments = ", ".join(f"{name} = ?" for name in fields)
    conn.execute(f"UPDATE global_songs SET {assignments} WHERE id = ?", (*fields.values(), keep_id))

    conn.execute(
        "UPDATE global_song_keys SET global_song_id = ? WHERE global_song_id = ?",
        (keep_id, drop_id),
    )
    # Move source rows, merging duplicate (database, chart_source) pairs.
    for source in conn.execute(
        "SELECT * FROM global_song_sources WHERE global_song_id = ?", (drop_id,)
    ).fetchall():
        conn.execute(
            "INSERT INTO global_song_sources "
            "(global_song_id, database_name, chart_source, first_seen_at, last_seen_at) "
            "VALUES (?, ?, ?, ?, ?) "
            "ON CONFLICT(global_song_id, database_name, chart_source) DO UPDATE SET "
            "first_seen_at = MIN(first_seen_at, excluded.first_seen_at), "
            "last_seen_at = MAX(last_seen_at, excluded.last_seen_at)",
            (
                keep_id,
                source["database_name"],
                source["chart_source"],
                source["first_seen_at"],
                source["last_seen_at"],
            ),
        )
    conn.execute("DELETE FROM global_songs WHERE id = ?", (drop_id,))


def _upsert_key(
    conn: sqlite3.Connection,
    key_type: str,
    key_value: str,
    global_id: int,
    *,
    now: str,
) -> None:
    if not key_value:
        return
    existing = conn.execute(
        "SELECT global_song_id FROM global_song_keys WHERE key_type = ? AND key_value = ?",
        (key_type, key_value),
    ).fetchone()
    if existing is not None:
        other_id = int(existing["global_song_id"])
        if other_id != global_id:
            _merge_records(conn, global_id, other_id, now)
        conn.execute(
            "INSERT OR REPLACE INTO global_song_keys (key_type, key_value, global_song_id) "
            "VALUES (?, ?, ?)",
            (key_type, key_value, global_id),
        )
    else:
        conn.execute(
            "INSERT INTO global_song_keys (key_type, key_value, global_song_id) VALUES (?, ?, ?)",
            (key_type, key_value, global_id),
        )


def _snapshot_from_song(song: Any) -> dict[str, Any]:
    deezer_tracks = [t for t in song.external_tracks if t.provider == "deezer"]
    track = next((t for t in deezer_tracks if t.is_preferred), None)
    if track is None and deezer_tracks:
        track = deezer_tracks[0]
    evidence = []
    for item in song.evidence:
        if item.source not in AUTO_EVIDENCE_SOURCES:
            continue
        evidence.append(
            {
                "source": item.source,
                "external_id": item.external_id,
                "source_url": item.source_url,
                "proposed_year": item.proposed_year,
                "proposed_date": item.proposed_date,
                "match_score": item.match_score,
                "detail": item.detail,
            }
        )
    raw = track.raw if track is not None and isinstance(track.raw, dict) else None
    isrc = raw.get("isrc") if raw else None
    charts: list[dict[str, Any]] = []
    for entry in getattr(song, "chart_entries", None) or []:
        chart_raw = entry.raw if isinstance(getattr(entry, "raw", None), dict) else {}
        charts.append(
            {
                "source": entry.chart_source or "",
                "chart_name": entry.chart_name,
                "chart_year": int(entry.chart_year) if entry.chart_year is not None else None,
                "chart_date": getattr(entry, "chart_date", None),
                "rank": entry.rank,
                "placement_label": entry.placement_label,
                "category": entry.category,
                "weeks_on_chart": entry.weeks_on_chart,
                "peak_rank": entry.peak_rank,
                "source_url": entry.source_url,
                "external_key": entry.external_key,
                "list_position": chart_raw.get("list_position"),
            }
        )
    clips: list[dict[str, Any]] = []
    for clip in getattr(song, "clips", None) or []:
        clip_path = getattr(clip, "path", None)
        has_file = bool(
            clip.status == "ready"
            and clip_path
            and Path(str(clip_path)).exists()
        )
        clips.append(
            {
                "provider": clip.provider,
                "status": clip.status,
                "video_id": clip.video_id,
                "video_title": clip.video_title,
                "start_s": clip.start_s,
                "length_s": clip.length_s,
                "has_file": has_file,
                "discogs_release_id": getattr(clip, "discogs_release_id", None),
            }
        )
    return {
        "dedupe_key": song_key(song.title, song.artist),
        "title": song.title,
        "artist": song.artist,
        "year": song.year,
        "year_date": song.year_date,
        "year_precision": song.year_precision,
        "year_status": song.year_status,
        "status_note": song.status_note,
        "mb_recording_id": song.mb_recording_id,
        "mb_release_group_id": song.mb_release_group_id,
        "wikidata_qid": song.wikidata_qid,
        "discogs_release_id": getattr(song, "discogs_release_id", None),
        "discogs_url": getattr(song, "discogs_url", None),
        "genres": sorted({genre.slug for genre in song.genres}),
        "deezer_id": str(track.external_id) if track is not None else None,
        "deezer_title": track.title if track is not None else None,
        "deezer_artist": track.artist if track is not None else None,
        "deezer_album": track.album if track is not None else None,
        "deezer_release_date": track.release_date if track is not None else None,
        "deezer_duration_ms": track.duration_ms if track is not None else None,
        "deezer_bpm": track.bpm if track is not None else None,
        "deezer_preview_url": track.preview_url if track is not None else None,
        "deezer_isrc": isrc,
        "deezer_raw": raw,
        "evidence": evidence,
        "charts": charts,
        "clips": clips,
    }


def _current_database_label() -> str:
    try:
        from . import databases, db
        from .config import get_settings as _get

        settings = _get()
        url = db.current_database_url()
        return databases._default_name(url, settings)
    except Exception:  # noqa: BLE001
        return "default"


def current_database_label() -> str:
    """Registry/label of the currently configured database."""
    return _current_database_label()


def _song_has_been_checked(song: Any) -> bool:
    if getattr(song, "year_locked", False):
        return True
    if getattr(song, "mb_recording_id", None):
        return True
    if getattr(song, "year_status", None) in ("verified", "corroborated", "disputed"):
        return True
    for item in getattr(song, "evidence", None) or []:
        if getattr(item, "source", None) in ("musicbrainz", "wikidata"):
            return True
    return False


def record_song(
    session: Any,
    song: Any,
    *,
    database: str | None = None,
    chart_source: str | None = None,
    chart_year: int | None = None,
    checked: bool | None = None,
    settings: Settings | None = None,
    forget_no_deezer: bool = False,
) -> int | None:
    """Upsert a local song into the global index and record its source DB.

    ``forget_no_deezer`` clears an earlier "searched, no Deezer track" marker
    (e.g. when a repair or a provider check is retried deliberately).

    ``checked=None`` infers whether the song already has provider evidence or
    a resolved status; callers can pass ``False`` for raw chart imports and
    ``True`` after a live enrichment pass.
    """
    if song is None or not (getattr(song, "title", None) or getattr(song, "artist", None)):
        return None
    snapshot = _snapshot_from_song(song)
    if not snapshot["dedupe_key"] or snapshot["dedupe_key"] == "|":
        return None
    if checked is None:
        checked = _song_has_been_checked(song)
    now = _now()
    enriched_at = None if forget_no_deezer else (now if checked else None)
    db_label = database or _current_database_label()
    with _LOCK:
        conn = _connect(settings)
        try:
            candidates = _lookup_candidates(
                conn,
                title=snapshot["title"],
                artist=snapshot["artist"],
                deezer_id=snapshot.get("deezer_id"),
                isrc=snapshot.get("deezer_isrc"),
                mb_recording_id=snapshot.get("mb_recording_id"),
            )
            existing = candidates[0] if candidates else None
            if existing is None:
                cursor = conn.execute(
                    "INSERT INTO global_songs ("
                    "dedupe_key, title, artist, year, year_date, year_precision, year_status, "
                    "status_note, mb_recording_id, mb_release_group_id, wikidata_qid, "
                    "discogs_release_id, discogs_url, genres_json, "
                    "deezer_id, deezer_title, deezer_artist, deezer_album, deezer_release_date, "
                    "deezer_duration_ms, deezer_bpm, deezer_preview_url, deezer_isrc, "
                    "deezer_raw_json, evidence_json, charts_json, clips_json, "
                    "enriched_at, created_at, updated_at"
                    ") VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                    (
                        snapshot["dedupe_key"], snapshot["title"], snapshot["artist"],
                        snapshot["year"], snapshot["year_date"], snapshot["year_precision"],
                        snapshot["year_status"], snapshot["status_note"],
                        snapshot["mb_recording_id"], snapshot["mb_release_group_id"],
                        snapshot["wikidata_qid"], snapshot.get("discogs_release_id"),
                        snapshot.get("discogs_url"),
                        json.dumps(snapshot["genres"], ensure_ascii=False),
                        snapshot["deezer_id"], snapshot["deezer_title"], snapshot["deezer_artist"],
                        snapshot["deezer_album"], snapshot["deezer_release_date"],
                        snapshot["deezer_duration_ms"], snapshot["deezer_bpm"],
                        snapshot["deezer_preview_url"], snapshot["deezer_isrc"],
                        json.dumps(snapshot["deezer_raw"], ensure_ascii=False)
                        if snapshot["deezer_raw"] is not None else None,
                        json.dumps(snapshot["evidence"], ensure_ascii=False),
                        json.dumps(snapshot.get("charts") or [], ensure_ascii=False),
                        json.dumps(snapshot.get("clips") or [], ensure_ascii=False),
                        enriched_at, now, now,
                    ),
                )
                global_id = int(cursor.lastrowid)
                existing = None
            else:
                global_id = int(existing["id"])
                # Merge any other candidate records resolved by a different key.
                for other in candidates[1:]:
                    if int(other["id"]) != global_id:
                        _merge_records(conn, global_id, int(other["id"]), now)
                existing_quality = _quality(existing)
                incoming_quality = (
                    1 if enriched_at else 0,
                    STATUS_RANK.get(str(snapshot["year_status"] or ""), 0),
                    1 if snapshot["deezer_id"] else 0,
                    len(snapshot["evidence"]),
                )
                prefer_incoming = checked or incoming_quality >= existing_quality
                merged_evidence = _merge_evidence(
                    existing.get("evidence") or [],
                    snapshot["evidence"],
                    prefer_incoming=prefer_incoming,
                )
                merged_genres = sorted(
                    set(existing.get("genres") or []) | set(snapshot["genres"])
                )
                existing_charts = existing.get("charts") or []
                merged_charts = list(existing_charts)
                seen_charts = {
                    (
                        item.get("source"),
                        item.get("chart_year"),
                        item.get("chart_date"),
                        item.get("rank"),
                        item.get("external_key"),
                    )
                    for item in merged_charts
                }
                for item in snapshot.get("charts") or []:
                    sig = (
                        item.get("source"),
                        item.get("chart_year"),
                        item.get("chart_date"),
                        item.get("rank"),
                        item.get("external_key"),
                    )
                    if sig not in seen_charts:
                        merged_charts.append(item)
                        seen_charts.add(sig)
                existing_clips = existing.get("clips") or []
                merged_clips = list(existing_clips)
                seen_clips = {
                    (item.get("provider"), item.get("video_id"), item.get("status"), item.get("has_file"))
                    for item in merged_clips
                }
                for item in snapshot.get("clips") or []:
                    sig = (item.get("provider"), item.get("video_id"), item.get("status"), item.get("has_file"))
                    if sig not in seen_clips:
                        merged_clips.append(item)
                        seen_clips.add(sig)
                if forget_no_deezer:
                    existing["enriched_at"] = None
                fields: dict[str, Any] = {
                    "evidence_json": json.dumps(merged_evidence, ensure_ascii=False),
                    "genres_json": json.dumps(merged_genres, ensure_ascii=False),
                    "charts_json": json.dumps(merged_charts, ensure_ascii=False),
                    "clips_json": json.dumps(merged_clips, ensure_ascii=False),
                    "updated_at": now,
                }
                if forget_no_deezer and not snapshot["deezer_id"]:
                    fields["enriched_at"] = None
                elif enriched_at and (prefer_incoming or not existing.get("enriched_at")):
                    fields["enriched_at"] = enriched_at
                if prefer_incoming:
                    for field in (
                        "year", "year_date", "year_precision", "year_status", "status_note",
                        "mb_recording_id", "mb_release_group_id", "wikidata_qid",
                        "discogs_release_id", "discogs_url",
                        "deezer_id", "deezer_title", "deezer_artist", "deezer_album",
                        "deezer_release_date", "deezer_duration_ms", "deezer_bpm",
                        "deezer_preview_url", "deezer_isrc", "deezer_raw_json",
                    ):
                        value = snapshot.get(field)
                        if field == "deezer_raw_json":
                            raw = snapshot.get("deezer_raw")
                            value = json.dumps(raw, ensure_ascii=False) if raw is not None else None
                        if value is not None or field not in {"deezer_id", "deezer_title", "deezer_artist"}:
                            fields[field] = value
                else:
                    for field in (
                        "title", "artist", "year", "year_date", "year_precision",
                        "status_note", "mb_recording_id", "mb_release_group_id", "wikidata_qid",
                        "discogs_release_id", "discogs_url",
                        "deezer_id", "deezer_title", "deezer_artist", "deezer_album",
                        "deezer_release_date", "deezer_duration_ms", "deezer_bpm",
                        "deezer_preview_url", "deezer_isrc", "deezer_raw_json",
                    ):
                        if existing.get(field) in (None, "") and snapshot.get(field) is not None:
                            value = snapshot.get(field)
                            if field == "deezer_raw_json":
                                value = json.dumps(snapshot.get("deezer_raw"), ensure_ascii=False)
                            fields[field] = value
                assignments = ", ".join(f"{name} = ?" for name in fields)
                conn.execute(
                    f"UPDATE global_songs SET {assignments} WHERE id = ?",
                    (*fields.values(), global_id),
                )

            for key_type, key_value in _keys_for_record(snapshot):
                _upsert_key(conn, key_type, key_value, global_id, now=now)

            if db_label:
                source_keys = {chart_source or ""}
                source_keys.update(
                    str(item.get("source") or "") for item in snapshot.get("charts") or []
                )
                for source_key in sorted(source_keys):
                    conn.execute(
                        "INSERT INTO global_song_sources "
                        "(global_song_id, database_name, chart_source, first_seen_at, last_seen_at) "
                        "VALUES (?, ?, ?, ?, ?) "
                        "ON CONFLICT(global_song_id, database_name, chart_source) DO UPDATE SET "
                        "last_seen_at = excluded.last_seen_at",
                        (global_id, db_label, source_key, now, now),
                    )
            conn.commit()
            return global_id
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()


def _deezer_info(record: dict[str, Any]) -> dict[str, Any] | None:
    if not record.get("deezer_id"):
        return None
    raw = record.get("deezer_raw")
    release_date = record.get("deezer_release_date")
    hint_year = None
    if release_date and len(str(release_date)) >= 4 and str(release_date)[:4].isdigit():
        hint_year = int(str(release_date)[:4])
    return {
        "deezer_id": str(record["deezer_id"]),
        "title": record.get("deezer_title") or record.get("title") or "",
        "artist": record.get("deezer_artist") or record.get("artist") or "",
        "album": record.get("deezer_album"),
        "release_date": release_date,
        "hint_year": hint_year,
        "duration_ms": record.get("deezer_duration_ms"),
        "bpm": record.get("deezer_bpm"),
        # Preview links expire after ~1 hour; never copy one from the cache.
        "preview_url": None,
        "cached_preview_url": record.get("deezer_preview_url"),
        "isrc": record.get("deezer_isrc"),
        "raw": raw if isinstance(raw, dict) else None,
    }


deezer_info = _deezer_info


def apply_record_to_song(session: Any, song: Any, record: dict[str, Any]) -> dict[str, Any]:
    """Copy cached global enrichment into a local song without network calls."""
    from sqlalchemy import select

    from .collector import service
    from .models import ExternalTrack, Genre

    result: dict[str, Any] = {
        "track_added": False,
        "evidence_updated": 0,
        "genres_added": 0,
        "recomputed": False,
        "track_conflict": None,
    }
    info = _deezer_info(record)
    if info is not None:
        existing_track = session.scalar(
            select(ExternalTrack).where(
                ExternalTrack.provider == "deezer",
                ExternalTrack.external_id == info["deezer_id"],
            )
        )
        if existing_track is not None and existing_track.song_id != song.id:
            result["track_conflict"] = existing_track.song_id
        elif existing_track is None:
            has_deezer = any(t.provider == "deezer" for t in song.external_tracks)
            track = ExternalTrack(
                song_id=song.id,
                provider="deezer",
                external_id=info["deezer_id"],
                title=info["title"] or song.title,
                artist=info["artist"] or song.artist,
                album=info.get("album"),
                release_date=info.get("release_date"),
                duration_ms=info.get("duration_ms"),
                bpm=info.get("bpm"),
                preview_url=info.get("preview_url"),
                is_preferred=not has_deezer,
                discovered_via="global_song_db",
                raw=info.get("raw"),
            )
            song.external_tracks.append(track)
            result["track_added"] = True
            session.flush()
        else:
            # Fill missing preview metadata on an already-linked track.
            if existing_track.preview_url is None and info.get("preview_url"):
                existing_track.preview_url = info["preview_url"]
            if existing_track.album is None and info.get("album"):
                existing_track.album = info["album"]
            if existing_track.release_date is None and info.get("release_date"):
                existing_track.release_date = info["release_date"]
            if existing_track.duration_ms is None and info.get("duration_ms"):
                existing_track.duration_ms = info["duration_ms"]
            if existing_track.raw is None and info.get("raw"):
                existing_track.raw = info.get("raw")

    slugs = [slug for slug in (record.get("genres") or []) if slug]
    if slugs:
        existing_slugs = {genre.slug for genre in song.genres}
        missing = [slug for slug in slugs if slug not in existing_slugs]
        if missing:
            genres = session.scalars(select(Genre).where(Genre.slug.in_(missing))).all()
            for genre in genres:
                song.genres.append(genre)
                result["genres_added"] += 1

    if record.get("mb_recording_id"):
        song.mb_recording_id = record["mb_recording_id"]
    if record.get("mb_release_group_id"):
        song.mb_release_group_id = record["mb_release_group_id"]

    for item in record.get("evidence") or []:
        source = str(item.get("source") or "")
        if source not in AUTO_EVIDENCE_SOURCES:
            continue
        service.upsert_evidence(
            session,
            song.id,
            source=source,
            external_id=str(item.get("external_id") or ""),
            proposed_year=item.get("proposed_year"),
            proposed_date=item.get("proposed_date"),
            source_url=item.get("source_url"),
            match_score=item.get("match_score"),
            detail=item.get("detail"),
        )
        result["evidence_updated"] += 1

    # Source identities cached by the global song database (Discogs release,
    # MusicBrainz recording). They identify the song; they never set a year.
    if record.get("discogs_release_id") and not getattr(song, "discogs_release_id", None):
        song.discogs_release_id = str(record["discogs_release_id"])
        song.discogs_url = record.get("discogs_url")
        result["evidence_updated"] += 1

    if not song.year_locked and (
        result["track_added"] or result["evidence_updated"] or record.get("enriched_at")
    ):
        service.recompute_song_status(session, song)
        result["recomputed"] = True

    session.flush()
    return result


def record_many_songs(
    session: Any,
    songs: Iterable[Any],
    *,
    database: str | None = None,
    checked: bool | None = None,
    settings: Settings | None = None,
) -> dict[str, Any]:
    ids: list[int] = []
    failed = 0
    label = database or _current_database_label()
    for song in songs:
        try:
            recorded = record_song(
                session,
                song,
                database=label,
                checked=checked,
                settings=settings,
            )
            if recorded is not None:
                ids.append(recorded)
        except Exception:  # noqa: BLE001 - keep sync resilient per song
            failed += 1
    return {"recorded": len(ids), "failed": failed, "database": label}


def stats(settings: Settings | None = None, *, recent_checks: int = 5) -> dict[str, Any]:
    current = settings or get_settings()
    with _LOCK:
        conn = _connect(current)
        try:
            songs = int(conn.execute("SELECT COUNT(*) FROM global_songs").fetchone()[0] or 0)
            enriched = int(
                conn.execute(
                    "SELECT COUNT(*) FROM global_songs WHERE enriched_at IS NOT NULL"
                ).fetchone()[0]
                or 0
            )
            with_deezer = int(
                conn.execute(
                    "SELECT COUNT(*) FROM global_songs WHERE deezer_id IS NOT NULL"
                ).fetchone()[0]
                or 0
            )
            with_charts = int(
                conn.execute(
                    "SELECT COUNT(*) FROM global_songs WHERE charts_json IS NOT NULL AND charts_json NOT IN ('', '[]')"
                ).fetchone()[0]
                or 0
            )
            clip_rows = conn.execute(
                "SELECT id, title, artist, deezer_id, clips_json FROM global_songs "
                "WHERE clips_json IS NOT NULL AND clips_json NOT IN ('', '[]') "
                "ORDER BY updated_at DESC, id DESC"
            ).fetchall()
            local_clip_songs: list[dict[str, Any]] = []
            for row in clip_rows:
                clips = _json_loads(row["clips_json"], [])
                if not clips:
                    continue
                local_clip_songs.append(
                    {
                        "id": int(row["id"]),
                        "title": row["title"],
                        "artist": row["artist"],
                        "deezer_id": row["deezer_id"],
                        "clips": clips,
                        "has_local_clip": any(bool(clip.get("has_file")) for clip in clips),
                    }
                )
            status_rows = conn.execute(
                "SELECT year_status, COUNT(*) AS count FROM global_songs GROUP BY year_status"
            ).fetchall()
            source_rows = conn.execute(
                "SELECT database_name, chart_source, COUNT(*) AS songs, "
                "MAX(last_seen_at) AS last_seen FROM global_song_sources "
                "GROUP BY database_name, chart_source ORDER BY database_name, chart_source"
            ).fetchall()
            key_rows = conn.execute(
                "SELECT key_type, COUNT(*) AS count FROM global_song_keys GROUP BY key_type"
            ).fetchall()
            checks = conn.execute(
                "SELECT id, checked_at, database_name, total_songs, matched_songs, "
                "duplicate_groups, missing_songs FROM global_checks "
                "ORDER BY id DESC LIMIT ?",
                (recent_checks,),
            ).fetchall()
            return {
                "path": str(desktop_path(current)),
                "total_songs": songs,
                "enriched_songs": enriched,
                "songs_with_deezer": with_deezer,
                "songs_with_charts": with_charts,
                "songs_with_local_clips": sum(1 for item in local_clip_songs if item["has_local_clip"]),
                "local_clip_songs": local_clip_songs[:100],
                "duplicate_keys": max(0, sum(int(row["count"] or 0) for row in key_rows) - songs),
                "statuses": {str(row["year_status"]): int(row["count"]) for row in status_rows},
                "key_counts": {str(row["key_type"]): int(row["count"]) for row in key_rows},
                "sources": [
                    {
                        "database": row["database_name"],
                        "chart_source": row["chart_source"] or None,
                        "songs": int(row["songs"]),
                        "last_seen": row["last_seen"],
                    }
                    for row in source_rows
                ],
                "recent_checks": [
                    {
                        "id": int(row["id"]),
                        "checked_at": row["checked_at"],
                        "database": row["database_name"],
                        "total_songs": int(row["total_songs"]),
                        "matched_songs": int(row["matched_songs"]),
                        "duplicate_groups": int(row["duplicate_groups"]),
                        "missing_songs": int(row["missing_songs"]),
                    }
                    for row in checks
                ],
            }
        finally:
            conn.close()


def check_database(
    session: Any,
    *,
    database: str | None = None,
    settings: Settings | None = None,
    record_check: bool = True,
) -> dict[str, Any]:
    """Check a local database against the global song index and local duplicates."""
    from collections import defaultdict

    from sqlalchemy import func, select
    from sqlalchemy.orm import selectinload

    from .models import ChartEntry, Song

    current = settings or get_settings()
    label = database or _current_database_label()
    songs = list(
        session.scalars(
            select(Song).options(
                selectinload(Song.external_tracks),
                selectinload(Song.evidence),
                selectinload(Song.genres),
                selectinload(Song.clips),
                selectinload(Song.chart_entries),
            ).order_by(Song.id)
        ).all()
    )
    by_key: dict[str, list[Song]] = defaultdict(list)
    matched = 0
    missing = 0
    enriched_by_global = 0
    missing_examples: list[dict[str, Any]] = []
    with _LOCK:
        conn = _connect(current)
        try:
            for song in songs:
                key = song_key(song.title, song.artist)
                if key and key != "|":
                    by_key[key].append(song)
                track = song.preferred_track
                deezer_id = (
                    str(track.external_id)
                    if track is not None and track.provider == "deezer"
                    else None
                )
                record = None
                candidates = _lookup_candidates(
                    conn,
                    title=song.title,
                    artist=song.artist,
                    deezer_id=deezer_id,
                    mb_recording_id=song.mb_recording_id,
                )
                record = candidates[0] if candidates else None
                if record is not None:
                    matched += 1
                    if record.get("enriched_at"):
                        enriched_by_global += 1
                else:
                    missing += 1
                    if len(missing_examples) < 25:
                        missing_examples.append(
                            {
                                "song_id": song.id,
                                "artist": song.artist,
                                "title": song.title,
                                "deezer_id": deezer_id,
                            }
                        )
        finally:
            conn.close()

    duplicate_groups = []
    for key, members in sorted(by_key.items()):
        if len(members) > 1:
            duplicate_groups.append(
                {
                    "key": key,
                    "song_ids": [member.id for member in members],
                    "labels": [f"{member.artist} — {member.title}" for member in members],
                }
            )

    by_source_rows = session.execute(
        select(ChartEntry.chart_source, func.count(ChartEntry.id)).group_by(ChartEntry.chart_source)
    ).all()
    report = {
        "database": label,
        "checked_at": _now(),
        "local_songs": len(songs),
        "unique_song_keys": len(by_key),
        "matched_global": matched,
        "missing_from_global": missing,
        "missing_examples": missing_examples,
        "global_enriched_matches": enriched_by_global,
        "local_duplicate_groups": len(duplicate_groups),
        "local_duplicates": duplicate_groups[:50],
        "chart_entries": int(session.scalar(select(func.count(ChartEntry.id))) or 0),
        "chart_sources": {str(source): int(count) for source, count in by_source_rows},
        "local_clips": sum(
            1
            for song in songs
            if any(clip.status == "ready" and clip.path for clip in song.clips)
        ),
        "local_statuses": {
            str(status): int(count)
            for status, count in session.execute(
                select(Song.year_status, func.count(Song.id)).group_by(Song.year_status)
            ).all()
        },
    }
    if record_check:
        with _LOCK:
            conn = _connect(current)
            try:
                conn.execute(
                    "INSERT INTO global_checks "
                    "(checked_at, database_name, total_songs, matched_songs, duplicate_groups, "
                    "missing_songs, details_json) VALUES (?, ?, ?, ?, ?, ?, ?)",
                    (
                        report["checked_at"], label, report["local_songs"], matched,
                        len(duplicate_groups), missing, json.dumps(report, ensure_ascii=False),
                    ),
                )
                conn.commit()
            finally:
                conn.close()
    return report
