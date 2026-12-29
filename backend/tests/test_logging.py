from __future__ import annotations

import logging


def test_configure_logging_writes_persistent_file(tmp_path, monkeypatch):
    from slagersor import logging_setup

    target = tmp_path / "logs" / "slagersor.log"
    monkeypatch.setenv("SLAGERSOR_LOG_FILE", str(target))
    try:
        path = logging_setup.configure_logging(force=True)
        assert path == target.resolve()
        assert target.exists()
        logging.getLogger("slagersor.logtest").warning("identify failed %s", "example")
        for handler in logging.getLogger().handlers:
            handler.flush()
        content = target.read_text(encoding="utf-8")
        assert "identify failed example" in content
        assert logging.getLogger("slagersor.logtest").getEffectiveLevel() == logging.INFO
        # Configuring the same path twice does not duplicate log handlers.
        logging_setup.configure_logging()
        marked = [
            handler
            for handler in logging.getLogger().handlers
            if getattr(handler, "_slagersor_handler", False)
        ]
        assert len(marked) == 2  # one rotating file + one console handler
    finally:
        logging_setup._remove_marked_handlers()
        logging_setup._configured_path = None


def test_app_startup_configures_logging_and_uvicorn_propagates(monkeypatch):
    from slagersor.collector import cli
    from slagersor.server import main

    called = {}
    monkeypatch.setattr(main, "configure_logging", lambda: called.setdefault("called", True))
    monkeypatch.setattr(cli, "_run_migrations", lambda: None)
    monkeypatch.setattr(main, "session_scope", lambda: _NullSession())
    monkeypatch.setattr(main.service, "seed_genres", lambda session: None)
    import uvicorn

    def fake_run(app, **kwargs):
        called["kwargs"] = kwargs

    monkeypatch.setattr(uvicorn, "run", fake_run)
    main.run()
    assert called["called"] is True
    assert called["kwargs"]["log_config"] is None


def test_migrations_keep_persistent_logging_handlers(db_env, tmp_path, monkeypatch):
    from slagersor import logging_setup
    from slagersor.db import run_migrations

    target = tmp_path / "logs" / "migrations.log"
    monkeypatch.setenv("SLAGERSOR_LOG_FILE", str(target))
    try:
        logging_setup.configure_logging(force=True)
        run_migrations("sqlite:///" + str(tmp_path / "migrations.db"))
        app_logger = logging.getLogger("slagersor.migrations-test")
        assert not app_logger.disabled
        handlers = logging.getLogger().handlers
        assert any(
            getattr(handler, "_slagersor_handler", False)
            and getattr(handler, "baseFilename", None) == str(target.resolve())
            for handler in handlers
        )
        app_logger.warning("after migrations")
        for handler in handlers:
            handler.flush()
        assert "after migrations" in target.read_text(encoding="utf-8")
    finally:
        logging_setup._remove_marked_handlers()
        logging_setup._configured_path = None


class _NullSession:
    def __enter__(self):
        return None

    def __exit__(self, *args):
        return False
