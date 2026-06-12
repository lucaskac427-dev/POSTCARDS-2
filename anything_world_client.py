"""Animate ANY 3D mesh via the Anything World REST API.

Anything World's pitch: "submit any 3D model, get it back rigged and
animated."  Unlike Mesh2Motion / Mixamo / Meshy (all humanoid-biased),
their pipeline auto-classifies the input mesh (animal / vehicle /
abstract / humanoid) and applies an appropriate skeleton + animation
library.  Works for non-humanoid shapes — fish, snakes, dragons,
vehicles — that nothing else handles.

We talk to their REST API directly (their Python SDK pins aiohttp 3.8
which doesn't build on Python 3.12).  Endpoints:

* ``POST /animate`` — submit a mesh + metadata, returns ``model_id``
* ``GET /user-processed-model`` — long-poll for results

Async ~10 minute processing.  Free tier covers a few models per month
on a personal account, then pay per credit.

Auth:    API key from https://app.anything.world/profile
Docs:    https://anything-world.gitbook.io/anything-world/api/rest-api-references
"""

from __future__ import annotations

import os
import shutil
import tempfile
import time
import urllib.request
from pathlib import Path
from typing import Any

ANYTHING_WORLD_BASE_URL = "https://api.anything.world"
ANIMATE_ENDPOINT = "/animate"
POLL_ENDPOINT = "/user-processed-model"
DEFAULT_TIMEOUT_SECONDS = 900   # 15 minutes — they say jobs take ~10
DEFAULT_POLL_INTERVAL_SECONDS = 8

# Accepted by their API directly.  STL is NOT in this list — we
# auto-convert via mesh_pipeline.export_mesh_as_glb before submit.
SUPPORTED_DIRECT_EXTENSIONS = (".obj", ".glb", ".gltf", ".fbx", ".dae")

# Output formats we'll grab from the polling response.  Animated FBX
# and GLB are both produced by their pipeline — we prefer GLB so it
# slots into our WebAR scene directly via animation-mixer.
PREFERRED_OUTPUT_KEYS = ("glb_animated", "fbx_animated", "glb", "fbx")


class AnythingWorldError(RuntimeError):
    """Raised when the Anything World call fails."""


def has_api_key() -> bool:
    """True if an Anything World API key is configured in the env."""
    return bool(_resolve_key(None))


def _resolve_key(passed: str | None) -> str:
    return (
        passed
        or os.environ.get("ANYTHING_WORLD_API_KEY", "").strip()
        or os.environ.get("AW_API_KEY", "").strip()
    )


def animate_mesh(
    mesh_path: str | Path,
    output_dir: str | Path,
    *,
    model_name: str | None = None,
    model_type: str | None = None,
    auto_classify: bool = True,
    is_symmetric: bool = True,
    auto_rotate: bool = False,
    api_key: str | None = None,
    timeout_seconds: float = DEFAULT_TIMEOUT_SECONDS,
    poll_interval_seconds: float = DEFAULT_POLL_INTERVAL_SECONDS,
    progress_callback=None,
) -> Path:
    """Submit a mesh to Anything World, wait, download the animated GLB.

    Returns the path to the downloaded animated ``.glb``.

    Set ``model_type`` to an explicit class (``"dolphin"``, ``"snake"``,
    ``"car"``) if you know it — gives the AI a head start.  Otherwise
    leave ``model_type=None`` and ``auto_classify=True`` and the
    pipeline figures it out.

    ``progress_callback(stage: str, elapsed_seconds: float)`` is called
    on each poll attempt so the Streamlit UI can update its status
    panel without blocking the main thread.
    """
    try:
        import requests  # type: ignore[import-not-found]
    except ImportError as exc:
        raise AnythingWorldError(
            "requests not installed — should be in requirements.txt."
        ) from exc

    src = Path(mesh_path).resolve()
    if not src.exists():
        raise AnythingWorldError(f"Mesh not found: {src}")

    key = _resolve_key(api_key)
    if not key:
        raise AnythingWorldError(
            "Missing ANYTHING_WORLD_API_KEY.  Get one at "
            "https://app.anything.world/profile and add it to studio/.env."
        )

    out_dir = Path(output_dir).resolve()
    out_dir.mkdir(parents=True, exist_ok=True)

    # ── Convert STL / 3MF / PLY → GLB if needed ──────────────────
    # Their API doesn't accept STL.  We have a local converter via
    # trimesh that produces a normalized GLB ready to ship.
    upload_path = src
    _tmp_dir_obj = None
    if src.suffix.lower() not in SUPPORTED_DIRECT_EXTENSIONS:
        from mesh_pipeline import export_mesh_as_glb
        _tmp_dir_obj = tempfile.TemporaryDirectory(prefix="vz_aw_in_")
        upload_path = Path(_tmp_dir_obj.name) / (src.stem + ".glb")
        export_mesh_as_glb(src, upload_path, file_type=src.suffix.lstrip(".").lower())

    name = (model_name or src.stem)[:60].strip() or "mesh"

    if progress_callback:
        progress_callback("Uploading mesh…", 0.0)

    # ── Submit ───────────────────────────────────────────────────
    try:
        with open(upload_path, "rb") as fh:
            files = {
                "files": (
                    upload_path.name,
                    fh,
                    "model/gltf-binary" if upload_path.suffix.lower() in (".glb", ".gltf") else "application/octet-stream",
                ),
            }
            data: dict[str, str] = {
                "key": key,
                "model_name": name,
                "symmetry": "true" if is_symmetric else "false",
                "auto_classify": "true" if auto_classify else "false",
                "auto_rotate": "true" if auto_rotate else "false",
            }
            if model_type:
                data["model_type"] = model_type.strip()
            resp = requests.post(
                ANYTHING_WORLD_BASE_URL + ANIMATE_ENDPOINT,
                files=files,
                data=data,
                timeout=120,
            )
    finally:
        if _tmp_dir_obj is not None:
            try:
                _tmp_dir_obj.cleanup()
            except Exception:
                pass

    if resp.status_code >= 400:
        raise AnythingWorldError(
            f"Submit failed ({resp.status_code}): {resp.text[:500]}"
        )

    try:
        payload = resp.json()
    except Exception as exc:
        raise AnythingWorldError(
            f"Submit returned non-JSON ({resp.status_code}): {resp.text[:300]}"
        ) from exc

    model_id = payload.get("model_id")
    if not model_id:
        raise AnythingWorldError(
            f"Submit succeeded but no model_id in response: {payload!r}"
        )

    # ── Poll until done ──────────────────────────────────────────
    deadline = time.monotonic() + timeout_seconds
    started = time.monotonic()
    last_payload: dict[str, Any] = {}
    poll_params = {
        "key": key,
        "id": model_id,
        "stage": "formats_conversion_finished",  # ensures FBX + GLB present
    }
    if progress_callback:
        progress_callback(f"Queued (model_id={model_id[:8]}…)", 0.0)

    while time.monotonic() < deadline:
        try:
            poll_resp = requests.get(
                ANYTHING_WORLD_BASE_URL + POLL_ENDPOINT,
                params=poll_params,
                timeout=60,
            )
        except requests.RequestException as exc:
            # Transient network blip — keep polling.
            time.sleep(poll_interval_seconds)
            continue

        elapsed = time.monotonic() - started

        if poll_resp.status_code == 200:
            try:
                last_payload = poll_resp.json()
            except Exception:
                last_payload = {}
            if progress_callback:
                progress_callback(f"Job complete ({elapsed:.0f}s)", elapsed)
            break

        if poll_resp.status_code == 403:
            # Still processing — expected behaviour.
            if progress_callback:
                progress_callback(
                    f"Animating… ({elapsed:.0f}s elapsed, ~10 min typical)",
                    elapsed,
                )
            time.sleep(poll_interval_seconds)
            continue

        # Any other status — surface it.
        raise AnythingWorldError(
            f"Polling failed ({poll_resp.status_code}): {poll_resp.text[:500]}"
        )
    else:
        raise AnythingWorldError(
            f"Timed out after {timeout_seconds}s waiting for model {model_id}.  "
            "The job may still finish — re-poll later with the same model_id."
        )

    # ── Extract a downloadable GLB URL ───────────────────────────
    download_url = _find_animated_glb_url(last_payload)
    if not download_url:
        raise AnythingWorldError(
            "Job finished but no animated GLB found in response.  "
            f"Keys present: {list(last_payload.keys())[:20]}.  "
            "Tell Luke to inspect the full payload."
        )

    dest = out_dir / f"{name}_aw_animated_{int(time.time())}.glb"
    if progress_callback:
        progress_callback(f"Downloading {dest.name}…", time.monotonic() - started)

    with tempfile.NamedTemporaryFile(
        dir=str(dest.parent), delete=False, suffix=".glb.part"
    ) as tmp:
        with urllib.request.urlopen(download_url, timeout=180) as up:
            shutil.copyfileobj(up, tmp, length=1 << 16)
        tmp_path = Path(tmp.name)
    tmp_path.replace(dest)

    if progress_callback:
        progress_callback(f"Saved {dest.name}", time.monotonic() - started)
    return dest


def _find_animated_glb_url(payload: dict[str, Any]) -> str | None:
    """Walk Anything World's response for an animated GLB URL.

    The exact key path varies by API version + stage.  We try a list
    of likely shapes; any URL ending in ``.glb`` wins.
    """
    if not isinstance(payload, dict):
        return None

    # Direct top-level keys some endpoints return
    for key in ("glb_animated", "animated_glb", "model_glb"):
        v = payload.get(key)
        if isinstance(v, str) and v.startswith("http"):
            return v

    # ``model`` field with nested URLs
    model = payload.get("model")
    if isinstance(model, dict):
        for key, val in model.items():
            if "glb" in key.lower() and isinstance(val, str) and val.startswith("http"):
                return val

    # ``files`` array
    for key in ("files", "animated_files", "outputs"):
        files = payload.get(key)
        if isinstance(files, list):
            for f in files:
                if isinstance(f, dict):
                    name = (f.get("name") or "").lower()
                    url = f.get("url") or f.get("path") or f.get("file")
                    if (
                        isinstance(url, str)
                        and url.startswith("http")
                        and name.endswith(".glb")
                    ):
                        return url
                elif isinstance(f, str) and f.lower().endswith(".glb") and f.startswith("http"):
                    return f

    # Last-ditch: scan ALL string values for a URL ending in .glb
    def _walk(node: Any) -> str | None:
        if isinstance(node, str):
            if node.lower().endswith(".glb") and node.startswith("http"):
                return node
            return None
        if isinstance(node, dict):
            for v in node.values():
                found = _walk(v)
                if found:
                    return found
            return None
        if isinstance(node, list):
            for v in node:
                found = _walk(v)
                if found:
                    return found
        return None

    return _walk(payload)
