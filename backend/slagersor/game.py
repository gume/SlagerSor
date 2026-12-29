"""Single-phone party game ("one phone + paper") on top of the catalogs.

A game session draws a filtered, shuffled deck from *any* of the catalog
databases (plus the shared global song DB for extra metadata). Every round
plays one secret song; the client never receives its metadata, only an opaque
token which resolves to a short-lived Deezer preview URL. The player guesses
whether the song is newer or older than the song's default playback date,
optionally with one extra "date challenge" round. Only at reveal does the
session return the artist, title and year.

Persistence: a small SQLite file (``data/game/sessions.db``) so the server can
be restarted mid-party without losing the game.
"""

from __future__ import annotations

import json
import random
import re
import sqlite3
import threading
import uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Iterable

from . import databases, global_store
from .config import Settings, get_settings

# Game variants
GAME_CHAIN = "chain"  # SlágerLánc: newer/older guesses, moving anchor
GAME_SORT = "sort"  # SlágerSor: sort the songs yourself (one phone + paper)
GAME_KINDS = (GAME_CHAIN, GAME_SORT)
SORT_DEAL_MODES = ("random", "in_year")

TOKEN_TTL_S = 55 * 60  # Deezer preview links live about an hour
PREVIEW_FRESH_S = 10 * 60
DEFAULT_ROUNDS = 10
MAX_ROUNDS = 40
PLAYABLE_STATUSES = ("verified", "corroborated")
# What can be played: verified/corroborated (known year) and, optionally,
# disputed songs (sources disagree). Unverified songs have no trustworthy year.
GAME_STATUSES = ("verified", "corroborated", "disputed")
DISPUTED_STATUS = "disputed"
NO_RANK_SOURCES = ("de_number_ones", "uk_top10_ranked")  # order-only lists

_SCHEMA = """
CREATE TABLE IF NOT EXISTS game_sessions (
    id TEXT PRIMARY KEY,
    status TEXT NOT NULL,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    finished_at TEXT,
    config_json TEXT NOT NULL,
    deck_json TEXT NOT NULL,
    rounds_json TEXT NOT NULL,
    used_json TEXT NOT NULL DEFAULT '[]',
    seed_json TEXT,
    player_score REAL NOT NULL DEFAULT 0,
    computer_score REAL NOT NULL DEFAULT 0
);
CREATE TABLE IF NOT EXISTS game_tokens (
    token TEXT PRIMARY KEY,
    session_id TEXT NOT NULL,
    song_id INTEGER NOT NULL,
    database_name TEXT NOT NULL,
    deezer_id TEXT,
    preview_url TEXT,
    preview_at TEXT,
    preview_ok INTEGER,
    created_at TEXT NOT NULL,
    expires_at TEXT NOT NULL
);
"""

_LOCK = threading.RLock()
_INITIALIZED: set[str] = set()
_SUMMARY_CACHE: dict[str, tuple[tuple[float, int], list[dict[str, Any]] | None]] = {}
_SUMMARY_LOCK = threading.Lock()


# ---------------------------------------------------------------------------
# Small helpers


def _now() -> str:
    return datetime.now(timezone.utc).replace(tzinfo=None).isoformat(timespec="seconds")


_now_dt = _now


def sessions_path(settings: Settings | None = None) -> Path:
    current = settings or get_settings()
    return Path(current.data_dir) / "game" / "sessions.db"


def _connect(settings: Settings | None = None) -> sqlite3.Connection:
    path = sessions_path(settings)
    path.parent.mkdir(parents=True, exist_ok=True)
    connection = sqlite3.connect(str(path), timeout=30)
    connection.row_factory = sqlite3.Row
    key = str(path.resolve())
    if key not in _INITIALIZED:
        with _LOCK:
            if key not in _INITIALIZED:
                connection.executescript(_SCHEMA)
                _INITIALIZED.add(key)
    return connection


def reset_for_tests() -> None:
    with _LOCK:
        _INITIALIZED.clear()


# ---------------------------------------------------------------------------
# Dates: the game compares year (+ month/day when known) of the secret song
# with the "default playback date" shown to the player.


def parse_partial_date(value: str | None) -> tuple[int, int | None, int | None] | None:
    """Parse ``YYYY``, ``YYYY-MM`` or ``YYYY-MM-DD`` (MusicBrainz style)."""
    if not value:
        return None
    match = re.match(r"^(\d{4})(?:-(\d{2})(?:-(\d{2}))?)?$", str(value).strip())
    if not match:
        return None
    return (
        int(match.group(1)),
        int(match.group(2)) if match.group(2) else None,
        int(match.group(3)) if match.group(3) else None,
    )


def date_key(components: dict[str, Any]) -> tuple[int, int, int]:
    """Sortable key; unknown month/day sort after a known one in the same year."""
    return (
        int(components["year"]),
        int(components.get("month") or 0),
        int(components.get("day") or 0),
    )


def default_date_for_year(year: int) -> dict[str, Any]:
    """Mid-year default when the catalog only knows the year.

    Both sides of a guess then use the same (year-only) precision, so a
    year-only song is neither luckily nor unfairly "newer".
    """
    return {"year": int(year), "month": 0, "day": 0, "precision": "year"}


def song_date(song: dict[str, Any]) -> dict[str, Any]:
    """Best-known date of the secret song (from the catalog release data)."""
    parsed = parse_partial_date(song.get("year_date"))
    year = int(song["year"])
    if parsed is None or parsed[0] != year:
        return default_date_for_year(year)
    _, month, day = parsed
    # Sanity bounds: avoid nonsense from upstream data.
    if month is not None and not (1 <= month <= 12):
        month = None
    if day is not None and not (1 <= day <= 31):
        day = None
    if day and not month:
        month = 6
    if month and day:
        return {"year": year, "month": month, "day": day, "precision": "day"}
    if month:
        return {"year": year, "month": month, "day": 0, "precision": "month"}
    return default_date_for_year(year)


def _compare(
    secret: dict[str, Any],
    reference: dict[str, Any],
    guess_year: int | None = None,
    guess_month: int | None = None,
    guess_day: int | None = None,
) -> int:
    """-1 secret is older, 0 equal (unresolvable if precision differs), 1 newer.

    ``guess_*`` override the reference components (date challenge); missing
    components fall back to the same precision rules as the default date.
    """
    if guess_year is None:
        ref_year = int(reference["year"])
        ref_month = int(reference.get("month") or 0)
        ref_day = int(reference.get("day") or 0)
        precision = str(reference.get("precision") or "year")
    else:
        ref_year = int(guess_year)
        ref_month = int(guess_month or 0)
        ref_day = int(guess_day or 0)
        precision = "day" if ref_month and ref_day else "month" if ref_month else "year"
    compare_month = precision in ("month", "day")
    compare_day = precision == "day"
    secret_key = (
        int(secret["year"]),
        int(secret.get("month") or 0) if compare_month else 0,
        int(secret.get("day") or 0) if compare_day else 0,
    )
    reference_key = (
        ref_year,
        ref_month if compare_month else 0,
        ref_day if compare_day else 0,
    )
    if secret_key > reference_key:
        return 1
    if secret_key < reference_key:
        return -1
    return 0


# ---------------------------------------------------------------------------
# Default playback date (the anchor a player compares against)


def floor_date(config: dict[str, Any]) -> dict[str, Any]:
    years = config["years"]
    # Boundary years usually have no known month/day either; compare by year.
    return {"year": int(years["from"]), "month": 0, "day": 0, "precision": "year"}


def _config_seed_mode(config: dict[str, Any]) -> tuple[str, int | None]:
    return str(config.get("seed_mode") or "random"), config.get("seed_year")


# ---------------------------------------------------------------------------
# Pool building over several catalog databases


def _name_for_catalog_path(path_value: str) -> str:
    """Registry name of a catalog file (session tokens store the file path)."""
    target = Path(str(path_value))
    for item in databases.list_databases(include_counts=False):
        item_path = databases._sqlite_path(item["url"])
        if item_path is not None and item_path.resolve() == target.resolve():
            return item["name"]
    return target.stem


def _catalog_path(name: str) -> Path | None:
    """SQLite file of a registry name, without creating a new empty database."""
    current = get_settings()
    known = {item["name"]: item for item in databases.list_databases(current, include_counts=False)}
    item = known.get(name)
    if item is not None:
        return databases._sqlite_path(item["url"])
    if databases.is_valid_database_name(name):
        candidate = databases.database_dir(current) / f"{name}.db"
        return candidate
    return databases._sqlite_path(databases.resolve_database(name)) if "://" in name else Path(name)


def _summary_cache(name: str, path: Path) -> tuple[list[dict[str, Any]] | None, tuple[float, int] | None]:
    """One catalog scan per mtime/size change (the summary is read often)."""
    try:
        stat = path.stat()
    except OSError:
        return None, None
    signature = (float(stat.st_mtime), int(stat.st_size))
    with _SUMMARY_LOCK:
        cached = _SUMMARY_CACHE.get(str(path))
    if cached is not None and cached[0] == signature:
        return cached[1], signature
    songs = _read_catalog_uncached(name, path)
    with _SUMMARY_LOCK:
        _SUMMARY_CACHE[str(path)] = (signature, songs)
    return songs, signature


def _read_catalog(name: str) -> list[dict[str, Any]] | None:
    path = _catalog_path(name)
    if path is None:
        return None
    songs, _ = _summary_cache(name, path)
    return [dict(song, charts=list(song["charts"])) for song in songs] if songs else None


def _read_catalog_uncached(name: str, path: Path) -> list[dict[str, Any]] | None:
    path = _catalog_path(name)
    if path is None or not path.exists():
        return None
    try:
        connection = sqlite3.connect(f"file:{path}?mode=ro", uri=True, timeout=5)
    except sqlite3.Error:
        return None
    connection.row_factory = sqlite3.Row
    try:
        song_rows = connection.execute(
            "SELECT id, title, artist, year, year_date, year_status, year_locked, "
            "scope, active FROM songs"
        ).fetchall()
        track_rows = connection.execute(
            "SELECT song_id, external_id, raw FROM external_tracks "
            "WHERE provider = 'deezer' AND is_preferred = 1"
        ).fetchall()
        try:
            entry_rows = connection.execute(
                "SELECT song_id, chart_source, chart_name, chart_year, chart_date, rank, raw "
                "FROM chart_entries"
            ).fetchall()
        except sqlite3.Error:
            entry_rows = connection.execute(
                "SELECT song_id, chart_source, chart_name, chart_year, NULL AS chart_date, rank, raw "
                "FROM chart_entries"
            ).fetchall()
        try:
            clip_rows = connection.execute(
                "SELECT song_id, path FROM song_clips WHERE provider = 'youtube' "
                "AND status = 'ready' AND path IS NOT NULL"
            ).fetchall()
        except sqlite3.Error:
            clip_rows = []  # catalogs created before the clip migration
        meta: dict[str, Any] = {}
        try:
            meta_row = connection.execute(
                "SELECT chart_name, chart_source, chart_date, rank_type FROM database_meta "
                "WHERE id = 1"
            ).fetchone()
        except sqlite3.Error:
            meta_row = None  # catalogs created before the metadata migration
        if meta_row is not None:
            meta = {
                "chart_name": meta_row["chart_name"],
                "chart_source": meta_row["chart_source"],
                "chart_date": meta_row["chart_date"],
                "rank_type": meta_row["rank_type"],
            }
    except sqlite3.Error:
        connection.close()
        return None
    tracks: dict[int, dict[str, Any]] = {}
    for row in track_rows:
        raw: dict[str, Any] = {}
        if row["raw"]:
            try:
                raw = json.loads(row["raw"])
            except (TypeError, ValueError):
                raw = {}
        tracks[int(row["song_id"])] = {
            "deezer_id": str(row["external_id"]),
            "isrc": raw.get("isrc") or "",
        }
    clip_paths: dict[int, str] = {}
    for row in clip_rows:
        path_value = Path(str(row["path"]))
        if path_value.exists() and path_value.stat().st_size > 1024:
            clip_paths[int(row["song_id"])] = str(path_value)
    entries: dict[int, list[dict[str, Any]]] = {}
    for row in entry_rows:
        raw = {}
        if row["raw"]:
            try:
                raw = json.loads(row["raw"])
            except (TypeError, ValueError):
                raw = {}
        entries.setdefault(int(row["song_id"]), []).append(
            {
                "source": row["chart_source"],
                "chart_name": row["chart_name"],
                "chart_year": int(row["chart_year"]),
                "chart_date": row["chart_date"],
                "rank": row["rank"],
                "list_position": raw.get("list_position"),
            }
        )
    songs: list[dict[str, Any]] = []
    for row in song_rows:
        song_id = int(row["id"])
        track = tracks.get(song_id)
        songs.append(
            {
                "id": song_id,
                "database": name,
                "title": row["title"],
                "artist": row["artist"],
                "year": row["year"],
                "year_date": row["year_date"],
                "year_status": row["year_status"],
                "year_locked": bool(row["year_locked"]),
                "scope": row["scope"],
                "active": bool(row["active"]),
                "deezer_id": track["deezer_id"] if track else None,
                "isrc": track["isrc"] if track else "",
                "clip_path": clip_paths.get(song_id),
                "charts": entries.get(song_id, []),
                "chart": meta,
            }
        )
    connection.close()
    return songs


def _global_release_dates(deezer_ids: Iterable[str]) -> dict[str, str]:
    ids = {str(item) for item in deezer_ids if item}
    if not ids:
        return {}
    result: dict[str, str] = {}
    with global_store._LOCK:
        connection = global_store._connect()
        try:
            for deezer_id in ids:
                row = connection.execute(
                    "SELECT deezer_release_date FROM global_songs "
                    "WHERE deezer_id = ? ORDER BY updated_at DESC LIMIT 1",
                    (deezer_id,),
                ).fetchone()
                if row and row["deezer_release_date"]:
                    result[deezer_id] = str(row["deezer_release_date"])
        finally:
            connection.close()
    return result


def _global_deezer_lookup(songs: list[dict[str, Any]]) -> None:
    missing = [song for song in songs if not song.get("deezer_id")]
    if not missing:
        return
    with global_store._LOCK:
        connection = global_store._connect()
        try:
            for song in missing:
                key = global_store.song_key(song["title"], song["artist"])
                row = connection.execute(
                    "SELECT deezer_id, deezer_isrc, deezer_release_date FROM global_songs "
                    "WHERE deezer_id IS NOT NULL AND id IN ("
                    " SELECT global_song_id FROM global_song_keys "
                    " WHERE key_type = 'norm' AND key_value = ?"
                    ") ORDER BY updated_at DESC LIMIT 1",
                    (key,),
                ).fetchone()
                if row:
                    song["deezer_id"] = str(row["deezer_id"])
                    song["isrc"] = row["deezer_isrc"] or song.get("isrc") or ""
                    song["deezer_release_date"] = row["deezer_release_date"]
        finally:
            connection.close()


def _database_chart(songs: list[dict[str, Any]]) -> dict[str, Any] | None:
    """The single chart this database is built on (one chart per database)."""
    for song in songs:
        meta = song.get("chart")
        if meta and (meta.get("chart_name") or meta.get("chart_source")):
            return dict(meta)
    # Older catalogs have no metadata: infer from the entries.
    for song in songs:
        for entry in song.get("charts") or []:
            return {
                "chart_name": entry.get("chart_name") or entry.get("source"),
                "chart_source": entry.get("source"),
                "chart_date": None,
                "rank_type": None,
            }
    return None


def _source_breakdown(songs: list[dict[str, Any]]) -> list[dict[str, Any]]:
    sources: dict[str, dict[str, Any]] = {}
    for song in songs:
        for entry in song.get("charts") or []:
            key = str(entry["source"])
            item = sources.setdefault(
                key,
                {
                    "source": key,
                    "chart_name": entry.get("chart_name"),
                    "entries": 0,
                    "years": set(),
                },
            )
            if not item.get("chart_name") and entry.get("chart_name"):
                item["chart_name"] = entry.get("chart_name")
            item["entries"] += 1
            item["years"].add(int(entry["chart_year"]))
    result = []
    for item in sources.values():
        years = sorted(item.pop("years"))
        result.append(
            {
                **item,
                "years": years,
                "year_from": years[0] if years else None,
                "year_to": years[-1] if years else None,
            }
        )
    return sorted(result, key=lambda item: -item["entries"])


def _overview(songs: list[dict[str, Any]]) -> dict[str, Any]:
    playable = [song for song in songs if _playable(song) and song.get("year") is not None]
    years = sorted(int(song["year"]) for song in songs if song.get("year") is not None)
    playable_years = sorted(int(song["year"]) for song in playable)
    streams = sum(
        1
        for song in playable
        if any(song["year_status"] in PLAYABLE_STATUSES and song["active"] for _ in [0])
    )
    charted = [song for song in songs if song.get("charts")]
    statuses: dict[str, int] = {}
    for song in songs:
        if not song.get("active") or song.get("year") is None:
            continue
        status = str(song.get("year_status"))
        if status in GAME_STATUSES:
            statuses[status] = statuses.get(status, 0) + 1
    return {
        "statuses": statuses,
        "song_count": len(songs),
        "playable_count": len([song for song in playable if song["year_status"] in PLAYABLE_STATUSES and song["active"]]),
        "streamable_count": len([song for song in playable if song["year_status"] in PLAYABLE_STATUSES and song["active"]]),
        "charted_count": len(charted),
        "year_from": years[0] if years else None,
        "year_to": years[-1] if years else None,
        "playable_year_from": playable_years[0] if playable_years else None,
        "playable_year_to": playable_years[-1] if playable_years else None,
        "chart": _database_chart(songs),
        "sources": _source_breakdown(songs),
        "_streams": streams,
    }


def available_databases() -> list[dict[str, Any]]:
    """Every discovered catalog with the game-relevant facts for the setup screen."""
    items = []
    for item in databases.list_databases(include_counts=False):
        name = item["name"]
        path = _catalog_path(name)
        songs = _read_catalog(name)
        if songs is None or path is None:
            items.append(
                {
                    "name": name,
                    "active": bool(item.get("active")),
                    "path": item.get("path"),
                    "status": "missing",
                    "version": None,
                    "overview": _overview([]),
                }
            )
            continue
        # Rows with updated_at for the version stamp (kept separate, read directly).
        stamps: list[dict[str, Any]] = []
        try:
            connection = sqlite3.connect(f"file:{path}?mode=ro", uri=True, timeout=5)
            try:
                stamps = connection.execute(
                    "SELECT updated_at FROM songs WHERE updated_at IS NOT NULL"
                ).fetchall()
            finally:
                connection.close()
        except sqlite3.Error:
            stamps = []
        version = (
            max(str(row[0]) for row in stamps)[:10].replace("-", "") if stamps else ""
        )
        overview = _overview(songs)
        overview.pop("_streams", None)
        items.append(
            {
                "name": name,
                "active": bool(item.get("active")),
                "path": str(path),
                "status": "ok",
                "version": f"v{version}" if version else None,
                "overview": overview,
            }
        )
    return items


def normalize_config(config: dict[str, Any] | None) -> dict[str, Any]:
    data = dict(config or {})
    kind = str(data.get("kind") or GAME_CHAIN)
    if kind not in GAME_KINDS:
        kind = GAME_CHAIN
    deal_mode = str(data.get("deal_mode") or "random")
    if deal_mode in ("year", "era"):  # older names
        deal_mode = "random" if deal_mode == "year" else "in_year"
    if deal_mode not in SORT_DEAL_MODES:
        deal_mode = "random"
    try:
        deal_year = int(data["deal_year"]) if str(data.get("deal_year") or "").isdigit() else None
    except (TypeError, ValueError):
        deal_year = None
    deal_window = 0
    chosen = [str(item) for item in (data.get("databases") or []) if str(item).strip()]
    if not chosen:
        chosen = [databases.databases_payload()["active"]["name"]]
    years = data.get("years") or {}
    try:
        year_from = int(years.get("from") or 1900)
        year_to = int(years.get("to") or 2100)
    except (TypeError, ValueError):
        year_from, year_to = 1900, 2100
    if year_from > year_to:
        year_from, year_to = year_to, year_from
    scopes = [scope for scope in (data.get("scopes") or []) if scope in ("hu", "intl")]
    try:
        rounds = int(data.get("rounds") or DEFAULT_ROUNDS)
    except (TypeError, ValueError):
        rounds = DEFAULT_ROUNDS
    charts: list[dict[str, Any]] = []
    for item in data.get("charts") or []:
        try:
            top = int(item.get("top") or 0)
        except (TypeError, ValueError):
            top = 0
        charts.append(
            {
                "source": str(item.get("source") or "").strip() or None,
                "top": max(0, min(100, top)),
            }
        )
    raw_db_years = data.get("database_years") or {}
    database_years: dict[str, dict[str, int]] = {}
    for name in chosen:
        value = raw_db_years.get(name) or {}
        try:
            start = int(value.get("from") or year_from)
            end = int(value.get("to") or year_to)
        except (TypeError, ValueError):
            start, end = year_from, year_to
        database_years[name] = {"from": min(start, end), "to": max(start, end)}
    if not database_years:
        database_years[chosen[0]] = {"from": year_from, "to": year_to}
    span_from = min(item["from"] for item in database_years.values())
    span_to = max(item["to"] for item in database_years.values())
    return {
        "kind": kind,
        "deal_mode": deal_mode,
        "deal_year": deal_year,
        "deal_window": 0,
        "reveal_years": bool(data.get("reveal_years", True)),
        "statuses": list(
            dict.fromkeys(
                status
                for status in (data.get("statuses") or PLAYABLE_STATUSES)
                if status in GAME_STATUSES
            )
        )
        or list(PLAYABLE_STATUSES),
        "databases": chosen,
        "years": {"from": span_from, "to": span_to},
        "database_years": database_years,
        "scopes": scopes or ["hu", "intl"],
        "charts": charts,
        "chart_years": {
            str(source): sorted({int(year) for year in years if str(year).isdigit()})
            for source, years in (data.get("chart_years") or {}).items()
            if isinstance(years, (list, tuple, set))
        },
        "chart_year_ranges": {
            str(source): {
                "from": int(value.get("from", year_from)),
                "to": int(value.get("to", year_to)),
            }
            for source, value in (data.get("chart_year_ranges") or {}).items()
            if isinstance(value, dict)
        },
        "rounds": max(1, min(rounds, MAX_ROUNDS)),
        "seed_mode": str(data.get("seed_mode") or "random"),
        "seed_year": int(data["seed_year"]) if str(data.get("seed_year") or "").isdigit() else None,
        "rand_period": "period",
        "rand_start": "period",
    }


def _entry_matches(
    entry: dict[str, Any],
    year: int,
    filters: list[dict[str, Any]],
    years_by_source: dict[str, list[int]],
    ranges_by_source: dict[str, dict[str, int]] | None = None,
    db_chart: dict[str, Any] | None = None,
) -> bool:
    if entry["source"] in NO_RANK_SOURCES:
        return False
    if int(entry["chart_year"]) != year:
        return False
    db_source = (db_chart or {}).get("chart_source")
    for filt in filters:
        if filt.get("source") and entry["source"] != filt["source"] and entry["source"] != db_source:
            continue
        allowed_years = years_by_source.get(entry["source"]) or []
        if allowed_years and year not in allowed_years:
            continue
        bounds = (ranges_by_source or {}).get(entry["source"])
        if bounds and not (int(bounds["from"]) <= year <= int(bounds["to"])):
            continue
        top = int(filt.get("top") or 0)
        if top and (entry.get("rank") is None or int(entry["rank"]) > top):
            continue
        return True
    return False


def _allowed_statuses(config: dict[str, Any]) -> tuple[str, ...]:
    allowed = [status for status in (config.get("statuses") or PLAYABLE_STATUSES) if status in GAME_STATUSES]
    if DISPUTED_STATUS not in allowed:
        # Disputed only joins when it was explicitly chosen on the first screen.
        allowed = [status for status in allowed if status != DISPUTED_STATUS]
    if "verified" in allowed or "corroborated" in allowed:
        base = [status for status in PLAYABLE_STATUSES if status in allowed]
    else:
        base = []
    if DISPUTED_STATUS in (config.get("statuses") or []):
        base.append(DISPUTED_STATUS)
    return tuple(dict.fromkeys(base))


def _matches(
    song: dict[str, Any],
    config: dict[str, Any],
    *,
    seed: bool = False,
    allow_unplayed_charts: bool = False,
) -> bool:
    if song.get("year") is None or not song.get("active"):
        return False
    if song["year_status"] not in _allowed_statuses(config):
        return False
    if song["database"] not in config["databases"]:
        return False
    # Per-database years (fallback: the global boundary years).
    db_years = config.get("database_years") or {}
    db_range = db_years.get(song["database"]) or config["years"]
    if not (int(db_range["from"]) <= int(song["year"]) <= int(db_range["to"])):
        return False
    years = config["years"]
    if not (int(years["from"]) <= int(song["year"]) <= int(years["to"])):
        return False
    if song["scope"] not in config["scopes"]:
        return False
    if seed:
        return True
    filters = config.get("charts") or []
    if allow_unplayed_charts and not filters:
        # Setup preview: the catalog has a charted, playable, previewable song.
        return _playable(song)
    if not filters:
        return False
    years_by_source = config.get("chart_years") or {}
    ranges_by_source = config.get("chart_year_ranges") or {}
    db_chart = song.get("chart") or None
    return any(
        _entry_matches(
            entry, int(song["year"]), filters, years_by_source, ranges_by_source, db_chart
        )
        for entry in song["charts"]
    )


def build_pool(
    config: dict[str, Any],
    *,
    seed_song: dict[str, Any] | None = None,
    allow_unplayed_charts: bool = False,
) -> list[dict[str, Any]]:
    """Union of the selected databases, deduplicated across databases.

    The same recording can sit in several catalogs (e.g. a Billboard song that
    is also a German number one). Songs are keyed by normalized artist+title,
    Deezer id and ISRC; the first (database order) copy wins and missing
    placements/images are merged from the siblings.
    """
    config = normalize_config(config)
    merged: list[dict[str, Any]] = []
    by_key: dict[str, dict[str, Any]] = {}
    # Guard against the same recording arriving twice through different keys
    # (e.g. the same Deezer id indexed under two spellings) or shops that store
    # one id twice: the deck must never deal a song twice.
    for name in config["databases"]:
        songs = _read_catalog(name)
        if songs is None:
            continue
        for song in songs:
            if not _matches(song, config, allow_unplayed_charts=allow_unplayed_charts):
                continue
            song.setdefault("databases", [name])
            keys = [f"norm:{global_store.song_key(song['title'], song['artist'])}"]
            if song.get("deezer_id"):
                keys.append(f"deezer:{song['deezer_id']}")
            if song.get("isrc"):
                keys.append(f"isrc:{song['isrc']}")
            existing = next((by_key[key] for key in keys if key in by_key), None)
            if existing is None:
                by_key.update({key: song for key in keys})
                merged.append(song)
                continue
            for field in ("deezer_id", "isrc"):
                if not existing.get(field) and song.get(field):
                    existing[field] = song[field]
            if not existing.get("clip_path") and song.get("clip_path"):
                existing["clip_path"] = song["clip_path"]
            if song["database"] not in existing["databases"]:
                existing["databases"].append(song["database"])
            seen = {
                (entry["source"], int(entry["chart_year"]), entry.get("rank"))
                for entry in existing["charts"]
            }
            for entry in song["charts"]:
                sig = (entry["source"], int(entry["chart_year"]), entry.get("rank"))
                if sig not in seen:
                    existing["charts"].append(entry)
                    seen.add(sig)
    if seed_song and seed_song.get("deezer_id"):
        pass
    _global_deezer_lookup(merged)
    # Collapse records that ended up sharing a Deezer id (older imports).
    seen_tracks: dict[str, dict[str, Any]] = {}
    unique: list[dict[str, Any]] = []
    for song in merged:
        deezer_id = str(song.get("deezer_id") or "")
        if deezer_id and deezer_id in seen_tracks:
            keep = seen_tracks[deezer_id]
            for other in song.get("databases") or []:
                if other not in keep.setdefault("databases", []):
                    keep["databases"].append(other)
            continue
        if deezer_id:
            seen_tracks[deezer_id] = song
        unique.append(song)
    merged = unique
    # One song id must not appear twice either (a shared cache may hand out the
    # same song object twice); keep the first copy.
    seen_ids: set[int] = set()
    deduped: list[dict[str, Any]] = []
    for song in merged:
        song_id = int(song["id"])
        if song_id in seen_ids:
            continue
        seen_ids.add(song_id)
        deduped.append(song)
    merged = deduped
    dates = _global_release_dates(song.get("deezer_id") for song in merged)
    # Playback default requirement: only songs whose release date is actually
    # known (year, or year+month, or full date) against the selected boundary
    # years. Songs whose known date would land exactly on the default date are
    # excluded, because "newer or older" could not be answered correctly.
    known_dates: dict[str, str | None] = {}
    for song in merged:
        release_date = song.get("deezer_release_date") or dates.get(song.get("deezer_id") or "")
        parsed = parse_partial_date(release_date)
        if parsed and parsed[0] == int(song["year"]) and (parsed[1] or parsed[2]):
            song["year_date"] = release_date
        elif not song.get("year_date"):
            song["year_date"] = str(int(song["year"]))
        song["date"] = song_date(song)
        known_dates[song["id"]] = release_date
    has_global_date = any(parsed for parsed in (parse_partial_date(v) for v in known_dates.values()))
    if not has_global_date:
        pass
    return merged


def _playable(song: dict[str, Any]) -> bool:
    """Playable = Deezer stream available, or a downloaded preview clip."""
    return bool(song.get("deezer_id") or song.get("clip_path"))


# ---------------------------------------------------------------------------
# Session storage


def _load_row(session_id: str) -> dict[str, Any]:
    connection = _connect()
    try:
        row = connection.execute(
            "SELECT * FROM game_sessions WHERE id = ?", (session_id,)
        ).fetchone()
    finally:
        connection.close()
    if row is None:
        raise KeyError(f"Game {session_id} not found")
    return {
        "id": row["id"],
        "status": row["status"],
        "created_at": row["created_at"],
        "updated_at": row["updated_at"],
        "finished_at": row["finished_at"],
        "config": json.loads(row["config_json"]),
        "deck": json.loads(row["deck_json"]),
        "rounds": json.loads(row["rounds_json"] or "[]"),
        "used": json.loads(row["used_json"] or "[]"),
        "seed": json.loads(row["seed_json"]) if row["seed_json"] else None,
        "player_score": float(row["player_score"]),
        "computer_score": float(row["computer_score"]),
    }


def _save(state: dict[str, Any]) -> None:
    connection = _connect()
    try:
        connection.execute(
            "UPDATE game_sessions SET status = ?, updated_at = ?, finished_at = ?, "
            "deck_json = ?, rounds_json = ?, used_json = ?, player_score = ?, "
            "computer_score = ? WHERE id = ?",
            (
                state["status"],
                _now(),
                state["finished_at"],
                json.dumps(state["deck"], ensure_ascii=False),
                json.dumps(state["rounds"], ensure_ascii=False),
                json.dumps(state["used"], ensure_ascii=False),
                state["player_score"],
                state["computer_score"],
                state["id"],
            ),
        )
        connection.commit()
    finally:
        connection.close()


def _active(state: dict[str, Any]) -> dict[str, Any] | None:
    for item in reversed(state["rounds"]):
        if item.get("state") == "active":
            return item
    return None


# ---------------------------------------------------------------------------
# Tokens (opaque preview handles)


def issue_token(session_id: str, song: dict[str, Any]) -> str:
    token = uuid.uuid4().hex
    now = datetime.now(timezone.utc).replace(tzinfo=None)
    connection = _connect()
    try:
        connection.execute(
            "INSERT INTO game_tokens (token, session_id, song_id, database_name, deezer_id, "
            "preview_url, preview_at, preview_ok, created_at, expires_at) "
            "VALUES (?, ?, ?, ?, ?, NULL, NULL, NULL, ?, ?)",
            (
                token,
                session_id,
                int(song["id"]),
                song["database"],
                song.get("deezer_id"),
                now.isoformat(timespec="seconds"),
                (now + timedelta(seconds=TOKEN_TTL_S)).isoformat(timespec="seconds"),
            ),
        )
        connection.commit()
    finally:
        connection.close()
    return token


def token_preview(token: str, collector: Any) -> dict[str, Any]:
    """Resolve a game token to a fresh, playable Deezer preview URL."""
    connection = _connect()
    try:
        row = connection.execute(
            "SELECT * FROM game_tokens WHERE token = ?", (token,)
        ).fetchone()
    finally:
        connection.close()
    if row is None:
        raise KeyError("Unknown preview token")
    if row["preview_url"]:
        try:
            age = (
                datetime.now(timezone.utc).replace(tzinfo=None)
                - datetime.fromisoformat(row["preview_at"] or row["created_at"])
            ).total_seconds()
        except ValueError:
            age = TOKEN_TTL_S
        if age < PREVIEW_FRESH_S:
            return {"preview_url": row["preview_url"], "cached": True}
    if not row["deezer_id"]:
        clip = _clip_for_token(token)
        if clip is not None:
            return _clip_preview_response(token, clip)
        raise ValueError("No Deezer track or preview clip for this song")
    info = collector.deezer.track(row["deezer_id"], fresh_preview=True)
    preview_url = info.get("preview_url")
    now = datetime.now(timezone.utc).replace(tzinfo=None)
    connection = _connect()
    try:
        connection.execute(
            "UPDATE game_tokens SET preview_url = ?, preview_at = ?, preview_ok = ? "
            "WHERE token = ?",
            (preview_url, now.isoformat(timespec="seconds"), 1 if preview_url else 0, token),
        )
        connection.commit()
    finally:
        connection.close()
    if not preview_url:
        raise ValueError("Deezer returned no preview for this song")
    return {"preview_url": preview_url, "cached": False}


def _clip_for_token(token: str) -> Path | None:
    connection = _connect()
    try:
        row = connection.execute(
            "SELECT database_name, song_id FROM game_tokens WHERE token = ?", (token,)
        ).fetchone()
    finally:
        connection.close()
    if row is None:
        return None
    songs = _read_catalog(_name_for_catalog_path(row["database_name"]))
    if not songs:
        return None
    song = next((item for item in songs if int(item["id"]) == int(row["song_id"])), None)
    if song is None or not song.get("clip_path"):
        return None
    path = Path(song["clip_path"])
    return path if path.exists() else None


def _clip_preview_response(token: str, clip: Path) -> dict[str, Any]:
    # Game clients use the token route below; expose it as a relative URL.
    return {"preview_url": f"/api/game/preview/{token}/clip", "cached": True}


def repair_deezer_gaps(
    database: str,
    *,
    limit: int | None = None,
    collector: Any = None,
    progress: Any = None,
) -> dict[str, Any]:
    """Retry Deezer matching for catalog songs that have no track at all.

    The console's song dialog offers this per database ("Find missing Deezer
    links"). Songs already tried by chart import / previous repairs (known in
    the shared global song index as checked without a Deezer id) are skipped
    unless ``limit`` forces a re-scan; a successful match is written into the
    catalog (preferred Deezer track) so the game can play it.
    """
    from . import link_sources

    if database == global_store.current_database_label():
        before = sum(1 for song in _fresh_catalog(database) if not song.get("deezer_id"))
        result = link_sources.repair(
            "deezer",
            database=database,
            limit=limit,
            progress=progress,
            collector=collector,
        )
        after = scan_deezer_gaps(database)
        return {
            "database": database,
            "missing": after["missing"],
            "already_checked": after["already_checked"],
            "attempted": result["attempted"],
            "repaired": result["linked"],
            "failed": result["failed"],
            "remaining_before": before,
            "message": result["message"],
        }
    path = _catalog_path(database)
    if path is None or not path.exists():
        raise KeyError(f"Unknown database: {database}")
    # Read fresh: a repair run may just have written tracks into this catalog.
    songs = _fresh_catalog(database)
    candidates = [song for song in songs if not song.get("deezer_id")]
    already = [song for song in candidates if _was_checked_without_deezer(database, song["title"], song["artist"])]
    todo = [song for song in candidates if not _was_checked_without_deezer(database, song["title"], song["artist"])]
    if limit:
        todo = todo[: int(limit)]
    repaired: list[dict[str, Any]] = []
    failed: list[dict[str, Any]] = []
    close_collector = False
    if collector is None:
        from .collector.service import Collector

        collector = Collector()
        close_collector = True
    try:
        import sqlite3

        from .collector import chart_import
        from .collector.charts import ChartRow

        for index, song in enumerate(todo, start=1):
            row = ChartRow(
                chart_source=str((song.get("charts") or [{}])[0].get("source") or "manual"),
                chart_name="Deezer gap repair",
                chart_year=int(song["year"]),
                artist=song["artist"],
                title=song["title"],
                external_key=f"repair:{song['id']}",
            )
            info, warning = chart_import.find_deezer_match(collector, row)
            if progress is not None:
                progress(index, len(todo), f"{song['artist']} — {song['title']}")
            if info is None or not info.get("preview_url"):
                _mark_no_deezer(database, song, title=song["title"], artist=song["artist"])
                failed.append({"id": song["id"], "title": song["title"], "artist": song["artist"], "warning": warning})
                continue
            connection = sqlite3.connect(str(path), timeout=30)
            try:
                connection.execute("PRAGMA foreign_keys=ON")
                existing = connection.execute(
                    "SELECT id, song_id FROM external_tracks WHERE provider = 'deezer' AND external_id = ?",
                    (str(info["deezer_id"]),),
                ).fetchone()
                has_preferred = connection.execute(
                    "SELECT COUNT(*) FROM external_tracks WHERE song_id = ? AND provider = 'deezer'",
                    (song["id"],),
                ).fetchone()[0]
                if existing is None:
                    connection.execute(
                        "INSERT INTO external_tracks (song_id, provider, external_id, title, artist, album, "
                        "release_date, duration_ms, bpm, preview_url, is_preferred, preview_ok, "
                        "preview_checked_at, discovered_via, raw, created_at, updated_at) VALUES (?, 'deezer', "
                        "?, ?, ?, ?, ?, ?, ?, ?, ?, NULL, NULL, 'game_repair', ?, datetime('now'), datetime('now'))",
                        (
                            song["id"],
                            str(info["deezer_id"]),
                            info.get("title") or song["title"],
                            info.get("artist") or song["artist"],
                            info.get("album"),
                            info.get("release_date"),
                            info.get("duration_ms"),
                            info.get("bpm"),
                            info.get("preview_url"),
                            0 if has_preferred else 1,
                            json.dumps(info.get("raw") or {}, ensure_ascii=False),
                        ),
                    )
                elif int(existing[1]) != int(song["id"]):
                    failed.append(
                        {
                            "id": song["id"],
                            "title": song["title"],
                            "artist": song["artist"],
                            "warning": "the Deezer track already belongs to another song",
                        }
                    )
                    connection.rollback()
                    continue
                connection.commit()
            finally:
                connection.close()
            repaired.append(
                {
                    "id": song["id"],
                    "title": song["title"],
                    "artist": song["artist"],
                    "deezer_id": str(info["deezer_id"]),
                    "match": info.get("match_method"),
                }
            )
            # Warm the shared index for the next databases.
            with global_store._LOCK:
                connection = global_store._connect()
                try:
                    connection.execute(
                        "UPDATE global_songs SET deezer_id = ?, deezer_title = ?, deezer_artist = ?, "
                        "deezer_preview_url = ?, updated_at = ? WHERE dedupe_key = ?",
                        (
                            str(info["deezer_id"]),
                            info.get("title"),
                            info.get("artist"),
                            info.get("preview_url"),
                            _now_dt(),
                            global_store.song_key(song["title"], song["artist"]),
                        ),
                    )
                    connection.commit()
                finally:
                    connection.close()
    finally:
        if close_collector:
            try:
                collector.close()
            except Exception:  # noqa: BLE001
                pass
    return {
        "database": database,
        "missing": len(candidates),
        "already_checked": len(already),
        "attempted": len(todo),
        "repaired": repaired,
        "failed": failed,
    }


def scan_deezer_gaps(database: str) -> dict[str, Any]:
    from . import link_sources

    report = link_sources.check("deezer", database)
    if report["database"] != database:
        # The link check works on the active catalog; other databases still get
        # the lightweight catalog scan.
        path = _catalog_path(database)
        if path is None or not path.exists():
            raise KeyError(f"Unknown database: {database}")
        songs = _fresh_catalog(database)
        missing = [song for song in songs if not song.get("deezer_id")]
        already = sum(
            1 for song in missing if _was_checked_without_deezer(database, song["title"], song["artist"])
        )
        return {
            "database": database,
            "provider": "deezer",
            "songs": len(songs),
            "missing": len(missing),
            "already_checked": already,
            "songs_list": [
                {"id": song["id"], "title": song["title"], "artist": song["artist"], "year": song["year"]}
                for song in missing[:200]
            ],
        }
    return {
        "database": database,
        "provider": "deezer",
        "songs": report["total"],
        "linked": report["linked"],
        "missing": report["missing"],
        "already_checked": report["already_checked"],
        "songs_list": [
            {
                "id": row["id"],
                "title": row["title"],
                "artist": row["artist"],
                "year": row["year"],
                "issues": row["issues"],
            }
            for row in report["missing_rows"][:200]
        ],
    }


def _mark_no_deezer(database: str, song: dict[str, Any], *, title: str, artist: str) -> None:
    """Remember a failed Deezer search so a later repair does not repeat it."""
    with global_store._LOCK:
        connection = global_store._connect()
        try:
            connection.execute(
                "INSERT OR IGNORE INTO global_songs (dedupe_key, title, artist, year_status, "
                "genres_json, enriched_at, created_at, updated_at) VALUES (?, ?, ?, 'unverified', "
                "'[]', ?, ?, ?)",
                (
                    global_store.song_key(title, artist),
                    title,
                    artist,
                    _now_dt(),
                    _now_dt(),
                    _now_dt(),
                ),
            )
            row = connection.execute(
                "SELECT id FROM global_songs WHERE dedupe_key = ?",
                (global_store.song_key(title, artist),),
            ).fetchone()
            if row is not None:
                connection.execute(
                    "INSERT OR IGNORE INTO global_song_sources (global_song_id, database_name, "
                    "chart_source, first_seen_at, last_seen_at) VALUES (?, ?, '', ?, ?)",
                    (int(row[0]), database, _now_dt(), _now_dt()),
                )
            connection.commit()
        finally:
            connection.close()


def _fresh_catalog(name: str) -> list[dict[str, Any]]:
    """Read a catalog bypassing the summary cache (after a repair writes it)."""
    path = _catalog_path(name)
    if path is None or not path.exists():
        return []
    return _read_catalog_uncached(name, path) or []


def _was_checked_without_deezer(database: str, title: str, artist: str) -> bool:
    from . import link_sources

    return link_sources.was_checked_without_deezer(database, title, artist)


def clip_audio_path(token: str) -> Path:
    clip = _clip_for_token(token)
    if clip is None:
        raise KeyError("No preview clip for this token")
    return clip


# ---------------------------------------------------------------------------
# Views


def _public_song(song: dict[str, Any]) -> dict[str, Any]:
    return {
        "id": int(song["id"]),
        "database": song["database"],
        "databases": song.get("databases") or [song["database"]],
        "title": song["title"],
        "artist": song["artist"],
        "year": int(song["year"]),
        "year_date": song.get("year_date"),
        "date": song.get("date") or song_date(song),
    }


def _revealed_round(item: dict[str, Any]) -> dict[str, Any]:
    song = item["song"]
    actual = song.get("date") or song_date(song)
    anchor = item.get("default_date")
    answer = None
    if anchor:
        comparison = _compare(actual, anchor)
        answer = "newer" if comparison > 0 else "older" if comparison < 0 else "equal"
    public = _public_song(song)
    return {
        "number": item["number"],
        "state": item["state"],
        "song": {
            **public,
            "placements": [
                {
                    "source": entry["source"],
                    "year": int(entry["chart_year"]),
                    "rank": entry.get("rank"),
                    "list_position": entry.get("list_position"),
                }
                for entry in song.get("charts") or []
            ],
        },
        "challenge": bool(item.get("challenge")),
        "verse_challenge": bool(item.get("verse_challenge")),
        "correct": bool(item.get("correct")),
        "points": item.get("points", 0),
        "guess": item.get("guess"),
        "wrong_guesses": item.get("wrong_guesses") or [],
        "anchor": anchor,
        "answer": answer,
    }


def view(state: dict[str, Any]) -> dict[str, Any]:
    rounds = [_revealed_round(item) for item in state["rounds"] if item.get("state") != "active"]
    active = _active(state)
    active_view = None
    if active is not None:
        token = issue_token(state["id"], active["song"])
        active_view = {
            "number": active["number"],
            "token": token,
            "default_date": active.get("default_date"),
            "challenge": bool(active.get("challenge")),
            "verse_challenge": bool(active.get("verse_challenge")),
        }
    if state["player_score"] > state["computer_score"]:
        result = "player"
    elif state["player_score"] < state["computer_score"]:
        result = "computer"
    else:
        result = "draw"
    kind = state["config"].get("kind") or GAME_CHAIN
    return {
        "id": state["id"],
        "kind": kind,
        "total": len(state["rounds"]),
        "status": state["status"],
        "config": state["config"],
        "created_at": state["created_at"],
        "updated_at": state["updated_at"],
        "finished_at": state["finished_at"],
        "seed": _public_song(state["seed"]) if state.get("seed") else None,
        "rounds": rounds,
        "active_round": active_view,
        "round_number": len(state["rounds"]) + 1,
        "rounds_total": int(state["config"]["rounds"]),
        "player_score": state["player_score"],
        "computer_score": state["computer_score"],
        "result": result,
        "floor": floor_date(state["config"]),
        "database_years": state["config"].get("database_years") or {},
    }


def get_session(session_id: str) -> dict[str, Any]:
    return view(_load_row(session_id))


def list_sessions(limit: int = 20) -> list[dict[str, Any]]:
    connection = _connect()
    try:
        rows = connection.execute(
            "SELECT id, status, created_at, config_json, player_score, computer_score, "
            "rounds_json FROM game_sessions ORDER BY created_at DESC LIMIT ?",
            (max(1, int(limit)),),
        ).fetchall()
    finally:
        connection.close()
    items = []
    for row in rows:
        try:
            config = json.loads(row["config_json"])
        except ValueError:
            config = {}
        items.append(
            {
                "id": row["id"],
                "status": row["status"],
                "created_at": row["created_at"],
                "databases": config.get("databases") or [],
                "rounds": len(json.loads(row["rounds_json"] or "[]")),
                "player_score": float(row["player_score"]),
                "computer_score": float(row["computer_score"]),
            }
        )
    return items


# ---------------------------------------------------------------------------
# Flow


def create_session(
    config: dict[str, Any],
    *,
    seed_mode: str = "random",
    seed_year: int | None = None,
    rng: random.Random | None = None,
) -> dict[str, Any]:
    config = normalize_config(config)
    rng = rng or random.Random()
    pool = build_pool(config)
    playable = [song for song in pool if _playable(song)]
    if len(playable) < 2:
        raise ValueError("Not enough songs with a Deezer preview match the filters")
    seeds = list(pool)
    if seed_mode == "year" and seed_year is not None:
        seeds = [song for song in pool if int(song["year"]) == int(seed_year)]
        if not seeds:
            raise ValueError(f"No songs from {seed_year} match the filters")
    kind = config.get("kind") or GAME_CHAIN
    if kind == GAME_SORT:
        seed = None
        deck = list(playable)
    else:
        seed = rng.choice(seeds)
        deck = [
            song
            for song in playable
            if id(song) != id(seed) and int(song["id"]) != int(seed["id"])
        ]
    rng.shuffle(deck)
    # Occasional date challenges: only songs whose month/day is known.
    date_ready = [song for song in deck if song["date"]["precision"] != "year"]
    rng.shuffle(date_ready)
    challenges = max(0, len(deck) // 50) if kind == GAME_CHAIN else 0
    for song in date_ready[:challenges]:
        song["verse_challenge"] = True
    if kind == GAME_SORT:
        deck = _ordered_deal(deck, config, rng)
    for song in deck:
        # Dates are recomputed when needed (see _hydrate_deck_dates).
        song.pop("date", None)
        if kind == GAME_SORT:
            song.pop("verse_challenge", None)
    session_id = f"g-{uuid.uuid4().hex[:10]}"
    now = _now()
    connection = _connect()
    try:
        connection.execute(
            "INSERT INTO game_sessions (id, status, created_at, updated_at, finished_at, "
            "config_json, deck_json, rounds_json, used_json, seed_json, player_score, "
            "computer_score) VALUES (?, 'playing', ?, ?, NULL, ?, ?, '[]', '[]', ?, 0, 0)",
            (
                session_id,
                now,
                now,
                json.dumps(config, ensure_ascii=False),
                json.dumps(deck, ensure_ascii=False),
                json.dumps(
                    {key: seed[key] for key in seed if key != "verse_challenge"},
                    ensure_ascii=False,
                )
                if seed is not None
                else None,
            ),
        )
        connection.commit()
    finally:
        connection.close()
    state = _load_row(session_id)
    return view(state)


def _ordered_deal(
    deck: list[dict[str, Any]], config: dict[str, Any], rng: random.Random
) -> list[dict[str, Any]]:
    """Order the deck for the SlágerSor (sort) variant.

    - ``random``: the song is fully random (shuffled deck, no repeats).
    - ``in_year``: first a year is chosen (yours or the app's), then a random
      song from that year; after the year has no song left, another year with
      songs is chosen. No song is dealt twice.
    """
    mode = config.get("deal_mode") or "random"
    if mode != "in_year":
        return deck
    buckets: dict[int, list[dict[str, Any]]] = {}
    for song in deck:
        buckets.setdefault(int(song["year"]), []).append(song)
    for bucket in buckets.values():
        rng.shuffle(bucket)
    years = sorted(buckets)
    if not years:
        return deck
    chosen: list[int] = []
    # The first year is chosen by the app at random, then the remaining years in
    # random order (a year never repeats as a block).
    chosen.append(rng.choice(years))
    rest = [year for year in years if year not in chosen]
    rng.shuffle(rest)
    chosen.extend(rest)
    return [song for year in chosen for song in buckets[year]]


def _hydrate_deck_dates(state: dict[str, Any]) -> None:
    """Fill ``date`` for deck songs from the catalogs / shared release cache."""
    missing = [song for song in state["deck"] if "date" not in song]
    if not missing:
        return
    by_id: dict[int, dict[str, Any]] = {}
    for name in state["config"].get("databases") or []:
        songs = _read_catalog(name)
        for song in songs or []:
            by_id.setdefault(int(song["id"]), song)
    for song in missing:
        source = by_id.get(int(song["id"]))
        song["date"] = (
            (source or {}).get("date")
            or song_date(
                {
                    "year": int(song["year"]),
                    "year_date": (source or {}).get("year_date") or song.get("year_date"),
                }
            )
        )


def _next_song(state: dict[str, Any]) -> dict[str, Any] | None:
    used = set(int(item) for item in state["used"])
    for song in state["deck"]:
        if int(song["id"]) not in used and _playable(song):
            return song
    return None


def next_round(session_id: str) -> dict[str, Any]:
    state = _load_row(session_id)
    if state["status"] != "playing":
        raise ValueError("This game is not running")
    if _active(state) is not None:
        raise ValueError("Finish the current round first")
    if len(state["rounds"]) >= int(state["config"]["rounds"]):
        return finish(session_id)
    song = _next_song(state)
    if song is None:
        return finish(session_id)
    verse = bool(song.get("verse_challenge"))
    # Deck songs are stored without their computed dates; refresh them here so
    # anchor strategies can use them.
    _hydrate_deck_dates(state)
    state["used"].append(int(song["id"]))
    state["rounds"].append(
        {
            "number": len(state["rounds"]) + 1,
            "state": "active",
            "song": {key: value for key, value in song.items() if key != "verse_challenge"},
            "challenge": False,
            "verse_challenge": verse,
            "correct": None,
            "points": 0,
            "guess": None,
            "wrong_guesses": [],
            "default_date": (
                None
                if state["config"].get("kind") == GAME_SORT
                else _anchor_for_round(state, song)
            ),
        }
    )
    _save(state)
    return view(state)


def _anchor_for_round(state: dict[str, Any], song: dict[str, Any]) -> dict[str, Any]:
    """The reference date shown before the guess.

    Always the release date of the previous round's revealed song (the classic
    chain: first the starting song, then whatever was just revealed). Every
    song therefore becomes the reference for the next one.
    """
    previous = next(
        (item for item in reversed(state["rounds"]) if item.get("state") == "revealed"),
        None,
    )
    if previous is not None:
        return dict(
            previous["song"].get("date")
            or default_date_for_year(int(previous["song"]["year"]))
        )
    seed = state.get("seed") or {}
    return dict(seed.get("date") or default_date_for_year(int(seed.get("year") or 1900)))


def _current(state: dict[str, Any]) -> dict[str, Any]:
    active = _active(state)
    if active is None:
        raise ValueError("No active round; start the next round")
    return active


def _require_chain(state: dict[str, Any]) -> None:
    if state["config"].get("kind") == GAME_SORT:
        raise ValueError("The SlágerSor variant has nothing to guess; reveal the song instead")


def _resolve(
    state: dict[str, Any],
    item: dict[str, Any],
    *,
    correct: bool,
    reason: str,
    guessed: dict[str, Any],
) -> dict[str, Any]:
    item["correct"] = correct
    anchor = item.get("default_date")
    item["guess"] = {**guessed, "correct": correct, "anchor": anchor}
    item["points"] = 1 if correct else 0
    item["state"] = "revealed"
    if correct:
        state["player_score"] += 1
    else:
        state["computer_score"] += 1
    _save(state)
    return {"correct": correct, "result": _revealed_round(item), "game": view(state)}


def guess_newer_older(
    session_id: str,
    side: str,
    *,
    guess_year_value: int | None = None,
    guess_month: int | None = None,
    guess_day: int | None = None,
) -> dict[str, Any]:
    """Guess whether the secret song is newer or older than the shown anchor.

    The anchor is either the lower year (or a strategy default) or, with
    "move forward" start mode, the previous secret song's release date. The
    player may refine it to a full date (``guess_year_value`` + month/day).
    """
    if side not in ("newer", "older"):
        raise ValueError("side must be 'newer' or 'older'")
    state = _load_row(session_id)
    _require_chain(state)
    item = _current(state)
    if item.get("verse_challenge"):
        raise ValueError("This is a date-challenge round; enter the year instead")
    song = item["song"]
    reference = dict(item.get("default_date") or default_date_for_year(int(song["year"])))
    if guess_year_value is not None:
        if guess_month and guess_day:
            precision = "day"
        elif guess_month:
            precision = "month"
        else:
            precision = "year"
        reference = {
            "year": int(guess_year_value),
            "month": int(guess_month or 0),
            "day": int(guess_day or 0),
            "precision": precision,
        }
    comparison = _compare(song["date"], reference)
    expected = "newer" if comparison > 0 else "older"
    correct = side == expected if comparison != 0 else False
    return _resolve(
        state,
        item,
        correct=correct,
        reason=f"side:{comparison}",
        guessed={"side": side, "anchor": reference},
    )


def guess_year(session_id: str, year: int) -> dict[str, Any]:
    state = _load_row(session_id)
    _require_chain(state)
    item = _current(state)
    if not item.get("verse_challenge"):
        raise ValueError("This round is a newer/older guess")
    song = item["song"]
    correct = int(year) == int(song["year"])
    return _resolve(
        state,
        item,
        correct=correct,
        reason="year",
        guessed={"year": int(year)},
    )


def reveal(session_id: str) -> dict[str, Any]:
    """Reveal without guessing (the player gave up); counts as a round lost."""
    state = _load_row(session_id)
    item = _current(state)
    return _resolve(state, item, correct=False, reason="gave_up", guessed={})


def finish(session_id: str) -> dict[str, Any]:
    state = _load_row(session_id)
    if state["status"] == "playing":
        item = _active(state)
        if item is not None:
            item.update({"state": "revealed", "correct": False, "points": 0})
        state["status"] = "finished"
        state["finished_at"] = _now()
        _save(state)
    return view(state)


def replay(session_id: str) -> dict[str, Any]:
    """Rematch with the same filters (a fresh deck)."""
    state = _load_row(session_id)
    seed_mode, seed_year = _config_seed_mode(state["config"])
    return create_session(state["config"], seed_mode=seed_mode, seed_year=seed_year)


# ---------------------------------------------------------------------------
# Chart catalogue for the setup screen


def pool_preview(config: dict[str, Any], *, all_playable: bool = False) -> dict[str, Any]:
    """How many songs match the current selection, and per-database counts.

    ``all_playable`` ignores the per-database year range and top-N rules and
    only keeps the songs that are playable and have a Deezer preview; the setup
    screen uses it to warn when a catalog contributes nothing.
    """
    config = normalize_config(config)
    if all_playable:
        # Only the catalog choice and the scene matter here; the per-database
        # years/top rules are what the player is adjusting.
        config["database_years"] = {}
        config["chart_year_ranges"] = {}
        config["years"] = {"from": 1850, "to": 2100}
    try:
        pool = build_pool(config, allow_unplayed_charts=all_playable)
    except Exception as exc:  # noqa: BLE001 - the setup screen just shows 0
        return {"count": 0, "playable": 0, "years": [], "by_database": {}, "error": str(exc)}
    if all_playable:
        pool = [
            song
            for song in pool
            if _playable(song) and song["year_status"] in _allowed_statuses(config) and song["active"]
        ]
    playable = [song for song in pool if _playable(song)]
    years = sorted({int(song["year"]) for song in pool})
    by_database: dict[str, int] = {}
    for song in pool:
        for name in song.get("databases") or [song["database"]]:
            by_database[name] = by_database.get(name, 0) + 1
    return {
        "count": len(pool),
        "playable": len(playable),
        "years": [years[0], years[-1]] if years else [],
        "databases": config["databases"],
        "by_database": by_database,
    }
