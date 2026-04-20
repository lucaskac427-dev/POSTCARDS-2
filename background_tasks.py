"""Thread-based background task runner for long-running video generation.

Module-level state persists across Streamlit reruns (the dict lives in the
imported module, not in ``st.session_state``).  Each Streamlit session gets
its own slot keyed by ``session_id``.
"""

from __future__ import annotations

import threading
import time
import traceback
from typing import Any, Callable


_tasks: dict[str, dict[str, Any]] = {}
_lock = threading.Lock()

# If the worker is still marked running but the thread has exited without
# updating status (crash, killed interpreter edge cases), reconcile to failed.
# Wall-clock cap: jobs longer than this are treated as stuck (Sora path aborts ~30 min).
_MAX_VIDEO_TASK_SECONDS = 50 * 60


def _reconcile_task_locked(session_id: str) -> None:
    """Fix zombie ``running`` tasks (dead thread or excessive runtime). Lock held."""
    task = _tasks.get(session_id)
    if not task or task.get("status") != "running":
        return
    thr: threading.Thread | None = task.get("thread")
    started = float(task.get("started_at") or 0)
    elapsed = time.time() - started
    dead = thr is not None and not thr.is_alive()
    stale = elapsed > _MAX_VIDEO_TASK_SECONDS
    if dead:
        task["status"] = "failed"
        task["progress"] = 1.0
        task["message"] = "Failed"
        task["error"] = (
            "Generation stopped unexpectedly (worker thread ended). "
            "Try **Reset stuck job** below, then generate again."
        )
    elif stale:
        task["status"] = "failed"
        task["progress"] = 1.0
        task["message"] = "Failed"
        task["error"] = (
            f"Generation exceeded {_MAX_VIDEO_TASK_SECONDS // 60} minutes and was cleared. "
            "Try again or check your API / network."
        )


def start_video_generation(
    session_id: str,
    target_fn: Callable[..., dict[str, Any]],
    kwargs: dict[str, Any],
    extra_steps: list[dict[str, Any]] | None = None,
) -> None:
    """Launch *target_fn* in a background thread.

    *target_fn* must return a ``latest_video_run``-shaped dict on success
    or raise on failure.  *extra_steps* is an optional list of
    ``{"fn": callable, "label": str}`` dicts that run after the main
    generation (e.g. stabilization, WebM export).
    """
    with _lock:
        _reconcile_task_locked(session_id)
        existing = _tasks.get(session_id)
        if existing and existing.get("status") == "running":
            return

    task_record: dict[str, Any] = {
        "status": "running",
        "progress": 0.05,
        "message": "Starting generation...",
        "result": None,
        "error": None,
        "started_at": time.time(),
        "thread": None,
    }

    def _run() -> None:
        try:
            result = target_fn(**kwargs)
            if extra_steps:
                for step in extra_steps:
                    try:
                        task_record["message"] = step.get("label", "Post-processing...")
                        step["fn"](result)
                    except Exception:
                        pass
            with _lock:
                if _tasks.get(session_id) is not task_record:
                    return
                if task_record.get("status") != "running":
                    return
                task_record["status"] = "completed"
                task_record["progress"] = 1.0
                task_record["message"] = "Done"
                task_record["result"] = result
        except Exception as exc:
            with _lock:
                if _tasks.get(session_id) is not task_record:
                    return
                task_record["status"] = "failed"
                task_record["progress"] = 1.0
                task_record["message"] = "Failed"
                task_record["error"] = f"{exc}\n{traceback.format_exc()}"

    thread = threading.Thread(target=_run, daemon=True)
    task_record["thread"] = thread
    with _lock:
        _tasks[session_id] = task_record
    thread.start()


def update_task_progress(session_id: str, message: str) -> None:
    """Called from within the generation thread to push status text."""
    with _lock:
        task = _tasks.get(session_id)
        if task and task["status"] == "running":
            elapsed = time.time() - task.get("started_at", time.time())
            task["progress"] = min(0.95, 0.05 + elapsed / 600)
            task["message"] = message


def get_task_status(session_id: str) -> dict[str, Any] | None:
    with _lock:
        _reconcile_task_locked(session_id)
        task = _tasks.get(session_id)
        if task is None:
            return None
        return {
            "status": task["status"],
            "progress": task["progress"],
            "message": task["message"],
            "result": task["result"],
            "error": task["error"],
        }


def clear_task(session_id: str) -> None:
    with _lock:
        _tasks.pop(session_id, None)


def is_running(session_id: str) -> bool:
    with _lock:
        _reconcile_task_locked(session_id)
        task = _tasks.get(session_id)
        return task is not None and task["status"] == "running"
