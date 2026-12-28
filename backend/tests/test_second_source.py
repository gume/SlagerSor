from __future__ import annotations


def test_manual_override_with_named_second_source(session, db_client_unused=None):
    from slagersor.collector import service
    from tests.test_service import _song_with_track

    song, _ = _song_with_track(session)
    service.update_song(
        session,
        song.id,
        {
            "year": 1975,
            "year_status": "corroborated",
            "year_locked": True,
            "note": "Single released 1975 (catalogue S 123)",
            "source_url": "https://en.wikipedia.org/wiki/Example_Song",
            "second_source": "Wikipedia",
            "second_source_detail": "infobox lists October 1975",
        },
    )
    assert song.year_locked is True
    assert song.year_status == "corroborated"
    manual = [item for item in song.evidence if item.source == "manual"]
    second = [item for item in song.evidence if item.source.startswith("second:")]
    assert len(manual) == 1 and len(second) == 1
    row = second[0]
    assert row.source == "second:Wikipedia"
    assert row.source_url == "https://en.wikipedia.org/wiki/Example_Song"
    assert row.proposed_year == 1975
    assert "infobox lists October 1975" in (row.detail or "")
    # The second source never re-resolves or unlocks the manual decision.
    assert song.year_status == "corroborated"


def test_api_override_accepts_second_source(client, db_client=None):
    from slagersor.collector import service
    from slagersor.db import session_scope
    from tests.conftest import make_deezer_detail

    with session_scope() as session:
        _, song = service.ingest_deezer_track(
            session,
            make_deezer_detail(track_id=404, title="Unknown Song", artist="Nobody"),
            scope="intl",
            genres=["pop"],
            discovered_via="test",
        )
        song_id = song.id
    response = client.patch(
        f"/api/songs/{song_id}",
        json={
            "year": 1981,
            "year_status": "verified",
            "year_locked": True,
            "note": "catalogue number and label checked",
            "second_source": "45cat",
            "source_url": "https://www.45cat.com/record/abc123",
        },
    )
    assert response.status_code == 200, response.text
    payload = response.json()
    second = [item for item in payload["evidence"] if item["source"] == "second:45cat"]
    assert second and second[0]["is_second_source"] is True
    assert payload["year"] == 1981 and payload["year_locked"] is True
    # The label is listed for the console picker.
    labels = client.get("/api/meta").json()
    assert labels  # meta still serves
