import threading
import time
from typing import Any

from slagersor.server import main as console
from slagersor.server import jobs as jobs_module


def take_control() -> tuple[Any, Any]:
    """The job queue the admin endpoints actually enqueue into.

    The console binds the queue at import time; use that same instance so the
    test and the API talk to one queue regardless of other test modules.
    """
    manager = console.job_manager
    return manager, console


def parallel(value: int) -> Any:
    manager, _ = take_control()
    manager.configure(max_parallel=value)
    deadline = time.time() + 10
    while time.time() < deadline:
        if manager.running_count() == 0:
            break
        time.sleep(0.05)
    manager.clear_finished()
    return manager


def jobs_by_id(client) -> dict[str, dict]:
    return {item["id"]: item for item in client.get("/api/jobs").json()["items"]}


def wait_status(client, job_id: str, status: str, timeout: float = 5.0) -> dict:
    deadline = time.time() + timeout
    last = None
    while time.time() < deadline:
        last = jobs_by_id(client).get(job_id)
        if last is not None and last["status"] == status:
            return last
        time.sleep(0.02)
    raise AssertionError(f"job {job_id} never reached {status}: {last}")


def wait_finished(client, ids: list[str], timeout: float = 15.0) -> dict[str, dict]:
    deadline = time.time() + timeout
    while time.time() < deadline:
        items = jobs_by_id(client)
        if all(items.get(job_id, {}).get("status") in ("done", "error", "cancelled") for job_id in ids):
            return items
        time.sleep(0.02)
    raise AssertionError(f"jobs did not finish: {ids} — {jobs_by_id(client)}")
