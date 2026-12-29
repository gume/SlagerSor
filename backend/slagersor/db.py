from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Any

from sqlalchemy import create_engine, event
from sqlalchemy.engine import Engine
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from .config import get_settings


class Base(DeclarativeBase):
    pass


_engine: Engine | None = None
_session_factory: sessionmaker[Session] | None = None
_configured_url: str | None = None


def _make_engine(url: str) -> Engine:
    connect_args = {"check_same_thread": False, "timeout": 30} if url.startswith("sqlite") else {}
    engine = create_engine(url, future=True, connect_args=connect_args)

    if url.startswith("sqlite"):

        @event.listens_for(engine, "connect")
        def _sqlite_pragmas(dbapi_connection, _connection_record):  # type: ignore[no-untyped-def]
            cursor = dbapi_connection.cursor()
            try:
                cursor.execute("PRAGMA foreign_keys=ON")
                if ":memory:" not in url:
                    cursor.execute("PRAGMA journal_mode=WAL")
            finally:
                cursor.close()

    return engine


def default_database_url() -> str:
    """Resolve the active database URL (persisted console selection or env).

    A console selection that no longer exists on disk (moved/deleted file) is
    ignored instead of being migrated as a new, empty catalog.
    """
    from .databases import effective_database_url, selection_url

    settings = get_settings()
    try:
        selected = selection_url(settings)
        if selected and not _url_file_missing(selected):
            return selected
    except Exception:  # noqa: BLE001 - never block engine setup on selection state
        pass
    return settings.database_url


def _url_file_missing(url: str) -> bool:
    if not url.startswith("sqlite:///") or url in ("sqlite:///:memory:", "sqlite:///"):
        return False
    raw = url[len("sqlite:///"):]
    if not raw or raw == ":memory:":
        return False
    path = Path("/" + raw.lstrip("/")) if raw.startswith("/") else Path(raw)
    return not path.exists()


def configure_engine(url: str | None = None) -> Engine:
    """Create (or reuse) the engine for a database URL. Mainly used by tests."""
    global _engine, _session_factory, _configured_url
    target = url or default_database_url()
    if _engine is not None and target == _configured_url:
        return _engine
    if _engine is not None:
        _engine.dispose()
    _engine = _make_engine(target)
    _configured_url = target
    _session_factory = sessionmaker(bind=_engine, expire_on_commit=False, autoflush=False)
    return _engine


def get_engine() -> Engine:
    if _engine is None:
        return configure_engine()
    return _engine


def current_database_url() -> str:
    """URL of the currently configured engine (or the active default)."""
    return _configured_url or default_database_url()


def get_session_factory() -> sessionmaker[Session]:
    if _session_factory is None:
        configure_engine()
    assert _session_factory is not None
    return _session_factory


@contextmanager
def session_scope() -> Iterator[Session]:
    session = get_session_factory()()
    try:
        yield session
        session.commit()
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()


def _migration_lock() -> Any:
    from .server.jobs import MIGRATION_LOCK

    return MIGRATION_LOCK


def run_migrations(url: str | None = None) -> None:
    """Run Alembic migrations to head against a specific database URL."""
    from alembic import command
    from alembic.config import Config

    target = url or default_database_url()
    backend_dir = Path(__file__).resolve().parents[1]
    cfg = Config(str(backend_dir / "alembic.ini"))
    cfg.set_main_option("script_location", str(backend_dir / "migrations"))
    cfg.set_main_option("sqlalchemy.url", target.replace("%", "%%"))
    cfg.attributes["database_url"] = target
    with _migration_lock():
        command.upgrade(cfg, "head")


def database_path(url: str | None = None) -> Path | None:
    """Return the local file path for a SQLite URL, or None for other backends."""
    target = url or get_settings().database_url
    if not target.startswith("sqlite:///"):
        return None
    raw = target[len("sqlite:///") :]
    if not raw or raw == ":memory:":
        return None
    if raw.startswith("/"):
        return Path("/" + raw.lstrip("/"))
    return Path(raw)


def reset_engine() -> None:
    global _engine, _session_factory, _configured_url
    if _engine is not None:
        _engine.dispose()
    _engine = None
    _session_factory = None
    _configured_url = None
