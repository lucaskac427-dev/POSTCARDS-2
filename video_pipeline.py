from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
import subprocess
from typing import Any

import shutil as _shutil

from PIL import Image

from utils import (
    OUTPUTS_VIDEO_DIR,
    sanitize_filename_base,
)


def _get_ffmpeg_exe() -> str:
    """Return the path to the best available FFmpeg binary.

    Prefers a system-installed FFmpeg (e.g. Homebrew) over the imageio_ffmpeg
    bundled binary because the system build typically has better VP9 alpha
    support and more recent bug-fixes.
    """
    system = _shutil.which("ffmpeg")
    if system:
        return system
    try:
        import imageio_ffmpeg
        return imageio_ffmpeg.get_ffmpeg_exe()
    except Exception as exc:
        raise RuntimeError(
            "FFmpeg is required but not found. Install via `brew install ffmpeg` "
            "or `pip install imageio-ffmpeg`."
        ) from exc


VIDEO_STAGE_SIZE = (1792, 1024)
VIDEO_MODEL_OPTIONS = {
    "sora-2": {
        "label": "Sora 2",
        "provider": "OpenAI",
        "api_model": "sora-2",
        "enabled": True,
        "note": "OpenAI Sora 2 video generation.",
    },
    "veo-3-1": {
        "label": "Veo 3.1",
        "provider": "Google",
        "api_model": "veo-3.1-generate-preview",
        "enabled": True,
        "note": "Google Veo 3.1 through the Gemini API. Requires GEMINI_API_KEY.",
    },
    "kling-v2-6-pro": {
        "label": "Kling 2.6 Pro",
        "provider": "Kling",
        "api_model": "kling-v2-6",
        "kling_mode": "pro",
        "enabled": True,
        "note": "Kling 2.6 Pro quality. Requires KLING_ACCESS_KEY + KLING_SECRET_KEY.",
    },
    "grok-imagine-video": {
        "label": "Grok Video",
        "provider": "xAI",
        # Upgraded 1.0 → 1.5 on 2026-06-12 (then on the -preview alias).
        # Repointed to the canonical GA id on 2026-08-03 after 1.5 went
        # generally available 2026-06-16.  It's a drop-in
        # replacement for 1.0 with better motion + ambient audio baked into
        # every render at no extra latency.  UI label stays "Grok Video" so
        # any persisted session state keeps selecting the same option.
        "api_model": "grok-imagine-video-1.5",
        "enabled": True,
        "note": "xAI Grok Imagine Video 1.5 (GA). 480p/720p/1080p. Requires XAI_API_KEY.",
    },
    "grok-imagine-video-1.0-legacy": {
        "label": "Grok Video 1.0 (legacy)",
        "provider": "xAI",
        # Kept as an explicit fallback so we can A/B against 1.5 or
        # regenerate prior 1.0 runs deterministically.  Not the default —
        # the new "Grok Video" option above lands on 1.5.
        "api_model": "grok-imagine-video",
        "enabled": True,
        "note": "Original Grok Imagine Video 1.0. Use when 1.5 fails or for A/B.",
    },
    "seedance-2": {
        "label": "Seedance 2.0",
        "provider": "fal",
        "api_model": "bytedance/seedance-2.0/image-to-video",
        "enabled": True,
        "note": "ByteDance Seedance 2.0 via fal.ai. Requires FAL_KEY.",
    },
}
# Default duration steps for providers that accept the full set (e.g. OpenAI Sora).
VIDEO_DURATION_OPTIONS = [4, 8, 12, 16, 20]

# Allowed clip lengths depend on the remote API. Keys match `api_model` in VIDEO_MODEL_OPTIONS.
VIDEO_DURATION_OPTIONS_BY_API_MODEL: dict[str, list[int]] = {
    # OpenAI Sora (sora-2 / sora-2-pro): API + SDK only accept 4, 8, 12 — not 16 or 20.
    "sora-2": [4, 8, 12],
    "sora-2-pro": [4, 8, 12],
    # xAI Grok Imagine Video: duration is clamped to 15s in app; UI omits unsupported steps.
    # 1.5 preview accepts the same 1–15 s range as 1.0 per xAI docs.
    "grok-imagine-video": [4, 8, 12, 15],
    "grok-imagine-video-1.5": [4, 8, 12, 15],
    "kling-v2-6": [5, 10],
    "bytedance/seedance-2.0/image-to-video": [5, 8, 10, 12, 15],
    # Google Veo (Gemini API): typically 4–8s per generation for image-to-video.
    "veo-3.0-generate-001": [4, 6, 8],
    "veo-3.1-generate-preview": [4, 6, 8],
}

VIDEO_MOTION_OPTIONS = ["Subtle", "Medium", "High"]
VIDEO_CAMERA_MOTION_OPTIONS = ["None"]
VIDEO_RESOLUTION_OPTIONS_BY_MODEL = {
    "sora-2": ["720p"],
    "sora-2-pro": ["720p", "1080p"],
    "nano-banana": ["720p", "1080p", "4K"],
    "veo-3.0-generate-001": ["720p", "1080p", "4K"],
    "veo-3.1-generate-preview": ["720p", "1080p", "4K"],
    # xAI docs: "480p: Standard definition, faster processing (default)"
    # 480p is marked as the default AND faster option.  720p is available
    # for higher-quality renders when speed is not a concern.  1.5 preview
    # supports the same two tiers per the xAI 1.5 release notes.
    "grok-imagine-video": ["480p", "720p"],
    # 1080p added 2026-08-03 — xAI shipped native 1080p for Imagine Video 1.5
    # in Aug 2026.  NOTE: keep 720p as the default for AR overlays — the
    # overlay.mp4 ships inside the gallery and a bigger file directly slows
    # first-scan time on iOS.  Use 1080p only for hero/marketing renders.
    "grok-imagine-video-1.5": ["480p", "720p", "1080p"],
    "kling-v2-6": ["720p", "1080p"],
    "bytedance/seedance-2.0/image-to-video": ["480p", "720p"],
}
VIDEO_SIZE_BY_MODEL_AND_RESOLUTION = {
    ("sora-2", "720p"): "1280x720",
    ("sora-2-pro", "720p"): "1280x720",
    ("sora-2-pro", "1080p"): "1792x1024",
    ("nano-banana", "720p"): "1280x720",
    ("nano-banana", "1080p"): "1920x1080",
    ("nano-banana", "4K"): "3840x2160",
    ("veo-3.0-generate-001", "720p"): "1280x720",
    ("veo-3.0-generate-001", "1080p"): "1920x1080",
    ("veo-3.0-generate-001", "4K"): "3840x2160",
    ("veo-3.1-generate-preview", "720p"): "1280x720",
    ("veo-3.1-generate-preview", "1080p"): "1920x1080",
    ("veo-3.1-generate-preview", "4K"): "3840x2160",
    ("grok-imagine-video", "480p"): "848x480",
    ("grok-imagine-video", "720p"): "1280x720",
    ("grok-imagine-video-1.5", "480p"): "848x480",
    ("grok-imagine-video-1.5", "720p"): "1280x720",
    ("grok-imagine-video-1.5", "1080p"): "1920x1080",
    ("kling-v2-6", "720p"): "1280x720",
    ("kling-v2-6", "1080p"): "1920x1080",
    ("bytedance/seedance-2.0/image-to-video", "480p"): "864x496",
    ("bytedance/seedance-2.0/image-to-video", "720p"): "1280x720",
}
OPENAI_VIDEO_SIZE_OPTIONS_BY_MODEL = {
    "sora-2": ["1280x720", "720x1280"],
    "sora-2-pro": ["1792x1024", "1280x720", "1024x1792", "720x1280"],
}
OPENAI_VIDEO_SIZE_OPTIONS = OPENAI_VIDEO_SIZE_OPTIONS_BY_MODEL["sora-2"]
GOOGLE_VIDEO_SIZE_OPTIONS_BY_MODEL = {
    "nano-banana": ["1280x720", "1920x1080", "3840x2160"],
    "veo-3.0-generate-001": ["1280x720", "1920x1080", "3840x2160"],
    "veo-3.1-generate-preview": ["1280x720", "1920x1080", "3840x2160"],
}
XAI_VIDEO_SIZE_OPTIONS_BY_MODEL = {
    "grok-imagine-video": ["848x480", "1280x720"],
    "grok-imagine-video-1.5": ["848x480", "1280x720", "1920x1080"],
}
KLING_VIDEO_SIZE_OPTIONS_BY_MODEL = {
    "kling-v2-6": ["1280x720", "1920x1080"],
}
FAL_VIDEO_SIZE_OPTIONS_BY_MODEL = {
    "bytedance/seedance-2.0/image-to-video": ["1280x720", "864x496"],
}
# "Super light gray" is a solid pale neutral. True ~1% gray over white is ~#fefefe and
# does not chroma-key reliably; this hex stays light on screen but distinct enough to key.
CHROMA_KEY_OPTIONS = {
    "Super light gray": "#ebebeb",
    "Green screen": "#00ff00",
    "Purple screen": "#a020f0",
    "Blue screen": "#0057ff",
    "Red screen": "#ff0033",
    # Orange + Magenta added 2026-06-20 for scenes with warm tones (red
    # tongues, salmon skin) or gray-dominant compositions where the
    # standard chroma colours overlap the subject palette.  Orange is
    # uniquely absent from cold/winter scenes (auroras, snow, husky fur);
    # neon magenta is uniquely absent from anything natural — use that
    # one as the safe-default when in doubt.
    "Orange screen": "#ff7700",
    "Magenta screen": "#ff00ff",
    "Yellow screen": "#ffff00",
    "Gray screen": "#808080",
    "Black screen": "#000000",
    "White screen": "#ffffff",
}


@dataclass(frozen=True)
class VideoExportPaths:
    file_base: str
    folder_name: str
    generation_dir: Path
    stage_reference_path: Path
    video_path: Path
    thumbnail_path: Path
    metadata_path: Path
    timestamp: str


def get_video_model_labels() -> list[str]:
    return [model["label"] for model in VIDEO_MODEL_OPTIONS.values()]


def get_video_model_by_label(label: str) -> dict[str, Any]:
    for key, model in VIDEO_MODEL_OPTIONS.items():
        if model["label"] == label:
            return {"id": key, **model}
    first_key = next(iter(VIDEO_MODEL_OPTIONS))
    return {"id": first_key, **VIDEO_MODEL_OPTIONS[first_key]}


def get_video_size_options_for_model(model_details: dict[str, Any]) -> list[str]:
    api_model = str(model_details.get("api_model", "sora-2"))
    if model_details.get("provider") == "Google":
        return GOOGLE_VIDEO_SIZE_OPTIONS_BY_MODEL.get(api_model, ["1280x720"])
    if model_details.get("provider") == "xAI":
        return XAI_VIDEO_SIZE_OPTIONS_BY_MODEL.get(api_model, ["1280x720"])
    if model_details.get("provider") == "Kling":
        return KLING_VIDEO_SIZE_OPTIONS_BY_MODEL.get(api_model, ["1280x720"])
    if model_details.get("provider") == "fal":
        return FAL_VIDEO_SIZE_OPTIONS_BY_MODEL.get(api_model, ["1280x720"])
    return OPENAI_VIDEO_SIZE_OPTIONS_BY_MODEL.get(api_model, OPENAI_VIDEO_SIZE_OPTIONS)


def get_video_resolution_options_for_model(model_details: dict[str, Any]) -> list[str]:
    api_model = str(model_details.get("api_model", "sora-2"))
    return VIDEO_RESOLUTION_OPTIONS_BY_MODEL.get(api_model, ["720p"])


def get_video_duration_options_for_model(model_details: dict[str, Any]) -> list[int]:
    """Return allowed duration (seconds) choices for the selected video model."""
    api_model = str(model_details.get("api_model", "sora-2"))
    if api_model in VIDEO_DURATION_OPTIONS_BY_API_MODEL:
        return list(VIDEO_DURATION_OPTIONS_BY_API_MODEL[api_model])
    return list(VIDEO_DURATION_OPTIONS)


def resolve_video_output_size(model_details: dict[str, Any], resolution_label: str) -> str:
    api_model = str(model_details.get("api_model", "sora-2"))
    return VIDEO_SIZE_BY_MODEL_AND_RESOLUTION.get(
        (api_model, resolution_label),
        get_video_size_options_for_model(model_details)[0],
    )


def parse_video_size(size_label: str) -> tuple[int, int]:
    try:
        width_text, height_text = size_label.lower().split("x", 1)
        return int(width_text), int(height_text)
    except Exception:
        return VIDEO_STAGE_SIZE


def ar_stage_canvas_size(
    art_w: int,
    art_h: int,
    scene_scale: float | None = None,
) -> tuple[int, int]:
    """Return the SQUARE canvas dimensions for a given artwork size.

    A square canvas is used instead of the old landscape (1792×1024) because:
    - Portrait postcards filled only ~24 % of the 1792 px width, which caused
      AI models to zoom in on the small subject and fill the empty space.
    - A square canvas keeps the long side at ``scene_scale`` of the canvas,
      so portrait postcards fill ~42 % of the canvas WIDTH and ~55 % of the
      HEIGHT — a much more balanced composition that dramatically reduces the
      zoom tendency.

    The AR overlay scale values are derived from this canvas:
      scale_x = canvas_side / art_w    (e.g. ~2.39 for 1000×1316 at 0.55)
      scale_y = canvas_side / art_h    (≈ 1.818 = 1/scene_scale)
    """
    from chroma_pipeline import CHROMA_CANVAS_SCENE_SCALE_DEFAULT
    ss = scene_scale if scene_scale is not None else CHROMA_CANVAS_SCENE_SCALE_DEFAULT
    long_side = max(art_w, art_h)
    side = max(64, int(round(long_side / ss)))
    return (side, side)


def create_ar_stage_reference(
    postcard_image: Image.Image,
    chroma_hex: str,
    stage_size: tuple[int, int] | None = None,  # None = auto square canvas
    postcard_height_ratio: float = 0.68,  # kept for API compat, unused
) -> Image.Image:
    """Create a square AR reference canvas with chroma breakout space.

    A square canvas (side = art_long_side / scene_scale) is used so:
    - Portrait postcards fill ~42 % of canvas width (vs ~24 % landscape),
      drastically reducing AI model zoom tendency.
    - The canvas is balanced: equal chroma space above/below, generous
      left/right chroma for subjects to extend into.
    - No UV crop or aspect-ratio correction is needed in the AR viewer —
      the square video maps cleanly to the square AR plane.

    Resulting AR overlay scale values (store these per-experience):
      scale_x = canvas_side / art_w   (e.g. 2.39 for 1000×1316 at ss=0.55)
      scale_y = canvas_side / art_h   (≈ 1.818 = 1/scene_scale)
    """
    del postcard_height_ratio
    from chroma_pipeline import (
        CHROMA_CANVAS_SCENE_SCALE_DEFAULT,
        prepare_chroma_canvas,
    )
    art_w, art_h = postcard_image.size
    canvas = stage_size if stage_size else ar_stage_canvas_size(
        art_w, art_h, CHROMA_CANVAS_SCENE_SCALE_DEFAULT
    )
    return prepare_chroma_canvas(
        postcard_image,
        chroma_hex,
        canvas_size=canvas,
        scene_scale=CHROMA_CANVAS_SCENE_SCALE_DEFAULT,
    )


def create_sticker_ar_stage_reference(
    sticker_image: Image.Image,
    chroma_hex: str,
    stage_size: tuple[int, int] = VIDEO_STAGE_SIZE,
    sticker_height_ratio: float = 0.62,  # kept for API compat, unused
) -> Image.Image:
    """Sticker-aware chroma canvas with dark-border scrubbing.

    Delegates to :func:`chroma_pipeline.prepare_chroma_canvas_sticker`,
    which repaints any edge-connected dark halo (common on die-cut
    PNG exports) in the chroma color before the sticker hits the
    canvas.  Uses landscape canvas matching :func:`create_ar_stage_reference`.
    """
    del sticker_height_ratio
    from chroma_pipeline import (
        CHROMA_CANVAS_SCENE_SCALE_STICKER,
        prepare_chroma_canvas_sticker,
    )
    return prepare_chroma_canvas_sticker(
        sticker_image,
        chroma_hex,
        canvas_size=stage_size,
        scene_scale=CHROMA_CANVAS_SCENE_SCALE_STICKER,
    )


XAI_PROMPT_CHAR_LIMIT = 4096


def build_ar_video_prompt(
    user_prompt: str,
    chroma_name: str,
    source_label: str,
    motion_intensity: str = "Medium",
    loop_mode: bool = False,
    ar_safe_framing: bool = True,
    asset_type: str = "Postcard",
    intense_ar_animation: bool = False,
    provider: str = "",
    interactive_breakout: bool = False,
    **_kwargs: Any,
) -> str:
    """Build the AR-video prompt, routing to the best builder per provider.

    xAI Grok responds disproportionately well to uppercase labeled
    blocks (``CAMERA:``, ``BACKDROP:``) — we ship that variant for
    Grok and the standard pop-out prompt for everyone else (Sora,
    Veo, Kling, Seedance).  Both variants live in
    :mod:`chroma_pipeline` so the full "no spill, hard edges,
    breakout" ruleset stays in one place.
    """
    from chroma_pipeline import build_popout_prompt, build_popout_prompt_grok

    normalized_asset_type = str(asset_type or "Postcard")
    _at = normalized_asset_type.lower()
    if _at == "sticker":
        asset_label = "sticker"
    elif "screen" in _at and "print" in _at:
        asset_label = "screen print"
    else:
        asset_label = "postcard"

    builder = build_popout_prompt_grok if provider == "xAI" else build_popout_prompt

    composed = builder(
        user_prompt=user_prompt,
        chroma_hex_or_name=chroma_name,
        source_label=source_label,
        asset_type=asset_label,
        motion_intensity=motion_intensity,
        loop_mode=loop_mode,
        ar_safe_framing=ar_safe_framing,
        intense_breakout=bool(intense_ar_animation),
        interactive_breakout=bool(interactive_breakout),
    )
    # Seedance's prompt window cuts off around 2000 chars — keep a safe
    # ceiling for every provider except Grok (which gets 4096).
    if provider == "xAI":
        return composed[:XAI_PROMPT_CHAR_LIMIT]
    return composed[:1950]
def build_video_export_paths(
    base_name_input: str,
    output_dir: Path = OUTPUTS_VIDEO_DIR,
) -> VideoExportPaths:
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    base = sanitize_filename_base(base_name_input) or "ar_postcard_animation"
    folder_name = _versioned_folder_name(base, output_dir)
    generation_dir = output_dir / folder_name
    generation_dir.mkdir(parents=True, exist_ok=False)
    file_base = f"{base}_{timestamp}"
    return VideoExportPaths(
        file_base=file_base,
        folder_name=folder_name,
        generation_dir=generation_dir,
        stage_reference_path=generation_dir / f"{file_base}_stage_reference.png",
        video_path=generation_dir / f"{file_base}_animation.mp4",
        thumbnail_path=generation_dir / f"{file_base}_thumbnail.png",
        metadata_path=generation_dir / f"{file_base}_metadata.json",
        timestamp=timestamp,
    )


def _build_chroma_removal_filter(
    chroma_value: str,
    similarity: float = 0.22,
    blend: float = 0.06,
    despill_mix: float = 0.60,
    erode_radius: int = 2,
    smooth_radius: int = 1,
) -> str:
    """Build a multi-stage FFmpeg filter string that removes a chroma-key color
    and produces a clean YUVA420P output with minimal fringe.

    Pipeline stages:
    1. ``colorkey`` — broad initial key with generous similarity to catch
       compression-blurred edges that a tight key would miss.
    2. **Despill** — neutralize residual chroma tint on semi-transparent edge
       pixels.  Uses ``colorchannelmixer`` to push the dominant chroma channel
       toward the average of the other two (green-screen default; auto-adapts
       for blue or red).
    3. **Alpha erosion** — shrink the alpha matte by ``erode_radius`` pixels
       with ``erosion`` to eat the 1-2 px halo that survives the key.
    4. **Alpha smoothing** — gentle box blur on the alpha plane only so the
       eroded edge isn't staircase-jaggy.
    5. ``format=yuva420p`` — ready for VP9 alpha encode.
    """
    r, g, b = (
        int(chroma_value[0:2], 16),
        int(chroma_value[2:4], 16),
        int(chroma_value[4:6], 16),
    )
    dominant = max((r, "r"), (g, "g"), (b, "b"), key=lambda x: x[0])[1]

    if dominant == "g":
        despill = (
            f"colorchannelmixer="
            f"rr=1:rg=0:rb=0:"
            f"gr={despill_mix / 2}:gg={1 - despill_mix}:gb={despill_mix / 2}:"
            f"br=0:bg=0:bb=1"
        )
    elif dominant == "b":
        despill = (
            f"colorchannelmixer="
            f"rr=1:rg=0:rb=0:"
            f"gr=0:gg=1:gb=0:"
            f"br={despill_mix / 2}:bg={despill_mix / 2}:bb={1 - despill_mix}"
        )
    else:
        despill = (
            f"colorchannelmixer="
            f"rr={1 - despill_mix}:rg={despill_mix / 2}:rb={despill_mix / 2}:"
            f"gr=0:gg=1:gb=0:"
            f"br=0:bg=0:bb=1"
        )

    stages = [
        f"colorkey=0x{chroma_value}:{similarity}:{blend}",
        despill,
    ]

    if erode_radius > 0:
        stages.append(
            f"erosion=threshold0=255:threshold1=255:threshold2=255:threshold3={erode_radius * 64}"
            f":radius={erode_radius}"
        )

    if smooth_radius > 0:
        box_size = smooth_radius * 2 + 1
        stages.append(f"boxblur=luma_radius=0:chroma_radius=0:alpha_radius={box_size}:alpha_power=1")

    stages.append("format=yuva420p")
    return ",".join(stages)


def stabilize_ar_video(
    video_path: Path | str,
    stage_reference_path: Path | str,
    chroma_hex: str,
    output_path: Path | str | None = None,
) -> Path:
    """Pin the postcard to its original position by correcting per-frame drift.

    Uses template matching against the stage reference to detect how much
    the model moved/scaled the postcard in each frame, then applies an
    inverse affine warp so the postcard lands back in the exact original
    spot.  Revealed edges are filled with the chroma key color.

    Key improvements over naive per-frame matching:
    - Reference is rescaled to match the actual video resolution.
    - Corrections use a proper 3-point affine (scale around the detected
      center, then translate) instead of separate scale-at-center + shift.
    - Temporal EMA smoothing eliminates frame-to-frame jitter.

    If *output_path* is None the input file is overwritten in place.
    Returns the path to the stabilized video.
    """
    try:
        import cv2
        import numpy as np
    except ImportError as exc:
        raise RuntimeError(
            "AR stabilization requires opencv-python and numpy. "
            "Run `pip install opencv-python numpy` then restart."
        ) from exc

    video_path = Path(video_path)
    stage_reference_path = Path(stage_reference_path)
    if output_path is None:
        final_output = video_path
    else:
        final_output = Path(output_path)
    final_output.parent.mkdir(parents=True, exist_ok=True)

    ref_bgr = cv2.imread(str(stage_reference_path), cv2.IMREAD_COLOR)
    if ref_bgr is None:
        raise FileNotFoundError(f"Stage reference not found: {stage_reference_path}")

    chroma_bgr = tuple(
        int(chroma_hex.lstrip("#")[i : i + 2], 16) for i in (4, 2, 0)
    )

    cap = cv2.VideoCapture(str(video_path))
    if not cap.isOpened():
        raise RuntimeError(f"Cannot open video: {video_path}")

    fps = cap.get(cv2.CAP_PROP_FPS) or 24.0
    frame_w = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH))
    frame_h = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))

    ref_h_orig, ref_w_orig = ref_bgr.shape[:2]
    if ref_w_orig != frame_w or ref_h_orig != frame_h:
        ref_bgr = cv2.resize(ref_bgr, (frame_w, frame_h), interpolation=cv2.INTER_AREA)
    ref_gray = cv2.cvtColor(ref_bgr, cv2.COLOR_BGR2GRAY)

    # Template must be the POSTCARD itself, not a fixed inset of the canvas.
    # A fixed inset is mostly flat chroma, and TM_CCOEFF_NORMED over a
    # near-uniform patch returns noise - the match then falls under the
    # confidence floor every frame and the whole pass silently no-ops.
    _cb, _cg, _cr = chroma_bgr
    _diff = (
        np.abs(ref_bgr[:, :, 0].astype(np.int32) - _cb)
        + np.abs(ref_bgr[:, :, 1].astype(np.int32) - _cg)
        + np.abs(ref_bgr[:, :, 2].astype(np.int32) - _cr)
    )
    _card = (_diff > 60).astype(np.uint8) * 255
    _card = cv2.morphologyEx(_card, cv2.MORPH_OPEN, np.ones((5, 5), np.uint8))
    _cnts, _ = cv2.findContours(_card, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    if _cnts:
        _x, _y, _w, _h = cv2.boundingRect(max(_cnts, key=cv2.contourArea))
    else:  # reference had no detectable card - fall back to a centre crop
        _x, _y = int(frame_w * 0.30), int(frame_h * 0.20)
        _w, _h = int(frame_w * 0.40), int(frame_h * 0.60)

    template = ref_gray[_y : _y + _h, _x : _x + _w]
    tmpl_h, tmpl_w = template.shape[:2]

    expected_cx = _x + tmpl_w / 2.0
    expected_cy = _y + tmpl_h / 2.0

    tmp_path = final_output.with_suffix(".stabilized.mp4")
    fourcc = cv2.VideoWriter_fourcc(*"mp4v")
    writer = cv2.VideoWriter(str(tmp_path), fourcc, fps, (frame_w, frame_h))

    # Finer sweep: observed model drift is ~0-10% growth, so search mostly
    # below 1.0 (frame must shrink to match the reference card).
    scales = [round(1.0 - i * 0.01, 3) for i in range(0, 16)] + [1.01, 1.02, 1.03]

    MIN_MATCH_CONFIDENCE = 0.30
    EMA_ALPHA = 0.35

    smooth_dx = 0.0
    smooth_dy = 0.0
    smooth_scale = 1.0
    last_good_dx = 0.0
    last_good_dy = 0.0
    last_good_scale = 1.0

    while True:
        ok, frame = cap.read()
        if not ok:
            break

        frame_gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)

        best_val = -1.0
        best_cx = expected_cx
        best_cy = expected_cy
        best_scale = 1.0

        for s in scales:
            scaled_w = max(1, int(frame_w * s))
            scaled_h = max(1, int(frame_h * s))
            if scaled_w <= tmpl_w or scaled_h <= tmpl_h:
                continue
            resized = cv2.resize(frame_gray, (scaled_w, scaled_h), interpolation=cv2.INTER_AREA)
            result = cv2.matchTemplate(resized, template, cv2.TM_CCOEFF_NORMED)
            _, max_val, _, max_loc = cv2.minMaxLoc(result)
            if max_val > best_val:
                best_val = max_val
                found_cx = (max_loc[0] + tmpl_w / 2.0) / s
                found_cy = (max_loc[1] + tmpl_h / 2.0) / s
                best_cx = found_cx
                best_cy = found_cy
                best_scale = s

        if best_val < MIN_MATCH_CONFIDENCE:
            raw_dx = last_good_dx
            raw_dy = last_good_dy
            raw_scale = last_good_scale
        else:
            raw_dx = expected_cx - best_cx
            raw_dy = expected_cy - best_cy
            raw_scale = best_scale
            last_good_dx = raw_dx
            last_good_dy = raw_dy
            last_good_scale = raw_scale

        smooth_dx = EMA_ALPHA * raw_dx + (1 - EMA_ALPHA) * smooth_dx
        smooth_dy = EMA_ALPHA * raw_dy + (1 - EMA_ALPHA) * smooth_dy
        smooth_scale = EMA_ALPHA * raw_scale + (1 - EMA_ALPHA) * smooth_scale

        if abs(smooth_scale - 1.0) < 0.003 and abs(smooth_dx) < 1.0 and abs(smooth_dy) < 1.0:
            writer.write(frame)
        else:
            # If the card grew by k, the sweep found s = 1/k, so the frame
            # must be scaled BY s to undo it.  The previous code applied
            # 1/s, which enlarged the card further.
            s_apply = smooth_scale
            found_cx = expected_cx - smooth_dx
            found_cy = expected_cy - smooth_dy
            M = np.array([
                [s_apply, 0, expected_cx - s_apply * found_cx],
                [0, s_apply, expected_cy - s_apply * found_cy],
            ], dtype=np.float64)
            corrected = cv2.warpAffine(
                frame, M, (frame_w, frame_h),
                flags=cv2.INTER_LINEAR,
                borderMode=cv2.BORDER_CONSTANT,
                borderValue=chroma_bgr,
            )
            writer.write(corrected)

    cap.release()
    writer.release()

    ffmpeg_exe = _get_ffmpeg_exe()

    final_tmp = final_output.with_suffix(".x264.mp4")
    cmd = [
        ffmpeg_exe, "-y",
        "-i", str(tmp_path),
        "-c:v", "libx264", "-pix_fmt", "yuv420p",
        "-crf", "18", "-preset", "fast",
        "-an", str(final_tmp),
    ]
    result = subprocess.run(cmd, capture_output=True, text=True)
    tmp_path.unlink(missing_ok=True)
    if result.returncode != 0:
        final_tmp.unlink(missing_ok=True)
        raise RuntimeError(f"FFmpeg re-encode failed: {(result.stderr or '')[-300:]}")

    if final_output == video_path:
        video_path.unlink(missing_ok=True)
    final_tmp.rename(final_output)
    return final_output


def export_transparent_webm(
    video_path: Path | str,
    chroma_hex: str,
    output_path: Path | str,
    similarity: float = 0.22,
    blend: float = 0.06,
) -> None:
    """Key out the chroma color and write a WebM with a true alpha channel.

    Uses a multi-stage FFmpeg filter pipeline:
      colorkey → despill → alpha erosion → alpha smooth → VP9 YUVA encode.

    The resulting ``.webm`` has genuine per-pixel transparency with minimal
    fringe, and can be used in WebAR without any further browser-side keying.

    Parameters
    ----------
    video_path:  Source MP4 generated with a solid chroma background.
    chroma_hex:  Hex color to key out (e.g. ``"#00ff00"``).
    output_path: Destination ``.webm`` file path.
    similarity:  Color match tolerance (0–1). Higher removes more fringe.
    blend:       Edge feathering amount (0–1). Small values keep crisp edges.
    """
    ffmpeg_exe = _get_ffmpeg_exe()

    output_path = Path(output_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    chroma_value = chroma_hex.lstrip("#")
    vf = _build_chroma_removal_filter(chroma_value, similarity=similarity, blend=blend)

    command = [
        ffmpeg_exe, "-y",
        "-i", str(video_path),
        "-vf", vf,
        "-c:v", "libvpx-vp9",
        "-auto-alt-ref", "0",
        "-b:v", "0",
        "-crf", "25",
        "-an",
        str(output_path),
    ]
    result = subprocess.run(command, capture_output=True, text=True)
    if result.returncode != 0:
        stderr = (result.stderr or result.stdout or "").strip()
        raise RuntimeError(
            "Transparent WebM export failed: "
            + (stderr[-400:] if stderr else "unknown FFmpeg error")
        )


def export_transparent_webm_hq(
    video_path: Path | str,
    chroma_hex: str,
    output_path: Path | str,
    *,
    hue_tolerance: float = 30.0,
    sat_min: float = 30.0,
    val_min: float = 30.0,
    edge_erode: int = 1,
    edge_dilate: int = 2,
    edge_blur: int = 1,
    despill_strength: float = 0.65,
    progress_callback: Any | None = None,
) -> Path:
    """Pure colour-based chroma-key removal with multi-pass edge refinement.

    No ML/AI segmentation — only pixels matching the target chroma colour
    (within tolerance) are made transparent.  Everything else (postcard frame,
    text, decorations, borders) is preserved exactly.

    Pipeline per frame:
      1. Convert to HSV; compute per-pixel distance to the target hue.
      2. Build a soft alpha matte from hue distance, saturation, and value.
      3. Also compute an RGB Euclidean distance matte for colours that HSV
         wrapping might miss (e.g. grays, near-whites).
      4. Combine both mattes — a pixel is background if *either* detector
         flags it.
      5. Morphological cleanup: erode → dilate → Gaussian blur.
      6. Despill: suppress chroma colour bleed on semi-transparent edge pixels.
      7. Encode RGBA frames → VP9 WebM with alpha.

    Returns the output path.
    """
    import cv2
    import numpy as np

    video_path = Path(video_path)
    output_path = Path(output_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)

    hex_val = chroma_hex.lstrip("#")
    r_c = int(hex_val[0:2], 16)
    g_c = int(hex_val[2:4], 16)
    b_c = int(hex_val[4:6], 16)

    chroma_rgb_vec = np.array([r_c, g_c, b_c], dtype=np.float32)
    chroma_hsv_px = cv2.cvtColor(
        np.uint8([[[r_c, g_c, b_c]]]), cv2.COLOR_RGB2HSV
    )[0, 0]
    target_hue = float(chroma_hsv_px[0])
    target_sat = float(chroma_hsv_px[1])

    dominant_ch = max((r_c, 0), (g_c, 1), (b_c, 2), key=lambda x: x[0])[1]
    other_chs = [c for c in range(3) if c != dominant_ch]

    rgb_dist_threshold = 60.0

    kernel_e = (
        cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (edge_erode * 2 + 1, edge_erode * 2 + 1))
        if edge_erode > 0 else None
    )
    kernel_d = (
        cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (edge_dilate * 2 + 1, edge_dilate * 2 + 1))
        if edge_dilate > 0 else None
    )
    blur_ksize = (edge_blur * 2 + 1, edge_blur * 2 + 1) if edge_blur > 0 else None

    cap = cv2.VideoCapture(str(video_path))
    if not cap.isOpened():
        raise FileNotFoundError(f"Cannot open video: {video_path}")
    fps = cap.get(cv2.CAP_PROP_FPS) or 24.0
    total_frames = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
    cap.release()

    import imageio
    reader = imageio.get_reader(str(video_path))

    import tempfile
    tmp_dir = Path(tempfile.mkdtemp(prefix="webm_ck_"))

    try:
        for idx, frame_rgb in enumerate(reader):
            frame_f = frame_rgb.astype(np.float32)
            hsv = cv2.cvtColor(frame_rgb, cv2.COLOR_RGB2HSV).astype(np.float32)

            # ── 1. HSV hue-distance matte ────────────────────────────────
            hue_diff = np.abs(hsv[:, :, 0] - target_hue)
            hue_diff = np.minimum(hue_diff, 180.0 - hue_diff)

            hue_match = np.clip(1.0 - (hue_diff / hue_tolerance), 0, 1)

            sat_factor = np.where(
                target_sat > 30,
                np.clip(hsv[:, :, 1] / 255.0, 0, 1),
                np.clip(1.0 - hsv[:, :, 1] / 255.0, 0, 1),
            )
            val_ok = (hsv[:, :, 2] >= val_min).astype(np.float32)

            hsv_confidence = hue_match * sat_factor * val_ok

            # ── 2. RGB Euclidean distance matte (catches grays/whites) ───
            rgb_dist = np.sqrt(np.sum((frame_f - chroma_rgb_vec) ** 2, axis=2))
            rgb_confidence = np.clip(1.0 - (rgb_dist / rgb_dist_threshold), 0, 1)

            # ── 3. Combine — pixel is BG if either detector fires ────────
            bg_confidence = np.maximum(hsv_confidence, rgb_confidence)
            alpha = np.clip(1.0 - bg_confidence, 0.0, 1.0)

            # Hard clamp: strong matches → fully transparent
            alpha[bg_confidence > 0.85] = 0.0
            # Strong non-matches → fully opaque
            alpha[bg_confidence < 0.08] = 1.0

            # ── 4. Morphological cleanup ─────────────────────────────────
            alpha_u8 = np.clip(alpha * 255, 0, 255).astype(np.uint8)
            if kernel_e is not None:
                alpha_u8 = cv2.erode(alpha_u8, kernel_e, iterations=1)
            if kernel_d is not None:
                alpha_u8 = cv2.dilate(alpha_u8, kernel_d, iterations=1)
            if blur_ksize is not None:
                alpha_u8 = cv2.GaussianBlur(alpha_u8, blur_ksize, 0)

            # ── 5. Despill ───────────────────────────────────────────────
            alpha_f = alpha_u8.astype(np.float32) / 255.0
            edge_zone = (alpha_f > 0.02) & (alpha_f < 0.98)

            if edge_zone.any():
                avg_other = (frame_f[:, :, other_chs[0]] + frame_f[:, :, other_chs[1]]) / 2.0
                spill = np.maximum(frame_f[:, :, dominant_ch] - avg_other, 0)
                frame_f[:, :, dominant_ch] -= spill * despill_strength * edge_zone
                np.clip(frame_f[:, :, dominant_ch], 0, 255, out=frame_f[:, :, dominant_ch])

            frame_out = frame_f.astype(np.uint8)
            rgba = np.dstack([frame_out, alpha_u8])

            frame_path = tmp_dir / f"frame_{idx:06d}.png"
            Image.fromarray(rgba, "RGBA").save(str(frame_path))

            if progress_callback is not None:
                progress_callback(idx + 1, total_frames)

        reader.close()

        # ── Encode RGBA frames → VP9 WebM with alpha ────────────────────
        ffmpeg_exe = _get_ffmpeg_exe()

        command = [
            ffmpeg_exe, "-y",
            "-framerate", str(fps),
            "-i", str(tmp_dir / "frame_%06d.png"),
            "-c:v", "libvpx-vp9",
            "-pix_fmt", "yuva420p",
            "-auto-alt-ref", "0",
            "-b:v", "2M",
            "-crf", "18",
            "-an",
            str(output_path),
        ]
        result = subprocess.run(command, capture_output=True, text=True)
        if result.returncode != 0:
            stderr = (result.stderr or result.stdout or "").strip()
            raise RuntimeError(
                "Transparent WebM export failed: "
                + (stderr[-500:] if stderr else "unknown FFmpeg error")
            )
    finally:
        _shutil.rmtree(tmp_dir, ignore_errors=True)

    return output_path


def _versioned_folder_name(base: str, output_dir: Path = OUTPUTS_VIDEO_DIR) -> str:
    candidate = base
    version = 2
    while (output_dir / candidate).exists():
        candidate = f"{base}_v{version}"
        version += 1
    return candidate


