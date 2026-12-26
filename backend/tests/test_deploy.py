from __future__ import annotations

from pathlib import Path


def test_proxy_settings_are_optional_and_documented():
    from slagersor.config import Settings

    settings = Settings()
    assert settings.proxy_headers is False
    assert settings.root_path == ""
    assert settings.forwarded_allow_ips == "127.0.0.1"
    assert settings.cors_origins == []


def test_app_builds_with_root_path_helper():
    from slagersor.server.main import create_app

    app = create_app()
    assert app.root_path in ("", None)


def test_game_page_serves_assets_and_api_paths(client):
    page = client.get("/play")
    assert page.status_code == 200
    assert "/play/assets/game.js" in page.text
    js = client.get("/play/assets/game.js").text
    # The game talks to the API via absolute /api paths so a reverse proxy only
    # has to forward the domain root; no hard-coded host/port anywhere.
    assert "/api/game/meta" in js
    assert "127.0.0.1" not in js
    assert "localhost" not in js


def test_deployment_docs_exist():
    doc = Path(__file__).resolve().parents[2] / "docs" / "07-deployment.md"
    text = doc.read_text(encoding="utf-8")
    for marker in ("reverse proxy", "SLAGERSOR_PROXY_HEADERS", "SLAGERSOR_ROOT_PATH", "data repo"):
        assert marker in text
