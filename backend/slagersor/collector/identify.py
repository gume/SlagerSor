"""Discogs / YouTube / LLM identification of a song without a Deezer preview.

The flow is strictly advisory: Discogs suggests a release, YouTube provides
audio candidates, and the optional LLM picks among the candidates. Results are
stored as *identification evidence* (``kind="identification"``) and in the
song's clip row; a human confirms before anything is treated as final, and no
step ever sets the gameplay year.
"""

from __future__ import annotations

import json
import logging
from datetime import datetime, timezone
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from . import discogs, llm
from .service import upsert_evidence

EVIDENCE_SOURCE_DISCOGS = "discogs"
EVIDENCE_SOURCE_YOUTUBE = "youtube"
EVIDENCE_SOURCE_LLM = "llm"

logger = logging.getLogger(__name__)


def _now_iso() -> str:
    return datetime.now(timezone.utc).replace(tzinfo=None).isoformat(timespec="seconds")


def _clip_row(session: Session, song_id: int):
    # Always a fresh query: a Song loaded before the clip row existed may hold
    # a stale (empty) collection in the identity map.
    return song_clip_query(session, song_id)


def song_clip_query(session: Session, song_id: int):
    """The clip/identification row of a song (fresh query, no ORM cache)."""
    from ..models import SongClip

    return session.scalar(
        select(SongClip)
        .where(SongClip.song_id == song_id, SongClip.provider.in_(("youtube", "discogs")))
        .execution_options(populate_existing=True)
    )


def _ensure_clip_row(session: Session, song_id: int):
    from ..models import SongClip

    row = _clip_row(session, song_id)
    if row is None:
        row = SongClip(song_id=song_id, provider="youtube", status="candidate")
        session.add(row)
        session.flush()
    return row


def identify(
    session: Session,
    song: Any,
    *,
    use_llm: bool = True,
    limit: int = 5,
    settings: Any = None,
    with_clip_row: bool = True,  # kept for API compatibility; the row is always stored
    apply_year: bool = True,
    search_youtube: bool = True,
) -> dict[str, Any]:
    """Identify a song via Discogs (+ YouTube candidates, + optional LLM)."""
    result: dict[str, Any] = {
        "song_id": int(song.id),
        "discogs": None,
        "youtube": {"chosen": None, "candidates": []},
        "llm": None,
        "clip": None,
        "warnings": [],
    }
    logger.info(
        "Identify start song=%s title=%r artist=%r use_llm=%s",
        song.id,
        song.title,
        song.artist,
        use_llm,
    )
    if discogs.has_token(settings):
        try:
            found = discogs.find(song.title, song.artist, settings=settings)
        except Exception as exc:  # noqa: BLE001 - optional helper
            found = None
            result["warnings"].append(f"Discogs error: {exc}")
            logger.warning(
                "Discogs lookup failed song=%s: %s", song.id, exc, exc_info=True
            )
        if found is not None:
            url = f"https://www.discogs.com/release/{found.release_id}" if found.release_id else None
            result["discogs"] = {
                "release_id": found.release_id,
                "release_url": url,
                "title": found.title,
                "artists": found.artists,
                "formats": found.formats,
                "title_spellings": found.title_spellings,
                # The release year (never a release date for old vinyl): used for
                # the year decision when the LLM does not supply one.
                "year": found.year,
                "released": found.released,
                "country": found.country,
            }
            upsert_evidence(
                session,
                song.id,
                source=EVIDENCE_SOURCE_DISCOGS,
                external_id=f"release:{found.release_id or found.title}",
                source_url=url,
                proposed_year=found.year,
                proposed_date=(found.year_date() if found.year else None),
                match_score=None,
                detail=(
                    f"Discogs release {found.title} ({', '.join(found.formats[:3])}) — "
                    f"artists: {', '.join(found.artists)}"
                ),
                kind="identification",
            )
    else:
        result["warnings"].append("Discogs token not configured")
    # YouTube: use the Discogs artist credit when known.
    artist_for_search = (
        (result["discogs"] or {}).get("artists", [song.artist])[0]
        if result["discogs"]
        else song.artist
    )
    title_for_search = song.title
    if result["discogs"] and result["discogs"].get("title"):
        parts = str(result["discogs"]["title"]).split(" - ", 1)
        title_for_search = parts[1].strip() if len(parts) == 2 else result["discogs"]["title"]
        if result["discogs"].get("title_spellings"):
            title_for_search = title_for_search or result["discogs"]["title_spellings"][-1]
    chosen, candidates = None, []
    if not search_youtube:
        # Discogs-only mode (metadata/link import): no yt-dlp search, keep the
        # video already stored for this song.
        row = song_clip_query(session, song.id)
        if row is not None and row.video_id:
            result["youtube"] = {
                "chosen": {
                    "video_id": row.video_id,
                    "url": f"https://www.youtube.com/watch?v={row.video_id}",
                    "title": row.video_title,
                },
                "candidates": [],
            }
        else:
            result["youtube"] = {"chosen": None, "candidates": []}
    try:
        from . import clips

        if search_youtube:
            chosen, candidates = clips.pick_video(
                title_for_search, artist_for_search, limit=max(1, min(10, limit))
            )
            result["youtube"] = {"chosen": chosen.as_dict(), "candidates": candidates}
    except Exception as exc:  # noqa: BLE001 - yt-dlp missing or search failed
        chosen, candidates = None, []
        result["youtube"] = {"chosen": None, "candidates": []}
        result["warnings"].append(f"YouTube search failed: {exc}")
        logger.warning(
            "YouTube search failed song=%s: %s", song.id, exc, exc_info=True
        )
    # LLM review of the candidates.
    if use_llm and candidates and llm.is_configured(settings):
        try:
            verdict = llm.check_identification(
                chart={
                    "year": song.year,
                    "artist": song.artist,
                    "title": song.title,
                    "chart": ", ".join(sorted({entry.chart_source for entry in song.chart_entries})),
                },
                discogs=result["discogs"],
                candidates=[
                    {
                        "id": item.get("video_id"),
                        "title": item.get("title"),
                        "channel": item.get("channel"),
                        "duration": item.get("duration"),
                    }
                    for item in candidates[:6]
                ],
                settings=settings,
            )
            result["llm"] = verdict.as_dict()
            picked = next(
                (item for item in candidates if str(item.get("video_id")) == str(verdict.choice)),
                None,
            )
            if picked is None and verdict.confidence and verdict.confidence >= 0.6:
                picked = candidates[0]
            if picked is not None:
                result["youtube"]["chosen"] = picked
            upsert_evidence(
                session,
                song.id,
                source=EVIDENCE_SOURCE_LLM,
                external_id=f"{verdict.model or 'llm'}:{verdict.choice or 'none'}",
                proposed_year=verdict.year_hint,
                proposed_date=verdict.year_date,
                match_score=verdict.confidence,
                detail=(
                    f"LLM ({verdict.model}) picked {verdict.choice} with confidence "
                    f"{verdict.confidence}: {verdict.reason}"
                ),
                kind="identification",
            )
        except llm.LLMError as exc:
            result["warnings"].append(f"LLM check failed: {exc}")
            result["llm"] = {"error": str(exc)}
            logger.error("LLM identification failed song=%s: %s", song.id, exc)
    elif use_llm and not llm.is_configured(settings):
        result["warnings"].append("LLM key not configured (SLAGERSOR_LLM_API_KEY)")
    # YouTube identification evidence (one row per song, refreshed).
    chosen = result["youtube"].get("chosen")
    if chosen:
        upsert_evidence(
            session,
            song.id,
            source=EVIDENCE_SOURCE_YOUTUBE,
            external_id=f"video:{chosen.get('video_id')}",
            source_url=chosen.get("url"),
            match_score=chosen.get("score"),
            detail=f"YouTube candidate: {chosen.get('title')} ({chosen.get('channel') or '?'})",
            kind="identification",
        )
    # The identified year: the LLM's answer when it comes with a confident
    # candidate choice, otherwise the Discogs release year. It is applied as a
    # *manual* decision (locked, auditable, with the citing source) so the song
    # becomes playable; MusicBrainz/Wikidata are retried by the normal enrich.
    identified_year = _identified_year(song, result) if apply_year else None
    if identified_year is not None:
        _apply_identified_year(session, song, identified_year, result)
    # Store the identification on the clip row (without building the clip yet).
    if result["discogs"] or chosen:
        row = _ensure_clip_row(session, song.id)
        if result["discogs"]:
            row.discogs_release_id = (
                str(result["discogs"]["release_id"]) if result["discogs"].get("release_id") else None
            )
            row.discogs_url = result["discogs"].get("release_url")
        if chosen:
            row.video_id = str(chosen.get("video_id") or "") or row.video_id
            chosen_title = str(chosen.get("title") or "").strip()
            if chosen_title and not chosen_title.startswith("http"):
                row.video_title = chosen_title
            if row.status in ("pending", "error", "candidate", None) or not row.status:
                row.status = "candidate"
        verdict = result.get("llm") or {}
        if verdict.get("model"):
            row.llm_model = verdict.get("model")
            row.llm_confidence = verdict.get("confidence")
        session.flush()
        result["clip"] = {
            "status": row.status,
            "video_id": row.video_id,
            "video_url": f"https://www.youtube.com/watch?v={row.video_id}" if row.video_id else None,
            "discogs_release_id": row.discogs_release_id,
            "discogs_url": row.discogs_url,
            "llm_model": row.llm_model,
            "llm_confidence": row.llm_confidence,
        }
    session.flush()
    return result


MIN_CONFIDENT = 0.6


def _identified_year(song: Any, result: dict[str, Any]) -> dict[str, Any] | None:
    """Pick the year the identification found: {"year", "date", "source", "note"}."""
    verdict = result.get("llm") or {}
    confidence = verdict.get("confidence")
    confident = confidence is None or float(confidence) >= MIN_CONFIDENT
    video_url = ((result.get("youtube") or {}).get("chosen") or {}).get("url")
    year = verdict.get("year_hint")
    if year and confident:
        return {
            "year": int(year),
            "date": verdict.get("year_date"),
            "source": f"LLM {verdict.get('model') or ''}".strip(),
            "note": (
                f"LLM ({verdict.get('model') or 'llm'}) identified the recording "
                f"(confidence {confidence}) and dated it to {year}"
                + (f" ({verdict.get('year_source')})" if verdict.get("year_source") else "")
                + (f": {verdict.get('reason')}" if verdict.get("reason") else "")
            ),
            "url": video_url,
        }
    discogs = result.get("discogs") or {}
    if discogs.get("year"):
        return {
            "year": int(discogs["year"]),
            "date": None,
            "source": "Discogs",
            "note": (
                f"Discogs release {discogs.get('title')} ({discogs.get('release_id')}) "
                f"dated {discogs.get('year')}"
            ),
            "url": discogs.get("release_url"),
        }
    # The candidate choice itself is confident but no year came back (common for
    # older Hungarian records where Discogs has no year and the video title has
    # none): ask the LLM to date its own identification, then fall back to a
    # MusicBrainz search of the identified recording.
    if confident and verdict.get("choice"):
        knowledge_year = _llm_knowledge_year(song, result, verdict)
        if knowledge_year is not None:
            return knowledge_year
        mb_year = _musicbrainz_year(song, result, verdict)
        if mb_year is not None:
            return mb_year
    return None


def _musicbrainz_year(song: Any, result: dict[str, Any], verdict: dict[str, Any]) -> dict[str, Any] | None:
    """Look the identified recording up on MusicBrainz (title/artist search)."""
    try:
        from ..config import get_settings
        from .musicbrainz import MusicBrainzClient, extract_earliest_release

        client = MusicBrainzClient(
            base_url=get_settings().musicbrainz_base_url,
            user_agent=get_settings().user_agent,
            min_interval_s=get_settings().musicbrainz_min_interval_s,
            cache_dir=get_settings().data_dir / "cache" / "musicbrainz",
        )
        try:
            recordings = client.search_recordings(song.artist, song.title, limit=10)
            if not recordings:
                # Free-text fallback: accent/spelling variants of the artist.
                recordings = client.search_recordings(
                    song.artist, song.title, limit=10, plain=True
                )
            best = None
            from .normalization import artist_similarity, title_similarity

            for record in recordings or []:
                artists = [
                    str((credit.get("artist") or {}).get("name") or credit.get("name") or "")
                    for credit in record.get("artist-credit") or []
                    if isinstance(credit, dict)
                ]
                t_sim = title_similarity(song.title, str(record.get("title") or ""))
                a_sim = artist_similarity(song.artist, artists) if artists else 0.0
                if t_sim >= 0.9 and a_sim >= 0.7:
                    best = record
                    break
            if best is None:
                return None
            lookup = client.lookup_recording(str(best.get("id")))
            release = extract_earliest_release(lookup)
            if release is None:
                return None
            return {
                "year": release.year,
                "date": release.date,
                "source": "MusicBrainz",
                "note": (
                    f"Identified recording found on MusicBrainz ({best.get('id')}), "
                    f"earliest release {release.date} ({release.release_group_title or '?'})"
                ),
                "url": f"https://musicbrainz.org/recording/{best.get('id')}",
                "reuse": True,
            }
        finally:
            client.close()
    except Exception as exc:  # noqa: BLE001 - optional helper
        result.setdefault("warnings", []).append(f"MusicBrainz year lookup failed: {exc}")
        return None


def _llm_knowledge_year(song: Any, result: dict[str, Any], verdict: dict[str, Any]) -> dict[str, Any] | None:
    """Ask the LLM to date a recording it has already identified (second call)."""
    try:
        import json as json_module

        from . import llm

        if not llm.is_configured():
            return None
        answer = llm.complete(
            "You are a music metadata assistant. Answer with JSON only. Use your own "
            "knowledge of the release history of this artist; do not invent facts. "
            'Shape: {"year": <number or null>, "date": "<YYYY|YYYY-MM|YYYY-MM-DD or null>", '
            '"confidence": <0.0-1.0>, "reason": "<short>"}',
            json_module.dumps(
                {
                    "artist": str((result.get("discogs") or {}).get("artists") or [song.artist]),
                    "title": song.title,
                    "identified_video": ((result.get("youtube") or {}).get("chosen") or {}).get("title"),
                    "chart": [entry.chart_source for entry in song.chart_entries],
                    "earliest_chart_year": min(
                        (entry.chart_year for entry in song.chart_entries), default=None
                    ),
                },
                ensure_ascii=False,
            ),
        )
        data = answer.get("json") or {}
        year = data.get("year")
        try:
            year_value = int(year) if year else None
        except (TypeError, ValueError):
            year_value = None
        confidence = data.get("confidence")
        if year_value is None or not (1850 <= year_value <= 2100):
            return None
        if confidence is not None and float(confidence) < MIN_CONFIDENT:
            return None
        date_value = data.get("date")
        return {
            "year": year_value,
            "date": str(date_value) if date_value else None,
            "source": f"LLM knowledge ({verdict.get('model') or ''})".strip(),
            "note": (
                f"LLM ({verdict.get('model') or 'llm'}) identified the recording and dated it "
                f"from its own knowledge to {year_value}"
                + (f" (confidence {confidence})" if confidence is not None else "")
                + (f": {data.get('reason')}" if data.get("reason") else "")
            ),
            "url": ((result.get("youtube") or {}).get("chosen") or {}).get("url"),
            "reuse": False,
        }
    except Exception as exc:  # noqa: BLE001 - optional helper
        result.setdefault("warnings", []).append(f"LLM year lookup failed: {exc}")
        return None


def _apply_identified_year(
    session: Session,
    song: Any,
    decision: dict[str, Any],
    result: dict[str, Any],
) -> None:
    """Lock the identified year (manual decision) and document its source."""
    from ..models import YEAR_STATUSES
    from .service import _song_snapshot, add_audit, recompute_song_status

    year = int(decision["year"])
    if song.year_locked and song.year not in (None, year):
        result["warnings"].append(
            f"A year is already locked ({song.year}); the identified {year} was not applied"
        )
        return
    before = _song_snapshot(song)
    if decision.get("reuse"):
        # MusicBrainz gave the year: store it as regular year evidence (not a
        # manual lock) so the status rules treat it like any enriched song.
        date_value = decision.get("date") or str(year)
        upsert_evidence(
            session,
            song.id,
            source="musicbrainz",
            external_id=f"identify-{year}",
            source_url=decision.get("url"),
            proposed_year=year,
            proposed_date=date_value,
            detail=decision["note"][:1000],
        )
        recompute_song_status(session, song)
        add_audit(
            session,
            actor="collector",
            action="identify_year",
            song_id=song.id,
            before=before,
            after=_song_snapshot(song),
            note=decision["note"][:500],
        )
        session.flush()
        result["year"] = {"year": year, "date": date_value, "source": decision["source"], "note": decision["note"]}
        return
    date_value = decision.get("date") or str(year)
    precision = "day" if len(date_value) == 10 else "month" if len(date_value) == 7 else "year"
    song.year = year
    song.year_date = date_value
    song.year_precision = precision
    status = str(song.year_status)
    song.year_locked = True
    if status not in ("verified", "corroborated"):
        song.year_status = status if status in YEAR_STATUSES else "verified"
    if song.year_status in ("unverified", "rejected", "disputed"):
        song.year_status = "verified"
    song.status_note = "Year " + decision["note"][:400]
    upsert_evidence(
        session,
        song.id,
        source="manual",
        external_id=f"identify-{year}",
        source_url=decision.get("url"),
        proposed_year=year,
        proposed_date=date_value,
        detail=decision["note"][:1000],
    )
    source_name = str(decision.get("source") or "identification").strip() or "identification"
    upsert_evidence(
        session,
        song.id,
        source=f"second:{source_name}"[:32],
        external_id=f"second-identify-{year}",
        source_url=decision.get("url"),
        proposed_year=year,
        proposed_date=date_value,
        detail=decision["note"][:1000],
        kind="identification",
    )
    recompute_song_status(session, song)
    add_audit(
        session,
        actor="collector",
        action="identify_year",
        song_id=song.id,
        before=before,
        after=_song_snapshot(song),
        note=decision["note"][:500],
    )
    session.flush()
    result["year"] = {"year": year, "date": date_value, "source": decision["source"], "note": decision["note"]}


def confirmation_payload(result: dict[str, Any]) -> dict[str, Any]:
    """Minimal JSON stored with a built clip for auditability."""
    return {
        "discogs": (result.get("discogs") or {}).get("release_url"),
        "youtube": ((result.get("youtube") or {}).get("chosen") or {}).get("video_id"),
        "llm": (result.get("llm") or {}),
    }
