from __future__ import annotations


def test_console_playback_and_editor_controls_are_wired(client):
    js = client.get("/assets/app.js").text
    helpers = client.get("/assets/fetch-helpers.js").text
    html = client.get("/").text
    js = helpers + js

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

    # Missing-year songs can apply an existing chart year in one click, with an
    # optional Discogs cross-check; the status survives a modal re-render and
    # long errors are readable/scrollable instead of off-screen.
    assert "chart-year-btn" in js
    assert "data-chart-year" in js
    assert "chart-year-crosscheck" in js
    assert "/chart-year" in js
    assert "setModalStatus" in js
    assert "state.modalStatus" in js
    assert "shortMessage" in js
    css = client.get("/assets/styles.css").text
    assert ".clip-status" in css
    assert "max-height" in css and "overflow-y: auto" in css
    assert "chartYearUse" in js

    assert "v=console-admin-12" in html


def test_modal_link_repair_handlers_use_the_bound_detail(client):
    # bindModalEvents() binds `detail`; a handler reading the outer `d` threw
    # "d is not defined" when the Discogs/MusicBrainz repair ran.
    js = client.get("/assets/app.js").text
    start = js.index("function bindModalEvents()")
    end = js.index("const identifyBtn = $('#identify-btn');", start)
    block = js[start:end]
    for key in ("mb-repair-btn", "discogs-repair-btn", "mb-enrich-btn", "discogs-enrich-btn"):
        assert key in block, key
    assert "state.detail = await api(`/api/songs/${detail.id}`);" in block
    for marker in ("detail.title", "detail.id"):
        assert marker in block
