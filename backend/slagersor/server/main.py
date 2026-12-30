from __future__ import annotations

import base64
import binascii
import json
import logging
import tempfile
import re
from datetime import datetime
from pathlib import Path
from typing import Any, Literal

from fastapi import Body, FastAPI, HTTPException, Query, Request, Response
from fastapi.responses import FileResponse, JSONResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field
from sqlalchemy import func, or_, select, text

from .. import database_spec, databases, game, global_store, link_sources, song_table
from ..config import get_settings
from ..db import session_scope
from ..models import (
    GENRE_SEED,
    SCOPES,
    YEAR_STATUSES,
    AdminAudit,
    ChartEntry,
    DiscoveryRun,
    ExternalTrack,
    Genre,
    Song,
    SongClip,
    YearEvidence,
    utcnow,
)
from ..collector import (
    chart_import,
    chart_year,
    charts,
    clips,
    identify as identify_mod,
    llm,
    local_lists,
    service,
)
from ..collector.http import ProviderError
from ..collector.service import Collector
from ..logging_setup import configure_logging

# Charts sorted by play duration rather than by a year-end position. Their
# entries have no numeric rank; the list order lives in ``raw.list_position``.
DURATION_ORDER_SOURCES = (charts.DE_NUMBER_ONES_SOURCE, charts.UK_TOP10_SOURCE)
from .jobs import _READ_LOCK, _STATE_LOCK, job_manager, load_presets

WEB_DIR = Path(__file__).resolve().parent.parent / "web"

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Serialization helpers


def _iso(value: datetime | None) -> str | None:
    if value is None:
        return None
    return value.isoformat(timespec="seconds") + "Z"


def _track_dict(track: ExternalTrack) -> dict[str, Any]:
    raw = track.raw if isinstance(track.raw, dict) else {}
    return {
        "id": track.id,
        "provider": track.provider,
        "external_id": track.external_id,
        "deezer_id": track.external_id if track.provider == "deezer" else None,
        "title": track.title,
        "artist": track.artist,
        "album": track.album,
        "release_date": track.release_date,
        "duration_ms": track.duration_ms,
        "bpm": track.bpm,
        "isrc": raw.get("isrc"),
        "preview_url": track.preview_url,
        "preview_ok": track.preview_ok,
        "preview_checked_at": _iso(track.preview_checked_at),
        "is_preferred": track.is_preferred,
        "discovered_via": track.discovered_via,
    }


def _clip_dict(clip: SongClip) -> dict[str, Any]:
    downloadable = bool(clip.status == "ready" and clip.path and Path(clip.path).exists())
    return {
        "id": clip.id,
        "song_id": clip.song_id,
        "status": clip.status,
        "provider": clip.provider,
        "video_id": clip.video_id,
        "video_url": f"https://www.youtube.com/watch?v={clip.video_id}" if clip.video_id else None,
        "video_title": clip.video_title,
        "start_s": clip.start_s,
        "length_s": clip.length_s,
        "error": clip.error,
        "detail": clip.detail,
        "discogs_release_id": clip.discogs_release_id,
        "discogs_url": clip.discogs_url,
        "llm_model": clip.llm_model,
        "llm_confidence": clip.llm_confidence,
        "requested_at": _iso(clip.requested_at),
        "finished_at": _iso(clip.finished_at),
        "url": f"/api/clips/{clip.song_id}" if downloadable else None,
    }


def _file_exists(path: str | None) -> bool:
    return bool(path) and Path(str(path)).exists()


def _preferred_clip(song: Song) -> SongClip | None:
    """The song's YouTube clip that is ready *and* whose audio file exists.

    An exported/re-imported database carries the original machine's absolute
    path: if the file is gone, a copy with this data folder's id-based name
    (``data/clips/<song id>.m4a``) is picked up and remembered.
    """
    from ..collector import clips as clips_module

    for clip in song.clips:
        if clip.provider != "youtube" or clip.status != "ready":
            continue
        if _file_exists(clip.path):
            return clip
        local = clips_module.existing_clip(song.id)
        if local is not None:
            clip.path = str(local)
            return clip
    return None


def _evidence_dict(item: Any) -> dict[str, Any]:
    return {
        "id": item.id,
        "source": item.source,
        "external_id": item.external_id,
        "source_url": item.source_url,
        "proposed_year": item.proposed_year,
        "proposed_date": item.proposed_date,
        "match_score": item.match_score,
        "detail": item.detail,
        "kind": getattr(item, "kind", "year"),
        "status": getattr(item, "status", "active"),
        "is_second_source": str(item.source).startswith("second:"),
        "fetched_at": _iso(item.fetched_at),
    }


def _chart_dict(item: ChartEntry) -> dict[str, Any]:
    raw = item.raw if isinstance(item.raw, dict) else {}
    duration_order = item.chart_source in DURATION_ORDER_SOURCES
    return {
        "id": item.id,
        "song_id": item.song_id,
        "source": item.chart_source,
        "chart_name": item.chart_name,
        "chart_year": item.chart_year,
        "chart_date": getattr(item, "chart_date", None),
        "category": item.category,
        "rank": item.rank,
        "chart_rank": item.rank,
        "placement_label": item.placement_label,
        "duration_order": duration_order,
        "list_position": raw.get("list_position"),
        "rank_note": raw.get("rank_note"),
        "weeks_on_chart": item.weeks_on_chart,
        "peak_rank": item.peak_rank,
        "source_url": item.source_url,
        "external_key": item.external_key,
        "raw": item.raw,
        "created_at": _iso(item.created_at),
        "updated_at": _iso(item.updated_at),
    }


def _chart_sources_for_category(
    category: str | None, chart_source: str | None
) -> list[str] | None:
    """Expand a category filter (``local``/``scraped``) into chart source keys."""
    if chart_source and chart_source not in {"local", "scraped"}:
        return [chart_source]
    if category or chart_source in {"local", "scraped"}:
        wanted = category or chart_source
        pool = charts.LOCAL_SOURCES if wanted == "local" else charts.CHART_SOURCES
        return list(pool)
    return None


def _placement_from_entry(entry: ChartEntry) -> dict[str, Any]:
    raw = entry.raw if isinstance(entry.raw, dict) else {}
    duration_order = entry.chart_source in DURATION_ORDER_SOURCES
    list_position = (
        raw.get("list_position")
        if duration_order and raw.get("list_position") is not None
        else None
    )
    return {
        "source": entry.chart_source,
        "chart_name": entry.chart_name,
        "year": entry.chart_year,
        "chart_date": getattr(entry, "chart_date", None),
        "rank": entry.rank,
        "placement_label": entry.placement_label,
        "duration_order": duration_order,
        "list_position": list_position,
        "rank_note": raw.get("rank_note"),
    }


def _song_with_chart_placement(song: Song, chart_year: int) -> dict[str, Any]:
    """Song dict augmented with its best placement in the requested chart year."""
    data = song_to_dict(song, detail=True)
    year_entries = [entry for entry in song.chart_entries if entry.chart_year == chart_year]
    data["chart_placements"] = [_placement_from_entry(entry) for entry in year_entries]
    ranked = sorted(
        (entry for entry in year_entries if entry.rank is not None),
        key=lambda entry: (entry.rank, entry.chart_source),
    )
    data["chart_best_rank"] = ranked[0].rank if ranked else None
    ordered = sorted(
        year_entries,
        key=lambda entry: (
            entry.rank if entry.rank is not None else 10**6,
            (entry.raw or {}).get("list_position") or 10**6,
        ),
    )
    data["chart_best"] = _placement_from_entry(ordered[0]) if ordered else None
    return data


def _audio_file_response(
    path: Path,
    range_header: str | None,
    *,
    download: bool = False,
    song_id: int | None = None,
) -> Response:
    """Serve a stored clip with correct content type and byte ranges.

    A plain "give me the file" request (no Range header, or ``bytes=0-``) is
    answered with the whole file (200), which every player accepts; only a real
    sub-range gets a 206 answer.
    """
    size = path.stat().st_size
    media_type = "audio/mp4"
    headers = {"Cache-Control": "private, max-age=3600", "Accept-Ranges": "bytes"}
    if download and song_id is not None:
        headers["Content-Disposition"] = f'attachment; filename="slagersor-{song_id}.m4a"'
    stripped_range = (range_header or "").strip()
    # "bytes=0-" (or "bytes=-") means "the whole file": answer 200, not 206.
    match = None if stripped_range in ("bytes=0-", "bytes=-", "bytes=") else (
        re.match(r"^bytes=(\d*)-(\d*)$", stripped_range) if stripped_range else None
    )
    if match and (match.group(1) or match.group(2)):
        start = int(match.group(1) or 0)
        end_group = match.group(2)
        end = int(end_group) if end_group else size - 1
        end = min(end, size - 1)
        if start > end or start >= size:
            return Response(status_code=416, headers={"Content-Range": f"bytes */{size}"})
        length = end - start + 1
        return StreamingResponse(
            _read_file_chunk(path, start, length),
            status_code=206,
            media_type=media_type,
            headers={
                **headers,
                "Content-Range": f"bytes {start}-{end}/{size}",
                "Content-Length": str(length),
            },
        )
    return FileResponse(
        path, media_type=media_type, headers={**headers, "Content-Length": str(size)}
    )


def _read_file_chunk(path: Path, start: int, length: int):
    chunk_size = 64 * 1024
    with path.open("rb") as handle:
        handle.seek(start)
        remaining = length
        while remaining > 0:
            chunk = handle.read(min(chunk_size, remaining))
            if not chunk:
                break
            remaining -= len(chunk)
            yield chunk


def _has_clip(song: Song) -> bool:
    return _preferred_clip(song) is not None


def _any_clip(song: Song) -> SongClip | None:
    for clip in song.clips:
        if clip.provider in ("youtube", "discogs"):
            return clip
    return None


def _clip_public(song: Song) -> dict[str, Any] | None:
    preferred = _preferred_clip(song)
    if preferred is not None:
        return _clip_dict(preferred)
    # A running/queued or failed request is worth showing without the audio.
    for clip in song.clips:
        if clip.provider == "youtube":
            data = _clip_dict(clip)
            return data
    return None


def song_to_dict(song: Song, *, detail: bool = False) -> dict[str, Any]:
    track = song.preferred_track
    data: dict[str, Any] = {
        "id": song.id,
        "title": song.title,
        "artist": song.artist,
        "year": song.year,
        "year_date": song.year_date,
        "year_precision": song.year_precision,
        "year_status": song.year_status,
        "year_locked": song.year_locked,
        "status_note": song.status_note,
        "scope": song.scope,
        "active": song.active,
        "playable": song.playable,
        "genres": sorted(genre.slug for genre in song.genres),
        "mb_recording_id": song.mb_recording_id,
        "mb_release_group_id": song.mb_release_group_id,
        "wikidata_qid": song.wikidata_qid,
        "discogs_release_id": getattr(song, "discogs_release_id", None),
        "discogs_url": getattr(song, "discogs_url", None),
        "deezer_id": track.external_id if track and track.provider == "deezer" else None,
        "album": track.album if track else None,
        "duration_ms": track.duration_ms if track else None,
        "preview_url": track.preview_url if track else None,
        "preview_ok": track.preview_ok if track else None,
        "has_deezer_preview": bool(track and track.preview_url),
        "has_local_preview": _has_clip(song),
        "has_preview": bool(track and track.preview_url) or _has_clip(song),
        # Playable audio for the console player: a Deezer preview URL, or the
        # server-side preview clip when there is no Deezer track at all.
        "stream_url": (
            track.preview_url
            if track and track.preview_url
            else (f"/api/clips/{song.id}" if _has_clip(song) else None)
        ),
        # Which sources this song is linked to (Deezer / MusicBrainz / Discogs).
        "links": {
            "deezer": bool(track and track.provider == "deezer"),
            "musicbrainz": bool(song.mb_recording_id)
            or any(item.source == "musicbrainz" for item in song.evidence),
            "discogs": bool(getattr(song, "discogs_release_id", None))
            or any(item.source == "discogs" for item in song.evidence),
        },
        "deezer_url": (
            f"https://www.deezer.com/track/{track.external_id}"
            if track and track.provider == "deezer"
            else None
        ),
        "evidence_count": len(song.evidence),
        "chart_count": len(song.chart_entries),
        "clip": _clip_public(song),
        "chart_best_rank": min(
            (entry.rank for entry in song.chart_entries if entry.rank is not None),
            default=None,
        ),
        # Compact placement summary used by the catalog table.
        "charts": [
            {
                "source": entry.chart_source,
                "chart_name": entry.chart_name,
                "year": entry.chart_year,
                "chart_date": getattr(entry, "chart_date", None),
                "rank": entry.rank,
                "placement_label": entry.placement_label,
                "duration_order": entry.chart_source in DURATION_ORDER_SOURCES,
                "list_position": (entry.raw or {}).get("list_position"),
                "rank_note": (entry.raw or {}).get("rank_note"),
            }
            for entry in sorted(
                song.chart_entries,
                key=lambda entry: (entry.chart_year, entry.rank or 10**6, entry.id),
            )[:12]
        ],
        "created_at": _iso(song.created_at),
        "updated_at": _iso(song.updated_at),
    }
    if detail:
        audits = []
        data["tracks"] = [_track_dict(item) for item in song.external_tracks]
        data["clips"] = [_clip_dict(clip) for clip in song.clips]
        data["evidence"] = [_evidence_dict(item) for item in song.evidence]
        data["charts"] = [
            _chart_dict(item)
            for item in sorted(
                song.chart_entries,
                key=lambda entry: (entry.chart_year, entry.chart_source, entry.id),
            )
        ]
        data["audits"] = audits
    return data


def _audit_dict(item: AdminAudit) -> dict[str, Any]:
    return {
        "id": item.id,
        "at": _iso(item.at),
        "actor": item.actor,
        "action": item.action,
        "song_id": item.song_id,
        "note": item.note,
        "before": item.before,
        "after": item.after,
    }


def _run_dict(run: DiscoveryRun) -> dict[str, Any]:
    return {
        "id": run.id,
        "created_at": _iso(run.created_at),
        "finished_at": _iso(run.finished_at),
        "actor": run.actor,
        "mode": run.mode,
        "query": run.query,
        "params": run.params,
        "status": run.status,
        "found": run.found_count,
        "added_songs": run.added_songs,
        "added_tracks": run.added_tracks,
        "skipped": run.skipped_count,
        "errors": run.error_count,
        "message": run.message,
    }


def _ready_clip_condition():
    from sqlalchemy import exists

    return exists(
        select(SongClip.id).where(
            SongClip.song_id == Song.id,
            SongClip.provider == "youtube",
            SongClip.status == "ready",
            SongClip.path.is_not(None),
        )
    )


def _preview_condition(kind: str):
    """SQL condition for a preview state: deezer | local | has | none."""
    deezer = Song.external_tracks.any(
        ExternalTrack.is_preferred.is_(True)
        & ExternalTrack.preview_url.is_not(None)
        & (ExternalTrack.provider == "deezer")
    )
    local = _ready_clip_condition()
    if kind == "deezer":
        return deezer
    if kind == "local":
        return local
    if kind == "has":
        return or_(deezer, local)
    return ~(deezer | local)


def _link_condition(provider: str):
    if provider == "deezer":
        return Song.external_tracks.any(ExternalTrack.provider == "deezer")
    if provider == "musicbrainz":
        return Song.mb_recording_id.is_not(None) | Song.evidence.any(
            YearEvidence.source == "musicbrainz"
        )
    # Discogs identifications (year cross-checks, missing-link repair) count as
    # a link; "discogs:unavailable"/"no-match" evidence does not.
    identified = (
        (YearEvidence.source == "discogs")
        & YearEvidence.external_id.is_not(None)
        & YearEvidence.external_id.not_in(("unavailable", "no-match", ""))
    )
    return Song.discogs_release_id.is_not(None) | Song.evidence.any(identified)


def _genres_payload(session) -> list[dict[str, Any]]:
    genres = list(session.scalars(select(Genre).order_by(Genre.id)).all())
    if genres:
        return [
            {"slug": genre.slug, "name_en": genre.name_en, "name_hu": genre.name_hu}
            for genre in genres
        ]
    return [
        {"slug": slug, "name_en": name_en, "name_hu": name_hu}
        for slug, name_en, name_hu in GENRE_SEED
    ]


def _get_song_or_404(session, song_id: int) -> Song:
    song = session.get(Song, song_id)
    if song is None:
        raise HTTPException(status_code=404, detail=f"Song {song_id} not found")
    return song


def _song_detail(session, song_id: int) -> dict[str, Any]:
    song = _get_song_or_404(session, song_id)
    data = song_to_dict(song, detail=True)
    audits = session.scalars(
        select(AdminAudit)
        .where(AdminAudit.song_id == song_id)
        .order_by(AdminAudit.id.desc())
        .limit(40)
    ).all()
    data["audits"] = [_audit_dict(item) for item in audits]
    return data


# ---------------------------------------------------------------------------
# Request schemas


class DiscoverRequest(BaseModel):
    mode: Literal["tracks", "playlist", "playlist_id", "artist"] = "tracks"
    query: str | None = None
    artist: str | None = None
    track: str | None = None
    playlist: str | None = None
    playlist_id: str | None = None
    scope: Literal["hu", "intl"] = "hu"
    genres: list[str] = Field(default_factory=list)
    limit: int = Field(default=25, ge=1, le=100)
    max_playlists: int = Field(default=1, ge=1, le=5)
    refresh: bool = False
    # Target database: imports always land in the selected database.
    database: str | None = None


class PresetRequest(BaseModel):
    preset: str
    refresh: bool = False
    limit: int | None = Field(default=None, ge=1, le=100)
    database: str | None = None


class EnrichRequest(BaseModel):
    song_ids: list[int] | None = None
    statuses: list[str] | None = None
    scope: Literal["hu", "intl"] | None = None
    limit: int | None = Field(default=None, ge=1, le=500)
    refresh: bool = False
    wikidata: bool = True
    discogs: bool = True


class CheckAudioRequest(BaseModel):
    song_ids: list[int] | None = None
    limit: int = Field(default=50, ge=1, le=500)
    only_missing: bool = False


class VerifyRequest(BaseModel):
    song_ids: list[int] | None = None
    # Only songs currently in these statuses (e.g. unverified,decided).
    statuses: list[str] | None = None
    # Re-check the songs whose year a human locked (locked years stay locked
    # unless the evidence was changed by hand).
    locked_only: bool = False


class SongPatch(BaseModel):
    title: str | None = None
    artist: str | None = None
    scope: Literal["hu", "intl"] | None = None
    genres: list[str] | None = None
    genres_add: list[str] | None = None
    genres_remove: list[str] | None = None
    active: bool | None = None
    status_note: str | None = None
    year: int | None = Field(default=None, ge=1000, le=2100)
    year_date: str | None = None
    year_status: Literal["unverified", "verified", "corroborated", "disputed", "rejected"] | None = (
        None
    )
    year_locked: bool | None = None
    source_url: str | None = None
    note: str | None = None
    # Reviewer-cited second source (named; stored as its own evidence row).
    second_source: str | None = Field(default=None, max_length=64)
    second_source_detail: str | None = Field(default=None, max_length=1000)


class BulkRequest(BaseModel):
    song_ids: list[int] = Field(min_length=1)
    patch: SongPatch
    note: str | None = None


class DatabaseSelectRequest(BaseModel):
    database: str = Field(min_length=1, max_length=500)


class DatabaseCreateRequest(BaseModel):
    name: str = Field(min_length=1, max_length=64)
    activate: bool = True
    chart_name: str | None = Field(default=None, max_length=300)
    chart_source: str | None = Field(default=None, max_length=64)
    source_url: str | None = Field(default=None, max_length=1000)
    chart_date: str | None = Field(default=None, max_length=32)
    rank_type: Literal["ranked", "duration_order", "unranked"] | None = None


class DatabaseRenameRequest(BaseModel):
    name: str = Field(min_length=1, max_length=500)
    new_name: str = Field(min_length=1, max_length=64)


class DatabaseDeleteRequest(BaseModel):
    name: str = Field(min_length=1, max_length=500)


class JobControlRequest(BaseModel):
    action: Literal["pause", "resume", "cancel", "prioritize"]


class JobSettingsRequest(BaseModel):
    max_parallel: int = Field(ge=1, le=8)


class SongTableImportRequest(BaseModel):
    # The edited table file (the export itself) as text: CSV or JSON.
    content: str = Field(min_length=1, max_length=80_000_000)
    format: Literal["csv", "json"] | None = None
    dry_run: bool = False


class DatabaseImportRequest(BaseModel):
    name: str = Field(min_length=1, max_length=64)
    # Raw bytes as base64 (a plain JSON request; no multipart dependency).
    content_base64: str | None = Field(default=None, max_length=400_000_000)
    content_text: str | None = Field(default=None, max_length=400_000_000)
    overwrite: bool = False
    activate: bool = False


class ChartMetaRequest(BaseModel):
    chart_name: str | None = Field(default=None, max_length=300)
    chart_source: str | None = Field(default=None, max_length=64)
    source_url: str | None = Field(default=None, max_length=1000)
    chart_date: str | None = Field(default=None, max_length=32)
    rank_type: Literal["ranked", "duration_order", "unranked"] | None = None
    notes: str | None = Field(default=None, max_length=4000)


class ClipRedownloadRequest(BaseModel):
    database: str | None = None
    song_ids: list[int] | None = None
    only_missing_clips: bool = True


class SourceLinkRequest(BaseModel):
    # Operator priority (higher jumps the queue / runs sooner).
    priority: int = Field(default=0, ge=-10, le=100)
    database: str | None = None
    limit: int | None = Field(default=None, ge=1, le=2000)
    only_missing_year: bool = False
    # Explicit songs (dialog buttons / list selection): repaired even when a
    # link already exists.
    song_ids: list[int] | None = None
    # Full identification (Discogs + optional LLM, no YouTube search): the
    # clip-section path that finds the release and the year reliably.
    identify: bool = False


class ChartImportRequest(BaseModel):
    sources: list[str] | None = None
    years: list[int] | None = None
    scope: Literal["hu", "intl"] = "hu"
    genres: list[str] = Field(default_factory=lambda: ["pop"])
    refresh: bool = False
    retry_missing: bool = True


class GameSetupRequest(BaseModel):
    kind: Literal["chain", "sort"] = "chain"
    deal_mode: Literal["random", "in_year"] = "random"
    deal_year: int | None = Field(default=None, ge=1850, le=2100)
    statuses: list[Literal["verified", "corroborated", "disputed"]] = Field(
        default_factory=lambda: ["verified", "corroborated"]
    )
    reveal_years: bool = True
    databases: list[str] = Field(default_factory=list)
    year_from: int = Field(default=1960, ge=1850, le=2100)
    year_to: int = Field(default=2026, ge=1850, le=2100)
    # One range per database: {"billboard": {"from": 1959, "to": 2026}, ...}
    database_years: dict[str, dict[str, int]] = Field(default_factory=dict)
    scopes: list[Literal["hu", "intl"]] = Field(default_factory=lambda: ["hu", "intl"])
    charts: list[dict[str, Any]] = Field(default_factory=list)
    chart_years: dict[str, list[int]] = Field(default_factory=dict)
    chart_year_ranges: dict[str, dict[str, int]] = Field(default_factory=dict)
    rounds: int = Field(default=game.DEFAULT_ROUNDS, ge=1, le=game.MAX_ROUNDS)
    seed_mode: Literal["random", "year"] = "random"
    seed_year: int | None = Field(default=None, ge=1850, le=2100)
    rand_period: Literal["floor", "same_year", "random", "random_percentile"] = "random"
    rand_start: Literal["floor", "period"] = "floor"


class DeezerGapRequest(BaseModel):
    database: str | None = None
    limit: int | None = Field(default=None, ge=1, le=2000)


class GameGuessRequest(BaseModel):
    # The date shown was the lower year: "newer" means the song came after it.
    # A seeded anchor (the starting song's year is shown): "newer" means after
    # that year. Both are the same question for the player.
    side: Literal["newer", "older"]
    year: int | None = Field(default=None, ge=1850, le=2100)
    guess_year: int | None = Field(default=None, ge=1850, le=2100)
    guess_month: int | None = Field(default=None, ge=1, le=12)
    guess_day: int | None = Field(default=None, ge=1, le=31)


class GameYearRequest(BaseModel):
    year: int = Field(ge=1850, le=2100)


class ClipBuildRequest(BaseModel):
    video_url: str | None = None
    start_s: float | None = Field(default=None, ge=0, le=36000)
    instrumental: bool | None = None
    skip_identify: bool = False
    no_llm: bool = False


class IdentifyRequest(BaseModel):
    use_llm: bool = True
    limit: int = Field(default=5, ge=1, le=10)
    # Apply the identified year (locked, auditable). Off keeps it informational.
    apply_year: bool = True


class EvidenceDecision(BaseModel):
    status: Literal["active", "dismissed"]


class SecondSourceRequest(BaseModel):
    source: str = Field(min_length=1, max_length=64)
    url: str | None = Field(default=None, max_length=500)
    detail: str | None = Field(default=None, max_length=2000)


class ChartYearRequest(BaseModel):
    year: int | None = Field(default=None, ge=1000, le=2100)
    crosscheck: bool = True


class LocalImportRequest(BaseModel):
    files: list[str] | None = None
    scope: Literal["hu", "intl"] | None = None
    genres: list[str] = Field(default_factory=lambda: ["pop"])
    refresh: bool = False
    retry_missing: bool = True
    enrich: bool = True


# ---------------------------------------------------------------------------
# App factory


def create_app() -> FastAPI:
    settings = get_settings()
    root_path = (getattr(settings, "root_path", "") or "").strip()
    app = FastAPI(
        title="SlágerSor Collection Console",
        version="0.1.0",
        root_path=root_path,
        docs_url="/api/docs",
        openapi_url="/api/openapi.json",
    )
    if getattr(settings, "cors_origins", None):
        from fastapi.middleware.cors import CORSMiddleware

        app.add_middleware(
            CORSMiddleware,
            allow_origins=list(settings.cors_origins),
            allow_methods=["*"],
            allow_headers=["*"],
        )

    # -- meta / stats -------------------------------------------------------

    @app.get("/api/health")
    def health() -> dict[str, Any]:
        try:
            with session_scope() as session:
                session.execute(text("SELECT 1"))
            db_ok = True
        except Exception:  # noqa: BLE001
            db_ok = False
        return {"status": "ok" if db_ok else "degraded", "db": db_ok}

    @app.get("/api/meta")
    def meta() -> dict[str, Any]:
        with _READ_LOCK, session_scope() as session:
            genres = _genres_payload(session)
        presets = [
            {
                "name": name,
                "description": config.get("description") or "",
                "scope": config.get("scope") or "hu",
                "genres": config.get("genres") or [],
                "playlist_queries": config.get("playlist_queries") or [],
            }
            for name, config in load_presets().items()
        ]
        return {
            "app": "SlágerSor",
            "version": "0.1.0",
            "scopes": [
                {"value": "hu", "label_en": "Hungarian", "label_hu": "Magyar"},
                {"value": "intl", "label_en": "International", "label_hu": "Nemzetközi"},
            ],
            "statuses": [
                {"value": "unverified", "label_en": "Unverified", "label_hu": "Ellenőrizetlen"},
                {"value": "verified", "label_en": "Verified", "label_hu": "Ellenőrzött"},
                {"value": "corroborated", "label_en": "Corroborated", "label_hu": "Megerősített"},
                {"value": "disputed", "label_en": "Disputed", "label_hu": "Vitatott"},
                {"value": "rejected", "label_en": "Rejected", "label_hu": "Elutasított"},
            ],
            "genres": genres,
            "presets": presets,
            "actions": [
                {"value": "keep", "label_en": "Year as-is", "label_hu": "Év változatlan"},
                {"value": "enrich", "label_en": "Enrich from MB/Wikidata/Discogs", "label_hu": "Ellenőrzés MB/Wikidata/Discogs alapján"},
                {"value": "verify", "label_en": "Recompute from evidence", "label_hu": "Újraszámolás bizonyítékból"},
            ],
            "settings": {
                "user_agent": get_settings().user_agent,
            },
        }

    @app.get("/api/stats")
    def stats() -> dict[str, Any]:
        with _READ_LOCK, session_scope() as session:
            counts = service.catalog_counts(session)
            specs = [_preview_condition(value) for value in ("deezer", "local")]
            no_preview = session.scalar(
                select(func.count(Song.id)).where(~specs[0], ~specs[1])
            )
            counts["missing_preview"] = int(no_preview or 0)
            counts["deezer_preview"] = int(
                session.scalar(select(func.count(Song.id)).where(specs[0])) or 0
            )
            counts["local_preview"] = int(
                session.scalar(select(func.count(Song.id)).where(specs[1])) or 0
            )
            counts["linked"] = {
                provider: int(
                    session.scalar(
                        select(func.count(Song.id)).where(_link_condition(provider))
                    )
                    or 0
                )
                for provider in link_sources.PROVIDERS
            }
            counts["inactive"] = int(
                session.scalar(select(func.count(Song.id)).where(Song.active.is_(False))) or 0
            )
            return counts

    # -- songs --------------------------------------------------------------

    @app.get("/api/songs/table/export")
    def export_song_table(
        format: Literal["csv", "json"] = "csv", database: str | None = None
    ) -> Response:
        name = database or databases.active_database_name()
        if name != databases.active_database_name():
            raise HTTPException(
                status_code=409,
                detail=f"Selected database is {databases.active_database_name()}; select {name} first.",
            )
        chart = databases.read_chart_meta(name)
        with _READ_LOCK, session_scope() as session:
            filename, content = song_table.export_songs(
                session, fmt=format, database=name, database_chart=chart
            )
        media = "application/json" if format == "json" else "text/csv"
        return Response(
            content=content,
            media_type=f"{media}; charset=utf-8",
            headers={"Content-Disposition": f'attachment; filename="{filename}"'},
        )

    @app.post("/api/songs/table/import")
    def import_song_table(body: SongTableImportRequest) -> dict[str, Any]:
        """Apply an edited export (CSV/JSON) back onto the catalog."""
        try:
            rows = song_table._parse_rows(body.content, body.format)
        except (ValueError, json.JSONDecodeError) as exc:
            raise HTTPException(status_code=400, detail=f"Could not read the file: {exc}") from exc
        if not rows:
            raise HTTPException(status_code=400, detail="The file contains no songs")
        with _READ_LOCK, session_scope() as session:
            report = song_table.import_songs(
                session,
                rows,
                actor="import",
                database=databases.active_database_name(),
            )
            if body.dry_run:
                session.rollback()
        report["dry_run"] = body.dry_run
        return report

    @app.get("/api/songs")
    def list_songs(
        q: str | None = None,
        status: str | None = None,
        scope: str | None = None,
        genre: str | None = None,
        active: str | None = None,
        locked: str | None = None,
        preview: str | None = None,
        playable: str | None = None,
        link: str | None = None,
        missing_year: str | None = None,
        chart_source: str | None = None,
        chart_year: int | None = Query(default=None, ge=1850, le=2100),
        chart_rank: int | None = Query(default=None, ge=1, le=500),
        chart_rank_max: int | None = Query(default=None, ge=1, le=500),
        chart_top: int | None = Query(default=None, ge=1, le=500),
        chart_category: Literal["local", "scraped"] | None = None,
        sort: str = "id_asc",
        page: int = Query(default=1, ge=1),
        per_page: int = Query(default=25, ge=1, le=100),
    ) -> dict[str, Any]:
        # A read-only check: it must not queue behind a long background job
        # (the job holds the state lock, which guards engine switches).
        with _READ_LOCK, session_scope() as session:
            conditions = []
            if q and q.strip():
                like = f"%{q.strip()}%"
                conditions.append(
                    or_(
                        Song.title.ilike(like),
                        Song.artist.ilike(like),
                        Song.external_tracks.any(ExternalTrack.title.ilike(like)),
                        Song.external_tracks.any(ExternalTrack.artist.ilike(like)),
                        Song.external_tracks.any(ExternalTrack.album.ilike(like)),
                    )
                )
            if status:
                statuses = [item.strip() for item in status.split(",") if item.strip()]
                conditions.append(Song.year_status.in_(statuses))
            if scope:
                conditions.append(Song.scope == scope)
            if genre:
                conditions.append(Song.genres.any(Genre.slug == genre))
            if active in ("true", "false", "1", "0"):
                conditions.append(Song.active.is_(active in ("true", "1")))
            if locked in ("true", "false", "1", "0"):
                conditions.append(Song.year_locked.is_(locked in ("true", "1")))
            if preview and preview != "any":
                aliases = {"yes": "has", "all": "has", "deezer_preview": "deezer", "local_preview": "local"}
                conditions.append(_preview_condition(aliases.get(preview, preview)))
            if link in link_sources.PROVIDERS:
                conditions.append(_link_condition(link))
            if missing_year in ("true", "1", "yes"):
                conditions.append(Song.year.is_(None))
            elif missing_year in ("false", "0", "no"):
                conditions.append(Song.year.is_not(None))
            if playable in ("yes", "no"):
                is_playable = (
                    Song.active.is_(True)
                    & Song.year.is_not(None)
                    & Song.year_status.in_(service.PLAYABLE_STATUSES)
                )
                conditions.append(is_playable if playable == "yes" else ~is_playable)
            # Chart scene as a party-game scope: e.g. Billboard songs from 1975.
            if chart_year is not None:
                conditions.append(
                    Song.chart_entries.any(ChartEntry.chart_year == chart_year)
                )
            top = chart_top or chart_rank_max
            if chart_rank is not None or top is not None:
                low = chart_rank or 1
                high = top if top is not None else 5
                if high < low:
                    raise HTTPException(
                        status_code=400, detail="chart_rank_max must be >= chart_rank"
                    )
                ranked = ChartEntry.rank.is_not(None) & ChartEntry.rank.between(low, high)
                if chart_source:
                    ranked = ranked & (ChartEntry.chart_source == chart_source)
                conditions.append(Song.chart_entries.any(ranked))
            sources = _chart_sources_for_category(chart_category, chart_source)
            if sources is not None:
                conditions.append(Song.chart_entries.any(ChartEntry.chart_source.in_(sources)))

            def filtered(stmt):
                return stmt.where(*conditions) if conditions else stmt

            total = int(
                session.scalar(filtered(select(func.count(Song.id)))) or 0
            )
            sort_map = {
                "id_asc": (Song.id.asc(),),
                "id_desc": (Song.id.desc(),),
                "year_asc": (Song.year.is_(None), Song.year.asc(), Song.id.asc()),
                "year_desc": (Song.year.is_(None), Song.year.desc(), Song.id.desc()),
                "chart_year_desc": (
                    Song.year.is_(None), Song.year.desc(), func.lower(Song.artist).asc()
                ),
                "chart_year_asc": (
                    Song.year.is_(None), Song.year.asc(), func.lower(Song.artist).asc()
                ),
                "artist_asc": (func.lower(Song.artist).asc(), func.lower(Song.title).asc()),
                "title_asc": (func.lower(Song.title).asc(), func.lower(Song.artist).asc()),
                "updated_desc": (Song.updated_at.desc(), Song.id.desc()),
                "status_asc": (Song.year_status.asc(), Song.id.asc()),
            }
            order_by = sort_map.get(sort, sort_map["id_asc"])
            pages = max(1, (total + per_page - 1) // per_page)
            page = min(page, pages)
            songs = session.scalars(
                filtered(select(Song).order_by(*order_by))
                .offset((page - 1) * per_page)
                .limit(per_page)
            ).all()
            if chart_year is not None:
                items = [_song_with_chart_placement(song, chart_year) for song in songs]
            else:
                items = [song_to_dict(song) for song in songs]
            return {
                "items": items,
                "total": total,
                "page": page,
                "per_page": per_page,
                "pages": pages,
            }

    @app.get("/api/songs/{song_id}")
    def get_song(song_id: int) -> dict[str, Any]:
        with _READ_LOCK, session_scope() as session:
            return _song_detail(session, song_id)

    @app.patch("/api/songs/{song_id}")
    def patch_song(song_id: int, body: SongPatch) -> dict[str, Any]:
        payload = body.model_dump(exclude_unset=True)
        note = payload.pop("note", None)
        payload.pop("reason", None)
        if not payload and not note:
            with session_scope() as session:
                return _song_detail(session, song_id)
        with session_scope() as session:
            try:
                service.update_song(
                    session, song_id, payload, actor="web", note=note
                )
            except KeyError as exc:
                raise HTTPException(status_code=404, detail=str(exc)) from exc
            except ValueError as exc:
                raise HTTPException(status_code=400, detail=str(exc)) from exc
            session.flush()
            return _song_detail(session, song_id)

    @app.post("/api/songs/{song_id}/unlock")
    def unlock_song(song_id: int) -> dict[str, Any]:
        with session_scope() as session:
            try:
                service.unlock_song(session, song_id, actor="web")
            except KeyError as exc:
                raise HTTPException(status_code=404, detail=str(exc)) from exc
            session.flush()
            return _song_detail(session, song_id)

    @app.post("/api/songs/{song_id}/refresh-preview")
    def refresh_song_preview(song_id: int) -> dict[str, Any]:
        with Collector() as collector, session_scope() as session:
            try:
                preview_url = service.refresh_preview(session, collector, song_id)
            except KeyError as exc:
                raise HTTPException(status_code=404, detail=str(exc)) from exc
            except ValueError as exc:
                raise HTTPException(status_code=400, detail=str(exc)) from exc
            except ProviderError as exc:
                raise HTTPException(status_code=502, detail=str(exc)) from exc
        return {"song_id": song_id, "preview_url": preview_url}

    @app.post("/api/songs/{song_id}/check-audio")
    def check_song_audio(song_id: int) -> dict[str, Any]:
        with Collector() as collector, session_scope() as session:
            try:
                ok, detail = service.check_audio(session, collector, song_id)
            except KeyError as exc:
                raise HTTPException(status_code=404, detail=str(exc)) from exc
        return {"song_id": song_id, "ok": ok, "detail": detail}

    @app.post("/api/songs/bulk")
    def bulk_update(body: BulkRequest) -> dict[str, Any]:
        payload = body.patch.model_dump(exclude_unset=True)
        note = body.note or payload.pop("note", None)
        payload.pop("reason", None)
        if not payload:
            raise HTTPException(status_code=400, detail="No changes supplied")
        try:
            with session_scope() as session:
                updated = service.bulk_update_songs(
                    session,
                    body.song_ids,
                    payload,
                    actor="web",
                    note=note,
                )
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        return {"updated": updated, "count": len(updated)}

    # -- discovery / jobs ---------------------------------------------------

    def _validate_discover(body: DiscoverRequest) -> dict[str, Any]:
        params = body.model_dump()
        mode = params["mode"]
        if mode == "tracks" and not any(
            (params.get("query"), params.get("artist"), params.get("track"))
        ):
            raise HTTPException(
                status_code=400, detail="Enter a search query, artist or track title"
            )
        if mode == "playlist" and not (params.get("playlist") or params.get("query")):
            raise HTTPException(status_code=400, detail="Enter a playlist name")
        if mode == "playlist_id" and not any(
            (params.get("playlist_id"), params.get("playlist"), params.get("query"))
        ):
            raise HTTPException(status_code=400, detail="Enter a Deezer playlist ID or URL")
        if mode == "artist" and not (params.get("artist") or params.get("query")):
            raise HTTPException(status_code=400, detail="Enter an artist/band name")
        params["genres"] = [str(item) for item in params.get("genres") or [] if item]
        return params

    def _target_database(value: str | None) -> str:
        """Validate the import target: it must be the selected database.

        Jobs run on the active catalog, so a switch is never started inside a
        worker (that would deadlock on the state lock). New databases are
        created and selected by the console before the import is queued.
        """
        active = databases.active_database_name()
        if value and value != active:
            raise HTTPException(
                status_code=409,
                detail=f"Selected database is {active}; select {value} first.",
            )
        return active

    @app.post("/api/discover")
    def start_discover(body: DiscoverRequest) -> dict[str, Any]:
        params = _validate_discover(body)
        params.pop("database", None)
        return job_manager.enqueue("discover", params)

    @app.post("/api/presets/run")
    def run_preset(body: PresetRequest) -> dict[str, Any]:
        if body.preset not in load_presets():
            raise HTTPException(status_code=404, detail=f"Unknown preset: {body.preset}")
        _target_database(body.database)
        params: dict[str, Any] = {"preset": body.preset, "refresh": body.refresh}
        if body.limit:
            params["limit"] = body.limit
        return job_manager.enqueue("preset", params)

    @app.post("/api/enrich")
    def start_enrich(body: EnrichRequest) -> dict[str, Any]:
        if body.statuses:
            invalid = [status for status in body.statuses if status not in YEAR_STATUSES]
            if invalid:
                raise HTTPException(status_code=400, detail=f"Invalid status: {invalid}")
        return job_manager.enqueue("enrich", body.model_dump())

    @app.post("/api/check-audio")
    def start_check_audio(body: CheckAudioRequest) -> dict[str, Any]:
        return job_manager.enqueue("check_audio", body.model_dump())

    @app.post("/api/verify")
    def verify_songs(body: VerifyRequest) -> dict[str, Any]:
        statuses = [item for item in (body.statuses or []) if item in YEAR_STATUSES]
        with session_scope() as session:
            stmt = select(Song).order_by(Song.id)
            if body.song_ids:
                stmt = stmt.where(Song.id.in_(body.song_ids))
            elif body.locked_only:
                stmt = stmt.where(Song.year_locked.is_(True))
            elif statuses:
                stmt = stmt.where(Song.year_status.in_(statuses))
            songs = list(session.scalars(stmt).all())
            changed = 0
            for song in songs:
                if song.year_locked:
                    continue
                before = (song.year_status, song.year)
                service.recompute_song_status(session, song)
                if (song.year_status, song.year) != before:
                    changed += 1
            session.flush()
        return {"checked": len(songs), "changed": changed}

    @app.get("/api/jobs")
    def list_jobs() -> dict[str, Any]:
        return {"items": job_manager.list()}

    @app.get("/api/jobs/settings")
    def job_settings() -> dict[str, Any]:
        return {
            "max_parallel": job_manager.max_parallel,
            "workers": job_manager.worker_count(),
            "running": job_manager.running_count(),
        }

    @app.post("/api/jobs/settings")
    def update_job_settings(body: JobSettingsRequest) -> dict[str, Any]:
        value = job_manager.configure(max_parallel=body.max_parallel)
        return {"max_parallel": value, "workers": job_manager.worker_count()}

    @app.get("/api/jobs/{job_id}")
    def get_job(job_id: str) -> dict[str, Any]:
        job = job_manager.get(job_id)
        if job is None:
            raise HTTPException(status_code=404, detail="Job not found")
        return job

    @app.post("/api/jobs/{job_id}/control")
    def control_job(job_id: str, body: JobControlRequest) -> dict[str, Any]:
        try:
            return job_manager.control(job_id, body.action)
        except KeyError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        except ValueError as exc:
            raise HTTPException(status_code=409, detail=str(exc)) from exc

    @app.get("/api/runs")
    def list_runs(limit: int = Query(default=20, ge=1, le=100)) -> dict[str, Any]:
        with session_scope() as session:
            runs = session.scalars(
                select(DiscoveryRun).order_by(DiscoveryRun.id.desc()).limit(limit)
            ).all()
            return {"items": [_run_dict(run) for run in runs]}

    # -- databases ----------------------------------------------------------

    @app.get("/api/databases")
    def list_databases() -> dict[str, Any]:
        return databases.databases_payload()

    @app.post("/api/databases/select")
    def select_database(body: DatabaseSelectRequest) -> dict[str, Any]:
        if job_manager.active_count() > 0:
            raise HTTPException(
                status_code=409,
                detail="Wait for running background jobs to finish before switching databases.",
            )
        known_names = {
            item["name"]
            for item in databases.list_databases(include_counts=False)
        }
        if body.database not in known_names and not databases.is_valid_database_name(
            body.database
        ):
            raise HTTPException(
                status_code=400,
                detail=(
                    "Invalid database name. Use a plain name (letters, digits, "
                    "'.', '_' or '-') or choose one of the listed databases."
                ),
            )
        try:
            databases.activate_database(body.database)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        except Exception as exc:  # noqa: BLE001 - database file/migration errors
            raise HTTPException(status_code=500, detail=f"Switch failed: {exc}") from exc
        return databases.databases_payload()

    def _require_idle() -> None:
        if job_manager.running_count() > 0 or job_manager.exclusive_running():
            raise HTTPException(
                status_code=409,
                detail="Wait for running background jobs to finish first.",
            )

    @app.post("/api/databases")
    def create_database(body: DatabaseCreateRequest) -> dict[str, Any]:
        _require_idle()
        chart = {
            key: value
            for key, value in {
                "chart_name": body.chart_name,
                "chart_source": body.chart_source,
                "source_url": body.source_url,
                "chart_date": body.chart_date,
                "rank_type": body.rank_type,
            }.items()
            if value
        }
        try:
            databases.create_database(body.name, chart=chart or None, activate=body.activate)
        except FileExistsError as exc:
            raise HTTPException(status_code=409, detail=str(exc)) from exc
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        return databases.databases_payload()

    @app.post("/api/databases/rename")
    def rename_database(body: DatabaseRenameRequest) -> dict[str, Any]:
        _require_idle()
        try:
            databases.rename_database(body.name, body.new_name)
        except FileExistsError as exc:
            raise HTTPException(status_code=409, detail=str(exc)) from exc
        except KeyError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        return databases.databases_payload()

    @app.post("/api/databases/delete")
    def delete_database(body: DatabaseDeleteRequest) -> dict[str, Any]:
        _require_idle()
        try:
            result = databases.delete_database(body.name)
        except KeyError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        result["databases"] = databases.databases_payload()
        return result

    @app.get("/api/databases/export")
    def export_database(name: str | None = None) -> Response:
        try:
            filename, data = databases.export_database(name)
        except KeyError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        return Response(
            content=data,
            media_type="application/vnd.sqlite3",
            headers={"Content-Disposition": f'attachment; filename="{filename}"'},
        )

    @app.post("/api/databases/import")
    def import_database(body: DatabaseImportRequest) -> dict[str, Any]:
        _require_idle()
        if body.content_base64:
            try:
                data = base64.b64decode(body.content_base64, validate=False)
            except (binascii.Error, ValueError) as exc:
                raise HTTPException(status_code=400, detail="Invalid base64 payload") from exc
        elif body.content_text:
            data = body.content_text.encode("utf-8")
        else:
            raise HTTPException(status_code=400, detail="Send the SQLite file as content_base64")
        try:
            databases.import_database(
                body.name, data, overwrite=body.overwrite, activate=body.activate
            )
        except FileExistsError as exc:
            raise HTTPException(status_code=409, detail=str(exc)) from exc
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        return databases.databases_payload()

    @app.get("/api/databases/chart")
    def database_chart(name: str | None = None) -> dict[str, Any]:
        return databases.read_chart_meta(name)

    @app.put("/api/databases/chart")
    def update_database_chart(body: ChartMetaRequest, name: str | None = None) -> dict[str, Any]:
        try:
            return databases.write_chart_meta(name, body.model_dump(exclude_unset=True))
        except KeyError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    @app.get("/api/database-spec")
    def database_spec_payload() -> dict[str, Any]:
        return database_spec.SPECIFICATION

    # -- charts -------------------------------------------------------------

    @app.get("/api/charts")
    def charts_overview(limit: int = Query(default=50, ge=1, le=500)) -> dict[str, Any]:
        with session_scope() as session:
            grouped = session.execute(
                select(
                    ChartEntry.chart_source,
                    ChartEntry.chart_year,
                    func.count(ChartEntry.id),
                ).group_by(ChartEntry.chart_source, ChartEntry.chart_year)
            ).all()
            years_by_source: dict[str, dict[int, int]] = {}
            for source, year, count in grouped:
                years_by_source.setdefault(source, {})[int(year)] = int(count)
            source_items = []
            for source in (*charts.CHART_SOURCES, *charts.LOCAL_SOURCES):
                meta = charts.SOURCE_META.get(source, {})
                start = int(meta.get("start_year", charts.CHART_MIN_YEAR))
                end = int(meta.get("end_year", charts.CHART_MAX_YEAR))
                present_map = years_by_source.get(source, {})
                present = sorted(present_map)
                missing = [year for year in range(start, end + 1) if year not in present_map]
                source_items.append(
                    {
                        "source": source,
                        "label_en": meta.get("label_en", source),
                        "label_hu": meta.get("label_hu", source),
                        "kind": meta.get("kind", "scraped"),
                        "nominal": {"start": start, "end": end},
                        "present_years": present,
                        "missing_years": missing,
                        "year_counts": {str(year): count for year, count in sorted(present_map.items())},
                        "entry_count": sum(present_map.values()),
                    }
                )
            total = int(session.scalar(select(func.count(ChartEntry.id))) or 0)
            entries = session.scalars(
                select(ChartEntry)
                .order_by(ChartEntry.chart_year.desc(), ChartEntry.chart_source, ChartEntry.id)
                .limit(limit)
            ).all()
            return {
                "total": total,
                "sources": source_items,
                "entries": [
                    {**_chart_dict(entry), "title": entry.song.title, "artist": entry.song.artist}
                    for entry in entries
                ],
            }

    @app.post("/api/charts/import")
    def start_chart_import(body: ChartImportRequest) -> dict[str, Any]:
        known = set(charts.CHART_SOURCES)
        sources = list(charts.CHART_SOURCES) if body.sources is None else body.sources
        aliases = {
            "radio": charts.SLAGERLISTAK_SOURCE,
            "slagerlistak": charts.SLAGERLISTAK_SOURCE,
            "tancdal": charts.TANCDAL_SOURCE,
            "wikipedia": charts.TANCDAL_SOURCE,
        }
        normalized: list[str] = []
        for item in sources:
            value = aliases.get(str(item).strip().lower(), str(item).strip())
            if value not in known:
                raise HTTPException(status_code=400, detail=f"Unknown chart source: {item}")
            if value not in normalized:
                normalized.append(value)
        if not normalized:
            raise HTTPException(status_code=400, detail="Choose at least one chart source")
        if body.years is not None:
            if not body.years:
                raise HTTPException(status_code=400, detail="Choose at least one year")
            invalid = [
                year
                for year in body.years
                if year < charts.CHART_MIN_YEAR or year > charts.CHART_MAX_YEAR
            ]
            if invalid:
                raise HTTPException(
                    status_code=400,
                    detail=f"Years must be between {charts.CHART_MIN_YEAR} and {charts.CHART_MAX_YEAR}: {invalid}",
                )
            years = sorted(set(int(year) for year in body.years))
        else:
            years = list(range(charts.CHART_MIN_YEAR, charts.CHART_MAX_YEAR + 1))
        params = {
            "sources": normalized,
            "years": years,
            "scope": body.scope,
            "genres": [str(item) for item in body.genres or [] if str(item).strip()],
            "refresh": body.refresh,
            "retry_missing": body.retry_missing,
        }
        return job_manager.enqueue("charts_import", params)

    # -- local list files + global song database ---------------------------

    @app.get("/api/lists")
    def list_local_lists() -> dict[str, Any]:
        return {"items": local_lists.available_local_files()}

    @app.post("/api/lists/import")
    def start_local_import(body: LocalImportRequest) -> dict[str, Any]:
        available = local_lists.available_local_files()
        by_key = {str(spec["key"]): spec for spec in available}
        by_name = {str(spec["filename"]): spec for spec in available}
        chosen: list[str] = []
        if body.files:
            for raw in body.files:
                value = str(raw).strip()
                spec = by_key.get(value) or by_name.get(value)
                if spec is None:
                    raise HTTPException(
                        status_code=400, detail=f"Unknown local list file: {raw}"
                    )
                if not spec["exists"]:
                    raise HTTPException(
                        status_code=400,
                        detail=f"Local list file is missing: {spec['filename']}",
                    )
                if spec["filename"] not in chosen:
                    chosen.append(str(spec["filename"]))
        else:
            chosen = [
                str(spec["filename"]) for spec in available if spec["exists"]
            ]
            if not chosen:
                raise HTTPException(
                    status_code=400, detail="No local list files found in the repository root."
                )
        params = {
            "files": chosen,
            "scope": body.scope,
            "genres": [str(item) for item in body.genres or [] if str(item).strip()],
            "refresh": body.refresh,
            "retry_missing": body.retry_missing,
            "enrich": body.enrich,
        }
        return job_manager.enqueue("local_import", params)

    @app.get("/api/global")
    def global_stats() -> dict[str, Any]:
        return global_store.stats()

    @app.post("/api/global/sync")
    def start_global_sync(_body: dict[str, Any] | None = Body(default=None)) -> dict[str, Any]:
        return job_manager.enqueue(
            "global_sync", {"database": global_store.current_database_label()}
        )

    @app.post("/api/global/check")
    def global_check(_body: dict[str, Any] | None = Body(default=None)) -> dict[str, Any]:
        with session_scope() as session:
            return global_store.check_database(
                session,
                database=global_store.current_database_label(),
            )

    # -- party game ---------------------------------------------------------

    def _game_config(body: GameSetupRequest) -> dict[str, Any]:
        if not body.databases:
            raise HTTPException(status_code=400, detail="Select at least one database")
        known = {item["name"] for item in game.available_databases()}
        unknown = [name for name in body.databases if name not in known]
        if unknown:
            raise HTTPException(
                status_code=400, detail=f"Unknown or empty database: {', '.join(unknown)}"
            )
        if body.year_from > body.year_to:
            raise HTTPException(status_code=400, detail="year_from must be <= year_to")
        if body.kind == "chain" and body.seed_mode == "year" and body.seed_year is None:
            raise HTTPException(status_code=400, detail="Choose a seed year")
        database_years = {}
        for name in dict.fromkeys(body.databases):
            value = body.database_years.get(name) or {}
            start = int(value.get("from", body.year_from))
            end = int(value.get("to", body.year_to))
            if start > end:
                raise HTTPException(
                    status_code=400, detail=f"Database {name}: 'from' year is after 'to' year"
                )
            database_years[name] = {"from": start, "to": end}
        return {
            "kind": body.kind,
            "deal_mode": body.deal_mode,
            "deal_year": body.deal_year,
            "statuses": body.statuses or list(game.PLAYABLE_STATUSES),
            "reveal_years": body.reveal_years,
            "databases": list(dict.fromkeys(body.databases)),
            "years": {"from": body.year_from, "to": body.year_to},
            "database_years": database_years,
            "scopes": body.scopes or ["hu", "intl"],
            "charts": body.charts,
            "chart_years": body.chart_years,
            "chart_year_ranges": body.chart_year_ranges,
            "rounds": body.rounds,
            "seed_mode": body.seed_mode,
            "seed_year": body.seed_year,
            "rand_period": body.rand_period,
            "rand_start": body.rand_start,
        }

    @app.get("/api/game/meta")
    def game_meta() -> dict[str, Any]:
        items = game.available_databases()
        with session_scope() as session:
            genres = _genres_payload(session)
        # Labels for the one chart of every catalog database.
        labels = {}
        for item in items:
            chart = item.get("overview", {}).get("chart") or {}
            source = chart.get("chart_source")
            if not source:
                continue
            meta = charts.SOURCE_META.get(source, {})
            label = chart.get("chart_name") or meta.get("label_en", source)
            labels[source] = {
                "label_en": label,
                "label_hu": chart.get("chart_name") or meta.get("label_hu", source),
                "ranked_only": source in game.NO_RANK_SOURCES,
            }
        return {
            "databases": items,
            "scopes": [
                {"value": "hu", "label_en": "Hungarian", "label_hu": "Magyar"},
                {"value": "intl", "label_en": "International", "label_hu": "Nemzetközi"},
            ],
            "genres": genres,
            "source_labels": labels,
            "song_statuses": [
                {
                    "value": "verified",
                    "label_en": "Confirmed year",
                    "label_hu": "Megerősített év",
                },
                {
                    "value": "disputed",
                    "label_en": "Disputed",
                    "label_hu": "Kétes",
                },
            ],
            "defaults": {
                "year_from": 1960,
                "year_to": 2026,
                "rounds": game.DEFAULT_ROUNDS,
            },
        }

    @app.post("/api/game/setup")
    def game_setup_preview(
        body: GameSetupRequest, all_playable: bool = False
    ) -> dict[str, Any]:
        config = _game_config(body)
        with _STATE_LOCK:
            return game.pool_preview(config, all_playable=all_playable)

    @app.post("/api/game/sessions")
    def game_create(body: GameSetupRequest) -> dict[str, Any]:
        config = _game_config(body)
        with _STATE_LOCK:
            try:
                return game.create_session(
                    config, seed_mode=body.seed_mode, seed_year=body.seed_year
                )
            except ValueError as exc:
                raise HTTPException(status_code=400, detail=str(exc)) from exc

    @app.get("/api/game/sessions")
    def game_sessions(limit: int = Query(default=10, ge=1, le=50)) -> dict[str, Any]:
        return {"items": game.list_sessions(limit)}

    @app.get("/api/game/sessions/{session_id}")
    def game_session(session_id: str) -> dict[str, Any]:
        try:
            return game.get_session(session_id)
        except KeyError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc

    @app.post("/api/game/sessions/{session_id}/round")
    def game_next_round(session_id: str) -> dict[str, Any]:
        with _STATE_LOCK:
            try:
                return game.next_round(session_id)
            except KeyError as exc:
                raise HTTPException(status_code=404, detail=str(exc)) from exc
            except ValueError as exc:
                raise HTTPException(status_code=400, detail=str(exc)) from exc

    @app.post("/api/game/sessions/{session_id}/guess")
    def game_guess(session_id: str, body: GameGuessRequest) -> dict[str, Any]:
        try:
            if body.year is not None:
                return game.guess_year(session_id)
            return game.guess_newer_older(
                session_id,
                body.side,
                guess_year_value=body.guess_year,
                guess_month=body.guess_month,
                guess_day=body.guess_day,
            )
        except KeyError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    @app.post("/api/game/sessions/{session_id}/guess-year")
    def game_guess_year(session_id: str, body: GameYearRequest) -> dict[str, Any]:
        try:
            return game.guess_year(session_id, body.year)
        except KeyError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    @app.post("/api/game/sessions/{session_id}/reveal")
    def game_reveal(session_id: str) -> dict[str, Any]:
        try:
            return game.reveal(session_id)
        except KeyError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    @app.post("/api/game/sessions/{session_id}/finish")
    def game_finish(session_id: str) -> dict[str, Any]:
        try:
            return game.finish(session_id)
        except KeyError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc

    @app.post("/api/game/sessions/{session_id}/replay")
    def game_replay(session_id: str) -> dict[str, Any]:
        with _STATE_LOCK:
            try:
                return game.replay(session_id)
            except KeyError as exc:
                raise HTTPException(status_code=404, detail=str(exc)) from exc
            except ValueError as exc:
                raise HTTPException(status_code=400, detail=str(exc)) from exc

    @app.post("/api/game/deezer-gaps/scan")
    def deezer_gap_scan(body: DeezerGapRequest) -> dict[str, Any]:
        database = body.database or databases.databases_payload()["active"]["name"]
        try:
            return game.scan_deezer_gaps(database)
        except KeyError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc

    @app.post("/api/game/deezer-gaps/repair")
    def deezer_gap_repair(body: DeezerGapRequest) -> dict[str, Any]:
        return _source_repair("deezer", body.database, body.limit, False)

    # -- missing links per source (Deezer / MusicBrainz / Discogs) ----------

    def _provider_or_404(provider: str) -> str:
        if provider not in link_sources.PROVIDERS:
            raise HTTPException(status_code=404, detail=f"Unknown link source: {provider}")
        return provider

    def _known_provider_database(database: str | None) -> str:
        if not database:
            return databases.active_database_name()
        known = {
            item["name"]: item for item in databases.list_databases(include_counts=False)
        }
        if database not in known:
            raise HTTPException(status_code=404, detail=f"Unknown database: {database}")
        return database

    def _source_repair(
        provider: str,
        database: str | None,
        limit: int | None,
        only_missing_year: bool,
        song_ids: list[int] | None = None,
        identify: bool = False,
    ) -> dict[str, Any]:
        _provider_or_404(provider)
        target = _known_provider_database(database)
        if song_ids:
            # Explicit songs (dialog button / list selection): a job that
            # repairs exactly those songs (the dialog awaits its result).
            params = {
                "database": target,
                "provider": provider,
                "song_ids": list(song_ids),
                "identify": identify,
            }
            return job_manager.enqueue("source_check", params)
        if limit:
            try:
                def _run() -> dict[str, Any]:
                    return link_sources.repair(
                        provider,
                        database=target,
                        limit=limit,
                        only_missing_year=only_missing_year,
                        identify=identify,
                    )

                return _run()
            except KeyError as exc:
                raise HTTPException(status_code=404, detail=str(exc)) from exc
        if target != databases.active_database_name():
            # Workers only write the selected database.
            raise HTTPException(
                status_code=409,
                detail=f"Selected database is {databases.active_database_name()}; select {target} first.",
            )
        # A full repair makes rate-limited provider calls: run it as a job.
        params: dict[str, Any] = {
            "database": target,
            "provider": provider,
            "only_missing_year": only_missing_year,
            "identify": identify,
        }
        return job_manager.enqueue("source_check", params)

    @app.get("/api/links/{provider}")
    def link_check(provider: str, database: str | None = None) -> dict[str, Any]:
        _provider_or_404(provider)
        try:
            return link_sources.check(provider, database)
        except KeyError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        except ValueError as exc:
            raise HTTPException(status_code=409, detail=str(exc)) from exc

    @app.post("/api/links/{provider}/repair")
    def link_repair(provider: str, body: SourceLinkRequest) -> dict[str, Any]:
        return _source_repair(
            provider,
            body.database,
            body.limit,
            body.only_missing_year,
            body.song_ids,
            body.identify,
        )

    @app.get("/api/game/preview/{token}")
    def game_preview(token: str) -> dict[str, Any]:
        try:
            clip = game.clip_audio_path(token)
        except KeyError:
            clip = None
        if clip is not None:
            return {
                "token": token,
                "preview_url": f"/api/game/preview/{token}/clip",
                "cached": True,
            }
        with Collector() as collector:
            try:
                result = game.token_preview(token, collector)
            except KeyError as exc:
                raise HTTPException(status_code=404, detail=str(exc)) from exc
            except ValueError as exc:
                raise HTTPException(status_code=400, detail=str(exc)) from exc
            except ProviderError as exc:
                raise HTTPException(status_code=502, detail=str(exc)) from exc
        return {"token": token, **result}


    # -- preview clips (YouTube fallback) ----------------------------------

    def _clip_target(session, song_id: int) -> tuple[Song, str]:
        song = _get_song_or_404(session, song_id)
        return song, databases.databases_payload()["active"]["name"]

    @app.get("/api/clips/redownload/scan")
    def clip_redownload_scan() -> dict[str, Any]:
        """Songs whose clip video/offset is stored but whose audio file is gone."""
        from ..collector import clips

        with session_scope() as session:
            songs = list(
                session.scalars(
                    select(Song)
                    .join(SongClip, SongClip.song_id == Song.id)
                    .where(SongClip.provider == "youtube", SongClip.video_id.is_not(None))
                    .order_by(Song.id)
                ).all()
            )
            rows = []
            for song in songs:
                clip = next(
                    (item for item in song.clips if item.provider == "youtube" and item.video_id),
                    None,
                )
                if clip is None:
                    continue
                has_file = bool(clip.path and Path(str(clip.path)).exists()) or (
                    clips.existing_clip(song.id) is not None
                )
                rows.append(
                    {
                        "song_id": song.id,
                        "title": song.title,
                        "artist": song.artist,
                        "video_id": clip.video_id,
                        "start_s": clip.start_s,
                        "status": clip.status,
                        "has_file": has_file,
                    }
                )
        missing = [row for row in rows if not row["has_file"]]
        return {
            "database": databases.active_database_name(),
            "total": len(rows),
            "with_file": len(rows) - len(missing),
            "missing": len(missing),
            "missing_rows": missing[:200],
            "tools": clips.tools_available(),
        }

    @app.post("/api/clips/redownload")
    def clip_redownload(body: ClipRedownloadRequest) -> dict[str, Any]:
        if body.database and body.database != databases.active_database_name():
            raise HTTPException(
                status_code=409,
                detail=f"Selected database is {databases.active_database_name()}; select {body.database} first.",
            )
        return job_manager.enqueue(
            "clip_redownload",
            {
                "database": databases.active_database_name(),
                "song_ids": body.song_ids or [],
                "only_missing_clips": body.only_missing_clips,
            },
        )

    def _clip_public_for_song(song_id: int) -> dict[str, Any] | None:
        with session_scope() as session:
            song = session.get(Song, song_id)
            return _clip_public(song) if song is not None else None

    @app.get("/api/clips/tools")
    def clip_tools() -> dict[str, Any]:
        return clips.tools_available()

    @app.post("/api/songs/{song_id}/clip/search")
    def clip_search(song_id: int) -> dict[str, Any]:
        with session_scope() as session:
            song, _database = _clip_target(session, song_id)
            title, artist = song.title, song.artist
        try:
            video, ranking = clips.pick_video(title, artist, limit=5)
        except clips.ClipError as exc:
            raise HTTPException(status_code=502, detail=str(exc)) from exc
        return {"song_id": song_id, "chosen": video.as_dict(), "candidates": ranking}

    @app.post("/api/songs/{song_id}/clip")
    def clip_build(song_id: int, body: ClipBuildRequest) -> dict[str, Any]:
        with session_scope() as session:
            song, database = _clip_target(session, song_id)
            title, artist = song.title, song.artist
            instrumental = body.instrumental
            if instrumental is None:
                instrumental = any(genre.slug in {"classical-film", "jazz-blues"} for genre in song.genres)
            clip = identify_mod.song_clip_query(session, song_id)
            if clip is None:
                clip = SongClip(song_id=song_id, provider="youtube")
                session.add(clip)
            # Finish the identification (Discogs + LLM) before building the clip,
            # unless the caller already picked a video explicitly.
            if body.video_url is None and not body.skip_identify:
                identify_mod.identify(
                    session,
                    song,
                    use_llm=not body.no_llm,
                    with_clip_row=False,
                )
            clip.status = "running"
            clip.error = None
            clip.requested_at = utcnow()
            session.flush()
            # The identification just wrote the video/Discogs/LLM data to this
            # row; read it back fresh (not from a pre-identification copy).
            saved = identify_mod.song_clip_query(session, song_id)
            stored_video = saved.video_id if saved is not None else None
            stored_title = saved.video_title if saved is not None else None
        video_url = body.video_url or (
            f"https://www.youtube.com/watch?v={stored_video}" if stored_video else None
        )
        try:
            # No explicit or identified offset: pick a random 30 s part that
            # fits inside the video (later checks can verify it).
            start_s = body.start_s
            if start_s is None and video_url:
                video = clips.YouTubeCandidate(
                    video_id=clips.extract_video_id(video_url) or video_url,
                    title=video_url,
                    url=video_url,
                )
                with tempfile.TemporaryDirectory(prefix="slagersor-clip-") as tmp:
                    try:
                        audio = clips.download_audio(video, Path(tmp), full_file=True)
                        duration = clips._ffprobe_duration(audio)
                    except clips.ClipError:
                        duration = None
                if duration:
                    start_s = clips.random_start(duration)
            result = clips.build_clip(
                song_id,
                title,
                artist,
                database=database,
                instrumental=bool(instrumental),
                video_url=video_url,
                start_s=start_s,
            )
        except clips.ClipError as exc:
            with session_scope() as session:
                clip = session.scalar(
                    select(SongClip).where(
                        SongClip.song_id == song_id, SongClip.provider == "youtube"
                    )
                )
                if clip is not None:
                    clip.status = "error"
                    clip.error = str(exc)
                    clip.finished_at = utcnow()
            # The video id and offset are kept: the clip can be re-downloaded
            # later (even after a rename) without another YouTube search.
            return JSONResponse(
                status_code=502,
                content={"detail": str(exc), "clip": _clip_public_for_song(song_id)},
            )
        with session_scope() as session:
            clip = session.scalar(
                select(SongClip).where(
                    SongClip.song_id == song_id, SongClip.provider == "youtube"
                )
            )
            if clip is not None:
                clip.status = "ready"
                clip.video_id = result.video.video_id
                video_title = str(result.video.title or "").strip()
                if video_title and not video_title.startswith("http"):
                    clip.video_title = video_title
                clip.start_s = result.start_s
                clip.length_s = result.length_s
                clip.path = result.path
                clip.detail = {
                    **(result.score or {}),
                    "discogs_url": clip.discogs_url,
                    "llm_model": clip.llm_model,
                    "llm_confidence": clip.llm_confidence,
                }
                clip.error = None
                clip.finished_at = utcnow()
                service.add_audit(
                    session,
                    actor="web",
                    action="clip_built",
                    song_id=song_id,
                    note=(
                        f"Preview clip built from YouTube {result.video.video_id} "
                        f"(Discogs: {clip.discogs_url or '—'}, LLM: "
                        f"{clip.llm_model or '—'} {clip.llm_confidence if clip.llm_confidence is not None else ''})"
                    ),
                )
                session.flush()
                payload = _clip_dict(clip)
            else:
                payload = {"song_id": song_id, "status": "ready"}
        return payload

    @app.get("/api/llm/status")
    def llm_status() -> dict[str, Any]:
        settings = get_settings()
        return {
            "configured": llm.is_configured(settings),
            "model": settings.llm_model,
            "base_url": settings.llm_base_url,
            "discogs_configured": bool(settings.discogs_pat),
        }

    @app.post("/api/songs/{song_id}/identify")
    def identify_song(song_id: int, body: IdentifyRequest) -> dict[str, Any]:
        logger.info(
            "Identify request song_id=%s use_llm=%s limit=%s apply_year=%s",
            song_id,
            body.use_llm,
            body.limit,
            body.apply_year,
        )
        with session_scope() as session:
            song = _get_song_or_404(session, song_id)
            try:
                result = identify_mod.identify(
                    session,
                    song,
                    use_llm=body.use_llm,
                    limit=body.limit,
                    apply_year=body.apply_year,
                )
            except Exception as exc:  # noqa: BLE001 - optional helpers must not 500
                logger.exception("Identify failed song_id=%s", song_id)
                raise HTTPException(status_code=502, detail=str(exc)) from exc
            session.flush()
            # Re-fetch so the freshly stored identification/clip rows are visible.
            session.expire_all()
            result["song"] = _song_detail(session, song_id)
            warnings = result.get("warnings") or []
            llm_error = (result.get("llm") or {}).get("error")
            if warnings or llm_error:
                logger.warning(
                    "Identify finished with issues song_id=%s llm_error=%s warnings=%s",
                    song_id,
                    llm_error,
                    " | ".join(str(item) for item in warnings),
                )
            else:
                logger.info(
                    "Identify finished song_id=%s discogs=%s youtube=%s llm=%s year=%s",
                    song_id,
                    bool(result.get("discogs")),
                    bool((result.get("youtube") or {}).get("chosen")),
                    bool((result.get("llm") or {}).get("choice")),
                    (result.get("year") or {}).get("year"),
                )
        return result

    @app.post("/api/songs/{song_id}/chart-year")
    def song_chart_year(song_id: int, body: ChartYearRequest) -> dict[str, Any]:
        """Apply a year already recorded on the song's chart entries."""
        logger.info(
            "Chart-year request song_id=%s year=%s crosscheck=%s",
            song_id,
            body.year,
            body.crosscheck,
        )
        with session_scope() as session:
            song = _get_song_or_404(session, song_id)
            try:
                result = chart_year.apply_chart_year(
                    session,
                    song,
                    year=body.year,
                    crosscheck=body.crosscheck,
                    actor="web",
                )
            except ValueError as exc:
                raise HTTPException(status_code=400, detail=str(exc)) from exc
            except Exception:
                logger.exception("Chart-year apply failed song_id=%s", song_id)
                raise
            session.expire_all()
            result["song"] = _song_detail(session, song_id)
        if result.get("warnings"):
            logger.warning(
                "Chart-year finished with warnings song_id=%s warnings=%s",
                song_id,
                " | ".join(str(item) for item in result["warnings"]),
            )
        return result

    @app.post("/api/songs/{song_id}/second-source")
    def add_second_source(song_id: int, body: SecondSourceRequest) -> dict[str, Any]:
        """Document a reviewer-cited second source on a song (no year change)."""
        with session_scope() as session:
            song = _get_song_or_404(session, song_id)
            stamp = datetime.utcnow().strftime("%Y%m%d%H%M%S%f")
            service.upsert_evidence(
                session,
                song_id,
                source=f"second:{body.source.strip()}"[:32],
                external_id=f"second-{stamp}",
                source_url=body.url or None,
                proposed_year=song.year,
                proposed_date=song.year_date,
                detail=(
                    f"Second source ({body.source.strip()}) cited by the reviewer"
                    + (f": {body.detail.strip()}" if body.detail and body.detail.strip() else "")
                ),
            )
            service.add_audit(
                session,
                actor="web",
                action="second_source",
                song_id=song_id,
                note=f"Second source {body.source.strip()} {body.url or ''}".strip(),
            )
            session.expire_all()
            session.flush()
            return _song_detail(session, song_id)

    @app.patch("/api/evidence/{evidence_id}")
    def evidence_decision(evidence_id: int, body: EvidenceDecision) -> dict[str, Any]:
        from ..models import YearEvidence

        with session_scope() as session:
            evidence = session.get(YearEvidence, evidence_id)
            if evidence is None:
                raise HTTPException(status_code=404, detail="Evidence not found")
            evidence.status = body.status
            session.flush()
            song = session.get(Song, evidence.song_id)
            if song is not None and evidence.kind == "year":
                service.recompute_song_status(session, song)
                session.flush()
            session.flush()
            return {
                "id": evidence.id,
                "song_id": evidence.song_id,
                "status": evidence.status,
                "song": _song_detail(session, evidence.song_id) if song is not None else None,
            }

    @app.get("/api/game/preview/{token}/clip")
    def game_preview_clip(token: str, request: Request) -> Response:
        try:
            path = game.clip_audio_path(token)
        except KeyError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        return _audio_file_response(path, request.headers.get("range"))

    @app.get("/api/clips/{song_id}")
    def clip_stream(song_id: int, request: Request, download: bool = False) -> Response:
        with session_scope() as session:
            song = _get_song_or_404(session, song_id)
            clip = _preferred_clip(song)
            if clip is None:
                raise HTTPException(status_code=404, detail="No preview clip for this song")
            path = Path(clip.path)  # type: ignore[arg-type]
            title, artist = song.title, song.artist
        if not path.exists():
            raise HTTPException(status_code=404, detail="Clip file is missing")
        return _audio_file_response(
            path, request.headers.get("range"), download=download, song_id=song_id
        )

    @app.delete("/api/songs/{song_id}/clip")
    def clip_delete(song_id: int) -> dict[str, Any]:
        with session_scope() as session:
            _get_song_or_404(session, song_id)
            clip = session.scalar(
                select(SongClip).where(SongClip.song_id == song_id, SongClip.provider == "youtube")
            )
            if clip is None:
                raise HTTPException(status_code=404, detail="No preview clip for this song")
            path = Path(clip.path) if clip.path else None
            session.delete(clip)
            session.flush()
        if path is not None and path.exists():
            try:
                path.unlink()
            except OSError:
                pass
        return {"song_id": song_id, "deleted": True}

    # -- export -------------------------------------------------------------

    @app.get("/api/export.csv")
    def export_csv() -> Response:
        with session_scope() as session:
            content = service.export_songs_csv(session)
        stamp = datetime.utcnow().strftime("%Y%m%d")
        return Response(
            content=content,
            media_type="text/csv; charset=utf-8",
            headers={
                "Content-Disposition": f'attachment; filename="slagersor-catalog-{stamp}.csv"'
            },
        )

    # -- static web console ------------------------------------------------

    assets_dir = WEB_DIR / "assets"
    if assets_dir.is_dir():
        app.mount("/assets", StaticFiles(directory=assets_dir), name="assets")

    @app.get("/")
    def index() -> FileResponse:
        return FileResponse(WEB_DIR / "index.html", media_type="text/html; charset=utf-8")

    @app.get("/scrape")
    def scrape_page() -> FileResponse:
        return FileResponse(WEB_DIR / "scrape.html", media_type="text/html; charset=utf-8")

    @app.get("/favicon.ico")
    def favicon() -> Response:
        return Response(status_code=204)

    play_dir = WEB_DIR / "play"
    if play_dir.is_dir():
        app.mount("/play/assets", StaticFiles(directory=play_dir / "assets"), name="play-assets")

        @app.get("/play")
        def play_index() -> FileResponse:
            return FileResponse(play_dir / "index.html", media_type="text/html; charset=utf-8")

    return app


app = create_app()


def run() -> None:
    """Entry point for `slagersor-web`: migrate, seed and serve the console."""
    import os

    import uvicorn

    from ..collector.cli import _run_migrations

    settings = get_settings()
    log_path = configure_logging()
    logger.info(
        "Starting slagersor-web host=%s port=%s log_file=%s",
        os.environ.get("SLAGERSOR_WEB_HOST") or getattr(settings, "web_host", "127.0.0.1"),
        os.environ.get("SLAGERSOR_WEB_PORT") or getattr(settings, "web_port", 8765),
        log_path,
    )
    _run_migrations()
    with session_scope() as session:
        service.seed_genres(session)
    host = os.environ.get("SLAGERSOR_WEB_HOST") or getattr(settings, "web_host", "127.0.0.1")
    port = int(
        os.environ.get("SLAGERSOR_WEB_PORT") or getattr(settings, "web_port", 8765)
    )
    root_path = (os.environ.get("SLAGERSOR_ROOT_PATH") or getattr(settings, "root_path", "") or "").strip()
    if root_path and not root_path.startswith("/"):
        root_path = "/" + root_path
    proxy_headers = os.environ.get("SLAGERSOR_PROXY_HEADERS")
    if proxy_headers is not None:
        proxy_headers_enabled = proxy_headers.strip().lower() in ("1", "true", "yes", "on")
    else:
        proxy_headers_enabled = bool(getattr(settings, "proxy_headers", False))
    forwarded_allow_ips = (
        os.environ.get("SLAGERSOR_FORWARDED_ALLOW_IPS")
        or getattr(settings, "forwarded_allow_ips", "127.0.0.1")
    )
    print(
        f"SlágerSor collection console: http://{host}:{port}{root_path} "
        f"(proxy headers: {'on' if proxy_headers_enabled else 'off'})"
    )
    print(f"Application log file: {log_path}")
    uvicorn.run(
        app,
        host=host,
        port=port,
        log_level=os.environ.get("SLAGERSOR_WEB_LOG_LEVEL", "info"),
        log_config=None,
        root_path=root_path,
        proxy_headers=proxy_headers_enabled,
        forwarded_allow_ips=forwarded_allow_ips,
    )


if __name__ == "__main__":
    run()
