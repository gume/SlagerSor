"""Import scraped chart rows into the catalog through the existing pipeline."""

from __future__ import annotations

import re
from typing import Any, Iterable

from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from .. import global_store
from ..models import ChartEntry, ExternalTrack, Song, utcnow
from . import service
from .charts import ChartRow, ProgressFn
from .normalization import (
    artist_similarity,
    clean_for_search,
    fold_accents_for_search,
    has_reject_marker,
    normalize_text,
    strip_leading_article,
    strip_punctuation_for_search,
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


# Deezer search hit scores below this are not considered a song match.
MATCH_FLOOR = 0.55
PREVIEW_MISSING_PENALTY = 0.25


def _search_queries(row: ChartRow) -> list[tuple[str, str, str]]:
    """Successive (query, kind, label) search strings for one chart row.

    All three rounds are plain text searches because Deezer ignores quoted
    field filters in practice:
    1. full credits as written (``A & B feat. C``) with light cleanup;
    2. cleaned credits (brackets/!?/typographic apostrophes removed);
    3. loose: title-only and ``clean_artist clean_title`` (leading ``The``
       dropped), which helps when the chart credit is far from Deezer's.
    """
    clean_artist = clean_for_search(row.artist)
    clean_title = clean_for_search(row.title)
    punct_artist = strip_punctuation_for_search(row.artist)
    punct_title = strip_punctuation_for_search(row.title)
    folded_artist = fold_accents_for_search(punct_artist)
    folded_title = fold_accents_for_search(punct_title)
    normalized = normalize_text(f"{row.artist} {row.title}")
    loose_artist = strip_leading_article(punct_artist)
    loose_title = strip_leading_article(punct_title)
    queries: list[tuple[str, str, str]] = []

    def add(query: str, kind: str, label: str) -> None:
        query = re.sub(r"\s+", " ", query or "").strip()
        if query and all(existing[0].casefold() != query.casefold() for existing in queries):
            queries.append((query, kind, label))

    add(f"{row.artist} {row.title}", "full", "full credit")
    add(f"{clean_artist} {clean_title}", "clean", "cleaned credit")
    add(f"{punct_artist} {punct_title}", "punctuation", "punctuation removed")
    add(normalized, "normalized", "normalized text")
    add(f"{folded_artist} {folded_title}", "folded", "accents folded")
    add(f"{loose_artist} {loose_title}", "loose", "loose title+artist")
    add(f"{loose_title} {loose_artist}", "loose_reversed", "title first")
    add(loose_title, "title", "title only")
    add(strip_leading_article(fold_accents_for_search(strip_punctuation_for_search(row.title))), "title_folded", "folded title only")
    return queries


def _score_candidates(
    row: ChartRow,
    collector: Any,
    stubs: list[Any],
    *,
    refresh: bool,
    seen: set[str],
    limit: int,
) -> list[tuple[float, dict[str, Any]]]:
    """Score search stubs without fetching every one of them.

    The stub's own title/artist are enough to order candidates; full details
    (preview, ISRC, release date) are only fetched for the best few. Hits that
    already report an empty preview are deprioritised instead of dropped.
    """
    scored: list[tuple[float, str, bool]] = []
    unscored_stubs: list[Any] = []
    for stub in stubs or []:
        if not isinstance(stub, dict) or stub.get("id") is None:
            continue
        external_id = str(stub["id"])
        if external_id in seen:
            continue
        seen.add(external_id)
        title = stub.get("title")
        artist = stub.get("artist")
        artist_name = (
            artist.get("name")
            if isinstance(artist, dict)
            else artist if isinstance(artist, str) else None
        )
        if not title or not artist_name:
            unscored_stubs.append(stub)
            continue
        base = _deezer_match_score(row, {"title": str(title), "artist": str(artist_name)})
        if base is None:
            continue
        has_preview = bool(stub.get("preview"))
        score = base - (0.0 if has_preview else PREVIEW_MISSING_PENALTY)
        scored.append((score, external_id, has_preview))
    scored.sort(key=lambda item: (not item[2], -item[0]))
    results: list[tuple[float, dict[str, Any]]] = []
    for score, external_id, _has_preview in scored[:limit]:
        try:
            info = collector.deezer.track(external_id, refresh=refresh)
        except Exception:  # noqa: BLE001 - try other search results
            continue
        actual = _deezer_match_score(row, info)
        if actual is None or actual < MATCH_FLOOR:
            continue
        if not info.get("preview_url"):
            actual -= PREVIEW_MISSING_PENALTY
        results.append((actual, info))
    if unscored_stubs:
        # Minimal stubs without title/artist: fetch those ids to score them.
        # They are already marked as seen, so use a throwaway set.
        results.extend(
            _score_unscored(row, collector, unscored_stubs, refresh=refresh, seen=set())
        )
    results.sort(key=lambda item: item[0], reverse=True)
    return results


def _score_unscored(
    row: ChartRow,
    collector: Any,
    stubs: list[Any],
    *,
    refresh: bool,
    seen: set[str],
) -> list[tuple[float, dict[str, Any]]]:
    """Fallback for minimal stubs lacking title/artist: fetch and score each."""
    results: list[tuple[float, dict[str, Any]]] = []
    for stub in stubs or []:
        if not isinstance(stub, dict) or stub.get("id") is None:
            continue
        external_id = str(stub["id"])
        if external_id in seen:
            continue
        seen.add(external_id)
        try:
            info = collector.deezer.track(external_id, refresh=refresh)
        except Exception:  # noqa: BLE001 - try other search results
            continue
        score = _deezer_match_score(row, info)
        if score is None or score < MATCH_FLOOR:
            continue
        if not info.get("preview_url"):
            score -= PREVIEW_MISSING_PENALTY
        results.append((score, info))
    return results


def find_deezer_match(
    collector: Any,
    row: ChartRow,
    *,
    refresh: bool = False,
    limit: int = 8,
    queries: list[str] | None = None,
    progress: Any = None,
) -> tuple[dict[str, Any] | None, str | None]:
    """Find the best Deezer track for a chart row with staged fallbacks.

    Each round searches, scores and, if it finds a confident match with a
    non-empty ``preview``, stops. Otherwise the next, looser query runs. The
    best match seen across all rounds is returned; warnings are only reported
    for provider errors (a missing song is not an error).
    """
    if queries is not None:
        rounds: list[tuple[str, str, str]] = [
            (query, "custom", "custom") for query in queries
        ]
    else:
        rounds = _search_queries(row)
    seen: set[str] = set()
    best: tuple[float, dict[str, Any], str] | None = None
    search_failures = 0
    for query, kind, label in rounds:
        if progress is not None:
            progress(f"search {label}: {query}")
        try:
            stubs = collector.deezer.search_tracks(query, limit=limit)
        except Exception:  # noqa: BLE001 - try the next round
            search_failures += 1
            continue
        for score, info in _score_candidates(
            row, collector, stubs, refresh=refresh, seen=seen, limit=3
        ):
            if best is None or score > best[0]:
                best = (score, info, label)
        if best is not None and best[1].get("preview_url") and best[0] >= MATCH_FLOOR:
            break
    # Last resort: ask Discogs what the row really is (spelling, main artist,
    # medley release sides) and search Deezer again with those suggestions.
    # Discogs is optional: without a token this step is skipped entirely.
    if queries is None:
        try:
            from . import discogs as discogs_module

            if discogs_module.has_token():
                lookup = discogs_module.find(row.title, row.artist)
                for extra in discogs_module.alternative_queries(row.title, row.artist, lookup)[:4]:
                    if progress is not None:
                        progress(f"search discogs suggestion: {extra}")
                    try:
                        stubs = collector.deezer.search_tracks(extra, limit=limit)
                    except Exception:  # noqa: BLE001
                        continue
                    for score, info in _score_candidates(
                        row, collector, stubs, refresh=refresh, seen=seen, limit=3
                    ):
                        score -= 0.02  # slightly prefer plain Deezer matches
                        if best is None or score > best[0]:
                            best = (score, info, "discogs")
                    if best is not None and best[1].get("preview_url") and best[2] == "discogs":
                        break
        except Exception:  # noqa: BLE001 - optional helper must never break imports
            pass
    if best is None:
        if rounds and search_failures == len(rounds):
            return None, f"Deezer search failed for {row.artist} — {row.title}"
        return None, None
    info = dict(best[1])
    info["match_method"] = best[2]
    return info, None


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


def attach_deezer_info(
    session: Session,
    song: Song,
    info: dict[str, Any],
    *,
    discovered_via: str = "manual",
    scope: str | None = None,
    genres: Iterable[str] = (),
) -> str:
    """Public helper: attach a found Deezer track to a song (link repair)."""
    return _attach_deezer_track(
        session,
        song,
        info,
        discovered_via=discovered_via,
        scope=scope or song.scope,
        genres=genres or (),
    )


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
                stats["match_methods"] = dict(stats.get("match_methods") or {})
                method = str(matched_info.get("match_method") or "unknown")
                stats["match_methods"][method] = stats["match_methods"].get(method, 0) + 1

        if matched_info is not None and not matched_info.get("preview_url"):
            # The catalog plays 30 s previews only: a Deezer track without a
            # preview is no better than no match (it would look playable). A
            # crawl-found track may still get a preview later, so keep it
            # attached; only a *new* track without preview is rejected.
            if song is None:
                stats["previewless_matches"] = stats.get("previewless_matches", 0) + 1
                matched_info = None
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
        entry.chart_date = getattr(row, "chart_date", None) or (row.raw or {}).get("chart_date")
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
