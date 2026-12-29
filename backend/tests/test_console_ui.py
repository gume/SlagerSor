from __future__ import annotations


def test_console_playback_and_editor_controls_are_wired(client):
    js = client.get("/assets/app.js").text
    html = client.get("/").text

    # The list/dialog play button resolves Deezer or the stored audio clip,
    # and disables itself when there is no audio at all.
    assert "function audioSource(song)" in js
    assert "function canPlay(song)" in js
    assert "song.has_preview !== false" not in js
    assert "audioSource(song)" in js
    assert "noAudioTitle" in js
    assert "play-btn:disabled" in client.get("/assets/styles.css").text

    # Deezer refresh/check/play are grouped in their own clearly named section.
    assert 'id="deezer-section"' in js
    assert "modal-play-deezer" in js
    assert "modal-refresh-preview" in js
    assert "modal-check-preview" in js
    assert "noDeezerHint" in js
    assert "secDeezerHint" in js

    # The YouTube fallback is called a recorded audio clip, not a preview.
    assert "Recorded audio clip (YouTube source)" in js
    assert "Rögzített hangklip (YouTube-forrás)" in js
    assert "Preview clip (YouTube fallback)" not in js
    assert "Előzetes klip (YouTube tartalék)" not in js
    assert "clip-play-btn" in js

    # Evidence rows show the year and have a per-row dismiss/restore action
    # that names the source and external id (e.g. which YouTube candidate).
    assert "evidence-toggle" in js
    assert "identification-actions" not in js
    assert "noYear" in js

    # The chart column falls back to the compact chart summaries and shows
    # the chart year, so the date from the editor is visible in the catalog.
    assert "const compact = (song.charts || []).map" in js
    assert "chart_placements" in js

    assert "v=console-fixes" in html
