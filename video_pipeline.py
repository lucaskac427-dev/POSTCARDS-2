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
        "api_model": "grok-imagine-video",
        "enabled": True,
        "note": "xAI Grok Imagine Video. Requires XAI_API_KEY.",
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
    "grok-imagine-video": [4, 8, 12, 15],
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
    "grok-imagine-video": ["720p"],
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
    ("grok-imagine-video", "720p"): "1280x720",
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
    "grok-imagine-video": ["1280x720"],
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


def create_ar_stage_reference(
    postcard_image: Image.Image,
    chroma_hex: str,
    stage_size: tuple[int, int] = VIDEO_STAGE_SIZE,
    postcard_height_ratio: float = 0.68,
) -> Image.Image:
    """Create a horizontal AR reference canvas with solid chroma sides."""
    stage_width, stage_height = stage_size
    stage = Image.new("RGB", stage_size, chroma_hex)
    artwork = postcard_image.convert("RGB")

    target_height = int(stage_height * postcard_height_ratio)
    scale = target_height / float(artwork.height)
    target_width = max(1, int(round(artwork.width * scale)))
    if target_width > int(stage_width * 0.58):
        target_width = int(stage_width * 0.58)
        scale = target_width / float(artwork.width)
        target_height = max(1, int(round(artwork.height * scale)))

    artwork = artwork.resize((target_width, target_height), Image.Resampling.LANCZOS)
    left = int(round((stage_width - artwork.width) / 2))
    top = int(round((stage_height - artwork.height) / 2))
    stage.paste(artwork, (left, top))

    return stage


def create_sticker_ar_stage_reference(
    sticker_image: Image.Image,
    chroma_hex: str,
    stage_size: tuple[int, int] = VIDEO_STAGE_SIZE,
    sticker_height_ratio: float = 0.62,
) -> Image.Image:
    """Create a horizontal AR reference canvas for a transparent or cutout sticker."""
    stage_width, stage_height = stage_size
    stage = Image.new("RGB", stage_size, chroma_hex)
    sticker = sticker_image.convert("RGBA")

    target_height = int(stage_height * sticker_height_ratio)
    scale = target_height / float(sticker.height)
    target_width = max(1, int(round(sticker.width * scale)))
    if target_width > int(stage_width * 0.62):
        target_width = int(stage_width * 0.62)
        scale = target_width / float(sticker.width)
        target_height = max(1, int(round(sticker.height * scale)))

    sticker = sticker.resize((target_width, target_height), Image.Resampling.LANCZOS)
    left = int(round((stage_width - sticker.width) / 2))
    top = int(round((stage_height - sticker.height) / 2))
    stage.paste(sticker.convert("RGB"), (left, top), sticker.getchannel("A"))

    return stage


XAI_PROMPT_CHAR_LIMIT = 4096


def _prompt_chroma_label(chroma_name: str) -> str:
    """Lowercase chroma label for prompt text (matches UI names like 'green screen')."""
    return chroma_name.lower()


def _apply_interactive_breakout(user_prompt: str) -> str:
    """Prepend the interactive breakout directive and append no-text guard."""
    prompt = user_prompt.strip()
    if not prompt:
        prompt = "interacting with the viewer in a fun, engaging way"
    composed = (
        "Let's have a cool interactive experience with the subject itself "
        "popping out of the postcard and " + prompt
    )
    if "no text" not in composed.lower():
        composed = composed.rstrip(". ") + ". no text at all."
    return composed


def _build_seedance_ar_video_prompt(
    user_prompt: str,
    chroma_name: str,
    motion_intensity: str = "Medium",
    loop_mode: bool = False,
    ar_safe_framing: bool = True,
    intense_ar_animation: bool = False,
    interactive_breakout: bool = False,
) -> str:
    """Seedance-optimized prompt: concise, structured, under 2000 chars total."""
    prompt = user_prompt.strip()
    if interactive_breakout:
        prompt = _apply_interactive_breakout(prompt)
    if not prompt:
        prompt = "Subtle internal motion, gentle light shifts, cinematic, 4K."

    chroma = _prompt_chroma_label(chroma_name)
    intensity_word = {"Subtle": "subtle", "High": "bold"}.get(motion_intensity, "moderate")

    parts: list[str] = []
    if ar_safe_framing:
        parts.append(
            "Locked tripod, no reframing, no zoom, no pan, no scale change. "
            "Postcard centered and static every frame. "
            "The scene (sky, water, ground, environment) must NEVER extend past the postcard edges. "
            "Only effects and subjects may pop out beyond the boundary."
        )
    parts.append(f"Animate inside the artwork only, {intensity_word} motion.")
    if intense_ar_animation:
        parts.append(
            f"Effects MUST break out past the postcard edges — particles, splashes, light rays, "
            f"energy bursts extending into the {chroma} area. At least 20% of animation energy "
            f"spills beyond the frame. {chroma.capitalize()} areas with no active effect stay flat solid."
        )
    else:
        parts.append(f"Flat solid {chroma} background, no shadows outside artwork.")
    if loop_mode:
        parts.append(
            "SEAMLESS LOOP REQUIRED: final second transitions smoothly back to opening frame, "
            "matching position, lighting, and motion state exactly. No abrupt cuts."
        )
    parts.append(f"{prompt}")
    parts.append("No text overlays, no watermarks, no identity drift. Cinematic, 4K.")

    composed = " ".join(parts)
    return composed[:1950]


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
    if provider == "fal":
        return _build_seedance_ar_video_prompt(
            user_prompt, chroma_name, motion_intensity,
            loop_mode, ar_safe_framing, intense_ar_animation,
            interactive_breakout,
        )

    prompt = user_prompt.strip()
    if interactive_breakout:
        prompt = _apply_interactive_breakout(prompt)
    if not prompt:
        prompt = "Bring the artwork to life with a short magical animation."

    normalized_asset_type = str(asset_type or "Postcard")
    _at = normalized_asset_type.lower()
    is_sticker = _at == "sticker"
    is_screen_print = "screen" in _at and "print" in _at
    if is_sticker:
        asset_label = "sticker"
    elif is_screen_print:
        asset_label = "screen print"
    else:
        asset_label = "postcard"
    chroma = _prompt_chroma_label(chroma_name)

    if ar_safe_framing:
        motion_guidance = {
            "Subtle": "Subtle internal motion only.",
            "Medium": "Medium motion inside the artwork only.",
            "High": "High-energy motion inside the artwork only.",
        }.get(motion_intensity, "Medium motion inside the artwork only.")
    else:
        motion_guidance = {
            "Subtle": "Use subtle, tasteful motion with small natural movements.",
            "Medium": "Use medium motion with clear life and energy while preserving the design.",
            "High": (
                "Use high-energy motion, but keep the printed artwork readable and recognizable."
            ),
        }.get(motion_intensity, "Use medium motion with clear life and energy while preserving the design.")

    if loop_mode:
        loop_guidance = (
            "SEAMLESS LOOP REQUIRED: The final 1 second must transition smoothly back to the opening frame. "
            "Match position, lighting, color grade, and motion state at start and end exactly — no abrupt "
            "cuts, jumps, or flickers. The viewer must not be able to tell where the loop restarts. "
        )
    else:
        loop_guidance = ""

    if ar_safe_framing:
        ar_lock = (
            f"AR TRACKING LOCK: The {asset_label} is a frozen plate \u2014 same screen position, size, rotation, "
            f"crop every frame. No zoom, Ken Burns, dolly, pan, drift, scale, tilt, warp, or re-center. "
            f"Only animate inside the {asset_label} or effects emerging from it. "
            f"SCENE CONTAINMENT: The design scene (sky, water, ground, horizon, environment, background artwork) "
            f"must NEVER extend past the {asset_label} edges. The scene stays fully inside the {asset_label} boundary. "
            f"Only effects (particles, splashes, light rays, energy) and subjects/characters may pop out beyond the edges. "
        )
    else:
        ar_lock = ""

    shape_word = "silhouette, " if is_sticker else "rectangular shape, "
    asset_intro = (
        f"AR {asset_label} animation from the reference image. "
        f"Preserve {shape_word}proportions, subject, and design. "
    )

    if intense_ar_animation:
        outside_guidance = (
            f"BREAKOUT EFFECTS REQUIRED: Effects MUST visibly burst past the {asset_label} edges into the "
            f"{chroma} chroma area — particles, splashes, flames, light rays, energy, debris, or atmospheric "
            f"elements extending well beyond the frame. At least 20-30% of the animation energy should spill "
            f"outside the {asset_label} boundary. Any {chroma} area with no active effect stays perfectly flat "
            f"and solid. "
        )
    else:
        outside_guidance = (
            f"Outside the {asset_label}: flat solid {chroma} chroma-key, no shadows or motion. "
        )

    internal_motion = (
        f"All motion anchored to the fixed {asset_label}; it never drifts, slides, rotates, or resizes. "
    )

    return (
        ar_lock + asset_intro + outside_guidance
        + f"{motion_guidance} Camera locked. {loop_guidance}{internal_motion}"
        f"No captions, subtitles, UI, watermarks, or borders. "
        f"Source: {source_label}. Animation direction: {prompt}"
    )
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

    margin_x = int(frame_w * 0.22)
    margin_y = int(frame_h * 0.22)
    template = ref_gray[margin_y : frame_h - margin_y, margin_x : frame_w - margin_x]
    tmpl_h, tmpl_w = template.shape[:2]

    expected_cx = margin_x + tmpl_w / 2.0
    expected_cy = margin_y + tmpl_h / 2.0

    tmp_path = final_output.with_suffix(".stabilized.mp4")
    fourcc = cv2.VideoWriter_fourcc(*"mp4v")
    writer = cv2.VideoWriter(str(tmp_path), fourcc, fps, (frame_w, frame_h))

    scales = [
        1.0, 0.98, 1.02, 0.96, 1.04, 0.93, 1.07,
        0.90, 1.10, 0.86, 1.14, 0.82, 1.18,
    ]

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

        if abs(smooth_scale - 1.0) < 0.005 and abs(smooth_dx) < 1.0 and abs(smooth_dy) < 1.0:
            writer.write(frame)
        else:
            inv_s = 1.0 / smooth_scale
            M = np.array([
                [inv_s, 0, expected_cx - inv_s * (expected_cx - smooth_dx)],
                [0, inv_s, expected_cy - inv_s * (expected_cy - smooth_dy)],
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


