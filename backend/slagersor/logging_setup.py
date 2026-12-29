from __future__ import annotations

import logging
import os
import sys
from logging.handlers import RotatingFileHandler
from pathlib import Path

from .config import get_settings

_HANDLER_MARK = "_slagersor_handler"
_configured_path: str | None = None


def log_file_path() -> Path:
    """Where the application keeps its persistent, rotating log file."""
    raw = (os.environ.get("SLAGERSOR_LOG_FILE") or "").strip()
    if raw:
        return Path(raw).expanduser()
    return Path(get_settings().data_dir) / "logs" / "slagersor.log"


def _remove_marked_handlers() -> None:
    root = logging.getLogger()
    for handler in list(root.handlers):
        if getattr(handler, _HANDLER_MARK, False):
            root.removeHandler(handler)
            handler.close()


def configure_logging(*, level: str | None = None, force: bool = False) -> Path:
    """Attach a rotating file handler (and console handler) to the root logger.

    All ``slagersor.*`` loggers and the uvicorn loggers propagate to the root
    logger, so both API requests and application errors are kept in one file
    for later analysis. The default location is ``<data_dir>/logs/slagersor.log``;
    set ``SLAGERSOR_LOG_FILE`` to override it.
    """
    global _configured_path
    path = log_file_path().resolve()
    if not force and _configured_path == str(path):
        return path
    path.parent.mkdir(parents=True, exist_ok=True)

    level_name = (
        level
        or os.environ.get("SLAGERSOR_LOG_LEVEL")
        or os.environ.get("SLAGERSOR_WEB_LOG_LEVEL")
        or "INFO"
    ).upper()
    numeric = getattr(logging, level_name, logging.INFO)
    formatter = logging.Formatter(
        "%(asctime)s %(levelname)s %(name)s %(message)s",
        datefmt="%Y-%m-%dT%H:%M:%S%z",
    )

    _remove_marked_handlers()
    root = logging.getLogger()
    root.setLevel(numeric)

    file_handler = RotatingFileHandler(
        path, maxBytes=5 * 1024 * 1024, backupCount=5, encoding="utf-8"
    )
    file_handler.setLevel(numeric)
    file_handler.setFormatter(formatter)
    setattr(file_handler, _HANDLER_MARK, True)
    root.addHandler(file_handler)

    # Keep the normal terminal output too; start.sh redirects it to its own log.
    console = logging.StreamHandler(sys.stderr)
    console.setLevel(numeric)
    console.setFormatter(formatter)
    setattr(console, _HANDLER_MARK, True)
    root.addHandler(console)

    # uvicorn's own loggers must reach the same root handlers. In run() we pass
    # log_config=None so uvicorn does not install/replace its own handlers.
    for name in ("uvicorn", "uvicorn.error", "uvicorn.access", "slagersor"):
        logger = logging.getLogger(name)
        logger.setLevel(numeric)
        logger.propagate = True

    _configured_path = str(path)
    logging.getLogger("slagersor").info("Log file: %s", path)
    return path
