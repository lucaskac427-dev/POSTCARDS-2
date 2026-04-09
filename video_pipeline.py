from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Any

from PIL import Image

from utils import OUTPUTS_VIDEO_DIR, sanitize_filename_base


VIDEO_STAGE_SIZE = (1792, 1024)
VIDEO_MODEL_OPTIONS = {
    "sora": {
        "label": "Sora",
        "provider": "OpenAI",
        "api_model": "sora-2",
        "enabled": True,
        "note": "Uses OpenAI's Sora 2 video API model.",
    },
    "sora-2": {
        "label": "Sora 2",
        "provider": "OpenAI",
        "api_model": "sora-2",
        "enabled": True,
        "note": "OpenAI Sora 2 video generation.",
    },
    "sora-2-pro": {
        "label": "Sora Pro",
        "provider": "OpenAI",
        "api_model": "sora-2-pro",
        "enabled": True,
        "note": "OpenAI Sora 2 Pro for higher-end generation.",
    },
    "nano-banana": {
        "label": "Nano Banana",
        "provider": "Google",
        "api_model": "nano-banana",
        "enabled": False,
        "note": "Image-generation model nickname. Provider wiring is not enabled yet.",
    },
    "veo-3": {
        "label": "VE03",
        "provider": "Google",
        "api_model": "veo-3.0-generate-001",
        "enabled": True,
        "note": "Google Veo 3 through the Gemini API. Requires GEMINI_API_KEY.",
    },
    "veo-3-1": {
        "label": "VE03.1",
        "provider": "Google",
        "api_model": "veo-3.1-generate-preview",
        "enabled": True,
        "note": "Google Veo 3.1 through the Gemini API. Requires GEMINI_API_KEY.",
    },
}
VIDEO_DURATION_OPTIONS = [4, 8, 12, 16, 20]
VIDEO_MOTION_OPTIONS = ["Subtle", "Medium", "High"]
VIDEO_CAMERA_MOTION_OPTIONS = ["None", "Push in", "Pan", "Float"]
VIDEO_RESOLUTION_OPTIONS_BY_MODEL = {
    "sora-2": ["720p"],
    "sora-2-pro": ["720p", "1080p"],
    "nano-banana": ["720p", "1080p", "4K"],
    "veo-3.0-generate-001": ["720p", "1080p", "4K"],
    "veo-3.1-generate-preview": ["720p", "1080p", "4K"],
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
CHROMA_KEY_OPTIONS = {
    "Green": "#00ff00",
    "Blue": "#0057ff",
    "Red": "#ff0033",
    "Purple": "#a020f0",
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
        if model["label"] == label or (label == "Sora 2 Pro" and key == "sora-2-pro"):
            return {"id": key, **model}
    first_key = next(iter(VIDEO_MODEL_OPTIONS))
    return {"id": first_key, **VIDEO_MODEL_OPTIONS[first_key]}


def get_video_size_options_for_model(model_details: dict[str, Any]) -> list[str]:
    api_model = str(model_details.get("api_model", "sora-2"))
    if model_details.get("provider") == "Google":
        return GOOGLE_VIDEO_SIZE_OPTIONS_BY_MODEL.get(api_model, ["1280x720"])
    return OPENAI_VIDEO_SIZE_OPTIONS_BY_MODEL.get(api_model, OPENAI_VIDEO_SIZE_OPTIONS)


def get_video_resolution_options_for_model(model_details: dict[str, Any]) -> list[str]:
    api_model = str(model_details.get("api_model", "sora-2"))
    return VIDEO_RESOLUTION_OPTIONS_BY_MODEL.get(api_model, ["720p"])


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


def build_ar_video_prompt(
    user_prompt: str,
    chroma_name: str,
    source_label: str,
    motion_intensity: str = "Medium",
    camera_motion: str = "None",
    loop_mode: bool = False,
    ar_safe_framing: bool = True,
    asset_type: str = "Postcard",
    intense_ar_animation: bool = False,
) -> str:
    prompt = user_prompt.strip()
    if not prompt:
        prompt = "Bring the postcard artwork to life with a short magical animation."

    motion_guidance = {
        "Subtle": "Use subtle, tasteful motion with small natural movements.",
        "Medium": "Use medium motion with clear life and energy while preserving the design.",
        "High": "Use high-energy motion, but keep the printed postcard readable and recognizable.",
    }.get(motion_intensity, "Use medium motion with clear life and energy while preserving the design.")
    camera_guidance = {
        "None": "Keep the camera locked off and stable.",
        "Push in": "Use a gentle push-in camera move toward the artwork.",
        "Pan": "Use a controlled, slow pan while keeping the postcard fully visible.",
        "Float": "Use a soft floating camera feel, like a gentle handheld drift.",
    }.get(camera_motion, "Keep the camera locked off and stable.")
    loop_guidance = (
        "Make the animation loop-friendly so the ending can return naturally to the beginning. "
        if loop_mode
        else ""
    )
    normalized_asset_type = str(asset_type or "Postcard")
    is_sticker = normalized_asset_type.lower() == "sticker"
    if ar_safe_framing and is_sticker:
        ar_safe_guidance = (
            "Use AR-safe framing: the sticker artwork must remain locked to the exact same overall size, "
            "position, silhouette, cutout edge, perspective, and proportions for the entire clip. Do not "
            "zoom the sticker, scale it, shrink it, grow it, bend it, tilt it, crop it, reframe it, move "
            "the sticker layer, or change its outer shape. Only animate artwork details inside the sticker "
            "or effects that emerge from it while the original sticker shape remains unchanged and readable. "
        )
    elif ar_safe_framing:
        ar_safe_guidance = (
            "Use AR-safe framing: the printed postcard rectangle must remain locked to the exact same size, "
            "position, perspective, and proportions for the entire clip. Do not zoom the postcard, scale it, "
            "shrink it, grow it, bend it, tilt it, crop it, reframe it, or move the postcard card itself. "
            "Only animate artwork elements inside the postcard or elements emerging from the postcard, while "
            "keeping the tracking target clear and readable. Do not let animated subjects leave into the "
            "chroma-key area unless they are clearly an effect emerging from the artwork and the physical "
            "postcard rectangle itself remains unchanged. "
        )
    else:
        ar_safe_guidance = ""

    asset_label = "sticker" if is_sticker else "postcard"
    if is_sticker:
        asset_intro = (
            "Create an AR sticker animation using the provided reference image. Keep the sticker artwork centered "
            "and preserve its cutout shape, silhouette, proportions, main subject, and print design. Animate "
            "elements from inside the sticker so it feels like the sticker is coming to life for a phone camera AR experience. "
        )
    else:
        asset_intro = (
            "Create an AR postcard animation using the provided reference image. Keep the postcard artwork centered "
            "and preserve its rectangular shape, proportions, main subject, slogan, and print design. Animate elements "
            "from inside the artwork so it feels like the postcard is coming to life for a phone camera AR experience. "
        )

    if intense_ar_animation:
        outside_guidance = (
            f"Intense AR Animation is enabled: create a large amount of action and visual energy that can emerge "
            f"from the {asset_label} into the surrounding chroma-key space. The {chroma_name.lower()} chroma area "
            "should remain a clean, flat key color wherever there are no emerging animated elements, but dynamic "
            "non-chroma animated effects, characters, splashes, particles, or themed motion may extend outside the "
            f"{asset_label} for a bigger AR moment. "
        )
    else:
        outside_guidance = (
            f"The left and right areas outside the {asset_label} must remain a flat, solid {chroma_name.lower()} "
            "chroma-key background with no shadows, gradients, texture, objects, or motion. "
        )

    return (
        asset_intro +
        outside_guidance +
        f"{motion_guidance} {camera_guidance} {loop_guidance}{ar_safe_guidance}"
        "Do not add captions, subtitles, UI, watermarks, or extra borders. "
        f"Selected source: {source_label}. Animation direction: {prompt}"
    )


def build_video_export_paths(base_name_input: str) -> VideoExportPaths:
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    base = sanitize_filename_base(base_name_input) or "ar_postcard_animation"
    folder_name = _versioned_folder_name(base)
    generation_dir = OUTPUTS_VIDEO_DIR / folder_name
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


def _versioned_folder_name(base: str) -> str:
    candidate = base
    version = 2
    while (OUTPUTS_VIDEO_DIR / candidate).exists():
        candidate = f"{base}_v{version}"
        version += 1
    return candidate
