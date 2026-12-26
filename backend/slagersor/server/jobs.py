from __future__ import annotations

import queue
import threading
import traceback
import uuid
from pathlib import Path
from typing import Any

import yaml
from sqlalchemy import select

from ..config import ROOT_DIR
from ..db import session_scope
from ..models import Song, utcnow
from ..collector import service
from ..collector.service import Collector

PRESETS_PATH = Path(service.__file__).with_name("presets.yaml")
MAX_LOG_LINES = 500


def load_presets() -> dict[str, Any]:
    try:
        data = yaml.safe_load(PRESETS_PATH.read_text(encoding="utf-8")) or {}
    except OSError:
        return {}
    return dict(data.get("presets") or {})


class JobManager:
    """Single-worker in-process job queue for discovery/enrichment work.

    A single worker keeps provider rate limits (Deezer, MusicBrainz, Wikidata)
    serialized across all jobs. Jobs survive only for the lifetime of the server
    process; durable history lives in `discovery_runs` / `admin_audit` tables.
    """

    def __init__(self, *, max_history: int = 50):
        self._jobs: dict[str, dict[str, Any]] = {}
        self._order: list[str] = []
        self._lock = threading.Lock()
        self._queue: "queue.Queue[tuple[str, str, dict[str, Any]]]" = queue.Queue()
        self._worker: threading.Thread | None = None
        self._max_history = max_history

    # -- public API ---------------------------------------------------------

    def enqueue(self, kind: str, params: dict[str, Any] | None = None) -> dict[str, Any]:
        job_id = f"job-{uuid.uuid4().hex[:10]}"
        job = {
            "id": job_id,
            "kind": kind,
            "params": params or {},
            "status": "queued",
            "created_at": utcnow().isoformat(timespec="seconds") + "Z",
            "started_at": None,
            "finished_at": None,
            "done": 0,
            "total": 0,
            "message": "Queued",
            "log": [],
            "result": None,
            "error": None,
        }
        with self._lock:
            self._jobs[job_id] = job
            self._order.append(job_id)
            self._trim_history()
            self._ensure_worker()
        self._queue.put((job_id, kind, dict(params or {})))
        return self.get(job_id) or job

    def get(self, job_id: str) -> dict[str, Any] | None:
        with self._lock:
            job = self._jobs.get(job_id)
            return self._snapshot(job) if job else None

    def list(self) -> list[dict[str, Any]]:
        with self._lock:
            return [self._snapshot(self._jobs[job_id]) for job_id in reversed(self._order)]

    def active_count(self) -> int:
        with self._lock:
            return sum(
                1 for job in self._jobs.values() if job["status"] in ("queued", "running")
            )

    # -- internals ----------------------------------------------------------

    def _snapshot(self, job: dict[str, Any]) -> dict[str, Any]:
        copy = dict(job)
        copy["log"] = list(job["log"])
        copy["params"] = dict(job["params"])
        return copy

    def _trim_history(self) -> None:
        while len(self._order) > self._max_history:
            oldest = self._order[0]
            if self._jobs.get(oldest, {}).get("status") in ("queued", "running"):
                break
            self._order.pop(0)
            self._jobs.pop(oldest, None)

    def _ensure_worker(self) -> None:
        if self._worker is None or not self._worker.is_alive():
            self._worker = threading.Thread(
                target=self._worker_loop, name="slagersor-jobs", daemon=True
            )
            self._worker.start()

    def _update(self, job_id: str, *, log: str | None = None, **fields: Any) -> None:
        with self._lock:
            job = self._jobs.get(job_id)
            if job is None:
                return
            job.update(fields)
            if log is not None:
                timestamp = utcnow().strftime("%H:%M:%S")
                job["log"].append(f"[{timestamp}] {log}")
                if len(job["log"]) > MAX_LOG_LINES:
                    del job["log"][: len(job["log"]) - MAX_LOG_LINES]

    def _worker_loop(self) -> None:
        while True:
            job_id, kind, params = self._queue.get()
            self._update(
                job_id,
                status="running",
                started_at=utcnow().isoformat(timespec="seconds") + "Z",
                message="Starting…",
            )
            try:
                result = self._execute(job_id, kind, params)
            except Exception as exc:  # noqa: BLE001 - report any job failure in job state
                self._update(
                    job_id,
                    status="error",
                    error=f"{type(exc).__name__}: {exc}",
                    message=f"Failed: {exc}",
                    finished_at=utcnow().isoformat(timespec="seconds") + "Z",
                    log=traceback.format_exc(limit=6),
                )
            else:
                self._update(
                    job_id,
                    status="done",
                    result=result,
                    finished_at=utcnow().isoformat(timespec="seconds") + "Z",
                )
            finally:
                self._queue.task_done()

    def _execute(self, job_id: str, kind: str, params: dict[str, Any]) -> dict[str, Any]:
        if kind == "discover":
            return self._run_discover(job_id, params)
        if kind == "preset":
            return self._run_preset(job_id, params)
        if kind == "enrich":
            return self._run_enrich(job_id, params)
        if kind == "check_audio":
            return self._run_check_audio(job_id, params)
        raise ValueError(f"Unknown job kind: {kind}")

    # -- job implementations ------------------------------------------------

    def _progress(self, job_id: str):
        def callback(done: int, total: int, message: str) -> None:
            self._update(job_id, done=done, total=total, message=message, log=message)

        return callback

    def _run_discover(self, job_id: str, params: dict[str, Any]) -> dict[str, Any]:
        self._update(job_id, message="Searching Deezer…", log="Searching Deezer…")
        with Collector() as collector:
            with session_scope() as session:
                summary = service.discover(
                    session,
                    collector,
                    mode=str(params.get("mode") or "tracks"),
                    query=params.get("query") or None,
                    artist=params.get("artist") or None,
                    track=params.get("track") or None,
                    playlist=params.get("playlist") or None,
                    playlist_id=params.get("playlist_id") or None,
                    scope=str(params.get("scope") or "hu"),
                    genres=params.get("genres") or [],
                    limit=int(params.get("limit") or 25),
                    max_playlists=int(params.get("max_playlists") or 1),
                    actor="web",
                    refresh=bool(params.get("refresh")),
                    progress=self._progress(job_id),
                )
        self._update(
            job_id,
            done=summary.get("found", 0),
            total=summary.get("found", 0),
            message=summary.get("message", "Discovery finished"),
            log=summary.get("message", "Discovery finished"),
        )
        return summary

    def _run_preset(self, job_id: str, params: dict[str, Any]) -> dict[str, Any]:
        preset_name = str(params.get("preset") or "")
        presets = load_presets()
        if preset_name not in presets:
            raise ValueError(f"Unknown preset: {preset_name}")
        config = presets[preset_name]
        queries = list(config.get("playlist_queries") or [])
        limit = int(params.get("limit") or config.get("max_tracks_per_playlist") or 25)
        scope = str(params.get("scope") or config.get("scope") or "hu")
        genres = params.get("genres") or config.get("genres") or []
        max_playlists = int(config.get("max_playlists_per_query") or 1)
        refresh = bool(params.get("refresh"))

        summaries: list[dict[str, Any]] = []
        total_added = 0
        self._update(
            job_id,
            total=len(queries),
            message=f"Preset {preset_name}: {len(queries)} playlist queries",
            log=f"Preset {preset_name}: {len(queries)} playlist queries",
        )
        with Collector() as collector:
            for index, playlist_query in enumerate(queries, start=1):
                self._update(
                    job_id,
                    message=f"[{index}/{len(queries)}] {playlist_query}",
                    log=f"Playlist query: {playlist_query}",
                )
                with session_scope() as session:
                    summary = service.discover(
                        session,
                        collector,
                        mode="playlist",
                        playlist=str(playlist_query),
                        scope=scope,
                        genres=genres,
                        limit=limit,
                        max_playlists=max_playlists,
                        actor="web",
                        refresh=refresh,
                    )
                total_added += int(summary.get("added_songs", 0)) + int(
                    summary.get("added_tracks", 0)
                )
                summaries.append({"query": playlist_query, **summary})
                self._update(
                    job_id,
                    done=index,
                    message=f"{playlist_query}: {summary.get('message')}",
                    log=f"{playlist_query}: {summary.get('message')}",
                )
        message = (
            f"Preset {preset_name}: added {total_added} items across {len(queries)} queries"
        )
        return {"preset": preset_name, "added": total_added, "runs": summaries, "message": message}

    def _run_enrich(self, job_id: str, params: dict[str, Any]) -> dict[str, Any]:
        song_ids = [int(item) for item in (params.get("song_ids") or [])]
        statuses = [str(item) for item in (params.get("statuses") or ["unverified", "disputed"])]
        scope = params.get("scope") or None
        limit = params.get("limit")
        refresh = bool(params.get("refresh"))
        cross_check = bool(params.get("wikidata", True))

        with session_scope() as session:
            stmt = select(Song.id).order_by(Song.id)
            if song_ids:
                stmt = stmt.where(Song.id.in_(song_ids))
            else:
                stmt = stmt.where(Song.year_locked.is_(False))
                if statuses:
                    stmt = stmt.where(Song.year_status.in_(statuses))
                if scope:
                    stmt = stmt.where(Song.scope == scope)
                if limit:
                    stmt = stmt.limit(int(limit))
            ids = list(session.scalars(stmt).all())

        summary: dict[str, int] = {}
        errors: list[str] = []
        self._update(
            job_id,
            total=len(ids),
            done=0,
            message=f"Enriching {len(ids)} songs via MusicBrainz + Wikidata",
            log=f"Enriching {len(ids)} songs via MusicBrainz + Wikidata",
        )
        with Collector() as collector:
            for index, song_id in enumerate(ids, start=1):
                try:
                    with session_scope() as session:
                        song = session.get(Song, song_id)
                        if song is None:
                            continue
                        label = f"{song.artist} — {song.title}"
                        result = service.enrich_song(
                            session,
                            collector,
                            song,
                            refresh=refresh,
                            cross_check_wikidata=cross_check,
                        )
                    status = str(result.get("skipped") or result.get("status") or "unknown")
                    summary[status] = summary.get(status, 0) + 1
                    note = result.get("note")
                    message = (
                        f"[{index}/{len(ids)}] {label} → {status}"
                        f" {result.get('year') or ''}".rstrip()
                        + (f" · {note}" if note else "")
                    )
                    for warning in result.get("warnings") or []:
                        message += f" · ⚠ {warning}"
                    self._update(job_id, done=index, message=message, log=message)
                except Exception as exc:  # noqa: BLE001 - keep batch running
                    errors.append(f"{song_id}: {exc}")
                    self._update(
                        job_id,
                        done=index,
                        message=f"[{index}/{len(ids)}] song {song_id} failed: {exc}",
                        log=f"[{index}/{len(ids)}] song {song_id} failed: {exc}",
                    )
        summary_text = ", ".join(f"{key}={value}" for key, value in sorted(summary.items()))
        message = f"Processed {len(ids)} songs: {summary_text or 'nothing to do'}"
        if errors:
            message += f", errors={len(errors)}"
        self._update(job_id, message=message, log=message)
        return {
            "processed": len(ids),
            "summary": summary,
            "errors": errors,
            "message": message,
        }

    def _run_check_audio(self, job_id: str, params: dict[str, Any]) -> dict[str, Any]:
        song_ids = [int(item) for item in (params.get("song_ids") or [])]
        limit = int(params.get("limit") or 50)
        only_missing = bool(params.get("only_missing"))
        with session_scope() as session:
            stmt = select(Song.id).order_by(Song.id)
            if song_ids:
                stmt = stmt.where(Song.id.in_(song_ids))
            elif only_missing:
                stmt = stmt.where(
                    ~Song.external_tracks.any(
                        service.ExternalTrack.is_preferred.is_(True)
                        & service.ExternalTrack.preview_url.is_not(None)
                    )
                )
            stmt = stmt.limit(limit)
            ids = list(session.scalars(stmt).all())

        ok_count = 0
        failed: list[str] = []
        self._update(job_id, total=len(ids), done=0, message=f"Checking {len(ids)} previews")
        with Collector() as collector:
            for index, song_id in enumerate(ids, start=1):
                message = ""
                try:
                    with session_scope() as session:
                        song = session.get(Song, song_id)
                        if song is None:
                            continue
                        label = f"{song.artist} — {song.title}"
                        ok, detail = service.check_audio(session, collector, song_id)
                    if ok:
                        ok_count += 1
                        message = f"[{index}/{len(ids)}] OK {label}"
                    else:
                        failed.append(f"{song_id}: {label} ({detail})")
                        message = f"[{index}/{len(ids)}] FAIL {label}: {detail}"
                except Exception as exc:  # noqa: BLE001
                    failed.append(f"{song_id}: {exc}")
                    message = f"[{index}/{len(ids)}] ERROR song {song_id}: {exc}"
                self._update(job_id, done=index, message=message, log=message)
        summary = f"Preview check: {ok_count} OK, {len(failed)} failed"
        self._update(job_id, message=summary, log=summary)
        return {"checked": len(ids), "ok": ok_count, "failed": failed, "message": summary}


job_manager = JobManager()
