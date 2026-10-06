"""Generation timing telemetry — measured job durations per model.

WHY THIS EXISTS
---------------
Every progress bar in Studio used to guess how long a job would take from a
hardcoded constant (``_SORA_TYPICAL_SECS = 150``, ``3.0 * clip_duration`` for
Grok, etc).  Those guesses were wrong by 3-6x in both directions, so the
"~N min typical" copy under the spinner was noise.

Real measurements taken 2026-08-03:

    grok-imagine-video      (1.0 legacy)  ~285 s for a 15 s clip   (19.0 s/s)
    grok-imagine-video-1.5                 ~90 s for a 15 s clip   ( 6.0 s/s)
    sora-2                                60/98/89 s for 4 s clips (~20.5 s/s)

Note the 3x spread between Grok legacy and Grok 1.5 — a single shared
multiplier can never serve both, which is exactly why the old
``3.0 * duration`` formula was useless.

This module records the ACTUAL wall-clock duration of every generation and
serves ETAs from the measured median.  As the log fills up the estimates
self-correct, and the aggregate becomes the capacity/pricing dataset we need
for the SaaS release (cost per job, p90 latency per model, failure rates).

DESIGN NOTES
------------
* Append-only JSONL — crash-safe, cheap to append, trivial to analyse later.
* NOTHING here may ever raise into a generation path.  Every public function
  is wrapped so a telemetry bug can never kill a user's render.  Fail silent,
  fall back to seeds.
* Durations are normalised to *seconds of wall clock per second of output*
  so an ETA for a 12 s clip is derivable from observations of 4 s clips.
  Image jobs have no output duration, so they record absolute seconds.
"""
from __future__ import annotations

import json
import os
import statistics
import tempfile
from datetime import datetime
from pathlib import Path
from typing import Any

LOG_PATH = Path(__file__).resolve().parent / "generation_timings.jsonl"

# Only the most recent N observations per model feed the estimate, so a
# provider speeding up (or degrading) is reflected quickly instead of being
# drowned out by months of stale history.
RECENT_WINDOW = 20

# Minimum real observations before measurements outrank the seeded values.
MIN_OBSERVATIONS = 3

# Seeded seconds-of-wall-clock per second-of-output, from the measurements in
# the module docstring.  Used until MIN_OBSERVATIONS real samples land.
SEED_SECONDS_PER_OUTPUT_SECOND: dict[str, float] = {
    "grok-imagine-video":                    19.0,   # 1.0 legacy — measured
    "grok-imagine-video-1.5":                 6.0,   # 1.5 GA     — measured
    "sora-2":                                20.5,   # measured (4 s clips)
    "sora-2-pro":                            30.0,   # unverified
    "kling-v2-6":                            30.0,   # unverified (old constant)
    "veo-3.1-generate-preview":              22.5,   # unverified (old constant)
    "veo-3.0-generate-001":                  22.5,   # unverified
    "bytedance/seedance-2.0/image-to-video":  8.0,   # unverified
}

# Absolute-seconds seeds for jobs with no output duration (images, meshes).
SEED_ABSOLUTE_SECONDS: dict[str, float] = {}

# Global fallback when a model is completely unknown.
DEFAULT_SECONDS_PER_OUTPUT_SECOND = 15.0
DEFAULT_ABSOLUTE_SECONDS = 90.0

_TS_FORMAT = "%Y%m%d_%H%M%S"


# ── internals ──────────────────────────────────────────────────────────────
def _parse_run_timestamp(value: Any) -> datetime | None:
    """Parse the ``YYYYmmdd_HHMMSS`` stamp minted at job start."""
    if not isinstance(value, str):
        return None
    try:
        return datetime.strptime(value.strip(), _TS_FORMAT)
    except (ValueError, TypeError):
        return None


def _read_all() -> list[dict[str, Any]]:
    if not LOG_PATH.exists():
        return []
    rows: list[dict[str, Any]] = []
    try:
        with LOG_PATH.open("r", encoding="utf-8") as fh:
            for line in fh:
                line = line.strip()
                if not line:
                    continue
                try:
                    rows.append(json.loads(line))
                except json.JSONDecodeError:
                    continue  # tolerate a torn final line
    except OSError:
        return []
    return rows


def _append(row: dict[str, Any]) -> None:
    """Append one JSONL row. Creates the file if absent."""
    LOG_PATH.parent.mkdir(parents=True, exist_ok=True)
    with LOG_PATH.open("a", encoding="utf-8") as fh:
        fh.write(json.dumps(row, separators=(",", ":")) + "\n")


def _observations(api_model: str, *, per_second: bool) -> list[float]:
    key = "seconds_per_output_second" if per_second else "elapsed_seconds"
    vals = [
        r[key]
        for r in _read_all()
        if r.get("api_model") == api_model
        and r.get("status") == "completed"
        and isinstance(r.get(key), (int, float))
        and r[key] > 0
    ]
    return vals[-RECENT_WINDOW:]


# ── public API ─────────────────────────────────────────────────────────────
def record(
    *,
    kind: str,
    provider: str,
    api_model: str,
    elapsed_seconds: float,
    clip_seconds: float | None = None,
    status: str = "completed",
    model_label: str = "",
    extra: dict[str, Any] | None = None,
) -> None:
    """Log one generation. Never raises."""
    try:
        if elapsed_seconds is None or elapsed_seconds <= 0:
            return
        row: dict[str, Any] = {
            "logged_at": datetime.now().isoformat(timespec="seconds"),
            "kind": kind,
            "provider": provider,
            "api_model": api_model,
            "model_label": model_label,
            "status": status,
            "elapsed_seconds": round(float(elapsed_seconds), 2),
        }
        if clip_seconds:
            row["clip_seconds"] = float(clip_seconds)
            row["seconds_per_output_second"] = round(
                float(elapsed_seconds) / float(clip_seconds), 3
            )
        if extra:
            row["extra"] = extra
        _append(row)
    except Exception:
        pass  # telemetry must never break a render


def record_from_metadata(payload: dict[str, Any]) -> None:
    """Derive a timing row from a generation metadata payload. Never raises.

    Elapsed is ``now - payload['timestamp']`` because
    ``build_video_export_paths`` mints that stamp at job start and this runs
    at completion, so the delta is true wall-clock time including queue wait.
    """
    try:
        if not isinstance(payload, dict):
            return
        started = _parse_run_timestamp(payload.get("timestamp"))
        if started is None:
            return
        elapsed = (datetime.now() - started).total_seconds()
        # Guard against absurd values (clock skew, resumed/edited runs).
        if elapsed <= 0 or elapsed > 4 * 60 * 60:
            return

        api_model = str(payload.get("api_model") or "").strip()
        if not api_model:
            return

        status = str(payload.get("video_status") or "completed").strip()
        # Only "running" placeholders are skipped — those get rewritten on
        # completion and would otherwise log a near-zero duration.
        if status == "running":
            return

        clip = payload.get("duration_seconds")
        clip_seconds = float(clip) if isinstance(clip, (int, float)) and clip else None

        record(
            kind="video" if clip_seconds else "image",
            provider=str(payload.get("provider") or ""),
            api_model=api_model,
            model_label=str(payload.get("model_label") or ""),
            elapsed_seconds=elapsed,
            clip_seconds=clip_seconds,
            status=status,
            extra={
                k: payload[k]
                for k in ("resolution_label", "output_size", "chroma_key_name",
                          "motion_intensity", "product_type")
                if k in payload
            },
        )
    except Exception:
        pass


def typical_seconds(
    api_model: str,
    clip_seconds: float | None = None,
    fallback: float | None = None,
) -> float:
    """Best estimate of wall-clock seconds for a job. Never raises.

    Prefers the median of recent measured runs; falls back to the seeded
    rate, then to ``fallback``/global default.
    """
    try:
        if clip_seconds:
            obs = _observations(api_model, per_second=True)
            if len(obs) >= MIN_OBSERVATIONS:
                return max(5.0, statistics.median(obs) * float(clip_seconds))
            rate = SEED_SECONDS_PER_OUTPUT_SECOND.get(
                api_model, DEFAULT_SECONDS_PER_OUTPUT_SECOND
            )
            return max(5.0, rate * float(clip_seconds))

        obs = _observations(api_model, per_second=False)
        if len(obs) >= MIN_OBSERVATIONS:
            return max(5.0, statistics.median(obs))
        if api_model in SEED_ABSOLUTE_SECONDS:
            return SEED_ABSOLUTE_SECONDS[api_model]
        return float(fallback) if fallback else DEFAULT_ABSOLUTE_SECONDS
    except Exception:
        return float(fallback) if fallback else DEFAULT_ABSOLUTE_SECONDS


def summary() -> list[dict[str, Any]]:
    """Per-model aggregates. For the timings dashboard / SaaS capacity math."""
    try:
        rows = _read_all()
        by: dict[str, list[dict[str, Any]]] = {}
        for r in rows:
            by.setdefault(str(r.get("api_model") or "?"), []).append(r)

        out: list[dict[str, Any]] = []
        for model, items in sorted(by.items()):
            done = [i for i in items if i.get("status") == "completed"]
            secs = [i["elapsed_seconds"] for i in done
                    if isinstance(i.get("elapsed_seconds"), (int, float))]
            rates = [i["seconds_per_output_second"] for i in done
                     if isinstance(i.get("seconds_per_output_second"), (int, float))]
            entry: dict[str, Any] = {
                "api_model": model,
                "label": next((i.get("model_label") for i in items if i.get("model_label")), ""),
                "provider": next((i.get("provider") for i in items if i.get("provider")), ""),
                "runs": len(items),
                "completed": len(done),
            }
            if secs:
                entry["median_seconds"] = round(statistics.median(secs), 1)
                entry["min_seconds"] = round(min(secs), 1)
                entry["max_seconds"] = round(max(secs), 1)
                if len(secs) >= 2:
                    entry["p90_seconds"] = round(
                        sorted(secs)[max(0, int(len(secs) * 0.9) - 1)], 1
                    )
            if rates:
                entry["median_sec_per_output_sec"] = round(statistics.median(rates), 2)
            out.append(entry)
        return out
    except Exception:
        return []


def format_summary() -> str:
    """Human-readable table — for CLI checks and the eventual admin page."""
    rows = summary()
    if not rows:
        return "No generation timings logged yet."
    head = f"{'MODEL':<40} {'RUNS':>5} {'OK':>4} {'MEDIAN':>9} {'P90':>8} {'S/OUT-S':>9}"
    lines = [head, "-" * len(head)]
    for r in rows:
        med = f"{r['median_seconds']:.0f}s" if "median_seconds" in r else "—"
        p90 = f"{r['p90_seconds']:.0f}s" if "p90_seconds" in r else "—"
        rate = f"{r['median_sec_per_output_sec']:.1f}x" if "median_sec_per_output_sec" in r else "—"
        lines.append(
            f"{r['api_model'][:40]:<40} {r['runs']:>5} {r['completed']:>4} "
            f"{med:>9} {p90:>8} {rate:>9}"
        )
    return "\n".join(lines)
