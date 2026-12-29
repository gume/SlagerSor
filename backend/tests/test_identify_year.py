from __future__ import annotations

from pathlib import Path

from slagersor import db
from slagersor.collector import clips, discogs, identify, llm
from slagersor.collector.discogs import DiscogsLookup
from slagersor.config import get_settings
from tests.test_game import seed_catalog


def _song(tmp_path, title="Carolina"):
    path = Path(get_settings().data_dir) / "databases" / "yearid.db"
    path.parent.mkdir(parents=True, exist_ok=True)
    seed_catalog(
        f"sqlite:///{path}",
        [dict(title=title, artist="Szécsi Pál", chart_year=1969, source="hungarian_song_list")],
    )
    from slagersor import databases

    databases.activate_database("yearid", persist=False)
    from sqlalchemy import select

    from slagersor.models import Song

    with db.session_scope() as session:
        song = session.scalar(select(Song).where(Song.title == title))
        return song.id


def _fakes(monkeypatch, *, llm_year=None, discogs_year=None, choice="v1", confidence=0.9):
    monkeypatch.setattr(discogs, "has_token", lambda settings=None: True)
    # Never ask the real LLM from a test.
    monkeypatch.setattr(identify, "_llm_knowledge_year", lambda *a: None)
    monkeypatch.setattr(identify, "_musicbrainz_year", lambda *a: None)
    monkeypatch.setattr(
        discogs,
        "find",
        lambda title, artist, settings=None, **kw: DiscogsLookup(
            title=f"{artist} - {title}", artists=[artist], release_id=7, year=discogs_year
        ),
    )
    chosen = clips.YouTubeCandidate(video_id="v1", title="Szécsi Pál: Carolina", duration=200)
    monkeypatch.setattr(clips, "pick_video", lambda *a, **k: (chosen, [{**chosen.as_dict(), "score": 0.9}]))
    monkeypatch.setattr(llm, "is_configured", lambda settings=None: True)
    monkeypatch.setattr(
        llm,
        "check_identification",
        lambda **kw: llm.LLMVerdict(choice=choice, confidence=confidence, reason="looks right", model="m", year_hint=llm_year),
    )


def test_year_applied_when_the_llm_dates_the_song(db_env, tmp_path, monkeypatch):
    song_id = _song(tmp_path)
    _fakes(monkeypatch, llm_year=1974)
    with db.session_scope() as session:
        from slagersor.models import Song

        song = session.get(Song, song_id)
        result = identify.identify(session, song)
        assert result["year"]["year"] == 1974
        assert song.year == 1974 and song.year_locked is True
        assert song.year_status == "verified"


def test_year_falls_back_to_discogs_when_the_llm_gives_none(db_env, tmp_path, monkeypatch):
    song_id = _song(tmp_path)
    _fakes(monkeypatch, llm_year=None, discogs_year=1974)
    with db.session_scope() as session:
        from slagersor.models import Song

        song = session.get(Song, song_id)
        result = identify.identify(session, song)
        assert result["year"]["source"] == "Discogs"
        assert song.year == 1974 and song.year_locked is True
        from slagersor.models import YearEvidence

        rows = session.query(YearEvidence).filter_by(song_id=song_id).all()
        discogs_row = next(row for row in rows if row.source == "discogs")
        assert discogs_row.proposed_year == 1974
        second_row = next(row for row in rows if row.source.startswith("second:"))
        assert second_row.proposed_year == 1974


def test_year_falls_back_to_llm_knowledge(db_env, tmp_path, monkeypatch):
    song_id = _song(tmp_path)
    _fakes(monkeypatch, llm_year=None, discogs_year=None)
    # No MusicBrainz match, but the LLM can date its own identification.
    monkeypatch.setattr(identify, "_musicbrainz_year", lambda *a: None)
    monkeypatch.setattr(
        identify,
        "_llm_knowledge_year",
        lambda *a: {
            "year": 1974,
            "date": None,
            "source": "LLM knowledge",
            "note": "known Hungarian single",
            "url": None,
        },
    )
    with db.session_scope() as session:
        from slagersor.models import Song

        song = session.get(Song, song_id)
        result = identify.identify(session, song)
        assert result["year"]["source"] == "LLM knowledge"
        assert song.year == 1974


def test_musicbrainz_year_is_stored_as_regular_evidence(db_env, tmp_path, monkeypatch):
    song_id = _song(tmp_path)
    _fakes(monkeypatch, llm_year=None, discogs_year=None)
    monkeypatch.setattr(
        identify,
        "_musicbrainz_year",
        lambda *a: {
            "year": 1974,
            "date": "1974-05-01",
            "source": "MusicBrainz",
            "note": "identified recording",
            "url": "https://musicbrainz.org/recording/x",
            "reuse": True,
        },
    )
    with db.session_scope() as session:
        from slagersor.models import Song, YearEvidence

        song = session.get(Song, song_id)
        identify.identify(session, song)
        assert song.year == 1974
        assert not any(row.source == "manual" for row in session.query(YearEvidence).filter_by(song_id=song_id))


def test_low_confidence_does_not_apply_a_year(db_env, tmp_path, monkeypatch):
    song_id = _song(tmp_path)
    _fakes(monkeypatch, llm_year=1960, confidence=0.3)
    monkeypatch.setattr(identify, "_musicbrainz_year", lambda *a: None)
    monkeypatch.setattr(identify, "_llm_knowledge_year", lambda *a: None)
    with db.session_scope() as session:
        from slagersor.models import Song

        song = session.get(Song, song_id)
        identify.identify(session, song)
        assert song.year is None
        assert song.year_locked is False
