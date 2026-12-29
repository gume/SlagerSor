from __future__ import annotations

import pytest

from slagersor import db
from slagersor.collector import chart_year, discogs
from slagersor.collector.discogs import DiscogsLookup
from slagersor.models import AdminAudit, ChartEntry, Song, YearEvidence


def _song_with_charts(session, *, years=(1973,), title="Ringasd el magad", artist="LGT"):
    song = Song(
        title=title,
        artist=artist,
        year=None,
        year_status="unverified",
        year_locked=False,
        scope="hu",
        active=True,
    )
    session.add(song)
    session.flush()
    for year in years:
        session.add(
            ChartEntry(
                song_id=song.id,
                chart_source="hungarian_song_list",
                chart_name="Hungarian song list (hungarian.txt)",
                chart_year=year,
                rank=1 if year == years[0] else None,
                placement_label="1." if year == years[0] else None,
                external_key=f"hungarian_song_list:{year}:{song.id}",
                source_url="https://example.test/list",
            )
        )
    session.flush()
    return song


def _fake_discogs(monkeypatch, lookup):
    monkeypatch.setattr(discogs, "has_token", lambda settings=None: True)
    calls = []

    def fake_find(title, artist, settings=None, **kwargs):
        calls.append((title, artist, kwargs))
        return lookup

    monkeypatch.setattr(discogs, "find", fake_find)
    return calls


def test_chart_year_is_applied_and_discogs_corroborates(db_env, monkeypatch):
    calls = _fake_discogs(
        monkeypatch,
        DiscogsLookup(
            title="LGT - Ringasd el magad",
            artists=["LGT"],
            release_id=123,
            formats=['Vinyl', '7"'],
            year=1973,
            released="1973",
        ),
    )
    with db.session_scope() as session:
        song = _song_with_charts(session)
        song_id = song.id
        result = chart_year.apply_chart_year(session, song)
        assert result["applied"] is True
        assert result["year"]["year"] == 1973
        assert result["year"]["status"] == "corroborated"
        assert result["warnings"] == []
        assert song.year == 1973
        assert song.year_date == "1973"
        assert song.year_locked is True
        assert song.year_status == "corroborated"
        assert "Discogs release confirms 1973" in (song.status_note or "")

        rows = session.query(YearEvidence).filter_by(song_id=song_id).all()
        manual = next(row for row in rows if row.source == "manual")
        assert manual.kind == "year"
        assert manual.proposed_year == 1973
        assert "Hungarian song list" in (manual.detail or "")
        assert manual.source_url == "https://example.test/list"
        second = next(row for row in rows if row.source == "second:Chart")
        assert second.kind == "identification"
        assert second.proposed_year == 1973
        discogs_row = next(row for row in rows if row.source == "discogs")
        assert discogs_row.kind == "identification"
        assert discogs_row.proposed_year == 1973
        audit = session.query(AdminAudit).filter_by(song_id=song_id).one()
        assert audit.action == "chart_year"
    # Discogs was asked with the chart year as a hint and no detail fetch.
    assert calls[0][2]["year_hint"] == 1973
    assert calls[0][2]["fetch_details"] is False


def test_multiple_chart_years_can_be_chosen(db_env, monkeypatch):
    monkeypatch.setattr(discogs, "has_token", lambda settings=None: False)
    with db.session_scope() as session:
        song = _song_with_charts(session, years=(1973, 1974))
        song_id = song.id
        default = chart_year.apply_chart_year(session, song, crosscheck=False)
        assert default["year"]["year"] == 1973
        assert default["chart_years"] == [1973, 1974]
        # Trying to apply a different year while locked is refused, not silently
        # overwriting the manual decision.
        refused = chart_year.apply_chart_year(session, song, year=1974, crosscheck=False)
        assert refused["applied"] is False
        assert refused["warnings"]
        assert song.year == 1973
        session.query(YearEvidence).filter_by(song_id=song_id).delete()
        session.query(AdminAudit).filter_by(song_id=song_id).delete()
        song.year_locked = False
        session.flush()
        chosen = chart_year.apply_chart_year(session, song, year=1974, crosscheck=False)
        assert chosen["year"]["year"] == 1974
        assert song.year == 1974 and song.year_locked is True


def test_discogs_disagreement_is_flagged_but_chart_year_kept(db_env, monkeypatch):
    _fake_discogs(
        monkeypatch,
        DiscogsLookup(
            title="LGT - Ringasd el magad",
            artists=["LGT"],
            release_id=321,
            formats=['Vinyl', '7"'],
            year=1974,
            released="1974",
        ),
    )
    with db.session_scope() as session:
        song = _song_with_charts(session)
        result = chart_year.apply_chart_year(session, song)
        assert result["applied"] is True
        assert result["year"]["year"] == 1973
        assert result["warnings"]
        assert "Discogs lists 1974" in result["warnings"][0]
        assert song.year == 1973 and song.year_locked is True
        assert song.year_status == "verified"
        assert "Discogs" in (song.status_note or "")
        rows = session.query(YearEvidence).filter_by(song_id=song.id).all()
        assert any(row.source == "discogs" and row.proposed_year == 1974 for row in rows)


def test_chart_year_rejects_song_without_charts_and_unknown_year(db_env):
    with db.session_scope() as session:
        song = Song(title="No Chart", artist="Nobody", year=None, year_status="unverified")
        session.add(song)
        session.flush()
        with pytest.raises(ValueError, match="no chart entries"):
            chart_year.apply_chart_year(session, song)
    with db.session_scope() as session:
        charted = _song_with_charts(session, years=(1973,))
        with pytest.raises(ValueError, match="not present"):
            chart_year.apply_chart_year(session, charted, year=1999)


def test_chart_year_api(client, db_env):
    with db.session_scope() as session:
        song = _song_with_charts(session, years=(1973, 1974))
        song_id = song.id
    response = client.post(
        f"/api/songs/{song_id}/chart-year",
        json={"year": 1974, "crosscheck": False},
    )
    assert response.status_code == 200, response.text
    payload = response.json()
    assert payload["applied"] is True
    assert payload["year"]["year"] == 1974
    assert payload["song"]["year"] == 1974
    assert payload["song"]["year_locked"] is True
    assert any(item["source"] == "second:Chart" for item in payload["song"]["evidence"])
    assert any(chart["chart_name"].startswith("Hungarian") for chart in payload["song"]["charts"])
    invalid = client.post(
        f"/api/songs/{song_id}/chart-year", json={"year": 1999, "crosscheck": False}
    )
    assert invalid.status_code == 400
    # A second year request on a locked song reports the lock instead of changing it.
    locked = client.post(
        f"/api/songs/{song_id}/chart-year", json={"year": 1973, "crosscheck": False}
    )
    assert locked.status_code == 200
    assert locked.json()["applied"] is False
    assert locked.json()["song"]["year"] == 1974
