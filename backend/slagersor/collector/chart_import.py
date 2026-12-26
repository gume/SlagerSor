"""Import scraped chart rows into the catalog through the existing pipeline."""

from __future__ import annotations

from typing import Any, Iterable

from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from .. import global_store
from ..models import ChartEntry, ExternalTrack, Song, utcnow
from . import service
from .charts import ChartRow, ProgressFn
from .normalization import (
    artist_similarity,
    has_reject_marker,
    title_similarity,
    versions_compatible,
)

DEFAULT_CHART_GENRES = ("pop",)


def _deezer_match_score(row: ChartRow, info: dict[str, Any]) -> float | None:
    candidate_title = str(info.get("title") or "").strip()
    candidate_artist = str(info.get("artist") or "").strip()
    if not candidate_title or not candidate_artist:
        return None
    if has_reject_marker(row.title, candidate_title, row.artist, candidate_artist):
        return None
    compatible, soft_mismatch = versions_compatible(row.title, candidate_title)
    if not compatible:
        return None
    title_sim = title_similarity(row.title, candidate_title)
    artist_sim = artist_similarity(row.artist, [candidate_artist])
    if title_sim >= 0.84 and artist_sim >= 0.65:
        pass
    elif title_sim >= 0.95 and artist_sim >= 0.50:
        pass
    else:
        return None
    score = 0.62 * title_sim + 0.38 * artist_sim
    if soft_mismatch:
        score -= 0.05
    return round(score, 4)


def find_deezer_match(
    collector: Any,
    row: ChartRow,
    *,
    refresh: bool = False,
    limit: int = 8,
) -> tuple[dict[str, Any] | None, str | None]:
    """Search Deezer for a chart row and return (track_info, warning)."""
    query = f"{row.artist} {row.title}".strip()
    try:
        stubs = collector.deezer.search_tracks(query, limit=limit)
    except Exception as exc:  # noqa: BLE001 - report and keep importing
        return None, f"Deezer search failed for {row.artist} — {row.title}: {exc}"

    best: tuple[float, dict[str, Any]] | None = None
    seen: set[str] = set()

    def candidate_ids(stubs: Any) -> list[tuple[str, dict[str, Any]]]:
        items: list[tuple[str, dict[str, Any]]] = []
        for stub in stubs or []:
            if not isinstance(stub, dict):
                continue
            track_id = stub.get("id")
            if track_id is None:
                continue
            external_id = str(track_id)
            if external_id in seen:
                continue
            seen.add(external_id)
            items.append((external_id, stub))
        return items

    candidates = candidate_ids(stubs)
    prefiltered: list[tuple[float, str]] = []
    unscored = False
    for external_id, stub in candidates:
        title = stub.get("title")
        artist = stub.get("artist")
        artist_name = (
            artist.get("name") if isinstance(artist, dict) else artist if isinstance(artist, str) else None
        )
        if title and artist_name:
            prefiltered.append(
                (
                    _deezer_match_score(
                        row, {"title": str(title), "artist": str(artist_name)}
                    )
                    or 0.0,
                    external_id,
                )
            )
        else:
            # Minimal stubs (some API responses/tests) lack title/artist until
            # fetched, so keep the full-detail scoring path for them.
            unscored = True
            break

    if not unscored:
        # Deezer search results already carry title/artist/duration. Score
        # them first and only fetch the best candidate's full track metadata
        # (preview, ISRC, release date) instead of calling /track for every
        # search hit.
        prefiltered = [item for item in prefiltered if item[0] > 0.0]
        prefiltered.sort(key=lambda item: item[0], reverse=True)
        for _, external_id in prefiltered:
            try:
                info = collector.deezer.track(external_id, refresh=refresh)
            except Exception:  # noqa: BLE001 - try other search results
                continue
            score = _deezer_match_score(row, info)
            if score is None:
                continue
            if best is None or score > best[0]:
                best = (score, info)
                break

    if best is None and unscored:
        for external_id, _stub in candidates:
            try:
                info = collector.deezer.track(external_id, refresh=refresh)
            except Exception:  # noqa: BLE001 - try other search results
                continue
            score = _deezer_match_score(row, info)
            if score is None:
                continue
            if best is None or score > best[0]:
                best = (score, info)
    if best is None:
        return None, None
    return best[1], None


def _ensure_genres(session: Session, song: Song, slugs: Iterable[str]) -> None:
    wanted = [slug for slug in dict.fromkeys(slugs) if slug]
    if not wanted:
        return
    existing = {genre.slug for genre in song.genres}
    genres = [genre for genre in service._get_genres(session, wanted) if genre.slug not in existing]
    for genre in genres:
        song.genres.append(genre)


def _attach_deezer_track(
    session: Session,
    song: Song,
    info: dict[str, Any],
    *,
    discovered_via: str,
    scope: str,
    genres: Iterable[str],
) -> str:
    """Attach a matched Deezer track to an existing placeholder song."""
    external_id = str(info["deezer_id"])
    existing_track = session.scalar(
        select(ExternalTrack).where(
            ExternalTrack.provider == "deezer",
            ExternalTrack.external_id == external_id,
        )
    )
    if existing_track is not None:
        if existing_track.song_id != song.id:
            # The Deezer track already lives on another catalog song. That song
            # becomes the owner of this chart entry; placeholder stays untouched.
            return "existing_other"
        return "skipped"

    has_track = bool(song.external_tracks)
    track = ExternalTrack(
        song_id=song.id,
        provider="deezer",
        external_id=external_id,
        title=info["title"],
        artist=info["artist"],
        album=info.get("album"),
        release_date=info.get("release_date"),
        duration_ms=info.get("duration_ms"),
        bpm=info.get("bpm"),
        preview_url=info.get("preview_url"),
        is_preferred=not has_track,
        discovered_via=discovered_via,
        raw=info.get("raw"),
    )
    song.external_tracks.append(track)
    if not has_track:
        # Keep the chart spelling for searchability only when very close; use
        # Deezer's canonical title/artist for playback metadata.
        song.title = info["title"]
        song.artist = info["artist"]
    if song.year is None and info.get("hint_year") is not None:
        song.year = info.get("hint_year")
        song.year_date = info.get("release_date")
        song.year_precision = service.precision_from_date(info.get("release_date"))
    _ensure_genres(session, song, genres)
    session.flush()
    service.upsert_evidence(
        session,
        song.id,
        source="deezer_hint",
        external_id=external_id,
        proposed_year=info.get("hint_year"),
        proposed_date=info.get("release_date"),
        detail="Deezer release date hint; never gameplay truth",
    )
    return "added_track"


def import_chart_rows(
    session: Session,
    collector: Any,
    rows: list[ChartRow],
    *,
    scope: str = "hu",
    genres: Iterable[str] = DEFAULT_CHART_GENRES,
    retry_missing: bool = True,
    refresh: bool = False,
    progress: ProgressFn | None = None,
    database_name: str | None = None,
) -> dict[str, Any]:
    """Upsert chart rows and connect them to catalog songs + Deezer previews.

    Idempotent on (chart_source, external_key). Existing chart entries are
    updated in place; new songs flow through ``ingest_deezer_track`` so they
    keep the usual hint evidence and unverified status. A row whose Deezer
    match fails still creates a placeholder song + chart entry so the scrape is
    not lost; rerunning with ``retry_missing=True`` retries the Deezer match.

    Duplicate songs (same normalized artist+title, or same Deezer track) are
    merged onto one local Song. The shared global song database is consulted
    before Deezer search and every imported song is registered there so other
    databases do not repeat the same matching/enrichment work.
    """
    service.seed_genres(session)
    if scope not in service.SCOPES:
        scope = "hu"
    genre_list = [slug.strip() for slug in (genres or []) if slug and slug.strip()]
    total = len(rows)
    stats: dict[str, Any] = {
        "entries_total": total,
        "entries_created": 0,
        "entries_updated": 0,
        "songs_created": 0,
        "tracks_added": 0,
        "deezer_matched": 0,
        "global_cache_hits": 0,
        "local_duplicates_reused": 0,
        "unmatched_entries": 0,
        "warnings": [],
    }

    songs_by_key: dict[str, Song] = {}
    for candidate in session.scalars(
        select(Song).options(selectinload(Song.external_tracks)).order_by(Song.id)
    ).all():
        key = global_store.song_key(candidate.title, candidate.artist)
        if key and key != "|":
            songs_by_key.setdefault(key, candidate)

    for index, row in enumerate(rows, start=1):
        entry = session.scalar(
            select(ChartEntry).where(
                ChartEntry.chart_source == row.chart_source,
                ChartEntry.external_key == row.external_key,
            )
        )
        song: Song | None = entry.song if entry is not None else None
        created_entry = entry is None
        if created_entry:
            entry = ChartEntry(
                chart_source=row.chart_source,
                external_key=row.external_key,
                chart_name=row.chart_name,
                chart_year=row.chart_year,
                song_id=0,  # set below before flush
            )
        assert entry is not None

        row_key = global_store.song_key(row.title, row.artist)
        local_duplicate = songs_by_key.get(row_key) if row_key and row_key != "|" else None
        if song is None and local_duplicate is not None:
            song = local_duplicate
            stats["local_duplicates_reused"] += 1
        elif local_duplicate is not None and local_duplicate.id != song.id:
            # Prefer the canonical existing song and drop a duplicate placeholder
            # only when it has no chart entries or external tracks of its own.
            if not local_duplicate.chart_entries and not local_duplicate.external_tracks:
                session.delete(local_duplicate)

        has_deezer = bool(
            song is not None
            and any(track.provider == "deezer" for track in song.external_tracks)
        )
        global_record = (
            global_store.lookup(title=row.title, artist=row.artist)
            if song is None or not has_deezer or created_entry
            else None
        )
        matched_info: dict[str, Any] | None = None
        cached = False
        global_no_match = bool(
            global_record is not None
            and (not refresh)
            and global_record.get("enriched_at")
            and not global_record.get("deezer_id")
        )
        if global_record is not None and (song is None or not has_deezer or created_entry):
            cached_info = global_store.deezer_info(global_record)
            if cached_info is not None:
                cached = True
                cached_id = str(cached_info["deezer_id"])
                existing_ids = {
                    str(track.external_id)
                    for track in (song.external_tracks if song is not None else [])
                    if track.provider == "deezer"
                }
                stats["global_cache_hits"] += 1
                if cached_id not in existing_ids:
                    matched_info = cached_info
                has_deezer = True
            elif global_no_match:
                # A previous lookup already found no playable Deezer match.
                # Do not hit the provider again unless a refresh was requested.
                stats["global_cache_hits"] += 1
                has_deezer = True  # suppress the network search below

        if matched_info is None and global_no_match:
            should_match = False
        else:
            # New chart entries referencing an already-known local song still
            # look up the row's own Deezer match when the shared global DB has
            # no cached result for it. Existing/updated rows only retry when
            # their song is still missing a preview track.
            should_match = (
                matched_info is None
                and not global_no_match
                and (
                    song is None
                    or (created_entry and global_record is None)
                    or (retry_missing and not has_deezer)
                )
            )
        if should_match:
            matched_info, warning = find_deezer_match(collector, row, refresh=refresh)
            if warning:
                stats["warnings"].append(warning)

        if matched_info is not None:
            if cached:
                # Deezer preview URLs are short-lived signed links; never store
                # (or copy into another database) a link from the global cache
                # unless it is provably fresh. A missing URL is refreshed on
                # playback by the console/API.
                matched_info = dict(matched_info, preview_url=None)
            discovered_via = f"chart:{row.chart_source}:{row.chart_year}"
            if song is not None:
                existing_ids = {
                    str(track.external_id)
                    for track in song.external_tracks
                    if track.provider == "deezer"
                }
                if str(matched_info.get("deezer_id")) in existing_ids:
                    stats["deezer_matched"] += 1
                else:
                    attach_result = _attach_deezer_track(
                        session,
                        song,
                        matched_info,
                        discovered_via=discovered_via,
                        scope=scope,
                        genres=genre_list,
                    )
                    if attach_result == "existing_other":
                        existing_track = session.scalar(
                            select(ExternalTrack).where(
                                ExternalTrack.provider == "deezer",
                                ExternalTrack.external_id == str(matched_info["deezer_id"]),
                            )
                        )
                        if existing_track is not None:
                            song = existing_track.song
                            stats["deezer_matched"] += 1
                    elif attach_result == "added_track":
                        stats["deezer_matched"] += 1
                        stats["tracks_added"] += 1
            else:
                result, matched_song = service.ingest_deezer_track(
                    session,
                    matched_info,
                    scope=scope,
                    genres=genre_list,
                    discovered_via=discovered_via,
                )
                song = matched_song
                stats["deezer_matched"] += 1
                if result == "added_song":
                    stats["songs_created"] += 1
                elif result == "added_track":
                    stats["tracks_added"] += 1
            # else: existing song with the same Deezer track; nothing to add

        if global_record is not None and song is not None:
            applied = global_store.apply_record_to_song(session, song, global_record)
            if applied.get("track_added"):
                stats["tracks_added"] += 1

        if song is None:
            # No Deezer match (or retry skipped): keep a placeholder so the
            # chart entry is not lost. It stays unverified and non-playable.
            song = Song(
                title=row.title,
                artist=row.artist,
                year=None,
                year_date=None,
                year_precision=None,
                year_status="unverified",
                year_locked=False,
                scope=scope,
                active=True,
                genres=service._get_genres(session, genre_list),
            )
            session.add(song)
            session.flush()
            stats["songs_created"] += 1

        if not any(track.provider == "deezer" for track in song.external_tracks):
            stats["unmatched_entries"] += 1

        entry.song_id = song.id
        entry.chart_name = row.chart_name
        entry.chart_year = row.chart_year
        entry.category = row.category
        # The rank column only holds a real chart position (year-end lists);
        # order-only lists (e.g. weeks at #1) keep their place in ``raw``.
        entry.rank = row.chart_rank
        entry.placement_label = (
            f"{row.chart_rank}." if row.chart_rank is not None else row.placement_label
        )
        entry.raw = {
            "list_position": row.rank,
            **(row.raw or {}),
        }
        entry.weeks_on_chart = row.weeks_on_chart
        entry.peak_rank = row.peak_rank
        entry.source_url = row.source_url
        if entry.raw == {}:
            entry.raw = None
        entry.updated_at = utcnow()
        if created_entry:
            session.add(entry)
            stats["entries_created"] += 1
        else:
            stats["entries_updated"] += 1
        session.flush()

        for key in {
            row_key,
            global_store.song_key(song.title, song.artist),
        }:
            if key and key != "|":
                songs_by_key.setdefault(key, song)
        global_store.record_song(
            session,
            song,
            database=database_name,
            chart_source=row.chart_source,
            chart_year=row.chart_year,
            checked=False,
        )

        if progress:
            progress(
                index,
                total,
                f"[{index}/{total}] {row.chart_year} {row.artist} — {row.title}",
            )

    if stats["entries_created"]:
        service.add_audit(
            session,
            actor="scraper",
            action="chart_import",
            note=(
                f"Imported {stats['entries_created']} chart rows "
                f"({stats['entries_updated']} updated), "
                f"{stats['songs_created']} new songs, "
                f"{stats['deezer_matched']} Deezer matches, "
                f"{stats['global_cache_hits']} global cache hits"
            ),
        )
        session.flush()
    stats["message"] = (
        f"Chart import: {stats['entries_created']} new / "
        f"{stats['entries_updated']} updated entries, "
        f"{stats['songs_created']} new songs, "
        f"{stats['deezer_matched']} Deezer matches"
        + (
            f", {stats['global_cache_hits']} global cache hits"
            if stats["global_cache_hits"]
            else ""
        )
        + (
            f", {stats['local_duplicates_reused']} local duplicates reused"
            if stats["local_duplicates_reused"]
            else ""
        )
        + (f", {len(stats['warnings'])} warnings" if stats["warnings"] else "")
    )
    return stats
