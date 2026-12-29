"""Job queue behaviour: parallelism, priorities, pause/resume/cancel.

The admin endpoints enqueue into the console's queue (its worker threads start
when the app module is imported); these helpers talk to that same instance.
"""

import threading
import time

from slagersor.server import jobs as jobs_module

from .joblog import jobs_by_id, parallel, wait_finished, wait_status


def swapped(monkeypatch, name: str, function) -> None:
    """Install a fake runner for one job kind on the console's queue class."""
    from slagersor.server.jobs import JobManager

    monkeypatch.setattr(JobManager, name, function, raising=False)


def test_exclusive_import_waits_for_running_repair(client, monkeypatch):
    manager = parallel(1)
    seen: list[str] = []
    started = threading.Event()
    release = threading.Event()

    def fake_source(self, job_id, params):
        seen.append(f"src:{params.get('provider')}")
        started.set()
        release.wait(5)
        return {"ok": True}

    def fake_local_import(self, job_id, params):
        seen.append("import")
        return {"ok": True}

    swapped(monkeypatch, "_run_source_check", fake_source)
    swapped(monkeypatch, "_run_local_import", fake_local_import)
    try:
        first = client.post("/api/links/deezer/repair", json={}).json()
        assert "id" in first, first
        assert started.wait(5)
        exclusive = client.post("/api/lists/import", json={"files": ["billboard"]}).json()
        assert exclusive["kind"] == "local_import"
        # The exclusive import waits behind the running repair.
        wait_status(client, exclusive["id"], "queued")
    finally:
        release.set()
    finished = wait_finished(client, [first["id"], exclusive["id"]])
    assert finished[first["id"]]["status"] == "done"
    assert finished[exclusive["id"]]["status"] == "done"
    assert jobs_module._job_parallel("source_check") is True
    assert jobs_module._job_parallel("local_import") is False
    assert seen == ["src:deezer", "import"], seen


def test_pause_resume_cancel(client, monkeypatch):
    manager = parallel(1)
    started = threading.Event()
    gates: dict[str, threading.Event] = {}

    def fake_source(self, job_id, params):
        gate = threading.Event()
        gates[job_id] = gate
        started.set()
        for _ in range(500):
            self._check_control(job_id)
            if gate.wait(0.02):
                return {"provider": params.get("provider")}
        return {"provider": params.get("provider")}

    swapped(monkeypatch, "_run_source_check", fake_source)
    first = client.post("/api/links/deezer/repair", json={}).json()
    assert "id" in first, first
    assert started.wait(5)
    resumed = client.post(f"/api/jobs/{first['id']}/control", json={"action": "resume"}).json()
    assert resumed["status"] in ("running", "pausing")
    paused = client.post(f"/api/jobs/{first['id']}/control", json={"action": "pause"}).json()
    assert paused["status"] in ("pausing", "paused")
    wait_status(client, first["id"], "paused")

    second = client.post("/api/links/deezer/repair", json={}).json()
    assert "id" in second, second
    time.sleep(0.2)
    status = jobs_by_id(client)[second["id"]]["status"]
    assert status in ("queued", "running"), status

    cancelled = client.post(f"/api/jobs/{second['id']}/control", json={"action": "cancel"}).json()
    assert cancelled["status"] in ("cancelled", "cancelling")
    resumed = client.post(f"/api/jobs/{first['id']}/control", json={"action": "resume"}).json()
    assert resumed["status"] == "queued"
    gates.setdefault(first["id"], threading.Event()).set()
    finished = wait_finished(client, [first["id"]])
    assert finished[first["id"]]["status"] == "done"
    assert jobs_by_id(client)[second["id"]]["status"] == "cancelled"


def test_cancel_running_job_stops_it(client, monkeypatch):
    parallel(1)
    started = threading.Event()

    def fake_source(self, job_id, params):
        started.set()
        for _ in range(500):
            self._check_control(job_id)
            time.sleep(0.02)
        return {"ok": True}

    swapped(monkeypatch, "_run_source_check", fake_source)
    job = client.post("/api/links/discogs/repair", json={}).json()
    assert started.wait(5)
    client.post(f"/api/jobs/{job['id']}/control", json={"action": "cancel"})
    finished = wait_finished(client, [job["id"]])
    assert finished[job["id"]]["status"] == "cancelled", finished[job["id"]]


def test_prioritize_moves_a_queued_job_first(client, monkeypatch):
    parallel(1)
    order: list[str] = []
    started = threading.Event()

    def fake_sync(self, job_id, params):
        order.append("sync")
        started.set()
        for _ in range(500):
            self._check_control(job_id)
            time.sleep(0.02)
        return {}

    def fake_source(self, job_id, params):
        order.append(str(params.get("provider")))
        return {}

    swapped(monkeypatch, "_run_global_sync", fake_sync)
    swapped(monkeypatch, "_run_source_check", fake_source)
    sync = client.post("/api/global/sync", json={}).json()
    assert started.wait(5)
    first = client.post("/api/links/deezer/repair", json={}).json()
    second = client.post("/api/links/musicbrainz/repair", json={}).json()
    client.post(f"/api/jobs/{second['id']}/control", json={"action": "prioritize"})
    finished = wait_finished(client, [sync["id"], first["id"], second["id"]])
    assert finished[sync["id"]]["status"] == "done"
    # The prioritized job runs right after the running one, before the first.
    assert order == ["sync", "musicbrainz", "deezer"], order


def test_job_settings_endpoint(client):
    manager, _ = __import__("slagersor.server.main", fromlist=["x"]).job_manager, None
    response = client.post("/api/jobs/settings", json={"max_parallel": 2})
    assert response.status_code == 200
    assert response.json()["max_parallel"] == 2
    assert client.get("/api/jobs/settings").json()["max_parallel"] == 2
    assert client.post("/api/jobs/settings", json={"max_parallel": 99}).status_code == 422
    parallel(1)
