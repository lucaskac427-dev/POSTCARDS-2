"""Generate 3D character motion from text via Tencent's HY-Motion 1.0.

We call **Tencent's own public Gradio Space**
(``tencent/HY-Motion-1.0`` on Hugging Face) using the ``gradio_client``
SDK instead of self-deploying.  Tencent pays the GPU bill; we pay
nothing.  If they ever shut the Space down or rate-limit us, the
fallback is to self-deploy to Modal (the model is open source, MIT-ish,
released Dec 30 2025 — see ``ckpts/README.md`` in the upstream repo).

Pipeline:

1. Take a short English text prompt ("a dragon stomps and roars").
2. Send to the Space's ``/generate_motion_func`` endpoint with a fixed
   seed + 3-second duration + standard CFG strength.
3. Receive an array of FBX file paths (on the Space's filesystem,
   surfaced to us as temp file paths the Gradio client downloads).
4. Copy the FBX(s) into ``Animations/3D Models/`` locally.
5. The user takes the FBX → Mesh2Motion (which accepts FBX input) to
   retarget the motion onto their own mesh and export an animated GLB.

This is the realistic v2 path.  Full retargeting + FBX→GLB conversion
inside Studio is its own bigger project — for now we hand the FBX off
to the rigging tool the user already has.

Repo:   https://github.com/Tencent-Hunyuan/HY-Motion-1.0
Space:  https://huggingface.co/spaces/tencent/HY-Motion-1.0
"""

from __future__ import annotations

import os
import shutil
from pathlib import Path
from typing import Any

HYMOTION_SPACE_ID = "tencent/HY-Motion-1.0"

# Endpoint inside the Gradio app.  Confirmed via ``Client.view_api()``.
HYMOTION_ENDPOINT = "/generate_motion_func"

# Defaults — overridable from the UI but these match the Space's own
# defaults so casual prompts behave predictably.
DEFAULT_DURATION_SECONDS = 3.0
DEFAULT_CFG_SCALE = 7.5
DEFAULT_SEED = "42"


class HYMotionError(RuntimeError):
    """Raised when the HY-Motion call fails."""


def generate_motion(
    prompt: str,
    output_dir: str | Path,
    *,
    duration_seconds: float = DEFAULT_DURATION_SECONDS,
    cfg_scale: float = DEFAULT_CFG_SCALE,
    seed: str = DEFAULT_SEED,
    hf_token: str | None = None,
) -> list[Path]:
    """Generate motion from a text prompt; return paths of saved FBX files.

    ``prompt`` should be short English ("under 60 words" per the upstream
    docs) describing the human/character motion.  Returns a list of FBX
    files (typically one) saved to ``output_dir``.

    ``hf_token`` is optional — if your Hugging Face account hits the
    public Space's rate limit, set ``HF_TOKEN`` in the env and pass it
    here for an authenticated request.
    """
    try:
        from gradio_client import Client
    except ImportError as exc:
        raise HYMotionError(
            "gradio_client not installed.  Add `gradio_client` to "
            "requirements.txt and pip install."
        ) from exc

    cleaned = (prompt or "").strip()
    if not cleaned:
        raise HYMotionError("Empty prompt.")

    out_dir = Path(output_dir).resolve()
    out_dir.mkdir(parents=True, exist_ok=True)

    token = hf_token or os.environ.get("HF_TOKEN", "").strip() or None

    try:
        client = Client(HYMOTION_SPACE_ID, hf_token=token, verbose=False)
    except Exception as exc:
        raise HYMotionError(
            f"Could not connect to Hugging Face Space {HYMOTION_SPACE_ID}: {exc}"
        ) from exc

    # Skip the upstream prompt-rewriter step — pass the same string for
    # ``original_text`` and ``rewritten_text``.  The rewrite stage is a
    # cosmetic prompt-engineering helper, not required for inference.
    try:
        result = client.predict(
            cleaned,                # original_text
            cleaned,                # rewritten_text
            str(seed),              # seed_input
            float(duration_seconds),  # motion_duration
            float(cfg_scale),       # cfg_scale
            api_name=HYMOTION_ENDPOINT,
        )
    except Exception as exc:
        raise HYMotionError(f"HY-Motion call failed: {exc}") from exc

    # Result tuple: ( "" , [list of FBX file paths] ) per the API schema.
    fbx_paths_raw: Any = None
    if isinstance(result, (list, tuple)):
        for item in result:
            if isinstance(item, list):
                fbx_paths_raw = item
                break
    elif isinstance(result, list):
        fbx_paths_raw = result

    if not fbx_paths_raw:
        raise HYMotionError(
            f"HY-Motion returned no FBX files.  Raw response: {result!r}"
        )

    saved: list[Path] = []
    for src in fbx_paths_raw:
        # gradio_client downloads remote files to a local temp dir; the
        # path strings it returns are real local paths we can copy.
        src_path = Path(src) if isinstance(src, (str, Path)) else None
        if src_path is None and isinstance(src, dict):
            # Some Gradio versions wrap files as {"name": "/tmp/...", ...}
            name = src.get("name") or src.get("path")
            if name:
                src_path = Path(name)
        if src_path is None or not src_path.exists():
            continue
        dest = out_dir / src_path.name
        shutil.copy2(src_path, dest)
        saved.append(dest)

    if not saved:
        raise HYMotionError(
            "HY-Motion returned file references but none could be copied "
            f"locally.  Raw response: {result!r}"
        )

    return saved
