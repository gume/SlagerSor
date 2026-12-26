from __future__ import annotations

import json
import re
import sqlite3
import threading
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


def _sqlite_path(url: str | None) -> Path | None:
    if not url or not url.startswith("sqlite:///") or url == "sqlite:///:memory:":
        return None
    raw = url[len("sqlite:///") :]
    if not raw or raw == ":memory:":
        return None
    if raw.startswith("/"):
        return Path("/" + raw.lstrip("/"))
    return Path(raw)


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
    return current.database_url


def _persist_active(url: str, settings: Settings) -> None:
    path = active_file(settings)
    path.parent.mkdir(parents=True, exist_ok=True)
    payload = {"url": url, "name": _default_name(url, settings)}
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
    entries: list[tuple[str, str]] = [(_default_name(current.database_url, current), current.database_url)]
    seen_urls = {current.database_url}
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
            if url in seen_urls:
                continue
            seen_urls.add(url)
            name = path.stem
            if name in seen_names:
                name = f"{DATABASES_SUBDIR}/{path.stem}"
            seen_names.add(name)
            entries.append((name, url))
    if active_url not in seen_urls:
        name = _default_name(active_url, current)
        if any(existing == name for existing, _ in entries):
            name = f"{DATABASES_SUBDIR}/{name}"
        entries.append((name, active_url))
        seen_urls.add(active_url)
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


def databases_payload(settings: Settings | None = None) -> dict[str, Any]:
    current = settings or get_settings()
    active_url = effective_database_url(current)
    items = list_databases(current)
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
        from .server.jobs import _STATE_LOCK

        with _STATE_LOCK:
            if migrate:
                db.run_migrations(url)
            db.configure_engine(url)
            if seed:
                with db.session_scope() as session:
                    service.seed_genres(session)
            if persist:
                _persist_active(url, current)
            return _describe(url, _default_name(url, current), url, current)
