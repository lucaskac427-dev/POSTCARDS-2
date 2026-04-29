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
    expected_seconds: int = 180,
    provider_label: str = "",
    job_label: str = "",
) -> None:
    """Launch *target_fn* in a background thread.

    *target_fn* must return a ``latest_video_run``-shaped dict on success
    or raise on failure.  *extra_steps* is an optional list of
    ``{"fn": callable, "label": str}`` dicts that run after the main
    generation (e.g. stabilization, WebM export).

    ``expected_seconds`` is a rough estimate of how long the underlying
    provider usually takes end-to-end.  It's used ONLY for UX — the
    progress curve in ``update_task_progress`` hits ~90 % at
    ``expected_seconds`` elapsed, so the bar feels lively instead of
    inching forward over a flat 600 s baseline.  Grok typically
    wants ~180 s, Kling ~300 s, Sora ~150 s, Veo ~180 s, Seedance
    ~240 s.  Pick the per-provider value at the call site.

    ``provider_label`` / ``job_label`` let the monitor show a nice
    "Grok · ~3 min typical" subtitle without guessing.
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
        "error_traceback": None,
        "started_at": time.time(),
        "last_update_at": time.time(),
        "thread": None,
        "cancel_requested": False,
        "expected_seconds": max(10, int(expected_seconds)),
        "provider_label": str(provider_label or ""),
        "job_label": str(job_label or ""),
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
            # Keep the traceback for debugging, but expose only the
            # human-readable message in ``error`` so the UI doesn't
            # paste a stack trace into ``st.error``. Worker code that
            # raises ``RuntimeError("…friendly message…")`` should now
            # surface to users as just that friendly message; the
            # traceback is still accessible via ``error_traceback``.
            tb_text = traceback.format_exc()
            msg = str(exc).strip() or exc.__class__.__name__
            with _lock:
                if _tasks.get(session_id) is not task_record:
                    return
                task_record["status"] = "failed"
                task_record["progress"] = 1.0
                task_record["message"] = "Failed"
                task_record["error"] = msg
                task_record["error_traceback"] = tb_text

    thread = threading.Thread(target=_run, daemon=True)
    task_record["thread"] = thread
    with _lock:
        _tasks[session_id] = task_record
    thread.start()


def update_task_progress(session_id: str, message: str) -> None:
    """Called from within the generation thread to push status text.

    Progress is a **calibrated exponential** curve shaped so the bar
    reaches ~88 % at the task's ``expected_seconds`` mark, then
    asymptotes toward ~97 % past that.  Rationale: users trust
    a bar that moves visibly within the expected window and slows
    down when the job is running long.  The previous linear
    ``elapsed / 600`` curve hit only 35 % after 3 min — for a 3 min
    Grok job that finished AT the 3 min mark, the bar had barely
    budged, and the whole UI felt dead.
    """
    with _lock:
        task = _tasks.get(session_id)
        if task and task["status"] == "running":
            now = time.time()
            elapsed = now - task.get("started_at", now)
            expected = float(task.get("expected_seconds") or 180)
            # f(t) = 1 - 2^(-3 · t / expected); tuned so
            #   f(0)           = 0.00    → bar at  5 %
            #   f(expected/2)  = 0.646   → bar at 64 %
            #   f(expected)    = 0.875   → bar at 86 %  ← key target
            #   f(2·expected)  = 0.984   → bar at 96 %
            # Past the expected mark the bar visibly slows; this
            # reads to users as "still working, just running long"
            # rather than "stuck".  The previous linear curve hit
            # only 35 % at t=180 s for a 3-min Grok job, so the bar
            # had barely moved by the time the video was ready —
            # that's exactly the "feels broken" state the user hit.
            ratio = elapsed / max(1.0, expected)
            frac = 1.0 - (0.5 ** (3.0 * ratio))
            task["progress"] = min(0.97, 0.05 + 0.92 * frac)
            task["message"] = message
            task["last_update_at"] = now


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
            "error_traceback": task.get("error_traceback"),
            "started_at": task.get("started_at", time.time()),
            "last_update_at": task.get("last_update_at", task.get("started_at", time.time())),
            "cancel_requested": bool(task.get("cancel_requested", False)),
            "expected_seconds": int(task.get("expected_seconds") or 180),
            "provider_label": str(task.get("provider_label") or ""),
            "job_label": str(task.get("job_label") or ""),
        }


def request_cancel(session_id: str) -> None:
    """Flag a task so cooperative workers can abort + the monitor marks it stuck."""
    with _lock:
        task = _tasks.get(session_id)
        if task and task.get("status") == "running":
            task["cancel_requested"] = True


def clear_task(session_id: str) -> None:
    with _lock:
        _tasks.pop(session_id, None)


def is_running(session_id: str) -> bool:
    with _lock:
        _reconcile_task_locked(session_id)
        task = _tasks.get(session_id)
        return task is not None and task["status"] == "running"
