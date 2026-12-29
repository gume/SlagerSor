from __future__ import annotations

import json as json_module
from pathlib import Path

import httpx
import pytest

from slagersor import db
from slagersor.collector import discogs, identify, llm
from slagersor.collector.discogs import DiscogsLookup
from slagersor.config import get_settings
from tests.test_game import seed_catalog


def _song_catalog(tmp_path) -> Path:
    path = Path(get_settings().data_dir) / "databases" / "ident.db"
    path.parent.mkdir(parents=True, exist_ok=True)
    seed_catalog(
        f"sqlite:///{path}",
        [
            dict(title="Carolina", artist="Szécsi Pál", year=1969, chart_year=1969, rank=None,
                 source="hungarian_song_list"),
        ],
    )
    return path


@pytest.fixture()
def ident_song(db_env, tmp_path):
    path = _song_catalog(tmp_path)
    db.configure_engine(f"sqlite:///{path}")
    from sqlalchemy import select

    from slagersor.models import Song

    with db.session_scope() as session:
        song_id = session.scalar(select(Song.id).where(Song.title == "Carolina"))
    yield path, song_id
    db.configure_engine(db_env)


def test_llm_configuration_status(client):
    status = client.get("/api/llm/status").json()
    assert "configured" in status and "discogs_configured" in status
    assert status["configured"] in (True, False)


def test_identify_flow_discogs_youtube_llm(ident_song, monkeypatch):
    path, song_id = ident_song
    from slagersor.collector import clips

    def fake_discogs_find(title, artist, settings=None):
        return DiscogsLookup(
            title=f"{artist} - {title}",
            artists=[artist],
            release_id=4242,
            formats=['Vinyl', '7"', '45 RPM'],
            title_spellings=[f"{artist} - {title}", title],
        )

    monkeypatch.setattr(discogs, "find", fake_discogs_find, raising=True)
    monkeypatch.setattr(discogs, "has_token", lambda settings=None: True, raising=True)

    def fake_pick(title, artist, *, instrumental=False, limit=5, min_score=0.4):
        chosen = clips.YouTubeCandidate(
            video_id="vidABC", title=f"{artist} - {title} (Audio)", duration=200, channel="Topic"
        )
        return chosen, [
            {**chosen.as_dict(), "score": 0.95},
            {
                "video_id": "cover1",
                "title": f"{title} (cover)",
                "channel": "Covers",
                "duration": 190,
                "score": 0.4,
            },
        ]

    monkeypatch.setattr(clips, "pick_video", fake_pick, raising=True)

    def fake_llm(*, chart, discogs, candidates, settings=None, cache=True):
        assert chart["title"] == "Carolina"
        assert discogs["release_id"] == 4242
        assert {item["id"] for item in candidates} == {"vidABC", "cover1"}
        return llm.LLMVerdict(
            choice="vidABC",
            confidence=0.92,
            reason="Official Topic channel, same title and artist.",
            year_hint=1969,
            model="fake-lm",
        )

    monkeypatch.setattr(llm, "check_identification", fake_llm, raising=True)
    monkeypatch.setattr(llm, "is_configured", lambda settings=None: True, raising=True)

    with db.session_scope() as session:
        from slagersor.models import Song

        song = session.get(Song, song_id)
        result = identify.identify(session, song)

    assert result["discogs"]["release_url"] == "https://www.discogs.com/release/4242"
    assert result["youtube"]["chosen"]["video_id"] == "vidABC"
    assert result["llm"]["choice"] == "vidABC"
    assert result["clip"]["discogs_release_id"] == "4242"
    assert result["clip"]["llm_model"] == "fake-lm"
    assert result["clip"]["status"] == "candidate"
    # The identified year is applied as a locked manual decision.
    assert result["year"]["year"] == 1969
    with db.session_scope() as session:
        from slagersor.models import YearEvidence, Song

        rows = session.query(YearEvidence).filter_by(song_id=song_id).all()
        kinds = {(row.source, row.kind) for row in rows}
        assert ("discogs", "identification") in kinds
        assert ("youtube", "identification") in kinds
        assert ("llm", "identification") in kinds
        manual = [row for row in rows if row.source == "manual" and row.kind == "year"]
        assert manual and manual[0].proposed_year == 1969
        llm_row = next(row for row in rows if row.source == "llm" and row.kind == "identification")
        assert llm_row.proposed_year == 1969
        second_row = next(row for row in rows if row.source.startswith("second:LLM"))
        assert second_row.proposed_year == 1969
        song = session.get(Song, song_id)
        assert song.year == 1969 and song.year_locked is True
        assert song.year_status in ("verified", "corroborated")


def test_llm_evidence_decision_recomputes_years(ident_song):
    path, song_id = ident_song
    from slagersor.collector import service

    with db.session_scope() as session:
        from slagersor.models import YearEvidence

        service.upsert_evidence(
            session, song_id, source="manual", external_id="manual-1", proposed_year=1970,
            detail="reviewer note", kind="year",
        )
        evidence = session.query(YearEvidence).filter_by(song_id=song_id, source="manual").one()
        service.recompute_song_status(session, session.get(__import__("slagersor.models", fromlist=["Song"]).Song, song_id))
        evidence_id = evidence.id
    with db.session_scope() as session:
        pass
    # Reset through the API: a dismissed year row must stop counting.
    # (Status only changes for locked songs; here we only check the flag.)
    from fastapi.testclient import TestClient

    from slagersor.server.main import app

    client = TestClient(app)
    response = client.patch(f"/api/evidence/{evidence_id}", json={"status": "dismissed"})
    assert response.status_code == 200
    assert response.json()["status"] == "dismissed"


def test_llm_complete_uses_openai_compatible_endpoint(tmp_path, monkeypatch):
    from slagersor.config import Settings, reset_settings

    settings = Settings(
        data_dir=tmp_path,
        llm_base_url="https://llm.test/v1",
        llm_model="test-model",
        llm_api_key="secret",
        llm_min_interval_s=0,
    )
    calls = []

    def fake_post(url, headers=None, json=None, timeout=None):
        calls.append((url, headers.get("Authorization"), json))
        body = {"ok": True, "choice": "v1", "confidence": 0.9, "reason": "same", "year_hint": 1985}
        return httpx.Response(
            200,
            json={
                "model": "test-model",
                "choices": [{"message": {"content": "```json\n" + json_module.dumps(body) + "\n```"}}],
                "usage": {"total_tokens": 42},
            },
        )

    monkeypatch.setattr(llm.httpx, "post", fake_post)
    text = llm.complete("system", "user", settings=settings)
    assert text["json"]["ok"] is True
    assert calls[0][0] == "https://llm.test/v1/chat/completions"
    assert calls[0][1] == "Bearer secret"
    # Some reasoning models reject temperature: never send it.
    assert "temperature" not in calls[0][2]
    # A repeat question is served from the cache.
    again = llm.complete("system", "user", settings=settings)
    assert again.get("_cached") is True
    assert len(calls) == 1


def test_llm_complete_reads_structured_content_blocks(tmp_path, monkeypatch):
    from slagersor.config import Settings

    settings = Settings(
        data_dir=tmp_path,
        llm_base_url="https://llm.test/v1",
        llm_model="reasoning-model",
        llm_api_key="secret",
        llm_min_interval_s=0,
    )

    def fake_post(url, headers=None, json=None, timeout=None):
        return httpx.Response(
            200,
            json={
                "model": "reasoning-model",
                "choices": [
                    {
                        "message": {
                            "content": [
                                {"type": "thinking", "thinking": "Let me think {not json}"},
                                {
                                    "type": "text",
                                    "text": (
                                        "Here is the answer:\n"
                                        '{"choice": "v1", "confidence": 0.8, '
                                        '"reason": "same", "year": 1971}'
                                    ),
                                },
                            ]
                        }
                    }
                ],
            },
        )

    monkeypatch.setattr(llm.httpx, "post", fake_post)
    result = llm.complete("system", "structured", settings=settings)
    assert result["json"]["choice"] == "v1"
    assert result["json"]["year"] == 1971
    assert "not json" not in result["content"]
    verdict = llm.check_identification(
        chart={"year": 1970, "artist": "A", "title": "T"},
        discogs=None,
        candidates=[{"id": "v1", "title": "T"}],
        settings=settings,
        cache=False,
    )
    assert verdict.choice == "v1"
    assert verdict.year_hint == 1971


def test_llm_errors_are_readable(tmp_path, monkeypatch):
    from slagersor.config import Settings

    settings = Settings(
        data_dir=tmp_path, llm_base_url="https://llm.test/v1", llm_model="retired", llm_api_key="k"
    )

    def fake_post(url, headers=None, json=None, timeout=None):
        return httpx.Response(404, text='{"error": "This model is no longer available"}')

    monkeypatch.setattr(llm.httpx, "post", fake_post)
    with pytest.raises(llm.LLMError) as excinfo:
        llm.complete("s", "u", settings=settings)
    assert "no longer available" in str(excinfo.value)
    with pytest.raises(llm.LLMError):
        llm.complete("s", "u", settings=Settings(data_dir=tmp_path))


def test_identify_can_keep_the_year_informational(ident_song, monkeypatch):
    path, song_id = ident_song
    from slagersor.collector import clips, discogs, llm
    from slagersor.collector.discogs import DiscogsLookup

    monkeypatch.setattr(discogs, "has_token", lambda settings=None: True)
    monkeypatch.setattr(
        discogs, "find",
        lambda title, artist, settings=None, **kw: DiscogsLookup(
            title=f"{artist} - {title}", artists=[artist], release_id=1, year=1970
        ),
    )
    chosen = clips.YouTubeCandidate(video_id="vX", title="Carolina", duration=200)
    monkeypatch.setattr(clips, "pick_video", lambda *a, **k: (chosen, [{**chosen.as_dict(), "score": 0.9}]))
    monkeypatch.setattr(llm, "is_configured", lambda settings=None: True)
    monkeypatch.setattr(
        llm, "check_identification",
        lambda **kw: llm.LLMVerdict(choice="vX", confidence=0.9, reason="ok", model="m", year_hint=1970),
    )
    with db.session_scope() as session:
        from slagersor.models import Song

        song = session.get(Song, song_id)
        result = identify.identify(session, song, apply_year=False)
        assert "year" not in result or result.get("year") is None
        assert song.year_locked is False
