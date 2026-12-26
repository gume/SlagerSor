from __future__ import annotations


def test_reveal_check_markup_and_js(client):
    page = client.get("/play").text
    assert 'id="round-slot"' in page
    js = client.get("/play/assets/game.js").text
    for marker in ("loadSongCheck", "renderCheckPanel", "checkSong", "/api/songs/", "identification"):
        assert marker in js
