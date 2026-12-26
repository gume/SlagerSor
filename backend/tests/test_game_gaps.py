from __future__ import annotations

from pathlib import Path

import pytest

from tests.test_game import seed_catalog


def _track(track_id: int, title: str, artist: str, *, preview: bool = True, release: str = "1975-10-31") -> dict:
    return {
        "id": track_id,
        "title": title,
        "duration": 200,
        "release_date": release,
        "preview": f"https://preview.example/{track_id}.mp3" if preview else "",
        "artist": {"id": 1, "name": artist},
        "album": {"id": 2, "title": "Album"},
    }


def _configure(monkeypatch, tracks: dict[str, dict]) -> None:
    shim = {"tracks": tracks}

    def fake_get_json(self, path, params=None, **kwargs):
        if path.startswith("/track/"):
            track_id = path.rsplit("/", 1)[-1]
            if track_id in shim["tracks"]:
                return shim["tracks"][track_id]
            raise _not_found(path)
        if path == "/search":
            query = str((params or {}).get("q") or "").lower()
            data = []
            for tid, track in shim["tracks"].items():
                label = f"{track['artist']['name']} {track['title']}".lower()
                if query.split(" ")[0] in label:
                    data.append(
                        {
                            "id": int(tid),
                            "title": track["title"],
                            "artist": track["artist"],
                            "duration": track.get("duration"),
                            "preview": track.get("preview"),
                        }
                    )
            return {"data": data}
        if path == "/album":
            return {"data": []}
        raise _not_found(path)

    def _not_found(path):
        from slagersor.collector.http import NotFoundError

        return NotFoundError(f"404 for {path}")

    from slagersor.collector.deezer import DeezerClient

    monkeypatch.setattr(DeezerClient, "get_json", fake_get_json)


def _catalog(tmp_path, db_env) -> Path:
    from slagersor.config import get_settings

    path = Path(get_settings().data_dir) / "databases" / "gap.db"
    path.parent.mkdir(parents=True, exist_ok=True)
    seed_catalog(
        f"sqlite:///{path}",
        [
            dict(title="Missing One", artist="Gap Band", year=1979, chart_year=1979, rank=3),
            dict(title="Already Deezer", artist="Fine Band", year=1982, deezer_id=900, chart_year=1982, rank=5),
        ],
    )
    return path


def test_repair_deezer_gaps_finds_missing_previews(client, db_env, monkeypatch, tmp_path):
    path = _catalog(tmp_path, db_env)
    _configure(monkeypatch, {"501": _track(501, "Missing One", "Gap Band")})

    found = client.post("/api/game/deezer-gaps/scan", json={"database": "gap"})
    assert found.status_code == 200, found.text
    payload = found.json()
    assert payload["missing"] == 1
    assert payload["database"] == "gap"
    assert [item["title"] for item in payload["songs_list"]] == ["Missing One"]

    fixed = client.post("/api/game/deezer-gaps/repair", json={"database": "gap", "limit": 5})
    assert fixed.status_code == 200, fixed.text
    result = fixed.json()
    assert result["database"] == "gap"
    assert len(result["repaired"]) == 1
    assert result["repaired"][0]["title"] == "Missing One"
    assert result["repaired"][0]["deezer_id"] == "501"

    # The song becomes playable in the game catalog.
    from slagersor import game

    pool = game.build_pool(
        {
            "kind": "sort",
            "databases": ["gap"],
            "years": {"from": 1900, "to": 2100},
            "scopes": ["intl"],
            "charts": [{"source": None, "top": 0}],
        }
    )
    titles = {song["title"]: song for song in pool}
    assert titles["Missing One"]["deezer_id"] == "501"


def test_deezer_gap_repair_honours_global_cache(client, db_env, monkeypatch, tmp_path):
    _catalog(tmp_path, db_env)
    # No usable Deezer match (search returns nothing).
    _configure(monkeypatch, {})
    result = client.post("/api/game/deezer-gaps/repair", json={"database": "gap", "limit": 5}).json()
    assert result["repaired"] == []
    assert result["failed"][0]["title"] == "Missing One"
    # The attempt is recorded so a later run does not hammer Deezer again.
    again = client.post("/api/game/deezer-gaps/scan", json={"database": "gap"}).json()
    assert again["already_checked"] >= 1


def test_game_api_rejects_unknown_database_and_bad_years(client, db_env, tmp_path):
    _catalog(tmp_path, db_env)
    bad_db = client.post("/api/game/setup", json={"databases": ["nope"], "charts": []})
    assert bad_db.status_code == 400
    bad_range = client.post(
        "/api/game/setup",
        json={
            "databases": ["gap"],
            "database_years": {"gap": {"from": 2000, "to": 1990}},
            "charts": [{"source": None, "top": 10}],
        },
    )
    assert bad_range.status_code == 400
    missing = client.get("/api/game/sessions/g-missing")
    assert missing.status_code == 404
