from __future__ import annotations

import csv
import io
import json
import re
from collections.abc import Callable, Iterable
from datetime import datetime
from pathlib import Path
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session, selectinload

from ..config import Settings, get_settings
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
    YearEvidence,
    utcnow,
)
from .deezer import DeezerClient, map_deezer_track
from .http import CachedBytesClient, NotFoundError, ProviderError
from .matching import rank_candidates, select_candidate
from .musicbrainz import MusicBrainzClient, extract_earliest_release
from .normalization import (
    clean_for_search,
    fold_accents_for_search,
    normalize_text,
    strip_cosmetic_annotations,
    strip_punctuation_for_search,
)
from .wikidata import WikidataClient

# Deezer preview URLs are signed links that expire (~1 hour). A cached track
# payload older than this can no longer be trusted for playback.
PREVIEW_MAX_AGE_S = 10 * 60

ProgressFn = Callable[[int, int, str], None]

AUTO_EVIDENCE_SOURCES = ("musicbrainz", "wikidata", "discogs")
PLAYABLE_STATUSES = ("verified", "corroborated")


def year_from_date(value: str | None) -> int | None:
    if not value:
        return None
    match = re.match(r"^(\d{4})", value)
    return int(match.group(1)) if match else None


def precision_from_date(value: str | None) -> str | None:
    if not value:
        return None
    if re.match(r"^\d{4}-\d{2}-\d{2}", value):
        return "day"
    if re.match(r"^\d{4}-\d{2}", value):
        return "month"
    if re.match(r"^\d{4}", value):
        return "year"
    return None


def _wd_qid(external_id: str) -> str:
    return external_id.split("@", 1)[0]


class Collector:
    """Holds rate-limited provider clients for one command/job."""

    def __init__(
        self,
        settings: Settings | None = None,
        *,
        deezer: DeezerClient | None = None,
        musicbrainz: MusicBrainzClient | None = None,
        wikidata: WikidataClient | None = None,
        audio_client: CachedBytesClient | None = None,
    ):
        self.settings = settings or get_settings()
        cache_root = Path(self.settings.data_dir) / "cache"
        self._owns_deezer = deezer is None
        self.deezer = deezer or DeezerClient(
            base_url=self.settings.deezer_base_url,
            user_agent=self.settings.user_agent,
            timeout_s=self.settings.request_timeout_s,
            min_interval_s=self.settings.deezer_min_interval_s,
            max_retries=self.settings.http_max_retries,
            cache_dir=cache_root / "deezer",
        )
        self.musicbrainz = musicbrainz or MusicBrainzClient(
            base_url=self.settings.musicbrainz_base_url,
            user_agent=self.settings.user_agent,
            timeout_s=self.settings.request_timeout_s,
            min_interval_s=self.settings.musicbrainz_min_interval_s,
            max_retries=self.settings.http_max_retries,
            cache_dir=cache_root / "musicbrainz",
        )
        self.wikidata = wikidata or WikidataClient(
            endpoint=self.settings.wikidata_endpoint,
            user_agent=self.settings.user_agent,
            timeout_s=self.settings.request_timeout_s,
            min_interval_s=self.settings.wikidata_min_interval_s,
            max_retries=self.settings.http_max_retries,
            cache_dir=cache_root / "wikidata",
        )
        self.audio = audio_client or CachedBytesClient(
            user_agent=self.settings.user_agent, timeout_s=self.settings.request_timeout_s
        )

    def close(self) -> None:
        self.deezer.close()
        self.musicbrainz.close()
        self.wikidata.close()
        self.audio.close()

    def __enter__(self) -> "Collector":
        return self

    def __exit__(self, *_exc: object) -> None:
        self.close()


# ---------------------------------------------------------------------------
# Catalog helpers


def seed_genres(session: Session) -> None:
    existing = {genre.slug: genre for genre in session.scalars(select(Genre)).all()}
    for slug, name_en, name_hu in GENRE_SEED:
        if slug not in existing:
            session.add(Genre(slug=slug, name_en=name_en, name_hu=name_hu))
        else:
            existing[slug].name_en = name_en
            existing[slug].name_hu = name_hu
    session.flush()


def upsert_evidence(
    session: Session,
    song_id: int,
    *,
    source: str,
    external_id: str,
    proposed_year: int | None = None,
    proposed_date: str | None = None,
    source_url: str | None = None,
    match_score: float | None = None,
    detail: str | None = None,
    kind: str = "year",
    status: str = "active",
) -> YearEvidence:
    evidence = session.scalar(
        select(YearEvidence).where(
            YearEvidence.song_id == song_id,
            YearEvidence.source == source,
            YearEvidence.external_id == external_id,
        )
    )
    now = utcnow()
    if evidence is None:
        evidence = YearEvidence(
            song_id=song_id,
            source=source,
            external_id=external_id,
            created_at=now,
        )
        session.add(evidence)
    # Only year-kind rows take part in the status rules; identification
    # candidates (Discogs/YouTube/LLM) stay informational. Identification
    # rows still keep any year/score they carry so the reviewer can see it.
    if kind == "year":
        evidence.proposed_year = proposed_year
        evidence.proposed_date = proposed_date
        evidence.match_score = match_score
    else:
        if proposed_year is not None:
            evidence.proposed_year = proposed_year
        if proposed_date is not None:
            evidence.proposed_date = proposed_date
        if match_score is not None:
            evidence.match_score = match_score
    evidence.kind = kind
    evidence.status = status
    evidence.source_url = source_url
    evidence.detail = detail
    evidence.fetched_at = now
    session.flush()
    # If the Song relationship collection was already loaded, expire it so
    # callers see the newly inserted evidence row (e.g. manual audit entries).
    song = session.get(Song, song_id)
    if song is not None:
        from sqlalchemy import inspect as sa_inspect

        if "evidence" not in sa_inspect(song).unloaded:
            session.expire(song, ["evidence"])
    return evidence


def _load_evidence(session: Session, song_id: int) -> list[YearEvidence]:
    return list(
        session.scalars(
            select(YearEvidence)
            .where(YearEvidence.song_id == song_id)
            .order_by(YearEvidence.id)
        ).all()
    )


def _year_evidence(evidence: list[YearEvidence]) -> list[YearEvidence]:
    """Evidence rows that may influence status (active, kind=year)."""
    return [
        item
        for item in evidence
        if getattr(item, "status", "active") == "active" and getattr(item, "kind", "year") == "year"
    ]


def recompute_song_status(session: Session, song: Song) -> str:
    """Resolve status/year from evidence. Manual locks are never changed."""
    if song.year_locked:
        return song.year_status

    evidence = _year_evidence(_load_evidence(session, song.id))
    track = song.preferred_track
    hint_year = year_from_date(track.release_date) if track else None
    hint_date = track.release_date if track else None

    mb_ok = [
        item
        for item in evidence
        if item.source == "musicbrainz" and item.proposed_year is not None
    ]
    wd = [item for item in evidence if item.source == "wikidata"]
    dc = [item for item in evidence if item.source == "discogs"]

    if mb_ok:
        chosen = max(mb_ok, key=lambda item: (item.match_score or 0.0, item.id))
        mb_year = int(chosen.proposed_year)  # type: ignore[arg-type]
        song.year = mb_year
        song.year_date = chosen.proposed_date
        song.year_precision = precision_from_date(chosen.proposed_date)
        if wd:
            wd_years = sorted({int(item.proposed_year) for item in wd if item.proposed_year})
            qids = sorted({_wd_qid(item.external_id) for item in wd if item.external_id})
            song.wikidata_qid = ",".join(qids)
            dc_years = {int(item.proposed_year) for item in dc if item.proposed_year}
            if wd_years == [mb_year]:
                song.year_status = "corroborated"
                song.status_note = None
            elif wd_years and dc_years and dc_years <= {mb_year}:
                # Wikidata disagrees but Discogs independently confirms the MB
                # year: the two sources outvote the single dissenting one.
                song.year_status = "corroborated"
                song.status_note = (
                    f"Wikidata year mismatch ({', '.join(map(str, wd_years))}) but "
                    f"Discogs confirms {mb_year}"
                )
            else:
                song.year_status = "disputed"
                years_text = ", ".join(str(year) for year in wd_years) or "missing"
                song.status_note = (
                    f"Wikidata year mismatch: {years_text} vs MusicBrainz {mb_year}"
                )
        else:
            conflicting = [item for item in dc if item.proposed_year and int(item.proposed_year) != mb_year]
            if conflicting:
                song.year_status = "disputed"
                discogs_years = ", ".join(
                    sorted({str(item.proposed_year) for item in conflicting})
                )
                song.status_note = (
                    f"Discogs year mismatch: {discogs_years} vs MusicBrainz {mb_year}"
                )
            else:
                song.year_status = "corroborated" if dc else "verified"
                song.status_note = None
            song.wikidata_qid = None
        return song.year_status

    # No usable MusicBrainz year.
    song.year = hint_year
    song.year_date = hint_date
    song.year_precision = precision_from_date(hint_date)
    song.mb_recording_id = None
    song.mb_release_group_id = None
    song.wikidata_qid = None
    flags = {item.external_id for item in evidence if item.source == "musicbrainz"}
    if "ambiguous" in flags:
        song.year_status = "disputed"
        song.status_note = "Ambiguous MusicBrainz match — review manually"
    elif "no-date" in flags:
        song.year_status = "unverified"
        song.status_note = "MusicBrainz match has no usable official release date"
    elif "no-match" in flags:
        song.year_status = "unverified"
        song.status_note = "No confident MusicBrainz match"
    else:
        song.year_status = "unverified"
        song.status_note = None
    return song.year_status


def _song_snapshot(song: Song) -> dict[str, Any]:
    return {
        "title": song.title,
        "artist": song.artist,
        "year": song.year,
        "year_date": song.year_date,
        "year_precision": song.year_precision,
        "year_status": song.year_status,
        "year_locked": song.year_locked,
        "scope": song.scope,
        "active": song.active,
        "status_note": song.status_note,
        "genres": sorted(genre.slug for genre in song.genres),
        "mb_recording_id": song.mb_recording_id,
        "mb_release_group_id": song.mb_release_group_id,
        "wikidata_qid": song.wikidata_qid,
    }


def add_audit(
    session: Session,
    *,
    actor: str,
    action: str,
    song_id: int | None = None,
    before: dict | None = None,
    after: dict | None = None,
    note: str | None = None,
) -> None:
    session.add(
        AdminAudit(
            actor=actor,
            action=action,
            song_id=song_id,
            before=before,
            after=after,
            note=note,
        )
    )


# ---------------------------------------------------------------------------
# Discovery / import


def _find_duplicate_song(
    session: Session, title: str, artist: str, duration_ms: int | None
) -> Song | None:
    norm_title = normalize_text(strip_cosmetic_annotations(title))
    norm_artist = normalize_text(artist)
    songs = session.scalars(
        select(Song).options(selectinload(Song.external_tracks)).order_by(Song.id)
    ).all()
    for candidate in songs:
        if normalize_text(strip_cosmetic_annotations(candidate.title)) != norm_title:
            continue
        if normalize_text(candidate.artist) != norm_artist:
            continue
        if duration_ms and candidate.external_tracks:
            durations = [t.duration_ms for t in candidate.external_tracks if t.duration_ms]
            if durations and all(abs(d - duration_ms) > 3000 for d in durations):
                continue
        return candidate
    return None


def _get_genres(session: Session, slugs: Iterable[str]) -> list[Genre]:
    wanted = [slug.strip() for slug in slugs if slug and slug.strip()]
    if not wanted:
        return []
    found = {
        genre.slug: genre
        for genre in session.scalars(select(Genre).where(Genre.slug.in_(wanted))).all()
    }
    return [found[slug] for slug in dict.fromkeys(wanted) if slug in found]


def ingest_deezer_track(
    session: Session,
    track_info: dict,
    *,
    scope: str,
    genres: Iterable[str],
    discovered_via: str,
) -> tuple[str, Song]:
    """Insert a Deezer track, merging into an existing song when it is a duplicate.

    Returns (result, song) where result is 'added_song', 'added_track' or 'skipped'.
    """
    provider = "deezer"
    external_id = str(track_info["deezer_id"])
    existing_track = session.scalar(
        select(ExternalTrack).where(
            ExternalTrack.provider == provider, ExternalTrack.external_id == external_id
        )
    )
    if existing_track is not None:
        return "skipped", existing_track.song

    release_date = track_info.get("release_date")
    hint_year = track_info.get("hint_year")
    duration_ms = track_info.get("duration_ms")
    preview_url = track_info.get("preview_url")

    duplicate = _find_duplicate_song(
        session, track_info["title"], track_info["artist"], duration_ms
    )
    if duplicate is not None:
        duplicate.external_tracks.append(
            ExternalTrack(
                song_id=duplicate.id,
                provider=provider,
                external_id=external_id,
                title=track_info["title"],
                artist=track_info["artist"],
                album=track_info.get("album"),
                release_date=release_date,
                duration_ms=duration_ms,
                bpm=track_info.get("bpm"),
                preview_url=preview_url,
                is_preferred=False,
                discovered_via=discovered_via,
                raw=track_info.get("raw"),
            )
        )
        session.flush()
        return "added_track", duplicate

    song = Song(
        title=track_info["title"],
        artist=track_info["artist"],
        year=hint_year,
        year_date=release_date,
        year_precision=precision_from_date(release_date),
        year_status="unverified",
        scope=scope if scope in SCOPES else "hu",
        active=True,
        genres=_get_genres(session, genres),
    )
    session.add(song)
    session.flush()
    track = ExternalTrack(
        song_id=song.id,
        provider=provider,
        external_id=external_id,
        title=track_info["title"],
        artist=track_info["artist"],
        album=track_info.get("album"),
        release_date=release_date,
        duration_ms=duration_ms,
        bpm=track_info.get("bpm"),
        preview_url=preview_url,
        is_preferred=True,
        discovered_via=discovered_via,
        raw=track_info.get("raw"),
    )
    song.external_tracks.append(track)
    session.flush()
    upsert_evidence(
        session,
        song.id,
        source="deezer_hint",
        external_id=external_id,
        proposed_year=hint_year,
        proposed_date=release_date,
        detail="Deezer release date hint; never gameplay truth",
    )
    return "added_song", song


def _extract_playlist_id(value: str) -> str:
    value = value.strip()
    match = re.search(r"/playlist/(\d+)", value)
    if match:
        return match.group(1)
    digits = re.sub(r"\D", "", value)
    if not digits:
        raise ValueError("Playlist ID or Deezer playlist URL required")
    return digits


def _track_ids_with_origin(stubs: list[dict]) -> list[str]:
    ids: list[str] = []
    seen: set[str] = set()
    for stub in stubs:
        if not stub or stub.get("id") is None:
            continue
        track_id = str(stub["id"])
        if track_id not in seen:
            seen.add(track_id)
            ids.append(track_id)
    return ids


def discover(
    session: Session,
    collector: Collector,
    *,
    mode: str,
    query: str | None = None,
    artist: str | None = None,
    track: str | None = None,
    playlist: str | None = None,
    playlist_id: str | None = None,
    scope: str = "hu",
    genres: Iterable[str] = (),
    limit: int = 25,
    max_playlists: int = 1,
    actor: str = "web",
    refresh: bool = False,
    progress: ProgressFn | None = None,
) -> dict[str, Any]:
    """Search Deezer and add discovered tracks to the catalog.

    Modes:
      - tracks: free-text track search (query / artist / track)
      - playlist: search playlists by name and import their tracks
      - playlist_id: import a specific Deezer playlist ID or URL
      - artist: find first matching artist and import top tracks
    """
    seed_genres(session)
    limit = max(1, min(int(limit or 25), 100))
    max_playlists = max(1, min(int(max_playlists or 1), 5))
    genres = list(genres or [])
    mode = mode.strip().lower()
    if scope not in SCOPES:
        scope = "hu"

    run = DiscoveryRun(
        actor=actor,
        mode=mode,
        query=query or playlist or artist or playlist_id,
        params={
            "query": query,
            "artist": artist,
            "track": track,
            "playlist": playlist,
            "playlist_id": playlist_id,
            "scope": scope,
            "genres": genres,
            "limit": limit,
            "max_playlists": max_playlists,
            "refresh": refresh,
        },
        status="running",
    )
    session.add(run)
    session.commit()

    def report(done: int, total: int, message: str) -> None:
        if progress:
            progress(done, total, message)

    try:
        work: list[tuple[str, str, str]] = []  # (track_id, discovered_via, playlist_title)
        if mode == "tracks":
            parts = [p for p in (artist, track, query) if p and p.strip()]
            search_query = " ".join(part.strip() for part in parts)
            if not search_query:
                raise ValueError("Enter a search query, artist or track title")
            stubs = collector.deezer.search_tracks(search_query, limit=limit)
            origin = f"deezer:search:{search_query}"
            work = [(tid, origin, "") for tid in _track_ids_with_origin(stubs)]
        elif mode == "playlist":
            playlist_query = (playlist or query or "").strip()
            if not playlist_query:
                raise ValueError("Enter a playlist name to search")
            playlists = collector.deezer.search_playlists(playlist_query, limit=max_playlists)
            for pl in playlists[:max_playlists]:
                pl_id = str(pl.get("id"))
                pl_title = str(pl.get("title") or pl_id)
                stubs = collector.deezer.playlist_tracks(pl_id, limit=limit, refresh=refresh)
                origin = f"deezer:playlist:{pl_title} ({pl_id})"
                work.extend((tid, origin, pl_title) for tid in _track_ids_with_origin(stubs))
        elif mode == "playlist_id":
            target_id = _extract_playlist_id(playlist_id or playlist or query or "")
            pl = collector.deezer.playlist(target_id, refresh=refresh)
            pl_title = str(pl.get("title") or target_id)
            stubs = collector.deezer.playlist_tracks(target_id, limit=limit, refresh=refresh)
            origin = f"deezer:playlist:{pl_title} ({target_id})"
            work = [(tid, origin, pl_title) for tid in _track_ids_with_origin(stubs)]
        elif mode == "artist":
            artist_query = (artist or query or "").strip()
            if not artist_query:
                raise ValueError("Enter an artist/band name")
            artists = collector.deezer.search_artists(artist_query, limit=1)
            if not artists:
                raise ValueError(f"No Deezer artist found for {artist_query!r}")
            chosen_artist = artists[0]
            artist_id = str(chosen_artist.get("id"))
            artist_name = str(chosen_artist.get("name") or artist_query)
            stubs = collector.deezer.artist_top_tracks(artist_id, limit=limit)
            origin = f"deezer:artist:{artist_name} ({artist_id})"
            work = [(tid, origin, "") for tid in _track_ids_with_origin(stubs)]
        else:
            raise ValueError(f"Unknown discovery mode: {mode}")

        # De-duplicate track IDs across playlists while preserving order.
        seen: set[str] = set()
        unique_work: list[tuple[str, str]] = []
        for tid, origin, _pl_title in work:
            if tid in seen:
                continue
            seen.add(tid)
            unique_work.append((tid, origin))

        total = len(unique_work)
        found = total
        added_songs = 0
        added_tracks = 0
        skipped = 0
        error_count = 0
        new_song_ids: list[int] = []
        errors: list[str] = []

        if total == 0:
            message = "No tracks found."
        else:
            report(0, total, f"Found {total} Deezer tracks; fetching details…")
        for index, (track_id, origin) in enumerate(unique_work, start=1):
            try:
                info = collector.deezer.track(track_id, refresh=refresh)
                if not info["title"] or not info["artist"]:
                    skipped += 1
                else:
                    result, song = ingest_deezer_track(
                        session,
                        info,
                        scope=scope,
                        genres=genres,
                        discovered_via=origin,
                    )
                    if result == "added_song":
                        added_songs += 1
                        new_song_ids.append(song.id)
                    elif result == "added_track":
                        added_tracks += 1
                    else:
                        skipped += 1
                    run.found_count = found
                    run.added_songs = added_songs
                    run.added_tracks = added_tracks
                    run.skipped_count = skipped
                    run.error_count = error_count
                    session.commit()
            except NotFoundError as exc:
                error_count += 1
                errors.append(f"{track_id}: {exc}")
            except ProviderError as exc:
                error_count += 1
                errors.append(f"{track_id}: {exc}")
            except Exception as exc:  # noqa: BLE001 - keep batch resilient
                session.rollback()
                error_count += 1
                errors.append(f"{track_id}: {exc}")
                # restore run object after rollback
                run = session.get(DiscoveryRun, run.id)  # type: ignore[assignment]
                if run is None:
                    raise
            report(
                index,
                total,
                f"[{index}/{total}] {track_id}: added {added_songs} songs, "
                f"{added_tracks} tracks, {skipped} skipped",
            )

        run.finished_at = utcnow()
        run.found_count = found
        run.added_songs = added_songs
        run.added_tracks = added_tracks
        run.skipped_count = skipped
        run.error_count = error_count
        run.status = "done"
        summary_parts = [
            f"found {found}",
            f"new songs {added_songs}",
            f"extra tracks {added_tracks}",
            f"skipped {skipped}",
        ]
        if error_count:
            summary_parts.append(f"errors {error_count}")
        run.message = "; ".join(summary_parts)
        if errors:
            run.message += " — " + " | ".join(errors[:5])
        session.commit()
        return {
            "run_id": run.id,
            "mode": mode,
            "found": found,
            "added_songs": added_songs,
            "added_tracks": added_tracks,
            "skipped": skipped,
            "errors": error_count,
            "error_messages": errors,
            "new_song_ids": new_song_ids,
            "message": run.message,
        }
    except Exception as exc:
        run = session.get(DiscoveryRun, run.id)
        if run is not None:
            run.status = "error"
            run.finished_at = utcnow()
            run.message = str(exc)
            session.commit()
        raise


def import_legacy(
    session: Session,
    source_path: str | Path,
    *,
    scope: str = "hu",
    genres: Iterable[str] = (),
    default_source_playlist: str = "legacy",
) -> dict[str, int]:
    seed_genres(session)
    path = Path(source_path)
    if not path.exists():
        raise FileNotFoundError(path)
    if path.suffix.lower() in {".yaml", ".yml"}:
        import yaml

        items = yaml.safe_load(path.read_text(encoding="utf-8")) or []
    else:
        items = json.loads(path.read_text(encoding="utf-8"))
    added_songs = 0
    added_tracks = 0
    skipped = 0
    for item in items:
        deezer_id = item.get("deezer_id") or item.get("id")
        if not deezer_id:
            skipped += 1
            continue
        external_id = str(deezer_id)
        existing_track = session.scalar(
            select(ExternalTrack).where(
                ExternalTrack.provider == "deezer", ExternalTrack.external_id == external_id
            )
        )
        if existing_track is not None:
            skipped += 1
            continue
        title = str(item.get("title") or "").strip()
        artist = str(item.get("artist") or "").strip()
        if not title or not artist:
            skipped += 1
            continue
        release_date = str(item.get("release_date") or "")
        if not release_date and item.get("year"):
            release_date = str(item["year"])
        hint_year = year_from_date(release_date)
        playlist = str(item.get("source_playlist") or default_source_playlist)
        origin = f"legacy:{playlist}"
        duplicate = _find_duplicate_song(session, title, artist, None)
        if duplicate is not None:
            session.add(
                ExternalTrack(
                    song_id=duplicate.id,
                    provider="deezer",
                    external_id=external_id,
                    title=title,
                    artist=artist,
                    album=item.get("album"),
                    release_date=release_date or None,
                    preview_url=None,
                    is_preferred=False,
                    discovered_via=origin,
                    raw={"legacy": True, "release_date": item.get("release_date")},
                )
            )
            session.flush()
            added_tracks += 1
            continue
        song = Song(
            title=title,
            artist=artist,
            year=hint_year,
            year_date=release_date or None,
            year_precision=precision_from_date(release_date),
            year_status="unverified",
            scope=scope,
            active=True,
            genres=_get_genres(session, genres),
        )
        session.add(song)
        session.flush()
        session.add(
            ExternalTrack(
                song_id=song.id,
                provider="deezer",
                external_id=external_id,
                title=title,
                artist=artist,
                album=item.get("album"),
                release_date=release_date or None,
                preview_url=None,
                is_preferred=True,
                discovered_via=origin,
                raw={"legacy": True, "release_date": item.get("release_date")},
            )
        )
        session.flush()
        upsert_evidence(
            session,
            song.id,
            source="deezer_hint",
            external_id=external_id,
            proposed_year=hint_year,
            proposed_date=release_date or None,
            detail="Legacy prototype hint; never gameplay truth",
        )
        added_songs += 1
    session.commit()
    return {"added_songs": added_songs, "added_tracks": added_tracks, "skipped": skipped}


# ---------------------------------------------------------------------------
# Enrichment / verification


def _refresh_track_from_deezer(session: Session, collector: Collector, track: ExternalTrack, *, refresh: bool) -> str | None:
    if track.provider != "deezer":
        return None
    try:
        info = collector.deezer.track(track.external_id, refresh=refresh)
    except ProviderError as exc:
        return f"Deezer refresh failed: {exc}"
    track.title = info["title"] or track.title
    track.artist = info["artist"] or track.artist
    track.album = info.get("album") or track.album
    track.release_date = info.get("release_date") or track.release_date
    track.duration_ms = info.get("duration_ms") or track.duration_ms
    track.bpm = info.get("bpm") or track.bpm
    track.preview_url = info.get("preview_url") or track.preview_url
    track.raw = info.get("raw") or track.raw
    session.flush()
    upsert_evidence(
        session,
        track.song_id,
        source="deezer_hint",
        external_id=track.external_id,
        proposed_year=year_from_date(track.release_date),
        proposed_date=track.release_date,
        detail="Deezer release date hint; never gameplay truth",
    )
    return None


def _discogs_year_matches(
    lookup: Any, mb_year: int
) -> bool | None:
    """True when every Discogs year matches, False on a conflict, None if unknown."""
    years = set()
    if getattr(lookup, "year", None):
        years.add(int(lookup.year))
    date_str = lookup.year_date() if hasattr(lookup, "year_date") else None
    if date_str:
        parsed = year_from_date(date_str)
        if parsed:
            years.add(parsed)
    if not years:
        return None
    return years == {int(mb_year)}


def _add_discogs_year_evidence(
    session: Session,
    song: Song,
    *,
    title: str,
    artist: str,
    mb_year: int,
    warnings: list[str],
) -> None:
    """Cross-check a verified year against the Discogs release (optional).

    The Discogs release only *supports* or *challenges* the MusicBrainz year: a
    matching year adds a ``discogs`` evidence row (the song becomes
    ``corroborated``), a different year flags it ``disputed`` for a human. It never
    sets a year on its own.
    """
    try:
        from . import discogs as discogs_module

        if not discogs_module.has_token():
            return
        lookup = discogs_module.find(
            title, artist, year_hint=mb_year, fetch_details=False
        )
    except Exception as exc:  # noqa: BLE001 - optional helper
        warnings.append(f"Discogs cross-check failed: {exc}")
        return
    if lookup is None:
        return
    matches = _discogs_year_matches(lookup, mb_year)
    if matches is None:
        return
    date_value = lookup.year_date()
    release_url = (
        f"https://www.discogs.com/release/{lookup.release_id}" if lookup.release_id else None
    )
    if matches:
        upsert_evidence(
            session,
            song.id,
            source="discogs",
            external_id=f"release:{lookup.release_id or lookup.title}:{date_value}",
            source_url=release_url,
            proposed_year=int(lookup.year or mb_year),
            proposed_date=date_value,
            detail=(
                f"Discogs release {lookup.title} ({', '.join(lookup.formats[:3])}, "
                f"{lookup.country or '?'}) dated {date_value} confirms the MusicBrainz year"
            ),
        )
    else:
        upsert_evidence(
            session,
            song.id,
            source="discogs",
            external_id=f"release:{lookup.release_id or lookup.title}:{date_value}",
            source_url=release_url,
            proposed_year=int(lookup.year or year_from_date(date_value) or mb_year),
            proposed_date=date_value,
            detail=(
                f"Discogs release {lookup.title} suggests {date_value}, "
                f"MusicBrainz says {mb_year} — review"
            ),
        )


def search_variants(title: str | None, artist: str | None) -> list[tuple[str, str]]:
    """Fallback (query title, artist) pairs for provider searches.

    Punctuation (commas, periods, colons…), bracketed extras and accents often
    differ between a chart row and the provider databases, so the plain credit
    is tried first, then the cleaned, punctuation-free, accent-free and fully
    normalized spellings.
    """
    pairs: list[tuple[str, str]] = []
    clean_title = clean_for_search(title)
    clean_artist = clean_for_search(artist)
    punct_title = strip_punctuation_for_search(title)
    punct_artist = strip_punctuation_for_search(artist)
    candidates = [
        (clean_title, clean_artist),
        (punct_title, punct_artist),
        (fold_accents_for_search(punct_title), fold_accents_for_search(punct_artist)),
        (normalize_text(title), normalize_text(artist)),
    ]
    for item_title, item_artist in candidates:
        item_title = (item_title or "").strip()
        item_artist = (item_artist or "").strip()
        if item_title and item_artist and (item_title, item_artist) not in pairs:
            pairs.append((item_title, item_artist))
    return pairs


def _lookup_best_release(
    collector: Collector,
    scored: list,
    selected,
    *,
    refresh: bool,
    warnings: list[str],
) -> tuple[object, object | None, dict | None]:
    """Look up the selected recording; if it only has compilation evidence,
    try near-tied compatible recordings and keep the earliest usable release."""
    from .normalization import normalize_text, version_tags

    selected_title = normalize_text(selected.title)
    selected_strong, _ = version_tags(selected.title)
    near = []
    for candidate in scored:
        if not candidate.passed_gates or not candidate.mbid:
            continue
        if candidate.match_score < selected.match_score - 0.05:
            continue
        if candidate.mbid != selected.mbid:
            if normalize_text(candidate.title) != selected_title:
                continue
            strong, _ = version_tags(candidate.title)
            if strong != selected_strong:
                continue
            if (
                candidate.length_ms
                and selected.length_ms
                and abs(candidate.length_ms - selected.length_ms) > 5000
            ):
                continue
        near.append(candidate)
    near.sort(key=lambda item: (item.mbid != selected.mbid, -item.match_score))

    first_result: tuple[object, object, dict] | None = None
    for index, candidate in enumerate(near[:3]):
        try:
            lookup = collector.musicbrainz.lookup_recording(candidate.mbid, refresh=refresh)
        except ProviderError as exc:
            if index == 0:
                raise
            warnings.append(f"MusicBrainz lookup failed for {candidate.mbid}: {exc}")
            continue
        release = extract_earliest_release(lookup)
        if release is None:
            continue
        if first_result is None:
            first_result = (candidate, release, lookup)
        if not release.compilation_only:
            return candidate, release, lookup
    if first_result is not None:
        return first_result
    return selected, None, None


def _enrich_song_network(
    session: Session,
    collector: Collector,
    song: Song,
    *,
    refresh: bool = False,
    cross_check_wikidata: bool = True,
    cross_check_discogs: bool = False,
) -> dict[str, Any]:
    if song.year_locked:
        return {"song_id": song.id, "skipped": "year_locked", "status": song.year_status}

    track = song.preferred_track
    if track is None:
        song.year_status = "unverified"
        song.status_note = "No external audio track"
        return {"song_id": song.id, "status": "unverified", "error": "no external track"}

    warnings: list[str] = []
    if track.provider == "deezer" and (track.preview_url is None or refresh):
        warning = _refresh_track_from_deezer(session, collector, track, refresh=refresh)
        if warning:
            warnings.append(warning)

    # Always keep the Deezer hint evidence fresh from the preferred track.
    hint_date = track.release_date
    hint_year = year_from_date(hint_date)
    upsert_evidence(
        session,
        song.id,
        source="deezer_hint",
        external_id=track.external_id,
        proposed_year=hint_year,
        proposed_date=hint_date,
        detail="Deezer release date hint; never gameplay truth",
    )

    isrc = (track.raw or {}).get("isrc") if isinstance(track.raw, dict) else None
    recordings: list[dict] = []
    seen_mbids: set[str] = set()

    def _add(records: list[dict]) -> None:
        for record in records:
            mbid = str(record.get("id") or "")
            if mbid and mbid not in seen_mbids:
                seen_mbids.add(mbid)
                recordings.append(record)

    # Prefer exhaustive ISRC lookup when Deezer provides one: same ISRC is the
    # strongest identity alias and avoids ambiguous same-title recordings.
    if isrc:
        try:
            _add(collector.musicbrainz.search_by_isrc(str(isrc), limit=10, refresh=refresh))
        except ProviderError as exc:
            warnings.append(f"MusicBrainz ISRC search failed: {exc}")

    scored = rank_candidates(track.title, track.artist, track.duration_ms, recordings)
    has_eligible = any(item.passed_gates for item in scored)
    if not has_eligible:
        # Fall back to title/artist search when ISRC lookup found no confident
        # match: quoted fields first, then the plain (search-friendly) text and
        # a fully normalized spelling variant.
        variants: list[tuple[str, str]] = []
        for variant_title, variant_artist in search_variants(track.title, track.artist):
            if (variant_title, variant_artist) not in variants:
                variants.append((variant_title, variant_artist))
        for variant_title, variant_artist in variants:
            try:
                fallback = collector.musicbrainz.search_recordings(
                    variant_title, variant_artist, limit=15, refresh=refresh
                )
            except ProviderError as exc:
                warnings.append(f"MusicBrainz search failed: {exc}")
                fallback = []
            if not fallback:
                continue
            recordings = []
            seen_mbids = set()
            _add(fallback)
            scored = rank_candidates(track.title, track.artist, track.duration_ms, recordings)
            if any(item.passed_gates for item in scored):
                break

    selected, ambiguous = select_candidate(scored)
    top = selected or (scored[0] if scored else None)

    # Replace only automatic evidence; keep hints and manual audit rows.
    for old in _load_evidence(session, song.id):
        if old.source in AUTO_EVIDENCE_SOURCES:
            session.delete(old)
    session.flush()

    if ambiguous and selected is not None:
        runner_up = next(
            (item for item in scored if item.passed_gates and item.mbid != selected.mbid), None
        )
        song.mb_recording_id = None
        song.mb_release_group_id = None
        song.wikidata_qid = None
        upsert_evidence(
            session,
            song.id,
            source="musicbrainz",
            external_id="ambiguous",
            proposed_year=None,
            match_score=selected.match_score,
            detail=(
                f"Ambiguous MusicBrainz match: {selected.mbid} {selected.title!r} "
                f"({selected.match_score:.3f}) vs "
                f"{runner_up.mbid if runner_up else '?'} "
                f"{runner_up.title if runner_up else '?'}"
            ),
        )
        recompute_song_status(session, song)
        session.flush()
        return {
            "song_id": song.id,
            "status": song.year_status,
            "note": song.status_note,
            "warnings": warnings,
        }

    if selected is None:
        song.mb_recording_id = None
        song.mb_release_group_id = None
        song.wikidata_qid = None
        if top is not None and top.reject_reason:
            detail = f"Best candidate rejected: {top.title!r} by {', '.join(top.artists)} — {top.reject_reason}"
        else:
            detail = "No MusicBrainz search results"
        upsert_evidence(
            session,
            song.id,
            source="musicbrainz",
            external_id="no-match",
            proposed_year=None,
            match_score=top.match_score if top else None,
            detail=detail,
        )
        recompute_song_status(session, song)
        session.flush()
        return {
            "song_id": song.id,
            "status": song.year_status,
            "note": song.status_note,
            "warnings": warnings,
        }

    selected, release, lookup = _lookup_best_release(
        collector, scored, selected, refresh=refresh, warnings=warnings
    )
    if release is None:
        song.mb_recording_id = None
        song.mb_release_group_id = None
        song.wikidata_qid = None
        upsert_evidence(
            session,
            song.id,
            source="musicbrainz",
            external_id="no-date",
            proposed_year=None,
            match_score=selected.match_score,
            detail=f"Matched MB recording {selected.mbid} ({selected.title!r}) but no usable official release date",
        )
        recompute_song_status(session, song)
        session.flush()
        return {
            "song_id": song.id,
            "status": song.year_status,
            "note": song.status_note,
            "warnings": warnings,
        }

    song.mb_recording_id = selected.mbid
    song.mb_release_group_id = release.release_group_id
    detail = (
        f"MB recording {selected.mbid} ({selected.title!r}); "
        f"release group {release.release_group_id or '—'} "
        f"({release.primary_type or '?'}"
        f"{', ' + '/'.join(release.secondary_types) if release.secondary_types else ''}); "
        f"date source: {release.date_source}; match {selected.match_score:.3f}"
    )
    if release.compilation_only:
        detail += "; only compilation evidence"
    upsert_evidence(
        session,
        song.id,
        source="musicbrainz",
        external_id=selected.mbid,
        source_url=f"https://musicbrainz.org/recording/{selected.mbid}",
        proposed_year=release.year,
        proposed_date=release.date,
        match_score=selected.match_score,
        detail=detail,
    )
    if cross_check_discogs:
        _add_discogs_year_evidence(
            session,
            song,
            title=track.title,
            artist=track.artist,
            mb_year=release.year,
            warnings=warnings,
        )
    recompute_song_status(session, song)

    if cross_check_wikidata:
        try:
            dates = collector.wikidata.dates_for_mbids(
                selected.mbid, release.release_group_id, refresh=refresh
            )
        except ProviderError as exc:
            warnings.append(f"Wikidata cross-check unavailable: {exc}")
            dates = []
        for wd_date in dates:
            upsert_evidence(
                session,
                song.id,
                source="wikidata",
                external_id=f"{wd_date.qid}@{wd_date.date}",
                source_url=wd_date.url,
                proposed_year=wd_date.year,
                proposed_date=wd_date.date,
                detail=f"Wikidata {wd_date.qid} publication date (P577) linked by MusicBrainz ID",
            )
        if dates:
            recompute_song_status(session, song)

    session.flush()
    return {
        "song_id": song.id,
        "status": song.year_status,
        "year": song.year,
        "mb_recording_id": song.mb_recording_id,
        "wikidata_qid": song.wikidata_qid,
        "note": song.status_note,
        "warnings": warnings,
    }


def enrich_song(
    session: Session,
    collector: Collector,
    song: Song,
    *,
    refresh: bool = False,
    cross_check_wikidata: bool = True,
    cross_check_discogs: bool | None = None,
) -> dict[str, Any]:
    """Enrich a song, reusing the shared global song database before network I/O.

    The first database to check a song performs the MusicBrainz / Wikidata /
    Discogs lookup and stores the result globally. Other databases containing the
    same song then apply that cached result without repeating provider requests.
    ``refresh=True`` deliberately bypasses the cache. ``cross_check_discogs=None``
    follows the setting ``discogs_crosscheck`` (on by default; skipped when no
    Discogs token is configured).
    """
    if song.year_locked:
        return {"song_id": song.id, "skipped": "year_locked", "status": song.year_status}

    from .. import global_store

    track = song.preferred_track
    raw = track.raw if track is not None and isinstance(track.raw, dict) else {}
    record = global_store.lookup(
        title=song.title,
        artist=song.artist,
        deezer_id=track.external_id if track is not None and track.provider == "deezer" else None,
        isrc=raw.get("isrc"),
        mb_recording_id=song.mb_recording_id,
    )
    applied: dict[str, Any] | None = None
    if record is not None:
        applied = global_store.apply_record_to_song(session, song, record)
        if record.get("enriched_at") and not refresh:
            return {
                "song_id": song.id,
                "status": song.year_status,
                "year": song.year,
                "mb_recording_id": song.mb_recording_id,
                "wikidata_qid": song.wikidata_qid,
                "note": song.status_note,
                "warnings": [],
                "global_cache": True,
                "global_cache_applied": applied,
            }

    if song.preferred_track is None:
        return {
            "song_id": song.id,
            "status": "unverified",
            "error": "no external track",
            "note": "No external audio track",
            "warnings": [],
            "global_cache": record.get("enriched_at") is not None if record else False,
        }

    if cross_check_discogs is None:
        cross_check_discogs = bool(get_settings().discogs_crosscheck)
    result = _enrich_song_network(
        session,
        collector,
        song,
        refresh=refresh,
        cross_check_wikidata=cross_check_wikidata,
        cross_check_discogs=cross_check_discogs,
    )
    if not result.get("skipped"):
        global_store.record_song(
            session,
            song,
            checked=song.preferred_track is not None,
        )
        # Keep the global cache result comparable across databases.
        updated = global_store.lookup(
            title=song.title,
            artist=song.artist,
            deezer_id=(
                song.preferred_track.external_id
                if song.preferred_track is not None
                and song.preferred_track.provider == "deezer"
                else None
            ),
            mb_recording_id=song.mb_recording_id,
        )
        if updated is not None:
            global_store.apply_record_to_song(session, song, updated)
    return result


# ---------------------------------------------------------------------------
# Manual curation


def update_song(
    session: Session,
    song_id: int,
    payload: dict[str, Any],
    *,
    actor: str = "web",
    note: str | None = None,
) -> Song:
    song = session.get(Song, song_id)
    if song is None:
        raise KeyError(f"Song {song_id} not found")
    before = _song_snapshot(song)

    manual_year_change = (
        ("year" in payload and payload["year"] != song.year)
        or ("year_status" in payload and payload["year_status"] != song.year_status)
    )
    manual_lock = bool(payload.get("year_locked")) if "year_locked" in payload else False

    if "title" in payload and payload["title"] is not None:
        title = str(payload["title"]).strip()
        if not title:
            raise ValueError("Title cannot be empty")
        song.title = title
    if "artist" in payload and payload["artist"] is not None:
        artist = str(payload["artist"]).strip()
        if not artist:
            raise ValueError("Artist cannot be empty")
        song.artist = artist
    if "scope" in payload and payload["scope"] is not None:
        if payload["scope"] not in SCOPES:
            raise ValueError(f"Invalid scope: {payload['scope']}")
        song.scope = payload["scope"]
    if "active" in payload:
        song.active = bool(payload["active"])
    if "status_note" in payload:
        song.status_note = (str(payload["status_note"]).strip() or None) if payload["status_note"] else None
    if "genres" in payload and payload["genres"] is not None:
        song.genres = _get_genres(session, payload["genres"])
    if payload.get("genres_add") or payload.get("genres_remove"):
        merged = {genre.slug for genre in song.genres}
        merged.update(payload.get("genres_add") or [])
        merged.difference_update(payload.get("genres_remove") or [])
        song.genres = _get_genres(session, sorted(merged))

    if "year" in payload:
        year_value = payload["year"]
        if year_value in (None, ""):
            if manual_year_change:
                song.year = None
                song.year_date = None
                song.year_precision = None
        else:
            year_int = int(year_value)
            if not (1000 <= year_int <= 2100):
                raise ValueError("Year must be between 1000 and 2100")
            source_date = payload.get("year_date")
            source_date = str(source_date).strip() if source_date not in (None, "") else None
            if source_date is not None and not re.match(r"^\d{4}(-\d{2}(-\d{2})?)?$", source_date):
                raise ValueError("Date must be YYYY, YYYY-MM or YYYY-MM-DD")
            if year_int != song.year or (source_date and source_date != song.year_date):
                song.year = year_int
                song.year_date = source_date or str(year_int)
                song.year_precision = precision_from_date(song.year_date) or "year"

    if "year_status" in payload and payload["year_status"] is not None:
        status = str(payload["year_status"])
        if status not in YEAR_STATUSES:
            raise ValueError(f"Invalid status: {status}")
        if status != song.year_status:
            song.year_status = status
            if status in PLAYABLE_STATUSES and song.year is None:
                raise ValueError("A year is required for verified/corroborated status")

    if manual_year_change or manual_lock:
        song.year_locked = True
        auto_note = note or payload.get("note") or "Manual edit in collection console"
        manual_external_id = f"manual-{int(datetime.utcnow().timestamp() * 1000)}"
        source_url = payload.get("source_url") or None
        upsert_evidence(
            session,
            song.id,
            source="manual",
            external_id=manual_external_id,
            source_url=source_url,
            proposed_year=song.year,
            proposed_date=song.year_date,
            detail=auto_note,
        )
        # A reviewer-cited second source (e.g. a Wikipedia page or a book) is
        # kept as its own, named evidence row: the manual lock is the authority,
        # the row documents where the reviewer checked it.
        second_source = str(payload.get("second_source") or "").strip()
        if second_source:
            source_detail = str(payload.get("second_source_detail") or "").strip()
            upsert_evidence(
                session,
                song.id,
                source=f"second:{second_source}"[:32],
                external_id=f"second-{manual_external_id}",
                source_url=source_url,
                proposed_year=song.year,
                proposed_date=song.year_date,
                detail=(
                    f"Second source ({second_source}) cited by the reviewer"
                    + (f": {source_detail}" if source_detail else "")
                ),
            )
        # upsert_evidence sets fetched_at/created_at etc. and flushes
        if not song.status_note:
            song.status_note = auto_note

    session.flush()
    add_audit(
        session,
        actor=actor,
        action="update_song",
        song_id=song.id,
        before=before,
        after=_song_snapshot(song),
        note=note or payload.get("note"),
    )
    session.flush()
    return song


def bulk_update_songs(
    session: Session,
    song_ids: list[int],
    payload: dict[str, Any],
    *,
    actor: str = "web",
    note: str | None = None,
) -> list[int]:
    updated: list[int] = []
    for song_id in song_ids:
        song = session.get(Song, song_id)
        if song is None:
            continue
        update_song(session, song_id, payload, actor=actor, note=note)
        updated.append(song.id)
    return updated


def unlock_song(session: Session, song_id: int, *, actor: str = "web", note: str | None = None) -> Song:
    song = session.get(Song, song_id)
    if song is None:
        raise KeyError(f"Song {song_id} not found")
    before = _song_snapshot(song)
    song.year_locked = False
    recompute_song_status(session, song)
    session.flush()
    add_audit(
        session,
        actor=actor,
        action="unlock_year",
        song_id=song.id,
        before=before,
        after=_song_snapshot(song),
        note=note or "Year lock cleared; re-resolved from evidence",
    )
    session.flush()
    return song


def refresh_preview(session: Session, collector: Collector, song_id: int) -> str | None:
    song = session.get(Song, song_id)
    if song is None:
        raise KeyError(f"Song {song_id} not found")
    track = song.preferred_track
    if track is None or track.provider != "deezer":
        raise ValueError("No Deezer preview track for this song")
    # Never serve a cached payload: the stored preview URL expired, and the
    # cached track detail would simply carry the same dead link.
    try:
        info = collector.deezer.track(
            track.external_id, refresh=True, fresh_preview=True
        )
    except TypeError:
        # Lightweight clients/tests without the fresh_preview parameter.
        info = collector.deezer.track(track.external_id, refresh=True)
    track.preview_url = info.get("preview_url")
    track.release_date = info.get("release_date") or track.release_date
    track.album = info.get("album") or track.album
    track.duration_ms = info.get("duration_ms") or track.duration_ms
    track.raw = info.get("raw") or track.raw
    track.preview_ok = None
    track.preview_checked_at = None
    session.flush()
    return track.preview_url


def check_audio(session: Session, collector: Collector, song_id: int) -> tuple[bool, str | None]:
    song = session.get(Song, song_id)
    if song is None:
        raise KeyError(f"Song {song_id} not found")
    track = song.preferred_track
    if track is None:
        return False, "No preview URL"
    if not track.preview_url:
        # Track payloads without a cached preview: ask Deezer once more.
        try:
            info = collector.deezer.track(track.external_id, fresh_preview=True)
        except TypeError:
            info = collector.deezer.track(track.external_id, refresh=True)
        if info.get("preview_url"):
            track.preview_url = info.get("preview_url")
            track.preview_ok = None
            session.flush()
    if not track.preview_url:
        return False, "No preview URL"
    ok, detail = collector.audio.check_audio(track.preview_url)
    if not ok:
        # The stored signed URL most likely expired; re-fetch it once so the
        # reported state and the playable URL agree.
        try:
            info = collector.deezer.track(track.external_id, refresh=True, fresh_preview=True)
        except Exception:  # noqa: BLE001 - keep the original check result
            info = None
        if info and info.get("preview_url") and info.get("preview_url") != track.preview_url:
            track.preview_url = info.get("preview_url")
            ok, detail = collector.audio.check_audio(track.preview_url)
    track.preview_ok = ok
    track.preview_checked_at = utcnow()
    session.flush()
    if ok and track.provider == "deezer":
        # Keep the global cache's Deezer metadata in step with the refreshed
        # preview URL so other databases do not reuse a stale link.
        from .. import global_store

        global_store.record_song(session, song)
    return ok, detail


# ---------------------------------------------------------------------------
# Export / reporting


def export_songs_csv(session: Session) -> str:
    songs = session.scalars(select(Song).order_by(Song.id)).all()
    buffer = io.StringIO()
    writer = csv.writer(buffer)
    writer.writerow(
        [
            "id",
            "title",
            "artist",
            "year",
            "year_status",
            "year_locked",
            "scope",
            "genres",
            "active",
            "deezer_id",
            "album",
            "preview_url",
            "status_note",
            "mb_recording_id",
            "wikidata_qid",
        ]
    )
    for song in songs:
        track = song.preferred_track
        writer.writerow(
            [
                song.id,
                song.title,
                song.artist,
                song.year or "",
                song.year_status,
                "1" if song.year_locked else "0",
                song.scope,
                ";".join(sorted(genre.slug for genre in song.genres)),
                "1" if song.active else "0",
                track.external_id if track else "",
                track.album if track else "",
                track.preview_url if track else "",
                song.status_note or "",
                song.mb_recording_id or "",
                song.wikidata_qid or "",
            ]
        )
    return buffer.getvalue()


def catalog_counts(session: Session) -> dict[str, int]:
    total = session.scalar(select(func.count(Song.id))) or 0
    counts = {"total": int(total)}
    for status in YEAR_STATUSES:
        counts[status] = int(
            session.scalar(select(func.count(Song.id)).where(Song.year_status == status)) or 0
        )
    counts["playable"] = int(
        session.scalar(
            select(func.count(Song.id)).where(
                Song.active.is_(True),
                Song.year_status.in_(PLAYABLE_STATUSES),
                Song.year.is_not(None),
            )
        )
        or 0
    )
    for scope in SCOPES:
        counts[f"scope_{scope}"] = int(
            session.scalar(select(func.count(Song.id)).where(Song.scope == scope)) or 0
        )
    counts["locked"] = int(
        session.scalar(select(func.count(Song.id)).where(Song.year_locked.is_(True))) or 0
    )
    counts["chart_entries"] = int(
        session.scalar(select(func.count(ChartEntry.id))) or 0
    )
    counts["songs_with_charts"] = int(
        session.scalar(select(func.count(func.distinct(ChartEntry.song_id)))) or 0
    )
    return counts
