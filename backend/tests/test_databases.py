from __future__ import annotations

import sqlite3

from sqlalchemy import select

from slagersor import databases
from slagersor.collector import service
from slagersor.db import session_scope
from slagersor.models import Song
from tests.conftest import make_deezer_detail


def test_database_switch_api_isolates_catalogs(client, db_env, tmp_path):
    with session_scope() as session:
        service.ingest_deezer_track(
            session,
            make_deezer_detail(
                track_id=601,
                title="Base Song",
                artist="Base Artist",
                preview="https://preview.example/601.mp3",
            ),
            scope="hu",
            genres=["pop"],
            discovered_via="test",
        )
    listing = client.get("/api/databases").json()
    base = listing["active"]
    assert base["song_count"] == 1
    assert base["chart_entry_count"] == 0
    base_name = base["name"]

    switched = client.post("/api/databases/select", json={"database": "charts"})
    assert switched.status_code == 200
    payload = switched.json()
    assert payload["active"]["name"] == "charts"
    assert payload["active"]["exists"] is True
    assert payload["active"]["active"] is True
    assert payload["active"]["song_count"] == 0
    assert any(
        item["name"] == "charts" and item["active"] for item in payload["items"]
    )
    charts_db = tmp_path / "data" / "databases" / "charts.db"
    assert charts_db.exists()
    assert client.get("/api/stats").json()["total"] == 0
    assert databases.effective_database_url().endswith(str(charts_db.resolve()))

    # Switching back restores the original catalog without losing its data.
    restored = client.post("/api/databases/select", json={"database": base_name})
    assert restored.status_code == 200
    assert restored.json()["active"]["name"] == base_name
    assert client.get("/api/stats").json()["total"] == 1
    assert client.get("/api/songs").json()["items"][0]["title"] == "Base Song"

    # Invalid names are rejected.
    bad = client.post("/api/databases/select", json={"database": "../../evil"})
    assert bad.status_code == 400


def test_database_select_blocked_while_job_active(client, monkeypatch):
    from slagersor.server import main as main_module

    monkeypatch.setattr(main_module.job_manager, "active_count", lambda: 1)
    response = client.post("/api/databases/select", json={"database": "other"})
    assert response.status_code == 409
    assert "background jobs" in response.json()["detail"]


def test_cli_database_option_migrates_and_db_use_persists(db_env, tmp_path):
    from typer.testing import CliRunner

    from slagersor.collector.cli import app as cli_app

    runner = CliRunner()
    result = runner.invoke(cli_app, ["--database", "alt", "db", "upgrade"])
    assert result.exit_code == 0, result.output
    alt_path = tmp_path / "data" / "databases" / "alt.db"
    assert alt_path.exists()
    conn = sqlite3.connect(alt_path)
    try:
        tables = {
            row[0]
            for row in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")
        }
        assert {"songs", "external_tracks", "year_evidence", "chart_entries"} <= tables
        assert conn.execute("SELECT COUNT(*) FROM genres").fetchone()[0] == 11
    finally:
        conn.close()

    result2 = runner.invoke(cli_app, ["db", "list"])
    assert result2.exit_code == 0, result2.output
    assert "alt" in result2.output

    result3 = runner.invoke(cli_app, ["db", "use", "alt"])
    assert result3.exit_code == 0, result3.output
    assert (tmp_path / "data" / "active_database.json").exists()
    assert databases.effective_database_url().endswith(str(alt_path.resolve()))


def test_migration_upgrades_existing_catalog_preserving_songs(tmp_path):
    from alembic import command
    from alembic.config import Config

    from slagersor.config import ROOT_DIR
    from slagersor.db import run_migrations

    url = f"sqlite:///{tmp_path / 'legacy.db'}"
    cfg = Config(str(ROOT_DIR / "backend" / "alembic.ini"))
    cfg.set_main_option("script_location", str(ROOT_DIR / "backend" / "migrations"))
    cfg.set_main_option("sqlalchemy.url", url)
    cfg.attributes["database_url"] = url
    command.upgrade(cfg, "44aff3d9b8f6")

    conn = sqlite3.connect(tmp_path / "legacy.db")
    try:
        assert "chart_entries" not in {
            row[0]
            for row in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")
        }
        conn.execute(
            "INSERT INTO songs (title, artist, year_status, year_locked, scope, active, created_at, updated_at) "
            "VALUES ('Legacy', 'Artist', 'verified', 0, 'hu', 1, '2026-01-01', '2026-01-01')"
        )
        conn.commit()
    finally:
        conn.close()

    run_migrations(url)
    conn = sqlite3.connect(tmp_path / "legacy.db")
    try:
        tables = {
            row[0]
            for row in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")
        }
        assert "chart_entries" in tables
        assert conn.execute("SELECT COUNT(*) FROM songs").fetchone()[0] == 1
        indexes = {
            row[0]
            for row in conn.execute(
                "SELECT name FROM sqlite_master WHERE type='index' AND tbl_name='chart_entries'"
            )
        }
        assert "ix_chart_entries_year_source" in indexes
    finally:
        conn.close()
