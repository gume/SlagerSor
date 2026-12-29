from __future__ import annotations

import json
import os
import re
import shutil
import sqlite3
import tempfile
import threading
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from .config import Settings, get_settings

ACTIVE_FILE_NAME = "active_database.json"
DATABASES_SUBDIR = "databases"
_NAME_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.-]{0,60}$")
_SWITCH_LOCK = threading.RLock()


def database_dir(settings: Settings | None = None) -> Path:
    current = settings or get_settings()
    return Path(current.data_dir) / DATABASES_SUBDIR


def databases_dir_of(data_dir: Path) -> Path:
    return Path(data_dir) / DATABASES_SUBDIR


def project_data_dir() -> Path:
    """The project's own data directory (where the collected databases live)."""
    return Path(__file__).resolve().parents[2] / "data"


def active_file(settings: Settings | None = None) -> Path:
    current = settings or get_settings()
    return Path(current.data_dir) / ACTIVE_FILE_NAME


from .database_spec import CHART_RANK_TYPES  # noqa: E402  (shared with the spec page)

REQUIRED_SQLITE_TABLES: dict[str, tuple[str, ...]] = {
    "songs": ("id", "title", "artist", "year", "year_status", "scope", "active"),
    "external_tracks": ("id", "song_id", "provider", "external_id", "title", "artist"),
    "year_evidence": ("id", "song_id", "source", "external_id"),
    "genres": ("id", "slug", "name_en", "name_hu"),
    "song_genres": ("song_id", "genre_id"),
    "chart_entries": ("id", "song_id", "chart_source", "chart_name", "chart_year", "external_key"),
}
_META_SCHEMA = """
CREATE TABLE IF NOT EXISTS database_meta (
    id INTEGER PRIMARY KEY,
    chart_name VARCHAR(300),
    chart_source VARCHAR(64),
    source_url TEXT,
    chart_date VARCHAR(32),
    rank_type VARCHAR(32),
    notes TEXT,
    created_at DATETIME NOT NULL,
    updated_at DATETIME NOT NULL,
    CONSTRAINT ck_database_meta_single_row CHECK (id = 1)
)
"""


def _now_iso() -> str:
    return datetime.now(timezone.utc).replace(tzinfo=None).isoformat(sep=" ", timespec="seconds")


def _sqlite_path(url: str | None) -> Path | None:
    if not url or not url.startswith("sqlite:///") or url == "sqlite:///:memory:":
        return None
    raw = url[len("sqlite:///") :]
    if not raw or raw == ":memory:":
        return None
    if raw.startswith("/"):
        return Path("/" + raw.lstrip("/"))
    return Path(raw)


def _url_key(url: str) -> str:
    """Canonical key for a database URL (resolved path, case-insensitive names)."""
    path = _sqlite_path(url)
    if path is None:
        return url
    try:
        return str(path.resolve())
    except OSError:
        return str(path.absolute())


def sqlite_path_of(url: str | None) -> Path | None:
    """File behind a SQLAlchemy URL (read-only check; never creates anything)."""
    return _sqlite_path(url or "")


def describe_file(path: Path, settings: Settings | None = None) -> dict[str, Any]:
    """Name and description of an SQLite catalog file we already know.

    Read-only listing uses it instead of ``resolve_database``/``list_databases``:
    those fall back to the process state lock (activate/rename/delete) and
    should not be taken just to name a file.
    """
    current = settings or get_settings()
    url = _url_for_path(path)
    active_url = effective_database_url(current)
    for item in list_databases(current, include_counts=False):
        item_path = _sqlite_path(item["url"])
        if item_path is not None and item_path.resolve() == path.resolve():
            return _describe(item["url"], str(item["name"]), active_url, current)
    name = SCRATCH_DATABASE_NAME if is_scratch_catalog(url, current) else _default_name(url, current)
    return _describe(url, name, active_url, current)


def _url_for_path(path: Path) -> str:
    return f"sqlite:///{path.resolve()}"


def _default_name(url: str, settings: Settings) -> str:
    path = _sqlite_path(url)
    if path is not None:
        name = path.stem or "slagersor"
        return name
    return "default"


def is_valid_database_name(value: str) -> bool:
    """True for a plain registry name (no paths, URLs or traversal)."""
    raw = str(value or "").strip()
    if not raw or ".." in raw or raw.lower().endswith((".db", ".sqlite", ".sqlite3")):
        return False
    return bool(_NAME_RE.match(raw))


def resolve_database(value: str | None, settings: Settings | None = None) -> str:
    """Resolve a registry name, file path, or database URL to a SQLAlchemy URL."""
    current = settings or get_settings()
    if value is None or not str(value).strip():
        return effective_database_url(current)
    raw = str(value).strip()
    if raw in ("default", "main"):
        return current.database_url

    # Existing registry names first (including the default DB stem).
    for item in list_databases(current, include_counts=False):
        if item["name"] == raw:
            return item["url"]

    if "://" in raw:
        return raw

    candidate = Path(raw).expanduser()
    looks_like_path = candidate.suffix.lower() in {".db", ".sqlite", ".sqlite3"} or "/" in raw
    if looks_like_path:
        if not candidate.is_absolute():
            candidate = (Path.cwd() / candidate).resolve()
        return _url_for_path(candidate)

    if not _NAME_RE.match(raw):
        raise ValueError(
            "Database name may only contain letters, digits, '.', '_' and '-' "
            "(or pass a SQLite path/URL)."
        )
    filename = raw if raw.lower().endswith(".db") else f"{raw}.db"
    return _url_for_path(database_dir(current) / filename)


def selection_url(settings: Settings | None = None) -> str | None:
    """Raw URL stashed in the console selection file (None when unset)."""
    current = settings or get_settings()
    path = active_file(current)
    if not path.exists():
        return None
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return None
    url = payload.get("url")
    return url if isinstance(url, str) and url else None


def effective_database_url(settings: Settings | None = None) -> str:
    """URL of the active database: persisted console selection wins over env."""
    current = settings or get_settings()
    path = active_file(current)
    if path.exists():
        try:
            payload = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            payload = {}
        url = payload.get("url")
        if isinstance(url, str) and url:
            sqlite_file = _sqlite_path(url)
            if sqlite_file is None or sqlite_file.exists():
                return url
            # The checkout moved: the same file name in the current databases
            # folder is the same catalog (never migrate a new empty file).
            filename = payload.get("filename")
            if not filename and sqlite_file is not None:
                filename = sqlite_file.name
            if filename:
                candidate = database_dir(current) / str(filename)
                if candidate.exists():
                    return _url_for_path(candidate)
    return current.database_url


def _persist_active(url: str, settings: Settings) -> None:
    path = active_file(settings)
    path.parent.mkdir(parents=True, exist_ok=True)
    sqlite_file = _sqlite_path(url)
    payload = {
        "url": url,
        "name": _default_name(url, settings),
        # The file name lets a moved checkout/data folder keep its selection:
        # the stored path is absolute, but the databases folder travels with it.
        "filename": sqlite_file.name if sqlite_file is not None else None,
    }
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    tmp.replace(path)


def _counts_for_file(path: Path) -> dict[str, int | None]:
    counts: dict[str, int | None] = {"song_count": None, "chart_entry_count": None}
    if not path.exists():
        return counts
    try:
        connection = sqlite3.connect(f"file:{path}?mode=ro", uri=True, timeout=2)
    except sqlite3.Error:
        return counts
    try:
        for key, table in (("song_count", "songs"), ("chart_entry_count", "chart_entries")):
            try:
                row = connection.execute(f"SELECT COUNT(*) FROM {table}").fetchone()
                counts[key] = int(row[0]) if row else 0
            except sqlite3.Error:
                counts[key] = None
    finally:
        connection.close()
    return counts


def _describe(url: str, name: str, active_url: str, settings: Settings) -> dict[str, Any]:
    path = _sqlite_path(url)
    info: dict[str, Any] = {
        "name": name,
        "url": url,
        "path": str(path) if path is not None else None,
        "active": url == active_url,
        "exists": path.exists() if path is not None else True,
        "builtin": url == settings.database_url,
        "size_bytes": path.stat().st_size if path is not None and path.exists() else 0,
    }
    info.update(_counts_for_file(path) if path is not None else {"song_count": None, "chart_entry_count": None})
    return info


def list_databases(
    settings: Settings | None = None, *, include_counts: bool = True
) -> list[dict[str, Any]]:
    current = settings or get_settings()
    active_url = effective_database_url(current)
    default_name = (
        SCRATCH_DATABASE_NAME
        if is_scratch_catalog(current.database_url, current)
        else _default_name(current.database_url, current)
    )
    entries: list[tuple[str, str]] = [(default_name, current.database_url)]
    # Normalized URLs: the same file reached through different spellings must
    # be listed once (no "databases/<name>" duplicate of the default database).
    seen_urls = {_url_key(current.database_url)}
    seen_names = {name for name, _ in entries}
    directories = [database_dir(current)]
    # Avoid duplicate names when a custom data dir is used with the project
    # databases: also list the project-wide registry directory.
    project_dir = databases_dir_of(project_data_dir())
    if project_dir != directories[0]:
        directories.append(project_dir)
    for directory in directories:
        if not directory.is_dir():
            continue
        for path in sorted(directory.glob("*.db")):
            url = _url_for_path(path)
            if _url_key(url) in seen_urls:
                continue
            seen_urls.add(_url_key(url))
            name = path.stem
            if name in seen_names:
                name = f"{DATABASES_SUBDIR}/{path.stem}"
            seen_names.add(name)
            entries.append((name, url))
    if _url_key(active_url) not in seen_urls:
        name = _default_name(active_url, current)
        if any(existing == name for existing, _ in entries):
            name = f"{DATABASES_SUBDIR}/{name}"
        entries.append((name, active_url))
        seen_urls.add(_url_key(active_url))
    result = []
    for name, url in entries:
        if include_counts:
            result.append(_describe(url, name, active_url, current))
        else:
            path = _sqlite_path(url)
            result.append(
                {
                    "name": name,
                    "url": url,
                    "path": str(path) if path is not None else None,
                    "active": url == active_url,
                    "exists": path.exists() if path is not None else True,
                    "builtin": url == current.database_url,
                }
            )
    return result


# Test-only catalogs (the pytest suite runs in a temp folder named data/) must
# never appear in the console's list: selecting one would persist it as the
# real selection.
_TEST_DATABASE_NAMES = {"test", "test_db"}


def _is_test_catalog(item: dict[str, Any], settings: Settings) -> bool:
    if item.get("name") in _TEST_DATABASE_NAMES:
        return True
    path = _sqlite_path(item.get("url"))
    return path is not None and path.stem in _TEST_DATABASE_NAMES


def databases_payload(settings: Settings | None = None) -> dict[str, Any]:
    current = settings or get_settings()
    active_url = effective_database_url(current)
    items = [
        item for item in list_databases(current) if not _is_test_catalog(item, current)
    ]
    active_item = next((item for item in items if item["active"]), None)
    if active_item is None:
        active_item = _describe(
            active_url, _default_name(active_url, current), active_url, current
        )
    return {
        "active": active_item,
        "items": items,
        "directory": str(database_dir(current)),
    }


SCRATCH_DATABASE_NAME = "sandbox"


def _catalog_is_empty(path: Path) -> bool:
    """True when no songs and no chart entries are stored in the file."""
    try:
        connection = sqlite3.connect(f"file:{path}?mode=ro", uri=True, timeout=5)
    except sqlite3.Error:
        return False
    try:
        for table in ("songs", "chart_entries"):
            try:
                count = connection.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]
            except sqlite3.Error:
                continue
            if int(count or 0):
                return False
        return True
    finally:
        connection.close()


def is_scratch_catalog(url: str | None, settings: Settings | None = None) -> bool:
    """True for the git-ignored data/<name>.db scratch catalog.

    When no database is configured the app falls back to data/slagersor.db; it
    must never be listed as a chart database next to data/databases/slagersor.db.
    """
    current = settings or get_settings()
    path = _sqlite_path(url)
    if path is None:
        return False
    return path.stem == "slagersor" and path.parent.resolve() == Path(current.data_dir).resolve()


def active_database_name(settings: Settings | None = None) -> str:
    current = settings or get_settings()
    url = effective_database_url(current)
    if url == current.database_url:
        # The configured (or fallback) database: no registry scan needed.
        return SCRATCH_DATABASE_NAME if is_scratch_catalog(url, current) else _default_name(url, current)
    for item in list_databases(current, include_counts=False):
        if item["url"] == url:
            return str(item["name"])
    return _default_name(url, current)


def _database_path_by_name(name: str | None, settings: Settings | None = None) -> Path:
    current = settings or get_settings()
    if not name:
        raw = str(databases_payload(current)["active"]["name"])
    else:
        raw = str(name)
    for item in list_databases(current, include_counts=False):
        if item["name"] == raw:
            path = _sqlite_path(item["url"])
            if path is None:
                raise ValueError(f"Database {raw} is not a SQLite file")
            return path
    # "sandbox" is the scratch catalog registered in the data dir, not a file
    # named data/databases/sandbox.db; anything else outside the registry must
    # not be turned into a fresh path by accident.
    if raw == SCRATCH_DATABASE_NAME:
        raise KeyError(f"Unknown database: {raw}")
    if is_valid_database_name(raw):
        return database_dir(current) / f"{raw}.db"
    raise KeyError(f"Unknown database: {raw}")


def _ensure_meta_schema(path: Path) -> None:
    connection = sqlite3.connect(str(path), timeout=30)
    try:
        connection.executescript(_META_SCHEMA)
        connection.commit()
    finally:
        connection.close()


def _slug_chart_source(value: str | None) -> str | None:
    raw = str(value or "").strip().lower()
    if not raw:
        return None
    cleaned = re.sub(r"[^a-z0-9]+", "_", raw).strip("_")
    if not cleaned:
        return None
    if not cleaned[0].isalnum():
        cleaned = f"chart_{cleaned}"
    return cleaned[:64]


def read_chart_meta(
    name: str | None = None, settings: Settings | None = None
) -> dict[str, Any]:
    current = settings or get_settings()
    label = name or active_database_name(current)
    try:
        path = _database_path_by_name(name, current)
    except (KeyError, ValueError):
        path = None
    result: dict[str, Any] = {
        "database": label,
        "chart_name": None,
        "chart_source": None,
        "source_url": None,
        "chart_date": None,
        "rank_type": None,
        "notes": None,
        "entry_count": 0,
        "years": [],
        "inferred_sources": [],
        "has_chart": False,
    }
    if path is None or not path.exists():
        return result
    connection = sqlite3.connect(f"file:{path}?mode=ro", uri=True, timeout=5)
    connection.row_factory = sqlite3.Row
    try:
        tables = {
            row[0]
            for row in connection.execute(
                "SELECT name FROM sqlite_master WHERE type='table'"
            ).fetchall()
        }
        if "database_meta" in tables:
            row = connection.execute(
                "SELECT chart_name, chart_source, source_url, chart_date, rank_type, notes "
                "FROM database_meta WHERE id = 1"
            ).fetchone()
            if row is not None:
                for key in ("chart_name", "chart_source", "source_url", "chart_date", "rank_type", "notes"):
                    result[key] = row[key]
        if "chart_entries" in tables:
            result["entry_count"] = int(
                connection.execute("SELECT COUNT(*) FROM chart_entries").fetchone()[0] or 0
            )
            result["years"] = [
                int(row[0])
                for row in connection.execute(
                    "SELECT DISTINCT chart_year FROM chart_entries ORDER BY chart_year"
                ).fetchall()
            ]
            result["inferred_sources"] = [
                {"source": row[0], "chart_name": row[1], "entries": int(row[2] or 0)}
                for row in connection.execute(
                    "SELECT chart_source, chart_name, COUNT(*) AS n FROM chart_entries "
                    "GROUP BY chart_source, chart_name ORDER BY n DESC, chart_source"
                ).fetchall()
            ]
    except sqlite3.Error:
        pass
    finally:
        connection.close()
    result["has_chart"] = bool(
        result.get("chart_name") or result.get("chart_source") or result["entry_count"]
    )
    return result


def write_chart_meta(
    name: str | None,
    payload: dict[str, Any],
    settings: Settings | None = None,
) -> dict[str, Any]:
    current = settings or get_settings()
    label = name or active_database_name(current)
    try:
        path = _database_path_by_name(name, current)
    except (KeyError, ValueError) as exc:
        raise ValueError(str(exc)) from exc
    if not path.exists():
        raise KeyError(f"Unknown database: {label}")
    _ensure_meta_schema(path)
    existing = read_chart_meta(label, current)
    values = {key: existing.get(key) for key in ("chart_name", "chart_source", "source_url", "chart_date", "rank_type", "notes")}
    for key in ("chart_name", "source_url", "chart_date", "rank_type", "notes"):
        if key in payload:
            value = payload.get(key)
            text = str(value).strip() if value is not None else ""
            values[key] = text or None
    if "chart_source" in payload:
        values["chart_source"] = _slug_chart_source(payload.get("chart_source"))
    elif "chart_name" in payload and values.get("chart_name") and not values.get("chart_source"):
        values["chart_source"] = _slug_chart_source(values.get("chart_name"))
    if values.get("rank_type") and values["rank_type"] not in CHART_RANK_TYPES:
        raise ValueError(f"rank_type must be one of: {', '.join(CHART_RANK_TYPES)}")
    if values.get("chart_date"):
        date_value = str(values["chart_date"])
        if not re.match(r"^\d{4}(?:-\d{2}(?:-\d{2})?)?$", date_value):
            raise ValueError("chart_date must be YYYY, YYYY-MM or YYYY-MM-DD")
    now = _now_iso()
    connection = sqlite3.connect(str(path), timeout=30)
    try:
        connection.execute(
            "INSERT INTO database_meta (id, chart_name, chart_source, source_url, chart_date, "
            "rank_type, notes, created_at, updated_at) VALUES (1, ?, ?, ?, ?, ?, ?, ?, ?) "
            "ON CONFLICT(id) DO UPDATE SET chart_name=excluded.chart_name, "
            "chart_source=excluded.chart_source, source_url=excluded.source_url, "
            "chart_date=excluded.chart_date, rank_type=excluded.rank_type, "
            "notes=excluded.notes, updated_at=excluded.updated_at",
            (
                values["chart_name"],
                values["chart_source"],
                values["source_url"],
                values["chart_date"],
                values["rank_type"],
                values["notes"],
                now,
                now,
            ),
        )
        connection.commit()
    finally:
        connection.close()
    return read_chart_meta(label, current)


def _seed_database_url(url: str) -> None:
    from sqlalchemy.orm import sessionmaker

    from . import db
    from .collector import service

    engine = db._make_engine(url)
    try:
        Session = sessionmaker(bind=engine, expire_on_commit=False, autoflush=False)
        with Session() as session:
            service.seed_genres(session)
            session.commit()
    finally:
        engine.dispose()


def create_database(
    name: str,
    *,
    chart: dict[str, Any] | None = None,
    activate: bool = True,
    settings: Settings | None = None,
) -> dict[str, Any]:
    current = settings or get_settings()
    value = str(name or "").strip()
    if not is_valid_database_name(value):
        raise ValueError(
            "Invalid database name. Use letters, digits, '.', '_' or '-' (no path or .db suffix)."
        )
    directory = database_dir(current)
    path = directory / f"{value}.db"
    if path.exists() or any(
        item["name"] == value for item in list_databases(current, include_counts=False)
    ):
        raise FileExistsError(f"Database already exists: {value}")
    directory.mkdir(parents=True, exist_ok=True)
    url = _url_for_path(path)
    from . import db

    db.run_migrations(url)
    _seed_database_url(url)
    if chart:
        write_chart_meta(value, chart, current)
    if activate:
        return activate_database(value, settings=current)
    return _describe(url, value, effective_database_url(current), current)


def _sqlite_sidecars(path: Path) -> list[Path]:
    return [Path(f"{path}{suffix}") for suffix in ("-wal", "-shm")]


def rename_database(
    old_name: str,
    new_name: str,
    *,
    settings: Settings | None = None,
) -> dict[str, Any]:
    current = settings or get_settings()
    old = str(old_name or "").strip()
    new = str(new_name or "").strip()
    if not is_valid_database_name(new):
        raise ValueError(
            "Invalid new database name. Use letters, digits, '.', '_' or '-' (no path or .db suffix)."
        )
    if old == new:
        raise ValueError("The new database name is the same as the old one")
    source = _database_path_by_name(old, current)
    if not source.exists():
        fallback = _sqlite_path(current.database_url)
        if fallback is not None and fallback.exists() and fallback.stem == old:
            source = fallback
        else:
            raise KeyError(f"Unknown database: {old}")
    directory = database_dir(current)
    if source.resolve().parent != directory.resolve():
        raise ValueError("Only databases in the writable data/databases folder can be renamed")
    destination = directory / f"{new}.db"
    if destination.exists() or any(
        item["name"] == new for item in list_databases(current, include_counts=False)
    ):
        raise FileExistsError(f"Database already exists: {new}")
    source_url = _url_for_path(source)
    destination_url = _url_for_path(destination)
    active_url = effective_database_url(current)
    was_active = active_url == source_url
    if not was_active:
        # Never move a file out from under a live connection (e.g. an
        # already-configured engine pointing at an inactive database).
        from . import db as db_module

        if db_module.current_database_url() == source_url:
            raise ValueError(
                "This database is in use by the running backend; restart before renaming it"
            )
    from . import db

    with _SWITCH_LOCK:
        from .server.jobs import _READ_LOCK, _STATE_LOCK

        with _STATE_LOCK, _READ_LOCK:
            if was_active:
                try:
                    conn = sqlite3.connect(str(source), timeout=30)
                    try:
                        conn.execute("PRAGMA wal_checkpoint(TRUNCATE)")
                    finally:
                        conn.close()
                except sqlite3.Error:
                    pass
                db.reset_engine()
            os.replace(source, destination)
            for suffix in ("-wal", "-shm"):
                sidecar = Path(f"{source}{suffix}")
                if sidecar.exists():
                    os.replace(sidecar, Path(f"{destination}{suffix}"))
            if was_active:
                _persist_active(destination_url, current)
                db.configure_engine(destination_url)
    from . import global_store

    global_store.rename_database_source(old, new)
    return _describe(destination_url, new, effective_database_url(current), current)


def delete_database(
    name: str,
    *,
    settings: Settings | None = None,
    trash_dir: Path | None = None,
) -> dict[str, Any]:
    """Delete a catalog database file.

    The file is moved into ``data/deleted_databases/`` (or ``trash_dir``)
    rather than unlinked, so a mistaken click can still be undone. The scratch
    fallback catalog can never be deleted (it is where the app starts from).
    """
    current = settings or get_settings()
    label = str(name or "").strip()
    known = {item["name"]: item for item in list_databases(current, include_counts=False)}
    item = known.get(label)
    if item is None:
        raise KeyError(f"Unknown database: {label}")
    path = _sqlite_path(item["url"])
    if path is None:
        raise ValueError("Only SQLite database files can be deleted")
    if is_scratch_catalog(item["url"], current) or item.get("builtin"):
        raise ValueError("The built-in scratch database cannot be deleted")
    directory = database_dir(current)
    if path.resolve().parent != directory.resolve():
        raise ValueError("Only databases in the data/databases folder can be deleted")
    from . import db

    with _SWITCH_LOCK:
        from .server.jobs import _READ_LOCK, _STATE_LOCK

        with _STATE_LOCK, _READ_LOCK:
            if (
                engine_points_to(item["url"])
                and effective_database_url(current) == item["url"]
                and path.exists()
                and not _catalog_is_empty(path)
            ):
                raise ValueError(
                    "This database is in use by the running backend; select another one first"
                )
            if path.exists():
                target_dir = (
                    Path(trash_dir) if trash_dir is not None else Path(current.data_dir) / "deleted_databases"
                )
                target_dir.mkdir(parents=True, exist_ok=True)
                # Fold any pending WAL rows into the file before archiving it.
                try:
                    conn = sqlite3.connect(str(path), timeout=30)
                    try:
                        conn.execute("PRAGMA wal_checkpoint(TRUNCATE)")
                    finally:
                        conn.close()
                except sqlite3.Error:
                    pass
                stamp = datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%S")
                os.replace(path, target_dir / f"{stamp}-{path.name}")
                for suffix in ("-wal", "-shm"):
                    sidecar = Path(f"{path}{suffix}")
                    if sidecar.exists():
                        sidecar.unlink()
        if effective_database_url(current) == item["url"]:
            # The deleted database was selected: fall back to the configured
            # one (or the scratch catalog) instead of recreating the file.
            _persist_active(current.database_url, current)
            db.reset_engine()
    archived = Path(trash_dir) if trash_dir is not None else Path(current.data_dir) / "deleted_databases"
    return {"deleted": label, "path": str(path), "archived_in": str(archived)}


def _checkpoint(path: Path) -> None:
    """Fold a WAL file into the main file so a plain copy is complete."""
    if not path.exists():
        return
    try:
        connection = sqlite3.connect(str(path), timeout=10)
        try:
            connection.execute("PRAGMA wal_checkpoint(TRUNCATE)")
        finally:
            connection.close()
    except sqlite3.Error:
        pass


def export_database(
    name: str | None = None, *, settings: Settings | None = None
) -> tuple[str, bytes]:
    current = settings or get_settings()
    label = name or active_database_name(current)
    path = _database_path_by_name(label, current)
    if not path.exists():
        raise KeyError(f"Unknown database: {label}")
    handle = tempfile.NamedTemporaryFile(prefix="slagersor-export-", suffix=".db", delete=False)
    tmp_path = Path(handle.name)
    handle.close()
    try:
        # The backup must contain the rows still sitting in the WAL file.
        _checkpoint(path)
        source = sqlite3.connect(f"file:{path}?mode=ro", uri=True, timeout=10)
        destination = sqlite3.connect(str(tmp_path))
        try:
            source.backup(destination)
            # The copied file may still claim WAL mode; make it a plain,
            # self-contained journal file (no -wal sidecar needed).
            destination.execute("PRAGMA journal_mode=DELETE")
        finally:
            destination.close()
            source.close()
        return f"{label}.db", tmp_path.read_bytes()
    finally:
        tmp_path.unlink(missing_ok=True)


def validate_sqlite_database(path: Path) -> None:
    if not path.exists() or path.stat().st_size < 100:
        raise ValueError("The uploaded file is not a valid SQLite database")
    header = path.read_bytes()[:16]
    if header != b"SQLite format 3\x00":
        raise ValueError("The uploaded file is not a SQLite database")
    connection = sqlite3.connect(f"file:{path}?mode=ro", uri=True, timeout=5)
    try:
        try:
            check = connection.execute("PRAGMA integrity_check").fetchall()
        except sqlite3.DatabaseError as exc:
            raise ValueError(f"SQLite integrity check failed: {exc}") from exc
        if not check or str(check[0][0]).lower() != "ok":
            raise ValueError("SQLite integrity check failed")
        tables: dict[str, set[str]] = {}
        try:
            table_rows = connection.execute(
                "SELECT name FROM sqlite_master WHERE type='table'"
            ).fetchall()
            for row in table_rows:
                table = str(row[0])
                columns = {
                    str(col[1])
                    for col in connection.execute(f"PRAGMA table_info('{table}')").fetchall()
                }
                tables[table] = columns
        except sqlite3.DatabaseError as exc:
            raise ValueError(f"Not a readable SlágerSor song database: {exc}") from exc
        for table, required in REQUIRED_SQLITE_TABLES.items():
            if table not in tables:
                raise ValueError(f"Not a SlágerSor song database: missing table {table}")
            missing = [column for column in required if column not in tables[table]]
            if missing:
                raise ValueError(
                    f"Not a SlágerSor song database: table {table} is missing {', '.join(missing)}"
                )
    finally:
        connection.close()


def import_database(
    name: str,
    data: bytes,
    *,
    overwrite: bool = False,
    activate: bool = False,
    settings: Settings | None = None,
) -> dict[str, Any]:
    current = settings or get_settings()
    value = str(name or "").strip()
    if value.lower().endswith((".db", ".sqlite", ".sqlite3")):
        value = Path(value).stem
    if not is_valid_database_name(value):
        raise ValueError(
            "Invalid database name. Use letters, digits, '.', '_' or '-' (no path or .db suffix)."
        )
    directory = database_dir(current)
    directory.mkdir(parents=True, exist_ok=True)
    destination = directory / f"{value}.db"
    if destination.exists() and not overwrite:
        raise FileExistsError(f"Database already exists: {value}")
    tmp_path = directory / f".{value}.{os.getpid()}.importing"
    sidecars: list[Path] = []
    try:
        tmp_path.write_bytes(data)
        # A SQLite file written in WAL mode loses the WAL sidecar on upload; the
        # rows then live only in the missing -wal file. Refuse such a file
        # instead of importing an apparently empty catalog.
        if data[18:20] == b"\x02\x02" and data[20:21] not in (b"\x01", b"\x02"):
            raise ValueError(
                "The uploaded database was copied while its WAL file was still "
                "pending; export it again from the admin page."
            )
        validate_sqlite_database(tmp_path)
        from . import db

        url = _url_for_path(tmp_path)
        db.run_migrations(url)
        # Flush any WAL before moving the validated file into place.
        conn = sqlite3.connect(str(tmp_path), timeout=30)
        try:
            conn.execute("PRAGMA wal_checkpoint(TRUNCATE)")
        finally:
            conn.close()
        if destination.exists():
            # Replacing an existing unselected catalog: move old sidecars away.
            try:
                conn = sqlite3.connect(str(destination), timeout=30)
                try:
                    conn.execute("PRAGMA wal_checkpoint(TRUNCATE)")
                finally:
                    conn.close()
            except sqlite3.Error:
                pass
        _seed_database_url(url)
        conn = sqlite3.connect(str(tmp_path), timeout=30)
        try:
            conn.execute("PRAGMA wal_checkpoint(TRUNCATE)")
        finally:
            conn.close()
        for suffix in ("-wal", "-shm"):
            Path(f"{tmp_path}{suffix}").unlink(missing_ok=True)
        if destination.exists():
            connection = sqlite3.connect(str(destination), timeout=30)
            try:
                connection.execute("PRAGMA wal_checkpoint(TRUNCATE)")
            finally:
                connection.close()
        os.replace(tmp_path, destination)
        for suffix in ("-wal", "-shm"):
            side = Path(f"{tmp_path}{suffix}")
            old_side = Path(f"{destination}{suffix}")
            if old_side.exists():
                old_side.unlink(missing_ok=True)
            if side.exists():
                os.replace(side, Path(f"{destination}{suffix}"))
    except Exception:
        tmp_path.unlink(missing_ok=True)
        for suffix in ("-wal", "-shm"):
            Path(f"{tmp_path}{suffix}").unlink(missing_ok=True)
        raise
    if activate:
        return activate_database(value, settings=current)
    return _describe(_url_for_path(destination), value, effective_database_url(current), current)


# File the process-wide engine was configured for by activate_database()
# (URLs can differ in spelling/resolution; deleting uses the file itself).
_ENGINE_PATH: Path | None = None


def engine_database_path() -> Path | None:
    return _ENGINE_PATH


def engine_points_to(url: str) -> bool:
    if _ENGINE_PATH is None:
        return False
    path = _sqlite_path(url)
    if path is None:
        return False
    try:
        return path.resolve() == _ENGINE_PATH.resolve()
    except OSError:
        return False


def activate_database(
    value: str | None,
    *,
    settings: Settings | None = None,
    persist: bool = True,
    migrate: bool = True,
    seed: bool = True,
) -> dict[str, Any]:
    """Switch the runtime engine to a database, migrating/seeding as needed."""
    from . import db
    from .collector import service

    current = settings or get_settings()
    with _SWITCH_LOCK:
        url = resolve_database(value, current)
        path = _sqlite_path(url)
        if path is not None:
            path.parent.mkdir(parents=True, exist_ok=True)
        # Switching swaps the process-wide engine, so it must not race a game
        # reading another database or a background job using the old engine.
        from .server.jobs import _READ_LOCK, _STATE_LOCK

        with _STATE_LOCK, _READ_LOCK:
            global _ENGINE_PATH
            db.configure_engine(url)
            _ENGINE_PATH = _sqlite_path(url)
            if migrate:
                db.run_migrations(url)
            if seed:
                with db.session_scope() as session:
                    service.seed_genres(session)
            if persist:
                _persist_active(url, current)
            return _describe(url, _default_name(url, current), url, current)
