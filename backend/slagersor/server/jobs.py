from __future__ import annotations

import queue
import threading
import traceback
import uuid
from pathlib import Path
from typing import Any

import yaml
from sqlalchemy import select

from .. import global_store
from ..config import ROOT_DIR
from ..db import session_scope
from ..models import Song, SongClip, utcnow
from ..collector import chart_import, charts, local_lists, service
from ..collector.charts import ChartSourceClient
from ..collector.service import Collector

PRESETS_PATH = Path(service.__file__).with_name("presets.yaml")
MAX_LOG_LINES = 500


def load_presets() -> dict[str, Any]:
    try:
        data = yaml.safe_load(PRESETS_PATH.read_text(encoding="utf-8")) or {}
    except OSError:
        return {}
    return dict(data.get("presets") or {})


class JobCancelled(Exception):
    """Raised inside a job when the operator paused or cancelled it."""


class Paused(Exception):
    """Internal signal: the worker releases the job (status stays 'paused')."""


def _job_parallel(kind: str) -> bool:
    """Jobs that make rate-limited provider calls may run side by side.

    Global imports and syncs rewrite the whole catalog, so they stay exclusive
    (one at a time, in priority order).
    """
    return kind in PARALLEL_KINDS


class JobManager:
    """In-process job queue with priorities, pause and bounded parallelism.

    - Provider-bound jobs (discovery, repairs, enrichment) run in up to
      ``max_parallel`` workers; their provider rate limits are shared globally
      (see ``collector.http.provider_limiter``), so MusicBrainz etc. still get
      one request at a time.
    - Catalog-wide jobs (charts/list import, global sync) run exclusively: they
      wait until no parallel job is running and nothing else starts meanwhile.
    - Jobs can be paused (stops at the next step, the job keeps its place when
      resumed), cancelled, and given a priority (higher runs/short-circuits the
      queue first).
    Jobs survive only for the lifetime of the server process; durable history
    lives in ``discovery_runs`` / ``admin_audit`` tables.
    """

    def __init__(self, *, max_history: int = 50, max_parallel: int = 3):
        self._max_parallel = max(1, int(max_parallel))
        self._jobs: dict[str, dict[str, Any]] = {}
        self._order: list[str] = []
        self._lock = threading.Lock()
        # RLock: wait() adds a level, and the job runs LATER while a previous
        # level is still held (otherwise the worker would deadlock itself).
        self._cond = threading.Condition(threading.RLock())
        self._workers: list[threading.Thread] = []
        self._max_history = max_history

    # -- public API ---------------------------------------------------------

    def enqueue(
        self, kind: str, params: dict[str, Any] | None = None, *, priority: int = 0
    ) -> dict[str, Any]:
        job_id = f"job-{uuid.uuid4().hex[:10]}"
        job = {
            "id": job_id,
            "kind": kind,
            "params": params or {},
            "status": "queued",
            "priority": int(priority or 0),
            "created_at": utcnow().isoformat(timespec="seconds") + "Z",
            "started_at": None,
            "finished_at": None,
            "done": 0,
            "total": 0,
            "message": "Queued",
            "log": [],
            "result": None,
            "error": None,
            "cancel_requested": False,
            "pause_requested": False,
        }
        with self._cond:
            self._jobs[job_id] = job
            self._order.append(job_id)
            self._trim_history()
            self._ensure_workers()
            self._cond.notify_all()
        return self.get(job_id) or job

    def get(self, job_id: str) -> dict[str, Any] | None:
        with self._lock:
            job = self._jobs.get(job_id)
            return self._snapshot(job) if job else None

    def list(self) -> list[dict[str, Any]]:
        with self._lock:
            return [self._snapshot(self._jobs[job_id]) for job_id in reversed(self._order)]

    def active_count(self) -> int:
        """Jobs that hold (or soon hold) the catalog: queued, running or paused."""
        with self._lock:
            return sum(
                1
                for job in self._jobs.values()
                if job["status"] in ("queued", "running", "paused", "cancelling")
            )

    def running_count(self) -> int:
        with self._lock:
            return sum(1 for job in self._jobs.values() if job["status"] in ("running", "cancelling"))

    def exclusive_running(self) -> bool:
        with self._lock:
            return any(
                job["status"] in ("running", "cancelling")
                and not _job_parallel(str(job["kind"]))
                for job in self._jobs.values()
            )

    @property
    def max_parallel(self) -> int:
        return self._max_parallel

    def worker_count(self) -> int:
        return len([worker for worker in self._workers if worker.is_alive()])

    def clear_finished(self) -> int:
        """Forget finished/paused/cancelled jobs (keeps the queue clean)."""
        with self._cond:
            keep = [
                job_id
                for job_id in self._order
                if (self._jobs.get(job_id) or {}).get("status")
                in ("queued", "running", "pausing", "cancelling")
            ]
            removed = len(self._jobs) - len(keep)
            for job_id in list(self._jobs):
                if job_id not in keep:
                    self._jobs.pop(job_id, None)
            self._order = keep
            return removed

    def shutdown(self, *, timeout: float = 2.0) -> None:
        """Stop the workers (tests/restart): running jobs are cancelled."""
        with self._cond:
            for job in self._jobs.values():
                if job["status"] in ("queued", "running", "pausing", "paused"):
                    job["cancel_requested"] = True
            self._max_parallel = 0
            workers = list(self._workers)
            self._workers = []
            self._cond.notify_all()
        for worker in workers:
            worker.join(timeout=timeout)

    def configure(self, *, max_parallel: int) -> int:
        """Number of worker threads (2-8); paused threads finish their wait."""
        wanted = max(1, min(8, int(max_parallel)))
        with self._cond:
            if wanted < self._max_parallel:
                # Surplus workers stop when their index is no longer valid.
                self._workers = self._workers[:wanted]
            self._max_parallel = wanted
            self._ensure_workers()
            self._cond.notify_all()
        return self._max_parallel

    def control(self, job_id: str, action: str) -> dict[str, Any]:
        """pause / resume / cancel / prioritize a job (operator action)."""
        action = str(action or "").strip().lower()
        if action not in ("pause", "resume", "cancel", "prioritize"):
            raise ValueError(f"Unknown job action: {action}")
        with self._cond:
            job = self._jobs.get(job_id)
            if job is None:
                raise KeyError(f"Job {job_id} not found")
            status = job["status"]
            if action == "cancel":
                if status in ("queued", "paused"):
                    job.update(
                        status="cancelled",
                        message="Cancelled",
                        finished_at=utcnow().isoformat(timespec="seconds") + "Z",
                    )
                elif status in ("running", "pausing"):
                    with _CONTROL_LOCK:
                        job["cancel_requested"] = True
                        job["pause_requested"] = False
                    job["status"] = "cancelling"
                    job["message"] = "Cancelling…"
                else:
                    raise ValueError(f"Job can no longer be cancelled (status: {status})")
            elif action == "pause":
                if status == "queued":
                    job.update(status="paused", message="Paused (not started)")
                elif status == "running":
                    with _CONTROL_LOCK:
                        job["pause_requested"] = True
                    job["status"] = "pausing"
                    job["message"] = f"Pausing… ({job.get('message') or ''})".strip()
                elif status == "paused":
                    pass
                else:
                    raise ValueError(f"Job can no longer be paused (status: {status})")
            elif action == "resume":
                if status == "paused":
                    job.pop("released_by", None)
                    job.update(status="queued", message="Queued", pause_requested=False)
                elif status in ("pausing", "running"):
                    with _CONTROL_LOCK:
                        job["pause_requested"] = False
                else:
                    raise ValueError(f"Job is not paused (status: {status})")
            else:  # prioritize
                job["priority"] = int(job.get("priority") or 0) + 10
                if status == "queued":
                    job["message"] = f"Queued (priority {job['priority']})"
            snapshot = self._snapshot(job)
            self._cond.notify_all()
        # Outside the job table lock: a pausing job only notices after it
        # released the state lock (it checks between steps, not while holding
        # the table lock).
        threading.Thread(target=self._wait_until_paused, args=(job_id,), daemon=True).start()
        return snapshot

    def _wait_until_paused(self, job_id: str) -> None:
        with _STATE_LOCK:
            pass
        with self._lock:
            job = self._jobs.get(job_id)
            if job is not None and job["status"] == "pausing":
                # The job finished between the request and its next step.
                job["pause_requested"] = False
                if job.get("finished_at"):
                    job["message"] = str(job.get("message") or "").replace("Pausing… ", "")

    # -- internals ----------------------------------------------------------

    def _snapshot(self, job: dict[str, Any]) -> dict[str, Any]:
        copy = dict(job)
        copy["log"] = list(job["log"])
        copy["params"] = dict(job["params"])
        return copy

    def _trim_history(self) -> None:
        while len(self._order) > self._max_history:
            oldest = self._order[0]
            if self._jobs.get(oldest, {}).get("status") in (
                "queued",
                "running",
                "paused",
                "pausing",
                "cancelling",
            ):
                break
            self._order.pop(0)
            self._jobs.pop(oldest, None)

    def _ensure_workers(self) -> None:
        # Retiring workers are dropped (their loop exits once they are no
        # longer listed); freshly started threads report is_alive() False for
        # a moment and must not be removed.
        # Never trust Thread.is_alive() while spawning (a thread started in
        # this call reports False until it gets its ident). Keep surplus
        # threads: each worker checks its own index in _worker_loop and the
        # surplus ones exit by themselves.
        keep = list(self._workers)
        while len(self._workers) < self._max_parallel:
            index = len(self._workers)
            worker = threading.Thread(
                target=self._worker_loop,
                args=(index,),
                name=f"slagersor-jobs-{index + 1}",
                daemon=True,
            )
            self._workers.append(worker)
            worker.start()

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

    def _next_job(self, exclude: set[str] | None = None) -> dict[str, Any] | None:
        """Pick the next runnable job (priority first); caller holds the lock."""
        running = [
            job
            for job in self._jobs.values()
            if job["status"] in ("running", "cancelling", "pausing")
        ]
        if any(not _job_parallel(str(job["kind"])) for job in running):
            # An exclusive job is active: nothing else may start.
            return None
        me = threading.get_ident()
        candidates = [
            job
            for job in self._jobs.values()
            if job["status"] == "queued" and job.get("released_by") != me
        ]
        if not candidates:
            return None
        candidates.sort(
            key=lambda job: (-int(job.get("priority") or 0), self._order.index(job["id"]))
        )
        # An exclusive job waits until every parallel job finished.
        for job in candidates:
            if _job_parallel(str(job["kind"])):
                return job
            if not running:
                return job
        return None

    def _check_control(self, job_id: str) -> None:
        """Raise when the operator paused/cancelled the running job.

        Never touch the job table lock here: control() may be waiting for the
        job to acknowledge the pause, and a control request may arrive while
        the worker holds the job table lock (see ``_wake_workers``).
        """
        with _CONTROL_LOCK:
            job = self._jobs.get(job_id)
            if job is None:
                raise JobCancelled("job removed")
            if job.get("cancel_requested"):
                raise JobCancelled("cancelled by the operator")
            if job.get("pause_requested"):
                raise Paused("paused by the operator")

    def _worker_loop(self, index: int = 0) -> None:
        current: str | None = None
        while True:
            with self._cond:
                if index >= self._max_parallel:
                    return
                job = self._next_job()
                if job is None:
                    self._cond.wait(timeout=1.0)
                    continue
                current = str(job["id"])
                job.update(
                    status="running",
                    message="Starting…",
                    started_at=utcnow().isoformat(timespec="seconds") + "Z",
                    last_progress_at=utcnow().isoformat(timespec="seconds") + "Z",
                )
                self._cond.notify_all()
                kind = str(job["kind"])
                params = dict(job["params"])
            control = None
            outcome = None
            error: Exception | None = None
            try:
                with _STATE_LOCK:
                    outcome = self._execute(current, kind, params)
            except JobCancelled as exc:
                control = ("cancelled", str(exc))
            except Paused:
                control = ("paused", None)
            except Exception as exc:  # noqa: BLE001 - report any job failure in job state
                error = exc
            with self._cond:
                if error is not None:
                    self._update(
                        current,
                        status="error",
                        error=f"{type(error).__name__}: {error}",
                        message=f"Failed: {error}",
                        finished_at=utcnow().isoformat(timespec="seconds") + "Z",
                        log=traceback.format_exc(limit=6),
                    )
                elif control and control[0] == "cancelled":
                    self._update(
                        current,
                        status="cancelled",
                        message="Cancelled",
                        finished_at=utcnow().isoformat(timespec="seconds") + "Z",
                    )
                elif control and control[0] == "paused":
                    self._update(
                        current,
                        status="paused",
                        pause_requested=False,
                        cancel_requested=False,
                        message=f"Paused — press Resume to continue ({self._job_message(current)})",
                    )
                else:
                    self._update(
                        current,
                        status="done",
                        result=outcome,
                        finished_at=utcnow().isoformat(timespec="seconds") + "Z",
                    )
                # The worker never re-takes a job it just released: mark it so
                # while both are under the same lock (resume clears the mark).
                if control and control[0] in ("paused", "cancelled"):
                    job["released_by"] = threading.get_ident()
                current = None
                self._cond.notify_all()

    def _job_message(self, job_id: str) -> str:
        return str((self._jobs.get(job_id) or {}).get("message") or "")

    def _worker_update(self, job_id: str, **fields: Any) -> None:
        """Update a job from the worker thread (job table lock only)."""
        self._update(job_id, **fields)

    def _execute(self, job_id: str, kind: str, params: dict[str, Any]) -> dict[str, Any]:
        # The worker holds _STATE_LOCK for the whole job. Anything that wants
        # that lock (listing/selecting a database, rename/delete) is a quick
        # admin action, not a concurrent worker: run it inside the job so those
        # requests wait for the job even with a Pool(1) lock (tests re-enqueue).
        # Parallel jobs all run on the same, already configured catalog, so
        # they share it: taking the lock serially would defeat the parallelism.
        # (The worker already holds _STATE_LOCK for exclusive jobs.)
        return self._run_with_heartbeat(job_id, kind, params)

    def _run_with_heartbeat(
        self, job_id: str, kind: str, params: dict[str, Any]
    ) -> dict[str, Any]:
        stop = threading.Event()
        heartbeat = threading.Thread(
            target=self._heartbeat_loop,
            args=(job_id, stop),
            name=f"slagersor-heartbeat-{job_id}",
            daemon=True,
        )
        heartbeat.start()
        try:
            return self._execute_job(job_id, kind, params)
        finally:
            stop.set()
            heartbeat.join(timeout=2)

    def _heartbeat_loop(self, job_id: str, stop: threading.Event) -> None:
        """Touch last_progress_at while the job makes progress.

        Long provider calls (a 60 s MusicBrainz/Discogs request, a yt-dlp
        search) would otherwise leave the job looking dead; the UI shows the
        last message plus how long ago the job last reported.
        """
        while not stop.wait(2.0):
            with self._lock:
                job = self._jobs.get(job_id)
                if job is not None and job.get("status") == "running":
                    job["last_progress_at"] = utcnow().isoformat(timespec="seconds") + "Z"

    def _execute_job(self, job_id: str, kind: str, params: dict[str, Any]) -> dict[str, Any]:
        if kind == "discover":
            return self._run_discover(job_id, params)
        if kind == "preset":
            return self._run_preset(job_id, params)
        if kind == "enrich":
            return self._run_enrich(job_id, params)
        if kind == "check_audio":
            return self._run_check_audio(job_id, params)
        if kind == "charts_import":
            return self._run_charts_import(job_id, params)
        if kind == "local_import":
            return self._run_local_import(job_id, params)
        if kind == "global_sync":
            return self._run_global_sync(job_id, params)
        if kind == "deezer_gaps":
            return self._run_deezer_gaps(job_id, params)
        if kind == "source_check":
            return self._run_source_check(job_id, params)
        if kind == "clip_redownload":
            return self._run_clip_redownload(job_id, params)
        raise ValueError(f"Unknown job kind: {kind}")

    # -- job implementations ------------------------------------------------

    def _progress(self, job_id: str):
        def callback(done: int, total: int, message: str) -> None:
            self._check_control(job_id)
            self._update(
                job_id,
                done=done,
                total=total,
                message=message,
                log=message,
                last_progress_at=utcnow().isoformat(timespec="seconds") + "Z",
            )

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
                self._check_control(job_id)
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
        cross_check_discogs = bool(params.get("discogs", True))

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
            message=(
                f"Enriching {len(ids)} songs via MusicBrainz"
                + (" + Wikidata" if cross_check else "")
                + (" + Discogs" if cross_check_discogs else "")
            ),
            log=(
                f"Enriching {len(ids)} songs via MusicBrainz"
                + (" + Wikidata" if cross_check else "")
                + (" + Discogs" if cross_check_discogs else "")
            ),
        )
        with Collector() as collector:
            for index, song_id in enumerate(ids, start=1):
                self._check_control(job_id)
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
                            cross_check_discogs=cross_check_discogs,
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
                self._check_control(job_id)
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


    def _run_charts_import(self, job_id: str, params: dict[str, Any]) -> dict[str, Any]:
        sources = [str(item) for item in (params.get("sources") or charts.CHART_SOURCES)]
        years = [int(item) for item in (params.get("years") or [])]
        if not years:
            years = list(range(charts.CHART_MIN_YEAR, charts.CHART_MAX_YEAR + 1))
        scope = str(params.get("scope") or "hu")
        genres = [
            str(item)
            for item in (params.get("genres") or chart_import.DEFAULT_CHART_GENRES)
            if str(item).strip()
        ]
        refresh = bool(params.get("refresh"))
        retry_missing = bool(params.get("retry_missing", True))

        self._update(
            job_id,
            total=0,
            done=0,
            message=f"Scraping charts: {', '.join(sources)}",
            log=f"Scraping charts: {', '.join(sources)} for {years[0]}–{years[-1]}",
        )

        def scrape_progress(done: int, total: int, message: str) -> None:
            self._update(
                job_id,
                done=done,
                total=total,
                message=f"Scraping [{done}/{total}] {message}",
                log=message,
            )

        with ChartSourceClient() as source_client:
            scraped = charts.scrape_charts(
                source_client,
                sources=sources,
                years=years,
                refresh=refresh,
                progress=scrape_progress,
            )
        coverage = scraped["coverage"]
        rows = scraped["rows"]
        for source, info in coverage["sources"].items():
            self._update(
                job_id,
                log=(
                    f"{source}: {len(info.get('fetched_years') or [])} years, "
                    f"{info.get('entry_count', 0)} rows; missing years: "
                    f"{_compact_years(info.get('missing_years') or []) or 'none'}"
                ),
            )
        missing_all = _compact_years(coverage.get("missing_years") or [])
        self._update(
            job_id,
            message=(
                f"Scraped {len(rows)} chart rows; missing years: {missing_all or 'none'}"
            ),
            log=f"Missing years: {missing_all or 'none'}",
        )
        if not rows:
            message = f"No chart rows scraped; missing years: {missing_all or 'none'}"
            self._update(job_id, done=0, total=0, message=message, log=message)
            return {
                "coverage": coverage,
                "import": None,
                "message": message,
            }

        self._update(
            job_id,
            total=len(rows),
            done=0,
            message=f"Importing {len(rows)} chart rows through Deezer + catalog…",
            log=f"Importing {len(rows)} chart rows",
        )

        def import_progress(done: int, total: int, message: str) -> None:
            self._update(
                job_id,
                done=done,
                total=total,
                message=message,
                log=message,
            )

        with Collector() as collector, session_scope() as session:
            summary = chart_import.import_chart_rows(
                session,
                collector,
                rows,
                scope=scope,
                genres=genres,
                retry_missing=retry_missing,
                refresh=refresh,
                progress=import_progress,
            )
        for warning in summary.get("warnings") or []:
            self._update(job_id, log=f"warning: {warning}")
        message = summary["message"]
        if missing_all:
            message += f"; missing years: {missing_all}"
        self._update(job_id, message=message, log=message)
        return {
            "coverage": coverage,
            "import": summary,
            "message": message,
        }

    def _run_local_import(self, job_id: str, params: dict[str, Any]) -> dict[str, Any]:
        values = [str(item) for item in (params.get("files") or []) if str(item).strip()]
        if not values:
            values = [
                str(spec["filename"])
                for spec in local_lists.available_local_files()
                if spec["exists"]
            ]
        paths: list[Path] = []
        for value in values:
            try:
                paths.append(local_lists.resolve_local_file(value))
            except ValueError as exc:
                raise ValueError(str(exc)) from exc
        if not paths:
            raise ValueError("No local list files found")
        scope = params.get("scope") or None
        genres = [
            str(item)
            for item in (params.get("genres") or chart_import.DEFAULT_CHART_GENRES)
            if str(item).strip()
        ]
        refresh = bool(params.get("refresh"))
        retry_missing = bool(params.get("retry_missing", True))
        enrich = bool(params.get("enrich", True))
        self._update(
            job_id,
            total=len(paths),
            done=0,
            message=f"Importing local lists: {', '.join(path.name for path in paths)}",
            log=f"Local list import: {', '.join(str(path) for path in paths)}",
        )
        with Collector() as collector, session_scope() as session:
            result = local_lists.import_local_lists(
                session,
                collector,
                paths,
                scope=scope,
                genres=genres,
                refresh=refresh,
                retry_missing=retry_missing,
                enrich=enrich,
                database_name=global_store.current_database_label(),
                progress=self._progress(job_id),
            )
        for file_report in result.get("files") or []:
            report = file_report.get("report") or {}
            coverage = report.get("coverage") or {}
            summary = file_report.get("import") or {}
            self._update(
                job_id,
                log=(
                    f"{file_report.get('filename')}: read {report.get('rows_read', 0)}, "
                    f"valid {report.get('valid_rows', 0)}, invalid {report.get('invalid_rows', 0)}, "
                    f"duplicates merged {report.get('duplicates_removed', 0)}"
                ),
            )
            if report.get("rejected"):
                self._update(job_id, log=f"{file_report.get('filename')} rejected: {report.get('reason')}")
            for source, info in (coverage.get("sources") or {}).items():
                missing = _compact_years(info.get("missing_years") or [])
                self._update(
                    job_id,
                    log=(
                        f"{source}: {info.get('entry_count', 0)} entries; "
                        f"missing years: {missing or 'none'}"
                    ),
                )
            for error in coverage.get("errors") or []:
                self._update(job_id, log=f"warning: {error}")
            if summary.get("entries_total"):
                self._update(job_id, log=str(summary.get("message") or ""))
        if result.get("enrich"):
            enrichment = result["enrich"]
            counts = ", ".join(
                f"{key}={value}" for key, value in sorted((enrichment.get("summary") or {}).items())
            )
            self._update(
                job_id,
                log=(
                    f"Enrichment: processed {enrichment.get('processed', 0)} songs"
                    + (f" ({counts})" if counts else "")
                ),
            )
        message = result["message"]
        self._update(
            job_id,
            done=len(paths),
            total=len(paths),
            message=message,
            log=message,
        )
        return result

    def _run_deezer_gaps(self, job_id: str, params: dict[str, Any]) -> dict[str, Any]:
        from .. import game

        database = str(params.get("database") or params.get("database_name") or "")
        result = game.repair_deezer_gaps(
            database,
            limit=params.get("limit"),
            progress=self._progress(job_id),
        )
        repaired = result.get("repaired") or []
        message = (
            f"Deezer gaps ({database}): {len(repaired)} repaired, "
            f"{len(result.get('failed') or [])} still missing, {result.get('attempted', 0)} attempted"
        )
        self._update(job_id, done=result["attempted"], total=result["attempted"], message=message, log=message)
        result["message"] = message
        return result

    def _run_source_check(self, job_id: str, params: dict[str, Any]) -> dict[str, Any]:
        """Link songs to Deezer / MusicBrainz / Discogs (missing-link repair)."""
        from .. import link_sources

        provider = str(params.get("provider") or "deezer")
        database = str(params.get("database") or "")
        # The endpoint validates the target against the selection; the worker
        # runs on whatever catalog the session is bound to.
        active = global_store.current_database_label()
        self._update(
            job_id,
            message=f"{provider}: scanning for missing links",
            log=f"Missing-link check for {provider} in {active}",
        )
        result = link_sources.repair(
            provider,
            database=active,
            limit=params.get("limit"),
            song_ids=params.get("song_ids") or None,
            only_missing_year=bool(params.get("only_missing_year")),
            identify=bool(params.get("identify")),
            progress=lambda done, total, message: self._progress(job_id)(done, total, message),
            checkpoint=lambda: self._check_control(job_id),
        )
        message = result["message"]
        self._update(
            job_id,
            done=result["attempted"],
            total=result["attempted"],
            message=message,
            log=message,
        )
        return result

    def _run_clip_redownload(self, job_id: str, params: dict[str, Any]) -> dict[str, Any]:
        """Re-download the audio of clips whose video/offset is already stored."""
        from ..collector import clips

        # The endpoint validates the target against the selection; the worker
        # runs on whatever catalog the session is bound to.
        database = str(params.get("database") or "")
        active = global_store.current_database_label()
        only_missing = bool(params.get("only_missing_clips", True))
        song_ids = [int(item) for item in (params.get("song_ids") or [])] or None
        with session_scope() as session:
            stmt = (
                select(Song)
                .join(SongClip, SongClip.song_id == Song.id)
                .where(
                    SongClip.provider == "youtube",
                    SongClip.video_id.is_not(None),
                    SongClip.start_s.is_not(None),
                    SongClip.status.in_(("candidate", "error", "pending", "ready")),
                )
                .order_by(Song.id)
            )
            if song_ids:
                stmt = stmt.where(Song.id.in_(song_ids))
            rows = list(
                session.scalars(stmt.execution_options(populate_existing=True)).all()
            )
            todo: list[dict[str, Any]] = []
            for song in rows:
                clip = next(
                    (item for item in song.clips if item.provider == "youtube" and item.video_id),
                    None,
                )
                if clip is None:
                    continue
                has_file = bool(clip.path and Path(str(clip.path)).exists())
                if clip.status == "ready" and has_file and only_missing:
                    continue
                todo.append(
                    {
                        "song_id": song.id,
                        "title": song.title,
                        "artist": song.artist,
                        "video_id": str(clip.video_id),
                        "video_title": clip.video_title,
                        "start_s": float(clip.start_s or 0.0),
                        "length_s": float(clip.length_s or clips.CLIP_LENGTH_S),
                    }
                )
            if not rows:
                self._update(job_id, message="No stored clip video ids")
                return {"database": active, "attempted": 0, "downloaded": [], "failed": [], "skipped": []}
            self._update(
                job_id,
                total=len(todo),
                done=0,
                message=f"Re-downloading {len(todo)} clip(s) from stored video ids",
                log=f"Clip re-download for {active}: {len(todo)} song(s) with a stored video id",
            )
            downloaded: list[dict[str, Any]] = []
            failed: list[dict[str, Any]] = []
            for index, item in enumerate(todo, start=1):
                self._check_control(job_id)
                label = f"{item['artist']} — {item['title']}"
                try:
                    result = clips.download_known_video(
                        item["song_id"],
                        item["video_id"],
                        start_s=item["start_s"],
                        length_s=item["length_s"],
                        video_title=item["video_title"],
                    )
                    target = session.scalar(
                        select(SongClip).where(
                            SongClip.song_id == item["song_id"],
                            SongClip.provider == "youtube",
                        )
                    )
                    if target is not None:
                        target.status = "ready"
                        target.path = result.path
                        target.start_s = result.start_s
                        target.length_s = result.length_s
                        target.error = None
                        target.finished_at = utcnow()
                    session.flush()
                    downloaded.append({**item, "path": result.path})
                    message = f"[{index}/{len(todo)}] OK {label} ← youtube:{item['video_id']}"
                except Exception as exc:  # noqa: BLE001 - keep the batch running
                    failed.append({**item, "error": str(exc)})
                    target = session.scalar(
                        select(SongClip).where(
                            SongClip.song_id == item["song_id"],
                            SongClip.provider == "youtube",
                        )
                    )
                    if target is not None:
                        target.status = "error"
                        target.error = str(exc)
                        target.finished_at = utcnow()
                    session.flush()
                    message = f"[{index}/{len(todo)}] FAIL {label}: {exc}"
                self._update(job_id, done=index, total=len(todo), message=message, log=message)
        summary = (
            f"Clip re-download: {len(downloaded)} done, {len(failed)} failed"
            + (f" ({len(rows) - len(todo)} already have a file)" if only_missing else "")
        )
        self._update(job_id, message=summary, log=summary)
        return {
            "database": active,
            "attempted": len(todo),
            "downloaded": downloaded,
            "failed": failed,
            "skipped": len(rows) - len(todo),
            "message": summary,
        }

    def _run_global_sync(self, job_id: str, params: dict[str, Any]) -> dict[str, Any]:
        database = params.get("database") or global_store.current_database_label()
        with session_scope() as session:
            songs = list(session.scalars(select(Song).order_by(Song.id)).all())
            self._update(
                job_id,
                total=len(songs),
                done=0,
                message=f"Syncing {len(songs)} songs into the global song database",
                log=f"Global sync for {database}: {len(songs)} songs",
            )
            result = global_store.record_many_songs(
                session,
                songs,
                database=database,
            )
        failed = int(result.get("failed") or 0)
        message = f"Global sync: {result['recorded']} songs from {database}"
        if failed:
            message += f", {failed} failed"
        self._update(
            job_id,
            done=len(songs),
            total=len(songs),
            message=message,
            log=message,
        )
        result["total"] = len(songs)
        result["message"] = message
        return result


def _compact_years(years: list[int]) -> str:
    values = sorted({int(year) for year in years})
    if not values:
        return ""
    ranges: list[str] = []
    start = prev = values[0]
    for year in values[1:]:
        if year == prev + 1:
            prev = year
            continue
        ranges.append(f"{start}-{prev}" if start != prev else str(start))
        start = prev = year
    ranges.append(f"{start}-{prev}" if start != prev else str(start))
    return ", ".join(ranges)


# Background jobs activate the console database, so the party game holds this
# lock while it reads the catalogs / writes its session, and a job holds it for
# its whole run. Plain threads only (no nesting), so RLock is not needed.
_STATE_LOCK = threading.Lock()
# Read-only endpoints (song list/detail, stats, meta) take this instead: a
# running job may not block browsing the catalog. Engine switches take both.
_READ_LOCK = threading.Lock()
# Alembic upgrades and engine reconfiguration must not overlap a read.
MIGRATION_LOCK = threading.Lock()
# Guards the pause/cancel flags only (never taken by the job table lock).
_CONTROL_LOCK = threading.Lock()

PARALLEL_KINDS = (
    "discover",
    "preset",
    "enrich",
    "check_audio",
    "source_check",
    "deezer_gaps",
)
job_manager = JobManager()
