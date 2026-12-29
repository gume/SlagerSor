"""Missing-link checks for the three link sources (Deezer, MusicBrainz, Discogs).

Every catalog song should be linked to all three sources. Deezer provides the
streamed preview (or a recorded local clip), MusicBrainz the primary year
evidence, Discogs a cross-check. Each source has its own scan + repair step so
the admin page can show them as separate sections.

All repairs only *identify* a song (Deezer track id / MusicBrainz recording /
Discogs release). Only MusicBrainz evidence can move the year (through the
normal status rules); Discogs stays an identification/cross-check.
"""

from __future__ import annotations

import logging
import sqlite3
from pathlib import Path
from typing import Any, Callable

from sqlalchemy import select

from . import databases, global_store
from .collector.musicbrainz import extract_earliest_release
from .db import session_scope
from .models import Song

logger = logging.getLogger(__name__)

PROVIDERS = ("deezer", "musicbrainz", "discogs")
ProgressFn = Callable[[int, int, str], None]


def source_gap_status(settings: Any = None) -> dict[str, bool]:
    from .config import get_settings

    current = settings or get_settings()
    return {
        "deezer": True,
        "musicbrainz": True,
        "discogs": bool(getattr(current, "discogs_pat", None)),
    }


def _catalog_path(database: str) -> Path:
    for item in databases.list_databases(include_counts=False):
        if item["name"] == database:
            path = databases._sqlite_path(item["url"])
            if path is not None:
                return path
    if databases.is_valid_database_name(database):
        return databases.database_dir() / f"{database}.db"
    raise KeyError(f"Unknown database: {database}")


def _has_musicbrainz(song: Song) -> bool:
    return bool(song.mb_recording_id) or any(
        item.source == "musicbrainz" for item in song.evidence
    )


def _has_discogs(song: Song) -> bool:
    return bool(getattr(song, "discogs_release_id", None)) or any(
        item.source == "discogs"
        and bool(item.external_id)
        and item.external_id not in ("unavailable", "no-match")
        for item in song.evidence
    )


def _has_deezer(song: Song) -> bool:
    return any(track.provider == "deezer" for track in song.external_tracks)


def _has_clip(song: Song) -> bool:
    return any(
        clip.status == "ready" and clip.path and Path(str(clip.path)).exists()
        for clip in song.clips
    )


def _row(song: Song, *, database: str, provider: str) -> dict[str, Any]:
    issues: list[str] = []
    if provider == "deezer" and not _has_deezer(song):
        if _has_clip(song):
            issues.append("local_clip_only")
    if song.year is None:
        issues.append("missing_year")
    return {
        "id": song.id,
        "database": database,
        "title": song.title,
        "artist": song.artist,
        "year": song.year,
        "year_status": song.year_status,
        "issues": issues,
        "has_clip": _has_clip(song),
    }


def _is_linked(song: Song, provider: str) -> bool:
    if provider == "deezer":
        return _has_deezer(song)
    if provider == "musicbrainz":
        return _has_musicbrainz(song)
    return _has_discogs(song)


def _catalog_rows(path: Path, provider: str) -> list[dict[str, Any]]:
    """Read a catalog file directly (any database, not only the active one)."""
    if not path.exists():
        return []
    song_columns = "id, title, artist, year, year_status, mb_recording_id, scope"
    connection = sqlite3.connect(f"file:{path}?mode=ro", uri=True, timeout=5)
    connection.row_factory = sqlite3.Row
    try:
        columns = {
            str(row[1]) for row in connection.execute("PRAGMA table_info('songs')").fetchall()
        }
        select_columns = song_columns + (
            ", discogs_release_id" if "discogs_release_id" in columns else ", NULL AS discogs_release_id"
        )
        songs = connection.execute(
            f"SELECT {select_columns} FROM songs ORDER BY id"
        ).fetchall()
        linked_ids: set[int] = set()
        if provider == "deezer":
            linked_ids = {
                int(row[0])
                for row in connection.execute(
                    "SELECT DISTINCT song_id FROM external_tracks WHERE provider = 'deezer'"
                ).fetchall()
            }
        elif provider == "musicbrainz":
            linked_ids = {
                int(row[0]) for row in songs if row["mb_recording_id"]
            }
            linked_ids |= {
                int(row[0])
                for row in connection.execute(
                    "SELECT DISTINCT song_id FROM year_evidence WHERE source = 'musicbrainz'"
                ).fetchall()
            }
        else:
            linked_ids = {
                int(row[0]) for row in songs if row["discogs_release_id"]
            }
            try:
                linked_ids |= {
                    int(row[0])
                    for row in connection.execute(
                        "SELECT DISTINCT song_id FROM year_evidence WHERE source = 'discogs' "
                        "AND external_id IS NOT NULL AND external_id NOT IN ('', 'unavailable', 'no-match')"
                    ).fetchall()
                }
            except sqlite3.Error:
                pass
        clip_ids: set[int] = set()
        try:
            clip_ids = {
                int(row[0])
                for row in connection.execute(
                    "SELECT song_id FROM song_clips WHERE provider = 'youtube' "
                    "AND status = 'ready' AND path IS NOT NULL"
                ).fetchall()
            }
        except sqlite3.Error:
            clip_ids = set()
    finally:
        connection.close()
    rows: list[dict[str, Any]] = []
    for row in songs:
        song_id = int(row["id"])
        issues: list[str] = []
        if provider == "deezer" and song_id not in linked_ids and song_id in clip_ids:
            issues.append("local_clip_only")
        if row["year"] is None:
            issues.append("missing_year")
        rows.append(
            {
                "id": song_id,
                "title": row["title"],
                "artist": row["artist"],
                "year": row["year"],
                "year_status": row["year_status"],
                "issues": issues,
                "has_clip": song_id in clip_ids,
                "linked": song_id in linked_ids,
            }
        )
    return rows


def was_checked_without_deezer(database: str, title: str, artist: str) -> bool:
    """True when a lookup already ran for this song in this database."""
    path = global_store.lookup_source_paths(title, artist)
    if not path:
        return False
    try:
        expected = _catalog_path(database).resolve()
    except KeyError:
        return False
    return any(candidate.resolve() == expected for candidate in path)


def _same_catalog(database: str) -> bool:
    """True when ``database`` is the catalog the ORM sessions are bound to."""
    label = global_store.current_database_label()
    if database == label:
        return True
    try:
        return _catalog_path(database).resolve() == _catalog_path(label).resolve()
    except KeyError:
        return False


def _rows_for(provider: str, database: str | None) -> tuple[str, list[dict[str, Any]]]:
    label = database or global_store.current_database_label()
    if _same_catalog(label):
        with session_scope() as session:
            songs = list(session.scalars(select(Song).order_by(Song.id)).all())
            rows = []
            for song in songs:
                row = _row(song, database=label, provider=provider)
                row["linked"] = _is_linked(song, provider)
                rows.append(row)
        return label, rows
    try:
        path = _catalog_path(label)
    except KeyError:
        raise
    return label, _catalog_rows(path, provider)


def scan(provider: str, database: str | None = None) -> list[dict[str, Any]]:
    """Rows without a link to ``provider`` in the active (or given) database."""
    if provider not in PROVIDERS:
        raise ValueError(f"Unknown provider: {provider}")
    _label, rows = _rows_for(provider, database)
    missing = [row for row in rows if not row["linked"]]
    if provider == "deezer":
        for row in missing:
            row["already_checked"] = was_checked_without_deezer(
                global_store.current_database_label(), row["title"], row["artist"]
            )
    return missing


def check(provider: str, database: str | None = None) -> dict[str, Any]:
    """Full per-source report: linked count, missing list, pitfalls."""
    if provider not in PROVIDERS:
        raise ValueError(f"Unknown provider: {provider}")
    label, rows = _rows_for(provider, database)
    missing = [row for row in rows if not row["linked"]]
    configured = source_gap_status().get(provider, True)
    already = 0
    if provider == "deezer":
        for row in missing:
            row["already_checked"] = was_checked_without_deezer(
                label, row["title"], row["artist"]
            )
            if row["already_checked"]:
                already += 1
    linked = len(rows) - len(missing)
    return {
        "provider": provider,
        "database": label,
        "configured": configured,
        "total": len(rows),
        "linked": linked,
        "missing": len(missing),
        "already_checked": already,
        "missing_rows": missing[:300],
        "no_year": sum(1 for row in missing if "missing_year" in row["issues"]),
        "clip_only": sum(1 for row in missing if "local_clip_only" in row["issues"]),
    }


def _apply_musicbrainz(session, song: Song, collector, *, refresh: bool) -> dict[str, Any] | None:
    """Search MusicBrainz with fallback spellings and store the recording link."""
    from .collector import service
    from .collector.matching import rank_candidates
    from .collector.normalization import clean_for_search
    from .collector.service import search_variants

    track = song.preferred_track
    isrc = None
    duration_ms = None
    if track is not None:
        duration_ms = track.duration_ms
        if isinstance(track.raw, dict):
            isrc = track.raw.get("isrc")
    # Without a streaming track the catalog row is only a chart placeholder;
    # its stored year may be a hint (e.g. a Deezer release date), so it must
    # not override the recording's own release year as this source's claim.
    trusted_year = int(song.year) if track is not None and song.year is not None else None
    recordings: list[dict] = []
    seen: set[str] = set()
    if isrc:
        try:
            for record in collector.musicbrainz.search_by_isrc(str(isrc), limit=10, refresh=refresh):
                mbid = str(record.get("id") or "")
                if mbid and mbid not in seen:
                    seen.add(mbid)
                    recordings.append(record)
        except Exception:  # noqa: BLE001 - fall through to the text search
            pass
    scored = rank_candidates(song.title, song.artist, duration_ms, recordings)
    if not any(item.passed_gates for item in scored):
        # ISRC search alone never links a song (it may hit a different
        # recording of the same work at the same ISRC); see
        # docs/03-song-collection.md — the year comes from a live MB lookup.
        scored = []
        for variant_title, variant_artist in search_variants(song.title, song.artist):
            try:
                results = collector.musicbrainz.search_recordings(
                    variant_title, variant_artist, limit=15, refresh=refresh
                )
            except Exception:  # noqa: BLE001 - try the next spelling
                continue
            if not results:
                continue
            recordings = []
            seen = set()
            for record in results:
                mbid = str(record.get("id") or "")
                if mbid and mbid not in seen:
                    seen.add(mbid)
                    recordings.append(record)
            scored = rank_candidates(song.title, song.artist, duration_ms, recordings)
            if any(item.passed_gates for item in scored):
                break
    eligible = [item for item in scored if item.passed_gates and item.mbid]
    if not eligible:
        return None
    chosen = eligible[0]
    if chosen.mbid == song.mb_recording_id:
        return None
    # Resolve the recording's earliest official release so the link also
    # carries real year evidence (the regular status rules decide the year).
    year = None
    date_value = None
    try:
        lookup = collector.musicbrainz.lookup_recording(chosen.mbid, refresh=refresh)
        release = extract_earliest_release(lookup)
        if release is not None:
            year = release.year
            date_value = release.date
    except Exception:  # noqa: BLE001 - the recording link is still valid
        release = None
    service.upsert_evidence(
        session,
        song.id,
        source="musicbrainz",
        external_id=chosen.mbid,
        source_url=f"https://musicbrainz.org/recording/{chosen.mbid}",
        proposed_year=year,
        proposed_date=date_value,
        match_score=chosen.match_score,
        detail=(
            f"MusicBrainz recording {chosen.mbid} ({clean_for_search(chosen.title)}) "
            "linked by the missing-link check"
            + ("; no usable release date" if release is None else "")
            + (
                ""
                if release is None or trusted_year is None
                else (
                    f"; catalog year {trusted_year} matches"
                    if trusted_year == release.year
                    else f"; note: catalog year {trusted_year} differs from MusicBrainz {release.year}"
                )
            )
        ),
    )
    song.mb_recording_id = chosen.mbid
    if release is not None and release.release_group_id:
        song.mb_release_group_id = release.release_group_id
    session.flush()
    if not song.year_locked:
        service.recompute_song_status(session, song)
    session.flush()
    global_store.record_song(session, song, checked=False)
    return {"method": "search", "mbid": chosen.mbid, "score": chosen.match_score}


def _apply_discogs(session, song: Song, collector, *, refresh: bool) -> dict[str, Any] | None:
    from .collector import discogs as discogs_module
    from .collector import service

    lookup = discogs_module.find(
        song.title, song.artist, year_hint=song.year, fetch_details=False
    )
    if lookup is None or lookup.release_id is None:
        return None
    song.discogs_release_id = str(lookup.release_id)
    song.discogs_url = f"https://www.discogs.com/release/{lookup.release_id}"
    service.upsert_evidence(
        session,
        song.id,
        source="discogs",
        external_id=str(lookup.release_id),
        source_url=song.discogs_url,
        proposed_year=lookup.year,
        detail="Discogs release found by the missing-link check (identification, never a year authority)",
        kind="identification",
    )
    session.flush()
    global_store.record_song(session, song, checked=False)
    return {"release_id": lookup.release_id, "year": lookup.year}


def _apply_deezer(session, song: Song, collector) -> dict[str, Any] | None:
    from .collector import chart_import
    from .collector.charts import ChartRow

    first_chart = song.chart_entries[0] if song.chart_entries else None
    row = ChartRow(
        chart_source=(first_chart.chart_source if first_chart else "manual"),
        chart_name=(first_chart.chart_name if first_chart else "Deezer link repair"),
        chart_year=int(first_chart.chart_year) if first_chart else int(song.year or 0) or 1900,
        artist=song.artist,
        title=song.title,
        external_key=f"repair:{song.id}",
    )
    info, warning = chart_import.find_deezer_match(collector, row)
    if info is None or not info.get("preview_url"):
        # Remember the failed lookup so a later repair does not repeat it.
        return {"failed": True, "warning": warning, "mark_checked": True}
    result = chart_import.attach_deezer_info(
        session, song, info, discovered_via="gap_repair", scope=song.scope
    )
    session.flush()
    if result != "added_track":
        return {"failed": True, "warning": "Deezer track belongs to another song"}
    return {"deezer_id": str(info["deezer_id"]), "match": info.get("match_method")}


def repair(
    provider: str,
    *,
    database: str | None = None,
    limit: int | None = None,
    only_missing_year: bool = False,
    progress: ProgressFn | None = None,
    collector: Any = None,
) -> dict[str, Any]:
    """Try to link songs of the active database to one source (rate limited)."""
    if provider not in PROVIDERS:
        raise ValueError(f"Unknown provider: {provider}")
    status = source_gap_status()
    label = database or global_store.current_database_label()
    rows = scan(provider, label)
    if provider == "deezer":
        rows = [row for row in rows if not row.get("already_checked")]
    if only_missing_year:
        rows = [row for row in rows if "missing_year" in row["issues"]]
    ids = [int(row["id"]) for row in rows]
    if limit:
        ids = ids[: int(limit)]
    result: dict[str, Any] = {
        "provider": provider,
        "database": label,
        "configured": status.get(provider, True),
        "attempted": len(ids),
        "linked": [],
        "failed": [],
        "skipped": [],
    }
    if not status.get(provider, True):
        result["message"] = f"{provider}: not configured, nothing tried"
        return result
    owns_collector = collector is None and provider in ("deezer", "musicbrainz")
    if owns_collector:
        from .collector.service import Collector

        collector = Collector()
    from . import game as game_module

    try:
        for index, song_id in enumerate(ids, start=1):
            row: dict[str, Any] = {"id": song_id}
            label_text = ""
            success = False
            try:
                with session_scope() as session:
                    song = session.get(Song, song_id)
                    if song is None:
                        continue
                    row = {
                        "id": song_id,
                        "title": song.title,
                        "artist": song.artist,
                        "year": song.year,
                    }
                    label_text = f"{song.artist} — {song.title}"
                    if provider == "deezer":
                        outcome = _apply_deezer(session, song, collector)
                    elif provider == "musicbrainz":
                        outcome = _apply_musicbrainz(session, song, collector, refresh=False)
                    else:
                        outcome = _apply_discogs(session, song, collector, refresh=False)
                    success = bool(outcome) and not outcome.get("failed")
                    if success:
                        if provider == "deezer":
                            global_store.record_song(session, song, checked=False)
                        result["linked"].append({**row, **outcome})
                    elif outcome and outcome.get("failed"):
                        result["failed"].append({**row, "warning": outcome.get("warning")})
                    else:
                        result["failed"].append({**row, "warning": "no match"})
                if provider == "deezer" and (not success or (outcome or {}).get("mark_checked")):
                    game_module._mark_no_deezer(
                        label, {"id": song_id}, title=row.get("title", ""), artist=row.get("artist", "")
                    )
            except Exception as exc:  # noqa: BLE001 - keep the batch running
                logger.exception("%s link repair failed for song %s", provider, song_id)
                result["failed"].append({**row, "warning": str(exc)})
            if progress is not None:
                progress(index, len(ids), label_text or f"song {song_id}")
    finally:
        if owns_collector and collector is not None:
            try:
                collector.close()
            except Exception:  # noqa: BLE001
                pass
    result["message"] = (
        f"{provider}: {len(result['linked'])} linked, {len(result['failed'])} still missing, "
        f"{len(ids)} attempted"
    )
    # Deezer keeps the older gap-repair field names for compatibility.
    if provider == "deezer":
        result["repaired"] = result["linked"]
    return result
