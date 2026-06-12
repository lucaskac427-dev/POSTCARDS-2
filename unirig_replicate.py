"""Auto-rig 3D meshes via UniRig on Replicate.

UniRig (SIGGRAPH 2025, VAST-AI + Tsinghua) is an open-source unified
auto-rigging model that handles **arbitrary** 3D meshes — humanoid,
animal, fictional, abstract.  We don't host it ourselves — community
member ``aaronjmars`` ships it as a Replicate model that the Replicate
Python SDK can call directly.

Costs ~$0.073 per call (about 13 runs per dollar), typically returns in
under a minute.  Requires a ``REPLICATE_API_TOKEN`` in the environment.

Repo:    https://github.com/VAST-AI-Research/UniRig
Hosted:  https://replicate.com/aaronjmars/unirig-ai
"""

from __future__ import annotations

import json
import os
import shutil
import tempfile
import urllib.request
from pathlib import Path
from typing import Any, BinaryIO

# Replicate model slug.  The trailing ``:version`` is optional — if
# omitted, Replicate uses the latest published version.  Pin a version
# hash here if you want deploy-stable rigging behaviour.
UNIRIG_MODEL = "aaronjmars/unirig-ai"

# Common input field names tried in order if a schema mismatch error
# surfaces.  Most mesh-input Replicate models use one of these.
COMMON_INPUT_FIELD_NAMES = ("model_file", "input_mesh", "mesh", "file", "model")

# Supported input extensions — UniRig accepts most common mesh formats.
SUPPORTED_INPUT_EXTENSIONS = (".glb", ".obj", ".fbx", ".ply", ".stl")


class UniRigError(RuntimeError):
    """Raised when the UniRig API call fails."""


def has_api_token() -> bool:
    """True if a ``REPLICATE_API_TOKEN`` is configured in the environment."""
    return bool(os.environ.get("REPLICATE_API_TOKEN", "").strip())


def auto_rig(
    mesh_path: str | Path,
    output_path: str | Path,
    *,
    input_field_name: str | None = None,
    extra_input: dict[str, Any] | None = None,
    api_token: str | None = None,
) -> Path:
    """Auto-rig ``mesh_path`` via UniRig.  Writes the result to ``output_path``.

    Returns the resolved ``output_path``.

    ``input_field_name`` is the schema field UniRig expects for the mesh.
    If ``None``, we try the common candidates in
    :data:`COMMON_INPUT_FIELD_NAMES` and raise on schema errors so we can
    pin the right name for future calls.

    Pass arbitrary additional kwargs through ``extra_input`` (e.g.,
    ``{"target_skeleton": "humanoid"}``) — they get merged into the
    Replicate input dict.
    """
    try:
        import replicate as _rep
    except ImportError as exc:
        raise UniRigError(
            "Replicate SDK not installed.  Add `replicate` to "
            "requirements.txt and run pip install."
        ) from exc

    src = Path(mesh_path).resolve()
    if not src.exists():
        raise UniRigError(f"Mesh file not found: {src}")
    if src.suffix.lower() not in SUPPORTED_INPUT_EXTENSIONS:
        raise UniRigError(
            f"Unsupported mesh format: {src.suffix}. "
            f"UniRig accepts: {', '.join(SUPPORTED_INPUT_EXTENSIONS)}"
        )

    token = (api_token or os.environ.get("REPLICATE_API_TOKEN", "")).strip()
    if not token:
        raise UniRigError(
            "Missing REPLICATE_API_TOKEN.  Add it to studio/.env or pass via api_token=..."
        )
    os.environ["REPLICATE_API_TOKEN"] = token

    candidate_names = (
        (input_field_name,) if input_field_name else COMMON_INPUT_FIELD_NAMES
    )

    last_error: Exception | None = None
    output: Any = None
    used_field = None
    for field in candidate_names:
        try:
            with open(src, "rb") as fh:
                input_payload: dict[str, Any] = {field: fh}
                if extra_input:
                    input_payload.update(extra_input)
                output = _rep.run(UNIRIG_MODEL, input=input_payload)
            used_field = field
            break
        except Exception as exc:
            last_error = exc
            err_str = str(exc).lower()
            # 422 schema validation errors mention the bad field; try the
            # next candidate.  Other errors (auth, billing, timeouts) we
            # bubble immediately.
            if (
                "unprocessable" in err_str
                or "extra inputs are not permitted" in err_str
                or "field required" in err_str
                or "validation" in err_str
            ):
                continue
            raise UniRigError(str(exc)) from exc

    if output is None:
        raise UniRigError(
            "All candidate input field names failed against UniRig.  "
            f"Tried: {', '.join(candidate_names)}.  "
            f"Last error: {last_error}"
        )

    # Replicate output is typically:
    # - a URL string
    # - a list of URL strings
    # - a Replicate FileOutput object with ``.url``
    # - a dict with a "url" / "output" key
    url = _resolve_output_url(output)
    if not url:
        raise UniRigError(
            f"UniRig returned an unexpected output shape: {type(output).__name__} → {output!r}"
        )

    dest = Path(output_path).resolve()
    dest.parent.mkdir(parents=True, exist_ok=True)
    _download_to(url, dest)

    return dest


def _resolve_output_url(output: Any) -> str | None:
    """Walk Replicate's output shapes to find a URL string."""
    if output is None:
        return None
    if isinstance(output, str) and output.startswith(("http://", "https://")):
        return output
    if isinstance(output, list):
        for item in output:
            url = _resolve_output_url(item)
            if url:
                return url
        return None
    if isinstance(output, dict):
        for key in ("url", "output", "rigged_model", "result"):
            if key in output:
                url = _resolve_output_url(output[key])
                if url:
                    return url
        return None
    # Replicate FileOutput objects expose .url
    url_attr = getattr(output, "url", None)
    if isinstance(url_attr, str):
        return url_attr
    return None


def _download_to(url: str, dest: Path, *, chunk_size: int = 1 << 16) -> None:
    """Stream the URL to ``dest``.  Atomic via tempfile + rename."""
    with tempfile.NamedTemporaryFile(
        delete=False, dir=str(dest.parent), suffix=dest.suffix + ".part"
    ) as tmp:
        with urllib.request.urlopen(url, timeout=120) as resp:
            shutil.copyfileobj(resp, tmp, length=chunk_size)
        tmp_path = Path(tmp.name)
    tmp_path.replace(dest)


def fetch_model_schema(api_token: str | None = None) -> dict[str, Any]:
    """Return the OpenAPI input schema for the pinned UniRig model.

    Useful for surfacing the *real* required input field name in the UI
    once we have a token.  Not called automatically (extra round-trip).
    """
    try:
        import replicate as _rep
    except ImportError as exc:
        raise UniRigError(
            "Replicate SDK not installed."
        ) from exc

    token = (api_token or os.environ.get("REPLICATE_API_TOKEN", "")).strip()
    if not token:
        raise UniRigError("Missing REPLICATE_API_TOKEN.")
    os.environ["REPLICATE_API_TOKEN"] = token

    model = _rep.models.get(UNIRIG_MODEL)
    versions = list(model.versions.list())
    if not versions:
        raise UniRigError(f"No versions published for {UNIRIG_MODEL}.")
    latest = versions[0]
    return latest.openapi_schema or {}
