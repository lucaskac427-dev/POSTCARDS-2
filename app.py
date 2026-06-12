from __future__ import annotations

import base64
import hashlib
import json
import os
import re
import subprocess
import tempfile
import time
import uuid
from functools import lru_cache
from contextlib import ExitStack, contextmanager
from html import escape
from io import BytesIO
from pathlib import Path
from typing import Any, Callable, Iterator

import streamlit as st
from dotenv import load_dotenv
from openai import APIConnectionError, APIStatusError, APITimeoutError, OpenAI
from PIL import Image
try:
    from streamlit_image_coordinates import streamlit_image_coordinates
except Exception:
    streamlit_image_coordinates = None

from design_library import (
    FinalPostcardDesign,
    extract_primary_colors_from_design,
    list_final_postcard_designs,
    load_postcard_design_image,
    load_postcard_design_preview,
)
from image_pipeline import (
    MAX_ZOOM_FACTOR,
    MIN_ZOOM_FACTOR,
    TARGET_DPI,
    TARGET_HEIGHT_INCHES,
    TARGET_HEIGHT_PX,
    TARGET_WIDTH_INCHES,
    TARGET_WIDTH_PX,
    apply_sticker_die_cut_mask,
    compute_adjusted_crop_box,
    create_crop_overlay_preview,
    create_processed_preview,
    process_postcard_image,
    process_sticker_image,
    validate_output_image,
)
from postcard_back import (
    BACK_TARGET_DPI,
    BACK_TARGET_HEIGHT_INCHES,
    BACK_TARGET_HEIGHT_PX,
    BACK_TARGET_WIDTH_INCHES,
    BACK_TARGET_WIDTH_PX,
    BORDER_WIDTH_INCHES,
    BORDER_WIDTH_PX,
    PostcardBackConfig,
    format_serial_number,
    get_back_slogan_box,
    get_back_slogan_movement_box,
    render_postcard_back_with_slogan_art,
    save_postcard_back_preview,
    save_postcard_back_tiff,
)
from prompts import (
    DEFAULT_PROMPT_PRESET,
    DEFAULT_STYLE_CATEGORY,
    DEFAULT_STYLE_PRESET,
    DESIGN_TEMPLATE_GUIDANCE,
    NO_TEMPLATE_LABEL,
    PROMPT_PRESET_STYLE_PRESETS,
    PROMPT_PRESET_TEMPLATES,
    PROMPT_PRESETS,
    STICKER_SHAPE_OPTIONS,
    VARIATION_STRENGTH_LABELS,
    build_3d_toy_animation_prompt,
    build_edit_prompt,
    build_generation_prompt,
    build_screen_print_conversion_prompt,
    build_sticker_redesign_prompt,
    build_variation_prompt,
    get_design_template_names,
    get_prompt_preset_names,
    get_prompt_preset_style,
    get_prompt_preset_template,
    get_style_names_for_design_template,
    resolve_style_preset_for_prompt,
)
from qr_integration import (
    QR_PLACEMENT_AUTO,
    QR_PLACEMENT_OPTIONS,
    create_test_qr_image,
    render_qr_integrated_front,
)
import eightwall_publish
from mesh_pipeline import (
    SUPPORTED_MESH_EXTENSIONS,
    WEBAR_ANIMATION_PRESETS,
    export_mesh_as_glb,
    render_mesh_to_pil,
)
from slogan_art import (
    FrontSloganEditPlan,
    SloganPlacementSettings,
    build_slogan_graphic_prompt,
    compose_slogan_on_front,
    get_front_slogan_safe_box,
    placement_from_click,
    plan_front_slogan_edit,
    prepare_slogan_art_for_overlay,
    render_front_slogan_art,
    transform_slogan_art,
)
from utils import (
    ANIMATIONS_POSTCARDS_DIR,
    ANIMATIONS_THREE_D_DIR,
    ANIMATIONS_SCREEN_PRINTS_DIR,
    ANIMATIONS_STICKERS_DIR,
    AUDIO_DIR,
    CUSTOM_TEMPLATES_PATH,
    DESIGNS_POSTCARDS_DIR,
    DESIGNS_SCREEN_PRINTS_DIR,
    DESIGNS_STICKERS_DIR,
    FINAL_PAIRS_LEGACY_DIR,
    LEGACY_OUTPUTS_DIR,
    LEGACY_OUTPUTS_VIDEO_DIR,
    LIVE_POSTCARD_SEA_LIFE_DIR,
    LIVE_PRODUCTS_DIR,
    OUTPUTS_DIR,
    OUTPUTS_VIDEO_DIR,
    PNG_EXPORTS_DIR,
    ROOT_DIR,
    TRANSPARENT_CACHE_DIR,
    build_final_pair_paths,
    build_generation_paths,
    build_static_design_paths,
    ensure_storage,
    load_custom_templates,
    load_recent_generation_history,
    load_recent_image_records,
    mirror_animation_mp4_to_flat_archive,
    sanitize_filename_base,
    save_custom_templates,
    save_generation_metadata,
    summarize_text,
)

# Folder that holds the curated postcard artwork for video generation.
ALL_CHOSEN_DESIGNS_DIR = ROOT_DIR / "ALL CHOSEN DESIGNS"
from audio_pipeline import (
    AUDIO_OUTPUTS_DIR,
    DEFAULT_VOICE_ID,
    ELEVENLABS_SFX_MODELS,
    ELEVENLABS_TTS_MODELS,
    VOICE_PRESETS,
    AudioLayerSettings,
    AudioProject,
    MixerSettings,
    MouthSegment,
    analyze_video_for_audio,
    detect_has_audio,
    detect_mouth_timing,
    generate_lipsync_audio,
    generate_music,
    generate_sfx,
    generate_voice,
    get_audio_duration,
    list_voices,
    mix_audio_layers,
    mux_audio_into_video,
)
from background_tasks import (  # noqa: E402 — keep grouped imports
    clear_task,
    get_task_status,
    is_running,
    request_cancel,
    start_video_generation,
    update_task_progress,
)
from jarvis_theme import (  # noqa: E402 — JARVIS HUD re-skin layer
    inject_jarvis_overrides,
    hud_status_html,
    hud_title_html,
    crosshair_corners_html,
)
from video_pipeline import (
    CHROMA_KEY_OPTIONS,
    OPENAI_VIDEO_SIZE_OPTIONS,
    VIDEO_MODEL_OPTIONS,
    VIDEO_MOTION_OPTIONS,
    XAI_PROMPT_CHAR_LIMIT,
    build_ar_video_prompt,
    build_video_export_paths,
    create_ar_stage_reference,
    export_transparent_webm,
    export_transparent_webm_hq,
    create_sticker_ar_stage_reference,
    get_video_duration_options_for_model,
    get_video_model_by_label,
    get_video_model_labels,
    get_video_resolution_options_for_model,
    get_video_size_options_for_model,
    parse_video_size,
    resolve_video_output_size,
)
from product_specs import (
    OUTPUTS_VIDEO_SCREEN_PRINT_DIR,
    OUTPUTS_VIDEO_STICKER_DIR,
    OUTPUTS_VIDEO_THREE_D_DIR,
    SCREEN_PRINT_OUTPUTS_DIR,
    STICKER_OUTPUTS_DIR,
    THREE_D_OUTPUTS_DIR,
    artwork_target_pixels,
    is_3d_product,
    is_screen_print_product,
    is_sticker_product,
    primary_image_output_dir,
    video_output_dir_for_product,
)

APP_TITLE = "postcard-tool"
DISPLAY_TITLE = "Vizualize"


# ─────────────────────────────────────────────────────────────────────────────
# Vizualize brand identity
#
# Every mark is an inline SVG returned by a Python helper. This keeps assets
# resolution-independent, themeable via the existing neon CSS variables, and
# animatable with CSS / SMIL. No external image files are shipped.
#
# To change which icon is the canonical one used in the top-bar lockup and
# browser favicon, update BRAND_PRIMARY_ICON below. Valid values are the keys
# in BRAND_ICON_REGISTRY (populated further down in this section).
#
# Colors intentionally reuse existing tokens:
#   --hot  = #67E8F9 (JARVIS cyan)
#   --cool = #A5F3FC (JARVIS cool cyan)
# SVGs hardcode the hex values so they render correctly in <img>/favicon
# contexts where CSS custom properties are not available.
# ─────────────────────────────────────────────────────────────────────────────

BRAND_NAME = "Vizualize"
BRAND_SHORT = "Vz"
BRAND_HOT = "#67E8F9"   # JARVIS cyan (was #67E8F9 burnished gold)
BRAND_COOL = "#A5F3FC"  # JARVIS cool cyan (was #A5F3FC champagne)
BRAND_WHITE = "#F8FAFC"  # JARVIS slate-50 (was #F8FAFC limewash)
BRAND_PRIMARY_ICON = "eye"


def _brand_uid() -> str:
    """Unique id suffix so multiple SVG instances on a page don't collide."""
    return uuid.uuid4().hex[:8]


def _brand_defs_duo(uid: str) -> str:
    """Shared linearGradient + radialGradient defs used by most marks."""
    return (
        f'<defs>'
        f'<linearGradient id="vz-duo-{uid}" x1="0" y1="0" x2="1" y2="1">'
        f'<stop offset="0%" stop-color="{BRAND_HOT}"/>'
        f'<stop offset="100%" stop-color="{BRAND_COOL}"/>'
        f'</linearGradient>'
        f'<linearGradient id="vz-duo-h-{uid}" x1="0" y1="0.5" x2="1" y2="0.5">'
        f'<stop offset="0%" stop-color="{BRAND_HOT}"/>'
        f'<stop offset="50%" stop-color="{BRAND_WHITE}"/>'
        f'<stop offset="100%" stop-color="{BRAND_COOL}"/>'
        f'</linearGradient>'
        f'<radialGradient id="vz-orb-{uid}" cx="35%" cy="35%" r="70%">'
        f'<stop offset="0%" stop-color="{BRAND_HOT}" stop-opacity="0.95"/>'
        f'<stop offset="55%" stop-color="{BRAND_COOL}" stop-opacity="0.55"/>'
        f'<stop offset="100%" stop-color="{BRAND_COOL}" stop-opacity="0"/>'
        f'</radialGradient>'
        f'<filter id="vz-glow-{uid}" x="-30%" y="-30%" width="160%" height="160%">'
        f'<feGaussianBlur stdDeviation="1.4" result="b"/>'
        f'<feMerge><feMergeNode in="b"/><feMergeNode in="SourceGraphic"/></feMerge>'
        f'</filter>'
        f'</defs>'
    )


@lru_cache(maxsize=64)
def mark_lens(size: int = 64, animate: bool = True) -> str:
    """Concentric aperture rings — evokes 'seeing'."""
    uid = _brand_uid()
    spin = (
        f'<animateTransform attributeName="transform" type="rotate" '
        f'from="0 32 32" to="360 32 32" dur="28s" repeatCount="indefinite"/>'
        if animate else ""
    )
    spin2 = (
        f'<animateTransform attributeName="transform" type="rotate" '
        f'from="360 32 32" to="0 32 32" dur="40s" repeatCount="indefinite"/>'
        if animate else ""
    )
    return (
        f'<svg class="vz-mark vz-lens" viewBox="0 0 64 64" width="{size}" height="{size}" '
        f'xmlns="http://www.w3.org/2000/svg" role="img" aria-label="Vizualize lens mark">'
        f'{_brand_defs_duo(uid)}'
        f'<circle cx="32" cy="32" r="28" fill="none" stroke="url(#vz-duo-{uid})" '
        f'stroke-width="1.2" opacity="0.45"/>'
        f'<g opacity="0.9">{spin}'
        f'<circle cx="32" cy="32" r="22" fill="none" stroke="{BRAND_HOT}" stroke-width="1.6" '
        f'stroke-dasharray="6 4" opacity="0.85"/>'
        f'</g>'
        f'<g opacity="0.9">{spin2}'
        f'<circle cx="32" cy="32" r="15" fill="none" stroke="{BRAND_COOL}" stroke-width="1.6" '
        f'stroke-dasharray="3 3"/>'
        f'</g>'
        f'<circle cx="32" cy="32" r="6" fill="url(#vz-orb-{uid})" filter="url(#vz-glow-{uid})"/>'
        f'<circle cx="32" cy="32" r="1.6" fill="{BRAND_WHITE}"/>'
        f'</svg>'
    )


@lru_cache(maxsize=64)
def mark_orbit(size: int = 64, animate: bool = True) -> str:
    """Nucleus + orbiting satellite (echoes the generation-orb hero widget)."""
    uid = _brand_uid()
    orbit_anim = (
        f'<animateTransform attributeName="transform" type="rotate" '
        f'from="0 32 32" to="360 32 32" dur="9s" repeatCount="indefinite"/>'
        if animate else ""
    )
    pulse = (
        f'<animate attributeName="r" values="8;10;8" dur="3.2s" repeatCount="indefinite"/>'
        if animate else ""
    )
    return (
        f'<svg class="vz-mark vz-orbit" viewBox="0 0 64 64" width="{size}" height="{size}" '
        f'xmlns="http://www.w3.org/2000/svg" role="img" aria-label="Vizualize orbit mark">'
        f'{_brand_defs_duo(uid)}'
        f'<ellipse cx="32" cy="32" rx="26" ry="10" fill="none" stroke="{BRAND_COOL}" '
        f'stroke-width="1.2" opacity="0.55" transform="rotate(-18 32 32)"/>'
        f'<ellipse cx="32" cy="32" rx="26" ry="10" fill="none" stroke="{BRAND_HOT}" '
        f'stroke-width="1.2" opacity="0.45" transform="rotate(28 32 32)"/>'
        f'<circle cx="32" cy="32" r="9" fill="url(#vz-orb-{uid})" filter="url(#vz-glow-{uid})">'
        f'{pulse}</circle>'
        f'<circle cx="32" cy="32" r="3.6" fill="{BRAND_WHITE}"/>'
        f'<g>{orbit_anim}'
        f'<circle cx="58" cy="32" r="2.6" fill="{BRAND_HOT}" filter="url(#vz-glow-{uid})"/>'
        f'</g>'
        f'</svg>'
    )


@lru_cache(maxsize=64)
def mark_prism(size: int = 64, animate: bool = True) -> str:
    """Triangle refracting white light into the neon duo."""
    uid = _brand_uid()
    shimmer = (
        f'<animate attributeName="opacity" values="0.65;1;0.65" dur="3.6s" '
        f'repeatCount="indefinite"/>'
        if animate else ""
    )
    return (
        f'<svg class="vz-mark vz-prism" viewBox="0 0 64 64" width="{size}" height="{size}" '
        f'xmlns="http://www.w3.org/2000/svg" role="img" aria-label="Vizualize prism mark">'
        f'{_brand_defs_duo(uid)}'
        f'<line x1="6" y1="32" x2="24" y2="32" stroke="{BRAND_WHITE}" stroke-width="1.8" '
        f'stroke-linecap="round" opacity="0.9">{shimmer}</line>'
        f'<polygon points="24,14 24,50 54,32" fill="none" stroke="url(#vz-duo-{uid})" '
        f'stroke-width="2" stroke-linejoin="round"/>'
        f'<polygon points="24,14 24,50 54,32" fill="url(#vz-duo-{uid})" opacity="0.12"/>'
        f'<line x1="54" y1="32" x2="60" y2="20" stroke="{BRAND_HOT}" stroke-width="1.8" '
        f'stroke-linecap="round" filter="url(#vz-glow-{uid})"/>'
        f'<line x1="54" y1="32" x2="60" y2="32" stroke="{BRAND_WHITE}" stroke-width="1.4" '
        f'stroke-linecap="round" opacity="0.8"/>'
        f'<line x1="54" y1="32" x2="60" y2="44" stroke="{BRAND_COOL}" stroke-width="1.8" '
        f'stroke-linecap="round" filter="url(#vz-glow-{uid})"/>'
        f'</svg>'
    )


@lru_cache(maxsize=64)
def mark_eye(size: int = 64, animate: bool = True) -> str:
    """Almond eye with a gradient-V pupil and a rotating iris ring.

    Layered reading: outer almond lid (duo stroke) -> radial iris glow ->
    dashed iris ring that rotates slowly -> neon-gradient V as the pupil ->
    corner sparkle highlight. The V-inside-eye construction makes the mark
    feel like the Vizualize signature even at favicon sizes.
    """
    uid = _brand_uid()
    pulse = (
        f'<animate attributeName="opacity" values="1;0.82;1" dur="3.4s" '
        f'repeatCount="indefinite"/>'
        if animate else ""
    )
    iris_spin = (
        f'<animateTransform attributeName="transform" type="rotate" '
        f'from="0 32 32" to="360 32 32" dur="20s" repeatCount="indefinite"/>'
        if animate else ""
    )
    sparkle = (
        f'<animate attributeName="opacity" values="0.4;0.95;0.4" dur="2.6s" '
        f'repeatCount="indefinite"/>'
        if animate else ""
    )
    return (
        f'<svg class="vz-mark vz-eye" viewBox="0 0 64 64" width="{size}" height="{size}" '
        f'xmlns="http://www.w3.org/2000/svg" role="img" aria-label="Vizualize eye with V pupil">'
        f'{_brand_defs_duo(uid)}'
        # Outer almond lid
        f'<path d="M4 32 Q32 6 60 32 Q32 58 4 32 Z" fill="none" '
        f'stroke="url(#vz-duo-h-{uid})" stroke-width="2.4" stroke-linejoin="round" '
        f'filter="url(#vz-glow-{uid})"/>'
        # Soft iris glow fill
        f'<circle cx="32" cy="32" r="13" fill="url(#vz-orb-{uid})" opacity="0.55"/>'
        # Rotating dashed iris ring
        f'<g>{iris_spin}'
        f'<circle cx="32" cy="32" r="13" fill="none" stroke="{BRAND_HOT}" '
        f'stroke-width="1" stroke-dasharray="3 4" opacity="0.75"/>'
        f'</g>'
        # Inner iris accent ring (static)
        f'<circle cx="32" cy="32" r="9" fill="none" stroke="{BRAND_COOL}" '
        f'stroke-width="0.7" opacity="0.55"/>'
        # V letterform as the pupil — filled with the duo gradient
        f'<path d="M23 21.5 L32 41.5 L41 21.5 L36.4 21.5 L32 31.4 L27.6 21.5 Z" '
        f'fill="url(#vz-duo-{uid})" stroke="url(#vz-duo-h-{uid})" stroke-width="0.5" '
        f'stroke-linejoin="round" filter="url(#vz-glow-{uid})">{pulse}</path>'
        # Vertex hotspot
        f'<circle cx="32" cy="40.5" r="1.3" fill="{BRAND_WHITE}" opacity="0.9"/>'
        # Corner sparkle (upper-left, the "alive" eye)
        f'<circle cx="19" cy="25" r="1.4" fill="{BRAND_WHITE}" opacity="0.75">'
        f'{sparkle}</circle>'
        # Tiny eyelash ticks at the almond corners (helps the silhouette read at 16px)
        f'<line x1="3" y1="32" x2="1" y2="31" stroke="{BRAND_HOT}" '
        f'stroke-width="1.2" stroke-linecap="round" opacity="0.85"/>'
        f'<line x1="61" y1="32" x2="63" y2="31" stroke="{BRAND_COOL}" '
        f'stroke-width="1.2" stroke-linecap="round" opacity="0.85"/>'
        f'</svg>'
    )


@lru_cache(maxsize=64)
def mark_gradient_v(size: int = 64, animate: bool = False) -> str:
    """Bold geometric V — doubles as the monogram."""
    uid = _brand_uid()
    del animate  # static mark
    return (
        f'<svg class="vz-mark vz-grad-v" viewBox="0 0 64 64" width="{size}" height="{size}" '
        f'xmlns="http://www.w3.org/2000/svg" role="img" aria-label="Vizualize V monogram">'
        f'{_brand_defs_duo(uid)}'
        f'<path d="M10 12 L32 54 L54 12 L44 12 L32 36 L20 12 Z" '
        f'fill="url(#vz-duo-{uid})" stroke="url(#vz-duo-h-{uid})" stroke-width="0.6" '
        f'stroke-linejoin="round" filter="url(#vz-glow-{uid})"/>'
        f'</svg>'
    )


@lru_cache(maxsize=64)
def mark_orbital_v(size: int = 64, animate: bool = True) -> str:
    """V letterform + orbiting particle ring — the canonical default."""
    uid = _brand_uid()
    orbit_anim = (
        f'<animateTransform attributeName="transform" type="rotate" '
        f'from="0 32 32" to="360 32 32" dur="11s" repeatCount="indefinite"/>'
        if animate else ""
    )
    return (
        f'<svg class="vz-mark vz-orbital-v" viewBox="0 0 64 64" width="{size}" height="{size}" '
        f'xmlns="http://www.w3.org/2000/svg" role="img" aria-label="Vizualize orbital V mark">'
        f'{_brand_defs_duo(uid)}'
        f'<ellipse cx="32" cy="32" rx="26" ry="10" fill="none" '
        f'stroke="url(#vz-duo-h-{uid})" stroke-width="1.2" opacity="0.55" '
        f'transform="rotate(-22 32 32)"/>'
        f'<path d="M14 16 L32 50 L50 16 L42 16 L32 34 L22 16 Z" '
        f'fill="url(#vz-duo-{uid})" filter="url(#vz-glow-{uid})"/>'
        f'<g>{orbit_anim}'
        f'<circle cx="58" cy="32" r="2.4" fill="{BRAND_HOT}" filter="url(#vz-glow-{uid})"/>'
        f'<circle cx="6" cy="32" r="1.4" fill="{BRAND_COOL}" opacity="0.85"/>'
        f'</g>'
        f'</svg>'
    )


@lru_cache(maxsize=64)
def mark_infinity(size: int = 64, animate: bool = True) -> str:
    """Continuous loop that also reads as a V."""
    uid = _brand_uid()
    flow = (
        f'<animate attributeName="stroke-dashoffset" from="120" to="0" dur="6s" '
        f'repeatCount="indefinite"/>'
        if animate else ""
    )
    return (
        f'<svg class="vz-mark vz-infinity" viewBox="0 0 64 64" width="{size}" height="{size}" '
        f'xmlns="http://www.w3.org/2000/svg" role="img" aria-label="Vizualize infinity loop">'
        f'{_brand_defs_duo(uid)}'
        f'<path d="M10 32 C 10 18, 28 18, 32 32 C 36 46, 54 46, 54 32 '
        f'C 54 18, 36 18, 32 32 C 28 46, 10 46, 10 32 Z" '
        f'fill="none" stroke="url(#vz-duo-h-{uid})" stroke-width="3" stroke-linecap="round" '
        f'stroke-linejoin="round" filter="url(#vz-glow-{uid})" '
        f'stroke-dasharray="60 60">{flow}</path>'
        f'<circle cx="32" cy="32" r="2.2" fill="{BRAND_WHITE}" opacity="0.9"/>'
        f'</svg>'
    )


BRAND_ICON_REGISTRY: dict[str, Callable[..., str]] = {
    "lens": mark_lens,
    "orbit": mark_orbit,
    "prism": mark_prism,
    "eye": mark_eye,
    "gradient_v": mark_gradient_v,
    "orbital_v": mark_orbital_v,
    "infinity": mark_infinity,
}

BRAND_ICON_LABELS: dict[str, str] = {
    "lens": "Lens",
    "orbit": "Orbit",
    "prism": "Prism",
    "eye": "Eye",
    "gradient_v": "Gradient V",
    "orbital_v": "Orbital V",
    "infinity": "Infinity",
}


def brand_icon(name: str | None = None, size: int = 28, animate: bool = True) -> str:
    """Return the inline SVG for the named icon (defaults to BRAND_PRIMARY_ICON)."""
    key = (name or BRAND_PRIMARY_ICON).strip().lower()
    fn = BRAND_ICON_REGISTRY.get(key, mark_orbital_v)
    return fn(size=size, animate=animate)


@lru_cache(maxsize=32)
def wordmark(size: int = 28, animate: bool = True) -> str:
    """'Vizualize' set in Unbounded with the neon duo gradient."""
    uid = _brand_uid()
    # Height-driven sizing: width fits the word at the chosen pixel height.
    height = max(14, size)
    width = int(height * 4.9)
    shimmer = (
        f'<animate attributeName="x1" values="-0.4;0.4;1.1;-0.4" dur="8s" '
        f'repeatCount="indefinite"/>'
        f'<animate attributeName="x2" values="0.4;1.1;1.8;0.4" dur="8s" '
        f'repeatCount="indefinite"/>'
        if animate else ""
    )
    return (
        f'<svg class="vz-wordmark" viewBox="0 0 490 100" width="{width}" height="{height}" '
        f'xmlns="http://www.w3.org/2000/svg" role="img" aria-label="Vizualize" '
        f'preserveAspectRatio="xMinYMid meet">'
        f'<defs>'
        f'<linearGradient id="vz-wm-{uid}" x1="0" y1="0.5" x2="1" y2="0.5">'
        f'<stop offset="0%" stop-color="{BRAND_HOT}"/>'
        f'<stop offset="50%" stop-color="{BRAND_WHITE}"/>'
        f'<stop offset="100%" stop-color="{BRAND_COOL}"/>'
        f'{shimmer}'
        f'</linearGradient>'
        f'</defs>'
        f'<text x="0" y="78" fill="url(#vz-wm-{uid})" '
        f'font-family="Unbounded, Inter, system-ui, sans-serif" '
        f'font-size="78" font-weight="600" letter-spacing="-1.6" '
        f'style="white-space:nowrap;">Vizualize</text>'
        f'</svg>'
    )


def monogram(size: int = 96, animate: bool = False) -> str:
    """Large stylized V — alias for the gradient_v mark at bigger sizes."""
    return mark_gradient_v(size=size, animate=animate)


@lru_cache(maxsize=32)
def lockup(icon: str | None = None, size: int = 28, animate: bool = True) -> str:
    """Icon + wordmark side-by-side for the top bar."""
    icon_svg = brand_icon(icon, size=size + 4, animate=animate)
    word_svg = wordmark(size=size, animate=animate)
    return (
        f'<span class="vz-lockup" style="display:inline-flex;align-items:center;gap:8px;'
        f'white-space:nowrap;line-height:1;">'
        f'<span class="vz-lockup-icon" style="display:inline-flex;align-items:center;">'
        f'{icon_svg}</span>'
        f'<span class="vz-lockup-word" style="display:inline-flex;align-items:center;">'
        f'{word_svg}</span>'
        f'</span>'
    )


def build_favicon_image(size: int = 128) -> Image.Image:
    """Render a rasterized 'eye with V pupil' favicon using PIL primitives.

    Streamlit's `page_icon` accepts a PIL Image directly, which sidesteps
    the SVG-in-favicon edge cases across browsers. This mirrors the
    canonical `mark_eye` composition so the browser tab matches the
    in-app logo.
    """
    from PIL import ImageDraw

    img = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)

    hot = (255, 62, 138, 255)
    cool = (43, 229, 229, 255)
    white = (244, 244, 250, 240)
    iris_glow = (255, 120, 170, 60)

    lid_stroke = max(3, int(size * 0.075))
    v_stroke = max(3, int(size * 0.10))

    # Almond lid approximated as a horizontally stretched ellipse.
    lid_pad_x = int(size * 0.06)
    lid_pad_y = int(size * 0.24)
    lid_box = (lid_pad_x, lid_pad_y, size - lid_pad_x, size - lid_pad_y)
    draw.ellipse(lid_box, outline=hot, width=lid_stroke)

    # Soft iris fill (hot-tinted circle behind the V).
    iris_pad = int(size * 0.30)
    iris_box = (iris_pad, iris_pad, size - iris_pad, size - iris_pad)
    draw.ellipse(iris_box, fill=iris_glow)

    # Iris ring accent.
    draw.ellipse(iris_box, outline=cool, width=max(1, int(size * 0.015)))

    # V pupil — two strokes meeting at the bottom of the iris.
    v_top_y = int(size * 0.34)
    v_bot_y = int(size * 0.66)
    v_left_x = int(size * 0.34)
    v_right_x = int(size * 0.66)
    v_mid_x = size / 2
    draw.line([(v_left_x, v_top_y), (v_mid_x, v_bot_y)], fill=hot, width=v_stroke)
    draw.line([(v_mid_x, v_bot_y), (v_right_x, v_top_y)], fill=cool, width=v_stroke)

    # Vertex hotspot.
    hotspot_r = max(2, int(size * 0.03))
    cx, cy = int(v_mid_x), int(v_bot_y)
    draw.ellipse(
        (cx - hotspot_r, cy - hotspot_r, cx + hotspot_r, cy + hotspot_r),
        fill=white,
    )

    # Corner sparkle — faint highlight that gives the eye "life".
    sp = max(2, int(size * 0.025))
    spx, spy = int(size * 0.27), int(size * 0.37)
    draw.ellipse((spx - sp, spy - sp, spx + sp, spy + sp), fill=white)

    return img


def signature_animation(size: int = 64) -> str:
    """Boot signature — eye → beam reveal → Vizualize wordmark.

    The transition between eye and wordmark is a continuous, coordinated
    motion (not a flat crossfade): the eye blooms outward + fades while
    a luminous horizontal beam sweeps across the stage from the V's
    centre, and the wordmark materializes through the beam's wake. Three
    motions happen simultaneously, so there's never a static frame.

    Timeline:
      0.00–0.55s  Eye forms (lid stroke, iris glow, ring, inner, V pupil).
      0.55–1.20s  Eye holds; iris ring rotates slowly, V breathes gently.
      1.20–1.60s  Transition:
                    • Eye group blooms (scale 1→1.22) and fades out.
                    • Beam draws out from V centre — scaleX 0→1 → a wide
                      horizontal shaft of light across the stage.
                    • Iris glow swells briefly (scale 1→2, opacity fade)
                      filling the stage with a hot→cool wash.
      1.45–2.00s  Wordmark emerges through the beam (scale 0.88→1,
                  opacity 0→1, slight upward drift).
      1.60–2.10s  Beam + wash dissipate, leaving the wordmark alone.
      2.00–2.60s  Wordmark holds centred.
      2.60s+      Container dismiss takes it away.
    """
    uid = _brand_uid()
    height = max(20, size)
    width = int(height * 2.78)
    return (
        f'<svg class="vz-signature" viewBox="0 0 1000 360" width="{width}" height="{height}" '
        f'xmlns="http://www.w3.org/2000/svg" role="img" aria-label="Vizualize signature" '
        f'preserveAspectRatio="xMidYMid meet">'
        f'<defs>'
        f'<linearGradient id="vz-sig-{uid}" x1="0" y1="0.5" x2="1" y2="0.5">'
        f'<stop offset="0%" stop-color="{BRAND_HOT}"/>'
        f'<stop offset="50%" stop-color="{BRAND_WHITE}"/>'
        f'<stop offset="100%" stop-color="{BRAND_COOL}"/>'
        f'</linearGradient>'
        f'<linearGradient id="vz-sig-v-{uid}" x1="0" y1="0" x2="1" y2="1">'
        f'<stop offset="0%" stop-color="{BRAND_HOT}"/>'
        f'<stop offset="100%" stop-color="{BRAND_COOL}"/>'
        f'</linearGradient>'
        f'<radialGradient id="vz-sig-iris-{uid}" cx="50%" cy="50%" r="60%">'
        f'<stop offset="0%" stop-color="{BRAND_HOT}" stop-opacity="0.9"/>'
        f'<stop offset="55%" stop-color="{BRAND_COOL}" stop-opacity="0.45"/>'
        f'<stop offset="100%" stop-color="{BRAND_COOL}" stop-opacity="0"/>'
        f'</radialGradient>'
        # Horizontal beam — white-hot at centre, fades to transparent
        # at both ends so it reads as a light streak, not a flat bar.
        f'<linearGradient id="vz-sig-beam-{uid}" x1="0" y1="0.5" x2="1" y2="0.5">'
        f'<stop offset="0%"  stop-color="{BRAND_COOL}" stop-opacity="0"/>'
        f'<stop offset="20%" stop-color="{BRAND_COOL}" stop-opacity="0.9"/>'
        f'<stop offset="50%" stop-color="{BRAND_WHITE}" stop-opacity="1"/>'
        f'<stop offset="80%" stop-color="{BRAND_HOT}" stop-opacity="0.9"/>'
        f'<stop offset="100%" stop-color="{BRAND_HOT}" stop-opacity="0"/>'
        f'</linearGradient>'
        f'</defs>'

        # ═══ EYE ═══════════════════════════════════════════════════
        f'<g class="vz-sig-eye-wrap">'
        f'<ellipse class="vz-sig-iris-glow" cx="500" cy="180" rx="72" ry="72" '
        f'fill="url(#vz-sig-iris-{uid})"/>'
        f'<path class="vz-sig-lid" '
        f'd="M290 180 Q500 40 710 180 Q500 320 290 180 Z" fill="none" '
        f'stroke="url(#vz-sig-{uid})" stroke-width="5" stroke-linecap="round" '
        f'stroke-linejoin="round"/>'
        f'<g class="vz-sig-iris-ring">'
        f'<circle cx="500" cy="180" r="72" fill="none" '
        f'stroke="{BRAND_HOT}" stroke-width="1.8" stroke-dasharray="6 7" '
        f'opacity="0.8"/>'
        f'</g>'
        f'<circle class="vz-sig-iris-inner" cx="500" cy="180" r="50" fill="none" '
        f'stroke="{BRAND_COOL}" stroke-width="1.1" opacity="0.55"/>'
        f'<g class="vz-sig-v-wrap">'
        f'<path class="vz-sig-v" '
        f'd="M462 138 L500 224 L538 138 L525 138 L500 197 L475 138 Z" '
        f'fill="url(#vz-sig-v-{uid})"/>'
        f'</g>'
        f'</g>'

        # ═══ BEAM — horizontal light sweep (grows from V centre) ═══
        f'<rect class="vz-sig-beam" x="0" y="176" width="1000" height="8" '
        f'rx="4" fill="url(#vz-sig-beam-{uid})" opacity="0"/>'

        # ═══ WORDMARK — emerges through the beam ══════════════════
        f'<g class="vz-sig-wordmark-wrap">'
        f'<text class="vz-sig-wordmark-fill" x="500" y="216" text-anchor="middle" '
        f'font-family="Unbounded, Inter, system-ui, sans-serif" '
        f'font-size="156" font-weight="600" letter-spacing="-4" '
        f'fill="url(#vz-sig-{uid})">Vizualize</text>'
        f'</g>'

        f'</svg>'
    )


def _session_product_type() -> str:
    return str(st.session_state.get("product_type", "Postcard"))


def _session_sticker_shape() -> str | None:
    if is_sticker_product(_session_product_type()):
        return str(st.session_state.get("sticker_shape", "Circle"))
    return None


def _artwork_px_from_metadata(metadata: dict[str, Any] | None) -> tuple[int, int]:
    pt = (metadata or {}).get("product_type") or _session_product_type()
    return artwork_target_pixels(pt)


def _video_output_dir_from_saved_metadata(meta: dict[str, Any] | None) -> Path:
    if not meta:
        return OUTPUTS_VIDEO_DIR
    pt = meta.get("product_type") or meta.get("asset_type")
    return video_output_dir_for_product(str(pt) if pt else None)


def _get_session_id() -> str:
    """Return the current Streamlit session ID (stable across reruns).

    Must match between the main script and ``@st.fragment`` callbacks: in some
    Streamlit versions ``get_script_run_ctx()`` is ``None`` inside fragments,
    which used to send the video monitor to a random fallback UUID while the
    Generate button stored tasks under the real ``session_id`` — the worker
    finished but the UI never saw ``completed``, so the second run looked
    \"stuck\" and ``latest_video_run`` never updated.

    We therefore **cache** the real session id in ``session_state`` the first
    time we see it, and fragments reuse that cache when ctx is missing.
    """
    try:
        from streamlit.runtime.scriptrunner import get_script_run_ctx
        ctx = get_script_run_ctx()
        if ctx is not None and getattr(ctx, "session_id", None) is not None:
            sid = str(ctx.session_id)
            st.session_state["_stable_bg_task_session_id"] = sid
            return sid
    except Exception:
        pass
    cached = st.session_state.get("_stable_bg_task_session_id")
    if isinstance(cached, str) and cached:
        return cached
    if "bg_task_session_fallback" not in st.session_state:
        st.session_state.bg_task_session_fallback = str(uuid.uuid4())
    return st.session_state.bg_task_session_fallback

_IMG_GEN_DIALOG_WORK: Callable[[], None] | None = None


@st.dialog("Generating artwork")
def _open_image_generation_dialog() -> None:
    """Run pending image work inside a centered dialog so progress bars appear in the middle."""
    global _IMG_GEN_DIALOG_WORK
    work = _IMG_GEN_DIALOG_WORK
    _IMG_GEN_DIALOG_WORK = None
    if work is None:
        return
    overlay_slot = st.empty()
    overlay_slot.markdown(
        _cool_loading_card_html(
            kind="image",
            title="Generating artwork",
            message="Sending prompt to the image model…",
            progress=None,
            overlay=False,
        ),
        unsafe_allow_html=True,
    )
    try:
        work()
    except Exception as exc:
        try:
            overlay_slot.empty()
        except Exception:
            pass
        st.error(str(exc))
        return
    try:
        overlay_slot.empty()
    except Exception:
        pass
    # Rerun so the dialog closes and the main canvas shows fresh results (work may not call rerun).
    st.rerun()


def schedule_image_generation_dialog(work: Callable[[], None]) -> None:
    global _IMG_GEN_DIALOG_WORK
    _IMG_GEN_DIALOG_WORK = work
    _open_image_generation_dialog()


OPENAI_IMAGE_MODEL = "gpt-image-1.5"
AUDIO_TRANSCRIPTION_MODEL = "gpt-4o-mini-transcribe"
VIDEO_PROMPT_BUILDER_MODEL = "gpt-4o-mini"
GEMINI_DIRECTOR_PROMPT_MODEL = "gemini-3-flash-preview"
# Vision model used to look at the postcard and generate animation ideas.
ANIMATION_IDEA_GEN_MODEL = "gpt-4o"
# Vision model used to brainstorm slogan candidates for a postcard.
# GPT-4o is great at reading tone + visual content and producing
# punchy short copy in one pass — the same model the animation idea
# generator uses, kept in sync for consistency.
SLOGAN_IDEA_GEN_MODEL = "gpt-4o"

# System prompt for the Animation Idea Generator.
# Tone: viral-funny, charismatic, wow-factor — NOT educational/informational.
ANIMATION_IDEA_GEN_SYSTEM = """\
You are an AR animation director writing short animation directions for an AI video model.

The AI video model receives the postcard image AS THE INPUT FRAME and your text as \
a direction for how the existing artwork should animate. The model does NOT create \
new characters — it animates what is already in the image. Your direction must \
describe EXACTLY what is visible in the postcard and how it moves.

CRITICAL RULES:
• Describe the subjects, people, creatures, or scene elements EXACTLY as they \
appear in the postcard — their clothing, pose, setting. Never say "a scuba diver" \
if you can say "the two scuba divers in wetsuits already on the card."
• The postcard background plate is STATIC and LOCKED — it never moves, zooms, \
or scales. Only subjects WITHIN the artwork animate.
• Lean into: subjects popping toward the viewer, fun motion that matches the mood \
of the scene, comedic or jaw-dropping payoffs.
• FUNNY and CHARISMATIC first — if it wouldn't make someone smirk or gasp, scrap it.
• NEVER create new characters, change appearances, or re-imagine the scene. \
Animate what is already there.
• No camera movement. No text. No new backgrounds.

Look at the postcard and generate 4 animation concepts. Each concept must be a \
short DIRECTION for the video model — referencing the actual visible subjects.

Return ONLY valid JSON — a list of exactly 4 objects, no markdown, no commentary:
[
  {
    "title": "Catchy title (5 words max)",
    "hook": "One punchy sentence — the vibe or joke summed up.",
    "prompt": "2–3 sentence direction. Start by naming the exact subjects visible in the postcard, then describe their specific motion and the comedic or wow-factor payoff. Keep it tight and visual."
  }
]
"""

# System prompt for the Slogan Idea Generator.
#
# The user types a slogan onto a souvenir postcard front (and back).  This
# generator looks at the postcard image and produces 6 candidate slogans
# the user can hit ↺ on until one feels right.  The slogans need to:
#   * fit on a postcard headline band — 2–6 words is the sweet spot
#   * be FUN, charming, retail-friendly — what you'd actually see on
#     a Florida souvenir at a beach gift shop, a magnet, a tee
#   * play off whatever is visible in the artwork (specific subjects,
#     locations, vibes) so the slogan and the picture tell the same joke
#   * stay G-rated / family-friendly — no profanity, no innuendo
#   * vary in tone across the 6 so the user has real choice (one pun,
#     one sweet, one retro, one cheeky, etc.) instead of 6 takes on
#     the same idea
SLOGAN_IDEA_GEN_SYSTEM = """\
You are a souvenir-postcard copywriter for a Florida-themed gift line.

The user will show you a postcard image. Your job: brainstorm 6 short
catchy slogans they can stamp across the front of the card.

CRITICAL RULES:
• 2–6 words each. Postcard headline length, not a paragraph.
• PLAY OFF the actual artwork — the subjects, the location, the mood
  you can see. If the card shows manatees snorkeling, the slogans
  should be about manatees / snorkeling / Florida springs, not generic
  "beach vibes".
• Vary the tone across the 6 so the user has real options:
    – one pun / wordplay
    – one sweet / heartfelt
    – one retro / vintage feel
    – one cheeky / a-little-sassy (still G-rated)
    – one classic Florida souvenir energy ("Greetings from…")
    – one bold one-liner the user wouldn't have thought of
• G-rated. Family-friendly. No profanity, no innuendo, no political
  references, no copyrighted phrases or trademarks.
• Title Case ("Salty Hair, Don't Care") unless ALL CAPS reads better
  for the vibe.
• No emoji. No quotation marks around the slogan in the output.

Look at the postcard. Identify the actual subjects + setting. Then
generate 6 slogan candidates that genuinely fit THIS card.

Return ONLY valid JSON — a list of exactly 6 objects, no markdown, no
commentary, no surrounding text:
[
  {
    "slogan": "Salty Hair, Don't Care",
    "vibe": "cheeky beach-pun"
  }
]
"""
SOURCE_IMAGE_SIZE = "1024x1536"
SLOGAN_GRAPHIC_SIZE = "1536x1024"
SLOGAN_EDITOR_PREVIEW_WIDTH = 520
OPENAI_REQUEST_TIMEOUT_SECONDS = 240.0
OPENAI_REQUEST_MAX_RETRIES = 1
OPENAI_IMAGE_OPERATION_ATTEMPTS = 4
OPENAI_AUDIO_OPERATION_ATTEMPTS = 3
DIRECTOR_PROMPT_AUDIO_OPERATION_ATTEMPTS = 6
OPENAI_AUDIO_TIMEOUT_SECONDS = 600
DIRECTOR_PROMPT_AUDIO_CHUNK_SECONDS = 30
DIRECTOR_PROMPT_MAX_AUDIO_BYTES = 250 * 1024 * 1024
LOCAL_WHISPER_MODEL = "base"
OPENAI_RETRY_BASE_DELAY_SECONDS = 2.0
BATCH_OPTIONS = [2, 4, 6, 8]
SLOGAN_LAYOUT_OPTIONS = ["Auto", "Single line", "Two line", "Three line", "Stacked"]
SLOGAN_LETTER_SPACING_OPTIONS = ["Tight", "Regular", "Wide"]
SLOGAN_WARP_OPTIONS = ["None", "Arch up", "Arch down", "Wave", "Flag", "Pinch"]
BACK_SLOGAN_DEFAULT_SCALE_PCT = 118
BACK_SLOGAN_DEFAULT_OFFSET_X_PCT = 0
BACK_SLOGAN_DEFAULT_OFFSET_Y_PCT = -6
GENERATION_MODE_OPTIONS = ["New", "Create Variations", "Edit Existing", "From Library", "Redesign"]
MEDIA_MODE_OPTIONS = ["Image", "Video", "Audio"]
WORKSPACE_OPTIONS = ["Front artwork", "Postcard back", "PNG converter"]
RECENT_IMAGE_SELECTION_KEY = "recent_image_selection"
RECENT_IMAGE_WIDGET_KEY = "recent_image_selection_widget"
REFERENCE_UPLOADER_KEY = "new_design_reference_assets"
COMPARISON_SELECTION_KEY = "comparison_selection"
POSTCARD_BACK_WORKSPACE = "Postcard back"
FRONT_ARTWORK_WORKSPACE = "Front artwork"
QR_INTEGRATION_WORKSPACE = "QR integration"
PNG_CONVERTER_WORKSPACE = "PNG converter"
AR_WORKSPACE = "AR"
REFERENCE_IMAGE_EXTENSIONS = {".png", ".jpg", ".jpeg", ".webp", ".bmp", ".tif", ".tiff"}
REFERENCE_VIDEO_EXTENSIONS = {".mp4", ".mov", ".m4v", ".webm"}
REFERENCE_TEXT_EXTENSIONS = {".txt", ".md", ".json", ".csv"}
REFERENCE_UPLOAD_TYPES = [
    "png",
    "jpg",
    "jpeg",
    "webp",
    "bmp",
    "tif",
    "tiff",
    "mp4",
    "mov",
    "m4v",
    "webm",
    "txt",
    "md",
    "json",
    "csv",
]
QR_UPLOAD_TYPES = ["png", "jpg", "jpeg", "webp", "bmp", "tif", "tiff"]
QR_BADGE_FIXED_SCALE_PCT = 25
QR_CODE_FIXED_SCALE_PCT = 115
PNG_OUTPUT_SIZE_LIMIT_BYTES = 2 * 1024 * 1024
PNG_CONVERTER_SUPPORTED_EXTENSIONS = {".ai", ".pdf", ".tif", ".tiff"}
MAX_REFERENCE_TEXT_CHARS = 1800
MAX_COMPARISON_SELECTIONS = 4
OPENAI_OPERATION_STATUS_CALLBACK: Callable[[str], None] | None = None

# Prefer the project's .env values over any stale inherited shell variables so the
# running app always uses the key the user most recently saved locally.
load_dotenv(override=True)


def inject_app_styles() -> None:
    wide_image_left_rail = (
        st.session_state.get("media_mode") == "Image"
        and st.session_state.get("workspace_page", FRONT_ARTWORK_WORKSPACE)
        != POSTCARD_BACK_WORKSPACE
    )
    wide_left_rail_css = ""
    if wide_image_left_rail:
        wide_left_rail_css = """
        /* Spacious left toolbar — Image workspaces except Postcard back */
        section.main [data-testid="column"]:nth-child(1) div[data-testid="stVerticalBlockBorderWrapper"] {
            padding: 0.82rem 1.05rem !important;
        }
        """

    postcard_preview_css = ""
    if (
        st.session_state.get("media_mode") == "Image"
        and st.session_state.get("workspace_page") == POSTCARD_BACK_WORKSPACE
    ):
        postcard_preview_css = """
        /* Postcard back — middle column: nested 50/50 previews must shrink (no horizontal scroll) */
        section.main [data-testid="column"]:nth-child(2) [data-testid="column"] {
            min-width: 0 !important;
        }
        section.main [data-testid="column"]:nth-child(2) [data-testid="column"] [data-testid="stImage"] img {
            width: 100% !important;
            max-width: 100% !important;
            height: auto !important;
            object-fit: contain !important;
        }
        section.main [data-testid="column"]:nth-child(2) [data-testid="stImage"] img {
            width: 100% !important;
            max-width: 100% !important;
            height: auto !important;
            object-fit: contain !important;
        }
        section.main [data-testid="column"]:nth-child(2) [data-testid="column"] iframe {
            max-width: 100% !important;
        }
        """

    st.markdown(
        """
        <style>
        @import url('https://fonts.googleapis.com/css2?family=Unbounded:wght@300..800&family=DM+Sans:wght@400..700&family=JetBrains+Mono:wght@500&display=swap');

        /* ═══ 00 · tokens ══════════════════════════════════════════════ */
        :root {
            color-scheme: dark;

            /* ── Burnished gold + champagne duo ────────────────── */
            /* --hot  = burnished gold  (#67E8F9 · rgb 103,232,249) */
            /* --cool = pale champagne  (#A5F3FC · rgb 165,243,252) */
            --hot:        #67E8F9;
            --cool:       #A5F3FC;
            --hot-dim:    rgba(103, 232, 249, 0.22);
            --cool-dim:   rgba(165, 243, 252, 0.22);
            --hot-glow:   rgba(103, 232, 249, 0.55);
            --cool-glow:  rgba(165, 243, 252, 0.55);
            --duo:        linear-gradient(135deg, #A5F3FC 0%, #67E8F9 50%, #1E40AF 100%);
            --duo-soft:   linear-gradient(135deg, rgba(165,243,252,.18) 0%, rgba(103,232,249,.18) 100%);

            /* ── Surface system — warm charcoal ────────────────── */
            --base-0:     #050810;
            --base-1:     #0B1020;
            --base-2:     #141C30;
            --base-3:     #1E2946;

            /* ── Glass ────────────────────────────────────────── */
            /* Strong-glass formulation: 86% warm-charcoal slab reads
               crisply over the static warm-charcoal backdrop.  The
               1px dark contour ring in --glass-shadow makes every
               panel snap forward regardless of the hue behind it.    */
            --glass-tint:    rgba(11, 16, 32, 0.86);
            --glass-border:  rgba(248, 250, 252, 0.16);
            --glass-edge:    linear-gradient(135deg,
                               rgba(165,243,252,0.28) 0%,
                               rgba(248,250,252,0.06) 40%,
                               rgba(103,232,249,0.28) 100%);
            --glass-shadow:  0 28px 80px -12px rgba(0, 0, 0, 0.85),
                             0 0 0 1px rgba(0, 0, 0, 0.35),
                             0 2px 0 inset rgba(248, 250, 252, 0.08);

            /* ── Text ─ limewash hierarchy ─────────────────────── */
            --text-0:     #F8FAFC;
            --text-1:     #CBD5E1;
            --text-2:     #7B8AB0;

            /* ── Status ───────────────────────────────────────── */
            --danger:     #F87171;
            --warn:       #F59E0B;
            --success:    #34D399;

            /* ── Motion ───────────────────────────────────────── */
            --e-spring:    cubic-bezier(0.25, 1.5, 0.35, 1);
            --e-smooth:    cubic-bezier(0.22, 1, 0.36, 1);
            --e-snap:      cubic-bezier(0.7, 0, 0.2, 1);
            --d-fast:      160ms;
            --d-med:       320ms;
            --d-slow:      560ms;
            --d-cinematic: 1200ms;

            /* ── Spacing / radius ─────────────────────────────── */
            --s-1: 4px;  --s-2: 8px;  --s-3: 12px;  --s-4: 16px;
            --s-5: 24px; --s-6: 32px; --s-7: 48px;  --s-8: 64px;
            --r-sm: 8px;  --r-md: 12px;  --r-lg: 16px;  --r-xl: 24px;  --r-pill: 999px;

            /* ── Blur tiers ───────────────────────────────────── */
            --blur-1:  blur(12px) saturate(1.6);
            --blur-2:  blur(24px) saturate(1.9);
            --blur-3:  blur(48px) saturate(2.1);

            /* ── Typography ───────────────────────────────────── */
            --font-display: 'Unbounded', system-ui, sans-serif;
            --font-sans:    'DM Sans', system-ui, sans-serif;
            --font-mono:    'JetBrains Mono', ui-monospace, monospace;

            /* ── Legacy pt-* aliases (cascade safety) ─────────── */
            --pt-bg-0: var(--base-0); --pt-bg-1: var(--base-1);
            --pt-bg-2: var(--base-2); --pt-bg-3: var(--base-3);
            --pt-panel: var(--glass-tint); --pt-panel-strong: var(--base-2);
            --pt-glass: var(--glass-tint); --pt-glass-strong: var(--base-2);
            --pt-text-0: var(--text-0); --pt-text-1: var(--text-1);
            --pt-text-2: var(--text-2); --pt-text-3: var(--text-2);
            --pt-border: var(--glass-border); --pt-border-strong: rgba(248,250,252,0.12);
            --pt-border-glow: var(--hot-glow);
            --pt-accent: var(--hot); --pt-accent-2: var(--cool);
            --pt-accent-glass: var(--hot-dim);
            --pt-pink-glass: var(--hot-dim);
            --pt-gold: var(--hot); --pt-gold-light: var(--cool);
            --pt-rose: var(--danger); --pt-lilac: #A78BFA;
            --pt-blur: var(--blur-1); --pt-blur-strong: var(--blur-2);
            --pt-spring: var(--e-spring); --pt-ease: var(--e-smooth);
            --pt-focus-ring: 0 0 0 3px var(--cool-dim);
            --pt-font-sans: var(--font-sans);
            --pt-font-display: var(--font-display);
            --pt-font-mono: var(--font-mono);
            --pt-r-sm: var(--r-sm); --pt-r-md: var(--r-md);
            --pt-r-lg: var(--r-lg); --pt-r-xl: var(--r-xl);
            --pt-r-2xl: var(--r-xl);

            /* extra compat */
            --accent: var(--hot);
            --accent-lit: var(--cool);
            --accent-dim: var(--hot-dim);
            --accent-glow: var(--hot-glow);
            --bg-0: var(--base-0); --bg-1: var(--base-1);
            --bg-2: var(--base-2); --bg-3: var(--base-3);
            --bg-4: #28344E;
            --line-1: var(--glass-border); --line-2: rgba(248,250,252,0.12);
            --line-3: rgba(248,250,252,0.18);
        }

        /* ═══ 01 · reset + typography ══════════════════════════════════ */

        @keyframes pt-morph-in {
            0%   { opacity: 0; transform: translateY(14px) scale(0.985); filter: blur(6px); }
            60%  { opacity: 1; transform: translateY(-2px) scale(1.003); filter: blur(0); }
            100% { opacity: 1; transform: translateY(0) scale(1); filter: blur(0); }
        }
        @keyframes pt-fade-in { from { opacity: 0; } to { opacity: 1; } }
        @keyframes pt-slide-up {
            from { opacity: 0; transform: translateY(20px); }
            to   { opacity: 1; transform: translateY(0); }
        }
        @keyframes pt-glow-pulse {
            0%, 100% { opacity: 0.5; }
            50%      { opacity: 1; }
        }
        @keyframes pt-shimmer {
            0%   { background-position: -200% center; }
            100% { background-position: 200% center; }
        }
        @keyframes pt-spin-slow  { to { transform: rotate(360deg); } }
        @keyframes pt-spin-rev   { to { transform: rotate(-360deg); } }
        @keyframes pt-breathe {
            0%, 100% { transform: scale(1); opacity: 0.6; }
            50%      { transform: scale(1.06); opacity: 1; }
        }
        @keyframes pt-progress-shimmer {
            0%   { background-position: -200% 0; }
            100% { background-position: 200% 0; }
        }
        @keyframes pt-scale-in {
            from { opacity: 0; transform: scale(0.92); }
            to   { opacity: 1; transform: scale(1); }
        }
        @keyframes pt-sweep {
            0%   { left: -100%; }
            100% { left: 200%; }
        }
        /* (legacy pt-aurora keyframes intentionally removed; the
           backdrop is now a static warm-charcoal gradient.)         */
        @keyframes pt-topbar-line {
            0%   { background-position: -200% 0; }
            100% { background-position: 200% 0; }
        }
        @keyframes pt-boot-shard-in {
            0%   { opacity: 0; transform: translate(var(--sx,0), var(--sy,0)) rotate(var(--sr,0deg)) scale(0.4); }
            70%  { opacity: 1; transform: translate(0,0) rotate(0deg) scale(1.04); }
            100% { opacity: 1; transform: translate(0,0) rotate(0deg) scale(1); }
        }
        @keyframes pt-boot-mark-in {
            0%   { opacity: 0; filter: blur(20px); transform: scale(0.8); }
            100% { opacity: 1; filter: blur(0); transform: scale(1); }
        }
        @keyframes pt-boot-dismiss {
            0%   { opacity: 1; }
            100% { opacity: 0; transform: scale(1.08); pointer-events: none; }
        }
        @keyframes pt-orb-breathe {
            0%, 100% { transform: scale(1); }
            50%      { transform: scale(1.05); }
        }
        @keyframes pt-orb-generate {
            0%, 100% { transform: scale(1); }
            50%      { transform: scale(1.10); }
        }
        @keyframes pt-orb-complete {
            0%   { transform: scale(1); opacity: 1; }
            100% { transform: scale(1.3); opacity: 0; }
        }
        @keyframes pt-ring1 { to { transform: rotate(360deg); } }
        @keyframes pt-ring2 { to { transform: rotate(-360deg); } }
        @keyframes pt-ring3 { to { transform: rotate(360deg); } }
        @keyframes pt-cmdk-in {
            from { opacity: 0; transform: scale(0.96) translateY(8px); }
            to   { opacity: 1; transform: scale(1) translateY(0); }
        }
        @keyframes pt-cmdk-out {
            from { opacity: 1; transform: scale(1); }
            to   { opacity: 0; transform: scale(0.98); }
        }

        html, body, .stApp, [data-testid="stAppViewContainer"] {
            font-family: var(--font-sans);
            font-size: 14px;
            font-weight: 400;
            line-height: 1.5;
            letter-spacing: 0em;
            color: var(--text-0);
            -webkit-font-smoothing: antialiased;
            -moz-osx-font-smoothing: grayscale;
            text-rendering: optimizeLegibility;
        }

        /* Warm-charcoal base — painted on html/body so the whole
           viewport sits on one calm dark gradient.  All Streamlit
           container chrome above is forced transparent via a max-
           specificity selector list so this gradient shows through
           end-to-end.  `!important` everywhere defeats Streamlit
           1.50's theme engine which also uses !important on its own
           backgroundColor rules.                                     */
        html, body {
            background: linear-gradient(175deg, #050810 0%, #0B1020 60%, #0a0805 100%) fixed !important;
            background-color: #050810 !important;
        }
        html body .stApp,
        html body [data-testid="stApp"],
        html body [data-testid="stAppViewContainer"],
        html body [data-testid="stAppViewContainer"] > .main,
        html body [data-testid="stMain"],
        html body [data-testid="stMainBlockContainer"],
        html body section.main,
        html body .block-container,
        html body .main,
        html body .stAppHeader,
        html body [data-testid="stHeader"],
        html body [data-testid="stSidebarContent"],
        html body [data-testid="stDecoration"] {
            background: transparent !important;
            background-color: transparent !important;
        }
        /* Streamlit 1.50 ships a top-of-page gradient decoration
           and a header bar — hide the decoration entirely and keep
           the header transparent so nothing paints above the scene. */
        html body [data-testid="stDecoration"] { display: none !important; }

        .block-container {
            /* 56px topbar + 44px product-type bar + 4px hairline breath.
               The old 20px buffer below the bars read as ~inch of dead
               space above the left rail and right library — tightened
               here so panels sit flush under the product-type bar.    */
            padding-top: calc(56px + 44px + 4px);
            padding-bottom: 2rem;
            max-width: min(1760px, 100vw);
            padding-left: 0.35rem;
            padding-right: 0.35rem;
            animation: pt-morph-in 560ms var(--e-smooth);
        }

        section.main [data-testid="column"] {
            min-width: 0;
            animation: pt-slide-up 500ms var(--e-smooth) both;
        }
        section.main [data-testid="column"]:nth-child(1) { animation-delay: 60ms; }
        section.main [data-testid="column"]:nth-child(2) { animation-delay: 140ms; }
        section.main [data-testid="column"]:nth-child(3) { animation-delay: 220ms; }
        section.main [data-testid="column"]:nth-child(4) { animation-delay: 300ms; }

        [data-testid="stHeader"] { display: none !important; }
        [data-testid="stToolbar"] { display: none !important; }

        /* ═══ 02 · living background ═══════════════════════════════════ */

        [data-testid="stAppViewContainer"] {
            background: transparent !important;
            color: var(--text-0);
            position: relative;
        }

        [data-testid="stAppViewContainer"] * { color: inherit; }

        /* Background is the warm-charcoal gradient on html/body (above).
           The previous Unicorn Studio WebGL scene was removed because
           its gold wash made some text hard to read; the brand gold is
           preserved on the wordmark, topbars, and accents below.      */

        .pt-grain {
            position: fixed !important; inset: 0; z-index: 0; pointer-events: none;
            display: block !important;
            background: url("data:image/svg+xml,%3Csvg viewBox='0 0 256 256' xmlns='http://www.w3.org/2000/svg'%3E%3Cfilter id='n'%3E%3CfeTurbulence type='fractalNoise' baseFrequency='0.85' numOctaves='4' stitchTiles='stitch'/%3E%3C/filter%3E%3Crect width='100%25' height='100%25' filter='url(%23n)' opacity='0.04'/%3E%3C/svg%3E");
            background-size: 256px 256px;
            opacity: 0.5;
        }

        [data-testid="stAppViewContainer"] > .main,
        .block-container {
            position: relative;
            z-index: 2;
        }

        /* ═══ 03 · glass system ════════════════════════════════════════ */

        /* ── Topbar — 56px frosted obsidian ─────────────────────────── */
        .pt-topbar {
            position: fixed; top: 0; left: 0; right: 0;
            height: 56px; z-index: 1000;
            display: flex; align-items: center; justify-content: space-between;
            padding: 0 28px;
            background: rgba(15, 13, 8,0.75);
            backdrop-filter: var(--blur-2);
            -webkit-backdrop-filter: var(--blur-2);
            border-bottom: 1px solid var(--glass-border);
            box-shadow: 0 1px 0 rgba(255,255,255,0.03), 0 8px 32px rgba(0,0,0,0.50);
            animation: pt-fade-in 400ms var(--e-smooth);
        }
        .pt-topbar::after {
            content: "";
            position: absolute; bottom: -1px; left: 0; right: 0; height: 1px;
            background: linear-gradient(90deg,
                transparent 0%, var(--hot) 25%, var(--cool) 50%, var(--hot) 75%, transparent 100%);
            background-size: 200% 100%;
            animation: pt-topbar-line 6s ease-in-out infinite;
            opacity: 0.6;
        }
        .pt-topbar-left   { display: flex; align-items: center; gap: 4px; }
        .pt-topbar-center  { position: absolute; left: 50%; transform: translateX(-50%);
                             display: flex; align-items: center; gap: 2px; }
        .pt-topbar-right   { display: flex; align-items: center; gap: 16px; }

        /* ── Footer — mirrors the top bar shape at the bottom of the page ── */
        .pt-footer {
            margin-top: 56px;
            padding: 14px 28px;
            display: flex; align-items: center; justify-content: space-between;
            gap: 16px;
            background: rgba(15, 13, 8, 0.72);
            backdrop-filter: var(--blur-2);
            -webkit-backdrop-filter: var(--blur-2);
            border-top: 1px solid var(--glass-border);
            box-shadow: 0 -1px 0 rgba(255,255,255,0.03), 0 -8px 32px rgba(0,0,0,0.40);
            border-radius: var(--r-md);
            animation: pt-fade-in 400ms var(--e-smooth);
        }
        .pt-footer-left  { display: flex; align-items: center; gap: 10px; }
        .pt-footer-center { flex: 1; }
        .pt-footer-right { display: flex; align-items: center; gap: 16px; }
        .pt-footer-mark  { display: inline-flex; align-items: center; opacity: 0.85; }
        .pt-footer-tag   {
            font-family: var(--font-sans);
            font-size: 11px; font-weight: 500;
            letter-spacing: 0.08em; text-transform: uppercase;
            color: var(--text-3);
        }

        /* ── Wordmark (legacy text fallback; Vizualize now uses SVG lockup) ── */
        .pt-wordmark {
            font-family: var(--font-display);
            font-size: 14px; font-weight: 600; font-style: normal;
            letter-spacing: -0.02em;
            background: linear-gradient(135deg, var(--hot) 0%, #F8FAFC 40%, var(--cool) 100%);
            background-size: 200% auto;
            -webkit-background-clip: text !important;
            -webkit-text-fill-color: transparent !important;
            background-clip: text;
            animation: pt-shimmer 8s ease-in-out infinite;
            user-select: none;
        }

        /* ── Vizualize brand lockup (icon + wordmark SVG) ──────────── */
        .vz-lockup {
            display: inline-flex; align-items: center; gap: 8px;
            line-height: 1; user-select: none; white-space: nowrap;
        }
        .vz-lockup .vz-mark {
            display: block; flex-shrink: 0;
            filter: drop-shadow(0 0 8px rgba(103, 232, 249,0.18))
                    drop-shadow(0 0 14px rgba(165, 243, 252,0.10));
            transition: filter var(--d-med) var(--e-smooth);
        }
        .vz-lockup:hover .vz-mark {
            filter: drop-shadow(0 0 12px rgba(103, 232, 249,0.28))
                    drop-shadow(0 0 20px rgba(165, 243, 252,0.18));
        }
        .vz-lockup .vz-wordmark { display: block; }
        a.vz-lockup, a.vz-lockup:visited, a.vz-lockup:hover {
            text-decoration: none !important; color: inherit !important;
        }

        /* ── Brand Lab page styles ─────────────────────────────────── */
        .vz-lab-wrap {
            max-width: 1200px; margin: 0 auto; padding: 24px 8px 80px;
        }
        .vz-lab-hero {
            padding: 56px 32px; border-radius: var(--r-xl);
            background: var(--glass-tint);
            border: 1px solid var(--glass-border);
            backdrop-filter: var(--blur-2); -webkit-backdrop-filter: var(--blur-2);
            position: relative; overflow: hidden;
            display: flex; align-items: center; justify-content: center;
        }
        .vz-lab-hero::before {
            content: ""; position: absolute; inset: 0;
            background: radial-gradient(ellipse at 30% 30%,
                rgba(103, 232, 249,0.12), transparent 60%),
                radial-gradient(ellipse at 70% 70%,
                rgba(165, 243, 252,0.10), transparent 60%);
            pointer-events: none;
        }
        .vz-lab-hero .vz-signature { width: min(640px, 92%); height: auto; position: relative; z-index: 1; }
        .vz-lab-section {
            margin-top: 40px;
        }
        .vz-lab-section-title {
            font-family: var(--font-display); font-size: 18px; font-weight: 600;
            color: var(--text-0); letter-spacing: -0.02em; margin-bottom: 4px;
        }
        .vz-lab-section-body {
            font-family: var(--font-sans); font-size: 13px; color: var(--text-2);
            margin-bottom: 18px; line-height: 1.55;
        }
        .vz-lab-grid {
            display: grid; gap: 16px;
            grid-template-columns: repeat(auto-fit, minmax(220px, 1fr));
        }
        .vz-lab-card {
            padding: 22px 20px; border-radius: var(--r-lg);
            background: var(--glass-tint);
            border: 1px solid var(--glass-border);
            display: flex; flex-direction: column; align-items: center; gap: 14px;
            transition: transform var(--d-med) var(--e-smooth),
                        border-color var(--d-med) ease;
            text-decoration: none !important; color: inherit !important;
        }
        .vz-lab-card:hover {
            transform: translateY(-2px);
            border-color: rgba(103, 232, 249,0.35);
        }
        .vz-lab-card.is-selected {
            border-color: rgba(165, 243, 252,0.55);
            box-shadow: 0 0 22px rgba(165, 243, 252,0.18);
        }
        .vz-lab-card-sizes {
            display: flex; align-items: flex-end; justify-content: center;
            gap: 14px; min-height: 72px;
        }
        .vz-lab-card-label {
            font-family: var(--font-sans); font-size: 12px; color: var(--text-2);
            letter-spacing: 0.02em; text-transform: uppercase;
        }
        .vz-lab-wordmark-panel {
            padding: 34px; border-radius: var(--r-lg);
            display: flex; align-items: center; justify-content: center;
            min-height: 120px;
        }
        .vz-lab-wordmark-panel.is-light {
            background: linear-gradient(135deg, #F8FAFC, #A5F3FC);
            border: 1px solid rgba(0,0,0,0.06);
        }
        .vz-lab-wordmark-panel.is-dark {
            background: linear-gradient(135deg, #050810, #0B1020);
            border: 1px solid var(--glass-border);
        }
        .vz-lab-lockup-row {
            display: flex; flex-direction: column; gap: 10px;
            padding: 18px 22px; border-radius: var(--r-md);
            background: var(--glass-tint);
            border: 1px solid var(--glass-border);
        }
        .vz-lab-preview-wrap {
            display: grid; grid-template-columns: 1fr 1fr; gap: 16px;
        }
        .vz-lab-preview-card {
            padding: 20px; border-radius: var(--r-lg);
            background: var(--glass-tint);
            border: 1px solid var(--glass-border);
        }
        .vz-lab-preview-card h4 {
            font-family: var(--font-sans); font-size: 12px; font-weight: 500;
            letter-spacing: 0.08em; text-transform: uppercase;
            color: var(--text-2); margin: 0 0 14px 0;
        }
        .vz-lab-preview-topbar {
            height: 56px; padding: 0 20px; border-radius: var(--r-md);
            background: rgba(15, 13, 8, 0.85);
            border: 1px solid var(--glass-border);
            display: flex; align-items: center; justify-content: space-between;
        }
        .vz-lab-preview-boot {
            height: 180px; border-radius: var(--r-md);
            background: radial-gradient(ellipse at center,
                rgba(165, 243, 252, 0.12), transparent 60%),
                linear-gradient(175deg, #050810, #0B1020);
            display: flex; align-items: center; justify-content: center;
        }
        .vz-lab-preview-boot .vz-signature { width: min(380px, 90%); height: auto; }
        .vz-lab-preview-orb {
            height: 180px; display: flex; align-items: center; justify-content: center;
        }
        .vz-lab-preview-favicon {
            height: 180px; display: flex; flex-direction: column;
            align-items: center; justify-content: center; gap: 14px;
        }
        .vz-lab-preview-favicon-tab {
            display: flex; align-items: center; gap: 10px;
            padding: 8px 14px; border-radius: 10px 10px 0 0;
            background: rgba(255,255,255,0.06);
            border: 1px solid var(--glass-border); border-bottom: none;
            font-family: var(--font-sans); font-size: 12px; color: var(--text-1);
        }
        .vz-lab-back-link {
            display: inline-flex; align-items: center; gap: 6px;
            margin-bottom: 16px;
            font-family: var(--font-sans); font-size: 13px; color: var(--text-2);
            text-decoration: none !important;
            transition: color var(--d-fast) ease;
        }
        .vz-lab-back-link:hover { color: var(--text-0); }

        /* ── Brand Lab entry pill (top bar) ────────────────────────── */
        .pt-brand-pill {
            display: inline-flex; align-items: center; gap: 6px;
            font-family: var(--font-sans); font-size: 12px; font-weight: 400;
            text-decoration: none !important;
            color: var(--text-2) !important;
            background: none; border: none; cursor: pointer; white-space: nowrap;
            transition: color var(--d-fast) ease;
        }
        .pt-brand-pill:hover { color: var(--text-1) !important; }
        .pt-brand-pill::before {
            content: ""; width: 6px; height: 6px; border-radius: 50%;
            background: linear-gradient(135deg, var(--hot), var(--cool));
            box-shadow: 0 0 8px var(--hot-glow);
            flex-shrink: 0;
        }

        /* ── Library entry pill (footer) ───────────────────────────── */
        .pt-library-pill {
            display: inline-flex; align-items: center; gap: 6px;
            font-family: var(--font-sans); font-size: 12px; font-weight: 400;
            text-decoration: none !important;
            color: var(--text-2) !important;
            background: none; border: none; cursor: pointer; white-space: nowrap;
            transition: color var(--d-fast) ease;
        }
        .pt-library-pill:hover { color: var(--text-1) !important; }
        .pt-library-pill::before {
            content: ""; width: 6px; height: 6px; border-radius: 50%;
            background: var(--cool);
            box-shadow: 0 0 8px var(--cool-glow);
            flex-shrink: 0;
        }

        /* ── Main nav links ────────────────────────────────────────── */
        .pt-nav-btn {
            display: inline-flex; align-items: center; justify-content: center;
            padding: 6px 16px; border-radius: var(--r-sm);
            font-family: var(--font-sans); font-size: 13px; font-weight: 500;
            letter-spacing: -0.01em;
            text-decoration: none !important;
            color: var(--text-2) !important;
            background: transparent; border: 1px solid transparent;
            transition: all var(--d-fast) var(--e-smooth);
            cursor: pointer; white-space: nowrap; min-width: max-content;
            position: static; overflow: visible;
        }
        .pt-nav-btn::before, .pt-nav-btn::after { display: none; }
        .pt-nav-btn:hover {
            color: var(--text-0) !important;
            background: rgba(103, 232, 249,0.08);
            border-color: rgba(103, 232, 249,0.15);
        }
        .pt-nav-active {
            color: var(--hot) !important;
            background: var(--hot-dim);
            border-color: rgba(103, 232, 249,0.25) !important;
            font-weight: 600 !important;
            box-shadow: 0 0 16px rgba(103, 232, 249,0.12) !important;
            text-shadow: 0 0 10px rgba(103, 232, 249,0.25);
            animation: none;
        }
        .pt-nav-active:hover {
            color: var(--hot) !important;
            background: rgba(103, 232, 249,0.14);
            border-color: rgba(103, 232, 249,0.30) !important;
        }

        /* ── Workspace selector pills ──────────────────────────────── */
        .pt-ws-btn {
            display: inline-flex; align-items: center; justify-content: center;
            padding: 4px 12px; border-radius: var(--r-sm);
            font-family: var(--font-sans); font-size: 13px; font-weight: 500;
            letter-spacing: -0.01em;
            text-decoration: none !important;
            color: var(--text-2) !important;
            background: transparent; border: 1px solid transparent;
            transition: all var(--d-fast) var(--e-smooth);
            cursor: pointer; white-space: nowrap; min-width: max-content;
        }
        .pt-ws-btn:hover {
            color: var(--cool) !important;
            background: var(--cool-dim);
            border-color: rgba(165, 243, 252,0.15);
        }
        .pt-ws-active {
            color: var(--cool) !important;
            background: var(--cool-dim) !important;
            border-color: rgba(165, 243, 252,0.25) !important;
            font-weight: 600; box-shadow: none !important;
        }
        .pt-ws-active:hover {
            color: var(--cool) !important;
            background: rgba(165, 243, 252,0.16) !important;
        }
        /* AR setup hero pill — larger, prominent, always visible */
        .pt-ws-btn.pt-ws-ar-hero {
            padding: 8px 22px;
            font-size: 15px;
            font-weight: 600;
            letter-spacing: 0.01em;
            border-radius: var(--r-md);
            background: linear-gradient(135deg, rgba(165,243,252,0.14), rgba(165,243,252,0.06));
            border: 1px solid rgba(165, 243, 252, 0.28);
            color: var(--cool) !important;
            box-shadow: 0 1px 0 rgba(255,255,255,0.04) inset, 0 6px 18px -10px rgba(165,243,252,0.35);
        }
        .pt-ws-btn.pt-ws-ar-hero:hover {
            background: linear-gradient(135deg, rgba(165,243,252,0.24), rgba(165,243,252,0.10));
            border-color: rgba(165, 243, 252, 0.45);
        }
        .pt-ws-btn.pt-ws-ar-hero.pt-ws-active {
            background: linear-gradient(135deg, rgba(165,243,252,0.32), rgba(165,243,252,0.14)) !important;
            border-color: rgba(165, 243, 252, 0.55) !important;
            box-shadow: 0 0 0 1px rgba(165,243,252,0.12) inset, 0 8px 22px -10px rgba(165,243,252,0.55) !important;
        }

        /* ── Calm mode text toggle ─────────────────────────────────── */
        .pt-calm-pill {
            display: inline-flex; align-items: center; gap: 6px;
            font-family: var(--font-sans); font-size: 12px; font-weight: 400;
            text-decoration: none !important;
            color: var(--text-2) !important;
            background: none; border: none; cursor: pointer; white-space: nowrap;
            transition: color var(--d-fast) ease;
        }
        .pt-calm-pill:hover { color: var(--text-1) !important; }
        .pt-calm-pill::before {
            content: ""; width: 6px; height: 6px; border-radius: 50%;
            background: var(--text-2); flex-shrink: 0;
            transition: all var(--d-med) var(--e-spring);
        }
        .pt-calm-pill.is-on::before {
            background: var(--cool);
            box-shadow: 0 0 10px var(--cool-glow);
        }
        .pt-calm-pill.is-on { color: var(--text-1) !important; }

        /* ── Product-type bar (44px at top:56px) ───────────────────── */
        .pt-product-type-bar {
            position: fixed; top: 56px; left: 0; right: 0;
            height: 44px; z-index: 999;
            display: flex; align-items: center; justify-content: center; gap: 2px;
            background: rgba(15, 13, 8,0.80);
            backdrop-filter: var(--blur-1);
            -webkit-backdrop-filter: var(--blur-1);
            border-bottom: 1px solid var(--glass-border);
            animation: pt-fade-in 500ms var(--e-smooth) 80ms both;
        }
        .pt-product-type-bar::after {
            content: "";
            position: absolute; bottom: -1px; left: 25%; right: 25%; height: 1px;
            background: linear-gradient(90deg,
                transparent 0%, rgba(165, 243, 252,0.20) 30%,
                rgba(103, 232, 249,0.20) 70%, transparent 100%);
            background-size: 200% 100%;
            animation: pt-topbar-line 10s ease-in-out infinite;
            opacity: 0.5;
        }
        .pt-pt-btn {
            display: inline-flex; align-items: center; justify-content: center;
            padding: 4px 14px; border-radius: var(--r-sm);
            font-family: var(--font-sans); font-size: 13px; font-weight: 500;
            letter-spacing: -0.01em;
            text-decoration: none !important;
            color: var(--text-2) !important;
            background: transparent; border: 1px solid transparent;
            transition: all var(--d-fast) var(--e-smooth);
            cursor: pointer; white-space: nowrap; min-width: max-content;
        }
        .pt-pt-btn:hover {
            color: var(--text-0) !important;
            background: rgba(255,255,255,0.05);
            border-color: rgba(255,255,255,0.08);
        }
        .pt-pt-active {
            color: var(--hot) !important;
            background: var(--hot-dim) !important;
            border-color: rgba(103, 232, 249,0.22) !important;
            font-weight: 600; box-shadow: none !important;
        }
        .pt-pt-active:hover {
            color: var(--hot) !important;
            background: rgba(103, 232, 249,0.14) !important;
        }

        /* ═══ 04 · hero + headings ═════════════════════════════════════ */

        .pt-hero {
            padding: 28px 32px; border-radius: var(--r-lg);
            background: var(--glass-tint);
            backdrop-filter: var(--blur-2);
            -webkit-backdrop-filter: var(--blur-2);
            border: 1px solid var(--glass-border);
            box-shadow: var(--glass-shadow);
            color: var(--text-0);
            margin-bottom: 14px; position: relative; overflow: hidden;
            animation: pt-slide-up 600ms var(--e-smooth) 150ms both;
        }
        .pt-hero::before {
            content: ""; position: absolute; inset: 0;
            border-radius: inherit; padding: 1px;
            background: var(--glass-edge);
            -webkit-mask: linear-gradient(#000,#000) content-box, linear-gradient(#000,#000);
            -webkit-mask-composite: xor; mask-composite: exclude;
            pointer-events: none;
        }
        .pt-hero::after {
            content: ""; position: absolute; top: 0; left: 0; right: 0; height: 55%;
            background: linear-gradient(180deg, rgba(255,255,255,0.03) 0%, transparent 100%);
            pointer-events: none;
        }
        .pt-hero-title {
            font-family: var(--font-display); font-size: 24px; font-weight: 600;
            letter-spacing: -0.02em; line-height: 1.15; margin-bottom: 6px;
            color: var(--text-0); position: relative; z-index: 1;
        }
        .pt-hero-body {
            max-width: 720px; font-family: var(--font-sans);
            font-size: 14px; line-height: 1.5; color: var(--text-1);
            position: relative; z-index: 1;
        }

        /* ── Section headings ──────────────────────────────────────── */
        .pt-section-heading {
            margin-bottom: 10px; padding-left: 0;
            border-left: none; border-image: none;
            animation: pt-slide-up 500ms var(--e-smooth) both;
        }
        .pt-section-kicker {
            display: inline-block; font-family: var(--font-sans);
            font-size: 11px; font-weight: 600; letter-spacing: 0.08em;
            text-transform: uppercase; color: var(--hot);
            margin-bottom: 4px; position: static;
        }
        .pt-section-kicker:empty { display: none; }
        .pt-section-kicker::after { display: none; }
        .pt-section-title {
            display: block; font-family: var(--font-display);
            color: var(--text-0); font-size: 20px; font-weight: 500;
            letter-spacing: -0.015em; line-height: 1.2; margin-bottom: 3px;
        }
        .pt-section-body {
            display: block; font-family: var(--font-sans);
            font-size: 14px; font-weight: 400; line-height: 1.5;
            color: var(--text-1); max-width: 68ch;
        }
        .pt-section-body:empty { display: none; }

        /* ═══ 05 · stat / info cards ═══════════════════════════════════ */

        .pt-stat-card, .pt-stat-card-link {
            display: block; padding: 16px 20px; border-radius: var(--r-lg);
            background: var(--glass-tint);
            border: 1px solid var(--glass-border);
            box-shadow: var(--glass-shadow); min-height: auto;
            position: relative; overflow: hidden;
            animation: pt-slide-up 500ms var(--e-smooth) both;
            transition: all var(--d-med) var(--e-smooth);
        }
        .pt-stat-card::before, .pt-stat-card-link::before {
            content: ""; position: absolute; inset: 0;
            border-radius: inherit; padding: 1px;
            background: var(--glass-edge);
            -webkit-mask: linear-gradient(#000,#000) content-box, linear-gradient(#000,#000);
            -webkit-mask-composite: xor; mask-composite: exclude;
            pointer-events: none;
        }
        .pt-stat-card-link { text-decoration: none !important; }
        .pt-stat-card-link:hover {
            border-color: rgba(103, 232, 249,0.25);
            box-shadow: 0 12px 40px rgba(0,0,0,0.50), 0 0 30px rgba(103, 232, 249,0.12);
            transform: translateY(-3px);
        }
        .pt-stat-label {
            font-family: var(--font-sans); color: var(--text-2);
            font-size: 11px; font-weight: 600; letter-spacing: 0.06em;
            text-transform: uppercase; margin-bottom: 6px;
        }
        .pt-stat-value {
            font-family: var(--font-display); color: var(--text-0);
            font-size: 22px; font-weight: 600; letter-spacing: -0.02em;
            line-height: 1.15;
        }

        /* ═══ 06 · bordered containers (panels) — glass ════════════════ */

        div[data-testid="stVerticalBlockBorderWrapper"] {
            border-radius: var(--r-lg);
            background: var(--glass-tint);
            /* blur-3 (48px) over a live WebGL scene was the single
               biggest GPU tax on this page. With --glass-tint at 86%
               opacity we don't need a giant kernel — 24px is plenty
               and halves compositor cost per frame.                 */
            backdrop-filter: var(--blur-2);
            -webkit-backdrop-filter: var(--blur-2);
            border: 1px solid var(--glass-border);
            box-shadow: var(--glass-shadow);
            position: relative; overflow: hidden;
            transition: all var(--d-med) var(--e-smooth);
            animation: pt-slide-up 600ms var(--e-smooth) both;
        }
        div[data-testid="stVerticalBlockBorderWrapper"]::before {
            content: ""; position: absolute; inset: 0;
            border-radius: inherit; padding: 1px;
            background: var(--glass-edge);
            -webkit-mask: linear-gradient(#000,#000) content-box, linear-gradient(#000,#000);
            -webkit-mask-composite: xor; mask-composite: exclude;
            pointer-events: none; z-index: 1;
        }
        div[data-testid="stVerticalBlockBorderWrapper"]::after {
            content: ""; position: absolute; top: 0; left: 0; right: 0; height: 50%;
            background: linear-gradient(180deg, rgba(255,255,255,0.025) 0%, transparent 100%);
            pointer-events: none;
        }
        div[data-testid="stVerticalBlockBorderWrapper"]:hover {
            border-color: rgba(103, 232, 249,0.18);
            box-shadow: 0 12px 40px rgba(0,0,0,0.45), 0 0 24px rgba(103, 232, 249,0.06);
            transform: translateY(-1px);
        }

        /* ── Metrics ───────────────────────────────────────────────── */
        div[data-testid="stMetric"] {
            background: var(--glass-tint); border: 1px solid var(--glass-border);
            border-radius: var(--r-md); padding: 14px 18px;
            box-shadow: 0 4px 16px rgba(0,0,0,0.30);
            transition: all var(--d-med) ease;
        }
        div[data-testid="stMetric"]:hover {
            border-color: rgba(165, 243, 252,0.18);
            box-shadow: 0 6px 24px rgba(0,0,0,0.35), 0 0 14px rgba(165, 243, 252,0.06);
            transform: translateY(-1px);
        }
        div[data-testid="stMetricValue"] {
            font-family: var(--font-display); color: var(--text-0);
            font-weight: 600; letter-spacing: -0.02em;
        }
        div[data-testid="stMetricLabel"] {
            font-family: var(--font-sans); color: var(--text-2);
            font-size: 11px; font-weight: 600; letter-spacing: 0.06em;
            text-transform: uppercase;
        }

        /* ═══ 07 · buttons ═════════════════════════════════════════════ */

        div.stButton > button {
            border-radius: var(--r-md); font-family: var(--font-sans);
            font-weight: 500; font-size: 13px; letter-spacing: -0.01em;
            padding: 6px 16px; height: 34px;
            border: 1px solid rgba(255,255,255,0.10);
            background: var(--base-2); color: var(--text-0);
            box-shadow: 0 2px 8px rgba(0,0,0,0.25), 0 0 0 1px rgba(255,255,255,0.03) inset;
            transition: all var(--d-fast) var(--e-smooth);
            position: relative; overflow: hidden;
            white-space: nowrap; min-width: max-content;
        }
        div.stButton > button::before {
            content: ""; position: absolute; top: 0; left: -100%;
            width: 60%; height: 100%;
            background: linear-gradient(90deg, transparent, rgba(103, 232, 249,0.10), rgba(165, 243, 252,0.10), transparent);
            transform: skewX(-20deg); pointer-events: none;
        }
        div.stButton > button:hover::before {
            animation: pt-sweep 0.55s ease-out forwards;
        }
        div.stButton > button::after { display: none; }
        div.stButton > button:hover {
            background: var(--base-3); border-color: rgba(103, 232, 249,0.22);
            transform: translateY(-1px);
            box-shadow: 0 6px 20px rgba(0,0,0,0.35), 0 0 12px rgba(103, 232, 249,0.06);
        }
        div.stButton > button:focus-visible {
            outline: none; box-shadow: var(--pt-focus-ring);
        }
        div.stButton > button:active {
            background: #1E2946;
            box-shadow: 0 1px 3px rgba(0,0,0,0.30) inset;
            transform: translateY(0); transition: all 80ms ease;
        }

        /* Primary — polished gold gradient with espresso text (gold bar) */
        div.stButton > button[kind="primary"] {
            background: linear-gradient(135deg, #A5F3FC 0%, #67E8F9 35%, #1E40AF 70%, #67E8F9 100%);
            background-size: 200% auto;
            border: 1px solid rgba(165, 243, 252, 0.55);
            color: #2a2620; font-weight: 600;
            text-shadow: 0 1px 0 rgba(255, 240, 200, 0.35);
            box-shadow: 0 4px 16px rgba(103, 232, 249, 0.45),
                        0 1px 2px rgba(0, 0, 0, 0.25),
                        0 0 0 1px rgba(255, 240, 200, 0.28) inset;
        }
        div.stButton > button[kind="primary"]::before {
            background: linear-gradient(90deg, transparent, rgba(255, 240, 200, 0.28), rgba(255, 248, 220, 0.40), transparent);
        }
        div.stButton > button[kind="primary"]::after { display: none; }
        div.stButton > button[kind="primary"]:hover {
            background-position: 100% 0;
            border-color: rgba(165, 243, 252, 0.85);
            transform: translateY(-2px);
            box-shadow: 0 8px 28px rgba(103, 232, 249, 0.55),
                        0 2px 4px rgba(0, 0, 0, 0.22),
                        0 0 0 1px rgba(255, 240, 200, 0.42) inset;
        }
        div.stButton > button[kind="primary"]:active {
            background: linear-gradient(135deg, #1E40AF 0%, #5e4a1c 100%);
            color: #0B1020;
            box-shadow: 0 1px 4px rgba(103, 232, 249, 0.35) inset;
            transform: translateY(0);
        }
        div.stButton > button[kind="primary"]:focus-visible {
            box-shadow: 0 0 0 3px rgba(103, 232, 249,0.40);
        }
        div.stButton > button:disabled, div.stButton > button[disabled] {
            opacity: 0.30; transform: none !important;
            cursor: not-allowed; box-shadow: none;
        }

        /* ═══ 08 · inputs ══════════════════════════════════════════════ */

        div[data-baseweb="select"] > div,
        div[data-baseweb="base-input"],
        textarea, input {
            background: var(--base-2) !important;
            color: var(--text-0) !important;
            border: 1px solid var(--glass-border) !important;
            border-radius: var(--r-md) !important;
            font-family: var(--font-sans) !important;
            transition: all var(--d-fast) var(--e-smooth) !important;
        }
        div[data-baseweb="select"] > div:hover,
        div[data-baseweb="base-input"]:hover,
        textarea:hover, input:hover {
            border-color: rgba(255,255,255,0.14) !important;
            background: var(--base-3) !important;
        }
        div[data-baseweb="select"] > div:focus-within,
        div[data-baseweb="base-input"]:focus-within,
        textarea:focus, input:focus {
            border-color: var(--cool) !important;
            box-shadow: 0 0 0 3px var(--cool-dim), 0 0 20px rgba(165, 243, 252,0.08) !important;
            background: var(--base-2) !important;
        }
        textarea::placeholder, input::placeholder {
            color: var(--text-2) !important;
        }
        [data-testid="stNumberInput"] button {
            background: var(--base-3) !important;
            border-color: var(--glass-border) !important;
            color: var(--text-1) !important;
        }
        [data-testid="stNumberInput"] button:hover {
            background: #1E2946 !important;
            border-color: var(--hot) !important;
            color: var(--hot) !important;
        }
        label, .stMarkdown, .stCaption, .stText,
        .stSelectbox, .stTextArea, .stTextInput,
        .stCheckbox, .stRadio, .stSlider {
            color: var(--text-1); font-family: var(--font-sans);
        }
        [data-testid="stWidgetLabel"] label,
        [data-testid="stWidgetLabel"] p {
            color: var(--text-1) !important; font-family: var(--font-sans);
            font-size: 13px; font-weight: 500;
        }
        [data-testid="stCheckbox"] [role="switch"][aria-checked="true"],
        .stCheckbox [role="switch"][aria-checked="true"] {
            background: var(--hot) !important; border-color: var(--hot) !important;
            box-shadow: 0 0 12px rgba(103, 232, 249,0.35) !important;
        }

        /* ── Selectbox full labels ─────────────────────────────────── */
        .stSelectbox [data-baseweb="select"] { width: 100%; }
        .stSelectbox [data-baseweb="select"] > div,
        .stSelectbox [data-baseweb="select"] div[role="combobox"] {
            overflow: visible !important; min-height: 2.75rem;
            height: auto !important; align-items: flex-start !important;
        }
        .stSelectbox [data-baseweb="select"] span,
        .stSelectbox [data-baseweb="select"] p,
        .stSelectbox [data-baseweb="select"] div[data-testid="stMarkdownContainer"] {
            white-space: normal !important; overflow: visible !important;
            text-overflow: unset !important; word-break: break-word !important;
            line-height: 1.45 !important;
        }
        .stSelectbox [data-baseweb="select"] [class*="ValueContainer"],
        .stSelectbox [data-baseweb="select"] [class*="singleValue"],
        .stSelectbox [data-baseweb="select"] [class*="SingleValue"] {
            overflow: visible !important; text-overflow: unset !important;
        }
        .stSelectbox [data-baseweb="select"] button {
            height: auto !important; min-height: 2.5rem !important;
            white-space: normal !important;
        }
        [data-baseweb="popover"] { max-width: min(96vw, 52rem) !important; }
        [data-baseweb="popover"] ul, [data-baseweb="menu"] ul {
            min-width: min(100%, 42rem) !important;
            background: var(--base-2) !important;
            border: 1px solid rgba(255,255,255,0.10) !important;
            border-radius: var(--r-md) !important;
            box-shadow: 0 20px 60px rgba(0,0,0,0.60) !important;
        }
        [data-baseweb="popover"] li, [data-baseweb="menu"] li,
        ul[role="listbox"] [role="option"] {
            white-space: normal !important; word-break: break-word !important;
            overflow: visible !important; text-overflow: unset !important;
            line-height: 1.45 !important;
            padding-top: 0.5rem !important; padding-bottom: 0.5rem !important;
            min-height: unset !important;
            color: var(--text-1) !important;
            transition: all 120ms ease !important;
        }
        [data-baseweb="popover"] li:hover, [data-baseweb="menu"] li:hover,
        ul[role="listbox"] [role="option"]:hover {
            background: var(--hot-dim) !important;
            color: var(--text-0) !important;
        }

        /* ── Code blocks ───────────────────────────────────────────── */
        div[data-testid="stCodeBlock"], pre, code {
            background: var(--base-0) !important; color: var(--text-0) !important;
            border-radius: var(--r-md) !important;
            border: 1px solid var(--glass-border);
            font-family: var(--font-mono) !important;
        }

        /* ── Expanders ─────────────────────────────────────────────── */
        div[data-testid="stExpander"] details {
            background: var(--glass-tint);
            border: 1px solid var(--glass-border);
            border-radius: var(--r-md);
            transition: all var(--d-med) var(--e-smooth);
            box-shadow: 0 4px 16px rgba(0,0,0,0.25);
        }
        div[data-testid="stExpander"] details:hover {
            border-color: rgba(255,255,255,0.12);
            box-shadow: 0 6px 24px rgba(0,0,0,0.30);
        }
        div[data-testid="stExpander"] details[open] {
            border-color: rgba(165, 243, 252,0.22);
            box-shadow: 0 8px 28px rgba(0,0,0,0.30), 0 0 20px rgba(165, 243, 252,0.06);
        }
        div[data-testid="stExpander"] details > div {
            animation: pt-slide-up 300ms var(--e-smooth) !important;
        }
        div[data-testid="stExpander"] details summary {
            font-family: var(--font-sans); font-weight: 500; font-size: 14px;
            color: var(--text-1); transition: color var(--d-fast) ease;
        }
        div[data-testid="stExpander"] details summary:hover { color: var(--text-0); }

        /* ═══ 09 · tabs ════════════════════════════════════════════════ */

        div[data-baseweb="tab-list"] { gap: 0; border-bottom: 1px solid var(--glass-border); }
        button[data-baseweb="tab"] {
            border-radius: 0; padding: 8px 16px;
            font-family: var(--font-sans); font-size: 13px; font-weight: 500;
            background: transparent; color: var(--text-2);
            border: none; border-bottom: 2px solid transparent;
            transition: all var(--d-fast) var(--e-smooth);
            margin-bottom: -1px; position: relative; overflow: visible;
        }
        button[data-baseweb="tab"]::before, button[data-baseweb="tab"]::after { display: none; }
        button[data-baseweb="tab"]:hover {
            color: var(--text-0); border-color: rgba(103, 232, 249,0.30);
        }
        button[data-baseweb="tab"][aria-selected="true"] {
            background: transparent; color: var(--hot); font-weight: 600;
            border-bottom: 2px solid var(--hot);
            box-shadow: 0 2px 10px rgba(103, 232, 249,0.25);
            text-shadow: 0 0 10px rgba(103, 232, 249,0.18);
        }
        div[data-baseweb="tab-highlight"], div[data-baseweb="tab-border"] { display: none !important; }

        /* ═══ 10 · alerts / toasts / progress / spinner ═════════════ */

        [data-testid="stAlert"] {
            border-radius: var(--r-md); border: 1px solid var(--glass-border);
            border-left: 3px solid var(--hot);
            background: var(--glass-tint);
            box-shadow: 0 4px 16px rgba(0,0,0,0.30);
            animation: pt-slide-up 400ms var(--e-smooth) both;
        }
        [data-testid="stAlertContentInfo"]    { border-left-color: var(--cool); }
        [data-testid="stAlertContentSuccess"] { border-left-color: var(--success); }
        [data-testid="stAlertContentWarning"] { border-left-color: var(--warn); }
        [data-testid="stAlertContentError"]   { border-left-color: var(--danger); }
        [data-testid="stAlert"] [data-testid="stMarkdownContainer"] {
            color: var(--text-1); font-family: var(--font-sans);
        }

        hr {
            border: none; height: 1px;
            background: linear-gradient(90deg,
                transparent 0%, rgba(103, 232, 249,0.15) 20%,
                rgba(165, 243, 252,0.15) 80%, transparent 100%);
            margin: 14px 0;
        }

        div[data-testid="stProgress"] > div > div {
            background: linear-gradient(90deg, var(--hot) 0%, var(--cool) 50%, var(--hot) 100%) !important;
            background-size: 200% auto;
            animation: pt-progress-shimmer 2s linear infinite;
            border-radius: var(--r-pill); box-shadow: 0 0 14px var(--hot-glow);
        }
        div[data-testid="stProgress"] {
            border-radius: var(--r-pill); overflow: hidden;
            background: var(--base-3) !important; height: 5px !important;
        }
        div[data-testid="stProgress"] > div { background: var(--base-3) !important; }

        /* Spinner — neon orbiting dot */
        div[data-testid="stSpinner"] > div > i,
        [data-testid="stSpinner"] svg {
            border-top-color: var(--hot) !important; color: var(--hot) !important;
            filter: drop-shadow(0 0 8px var(--hot-glow));
        }

        [data-testid="stToast"] {
            background: var(--glass-tint) !important;
            border: 1px solid rgba(165, 243, 252,0.18) !important;
            border-radius: var(--r-md) !important;
            color: var(--text-0) !important;
            box-shadow: 0 12px 40px rgba(0,0,0,0.50), 0 0 20px rgba(165, 243, 252,0.06) !important;
            animation: pt-scale-in 300ms var(--e-spring) both;
        }

        /* ═══ 11 · scrollbar / selection / focus rings ═════════════ */

        ::-webkit-scrollbar { width: 10px; height: 10px; }
        ::-webkit-scrollbar-track { background: transparent; }
        ::-webkit-scrollbar-thumb {
            background: linear-gradient(180deg, var(--hot), var(--cool));
            border-radius: var(--r-pill);
            border: 2px solid transparent; background-clip: padding-box;
        }
        ::-webkit-scrollbar-thumb:hover { filter: brightness(1.2); }
        * { scrollbar-width: thin; scrollbar-color: var(--hot) transparent; }

        ::selection { background: rgba(103, 232, 249,0.30); color: var(--text-0); }

        /* ═══ 12 · app structure ════════════════════════════════════ */

        .pt-top-strip {
            display: flex; align-items: center; gap: 6px; flex-wrap: wrap;
            margin: 6px 0 2px; animation: pt-fade-in 500ms ease 200ms both;
        }
        .pt-spec-pill {
            padding: 3px 10px; border-radius: var(--r-sm);
            border: 1px solid var(--glass-border);
            background: var(--base-2); color: var(--text-2);
            font-family: var(--font-mono); font-size: 11px; font-weight: 500;
            box-shadow: 0 1px 4px rgba(0,0,0,0.20);
            transition: all var(--d-fast) ease;
        }
        .pt-spec-pill:hover { border-color: rgba(255,255,255,0.14); color: var(--text-1); }

        /* pt-app-shell is a zero-content DOM marker Streamlit still
           wraps in an stElementContainer + row-gap slot. Hide the
           wrapper entirely so the columns row becomes the true first
           child of the main block — eliminates ~16-24px of dead air
           above the left rail and right library.                   */
        .pt-app-shell { display: none !important; }
        html body [data-testid="stElementContainer"]:has(> .pt-app-shell) {
            display: none !important;
            margin: 0 !important;
            padding: 0 !important;
            height: 0 !important;
        }
        /* Zero any residual top offset on the true first child of
           the main block container so panels sit flush against the
           104px top padding (56 + 44 + 4). */
        html body [data-testid="stMainBlockContainer"]
            > [data-testid="stVerticalBlock"] > :first-child {
            margin-top: 0 !important;
            padding-top: 0 !important;
        }

        .pt-rail-title, .pt-panel-title {
            font-family: var(--font-sans); font-size: 11px; font-weight: 600;
            letter-spacing: 0.06em; text-transform: uppercase;
            color: var(--hot); margin-bottom: 8px;
            opacity: 0.80; transition: opacity var(--d-med) ease;
        }
        .pt-rail-title:hover, .pt-panel-title:hover { opacity: 1; }

        .pt-feature-note {
            color: var(--text-2); font-family: var(--font-sans);
            font-size: 12px; line-height: 1.45; margin: 4px 0 8px;
        }

        .pt-mini-card {
            border-radius: var(--r-md);
            background: var(--glass-tint);
            border: 1px solid var(--glass-border);
            padding: 10px 14px; margin-bottom: 6px;
            transition: all var(--d-med) var(--e-smooth);
            box-shadow: 0 2px 8px rgba(0,0,0,0.20);
            position: relative; overflow: hidden;
        }
        .pt-mini-card::before {
            content: ""; position: absolute; inset: 0;
            border-radius: inherit; padding: 1px;
            background: var(--glass-edge);
            -webkit-mask: linear-gradient(#000,#000) content-box, linear-gradient(#000,#000);
            -webkit-mask-composite: xor; mask-composite: exclude;
            pointer-events: none; opacity: 0;
            transition: opacity var(--d-med) ease;
        }
        .pt-mini-card:hover {
            border-color: rgba(103, 232, 249,0.18);
            box-shadow: 0 6px 24px rgba(0,0,0,0.30), 0 0 16px rgba(103, 232, 249,0.05);
            transform: translateY(-2px);
        }
        .pt-mini-card:hover::before { opacity: 1; }
        .pt-mini-title {
            font-family: var(--font-display); color: var(--text-0);
            font-size: 14px; font-weight: 500; letter-spacing: -0.01em; margin-bottom: 2px;
        }
        .pt-mini-meta {
            color: var(--text-2); font-family: var(--font-sans);
            font-size: 12px; line-height: 1.35;
        }

        .pt-video-soon {
            min-height: 520px; border-radius: var(--r-xl);
            background: var(--glass-tint);
            border: 1px solid var(--glass-border);
            display: flex; align-items: center; justify-content: center;
            text-align: center; padding: 40px;
            box-shadow: var(--glass-shadow);
            animation: pt-slide-up 700ms var(--e-smooth) 200ms both;
        }
        .pt-video-title {
            font-family: var(--font-display); color: var(--text-0);
            font-size: clamp(28px, 5.5vw, 56px); font-weight: 600;
            letter-spacing: -0.03em; line-height: 1.1; margin-bottom: 10px;
        }
        .pt-video-body {
            color: var(--text-1); font-family: var(--font-sans);
            font-size: 15px; line-height: 1.55; max-width: 480px; margin: 0 auto;
        }

        .pt-rail-divider {
            border: none; height: 1px;
            background: linear-gradient(90deg,
                transparent 0%, rgba(103, 232, 249,0.12) 30%,
                rgba(165, 243, 252,0.12) 70%, transparent 100%);
            margin: 6px 0;
        }

        /* ── Rail tightening — :has() strategy preserved ───────────── */
        div[data-testid="stVerticalBlockBorderWrapper"]:has(.pt-rail-title)
            [data-testid="stVerticalBlock"] { gap: 10px !important; }
        div[data-testid="stVerticalBlockBorderWrapper"]:has(.pt-rail-title)
            [data-testid="stCaptionContainer"],
        div[data-testid="stVerticalBlockBorderWrapper"]:has(.pt-rail-title)
            .stCaption {
            margin-top: 0 !important; margin-bottom: 2px !important; line-height: 1.35 !important;
        }
        div[data-testid="stVerticalBlockBorderWrapper"]:has(.pt-rail-title)
            [data-testid="stWidgetLabel"],
        div[data-testid="stVerticalBlockBorderWrapper"]:has(.pt-rail-title)
            label[data-testid="stWidgetLabel"] {
            margin-bottom: 2px !important; padding-bottom: 0 !important;
        }
        div[data-testid="stVerticalBlockBorderWrapper"]:has(.pt-rail-title)
            [data-testid="stToggle"] { padding-top: 0; padding-bottom: 0; }
        div[data-testid="stVerticalBlockBorderWrapper"]:has(.pt-rail-title)
            [data-testid="stSelectbox"],
        div[data-testid="stVerticalBlockBorderWrapper"]:has(.pt-rail-title)
            .stSelectbox { margin-bottom: 0 !important; }
        div[data-testid="stVerticalBlockBorderWrapper"]:has(.pt-rail-title)
            .pt-rail-title { margin-bottom: 8px !important; }

        /* ═══ 13 · images / video / audio ═══════════════════════════ */

        div[data-testid="stVerticalBlockBorderWrapper"] img {
            transition: all var(--d-med) var(--e-smooth); border-radius: var(--r-md);
        }
        [data-testid="stImage"] img {
            border-radius: var(--r-md);
            box-shadow: 0 6px 24px rgba(0,0,0,0.35);
            border: 1px solid var(--glass-border);
            transition: all var(--d-med) var(--e-smooth);
        }
        [data-testid="stImage"] img:hover {
            border-color: rgba(103, 232, 249,0.18);
            box-shadow: 0 10px 36px rgba(0,0,0,0.45), 0 0 20px rgba(103, 232, 249,0.08);
            transform: scale(1.005);
        }
        video {
            border-radius: var(--r-lg);
            box-shadow: 0 10px 40px rgba(0,0,0,0.45);
            border: 1px solid var(--glass-border) !important;
            transition: all var(--d-med) var(--e-smooth) !important;
        }
        video:hover {
            border-color: rgba(165, 243, 252,0.18) !important;
            box-shadow: 0 14px 52px rgba(0,0,0,0.55), 0 0 24px rgba(165, 243, 252,0.08) !important;
        }
        [data-testid="stAudio"] audio { border-radius: var(--r-md); filter: none; }

        /* ═══ 14 · segmented / file uploader / slider / checkbox ════ */

        div[data-testid="stSegmentedControl"] button {
            border-radius: var(--r-sm) !important;
            font-family: var(--font-sans) !important;
            font-weight: 500 !important; font-size: 13px;
            background: transparent !important; border: 1px solid transparent !important;
            box-shadow: none !important; color: var(--text-2) !important;
            transition: all var(--d-fast) var(--e-smooth) !important;
        }
        div[data-testid="stSegmentedControl"] button:hover {
            color: var(--text-0) !important; background: rgba(255,255,255,0.05) !important;
            border-color: var(--glass-border) !important;
        }
        div[data-testid="stSegmentedControl"] button[aria-pressed="true"],
        div[data-testid="stSegmentedControl"] button[aria-checked="true"] {
            background: var(--hot-dim) !important;
            color: var(--hot) !important; font-weight: 600 !important;
            border-color: rgba(103, 232, 249,0.22) !important;
        }

        [data-testid="stFileUploader"] { border-radius: var(--r-lg); }
        [data-testid="stFileUploader"] section {
            background: var(--base-2) !important;
            border: 1.5px dashed rgba(255,255,255,0.10) !important;
            border-radius: var(--r-lg) !important; padding: 16px !important;
            transition: all var(--d-med) var(--e-smooth);
        }
        [data-testid="stFileUploader"] section:hover {
            border-color: var(--hot) !important;
            background: var(--hot-dim) !important;
            box-shadow: 0 0 20px rgba(103, 232, 249,0.08);
        }
        [data-testid="stFileUploader"] section:focus-within {
            border-color: var(--cool) !important;
            box-shadow: var(--pt-focus-ring);
        }
        [data-testid="stFileUploader"] section button {
            background: var(--base-3) !important; border: 1px solid rgba(255,255,255,0.10) !important;
            color: var(--text-0) !important; font-family: var(--font-sans) !important;
        }

        .stCheckbox label span {
            color: var(--text-1) !important; font-family: var(--font-sans) !important;
        }

        /* ═══ Premium slider ═══════════════════════════════════════
           Redesigned Streamlit range sliders used everywhere except
           the AR orbital viewer (which has its own native
           ``<input type="range">`` styling).  The look:
             • Slim, glossy 8 px track with an inset groove shadow
             • Champagne→gold filled portion with a shimmering highlight
               that sweeps across it on loop
             • Large 22 px glassy thumb with a white inner highlight,
               gold glow halo, and grow-on-hover / active scaling
             • Dark-glass value bubble above the thumb while dragging
             • Subtly styled end-tick labels
        */
        /* Orbital slider — violet→pink chroma with a glassy comet thumb.
             • 8 px glossy groove with inset shadow
             • Fill: violet→magenta→cyan gradient + traveling shimmer
             • 22 px glass orb thumb with white inner specular
             • Violet halo on hover, pink halo on active
             • Dark-glass value bubble with violet border
        */
        @keyframes pt-slider-shimmer {
            0%   { transform: translateX(-100%); }
            100% { transform: translateX(100%); }
        }
        @keyframes pt-slider-halo {
            0%, 100% { box-shadow: 0 0 0 0 rgba(124, 92, 255, 0.00); }
            50%      { box-shadow: 0 0 0 7px rgba(124, 92, 255, 0.22); }
        }

        /* Outer track — deep space groove with a faint violet underglow. */
        div[data-testid="stSlider"] div[data-baseweb="slider"] > div {
            background: linear-gradient(180deg, rgba(7, 8, 15, 0.78), rgba(18, 21, 40, 0.55)) !important;
            height: 8px !important;
            border-radius: 999px !important;
            box-shadow:
                inset 0 1px 2px rgba(0, 0, 0, 0.7),
                inset 0 -1px 0 rgba(255, 255, 255, 0.05),
                0 0 0 1px rgba(124, 92, 255, 0.18),
                0 0 12px -6px rgba(124, 92, 255, 0.35);
            overflow: hidden;
            position: relative;
        }

        /* Filled portion — violet → pink → cyan chroma with traveling shimmer. */
        div[data-testid="stSlider"] div[data-baseweb="slider"] > div > div:first-child,
        div[data-testid="stSlider"] div[data-baseweb="slider"] > div:nth-child(2) > div:first-child {
            background: linear-gradient(90deg,
                #7c5cff 0%,
                #a86bff 30%,
                #ff6ec4 65%,
                #ff9bd6 100%) !important;
            height: 8px !important;
            border-radius: 999px !important;
            box-shadow:
                0 0 14px rgba(124, 92, 255, 0.55),
                0 0 24px -6px rgba(255, 110, 196, 0.45),
                inset 0 1px 0 rgba(255, 255, 255, 0.45),
                inset 0 -1px 0 rgba(40, 16, 80, 0.35);
            position: relative;
            overflow: hidden;
        }
        div[data-testid="stSlider"] div[data-baseweb="slider"] > div > div:first-child::after,
        div[data-testid="stSlider"] div[data-baseweb="slider"] > div:nth-child(2) > div:first-child::after {
            content: '';
            position: absolute;
            inset: 0;
            background: linear-gradient(90deg,
                transparent 0%,
                rgba(255, 255, 255, 0.65) 50%,
                transparent 100%);
            animation: pt-slider-shimmer 2.4s linear infinite;
            pointer-events: none;
        }

        /* Thumb — glassy comet orb with a violet→pink core and white specular. */
        div[data-testid="stSlider"] div[data-baseweb="slider"] div[role="slider"] {
            background:
                radial-gradient(circle at 32% 28%, rgba(255,255,255,0.92) 0%, rgba(255,255,255,0) 48%),
                linear-gradient(145deg, #c8b7ff 0%, #7c5cff 45%, #ff6ec4 100%) !important;
            border: 1.5px solid rgba(255, 255, 255, 0.65) !important;
            width: 22px !important;
            height: 22px !important;
            border-radius: 50% !important;
            box-shadow:
                0 0 0 2px rgba(124, 92, 255, 0.32),
                0 2px 10px rgba(124, 92, 255, 0.55),
                0 6px 18px rgba(0, 0, 0, 0.55),
                inset 0 1px 0 rgba(255, 255, 255, 0.65),
                inset 0 -2px 2px rgba(40, 16, 80, 0.45) !important;
            transition:
                transform var(--d-fast) ease,
                box-shadow var(--d-fast) ease,
                border-color var(--d-fast) ease !important;
            cursor: grab;
            position: relative;
        }
        div[data-testid="stSlider"] div[data-baseweb="slider"] div[role="slider"]:hover {
            transform: scale(1.08);
            border-color: rgba(255, 255, 255, 0.95) !important;
            box-shadow:
                0 0 0 5px rgba(124, 92, 255, 0.28),
                0 3px 14px rgba(124, 92, 255, 0.70),
                0 0 28px -4px rgba(255, 110, 196, 0.55),
                0 8px 24px rgba(0, 0, 0, 0.55),
                inset 0 1px 0 rgba(255, 255, 255, 0.75),
                inset 0 -2px 2px rgba(40, 16, 80, 0.45) !important;
        }
        div[data-testid="stSlider"] div[data-baseweb="slider"] div[role="slider"]:active,
        div[data-testid="stSlider"] div[data-baseweb="slider"] div[role="slider"][aria-valuenow]:focus {
            transform: scale(1.14);
            cursor: grabbing;
            border-color: #ffffff !important;
            box-shadow:
                0 0 0 7px rgba(255, 110, 196, 0.32),
                0 4px 20px rgba(124, 92, 255, 0.85),
                0 0 34px -2px rgba(255, 110, 196, 0.65),
                0 10px 30px rgba(0, 0, 0, 0.6),
                inset 0 1px 0 rgba(255, 255, 255, 0.85),
                inset 0 -2px 2px rgba(40, 16, 80, 0.5) !important;
        }

        /* Value bubble above the thumb (Streamlit shows this while
           dragging via [data-testid="stThumbValue"]). */
        [data-testid="stThumbValue"],
        div[data-testid="stSlider"] [data-baseweb="tooltip"] div,
        div[data-testid="stSlider"] [data-baseweb="tooltip"] span {
            background: linear-gradient(180deg, rgba(14, 16, 26, 0.96), rgba(7, 8, 15, 0.98)) !important;
            color: #ffffff !important;
            border: 1px solid rgba(124, 92, 255, 0.65) !important;
            border-radius: 8px !important;
            padding: 3px 9px !important;
            font-family: var(--font-mono, 'SF Mono', Menlo, monospace) !important;
            font-variant-numeric: tabular-nums !important;
            font-weight: 700 !important;
            box-shadow:
                0 6px 20px rgba(0, 0, 0, 0.7),
                0 0 18px rgba(124, 92, 255, 0.40),
                inset 0 1px 0 rgba(255, 255, 255, 0.08) !important;
            letter-spacing: 0.02em !important;
        }

        /* End-tick labels (min/max under the bar). */
        div[data-testid="stSlider"] [data-testid="stTickBar"],
        div[data-testid="stSlider"] [data-testid="stTickBarMin"],
        div[data-testid="stSlider"] [data-testid="stTickBarMax"] {
            color: var(--text-2) !important;
            font-family: var(--font-mono, 'SF Mono', Menlo, monospace) !important;
            font-variant-numeric: tabular-nums !important;
            font-size: 11px !important;
            letter-spacing: 0.04em !important;
        }

        .stCaption, [data-testid="stCaptionContainer"] {
            font-family: var(--font-sans) !important; font-size: 12px !important;
            line-height: 1.4 !important; color: var(--text-2) !important;
            margin-top: 0; margin-bottom: 2px;
        }

        /* ═══ 15 · links ═══════════════════════════════════════════ */

        a:not(.pt-nav-btn):not(.pt-ws-btn):not(.pt-pt-btn):not(.pt-calm-pill):not(.pt-brand-pill):not(.pt-library-pill):not(.pt-stat-card-link) {
            color: var(--cool); text-decoration: none;
            transition: all var(--d-fast) ease;
        }
        a:not(.pt-nav-btn):not(.pt-ws-btn):not(.pt-pt-btn):not(.pt-calm-pill):not(.pt-brand-pill):not(.pt-library-pill):not(.pt-stat-card-link):hover {
            color: var(--hot);
            text-shadow: 0 0 12px rgba(103, 232, 249,0.30);
        }

        /* ═══ 16 · boot sequence ═══════════════════════════════════ */

        .pt-boot {
            position: fixed; inset: 0; z-index: 10000;
            background: var(--base-0);
            /* Hidden by default — JS adds .pt-boot-show only on the very
               first tab session (sessionStorage flag absent). Without
               this default-hidden rule, a link-driven navigation like
               ?mode=Video would flash the overlay before JS could
               remove it, because link navigations are full page loads
               that reset every Python-side gate. */
            display: none;
            align-items: center; justify-content: center;
            animation: pt-boot-dismiss 450ms ease 2500ms forwards;
            pointer-events: none;
        }
        .pt-boot.pt-boot-show { display: flex; }
        .pt-boot-shard {
            position: absolute; width: 3px; height: 60px;
            background: linear-gradient(180deg, var(--hot), var(--cool));
            border-radius: 2px; opacity: 0;
            animation: pt-boot-shard-in 1000ms var(--e-smooth) forwards;
            filter: blur(0.5px);
            box-shadow: 0 0 12px var(--hot-glow), 0 0 24px var(--cool-glow);
        }
        .pt-boot-mark {
            font-family: var(--font-display); font-size: clamp(20px, 4vw, 36px);
            font-weight: 600; letter-spacing: -0.02em; z-index: 1;
            opacity: 0; animation: pt-boot-fade-in 220ms ease-out forwards;
            display: flex; align-items: center; justify-content: center;
            width: 100%; height: 100%;
        }
        @keyframes pt-boot-fade-in {
            from { opacity: 0; }
            to   { opacity: 1; }
        }
        .pt-boot-mark .vz-signature {
            width: min(1080px, 86vw);
            aspect-ratio: 1000 / 360;
            height: auto;
            filter: drop-shadow(0 0 32px rgba(103, 232, 249,0.28))
                    drop-shadow(0 0 64px rgba(165, 243, 252,0.16));
        }
        /* ═══ Signature choreography — eye → beam reveal → wordmark ══
           Three simultaneous motions during the handoff: eye blooms and
           fades, a horizontal beam sweeps across the stage, iris glow
           washes outward, and the wordmark emerges through the beam.
           Plays globally on every .vz-signature instance.            */

        @keyframes vz-sig-lid-in {
            0%   { stroke-dashoffset: 1400; opacity: 0; }
            100% { stroke-dashoffset: 0;    opacity: 1; }
        }
        @keyframes vz-sig-fade-up {
            from { opacity: 0; }
            to   { opacity: 1; }
        }
        @keyframes vz-sig-v-settle {
            0%   { opacity: 0; transform: scale(0.6); }
            100% { opacity: 1; transform: scale(1); }
        }
        @keyframes vz-sig-v-breathe {
            0%, 100% { transform: scale(1); }
            50%      { transform: scale(1.04); }
        }
        @keyframes vz-sig-ring-spin {
            to { transform: rotate(360deg); }
        }

        /* Eye group — blooms outward and fades as the beam arrives */
        @keyframes vz-sig-eye-bloom {
            0%   { opacity: 1; transform: scale(1); }
            100% { opacity: 0; transform: scale(1.22); }
        }
        /* Iris glow — separately swells into a full-stage wash */
        @keyframes vz-sig-iris-wash {
            0%   { opacity: 0.9;  transform: scale(1); }
            40%  { opacity: 0.65; transform: scale(2.2); }
            100% { opacity: 0;    transform: scale(3.4); }
        }
        /* Beam — horizontal shaft grows out from the V centre */
        @keyframes vz-sig-beam-sweep {
            0%   { opacity: 0;   transform: scaleX(0);    }
            20%  { opacity: 1;   transform: scaleX(0.25); }
            55%  { opacity: 1;   transform: scaleX(1);    }
            100% { opacity: 0;   transform: scaleX(1);    }
        }
        /* Wordmark — emerges through the beam's wake with upward drift */
        @keyframes vz-sig-wordmark-in {
            0%   { opacity: 0; transform: translateY(18px) scale(0.88); }
            60%  { opacity: 1; transform: translateY(0)    scale(1.02); }
            100% { opacity: 1; transform: translateY(0)    scale(1); }
        }

        .vz-signature { overflow: visible; }

        /* Eye group — forms, holds, blooms away */
        .vz-signature .vz-sig-eye-wrap {
            transform-box: fill-box;
            transform-origin: center;
            animation: vz-sig-eye-bloom 420ms cubic-bezier(0.4,0,0.6,1) 1200ms forwards;
        }

        .vz-signature .vz-sig-lid {
            stroke-dasharray: 1400;
            stroke-dashoffset: 1400;
            opacity: 0;
            animation: vz-sig-lid-in 520ms ease-out 40ms forwards;
        }
        /* Iris glow — has its own wash animation layered OVER eye-bloom,
           so during the transition it dramatically swells + fades while
           the rest of the eye group just scales up and fades. */
        .vz-signature .vz-sig-iris-glow {
            opacity: 0;
            transform-box: fill-box;
            transform-origin: center;
            animation: vz-sig-fade-up  420ms ease-out 160ms  forwards,
                       vz-sig-iris-wash 500ms ease-out 1220ms forwards;
        }
        .vz-signature .vz-sig-iris-ring {
            opacity: 0;
            transform-box: fill-box;
            transform-origin: center;
            animation: vz-sig-fade-up   420ms ease-out 240ms forwards,
                       vz-sig-ring-spin 12s  linear    240ms infinite;
        }
        .vz-signature .vz-sig-iris-inner {
            opacity: 0;
            animation: vz-sig-fade-up 420ms ease-out 280ms forwards;
        }
        .vz-signature .vz-sig-v-wrap {
            opacity: 0;
            transform-box: fill-box;
            transform-origin: center;
            animation: vz-sig-v-settle   380ms cubic-bezier(0.22,0.8,0.3,1.05) 360ms forwards,
                       vz-sig-v-breathe  3s ease-in-out 900ms infinite;
        }

        /* Beam — horizontal shaft of light grows out from V centre */
        .vz-signature .vz-sig-beam {
            transform-box: fill-box;
            transform-origin: center;
            animation: vz-sig-beam-sweep 700ms cubic-bezier(0.2,0.6,0.25,1) 1250ms forwards;
        }

        /* Wordmark — emerges through the beam */
        .vz-signature .vz-sig-wordmark-wrap {
            opacity: 0;
            transform-box: fill-box;
            transform-origin: center;
            animation: vz-sig-wordmark-in 550ms cubic-bezier(0.2,0.9,0.3,1) 1450ms forwards;
        }

        /* ═══ 17 · command palette (Cmd+K) ═════════════════════════ */

        .pt-cmdk-overlay {
            position: fixed; inset: 0; z-index: 9998;
            background: rgba(15, 13, 8,0.70); backdrop-filter: var(--blur-2);
            display: flex; align-items: flex-start; justify-content: center;
            padding-top: 18vh;
            animation: pt-fade-in 200ms ease both;
        }
        .pt-cmdk-overlay.pt-cmdk-closing {
            animation: pt-cmdk-out 200ms ease forwards;
        }
        .pt-cmdk-box {
            width: min(560px, 90vw); border-radius: var(--r-xl);
            background: var(--glass-tint); border: 1px solid var(--glass-border);
            box-shadow: 0 32px 80px rgba(0,0,0,0.70), 0 0 60px rgba(103, 232, 249,0.06);
            backdrop-filter: var(--blur-3); overflow: hidden;
            animation: pt-cmdk-in 250ms var(--e-spring) both;
            position: relative;
        }
        .pt-cmdk-box::before {
            content: ""; position: absolute; inset: 0;
            border-radius: inherit; padding: 1px;
            background: var(--glass-edge);
            -webkit-mask: linear-gradient(#000,#000) content-box, linear-gradient(#000,#000);
            -webkit-mask-composite: xor; mask-composite: exclude;
            pointer-events: none;
        }
        .pt-cmdk-input {
            width: 100%; padding: 20px 24px; border: none;
            background: transparent !important; color: var(--text-0) !important;
            font-family: var(--font-display) !important; font-size: 18px !important;
            font-weight: 400; letter-spacing: -0.01em;
            outline: none !important;
            border-bottom: 1px solid var(--glass-border) !important;
            border-radius: 0 !important;
        }
        .pt-cmdk-input::placeholder { color: var(--text-2) !important; }
        .pt-cmdk-list { padding: 8px; max-height: 320px; overflow-y: auto; }
        .pt-cmdk-item {
            padding: 12px 16px; border-radius: var(--r-md);
            font-family: var(--font-sans); font-size: 14px; color: var(--text-1);
            cursor: pointer; transition: all 120ms ease; display: flex;
            align-items: center; gap: 12px;
        }
        .pt-cmdk-item:hover, .pt-cmdk-item.pt-cmdk-active {
            background: var(--hot-dim); color: var(--text-0);
        }
        .pt-cmdk-item-icon {
            width: 20px; height: 20px; border-radius: 6px;
            background: var(--duo-soft); display: flex;
            align-items: center; justify-content: center;
            font-size: 11px; flex-shrink: 0;
        }
        .pt-cmdk-kbd {
            margin-left: auto; font-family: var(--font-mono);
            font-size: 11px; color: var(--text-2);
            background: rgba(255,255,255,0.05); padding: 2px 6px;
            border-radius: 4px; border: 1px solid rgba(255,255,255,0.08);
        }

        /* ═══ 18 · generation orb ══════════════════════════════════ */

        .pt-gen-orb {
            width: 160px; height: 160px; border-radius: 50%;
            position: relative; margin: 40px auto;
            background: radial-gradient(circle at 35% 35%,
                rgba(103, 232, 249,0.6) 0%, rgba(165, 243, 252,0.3) 60%, transparent 80%);
            filter: blur(0.5px);
            box-shadow: 0 0 60px var(--hot-glow), 0 0 120px var(--cool-glow);
            animation: pt-orb-breathe 4s ease-in-out infinite;
        }
        .pt-gen-orb::before {
            content: ""; position: absolute; inset: -15px;
            border: 1px solid rgba(103, 232, 249,0.25);
            border-radius: 50%;
            animation: pt-ring1 20s linear infinite;
        }
        .pt-gen-orb::after {
            content: ""; position: absolute; inset: -30px;
            border: 1px solid rgba(165, 243, 252,0.18);
            border-radius: 50%;
            animation: pt-ring2 13s linear infinite;
        }
        .pt-gen-orb[data-state="generating"] {
            animation: pt-orb-generate 0.9s ease-in-out infinite;
            box-shadow: 0 0 80px var(--hot-glow), 0 0 160px var(--cool-glow);
        }
        .pt-gen-orb[data-state="complete"] {
            animation: pt-orb-complete 800ms ease-out forwards;
        }

        /* ═══ 19 · cursor ══════════════════════════════════════════ */

        #pt-cursor {
            position: fixed; pointer-events: none; z-index: 9999;
            width: 32px; height: 32px; border-radius: 50%;
            background: radial-gradient(circle,
                rgba(103, 232, 249,0.6) 0%, rgba(165, 243, 252,0.25) 50%, transparent 75%);
            mix-blend-mode: screen;
            transform: translate(-50%, -50%);
            transition: width 200ms var(--e-smooth), height 200ms var(--e-smooth),
                        opacity 200ms ease;
            opacity: 0;
        }
        #pt-cursor.pt-cursor-visible { opacity: 1; }
        #pt-cursor.pt-magnet-active { width: 48px; height: 48px; }
        #pt-cursor-dot {
            position: fixed; pointer-events: none; z-index: 10000;
            width: 5px; height: 5px; border-radius: 50%;
            background: #fff;
            transform: translate(-50%, -50%);
            box-shadow: 0 0 6px rgba(255,255,255,0.5);
            opacity: 0; transition: opacity 200ms ease;
        }
        #pt-cursor-dot.pt-cursor-visible { opacity: 1; }

        .pt-trail {
            position: fixed; pointer-events: none; z-index: 9998;
            width: 4px; height: 4px; border-radius: 50%;
            background: rgba(103, 232, 249,0.5);
            transform: translate(-50%, -50%);
            /* Perf: fading is driven imperatively via the pool
               recycler in the cursor script, so no CSS keyframes
               here. Using opacity transition keeps it GPU-only. */
            will-change: opacity;
        }

        /* ═══ 20 · calm mode + reduced motion ═════════════════════ */

        /* Calm mode — freeze the signature animation and hide the
           fancy cursor.  (The old Unicorn Studio WebGL scene that
           used to be toggled here has been removed entirely.)      */
        body.pt-calm-on .pt-wordmark { animation: none !important; }
        body.pt-calm-on .pt-topbar::after,
        body.pt-calm-on .pt-product-type-bar::after { opacity: 0.15 !important; }
        body.pt-calm-on .pt-boot { display: none !important; }
        body.pt-calm-on #pt-cursor,
        body.pt-calm-on #pt-cursor-dot,
        body.pt-calm-on .pt-trail { display: none !important; }
        body.pt-calm-on * { animation-play-state: paused !important; }

        /* Tab-hidden throttle — when the page is in a background
           tab, pause every CSS animation so the compositor doesn't
           keep ticking at 60fps for nothing.                       */
        body.pt-tab-hidden * { animation-play-state: paused !important; }

        /* Calm mode — signature snaps to the final wordmark only. */
        body.pt-calm-on .vz-mark animate,
        body.pt-calm-on .vz-mark animateTransform,
        body.pt-calm-on .vz-wordmark animate,
        body.pt-calm-on .vz-signature animate { display: none; }
        body.pt-calm-on .vz-signature .vz-sig-eye-wrap,
        body.pt-calm-on .vz-signature .vz-sig-beam {
            opacity: 0 !important; animation: none !important;
        }
        body.pt-calm-on .vz-signature .vz-sig-wordmark-wrap {
            opacity: 1 !important; animation: none !important; transform: none !important;
        }

        @media (prefers-reduced-motion: reduce) {
            *, *::before, *::after {
                animation-duration: 0.001ms !important;
                animation-iteration-count: 1 !important;
                transition-duration: 80ms !important;
            }
            #pt-cursor, #pt-cursor-dot, .pt-trail { display: none !important; }
            .pt-boot { display: none !important; }
            .vz-signature .vz-sig-eye-wrap,
            .vz-signature .vz-sig-beam {
                opacity: 0 !important; animation: none !important;
            }
            .vz-signature .vz-sig-wordmark-wrap {
                opacity: 1 !important; animation: none !important; transform: none !important;
            }
        }
        """
        + wide_left_rail_css
        + postcard_preview_css
        + """

        /* ═══ 21 · IMMERSIVE ORBITAL LAYER ════════════════════════════════
           Cascades the orbital viewer's dark-space + violet/pink glass
           aesthetic across every Streamlit surface.  Purely cosmetic — no
           workflow logic, session state, or widget keys are touched.
           ============================================================== */

        :root {
            /* Orbital chroma duo (violet → pink) + cyan accent */
            --orb-violet:  #7c5cff;
            --orb-pink:    #ff6ec4;
            --orb-cyan:    #5ce0ff;
            --orb-ink-0:   #07080f;
            --orb-ink-1:   #0b0d14;
            --orb-ink-2:   #121528;
            --orb-ink-3:   #1a1d34;
            --orb-glass:   rgba(14, 16, 26, 0.72);
            --orb-glass-2: rgba(22, 24, 36, 0.82);
            --orb-edge:    linear-gradient(135deg,
                             rgba(124, 92, 255, 0.55) 0%,
                             rgba(255, 110, 196, 0.35) 50%,
                             rgba(92, 224, 255, 0.45) 100%);
            --orb-edge-soft: linear-gradient(135deg,
                             rgba(124, 92, 255, 0.22) 0%,
                             rgba(255, 110, 196, 0.14) 50%,
                             rgba(92, 224, 255, 0.18) 100%);
            --orb-gradient: linear-gradient(135deg, #7c5cff 0%, #ff6ec4 100%);
            --orb-gradient-cool: linear-gradient(135deg, #7c5cff 0%, #5ce0ff 100%);
            --orb-shadow: 0 28px 80px -12px rgba(0, 0, 0, 0.9),
                          0 0 0 1px rgba(124, 92, 255, 0.18),
                          0 0 60px -20px rgba(124, 92, 255, 0.45);
            --orb-spring: cubic-bezier(0.2, 0.8, 0.2, 1);
        }

        /* 21.1 · Keyframes  -------------------------------------------- */

        @keyframes orb-aurora-a {
            0%   { transform: translate3d(0,0,0) scale(1); opacity: 0.55; }
            50%  { transform: translate3d(4vw,2vh,0) scale(1.08); opacity: 0.78; }
            100% { transform: translate3d(0,0,0) scale(1); opacity: 0.55; }
        }
        @keyframes orb-aurora-b {
            0%   { transform: translate3d(0,0,0) scale(1.04); opacity: 0.45; }
            50%  { transform: translate3d(-3vw,-2vh,0) scale(1); opacity: 0.7; }
            100% { transform: translate3d(0,0,0) scale(1.04); opacity: 0.45; }
        }
        @keyframes orb-star-drift {
            0%   { background-position: 0 0, 0 0; }
            100% { background-position: 600px 400px, -400px 300px; }
        }
        @keyframes orb-surface-in {
            0%   { opacity: 0; transform: translateY(14px) scale(0.985); filter: blur(6px); }
            60%  { opacity: 1; transform: translateY(-2px) scale(1.003); filter: blur(0); }
            100% { opacity: 1; transform: translateY(0) scale(1); filter: blur(0); }
        }
        @keyframes orb-border-shimmer {
            0%   { background-position: 0% 50%; }
            100% { background-position: 200% 50%; }
        }
        @keyframes orb-ambient-pulse {
            0%, 100% { opacity: 0.55; transform: scale(1); }
            50%      { opacity: 0.9;  transform: scale(1.04); }
        }

        /* 21.2 · Deep-space backdrop  ---------------------------------- */

        /* Replace the warm-charcoal page background with the orbital
           night sky.  We layer: (a) near-black base, (b) violet aurora
           left, (c) pink aurora right, (d) cyan rim top, (e) subtle
           star field.  Everything is fixed so it anchors to viewport. */
        html, body, [data-testid="stAppViewContainer"] {
            background:
              radial-gradient(1100px 780px at 18% 8%,  rgba(124, 92, 255, 0.32) 0%, rgba(124, 92, 255, 0) 55%),
              radial-gradient(1200px 820px at 88% 92%, rgba(255, 110, 196, 0.22) 0%, rgba(255, 110, 196, 0) 58%),
              radial-gradient(900px 700px  at 50% 110%, rgba(92, 224, 255, 0.14) 0%, rgba(92, 224, 255, 0) 60%),
              radial-gradient(1400px 1000px at 50% -10%, rgba(124, 92, 255, 0.10) 0%, rgba(11, 13, 20, 0) 70%),
              linear-gradient(180deg, #0b0d14 0%, #07080f 100%) !important;
            background-attachment: fixed !important;
        }

        /* Aurora drifts — additive overlay that breathes */
        body::before {
            content: ""; position: fixed; inset: -10vh -10vw;
            pointer-events: none; z-index: 0;
            background:
              radial-gradient(60vw 60vh at 20% 20%,  rgba(124, 92, 255, 0.35) 0%, transparent 60%),
              radial-gradient(55vw 55vh at 80% 80%,  rgba(255, 110, 196, 0.25) 0%, transparent 60%),
              radial-gradient(40vw 40vh at 60% 10%,  rgba(92, 224, 255, 0.18) 0%, transparent 60%);
            mix-blend-mode: screen;
            filter: blur(28px);
            animation: orb-aurora-a 22s ease-in-out infinite;
            will-change: transform, opacity;
        }

        /* Secondary aurora + star dust */
        body::after {
            content: ""; position: fixed; inset: 0;
            pointer-events: none; z-index: 0;
            background:
              radial-gradient(1.5px 1.5px at 12% 18%, rgba(255,255,255,0.55) 50%, transparent 100%),
              radial-gradient(1px 1px at 28% 62%,    rgba(255,255,255,0.35) 50%, transparent 100%),
              radial-gradient(1.2px 1.2px at 72% 30%, rgba(255,255,255,0.5) 50%, transparent 100%),
              radial-gradient(1px 1px at 86% 75%,    rgba(255,255,255,0.4) 50%, transparent 100%),
              radial-gradient(1.4px 1.4px at 48% 85%, rgba(255,255,255,0.45) 50%, transparent 100%),
              radial-gradient(1px 1px at 58% 45%,    rgba(255,255,255,0.3) 50%, transparent 100%);
            background-size: 600px 400px, 400px 300px, 600px 400px, 400px 300px, 600px 400px, 400px 300px;
            opacity: 0.6;
            animation: orb-star-drift 140s linear infinite;
        }

        /* Keep app content above the drifting layers */
        [data-testid="stAppViewContainer"] > .main,
        [data-testid="stSidebar"],
        section.main,
        [data-testid="stHeader"] {
            position: relative; z-index: 1;
        }

        /* Override the old vignette grain so it doesn't sit on top */
        .pt-grain { opacity: 0.25 !important; mix-blend-mode: overlay !important; }

        /* 21.3 · Glass surfaces  --------------------------------------- */

        /* Shared frosted-glass treatment applied to the major Streamlit
           container primitives.  Uses gradient borders via mask-composite
           XOR, matching the orbital chroma panel's edge treatment.     */
        [data-testid="stExpander"] details,
        [data-testid="stAlert"],
        [data-testid="stNotification"],
        [data-testid="stForm"],
        [data-testid="stMetric"],
        div[data-testid="stDialog"] > div > div {
            position: relative !important;
            background:
              linear-gradient(var(--orb-glass), var(--orb-glass)) padding-box,
              var(--orb-edge-soft) border-box !important;
            border: 1px solid transparent !important;
            border-radius: 18px !important;
            backdrop-filter: blur(22px) saturate(1.35) !important;
            -webkit-backdrop-filter: blur(22px) saturate(1.35) !important;
            box-shadow:
              0 24px 60px -24px rgba(0, 0, 0, 0.85),
              0 0 40px -16px rgba(124, 92, 255, 0.35),
              inset 0 1px 0 rgba(255, 255, 255, 0.04) !important;
            animation: orb-surface-in 560ms var(--orb-spring) both;
        }

        /* Expander summary header — brighten and add accent chip */
        [data-testid="stExpander"] details > summary {
            padding: 12px 16px !important;
            color: var(--text-0) !important;
            font-family: var(--font-sans) !important;
            letter-spacing: 0.01em;
            border-radius: 18px 18px 0 0 !important;
            background: linear-gradient(180deg,
                         rgba(124, 92, 255, 0.08) 0%,
                         rgba(124, 92, 255, 0)    100%) !important;
        }
        [data-testid="stExpander"] details[open] > summary {
            border-bottom: 1px solid rgba(124, 92, 255, 0.18) !important;
        }
        [data-testid="stExpander"] details > summary::marker { color: var(--orb-violet); }

        /* Alerts — keep semantic color but cast it through the glass */
        [data-testid="stAlert"] {
            color: var(--text-0) !important;
        }
        [data-testid="stAlert"] [data-testid="stMarkdownContainer"] p {
            color: var(--text-0) !important;
        }

        /* Dialog shell */
        div[data-testid="stDialog"] > div > div {
            border-radius: 22px !important;
        }
        /* Dialog accent top-edge */
        div[data-testid="stDialog"] > div > div::before {
            content: ""; position: absolute; left: 18px; right: 18px; top: 0; height: 2px;
            background: var(--orb-gradient); border-radius: 2px;
            box-shadow: 0 0 16px rgba(124, 92, 255, 0.55);
            opacity: 0.85;
        }

        /* 21.4 · Sidebar — titanium glass rail  ------------------------ */

        [data-testid="stSidebar"] {
            background:
              linear-gradient(180deg, rgba(18, 21, 40, 0.92) 0%, rgba(11, 13, 20, 0.92) 100%) !important;
            border-right: 1px solid rgba(124, 92, 255, 0.18) !important;
            backdrop-filter: blur(28px) saturate(1.4) !important;
            -webkit-backdrop-filter: blur(28px) saturate(1.4) !important;
            box-shadow:
              1px 0 0 rgba(124, 92, 255, 0.10),
              28px 0 80px -40px rgba(124, 92, 255, 0.45) !important;
        }
        [data-testid="stSidebar"]::before {
            content: ""; position: absolute; top: 0; bottom: 0; right: -1px;
            width: 2px; pointer-events: none;
            background: linear-gradient(180deg,
                         transparent 0%,
                         rgba(124, 92, 255, 0.55) 30%,
                         rgba(255, 110, 196, 0.55) 70%,
                         transparent 100%);
            opacity: 0.6;
            filter: blur(0.5px);
        }
        [data-testid="stSidebar"] [data-testid="stSidebarContent"] { padding-top: 12px !important; }

        /* 21.5 · Tabs — the glass chip strip  -------------------------- */

        [data-baseweb="tab-list"] {
            background: linear-gradient(180deg,
                         rgba(22, 24, 36, 0.76) 0%,
                         rgba(14, 16, 26, 0.82) 100%) !important;
            border: 1px solid rgba(255, 255, 255, 0.06) !important;
            border-radius: 14px !important;
            padding: 6px !important;
            backdrop-filter: blur(18px) saturate(1.3) !important;
            -webkit-backdrop-filter: blur(18px) saturate(1.3) !important;
            gap: 4px !important;
            box-shadow:
              inset 0 1px 0 rgba(255, 255, 255, 0.05),
              0 10px 30px -10px rgba(0, 0, 0, 0.7);
        }
        [data-baseweb="tab"] {
            background: transparent !important;
            color: var(--text-1) !important;
            border-radius: 10px !important;
            transition: color 220ms var(--orb-spring), background 260ms var(--orb-spring), transform 220ms var(--orb-spring) !important;
            padding: 8px 14px !important;
            font-family: var(--font-sans) !important;
            letter-spacing: 0.02em !important;
            position: relative;
        }
        [data-baseweb="tab"]:hover {
            color: var(--text-0) !important;
            background: rgba(124, 92, 255, 0.10) !important;
            transform: translateY(-1px);
        }
        [data-baseweb="tab"][aria-selected="true"] {
            color: #fff !important;
            background:
              linear-gradient(var(--orb-ink-2), var(--orb-ink-2)) padding-box,
              var(--orb-gradient) border-box !important;
            border: 1px solid transparent !important;
            box-shadow:
              0 8px 24px -10px rgba(124, 92, 255, 0.55),
              inset 0 0 0 1px rgba(255, 255, 255, 0.05);
        }
        /* Hide the default baseweb tab underline bar (we replace it with the glow) */
        [data-baseweb="tab-highlight"],
        [data-baseweb="tab-border"] {
            background: transparent !important;
            height: 0 !important;
        }

        /* 21.6 · Buttons — orbital chromatics  ------------------------- */

        /* Primary button = violet→pink gradient, glassy. */
        .stButton > button,
        [data-testid="stDownloadButton"] > button,
        [data-testid="stFormSubmitButton"] > button,
        [data-testid="baseButton-primary"],
        button[kind="primary"] {
            background:
              linear-gradient(180deg, rgba(255,255,255,0.08), rgba(255,255,255,0) 50%),
              linear-gradient(135deg, rgba(124, 92, 255, 0.92) 0%, rgba(255, 110, 196, 0.88) 100%) !important;
            color: #ffffff !important;
            border: 1px solid rgba(255, 255, 255, 0.14) !important;
            border-radius: 12px !important;
            font-family: var(--font-sans) !important;
            font-weight: 600 !important;
            letter-spacing: 0.02em !important;
            padding: 8px 18px !important;
            box-shadow:
              0 10px 24px -12px rgba(124, 92, 255, 0.65),
              0 1px 0 inset rgba(255, 255, 255, 0.18),
              0 0 0 0 rgba(124, 92, 255, 0.0) !important;
            transition: transform 220ms var(--orb-spring),
                        box-shadow 260ms var(--orb-spring),
                        filter 220ms var(--orb-spring) !important;
        }
        .stButton > button:hover,
        [data-testid="stDownloadButton"] > button:hover,
        [data-testid="stFormSubmitButton"] > button:hover,
        button[kind="primary"]:hover {
            transform: translateY(-2px);
            filter: brightness(1.08) saturate(1.1);
            box-shadow:
              0 14px 34px -10px rgba(124, 92, 255, 0.75),
              0 0 24px -4px rgba(255, 110, 196, 0.45),
              0 1px 0 inset rgba(255, 255, 255, 0.22) !important;
        }
        .stButton > button:active,
        button[kind="primary"]:active {
            transform: translateY(0) scale(0.99);
            filter: brightness(0.96);
        }

        /* Secondary / default button — glassy graphite */
        button[kind="secondary"],
        .stButton > button[kind="secondary"] {
            background:
              linear-gradient(180deg, rgba(255,255,255,0.05), rgba(255,255,255,0) 60%),
              linear-gradient(var(--orb-glass-2), var(--orb-glass-2)) !important;
            color: var(--text-0) !important;
            border: 1px solid rgba(255, 255, 255, 0.10) !important;
        }
        button[kind="secondary"]:hover {
            border-color: rgba(124, 92, 255, 0.55) !important;
            box-shadow: 0 8px 24px -10px rgba(124, 92, 255, 0.45) !important;
        }

        /* 21.7 · Inputs — glass wells  --------------------------------- */

        [data-baseweb="input"],
        [data-baseweb="select"] > div,
        [data-baseweb="textarea"],
        [data-testid="stNumberInput"] input,
        [data-testid="stTextInput"] input,
        [data-testid="stTextArea"] textarea,
        [data-testid="stDateInput"] input,
        [data-testid="stTimeInput"] input {
            background: rgba(11, 13, 20, 0.65) !important;
            border: 1px solid rgba(124, 92, 255, 0.18) !important;
            border-radius: 10px !important;
            color: var(--text-0) !important;
            transition: border-color 220ms var(--orb-spring), box-shadow 260ms var(--orb-spring) !important;
        }
        [data-baseweb="input"]:focus-within,
        [data-baseweb="select"] > div:focus-within,
        [data-baseweb="textarea"]:focus-within,
        [data-testid="stNumberInput"] input:focus,
        [data-testid="stTextInput"] input:focus,
        [data-testid="stTextArea"] textarea:focus {
            border-color: rgba(124, 92, 255, 0.75) !important;
            box-shadow:
              0 0 0 3px rgba(124, 92, 255, 0.20),
              0 0 28px -6px rgba(124, 92, 255, 0.45) !important;
            outline: none !important;
        }

        /* 21.8 · Progress — chroma ribbon  ----------------------------- */

        [data-testid="stProgress"] > div > div > div {
            background: var(--orb-gradient) !important;
            border-radius: 999px !important;
            box-shadow: 0 0 16px rgba(124, 92, 255, 0.55);
        }
        [data-testid="stProgress"] > div > div {
            background: rgba(255, 255, 255, 0.06) !important;
            border-radius: 999px !important;
            overflow: hidden;
        }

        /* 21.9 · Metric cards  ----------------------------------------- */

        [data-testid="stMetric"] {
            padding: 14px 18px !important;
        }
        [data-testid="stMetricValue"] {
            background: linear-gradient(135deg, #ffffff 0%, #d8c8ff 50%, #ffbde8 100%);
            -webkit-background-clip: text; background-clip: text;
            -webkit-text-fill-color: transparent;
            font-family: var(--font-display) !important;
            letter-spacing: -0.01em;
        }
        [data-testid="stMetricLabel"] {
            color: var(--text-2) !important;
            letter-spacing: 0.12em;
            text-transform: uppercase;
            font-size: 10.5px !important;
        }

        /* 21.10 · Dividers  -------------------------------------------- */

        hr, [data-testid="stDivider"] > div {
            border: 0 !important;
            height: 1px !important;
            background: linear-gradient(90deg,
                         transparent 0%,
                         rgba(124, 92, 255, 0.45) 30%,
                         rgba(255, 110, 196, 0.45) 70%,
                         transparent 100%) !important;
            opacity: 0.7;
        }

        /* 21.11 · Checkbox / radio / toggle chromatics  ---------------- */

        [data-testid="stCheckbox"] label span[role="checkbox"][aria-checked="true"],
        [data-testid="stRadio"] label span[role="radio"][aria-checked="true"],
        [data-baseweb="checkbox"] span[aria-checked="true"] {
            background: var(--orb-gradient) !important;
            border-color: transparent !important;
            box-shadow: 0 0 16px -4px rgba(124, 92, 255, 0.65);
        }

        /* 21.12 · Scrollbar  ------------------------------------------- */

        ::-webkit-scrollbar { width: 12px; height: 12px; }
        ::-webkit-scrollbar-track { background: rgba(11, 13, 20, 0.6); }
        ::-webkit-scrollbar-thumb {
            background: linear-gradient(180deg, rgba(124, 92, 255, 0.6), rgba(255, 110, 196, 0.6));
            border-radius: 999px;
            border: 2px solid rgba(11, 13, 20, 0.6);
        }
        ::-webkit-scrollbar-thumb:hover {
            background: linear-gradient(180deg, rgba(124, 92, 255, 0.85), rgba(255, 110, 196, 0.85));
        }

        /* 21.13 · Top header strip  ------------------------------------ */

        [data-testid="stHeader"] {
            background: linear-gradient(180deg,
                         rgba(11, 13, 20, 0.55) 0%,
                         rgba(11, 13, 20, 0) 100%) !important;
            backdrop-filter: blur(18px);
            -webkit-backdrop-filter: blur(18px);
            border-bottom: 1px solid rgba(124, 92, 255, 0.08);
        }

        /* 21.14 · Section entrance cascade  ---------------------------- */

        section.main > .block-container > div > div > div {
            animation: orb-surface-in 560ms var(--orb-spring) both;
        }

        /* 21.15 · Calm-mode / reduced-motion overrides  --------------- */

        body.pt-calm-on::before,
        body.pt-calm-on::after {
            animation: none !important;
        }
        @media (prefers-reduced-motion: reduce) {
            body::before, body::after { animation: none !important; }
            [data-testid="stExpander"] details,
            [data-testid="stAlert"],
            [data-testid="stForm"],
            [data-testid="stMetric"],
            section.main > .block-container > div > div > div {
                animation: none !important;
            }
        }

        </style>
        <div class="pt-grain"></div>
        """
        + (
            '<div id="pt-cursor"></div><div id="pt-cursor-dot"></div>'
            if bool(st.session_state.get("fancy_cursor", False))
            else ""
        )
        + """
        """,
        unsafe_allow_html=True,
    )

    # ── Boot sequence ───────────────────────────────────────────
    # The boot overlay plays on (a) first arrival to a tab and
    # (b) any hard refresh (Cmd-R / F5). It is *suppressed* when
    # the previous in-tab action was a left-click on an internal
    # <a href> link — i.e. the mode/workspace tabs that do full-
    # page navigations. Four layers cooperate:
    #
    #   1. Python-side st.session_state gate: avoids re-emitting
    #      the HTML on Streamlit widget reruns inside a session.
    #   2. CSS default `display: none` on .pt-boot: prevents any
    #      flash on full page reloads before JS decides.
    #   3. JS click delegate: marks a per-tab sessionStorage
    #      suppression flag synchronously before the browser
    #      navigates away on an internal link click.
    #   4. JS boot gate: on each page load, if the suppression
    #      flag is set, it's consumed and the overlay is removed
    #      immediately; otherwise the boot plays and is dismissed.
    #
    # A refresh never sets the suppression flag (nothing was
    # clicked), so the boot always replays on refresh.
    # Vizualize intro animation — temporarily disabled (was slowing startup).
    # Flip `_BOOT_INTRO_ENABLED` back to True to re-enable.
    _BOOT_INTRO_ENABLED = False
    if _BOOT_INTRO_ENABLED \
            and not bool(st.session_state.get("calm_mode", False)) \
            and not st.session_state.get("_boot_injected", False):
        st.session_state["_boot_injected"] = True
        boot_signature = signature_animation(size=96)
        # Step 1 — render the overlay HTML in the main document.
        # (CSS only — <script> tags inside st.markdown are inserted
        # via innerHTML and do not execute, so the controller JS
        # is injected separately below via components.v1.html.)
        st.markdown(
            f'<div class="pt-boot" id="pt-boot">'
            f'<div class="pt-boot-mark">{boot_signature}</div>'
            f'</div>',
            unsafe_allow_html=True,
        )
        # Step 2 — inject the boot controller via a zero-height
        # component iframe. Components iframes execute <script>
        # tags and are same-origin with the Streamlit app, so we
        # can reach into window.parent to manipulate the boot
        # overlay and read/write the parent's sessionStorage.
        st.components.v1.html(
            """
<script>
(function(){
    // Reach across the iframe boundary into the parent Streamlit
    // document. Components iframes are same-origin in Streamlit
    // so this works without any postMessage dance.
    var W, D, S;
    try {
        W = window.parent;
        D = W.document;
        S = W.sessionStorage;
    } catch(e) { return; }
    if (!D || !S) return;

    function runBoot(){
        var b = D.getElementById("pt-boot");
        if (!b) return false;

        // Relocate to <body> so Streamlit's container transforms
        // can't break position:fixed centering.
        try {
            if (b.parentNode !== D.body) { D.body.appendChild(b); }
        } catch(e) {}

        // Suppression model — flag is set by the click delegate
        // below when a same-tab internal <a href> link is clicked.
        // If the flag is present, this page load is the result of
        // a link-click navigation, so we skip the boot and consume
        // the flag. Otherwise (first arrival OR refresh), we play.
        var suppress = false;
        try {
            if (S.getItem("vz_boot_suppress") === "1") {
                suppress = true;
                S.removeItem("vz_boot_suppress");
            }
        } catch(e) {}

        if (suppress) {
            try { b.remove(); } catch(e) {}
            return true;
        }

        b.classList.add("pt-boot-show");
        W.setTimeout(function(){ try { b.remove(); } catch(e) {} }, 3000);
        return true;
    }

    // The overlay HTML may not be in the parent DOM yet when this
    // iframe's script runs — Streamlit streams markdown deltas in
    // order but the timing isn't guaranteed. Retry briefly until
    // the node shows up (or give up after ~2s).
    if (!runBoot()) {
        var tries = 0;
        var iv = W.setInterval(function(){
            if (runBoot() || ++tries > 40) { W.clearInterval(iv); }
        }, 50);
    }

    // Click delegate — installed once per parent window. Marks
    // the suppression flag synchronously before the browser
    // navigates on any plain left-click of a same-tab internal
    // link. Modified/middle/right clicks are ignored so opening
    // in a new tab doesn't accidentally suppress the current
    // tab's next load.
    if (!W.__vzNavSuppressInit) {
        W.__vzNavSuppressInit = true;
        D.addEventListener("click", function(ev){
            if (ev.defaultPrevented) return;
            if (ev.button !== 0) return;
            if (ev.ctrlKey || ev.metaKey || ev.shiftKey || ev.altKey) return;
            var el = ev.target;
            while (el && el !== D) {
                if (el.tagName === "A" && el.getAttribute && el.getAttribute("href")) {
                    var h = el.getAttribute("href");
                    var tgt = el.getAttribute("target") || "";
                    var sameTab = (tgt === "" || tgt === "_self");
                    var internal = (h.charAt(0) === "?" || h.charAt(0) === "#"
                                    || h.charAt(0) === "/"
                                    || (el.host && el.host === W.location.host));
                    if (sameTab && internal) {
                        try { S.setItem("vz_boot_suppress", "1"); } catch(e) {}
                    }
                    break;
                }
                el = el.parentNode;
            }
        }, true);
    }
})();
</script>
            """,
            height=0,
            width=0,
        )

    # ── Tab-hidden CSS-animation throttle ───────────────────────
    # Tags <body> with `pt-tab-hidden` when the tab loses focus so
    # the CSS animation-play-state rule can freeze keyframes while
    # the user is elsewhere.  (Paired with the `body.pt-tab-hidden`
    # rule in the global stylesheet.)  Idempotent across reruns.
    st.components.v1.html(
        """
<script>
(function(){
    var W, D;
    try { W = window.parent; D = W.document; } catch(e) { return; }
    if (!D || !D.body) return;
    if (W.__vzVisibilityBound) return;
    W.__vzVisibilityBound = true;
    D.addEventListener('visibilitychange', function(){
        try {
            if (D.hidden) D.body.classList.add('pt-tab-hidden');
            else          D.body.classList.remove('pt-tab-hidden');
        } catch(e) {}
    });
})();
</script>
        """,
        height=0,
        width=0,
    )

    # ── Magnetic cursor + trail script ──
    # Perf: this script runs a requestAnimationFrame loop that reads
    # getBoundingClientRect every frame (a synchronous layout query)
    # AND spawns+destroys DOM nodes for the particle trail every ~3
    # mousemoves. On a heavy Streamlit page with 1000+ DOM nodes
    # that adds up quickly. Gate it behind an explicit opt-in
    # session-state flag `fancy_cursor` (default OFF) so the normal
    # experience is native-cursor fast.
    _fancy_cursor = bool(st.session_state.get("fancy_cursor", False))
    if _fancy_cursor and not bool(st.session_state.get("calm_mode", False)):
        st.markdown(
            """<script>
            (function(){
                if(window.__ptCursorInit) return;
                window.__ptCursorInit = true;
                var glow = document.getElementById('pt-cursor');
                var dot = document.getElementById('pt-cursor-dot');
                if(!glow || !dot) return;
                var mx=0, my=0, gx=0, gy=0;
                var magnet = null;
                var trailing = 0;
                // Recycle a fixed pool of trail nodes instead of
                // spawning + destroying one per frame — this was the
                // #2 perf hit on mousemove. Each idle node is parked
                // with opacity 0 and reused when its slot cycles.
                var TRAIL_POOL_SIZE = 10;
                var TRAIL_LIFE_MS   = 450;
                var TRAIL_SPAWN_EVERY = 6; // was 3 — halve spawn rate
                var pool = [];
                var poolIdx = 0;
                for (var i = 0; i < TRAIL_POOL_SIZE; i++) {
                    var n = document.createElement('div');
                    n.className = 'pt-trail';
                    n.style.opacity = '0';
                    document.body.appendChild(n);
                    pool.push({ el: n, until: 0 });
                }
                function spawnTrail(x, y){
                    var slot = pool[poolIdx];
                    poolIdx = (poolIdx + 1) % TRAIL_POOL_SIZE;
                    slot.el.style.transition = 'none';
                    slot.el.style.opacity = '1';
                    slot.el.style.left = x + 'px';
                    slot.el.style.top  = y + 'px';
                    // Force reflow then fade out via CSS transition —
                    // letting the GPU animate instead of setTimeout
                    // churning style writes.
                    void slot.el.offsetWidth;
                    slot.el.style.transition = 'opacity ' + TRAIL_LIFE_MS + 'ms ease-out';
                    slot.el.style.opacity = '0';
                }
                // Coalesce mousemove via rAF — fires at display rate
                // max, not mouse polling rate (can be 500+ Hz).
                var pendingMove = false;
                document.addEventListener('mousemove', function(e){
                    mx = e.clientX; my = e.clientY;
                    if (pendingMove) return;
                    pendingMove = true;
                    requestAnimationFrame(function(){
                        pendingMove = false;
                        dot.style.left = mx + 'px';
                        dot.style.top  = my + 'px';
                        dot.classList.add('pt-cursor-visible');
                        glow.classList.add('pt-cursor-visible');
                        if (trailing++ % TRAIL_SPAWN_EVERY === 0) spawnTrail(mx, my);
                    });
                }, { passive: true });
                document.addEventListener('mouseleave', function(){
                    glow.classList.remove('pt-cursor-visible');
                    dot.classList.remove('pt-cursor-visible');
                });
                var interactives = 'button,a,input,select,textarea,[role="button"]';
                document.addEventListener('mouseover', function(e){
                    var t = e.target.closest(interactives);
                    if(t){
                        magnet = t;
                        glow.classList.add('pt-magnet-active');
                    }
                });
                document.addEventListener('mouseout', function(e){
                    var t = e.target.closest(interactives);
                    if(t){
                        magnet = null;
                        glow.classList.remove('pt-magnet-active');
                    }
                });
                function frame(){
                    var tx=mx, ty=my;
                    if(magnet){
                        var r=magnet.getBoundingClientRect();
                        tx=r.left+r.width/2; ty=r.top+r.height/2;
                    }
                    gx+=(tx-gx)*0.15; gy+=(ty-gy)*0.15;
                    glow.style.left=gx+'px'; glow.style.top=gy+'px';
                    requestAnimationFrame(frame);
                }
                frame();
            })();
            </script>""",
            unsafe_allow_html=True,
        )

    # ── Command palette (Cmd+K) script ──
    st.markdown(
        """<script>
        (function(){
            if(window.__ptCmdkInit) return;
            window.__ptCmdkInit = true;
            var open = false;
            var overlay = null;
            var items = [
                {label:'Jump to Image mode', icon:'I', action:'?mode=Image'},
                {label:'Jump to Video mode', icon:'V', action:'?mode=Video'},
                {label:'Jump to Audio mode', icon:'A', action:'?mode=Audio'},
                {label:'Toggle Calm mode', icon:'C', action:function(){
                    var p=new URLSearchParams(location.search);
                    p.set('calm', p.get('calm')==='1'?'0':'1');
                    location.search=p.toString();
                }},
            ];
            var activeIdx = 0;
            function show(){
                if(open) return;
                open = true; activeIdx = 0;
                overlay = document.createElement('div');
                overlay.className = 'pt-cmdk-overlay';
                overlay.innerHTML =
                    '<div class="pt-cmdk-box">' +
                    '<input class="pt-cmdk-input" placeholder="What do you want to make today?" autofocus />' +
                    '<div class="pt-cmdk-list">' +
                    items.map(function(it,i){
                        return '<div class="pt-cmdk-item'+(i===0?' pt-cmdk-active':'')+'" data-idx="'+i+'">' +
                            '<span class="pt-cmdk-item-icon">'+it.icon+'</span>' +
                            '<span>'+it.label+'</span>' +
                            '</div>';
                    }).join('') +
                    '</div></div>';
                document.body.appendChild(overlay);
                overlay.querySelector('.pt-cmdk-input').focus();
                overlay.addEventListener('click', function(e){
                    if(e.target === overlay) dismiss();
                    var item = e.target.closest('.pt-cmdk-item');
                    if(item) activate(parseInt(item.dataset.idx));
                });
            }
            function dismiss(){
                if(!open || !overlay) return;
                overlay.classList.add('pt-cmdk-closing');
                setTimeout(function(){ if(overlay){overlay.remove(); overlay=null;} }, 200);
                open = false;
            }
            function activate(idx){
                var it = items[idx];
                if(!it) return;
                dismiss();
                if(typeof it.action === 'function') it.action();
                else location.href = it.action;
            }
            document.addEventListener('keydown', function(e){
                if((e.metaKey||e.ctrlKey) && e.key==='k'){
                    e.preventDefault();
                    if(open) dismiss(); else show();
                }
                if(!open) return;
                if(e.key==='Escape') dismiss();
                if(e.key==='ArrowDown'){
                    e.preventDefault();
                    activeIdx = (activeIdx+1) % items.length;
                    updateActive();
                }
                if(e.key==='ArrowUp'){
                    e.preventDefault();
                    activeIdx = (activeIdx-1+items.length) % items.length;
                    updateActive();
                }
                if(e.key==='Enter'){
                    e.preventDefault();
                    activate(activeIdx);
                }
            });
            function updateActive(){
                if(!overlay) return;
                var els = overlay.querySelectorAll('.pt-cmdk-item');
                els.forEach(function(el,i){
                    el.classList.toggle('pt-cmdk-active', i===activeIdx);
                });
            }
        })();
        </script>""",
        unsafe_allow_html=True,
    )

    # ── Calm mode secondary stylesheet ──
    if bool(st.session_state.get("calm_mode", False)):
        st.markdown(
            "<style>"
            "body.pt-calm-on * { animation: none !important; }"
            "*, *::before, *::after { transition-duration: 80ms !important; }"
            "#pt-cursor, #pt-cursor-dot, .pt-trail { display:none !important; }"
            ".pt-boot { display:none !important; }"
            "</style>",
            unsafe_allow_html=True,
        )

    # ── JARVIS HUD override layer (always last so cascade order wins) ──
    inject_jarvis_overrides()


def render_section_heading(kicker: str, title: str, body: str) -> None:
    kicker_html = f'<div class="pt-section-kicker">{escape(kicker)}</div>' if kicker else ""
    title_html = f'<div class="pt-section-title">{escape(title)}</div>' if title else ""
    body_html = f'<div class="pt-section-body">{escape(body)}</div>' if body else ""
    st.markdown(
        f"""
        <div class="pt-section-heading">
            {kicker_html}
            {title_html}
            {body_html}
        </div>
        """,
        unsafe_allow_html=True,
    )


def render_app_header() -> None:
    params = st.query_params
    calm_param = params.get("calm")
    if calm_param is not None:
        if calm_param in ("1", "true", "on"):
            st.session_state.calm_mode = True
        elif calm_param in ("0", "false", "off"):
            st.session_state.calm_mode = False
    mode_param = params.get("mode")
    if mode_param in ("Image", "Video", "Audio"):
        st.session_state.media_mode = mode_param
        if mode_param == "Image":
            st.session_state.show_video_gallery = False
        if mode_param == "Video" and not params.get("ws"):
            st.session_state.workspace_page = FRONT_ARTWORK_WORKSPACE
    ws_param = params.get("ws")
    ws_map = {
        "postcard_back": POSTCARD_BACK_WORKSPACE,
        "qr": QR_INTEGRATION_WORKSPACE,
        "png": PNG_CONVERTER_WORKSPACE,
        "front": FRONT_ARTWORK_WORKSPACE,
        "ar": AR_WORKSPACE,
    }
    if ws_param in ws_map:
        st.session_state.workspace_page = ws_map[ws_param]
        st.session_state.show_design_gallery = False

    pt_param = params.get("pt")
    if pt_param in ("Postcard", "Sticker", "Screen print", "3D"):
        st.session_state.product_type = pt_param

    if is_screen_print_product(st.session_state.get("product_type")) or is_3d_product(
        st.session_state.get("product_type")
    ):
        if st.session_state.workspace_page in (
            POSTCARD_BACK_WORKSPACE,
            PNG_CONVERTER_WORKSPACE,
        ):
            st.session_state.workspace_page = FRONT_ARTWORK_WORKSPACE
    elif is_sticker_product(st.session_state.get("product_type")):
        if st.session_state.get("generation_mode") == "From Library":
            st.session_state.generation_mode = "New"
    else:
        if st.session_state.get("generation_mode") in ("From Library", "Redesign"):
            st.session_state.generation_mode = "New"

    mode = st.session_state.media_mode
    img_cls = "pt-nav-active" if mode == "Image" else ""
    vid_cls = "pt-nav-active" if mode == "Video" else ""
    aud_cls = "pt-nav-active" if mode == "Audio" else ""

    ws = st.session_state.get("workspace_page", FRONT_ARTWORK_WORKSPACE)
    ar_cls = "pt-ws-active" if ws == AR_WORKSPACE else ""

    # AR setup lives in the middle of the top bar and is always available —
    # clicking it jumps the user into Image mode so the AR workspace can
    # render. Front artwork is now the implicit default for Image mode and
    # no longer has its own button; Postcard back, QR integration, and PNG
    # converter have all been consolidated into the AR setup flow.
    ws_links = (
        '<div class="pt-topbar-center">'
        f'<a href="?mode=Image&amp;ws=ar" target="_self" class="pt-ws-btn pt-ws-ar-hero {ar_cls}">AR setup</a>'
        '</div>'
    )

    current_pt = st.session_state.get("product_type", "Postcard")
    pc_cls = "pt-pt-active" if current_pt == "Postcard" else ""
    st_cls = "pt-pt-active" if current_pt == "Sticker" else ""
    td_cls = "pt-pt-active" if current_pt == "3D" else ""

    # Preserve the current workspace when switching product type so a user
    # who is on the AR setup page doesn't get bumped back to Front artwork
    # the moment they click Sticker / 3D / Postcard.
    ws_to_param = {
        AR_WORKSPACE: "ar",
        POSTCARD_BACK_WORKSPACE: "postcard_back",
        QR_INTEGRATION_WORKSPACE: "qr",
        PNG_CONVERTER_WORKSPACE: "png",
        FRONT_ARTWORK_WORKSPACE: "front",
    }
    ws_qs = ""
    current_ws_param = ws_to_param.get(ws, "")
    if current_ws_param:
        ws_qs = f"&amp;ws={current_ws_param}"

    pt_bar = (
        '<div class="pt-product-type-bar">'
        f'<a href="?mode={mode}{ws_qs}&amp;pt=Postcard" target="_self" class="pt-pt-btn {pc_cls}">Postcard</a>'
        f'<a href="?mode={mode}{ws_qs}&amp;pt=Sticker" target="_self" class="pt-pt-btn {st_cls}">Sticker</a>'
        f'<a href="?mode={mode}{ws_qs}&amp;pt=3D" target="_self" class="pt-pt-btn {td_cls}">3D</a>'
        '</div>'
    )

    brand_lockup_html = lockup(size=16)

    st.markdown(
        '<div class="pt-topbar">'
        '<div class="pt-topbar-left">'
        f'<a href="?mode=Image" target="_self" class="pt-nav-btn {img_cls}">Image</a>'
        f'<a href="?mode=Video" target="_self" class="pt-nav-btn {vid_cls}">Video</a>'
        f'<a href="?mode=Audio" target="_self" class="pt-nav-btn {aud_cls}">Audio</a>'
        '</div>'
        f'{ws_links}'
        '<div class="pt-topbar-right">'
        f'<a href="?mode={mode or "Image"}" target="_self" class="vz-lockup" '
        f'title="Vizualize — home">{brand_lockup_html}</a>'
        '</div>'
        '</div>'
        f'{pt_bar}',
        unsafe_allow_html=True,
    )


def _run_library_remove(slug: str, title: str) -> None:
    """Remove a published postcard locally + redeploy to Cloudflare.

    Wrapped in ``st.status`` so the user watches each step (manifest
    cleanup → Cloudflare redeploy → QR refresh) and sees exactly where
    things are if a step takes time.  The redeploy is the slow part —
    Cloudflare Pages rebuilds and propagates changes in ~20-60s.
    """
    cf_configured = bool(
        (os.getenv("CLOUDFLARE_ACCOUNT_ID") or "").strip()
        and (os.getenv("CLOUDFLARE_API_TOKEN") or "").strip()
    )
    total_steps = 3 if cf_configured else 2

    try:
        with st.status(
            f"Removing '{title}'…",
            expanded=True,
        ) as status:
            status.update(
                label=f"Step 1/{total_steps} · Unregistering postcard locally…",
            )
            st.write("🗑️ Deleting manifest entry + experience folder…")
            eightwall_publish.remove_experience_from_gallery(slug)
            st.write("🗑️ Removing finalized print-ready TIFFs…")
            st.write("✅ Local gallery updated.")

            if cf_configured:
                status.update(
                    label=(
                        f"Step 2/{total_steps} · Redeploying gallery to Cloudflare…"
                    ),
                )
                st.write(
                    "☁️ Building and uploading the updated gallery to "
                    "Cloudflare (this takes ~20–60 seconds)…"
                )
                public_url = eightwall_publish.deploy_gallery()
                st.write(f"✅ Live at {public_url}")

                status.update(
                    label=(
                        f"Step {total_steps}/{total_steps} · Refreshing gallery QR…"
                    ),
                )
                st.write("🔲 Regenerating gallery QR code…")
                try:
                    eightwall_publish.generate_qr_png(
                        public_url,
                        eightwall_publish.gallery_qr_path(),
                    )
                    st.write("✅ QR code refreshed.")
                except Exception as qr_exc:
                    st.write(f"⚠️ QR generation failed: {qr_exc}")
            else:
                status.update(
                    label=(
                        f"Step {total_steps}/{total_steps} · "
                        "Cloudflare not configured (skipping redeploy)"
                    ),
                )
                st.write(
                    "ℹ️ Add `CLOUDFLARE_ACCOUNT_ID` and `CLOUDFLARE_API_TOKEN` "
                    "to `.env` to push live changes automatically."
                )

            status.update(
                label=f"✅ Removed '{title}' — gallery updated.",
                state="complete",
                expanded=False,
            )
        # Top-right toast so the user gets an unambiguous "done" signal
        # even if Streamlit collapses the status card on the rerun.
        try:
            st.toast(f"🗑️ Removed '{title}'", icon="✅")
        except Exception:
            pass
        # Clear the confirm toggle so it doesn't stay armed on rerender.
        st.session_state.pop(f"library_remove_confirm_{slug}", None)
        # Bump the settle time so the status widget can render its
        # "complete" state before the rerun blows away the dialog —
        # otherwise the user only sees "Removing publish…" and never the
        # ✅ confirmation.
        time.sleep(0.8)
        st.rerun()
    except Exception as exc:
        try:
            status.update(
                label=f"❌ Remove failed: {exc}",
                state="error",
                expanded=True,
            )
        except Exception:
            pass
        st.error(f"Could not remove '{title}': {exc}")


@st.dialog("Library · Published postcards", width="large")
def _render_library_dialog() -> None:
    """Modal dialog listing every published experience, filterable by product line.

    Reads the per-line ``gallery.json`` manifest for the selected line plus each
    slug's finalized print-pair directory so users can preview the baked
    front/back TIFFs/PNGs and jump to the live gallery URL.  Triggered by the
    footer Library pill (``?library=1``).
    """
    # Build line options from LINES config, plus a "Legacy AR" entry for the
    # original combined gallery (line=None).
    line_options: list[tuple[str, str | None]] = [
        (cfg.get("label", key), key) for key, cfg in eightwall_publish.LINES.items()
    ]
    line_options.append(("Legacy AR (combined)", None))

    # Persist the chosen line between reruns
    default_label = st.session_state.get("library_line_label", line_options[0][0])
    if default_label not in [lbl for lbl, _ in line_options]:
        default_label = line_options[0][0]

    selected_label = st.radio(
        "Filter by product line",
        options=[lbl for lbl, _ in line_options],
        index=[lbl for lbl, _ in line_options].index(default_label),
        horizontal=True,
        key="library_line_selector",
        label_visibility="visible",
    )
    st.session_state["library_line_label"] = selected_label
    selected_line = next((ln for lbl, ln in line_options if lbl == selected_label), None)

    manifest = eightwall_publish.load_gallery_manifest(line=selected_line)
    public_url = (
        eightwall_publish.public_url_for(selected_line)
        if selected_line is not None
        else eightwall_publish.gallery_public_url()
    )
    st.markdown("")  # small spacer

    header_cols = st.columns([2, 1], gap="medium")
    with header_cols[0]:
        if public_url:
            st.markdown(f"**Live gallery:** [{public_url}]({public_url})")
            if "pages.dev" in public_url:
                st.caption(
                    "Tip: attach `vizualizeronline.com` in Cloudflare and set "
                    "`AR_PUBLIC_DOMAIN` in `.env` to regenerate every QR."
                )
        else:
            st.info(
                "Gallery not deployed yet. Toggle **Deploy to Cloudflare** in "
                "Step 2 and publish to get a live URL."
            )
        st.caption(
            f"{len(manifest)} postcard(s) registered · "
            f"folder `{eightwall_publish.GALLERY_DIR}`"
        )

    with header_cols[1]:
        qr_path = eightwall_publish.gallery_qr_path()
        if public_url and not qr_path.exists():
            try:
                eightwall_publish.generate_qr_png(public_url, qr_path)
            except Exception:
                pass
        if qr_path.exists():
            st.image(
                load_preview_image(qr_path),
                caption="Gallery QR",
                width="stretch",
            )
            st.download_button(
                "Download QR",
                data=qr_path.read_bytes(),
                file_name="vizualizer-ar-qr.png",
                mime="image/png",
                key="library_dl_gallery_qr",
                width="stretch",
            )

    st.markdown("---")

    if not manifest:
        st.caption(
            "No postcards published yet — finish Step 2 and press Publish."
        )
        return

    # Newest-first: the gallery manifest is append-only, so reversing it
    # surfaces the most-recently-registered entries at the top.  In-place
    # overwrites (same slug) keep their original position — that's the
    # only mild quirk, and matches the user's expectation that "this last
    # publish is at the top" after a fresh Publish.
    sorted_entries = list(reversed(manifest))

    for entry in sorted_entries:
        slug = entry.get("slug", "")
        title = entry.get("title", slug)
        aspect = (entry.get("aspect_w", 1), entry.get("aspect_h", 1))
        has_alpha = entry.get("overlay_has_alpha", False)
        scan_url = f"{public_url.rstrip('/')}/#{slug}" if public_url else ""
        with st.container(border=True):
            head = st.columns([3, 1], gap="medium")
            with head[0]:
                st.markdown(f"**{escape(title)}**")
                st.caption(
                    f"`{slug}` · "
                    f"{aspect[0]:.2f} × {aspect[1]:.2f} · "
                    f"alpha {'yes' if has_alpha else 'no'}"
                )
                if scan_url:
                    st.markdown(
                        f'<a href="{scan_url}" target="_blank" rel="noopener" '
                        f'style="display:inline-flex; align-items:center; gap:6px; '
                        f'padding:3px 10px; margin-top:2px; '
                        f'border-radius:999px; text-decoration:none !important; '
                        f'border: 1px solid rgba(103,232,249,0.35); '
                        f'color: var(--hot) !important; '
                        f'font-family: SFMono-Regular, Menlo, monospace; '
                        f'font-size: 11.5px;">'
                        f'<span aria-hidden="true" style="width:6px; height:6px; '
                        f'border-radius:50%; background: var(--hot); '
                        f'box-shadow: 0 0 6px var(--hot-glow);"></span>'
                        f'Open live</a>',
                        unsafe_allow_html=True,
                    )
            with head[1]:
                # One-click remove.  No more "tick a confirm checkbox first
                # then click the button" — the long redeploy step itself
                # acts as the safeguard (the user will see the deploy
                # running and can close the dialog to abort).  If a stray
                # click is a real concern, Luke can dial in a JS confirm
                # later via st.dialog, but the friction-free flow is the
                # default now.
                if st.button(
                    "🗑️ Remove",
                    key=f"library_remove_{slug}",
                    help=(
                        "Unregister this postcard, wipe its print-ready "
                        "files, and redeploy the gallery to Cloudflare."
                    ),
                    type="primary",
                    width="stretch",
                ):
                    _run_library_remove(slug, title)

            # Postcards write their print-ready front + back into
            # ``Live Products/Postcard Sea Life Line/<slug>/`` via
            # ``save_finalized_pair``.  Stickers (Sea Life / Mountain
            # Life / Timberwolf) skip that step entirely because they
            # have no back side — instead the printable sticker lives
            # at ``AR OUTPUTS/<line>/experiences/<slug>/image-targets/
            # <slug>_original.{tiff,png}`` alongside the AR overlay.
            # The library has to check BOTH spots or the entry shows
            # up with title + Open-Live link but no preview / download,
            # which is exactly what was happening for Timberwolf.
            finalized_dir = eightwall_publish.finalized_pair_dir_for(slug)
            front_tiff = finalized_dir / eightwall_publish.FINALIZED_FRONT_FILENAME
            back_tiff = finalized_dir / eightwall_publish.FINALIZED_BACK_FILENAME

            # Per-line sticker fallback.  Try TIFF first (preferred —
            # postcards / fixed-image-target stickers ship as TIFF);
            # fall back to PNG.  ``_cropped`` and ``_original`` are
            # both common — pick whichever exists.
            if not front_tiff.exists():
                _line_root = eightwall_publish.gallery_root_for(selected_line)
                _exp_targets = (
                    _line_root
                    / eightwall_publish.GALLERY_EXPERIENCES_SUBDIR
                    / slug
                    / eightwall_publish.IMAGE_TARGETS_SUBDIR
                )
                for _stem in (f"{slug}_original", f"{slug}_cropped"):
                    for _ext in (".tiff", ".png"):
                        _cand = _exp_targets / f"{_stem}{_ext}"
                        if _cand.exists():
                            front_tiff = _cand
                            break
                    if front_tiff.exists():
                        break

            def _tiff_to_png_bytes(tiff_path):
                """Convert TIFF on-disk to PNG bytes on the fly for the PNG
                download button.  Cached implicitly via Streamlit's rerun
                loop — small overhead, big convenience."""
                try:
                    from io import BytesIO
                    from PIL import Image
                    img = Image.open(tiff_path)
                    if img.mode not in ("RGB", "RGBA"):
                        img = img.convert("RGBA")
                    buf = BytesIO()
                    img.save(buf, format="PNG", optimize=True)
                    return buf.getvalue()
                except Exception as e:
                    print(f"[library] TIFF→PNG failed for {tiff_path}: {e}")
                    return None

            if front_tiff.exists() or back_tiff.exists():
                pair_cols = st.columns(2, gap="medium")
                with pair_cols[0]:
                    if front_tiff.exists():
                        # Real extension drives the download label + MIME so
                        # a sticker fallback (often PNG) doesn't get served
                        # with a fake "image/tiff" MIME or a misleading "TIFF"
                        # label.  Postcards still resolve to .tiff here, which
                        # keeps the original behaviour intact.
                        _front_ext = front_tiff.suffix.lower().lstrip(".")
                        _front_label = _front_ext.upper() if _front_ext in {"tiff", "png"} else "FILE"
                        _front_mime = (
                            "image/tiff" if _front_ext == "tiff"
                            else "image/png" if _front_ext == "png"
                            else "application/octet-stream"
                        )
                        _front_filename = (
                            f"{slug}_{eightwall_publish.FINALIZED_FRONT_FILENAME}"
                            if _front_ext == "tiff" and front_tiff.name == eightwall_publish.FINALIZED_FRONT_FILENAME
                            else f"{slug}_front{front_tiff.suffix.lower()}"
                        )
                        # Stickers show as "Sticker front"; postcards keep the
                        # original "Finalized front" caption.
                        _is_finalized_pair = front_tiff.name == eightwall_publish.FINALIZED_FRONT_FILENAME
                        st.image(
                            load_preview_image(front_tiff),
                            caption=("Finalized front" if _is_finalized_pair else "Sticker front"),
                            width="stretch",
                        )
                        dl_cols_f = st.columns(2, gap="small")
                        with dl_cols_f[0]:
                            st.download_button(
                                _front_label,
                                data=front_tiff.read_bytes(),
                                file_name=_front_filename,
                                mime=_front_mime,
                                key=f"library_dl_front_tiff_{slug}",
                                width="stretch",
                            )
                        with dl_cols_f[1]:
                            front_png = _tiff_to_png_bytes(front_tiff)
                            if front_png:
                                st.download_button(
                                    "PNG",
                                    data=front_png,
                                    file_name=f"{slug}_front.png",
                                    mime="image/png",
                                    key=f"library_dl_front_png_{slug}",
                                    width="stretch",
                                )
                with pair_cols[1]:
                    if back_tiff.exists():
                        st.image(
                            load_preview_image(back_tiff),
                            caption="Finalized back",
                            width="stretch",
                        )
                        dl_cols_b = st.columns(2, gap="small")
                        with dl_cols_b[0]:
                            st.download_button(
                                "TIFF",
                                data=back_tiff.read_bytes(),
                                file_name=f"{slug}_{eightwall_publish.FINALIZED_BACK_FILENAME}",
                                mime="image/tiff",
                                key=f"library_dl_back_tiff_{slug}",
                                width="stretch",
                            )
                        with dl_cols_b[1]:
                            back_png = _tiff_to_png_bytes(back_tiff)
                            if back_png:
                                st.download_button(
                                    "PNG",
                                    data=back_png,
                                    file_name=f"{slug}_back.png",
                                    mime="image/png",
                                    key=f"library_dl_back_png_{slug}",
                                    width="stretch",
                                )


def render_app_footer() -> None:
    """Sticky-ish footer mirroring the top bar layout.

    Hosts the Brand Lab link and Calm mode toggle that used to live in the
    top bar's right cluster — keeps the header clean and groups the
    app-level utilities at the bottom of the page.
    """
    params = st.query_params
    mode = st.session_state.get("media_mode", "Image")
    ws_param = params.get("ws")
    ws_map_valid = {"postcard_back", "qr", "png", "front", "ar"}

    calm_on = bool(st.session_state.get("calm_mode", False))
    calm_cls = "is-on" if calm_on else ""
    calm_label = "Calm on" if calm_on else "Calm mode"
    calm_target = "0" if calm_on else "1"
    calm_href_params: list[str] = []
    if mode:
        calm_href_params.append(f"mode={mode}")
    if ws_param in ws_map_valid:
        calm_href_params.append(f"ws={ws_param}")
    if st.session_state.get("product_type"):
        calm_href_params.append(f"pt={st.session_state.product_type}")
    calm_href_params.append(f"calm={calm_target}")
    calm_href = "?" + "&amp;".join(calm_href_params)

    brand_lab_href_params: list[str] = []
    if mode:
        brand_lab_href_params.append(f"mode={mode}")
    if ws_param in ws_map_valid:
        brand_lab_href_params.append(f"ws={ws_param}")
    if st.session_state.get("product_type"):
        brand_lab_href_params.append(f"pt={st.session_state.product_type}")
    brand_lab_href_params.append("page=brand-lab")
    brand_lab_href = "?" + "&amp;".join(brand_lab_href_params)

    library_href_params: list[str] = []
    if mode:
        library_href_params.append(f"mode={mode}")
    if ws_param in ws_map_valid:
        library_href_params.append(f"ws={ws_param}")
    if st.session_state.get("product_type"):
        library_href_params.append(f"pt={st.session_state.product_type}")
    library_href_params.append("library=1")
    library_href = "?" + "&amp;".join(library_href_params)

    brand_lockup_html = lockup(size=14)

    st.markdown(
        '<div class="pt-footer">'
        '<div class="pt-footer-left">'
        f'<span class="pt-footer-mark">{brand_lockup_html}</span>'
        '<span class="pt-footer-tag">Vizualize</span>'
        '</div>'
        '<div class="pt-footer-center"></div>'
        '<div class="pt-footer-right">'
        f'<a href="{library_href}" target="_self" class="pt-library-pill" '
        f'title="Library — every published postcard">Library</a>'
        f'<a href="{brand_lab_href}" target="_self" class="pt-brand-pill" '
        f'title="Brand Lab — preview all Vizualize marks">Brand</a>'
        f'<a href="{calm_href}" target="_self" class="pt-calm-pill {calm_cls}" '
        f'title="Toggle ambient motion">{calm_label}</a>'
        '</div>'
        '</div>',
        unsafe_allow_html=True,
    )


def render_video_workspace_coming_soon() -> None:
    st.markdown(
        """
        <div class="pt-video-soon">
            <div>
                <div class="pt-video-title">Video coming soon</div>
                <div class="pt-video-body">
                    This side is reserved for the animation workflow. The image production system
                    stays fully available from the Image tab.
                </div>
            </div>
        </div>
        """,
        unsafe_allow_html=True,
    )


@st.cache_data(ttl=120, show_spinner=False)
def _label_from_chosen_filename(name: str) -> str:
    """Turn '062_postcard_scuba_reef_keys_v2.tiff' into 'Scuba Reef Keys V2'."""
    stem = Path(name).stem
    # Strip leading number prefix (e.g. "062_")
    parts = stem.split("_", 1)
    if len(parts) == 2 and parts[0].isdigit():
        stem = parts[1]
    # Drop generic "postcard_" / "sticker_" prefix if present.
    for prefix in ("postcard_", "sticker_", "screen_print_"):
        if stem.lower().startswith(prefix):
            stem = stem[len(prefix):]
            break
    return stem.replace("_", " ").title()


def build_video_source_items() -> list[dict[str, Any]]:
    """Return source items exclusively from the 'ALL CHOSEN DESIGNS' folder.

    Files are sorted by their leading numeric prefix so they appear in the
    same order as in Finder.  Supported formats: TIFF, PNG, JPEG.
    """
    items: list[dict[str, Any]] = []
    if not ALL_CHOSEN_DESIGNS_DIR.is_dir():
        return items

    supported = {".tiff", ".tif", ".png", ".jpg", ".jpeg"}
    files = sorted(
        (f for f in ALL_CHOSEN_DESIGNS_DIR.iterdir() if f.suffix.lower() in supported),
        key=lambda f: f.name.lower(),
    )

    for f in files:
        source_path = str(f.resolve())
        label = _label_from_chosen_filename(f.name)
        # Extract leading number for postcard_code (e.g. "062").
        prefix = f.stem.split("_")[0]
        postcard_code = prefix if prefix.isdigit() else sanitize_filename_base(f.stem)
        items.append(
            {
                "id": f"chosen_design:{source_path}",
                "kind": "chosen_design",
                "label": label,
                "source_path": source_path,
                "folder_name": ALL_CHOSEN_DESIGNS_DIR.name,
                "folder_path": str(ALL_CHOSEN_DESIGNS_DIR),
                "metadata_path": "",
                "postcard_code": postcard_code,
                "title": label,
                "display_prompt_summary": label,
                "video_source_group": "All Chosen Designs",
            }
        )
    return items


@st.cache_data(ttl=120, show_spinner=False)
def load_all_video_runs() -> list[dict[str, Any]]:
    """Scan every video output directory for ``*_metadata.json`` files and
    return the parsed metadata records, newest first.

    Each record corresponds to one AR animation/video run.  We include runs
    across Postcard, Sticker, and Screen print product surfaces.
    """
    roots: list[Path] = []
    scan_roots = (
            OUTPUTS_VIDEO_DIR,
            OUTPUTS_VIDEO_STICKER_DIR,
            OUTPUTS_VIDEO_SCREEN_PRINT_DIR,
        LEGACY_OUTPUTS_VIDEO_DIR,
    )
    for root in scan_roots:
        if root is None:
            continue
        try:
            if root.exists():
                roots.append(root)
        except OSError:
            continue

    runs: list[dict[str, Any]] = []
    seen_paths: set[str] = set()

    for root in roots:
        for meta_path in root.rglob("*_metadata.json"):
            try:
                if not meta_path.is_file():
                    continue
            except OSError:
                continue
            resolved = str(meta_path.resolve())
            if resolved in seen_paths:
                continue
            seen_paths.add(resolved)
            try:
                payload = json.loads(meta_path.read_text(encoding="utf-8"))
            except (OSError, json.JSONDecodeError):
                continue
            if not isinstance(payload, dict):
                continue
            surface = str(payload.get("design_surface", "")).strip().lower()
            if surface and not surface.startswith("video"):
                continue
            # Keep surface-less entries only if they at least expose a video
            # output path — avoids pulling in unrelated metadata files.
            if not surface:
                outputs = payload.get("output_paths") or []
                if not (isinstance(outputs, list) and any(
                    str(p).lower().endswith((".mp4", ".mov", ".webm")) for p in outputs
                )):
                    continue
            payload.setdefault("metadata_path", resolved)
            runs.append(payload)

    def _sort_key(entry: dict[str, Any]) -> str:
        return str(entry.get("timestamp") or entry.get("generation_folder_name") or "")

    runs.sort(key=_sort_key, reverse=True)
    return runs


def get_selected_video_run(runs: list[dict[str, Any]]) -> dict[str, Any] | None:
    """Return the run currently selected in the video workspace (for the
    edit / extend panel), or ``None`` if nothing is selected.
    """
    target = str(st.session_state.get("video_selected_animation_metadata_path", "") or "").strip()
    if not target:
        return None
    target_norm = str(Path(target).resolve()) if target else ""
    for run in runs:
        meta_path = str(run.get("metadata_path", "") or "")
        if not meta_path:
            continue
        try:
            meta_resolved = str(Path(meta_path).resolve())
        except OSError:
            meta_resolved = meta_path
        if meta_resolved == target_norm or meta_path == target:
            return run
    return None


# ── Universal live-progress card ─────────────────────────────────────────
# Any background job surfaced via ``background_tasks`` renders through
# ``render_loading_card``. It shows elapsed time, the latest status
# message, a progress bar, a stuck-detection warning, and a reset button
# so the user can always escape a runaway job. Keep this widget generic;
# wrap it with `@st.fragment(run_every=...)` for auto-refresh.

_STUCK_WARNING_AFTER_SECS = 75   # no status update for this long → warn
_STUCK_ERROR_AFTER_SECS = 180    # no status update this long → offer reset


def _format_elapsed(seconds: float) -> str:
    seconds = int(max(0.0, seconds))
    mins, secs = divmod(seconds, 60)
    if mins >= 60:
        hrs, mins = divmod(mins, 60)
        return f"{hrs}h {mins:02d}m {secs:02d}s"
    return f"{mins:02d}:{secs:02d}"


# ── Cool loading overlay ─────────────────────────────────────────────────
# A visually striking, CSS-animated card used wherever the app is busy
# generating, rendering, publishing, or uploading. Self-contained HTML +
# CSS so the animation stays alive even while the Python main thread is
# blocked on a synchronous API call.

_COOL_LOADING_KIND_ICONS: dict[str, str] = {
    "image":     "🎨",
    "video":     "🎬",
    "animation": "✨",
    "slogan":    "💬",
    "render":    "🖼️",
    "publish":   "🚀",
    "upload":    "☁️",
    "prompt":    "💭",
    "audio":     "🎧",
    "generic":   "⏳",
}

_COOL_LOADING_CSS = """
<style>
@keyframes cool-backdrop-in {
  from { opacity: 0; }
  to   { opacity: 1; }
}
@keyframes cool-card-in {
  from { transform: translateY(14px) scale(0.94); opacity: 0; }
  to   { transform: translateY(0) scale(1);      opacity: 1; }
}
@keyframes cool-border-spin {
  0%   { background-position:   0% 50%; }
  100% { background-position: 300% 50%; }
}
@keyframes cool-icon-pulse {
  0%, 100% { transform: scale(1)    rotate(0); }
  50%      { transform: scale(1.12) rotate(-3deg); }
}
@keyframes cool-shimmer {
  0%   { transform: translateX(-100%); }
  100% { transform: translateX(100%); }
}
@keyframes cool-indeterminate-slide {
  0%   { margin-left: -40%; }
  100% { margin-left: 100%; }
}
@keyframes cool-dot-bounce {
  0%, 80%, 100% { transform: translateY(0);    opacity: 0.4; }
  40%           { transform: translateY(-5px); opacity: 1; }
}

.cool-loading-backdrop {
  position: fixed;
  inset: 0;
  background: radial-gradient(ellipse at center, rgba(10,10,22,0.82) 0%, rgba(4,4,10,0.92) 100%);
  -webkit-backdrop-filter: blur(14px);
          backdrop-filter: blur(14px);
  z-index: 99999;
  display: flex;
  align-items: center;
  justify-content: center;
  animation: cool-backdrop-in 0.24s ease-out;
  pointer-events: auto;
}
.cool-loading-card {
  position: relative;
  min-width: 360px;
  max-width: 540px;
  padding: 36px 40px 30px 40px;
  border-radius: 22px;
  background: linear-gradient(135deg, rgba(22,22,34,0.96), rgba(38,38,60,0.98));
  box-shadow: 0 24px 70px rgba(0,0,0,0.6), inset 0 0 0 1px rgba(255,255,255,0.06);
  color: #fff;
  overflow: hidden;
  text-align: center;
  animation: cool-card-in 0.34s cubic-bezier(.2,.9,.3,1.1);
  font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif;
}
.cool-loading-card.cool-inline {
  min-width: 0;
  max-width: none;
  width: 100%;
  box-shadow: 0 10px 36px rgba(0,0,0,0.28), inset 0 0 0 1px rgba(255,255,255,0.05);
  text-align: left;
}
.cool-loading-card::before {
  content: '';
  position: absolute;
  inset: -1px;
  border-radius: 23px;
  padding: 1.5px;
  background: var(--cool-accent, linear-gradient(135deg,#7c5cff,#ff6ec4,#7c5cff));
  background-size: 300% 300%;
  -webkit-mask: linear-gradient(#000 0 0) content-box, linear-gradient(#000 0 0);
  -webkit-mask-composite: xor;
          mask-composite: exclude;
  opacity: 0.9;
  pointer-events: none;
  animation: cool-border-spin 3.2s linear infinite;
}
.cool-loading-card::after {
  content: '';
  position: absolute;
  top: -40%;
  left: -20%;
  width: 140%;
  height: 80%;
  background: radial-gradient(ellipse at center, var(--cool-glow, rgba(124,92,255,0.22)) 0%, transparent 60%);
  pointer-events: none;
  filter: blur(22px);
  opacity: 0.7;
}
.cool-loading-icon {
  font-size: 48px;
  line-height: 1;
  display: inline-block;
  animation: cool-icon-pulse 1.6s ease-in-out infinite;
  filter: drop-shadow(0 6px 22px var(--cool-glow, rgba(124,92,255,0.55)));
  position: relative;
  z-index: 1;
}
.cool-loading-card.cool-inline .cool-loading-icon { font-size: 30px; }
.cool-loading-title {
  font-size: 1.22rem;
  font-weight: 700;
  margin-top: 14px;
  letter-spacing: -0.01em;
  position: relative;
  z-index: 1;
}
.cool-loading-card.cool-inline .cool-loading-title { font-size: 1.02rem; margin-top: 4px; }
.cool-loading-message {
  margin-top: 6px;
  opacity: 0.78;
  font-size: 0.94rem;
  font-weight: 500;
  position: relative;
  z-index: 1;
}
.cool-loading-bar {
  margin-top: 20px;
  height: 6px;
  border-radius: 999px;
  background: rgba(255,255,255,0.08);
  overflow: hidden;
  position: relative;
  z-index: 1;
}
.cool-loading-bar-fill {
  height: 100%;
  width: var(--cool-progress, 100%);
  background: var(--cool-accent, linear-gradient(90deg,#7c5cff,#ff6ec4));
  border-radius: 999px;
  position: relative;
  transition: width 0.4s ease;
}
.cool-loading-bar-fill::after {
  content: '';
  position: absolute;
  inset: 0;
  background: linear-gradient(90deg, transparent 0%, rgba(255,255,255,0.55) 50%, transparent 100%);
  animation: cool-shimmer 1.4s linear infinite;
}
.cool-loading-bar.cool-indeterminate .cool-loading-bar-fill {
  width: 38%;
  animation: cool-indeterminate-slide 1.6s cubic-bezier(.4,0,.6,1) infinite;
}
.cool-loading-meta {
  margin-top: 14px;
  font-size: 0.82rem;
  opacity: 0.62;
  font-variant-numeric: tabular-nums;
  position: relative;
  z-index: 1;
}
.cool-loading-dots {
  margin-top: 14px;
  display: inline-flex;
  gap: 6px;
  position: relative;
  z-index: 1;
}
.cool-loading-dots span {
  width: 7px; height: 7px;
  border-radius: 50%;
  background: var(--cool-accent, linear-gradient(135deg,#7c5cff,#ff6ec4));
  animation: cool-dot-bounce 1.2s ease-in-out infinite;
}
.cool-loading-dots span:nth-child(2) { animation-delay: 0.15s; }
.cool-loading-dots span:nth-child(3) { animation-delay: 0.30s; }

.cool-loading-card.kind-image    { --cool-accent: linear-gradient(135deg,#b06cff,#ff5cbf,#b06cff); --cool-glow: rgba(176,108,255,0.55); }
.cool-loading-card.kind-video    { --cool-accent: linear-gradient(135deg,#2ecbff,#5c7dff,#2ecbff); --cool-glow: rgba(46,203,255,0.55); }
.cool-loading-card.kind-animation{ --cool-accent: linear-gradient(135deg,#ff76dc,#9b5cff,#ff76dc); --cool-glow: rgba(255,118,220,0.55); }
.cool-loading-card.kind-slogan   { --cool-accent: linear-gradient(135deg,#ffb347,#ff6f61,#ffb347); --cool-glow: rgba(255,179,71,0.55); }
.cool-loading-card.kind-render   { --cool-accent: linear-gradient(135deg,#3ee8a0,#2ecbff,#3ee8a0); --cool-glow: rgba(62,232,160,0.55); }
.cool-loading-card.kind-publish  { --cool-accent: linear-gradient(135deg,#5c7dff,#00c6ff,#5c7dff); --cool-glow: rgba(92,125,255,0.55); }
.cool-loading-card.kind-upload   { --cool-accent: linear-gradient(135deg,#00d4c8,#5c7dff,#00d4c8); --cool-glow: rgba(0,212,200,0.55); }
.cool-loading-card.kind-prompt   { --cool-accent: linear-gradient(135deg,#ffd86b,#ff8c3b,#ffd86b); --cool-glow: rgba(255,216,107,0.55); }
.cool-loading-card.kind-audio    { --cool-accent: linear-gradient(135deg,#9effb0,#3ecbff,#9effb0); --cool-glow: rgba(158,255,176,0.55); }
.cool-loading-card.kind-generic  { --cool-accent: linear-gradient(135deg,#8e9bff,#5c7dff,#8e9bff); --cool-glow: rgba(142,155,255,0.55); }
</style>
"""


def _cool_loading_card_html(
    *,
    kind: str = "generic",
    title: str,
    message: str = "",
    progress: float | None = None,
    meta: str = "",
    overlay: bool = True,
    include_css: bool = True,
) -> str:
    """Build the HTML string for a cool-loading card.

    ``progress`` is a float in [0, 1] for a determinate bar, or ``None`` for
    an indeterminate slider. ``overlay=True`` wraps the card in a fullscreen
    backdrop; ``overlay=False`` renders inline (used by ``render_loading_card``).
    """
    kind_key = kind if kind in _COOL_LOADING_KIND_ICONS else "generic"
    icon = _COOL_LOADING_KIND_ICONS[kind_key]
    title_html = escape(title or "Working…")
    message_html = escape(message or "")
    meta_html = escape(meta or "")

    if progress is None:
        bar_cls = "cool-loading-bar cool-indeterminate"
        bar_style_attr = ""
    else:
        pct = max(0.0, min(1.0, float(progress))) * 100.0
        bar_cls = "cool-loading-bar"
        bar_style_attr = f' style="--cool-progress: {pct:.1f}%;"'

    msg_block = (
        f'<div class="cool-loading-message">{message_html}</div>'
        if message_html
        else ""
    )
    meta_block = (
        f'<div class="cool-loading-meta">{meta_html}</div>'
        if meta_html
        else ""
    )
    card_cls = f"cool-loading-card kind-{kind_key}"
    if not overlay:
        card_cls += " cool-inline"

    card = (
        f'<div class="{card_cls}">'
        f'<div class="cool-loading-icon">{icon}</div>'
        f'<div class="cool-loading-title">{title_html}</div>'
        f'{msg_block}'
        f'<div class="{bar_cls}"{bar_style_attr}><div class="cool-loading-bar-fill"></div></div>'
        f'{meta_block}'
        f'</div>'
    )

    body = (
        f'<div class="cool-loading-backdrop">{card}</div>' if overlay else card
    )
    return (_COOL_LOADING_CSS + body) if include_css else body


@contextmanager
def cool_loading(
    label: str,
    kind: str = "generic",
    *,
    message: str = "",
) -> Iterator[None]:
    """Drop-in replacement for ``with st.spinner(label):`` that renders a
    full-screen, CSS-animated loading overlay. Purely cosmetic — no
    threading, no scheduling, no workflow change.
    """
    placeholder = st.empty()
    try:
        placeholder.markdown(
            _cool_loading_card_html(
                kind=kind,
                title=label,
                message=message,
                progress=None,
                overlay=True,
            ),
            unsafe_allow_html=True,
        )
        yield
    finally:
        try:
            placeholder.empty()
        except Exception:
            pass


def _kind_for_loading_title(title: str) -> str:
    """Heuristic: pick an overlay ``kind`` from a job title string."""
    t = (title or "").lower()
    if "batch" in t or "preset" in t:
        return "image"
    if "animation" in t or "ar animation" in t:
        return "animation"
    if "video" in t:
        return "video"
    if "slogan" in t:
        return "slogan"
    if "publish" in t or "deploy" in t or "cloudflare" in t:
        return "publish"
    if "upload" in t:
        return "upload"
    if "prompt" in t or "transcrib" in t:
        return "prompt"
    if "render" in t or "finalize" in t or "finaliz" in t or "compose" in t:
        return "render"
    if "audio" in t or "mux" in t or "speech" in t or "music" in t or "mix" in t:
        return "audio"
    return "generic"


def render_loading_card(
    session_id: str,
    task: dict[str, Any],
    *,
    title: str = "Working…",
    reset_key_suffix: str = "",
) -> None:
    """Render a full-width 'now loading' card for a running background task.

    Shows: title, provider + expected-duration subtitle (if the task
    carries ``provider_label`` + ``expected_seconds``), elapsed timer,
    latest status message, calibrated progress bar, stuck warning if
    the worker has gone silent, and a Reset button. Safe to call on
    any re-run; it only reads state.

    The provider subtitle + ETA are the fix for "feels broken while
    the job is actually rendering" — before this, a 3-minute Grok
    job showed the same opaque message for 180 s with no sense of
    scale, and users assumed the tool was frozen.  Now the card shows
    "Grok · typically ~3 min" up top, so even without a second of
    script work the user knows the wait is expected.
    """
    import time as _t

    started = float(task.get("started_at") or _t.time())
    last_update = float(task.get("last_update_at") or started)
    now = _t.time()
    elapsed = now - started
    silent_for = now - last_update

    progress_val = max(0.0, min(1.0, float(task.get("progress", 0.0))))
    message = str(task.get("message") or "Starting…")
    cancel_requested = bool(task.get("cancel_requested", False))
    provider_label = str(task.get("provider_label") or "")
    job_label = str(task.get("job_label") or "")
    expected_seconds = int(task.get("expected_seconds") or 0)

    elapsed_str = _format_elapsed(elapsed)
    meta_bits = [f"Elapsed {elapsed_str}"]
    if expected_seconds > 0:
        # Human-rounded ETA: "~3 min", "~90 s", "~5 min".
        if expected_seconds >= 120:
            eta_txt = f"~{round(expected_seconds / 60)} min typical"
        elif expected_seconds >= 60:
            eta_txt = "~1-2 min typical"
        else:
            eta_txt = f"~{expected_seconds} s typical"
        meta_bits.append(eta_txt)
    if cancel_requested:
        meta_bits.append("cancel requested")
    meta_text = " · ".join(meta_bits)

    subtitle_bits: list[str] = []
    if provider_label:
        subtitle_bits.append(provider_label)
    if job_label:
        subtitle_bits.append(job_label)
    subtitle = " · ".join(subtitle_bits)
    # Fold the subtitle into the displayed message so it's always
    # visible — the cool-loading-card template only has title + message
    # + meta slots, and adding a dedicated slot would balloon the
    # template.  This keeps one source of truth for the layout.
    if subtitle:
        message = f"{subtitle} — {message}"

    with st.container(border=True):
        st.markdown(
            _cool_loading_card_html(
                kind=_kind_for_loading_title(title),
                title=title,
                message=message,
                progress=progress_val,
                meta=meta_text,
                overlay=False,
            ),
            unsafe_allow_html=True,
        )

        reset_cols = st.columns([4, 1.2], gap="small")
        with reset_cols[1]:
            if st.button(
                "Reset",
                key=f"loading_reset_{session_id}_{reset_key_suffix}",
                help="Force-clear this job. Use if the button stays stuck.",
                width="stretch",
            ):
                request_cancel(session_id)
                clear_task(session_id)
                st.rerun()

        if silent_for >= _STUCK_ERROR_AFTER_SECS:
            st.error(
                f"No progress updates for {int(silent_for)}s — the worker may "
                "be stuck. Click **Reset** to cancel, check your API key + "
                "internet, then try again."
            )
        elif silent_for >= _STUCK_WARNING_AFTER_SECS:
            st.warning(
                f"Still working… no new status message for {int(silent_for)}s. "
                "Video providers sometimes pause for up to ~2 minutes while the "
                "job is queued server-side; if it keeps silent past ~3 minutes, "
                "click **Reset** and try again."
            )
        else:
            st.caption(
                "You can keep using the app in another tab — this will "
                "auto-refresh every 2 seconds and update when done."
            )


@st.fragment(run_every=2)
def _video_generation_monitor() -> None:
    """Auto-refreshing fragment that polls background video generation status."""
    try:
        sid = _get_session_id()
        task = get_task_status(sid)
        if task is None:
            return
        if task["status"] == "running":
            render_loading_card(
                sid,
                task,
                title="Generating AR animation",
                reset_key_suffix="video",
            )
        elif task["status"] == "completed":
            # Always clear the task even if updating UI throws (e.g. video
            # element) — otherwise ``completed`` lingers and confuses the next run.
            try:
                result = task.get("result")
                if result:
                    st.session_state.latest_video_run = result
                    st.session_state.status_message = "AR animation saved."
                    st.session_state.status_level = "success"
                    # Pre-populate the plane editor with scale values computed
                    # during generation (correct for the square canvas).
                    _ot = result.get("overlay_transform_computed") or {}
                    for _k, _v in _ot.items():
                        st.session_state[f"ar_overlay_{_k}"] = float(_v)
                    vid_path = result.get("video_path", "")
                    if vid_path and Path(vid_path).exists():
                        st.video(vid_path)
            finally:
                clear_task(sid)
            st.rerun()
        elif task["status"] == "failed":
            err = task.get("error") or "Unknown failure."
            st.error(f"Video generation failed: {err}")
            tb_text = task.get("error_traceback")
            if tb_text:
                with st.expander("Show technical details", expanded=False):
                    st.code(tb_text, language="text")
            if st.button("Dismiss", key=f"video_fail_dismiss_{sid}"):
                clear_task(sid)
                st.rerun()
    except Exception as exc:
        st.warning(f"Could not update generation status: {exc}")


@st.fragment(run_every=2)
def _preset_batch_monitor() -> None:
    """Live status display for the multi-preset batch generation job."""
    try:
        sid = _preset_batch_session_id()
        task = get_task_status(sid)
        if task is None:
            return

        if task["status"] == "running":
            total = max(1, int(st.session_state.get("preset_batch_total", 1)))
            done_from_message = 0
            msg = task["message"] or "Generating..."
            # Messages look like "Generating 2/5 · Label..." – pull current index for a sharper bar.
            try:
                if "/" in msg and msg.startswith("Generating"):
                    token = msg.split(" ", 1)[1].split("·", 1)[0].strip()
                    current, total_msg = token.split("/", 1)
                    done_from_message = max(0, int(current) - 1)
                    total = max(total, int(total_msg))
            except Exception:
                pass
            # Synthesize a per-batch progress value on top of the time-based
            # progress so the shared card's bar advances step-by-step.
            step_progress = max(0.05, min(0.98, done_from_message / total))
            task = {**task, "progress": max(step_progress, float(task.get("progress", 0.05)))}
            render_loading_card(
                sid,
                task,
                title=f"Batch generation · {done_from_message}/{total}",
                reset_key_suffix="preset_batch",
            )
        elif task["status"] == "completed":
            result = task["result"] or {}
            st.session_state.preset_batch_last_result = result
            clear_task(sid)
            st.session_state.pop("preset_batch_total", None)
            st.rerun()
        elif task["status"] == "failed":
            err = task.get("error") or "Batch failed."
            st.error(f"Batch generation failed: {err}")
            tb_text = task.get("error_traceback")
            if tb_text:
                with st.expander("Show technical details", expanded=False):
                    st.code(tb_text, language="text")
            clear_task(sid)
            st.session_state.pop("preset_batch_total", None)
    except Exception as exc:
        st.warning(f"Could not update batch status: {exc}")


def _render_preset_batch_block(api_key: str) -> None:
    """Multi-preset batch UI shown under the main "New design" Generate button.

    Lets the user queue up to ``PRESET_BATCH_MAX`` prompt presets; the batch
    runs in a background thread at top quality and auto-publishes each design
    into the library as soon as it finishes.
    """
    sid = _preset_batch_session_id()
    is_batch_running = is_running(sid)

    with st.container(border=True):
        st.markdown('<div class="pt-rail-title">⚡ Multi-preset batch</div>', unsafe_allow_html=True)
        st.caption(
            f"Queue up to {PRESET_BATCH_MAX} prompt presets and let them all generate "
            "at maximum quality in one run. Each finished design lands in your library "
            "automatically — no need to sit and watch."
        )

        available_presets = [
            name for name in get_prompt_preset_names() if name != DEFAULT_PROMPT_PRESET
        ]

        selected = st.multiselect(
            "Prompt presets to generate",
            options=available_presets,
            key="preset_batch_selection",
            max_selections=PRESET_BATCH_MAX,
            disabled=is_batch_running,
            placeholder=f"Pick up to {PRESET_BATCH_MAX} presets…",
        )

        button_cols = st.columns([2, 1], gap="medium")
        queue_clicked = button_cols[0].button(
            f"Queue batch ({len(selected)}/{PRESET_BATCH_MAX})",
            key="preset_batch_queue_btn",
            type="primary",
            width="stretch",
            disabled=is_batch_running or not selected,
        )
        if button_cols[1].button(
            "Reset",
            key="preset_batch_reset_btn",
            width="stretch",
            disabled=is_batch_running,
        ):
            st.session_state.pop("preset_batch_selection", None)
            st.rerun()

        if queue_clicked:
            try:
                if not api_key:
                    raise RuntimeError(
                        "OPENAI_API_KEY is missing. Add it to your environment and try again."
                    )
                if not selected:
                    raise RuntimeError("Pick at least one preset before queuing the batch.")

                product_type = _session_product_type()
                st.session_state.preset_batch_total = len(selected)
                st.session_state.pop("preset_batch_last_result", None)
                start_video_generation(
                    session_id=sid,
                    target_fn=run_preset_batch_generation,
                    kwargs=dict(
                        api_key=api_key,
                        preset_names=list(selected),
                        product_type=product_type,
                        session_id=sid,
                    ),
                    # Preset batch = N sequential OpenAI image jobs at
                    # ~30–45 s each; 35 s × N overshoots median.
                    expected_seconds=max(60, 35 * len(selected)),
                    provider_label="OpenAI (image batch)",
                    job_label=f"{len(selected)} preset(s)",
                )
                st.success(
                    f"Queued {len(selected)} preset(s). Generation is running in the background."
                )
                st.rerun()
            except Exception as exc:
                st.error(f"Could not start batch: {exc}")

        if is_running(sid):
            _preset_batch_monitor()
        elif "preset_batch_last_result" in st.session_state:
            _render_preset_batch_summary(st.session_state.preset_batch_last_result)


def _render_preset_batch_summary(result: dict[str, Any]) -> None:
    """Render the grid of completed batch results with inline previews."""
    success_count = int(result.get("success_count", 0))
    error_count = int(result.get("error_count", 0))
    total = int(result.get("total", 0))

    header_cols = st.columns([3, 1], gap="medium")
    header_cols[0].success(
        f"Batch finished · {success_count}/{total} design(s) saved to your library."
    )
    if header_cols[1].button("Clear batch result", key="preset_batch_clear_result"):
        st.session_state.pop("preset_batch_last_result", None)
        st.rerun()

    results: list[dict[str, Any]] = list(result.get("results", []))
    if results:
        preview_cols = st.columns(min(len(results), 3), gap="medium")
        for idx, item in enumerate(results):
            col = preview_cols[idx % len(preview_cols)]
            with col:
                preview_path = item.get("final_path") or item.get("source_path")
                if preview_path and Path(preview_path).exists():
                    try:
                        st.image(preview_path, use_container_width=True)
                    except Exception:
                        st.caption("(preview unavailable)")
                st.caption(f"**{item.get('short_label', item.get('preset_name', ''))}**")
                st.caption(f"`{item.get('folder_name', '')}`")

    errors: list[dict[str, str]] = list(result.get("errors", []))
    if errors:
        with st.expander(f"⚠️ {error_count} preset(s) failed", expanded=False):
            for err in errors:
                st.error(f"**{err.get('preset_name', '?')}** — {err.get('error', 'unknown error')}")


def render_video_workspace(
    api_key: str,
    gemini_api_key: str,
    xai_api_key: str = "",
    kling_access_key: str = "",
    kling_secret_key: str = "",
    fal_key: str = "",
    elevenlabs_api_key: str = "",
) -> None:
    video_sources = build_video_source_items()
    all_video_runs = load_all_video_runs()
    video_runs = all_video_runs
    _product_type = st.session_state.get("product_type", "Postcard")
    _vid_out = video_output_dir_for_product(_product_type)
    if _product_type == "Postcard":
        st.session_state.video_asset_type = "Postcard"
    elif _product_type == "Sticker":
        st.session_state.video_asset_type = "Sticker"
    elif is_3d_product(_product_type):
        st.session_state.video_asset_type = "3D"
    elif is_screen_print_product(_product_type):
        st.session_state.video_asset_type = "Screen print"
    else:
        st.session_state.video_asset_type = "Postcard"
    if st.session_state.get("video_asset_type") not in {"Postcard", "Sticker", "Screen print", "3D"}:
        st.session_state.video_asset_type = "Postcard"
    model_details = get_video_model_by_label(st.session_state.video_model_label)
    video_size_options = get_video_size_options_for_model(model_details)
    if st.session_state.video_output_size not in video_size_options:
        st.session_state.video_output_size = video_size_options[0]
    resolution_options = get_video_resolution_options_for_model(model_details)
    if st.session_state.video_resolution not in resolution_options:
        st.session_state.video_resolution = resolution_options[0]
    resolved_output_size = resolve_video_output_size(model_details, st.session_state.video_resolution)
    st.session_state.video_output_size = resolved_output_size
    chroma_hex = CHROMA_KEY_OPTIONS[st.session_state.video_chroma_key_color]
    source_lookup = {item["id"]: item for item in video_sources}

    selected_source: dict[str, Any] | None = None
    stage_preview: Image.Image | None = None
    composed_prompt = ""
    source_label = "selected source"

    video_layout = st.columns([1.08, 2.36, 0.72], gap="large")

    # ── LEFT COLUMN: setup + source + prompt + generate ─────────────────────
    with video_layout[0]:
        with st.container(border=True):
            st.markdown('<div class="pt-rail-title">Animation setup</div>', unsafe_allow_html=True)
            st.selectbox(
                "Model",
                options=get_video_model_labels(),
                key="video_model_label",
            )
            model_details = get_video_model_by_label(st.session_state.video_model_label)
            video_size_options = get_video_size_options_for_model(model_details)
            if st.session_state.video_output_size not in video_size_options:
                st.session_state.video_output_size = video_size_options[0]
            resolution_options = get_video_resolution_options_for_model(model_details)
            if st.session_state.video_resolution not in resolution_options:
                st.session_state.video_resolution = resolution_options[0]
            resolved_output_size = resolve_video_output_size(model_details, st.session_state.video_resolution)
            st.session_state.video_output_size = resolved_output_size
            duration_options = get_video_duration_options_for_model(model_details)
            prev_duration = int(st.session_state.video_duration_seconds)
            prev_model_label = st.session_state.get("video_model_label_prev", "")
            current_model_label = st.session_state.video_model_label
            model_changed = bool(prev_model_label) and prev_model_label != current_model_label
            st.session_state.video_model_label_prev = current_model_label

            # Per-provider default duration on model change.  User
            # explicitly preferred MAX duration (15 s for Grok): they
            # only generate 15-s animations and relied on the longer
            # default for their normal workflow.  A prior attempt at
            # snapping to MIN for "fast iteration" was reverted at
            # user's explicit request — do NOT re-introduce without
            # their go-ahead.  See brain/decisions.md.
            if model_changed:
                st.session_state.video_duration_seconds = max(duration_options)
                # On model switch, reset resolution to the first (fastest) option
                # for that model.  For Grok this snaps to 480p (the faster default
                # per xAI docs) regardless of what was previously selected.
                st.session_state.video_resolution = resolution_options[0]
            elif prev_duration not in duration_options:
                st.session_state.video_duration_seconds = max(duration_options)
            _duration_help = (
                "Grok Video supports up to 15 s. Render time scales ~linearly with duration: "
                "4 s ≈ 20–30 s render at 480p, ~60–90 s at 720p."
                if model_details.get("provider") == "xAI"
                else "Render time scales with duration — shorter clips come back noticeably faster."
            )
            st.selectbox(
                "Duration (seconds)",
                options=duration_options,
                key="video_duration_seconds",
                help=_duration_help,
            )
            st.selectbox("Motion", options=VIDEO_MOTION_OPTIONS, key="video_motion_intensity")
            st.markdown('<hr class="pt-rail-divider">', unsafe_allow_html=True)
            st.selectbox(
                "Chroma key color",
                options=list(CHROMA_KEY_OPTIONS.keys()),
                key="video_chroma_key_color",
            )
            st.selectbox("Resolution", options=resolution_options, key="video_resolution")
            st.caption(f"Output stage size: `{st.session_state.video_output_size}`")
            st.toggle("Loop mode", key="video_loop_mode")
            st.toggle("AR safe framing", key="video_ar_safe_framing")
            st.toggle("Intense AR animation", key="video_intense_ar_animation")
            st.toggle("Interactive breakout mode", key="video_interactive_breakout")
            if st.session_state.video_interactive_breakout:
                st.caption(
                    "Subject pops out of the artwork in a cool interactive "
                    "experience. Best with Grok, 15s, High motion."
                )
            if not model_details["enabled"]:
                st.warning(
                    "This provider is visible in the tool, but generation wiring is not enabled for it yet."
                )
            elif model_details["provider"] == "Google" and not gemini_api_key:
                st.warning("GEMINI_API_KEY is missing.")
            elif model_details["provider"] == "OpenAI" and not api_key:
                st.warning("OPENAI_API_KEY is missing.")
            elif model_details["provider"] == "xAI" and not xai_api_key:
                st.warning("XAI_API_KEY is missing.")
            elif model_details["provider"] == "Kling" and (not kling_access_key or not kling_secret_key):
                st.warning("KLING_ACCESS_KEY and KLING_SECRET_KEY are required.")
            elif model_details["provider"] == "fal" and not fal_key:
                st.warning("FAL_KEY is required for Seedance 2.0.")

        with st.container(border=True):
            if st.session_state.video_asset_type == "3D":
                # ═══════════════════════════════════════════════════════════
                # STEP 1 — Animate (embedded Mesh2Motion)
                # ═══════════════════════════════════════════════════════════
                #
                # Drop a 3D file (STL/3MF/OBJ/GLB/FBX) directly into the
                # embedded Mesh2Motion editor and rig + animate it without
                # leaving Studio.  The editor is your own self-hosted
                # animate.vizualizeronline.com — open source, free,
                # branded, zero CDN dependency.
                st.markdown(
                    '<div class="pt-rail-title">Step 1 · Import & animate</div>',
                    unsafe_allow_html=True,
                )
                st.caption(
                    "Drop your 3D file into the editor below to rig + animate.  "
                    "Export from Mesh2Motion → it lands in `Animations/3D Models/` → "
                    "appears in the Recent picker just below.  No upload-download dance."
                )
                try:
                    import mesh2motion_deploy as _m2m_studio
                    import streamlit.components.v1 as _components_m2m
                    # Prefer the LOCAL JARVIS mount (/animate/) because it's
                    # same-origin with the JARVIS /api/3d/import-glb endpoint —
                    # this enables the patched "Send to Studio" button to POST
                    # the GLB straight back without CORS.  If the local build
                    # doesn't exist yet (user never clicked Deploy Mesh2Motion),
                    # fall back to the deployed Cloudflare URL.
                    _m2m_local_dist = _m2m_studio.MESH2MOTION_BUILD_DIR
                    if _m2m_local_dist.exists():
                        _m2m_url = "http://localhost:8765/animate/"
                        _m2m_label = "local (Send to Studio enabled)"
                    else:
                        _m2m_url = f"https://{_m2m_studio.MESH2MOTION_SUBDOMAIN}"
                        _m2m_label = "deployed (download-then-upload only)"
                    _components_m2m.iframe(_m2m_url, height=720, scrolling=True)
                    st.caption(
                        f"Editor: [{_m2m_url}]({_m2m_url}) — {_m2m_label}.  "
                        "If the iframe is empty, click **Deploy Mesh2Motion** in the "
                        "expander below to build it (one-time, ~2 min).  After build, "
                        "the editor shows up here and its 'Send to Studio' button "
                        "drops exports straight into `Animations/3D Models/`."
                    )
                except Exception as _m2m_iframe_exc:
                    st.caption(f"(Embedded editor unavailable: {_m2m_iframe_exc})")

                st.markdown('<hr class="pt-rail-divider">', unsafe_allow_html=True)

                # ═══════════════════════════════════════════════════════════
                # STEP 2 — Active animated GLB (set via upload OR recent picker)
                # ═══════════════════════════════════════════════════════════
                # HEADLINE PATH — Upload an animated GLB
                # ═══════════════════════════════════════════════════════════
                #
                # The animated .glb carries its own rigged skeleton +
                # animation channels (typically from Mesh2Motion, Mixamo, or
                # the UniRig auto-rig + animation pipeline).  The WebAR
                # scene plays those channels via A-Frame's animation-mixer
                # — real character motion, not procedural attribute hacks.
                st.markdown(
                    '<div class="pt-rail-title">Step 2 · Active animated GLB</div>',
                    unsafe_allow_html=True,
                )
                st.caption(
                    "Pick an animated `.glb` from the recent exports list below, "
                    "or drop one in manually."
                )

                # ── Recent exports picker ──────────────────────────────
                # Scans Animations/3D Models/ for .glb files, shows the 5
                # most recent.  Click one → sets it as the active toy
                # without needing a fresh file upload.  Catches anything
                # exported by Mesh2Motion (download), UniRig (via API),
                # the procedural-fallback export, or anything else.
                try:
                    if ANIMATIONS_THREE_D_DIR.exists():
                        _recent_glbs = sorted(
                            (p for p in ANIMATIONS_THREE_D_DIR.glob("*.glb") if p.is_file()),
                            key=lambda p: p.stat().st_mtime,
                            reverse=True,
                        )[:5]
                    else:
                        _recent_glbs = []
                except Exception:
                    _recent_glbs = []

                if _recent_glbs:
                    st.caption("**Recent exports** — click to select:")
                    _active_glb_now = st.session_state.get("video_3d_last_glb", "")
                    for _idx, _glb in enumerate(_recent_glbs):
                        _is_active = str(_glb.resolve()) == _active_glb_now
                        _label = (
                            f"{'✓ ' if _is_active else ''}{_glb.name} "
                            f"({_glb.stat().st_size // 1024} KB)"
                        )
                        if st.button(
                            _label,
                            key=f"video_3d_recent_glb_{_idx}",
                            use_container_width=True,
                            type=("primary" if _is_active else "secondary"),
                            disabled=_is_active,
                        ):
                            st.session_state["video_3d_last_glb"] = str(_glb.resolve())
                            _maybe_meta = _glb.with_suffix(".json")
                            if _maybe_meta.exists():
                                st.session_state["video_3d_last_meta"] = str(_maybe_meta.resolve())
                            else:
                                st.session_state.pop("video_3d_last_meta", None)
                            # Best-effort source inference from filename suffix
                            _name_lower = _glb.name.lower()
                            if "_animated_" in _name_lower or "_rigged_" in _name_lower:
                                st.session_state["video_3d_last_source"] = "uploaded_animated"
                            elif "_unirig_" in _name_lower or "_rigged_" in _name_lower:
                                st.session_state["video_3d_last_source"] = "unirig_replicate"
                            else:
                                st.session_state["video_3d_last_source"] = "procedural"
                            st.rerun()
                else:
                    st.caption(
                        "_No GLBs in `Animations/3D Models/` yet — animate one in "
                        "the editor above, or drop a file below._"
                    )

                uploaded_animated_glb = st.file_uploader(
                    "Animated GLB",
                    type=["glb"],
                    key="video_3d_animated_glb_upload",
                    help=(
                        "A .glb with embedded animation channels.  Export one from "
                        "Mesh2Motion (humanoid + four-legged + birds, free, open source) "
                        "or Mixamo (humanoid, Adobe, free) — links below."
                    ),
                    label_visibility="collapsed",
                )

                if uploaded_animated_glb is not None:
                    try:
                        from datetime import datetime as _dt
                        if hasattr(uploaded_animated_glb, "seek"):
                            try:
                                uploaded_animated_glb.seek(0)
                            except Exception:
                                pass
                        ANIMATIONS_THREE_D_DIR.mkdir(parents=True, exist_ok=True)
                        _glb_stem = sanitize_filename_base(
                            Path(uploaded_animated_glb.name).stem
                        )
                        _ts = _dt.now().strftime("%Y%m%d-%H%M%S")
                        _glb_dest = ANIMATIONS_THREE_D_DIR / f"{_glb_stem}_animated_{_ts}.glb"
                        _glb_dest.write_bytes(uploaded_animated_glb.getbuffer())
                        _meta = {
                            "source_filename": uploaded_animated_glb.name,
                            "source": "uploaded_animated",
                            "animation_embedded": True,
                            "animation_aframe": None,
                            "animation_extra": None,
                            "timestamp": _ts,
                            "glb_path": str(_glb_dest.resolve()),
                        }
                        _meta_dest = _glb_dest.with_suffix(".json")
                        _meta_dest.write_text(
                            json.dumps(_meta, indent=2), encoding="utf-8"
                        )
                        st.session_state["video_3d_last_glb"] = str(_glb_dest.resolve())
                        st.session_state["video_3d_last_meta"] = str(_meta_dest.resolve())
                        st.session_state["video_3d_last_source"] = "uploaded_animated"
                        st.success(
                            f"Saved `{_glb_dest.name}` — open AR setup to publish to "
                            "toys.vizualizeronline.com."
                        )
                    except Exception as exc:
                        st.error(f"Could not save animated GLB: {exc}")

                # ── Live preview of the last saved GLB ──────────────────
                # When source = uploaded_animated, the GLB's own animation
                # channels drive motion (animation-mixer).  When source =
                # procedural, we apply A-Frame attribute animations.
                _last_glb = st.session_state.get("video_3d_last_glb")
                _last_source = st.session_state.get("video_3d_last_source", "")
                if _last_glb and Path(_last_glb).exists():
                    try:
                        import base64 as _b64
                        import streamlit.components.v1 as _components
                        _glb_bytes = Path(_last_glb).read_bytes()
                        if len(_glb_bytes) > 12 * 1024 * 1024:
                            st.caption(
                                "GLB is over 12 MB — live preview skipped to keep "
                                "the browser snappy.  Deploy + scan to verify."
                            )
                        else:
                            _glb_b64 = _b64.b64encode(_glb_bytes).decode("ascii")
                            _preview_label = "uploaded animated GLB"
                            _wrapper_anim_attrs = ""
                            if _last_source == "procedural":
                                _ppath = st.session_state.get("video_3d_last_meta")
                                if _ppath and Path(_ppath).exists():
                                    try:
                                        _pm = json.loads(Path(_ppath).read_text())
                                        _aa = _pm.get("animation_aframe") or ""
                                        _ae = _pm.get("animation_extra") or ""
                                        _preview_label = f"procedural — {_pm.get('preset_label', '?')}"
                                        _wrapper_anim_attrs = f'animation="{_aa}"'
                                        if _ae:
                                            _wrapper_anim_attrs += f' animation__extra="{_ae}"'
                                    except Exception:
                                        pass
                            _preview_html = (
                                "<script src=\"https://aframe.io/releases/1.5.0/aframe.min.js\"></script>"
                                "<a-scene embedded vr-mode-ui=\"enabled: false\" "
                                "renderer=\"colorManagement: true; physicallyCorrectLights: true; antialias: true\" "
                                "style=\"height: 380px; width: 100%; background: #0f1216;\">"
                                "<a-entity light=\"type: ambient; color: #ffffff; intensity: 0.7\"></a-entity>"
                                "<a-entity light=\"type: directional; color: #ffffff; intensity: 0.9\" position=\"1 1.5 1\"></a-entity>"
                                f"<a-entity position=\"0 -0.5 -2.2\" {_wrapper_anim_attrs}>"
                                f"<a-entity gltf-model=\"url(data:model/gltf-binary;base64,{_glb_b64})\" "
                                "animation-mixer=\"clip: *; loop: repeat; clampWhenFinished: false\"></a-entity>"
                                "</a-entity>"
                                "<a-camera position=\"0 0 0\" look-controls=\"enabled: false\" wasd-controls=\"enabled: false\"></a-camera>"
                                "</a-scene>"
                            )
                            st.markdown(
                                f"**Live preview — {_preview_label}**",
                                help="This is exactly what will render in AR on phones.",
                            )
                            _components.html(_preview_html, height=400)
                    except Exception as exc:
                        st.caption(f"(Live preview unavailable: {exc})")

                # ── Where to get animated GLBs ──────────────────────────
                with st.expander("Where do I get an animated GLB?", expanded=False):
                    # Self-hosted Mesh2Motion deploy status + button.
                    try:
                        import mesh2motion_deploy as _m2m
                        _m2m_rev = _m2m.cloned_revision()
                        _m2m_subdomain_url = f"https://{_m2m.MESH2MOTION_SUBDOMAIN}"
                        if _m2m_rev is None:
                            _m2m_state = "Not yet deployed — click below to clone, build, and ship to your own subdomain."
                        else:
                            _m2m_state = (
                                f"Local checkout at revision `{_m2m_rev}`.  "
                                "Click below to refresh, rebuild, and re-deploy."
                            )
                        st.markdown(
                            f"**Self-hosted: [{_m2m.MESH2MOTION_SUBDOMAIN}]({_m2m_subdomain_url})** — "
                            f"your own branded copy of Mesh2Motion, no CDN, no rate limits."
                        )
                        st.caption(_m2m_state)
                        if st.button(
                            "Deploy / redeploy Mesh2Motion to animate.vizualizeronline.com",
                            key="video_3d_deploy_m2m_btn",
                            use_container_width=True,
                        ):
                            try:
                                with st.status(
                                    "Deploying Mesh2Motion (clone → npm install → vite build → wrangler deploy)…",
                                    expanded=True,
                                ) as _m2m_status:
                                    st.write("🌐 Cloning / refreshing upstream repo…")
                                    _m2m._ensure_clone()
                                    st.write(f"📥 Installing npm deps (one-time; takes 1-3 min)…")
                                    _m2m._ensure_npm_install()
                                    st.write("🔨 Running `vite build`…")
                                    _m2m._build()
                                    st.write("☁️ Uploading dist/ to Cloudflare Pages via wrangler…")
                                    _result_url = _m2m.deploy_mesh2motion()
                                    _m2m_status.update(
                                        label="✅ Deploy complete!",
                                        state="complete",
                                        expanded=False,
                                    )
                                    st.success(f"Live at: {_result_url}")
                                    st.toast("Mesh2Motion deployed", icon="🚀")
                            except Exception as _m2m_exc:
                                st.error(f"Mesh2Motion deploy failed: {_m2m_exc}")
                        st.caption(
                            "First deploy needs you to attach the custom domain "
                            f"`{_m2m.MESH2MOTION_SUBDOMAIN}` to the Cloudflare Pages project "
                            f"`{_m2m.MESH2MOTION_CF_PROJECT}` in your Cloudflare dashboard "
                            "(one-time setup).  Until then the deploy URL will be the "
                            "`.pages.dev` fallback printed in the status panel above."
                        )
                    except Exception as _m2m_import_exc:
                        st.caption(f"Self-host module unavailable: {_m2m_import_exc}")

                    st.markdown(
                        """
**Or use public hosted tools:**

- **[Mesh2Motion](https://mesh2motion.org/)** — open source, in-browser. Humanoid, four-legged, birds.  Upload your STL → pick skeleton → pick animation → export GLB.
- **[Mixamo](https://www.mixamo.com/)** (Adobe, free) — humanoid only.  Upload mesh → auto-rig → pick animation → download as GLB.
                        """
                    )

                    # ── UniRig auto-rig (Replicate API) ─────────────────
                    # Handles non-humanoid shapes that Mesh2Motion / Mixamo
                    # can't auto-rig — open-source model (SIGGRAPH 2025)
                    # hosted by a community member on Replicate.  ~$0.07/run.
                    try:
                        import unirig_replicate as _ur
                        st.markdown("---")
                        st.markdown(
                            "**UniRig auto-rig** *(handles non-humanoid shapes — animals, vehicles, abstract)*"
                        )
                        st.caption(
                            f"Open-source model on Replicate (`{_ur.UNIRIG_MODEL}`).  "
                            "~$0.07 per call.  Outputs a rigged `.glb` you can then animate "
                            "via Mesh2Motion or any other tool."
                        )
                        _ur_token_present = _ur.has_api_token()
                        if not _ur_token_present:
                            st.caption(
                                "⚠️ `REPLICATE_API_TOKEN` not in environment.  "
                                "Add it to `studio/.env` to enable this."
                            )
                        _ur_upload = st.file_uploader(
                            "Mesh to auto-rig",
                            type=[ext.lstrip(".") for ext in _ur.SUPPORTED_INPUT_EXTENSIONS],
                            key="video_3d_unirig_upload",
                            help="Any 3D mesh — UniRig auto-detects skeleton topology.",
                        )
                        if st.button(
                            "Auto-rig with UniRig",
                            key="video_3d_unirig_btn",
                            disabled=(not _ur_upload) or (not _ur_token_present),
                            use_container_width=True,
                        ):
                            try:
                                from datetime import datetime as _dt
                                if hasattr(_ur_upload, "seek"):
                                    try:
                                        _ur_upload.seek(0)
                                    except Exception:
                                        pass
                                ANIMATIONS_THREE_D_DIR.mkdir(parents=True, exist_ok=True)
                                _ur_stem = sanitize_filename_base(Path(_ur_upload.name).stem)
                                _ur_ts = _dt.now().strftime("%Y%m%d-%H%M%S")
                                _ur_in = ANIMATIONS_THREE_D_DIR / f"{_ur_stem}_unirig_input_{_ur_ts}{Path(_ur_upload.name).suffix.lower()}"
                                _ur_out = ANIMATIONS_THREE_D_DIR / f"{_ur_stem}_rigged_{_ur_ts}.glb"
                                _ur_in.write_bytes(_ur_upload.getbuffer())
                                with st.status(
                                    "Auto-rigging via UniRig (~30-60s on Replicate)…",
                                    expanded=True,
                                ) as _ur_status:
                                    st.write(f"📤 Uploading `{_ur_in.name}` to Replicate…")
                                    _result = _ur.auto_rig(_ur_in, _ur_out)
                                    _ur_status.update(
                                        label=f"✅ Rigged: {_result.name}",
                                        state="complete",
                                        expanded=False,
                                    )
                                st.success(
                                    f"Rigged GLB saved to `{_result.name}`.  "
                                    "Now drop it into the **Animated GLB** section "
                                    "above, or take it to Mesh2Motion to add animations."
                                )
                                # Pre-load it into the headline upload state
                                # so Luke sees the result immediately on rerun.
                                st.session_state["video_3d_last_glb"] = str(_result.resolve())
                                _meta = {
                                    "source_filename": _ur_upload.name,
                                    "source": "unirig_replicate",
                                    "animation_embedded": False,  # rigged but not animated
                                    "model": _ur.UNIRIG_MODEL,
                                    "timestamp": _ur_ts,
                                    "glb_path": str(_result.resolve()),
                                }
                                _meta_path = _result.with_suffix(".json")
                                _meta_path.write_text(json.dumps(_meta, indent=2), encoding="utf-8")
                                st.session_state["video_3d_last_meta"] = str(_meta_path.resolve())
                                st.session_state["video_3d_last_source"] = "unirig_replicate"
                            except _ur.UniRigError as _ur_exc:
                                st.error(f"UniRig failed: {_ur_exc}")
                            except Exception as _ur_exc:
                                st.exception(_ur_exc)
                    except ImportError as _ur_imp:
                        st.caption(f"UniRig module unavailable: {_ur_imp}")

                    # ── HY-Motion text-to-motion (Tencent's public Space) ─
                    # Generate a 3D motion sequence from a text prompt by
                    # calling Tencent's own free Gradio Space.  Returns an
                    # FBX file which Mesh2Motion can consume to retarget
                    # the motion onto the user's specific mesh.
                    try:
                        import hymotion_client as _hm
                        st.markdown("---")
                        st.markdown(
                            "**HY-Motion text-to-motion** *(generate animation from a text prompt)*"
                        )
                        st.caption(
                            "Tencent's open-source [HY-Motion 1.0](https://github.com/Tencent-Hunyuan/HY-Motion-1.0) "
                            "via their public Hugging Face Space — free, no setup, no GPU on your end.  "
                            "Returns an `.fbx` motion file you can drop into Mesh2Motion to retarget onto your mesh."
                        )
                        _hm_prompt = st.text_area(
                            "Describe the motion (English, under ~60 words)",
                            key="video_3d_hymotion_prompt",
                            height=72,
                            placeholder="e.g., \"a dragon stomps angrily then roars at the sky\"",
                        )
                        _hm_col_a, _hm_col_b = st.columns([1, 1])
                        with _hm_col_a:
                            _hm_duration = st.slider(
                                "Duration (seconds)",
                                min_value=1.0, max_value=5.0,
                                value=float(st.session_state.get("video_3d_hymotion_duration", 3.0)),
                                step=0.5,
                                key="video_3d_hymotion_duration",
                                help="Keep under 5s per upstream guidance — longer outputs may time out.",
                            )
                        with _hm_col_b:
                            _hm_cfg = st.slider(
                                "Prompt strength",
                                min_value=3.0, max_value=12.0,
                                value=float(st.session_state.get("video_3d_hymotion_cfg", 7.5)),
                                step=0.5,
                                key="video_3d_hymotion_cfg",
                                help="Higher = sticks closer to the prompt; lower = more variety.",
                            )
                        if st.button(
                            "Generate motion with HY-Motion",
                            key="video_3d_hymotion_btn",
                            disabled=(not _hm_prompt.strip()),
                            use_container_width=True,
                        ):
                            try:
                                from datetime import datetime as _dt
                                ANIMATIONS_THREE_D_DIR.mkdir(parents=True, exist_ok=True)
                                _hm_ts = _dt.now().strftime("%Y%m%d-%H%M%S")
                                _hm_subdir = ANIMATIONS_THREE_D_DIR / f"hymotion_{_hm_ts}"
                                with st.status(
                                    "Generating motion via HY-Motion (free, queue may take 30s-3min)…",
                                    expanded=True,
                                ) as _hm_status:
                                    st.write(
                                        f"🧠 Sending prompt to `{_hm.HYMOTION_SPACE_ID}` on Hugging Face…"
                                    )
                                    _hm_files = _hm.generate_motion(
                                        prompt=_hm_prompt.strip(),
                                        output_dir=_hm_subdir,
                                        duration_seconds=_hm_duration,
                                        cfg_scale=_hm_cfg,
                                    )
                                    _hm_status.update(
                                        label=f"✅ Got {len(_hm_files)} motion file(s)",
                                        state="complete",
                                        expanded=False,
                                    )
                                st.success(
                                    f"Saved {len(_hm_files)} FBX file(s) to `{_hm_subdir.name}/`."
                                )
                                for _hm_f in _hm_files:
                                    st.markdown(f"- `{_hm_f.name}` ({_hm_f.stat().st_size // 1024} KB)")
                                st.info(
                                    "**Next step:** open the Mesh2Motion link above, upload "
                                    "this FBX as the motion source, then apply it to a rigged "
                                    "version of your mesh and export the result as an "
                                    "**animated GLB**.  Drop that GLB into the Animated GLB "
                                    "section at the top of this tab to publish."
                                )
                            except _hm.HYMotionError as _hm_exc:
                                st.error(f"HY-Motion failed: {_hm_exc}")
                            except Exception as _hm_exc:
                                st.exception(_hm_exc)
                    except ImportError as _hm_imp:
                        st.caption(f"HY-Motion module unavailable: {_hm_imp}")

                    # ── Anything World — animate ANY shape ──────────────
                    # Purpose-built for non-humanoid: fish, snakes,
                    # dragons, vehicles, abstract.  REST API, auto-
                    # classifies the mesh, returns an animated GLB.
                    # Async — typical job ~10 min.  Free tier covers a
                    # few models/month, then pay per credit.
                    try:
                        import anything_world_client as _aw
                        st.markdown("---")
                        st.markdown(
                            "**Anything World** *(animate ANY shape — fish, vehicles, abstract)*"
                        )
                        st.caption(
                            f"REST API at `{_aw.ANYTHING_WORLD_BASE_URL}` — they auto-classify "
                            "your mesh and apply an appropriate skeleton + animation library.  "
                            "Designed for non-humanoid shapes that Mesh2Motion / Mixamo / UniRig "
                            "won't handle.  [Sign up free]"
                            "(https://app.anything.world/profile)."
                        )
                        _aw_token_present = _aw.has_api_key()
                        if not _aw_token_present:
                            st.caption(
                                "⚠️ `ANYTHING_WORLD_API_KEY` not in environment.  Add it to "
                                "`studio/.env` to enable this."
                            )
                        _aw_upload = st.file_uploader(
                            "Mesh to animate via Anything World",
                            type=["stl", "3mf", "obj", "glb", "gltf", "fbx", "dae", "ply"],
                            key="video_3d_aw_upload",
                            help="Any mesh format.  STL/3MF/PLY auto-convert to GLB before submit.",
                        )
                        _aw_type = st.text_input(
                            "Model type (optional)",
                            key="video_3d_aw_type",
                            placeholder='e.g. "dolphin", "snake", "car" — leave empty for auto-detect',
                            help="If you know what the mesh is, type it here for better results.  "
                                 "Empty = let the AI classify it.",
                        )
                        if st.button(
                            "Animate with Anything World (~10 min)",
                            key="video_3d_aw_btn",
                            disabled=(not _aw_upload) or (not _aw_token_present),
                            use_container_width=True,
                        ):
                            try:
                                from datetime import datetime as _dt
                                if hasattr(_aw_upload, "seek"):
                                    try:
                                        _aw_upload.seek(0)
                                    except Exception:
                                        pass
                                ANIMATIONS_THREE_D_DIR.mkdir(parents=True, exist_ok=True)
                                _aw_stem = sanitize_filename_base(Path(_aw_upload.name).stem)
                                _aw_ts = _dt.now().strftime("%Y%m%d-%H%M%S")
                                _aw_in = (
                                    ANIMATIONS_THREE_D_DIR
                                    / f"{_aw_stem}_aw_input_{_aw_ts}{Path(_aw_upload.name).suffix.lower()}"
                                )
                                _aw_in.write_bytes(_aw_upload.getbuffer())

                                with st.status(
                                    "Animating via Anything World — they animate "
                                    "in ~10 minutes.  Don't refresh.",
                                    expanded=True,
                                ) as _aw_status:
                                    st.write(
                                        f"📤 Uploading `{_aw_in.name}` to Anything World…"
                                    )
                                    _aw_progress_placeholder = st.empty()

                                    def _aw_cb(stage: str, elapsed: float) -> None:
                                        _aw_progress_placeholder.write(
                                            f"⏳ {stage}"
                                        )

                                    _aw_result = _aw.animate_mesh(
                                        _aw_in,
                                        ANIMATIONS_THREE_D_DIR,
                                        model_name=_aw_stem,
                                        model_type=(_aw_type or None),
                                        auto_classify=(not _aw_type),
                                        progress_callback=_aw_cb,
                                    )
                                    _aw_status.update(
                                        label=f"✅ Animated: {_aw_result.name}",
                                        state="complete",
                                        expanded=False,
                                    )

                                st.success(
                                    f"Animated GLB saved to `{_aw_result.name}`.  "
                                    "Appears in the **Recent exports** picker above — "
                                    "click to make it active."
                                )
                                st.session_state["video_3d_last_glb"] = str(
                                    _aw_result.resolve()
                                )
                                _meta_aw = {
                                    "source_filename": _aw_upload.name,
                                    "source": "anything_world",
                                    "animation_embedded": True,
                                    "model_type": (_aw_type or "auto"),
                                    "timestamp": _aw_ts,
                                    "glb_path": str(_aw_result.resolve()),
                                }
                                _meta_aw_path = _aw_result.with_suffix(".json")
                                _meta_aw_path.write_text(
                                    json.dumps(_meta_aw, indent=2), encoding="utf-8"
                                )
                                st.session_state["video_3d_last_meta"] = str(
                                    _meta_aw_path.resolve()
                                )
                                st.session_state["video_3d_last_source"] = "anything_world"
                            except _aw.AnythingWorldError as _aw_exc:
                                st.error(f"Anything World failed: {_aw_exc}")
                            except Exception as _aw_exc:
                                st.exception(_aw_exc)
                    except ImportError as _aw_imp:
                        st.caption(f"Anything World module unavailable: {_aw_imp}")

                # ── Voice (ElevenLabs) ──────────────────────────────────
                # Generate a voice line for the toy that plays in WebAR
                # when the user taps to place it.  Audio amplitude drives
                # a subtle Y-axis scale wobble on the GLB so the toy reads
                # as "talking" even without face blendshapes.
                st.markdown('<hr class="pt-rail-divider">', unsafe_allow_html=True)
                st.markdown('<div class="pt-rail-title">Voice (optional)</div>', unsafe_allow_html=True)
                if not elevenlabs_api_key:
                    st.caption(
                        "⚠️ `ELEVENLABS_API_KEY` not in environment.  "
                        "Add it to `studio/.env` to enable voice."
                    )
                _voice_line = st.text_area(
                    "What does the toy say?",
                    key="video_3d_voice_line",
                    height=84,
                    placeholder="e.g., \"Hi! Thanks for bringing me to life. Want to play?\"",
                    help="Plays once when the user taps to place the toy in AR.  Keep it short — 1-3 sentences.",
                )
                _voice_preset_labels = list(VOICE_PRESETS.keys())
                _voice_preset = st.selectbox(
                    "Voice",
                    options=_voice_preset_labels,
                    index=(_voice_preset_labels.index("George (warm narrator)")
                           if "George (warm narrator)" in _voice_preset_labels else 0),
                    key="video_3d_voice_preset",
                )
                if st.button(
                    "Generate voice line",
                    key="video_3d_voice_gen_btn",
                    disabled=(not elevenlabs_api_key) or (not _voice_line.strip()),
                    use_container_width=True,
                ):
                    try:
                        from datetime import datetime as _dt
                        ANIMATIONS_THREE_D_DIR.mkdir(parents=True, exist_ok=True)
                        _vid = VOICE_PRESETS.get(_voice_preset)
                        _vts = _dt.now().strftime("%Y%m%d-%H%M%S")
                        _vstem = sanitize_filename_base(_voice_line[:30] or "toy_voice")
                        _vdest = ANIMATIONS_THREE_D_DIR / f"{_vstem}_{_vts}.mp3"
                        with cool_loading("Generating voice via ElevenLabs…", kind="render"):
                            generate_voice(
                                api_key=elevenlabs_api_key,
                                text=_voice_line.strip(),
                                voice_id=_vid or DEFAULT_VOICE_ID,
                                output_path=_vdest,
                            )
                        st.session_state["video_3d_last_voice_mp3"] = str(_vdest.resolve())
                        st.session_state["video_3d_last_voice_text"] = _voice_line.strip()
                        st.success(
                            f"🎙️ Voice saved as `{_vdest.name}`.  Will bundle with the "
                            "GLB on the next AR publish."
                        )
                        try:
                            st.audio(str(_vdest))
                        except Exception:
                            pass
                    except Exception as _vexc:
                        st.error(f"Voice generation failed: {_vexc}")
                _cached_voice = st.session_state.get("video_3d_last_voice_mp3")
                if _cached_voice and Path(_cached_voice).exists() and not st.session_state.get("video_3d_voice_gen_btn"):
                    st.caption(
                        f"Current voice: `{Path(_cached_voice).name}` — "
                        f"\"{st.session_state.get('video_3d_last_voice_text', '')}\".  "
                        "Generate again to overwrite."
                    )

                # ═══════════════════════════════════════════════════════════
                # SOURCE MESH — for AR marker render + procedural fallback
                # ═══════════════════════════════════════════════════════════
                #
                # The raw STL/3MF/OBJ is still useful in TWO places: it
                # provides the marker render that the AR setup needs as the
                # tracked image target, and it feeds the procedural-GLB
                # fallback (basic spin/hop/etc.) for cases where you don't
                # have a rigged animation yet.
                st.markdown('<hr class="pt-rail-divider">', unsafe_allow_html=True)
                with st.expander(
                    "Source mesh (marker render + procedural fallback)",
                    expanded=False,
                ):
                    uploaded_mesh = st.file_uploader(
                        "Upload 3D model (.stl / .3mf / .obj)",
                        type=sorted(ext.lstrip(".") for ext in SUPPORTED_MESH_EXTENSIONS),
                        key="video_mesh_upload",
                        help="Used to render the AR marker image and as input to the procedural fallback.",
                    )
                    _mesh_az = st.slider(
                        "View — rotation (azimuth)",
                        min_value=-180, max_value=180,
                        value=int(st.session_state.get("video_mesh_azimuth", 30)),
                        key="video_mesh_azimuth",
                    )
                    _mesh_el = st.slider(
                        "View — tilt (elevation)",
                        min_value=-45, max_value=75,
                        value=int(st.session_state.get("video_mesh_elevation", 18)),
                        key="video_mesh_elevation",
                    )
                    if uploaded_mesh:
                        try:
                            from PIL import ImageColor
                            _bg_rgb = ImageColor.getrgb(chroma_hex)
                            if hasattr(uploaded_mesh, "seek"):
                                try:
                                    uploaded_mesh.seek(0)
                                except Exception:
                                    pass
                            with cool_loading("Rendering 3D model…", kind="render"):
                                rendered_mesh_image = render_mesh_to_pil(
                                    uploaded_mesh,
                                    file_type=Path(uploaded_mesh.name).suffix.lstrip(".").lower(),
                                    background_rgb=_bg_rgb,
                                    elevation_deg=float(_mesh_el),
                                    azimuth_deg=float(_mesh_az),
                                )
                            mesh_title = Path(uploaded_mesh.name).stem
                            source_label = uploaded_mesh.name
                            selected_source = {
                                "id": f"uploaded_mesh:{sanitize_filename_base(mesh_title)}",
                                "kind": "uploaded",
                                "label": uploaded_mesh.name,
                                "title": mesh_title,
                                "postcard_code": sanitize_filename_base(mesh_title),
                                "video_asset_type": "3d",
                                "video_source_group": "Uploaded 3D model",
                                "display_prompt_summary": mesh_title,
                            }
                            stage_preview = create_ar_stage_reference(
                                rendered_mesh_image,
                                chroma_hex,
                                stage_size=parse_video_size(st.session_state.video_output_size),
                            )
                        except Exception as exc:
                            st.error(f"Could not render 3D model: {exc}")
                            selected_source = None
                            stage_preview = None
                    else:
                        st.info("Upload a .stl / .3mf / .obj to render the AR marker.")

                    # ── Procedural fallback — basic motion, any mesh ────
                    st.markdown(
                        '<hr class="pt-rail-divider">', unsafe_allow_html=True
                    )
                    st.caption(
                        "**Procedural fallback** — basic motion (hop / spin / "
                        "wobble) applied to a raw mesh.  Looks generic.  Use only if "
                        "you don't have a rigged GLB yet."
                    )
                    _preset_keys = list(WEBAR_ANIMATION_PRESETS.keys())
                    _preset_labels = [
                        WEBAR_ANIMATION_PRESETS[k]["label"] for k in _preset_keys
                    ]
                    _preset_idx_default = int(
                        st.session_state.get("video_3d_procedural_preset_idx", 0) or 0
                    )
                    _preset_idx = st.selectbox(
                        "Procedural preset",
                        options=list(range(len(_preset_keys))),
                        format_func=lambda i: _preset_labels[i],
                        index=min(_preset_idx_default, len(_preset_keys) - 1),
                        key="video_3d_procedural_preset_idx",
                    )
                    _preset_key = _preset_keys[_preset_idx]
                    _preset = WEBAR_ANIMATION_PRESETS[_preset_key]

                    # ── Orientation fix (manual, applied at export) ──
                    # STL/3MF files come with whatever "up" axis the
                    # source DCC chose.  Some are Z-up, some Y-up,
                    # some sideways.  Pick a preset that looks right in
                    # the live preview after exporting.
                    _orient_options = {
                        "Source orientation (no rotation)": (0.0, 0.0, 0.0),
                        "Flip upside down (X +180°)": (180.0, 0.0, 0.0),
                        "Z-up → Y-up (X -90°)": (-90.0, 0.0, 0.0),
                        "Y-up flipped (X +90°)": (90.0, 0.0, 0.0),
                        "Rotate 180° around Y (face the other way)": (0.0, 180.0, 0.0),
                        "Lay on side (Z -90°)": (0.0, 0.0, -90.0),
                    }
                    _orient_labels = list(_orient_options.keys())
                    _orient_pick = st.selectbox(
                        "Mesh orientation",
                        options=_orient_labels,
                        index=int(st.session_state.get("video_3d_orient_idx", 0)),
                        key="video_3d_orient_pick",
                        help=(
                            "If the toy appears upside down or sideways in the "
                            "preview, cycle through these — each re-export "
                            "rotates the source mesh before saving."
                        ),
                    )
                    # Remember the index so the next rerun starts here.
                    try:
                        st.session_state["video_3d_orient_idx"] = _orient_labels.index(_orient_pick)
                    except ValueError:
                        st.session_state["video_3d_orient_idx"] = 0
                    _orient_xyz = _orient_options[_orient_pick]

                    if uploaded_mesh:
                        if st.button(
                            f"Export procedural GLB ({_preset['label']})",
                            key="video_3d_export_glb_btn",
                            use_container_width=True,
                        ):
                            try:
                                from datetime import datetime as _dt
                                if hasattr(uploaded_mesh, "seek"):
                                    try:
                                        uploaded_mesh.seek(0)
                                    except Exception:
                                        pass
                                ANIMATIONS_THREE_D_DIR.mkdir(parents=True, exist_ok=True)
                                _glb_stem = sanitize_filename_base(
                                    Path(uploaded_mesh.name).stem
                                )
                                _ts = _dt.now().strftime("%Y%m%d-%H%M%S")
                                _glb_dest = ANIMATIONS_THREE_D_DIR / f"{_glb_stem}_{_preset_key}_{_ts}.glb"
                                _meta_dest = _glb_dest.with_suffix(".json")
                                with cool_loading("Exporting GLB…", kind="render"):
                                    export_mesh_as_glb(
                                        uploaded_mesh,
                                        _glb_dest,
                                        file_type=Path(uploaded_mesh.name).suffix.lstrip(".").lower(),
                                        rotate_xyz_deg=_orient_xyz,
                                    )
                                _meta = {
                                    "source_filename": uploaded_mesh.name,
                                    "source": "procedural",
                                    "animation_embedded": False,
                                    "preset_key": _preset_key,
                                    "preset_label": _preset["label"],
                                    "animation_aframe": _preset["aframe"],
                                    "animation_extra": _preset.get("aframe_extra"),
                                    "timestamp": _ts,
                                    "glb_path": str(_glb_dest.resolve()),
                                }
                                _meta_dest.write_text(
                                    json.dumps(_meta, indent=2), encoding="utf-8"
                                )
                                st.session_state["video_3d_last_glb"] = str(_glb_dest.resolve())
                                st.session_state["video_3d_last_meta"] = str(_meta_dest.resolve())
                                st.session_state["video_3d_last_source"] = "procedural"
                                st.success(
                                    f"Exported procedural `{_glb_dest.name}` — preview above."
                                )
                            except Exception as exc:
                                st.error(f"GLB export failed: {exc}")
            elif st.session_state.video_asset_type == "Sticker":
                uploaded_sticker = st.file_uploader(
                    "Upload sticker artwork",
                    type=sorted(extension.lstrip(".") for extension in REFERENCE_IMAGE_EXTENSIONS),
                    key="video_sticker_upload",
                    help="Upload a sticker image. Enable background removal below if the image has a solid background.",
                )
                st.toggle(
                    "Remove background",
                    key="sticker_remove_bg",
                    help="Strip the white or solid background so only the sticker shape sits on the chroma stage.",
                )
                if uploaded_sticker:
                    sticker_image = Image.open(uploaded_sticker)
                    if st.session_state.sticker_remove_bg:
                        with cool_loading("Removing background…", kind="render"):
                            sticker_image = remove_sticker_background(sticker_image)
                    sticker_title = Path(uploaded_sticker.name).stem
                    source_label = uploaded_sticker.name
                    selected_source = {
                        "id": f"uploaded_sticker:{sanitize_filename_base(sticker_title)}",
                        "label": uploaded_sticker.name,
                        "title": sticker_title,
                        "postcard_code": "sticker",
                        "video_asset_type": "sticker",
                        "video_source_group": "Uploaded sticker",
                        "display_prompt_summary": sticker_title,
                    }
                    stage_preview = create_sticker_ar_stage_reference(
                        sticker_image,
                        chroma_hex,
                        stage_size=parse_video_size(st.session_state.video_output_size),
                    )
                else:
                    st.info("Upload a sticker artwork image to preview and generate animation.")
            else:
                _tw, _th = artwork_target_pixels(_product_type)
                if is_screen_print_product(_product_type):
                    _upload_label = "Upload screen print artwork"
                elif is_sticker_product(_product_type):
                    _upload_label = "Upload sticker artwork"
                else:
                    _upload_label = "Upload postcard artwork"
                uploaded_postcard_file = st.file_uploader(
                    _upload_label,
                    type=sorted(ext.lstrip(".") for ext in REFERENCE_IMAGE_EXTENSIONS),
                    key="video_postcard_upload",
                    help="Upload any image file to use as the AR animation source.",
                )
                if uploaded_postcard_file:
                    uploaded_image = Image.open(uploaded_postcard_file)
                    upload_title = Path(uploaded_postcard_file.name).stem
                    source_label = uploaded_postcard_file.name
                    selected_source = {
                        "id": f"uploaded_postcard:{sanitize_filename_base(upload_title)}",
                        "kind": "uploaded",
                        "label": uploaded_postcard_file.name,
                        "title": upload_title,
                        "postcard_code": sanitize_filename_base(upload_title),
                        "video_asset_type": str(st.session_state.video_asset_type).lower(),
                        "video_source_group": "Uploaded file",
                        "display_prompt_summary": upload_title,
                    }
                    try:
                        if uploaded_image.size != (_tw, _th):
                            uploaded_image = uploaded_image.resize(
                                (_tw, _th), Image.Resampling.LANCZOS
                            )
                        stage_preview = create_ar_stage_reference(
                            uploaded_image,
                            chroma_hex,
                            stage_size=parse_video_size(st.session_state.video_output_size),
                        )
                    except Exception as exc:
                        st.error(f"Could not process uploaded image: {exc}")
                        selected_source = None
                        stage_preview = None
                elif video_sources:
                    if st.session_state.video_source_id not in source_lookup:
                        st.session_state.video_source_id = video_sources[0]["id"]
                    if is_screen_print_product(_product_type):
                        _src_title = "Artwork source"
                    elif is_sticker_product(_product_type):
                        _src_title = "Sticker source"
                    else:
                        _src_title = "Postcard source"
                    st.selectbox(
                        _src_title,
                        options=list(source_lookup.keys()),
                        key="video_source_id",
                        format_func=lambda item_id: (
                            f"{source_lookup[item_id].get('video_source_group', 'Source')} | "
                            f"{source_lookup[item_id]['label']}"
                        ),
                    )
                    selected_source = source_lookup[st.session_state.video_source_id]
                    source_label = selected_source.get("label", "selected artwork")
                    try:
                        selected_image = load_qr_front_source_image(selected_source)
                        stage_preview = create_ar_stage_reference(
                            selected_image,
                            chroma_hex,
                            stage_size=parse_video_size(st.session_state.video_output_size),
                        )
                    except Exception as exc:
                        st.error(f"Could not load the selected video source: {exc}")
                        selected_source = None
                        stage_preview = None
                else:
                    st.info("Upload an image above or generate front artwork to get started.")

            if st.session_state.video_asset_type == "3D":
                _video_prompt_text = build_3d_toy_animation_prompt(st.session_state.video_prompt)
            else:
                _video_prompt_text = st.session_state.video_prompt
            composed_prompt = build_ar_video_prompt(
                _video_prompt_text,
                st.session_state.video_chroma_key_color,
                source_label,
                motion_intensity=st.session_state.video_motion_intensity,
                loop_mode=bool(st.session_state.video_loop_mode),
                ar_safe_framing=bool(st.session_state.video_ar_safe_framing),
                asset_type=st.session_state.video_asset_type,
                intense_ar_animation=bool(st.session_state.video_intense_ar_animation),
                provider=model_details.get("provider", ""),
                interactive_breakout=bool(st.session_state.video_interactive_breakout),
            )
            render_animation_idea_generator(
                api_key,
                postcard_image=stage_preview,
                source_id=st.session_state.get("video_source_id", ""),
            )
            apply_pending_field_update("video_prompt")
            st.text_area(
                "Animation prompt",
                key="video_prompt",
                height=130,
                placeholder="Example: Make the character wave, water splash forward, and small details come alive.",
            )
            _prv = model_details.get("provider", "")
            if _prv == "fal":
                _vid_ctx = "video_animation_seedance"
            elif _prv == "xAI":
                _vid_ctx = "video_animation_grok"
            else:
                _vid_ctx = "video_animation"
            render_prepare_prompt_controls("video_prompt", api_key, context=_vid_ctx)
            render_voice_input_controls("video_prompt", "Video prompt", api_key)
            with st.expander("Prompt", expanded=False):
                st.code(composed_prompt, language="text")

            generate_disabled = (
                not model_details["enabled"]
                or selected_source is None
                or stage_preview is None
                or is_running(_get_session_id())
                or (model_details["provider"] == "OpenAI" and not api_key)
                or (model_details["provider"] == "Google" and not gemini_api_key)
                or (model_details["provider"] == "xAI" and not xai_api_key)
                or (model_details["provider"] == "fal" and not fal_key)
            )

            # ── Lightweight render-time caption ─────────────────────────────
            # A nag banner was previously shown here pushing users to
            # drop duration to 4 s.  User explicitly rejected that —
            # they want 15 s and expect it to render in 45-90 s (the
            # historical Grok performance).  Keep a tiny caption with
            # the expected range but no warning / no label suffix on
            # the button.
            _btn_clip_secs = int(st.session_state.video_duration_seconds or 4)
            _btn_provider = model_details.get("provider", "")
            _btn_est_secs = {
                "OpenAI": 150 if _btn_clip_secs <= 8 else 210,
                "Google": 160 if _btn_clip_secs <= 4 else 200,
                # Grok at 480p: faster option per xAI docs.
                "xAI":    max(30, int(3.0 * _btn_clip_secs)),
                "Kling":  max(120, int(55 * _btn_clip_secs)),
                "fal":    max(90, int(45 * _btn_clip_secs)),
            }.get(_btn_provider, 180)

            def _human_wait_range(secs: int) -> str:
                lo = max(15, int(secs * 0.7))
                hi = int(secs * 1.4)
                def fmt(s: int) -> str:
                    if s < 60:
                        return f"{s}s"
                    m, r = divmod(s, 60)
                    return f"{m} min" if r < 15 else f"{m}½ min"
                return f"{fmt(lo)}–{fmt(hi)}"
            _btn_wait_str = _human_wait_range(_btn_est_secs)
            st.caption(f"⏱️ Expected render: ~{_btn_wait_str}")

            if st.button(
                "Generate AR animation",
                type="primary",
                width="stretch",
                disabled=generate_disabled,
            ):
                _gen_kwargs: dict[str, Any] = dict(
                    model_details=model_details,
                    selected_source=selected_source,
                    stage_reference=stage_preview,
                    prompt=composed_prompt,
                    duration_seconds=int(st.session_state.video_duration_seconds),
                    output_size=st.session_state.video_output_size,
                    chroma_key_name=st.session_state.video_chroma_key_color,
                    chroma_key_hex=chroma_hex,
                    motion_intensity=st.session_state.video_motion_intensity,
                    resolution_label=st.session_state.video_resolution,
                    loop_mode=bool(st.session_state.video_loop_mode),
                    ar_safe_framing=bool(st.session_state.video_ar_safe_framing),
                    asset_type=st.session_state.video_asset_type,
                    intense_ar_animation=bool(st.session_state.video_intense_ar_animation),
                    interactive_breakout=bool(st.session_state.video_interactive_breakout),
                    update_session_state=False,
                    video_output_dir=_vid_out,
                )
                # Per-provider expected duration + friendly label.
                # For Grok + Kling + Seedance, render time scales
                # roughly linearly with the requested clip length, so
                # we base the estimate on the *selected* duration
                # rather than a flat per-provider number.  Numbers
                # below are wall-clock seconds of render time per
                # second of output clip, median across our logs.
                # Sora + Veo fixate rendering time more by resolution
                # than by length, so those stay flat.
                _CLIP_SECS = int(st.session_state.video_duration_seconds or 4)
                _PROVIDER_EXPECTED_SECS: dict[str, int] = {
                    # Sora: ~90-180 s regardless of 4/8/12 s clip.
                    "OpenAI": 150 if _CLIP_SECS <= 8 else 210,
                    # Veo: ~2-3 min regardless of 4/8 s clip.
                    "Google": 160 if _CLIP_SECS <= 4 else 200,
                    # Grok at 480p (default): ~30-60 s for 15 s clips.
                    # 480p is xAI's "faster processing" option per their
                    # docs.  Calibrate to 3× clip_secs + 30 s overhead,
                    # floor at 30 s.
                    "xAI": max(30, int(3.0 * _CLIP_SECS)),
                    # Kling: ~45-60 s per s of output.
                    "Kling": max(120, int(55 * _CLIP_SECS)),
                    # Seedance: ~45 s per s of output.
                    "fal": max(90, int(45 * _CLIP_SECS)),
                }
                _PROVIDER_DISPLAY_NAMES = {
                    "OpenAI": "OpenAI Sora",
                    "Google": "Google Veo",
                    "xAI":    "xAI Grok",
                    "Kling":  "Kling",
                    "fal":    "Seedance",
                }
                _provider = model_details["provider"]
                if _provider == "Google":
                    _gen_kwargs["gemini_api_key"] = gemini_api_key
                    _target_fn = run_google_veo_generation
                elif _provider == "xAI":
                    _gen_kwargs["xai_api_key"] = xai_api_key
                    _target_fn = run_xai_grok_video_generation
                elif _provider == "Kling":
                    _gen_kwargs["kling_access_key"] = kling_access_key
                    _gen_kwargs["kling_secret_key"] = kling_secret_key
                    _target_fn = run_kling_video_generation
                elif _provider == "fal":
                    _gen_kwargs["fal_key"] = fal_key
                    _target_fn = run_seedance_video_generation
                else:
                    _gen_kwargs["api_key"] = api_key
                    _target_fn = run_openai_video_generation

                _expected_secs = _PROVIDER_EXPECTED_SECS.get(_provider, 180)
                _provider_display = _PROVIDER_DISPLAY_NAMES.get(
                    _provider, _provider or "Video model"
                )

                _extra_steps: list[dict[str, Any]] = []

                sid = _get_session_id()

                def _threaded_gen(
                    target_fn: Any = _target_fn,
                    gen_kwargs: dict[str, Any] = _gen_kwargs,
                    session_id: str = sid,
                ) -> dict[str, Any]:
                    def _status_cb(msg: str) -> None:
                        update_task_progress(session_id, msg)
                    with openai_status_updates(_status_cb):
                        return target_fn(**gen_kwargs)

                start_video_generation(
                    session_id=sid,
                    target_fn=_threaded_gen,
                    kwargs={},
                    extra_steps=_extra_steps,
                    expected_seconds=_expected_secs,
                    provider_label=_provider_display,
                    job_label="AR animation",
                )
                st.rerun()

    # ── MIDDLE COLUMN: previews + output + edit/extend ──────────────────────
    with video_layout[1]:
        with st.container(border=True):
            if st.session_state.show_video_gallery:
                render_video_full_gallery(all_video_runs)
            else:
                selected_video_run = get_selected_video_run(all_video_runs)

                # Show the extend panel at the TOP of the middle column so it is
                # immediately visible after clicking "Edit / extend" in the history —
                # no scrolling required.  A "✕ Close" button lets the user dismiss it
                # and return to the normal generation view.
                if selected_video_run:
                    if st.button("✕ Close extend panel", key="close_extend_panel", width="stretch"):
                        st.session_state.video_selected_animation_metadata_path = ""
                        st.rerun()
                    render_video_edit_extend_panel(
                        selected_video_run,
                        api_key=api_key,
                        gemini_api_key=gemini_api_key,
                        xai_api_key=xai_api_key,
                    )
                else:
                    render_section_heading("Video", "AR animation generator", "")

                    if stage_preview:
                        st.image(stage_preview, caption="AR stage preview with chroma-key sides", width="stretch")

                    _video_generation_monitor()

                    if st.session_state.latest_video_run:
                        render_latest_video_run(st.session_state.latest_video_run)
                    elif not is_running(_get_session_id()):
                        st.info("Generated animation previews and files will appear here.")

    # ── RIGHT COLUMN: gallery / history ─────────────────────────────────────
    with video_layout[2]:
        with st.container(border=True):
            st.markdown('<div class="pt-panel-title">Video history</div>', unsafe_allow_html=True)
            _vg_btn = (
                "Close full gallery" if st.session_state.show_video_gallery else "Open full gallery"
            )
            if st.button(_vg_btn, key="video_open_full_gallery", width="stretch"):
                st.session_state.show_video_gallery = not st.session_state.show_video_gallery
                st.rerun()
                st.caption(f"Folder: `{_vid_out.resolve()}`")

            saved_video_runs = [r for r in all_video_runs if r.get("bookmarked")]
            vid_tabs = st.tabs(["Recent", f"Saved ({len(saved_video_runs)})"])
            with vid_tabs[0]:
                render_recent_video_runs(video_runs, key_prefix="vid_recent", limit=10)
            with vid_tabs[1]:
                render_recent_video_runs(saved_video_runs, key_prefix="vid_saved", limit=20)


def _normalize_openai_video_status(video_job: Any) -> str:
    """OpenAI SDK may return status as str or enum; normalize for comparisons."""
    raw = getattr(video_job, "status", None)
    if raw is None:
        return ""
    if isinstance(raw, str):
        return raw.strip().lower()
    val = getattr(raw, "value", None)
    if val is not None:
        return str(val).strip().lower()
    return str(raw).strip().lower()


def _openai_video_job_error_message(video_job: Any) -> str:
    err = getattr(video_job, "error", None)
    if err is None:
        return ""
    if isinstance(err, dict):
        return str(err.get("message") or err.get("code") or err)
    msg = getattr(err, "message", None)
    code = getattr(err, "code", None)
    parts = [p for p in (code, msg) if p is not None]
    return " ".join(str(p) for p in parts) if parts else str(err)


_OPENAI_VIDEO_DONE_STATUSES = frozenset({"completed", "succeeded", "complete"})
_OPENAI_VIDEO_FAILED_STATUSES = frozenset({"failed", "cancelled", "canceled", "expired"})


def _mirror_animation_to_mp4s_folder(video_path: Path | str) -> None:
    """Duplicate canonical ``*_animation.mp4`` into repo-root ``MP4s/``.

    Best-effort only — must never disturb a successful generation.
    """
    try:
        mirror_animation_mp4_to_flat_archive(video_path)
    except Exception:
        pass


def run_openai_video_generation(
    api_key: str,
    model_details: dict[str, Any],
    selected_source: dict[str, Any],
    stage_reference: Image.Image,
    prompt: str,
    duration_seconds: int,
    output_size: str,
    chroma_key_name: str,
    chroma_key_hex: str,
    motion_intensity: str,
    resolution_label: str,
    loop_mode: bool,
    ar_safe_framing: bool,
    asset_type: str,
    intense_ar_animation: bool,
    export_paths: Any | None = None,
    metadata_overrides: dict[str, Any] | None = None,
    update_session_state: bool = True,
    video_output_dir: Path | None = None,
    **_kwargs: Any,
) -> dict[str, Any]:
    client = build_openai_client(api_key)
    base_name = "_".join(
        part
        for part in [
            selected_source.get("postcard_code", ""),
            selected_source.get("title", ""),
            "ar_animation",
        ]
        if part
    ) or "ar_postcard_animation"
    _vout = video_output_dir if video_output_dir is not None else OUTPUTS_VIDEO_DIR
    paths = export_paths or build_video_export_paths(base_name, output_dir=_vout)
    emit_openai_status("Saving AR stage reference...")
    stage_reference.save(paths.stage_reference_path, format="PNG")
    # Sora API only allows 4 / 8 / 12 second clips (SDK VideoSeconds). Clamp stale UI values.
    _sora_sec = int(duration_seconds)
    if str(model_details.get("api_model", "")).startswith("sora-2"):
        _sora_ok = (4, 8, 12)
        if _sora_sec not in _sora_ok:
            _lte = [x for x in _sora_ok if x <= _sora_sec]
            _sora_sec = max(_lte) if _lte else 12
            duration_seconds = _sora_sec
    emit_openai_status(
        f"Creating {model_details['label']} video job at {output_size}, {duration_seconds}s. "
        "Submitting to the API (first call may block up to ~5 minutes) — still working…"
    )
    video_job = call_openai_with_retry(
        "Sora video job creation",
        lambda: client.videos.create(
            model=model_details["api_model"],
            prompt=prompt,
            input_reference=paths.stage_reference_path,
            seconds=str(duration_seconds),
            size=output_size,
            timeout=300,
        ),
        max_attempts=2,
    )

    video_id = getattr(video_job, "id", "")
    if not video_id:
        raise RuntimeError("Sora video job did not return a video id.")

    status_norm = _normalize_openai_video_status(video_job) or "queued"
    started_at = time.time()
    _SORA_TYPICAL_SECS = 150.0  # median Sora-2 job ~2.5 min
    _SORA_PHASES = {
        "queued":     "Queued with Sora — waiting for a slot.",
        "preparing":  "Sora picked up the job and is preparing your scene.",
        "in_progress":"Rendering frames — this is where most of the wait happens.",
        "processing": "Rendering frames — this is where most of the wait happens.",
        "running":    "Rendering frames — this is where most of the wait happens.",
        "finalizing": "Encoding the MP4 — almost there.",
    }
    while status_norm not in _OPENAI_VIDEO_DONE_STATUSES:
        elapsed_secs = time.time() - started_at
        elapsed = format_elapsed_time(elapsed_secs)
        prog = getattr(video_job, "progress", None)
        # Prefer Sora's own percentage if provided — it's authoritative.
        if isinstance(prog, int) and prog > 0:
            phase_text = f"Sora reports {prog}% complete — rendering your frames."
        else:
            phase_from_api = _SORA_PHASES.get(status_norm)
            if phase_from_api:
                phase_text = phase_from_api
            else:
                # Phase-by-elapsed fallback, mirrors the Grok UX so
                # opaque ``queued``/``in_progress`` stretches still feel
                # like forward motion.
                ratio = elapsed_secs / _SORA_TYPICAL_SECS
                if ratio < 0.15:
                    phase_text = "Queued with Sora — waiting for a slot."
                elif ratio < 0.35:
                    phase_text = "Sora picked up the job and is preparing your scene."
                elif ratio < 0.80:
                    phase_text = "Rendering frames — this is where most of the wait happens."
                elif ratio < 1.20:
                    phase_text = "Encoding the MP4 — almost there."
                else:
                    phase_text = "Taking a little longer than usual — still working, no action needed."
        emit_openai_status(f"{phase_text} · elapsed {elapsed}")
        if status_norm in _OPENAI_VIDEO_FAILED_STATUSES:
            err_msg = _openai_video_job_error_message(video_job)
            raise RuntimeError(
                f"Sora video job ended with status `{status_norm}`."
                + (f" {err_msg}" if err_msg else "")
            )
        if time.time() - started_at > 1800:
            raise RuntimeError(
                "Sora video job is still running after 30 minutes. Try checking the OpenAI dashboard or generating a shorter/lower-resolution clip."
            )
        time.sleep(5)
        video_job = call_openai_with_retry(
            "Sora video status check",
            lambda: client.videos.retrieve(video_id, timeout=120),
            max_attempts=3,
        )
        status_norm = _normalize_openai_video_status(video_job) or status_norm

    emit_openai_status(f"Sora job `{video_id}` completed. Downloading video...")
    content = call_openai_with_retry(
        "Sora video download",
        lambda: client.videos.download_content(video_id, variant="video", timeout=300),
        max_attempts=3,
    )
    content.write_to_file(paths.video_path)
    _mirror_animation_to_mp4s_folder(paths.video_path)
    emit_openai_status("Saving thumbnail and metadata...")
    try:
        thumbnail = client.videos.download_content(video_id, variant="thumbnail", timeout=120)
        thumbnail.write_to_file(paths.thumbnail_path)
    except Exception:
        stage_reference.save(paths.thumbnail_path, format="PNG")

    metadata_payload = {
        "timestamp": paths.timestamp,
        "design_surface": "video_animation",
        "generation_mode": "video_ar_animation",
        "generation_folder_name": paths.folder_name,
        "generation_folder_path": str(paths.generation_dir.resolve()),
        "file_base": paths.file_base,
        "model_label": model_details["label"],
        "provider": model_details["provider"],
        "api_model": model_details["api_model"],
        "video_id": video_id,
        "video_status": status_norm or "completed",
        "duration_seconds": duration_seconds,
        "motion_intensity": motion_intensity,
        "camera_motion": "None",
        "resolution_label": resolution_label,
        "output_size": output_size,
        "chroma_key_name": chroma_key_name,
        "chroma_key_hex": chroma_key_hex,
        "loop_mode": loop_mode,
        "ar_safe_framing": ar_safe_framing,
        "asset_type": asset_type,
        "product_type": asset_type,
        "intense_ar_animation": intense_ar_animation,
        "prompt": prompt,
        "selected_source": selected_source,
        "stage_reference_path": str(paths.stage_reference_path.resolve()),
        "output_paths": [str(paths.video_path.resolve())],
        "thumbnail_path": str(paths.thumbnail_path.resolve()),
        "metadata_path": str(paths.metadata_path.resolve()),
        "contained_files": sorted(
            [
                paths.stage_reference_path.name,
                paths.video_path.name,
                paths.thumbnail_path.name,
                paths.metadata_path.name,
            ]
        ),
    }
    if metadata_overrides:
        metadata_payload.update(metadata_overrides)
    save_generation_metadata(paths.metadata_path, metadata_payload)
    result = {
        "generation_folder_path": str(paths.generation_dir.resolve()),
        "video_path": str(paths.video_path.resolve()),
        "thumbnail_path": str(paths.thumbnail_path.resolve()),
        "stage_reference_path": str(paths.stage_reference_path.resolve()),
        "metadata_path": str(paths.metadata_path.resolve()),
        "metadata": metadata_payload,
    }
    if update_session_state:
        st.session_state.latest_video_run = result
        st.session_state.status_message = f"Saved AR animation into {paths.generation_dir.resolve()}."
        st.session_state.status_level = "success"
    return result


def run_google_veo_generation(
    gemini_api_key: str,
    model_details: dict[str, Any],
    selected_source: dict[str, Any],
    stage_reference: Image.Image,
    prompt: str,
    duration_seconds: int,
    output_size: str,
    chroma_key_name: str,
    chroma_key_hex: str,
    motion_intensity: str,
    resolution_label: str,
    loop_mode: bool,
    ar_safe_framing: bool,
    asset_type: str,
    intense_ar_animation: bool,
    export_paths: Any | None = None,
    metadata_overrides: dict[str, Any] | None = None,
    update_session_state: bool = True,
    video_output_dir: Path | None = None,
    **_kwargs: Any,
) -> dict[str, Any]:
    try:
        from google import genai
        from google.genai import types
    except ImportError as exc:
        raise RuntimeError(
            "Veo needs the Google GenAI SDK. Run `pip install -r requirements.txt`, "
            "then restart Streamlit."
        ) from exc

    base_name = "_".join(
        part
        for part in [
            selected_source.get("postcard_code", ""),
            selected_source.get("title", ""),
            "veo_ar_animation",
        ]
        if part
    ) or "veo_ar_postcard_animation"
    _vout = video_output_dir if video_output_dir is not None else OUTPUTS_VIDEO_DIR
    paths = export_paths or build_video_export_paths(base_name, output_dir=_vout)

    # Write metadata immediately — before saving the stage reference or making any
    # API call — so the folder always has a record even if Streamlit interrupts
    # the script mid-run (which would leave an orphaned folder with no metadata).
    pending_metadata_payload = {
        "timestamp": paths.timestamp,
        "design_surface": "video_animation",
        "generation_mode": "video_ar_animation",
        "generation_folder_name": paths.folder_name,
        "generation_folder_path": str(paths.generation_dir.resolve()),
        "file_base": paths.file_base,
        "model_label": model_details["label"],
        "provider": model_details["provider"],
        "api_model": model_details["api_model"],
        "video_status": "running",
        "duration_seconds": duration_seconds,
        "motion_intensity": motion_intensity,
        "camera_motion": "None",
        "resolution_label": resolution_label,
        "output_size": output_size,
        "chroma_key_name": chroma_key_name,
        "chroma_key_hex": chroma_key_hex,
        "loop_mode": loop_mode,
        "ar_safe_framing": ar_safe_framing,
        "asset_type": asset_type,
        "product_type": asset_type,
        "intense_ar_animation": intense_ar_animation,
        "prompt": prompt,
        "selected_source": selected_source,
        "stage_reference_path": str(paths.stage_reference_path.resolve()),
        "output_paths": [],
        "thumbnail_path": str(paths.thumbnail_path.resolve()),
        "metadata_path": str(paths.metadata_path.resolve()),
        "contained_files": sorted(
            [
                paths.stage_reference_path.name,
                paths.metadata_path.name,
            ]
        ),
    }
    if metadata_overrides:
        pending_metadata_payload.update(metadata_overrides)
    save_generation_metadata(paths.metadata_path, pending_metadata_payload)

    try:
        emit_openai_status("Saving AR stage reference for Veo...")
        stage_reference.save(paths.stage_reference_path, format="PNG")

        client = genai.Client(api_key=gemini_api_key)
        resolution_value = "4k" if resolution_label == "4K" else resolution_label
        veo_aspect = str(_kwargs.get("veo_aspect_ratio", "16:9"))
        config = types.GenerateVideosConfig(
            number_of_videos=1,
            duration_seconds=duration_seconds,
            aspect_ratio=veo_aspect,
            resolution=resolution_value,
        )
        stage_image = types.Image.from_file(location=str(paths.stage_reference_path))

        emit_openai_status(
            f"Creating {model_details['label']} job at {resolution_label}. "
            "This can take a few minutes."
        )
        operation = _run_google_video_operation_with_retry(
            create_operation=lambda: client.models.generate_videos(
                model=model_details["api_model"],
                prompt=prompt,
                image=stage_image,
                config=config,
            ),
            poll_operation=lambda current_operation: client.operations.get(current_operation),
            model_label=model_details["label"],
            action_label=f"{model_details['label']} job",
            metadata_payload=pending_metadata_payload,
            metadata_path=paths.metadata_path,
        )

        generated_videos = getattr(getattr(operation, "response", None), "generated_videos", None) or []
        if not generated_videos:
            raise RuntimeError("Veo finished, but did not return a generated video.")

        emit_openai_status(f"{model_details['label']} job completed. Downloading video...")
        generated_video = generated_videos[0]
        client.files.download(file=generated_video.video)
        generated_video.video.save(str(paths.video_path))
        _mirror_animation_to_mp4s_folder(paths.video_path)
        stage_reference.save(paths.thumbnail_path, format="PNG")

        metadata_payload = {
            **pending_metadata_payload,
            "video_status": "completed",
            "google_video_reference": generated_video.video.model_dump(exclude_none=True)
            if hasattr(generated_video.video, "model_dump")
            else {},
            "output_paths": [str(paths.video_path.resolve())],
            "contained_files": sorted(
                [
                    paths.stage_reference_path.name,
                    paths.video_path.name,
                    paths.thumbnail_path.name,
                    paths.metadata_path.name,
                ]
            ),
        }
        save_generation_metadata(paths.metadata_path, metadata_payload)
    except Exception as exc:
        _mark_video_metadata_failed(paths.metadata_path, pending_metadata_payload, exc)
        raise

    result = {
        "generation_folder_path": str(paths.generation_dir.resolve()),
        "video_path": str(paths.video_path.resolve()),
        "thumbnail_path": str(paths.thumbnail_path.resolve()),
        "stage_reference_path": str(paths.stage_reference_path.resolve()),
        "metadata_path": str(paths.metadata_path.resolve()),
        "metadata": metadata_payload,
    }
    if update_session_state:
        st.session_state.latest_video_run = result
        st.session_state.status_message = f"Saved AR animation into {paths.generation_dir.resolve()}."
        st.session_state.status_level = "success"
    return result


def _xai_http_error_detail(resp: Any) -> str:
    """Extract a readable message from an xAI HTTP error response.

    xAI uses two different error envelopes depending on the endpoint:
    - chat-style:  ``{"error": {"code": "...", "message": "..."}}``
    - video-style: ``{"code": "...", "error": "<plain message>", "usage": {...}}``

    The video shape was previously falling through to a raw ``json.dumps``
    of the full payload, which is what dropped the entire blob (including
    ``cost_in_usd_ticks``) into the user-visible error string.
    """
    try:
        data = resp.json()
        if isinstance(data, dict):
            err = data.get("error")
            if isinstance(err, dict):
                code = err.get("code", "")
                msg = err.get("message", "")
                if code or msg:
                    combined = f"{code}: {msg}".strip(": ").strip()
                    return combined[:2000]
            if isinstance(err, str) and err.strip():
                top_code = data.get("code")
                if isinstance(top_code, str) and top_code.strip():
                    return f"{top_code.strip()}: {err.strip()}"[:2000]
                return err.strip()[:2000]
            for key in ("detail", "message", "msg"):
                val = data.get(key)
                if isinstance(val, str) and val.strip():
                    return val.strip()[:2000]
            return json.dumps(data, ensure_ascii=False)[:2000]
    except Exception:
        pass
    text = (getattr(resp, "text", None) or "").strip()
    return text[:2000] if text else "(empty response body)"


def _raise_xai_http(resp: Any, context: str) -> None:
    code = getattr(resp, "status_code", "?")
    detail = _xai_http_error_detail(resp)
    raise RuntimeError(f"{context} (HTTP {code}): {detail}")


def _xai_response_indicates_moderation(resp: Any) -> bool:
    """True if an xAI HTTP error response is a content-moderation rejection.

    xAI uses HTTP 400 with ``error: "Generated video rejected by content
    moderation."`` (plain string) for post-generation rejections, and a
    similar string for prompt rejections at submission time. We check the
    JSON body rather than the status code alone because 400 also covers
    legitimate client errors (bad params).
    """
    try:
        data = resp.json()
    except Exception:
        return False
    if not isinstance(data, dict):
        return False
    err = data.get("error")
    candidates: list[str] = []
    if isinstance(err, str):
        candidates.append(err)
    elif isinstance(err, dict):
        for key in ("message", "code"):
            val = err.get(key)
            if isinstance(val, str):
                candidates.append(val)
    for key in ("detail", "message", "msg", "code"):
        val = data.get(key)
        if isinstance(val, str):
            candidates.append(val)
    blob = " ".join(candidates).lower()
    return "moderation" in blob or "rejected by content" in blob


def _xai_response_billed_usd(resp: Any) -> float | None:
    """Pull ``usage.cost_in_usd_ticks`` from an xAI response, in USD.

    xAI tick scale: 1 USD = 1e9 ticks. Returns None if the field is
    missing or unparseable.
    """
    try:
        data = resp.json()
    except Exception:
        return None
    if not isinstance(data, dict):
        return None
    usage = data.get("usage")
    if not isinstance(usage, dict):
        return None
    ticks = usage.get("cost_in_usd_ticks")
    try:
        return float(ticks) / 1_000_000_000.0 if ticks is not None else None
    except (TypeError, ValueError):
        return None


# HTTP status codes from xAI that are safe/useful to retry.
# 400 is intentionally excluded: a 400 from xAI means a bad request (wrong
# param, unsupported value, content moderation rejection, etc.) — retrying
# it just wastes 15 s of backoff and, for content-moderation cases, can
# even rebill the job.
_XAI_RETRYABLE_STATUS_CODES: tuple[int, ...] = (408, 409, 425, 429, 500, 502, 503, 504)


def _xai_request_with_retry(
    method: str,
    url: str,
    *,
    headers: dict[str, str] | None = None,
    json_payload: dict[str, Any] | None = None,
    timeout: int | float = 60,
    max_attempts: int = 4,
    context: str = "xAI request",
    retryable_status: tuple[int, ...] = _XAI_RETRYABLE_STATUS_CODES,
) -> Any:
    """Issue an HTTP request to xAI with retries for transient failures.

    Retries on DNS resolution / connection / timeout errors and on transient HTTP
    status codes (e.g. 429, 502, 503, 504). On exhausted retries for a network
    error, raises ``RuntimeError`` with context so the user sees a clean message
    instead of a raw ``NameResolutionError``. HTTP responses that are not retried
    are returned to the caller, which is responsible for deciding whether to call
    ``_raise_xai_http``.
    """
    import requests as _requests

    last_exc: Exception | None = None
    for attempt in range(1, max_attempts + 1):
        try:
            resp = _requests.request(
                method.upper(),
                url,
                headers=headers,
                json=json_payload,
                timeout=timeout,
            )
        except (
            _requests.exceptions.ConnectionError,
            _requests.exceptions.Timeout,
            _requests.exceptions.ChunkedEncodingError,
        ) as exc:
            last_exc = exc
            if attempt >= max_attempts:
                raise RuntimeError(
                    f"{context} could not reach api.x.ai after {max_attempts} attempts. "
                    f"Last error: {exc}. Check your internet/DNS and try again."
                ) from exc
            sleep_s = min(2 ** (attempt - 1), 8)
            try:
                emit_openai_status(
                    f"{context}: network error (attempt {attempt}/{max_attempts}) — "
                    f"{exc.__class__.__name__}. Retrying in {sleep_s}s..."
                )
            except Exception:
                pass
            time.sleep(sleep_s)
            continue

        if resp.ok:
            return resp
        if resp.status_code in retryable_status and attempt < max_attempts:
            sleep_s = min(2 ** (attempt - 1), 15)
            try:
                emit_openai_status(
                    f"{context}: HTTP {resp.status_code} (attempt {attempt}/{max_attempts}). "
                    f"Retrying in {sleep_s}s..."
                )
            except Exception:
                pass
            time.sleep(sleep_s)
            continue
        return resp

    if last_exc is not None:
        raise last_exc
    raise RuntimeError(f"{context} failed before any attempt could start.")


def _xai_download_with_retry(
    url: str,
    *,
    timeout: int | float = 300,
    max_attempts: int = 4,
    context: str = "xAI video download",
) -> Any:
    """Download a (typically binary) URL from xAI with retries on connection errors."""
    import requests as _requests

    last_exc: Exception | None = None
    for attempt in range(1, max_attempts + 1):
        try:
            resp = _requests.get(url, timeout=timeout)
        except (
            _requests.exceptions.ConnectionError,
            _requests.exceptions.Timeout,
            _requests.exceptions.ChunkedEncodingError,
        ) as exc:
            last_exc = exc
            if attempt >= max_attempts:
                raise RuntimeError(
                    f"{context} could not complete after {max_attempts} attempts. "
                    f"Last error: {exc}."
                ) from exc
            sleep_s = min(2 ** (attempt - 1), 8)
            try:
                emit_openai_status(
                    f"{context}: network error (attempt {attempt}/{max_attempts}). "
                    f"Retrying in {sleep_s}s..."
                )
            except Exception:
                pass
            time.sleep(sleep_s)
            continue

        if resp.ok:
            return resp
        if resp.status_code in (408, 429, 500, 502, 503, 504) and attempt < max_attempts:
            sleep_s = min(2 ** (attempt - 1), 15)
            try:
                emit_openai_status(
                    f"{context}: HTTP {resp.status_code} (attempt {attempt}/{max_attempts}). "
                    f"Retrying in {sleep_s}s..."
                )
            except Exception:
                pass
            time.sleep(sleep_s)
            continue
        return resp

    if last_exc is not None:
        raise last_exc
    raise RuntimeError(f"{context} failed before any attempt could start.")


_XAI_STATUS_HUMAN_PHASES: dict[str, str] = {
    "queued":     "Queued in xAI's video service — your turn is coming up.",
    "pending":    "xAI picked up the job and is preparing your scene.",
    "preparing":  "xAI picked up the job and is preparing your scene.",
    "processing": "Rendering frames — this is where most of the wait happens.",
    "rendering":  "Rendering frames — this is where most of the wait happens.",
    "encoding":   "Encoding the MP4 — almost there.",
    "finalizing": "Encoding the MP4 — almost there.",
}


def _xai_human_phase_label(status: str, elapsed_secs: float, typical_secs: float = 180.0) -> str:
    """Map raw xAI job status + elapsed time to an encouraging user-facing line.

    When the API status is opaque (``pending`` sticks for 2 min on most
    Grok jobs), we progress through phases by elapsed time so the user
    feels forward motion even when xAI's status field hasn't updated.
    """
    status_norm = (status or "").strip().lower()
    # If xAI reports a specific phase we trust it.
    if status_norm in _XAI_STATUS_HUMAN_PHASES and status_norm not in {"pending", "queued"}:
        return _XAI_STATUS_HUMAN_PHASES[status_norm]

    # Otherwise phase-by-elapsed so the message progresses visibly.
    ratio = elapsed_secs / max(1.0, typical_secs)
    if ratio < 0.12:
        return "Queued in xAI's video service — your turn is coming up."
    if ratio < 0.30:
        return "xAI picked up the job and is preparing your scene."
    if ratio < 0.75:
        return "Rendering frames — this is where most of the wait happens."
    if ratio < 1.10:
        return "Encoding the MP4 — almost there."
    return "Taking a little longer than usual — still working, no action needed."


def _poll_xai_video(
    xai_api_key: str,
    request_id: str,
    model_label: str,
    metadata_payload: dict[str, Any],
    metadata_path: Path,
    timeout_seconds: int = 900,
    poll_interval: int = 2,
    typical_seconds: int = 180,
) -> dict[str, Any]:
    """Poll the xAI videos endpoint until the job completes or times out.

    ``poll_interval`` defaults to 2 s because Grok jobs can flip from
    ``pending`` to ``done`` in a single wall-clock second for short
    clips; a 5 s interval meant that a 30 s job often waited an extra
    4-5 s on our side before we noticed it had finished.  2 s keeps
    api.x.ai usage well under their per-minute limits even for the
    longest (15 s) jobs while shaving up to 3 s off every completion.
    """
    headers = {
        "Authorization": f"Bearer {xai_api_key}",
        "Accept": "application/json",
    }
    poll_url = f"https://api.x.ai/v1/videos/{request_id}"
    started_at = time.time()
    first_poll = True
    while True:
        elapsed_secs = time.time() - started_at
        elapsed = format_elapsed_time(elapsed_secs)
        if first_poll:
            first_poll = False
            time.sleep(1.0)

        resp = _xai_request_with_retry(
            "GET",
            poll_url,
            headers=headers,
            timeout=60,
            max_attempts=5,
            context=f"xAI video status poll for `{request_id}`",
        )
        if not resp.ok:
            if _xai_response_indicates_moderation(resp):
                billed = _xai_response_billed_usd(resp)
                billed_note = (
                    f" (xAI still billed approximately ${billed:.2f} for the rejected output)"
                    if billed is not None
                    else ""
                )
                raise RuntimeError(
                    "xAI's content moderation rejected the generated video"
                    f"{billed_note}. Try editing the prompt or reference image — "
                    "swapping out elements that could read as risky (people in revealing "
                    "outfits, alcohol close-ups, weapons, branded characters, real people, "
                    "minors) usually clears it. The reference image itself can also trip "
                    "moderation even when the prompt is fine."
                )
            _raise_xai_http(resp, f"xAI video status poll for `{request_id}`")

        try:
            data = resp.json()
        except Exception as exc:
            raise RuntimeError(
                f"xAI returned non-JSON while polling video `{request_id}`: {exc}"
            ) from exc

        status = data.get("status", "pending")

        if status == "done":
            return data
        if status == "failed":
            err = data.get("error")
            err_text_parts: list[str] = []
            code = ""
            msg = ""
            if isinstance(err, dict):
                code = err.get("code", "") or ""
                msg = err.get("message", "") or ""
                err_text_parts.extend([code, msg])
            elif isinstance(err, str):
                msg = err
                err_text_parts.append(err)
            err_blob = " ".join(p for p in err_text_parts if p).lower()
            if "moderation" in err_blob or "rejected by content" in err_blob:
                raise RuntimeError(
                    "xAI's content moderation rejected the generated video. "
                    "Try editing the prompt or reference image — swapping out elements "
                    "that could read as risky (revealing outfits, alcohol close-ups, "
                    "weapons, branded characters, real people, minors) usually clears it."
                )
            if code or msg:
                raise RuntimeError(f"Grok Video generation failed [{code}]: {msg}".strip())
            raise RuntimeError("Grok Video generation failed (no error details from API).")
        if status == "expired":
            raise RuntimeError("Grok Video job expired; start a new generation.")
        if time.time() - started_at > timeout_seconds:
            raise RuntimeError(f"{model_label} job still running after {timeout_seconds // 60} minutes.")

        phase_text = _xai_human_phase_label(status, elapsed_secs, float(typical_seconds))
        emit_openai_status(f"{phase_text} · elapsed {elapsed}")
        metadata_payload["video_status"] = status
        save_generation_metadata(metadata_path, metadata_payload)
        time.sleep(poll_interval)


def run_xai_grok_video_generation(
    xai_api_key: str,
    model_details: dict[str, Any],
    selected_source: dict[str, Any],
    stage_reference: Image.Image,
    prompt: str,
    duration_seconds: int,
    output_size: str,
    chroma_key_name: str,
    chroma_key_hex: str,
    motion_intensity: str,
    resolution_label: str,
    loop_mode: bool,
    ar_safe_framing: bool,
    asset_type: str,
    intense_ar_animation: bool,
    export_paths: Any | None = None,
    metadata_overrides: dict[str, Any] | None = None,
    update_session_state: bool = True,
    video_output_dir: Path | None = None,
    **_kwargs: Any,
) -> dict[str, Any]:
    base_name = "_".join(
        part
        for part in [
            selected_source.get("postcard_code", ""),
            selected_source.get("title", ""),
            "grok_ar_animation",
        ]
        if part
    ) or "grok_ar_postcard_animation"
    _vout = video_output_dir if video_output_dir is not None else OUTPUTS_VIDEO_DIR
    paths = export_paths or build_video_export_paths(base_name, output_dir=_vout)

    grok_prompt = prompt
    if len(grok_prompt) > XAI_PROMPT_CHAR_LIMIT:
        grok_prompt = grok_prompt[:XAI_PROMPT_CHAR_LIMIT]

    pending_metadata_payload = {
        "timestamp": paths.timestamp,
        "design_surface": "video_animation",
        "generation_mode": "video_ar_animation",
        "generation_folder_name": paths.folder_name,
        "generation_folder_path": str(paths.generation_dir.resolve()),
        "file_base": paths.file_base,
        "model_label": model_details["label"],
        "provider": model_details["provider"],
        "api_model": model_details["api_model"],
        "video_status": "running",
        "duration_seconds": duration_seconds,
        "motion_intensity": motion_intensity,
        "camera_motion": "None",
        "resolution_label": resolution_label,
        "output_size": output_size,
        "chroma_key_name": chroma_key_name,
        "chroma_key_hex": chroma_key_hex,
        "loop_mode": loop_mode,
        "ar_safe_framing": ar_safe_framing,
        "asset_type": asset_type,
        "product_type": asset_type,
        "intense_ar_animation": intense_ar_animation,
        "prompt": grok_prompt,
        "selected_source": selected_source,
        "stage_reference_path": str(paths.stage_reference_path.resolve()),
        "output_paths": [],
        "thumbnail_path": str(paths.thumbnail_path.resolve()),
        "metadata_path": str(paths.metadata_path.resolve()),
        "contained_files": sorted(
            [
                paths.stage_reference_path.name,
                paths.metadata_path.name,
            ]
        ),
    }
    if metadata_overrides:
        pending_metadata_payload.update(metadata_overrides)
    save_generation_metadata(paths.metadata_path, pending_metadata_payload)

    try:
        emit_openai_status("Saving AR stage reference for Grok Video...")
        # Keep the archival PNG on disk (lossless for design review),
        # but DO NOT send this PNG to xAI — the full 1792×1024 PNG is
        # 2-5 MB → ~3-7 MB base64 payload → 4-8 s upload on residential
        # internet.  That single upload was the largest avoidable
        # contributor to the "Grok took 5 min" regression the user
        # reported.
        stage_reference.save(paths.stage_reference_path, format="PNG")

        # ── Grok aspect ratio — match the selected output size ──────
        # Use the user-selected output_size (e.g. "1280x720") to derive
        # the correct aspect ratio string for the xAI API.  Defaults to
        # "16:9" (landscape) which matches the 1280x720 and 848x480 size
        # options.  An explicit override can still be passed via _kwargs.
        xai_aspect = str(_kwargs.get("xai_aspect_ratio", "16:9"))

        # ── Compute per-experience AR overlay scale values ────────────
        try:
            from chroma_pipeline import CHROMA_CANVAS_SCENE_SCALE_DEFAULT as _SS
            _art_w, _art_h = stage_reference.size
            _canvas_w, _canvas_h = _art_w, _art_h  # stage already IS the canvas
            _computed_overlay_transform = {
                "scale_x": round(_canvas_w / max(1, _art_w), 4),
                "scale_y": round(_canvas_h / max(1, _art_h), 4),
            }
        except Exception as _ot_err:
            logging.warning("Could not compute overlay_transform: %s", _ot_err)
            _computed_overlay_transform = {}

        # ── Send a JPEG reference image to xAI ───────────────────────
        # Resize to the actual output dimensions so the aspect ratio of
        # the input matches the requested output (avoids distortion).
        _xai_payload_img = stage_reference
        try:
            from video_pipeline import parse_video_size as _parse_vs
            _target_w, _target_h = _parse_vs(output_size)
            if _xai_payload_img.size != (_target_w, _target_h):
                _xai_payload_img = _xai_payload_img.convert("RGB")
                _xai_payload_img = _xai_payload_img.resize(
                    (_target_w, _target_h), Image.LANCZOS
                )
            elif _xai_payload_img.mode != "RGB":
                _xai_payload_img = _xai_payload_img.convert("RGB")
        except Exception as _resize_err:
            logging.warning(
                "xAI payload resize failed, falling back to original: %s",
                _resize_err,
            )
            _xai_payload_img = stage_reference.convert("RGB")

        buffer = BytesIO()
        _xai_payload_img.save(buffer, format="JPEG", quality=92, optimize=True)
        image_b64 = base64.b64encode(buffer.getvalue()).decode("ascii")
        image_data_uri = f"data:image/jpeg;base64,{image_b64}"

        clamped_duration = max(1, min(duration_seconds, 15))
        emit_openai_status(
            f"Creating {model_details['label']} job at {resolution_label} for {clamped_duration}s…"
        )

        headers = {
            "Content-Type": "application/json",
            "Authorization": f"Bearer {xai_api_key}",
        }
        payload = {
            "model": model_details["api_model"],
            "prompt": grok_prompt,
            "image": {"url": image_data_uri},
            "duration": clamped_duration,
            "aspect_ratio": xai_aspect,
            "resolution": resolution_label.lower(),
        }
        resp = _xai_request_with_retry(
            "POST",
            "https://api.x.ai/v1/videos/generations",
            headers=headers,
            json_payload=payload,
            timeout=120,
            context="xAI video generation (POST /v1/videos/generations)",
        )
        if not resp.ok:
            if _xai_response_indicates_moderation(resp):
                raise RuntimeError(
                    "xAI's content moderation rejected this request before generation started. "
                    "Try editing the prompt or reference image — swapping out elements that "
                    "could read as risky (revealing outfits, alcohol close-ups, weapons, "
                    "branded characters, real people, minors) usually clears it."
                )
            _raise_xai_http(resp, "xAI video generation (POST /v1/videos/generations)")
        request_id = resp.json().get("request_id")
        if not request_id:
            raise RuntimeError("xAI did not return a request_id.")

        pending_metadata_payload["xai_request_id"] = request_id
        save_generation_metadata(paths.metadata_path, pending_metadata_payload)

        # Hand the poll loop a duration-aware ``typical_seconds`` so
        # the phased message template lines up with reality — a 4 s
        # clip should read "almost there" around the 60 s mark, not
        # at the 3 min mark a flat 180 s default would imply.
        # Typical-seconds budget for the poll loop's phased progress.
        # At 480p (xAI's faster option): target 3×clip_secs, floor 30 s.
        # 15 s clip ≈ 45 s typical; 8 s clip ≈ 30 s typical.
        _grok_typical = max(30, int(3.0 * clamped_duration))
        data = _poll_xai_video(
            xai_api_key=xai_api_key,
            request_id=request_id,
            model_label=model_details["label"],
            metadata_payload=pending_metadata_payload,
            metadata_path=paths.metadata_path,
            typical_seconds=_grok_typical,
        )

        video_url = data.get("video", {}).get("url", "")
        video_duration = data.get("video", {}).get("duration")
        if not video_url:
            raise RuntimeError("Grok Video finished but did not return a video URL.")

        emit_openai_status(f"{model_details['label']} job completed. Downloading video...")
        video_response = _xai_download_with_retry(
            video_url,
            timeout=300,
            context="Download video from xAI URL",
        )
        if not video_response.ok:
            _raise_xai_http(video_response, "Download video from xAI URL")
        paths.video_path.write_bytes(video_response.content)
        _mirror_animation_to_mp4s_folder(paths.video_path)
        stage_reference.save(paths.thumbnail_path, format="PNG")

        metadata_payload = {
            **pending_metadata_payload,
            "video_status": "completed",
            "xai_video_url": video_url,
            "xai_video_duration": video_duration,
            "ar_stabilized": ar_safe_framing,
            "output_paths": [str(paths.video_path.resolve())],
            "contained_files": sorted(
                [
                    paths.stage_reference_path.name,
                    paths.video_path.name,
                    paths.thumbnail_path.name,
                    paths.metadata_path.name,
                ]
            ),
        }
        save_generation_metadata(paths.metadata_path, metadata_payload)
    except Exception as exc:
        _mark_video_metadata_failed(paths.metadata_path, pending_metadata_payload, exc)
        raise

    result = {
        "generation_folder_path": str(paths.generation_dir.resolve()),
        "video_path": str(paths.video_path.resolve()),
        "thumbnail_path": str(paths.thumbnail_path.resolve()),
        "stage_reference_path": str(paths.stage_reference_path.resolve()),
        "metadata_path": str(paths.metadata_path.resolve()),
        "metadata": metadata_payload,
        # Carry computed AR overlay scale values so the plane editor pre-populates
        # with the correct values for the square canvas (scale_x ≈ 2.39, scale_y ≈ 1.818).
        "overlay_transform_computed": _computed_overlay_transform,
    }
    if update_session_state:
        st.session_state.latest_video_run = result
        st.session_state.status_message = f"Saved AR animation into {paths.generation_dir.resolve()}."
        st.session_state.status_level = "success"
    return result


def _generate_kling_jwt(access_key: str, secret_key: str) -> str:
    """Generate a short-lived JWT token for Kling API authentication."""
    import time as _time
    import jwt as _jwt

    headers = {"alg": "HS256", "typ": "JWT"}
    payload = {
        "iss": access_key,
        "exp": int(_time.time()) + 1800,
        "nbf": int(_time.time()) - 5,
    }
    return _jwt.encode(payload, secret_key, headers=headers)


KLING_API_BASE = "https://api-singapore.klingai.com"


def _poll_kling_video(
    access_key: str,
    secret_key: str,
    task_id: str,
    model_label: str,
    metadata_payload: dict[str, Any],
    metadata_path: Path,
    max_wait: int = 600,
    interval: int = 8,
) -> dict[str, Any]:
    """Poll Kling image2video task until succeed/fail or timeout."""
    import requests as _requests
    import time as _time

    deadline = _time.time() + max_wait
    started_at = _time.time()
    _KLING_TYPICAL_SECS = 300.0  # Kling averages ~5 min
    while _time.time() < deadline:
        token = _generate_kling_jwt(access_key, secret_key)
        resp = _requests.get(
            f"{KLING_API_BASE}/v1/videos/image2video/{task_id}",
            headers={"Authorization": f"Bearer {token}"},
            timeout=30,
        )
        if not resp.ok:
            raise RuntimeError(
                f"Kling poll failed (HTTP {resp.status_code}): {resp.text[:300]}"
            )
        body = resp.json()
        data = body.get("data", body)
        status = data.get("task_status", "")

        if status == "succeed":
            return data
        if status in ("failed", "error"):
            msg = data.get("task_status_msg", "Unknown error")
            raise RuntimeError(f"{model_label} generation failed: {msg}")

        elapsed_secs = _time.time() - started_at
        elapsed = format_elapsed_time(elapsed_secs)
        ratio = elapsed_secs / _KLING_TYPICAL_SECS
        if ratio < 0.15:
            phase_text = "Queued with Kling — waiting for a GPU slot."
        elif ratio < 0.40:
            phase_text = "Kling is preparing your scene."
        elif ratio < 0.85:
            phase_text = "Rendering frames — Kling usually wraps up around 5 min."
        elif ratio < 1.20:
            phase_text = "Encoding the MP4 — almost there."
        else:
            phase_text = "Taking a little longer than usual — still working, no action needed."
        emit_openai_status(f"{phase_text} · elapsed {elapsed}")
        _time.sleep(interval)

    raise RuntimeError(f"{model_label} timed out after {max_wait}s.")


def run_kling_video_generation(
    kling_access_key: str,
    kling_secret_key: str,
    model_details: dict[str, Any],
    selected_source: dict[str, Any],
    stage_reference: "Image.Image",
    prompt: str,
    duration_seconds: int = 5,
    output_size: str = "1280x720",
    chroma_key_name: str = "Super light gray",
    chroma_key_hex: str = "#ebebeb",
    motion_intensity: str = "Medium",
    resolution_label: str = "720p",
    loop_mode: bool = False,
    ar_safe_framing: bool = True,
    asset_type: str = "Postcard",
    intense_ar_animation: bool = False,
    metadata_overrides: dict[str, Any] | None = None,
    export_paths: "VideoExportPaths | None" = None,
    update_session_state: bool = True,
    video_output_dir: Path | None = None,
    **_kwargs: Any,
) -> dict[str, Any]:
    import requests as _requests

    base_name = "_".join(
        part
        for part in [
            selected_source.get("postcard_code", ""),
            selected_source.get("title", ""),
            "kling_ar_animation",
        ]
        if part
    ) or "kling_ar_postcard_animation"
    _vout = video_output_dir if video_output_dir is not None else OUTPUTS_VIDEO_DIR
    paths = export_paths or build_video_export_paths(base_name, output_dir=_vout)

    kling_prompt = prompt
    if len(kling_prompt) > 500:
        kling_prompt = kling_prompt[:497] + "..."

    pending_metadata_payload = {
        "timestamp": paths.timestamp,
        "design_surface": "video_animation",
        "generation_mode": "video_ar_animation",
        "generation_folder_name": paths.folder_name,
        "generation_folder_path": str(paths.generation_dir.resolve()),
        "file_base": paths.file_base,
        "model_label": model_details["label"],
        "provider": model_details["provider"],
        "api_model": model_details["api_model"],
        "video_status": "running",
        "duration_seconds": duration_seconds,
        "motion_intensity": motion_intensity,
        "camera_motion": "None",
        "resolution_label": resolution_label,
        "output_size": output_size,
        "chroma_key_name": chroma_key_name,
        "chroma_key_hex": chroma_key_hex,
        "loop_mode": loop_mode,
        "ar_safe_framing": ar_safe_framing,
        "asset_type": asset_type,
        "product_type": asset_type,
        "intense_ar_animation": intense_ar_animation,
        "prompt": kling_prompt,
        "selected_source": selected_source,
        "stage_reference_path": str(paths.stage_reference_path.resolve()),
        "output_paths": [],
        "thumbnail_path": str(paths.thumbnail_path.resolve()),
        "metadata_path": str(paths.metadata_path.resolve()),
        "contained_files": sorted(
            [paths.stage_reference_path.name, paths.metadata_path.name]
        ),
    }
    if metadata_overrides:
        pending_metadata_payload.update(metadata_overrides)
    save_generation_metadata(paths.metadata_path, pending_metadata_payload)

    try:
        emit_openai_status("Saving AR stage reference for Kling Video...")
        stage_reference.save(paths.stage_reference_path, format="PNG")

        buffer = BytesIO()
        stage_reference.save(buffer, format="PNG")
        image_b64 = base64.b64encode(buffer.getvalue()).decode("ascii")

        kling_mode = model_details.get("kling_mode", "pro")
        clamped_duration = 5 if duration_seconds <= 7 else 10

        w, h = output_size.split("x") if "x" in output_size else ("1280", "720")
        aspect = "16:9"
        ratio = int(w) / int(h) if int(h) else 1.78
        if abs(ratio - 1.0) < 0.1:
            aspect = "1:1"
        elif ratio < 1.0:
            aspect = "9:16"

        emit_openai_status(
            f"Creating {model_details['label']} job ({kling_mode}, {aspect}, {clamped_duration}s)..."
        )

        token = _generate_kling_jwt(kling_access_key, kling_secret_key)
        payload = {
            "model_name": model_details["api_model"],
            "mode": kling_mode,
            "image": image_b64,
            "prompt": kling_prompt,
            "negative_prompt": "camera movement, zoom, pan, dolly, Ken Burns, scale change, reframe, shake, drift, blurry, low quality, watermark, text overlay",
            "duration": clamped_duration,
            "aspect_ratio": aspect,
            "cfg_scale": 0.9,
        }
        resp = _requests.post(
            f"{KLING_API_BASE}/v1/videos/image2video",
            headers={
                "Content-Type": "application/json",
                "Authorization": f"Bearer {token}",
            },
            json=payload,
            timeout=60,
        )
        if not resp.ok:
            raise RuntimeError(
                f"Kling API error (HTTP {resp.status_code}): {resp.text[:400]}"
            )
        resp_body = resp.json()
        task_id = (resp_body.get("data", {}).get("task_id")
                   or resp_body.get("task_id", ""))
        if not task_id:
            raise RuntimeError(f"Kling did not return a task_id: {resp_body}")

        pending_metadata_payload["kling_task_id"] = task_id
        save_generation_metadata(paths.metadata_path, pending_metadata_payload)

        data = _poll_kling_video(
            access_key=kling_access_key,
            secret_key=kling_secret_key,
            task_id=task_id,
            model_label=model_details["label"],
            metadata_payload=pending_metadata_payload,
            metadata_path=paths.metadata_path,
        )

        videos = data.get("task_result", {}).get("videos", [])
        video_url = videos[0].get("url", "") if videos else ""
        video_duration = videos[0].get("duration", clamped_duration) if videos else clamped_duration
        if not video_url:
            raise RuntimeError("Kling finished but did not return a video URL.")

        emit_openai_status(f"{model_details['label']} completed. Downloading video...")
        video_response = _requests.get(video_url, timeout=300)
        if not video_response.ok:
            raise RuntimeError(f"Failed to download Kling video (HTTP {video_response.status_code})")
        paths.video_path.write_bytes(video_response.content)
        _mirror_animation_to_mp4s_folder(paths.video_path)
        stage_reference.save(paths.thumbnail_path, format="PNG")

        metadata_payload = {
            **pending_metadata_payload,
            "video_status": "completed",
            "kling_video_url": video_url,
            "kling_video_duration": video_duration,
            "ar_stabilized": ar_safe_framing,
            "output_paths": [str(paths.video_path.resolve())],
            "contained_files": sorted(
                [
                    paths.stage_reference_path.name,
                    paths.video_path.name,
                    paths.thumbnail_path.name,
                    paths.metadata_path.name,
                ]
            ),
        }
        save_generation_metadata(paths.metadata_path, metadata_payload)
    except Exception as exc:
        _mark_video_metadata_failed(paths.metadata_path, pending_metadata_payload, exc)
        raise

    result = {
        "generation_folder_path": str(paths.generation_dir.resolve()),
        "video_path": str(paths.video_path.resolve()),
        "thumbnail_path": str(paths.thumbnail_path.resolve()),
        "stage_reference_path": str(paths.stage_reference_path.resolve()),
        "metadata_path": str(paths.metadata_path.resolve()),
        "metadata": metadata_payload,
    }
    if update_session_state:
        st.session_state.latest_video_run = result
        st.session_state.status_message = f"Saved AR animation into {paths.generation_dir.resolve()}."
        st.session_state.status_level = "success"
    return result


def run_seedance_video_generation(
    fal_key: str,
    model_details: dict[str, Any],
    selected_source: dict[str, Any],
    stage_reference: "Image.Image",
    prompt: str,
    duration_seconds: int = 5,
    output_size: str = "1280x720",
    chroma_key_name: str = "Super light gray",
    chroma_key_hex: str = "#ebebeb",
    motion_intensity: str = "Medium",
    resolution_label: str = "720p",
    loop_mode: bool = False,
    ar_safe_framing: bool = True,
    asset_type: str = "Postcard",
    intense_ar_animation: bool = False,
    metadata_overrides: dict[str, Any] | None = None,
    export_paths: Any | None = None,
    update_session_state: bool = True,
    video_output_dir: Path | None = None,
    **_kwargs: Any,
) -> dict[str, Any]:
    import fal_client as _fal

    base_name = "_".join(
        part
        for part in [
            selected_source.get("postcard_code", ""),
            selected_source.get("title", ""),
            "seedance_ar_animation",
        ]
        if part
    ) or "seedance_ar_postcard_animation"
    _vout = video_output_dir if video_output_dir is not None else OUTPUTS_VIDEO_DIR
    paths = export_paths or build_video_export_paths(base_name, output_dir=_vout)

    pending_metadata_payload = {
        "timestamp": paths.timestamp,
        "design_surface": "video_animation",
        "generation_mode": "video_ar_animation",
        "generation_folder_name": paths.folder_name,
        "generation_folder_path": str(paths.generation_dir.resolve()),
        "file_base": paths.file_base,
        "model_label": model_details["label"],
        "provider": model_details["provider"],
        "api_model": model_details["api_model"],
        "video_status": "running",
        "duration_seconds": duration_seconds,
        "motion_intensity": motion_intensity,
        "camera_motion": "None",
        "resolution_label": resolution_label,
        "output_size": output_size,
        "chroma_key_name": chroma_key_name,
        "chroma_key_hex": chroma_key_hex,
        "loop_mode": loop_mode,
        "ar_safe_framing": ar_safe_framing,
        "asset_type": asset_type,
        "product_type": asset_type,
        "intense_ar_animation": intense_ar_animation,
        "prompt": prompt,
        "selected_source": selected_source,
        "stage_reference_path": str(paths.stage_reference_path.resolve()),
        "output_paths": [],
        "thumbnail_path": str(paths.thumbnail_path.resolve()),
        "metadata_path": str(paths.metadata_path.resolve()),
        "contained_files": sorted(
            [paths.stage_reference_path.name, paths.metadata_path.name]
        ),
    }
    if metadata_overrides:
        pending_metadata_payload.update(metadata_overrides)
    save_generation_metadata(paths.metadata_path, pending_metadata_payload)

    try:
        emit_openai_status("Saving AR stage reference for Seedance...")
        stage_reference.save(paths.stage_reference_path, format="PNG")

        os.environ["FAL_KEY"] = fal_key
        emit_openai_status("Uploading stage reference to fal.ai CDN...")
        image_url = _fal.upload_file(str(paths.stage_reference_path))

        fal_resolution = resolution_label.lower()
        if fal_resolution not in ("480p", "720p"):
            fal_resolution = "720p"

        emit_openai_status(
            f"Creating Seedance 2.0 job at {fal_resolution}. "
            "This can take a few minutes."
        )

        fal_aspect = str(_kwargs.get("seedance_aspect_ratio", "auto"))

        def _on_queue_update(update: Any) -> None:
            if hasattr(update, "logs"):
                for log_entry in update.logs:
                    msg = log_entry.get("message", "") if isinstance(log_entry, dict) else str(log_entry)
                    if msg:
                        emit_openai_status(f"Seedance: {msg}")

        result_payload = _fal.subscribe(
            model_details["api_model"],
            arguments={
                "prompt": prompt[:2000],
                "image_url": image_url,
                "resolution": fal_resolution,
                "duration": str(duration_seconds),
                "aspect_ratio": fal_aspect,
                "generate_audio": False,
            },
            with_logs=True,
            on_queue_update=_on_queue_update,
        )

        video_data = result_payload.get("video") if isinstance(result_payload, dict) else getattr(result_payload, "video", None)
        if isinstance(video_data, dict):
            video_url = video_data.get("url", "")
        else:
            video_url = getattr(video_data, "url", "") if video_data else ""

        if not video_url:
            raise RuntimeError("Seedance 2.0 finished but did not return a video URL.")

        emit_openai_status("Downloading Seedance video...")
        import requests as _requests
        dl_resp = _requests.get(video_url, timeout=300)
        dl_resp.raise_for_status()
        paths.video_path.write_bytes(dl_resp.content)
        _mirror_animation_to_mp4s_folder(paths.video_path)
        stage_reference.save(paths.thumbnail_path, format="PNG")

        metadata_payload = {
            **pending_metadata_payload,
            "video_status": "completed",
            "seedance_video_url": video_url,
            "seedance_seed": result_payload.get("seed") if isinstance(result_payload, dict) else getattr(result_payload, "seed", None),
            "output_paths": [str(paths.video_path.resolve())],
            "contained_files": sorted(
                [
                    paths.stage_reference_path.name,
                    paths.video_path.name,
                    paths.thumbnail_path.name,
                    paths.metadata_path.name,
                ]
            ),
        }
        save_generation_metadata(paths.metadata_path, metadata_payload)
    except Exception as exc:
        _mark_video_metadata_failed(paths.metadata_path, pending_metadata_payload, exc)
        raise

    result = {
        "generation_folder_path": str(paths.generation_dir.resolve()),
        "video_path": str(paths.video_path.resolve()),
        "thumbnail_path": str(paths.thumbnail_path.resolve()),
        "stage_reference_path": str(paths.stage_reference_path.resolve()),
        "metadata_path": str(paths.metadata_path.resolve()),
        "metadata": metadata_payload,
    }
    if update_session_state:
        st.session_state.latest_video_run = result
        st.session_state.status_message = f"Saved AR animation into {paths.generation_dir.resolve()}."
        st.session_state.status_level = "success"
    return result


def _compose_xai_extension_prompt(source_run: dict[str, Any], user_prompt: str) -> str:
    """Wrap the user's extend instructions with the same AR-stage rules used at generation.

    xAI's ``/v1/videos/extensions`` continues from the last frame of the source video using
    only a text prompt (no image, no stage reference). Without the original AR tracking lock
    and chroma-key containment rules, Grok tends to abandon the sticker/postcard frame and
    fill the whole canvas. This helper re-applies those rules from the original run's saved
    metadata and adds a continuation preamble so the extension visually matches the input.
    """
    asset_type = str(source_run.get("asset_type") or source_run.get("product_type") or "Postcard")
    chroma_name = str(source_run.get("chroma_key_name") or "Super light gray")
    motion_intensity = str(source_run.get("motion_intensity") or "Medium")
    ar_safe_framing = bool(source_run.get("ar_safe_framing", True))
    loop_mode = bool(source_run.get("loop_mode", False))
    intense_ar_animation = bool(source_run.get("intense_ar_animation", False))
    interactive_breakout = bool(source_run.get("interactive_breakout", False))

    selected_source = source_run.get("selected_source") or {}
    if isinstance(selected_source, dict):
        source_label = (
            selected_source.get("label")
            or selected_source.get("title")
            or source_run.get("generation_folder_name")
            or "original animation"
        )
    else:
        source_label = source_run.get("generation_folder_name") or "original animation"

    direction = (user_prompt or "").strip() or "Continue the existing animation naturally."

    framed_prompt = build_ar_video_prompt(
        direction,
        chroma_name=chroma_name,
        source_label=str(source_label),
        motion_intensity=motion_intensity,
        loop_mode=loop_mode,
        ar_safe_framing=ar_safe_framing,
        asset_type=asset_type,
        intense_ar_animation=intense_ar_animation,
        provider="xAI",
        interactive_breakout=interactive_breakout,
    )

    at_lower = asset_type.lower()
    if at_lower == "sticker":
        asset_label = "sticker silhouette"
    elif "screen" in at_lower and "print" in at_lower:
        asset_label = "screen print plate"
    else:
        asset_label = "postcard rectangle"

    chroma_lower = chroma_name.lower()
    continuation_preamble = (
        "CONTINUATION SHOT — this is a seamless continuation of the input video, not a new shot. "
        "Pick up exactly where the input's last frame ends, preserving the same composition, framing, "
        "subject identity, color grade, and lighting. "
        f"KEEP THE {asset_label.upper()} LOCKED: same on-screen position, size, rotation, crop, and aspect "
        "ratio as the incoming footage. Do NOT reframe, zoom, pan, dolly, tilt, rotate, re-center, or make "
        "the scene fullscreen. Do NOT replace the bordered composition with a full-canvas video. "
        f"OUTSIDE THE {asset_label.upper()}: the area surrounding the artwork MUST remain the exact same "
        f"flat solid {chroma_lower} chroma-key background as the input video — identical hue, identical "
        "brightness, no shadows, no gradients, no new scene elements bleeding in. "
        "Only effects, subjects, or characters that were already breaking out in the input may continue to "
        f"spill into the {chroma_lower} area; otherwise the outside stays perfectly flat. "
        "No scene change, no new background, no camera move, no identity drift, no text or watermarks. "
        "=== Animation direction for the extension: === "
    )

    composed = continuation_preamble + framed_prompt
    if len(composed) > XAI_PROMPT_CHAR_LIMIT:
        composed = composed[:XAI_PROMPT_CHAR_LIMIT]
    return composed


def run_xai_grok_extension_generation(
    xai_api_key: str,
    source_run: dict[str, Any],
    prompt: str,
    extension_seconds: int,
) -> None:
    xai_video_url = source_run.get("xai_video_url", "")
    if not xai_video_url:
        raise RuntimeError("Cannot extend: no saved xAI video URL from the original generation.")

    action = "extend"
    paths = build_video_export_paths(
        _build_video_followup_base_name(source_run, action),
        output_dir=_video_output_dir_from_saved_metadata(source_run),
    )
    raw_user_prompt = (prompt or "").strip()
    composed_extension_prompt = _compose_xai_extension_prompt(source_run, raw_user_prompt)
    metadata_payload = _build_video_followup_metadata(
        source_run, paths, action, composed_extension_prompt, extension_seconds,
        provider="xAI",
        model_label=source_run.get("model_label", "Grok Video"),
        api_model=source_run.get("api_model", "grok-imagine-video"),
    )
    metadata_payload["user_prompt"] = raw_user_prompt
    metadata_payload["composed_prompt"] = composed_extension_prompt
    # Carry forward the stage rules we applied so the gallery/metadata stays truthful.
    for _inherit_key in (
        "asset_type",
        "product_type",
        "chroma_key_name",
        "chroma_key_hex",
        "motion_intensity",
        "ar_safe_framing",
        "loop_mode",
        "intense_ar_animation",
        "interactive_breakout",
    ):
        if _inherit_key in source_run and _inherit_key not in metadata_payload:
            metadata_payload[_inherit_key] = source_run.get(_inherit_key)
    save_generation_metadata(paths.metadata_path, metadata_payload)

    try:
        clamped_duration = max(2, min(extension_seconds, 10))
        emit_openai_status(f"Extending Grok Video by {clamped_duration}s...")

        headers = {
            "Content-Type": "application/json",
            "Authorization": f"Bearer {xai_api_key}",
        }
        payload = {
            "model": source_run.get("api_model", "grok-imagine-video"),
            "prompt": composed_extension_prompt,
            "duration": clamped_duration,
            "video": {"url": xai_video_url},
        }
        resp = _xai_request_with_retry(
            "POST",
            "https://api.x.ai/v1/videos/extensions",
            headers=headers,
            json_payload=payload,
            timeout=120,
            context="xAI video extension (POST /v1/videos/extensions)",
        )
        if not resp.ok:
            _raise_xai_http(resp, "xAI video extension (POST /v1/videos/extensions)")
        request_id = resp.json().get("request_id")
        if not request_id:
            raise RuntimeError("xAI did not return a request_id for extension.")

        metadata_payload["xai_request_id"] = request_id
        save_generation_metadata(paths.metadata_path, metadata_payload)

        data = _poll_xai_video(
            xai_api_key=xai_api_key,
            request_id=request_id,
            model_label=source_run.get("model_label", "Grok Video"),
            metadata_payload=metadata_payload,
            metadata_path=paths.metadata_path,
        )

        video_url = data.get("video", {}).get("url", "")
        video_duration = data.get("video", {}).get("duration")
        if not video_url:
            raise RuntimeError("Grok Video extension finished but did not return a video URL.")

        emit_openai_status("Downloading extended video...")
        video_response = _xai_download_with_retry(
            video_url,
            timeout=300,
            context="Download extended video from xAI URL",
        )
        if not video_response.ok:
            _raise_xai_http(video_response, "Download extended video from xAI URL")
        paths.video_path.write_bytes(video_response.content)
        _mirror_animation_to_mp4s_folder(paths.video_path)

        stage_ref_path = source_run.get("stage_reference_path", "")
        if stage_ref_path and Path(stage_ref_path).exists():
            Image.open(stage_ref_path).save(paths.thumbnail_path, format="PNG")

        metadata_payload.update(
            {
                "video_status": "completed",
                "xai_video_url": video_url,
                "xai_video_duration": video_duration,
                "output_paths": [str(paths.video_path.resolve())],
                "thumbnail_path": str(paths.thumbnail_path.resolve()),
                "contained_files": sorted(
                    [
                        paths.video_path.name,
                        paths.thumbnail_path.name,
                        paths.metadata_path.name,
                    ]
                ),
            }
        )
        save_generation_metadata(paths.metadata_path, metadata_payload)
    except Exception as exc:
        _mark_video_metadata_failed(paths.metadata_path, metadata_payload, exc)
        raise

    st.session_state.latest_video_run = {
        "generation_folder_path": str(paths.generation_dir.resolve()),
        "video_path": str(paths.video_path.resolve()),
        "thumbnail_path": str(paths.thumbnail_path.resolve()),
        "metadata_path": str(paths.metadata_path.resolve()),
        "metadata": metadata_payload,
    }
    st.session_state.video_selected_animation_metadata_path = str(paths.metadata_path.resolve())


def _build_video_followup_base_name(source_run: dict[str, Any], action: str) -> str:
    return "_".join(
        part
        for part in [
            source_run.get("file_base", ""),
            action,
        ]
        if part
    ) or f"video_{action}"


def _mark_video_metadata_failed(
    metadata_path: Path,
    metadata_payload: dict[str, Any],
    error: Exception | None = None,
) -> None:
    """Best-effort update of a 'running' metadata record to 'failed'.

    Called from except/finally blocks so it swallows its own errors to avoid
    masking the original exception.
    """
    try:
        updated = {**metadata_payload, "video_status": "failed"}
        if error is not None:
            updated["error_detail"] = str(error)[:600]
        save_generation_metadata(metadata_path, updated)
    except Exception:
        pass


def _build_video_followup_metadata(
    source_run: dict[str, Any],
    paths: Any,
    action: str,
    prompt: str,
    extension_seconds: int | None,
    provider: str,
    model_label: str,
    api_model: str,
) -> dict[str, Any]:
    return {
        "timestamp": paths.timestamp,
        "design_surface": "video_animation",
        "generation_mode": f"video_{action}",
        "generation_folder_name": paths.folder_name,
        "generation_folder_path": str(paths.generation_dir.resolve()),
        "file_base": paths.file_base,
        "model_label": model_label,
        "provider": provider,
        "api_model": api_model,
        "video_status": "running",
        "duration_seconds": source_run.get("duration_seconds"),
        "extension_seconds": extension_seconds,
        "motion_intensity": source_run.get("motion_intensity"),
        "camera_motion": source_run.get("camera_motion"),
        "resolution_label": source_run.get("resolution_label"),
        "output_size": source_run.get("output_size"),
        "chroma_key_name": source_run.get("chroma_key_name"),
        "chroma_key_hex": source_run.get("chroma_key_hex"),
        "loop_mode": source_run.get("loop_mode"),
        "ar_safe_framing": source_run.get("ar_safe_framing"),
        "asset_type": source_run.get("asset_type"),
        "product_type": source_run.get("product_type") or source_run.get("asset_type"),
        "intense_ar_animation": source_run.get("intense_ar_animation"),
        "prompt": prompt,
        "source_video_metadata_path": source_run.get("metadata_path", ""),
        "source_video_path": (source_run.get("output_paths") or [""])[0],
        "selected_source": source_run.get("selected_source", {}),
        "stage_reference_path": source_run.get("stage_reference_path", ""),
        "output_paths": [],
        "thumbnail_path": str(paths.thumbnail_path.resolve()),
        "metadata_path": str(paths.metadata_path.resolve()),
        "contained_files": sorted([paths.metadata_path.name]),
    }


def _poll_openai_followup_video(
    client: OpenAI,
    video_job: Any,
    paths: Any,
    metadata_payload: dict[str, Any],
) -> None:
    video_id = getattr(video_job, "id", "")
    if not video_id:
        raise RuntimeError("Sora follow-up job did not return a video id.")

    status_norm = _normalize_openai_video_status(video_job) or "queued"
    metadata_payload["video_id"] = video_id
    metadata_payload["video_status"] = status_norm
    save_generation_metadata(paths.metadata_path, metadata_payload)

    started_at = time.time()
    while status_norm not in _OPENAI_VIDEO_DONE_STATUSES:
        elapsed = format_elapsed_time(time.time() - started_at)
        prog = getattr(video_job, "progress", None)
        prog_part = f" ~{prog}%" if isinstance(prog, int) else ""
        emit_openai_status(
            f"Sora follow-up job `{video_id}` status: {status_norm}{prog_part}. Still working... ({elapsed})"
        )
        if status_norm in _OPENAI_VIDEO_FAILED_STATUSES:
            err_msg = _openai_video_job_error_message(video_job)
            raise RuntimeError(
                f"Sora follow-up video job ended with status `{status_norm}`."
                + (f" {err_msg}" if err_msg else "")
            )
        if time.time() - started_at > 1800:
            raise RuntimeError("Sora follow-up job is still running after 30 minutes.")
        time.sleep(5)
        video_job = call_openai_with_retry(
            "Sora follow-up video status check",
            lambda: client.videos.retrieve(video_id, timeout=120),
            max_attempts=3,
        )
        status_norm = _normalize_openai_video_status(video_job) or status_norm
        metadata_payload["video_status"] = status_norm
        save_generation_metadata(paths.metadata_path, metadata_payload)

    emit_openai_status("Downloading follow-up video...")
    content = call_openai_with_retry(
        "Sora follow-up video download",
        lambda: client.videos.download_content(video_id, variant="video", timeout=300),
        max_attempts=3,
    )
    content.write_to_file(paths.video_path)
    _mirror_animation_to_mp4s_folder(paths.video_path)
    try:
        thumbnail = client.videos.download_content(video_id, variant="thumbnail", timeout=120)
        thumbnail.write_to_file(paths.thumbnail_path)
    except Exception:
        stage_reference_path = metadata_payload.get("stage_reference_path", "")
        if stage_reference_path and Path(stage_reference_path).exists():
            Image.open(stage_reference_path).save(paths.thumbnail_path, format="PNG")

    metadata_payload.update(
        {
            "video_status": status_norm or "completed",
            "output_paths": [str(paths.video_path.resolve())],
            "thumbnail_path": str(paths.thumbnail_path.resolve()),
            "contained_files": sorted(
                [
                    paths.video_path.name,
                    paths.thumbnail_path.name,
                    paths.metadata_path.name,
                ]
            ),
        }
    )
    save_generation_metadata(paths.metadata_path, metadata_payload)
    st.session_state.latest_video_run = {
        "generation_folder_path": str(paths.generation_dir.resolve()),
        "video_path": str(paths.video_path.resolve()),
        "thumbnail_path": str(paths.thumbnail_path.resolve()),
        "metadata_path": str(paths.metadata_path.resolve()),
        "metadata": metadata_payload,
    }
    st.session_state.video_selected_animation_metadata_path = str(paths.metadata_path.resolve())


def run_openai_video_followup_generation(
    api_key: str,
    source_run: dict[str, Any],
    action: str,
    prompt: str,
    extension_seconds: int,
) -> None:
    if not prompt:
        prompt = (
            "Extend this AR animation naturally for the next beat while preserving the locked postcard or sticker."
            if action == "extend"
            else "Refine this AR animation while preserving the locked postcard or sticker."
        )
    video_id = source_run.get("video_id")
    if action == "extend" and not video_id:
        raise RuntimeError("Sora extension needs a saved OpenAI video id.")
    if action == "edit" and not video_id:
        raise RuntimeError("Sora video remix needs a saved OpenAI video id.")

    client = build_openai_client(api_key)
    paths = build_video_export_paths(
        _build_video_followup_base_name(source_run, action),
        output_dir=_video_output_dir_from_saved_metadata(source_run),
    )
    metadata_payload = _build_video_followup_metadata(
        source_run=source_run,
        paths=paths,
        action=action,
        prompt=prompt,
        extension_seconds=extension_seconds if action == "extend" else None,
        provider="OpenAI",
        model_label=source_run.get("model_label", "Sora"),
        api_model=source_run.get("api_model", "sora-2"),
    )
    save_generation_metadata(paths.metadata_path, metadata_payload)

    try:
        if action == "extend":
            emit_openai_status(f"Extending Sora video by {extension_seconds} seconds...")
            video_job = call_openai_with_retry(
                "Sora video extension",
                lambda: client.videos.extend(
                    video={"id": video_id},
                    prompt=prompt,
                    seconds=extension_seconds,
                    timeout=300,
                ),
                max_attempts=2,
            )
        else:
            emit_openai_status("Remixing Sora video...")
            video_job = call_openai_with_retry(
                "Sora video remix",
                lambda: client.videos.remix(
                    video_id=video_id,
                    prompt=prompt,
                    timeout=300,
                ),
                max_attempts=2,
            )

        _poll_openai_followup_video(client, video_job, paths, metadata_payload)
    except Exception as exc:
        _mark_video_metadata_failed(paths.metadata_path, metadata_payload, exc)
        raise


def run_google_veo_extension_generation(
    gemini_api_key: str,
    source_run: dict[str, Any],
    prompt: str,
    extension_seconds: int,
) -> None:
    try:
        from google import genai
        from google.genai import types
    except ImportError as exc:
        raise RuntimeError(
            "Veo extension needs the Google GenAI SDK. Run `pip install -r requirements.txt`, then restart Streamlit."
        ) from exc

    google_video_reference = source_run.get("google_video_reference") or {}
    if not google_video_reference:
        raise RuntimeError("This Veo video does not have a saved Google video reference, so it cannot be extended.")

    api_model = source_run.get("api_model", "")
    if not str(api_model).startswith("veo-3.1"):
        raise RuntimeError("Veo extension is only enabled for saved Veo 3.1 videos.")

    if not prompt:
        prompt = "Continue this AR animation naturally while keeping the postcard or sticker locked in place."

    paths = build_video_export_paths(
        _build_video_followup_base_name(source_run, "extend"),
        output_dir=_video_output_dir_from_saved_metadata(source_run),
    )
    metadata_payload = _build_video_followup_metadata(
        source_run=source_run,
        paths=paths,
        action="extend",
        prompt=prompt,
        extension_seconds=extension_seconds,
        provider="Google",
        model_label=source_run.get("model_label", "VE03.1"),
        api_model=api_model,
    )
    save_generation_metadata(paths.metadata_path, metadata_payload)

    try:
        client = genai.Client(api_key=gemini_api_key)
        resolution_label = source_run.get("resolution_label", "720p")
        resolution_value = "4k" if resolution_label == "4K" else resolution_label
        config = types.GenerateVideosConfig(
            number_of_videos=1,
            duration_seconds=extension_seconds,
            aspect_ratio="16:9",
            resolution=resolution_value,
        )
        source_video = types.Video(**google_video_reference)

        emit_openai_status(f"Extending Veo video by {extension_seconds} seconds...")
        operation = _run_google_video_operation_with_retry(
            create_operation=lambda: client.models.generate_videos(
                model=api_model,
                prompt=prompt,
                video=source_video,
                config=config,
            ),
            poll_operation=lambda current_operation: client.operations.get(current_operation),
            model_label=source_run.get("model_label", "VE03.1"),
            action_label="Veo extension job",
            metadata_payload=metadata_payload,
            metadata_path=paths.metadata_path,
        )

        generated_videos = getattr(getattr(operation, "response", None), "generated_videos", None) or []
        if not generated_videos:
            raise RuntimeError("Veo extension finished, but did not return a generated video.")

        generated_video = generated_videos[0]
        client.files.download(file=generated_video.video)
        generated_video.video.save(str(paths.video_path))
        _mirror_animation_to_mp4s_folder(paths.video_path)
        stage_reference_path = source_run.get("stage_reference_path", "")
        if stage_reference_path and Path(stage_reference_path).exists():
            Image.open(stage_reference_path).save(paths.thumbnail_path, format="PNG")

        metadata_payload.update(
            {
                "video_status": "completed",
                "google_video_reference": generated_video.video.model_dump(exclude_none=True)
                if hasattr(generated_video.video, "model_dump")
                else {},
                "output_paths": [str(paths.video_path.resolve())],
                "thumbnail_path": str(paths.thumbnail_path.resolve()),
                "contained_files": sorted(
                    [
                        paths.video_path.name,
                        paths.thumbnail_path.name,
                        paths.metadata_path.name,
                    ]
                ),
            }
        )
        save_generation_metadata(paths.metadata_path, metadata_payload)
    except Exception as exc:
        _mark_video_metadata_failed(paths.metadata_path, metadata_payload, exc)
        raise

    st.session_state.latest_video_run = {
        "generation_folder_path": str(paths.generation_dir.resolve()),
        "video_path": str(paths.video_path.resolve()),
        "thumbnail_path": str(paths.thumbnail_path.resolve()),
        "metadata_path": str(paths.metadata_path.resolve()),
        "metadata": metadata_payload,
    }
    st.session_state.video_selected_animation_metadata_path = str(paths.metadata_path.resolve())


def render_latest_video_run(latest_video_run: dict[str, Any]) -> None:
    thumbnail_path = latest_video_run.get("thumbnail_path", "")
    video_path = latest_video_run.get("video_path", "")
    if thumbnail_path and Path(thumbnail_path).exists():
        st.image(load_preview_image(thumbnail_path), caption="Thumbnail", width="stretch")
    if video_path and Path(video_path).exists():
        st.video(video_path)

    metadata = latest_video_run.get("metadata", {})
    metadata_path = latest_video_run.get("metadata_path", "")
    is_bookmarked = metadata.get("bookmarked", False) if isinstance(metadata, dict) else False
    bm_label = "Remove from saved" if is_bookmarked else "Save to favorites"
    if st.button(bm_label, key="latest_video_bookmark_btn", width="stretch"):
        set_video_bookmark(metadata_path, not is_bookmarked)
        st.rerun()

    st.text_input("Video", value=video_path, disabled=True)
    st.text_input("Folder", value=latest_video_run.get("generation_folder_path", ""), disabled=True)
    if latest_video_run.get("subject_generation_folder_path"):
        st.text_input(
            "Subject videos",
            value=latest_video_run.get("subject_generation_folder_path", ""),
            disabled=True,
        )
    if latest_video_run.get("background_generation_folder_path"):
        st.text_input(
            "Background videos",
            value=latest_video_run.get("background_generation_folder_path", ""),
            disabled=True,
        )
    with st.expander("Metadata", expanded=False):
        st.json(metadata)


def render_recent_video_runs(
    video_runs: list[dict[str, Any]],
    key_prefix: str = "recent_video",
    limit: int = 8,
) -> None:
    if not video_runs:
        st.caption("No saved animations yet.")
        return

    for index, run in enumerate(video_runs[:limit], start=1):
        folder_name = run.get("generation_folder_name", f"animation_{index}")
        provider = run.get("provider", "")
        model = run.get("model_label", "")
        video_path = (run.get("output_paths") or [""])[0]
        run_meta_path = run.get("metadata_path", "")
        is_bookmarked = run.get("bookmarked", False)
        with st.container(border=True):
            caption_parts = [folder_name]
            if provider or model:
                caption_parts.append(f"{provider} {model}".strip())
            st.caption(" | ".join(part for part in caption_parts if part).strip())
            if video_path and Path(video_path).exists():
                st.video(video_path)
            elif video_path:
                thumbnail_path = run.get("thumbnail_path", "")
                if thumbnail_path and Path(thumbnail_path).exists():
                    st.image(load_preview_image(thumbnail_path), caption="Preview", width="stretch")
                st.caption("Video file was not found locally.")
            btn_cols = st.columns(2, gap="small")
            if btn_cols[0].button(
                "Edit / extend",
                key=f"{key_prefix}_select_{index}_{run_meta_path}",
                width="stretch",
            ):
                st.session_state.video_selected_animation_metadata_path = run_meta_path
                st.session_state.show_video_gallery = False
                st.rerun()
            bm_label = "Unsave" if is_bookmarked else "Save"
            if btn_cols[1].button(
                bm_label,
                key=f"{key_prefix}_bm_{index}_{run_meta_path}",
                width="stretch",
            ):
                set_video_bookmark(run_meta_path, not is_bookmarked)
                st.rerun()


def _video_gallery_row_id(metadata_path: str) -> str:
    return hashlib.sha256(metadata_path.encode("utf-8", errors="replace")).hexdigest()[:20]


def _video_run_search_blob(run: dict[str, Any]) -> str:
    names = run.get("output_filenames") or []
    name_str = " ".join(str(n) for n in names) if isinstance(names, list) else str(names)
    return " ".join(
        [
            str(run.get("generation_folder_name", "")),
            str(run.get("provider", "")),
            str(run.get("model_label", "")),
            str(run.get("prompt", "")),
            str(run.get("display_prompt_summary", "")),
            str(run.get("original_user_prompt", "")),
            name_str,
        ]
    ).lower()


def render_video_full_gallery(all_runs: list[dict[str, Any]]) -> None:
    render_section_heading(
        "Video gallery",
        "Every animation saved on this machine",
        "Close from Video history → Close full gallery.",
    )

    filter_columns = st.columns([1, 1.2, 2.2], gap="medium")
    filter_columns[0].toggle(
        "Bookmarked only",
        key="video_gallery_bookmarked_only",
    )
    filter_columns[1].text_input(
        "Search gallery",
        key="video_gallery_search",
        placeholder="Folder, prompt, model…",
    )
    filter_columns[2].caption(f"{len(all_runs)} animations on disk")

    search_value = st.session_state.video_gallery_search.strip().lower()
    filtered = all_runs
    if st.session_state.video_gallery_bookmarked_only:
        filtered = [r for r in filtered if r.get("bookmarked")]
    if search_value:
        filtered = [r for r in filtered if search_value in _video_run_search_blob(r)]

    if not filtered:
        st.info("No animations match the current gallery filters.")
        return

    gallery_columns = st.columns(2, gap="large")
    for index, run in enumerate(filtered):
        run_meta_path = run.get("metadata_path", "")
        row_id = _video_gallery_row_id(run_meta_path or str(index))
        folder_name = run.get("generation_folder_name", f"animation_{index}")
        provider = run.get("provider", "")
        model = run.get("model_label", "")
        video_path = (run.get("output_paths") or [""])[0]
        is_bookmarked = run.get("bookmarked", False)
        prompt_bits = (
            run.get("display_prompt_summary")
            or run.get("original_user_prompt")
            or run.get("prompt")
            or ""
        )
        summary = summarize_text(str(prompt_bits), max_length=120) if prompt_bits else ""

        with gallery_columns[index % 2]:
            with st.container(border=True):
                caption_parts = [folder_name]
                if provider or model:
                    caption_parts.append(f"{provider} {model}".strip())
                st.caption(" | ".join(p for p in caption_parts if p).strip())
                if video_path and Path(video_path).exists():
                    st.video(video_path)
                elif video_path:
                    thumbnail_path = run.get("thumbnail_path", "")
                    if thumbnail_path and Path(thumbnail_path).exists():
                        st.image(load_preview_image(thumbnail_path), caption="Preview", width="stretch")
                    st.caption("Video file was not found locally.")
                if summary:
                    st.caption(summary)

                bookmark_label = "Remove bookmark" if is_bookmarked else "Bookmark"
                if st.button(
                    bookmark_label,
                    key=f"vg_bm_{row_id}_{index}",
                    width="stretch",
                ):
                    set_video_bookmark(run_meta_path, not is_bookmarked)
                    st.rerun()
                if st.button(
                    "Edit / extend this",
                    key=f"vg_sel_{row_id}_{index}",
                    width="stretch",
                ):
                    st.session_state.video_selected_animation_metadata_path = run_meta_path
                    st.session_state.show_video_gallery = False
                    st.rerun()


# ══════════════════════════════════════════════════════════════════════════════
# AUDIO WORKSPACE
# ══════════════════════════════════════════════════════════════════════════════


def _audio_layer_controls(prefix: str, label: str) -> None:
    """Render mixing controls for one audio layer (SFX / Voice / Music)."""
    st.markdown(f"**{label}**")
    st.slider("Volume %", 0, 200, key=f"audio_{prefix}_volume")
    eq_cols = st.columns(3, gap="small")
    eq_cols[0].slider("Bass", -12.0, 12.0, step=0.5, key=f"audio_{prefix}_bass", format="%.1f dB")
    eq_cols[1].slider("Mid", -12.0, 12.0, step=0.5, key=f"audio_{prefix}_mid", format="%.1f dB")
    eq_cols[2].slider("Treble", -12.0, 12.0, step=0.5, key=f"audio_{prefix}_treble", format="%.1f dB")

    fx_cols = st.columns(3, gap="small")
    fx_cols[0].slider("Reverb", 0.0, 1.0, step=0.05, key=f"audio_{prefix}_reverb")
    fx_cols[1].slider("Rev. decay", 0.1, 1.0, step=0.05, key=f"audio_{prefix}_reverb_decay")
    fx_cols[2].slider("Pitch (st)", -6.0, 6.0, step=0.5, key=f"audio_{prefix}_pitch")

    pan_cols = st.columns(3, gap="small")
    pan_cols[0].slider("Pan (L/R)", -1.0, 1.0, step=0.1, key=f"audio_{prefix}_pan")
    pan_cols[1].slider("Fade in (s)", 0.0, 5.0, step=0.1, key=f"audio_{prefix}_fade_in")
    pan_cols[2].slider("Fade out (s)", 0.0, 5.0, step=0.1, key=f"audio_{prefix}_fade_out")
    st.slider("Offset (s)", 0.0, 10.0, step=0.1, key=f"audio_{prefix}_offset")


def _collect_layer_settings(prefix: str) -> AudioLayerSettings:
    return AudioLayerSettings(
        volume_pct=int(st.session_state.get(f"audio_{prefix}_volume", 100)),
        bass_db=float(st.session_state.get(f"audio_{prefix}_bass", 0)),
        mid_db=float(st.session_state.get(f"audio_{prefix}_mid", 0)),
        treble_db=float(st.session_state.get(f"audio_{prefix}_treble", 0)),
        reverb_amount=float(st.session_state.get(f"audio_{prefix}_reverb", 0)),
        reverb_decay=float(st.session_state.get(f"audio_{prefix}_reverb_decay", 0.4)),
        pitch_semitones=float(st.session_state.get(f"audio_{prefix}_pitch", 0)),
        pan=float(st.session_state.get(f"audio_{prefix}_pan", 0)),
        fade_in_sec=float(st.session_state.get(f"audio_{prefix}_fade_in", 0)),
        fade_out_sec=float(st.session_state.get(f"audio_{prefix}_fade_out", 0)),
        offset_sec=float(st.session_state.get(f"audio_{prefix}_offset", 0)),
    )


def _collect_mixer_settings() -> MixerSettings:
    return MixerSettings(
        master_volume_pct=int(st.session_state.get("audio_master_volume", 100)),
        normalize=bool(st.session_state.get("audio_master_normalize", True)),
        compress=bool(st.session_state.get("audio_master_compress", False)),
        compress_threshold_db=float(st.session_state.get("audio_master_compress_threshold", -20)),
        compress_ratio=float(st.session_state.get("audio_master_compress_ratio", 4)),
    )


def _load_audio_video_runs() -> list[dict[str, Any]]:
    """Load all video runs that can be used as audio sources."""
    return load_all_video_runs()


def render_audio_workspace(
    api_key: str,
    elevenlabs_api_key: str,
) -> None:
    """Full Audio workspace with 3-column layout: setup | generator+mixer | history."""

    for _pkey, _wkey in [
        ("_pending_audio_sfx_text", "audio_sfx_text"),
        ("_pending_audio_voice_text", "audio_voice_text"),
        ("_pending_audio_music_text", "audio_music_text"),
    ]:
        pending = st.session_state.pop(_pkey, None)
        if pending is not None:
            st.session_state[_wkey] = pending

    all_video_runs = _load_audio_video_runs()
    video_lookup: dict[str, dict[str, Any]] = {}
    video_labels: list[str] = []
    for run in all_video_runs:
        meta_path = run.get("metadata_path", "")
        folder = run.get("generation_folder_name", "untitled")
        provider = run.get("provider", "")
        model = run.get("model_label", "")
        label = f"{folder} | {provider} {model}".strip().rstrip("|").strip()
        video_lookup[meta_path] = run
        video_labels.append(label)

    meta_to_label = dict(zip(video_lookup.keys(), video_labels))
    label_to_meta = dict(zip(video_labels, video_lookup.keys()))

    audio_layout = st.columns([1.08, 2.36, 0.72], gap="large")

    # ── LEFT COLUMN: setup + source + generators ────────────────────────────
    with audio_layout[0]:
        with st.container(border=True):
            st.markdown('<div class="pt-rail-title">Audio setup</div>', unsafe_allow_html=True)

            if not elevenlabs_api_key:
                st.warning("ELEVENLABS_API_KEY not found. Add it to `.env` to enable audio generation.")
            if not api_key:
                st.warning("OPENAI_API_KEY not found. Video analysis requires it.")

            st.markdown('<hr class="pt-rail-divider">', unsafe_allow_html=True)
            st.markdown("**Source video**")
            source_mode = st.radio(
                "Source",
                options=["From video gallery", "Upload video"],
                key="audio_source_mode",
                label_visibility="collapsed",
                horizontal=True,
            )

            selected_video_path = ""
            selected_video_meta: dict[str, Any] = {}

            if source_mode == "From video gallery" and video_labels:
                current_meta = st.session_state.get("audio_selected_video_meta_path", "")
                current_label = meta_to_label.get(current_meta, video_labels[0] if video_labels else "")
                idx = video_labels.index(current_label) if current_label in video_labels else 0
                chosen_label = st.selectbox(
                    "Select animation",
                    options=video_labels,
                    index=idx,
                    key="_audio_video_select",
                )
                if chosen_label:
                    chosen_meta = label_to_meta.get(chosen_label, "")
                    st.session_state.audio_selected_video_meta_path = chosen_meta
                    run = video_lookup.get(chosen_meta, {})
                    paths = run.get("output_paths", [])
                    if paths:
                        selected_video_path = paths[0]
                    selected_video_meta = run
            elif source_mode == "From video gallery":
                st.caption("No videos found. Generate some in the Video tab first.")
            else:
                uploaded = st.file_uploader("Upload a video file", type=["mp4", "webm", "mov"], key="_audio_upload")
                if uploaded:
                    upload_dir = AUDIO_OUTPUTS_DIR / "_uploads"
                    upload_dir.mkdir(parents=True, exist_ok=True)
                    dest = upload_dir / uploaded.name
                    dest.write_bytes(uploaded.getvalue())
                    selected_video_path = str(dest)
                    st.session_state.audio_uploaded_video_path = selected_video_path

            if selected_video_path and Path(selected_video_path).exists():
                st.caption(f"`{Path(selected_video_path).name}`")
            else:
                st.caption("No video selected.")

            st.markdown('<hr class="pt-rail-divider">', unsafe_allow_html=True)

            # ── Analyze button ──────────────────────────
            if st.button(
                "Analyze video for audio",
                key="audio_analyze_btn",
                width="stretch",
                disabled=not (selected_video_path and api_key),
            ):
                with cool_loading("Analyzing video with GPT-4o…", kind="video"):
                    try:
                        original_prompt = selected_video_meta.get(
                            "prompt",
                            selected_video_meta.get("original_user_prompt", ""),
                        )
                        analysis = analyze_video_for_audio(
                            api_key=api_key,
                            video_path=selected_video_path,
                            original_prompt=original_prompt,
                            metadata=selected_video_meta,
                        )
                        st.session_state.audio_analysis = analysis
                        st.session_state._pending_audio_sfx_text = analysis.get("sfx_description", "")
                        st.session_state._pending_audio_voice_text = analysis.get("dialogue_guess", "")
                        st.session_state._pending_audio_music_text = analysis.get("music_mood", "")
                        st.rerun()
                    except Exception as exc:
                        st.error(f"Analysis failed: {exc}")

            analysis = st.session_state.get("audio_analysis", {})
            if analysis:
                with st.expander("Analysis results", expanded=True):
                    st.caption(f"**Scene:** {analysis.get('scene_description', '')}")
                    st.caption(f"**Has audio:** {'Yes' if analysis.get('has_audio') else 'No'}")

        # ── Generation controls ─────────────────────────
        with st.container(border=True):
            st.markdown('<div class="pt-rail-title">Generate audio layers</div>', unsafe_allow_html=True)

            gen_tabs = st.tabs(["Lip Sync", "SFX", "Voice", "Music"])

            # Lip Sync tab
            with gen_tabs[0]:
                st.caption(
                    "Detects when a character's mouth is open, then generates "
                    "timed dialogue that starts and stops with the lip movement."
                )
                st.slider(
                    "Sensitivity (lower = stricter)",
                    0.05, 0.30, step=0.01,
                    key="audio_lipsync_sensitivity",
                    help="Dark-pixel ratio threshold for mouth-open detection. "
                         "Lower values require a more obviously open mouth.",
                )
                ls_voice_label = st.selectbox(
                    "Voice for lip sync",
                    options=list(VOICE_PRESETS.keys()),
                    key="_audio_lipsync_voice_preset",
                )
                ls_voice_id = VOICE_PRESETS.get(ls_voice_label) or st.session_state.audio_voice_id

                detect_col, gen_col = st.columns(2, gap="small")
                if detect_col.button(
                    "Detect mouth timing",
                    key="audio_lipsync_detect_btn",
                    width="stretch",
                    disabled=not selected_video_path,
                ):
                    with cool_loading("Scanning frames for mouth movement…", kind="video"):
                        try:
                            segs = detect_mouth_timing(
                                selected_video_path,
                                dark_ratio_threshold=float(st.session_state.audio_lipsync_sensitivity),
                            )
                            st.session_state.audio_lipsync_segments = [
                                {"start": s.start_sec, "end": s.end_sec, "dur": s.duration_sec}
                                for s in segs
                            ]
                            st.session_state._lipsync_detection_ran = True
                            st.rerun()
                        except Exception as exc:
                            st.error(f"Detection failed: {exc}")

                stored_segs = st.session_state.get("audio_lipsync_segments", [])
                detection_ran = st.session_state.get("_lipsync_detection_ran", False)
                if stored_segs:
                    st.success(f"Found {len(stored_segs)} speaking segment(s)")
                    for i, s in enumerate(stored_segs):
                        st.caption(f"  {i+1}. {s['start']:.1f}s – {s['end']:.1f}s ({s['dur']:.1f}s)")
                elif detection_ran:
                    st.warning(
                        "No mouth movement detected in this video. "
                        "Try lowering the sensitivity slider, or use the "
                        "Voice tab to generate narration instead."
                    )
                else:
                    st.caption("Click 'Detect mouth timing' to scan the video.")

                if gen_col.button(
                    "Generate lip sync audio",
                    key="audio_lipsync_gen_btn",
                    width="stretch",
                    disabled=not (stored_segs and elevenlabs_api_key and api_key and selected_video_path),
                ):
                    with cool_loading("Generating timed dialogue…", kind="audio"):
                        try:
                            seg_objects = [
                                MouthSegment(s["start"], s["end"], s["dur"])
                                for s in stored_segs
                            ]
                            original_prompt = selected_video_meta.get(
                                "prompt",
                                selected_video_meta.get("original_user_prompt", ""),
                            )
                            path = generate_lipsync_audio(
                                elevenlabs_api_key=elevenlabs_api_key,
                                openai_api_key=api_key,
                                video_path=selected_video_path,
                                segments=seg_objects,
                                voice_id=ls_voice_id,
                                model_id=st.session_state.audio_voice_model,
                                original_prompt=original_prompt,
                                metadata=selected_video_meta,
                            )
                            st.session_state.audio_lipsync_path = str(path)
                            st.session_state.audio_voice_path = str(path)
                            st.rerun()
                        except Exception as exc:
                            st.error(f"Lip sync generation failed: {exc}")

                lipsync_path = st.session_state.get("audio_lipsync_path", "")
                if lipsync_path and Path(lipsync_path).exists():
                    st.audio(lipsync_path)
                    st.caption(f"`{Path(lipsync_path).name}`")

            # SFX tab
            with gen_tabs[1]:
                st.text_area("SFX description", key="audio_sfx_text", height=80,
                             placeholder="ocean waves crashing, seagulls, light breeze...")
                sfx_cols = st.columns(2, gap="small")
                sfx_cols[0].slider("Duration (s)", 1.0, 30.0, step=0.5, key="audio_sfx_duration")
                sfx_cols[1].slider("Prompt influence", 0.0, 1.0, step=0.05, key="audio_sfx_prompt_influence")
                st.toggle("Loop", key="audio_sfx_loop")
                _sfx_text = (st.session_state.get("audio_sfx_text") or "").strip()
                if st.button("Generate SFX", key="audio_gen_sfx_btn", width="stretch",
                             disabled=not elevenlabs_api_key):
                    if not _sfx_text:
                        st.warning("Type an SFX description or analyze a video first.")
                    else:
                        with cool_loading("Generating sound effects…", kind="audio"):
                            try:
                                path = generate_sfx(
                                    api_key=elevenlabs_api_key,
                                    text=_sfx_text,
                                    duration_seconds=float(st.session_state.audio_sfx_duration),
                                    prompt_influence=float(st.session_state.audio_sfx_prompt_influence),
                                    loop=bool(st.session_state.audio_sfx_loop),
                                )
                                st.session_state.audio_sfx_path = str(path)
                                st.rerun()
                            except Exception as exc:
                                st.error(f"SFX generation failed: {exc}")
                if st.session_state.audio_sfx_path and Path(st.session_state.audio_sfx_path).exists():
                    st.audio(st.session_state.audio_sfx_path)
                    st.caption(f"`{Path(st.session_state.audio_sfx_path).name}`")

            # Voice tab
            with gen_tabs[2]:
                st.text_area("Dialogue / narration", key="audio_voice_text", height=80,
                             placeholder="Hey there! Welcome to the wild side of Florida!")
                voice_preset_label = st.selectbox(
                    "Voice",
                    options=list(VOICE_PRESETS.keys()),
                    key="_audio_voice_preset",
                )
                selected_voice_id = VOICE_PRESETS.get(voice_preset_label)
                if selected_voice_id is not None:
                    st.session_state.audio_voice_id = selected_voice_id

                with st.expander("Voice library search"):
                    st.text_input("Search voices", key="audio_voice_search",
                                  placeholder="e.g. deep male narrator")
                    if st.button("Search", key="audio_voice_search_btn"):
                        try:
                            voices = list_voices(elevenlabs_api_key, st.session_state.audio_voice_search)
                            for v in voices[:10]:
                                vc = st.columns([2, 1])
                                vc[0].caption(f"**{v['name']}** — {v['labels']}")
                                if vc[1].button("Use", key=f"voice_pick_{v['voice_id']}"):
                                    st.session_state.audio_voice_id = v["voice_id"]
                                    st.rerun()
                        except Exception as exc:
                            st.error(f"Voice search failed: {exc}")

                tts_model = st.selectbox(
                    "TTS model",
                    options=[m[0] for m in ELEVENLABS_TTS_MODELS],
                    format_func=lambda x: dict(ELEVENLABS_TTS_MODELS).get(x, x),
                    key="audio_voice_model",
                )
                _voice_text = (st.session_state.get("audio_voice_text") or "").strip()
                _voice_id = (st.session_state.get("audio_voice_id") or "").strip() or "JBFqnCBsd6RMkjVDRZzb"
                if st.button("Generate voice", key="audio_gen_voice_btn", width="stretch",
                             disabled=not elevenlabs_api_key):
                    if not _voice_text:
                        st.warning("Type dialogue/narration or analyze a video first.")
                    else:
                        with cool_loading("Generating speech…", kind="audio"):
                            try:
                                path = generate_voice(
                                    api_key=elevenlabs_api_key,
                                    text=_voice_text,
                                    voice_id=_voice_id,
                                    model_id=st.session_state.audio_voice_model,
                                )
                                st.session_state.audio_voice_path = str(path)
                                st.rerun()
                            except Exception as exc:
                                st.error(f"Voice generation failed: {exc}")
                if st.session_state.audio_voice_path and Path(st.session_state.audio_voice_path).exists():
                    st.audio(st.session_state.audio_voice_path)
                    st.caption(f"`{Path(st.session_state.audio_voice_path).name}`")

            # Music tab
            with gen_tabs[3]:
                st.text_area("Music mood / direction", key="audio_music_text", height=80,
                             placeholder="upbeat tropical pop, ukulele, steel drums, 120 BPM")
                st.slider("Duration (seconds)", 5, 60, step=1, key="audio_music_duration_sec")
                _music_text = (st.session_state.get("audio_music_text") or "").strip()
                if st.button("Generate music", key="audio_gen_music_btn", width="stretch",
                             disabled=not elevenlabs_api_key):
                    if not _music_text:
                        st.warning("Type a music mood/direction or analyze a video first.")
                    else:
                        with cool_loading("Composing music…", kind="audio"):
                            try:
                                path = generate_music(
                                    api_key=elevenlabs_api_key,
                                    prompt=_music_text,
                                    duration_ms=int(st.session_state.audio_music_duration_sec) * 1000,
                                )
                                st.session_state.audio_music_path = str(path)
                                st.rerun()
                            except Exception as exc:
                                st.error(f"Music generation failed: {exc}")
                if st.session_state.audio_music_path and Path(st.session_state.audio_music_path).exists():
                    st.audio(st.session_state.audio_music_path)
                    st.caption(f"`{Path(st.session_state.audio_music_path).name}`")

    # ── MIDDLE COLUMN: preview + mixer + export ─────────────────────────────
    with audio_layout[1]:
        with st.container(border=True):
            render_section_heading("Audio", "Mix and export audio for your animations", "")

            if selected_video_path and Path(selected_video_path).exists():
                st.video(selected_video_path)
            else:
                st.info("Select or upload a video in the setup panel to begin.")

            st.markdown('<hr class="pt-rail-divider">', unsafe_allow_html=True)

            # ── Per-layer mixer ─────────────────────
            has_sfx = bool(st.session_state.audio_sfx_path and Path(st.session_state.audio_sfx_path).exists())
            has_voice = bool(st.session_state.audio_voice_path and Path(st.session_state.audio_voice_path).exists())
            has_music = bool(st.session_state.audio_music_path and Path(st.session_state.audio_music_path).exists())
            layer_count = sum([has_sfx, has_voice, has_music])

            if layer_count == 0:
                st.caption("Generate at least one audio layer (SFX, Voice, or Music) to start mixing.")
            else:
                st.markdown("### Layer mixer")

                mixer_tabs = st.tabs(
                    [t for t, h in [("SFX", has_sfx), ("Voice", has_voice), ("Music", has_music)] if h]
                )
                tab_idx = 0
                if has_sfx:
                    with mixer_tabs[tab_idx]:
                        st.audio(st.session_state.audio_sfx_path)
                        _audio_layer_controls("sfx", "SFX / Ambience")
                    tab_idx += 1
                if has_voice:
                    with mixer_tabs[tab_idx]:
                        st.audio(st.session_state.audio_voice_path)
                        _audio_layer_controls("voice", "Voice / Dialogue")
                    tab_idx += 1
                if has_music:
                    with mixer_tabs[tab_idx]:
                        st.audio(st.session_state.audio_music_path)
                        _audio_layer_controls("music", "Background Music")

                st.markdown('<hr class="pt-rail-divider">', unsafe_allow_html=True)

                # ── Master controls ─────────────────
                st.markdown("### Master")
                master_cols = st.columns(3, gap="small")
                master_cols[0].slider("Master volume %", 0, 200, key="audio_master_volume")
                master_cols[1].toggle("Normalize loudness", key="audio_master_normalize")
                master_cols[2].toggle("Compression", key="audio_master_compress")
                if st.session_state.audio_master_compress:
                    comp_cols = st.columns(2, gap="small")
                    comp_cols[0].slider("Threshold (dB)", -40.0, 0.0, step=1.0,
                                        key="audio_master_compress_threshold")
                    comp_cols[1].slider("Ratio", 1.0, 20.0, step=0.5,
                                        key="audio_master_compress_ratio")

                st.markdown('<hr class="pt-rail-divider">', unsafe_allow_html=True)

                # ── Mix + Export buttons ────────────
                action_cols = st.columns(2, gap="medium")
                if action_cols[0].button("Preview mix", key="audio_preview_mix_btn", width="stretch"):
                    with cool_loading("Mixing audio layers…", kind="audio"):
                        try:
                            paths: list[Path] = []
                            settings: list[AudioLayerSettings] = []
                            if has_sfx:
                                paths.append(Path(st.session_state.audio_sfx_path))
                                settings.append(_collect_layer_settings("sfx"))
                            if has_voice:
                                paths.append(Path(st.session_state.audio_voice_path))
                                settings.append(_collect_layer_settings("voice"))
                            if has_music:
                                paths.append(Path(st.session_state.audio_music_path))
                                settings.append(_collect_layer_settings("music"))

                            AUDIO_OUTPUTS_DIR.mkdir(parents=True, exist_ok=True)
                            mix_path = AUDIO_OUTPUTS_DIR / "_preview_mix.mp3"
                            mix_audio_layers(
                                layer_paths=paths,
                                layer_settings=settings,
                                mixer_settings=_collect_mixer_settings(),
                                output_path=mix_path,
                            )
                            st.session_state.audio_mixed_path = str(mix_path)
                            st.rerun()
                        except Exception as exc:
                            st.error(f"Mix failed: {exc}")

                if action_cols[1].button(
                    "Export to video",
                    key="audio_export_btn",
                    width="stretch",
                    disabled=not (st.session_state.audio_mixed_path and selected_video_path),
                ):
                    with cool_loading("Muxing audio into video…", kind="video"):
                        try:
                            video_p = Path(selected_video_path)
                            out_name = f"{video_p.stem}_with_audio.mp4"
                            out_path = video_p.parent / out_name
                            mux_audio_into_video(
                                video_path=selected_video_path,
                                audio_path=st.session_state.audio_mixed_path,
                                output_path=out_path,
                            )
                            st.session_state.audio_final_video_path = str(out_path)
                            st.rerun()
                        except Exception as exc:
                            st.error(f"Export failed: {exc}")

                if st.session_state.audio_mixed_path and Path(st.session_state.audio_mixed_path).exists():
                    st.markdown("**Mixed audio preview:**")
                    st.audio(st.session_state.audio_mixed_path)

                if st.session_state.audio_final_video_path and Path(st.session_state.audio_final_video_path).exists():
                    st.markdown("**Final video with audio:**")
                    st.video(st.session_state.audio_final_video_path)
                    st.caption(f"`{st.session_state.audio_final_video_path}`")

    # ── RIGHT COLUMN: audio file history ────────────────────────────────────
    with audio_layout[2]:
        with st.container(border=True):
            st.markdown('<div class="pt-panel-title">Audio history</div>', unsafe_allow_html=True)
            st.caption(f"Folder: `{AUDIO_OUTPUTS_DIR.resolve()}`")

            audio_files = sorted(
                AUDIO_OUTPUTS_DIR.glob("*.mp3"),
                key=lambda p: p.stat().st_mtime if p.exists() else 0,
                reverse=True,
            ) if AUDIO_OUTPUTS_DIR.exists() else []

            final_videos = sorted(
                [
                    p for d in [AUDIO_OUTPUTS_DIR]
                    if d.exists()
                    for p in d.parent.rglob("*_with_audio.mp4")
                ],
                key=lambda p: p.stat().st_mtime if p.exists() else 0,
                reverse=True,
            )[:10]

            if final_videos:
                st.markdown("**Recent exports**")
                for vp in final_videos[:5]:
                    with st.container(border=True):
                        st.caption(vp.name)
                        st.video(str(vp))

            if audio_files:
                st.divider()
                st.markdown("**Generated audio clips**")
                for af in audio_files[:12]:
                    if af.name.startswith("_"):
                        continue
                    with st.container(border=True):
                        kind = "SFX" if "sfx" in af.name else "Voice" if "voice" in af.name else "Music" if "music" in af.name else "Audio"
                        st.caption(f"{kind} — {af.name}")
                        st.audio(str(af))
            elif not final_videos:
                st.caption("No audio files yet. Generate SFX, voice, or music to see them here.")


def render_video_edit_extend_panel(
    video_run: dict[str, Any],
    api_key: str,
    gemini_api_key: str,
    xai_api_key: str = "",
) -> None:
    metadata_path = video_run.get("metadata_path", "")
    provider = video_run.get("provider", "")
    model_label = video_run.get("model_label", "")
    video_path = (video_run.get("output_paths") or [""])[0]
    panel_key = sanitize_filename_base(metadata_path or video_run.get("generation_folder_name", "video"))

    st.divider()
    with st.container(border=True):
        st.markdown("**Extend animation**")
        st.caption(f"Selected: `{video_run.get('generation_folder_name', 'latest animation')}` | {provider} {model_label}")
        if video_path and Path(video_path).exists():
            st.video(video_path)
        else:
            st.caption("Video file missing locally. Provider extensions may still work.")

        # xAI extension requires the source clip to be 2–15s (per xAI video docs).
        # Extended outputs (>15s) cannot be extended again by the API.
        xai_source_duration = video_run.get("xai_video_duration") or video_run.get("duration_seconds") or 0
        try:
            xai_source_duration = int(xai_source_duration)
        except (TypeError, ValueError):
            xai_source_duration = 0
        xai_duration_too_long = provider == "xAI" and xai_source_duration > 15
        extend_supported = (
            (provider == "OpenAI" and bool(video_run.get("video_id")))
            or (
                provider == "Google"
                and bool(video_run.get("google_video_reference"))
                and str(video_run.get("api_model", "")).startswith("veo-3.1")
            )
            or (
                provider == "xAI"
                and bool(video_run.get("xai_video_url"))
                and not xai_duration_too_long
            )
        )

        if True:
            apply_pending_field_update("video_extend_instructions")
            extend_placeholder = (
                "Describe what happens in the next 8–10 seconds. The model continues from the last frame of this clip, "
                "so write it like the next beat of the same scene (camera move, action, lighting, any new element)."
                if provider == "xAI"
                else "Tell the model what should happen in the next 8 seconds."
            )
            st.text_area(
                "Extension instructions",
                key="video_extend_instructions",
                height=110,
                placeholder=extend_placeholder,
            )
            render_voice_input_controls("video_extend_instructions", "Video extend prompt", api_key)
            extend_options = [8, 16] if provider == "OpenAI" else [8, 10] if provider == "xAI" else [8]
            if st.session_state.video_extend_seconds not in extend_options:
                st.session_state.video_extend_seconds = extend_options[-1]
            extend_help = (
                "Grok extension adds 8 or 10 new seconds and returns a single stitched clip "
                "(original + extension). The input clip must be 2–15 seconds."
                if provider == "xAI"
                else "Use 8 seconds to turn an 8-second clip into a longer sequence. Sora can also request 16 new seconds."
            )
            st.selectbox(
                "Extend by",
                options=extend_options,
                key="video_extend_seconds",
                help=extend_help,
            )
            if provider == "xAI" and xai_source_duration > 0:
                projected_total = xai_source_duration + int(st.session_state.video_extend_seconds)
                st.caption(
                    f"Projected total length: **{xai_source_duration}s + {int(st.session_state.video_extend_seconds)}s "
                    f"= {projected_total}s** (one stitched video)."
                )
            if provider == "xAI" and extend_supported:
                _inherited_asset = str(
                    video_run.get("asset_type") or video_run.get("product_type") or "Postcard"
                )
                _inherited_chroma = str(video_run.get("chroma_key_name") or "Super light gray")
                st.caption(
                    f"Stage rules carried over: **{_inherited_asset}** containment + flat "
                    f"**{_inherited_chroma.lower()}** outside the frame, locked camera, no reframing. "
                    "Your instructions describe what happens inside that same stage."
                )
            if provider == "Google" and not str(video_run.get("api_model", "")).startswith("veo-3.1"):
                st.info("Google video extension needs a saved Veo 3.1 video reference.")
            elif provider == "xAI" and xai_duration_too_long:
                st.warning(
                    f"This clip is {xai_source_duration}s. Grok can only extend videos that are 2–15s, "
                    "so extending an already-extended clip isn't supported by the API."
                )
            elif provider == "xAI" and not video_run.get("xai_video_url"):
                st.warning(
                    "Grok's video URL for this run isn't on file. xAI video URLs are ephemeral and expire, "
                    "which means very old Grok runs can't be extended via the API. "
                    "Re-generate the clip to enable extension."
                )
            elif not extend_supported:
                st.info("Extension needs a saved provider video reference from a completed generation.")
            if st.button(
                "Extend selected animation",
                type="primary",
                width="stretch",
                disabled=not extend_supported or (provider == "OpenAI" and not api_key) or (provider == "Google" and not gemini_api_key) or (provider == "xAI" and not xai_api_key),
                key=f"extend_video_{panel_key}",
            ):
                started_at = time.time()
                progress_bar = st.progress(3, text="0%")

                def update_followup_progress(message: str) -> None:
                    _ = message
                    elapsed_seconds = int(time.time() - started_at)
                    progress_value = min(95, 8 + int((elapsed_seconds / 240) * 82))
                    progress_bar.progress(progress_value, text=f"{progress_value}%")

                try:
                    with openai_status_updates(update_followup_progress):
                        if provider == "Google":
                            run_google_veo_extension_generation(
                                gemini_api_key=gemini_api_key,
                                source_run=video_run,
                                prompt=st.session_state.video_extend_instructions.strip(),
                                extension_seconds=int(st.session_state.video_extend_seconds),
                            )
                        elif provider == "xAI":
                            run_xai_grok_extension_generation(
                                xai_api_key=xai_api_key,
                                source_run=video_run,
                                prompt=st.session_state.video_extend_instructions.strip(),
                                extension_seconds=int(st.session_state.video_extend_seconds),
                            )
                        else:
                            run_openai_video_followup_generation(
                                api_key=api_key,
                                source_run=video_run,
                                action="extend",
                                prompt=st.session_state.video_extend_instructions.strip(),
                                extension_seconds=int(st.session_state.video_extend_seconds),
                            )
                    progress_bar.progress(100, text="100%")
                    st.rerun()
                except Exception as exc:
                    progress_bar.progress(100, text="Failed")
                    st.error(f"Video extension failed: {exc}")


def render_front_artwork_controls(
    api_key: str,
    design_template_options: dict[str, Any],
    recent_image_lookup: dict[str, Any],
    custom_design_templates: dict[str, Any],
) -> None:
    if not api_key:
        st.warning(
            "OPENAI_API_KEY is not set. Add it to your environment or local .env file "
            "before generating artwork."
        )

    mode_title, mode_body, primary_button_label = get_mode_copy(
        st.session_state.generation_mode
    )
    with st.container(border=True):
        render_section_heading("Workspace", mode_title, mode_body)
        render_status_message()

        if st.session_state.generation_mode == "New":
            st.text_input(
                "Project name",
                key="project_name",
                placeholder="Optional",
            )
            _new_product_word = (
                "sticker" if is_sticker_product(_session_product_type())
                else "screen print" if is_screen_print_product(_session_product_type())
                else "postcard"
            )
            if is_sticker_product(_session_product_type()):
                st.selectbox(
                    "Sticker shape",
                    options=STICKER_SHAPE_OPTIONS,
                    key="sticker_shape",
                )

            st.selectbox(
                "Prompt preset",
                options=get_prompt_preset_names(),
                key="prompt_preset",
                on_change=sync_prompt_with_preset,
                help=(
                    "Pick one of the 48 Florida postcard concepts to auto-fill the "
                    "design prompt AND snap the design template + style preset to "
                    "match the reference-shelf aesthetic.  Pick 'Blank custom prompt' "
                    "to write your own prompt without changing template selection."
                ),
            )
            apply_pending_field_update("design_prompt")
            st.text_area(
                "Design prompt",
                key="design_prompt",
                height=140,
                placeholder=f"Describe the {_new_product_word} artwork you want to create.",
            )
            render_prepare_prompt_controls("design_prompt", api_key, context="image_design")
            render_voice_input_controls(
                "design_prompt",
                "Design prompt",
                api_key,
                )

            st.selectbox(
                "Design template",
                options=list(design_template_options.keys()),
                key="template_selection",
                on_change=sync_style_with_design_template,
            )
            st.selectbox(
                "Style preset",
                options=get_style_names_for_design_template(
                    st.session_state.template_selection
                ),
                key="style_preset",
            )

            selected_design_template = design_template_options[
                st.session_state.template_selection
            ]
            selected_style = resolve_style_preset_for_prompt(
                st.session_state.style_preset,
                st.session_state.template_selection,
            )

            effective_base = sanitize_filename_base(
                get_effective_new_base_name(
                    st.session_state.project_name,
                    st.session_state.design_prompt,
                )
            )
            detail_parts = [f"File base: `{effective_base}`", selected_style["name"]]
            if selected_design_template["name"]:
                detail_parts.append(selected_design_template["name"])
            st.caption(" | ".join(detail_parts))
            st.caption(selected_style["description"])

            batch_column, batch_count_column = st.columns([1.2, 1], gap="large")
            batch_column.checkbox(
                "Batch generation",
                key="batch_mode",
                help="Generate multiple source image variations in one run.",
            )
            if st.session_state.batch_mode:
                batch_count_column.selectbox(
                    "Variations",
                    options=BATCH_OPTIONS,
                    key="batch_count",
                )
                batch_count = int(st.session_state.batch_count)
            else:
                batch_count = 1
                batch_count_column.caption("1 version")

            with st.expander("Reference assets", expanded=False):
                render_reference_asset_slot()

            prompt_error = ""
            composed_prompt = ""
            uploaded_reference_files = st.session_state.get(REFERENCE_UPLOADER_KEY, [])
            reference_prompt_bundle: dict[str, Any] | None = None
            try:
                composed_prompt = build_generation_prompt(
                    st.session_state.design_prompt,
                    st.session_state.style_preset,
                    design_template_name=selected_design_template["name"] or None,
                    design_template_text=selected_design_template["text"] or None,
                    custom_style_template_name=None,
                    custom_style_template_text=None,
                    product_type=_session_product_type(),
                    sticker_shape=_session_sticker_shape(),
                )
                if uploaded_reference_files:
                    with tempfile.TemporaryDirectory() as preview_temp_dir:
                        reference_prompt_bundle = prepare_reference_bundle(
                            list(uploaded_reference_files),
                            Path(preview_temp_dir),
                        )
                        composed_prompt = append_reference_context_to_prompt(
                            composed_prompt,
                            reference_prompt_bundle,
                        )
            except ValueError as exc:
                prompt_error = str(exc)
            except RuntimeError as exc:
                prompt_error = str(exc)

            with st.expander("Prompt preview", expanded=False):
                if prompt_error:
                    st.info(prompt_error)
                else:
                    st.code(composed_prompt, language="text")

            if st.button(primary_button_label, type="primary", width="stretch"):
                def _run_new_design_work() -> None:
                    try:
                        if not api_key:
                            raise RuntimeError(
                                "OPENAI_API_KEY is missing. Add it to your environment and try again."
                            )
                        if prompt_error:
                            raise RuntimeError(prompt_error)

                        batch_to_run = batch_count
                        reference_text_note_summaries: list[str] = []
                        reference_visual_asset_count = 0
                        reference_video_count = 0
                        reference_text_count = 0

                        def execute_new_design(reference_bundle: dict[str, Any] | None) -> None:
                            base_name_input = get_effective_new_base_name(
                                st.session_state.project_name,
                                st.session_state.design_prompt,
                            )
                            metadata_context = {
                                "generation_mode": "new",
                                "display_prompt_summary": st.session_state.design_prompt.strip(),
                                "project_name": st.session_state.project_name.strip(),
                                "original_user_prompt": st.session_state.design_prompt.strip(),
                                "generation_request_text": st.session_state.design_prompt.strip(),
                                "final_composed_prompt": composed_prompt,
                                "selected_style_preset": selected_style["name"],
                                "selected_style_category": selected_style["category"],
                                "selected_style_description": selected_style["description"],
                                "selected_template_name": selected_design_template["name"] or None,
                                "selected_template_source": selected_design_template["source"],
                                "selected_template_text": selected_design_template["text"] or None,
                                "selected_custom_template": (
                                    selected_design_template["name"]
                                    if selected_design_template["source"] == "custom"
                                    else None
                                ),
                                "selected_custom_style_template": None,
                                "selected_custom_style_template_text": None,
                                "base_image_path": None,
                                "base_image_kind": None,
                                "base_generation_folder_name": None,
                                "base_generation_folder_path": None,
                                "base_metadata_path": None,
                                "variation_instructions": None,
                                "edit_instructions": None,
                                "change_strength": None,
                                "reference_text_note_summaries": reference_text_note_summaries,
                                "reference_visual_asset_count": reference_visual_asset_count,
                                "reference_video_count": reference_video_count,
                                "reference_text_count": reference_text_count,
                            }

                            if reference_bundle:
                                def new_source_builder(
                                    client: OpenAI,
                                    path_set: Any,
                                    index: int,
                                ) -> None:
                                    _ = index
                                    generate_source_image_from_references(
                                        client,
                                        composed_prompt,
                                        reference_bundle["api_image_paths"],
                                        path_set.source_path,
                                        transparent_bg=is_sticker_product(
                                            _session_product_type()
                                        ),
                                    )

                                execute_generation_run(
                                    api_key=api_key,
                                    batch_count=batch_to_run,
                                    base_name_input=base_name_input,
                                    source_builder=new_source_builder,
                                    metadata_context=metadata_context,
                                    reference_bundle=reference_bundle,
                                )
                                return

                            def new_source_builder(
                                client: OpenAI,
                                path_set: Any,
                                index: int,
                            ) -> None:
                                _ = index
                                generate_source_image(
                                    client,
                                    composed_prompt,
                                    path_set.source_path,
                                    transparent_bg=is_sticker_product(
                                        _session_product_type()
                                    ),
                                )

                            execute_generation_run(
                                api_key=api_key,
                                batch_count=batch_to_run,
                                base_name_input=base_name_input,
                                source_builder=new_source_builder,
                                metadata_context=metadata_context,
                            )

                        if uploaded_reference_files:
                            with tempfile.TemporaryDirectory() as reference_temp_dir:
                                reference_bundle = prepare_reference_bundle(
                                    list(uploaded_reference_files),
                                    Path(reference_temp_dir),
                                )
                                reference_text_note_summaries = [
                                    summarize_reference_note(note["text"])
                                    for note in reference_bundle.get("text_notes", [])
                                ]
                                reference_visual_asset_count = len(
                                    reference_bundle.get("api_image_paths", [])
                                )
                                reference_video_count = reference_bundle["summary"].get("video_count", 0)
                                reference_text_count = reference_bundle["summary"].get("text_count", 0)
                                execute_new_design(reference_bundle)
                        else:
                            execute_new_design(None)
                    except Exception as exc:
                        st.session_state.status_message = f"Generation failed: {exc}"
                        st.session_state.status_level = "error"
                schedule_image_generation_dialog(_run_new_design_work)

            _render_preset_batch_block(api_key)

        elif st.session_state.generation_mode == "Create Variations":
            selected_recent_image = render_recent_image_selector(
                recent_image_lookup,
                title="Recent image selector",
            )

            top_columns = st.columns([1, 1], gap="large")
            top_columns[0].text_input(
                "Project name",
                key="project_name",
                placeholder="Optional",
            )
            top_columns[1].selectbox(
                "Change strength",
                options=VARIATION_STRENGTH_LABELS,
                key="variation_strength",
            )
            if is_sticker_product(_session_product_type()):
                st.selectbox(
                    "Sticker shape",
                    options=STICKER_SHAPE_OPTIONS,
                    key="sticker_shape",
                )
            effective_base = sanitize_filename_base(
                get_effective_existing_base_name(
                    st.session_state.project_name,
                    selected_recent_image,
                )
            )
            st.caption(f"File base: `{effective_base}`")
            apply_pending_field_update("variation_instructions")
            st.text_area(
                "Variation instructions",
                key="variation_instructions",
                height=120,
                placeholder="Describe what should change while staying related to the original image.",
            )
            render_prepare_prompt_controls("variation_instructions", api_key, context="image_variation")
            render_voice_input_controls(
                "variation_instructions",
                "Variation prompt",
                api_key,
            )

            prompt_error = ""
            variation_prompt = ""
            if selected_recent_image:
                try:
                    variation_prompt = build_variation_prompt(
                        selected_recent_image,
                        st.session_state.variation_instructions,
                        st.session_state.variation_strength,
                        product_type=_session_product_type(),
                        sticker_shape=_session_sticker_shape(),
                    )
                except ValueError as exc:
                    prompt_error = str(exc)

            with st.expander("Prompt preview", expanded=False):
                if prompt_error:
                    st.info(prompt_error)
                elif variation_prompt:
                    st.code(variation_prompt, language="text")

            if st.button(primary_button_label, type="primary", width="stretch"):
                def _run_variation_work() -> None:
                    try:
                        if not api_key:
                            raise RuntimeError(
                                "OPENAI_API_KEY is missing. Add it to your environment and try again."
                            )
                        if not selected_recent_image:
                            raise RuntimeError(
                                "Please choose a recent image to build from."
                            )
                        if prompt_error:
                            raise RuntimeError(prompt_error)
    
                        base_name_input = get_effective_existing_base_name(
                            st.session_state.project_name,
                            selected_recent_image,
                        )
    
                        def variation_source_builder(
                            client: OpenAI,
                            path_set: Any,
                            index: int,
                        ) -> None:
                            _ = index
                            edit_source_image(
                                client,
                                variation_prompt,
                                selected_recent_image["image_path"],
                                path_set.source_path,
                                transparent_bg=is_sticker_product(
                                    _session_product_type()
                                ),
                            )
    
                        execute_generation_run(
                            api_key=api_key,
                            batch_count=1,
                            base_name_input=base_name_input,
                            source_builder=variation_source_builder,
                            metadata_context={
                                "generation_mode": "create_variations",
                                "display_prompt_summary": st.session_state.variation_instructions.strip(),
                                "project_name": st.session_state.project_name.strip(),
                                "original_user_prompt": selected_recent_image[
                                    "original_user_prompt"
                                ],
                                "generation_request_text": st.session_state.variation_instructions.strip(),
                                "final_composed_prompt": variation_prompt,
                                "selected_style_preset": selected_recent_image.get(
                                    "selected_style_preset",
                                    "",
                                ),
                                "selected_style_category": selected_recent_image.get(
                                    "selected_style_category",
                                    "",
                                ),
                                "selected_style_description": "",
                                "selected_template_name": selected_recent_image.get(
                                    "selected_template_name",
                                    None,
                                ),
                                "selected_template_source": None,
                                "selected_template_text": None,
                                "selected_custom_template": None,
                                "selected_custom_style_template": selected_recent_image.get(
                                    "selected_custom_style_template",
                                    None,
                                ),
                                "selected_custom_style_template_text": None,
                                "base_image_path": selected_recent_image["image_path"],
                                "base_image_kind": selected_recent_image["image_kind"],
                                "base_generation_folder_name": selected_recent_image[
                                    "generation_folder_name"
                                ],
                                "base_generation_folder_path": selected_recent_image[
                                    "generation_folder_path"
                                ],
                                "base_metadata_path": selected_recent_image["metadata_path"],
                                "variation_instructions": st.session_state.variation_instructions.strip(),
                                "edit_instructions": None,
                                "change_strength": st.session_state.variation_strength,
                                "reference_text_note_summaries": [],
                                "reference_visual_asset_count": 0,
                                "reference_video_count": 0,
                                "reference_text_count": 0,
                            },
                        )
                    except Exception as exc:
                        st.session_state.status_message = f"Variation failed: {exc}"
                        st.session_state.status_level = "error"
                schedule_image_generation_dialog(_run_variation_work)

        elif st.session_state.generation_mode == "From Library":
            _, library_designs = list_final_postcard_designs()
            if not library_designs:
                st.info("No designs found in the Final Postcard Designs folder.")
            else:
                render_section_heading("Source design", "Library postcard", "")
                design_map = {d.postcard_code: d for d in library_designs}
                code_options = list(design_map.keys())
                saved_code = st.session_state.get("library_selected_code", "")
                if saved_code not in design_map:
                    st.session_state.library_selected_code = code_options[0]
                selected_code = st.selectbox(
                    "Choose a postcard design",
                    options=code_options,
                    key="library_selected_code",
                    format_func=lambda c: design_map[c].label,
                )
                selected_design = design_map[selected_code]

                preview_cols = st.columns([2, 1])
                with preview_cols[0]:
                    st.image(
                        load_postcard_design_preview(selected_design.source_path),
                        caption=selected_design.label,
                        width="stretch",
                    )
                with preview_cols[1]:
                    st.markdown(f"**{selected_design.postcard_code}**")
                    st.caption(selected_design.title or selected_design.label)
                    st.caption(Path(selected_design.source_path).name)

                st.text_input(
                    "Project name",
                    key="project_name",
                    placeholder="Optional",
                )
                effective_base = sanitize_filename_base(
                    st.session_state.project_name.strip()
                    or selected_design.title
                    or selected_design.postcard_code
                )
                st.caption(f"File base: `{effective_base}`")

                apply_pending_field_update("library_conversion_instructions")
                st.text_area(
                    "Conversion instructions",
                    key="library_conversion_instructions",
                    height=120,
                    placeholder="Optional — describe any changes for the screen print version (e.g. color palette, detail level).",
                )
                render_prepare_prompt_controls(
                    "library_conversion_instructions", api_key, context="image_edit",
                )
                render_voice_input_controls(
                    "library_conversion_instructions",
                    "Conversion instructions",
                    api_key,
                )

                conversion_prompt = build_screen_print_conversion_prompt(
                    design_label=selected_design.label,
                    conversion_instructions=st.session_state.library_conversion_instructions,
                )
                with st.expander("Prompt preview", expanded=False):
                    st.code(conversion_prompt, language="text")

                if st.button(primary_button_label, type="primary", width="stretch"):
                    def _run_library_conversion() -> None:
                        try:
                            if not api_key:
                                raise RuntimeError(
                                    "OPENAI_API_KEY is missing. Add it to your environment and try again."
                                )

                            base_name_input = (
                                st.session_state.project_name.strip()
                                or selected_design.title
                                or selected_design.postcard_code
                            )

                            def library_source_builder(
                                client: OpenAI,
                                path_set: Any,
                                index: int,
                            ) -> None:
                                _ = index
                                edit_source_image(
                                    client,
                                    conversion_prompt,
                                    selected_design.source_path,
                                    path_set.source_path,
                                    transparent_bg=is_sticker_product(
                                        _session_product_type()
                                    ),
                                )

                            execute_generation_run(
                                api_key=api_key,
                                batch_count=1,
                                base_name_input=base_name_input,
                                source_builder=library_source_builder,
                                metadata_context={
                                    "generation_mode": "from_library",
                                    "display_prompt_summary": (
                                        st.session_state.library_conversion_instructions.strip()
                                        or f"Convert {selected_design.label} to screen print"
                                    ),
                                    "project_name": st.session_state.project_name.strip(),
                                    "original_user_prompt": selected_design.label,
                                    "generation_request_text": st.session_state.library_conversion_instructions.strip(),
                                    "final_composed_prompt": conversion_prompt,
                                    "selected_style_preset": "",
                                    "selected_style_category": "",
                                    "selected_style_description": "",
                                    "selected_template_name": None,
                                    "selected_template_source": None,
                                    "selected_template_text": None,
                                    "selected_custom_template": None,
                                    "selected_custom_style_template": None,
                                    "selected_custom_style_template_text": None,
                                    "base_image_path": selected_design.source_path,
                                    "base_image_kind": "postcard_library",
                                    "base_generation_folder_name": selected_design.postcard_code,
                                    "base_generation_folder_path": selected_design.folder_path,
                                    "base_metadata_path": "",
                                    "library_postcard_code": selected_design.postcard_code,
                                    "library_serial_number": selected_design.serial_number,
                                    "variation_instructions": None,
                                    "edit_instructions": None,
                                    "change_strength": None,
                                    "reference_text_note_summaries": [],
                                    "reference_visual_asset_count": 0,
                                    "reference_video_count": 0,
                                    "reference_text_count": 0,
                                },
                            )
                        except Exception as exc:
                            st.session_state.status_message = f"Conversion failed: {exc}"
                            st.session_state.status_level = "error"
                    schedule_image_generation_dialog(_run_library_conversion)

        elif st.session_state.generation_mode == "Redesign":
            render_section_heading("Upload", "Old sticker design", "")
            redesign_upload = st.file_uploader(
                "Upload a previous sticker",
                type=sorted(ext.lstrip(".") for ext in REFERENCE_IMAGE_EXTENSIONS),
                key="redesign_sticker_upload",
                help="Upload any image of an old sticker you want redesigned.",
            )

            redesign_image: Image.Image | None = None
            redesign_filename = ""
            if redesign_upload:
                redesign_image = Image.open(redesign_upload)
                redesign_filename = redesign_upload.name
                preview_cols = st.columns([2, 1])
                with preview_cols[0]:
                    st.image(redesign_image, caption=redesign_filename, width="stretch")
                with preview_cols[1]:
                    st.markdown(f"**{Path(redesign_filename).stem}**")
                    st.caption(f"{redesign_image.size[0]} x {redesign_image.size[1]} px")

            st.text_input(
                "Project name",
                key="project_name",
                placeholder="Optional",
            )
            st.selectbox(
                "Sticker shape",
                options=STICKER_SHAPE_OPTIONS,
                key="sticker_shape",
            )
            effective_base = sanitize_filename_base(
                st.session_state.project_name.strip()
                or (Path(redesign_filename).stem if redesign_filename else "redesigned_sticker")
            )
            st.caption(f"File base: `{effective_base}`")

            apply_pending_field_update("redesign_instructions")
            st.text_area(
                "Redesign instructions",
                key="redesign_instructions",
                height=140,
                placeholder="Describe how this sticker should be redesigned — new style, updated colors, different artistic approach, etc.",
            )
            render_prepare_prompt_controls(
                "redesign_instructions", api_key, context="image_edit",
            )
            render_voice_input_controls(
                "redesign_instructions",
                "Redesign instructions",
                api_key,
            )

            redesign_prompt = build_sticker_redesign_prompt(
                redesign_instructions=st.session_state.redesign_instructions,
                sticker_shape=_session_sticker_shape(),
            )
            with st.expander("Prompt preview", expanded=False):
                st.code(redesign_prompt, language="text")

            if st.button(primary_button_label, type="primary", width="stretch"):
                def _run_redesign_work() -> None:
                    try:
                        if not api_key:
                            raise RuntimeError(
                                "OPENAI_API_KEY is missing. Add it to your environment and try again."
                            )
                        if redesign_image is None:
                            raise RuntimeError(
                                "Upload an old sticker design to redesign."
                            )

                        import tempfile as _tmp

                        _redesign_stem = Path(redesign_filename).stem
                        base_name_input = (
                            st.session_state.project_name.strip()
                            or _redesign_stem
                        )

                        with _tmp.NamedTemporaryFile(suffix=".png", delete=False) as _tf:
                            _temp_path = Path(_tf.name)
                        if is_sticker_product(_session_product_type()):
                            redesign_image.convert("RGBA").save(_temp_path, format="PNG")
                        else:
                            redesign_image.convert("RGB").save(_temp_path, format="PNG")

                        try:
                            def redesign_source_builder(
                                client: OpenAI,
                                path_set: Any,
                                index: int,
                            ) -> None:
                                _ = index
                                edit_source_image(
                                    client,
                                    redesign_prompt,
                                    _temp_path,
                                    path_set.source_path,
                                    transparent_bg=is_sticker_product(
                                        _session_product_type()
                                    ),
                                )

                            execute_generation_run(
                                api_key=api_key,
                                batch_count=1,
                                base_name_input=base_name_input,
                                source_builder=redesign_source_builder,
                                metadata_context={
                                    "generation_mode": "redesign",
                                    "display_prompt_summary": (
                                        st.session_state.redesign_instructions.strip()
                                        or f"Redesign {_redesign_stem}"
                                    ),
                                    "project_name": st.session_state.project_name.strip(),
                                    "original_user_prompt": _redesign_stem,
                                    "generation_request_text": st.session_state.redesign_instructions.strip(),
                                    "final_composed_prompt": redesign_prompt,
                                    "selected_style_preset": "",
                                    "selected_style_category": "",
                                    "selected_style_description": "",
                                    "selected_template_name": None,
                                    "selected_template_source": None,
                                    "selected_template_text": None,
                                    "selected_custom_template": None,
                                    "selected_custom_style_template": None,
                                    "selected_custom_style_template_text": None,
                                    "base_image_path": str(_temp_path),
                                    "base_image_kind": "uploaded_redesign",
                                    "base_generation_folder_name": _redesign_stem,
                                    "base_generation_folder_path": "",
                                    "base_metadata_path": "",
                                    "redesign_source_filename": redesign_filename,
                                    "variation_instructions": None,
                                    "edit_instructions": None,
                                    "change_strength": None,
                                    "reference_text_note_summaries": [],
                                    "reference_visual_asset_count": 0,
                                    "reference_video_count": 0,
                                    "reference_text_count": 0,
                                },
                            )
                        finally:
                            _temp_path.unlink(missing_ok=True)
                    except Exception as exc:
                        st.session_state.status_message = f"Redesign failed: {exc}"
                        st.session_state.status_level = "error"
                schedule_image_generation_dialog(_run_redesign_work)

        else:
            render_section_heading(
                "Upload",
                "Upload an image to edit",
                "TIFF, PNG, JPG, WebP, or BMP. Overrides the recent-image selection below.",
            )
            edit_upload = st.file_uploader(
                "Upload any image to edit",
                type=sorted(ext.lstrip(".") for ext in REFERENCE_IMAGE_EXTENSIONS),
                key="edit_existing_upload",
                help=(
                    "Drop in any TIFF / PNG / JPG / WebP / BMP. The uploaded "
                    "image becomes the base for the edit and replaces whatever "
                    "is selected in the recent-image picker below."
                ),
            )

            uploaded_edit_source = build_uploaded_edit_source(edit_upload)
            if uploaded_edit_source:
                preview_cols = st.columns([2, 1])
                with preview_cols[0]:
                    st.image(
                        load_preview_image(uploaded_edit_source["image_path"]),
                        caption=uploaded_edit_source["filename"],
                        width="stretch",
                    )
                with preview_cols[1]:
                    st.markdown(f"**{uploaded_edit_source['file_base']}**")
                    st.caption(uploaded_edit_source["filename"])
                    st.caption("Using uploaded file as base.")
                # An uploaded file fully replaces the recent-image picker —
                # rendering both at once is just visual clutter and confused
                # users about which image was actually being edited.
                selected_recent_image = uploaded_edit_source
            else:
                selected_recent_image = render_recent_image_selector(
                    recent_image_lookup,
                    title="Recent image selector",
                )

            st.text_input(
                "Project name",
                key="project_name",
                placeholder="Optional",
            )
            if is_sticker_product(_session_product_type()):
                st.selectbox(
                    "Sticker shape",
                    options=STICKER_SHAPE_OPTIONS,
                    key="sticker_shape",
                )
            effective_base = sanitize_filename_base(
                get_effective_existing_base_name(
                    st.session_state.project_name,
                    selected_recent_image,
                )
            )
            st.caption(f"File base: `{effective_base}`")
            apply_pending_field_update("edit_instructions")
            st.text_area(
                "Edit instructions",
                key="edit_instructions",
                height=140,
                placeholder="Describe exactly what should change while preserving the existing image.",
            )
            render_prepare_prompt_controls("edit_instructions", api_key, context="image_edit")
            render_voice_input_controls(
                "edit_instructions",
                "Edit prompt",
                api_key,
            )
            with st.expander("Edit area", expanded=False):
                st.caption("Coming soon.")

            prompt_error = ""
            edit_prompt = ""
            if selected_recent_image:
                try:
                    edit_prompt = build_edit_prompt(
                        selected_recent_image,
                        st.session_state.edit_instructions,
                        product_type=_session_product_type(),
                        sticker_shape=_session_sticker_shape(),
                    )
                except ValueError as exc:
                    prompt_error = str(exc)

            with st.expander("Prompt preview", expanded=False):
                if prompt_error:
                    st.info(prompt_error)
                elif edit_prompt:
                    st.code(edit_prompt, language="text")

            if st.button(primary_button_label, type="primary", width="stretch"):
                def _run_edit_work() -> None:
                    try:
                        if not api_key:
                            raise RuntimeError(
                                "OPENAI_API_KEY is missing. Add it to your environment and try again."
                            )
                        if not selected_recent_image:
                            raise RuntimeError(
                                "Upload an image or pick a recent one to edit."
                            )
                        if prompt_error:
                            raise RuntimeError(prompt_error)
    
                        base_name_input = get_effective_existing_base_name(
                            st.session_state.project_name,
                            selected_recent_image,
                        )
                        def edit_source_builder(
                            client: OpenAI,
                            path_set: Any,
                            index: int,
                        ) -> None:
                            _ = index
                            edit_source_image(
                                client,
                                edit_prompt,
                                selected_recent_image["image_path"],
                                path_set.source_path,
                                transparent_bg=is_sticker_product(
                                    _session_product_type()
                                ),
                            )
    
                        execute_generation_run(
                            api_key=api_key,
                            batch_count=1,
                            base_name_input=base_name_input,
                            source_builder=edit_source_builder,
                            metadata_context={
                                "generation_mode": "edit_existing",
                                "display_prompt_summary": st.session_state.edit_instructions.strip(),
                                "project_name": st.session_state.project_name.strip(),
                                "original_user_prompt": selected_recent_image[
                                    "original_user_prompt"
                                ],
                                "generation_request_text": st.session_state.edit_instructions.strip(),
                                "final_composed_prompt": edit_prompt,
                                "selected_style_preset": selected_recent_image.get(
                                    "selected_style_preset",
                                    "",
                                ),
                                "selected_style_category": selected_recent_image.get(
                                    "selected_style_category",
                                    "",
                                ),
                                "selected_style_description": "",
                                "selected_template_name": selected_recent_image.get(
                                    "selected_template_name",
                                    None,
                                ),
                                "selected_template_source": None,
                                "selected_template_text": None,
                                "selected_custom_template": None,
                                "selected_custom_style_template": selected_recent_image.get(
                                    "selected_custom_style_template",
                                    None,
                                ),
                                "selected_custom_style_template_text": None,
                                "base_image_path": selected_recent_image["image_path"],
                                "base_image_kind": selected_recent_image["image_kind"],
                                "base_generation_folder_name": selected_recent_image[
                                    "generation_folder_name"
                                ],
                                "base_generation_folder_path": selected_recent_image[
                                    "generation_folder_path"
                                ],
                                "base_metadata_path": selected_recent_image["metadata_path"],
                                "variation_instructions": None,
                                "edit_instructions": st.session_state.edit_instructions.strip(),
                                "change_strength": None,
                                "reference_text_note_summaries": [],
                                "reference_visual_asset_count": 0,
                                "reference_video_count": 0,
                                "reference_text_count": 0,
                            },
                        )
                    except Exception as exc:
                        st.session_state.status_message = f"Edit failed: {exc}"
                        st.session_state.status_level = "error"
                schedule_image_generation_dialog(_run_edit_work)

    with st.expander("Templates", expanded=False):
        render_template_manager(
            section_title="Custom Design Templates",
            templates=custom_design_templates,
            key_prefix="design_template",
            save_function=save_custom_templates,
            helper_text=(
                "Create reusable snippets stored in "
                f"`{CUSTOM_TEMPLATES_PATH.name}`. The main workspace uses the fixed "
                "Design template list above; this editor is for optional copy/paste helpers."
            ),
            placeholder_text=(
                "Write reusable subject, scene, or concept instructions that should not "
                "replace the selected visual style."
            ),
        )

    with st.expander("Recent runs", expanded=False):
        render_recent_history()


def render_image_control_rail(api_key_present: bool) -> None:
    if st.session_state.workspace_page != FRONT_ARTWORK_WORKSPACE:
        return
    _is_sp = is_screen_print_product(_session_product_type())
    _is_stk = is_sticker_product(_session_product_type())
    with st.container(border=True):
        st.markdown('<div class="pt-rail-title">Create</div>', unsafe_allow_html=True)
        _n_cols = 4 if (_is_sp or _is_stk) else 3
        mode_cols = st.columns(_n_cols, gap="small")
        with mode_cols[0]:
            if st.button(
                "New",
                key="rail_gen_mode_new",
                width="stretch",
                type="primary" if st.session_state.generation_mode == "New" else "secondary",
            ):
                st.session_state.generation_mode = "New"
                st.session_state.show_design_gallery = False
                st.rerun()
        with mode_cols[1]:
            if st.button(
                "Variation",
                key="rail_gen_mode_variation",
                width="stretch",
                type="primary" if (
                    st.session_state.generation_mode == "Create Variations"
                ) else "secondary",
            ):
                st.session_state.generation_mode = "Create Variations"
                st.session_state.show_design_gallery = False
                st.rerun()
        with mode_cols[2]:
            if st.button(
                "Edit",
                key="rail_gen_mode_edit",
                width="stretch",
                type="primary" if (
                    st.session_state.generation_mode == "Edit Existing"
                ) else "secondary",
            ):
                st.session_state.generation_mode = "Edit Existing"
                st.session_state.show_design_gallery = False
                st.rerun()
        if _is_sp:
            with mode_cols[3]:
                if st.button(
                    "Library",
                    key="rail_gen_mode_from_library",
                    width="stretch",
                    type="primary" if (
                        st.session_state.generation_mode == "From Library"
                    ) else "secondary",
                ):
                    st.session_state.generation_mode = "From Library"
                    st.session_state.show_design_gallery = False
                    st.rerun()
        if _is_stk:
            with mode_cols[3]:
                if st.button(
                    "Redesign",
                    key="rail_gen_mode_redesign",
                    width="stretch",
                    type="primary" if (
                        st.session_state.generation_mode == "Redesign"
                    ) else "secondary",
                ):
                    st.session_state.generation_mode = "Redesign"
                    st.session_state.show_design_gallery = False
                    st.rerun()


def render_right_library_panel(gallery_items: list[dict[str, Any]]) -> None:
    with st.container(border=True):
        st.markdown('<div class="pt-panel-title">Library</div>', unsafe_allow_html=True)
        gallery_button_label = (
            "Close full gallery" if st.session_state.show_design_gallery else "Open full gallery"
        )
        if st.button(gallery_button_label, key="right_open_full_gallery", width="stretch"):
            st.session_state.workspace_page = FRONT_ARTWORK_WORKSPACE
            st.session_state.show_design_gallery = not st.session_state.show_design_gallery
            st.rerun()

        st.text_input(
            "Search",
            key="right_gallery_search",
            placeholder="Find designs",
            label_visibility="collapsed",
        )

        search_value = st.session_state.right_gallery_search.strip().lower()
        if search_value:
            filtered_items = [
                item
                for item in gallery_items
                if search_value
                in " ".join(
                    [
                        item["generation_folder_name"],
                        item["filename"],
                        item["prompt_summary"],
                        item["style_preset"],
                        item["style_category"],
                    ]
                ).lower()
            ]
        else:
            filtered_items = gallery_items

        recent_items = filtered_items[:6]
        bookmarked_items = [item for item in filtered_items if item["bookmarked"]][:6]
        panel_tabs = st.tabs(["Recent", "Gallery", "Saved"])
        with panel_tabs[0]:
            render_compact_gallery_list(recent_items, "right_recent")
        with panel_tabs[1]:
            render_compact_gallery_list(filtered_items[:8], "right_gallery")
        with panel_tabs[2]:
            render_compact_gallery_list(bookmarked_items, "right_saved")


def render_compact_gallery_list(items: list[dict[str, Any]], key_prefix: str) -> None:
    if not items:
        st.caption("Nothing here yet.")
        return

    for index, item in enumerate(items):
        with st.container(border=True):
            st.image(load_preview_image(item["image_path"]), width="stretch")
            st.markdown(
                f"""
                <div class="pt-mini-title">{escape(summarize_text(item["generation_folder_name"], 30))}</div>
                <div class="pt-mini-meta">{escape(summarize_text(item["prompt_summary"] or item["filename"], 46))}</div>
                """,
                unsafe_allow_html=True,
            )
            if st.button(
                "Edit",
                key=f"{key_prefix}_edit_{index}_{item['id']}",
                width="stretch",
            ):
                open_gallery_image_in_edit_mode(item)


def set_generation_bookmark(metadata_path: str | Path, bookmarked: bool) -> None:
    path = Path(metadata_path)
    if not path.exists():
        return

    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError:
        return

    if not isinstance(payload, dict):
        return

    payload["bookmarked"] = bool(bookmarked)
    save_generation_metadata(path, payload)

    latest_run = st.session_state.get("latest_run")
    if latest_run and latest_run.get("metadata_path") == str(path.resolve()):
        latest_run["metadata"]["bookmarked"] = bool(bookmarked)
        st.session_state.latest_run = latest_run


def set_video_bookmark(metadata_path: str | Path, bookmarked: bool) -> None:
    path = Path(metadata_path)
    if not path.exists():
        return
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError:
        return
    if not isinstance(payload, dict):
        return
    payload["bookmarked"] = bool(bookmarked)
    save_generation_metadata(path, payload)
    latest_run = st.session_state.get("latest_video_run")
    if latest_run and latest_run.get("metadata_path") == str(path.resolve()):
        meta = latest_run.get("metadata", {})
        if isinstance(meta, dict):
            meta["bookmarked"] = bool(bookmarked)
        st.session_state.latest_video_run = latest_run


def open_gallery_image_in_edit_mode(item: dict[str, Any]) -> None:
    if item.get("product_type"):
        st.session_state.product_type = item["product_type"]
    image_selection_id = f"final:{item['image_path']}"
    st.session_state.generation_mode = "Edit Existing"
    st.session_state[RECENT_IMAGE_SELECTION_KEY] = image_selection_id
    st.session_state[RECENT_IMAGE_WIDGET_KEY] = image_selection_id
    st.session_state.project_name = item.get("generation_folder_name", "")
    st.session_state.show_design_gallery = False
    st.session_state.status_message = (
        f"Loaded {item.get('generation_folder_name', item.get('filename', 'selected design'))} into Edit Existing."
    )
    st.session_state.status_level = "success"
    st.rerun()


def build_gallery_items(
    history_entries: list[dict[str, Any]],
    current_product_type: str | None = None,
) -> list[dict[str, Any]]:
    gallery_items: list[dict[str, Any]] = []
    _pt = current_product_type or _session_product_type()
    for entry in history_entries:
        if entry.get("design_surface", "front_artwork") != "front_artwork":
            continue
        _ept = entry.get("product_type", "Postcard")
        if _pt != _ept:
            continue
        output_paths = entry.get("output_paths", [])
        output_filenames = entry.get("output_filenames", [])
        if not isinstance(output_paths, list):
            continue

        for index, raw_path in enumerate(output_paths):
            if not raw_path:
                continue

            image_path = Path(raw_path)
            if not image_path.exists():
                continue

            filename = (
                output_filenames[index]
                if isinstance(output_filenames, list) and index < len(output_filenames)
                else image_path.name
            )
            gallery_items.append(
                {
                    "id": f"final:{str(image_path.resolve())}",
                    "image_path": str(image_path.resolve()),
                    "filename": filename,
                    "product_type": _ept,
                    "generation_folder_name": entry.get(
                        "generation_folder_name",
                        image_path.parent.name,
                    ),
                    "timestamp": entry.get("timestamp", "Unknown timestamp"),
                    "prompt_summary": summarize_text(
                        entry.get("display_prompt_summary")
                        or entry.get("original_user_prompt", ""),
                        max_length=96,
                    ),
                    "style_preset": entry.get("selected_style_preset", ""),
                    "style_category": entry.get("selected_style_category", ""),
                    "metadata_path": entry.get("metadata_path", ""),
                    "bookmarked": bool(entry.get("bookmarked", False)),
                }
            )

    return gallery_items


def render_design_gallery(gallery_items: list[dict[str, Any]]) -> None:
    render_section_heading(
        "Gallery",
        "All saved designs",
        "",
    )

    filter_columns = st.columns([1, 1.2, 2.2], gap="medium")
    filter_columns[0].toggle(
        "Bookmarked only",
        key="gallery_bookmarked_only",
    )
    filter_columns[1].text_input(
        "Search gallery",
        key="gallery_search",
        placeholder="Search by design name, prompt, or style.",
    )
    filter_columns[2].caption(f"{len(gallery_items)} designs")

    search_value = st.session_state.gallery_search.strip().lower()
    filtered_items = gallery_items
    if st.session_state.gallery_bookmarked_only:
        filtered_items = [item for item in filtered_items if item["bookmarked"]]
    if search_value:
        filtered_items = [
            item
            for item in filtered_items
            if search_value
            in " ".join(
                [
                    item["generation_folder_name"],
                    item["filename"],
                    item["prompt_summary"],
                    item["style_preset"],
                    item["style_category"],
                ]
            ).lower()
        ]

    if not filtered_items:
        st.info("No designs match the current gallery filters yet.")
        return

    gallery_columns = st.columns(3, gap="large")
    for index, item in enumerate(filtered_items):
        with gallery_columns[index % 3]:
            with st.container(border=True):
                st.image(
                    load_preview_image(item["image_path"]),
                    caption=item["filename"],
                    width="stretch",
                )
                st.markdown(f"**{item['generation_folder_name']}**")
                if item["prompt_summary"]:
                    st.caption(item["prompt_summary"])

                bookmark_label = (
                    "Remove bookmark" if item["bookmarked"] else "Bookmark design"
                )
                if st.button(
                    bookmark_label,
                    key=f"bookmark_{item['metadata_path']}_{item['filename']}",
                    width="stretch",
                ):
                    set_generation_bookmark(
                        item["metadata_path"],
                        not item["bookmarked"],
                    )
                    st.rerun()
                if st.button(
                    "Edit this image",
                    key=f"edit_gallery_{item['id']}",
                    width="stretch",
                ):
                    open_gallery_image_in_edit_mode(item)


def render_comparison_workspace(gallery_items: list[dict[str, Any]]) -> None:
    render_section_heading(
        "Comparison",
        "Compare designs side by side",
        "",
    )

    if not gallery_items:
        st.info("No saved designs are available yet for comparison.")
        return

    comparison_lookup = {item["id"]: item for item in gallery_items}
    selected_ids = st.multiselect(
        "Comparison images",
        options=list(comparison_lookup.keys()),
        default=st.session_state.get(COMPARISON_SELECTION_KEY, []),
        key=COMPARISON_SELECTION_KEY,
        max_selections=MAX_COMPARISON_SELECTIONS,
        format_func=lambda item_id: (
            f"{comparison_lookup[item_id]['generation_folder_name']} | "
            f"{comparison_lookup[item_id]['filename']} | "
            f"{comparison_lookup[item_id]['timestamp']}"
        ),
        help="Pick up to four saved final designs to compare next to each other.",
    )

    if not selected_ids:
        st.info("Select two or more designs to open the comparison layout.")
        return

    selected_items = [comparison_lookup[item_id] for item_id in selected_ids]
    comparison_columns = st.columns(len(selected_items), gap="large")
    for column, item in zip(comparison_columns, selected_items):
        with column:
            with st.container(border=True):
                st.image(
                    load_preview_image(item["image_path"]),
                    caption=item["filename"],
                    width="stretch",
                )
                st.markdown(f"**{item['generation_folder_name']}**")
                if item["prompt_summary"]:
                    st.caption(item["prompt_summary"])
                if st.button(
                    "Edit this image",
                    key=f"edit_comparison_{item['id']}",
                    width="stretch",
                ):
                    open_gallery_image_in_edit_mode(item)


def render_visual_library(gallery_items: list[dict[str, Any]]) -> None:
    with st.container(border=True):
        library_tabs = st.tabs(["Design gallery", "Comparison"])
        with library_tabs[0]:
            render_design_gallery(gallery_items)
        with library_tabs[1]:
            render_comparison_workspace(gallery_items)


def render_bookmarked_designs(gallery_items: list[dict[str, Any]]) -> None:
    bookmarked_items = [item for item in gallery_items if item["bookmarked"]]

    st.markdown('<div id="bookmarked-designs"></div>', unsafe_allow_html=True)
    with st.container(border=True):
        render_section_heading(
            "Bookmarks",
            "Bookmarked designs",
            "",
        )

        action_columns = st.columns([1.1, 3], gap="medium")
        if action_columns[0].button(
            "Open bookmarks in gallery",
            key="open_bookmarked_gallery",
            width="stretch",
        ):
            st.session_state.show_design_gallery = True
            st.session_state.gallery_bookmarked_only = True
            st.rerun()
        action_columns[1].caption(f"{len(bookmarked_items)} saved")

        if not bookmarked_items:
            st.info(
                "No bookmarked designs yet. Use the bookmark buttons in the design gallery to add your best designs here."
            )
            return

        bookmark_columns = st.columns(3, gap="large")
        for index, item in enumerate(bookmarked_items):
            with bookmark_columns[index % 3]:
                with st.container(border=True):
                    st.image(
                        load_preview_image(item["image_path"]),
                        caption=item["filename"],
                        width="stretch",
                    )
                    st.markdown(f"**{item['generation_folder_name']}**")
                    if item["prompt_summary"]:
                        st.caption(item["prompt_summary"])
                    if st.button(
                        "Edit this image",
                        key=f"edit_bookmark_{item['id']}",
                        width="stretch",
                    ):
                        open_gallery_image_in_edit_mode(item)


@st.cache_data(ttl=120, show_spinner=False)
def build_final_front_export_items() -> list[dict[str, Any]]:
    final_pair_history = [
        entry
        for entry in load_recent_generation_history(FINAL_PAIRS_LEGACY_DIR, limit=None)
        if entry.get("design_surface") == "final_pair"
    ]
    items: list[dict[str, Any]] = []
    seen_paths: set[str] = set()
    for entry in final_pair_history:
        front_export = entry.get("front_export", {})
        front_path = front_export.get("output_path") if isinstance(front_export, dict) else ""
        if not front_path:
            output_paths = entry.get("output_paths", [])
            if isinstance(output_paths, list):
                front_path = next(
                    (
                        path
                        for path in output_paths
                        if isinstance(path, str)
                        and "_front" in Path(path).stem.lower()
                        and Path(path).exists()
                    ),
                    "",
                )
        if not front_path:
            continue

        resolved_front_path = str(Path(front_path).resolve())
        if resolved_front_path in seen_paths or not Path(resolved_front_path).exists():
            continue
        seen_paths.add(resolved_front_path)

        selected_postcard = entry.get("selected_postcard_design", {})
        if not isinstance(selected_postcard, dict):
            selected_postcard = {}
        postcard_code = selected_postcard.get("postcard_code", "")
        title = selected_postcard.get("title", "")
        slogan_summary = summarize_text(
            entry.get("original_user_prompt")
            or entry.get("generation_request_text")
            or entry.get("display_prompt_summary", ""),
            max_length=40,
        )
        folder_name = entry.get("generation_folder_name", Path(resolved_front_path).parent.name)
        label_parts = [part for part in [postcard_code, title, slogan_summary] if part]
        label = " | ".join(label_parts) or folder_name
        items.append(
            {
                "id": f"final_front:{resolved_front_path}",
                "kind": "final_slogan_export",
                "label": label,
                "source_path": resolved_front_path,
                "folder_name": folder_name,
                "folder_path": entry.get("generation_folder_path", str(Path(resolved_front_path).parent)),
                "metadata_path": entry.get("metadata_path", ""),
                "postcard_code": postcard_code,
                "serial_number": selected_postcard.get("serial_number"),
                "serial_code": selected_postcard.get("serial_code", ""),
                "title": title,
                "display_prompt_summary": slogan_summary,
            }
        )
    return items


def build_final_sticker_export_items() -> list[dict[str, Any]]:
    """List previously-generated sticker artworks for the QR source picker.

    Mirrors ``build_final_front_export_items`` but reads STICKER_OUTPUTS_DIR
    and filters for ``product_type == 'Sticker'``.  Each returned item plugs
    into the same downstream QR rendering / export pipeline that postcards
    use — only the source-of-truth folder differs.
    """
    sticker_history = [
        entry
        for entry in load_recent_generation_history(STICKER_OUTPUTS_DIR, limit=None)
        if entry.get("product_type") == "Sticker"
        and entry.get("design_surface") in ("front_artwork", "sticker_redesign")
    ]
    items: list[dict[str, Any]] = []
    seen_paths: set[str] = set()
    image_exts = (".png", ".tif", ".tiff", ".jpg", ".jpeg")
    for entry in sticker_history:
        # Try the stored absolute paths first.  When metadata predates the
        # workspace migration, those paths are stale, so fall back to the
        # filenames + the (freshly-resolved) generation_folder_path that
        # ``load_recent_generation_history`` overwrites for us.
        sticker_path = ""
        candidates: list[str] = []

        # Always derive folder from the metadata file itself — the JSON-
        # stored ``generation_folder_path`` is unreliable across moves
        # (and ``load_recent_generation_history`` uses setdefault, so it
        # won't overwrite a stale value).
        meta_path_str = entry.get("metadata_path", "")
        meta_folder = Path(meta_path_str).parent if meta_path_str else None

        output_filenames = entry.get("output_filenames", [])
        if isinstance(output_filenames, list) and meta_folder:
            for fname in output_filenames:
                if isinstance(fname, str):
                    candidates.append(str(meta_folder / fname))
        # Last resort: scan the folder for any non-QR/source/preview image.
        if meta_folder and meta_folder.exists():
            for child in meta_folder.iterdir():
                if (
                    child.is_file()
                    and child.suffix.lower() in image_exts
                    and "_qr_front" not in child.stem.lower()
                    and "_source" not in child.stem.lower()
                    and "preview" not in child.stem.lower()
                ):
                    candidates.append(str(child))
        # Stored absolute paths only as a last fallback (may be stale).
        output_paths = entry.get("output_paths", [])
        if isinstance(output_paths, list):
            candidates.extend([p for p in output_paths if isinstance(p, str)])

        for cand in candidates:
            p = Path(cand)
            if "_qr_front" in p.stem.lower():
                continue  # downstream QR artifact, skip
            if p.exists() and p.suffix.lower() in image_exts:
                sticker_path = str(p.resolve())
                break
        if not sticker_path or sticker_path in seen_paths:
            continue
        seen_paths.add(sticker_path)

        title = summarize_text(
            entry.get("original_user_prompt")
            or entry.get("generation_request_text")
            or entry.get("display_prompt_summary", ""),
            max_length=45,
        )
        # Live folder name from disk, not stale JSON.
        live_folder = Path(sticker_path).parent
        folder_name = live_folder.name
        shape = entry.get("sticker_shape", "")
        label_parts = [part for part in [title, shape, folder_name] if part]
        label = " · ".join(label_parts[:2]) or folder_name
        items.append(
            {
                "id": f"sticker_export:{sticker_path}",
                "kind": "sticker_export",
                "label": label,
                "source_path": sticker_path,
                "folder_name": folder_name,
                "folder_path": str(live_folder),
                "metadata_path": entry.get("metadata_path", ""),
                "postcard_code": "",   # not applicable for stickers
                "serial_number": None,
                "serial_code": "",
                "title": title or folder_name,
                "display_prompt_summary": title,
                "sticker_shape": shape,
            }
        )
    return items


def load_uploaded_qr_image(uploaded_file: Any) -> Image.Image:
    with Image.open(BytesIO(uploaded_file.getvalue())) as image:
        return image.convert("RGB").copy()


# QR source modes for the QR integration workspace.  "vizualizer_ar" auto-bakes
# the unified Vizualizer AR gallery URL into every postcard so a single scan
# takes the viewer to the one Cloudflare Pages project that recognises every
# registered marker.  "upload" preserves the original behaviour for stickers,
# screen prints, or one-off designs that need a bespoke QR destination.
QR_SOURCE_MODE_AR = "vizualizer_ar"
QR_SOURCE_MODE_UPLOAD = "upload"
QR_SOURCE_MODE_LABELS = {
    QR_SOURCE_MODE_AR: "Vizualizer AR gallery (recommended)",
    QR_SOURCE_MODE_UPLOAD: "Upload custom QR",
}


def _session_qr_outer_ring_color() -> str:
    """Return the user's chosen outer die-cut ring colour for sticker QR badges.

    Reads the Studio radio value (``"Black"`` / ``"White"``) from session state
    and normalises it to the lowercase string the renderer expects.  Defaults
    to ``"black"`` so the historical sticker look is preserved when the toggle
    has never been touched.
    """
    raw = st.session_state.get("qr_outer_ring_color_label", "Black")
    return "white" if str(raw).strip().lower() == "white" else "black"


def _ar_gallery_qr_target_url() -> str | None:
    """Return the public URL the AR gallery QR should encode, or None.

    Line-aware: if the user has picked a publish line in the AR setup UI,
    the QR encodes that line's subdomain (e.g. timberwolf.vizualizeronline.com).
    Falls back to the legacy combined-gallery URL when no line is selected.
    """
    chosen_line = str(st.session_state.get("ar_publish_line", "") or "")
    if chosen_line and chosen_line in eightwall_publish.LINES:
        try:
            return eightwall_publish.public_url_for(chosen_line)
        except Exception:
            pass
    try:
        return eightwall_publish.gallery_public_url()
    except Exception:
        return None


@st.cache_data(show_spinner=False)
def _cached_ar_gallery_qr_png_bytes(url: str) -> bytes:
    """Cache the generated QR PNG bytes by URL so re-previews are instant."""
    image = eightwall_publish.generate_qr_image(url)
    buf = BytesIO()
    image.save(buf, format="PNG")
    return buf.getvalue()


def get_ar_gallery_qr_image() -> Image.Image | None:
    """Return a PIL image of the current gallery URL's QR, or None if not deployed yet."""
    url = _ar_gallery_qr_target_url()
    if not url:
        return None
    try:
        data = _cached_ar_gallery_qr_png_bytes(url)
    except Exception:
        return None
    with Image.open(BytesIO(data)) as img:
        return img.convert("RGB").copy()


def load_qr_front_source_image(source_item: dict[str, Any]) -> Image.Image:
    if source_item["kind"] == "postcard_library":
        return load_processed_front_base_preview(source_item["source_path"])

    image = load_preview_image(source_item["source_path"])
    tw, th = artwork_target_pixels(_session_product_type())
    if image.size != (tw, th):
        image = image.resize((tw, th), Image.Resampling.LANCZOS)
    return image


USER_UPLOAD_ROOT = OUTPUTS_DIR.parent / "_user_uploads"


def _persist_user_upload_file(uploaded_file: Any, subfolder: str, prefix: str) -> Path:
    dest_dir = USER_UPLOAD_ROOT / subfolder
    dest_dir.mkdir(parents=True, exist_ok=True)
    stem = sanitize_filename_base(Path(uploaded_file.name).stem) or "file"
    suffix = Path(uploaded_file.name).suffix.lower() or ".bin"
    dest = dest_dir / f"{prefix}_{stem}_{int(time.time())}{suffix}"
    dest.write_bytes(uploaded_file.getvalue())
    return dest.resolve()


def _final_postcard_design_from_upload(path: Path, original_name: str) -> FinalPostcardDesign:
    stem = Path(original_name).stem or "upload"
    return FinalPostcardDesign(
        postcard_code="UPLOAD",
        serial_number=99999,
        serial_code="UPLOAD",
        title=stem,
        label=f"Uploaded: {original_name}",
        source_path=str(path.resolve()),
        folder_path="",
        ai_source_path="",
    )


def build_qr_export_base_name(source_item: dict[str, Any]) -> str:
    base_bits = [
        source_item.get("postcard_code", ""),
        source_item.get("title", ""),
        source_item.get("display_prompt_summary", ""),
        "scan_watch_qr",
    ]
    if source_item.get("kind") == "postcard_library":
        base_bits = [
            source_item.get("postcard_code", ""),
            source_item.get("title", ""),
            "scan_watch_qr",
        ]
    fallback = Path(source_item["source_path"]).stem
    base_name = "_".join(part for part in base_bits if part) or f"{fallback}_scan_watch_qr"
    return sanitize_filename_base(base_name)


def save_qr_integrated_front_export(
    source_item: dict[str, Any],
    base_image: Image.Image,
    qr_image: Image.Image,
    palette: tuple[str, str, str],
    placement_mode: str,
    badge_scale_pct: int,
    qr_scale_pct: int,
    position_offset_x_px: int,
    position_offset_y_px: int,
    bottom_text: str,
    uploaded_qr_filename: str,
    qr_source_mode: str = QR_SOURCE_MODE_UPLOAD,
    qr_target_url: str | None = None,
    outer_ring_color: str = "black",
) -> None:
    base_name = build_qr_export_base_name(source_item)
    _pt = _session_product_type()
    _qr_root = (
        primary_image_output_dir(_pt)
        if is_screen_print_product(_pt) or is_sticker_product(_pt)
        else FINAL_PAIRS_LEGACY_DIR
    )
    _qr_final_suffix = "_qr_front.png" if is_sticker_product(_pt) else "_qr_front.tiff"
    path_bundle = build_static_design_paths(
        _qr_root,
        base_name,
        preview_suffix="_qr_preview.png",
        final_suffix=_qr_final_suffix,
        metadata_suffix="_qr_metadata.json",
    )
    final_image, placement = render_qr_integrated_front(
        base_image,
        qr_image,
        palette,
        placement_mode=placement_mode,
        badge_scale_pct=badge_scale_pct,
        qr_scale_pct=qr_scale_pct,
        position_offset_x_px=position_offset_x_px,
        position_offset_y_px=position_offset_y_px,
        bottom_text=bottom_text,
        surface_label="STICKERS" if is_sticker_product(_pt) else None,
        outer_ring_color=outer_ring_color,
    )
    qr_source_path = path_bundle.generation_dir / f"{path_bundle.file_base}_qr_source.png"

    final_image.save(path_bundle.preview_path, format="PNG")
    if is_sticker_product(_pt):
        final_image.convert("RGBA").save(
            path_bundle.final_path,
            format="PNG",
            dpi=(TARGET_DPI, TARGET_DPI),
            optimize=True,
        )
    else:
        final_image.convert("RGB").save(
            path_bundle.final_path,
            format="TIFF",
            dpi=(TARGET_DPI, TARGET_DPI),
            compression="tiff_lzw",
        )
    qr_image.convert("RGB").save(qr_source_path, format="PNG")
    _tw, _th = artwork_target_pixels(_session_product_type())
    validation = validate_output_image(
        path_bundle.final_path,
        expected_width_px=_tw,
        expected_height_px=_th,
    )

    contained_files = sorted(
        [
            path_bundle.preview_path.name,
            path_bundle.final_path.name,
            qr_source_path.name,
            path_bundle.metadata_path.name,
        ]
    )
    metadata_payload = {
        "timestamp": path_bundle.timestamp,
        "design_surface": "qr_integration",
        "generation_mode": "qr_integration",
        "display_prompt_summary": f"{source_item.get('label', 'Front design')} | SCAN & WATCH",
        "file_base": path_bundle.file_base,
        "generation_folder_name": path_bundle.folder_name,
        "generation_folder_path": str(path_bundle.generation_dir.resolve()),
        "project_name": "",
        "original_user_prompt": "",
        "generation_request_text": "Add SCAN & WATCH QR integration badge.",
        "final_composed_prompt": "",
        "selected_style_preset": "",
        "selected_style_category": "",
        "selected_style_description": "",
        "selected_template_name": None,
        "selected_template_source": None,
        "selected_template_text": None,
        "selected_custom_template": None,
        "selected_custom_style_template": None,
        "selected_custom_style_template_text": None,
        "base_image_path": source_item["source_path"],
        "base_image_kind": source_item["kind"],
        "base_generation_folder_name": source_item.get("folder_name", ""),
        "base_generation_folder_path": source_item.get("folder_path", ""),
        "base_metadata_path": source_item.get("metadata_path", ""),
        "variation_instructions": None,
        "edit_instructions": None,
        "change_strength": None,
        "batch_count": 1,
        "product_type": _session_product_type(),
        "output_filenames": [path_bundle.final_path.name],
        "output_paths": [str(path_bundle.final_path.resolve())],
        "source_image_filenames": [qr_source_path.name],
        "source_image_paths": [str(qr_source_path.resolve())],
        "metadata_filename": path_bundle.metadata_path.name,
        "contained_files": contained_files,
        "reference_assets": [],
        "reference_asset_filenames": [uploaded_qr_filename],
        "reference_asset_paths": [str(qr_source_path.resolve())],
        "reference_asset_relative_paths": [qr_source_path.name],
        "reference_asset_kinds": ["qr_code"],
        "reference_text_note_summaries": [],
        "reference_visual_asset_count": 1,
        "reference_video_count": 0,
        "reference_text_count": 0,
        "bookmarked": False,
        "qr_integration": {
            "badge_text": "SCAN & WATCH",
            "bottom_text": bottom_text.strip(),
            "palette": list(palette),
            "requested_placement_mode": placement.requested_mode,
            "resolved_position": placement.position_label,
            "placement_box": list(placement.box),
            "placement_score": placement.score,
            "badge_size_px": placement.badge_size_px,
            "badge_scale_pct": int(badge_scale_pct),
            "qr_scale_pct": int(qr_scale_pct),
            "position_offset_x_px": int(position_offset_x_px),
            "position_offset_y_px": int(position_offset_y_px),
            "uploaded_qr_filename": uploaded_qr_filename,
            "saved_qr_source_path": str(qr_source_path.resolve()),
            "qr_source_mode": qr_source_mode,
            "qr_target_url": qr_target_url,
            "outer_ring_color": outer_ring_color,
            "validation": serialize_validation(validation),
        },
    }
    if source_item.get("postcard_code"):
        metadata_payload["selected_postcard_design"] = {
            "postcard_code": source_item.get("postcard_code", ""),
            "serial_number": source_item.get("serial_number"),
            "serial_code": source_item.get("serial_code", ""),
            "title": source_item.get("title", ""),
            "source_path": source_item.get("source_path", ""),
        }

    save_generation_metadata(path_bundle.metadata_path, metadata_payload)
    st.session_state.latest_qr_run = {
        "generation_folder_name": path_bundle.folder_name,
        "generation_folder_path": str(path_bundle.generation_dir.resolve()),
        "preview_path": str(path_bundle.preview_path.resolve()),
        "final_path": str(path_bundle.final_path.resolve()),
        "metadata_path": str(path_bundle.metadata_path.resolve()),
        "qr_source_path": str(qr_source_path.resolve()),
        "contained_files": contained_files,
        "validation": serialize_validation(validation),
        "metadata": metadata_payload,
    }
    st.session_state.status_message = (
        f"Saved QR-integrated front artwork into {path_bundle.generation_dir.resolve()}."
    )
    st.session_state.status_level = "success"


def render_latest_qr_run(latest_qr_run: dict[str, Any]) -> None:
    with st.container(border=True):
        render_section_heading("QR export", "Latest QR-integrated front", "")
        preview_columns = st.columns([1.15, 1], gap="large")
        with preview_columns[0]:
            st.image(
                load_preview_image(latest_qr_run["final_path"]),
                caption=Path(latest_qr_run["final_path"]).name,
                width="stretch",
            )
        with preview_columns[1]:
            st.text_input("Folder", value=latest_qr_run["generation_folder_path"], disabled=True)
            st.text_input("TIFF", value=latest_qr_run["final_path"], disabled=True)
            st.text_input("Metadata", value=latest_qr_run["metadata_path"], disabled=True)
            render_validation_panel(latest_qr_run["validation"])
        with st.expander("Files", expanded=False):
            st.code("\n".join(latest_qr_run["contained_files"]), language="text")
        with st.expander("Metadata", expanded=False):
            st.json(latest_qr_run["metadata"])


def _qr_integration_source_options() -> tuple[list[str], list[dict[str, Any]], list[FinalPostcardDesign]]:
    """Return the source-picker options for the QR workspace.

    Product-aware: when the user is in Sticker mode, the picker shows
    sticker exports (from Designs/Stickers/) instead of postcard sources.
    Postcards remain the default for any non-sticker product type.

    Returns ``(option_labels, items_for_first_kind, library_postcards)``.
    ``items_for_first_kind`` is the list backing whichever export-kind is
    listed first — sticker exports for Sticker mode, postcard front
    exports otherwise — so the downstream selectbox can index into it.
    """
    if is_sticker_product(_session_product_type()):
        sticker_items = build_final_sticker_export_items()
        options: list[str] = []
        if sticker_items:
            options.append("Final sticker exports")
        options.append("Upload from computer")
        # Postcard library is irrelevant for sticker QR — return empty.
        return options, sticker_items, []

    # Default: postcard sources
    final_front_items = build_final_front_export_items()
    _, library_postcards = list_final_postcard_designs()
    source_options: list[str] = []
    if final_front_items:
        source_options.append("Final slogan exports")
    if library_postcards:
        source_options.append("Original design library")
    source_options.append("Upload from computer")
    return source_options, final_front_items, library_postcards


def render_qr_source_pick_controls() -> None:
    """Left column only: widgets for choosing the front artwork source.

    Product-aware: in Sticker mode, the picker offers sticker exports
    and uploads.  In Postcard mode, it offers slogan exports, the
    design library, and uploads (original behaviour).
    """
    source_options, primary_items, library_postcards = _qr_integration_source_options()
    if st.session_state.qr_source_type not in source_options:
        st.session_state.qr_source_type = source_options[0]

    _is_sticker = is_sticker_product(_session_product_type())
    source_label = "Sticker artwork source" if _is_sticker else "Front artwork source"
    source_help = (
        "Pick a previously-generated sticker design, or upload a custom one."
        if _is_sticker
        else "Final exports include the composed front from the slogan step. "
             "Library uses raw postcard designs. Upload picks any file from your computer."
    )

    setup_columns = st.columns([1, 1], gap="large")
    setup_columns[0].selectbox(
        source_label,
        options=source_options,
        key="qr_source_type",
        help=source_help,
    )

    qtype = st.session_state.qr_source_type

    if qtype == "Final sticker exports":
        sticker_lookup = {item["id"]: item for item in primary_items}
        if (
            not st.session_state.get("qr_selected_sticker_id")
            or st.session_state.qr_selected_sticker_id not in sticker_lookup
        ):
            st.session_state.qr_selected_sticker_id = primary_items[0]["id"]
        setup_columns[1].selectbox(
            "Sticker design",
            options=list(sticker_lookup.keys()),
            key="qr_selected_sticker_id",
            format_func=lambda item_id: sticker_lookup[item_id]["label"],
        )
    elif qtype == "Final slogan exports":
        final_lookup = {item["id"]: item for item in primary_items}
        if (
            not st.session_state.qr_selected_final_front_id
            or st.session_state.qr_selected_final_front_id not in final_lookup
        ):
            st.session_state.qr_selected_final_front_id = primary_items[0]["id"]
        setup_columns[1].selectbox(
            "Final front export",
            options=list(final_lookup.keys()),
            key="qr_selected_final_front_id",
            format_func=lambda item_id: final_lookup[item_id]["label"],
        )
    elif qtype == "Original design library":
        postcard_lookup = {postcard.postcard_code: postcard for postcard in library_postcards}
        if (
            not st.session_state.qr_selected_postcard_code
            or st.session_state.qr_selected_postcard_code not in postcard_lookup
        ):
            st.session_state.qr_selected_postcard_code = library_postcards[0].postcard_code
        setup_columns[1].selectbox(
            "Postcard design",
            options=[postcard.postcard_code for postcard in library_postcards],
            format_func=lambda code: postcard_lookup[code].label,
            key="qr_selected_postcard_code",
        )
    else:
        # Upload from computer
        uploader_label = "Upload sticker file" if _is_sticker else "Upload front file"
        uploaded_front = setup_columns[1].file_uploader(
            uploader_label,
            type=None,
            key="qr_front_artwork_upload",
            help="Any supported design file (PNG, TIFF, JPEG, AI, PDF, etc.). "
                 "For stickers, transparent PNG preserves the die-cut shape.",
        )
        if uploaded_front is not None:
            dest = _persist_user_upload_file(uploaded_front, "qr_integration", "front")
            st.session_state.qr_uploaded_front_path = str(dest)
            st.session_state.qr_uploaded_front_original_name = uploaded_front.name


def compute_qr_integration_source_item() -> dict[str, Any] | None:
    """Derive the current front source from session state (no widgets). Safe for the center column."""
    source_options, primary_items, library_postcards = _qr_integration_source_options()
    qtype = st.session_state.get("qr_source_type", "")
    if qtype not in source_options:
        qtype = source_options[0] if source_options else ""

    if qtype == "Final sticker exports":
        if not primary_items:
            return None
        sticker_lookup = {item["id"]: item for item in primary_items}
        sid = st.session_state.get("qr_selected_sticker_id", "")
        if sid not in sticker_lookup:
            sid = primary_items[0]["id"]
        return sticker_lookup[sid]

    if qtype == "Final slogan exports":
        if not primary_items:
            return None
        final_lookup = {item["id"]: item for item in primary_items}
        sid = st.session_state.get("qr_selected_final_front_id", "")
        if sid not in final_lookup:
            sid = final_front_items[0]["id"]
        return final_lookup[sid]
    if qtype == "Original design library":
        if not library_postcards:
            return None
        postcard_lookup = {postcard.postcard_code: postcard for postcard in library_postcards}
        code = st.session_state.get("qr_selected_postcard_code", "")
        if code not in postcard_lookup:
            code = library_postcards[0].postcard_code
        selected_postcard = postcard_lookup[code]
        return {
            "id": f"library:{selected_postcard.postcard_code}",
            "kind": "postcard_library",
            "label": selected_postcard.label,
            "source_path": selected_postcard.source_path,
            "folder_name": selected_postcard.postcard_code,
            "folder_path": selected_postcard.folder_path,
            "metadata_path": "",
            "postcard_code": selected_postcard.postcard_code,
            "serial_number": selected_postcard.serial_number,
            "serial_code": selected_postcard.serial_code,
            "title": selected_postcard.title,
            "display_prompt_summary": selected_postcard.title,
        }
    up_path = str(st.session_state.get("qr_uploaded_front_path", "") or "").strip()
    if up_path and Path(up_path).exists():
        orig = str(
            st.session_state.get("qr_uploaded_front_original_name", "") or Path(up_path).name
        )
        return {
            "id": f"upload:{up_path}",
            "kind": "uploaded_front",
            "label": f"Uploaded: {orig}",
            "source_path": up_path,
            "folder_name": "",
            "folder_path": "",
            "metadata_path": "",
            "postcard_code": "",
            "serial_number": None,
            "serial_code": "",
            "title": Path(orig).stem,
            "display_prompt_summary": "",
        }
    return None


def render_qr_integration_center_preview() -> None:
    """Wide center column: integrated QR preview (matches Postcard back layout)."""
    st.markdown("##### Preview")
    source_item = compute_qr_integration_source_item()
    if source_item is None:
        st.info("Pick a front artwork source in the left panel to see the live preview here.")
        return

    try:
        base_image = load_qr_front_source_image(source_item)
        palette = extract_primary_colors_from_design(source_item["source_path"])
    except Exception as exc:
        st.error(f"Could not load the selected front artwork: {exc}")
        return

    uploaded_qr = st.session_state.get("qr_code_upload")
    use_test = bool(st.session_state.get("qr_use_test_code", False))
    qr_source_mode = st.session_state.get("qr_source_mode", QR_SOURCE_MODE_AR)

    preview_qr_image: Image.Image | None = None
    preview_label = ""
    ar_url_for_preview: str | None = None
    if qr_source_mode == QR_SOURCE_MODE_AR:
        ar_url_for_preview = _ar_gallery_qr_target_url()
        ar_qr = get_ar_gallery_qr_image()
        if ar_qr is not None:
            preview_qr_image = ar_qr
            preview_label = f"AR gallery QR → {ar_url_for_preview}"
        elif use_test:
            preview_qr_image = create_test_qr_image(
                f"{source_item.get('id', '')}|{st.session_state.get('qr_bottom_text', '')}"
            )
            preview_label = "test QR (AR gallery not deployed yet)"
    else:
        if use_test:
            preview_qr_image = create_test_qr_image(
                f"{source_item.get('id', '')}|{st.session_state.get('qr_bottom_text', '')}"
            )
            preview_label = "test QR"
        elif uploaded_qr is not None:
            preview_qr_image = load_uploaded_qr_image(uploaded_qr)
            preview_label = "uploaded QR"

    if preview_qr_image is None:
        with st.container(border=True):
            st.image(
                base_image,
                caption=(
                    "Selected front — deploy the AR gallery or upload a QR on the "
                    "left panel to composite the SCAN & WATCH badge."
                ),
                width="stretch",
            )
        if qr_source_mode == QR_SOURCE_MODE_AR:
            st.caption(
                f"File: `{Path(source_item['source_path']).name}` · "
                "AR gallery is not deployed yet — register and deploy a postcard in the "
                "AR workspace first, then this preview will show your live gallery QR."
            )
        else:
            st.caption(
                f"File: `{Path(source_item['source_path']).name}` · "
                "Upload your QR code or enable **Preview with test QR** to see SCAN & WATCH here."
        )
        return

    try:
        preview_image, placement = render_qr_integrated_front(
            base_image,
            preview_qr_image,
            palette,
            placement_mode=st.session_state.qr_placement_mode,
            badge_scale_pct=QR_BADGE_FIXED_SCALE_PCT,
            qr_scale_pct=QR_CODE_FIXED_SCALE_PCT,
            position_offset_x_px=int(st.session_state.qr_badge_offset_x_px),
            position_offset_y_px=int(st.session_state.qr_badge_offset_y_px),
            bottom_text=st.session_state.get("qr_bottom_text", ""),
            surface_label=(
                "STICKERS"
                if is_sticker_product(_session_product_type())
                else None
            ),
            outer_ring_color=_session_qr_outer_ring_color(),
        )
    except Exception as exc:
        st.error(f"Could not build QR preview: {exc}")
        return

    with st.container(border=True):
        st.image(
            preview_image,
            caption=f"SCAN & WATCH preview — {placement.position_label} · {preview_label}",
            width="stretch",
        )
    st.caption(
        f"{Path(source_item['source_path']).name} · {placement.position_label} · "
        f"badge {placement.badge_size_px}px"
    )
    if use_test and not uploaded_qr:
        st.warning("Test QR is for preview only. Upload a real QR image before exporting.")
    elif use_test and uploaded_qr:
        st.caption("Turn off **Preview with test QR** to preview your uploaded code before export.")


def render_qr_integration_workspace() -> None:
    with st.container(border=True):
        render_section_heading("Controls", "QR integration", "")
        render_qr_source_pick_controls()
        source_item = compute_qr_integration_source_item()
        if source_item is None:
            st.info("Choose a front artwork source above to continue.")
            return

        try:
            base_image = load_qr_front_source_image(source_item)
            palette = extract_primary_colors_from_design(source_item["source_path"])
        except Exception as exc:
            st.error(f"Could not load the selected front artwork: {exc}")
            return

        st.caption(f"Exports save to `{FINAL_PAIRS_LEGACY_DIR.resolve()}`")
        st.caption(f"Front file: `{Path(source_item['source_path']).name}`")
        render_locked_color_swatches(palette)

        st.markdown("##### QR code image")

        # Initialise the mode default the first time we render so the radio
        # doesn't snap back to the first option every Streamlit rerun.
        if "qr_source_mode" not in st.session_state:
            st.session_state["qr_source_mode"] = QR_SOURCE_MODE_AR

        qr_mode_labels = [
            QR_SOURCE_MODE_LABELS[QR_SOURCE_MODE_AR],
            QR_SOURCE_MODE_LABELS[QR_SOURCE_MODE_UPLOAD],
        ]
        qr_mode_by_label = {label: mode for mode, label in QR_SOURCE_MODE_LABELS.items()}
        current_label = QR_SOURCE_MODE_LABELS.get(
            st.session_state["qr_source_mode"], qr_mode_labels[0]
        )
        selected_label = st.radio(
            "QR destination",
            options=qr_mode_labels,
            index=qr_mode_labels.index(current_label),
            key="qr_source_mode_radio",
            horizontal=True,
            help=(
                "Vizualizer AR gallery stamps every postcard with the shared QR that "
                "takes viewers to your deployed AR project. Upload mode accepts any "
                "custom QR image."
            ),
        )
        st.session_state["qr_source_mode"] = qr_mode_by_label[selected_label]
        qr_source_mode = st.session_state["qr_source_mode"]

        uploaded_qr = None
        ar_target_url: str | None = None

        if qr_source_mode == QR_SOURCE_MODE_AR:
            ar_target_url = _ar_gallery_qr_target_url()
            if ar_target_url:
                st.success(
                    f"Every export will embed the AR gallery QR pointing at "
                    f"**{ar_target_url}**. One scan → any registered postcard comes "
                    "to life."
                )
            else:
                st.warning(
                    "AR gallery is not deployed yet. Register and deploy at least one "
                    "postcard in the **AR experience** workspace first, or switch to "
                    "**Upload custom QR** for this export."
                )
        else:
            uploaded_qr = st.file_uploader(
                "Import QR image",
                type=QR_UPLOAD_TYPES,
                key="qr_code_upload",
                help=(
                    "PNG, JPEG, TIFF, or WebP — placed inside the SCAN & WATCH badge. "
                    "Required for export in custom mode."
                ),
            )
            st.toggle(
                "Preview with test QR",
                key="qr_use_test_code",
                help=(
                    "Shows a placeholder QR in the center preview. Turn off to preview "
                    "your uploaded file."
                ),
            )
        st.markdown("##### Placement")
        st.selectbox(
            "Badge placement",
            options=QR_PLACEMENT_OPTIONS,
            key="qr_placement_mode",
            help="Auto picks the quietest area; use nudge controls to fine-tune.",
        )
        off_x, off_y = st.columns(2, gap="medium")
        with off_x:
            st.number_input(
                "Nudge left / right (px)",
                step=1,
                key="qr_badge_offset_x_px",
            )
        with off_y:
            st.number_input(
                "Nudge up / down (px)",
                step=1,
                key="qr_badge_offset_y_px",
            )

        st.caption(
            f"Badge scale {QR_BADGE_FIXED_SCALE_PCT}% · QR scale {QR_CODE_FIXED_SCALE_PCT}% · "
            "Large preview updates in the center column."
        )

        if qr_source_mode == QR_SOURCE_MODE_AR:
            export_disabled = ar_target_url is None
        else:
            export_disabled = not uploaded_qr
        if is_screen_print_product(_session_product_type()):
            _qr_btn = "Export QR front (Screen Print Outputs)"
        elif is_sticker_product(_session_product_type()):
            _qr_btn = "Export QR front (Sticker Outputs)"
        else:
            _qr_btn = "Export QR front (Updated Outputs)"
        if st.button(
            _qr_btn,
            type="primary",
            width="stretch",
            disabled=export_disabled,
        ):
            def _run_qr_front_export_work() -> None:
                try:
                    if qr_source_mode == QR_SOURCE_MODE_AR:
                        target_url = _ar_gallery_qr_target_url()
                        if not target_url:
                            raise RuntimeError(
                                "AR gallery is not deployed yet — register and deploy a "
                                "postcard in the AR experience workspace, or switch to "
                                "'Upload custom QR'."
                            )
                        qr_image = get_ar_gallery_qr_image()
                        if qr_image is None:
                            raise RuntimeError(
                                "Could not generate the AR gallery QR. Check the console "
                                "for details."
                            )
                        qr_filename_tag = f"vizualizer_ar_qr_{target_url}"
                        export_qr_source_mode = QR_SOURCE_MODE_AR
                        export_qr_target_url = target_url
                    else:
                        if not uploaded_qr:
                            raise RuntimeError("Upload a QR code before exporting.")
                        qr_image = load_uploaded_qr_image(uploaded_qr)
                        qr_filename_tag = uploaded_qr.name
                        export_qr_source_mode = QR_SOURCE_MODE_UPLOAD
                        export_qr_target_url = None

                    save_qr_integrated_front_export(
                        source_item=source_item,
                        base_image=base_image,
                        qr_image=qr_image,
                        palette=palette,
                        placement_mode=st.session_state.qr_placement_mode,
                        badge_scale_pct=QR_BADGE_FIXED_SCALE_PCT,
                        qr_scale_pct=QR_CODE_FIXED_SCALE_PCT,
                        position_offset_x_px=int(st.session_state.qr_badge_offset_x_px),
                        position_offset_y_px=int(st.session_state.qr_badge_offset_y_px),
                        bottom_text=st.session_state.qr_bottom_text,
                        uploaded_qr_filename=qr_filename_tag,
                        qr_source_mode=export_qr_source_mode,
                        qr_target_url=export_qr_target_url,
                        outer_ring_color=_session_qr_outer_ring_color(),
                    )
                    st.rerun()
                except Exception as exc:
                    st.session_state.status_message = f"QR export failed: {exc}"
                    st.session_state.status_level = "error"
                    st.error(st.session_state.status_message)

            schedule_image_generation_dialog(_run_qr_front_export_work)


def get_png_converter_search_roots() -> list[Path]:
    root_dir = OUTPUTS_DIR.parent
    candidates = [
        root_dir / "finalpostcarddesigns",
        root_dir / "Final Postcard Designs",
    ]
    unique_roots: list[Path] = []
    seen: set[Path] = set()
    for candidate in candidates:
        resolved = candidate.resolve()
        if resolved in seen or not candidate.exists():
            continue
        seen.add(resolved)
        unique_roots.append(candidate)
    return unique_roots


def get_all_created_tiff_search_roots() -> list[Path]:
    root_dir = OUTPUTS_DIR.parent
    candidates = [
        OUTPUTS_DIR,
        FINAL_PAIRS_LEGACY_DIR,
        root_dir / "finalpostcarddesigns",
        root_dir / "Final Postcard Designs",
    ]
    unique_roots: list[Path] = []
    seen: set[Path] = set()
    for candidate in candidates:
        resolved = candidate.resolve()
        if resolved in seen or not candidate.exists():
            continue
        seen.add(resolved)
        unique_roots.append(candidate)
    return unique_roots


def list_convertible_source_records(
    search_roots: list[Path],
    supported_extensions: set[str],
) -> list[dict[str, Any]]:
    records: list[dict[str, Any]] = []
    seen_paths: set[Path] = set()
    output_root = PNG_EXPORTS_DIR.resolve()
    project_root = OUTPUTS_DIR.parent.resolve()

    candidate_paths: list[Path] = []
    for search_root in search_roots:
        for ext in supported_extensions:
            suffix = ext if ext.startswith(".") else f".{ext}"
            candidate_paths.extend(search_root.rglob(f"*{suffix}"))
            candidate_paths.extend(search_root.rglob(f"*{suffix.upper()}"))

    for image_path in sorted(candidate_paths):
        try:
            if not image_path.is_file():
                continue
        except OSError:
            continue
        if image_path.suffix.lower() not in supported_extensions:
            continue
        resolved_path = image_path.resolve()
        if resolved_path in seen_paths or output_root in resolved_path.parents:
            continue
        seen_paths.add(resolved_path)
        try:
            relative_path = resolved_path.relative_to(project_root)
        except ValueError:
            relative_path = resolved_path
        records.append(
            {
                "id": str(resolved_path),
                "path": resolved_path,
                "label": f"{image_path.stem} ({image_path.suffix.lower().lstrip('.')}) | {relative_path.parent}",
                "relative_path": str(relative_path),
                "size_bytes": resolved_path.stat().st_size,
            }
        )

    return sorted(records, key=lambda item: item["label"].lower())


@st.cache_data(ttl=120, show_spinner=False)
def list_convertible_tiff_records() -> list[dict[str, Any]]:
    return list_convertible_source_records(
        get_png_converter_search_roots(),
        PNG_CONVERTER_SUPPORTED_EXTENSIONS,
    )


@st.cache_data(ttl=120, show_spinner=False)
def list_all_created_tiff_records() -> list[dict[str, Any]]:
    return list_convertible_source_records(
        get_all_created_tiff_search_roots(),
        {".tif", ".tiff"},
    )


def build_unique_png_output_path(source_path: Path) -> Path:
    PNG_EXPORTS_DIR.mkdir(parents=True, exist_ok=True)
    base_name = sanitize_filename_base(source_path.stem or "converted_image")
    candidate = PNG_EXPORTS_DIR / f"{base_name}.png"
    version = 2
    while candidate.exists():
        candidate = PNG_EXPORTS_DIR / f"{base_name}_v{version}.png"
        version += 1
    return candidate


def encode_png_variant(image: Image.Image, colors: int | None, dpi: tuple[int, int]) -> bytes:
    with BytesIO() as buffer:
        if colors is None:
            image.save(buffer, format="PNG", optimize=True, compress_level=9, dpi=dpi)
        else:
            quantize_source = image.convert("RGBA") if image.mode == "RGBA" else image.convert("RGB")
            method = Image.Quantize.FASTOCTREE if quantize_source.mode == "RGBA" else Image.Quantize.MEDIANCUT
            quantized = quantize_source.quantize(colors=colors, method=method)
            quantized.save(buffer, format="PNG", optimize=True, compress_level=9, dpi=dpi)
        return buffer.getvalue()


def convert_tiff_to_png_under_limit(
    source_path: Path,
    output_path: Path,
    max_bytes: int = PNG_OUTPUT_SIZE_LIMIT_BYTES,
) -> dict[str, Any]:
    if source_path.suffix.lower() in {".ai", ".pdf"}:
        base_image = load_postcard_design_image(source_path, min_longest_side=1950).convert("RGB")
        dpi = (300, 300)
        original_mode = "PDF-compatible Illustrator/PDF render"
    else:
        with Image.open(source_path) as source_image:
            dpi = source_image.info.get("dpi", (300, 300))
            if not isinstance(dpi, tuple) or len(dpi) != 2:
                dpi = (300, 300)
            has_alpha = "A" in source_image.getbands()
            original_mode = source_image.mode
            base_image = source_image.convert("RGBA" if has_alpha else "RGB")

    original_size = base_image.size
    scale = 1.0
    color_options: list[int | None] = [None, 256, 192, 128, 96, 64, 48, 32]
    chosen_bytes: bytes | None = None
    chosen_colors: int | None = None
    chosen_scale = scale
    chosen_size = original_size

    while scale >= 0.12 and chosen_bytes is None:
        if scale == 1.0:
            candidate = base_image
        else:
            candidate_size = (
                max(1, int(original_size[0] * scale)),
                max(1, int(original_size[1] * scale)),
            )
            candidate = base_image.resize(candidate_size, Image.Resampling.LANCZOS)

        for colors in color_options:
            png_bytes = encode_png_variant(candidate, colors, dpi)
            if len(png_bytes) <= max_bytes:
                chosen_bytes = png_bytes
                chosen_colors = colors
                chosen_scale = scale
                chosen_size = candidate.size
                break

        scale *= 0.88

    if chosen_bytes is None:
        final_size = (
            max(1, int(original_size[0] * 0.1)),
            max(1, int(original_size[1] * 0.1)),
        )
        final_image = base_image.resize(final_size, Image.Resampling.LANCZOS)
        chosen_bytes = encode_png_variant(final_image, 32, dpi)
        chosen_colors = 32
        chosen_scale = final_size[0] / original_size[0]
        chosen_size = final_size

    output_path.write_bytes(chosen_bytes)
    output_size = output_path.stat().st_size
    if output_size > max_bytes:
        raise RuntimeError(
            f"Could not get the PNG under {max_bytes / (1024 * 1024):.1f} MB. "
            f"Smallest output was {output_size / (1024 * 1024):.2f} MB."
        )

    return {
        "source_path": str(source_path.resolve()),
        "output_path": str(output_path.resolve()),
        "source_size_bytes": source_path.stat().st_size,
        "output_size_bytes": output_size,
        "original_pixel_size": list(original_size),
        "output_pixel_size": list(chosen_size),
        "scale": chosen_scale,
        "palette_colors": chosen_colors,
        "source_mode": original_mode,
        "dpi": list(dpi),
    }


def convert_png_records_bulk(
    records: list[dict[str, Any]],
    progress_bar: Any | None = None,
    status_placeholder: Any | None = None,
) -> dict[str, Any]:
    converted: list[dict[str, Any]] = []
    failed: list[dict[str, str]] = []
    total = len(records)

    for index, record in enumerate(records, start=1):
        source_path = Path(record["path"])
        if status_placeholder is not None:
            status_placeholder.caption(f"Converting {index}/{total}: {source_path.name}")
        try:
            output_path = build_unique_png_output_path(source_path)
            result = convert_tiff_to_png_under_limit(source_path, output_path)
            converted.append(result)
        except Exception as exc:
            failed.append(
                {
                    "source_path": str(source_path.resolve()),
                    "error": str(exc),
                }
            )
        if progress_bar is not None:
            progress_bar.progress(index / total if total else 1.0)

    return {
        "converted_count": len(converted),
        "failed_count": len(failed),
        "total_count": total,
        "converted": converted,
        "failed": failed,
        "output_folder": str(PNG_EXPORTS_DIR.resolve()),
    }


def render_png_source_preview(record: dict[str, Any], title: str) -> None:
    selected_path = Path(record["path"])
    selected_suffix = selected_path.suffix.lower()
    st.markdown(f"**{title}**")
    try:
        if selected_suffix in {".ai", ".pdf"}:
            preview_copy = load_postcard_design_preview(selected_path, max_side=720)
            st.image(preview_copy, width="stretch")
            st.caption(
                "Rendered preview from PDF-compatible Illustrator/PDF source | "
                f"{record['size_bytes'] / (1024 * 1024):.2f} MB"
            )
        else:
            with Image.open(selected_path) as preview_image:
                preview_copy = preview_image.convert("RGB")
                st.image(preview_copy, width="stretch")
                st.caption(
                    f"{preview_image.width} x {preview_image.height} px | "
                    f"{record['size_bytes'] / (1024 * 1024):.2f} MB"
                )
    except Exception as exc:
        st.error(f"Could not preview this file: {exc}")


def _ar_upload_to_disk(
    upload: Any,
    destination: Path,
) -> Path:
    """Persist a Streamlit ``UploadedFile`` to a content-addressed path.

    Critically this must be **idempotent across reruns** — every slider
    tweak on the AR setup page triggers a full Streamlit rerun, and
    Streamlit re-hands the same ``UploadedFile`` object each time.  The
    old implementation blindly rewrote ``destination`` on every rerun,
    which bumped the file's mtime_ns and busted both the
    ``_ar_setup_heavy_cache`` key (mtime-folded) and the
    ``_ar_slogan_signature`` disk cache key — so every slider move
    regenerated the AI slogan artwork with a fresh OpenAI call.

    The fix: derive a stable filename from the SHA1 of the upload
    bytes, write the file exactly once, and return the same path on
    subsequent reruns.  Identical content → identical path → identical
    mtime → cache keys stay hot → slogan art is reused while only the
    placement changes.
    """
    destination.parent.mkdir(parents=True, exist_ok=True)
    data = upload.getvalue() if hasattr(upload, "getvalue") else upload.read()
    digest = hashlib.sha1(data).hexdigest()[:12]

    # Keep the human-readable stem (e.g. ``marker_turtle_v2``) so the
    # staging folder is scannable, just append the digest before the
    # suffix.
    stable_path = destination.with_name(
        f"{destination.stem}__{digest}{destination.suffix}"
    )
    if not stable_path.exists():
        # Write to a temp sibling and atomic-rename so concurrent reruns
        # never observe a half-written file.
        tmp_path = stable_path.with_suffix(stable_path.suffix + ".part")
        tmp_path.write_bytes(data)
        try:
            tmp_path.replace(stable_path)
        except Exception:
            # Fall back to best-effort write (e.g. Windows name-in-use).
            stable_path.write_bytes(data)
            try:
                tmp_path.unlink(missing_ok=True)
            except Exception:
                pass
    return stable_path


def _ar_apply_sticker_bg_removal(source_marker: Path) -> Path:
    """Return a background-removed PNG path for the given sticker marker.

    Uses the same ``remove_sticker_background`` (rembg) pipeline as the
    sticker animation tab so the AR marker is always just the sticker
    silhouette on transparent pixels — no rectangular backdrop is fed
    into the 8th Wall image-target or the slogan / QR compositor.

    Only the outermost white canvas background is stripped — the
    sticker's own black outline and inner white border (which are
    part of the artwork) are preserved exactly as the source has
    them.  Users can manually adjust the outline thickness in
    Illustrator after export.

    The output is content-addressed (hash of input file bytes) and
    cached in ``AR OUTPUTS/_staging/`` so flipping a placement slider
    doesn't re-run rembg on every Streamlit rerun.  The ``bgrem3_``
    prefix is a cache-bust over earlier outputs that incorrectly
    stripped the sticker's built-in black border.
    """
    source_path = Path(source_marker)
    if not source_path.exists():
        return source_path

    raw_bytes = source_path.read_bytes()
    digest = hashlib.sha1(raw_bytes).hexdigest()[:12]

    out_dir = eightwall_publish.AR_OUTPUTS_DIR / "_staging"
    out_dir.mkdir(parents=True, exist_ok=True)
    out_path = out_dir / f"bgrem3_{source_path.stem}__{digest}.png"
    if out_path.exists():
        return out_path

    with cool_loading("Removing sticker background…", kind="render"):
        with Image.open(source_path) as src_image:
            rgba_source = src_image.convert("RGBA").copy()
        cleaned = remove_sticker_background(rgba_source)

    tmp_path = out_path.with_suffix(out_path.suffix + ".part")
    cleaned.save(tmp_path, format="PNG", optimize=True)
    try:
        tmp_path.replace(out_path)
    except Exception:
        cleaned.save(out_path, format="PNG", optimize=True)
        try:
            tmp_path.unlink(missing_ok=True)
        except Exception:
            pass
    return out_path


@st.cache_data(ttl=120, show_spinner=False)
def _ar_list_marker_options(product_type: str | None) -> list[dict[str, Any]]:
    """Return the most recent finished designs for the current product type.

    Reuses the app-wide :func:`build_gallery_items` helper so the AR tab shows
    the same artwork as the right-hand Library panel.  Results are sorted
    newest-first and capped at 60 items.
    """
    try:
        history_entries = load_recent_generation_history(limit=None)
    except Exception:
        history_entries = []
    if not isinstance(history_entries, list):
        history_entries = []

    items = build_gallery_items(history_entries, current_product_type=product_type)

    deduped: dict[str, dict[str, Any]] = {}
    for item in items:
        path_str = item.get("image_path")
        if not path_str or path_str in deduped:
            continue
        if not Path(path_str).exists():
            continue
        deduped[path_str] = item

    ordered = sorted(
        deduped.values(),
        key=lambda entry: str(entry.get("timestamp", "")),
        reverse=True,
    )
    return ordered[:60]


def _ar_marker_option_label(item: dict[str, Any]) -> str:
    folder = item.get("generation_folder_name") or Path(item.get("image_path", "")).parent.name
    filename = item.get("filename") or Path(item.get("image_path", "")).name
    timestamp = str(item.get("timestamp") or "")[:16].replace("T", " ")
    bookmark = " ⭐" if item.get("bookmarked") else ""
    return f"{timestamp} · {folder} · {filename}{bookmark}".strip(" ·")


def _ar_cache_path_for(source_video: Path) -> Path:
    """Deterministic cache path in ``TRANSPARENT OUTPUTS/`` for an MP4 source."""
    return TRANSPARENT_CACHE_DIR / f"{source_video.stem}_transparent.webm"


_DESPILL_CACHE_DIR = TRANSPARENT_CACHE_DIR.parent / "_despill_cache"


def _ar_despilled_mp4_path_for(
    source_video: Path,
    chroma_hex: str | None = None,
) -> Path:
    """Cache path for a despilled MP4 that still carries the chroma backdrop.

    Keyed on ``(source_stem, chroma_hex)`` so re-running the despill
    with a different key colour produces a fresh artefact instead of
    reusing the stale one from the previous hex.  Older call sites
    that don't pass the hex get the legacy filename, matching existing
    cache entries on disk.
    """
    if chroma_hex:
        # Normalize to ``rrggbb`` so ``#a020f0`` and ``a020f0`` share a
        # cache entry — the despill output is deterministic per hex.
        hex_tag = chroma_hex.lstrip("#").lower()
        if len(hex_tag) == 6:
            return _DESPILL_CACHE_DIR / f"{source_video.stem}_despilled_{hex_tag}.mp4"
    return _DESPILL_CACHE_DIR / f"{source_video.stem}_despilled.mp4"


def _ar_prepare_despilled_overlay(
    overlay_path: Path | None,
    chroma_hex: str | None,
    progress_placeholder: Any = None,
) -> Path | None:
    """Return the overlay path unchanged — despill is now a no-op.

    The previous implementation pushed edge pixels toward pure chroma
    (``mixed = arr * matte + key_rgb * (1 - matte)``) and the WebGL
    shader at playback time would then key those edge pixels out,
    making the animation look "super transparent" on phones even when
    the editor preview looked pristine.  Publish now ships the raw
    MP4 exactly as the editor previewed it — the user-tuned
    similarity / smoothness / spill sliders on the shader are the
    single source of truth for edge cleanup.  WYSIWYG.

    If we ever want offline edge-cleanup back, it needs to happen
    *before* the shader stage (baking alpha into a WebM) rather than
    feeding the shader a backdrop-biased MP4.
    """
    if overlay_path is None:
        return None
    # Clear the stale cached despilled artefact on the way past so a
    # later "what shipped?" audit doesn't find an inconsistent MP4.
    try:
        stale = _ar_despilled_mp4_path_for(overlay_path, chroma_hex)
        if stale.exists():
            stale.unlink()
    except Exception:
        pass
    return overlay_path


@st.cache_data(ttl=120, show_spinner=False)
def _ar_list_overlay_options() -> list[dict[str, Any]]:
    """Aggregate every video asset that can drive an AR overlay.

    Returns a unified list containing:
      - Ready-to-use transparent ``.webm`` files from ``TRANSPARENT OUTPUTS/``,
        ``outputs_video/``, and ``SUBJECT VIDEOS/``.
      - Every ``.mp4`` / ``.mov`` produced by the video pipeline
        (via :func:`load_all_video_runs`) — each annotated with the chroma
        colour recorded in its run metadata so we can auto-key on Build.

    An MP4 and its ``<stem>_transparent.webm`` companion are deduped: the MP4
    entry is flagged ``is_cached=True`` and points at the existing WebM
    instead of producing a duplicate row.
    """
    results: list[dict[str, Any]] = []

    # Pass 1: every source MP4 produced by our pipeline, keyed by stem so we
    # can later suppress its `_transparent.webm` companion from the WebM pass.
    source_stems: set[str] = set()
    try:
        runs = load_all_video_runs()
    except Exception:
        runs = []

    for run in runs:
        chroma_hex = run.get("chroma_key_hex") or "#00ff00"
        chroma_name = run.get("chroma_key_name") or ""
        folder_label = run.get("generation_folder_name") or ""
        for raw in run.get("output_paths", []) or []:
            path = Path(str(raw))
            suffix = path.suffix.lower()
            if suffix not in (".mp4", ".mov"):
                continue
            if not path.exists():
                continue
            source_stems.add(path.stem)
            cache_path = _ar_cache_path_for(path)
            try:
                stat = path.stat()
            except OSError:
                continue
            results.append(
                {
                    "kind": "source-video",
                    "path": str(path.resolve()),
                    "filename": path.name,
                    "parent_folder": folder_label or path.parent.name,
                    "root_label": path.parent.parent.name if path.parent.parent else "",
                    "mtime": stat.st_mtime,
                    "size_mb": stat.st_size / (1024 * 1024),
                    "suffix": suffix,
                    "chroma_hex": chroma_hex,
                    "chroma_name": chroma_name,
                    "cache_path": str(cache_path.resolve()),
                    "is_cached": cache_path.exists(),
                    "is_transparent": False,
                }
            )

    # Pass 2: WebMs on disk.  Skip any whose stem is exactly the
    # `_transparent` companion of an MP4 we already listed — the MP4 entry
    # will reference it as a cached output instead.
    overlay_dirs = [
        TRANSPARENT_CACHE_DIR,
        OUTPUTS_VIDEO_DIR,
        ANIMATIONS_STICKERS_DIR,
        ANIMATIONS_SCREEN_PRINTS_DIR,
        LEGACY_OUTPUTS_VIDEO_DIR,
    ]
    seen_webm: set[str] = set()
    for root in overlay_dirs:
        if not root or not root.exists():
            continue
        for path in root.rglob("*.webm"):
            if not path.is_file():
                continue
            resolved = str(path.resolve())
            if resolved in seen_webm:
                continue
            seen_webm.add(resolved)
            parent_stem = path.stem[:-len("_transparent")] if path.stem.endswith("_transparent") else ""
            if parent_stem and parent_stem in source_stems:
                continue
            try:
                stat = path.stat()
            except OSError:
                continue
            # Never trust filenames — probe the container for a real alpha
            # pix_fmt.  A `_transparent.webm` without an alpha channel would
            # otherwise ship as an opaque rectangle on the marker plane.
            try:
                is_transparent = eightwall_publish.video_has_alpha(path)
            except Exception:
                is_transparent = False
            results.append(
                {
                    "kind": "webm",
                    "path": resolved,
                    "filename": path.name,
                    "parent_folder": path.parent.name if path.parent != root else "",
                    "root_label": root.name,
                    "mtime": stat.st_mtime,
                    "size_mb": stat.st_size / (1024 * 1024),
                    "suffix": ".webm",
                    "chroma_hex": "",
                    "chroma_name": "",
                    "cache_path": resolved,
                    "is_cached": True,
                    "is_transparent": is_transparent,
                }
            )

    results.sort(key=lambda entry: entry["mtime"], reverse=True)
    return results[:120]


def _ar_overlay_option_label(entry: dict[str, Any]) -> str:
    parent = entry.get("parent_folder") or entry.get("root_label") or ""
    prefix = f"{parent} · " if parent else ""
    filename = entry.get("filename", "")
    size = f"{entry.get('size_mb', 0):.1f} MB"

    kind = entry.get("kind")
    if kind == "webm":
        tag = "" if entry.get("is_transparent") else "  ·  no alpha — will show as rectangle"
        suffix_label = "WebM ready"
    else:
        chroma = entry.get("chroma_name") or entry.get("chroma_hex") or "auto"
        if entry.get("is_cached"):
            suffix_label = f"MP4 · already converted ({chroma})"
        else:
            suffix_label = f"MP4 · auto-key on Build ({chroma})"
        tag = ""
    return f"{prefix}{filename}  ·  {size}  ·  {suffix_label}{tag}"


def _ar_ensure_transparent_webm(
    source_video: Path,
    chroma_hex: str | None,
    progress_placeholder: Any = None,
) -> Path:
    """Return a transparent WebM for ``source_video``, producing one if needed.

    If ``source_video`` is already a ``.webm`` it is returned unchanged.
    Otherwise we consult the transparent WebM cache under
    ``Animations/_transparent_cache/<stem>_transparent.webm`` and fall through
    to :func:`video_pipeline.export_transparent_webm_hq` on a miss.
    """
    source_video = Path(source_video)
    if source_video.suffix.lower() == ".webm":
        if not eightwall_publish.video_has_alpha(source_video):
            raise RuntimeError(
                f"The selected WebM `{source_video.name}` has no alpha channel "
                "(pix_fmt is opaque). Pick an MP4 from your Video library — the "
                "pipeline will auto-key it — and the AR setup step will regenerate "
                "a proper transparent WebM."
            )
        return source_video

    cache_path = _ar_cache_path_for(source_video)
    if cache_path.exists() and cache_path.stat().st_size > 0:
        if eightwall_publish.video_has_alpha(cache_path):
            return cache_path
        # Cache exists but the WebM has no alpha channel — we were burned
        # once by a mislabeled `_transparent.webm` that turned out to be
        # yuv420p.  Force a re-key rather than shipping an opaque overlay.
        try:
            cache_path.unlink()
        except OSError:
            pass

    hex_val = (chroma_hex or "").strip()
    # Try to recover a better default by matching the filename stem to a
    # video-pipeline run: staged files land at
    # ``AR OUTPUTS/_staging/overlay_<stem>.mp4`` and lose the chroma hint
    # their original metadata.json carried.  Peeling the ``overlay_``
    # prefix (if present) and scanning our known runs re-links them.
    if not hex_val or hex_val in {"#", "#00ff00", "00ff00"}:
        inferred = _ar_infer_chroma_hex_from_runs(source_video)
        if inferred:
            hex_val = inferred
    if not hex_val:
        hex_val = "#00ff00"
    if not hex_val.startswith("#"):
        hex_val = f"#{hex_val}"

    TRANSPARENT_CACHE_DIR.mkdir(parents=True, exist_ok=True)

    progress_bar = None
    if progress_placeholder is not None:
        progress_bar = progress_placeholder.progress(0.0, text="Keying frames...")

    def _on_progress(current: int, total: int) -> None:
        if progress_bar is None or not total:
            return
        ratio = max(0.0, min(1.0, current / float(total)))
        progress_bar.progress(ratio, text=f"Keying frame {current} / {total}")

    # Use ffmpeg's native chromakey filter — it produces a true yuva420p VP9
    # stream that browsers honour for transparency.  The earlier numpy-based
    # keyer (export_transparent_webm_hq) produced soft mattes that rendered
    # as washed-out haze on mobile; chromakey gives us binary-ish alpha with
    # proper anti-aliased edges.
    if progress_bar is not None:
        progress_bar.progress(0.1, text=f"Keying with chroma {hex_val}...")
    result = eightwall_publish.export_alpha_webm_ffmpeg(
        source_video=source_video,
        chroma_hex=hex_val,
        output_path=cache_path,
    )
    _ = _on_progress  # unused with the ffmpeg single-pass path

    # Fallback: if the configured hex didn't actually match the backdrop,
    # sample the video's corner pixels and retry ONCE with the detected
    # dominant colour.  This saves the user from hunting the override
    # expander when metadata got lost during staging.
    if not eightwall_publish.video_has_alpha(result):
        if progress_bar is not None:
            progress_bar.progress(
                0.5, text="Opaque output — auto-detecting backdrop colour..."
            )
        detected = eightwall_publish.detect_chroma_backdrop_hex(source_video)
        if detected and detected.lower() != hex_val.lower():
            if progress_bar is not None:
                progress_bar.progress(
                    0.7, text=f"Retrying with detected chroma {detected}..."
                )
            try:
                result.unlink()
            except OSError:
                pass
            result = eightwall_publish.export_alpha_webm_ffmpeg(
                source_video=source_video,
                chroma_hex=detected,
                output_path=cache_path,
            )
            if eightwall_publish.video_has_alpha(result):
                hex_val = detected  # for the success-path progress text

    if progress_bar is not None:
        progress_bar.progress(1.0, text="Keying complete.")

    if not eightwall_publish.video_has_alpha(result):
        detected_hint = eightwall_publish.detect_chroma_backdrop_hex(source_video)
        hint_suffix = (
            f"  Auto-detected backdrop colour: `{detected_hint}` — try "
            "entering that in the chroma override expander."
            if detected_hint
            else "  Try the chroma override expander in the overlay picker."
        )
        raise RuntimeError(
            f"Re-key produced an opaque WebM at `{result.name}`. The chroma "
            f"colour `{hex_val}` may not match the actual backdrop.{hint_suffix}"
        )

    return Path(result)


def _ar_infer_chroma_hex_from_runs(source_video: Path) -> str | None:
    """Peel ``overlay_`` / ``_transparent`` wrappers off a staged video
    stem and scan ``load_all_video_runs()`` for a matching
    ``chroma_key_hex``.  Returns ``None`` if nothing lines up so the
    caller can fall back to its default.
    """
    try:
        stem = Path(source_video).stem
    except Exception:
        return None
    candidates = {stem}
    if stem.startswith("overlay_"):
        candidates.add(stem[len("overlay_"):])
    if stem.endswith("_transparent"):
        candidates.add(stem[: -len("_transparent")])
        candidates.add(stem[len("overlay_"): -len("_transparent")])
    # The MP4 that fed into an ``_animation_transparent.webm`` lives at
    # ``..._animation.mp4`` — match against the bare ``_animation`` stem
    # too so either side of the pair resolves to the same run.
    candidates = {c for c in candidates if c}
    try:
        runs = load_all_video_runs()
    except Exception:
        return None
    for run in runs:
        for raw in run.get("output_paths", []) or []:
            try:
                run_stem = Path(str(raw)).stem
            except Exception:
                continue
            if run_stem in candidates:
                hex_val = (run.get("chroma_key_hex") or "").strip()
                if hex_val:
                    return hex_val
    return None


def _ar_session_experience() -> dict[str, Any] | None:
    """Return the last-staged AR experience (dict form) from session state."""
    exp = st.session_state.get("ar_last_experience")
    if isinstance(exp, dict) and exp.get("experience_dir"):
        return exp
    return None


def _ar_render_finalized_pair(
    marker_path: Path,
    slug: str,
    slogan_text: str,
    location_name: str,
    serial_number: int,
    include_qr: bool,
    qr_image: Image.Image | None,
    qr_placement_mode: str,
    qr_badge_scale_pct: int,
    qr_qr_scale_pct: int,
    qr_nudge_x: int,
    qr_nudge_y: int,
    qr_bottom_text: str,
    front_slogan_placement: SloganPlacementSettings,
    back_slogan_placement: SloganPlacementSettings,
    slogan_layout_mode: str = "Auto",
    slogan_letter_spacing: str = "Regular",
    animation_source_path: str | Path | None = None,
    animation_webm_path: str | Path | None = None,
    outer_ring_color: str = "black",
) -> dict[str, Any]:
    """Build a print-ready front (slogan + optional QR) and back (slogan) pair.

    Returns the dict produced by ``eightwall_publish.save_finalized_pair``
    (front_path, back_path, metadata_path, dir).
    """
    slogan_text = (slogan_text or "").strip()
    location_name = (location_name or "").strip()

    try:
        palette = extract_primary_colors_from_design(marker_path)
    except Exception:
        palette = ("#1F3A5F", "#E8C547", "#F6F3EC")

    with tempfile.TemporaryDirectory() as temp_dir:
        temp_dir_path = Path(temp_dir)
        base_front_path = temp_dir_path / "front_base.tiff"
        with prepare_reference_image_file(marker_path) as prepared_source_path:
            process_postcard_image(prepared_source_path, base_front_path)
            base_front_image = load_preview_image(base_front_path)

        final_front_image = base_front_image

        slogan_art: Image.Image | None = None
        if slogan_text:
            # Prefer the AI-generated slogan cached for this (marker, slogan,
            # palette) combo — matches the scene; the procedural wordmark is
            # only a fallback so the export is never blank.
            cached_ai_art = _ar_load_cached_ai_slogan(
                marker_path,
                slogan_text,
                palette,
                layout_mode=slogan_layout_mode,
                letter_spacing=slogan_letter_spacing,
            )
            if cached_ai_art is not None:
                try:
                    slogan_art = prepare_slogan_art_for_overlay(
                        cached_ai_art,
                        max_width=base_front_image.width,
                        max_height=int(base_front_image.height * 0.45),
                    )
                except Exception:
                    slogan_art = cached_ai_art
            else:
                slogan_art = render_front_slogan_art(
                    base_front_image,
                    slogan_text,
                    palette=palette,
                    subject_hint=slug,
                    max_width=int(base_front_image.width * 0.78),
                    max_height=int(base_front_image.height * 0.28),
                )

        if slogan_text and slogan_art is not None:
            edit_plan = plan_front_slogan_edit(
                base_front_image,
                slogan_text,
                palette,
                subject_hint=slug,
            )
            if edit_plan is not None:
                final_front_image = compose_slogan_on_front(
                    base_front_image,
                    slogan_art,
                    edit_plan,
                    placement=front_slogan_placement,
                    movement_bounds=get_front_slogan_movement_box(base_front_image.size),
                )

        if include_qr and qr_image is not None:
            final_front_image, _placement = render_qr_integrated_front(
                final_front_image,
                qr_image,
                palette,
                placement_mode=qr_placement_mode,
                badge_scale_pct=int(qr_badge_scale_pct),
                qr_scale_pct=int(qr_qr_scale_pct),
                position_offset_x_px=int(qr_nudge_x),
                position_offset_y_px=int(qr_nudge_y),
                bottom_text=qr_bottom_text,
                outer_ring_color=outer_ring_color,
                surface_label=(
                    "STICKERS"
                    if is_sticker_product(_session_product_type())
                    else None
                ),
            )

        back_config = PostcardBackConfig(
            location_name=location_name,
            slogan_text=slogan_text,
            serial_number=int(max(1, serial_number)),
            border_colors=palette,
        )
        back_image = render_postcard_back_with_slogan_art(
            back_config,
            slogan_art=slogan_art if slogan_text else None,
            slogan_placement=back_slogan_placement if slogan_text else None,
        )
        # Blank back template (no slogan) for the standalone "back.png" piece.
        try:
            base_back_image = render_postcard_back_with_slogan_art(
                PostcardBackConfig(
                    location_name=location_name,
                    slogan_text="",
                    serial_number=int(max(1, serial_number)),
                    border_colors=palette,
                ),
                slogan_art=None,
                slogan_placement=None,
            )
        except Exception:
            base_back_image = None

        return eightwall_publish.save_finalized_pair(
            slug=slug,
            front_image=final_front_image,
            back_image=back_image,
            base_front_image=base_front_image,
            base_back_image=base_back_image,
            slogan_image=slogan_art,
            qr_image=qr_image if include_qr else None,
            animation_source_path=animation_source_path,
            animation_webm_path=animation_webm_path,
            metadata={
                "slogan_text": slogan_text,
                "location_name": location_name,
                "serial_number": int(max(1, serial_number)),
                "palette": list(palette),
                "include_qr": include_qr,
                "qr_placement_mode": qr_placement_mode,
                "qr_badge_scale_pct": int(qr_badge_scale_pct),
                "qr_qr_scale_pct": int(qr_qr_scale_pct),
                "qr_nudge_x_px": int(qr_nudge_x),
                "qr_nudge_y_px": int(qr_nudge_y),
                "qr_bottom_text": qr_bottom_text,
            },
        )


def _ar_experience_to_dict(experience: eightwall_publish.ARExperience) -> dict[str, Any]:
    return {
        "slug": experience.slug,
        "title": experience.title,
        "experience_dir": str(experience.experience_dir),
        "index_html_path": str(experience.index_html_path),
        "overlay_path": str(experience.overlay_path),
        "marker_dir": str(experience.marker_dir),
        "target_json_path": str(experience.target_json_path),
        "metadata": dict(experience.metadata),
        "qr_png_path": str(experience.qr_png_path) if experience.qr_png_path else None,
        "public_url": experience.public_url,
    }


def render_ar_workspace_controls() -> None:
    """Left panel for the AR (8th Wall Open Source) workspace."""
    with st.container(border=True):
        render_section_heading("Workspace", "AR experience", "")
        st.caption(
            "Stage a postcard as an 8th Wall image target, wrap it in an A-Frame page, "
            "and publish it to a live URL + QR code."
        )
        st.caption(f"Output folder: `{eightwall_publish.AR_OUTPUTS_DIR.resolve()}`")

        current_product_type = _session_product_type()

        # If the product type changed since last render, drop the stale
        # selectbox value.  Without this, the selectbox can retain a label
        # from the previous product type (e.g. a Postcard label while we're
        # now showing Sticker options); `label_to_item.get(stale_label)`
        # then returns None and `marker_path` silently stays None even
        # though the dropdown *looks* like it has a selection.
        last_pt = st.session_state.get("_ar_last_product_type")
        if last_pt is not None and last_pt != current_product_type:
            st.session_state.pop("ar_marker_pick", None)
        st.session_state["_ar_last_product_type"] = current_product_type

        marker_options = _ar_list_marker_options(current_product_type)
        overlay_options = _ar_list_overlay_options()

        marker_path: Path | None = None
        overlay_path_source: Path | None = None
        marker_label_for_status: str | None = None
        overlay_label_for_status: str | None = None

        st.markdown(f"##### 1 · Marker image ({current_product_type} front)")
        marker_mode_options = ["From design gallery", "Upload new"]
        if not marker_options:
            st.caption(
                f"No finished {current_product_type} designs found yet — upload a file below or "
                "generate one in the Front artwork workspace first."
            )
            marker_mode = "Upload new"
            st.session_state["ar_marker_mode"] = marker_mode
        else:
            marker_mode = st.radio(
                "Marker source",
                marker_mode_options,
                key="ar_marker_mode",
                horizontal=True,
                label_visibility="collapsed",
            )

        if marker_mode == "From design gallery" and marker_options:
            marker_labels = [_ar_marker_option_label(item) for item in marker_options]
            label_to_item = dict(zip(marker_labels, marker_options))
            selected_label = st.selectbox(
                f"Pick a {current_product_type.lower()} design",
                options=marker_labels,
                key="ar_marker_pick",
            )
            chosen_item = label_to_item.get(selected_label)
            if chosen_item:
                chosen_path = Path(chosen_item["image_path"])
                if chosen_path.exists():
                    marker_path = chosen_path
                    marker_label_for_status = chosen_item.get("filename") or chosen_path.name
                    try:
                        st.image(
                            load_preview_image(chosen_path),
                            caption=f"{chosen_item.get('generation_folder_name', '')} · {chosen_path.name}",
                            width="stretch",
                        )
                    except Exception as exc:
                        st.warning(f"Could not preview design: {exc}")
                else:
                    st.error("The selected design file no longer exists on disk.")
        else:
            marker_upload = st.file_uploader(
                "Marker image (PNG or JPG)",
                type=["png", "jpg", "jpeg", "webp"],
                key="ar_marker_upload",
                help=(
                    "This is the physical postcard the user will point their phone camera at. "
                    "Minimum 480 x 640 — a finished 1500 x 1950 postcard front is ideal."
                ),
            )
            if marker_upload is not None:
                try:
                    with Image.open(marker_upload) as probe:
                        st.caption(f"Marker: {probe.width} x {probe.height} · {marker_upload.name}")
                except Exception as exc:
                    st.error(f"Could not read marker image: {exc}")
                tmp_dir = eightwall_publish.AR_OUTPUTS_DIR / "_staging"
                tmp_dir.mkdir(parents=True, exist_ok=True)
                marker_path = _ar_upload_to_disk(
                    marker_upload, tmp_dir / f"marker_{marker_upload.name}"
                )
                marker_label_for_status = marker_upload.name

        st.markdown("##### 2 · Overlay video")
        st.caption(
            "Pick any MP4 from your video library — we auto-key it into a transparent "
            "WebM on Build using the chroma colour stored in its metadata. "
            "Already-keyed WebMs are reused from `TRANSPARENT OUTPUTS/`."
        )
        overlay_mode_options = ["From video library", "Upload new"]
        if not overlay_options:
            st.caption(
                "No videos found yet — upload one below or render something in the "
                "Video workspace first."
            )
            overlay_mode = "Upload new"
            st.session_state["ar_overlay_mode"] = overlay_mode
        else:
            overlay_mode = st.radio(
                "Overlay source",
                overlay_mode_options,
                key="ar_overlay_mode",
                horizontal=True,
                label_visibility="collapsed",
            )

        overlay_chroma_hex: str | None = None
        overlay_needs_keying = False

        if overlay_mode == "From video library" and overlay_options:
            overlay_labels = [_ar_overlay_option_label(entry) for entry in overlay_options]
            label_to_entry = dict(zip(overlay_labels, overlay_options))
            selected_overlay_label = st.selectbox(
                "Pick an overlay video",
                options=overlay_labels,
                key="ar_overlay_pick",
            )
            chosen_overlay = label_to_entry.get(selected_overlay_label)
            if chosen_overlay:
                chosen_overlay_path = Path(chosen_overlay["path"])
                if chosen_overlay_path.exists():
                    overlay_path_source = chosen_overlay_path
                    overlay_label_for_status = chosen_overlay_path.name
                    overlay_chroma_hex = chosen_overlay.get("chroma_hex") or None

                    if chosen_overlay.get("kind") == "webm":
                        if not chosen_overlay.get("is_transparent"):
                            st.warning(
                                "This WebM filename doesn't include `_transparent`. "
                                "If it lacks an alpha channel the overlay will appear as "
                                "an opaque rectangle over your marker."
                            )
                        st.caption(
                            f"Selected: `{chosen_overlay_path.name}` · "
                            f"{chosen_overlay.get('size_mb', 0):.1f} MB · ready to go"
                        )
                    else:
                        chroma_name = chosen_overlay.get("chroma_name") or "green"
                        chroma_display = overlay_chroma_hex or "#00ff00"
                        if chosen_overlay.get("is_cached"):
                            cached_path = Path(chosen_overlay.get("cache_path", ""))
                            overlay_path_source = cached_path if cached_path.exists() else chosen_overlay_path
                            st.caption(
                                f"Selected: `{chosen_overlay_path.name}` · "
                                f"already keyed, using cached `{cached_path.name}`"
                            )
                        else:
                            overlay_needs_keying = True
                            st.info(
                                f"Will auto-key **{chroma_name}** (`{chroma_display}`) "
                                "into a transparent WebM on Build. The result is cached "
                                "in `TRANSPARENT OUTPUTS/` so it only runs once per video."
                            )
                            with st.expander("Advanced: override chroma colour", expanded=False):
                                override = st.text_input(
                                    "Chroma hex",
                                    value=chroma_display,
                                    key=f"ar_overlay_chroma_override_{chosen_overlay_path.stem}",
                                    help="Only change this if your video uses a non-standard key colour.",
                                )
                                if override and override.strip():
                                    overlay_chroma_hex = override.strip()
                else:
                    st.error("The selected overlay file no longer exists on disk.")
        else:
            overlay_upload = st.file_uploader(
                "Overlay video (WebM with alpha, or MP4/MOV with a chroma background)",
                type=["webm", "mp4", "mov"],
                key="ar_overlay_upload",
                help=(
                    "WebM files with an alpha channel are used as-is. MP4 / MOV files are "
                    "auto-keyed into transparent WebMs on Build using the chroma colour below."
                ),
            )
            if overlay_upload is not None:
                st.caption(
                    f"Overlay: {overlay_upload.name} · "
                    f"{len(overlay_upload.getvalue()) // 1024} KB"
                )
                tmp_dir = eightwall_publish.AR_OUTPUTS_DIR / "_staging"
                tmp_dir.mkdir(parents=True, exist_ok=True)
                overlay_path_source = _ar_upload_to_disk(
                    overlay_upload, tmp_dir / f"overlay_{overlay_upload.name}"
                )
                overlay_label_for_status = overlay_upload.name

                if overlay_path_source.suffix.lower() != ".webm":
                    overlay_needs_keying = True
                    st.text_input(
                        "Chroma hex to remove",
                        value=str(st.session_state.get("ar_overlay_upload_chroma", "#00ff00")),
                        key="ar_overlay_upload_chroma",
                        help="Hex colour of the background to key out (e.g. `#00ff00` for green screen).",
                    )
                    overlay_chroma_hex = str(
                        st.session_state.get("ar_overlay_upload_chroma", "#00ff00")
                    ).strip() or "#00ff00"
                    cached = _ar_cache_path_for(overlay_path_source)
                    if cached.exists() and cached.stat().st_size > 0:
                        st.caption(f"Cached transparent WebM already exists: `{cached.name}`")

        st.markdown("##### 3 · Title + slug")
        st.text_input(
            "Experience title",
            key="ar_title",
            placeholder="Coastal Sunset Postcard",
            help="Shown on the AR page, the browser tab, and the published folder name.",
        )
        title_val = str(st.session_state.get("ar_title", "") or "").strip()
        slug_preview = eightwall_publish.slugify(title_val) if title_val else ""
        if slug_preview:
            st.caption(f"URL slug: `{slug_preview}`")

        # --- NEW: finalization (print-ready front + back) ---
        st.markdown("##### 4 · Finalization (print-ready front + back)")
        st.caption(
            "When on, Register also composes the print pair: a finalized front "
            "(slogan + shared AR QR baked in) and a postcard back (slogan baked in). "
            "Files land in `AR OUTPUTS/finalized-pairs/<slug>/`."
        )
        st.toggle(
            "Also produce finalized front + back TIFFs",
            key="ar_finalize_enabled",
            value=bool(st.session_state.get("ar_finalize_enabled", True)),
        )
        if st.session_state.get("ar_finalize_enabled", True):
            fin_cols = st.columns(2, gap="medium")
            fin_cols[0].text_area(
                "Slogan",
                key="ar_finalize_slogan",
                height=90,
                placeholder="e.g. Save the Turtles",
                help="Baked onto both the finalized front and the finalized back.",
            )
            fin_cols[1].text_input(
                "Name drop / location",
                key="ar_finalize_location",
                placeholder="City, state, or country",
                help="Shown as the postmark on the back.",
            )
            serial_cols = st.columns([1, 1], gap="medium")
            serial_cols[0].number_input(
                "Postcard serial #",
                min_value=1,
                step=1,
                value=int(st.session_state.get("ar_finalize_serial", 1) or 1),
                key="ar_finalize_serial",
                help="Shown on the postcard back (e.g. PC024).",
            )
            serial_cols[1].toggle(
                "Include shared AR QR on front",
                key="ar_finalize_include_qr",
                value=bool(st.session_state.get("ar_finalize_include_qr", True)),
                help=(
                    "On: bakes the single Vizualizer AR gallery QR onto the finalized "
                    "front so any scan opens the gallery and all postcards come to life."
                ),
            )

            with st.expander("Slogan placement — front", expanded=False):
                st.number_input(
                    "Scale %",
                    min_value=1,
                    step=5,
                    value=int(st.session_state.get("ar_finalize_front_slogan_scale", 78)),
                    key="ar_finalize_front_slogan_scale",
                )
                st.number_input(
                    "Offset X %",
                    step=1,
                    value=int(st.session_state.get("ar_finalize_front_slogan_offset_x", 0)),
                    key="ar_finalize_front_slogan_offset_x",
                )
                st.number_input(
                    "Offset Y %",
                    step=1,
                    value=int(st.session_state.get("ar_finalize_front_slogan_offset_y", 0)),
                    key="ar_finalize_front_slogan_offset_y",
                )
                st.button(
                    "🎯 Center slogan",
                    key="ar_finalize_front_slogan_center_btn_expander",
                    on_click=_reset_slogan_offsets,
                    args=("front",),
                    help="Snap X and Y offsets back to 0 so the slogan sits in its default centered position.",
                    width="stretch",
                )
                st.number_input(
                    "Rotation °",
                    step=1.0,
                    value=float(st.session_state.get("ar_finalize_front_slogan_rot", 0.0)),
                    key="ar_finalize_front_slogan_rot",
                )

            with st.expander("Slogan placement — back", expanded=False):
                st.number_input(
                    "Scale %",
                    min_value=1,
                    step=5,
                    value=int(st.session_state.get("ar_finalize_back_slogan_scale", 78)),
                    key="ar_finalize_back_slogan_scale",
                )
                st.number_input(
                    "Offset X %",
                    step=1,
                    value=int(st.session_state.get("ar_finalize_back_slogan_offset_x", 0)),
                    key="ar_finalize_back_slogan_offset_x",
                )
                st.number_input(
                    "Offset Y %",
                    step=1,
                    value=int(st.session_state.get("ar_finalize_back_slogan_offset_y", 0)),
                    key="ar_finalize_back_slogan_offset_y",
                )
                st.button(
                    "🎯 Center slogan",
                    key="ar_finalize_back_slogan_center_btn_expander",
                    on_click=_reset_slogan_offsets,
                    args=("back",),
                    help="Snap X and Y offsets back to 0 so the slogan sits in its default centered position.",
                    width="stretch",
                )
                st.number_input(
                    "Rotation °",
                    step=1.0,
                    value=float(st.session_state.get("ar_finalize_back_slogan_rot", 0.0)),
                    key="ar_finalize_back_slogan_rot",
                )

            if st.session_state.get("ar_finalize_include_qr", True):
                with st.expander("QR placement on finalized front", expanded=False):
                    st.selectbox(
                        "Placement mode",
                        options=QR_PLACEMENT_OPTIONS,
                        key="ar_finalize_qr_placement",
                    )
                    st.number_input(
                        "Badge scale % of image width",
                        min_value=1,
                        step=1,
                        value=int(st.session_state.get("ar_finalize_qr_badge_scale", QR_BADGE_FIXED_SCALE_PCT)),
                        key="ar_finalize_qr_badge_scale",
                    )
                    st.number_input(
                        "QR size % of badge",
                        min_value=1,
                        step=1,
                        value=int(st.session_state.get("ar_finalize_qr_qr_scale", QR_CODE_FIXED_SCALE_PCT)),
                        key="ar_finalize_qr_qr_scale",
                    )
                    nudge_cols = st.columns(2, gap="medium")
                    nudge_cols[0].number_input(
                        "Nudge X (px)",
                        step=5,
                        value=int(st.session_state.get("ar_finalize_qr_nudge_x", 0)),
                        key="ar_finalize_qr_nudge_x",
                    )
                    nudge_cols[1].number_input(
                        "Nudge Y (px)",
                        step=5,
                        value=int(st.session_state.get("ar_finalize_qr_nudge_y", 0)),
                        key="ar_finalize_qr_nudge_y",
                    )
                    st.text_input(
                        "Badge bottom text",
                        key="ar_finalize_qr_bottom_text",
                        value=str(st.session_state.get("ar_finalize_qr_bottom_text", "Scan to watch")),
                    )

        st.markdown("##### 5 · Deploy target")
        deploy_enabled = st.toggle(
            "Deploy to Cloudflare Pages after staging",
            key="ar_deploy_enabled",
            value=bool(st.session_state.get("ar_deploy_enabled", False)),
            help=(
                "When on: runs `wrangler pages deploy` on the staged folder and stores the "
                "returned pages.dev URL. Requires a one-time `npx wrangler login` in terminal."
            ),
        )
        if deploy_enabled:
            authenticated = eightwall_publish.is_wrangler_authenticated()
            account_id = os.environ.get("CLOUDFLARE_ACCOUNT_ID", "").strip()
            if authenticated and account_id:
                masked = f"{account_id[:6]}…{account_id[-4:]}" if len(account_id) > 10 else "set"
                st.success(f"wrangler authenticated · account {masked}", icon=None)
            elif authenticated and not account_id:
                st.warning(
                    "wrangler is authenticated, but `CLOUDFLARE_ACCOUNT_ID` is not set "
                    "in `.env`. Account-scoped tokens need it — Dashboard → right "
                    "sidebar → Account ID. Then restart Streamlit.",
                    icon=None,
                )
            else:
                st.warning(
                    "wrangler is not authenticated. Either set `CLOUDFLARE_API_TOKEN` "
                    "in `.env` (recommended) or run `npx wrangler login` in a terminal.",
                    icon=None,
                )

        st.markdown("##### 6 · Publish")
        publish_disabled = (
            marker_path is None
            or overlay_path_source is None
            or not title_val
        )
        if publish_disabled:
            missing_bits: list[str] = []
            if marker_path is None:
                missing_bits.append("marker image")
            if overlay_path_source is None:
                missing_bits.append("overlay video")
            if not title_val:
                missing_bits.append("title")
            if missing_bits:
                st.caption("Still needed: " + ", ".join(missing_bits))

        if st.button(
            "Register postcard in gallery",
            key="ar_build_button",
            type="primary",
            width="stretch",
            disabled=publish_disabled,
        ):
            # Defensive: Streamlit's `disabled=True` can still deliver a click
            # under rare rerun-timing races.  Stop here with a clear message
            # instead of crashing inside the gallery helpers.
            missing_now: list[str] = []
            if marker_path is None:
                missing_now.append("marker image")
            if overlay_path_source is None:
                missing_now.append("overlay video")
            if not title_val:
                missing_now.append("title")
            if missing_now:
                st.error(
                    "Can't register yet — missing: "
                    + ", ".join(missing_now)
                    + ". Pick each item above, then press again."
                )
                st.stop()

            try:
                # Shader-keying path: ship the original MP4 (audio intact,
                # universal H.264 support) and let the client-side
                # ``chromakey-video`` shader strip the backdrop at
                # playback.  We only fall back to a pre-keyed WebM when
                # the source is already a WebM with baked alpha.
                effective_overlay_path = overlay_path_source
                inferred_chroma = _ar_infer_chroma_hex_from_runs(
                    effective_overlay_path
                ) if effective_overlay_path is not None else None
                publish_chroma_hex: str | None = (
                    overlay_chroma_hex or inferred_chroma or None
                )
                if effective_overlay_path is not None and (
                    effective_overlay_path.suffix.lower() == ".webm"
                ):
                    publish_chroma_hex = None

                # Advanced despill pass: HSV+RGB matte, channel-agnostic
                # despill, morphological cleanup.  The shader at playback
                # time only has to deal with a clean, flat chroma
                # backdrop — the purple/green edge halo is gone before
                # the MP4 even reaches the gallery.
                despill_placeholder = st.empty()
                effective_overlay_path = _ar_prepare_despilled_overlay(
                    effective_overlay_path,
                    publish_chroma_hex,
                    progress_placeholder=despill_placeholder,
                )

                chroma_params = _ar_chroma_params_from_state()
                with cool_loading("Registering postcard in the Vizualizer gallery…", kind="publish"):
                    entry = eightwall_publish.add_experience_to_gallery(
                        source_image=marker_path,
                        overlay_source=effective_overlay_path,
                        slug=title_val,
                        title=title_val,
                        chroma_hex=publish_chroma_hex,
                        chroma_similarity=chroma_params["similarity"],
                        chroma_smoothness=chroma_params["smoothness"],
                        chroma_spill=chroma_params["spill"],
                        overlay_transform=_ar_overlay_transform_from_state(),
                    )
                despill_placeholder.empty()

                finalized_info: dict[str, Any] | None = None
                if st.session_state.get("ar_finalize_enabled", True):
                    try:
                        with cool_loading("Composing finalized front + back…", kind="render"):
                            qr_image_for_finalize: Image.Image | None = None
                            include_qr = bool(
                                st.session_state.get("ar_finalize_include_qr", True)
                            )
                            if include_qr:
                                qr_image_for_finalize = get_ar_gallery_qr_image()
                                if qr_image_for_finalize is None:
                                    st.info(
                                        "The shared AR gallery QR isn't available yet "
                                        "(no deploy has produced a public URL). The "
                                        "finalized front will be saved without a QR — "
                                        "turn on Cloudflare deploy once so the QR is "
                                        "generated, then re-register to bake it in."
                                    )
                                    include_qr = False

                            finalized_info = _ar_render_finalized_pair(
                                marker_path=marker_path,
                                slug=title_val,
                                slogan_text=str(
                                    st.session_state.get("ar_finalize_slogan", "")
                                ),
                                location_name=str(
                                    st.session_state.get("ar_finalize_location", "")
                                ),
                                serial_number=int(
                                    st.session_state.get("ar_finalize_serial", 1) or 1
                                ),
                                include_qr=include_qr,
                                qr_image=qr_image_for_finalize,
                                qr_placement_mode=str(
                                    st.session_state.get(
                                        "ar_finalize_qr_placement", QR_PLACEMENT_AUTO
                                    )
                                ),
                                qr_badge_scale_pct=int(
                                    st.session_state.get(
                                        "ar_finalize_qr_badge_scale",
                                        QR_BADGE_FIXED_SCALE_PCT,
                                    )
                                ),
                                qr_qr_scale_pct=int(
                                    st.session_state.get(
                                        "ar_finalize_qr_qr_scale",
                                        QR_CODE_FIXED_SCALE_PCT,
                                    )
                                ),
                                qr_nudge_x=int(
                                    st.session_state.get("ar_finalize_qr_nudge_x", 0)
                                ),
                                qr_nudge_y=int(
                                    st.session_state.get("ar_finalize_qr_nudge_y", 0)
                                ),
                                qr_bottom_text=str(
                                    st.session_state.get(
                                        "ar_finalize_qr_bottom_text", "Scan to watch"
                                    )
                                ),
                                front_slogan_placement=SloganPlacementSettings(
                                    scale_pct=int(
                                        st.session_state.get(
                                            "ar_finalize_front_slogan_scale", 78
                                        )
                                    ),
                                    offset_x_pct=int(
                                        st.session_state.get(
                                            "ar_finalize_front_slogan_offset_x", 0
                                        )
                                    ),
                                    offset_y_pct=int(
                                        st.session_state.get(
                                            "ar_finalize_front_slogan_offset_y", 0
                                        )
                                    ),
                                    rotation_deg=float(
                                        st.session_state.get(
                                            "ar_finalize_front_slogan_rot", 0.0
                                        )
                                    ),
                                ),
                                back_slogan_placement=SloganPlacementSettings(
                                    scale_pct=int(
                                        st.session_state.get(
                                            "ar_finalize_back_slogan_scale", 78
                                        )
                                    ),
                                    offset_x_pct=int(
                                        st.session_state.get(
                                            "ar_finalize_back_slogan_offset_x", 0
                                        )
                                    ),
                                    offset_y_pct=int(
                                        st.session_state.get(
                                            "ar_finalize_back_slogan_offset_y", 0
                                        )
                                    ),
                                    rotation_deg=float(
                                        st.session_state.get(
                                            "ar_finalize_back_slogan_rot", 0.0
                                        )
                                    ),
                                ),
                                slogan_layout_mode=str(
                                    st.session_state.get(
                                        "ar_finalize_slogan_layout_mode", "Auto"
                                    )
                                    or "Auto"
                                ),
                                slogan_letter_spacing=str(
                                    st.session_state.get(
                                        "ar_finalize_slogan_letter_spacing",
                                        "Regular",
                                    )
                                    or "Regular"
                                ),
                                animation_source_path=(
                                    str(overlay_path_source)
                                    if overlay_path_source
                                    and overlay_path_source.suffix.lower() == ".mp4"
                                    else None
                                ),
                                animation_webm_path=(
                                    str(effective_overlay_path)
                                    if effective_overlay_path
                                    else None
                                ),
                                outer_ring_color=_session_qr_outer_ring_color(),
                            )
                        st.success(
                            "Finalized pair saved: "
                            f"`{Path(finalized_info['front_path']).name}` + "
                            f"`{Path(finalized_info['back_path']).name}` in "
                            f"`{finalized_info['dir']}`"
                        )
                        st.session_state["ar_last_finalized_pair"] = finalized_info
                    except Exception as fin_exc:
                        st.warning(
                            "Gallery registration succeeded, but the finalized "
                            f"front + back could not be composed: {fin_exc}. "
                            "You can still scan the AR QR — this only affects "
                            "the print-ready TIFFs."
                        )

                if deploy_enabled:
                    with cool_loading("Deploying gallery to Cloudflare Pages…", kind="publish"):
                        public_url = eightwall_publish.deploy_gallery()
                    st.success(
                        f"Gallery live at: {public_url} — this single URL now "
                        "recognises every registered postcard."
                    )
                    try:
                        eightwall_publish.generate_qr_png(
                            public_url,
                            eightwall_publish.gallery_qr_path(),
                        )
                    except Exception as qr_exc:
                        st.warning(f"QR generation failed: {qr_exc}")
                else:
                    st.success(
                        f"Registered **{entry['title']}** in the gallery at "
                        f"`{eightwall_publish.GALLERY_DIR}`. Turn on Cloudflare "
                        "deploy to publish the updated gallery."
                    )

                st.session_state["ar_last_gallery_entry"] = entry
            except eightwall_publish.ARPublishError as exc:
                st.error(str(exc))
            except RuntimeError as exc:
                st.error(str(exc))
            except Exception as exc:
                st.exception(exc)

        # Deploy-only shortcut: if the gallery has content but the last change
        # was made with deploy toggled off, let the user push it without
        # re-running the whole image-target pipeline.
        existing_manifest = eightwall_publish.load_gallery_manifest()
        if existing_manifest and deploy_enabled:
            st.markdown("##### 7 · Re-deploy gallery")
            if st.button(
                "Deploy gallery to Cloudflare Pages",
                key="ar_gallery_deploy_button",
                width="stretch",
            ):
                try:
                    with cool_loading("Deploying gallery to Cloudflare Pages…", kind="publish"):
                        public_url = eightwall_publish.deploy_gallery()
                    eightwall_publish.generate_qr_png(
                        public_url,
                        eightwall_publish.gallery_qr_path(),
                    )
                    st.success(f"Gallery deployed: {public_url}")
                    st.rerun()
                except eightwall_publish.ARPublishError as exc:
                    st.error(str(exc))


def render_ar_workspace_center_preview() -> None:
    """Center column: unified Vizualizer AR gallery — one URL, one QR, many postcards."""
    st.markdown("##### Vizualizer AR gallery")

    public_url = eightwall_publish.gallery_public_url()
    manifest = eightwall_publish.load_gallery_manifest()
    qr_path = eightwall_publish.gallery_qr_path()

    with st.container(border=True):
        preview_columns = st.columns([1.1, 1], gap="large")
        with preview_columns[0]:
            st.markdown("**One QR for every registered postcard**")
            if public_url:
                st.markdown(f"**Public URL:** [{public_url}]({public_url})")
                st.code(public_url, language=None)
                if "pages.dev" in public_url:
                    st.caption(
                        "Tip: once you attach `vizualizeronline.com` in the "
                        "Cloudflare dashboard and set `AR_PUBLIC_DOMAIN=vizualizeronline.com` "
                        "in `.env`, every QR regenerates against the custom domain."
                    )
            else:
                st.info(
                    "Gallery has not been deployed yet. Register at least one "
                    "postcard on the left and turn on Cloudflare deploy to get a "
                    "live URL."
                )
            st.caption(f"Folder: `{eightwall_publish.GALLERY_DIR}`")
            if manifest:
                st.caption(f"Registered postcards: {len(manifest)}")

        with preview_columns[1]:
            # One QR for the whole gallery — regenerate when the URL is live
            # but the PNG is missing / out of date.
            if public_url and not qr_path.exists():
                try:
                    eightwall_publish.generate_qr_png(public_url, qr_path)
                except Exception as exc:
                    st.warning(f"Could not generate QR: {exc}")
            if qr_path.exists():
                st.image(
                    load_preview_image(qr_path),
                    caption="Scan from any phone",
                    width="stretch",
                )
                st.download_button(
                    "Download QR PNG",
                    data=qr_path.read_bytes(),
                    file_name="vizualizer-ar-qr.png",
                    mime="image/png",
                    key="ar_dl_gallery_qr",
                )
                if public_url and st.button(
                    "Regenerate QR",
                    key="ar_regen_gallery_qr",
                    help="Rebuild the QR against the current public URL "
                    "(e.g. after attaching a custom domain).",
                ):
                    try:
                        eightwall_publish.generate_qr_png(public_url, qr_path)
                        st.rerun()
                    except Exception as exc:
                        st.error(f"Could not regenerate QR: {exc}")
            else:
                st.caption("QR code appears here after deploy.")

    st.divider()
    st.markdown("##### Registered postcards")
    if not manifest:
        st.caption(
            "Nothing registered yet. Pick a postcard + overlay video on the left, "
            "then press **Register postcard in gallery**."
        )
        return

    for entry in manifest:
        slug = entry.get("slug", "")
        title = entry.get("title", slug)
        aspect = (entry.get("aspect_w", 1), entry.get("aspect_h", 1))
        has_alpha = entry.get("overlay_has_alpha", False)
        with st.container(border=True):
            row = st.columns([3, 1], gap="medium")
            with row[0]:
                st.markdown(f"**{title}**")
                st.caption(
                    f"Slug: `{slug}` · aspect {aspect[0]:.2f} × {aspect[1]:.2f}"
                    f" · overlay alpha: {'yes' if has_alpha else 'no'}"
                )
                exp_dir = eightwall_publish.gallery_experiences_dir() / slug
                st.caption(f"Files: `{exp_dir}`")
            with row[1]:
                if st.button(
                    "Remove",
                    key=f"ar_gallery_remove_{slug}",
                    help="Unregister this postcard from the gallery. "
                    "Re-deploy to propagate.",
                ):
                    try:
                        eightwall_publish.remove_experience_from_gallery(slug)
                        st.success(f"Removed '{title}' from the gallery.")
                        st.rerun()
                    except Exception as exc:
                        st.error(f"Could not remove: {exc}")

            # Finalized print pair (front with slogan + QR, back with slogan)
            finalized_dir = eightwall_publish.finalized_pair_dir_for(slug)
            front_tiff = finalized_dir / eightwall_publish.FINALIZED_FRONT_FILENAME
            back_tiff = finalized_dir / eightwall_publish.FINALIZED_BACK_FILENAME
            if front_tiff.exists() or back_tiff.exists():
                st.caption(f"Finalized pair: `{finalized_dir}`")
                pair_cols = st.columns(2, gap="medium")
                with pair_cols[0]:
                    if front_tiff.exists():
                        try:
                            st.image(
                                load_preview_image(front_tiff),
                                caption="Finalized front (slogan + QR)",
                                width="stretch",
                            )
                        except Exception:
                            st.caption("Front preview unavailable.")
                        st.download_button(
                            "Download front TIFF",
                            data=front_tiff.read_bytes(),
                            file_name=f"{slug}_{eightwall_publish.FINALIZED_FRONT_FILENAME}",
                            mime="image/tiff",
                            key=f"ar_dl_finalized_front_{slug}",
                        )
                    else:
                        st.caption("Front not produced yet.")
                with pair_cols[1]:
                    if back_tiff.exists():
                        try:
                            st.image(
                                load_preview_image(back_tiff),
                                caption="Finalized back (slogan)",
                                width="stretch",
                            )
                        except Exception:
                            st.caption("Back preview unavailable.")
                        st.download_button(
                            "Download back TIFF",
                            data=back_tiff.read_bytes(),
                            file_name=f"{slug}_{eightwall_publish.FINALIZED_BACK_FILENAME}",
                            mime="image/tiff",
                            key=f"ar_dl_finalized_back_{slug}",
                        )
                    else:
                        st.caption("Back not produced yet.")
            else:
                st.caption(
                    "No finalized pair yet — enable **Finalization** on the left "
                    "and re-register this postcard to produce print-ready TIFFs."
                )


AR_SLOGAN_CACHE_DIR = USER_UPLOAD_ROOT / "ar_slogan_cache"

# Width to downsample images to for live slider previews.  Full-resolution
# compositing (1410x1875 front + 1500x1950 back) takes 2-4 s per slider tick
# because PIL does LANCZOS resamples on the slogan art at max*4 resolution
# and alpha-composites at full postcard size.  Streamlit just displays the
# result at ~500 px width anyway, so doing the math at 720 px is visually
# identical but ~5x cheaper per rerun.  Exports still use full resolution
# (see _stage_ar_experience -> save_finalized_pair).
AR_PREVIEW_MAX_WIDTH = 720

# Identity transform for the overlay plane — matches the postcard marker
# exactly (width=1 unit, height=h/w).  Users nudge scale / offset /
# rotation off this baseline in the "Deploy target + publish" plane
# editor, and the final values are baked into the gallery manifest so
# the live AR scene reproduces the exact composition the user signed
# off on in the preview.
AR_OVERLAY_TRANSFORM_DEFAULTS: dict[str, float] = {
    "scale_x": 1.0,
    "scale_y": 1.0,
    "offset_x": 0.0,
    "offset_y": 0.0,
    # offset_z = lift off the marker plane (0 = flush, +0.2 floats the
    # overlay ~20 % of the postcard's width toward the camera).  Mirrors
    # eightwall_publish.DEFAULT_OVERLAY_TRANSFORM so the preview, the
    # manifest, and the deployed A-Frame scene all agree.
    "offset_z": 0.0,
    "rotation_z": 0.0,
}

# MyWebAR-style chroma key tuning defaults.  The plane editor exposes
# these as live sliders; the values flow into the gallery manifest at
# publish time so each experience carries its own tuned key.  Tuning
# advice: bump Similarity up to cut harder into the backdrop (fewer
# key-colour pixels visible through the subject); bump Smoothness to
# widen the soft alpha transition (helps with motion-blurred edges);
# bump Spill to desaturate the key-colour tint that bleeds onto the
# subject edges.
AR_CHROMA_DEFAULTS: dict[str, float] = {
    # Tuned for AI-generated videos with saturated purple backdrops and
    # subjects that may sit chromatically adjacent to the key (e.g.,
    # underwater scenes with a purple key + blue ocean).  Previous
    # defaults (0.35 / 0.08 / 0.15) eroded the ocean and left a visible
    # purple fringe; tighter similarity + wider smoothness + strong spill
    # produces a clean silhouette out of the box.  All three remain
    # tunable per experience via the plane-editor sliders.
    "similarity": 0.28,
    "smoothness": 0.14,
    "spill": 0.80,
}


# Back-slogan placement defaults applied once per fresh slogan generation.
#
# The user dialled these in manually (scale 90 %, offset X -66 %, offset Y
# 29 %, rotation 90.5°) and asked that every newly generated back slogan
# start from this placement.  They remain fully editable — once a slogan
# is generated the defaults are written into session state exactly once
# (keyed on the slogan cache signature), so any subsequent slider
# adjustment sticks until the next generation.
AR_BACK_SLOGAN_DEFAULTS: dict[str, float] = {
    "ar_finalize_back_slogan_scale": 90,
    "ar_finalize_back_slogan_offset_x": -66,
    "ar_finalize_back_slogan_offset_y": 29,
    "ar_finalize_back_slogan_rot": 90.5,
}


def _ar_chroma_params_from_state() -> dict[str, float]:
    """Read the live-tuned chroma key params out of session state."""
    out: dict[str, float] = {}
    for key, default in AR_CHROMA_DEFAULTS.items():
        try:
            out[key] = float(
                st.session_state.get(f"ar_overlay_chroma_{key}", default)
            )
        except (TypeError, ValueError):
            out[key] = default
    return out


def _ar_overlay_transform_from_state() -> dict[str, float]:
    """Read the current plane-editor transform out of session state.

    Missing keys fall back to the identity transform so the function is
    safe to call before the UI has been rendered.  Values are coerced
    to ``float`` to guard against any weird cast drift from older
    sessions.
    """
    out: dict[str, float] = {}
    for key, default in AR_OVERLAY_TRANSFORM_DEFAULTS.items():
        raw = st.session_state.get(f"ar_overlay_{key}", default)
        try:
            out[key] = float(raw)
        except (TypeError, ValueError):
            out[key] = default
    return out


@lru_cache(maxsize=16)
def _ar_extract_first_frame_cached(
    video_path: str, mtime_ns: int, sample_time_sec: float = 0.3
) -> bytes:
    """Return the raw PNG bytes of a frame sampled ``sample_time_sec``
    into ``video_path``.  Cached by ``(path, mtime)`` so the same video
    doesn't re-run ffmpeg on every slider tick.

    We sample slightly past frame 0 because Grok / veo animations often
    begin on a blank chroma-only frame — a few hundred milliseconds in
    we're guaranteed to have the subject in view, which makes the live
    plane preview meaningful.
    """
    with tempfile.NamedTemporaryFile(suffix=".png", delete=False) as tmp:
        tmp_path = tmp.name
    try:
        subprocess.run(
            [
                "ffmpeg",
                "-v",
                "error",
                "-y",
                "-ss",
                f"{sample_time_sec}",
                "-i",
                video_path,
                "-frames:v",
                "1",
                "-vf",
                "format=rgb24",
                tmp_path,
            ],
            check=True,
        )
        return Path(tmp_path).read_bytes()
    finally:
        Path(tmp_path).unlink(missing_ok=True)


def _ar_extract_first_frame(video_path: Path | str) -> Image.Image | None:
    """Return the sampled overlay frame as an RGB ``PIL.Image``.

    ``None`` if ffmpeg fails / the file is missing.  The returned image
    is the *raw* frame with its chroma backdrop still present — the
    caller should run it through :func:`_ar_chromakey_pil` before
    compositing over the postcard.
    """
    try:
        path = Path(video_path)
        if not path.exists():
            return None
        stat = path.stat()
        png_bytes = _ar_extract_first_frame_cached(str(path), stat.st_mtime_ns)
        return Image.open(BytesIO(png_bytes)).convert("RGB")
    except Exception:
        return None


@lru_cache(maxsize=32)
def _ar_detect_chroma_from_video_cached(
    video_path: str, mtime_ns: int
) -> str | None:
    """Cached corner-sniff of the overlay's backdrop colour.

    Calls :func:`eightwall_publish.detect_chroma_backdrop_hex` which
    samples 5 % patches from all four corners of a frame 0.3 s in and
    returns the most saturated shared colour.  Cached by
    ``(path, mtime)`` so the plane editor doesn't re-run ffmpeg on
    every slider tick.
    """
    try:
        return eightwall_publish.detect_chroma_backdrop_hex(
            video_path, sample_time_sec=0.3
        )
    except Exception:
        return None


# Placeholder chroma hex values emitted by the overlay picker when it
# doesn't know the real backdrop colour.  These must never be trusted
# as actual chroma keys because they'd silently key out skin / grass /
# shadows in real video content.  Resolver falls through to metadata
# lookup + corner-sniff when it sees these.
_AR_SENTINEL_CHROMA_HEXES: frozenset[str] = frozenset({
    "#808080",  # neutral grey (library default when chroma is unknown)
    "#000000",  # pure black (rare as an actual chroma colour)
    "#ffffff",  # pure white (ditto)
    "#cccccc",
})


def _ar_resolve_overlay_chroma_hex(
    overlay_path: Path | None,
    *,
    explicit_hex: str | None = None,
) -> str | None:
    """Best-effort resolution of the overlay's chroma colour.

    Priority:

    1. A non-empty, non-placeholder ``explicit_hex`` (user override or
       picker entry with a known chroma).  Values in
       ``_AR_SENTINEL_CHROMA_HEXES`` are treated as absent because they
       come from the overlay library's "unknown backdrop" default and
       would key real content instead of a chroma backdrop.
    2. Run-metadata lookup (``_ar_infer_chroma_hex_from_runs``).
    3. Live corner sniff of the video's first visible frame.

    Returns a normalised ``"#rrggbb"`` or ``None`` for pre-keyed alpha
    sources.  The caller is responsible for skipping this entirely for
    ``.webm`` sources (already have an alpha channel).
    """
    def _normalize(val: str | None) -> str | None:
        if not val:
            return None
        stripped = val.strip()
        if not stripped:
            return None
        if not stripped.startswith("#"):
            stripped = "#" + stripped
        normalized = stripped.lower() if len(stripped) == 7 else None
        if normalized and normalized in _AR_SENTINEL_CHROMA_HEXES:
            return None
        return normalized

    explicit = _normalize(explicit_hex)
    if explicit:
        return explicit
    if overlay_path is None or not overlay_path.exists():
        return None
    if overlay_path.suffix.lower() == ".webm":
        return None

    inferred = _normalize(_ar_infer_chroma_hex_from_runs(overlay_path))
    if inferred:
        return inferred

    try:
        stat = overlay_path.stat()
        detected = _ar_detect_chroma_from_video_cached(
            str(overlay_path), stat.st_mtime_ns
        )
    except Exception:
        detected = None
    return _normalize(detected)


def _ar_chromakey_pil_with_fallback(
    image: Image.Image,
    chroma_hex: str | None,
    overlay_path: Path | None = None,
    similarity: float = 0.35,
    smoothness: float = 0.08,
    spill: float = 0.15,
) -> tuple[Image.Image, str | None]:
    """Key ``image`` with ``chroma_hex``; if almost nothing got keyed
    out, retry with a corner-sniffed colour.  Returns
    ``(keyed_rgba, hex_actually_used)``.

    Ensures the iPhone-mockup preview never leaves the user staring at
    a wall of chroma backdrop: if the configured hex fails to find the
    backdrop (e.g. because the overlay library default is bogus or the
    run metadata is stale), we recompute from pixel data and try again.
    """
    import numpy as np

    first_keyed = _ar_chromakey_pil(
        image, chroma_hex, similarity, smoothness, spill
    )
    alphas = np.asarray(first_keyed)[..., 3]
    # If the first pass keyed less than 8 % of the frame the chroma
    # hex is almost certainly wrong — a real chroma backdrop fills
    # 50 – 85 % of the frame.  Try the ground-truth corner sample.
    if alphas.size > 0 and (alphas < 32).mean() < 0.08 and overlay_path is not None:
        try:
            stat = overlay_path.stat()
            sniffed = _ar_detect_chroma_from_video_cached(
                str(overlay_path), stat.st_mtime_ns
            )
        except Exception:
            sniffed = None
        if sniffed and sniffed.lower() != (chroma_hex or "").lower():
            retried = _ar_chromakey_pil(
                image, sniffed, similarity, smoothness, spill
            )
            retried_alphas = np.asarray(retried)[..., 3]
            if (retried_alphas < 32).mean() > (alphas < 32).mean():
                return retried, sniffed
    return first_keyed, chroma_hex


def _ar_chromakey_pil(
    image: Image.Image,
    chroma_hex: str | None,
    similarity: float = 0.35,
    smoothness: float = 0.08,
    spill: float = 0.15,
) -> Image.Image:
    """Python port of the ``chromakey-video`` WebGL shader.

    Converts ``image`` to RGBA, computes each pixel's BT.709 (Cb, Cr)
    distance from the key colour, and writes a smoothstep-shaped alpha
    channel.  Also applies a mild spill-suppression that pulls
    near-keyed pixels toward grey so edges don't ring purple / green.

    The math is intentionally identical to the fragment shader so the
    live preview in Streamlit looks like what the user will see on
    ``vizualizeronline.com``.  When ``chroma_hex`` is falsy the input
    is returned untouched (opaque) — this covers the legacy pre-keyed
    WebM path where the overlay already carries its own alpha.
    """
    import numpy as np

    if not chroma_hex:
        return image.convert("RGBA")

    hex_val = chroma_hex.strip().lstrip("#")
    if len(hex_val) != 6:
        return image.convert("RGBA")
    try:
        key_rgb = np.array(
            [int(hex_val[i : i + 2], 16) / 255.0 for i in (0, 2, 4)],
            dtype=np.float32,
        )
    except ValueError:
        return image.convert("RGBA")

    rgb = np.asarray(image.convert("RGB"), dtype=np.float32) / 255.0

    def _to_chroma(arr: np.ndarray) -> np.ndarray:
        y = 0.2627 * arr[..., 0] + 0.6780 * arr[..., 1] + 0.0593 * arr[..., 2]
        cb = (arr[..., 2] - y) / 1.8814
        cr = (arr[..., 0] - y) / 1.4746
        return np.stack([cb, cr], axis=-1)

    px_chroma = _to_chroma(rgb)
    key_chroma = _to_chroma(key_rgb.reshape(1, 1, 3))[0, 0]
    dist = np.linalg.norm(px_chroma - key_chroma, axis=-1)
    alpha = np.clip(
        (dist - similarity) / max(smoothness, 1e-5), 0.0, 1.0
    )

    if spill > 0.0:
        edge = np.clip(1.0 - dist / (similarity + smoothness), 0.0, 1.0)
        desat = (
            0.2627 * rgb[..., 0] + 0.6780 * rgb[..., 1] + 0.0593 * rgb[..., 2]
        )
        mix = (edge * spill)[..., None]
        rgb = rgb * (1.0 - mix) + desat[..., None] * mix

    out_rgb = np.clip(rgb * 255.0, 0, 255).astype(np.uint8)
    out_alpha = np.clip(alpha * 255.0, 0, 255).astype(np.uint8)
    rgba = np.concatenate([out_rgb, out_alpha[..., None]], axis=-1)
    return Image.fromarray(rgba, mode="RGBA")


def _ar_canvas_fit_transform(
    postcard_w: int,
    postcard_h: int,
    canvas_w: int,
    canvas_h: int,
    scene_scale: float = 0.55,
) -> dict[str, float]:
    """Return the transform that displays the FULL video canvas on the AR
    plane with the postcard region of the canvas perfectly aligned to the
    physical postcard marker.

    Pure-geometry sibling of ``_ar_auto_fit_transform``.  Unlike the bbox
    detector (which fits the visible subject), this function fits the
    whole 1280×720 frame so any breakout effects, particles, or subjects
    that extend past the printed postcard edges remain visible in AR.

    The chroma stage from ``prepare_chroma_canvas`` lays out the postcard
    centered in the canvas, with its long side covering ``scene_scale``
    of the canvas's short axis.  Reversing that math gives the per-axis
    scale needed so the postcard region of the displayed plane is exactly
    the marker size:

        short_axis = min(canvas_w, canvas_h)
        target_long = short_axis * scene_scale
        scale = target_long / max(postcard_w, postcard_h)
        pc_w_on_canvas = postcard_w * scale
        pc_h_on_canvas = postcard_h * scale
        scale_x = canvas_w / pc_w_on_canvas
        scale_y = canvas_h / pc_h_on_canvas
    """
    pw = max(1, int(postcard_w))
    ph = max(1, int(postcard_h))
    cw = max(1, int(canvas_w))
    ch = max(1, int(canvas_h))
    short_axis = min(cw, ch)
    target_long = max(1.0, short_axis * float(scene_scale))
    if pw >= ph:
        s = target_long / pw
    else:
        s = target_long / ph
    pc_w_on_canvas = pw * s
    pc_h_on_canvas = ph * s
    scale_x = cw / max(1.0, pc_w_on_canvas)
    scale_y = ch / max(1.0, pc_h_on_canvas)
    return {
        "scale_x": round(float(scale_x), 3),
        "scale_y": round(float(scale_y), 3),
        "offset_x": 0.0,
        "offset_y": 0.0,
        "offset_z": 0.0,
        "rotation_z": 0.0,
    }


def _ar_auto_fit_transform(
    postcard: Image.Image,
    keyed_overlay: Image.Image,
    *,
    padding: float = 0.0,
) -> dict[str, float]:
    """Return the transform that snaps ``keyed_overlay`` to cover the
    postcard with its visible (non-transparent) content matching the
    postcard edges.

    Walks the keyed overlay's alpha channel to find the tight bounding
    box of the actual subject, then computes the scale factor needed on
    each axis so that bounding box fits the marker.  This is what the
    "Auto-fit" button in the plane editor calls — the result is written
    back into session state and the preview updates on the next rerun.
    """
    import numpy as np

    if keyed_overlay.mode != "RGBA":
        keyed_overlay = keyed_overlay.convert("RGBA")

    alpha = np.asarray(keyed_overlay)[..., 3]
    mask = alpha > 32  # matches the alphaTest used in-shader
    if not mask.any():
        return dict(AR_OVERLAY_TRANSFORM_DEFAULTS)

    rows = np.any(mask, axis=1)
    cols = np.any(mask, axis=0)
    y0, y1 = int(np.argmax(rows)), int(len(rows) - 1 - np.argmax(rows[::-1]))
    x0, x1 = int(np.argmax(cols)), int(len(cols) - 1 - np.argmax(cols[::-1]))

    frame_w, frame_h = keyed_overlay.size
    content_w = max(1, x1 - x0 + 1)
    content_h = max(1, y1 - y0 + 1)
    # Scale factor = (frame size) / (content size).  Baking the scale
    # into the plane's width makes the content fill the marker at
    # plane-size 1.0.  Apply ``padding`` as an extra multiplier for
    # "slightly overflow the edges" sensibility (e.g. 1.02).
    scale_x = (frame_w / content_w) * (1.0 + padding)
    scale_y = (frame_h / content_h) * (1.0 + padding)

    # Offset: centre of content (in frame space) → offset in marker
    # units.  Because our plane is 1.0 wide = postcard width and
    # aspect_h tall = postcard height, the offset mapping is a simple
    # fraction-of-frame.
    cx = (x0 + x1) / 2.0 / frame_w   # 0..1
    cy = (y0 + y1) / 2.0 / frame_h   # 0..1
    offset_x = 0.5 - cx              # postcard centre relative to content
    offset_y = cy - 0.5              # invert for WebGL Y-up

    return {
        "scale_x": round(float(scale_x), 3),
        "scale_y": round(float(scale_y), 3),
        "offset_x": round(float(offset_x * scale_x), 3),
        "offset_y": round(float(offset_y * scale_y), 3),
        # Auto-fit targets the marker plane exactly; any existing
        # lift is preserved on the caller side by merging this dict
        # into the session state instead of overwriting offset_z.
        "offset_z": 0.0,
        "rotation_z": 0.0,
    }


def _ar_compose_plane_preview(
    postcard: Image.Image,
    overlay_rgba: Image.Image,
    transform: dict[str, float],
) -> Image.Image:
    """Composite the overlay frame onto the postcard using the current
    plane-editor ``transform``.

    Mirrors the live gallery behaviour: the overlay plane is sized to
    match the postcard aspect (``(1.0, h/w)`` units), then scaled,
    offset, and rotated in **marker-local units** where the postcard
    spans ``-0.5..+0.5`` along X.  Converting those units to pixels is
    just ``px = postcard_width * unit`` so offsets translate naturally.

    Returns a flattened RGB image ready for ``st.image``.
    """
    base = postcard.convert("RGBA")
    W, H = base.size

    scale_x = max(0.05, float(transform.get("scale_x", 1.0)))
    scale_y = max(0.05, float(transform.get("scale_y", 1.0)))
    offset_x = float(transform.get("offset_x", 0.0))
    offset_y = float(transform.get("offset_y", 0.0))
    rotation_z = float(transform.get("rotation_z", 0.0))

    # Target size: plane is 1 unit wide = postcard width, then user
    # scaling on top.  Height follows the postcard aspect so the neutral
    # (1.0, 1.0) transform perfectly covers the marker.
    target_w = max(1, int(round(W * scale_x)))
    target_h = max(1, int(round(H * scale_y)))
    scaled = overlay_rgba.resize(
        (target_w, target_h), Image.Resampling.LANCZOS
    )

    if abs(rotation_z) > 1e-3:
        scaled = scaled.rotate(
            rotation_z, resample=Image.Resampling.BICUBIC, expand=True
        )

    # Offset is measured in marker units (0 = centred, +0.5 = right
    # edge, +1.0 = one postcard-width off to the right).  Pixel space
    # centres the overlay on the postcard centre, then applies offset.
    ox_px = int(round(W * 0.5 + W * offset_x - scaled.width * 0.5))
    # Y axis: WebGL is up-positive, PIL is down-positive → invert.
    oy_px = int(round(H * 0.5 - H * offset_y - scaled.height * 0.5))

    composite = base.copy()
    composite.alpha_composite(scaled, dest=(ox_px, oy_px))
    return composite.convert("RGB")


# Interactive 3D plane editor (Three.js + TransformControls gizmos)
# served as a bi-directional Streamlit component so drag-on-canvas
# edits flow back into session state.  The HTML itself lives next to
# the app so Streamlit's static-file server can reach it — we declare
# the component once at module import and reuse it for every render.
_AR_PLANE_EDITOR_DIR = Path(__file__).parent / "assets" / "ar_plane_editor"
try:
    _ar_plane_editor_component = st.components.v1.declare_component(
        "viz_ar_plane_editor",
        path=str(_AR_PLANE_EDITOR_DIR),
    )
except Exception:
    # declare_component can fail during hot-reload if called twice
    # with the same name — fall back to ``None`` so the UI degrades
    # gracefully to the slider-only editor.
    _ar_plane_editor_component = None


def ar_plane_editor(
    *,
    postcard_data_url: str,
    overlay_data_url: str,
    aspect_h: float,
    transform: dict[str, float],
    video_data_url: str | None = None,
    chroma_hex: str | None = None,
    chroma_similarity: float = 0.35,
    chroma_smoothness: float = 0.08,
    chroma_spill: float = 0.15,
    height: int = 620,
    key: str = "ar_plane_editor",
) -> dict[str, Any] | None:
    """Render the interactive 3D plane editor and return the latest
    transform the user committed via the gizmo / toolbar.

    Returns ``None`` when the component hasn't emitted a value yet
    this session (first render, or the user hasn't interacted).  The
    caller owns the session-state wiring: use the returned ``_rev``
    field to decide when to accept a new value.

    **Perf note**: the `video_data_url` value is often multiple
    megabytes of base64 (MP4 clips run 3-10 MB encoded).  Streamlit
    serializes every component arg on every rerun (chroma slider
    moves, gizmo commits, etc.) — re-shipping 4+ MB of string on
    every tick is what made the editor feel glitchy on slider drags.
    We keep a per-key fingerprint of the last video URL we sent in
    session_state; when it's byte-identical to the new one we swap it
    for ``None`` so the client-side JS reuses its cached copy and
    skips the message-parsing cost.  Postcard and overlay PNGs are
    small (a few hundred KB each) and we resend them every render to
    keep things robust across iframe remounts.

    **Important**: the iframe does a full ``buildScene`` (WebGL context
    teardown + rebuild) whenever the postcard or keyed-overlay PNG
    payload changes — e.g. toggling gray→purple, or moving a chroma
    slider that re-exports the keyed first frame.  On that rebuild
    ``state.videoDataUrl`` is re-read from ``args.video``.  If we
    coalesce the MP4 to ``null`` on the same render, ``buildScene``
    wipes the video URL, ``ensureVideoMaterial`` never runs, and the
    mesh stays stuck on the static PNG — Play appears broken and the
    user only sees one keyed frame.  So we **must not** coalesce when
    the postcard / overlay / aspect fingerprint changed since the last
    component call.
    """
    if _ar_plane_editor_component is None:
        return None

    def _data_url_digest(data_url: str) -> str:
        # Stable across process restarts (unlike ``hash(str)``).
        return hashlib.md5(data_url.encode("utf-8")).hexdigest()[:16]

    # Only coalesce the large MP4 data URL — that's where the lag
    # lived.  The smaller PNG data URLs are resent every render so
    # iframe remounts (browser tab refresh, component key bump) don't
    # leave the editor missing its postcard / overlay textures.
    fingerprint_key = f"_ar_plane_editor_last_video::{key}"
    scene_fp_key = f"_ar_plane_editor_scene_fp::{key}"
    scene_fp = (
        _data_url_digest(postcard_data_url),
        _data_url_digest(overlay_data_url),
        round(float(aspect_h), 4),
    )
    last_scene_fp = st.session_state.get(scene_fp_key)
    scene_changed = last_scene_fp != scene_fp
    if scene_changed:
        st.session_state[scene_fp_key] = scene_fp

    video_arg: str | None = video_data_url
    if video_data_url is not None:
        sig = (len(video_data_url), video_data_url[:64], video_data_url[-64:])
        if not scene_changed and st.session_state.get(fingerprint_key) == sig:
            video_arg = None
        else:
            st.session_state[fingerprint_key] = sig

    return _ar_plane_editor_component(
        postcard=postcard_data_url,
        overlay=overlay_data_url,
        video=video_arg,
        chromaHex=chroma_hex,
        chromaSimilarity=float(chroma_similarity),
        chromaSmoothness=float(chroma_smoothness),
        chromaSpill=float(chroma_spill),
        aspectH=float(aspect_h),
        transform={
            "scale_x": float(transform.get("scale_x", 1.0)),
            "scale_y": float(transform.get("scale_y", 1.0)),
            "offset_x": float(transform.get("offset_x", 0.0)),
            "offset_y": float(transform.get("offset_y", 0.0)),
            "offset_z": float(transform.get("offset_z", 0.0)),
            "rotation_z": float(transform.get("rotation_z", 0.0)),
        },
        height=int(height),
        key=key,
        default=None,
    )


@lru_cache(maxsize=8)
def _ar_video_to_data_url_cached(
    video_path: str, mtime_ns: int
) -> str:
    """Return a base64 ``data:video/mp4;...`` URL for the overlay MP4.

    Cached by ``(path, mtime)`` because each rerun would otherwise
    re-read and re-encode a multi-MB file.  The result is embedded in
    the editor iframe's config so the Preview mode can play the real
    animation (chroma-keyed via Three.js ShaderMaterial) without an
    extra network roundtrip.
    """
    data = Path(video_path).read_bytes()
    b64 = base64.b64encode(data).decode("ascii")
    # MP4 covers everything our pipeline produces today (VP9 WebMs are
    # keyed separately and never hit this path).  ``video/mp4`` works
    # across Safari / Chrome / Firefox for H.264.
    return f"data:video/mp4;base64,{b64}"


def _ar_video_to_data_url(video_path: Path | str | None) -> str | None:
    """Safe wrapper around :func:`_ar_video_to_data_url_cached` that
    handles ``None`` and missing files gracefully.
    """
    if video_path is None:
        return None
    p = Path(video_path)
    if not p.exists():
        return None
    # Limit encoding to MP4 — WebMs with baked alpha don't need a
    # chroma shader and the preview player would just load them raw.
    suffix = p.suffix.lower()
    if suffix not in {".mp4", ".mov", ".m4v", ".webm"}:
        return None
    try:
        return _ar_video_to_data_url_cached(str(p), p.stat().st_mtime_ns)
    except Exception:
        return None


def _ar_image_to_data_url(
    img: Image.Image, *, max_width: int = 768, fmt: str = "PNG"
) -> str:
    """Encode ``img`` as a base64 data-URL, downsampling if necessary.

    The 3D scene loads the postcard + keyed-overlay as WebGL textures,
    so there's no visual benefit to shipping the full 1410 × 1875
    master into the iframe — ~768 px on the long edge is sharp at any
    sensible orbit distance and keeps the data-URL small enough that
    the iframe renders quickly.
    """
    working = img
    if working.width > max_width:
        scale = max_width / float(working.width)
        new_size = (
            max_width,
            max(1, int(round(working.height * scale))),
        )
        working = working.resize(new_size, Image.Resampling.LANCZOS)
    buf = BytesIO()
    save_kwargs: dict[str, Any] = {"format": fmt}
    if fmt.upper() == "PNG":
        save_kwargs["optimize"] = False
    working.save(buf, **save_kwargs)
    mime = "image/png" if fmt.upper() == "PNG" else "image/jpeg"
    b64 = base64.b64encode(buf.getvalue()).decode("ascii")
    return f"data:{mime};base64,{b64}"


def _ar_threejs_scene_html(
    postcard_data_url: str,
    overlay_data_url: str,
    marker_aspect_h: float,
    transform: dict[str, float],
    *,
    mode: str = "editor",
    width_px: int = 560,
    height_px: int = 440,
) -> str:
    """Return a standalone HTML document that renders the plane-editor
    3D scene via Three.js.

    ``mode`` controls the camera + chrome:

    * ``"editor"`` — orbit-controllable perspective view with a grid
      floor, axis helper, and red marker outline.  Used as the main
      drag-what-you-see surface.
    * ``"phone"`` — fixed phone-camera-angle view wrapped in an iPhone
      frame + simulated camera-feed background.  Non-interactive so
      the user sees exactly what the published AR scene will render at
      the default detection angle.

    The scene re-reads ``transform`` from the embedded config every
    time Streamlit re-renders the component, so slider ticks refresh
    the plane position instantly without the user losing orbit state
    (we stash the orbit camera in ``sessionStorage`` by mode key).
    """
    config = {
        "postcard": postcard_data_url,
        "overlay": overlay_data_url,
        "aspectH": float(marker_aspect_h),
        "transform": {
            "scale_x": float(transform.get("scale_x", 1.0)),
            "scale_y": float(transform.get("scale_y", 1.0)),
            "offset_x": float(transform.get("offset_x", 0.0)),
            "offset_y": float(transform.get("offset_y", 0.0)),
            "offset_z": float(transform.get("offset_z", 0.0)),
            "rotation_z": float(transform.get("rotation_z", 0.0)),
        },
        "mode": mode,
    }
    config_json = json.dumps(config)

    if mode == "phone":
        # Simulated phone view: an iPhone 14 Pro chassis around a
        # wood-floor camera-feed background with the 3D scene rendered
        # on top.  The 3D camera is positioned and tilted to mimic the
        # angle a real phone holds while detecting a tabletop marker.
        body_style = (
            "margin:0;overflow:hidden;"
            "background:linear-gradient(180deg,#f6f6f8 0%,#e8eaee 100%);"
            "display:flex;align-items:center;justify-content:center;"
            "font-family:-apple-system,BlinkMacSystemFont,'SF Pro Display',"
            "'Segoe UI',sans-serif;"
        )
        chrome_html = """
        <div id="phoneWrap">
          <div id="phoneShell">
            <div id="phoneBezel">
              <div id="phoneScreen">
                <div id="phoneStatusBar">
                  <span>9:41</span>
                  <div id="phoneNotch"></div>
                  <span>100%</span>
                </div>
                <canvas id="scene"></canvas>
                <div id="phoneUrlBar">
                  <span class="lock">&#128274;</span>
                  <span>vizualizeronline.com</span>
                </div>
              </div>
            </div>
            <div id="phoneHomeBar"></div>
          </div>
        </div>
        """
        chrome_css = """
        #phoneWrap{
          width:100%;height:100%;
          display:flex;align-items:center;justify-content:center;
        }
        #phoneShell{
          position:relative;
          height:92%;aspect-ratio:9/19.5;
          background:linear-gradient(145deg,#1f1f22,#0a0a0b);
          border-radius:8% / 3.7%;
          padding:2.5% 2%;
          box-shadow:0 24px 56px rgba(0,0,0,0.45),
                     0 0 0 1.5px #2b2b2f inset;
        }
        #phoneBezel{
          width:100%;height:100%;
          border-radius:36px;
          background:#000;
          padding:2px;
          overflow:hidden;
          position:relative;
        }
        #phoneScreen{
          width:100%;height:100%;
          border-radius:34px;
          overflow:hidden;
          position:relative;
          background:#111;
        }
        #phoneStatusBar{
          position:absolute;top:0;left:0;right:0;
          height:38px;
          display:flex;align-items:center;justify-content:space-between;
          padding:0 24px;
          color:#fff;font-size:11px;font-weight:600;
          z-index:3;pointer-events:none;
          text-shadow:0 1px 2px rgba(0,0,0,0.4);
        }
        #phoneNotch{
          position:absolute;top:8px;left:50%;
          transform:translateX(-50%);
          width:88px;height:22px;
          background:#000;border-radius:11px;
        }
        #phoneUrlBar{
          position:absolute;bottom:6px;left:50%;
          transform:translateX(-50%);
          width:calc(100% - 28px);height:26px;
          background:rgba(255,255,255,0.88);
          border-radius:13px;
          display:flex;align-items:center;justify-content:center;gap:4px;
          color:#111;font-size:10px;
          z-index:3;
          box-shadow:0 1px 2px rgba(0,0,0,0.25);
        }
        #phoneUrlBar .lock{font-size:9px;opacity:0.7;}
        #phoneHomeBar{
          position:absolute;bottom:4px;left:50%;
          transform:translateX(-50%);
          width:116px;height:4px;
          background:rgba(255,255,255,0.6);
          border-radius:2px;z-index:4;
        }
        canvas#scene{
          position:absolute;inset:0;
          width:100%!important;height:100%!important;
          display:block;
        }
        """
    else:
        body_style = (
            "margin:0;overflow:hidden;background:#f4f5f9;"
            "font-family:-apple-system,BlinkMacSystemFont,'SF Pro Display',"
            "'Segoe UI',sans-serif;"
        )
        chrome_html = """
        <canvas id="scene"></canvas>
        <div id="hint">Drag to orbit · scroll to zoom · shift+drag to pan</div>
        """
        chrome_css = """
        canvas#scene{
          position:fixed;inset:0;width:100vw;height:100vh;display:block;
        }
        #hint{
          position:fixed;top:10px;left:14px;
          padding:6px 10px;
          background:rgba(255,255,255,0.8);
          border-radius:6px;
          font-size:11px;color:#4a4a55;
          pointer-events:none;
          box-shadow:0 1px 3px rgba(0,0,0,0.08);
        }
        """

    return f"""
<!DOCTYPE html>
<html>
<head>
<meta charset="utf-8">
<style>
  html,body {{ width:100%; height:100%; }}
  body {{ {body_style} }}
  {chrome_css}
</style>
</head>
<body>
{chrome_html}
<script type="importmap">
{{
  "imports": {{
    "three": "https://unpkg.com/three@0.160.0/build/three.module.js",
    "three/addons/": "https://unpkg.com/three@0.160.0/examples/jsm/"
  }}
}}
</script>
<script type="module">
import * as THREE from 'three';
import {{ OrbitControls }} from 'three/addons/controls/OrbitControls.js';

const CFG = {config_json};
const canvas = document.getElementById('scene');

const scene = new THREE.Scene();
scene.background = new THREE.Color(CFG.mode === 'phone' ? 0x0a0a0a : 0xf4f5f9);

// Lighting — flat-ish so textures read crisply.
scene.add(new THREE.AmbientLight(0xffffff, CFG.mode === 'phone' ? 0.7 : 1.0));
const dir = new THREE.DirectionalLight(0xffffff, 0.4);
dir.position.set(2, 3, 2);
scene.add(dir);

if (CFG.mode === 'editor') {{
  const grid = new THREE.GridHelper(8, 16, 0xcccccc, 0xe7e7ec);
  grid.position.y = -0.005;
  scene.add(grid);

  const axes = new THREE.AxesHelper(0.6);
  axes.position.y = 0.06;
  scene.add(axes);
}} else {{
  // Phone mode: paint a tabletop-like gradient "camera feed" behind
  // the marker so the AR scene reads as "on a real surface".  Done
  // with a CanvasTexture so we don't need another network roundtrip.
  const floorCanvas = document.createElement('canvas');
  floorCanvas.width = 512; floorCanvas.height = 512;
  const fctx = floorCanvas.getContext('2d');
  const grad = fctx.createRadialGradient(256,256,80,256,256,380);
  grad.addColorStop(0,'#c8aa7d');
  grad.addColorStop(0.6,'#a9895d');
  grad.addColorStop(1,'#7c623f');
  fctx.fillStyle = grad; fctx.fillRect(0,0,512,512);
  // Wood-grain streaks for texture
  fctx.globalAlpha = 0.12;
  fctx.strokeStyle = '#3f2a18';
  for(let i=0;i<40;i++){{
    fctx.beginPath();
    const y = i*13 + Math.random()*5;
    fctx.moveTo(0,y);
    fctx.bezierCurveTo(128,y-3+Math.random()*6, 384,y+2-Math.random()*6, 512,y+Math.random()*4);
    fctx.lineWidth = 0.5 + Math.random()*1.2;
    fctx.stroke();
  }}
  fctx.globalAlpha = 1;
  const floorTex = new THREE.CanvasTexture(floorCanvas);
  floorTex.wrapS = floorTex.wrapT = THREE.RepeatWrapping;
  floorTex.repeat.set(2.2, 2.2);
  const floor = new THREE.Mesh(
    new THREE.PlaneGeometry(8, 8),
    new THREE.MeshBasicMaterial({{ map: floorTex }})
  );
  floor.rotation.x = -Math.PI/2;
  floor.position.y = -0.01;
  scene.add(floor);
}}

// ── Marker plane (postcard as texture) ───────────────────────────
const loader = new THREE.TextureLoader();
const markerTex = loader.load(CFG.postcard);
markerTex.colorSpace = THREE.SRGBColorSpace;
const markerGeom = new THREE.PlaneGeometry(1, CFG.aspectH);
const markerMat = new THREE.MeshBasicMaterial({{
  map: markerTex, side: THREE.DoubleSide, transparent: true
}});
const marker = new THREE.Mesh(markerGeom, markerMat);
marker.rotation.x = -Math.PI/2;
scene.add(marker);

// Red marker outline matches MyWebAR's visual language.
const outlinePts = [
  new THREE.Vector3(-0.5, 0.0005, -CFG.aspectH/2),
  new THREE.Vector3( 0.5, 0.0005, -CFG.aspectH/2),
  new THREE.Vector3( 0.5, 0.0005,  CFG.aspectH/2),
  new THREE.Vector3(-0.5, 0.0005,  CFG.aspectH/2),
  new THREE.Vector3(-0.5, 0.0005, -CFG.aspectH/2),
];
const outlineGeom = new THREE.BufferGeometry().setFromPoints(outlinePts);
const outline = new THREE.Line(
  outlineGeom,
  new THREE.LineBasicMaterial({{ color: 0xff4444 }})
);
scene.add(outline);

// ── Overlay plane (keyed animation frame) ────────────────────────
const overlayTex = loader.load(CFG.overlay);
overlayTex.colorSpace = THREE.SRGBColorSpace;
const T = CFG.transform;
const overlayW = 1.0 * T.scale_x;
const overlayH = CFG.aspectH * T.scale_y;
const overlayGeom = new THREE.PlaneGeometry(overlayW, overlayH);
const overlayMat = new THREE.MeshBasicMaterial({{
  map: overlayTex, transparent: true, alphaTest: 0.02, side: THREE.DoubleSide
}});
const overlay = new THREE.Mesh(overlayGeom, overlayMat);
// Sit slightly above the marker (prevents z-fighting) and orient it
// to lie flat with the marker.
// offset_z lifts the plane off the marker (world Y in the editor's
// coordinate frame); +0.015 baseline prevents z-fighting with the
// postcard texture.  Rotation is applied around world Y so the plane
// spins in the marker plane (matches A-Frame's rotation.z convention
// once the image target is instantiated live).
overlay.position.set(
  T.offset_x,
  0.015 + (T.offset_z || 0),
  -T.offset_y * CFG.aspectH
);
overlay.rotation.x = -Math.PI/2;
overlay.rotation.z = T.rotation_z * Math.PI / 180;
scene.add(overlay);

// ── Camera + renderer ────────────────────────────────────────────
const w = canvas.clientWidth || window.innerWidth;
const h = canvas.clientHeight || window.innerHeight;
const camera = new THREE.PerspectiveCamera(
  CFG.mode === 'phone' ? 42 : 36, w/h, 0.1, 100);
if (CFG.mode === 'phone') {{
  // Phone-held-at-45° angle over the marker.
  camera.position.set(0, 1.15, 1.5);
  camera.lookAt(0, 0, 0);
}} else {{
  camera.position.set(1.25, 1.4, 1.6);
  camera.lookAt(0, 0, 0);
}}

const renderer = new THREE.WebGLRenderer({{
  canvas: canvas, antialias: true, alpha: true
}});
renderer.setSize(w, h, false);
renderer.setPixelRatio(Math.min(window.devicePixelRatio, 2));
renderer.outputColorSpace = THREE.SRGBColorSpace;

let controls = null;
if (CFG.mode === 'editor') {{
  controls = new OrbitControls(camera, canvas);
  controls.target.set(0, 0, 0);
  controls.enableDamping = true;
  controls.dampingFactor = 0.08;
  controls.minDistance = 0.8;
  controls.maxDistance = 6;
  controls.maxPolarAngle = Math.PI/2 - 0.05;
  // Restore orbit position from the previous render so slider ticks
  // don't reset the camera.
  try {{
    const saved = JSON.parse(sessionStorage.getItem('viz-ar-cam') || 'null');
    if (saved) {{
      camera.position.fromArray(saved.pos);
      controls.target.fromArray(saved.tgt);
    }}
  }} catch (e) {{}}
  controls.addEventListener('change', () => {{
    try {{
      sessionStorage.setItem('viz-ar-cam', JSON.stringify({{
        pos: camera.position.toArray(),
        tgt: controls.target.toArray(),
      }}));
    }} catch (e) {{}}
  }});
}}

function resize() {{
  const W = canvas.clientWidth || window.innerWidth;
  const H = canvas.clientHeight || window.innerHeight;
  camera.aspect = W / H; camera.updateProjectionMatrix();
  renderer.setSize(W, H, false);
}}
window.addEventListener('resize', resize);
resize();

function tick() {{
  if (controls) controls.update();
  renderer.render(scene, camera);
  requestAnimationFrame(tick);
}}
tick();
</script>
</body>
</html>
"""


def _ar_iphone_mockup_html(
    composite: Image.Image,
    *,
    caption: str | None = None,
    frame_px: int = 360,
) -> str:
    """Return HTML that renders ``composite`` inside a JARVIS-style
    holographic iPhone frame.  Used as the plane-editor preview so the
    user sees a proper phone-shaped WYSIWYG view of the AR scene.

    The frame itself is pure CSS — a rounded dark chassis, a Dynamic
    Island-style pill cut-out, and a Home-indicator bar — wrapped in a
    JARVIS HUD halo (cyan glow, corner crosshairs, status pulse, and a
    scanning sweep across the display).  Razor-sharp at any DPI; the
    composite image is embedded as a base64 data-URI so session state
    doesn't have to juggle temp files.
    """
    buf = BytesIO()
    composite.save(buf, format="PNG", optimize=False)
    b64 = base64.b64encode(buf.getvalue()).decode("ascii")
    data_url = f"data:image/png;base64,{b64}"

    # Unique id so multiple mockups on one page don't collide.
    uid = uuid.uuid4().hex[:8]

    cap_html = ""
    if caption:
        cap_html = (
            f"<div style=\"margin-top:18px;color:#7B8AB0;"
            f"font-family:'JetBrains Mono',ui-monospace,monospace;"
            f"font-size:10px;text-align:center;text-transform:uppercase;"
            f"letter-spacing:0.25em;font-weight:700;\">"
            f"◇ {escape(caption)}</div>"
        )

    halo_w = frame_px + 60

    return f"""
    <style>
    @keyframes jvScanSweep_{uid} {{
        0%   {{ transform: translateY(-110%); opacity: 0; }}
        15%  {{ opacity: 0.9; }}
        85%  {{ opacity: 0.9; }}
        100% {{ transform: translateY(110%); opacity: 0; }}
    }}
    @keyframes jvHaloBreathe_{uid} {{
        0%, 100% {{ opacity: 0.55; transform: scale(1); }}
        50%      {{ opacity: 0.85; transform: scale(1.04); }}
    }}
    @keyframes jvPulseDot_{uid} {{
        0%, 100% {{ opacity: 1; transform: scale(1); }}
        50%      {{ opacity: 0.45; transform: scale(0.85); }}
    }}
    @keyframes jvOrbitRing_{uid} {{
        from {{ transform: rotate(0deg); }}
        to   {{ transform: rotate(360deg); }}
    }}
    .jv-phone-stage-{uid} {{
        position: relative;
        width: {halo_w}px;
        display: flex; flex-direction: column;
        align-items: center; justify-content: center;
        padding: 36px 0 32px;
        margin: 0 auto;
    }}
    .jv-phone-stage-{uid}::before {{
        content: '';
        position: absolute;
        width: {halo_w + 80}px; height: {halo_w + 80}px;
        border-radius: 50%;
        background: radial-gradient(circle at center,
            rgba(103, 232, 249, 0.18) 0%,
            rgba(167, 139, 250, 0.10) 35%,
            transparent 70%);
        filter: blur(20px);
        animation: jvHaloBreathe_{uid} 4.5s ease-in-out infinite;
        pointer-events: none; z-index: 0;
    }}
    .jv-phone-stage-{uid}::after {{
        content: '';
        position: absolute;
        width: {halo_w + 40}px; height: {halo_w + 40}px;
        border-radius: 50%;
        border: 1px dashed rgba(103, 232, 249, 0.25);
        animation: jvOrbitRing_{uid} 60s linear infinite;
        pointer-events: none; z-index: 0;
    }}
    .jv-phone-status-{uid} {{
        position: relative; z-index: 2;
        display: flex; align-items: center; gap: 10px;
        margin-bottom: 18px;
        font-family: 'JetBrains Mono', ui-monospace, monospace;
        font-size: 10px;
        letter-spacing: 0.3em;
        text-transform: uppercase;
        font-weight: 700;
        color: #67E8F9;
    }}
    .jv-phone-status-{uid} .dot {{
        width: 7px; height: 7px; border-radius: 50%;
        background: #34D399;
        box-shadow: 0 0 10px #34D399, 0 0 22px rgba(52, 211, 153, 0.5);
        animation: jvPulseDot_{uid} 1.6s ease-in-out infinite;
    }}
    .jv-phone-status-{uid} .tail {{
        width: 60px; height: 1px;
        background: linear-gradient(to right, rgba(103, 232, 249, 0.5), transparent);
    }}
    .jv-phone-corner-{uid} {{
        position: absolute;
        width: 16px; height: 16px;
        border: 1px solid rgba(103, 232, 249, 0.55);
        pointer-events: none; z-index: 3;
    }}
    .jv-phone-corner-{uid}.tl {{ top: 14px;    left: 8px;   border-right: none; border-bottom: none; }}
    .jv-phone-corner-{uid}.tr {{ top: 14px;    right: 8px;  border-left: none;  border-bottom: none; }}
    .jv-phone-corner-{uid}.bl {{ bottom: 30px; left: 8px;   border-right: none; border-top: none; }}
    .jv-phone-corner-{uid}.br {{ bottom: 30px; right: 8px;  border-left: none;  border-top: none; }}
    .jv-phone-chassis-{uid} {{
        position: relative;
        width: {frame_px}px;
        aspect-ratio: 9/19.5;
        background: linear-gradient(145deg, #1e2336 0%, #0a0e1a 100%);
        border-radius: 48px;
        padding: 16px 12px;
        box-shadow:
            0 30px 70px rgba(0,0,0,0.65),
            0 0 0 1px rgba(103, 232, 249, 0.35) inset,
            0 0 40px rgba(103, 232, 249, 0.20),
            0 0 90px rgba(103, 232, 249, 0.12),
            0 2px 0 rgba(255,255,255,0.05) inset;
        transform: perspective(1400px) rotateX(2deg);
        z-index: 1;
    }}
    .jv-phone-bezel-{uid} {{
        position: absolute; inset: 5px;
        border-radius: 44px;
        background: linear-gradient(145deg, #2a3149 0%, #0a0e1a 100%);
        box-shadow: 0 0 0 0.5px rgba(103, 232, 249, 0.2) inset;
        z-index: 0;
    }}
    .jv-phone-display-{uid} {{
        position: relative;
        width: 100%; height: 100%;
        border-radius: 36px;
        overflow: hidden;
        background: #000;
        z-index: 1;
        box-shadow: 0 0 0 2px #000 inset, 0 0 18px rgba(103, 232, 249, 0.15) inset;
    }}
    .jv-phone-island-{uid} {{
        position: absolute; top: 10px; left: 50%;
        transform: translateX(-50%);
        width: 110px; height: 28px;
        background: #000;
        border-radius: 14px;
        z-index: 3;
        box-shadow: 0 0 0 1px #1a1a1a, 0 0 8px rgba(103, 232, 249, 0.25);
    }}
    .jv-phone-home-{uid} {{
        position: absolute; bottom: 6px; left: 50%;
        transform: translateX(-50%);
        width: 120px; height: 4px;
        background: rgba(255,255,255,0.85);
        border-radius: 3px;
        z-index: 3;
        box-shadow: 0 0 6px rgba(255,255,255,0.4);
    }}
    .jv-phone-screen-{uid} {{
        position: absolute; inset: 0;
        background: #050810;
        display: flex; align-items: center; justify-content: center;
        z-index: 1;
        overflow: hidden;
    }}
    .jv-phone-screen-{uid} img {{
        max-width: 100%; max-height: 100%;
        object-fit: contain; display: block;
        position: relative; z-index: 1;
    }}
    .jv-phone-scan-{uid} {{
        position: absolute; left: 0; right: 0; height: 80px;
        background: linear-gradient(to bottom,
            transparent 0%,
            rgba(103, 232, 249, 0.18) 45%,
            rgba(103, 232, 249, 0.32) 50%,
            rgba(103, 232, 249, 0.18) 55%,
            transparent 100%);
        z-index: 2;
        animation: jvScanSweep_{uid} 4s cubic-bezier(0.6, 0, 0.4, 1) infinite;
        mix-blend-mode: screen;
        pointer-events: none;
    }}
    .jv-phone-grid-{uid} {{
        position: absolute; inset: 0;
        background-image:
            linear-gradient(rgba(103, 232, 249, 0.05) 1px, transparent 1px),
            linear-gradient(90deg, rgba(103, 232, 249, 0.05) 1px, transparent 1px);
        background-size: 20px 20px;
        pointer-events: none; z-index: 2;
        mix-blend-mode: screen;
    }}
    .jv-phone-meta-{uid} {{
        position: relative; z-index: 2;
        display: flex; gap: 16px;
        margin-top: 14px;
        font-family: 'JetBrains Mono', ui-monospace, monospace;
        font-size: 9px;
        letter-spacing: 0.25em;
        text-transform: uppercase;
        color: #7B8AB0;
    }}
    .jv-phone-meta-{uid} .v {{ color: #67E8F9; }}
    </style>
    <div class="jv-phone-stage-{uid}">
      <span class="jv-phone-corner-{uid} tl"></span>
      <span class="jv-phone-corner-{uid} tr"></span>
      <span class="jv-phone-corner-{uid} bl"></span>
      <span class="jv-phone-corner-{uid} br"></span>

      <div class="jv-phone-status-{uid}">
        <span class="dot"></span>
        <span>AR PREVIEW</span>
        <span class="tail"></span>
        <span style="color:#7B8AB0;">LIVE</span>
      </div>

      <div class="jv-phone-chassis-{uid}">
        <div class="jv-phone-bezel-{uid}"></div>
        <div class="jv-phone-display-{uid}">
          <div class="jv-phone-island-{uid}"></div>
          <div class="jv-phone-home-{uid}"></div>
          <div class="jv-phone-screen-{uid}">
            <img src="{data_url}" alt="AR scene preview"/>
            <div class="jv-phone-grid-{uid}"></div>
            <div class="jv-phone-scan-{uid}"></div>
          </div>
        </div>
      </div>

      <div class="jv-phone-meta-{uid}">
        <span>FPS · <span class="v">60</span></span>
        <span>RES · <span class="v">{composite.width}×{composite.height}</span></span>
        <span>SYNC · <span class="v">●</span></span>
      </div>

      {cap_html}
    </div>
    """


def _ar_scale_image_for_preview(
    image: Image.Image, target_width: int = AR_PREVIEW_MAX_WIDTH
) -> tuple[Image.Image, float]:
    """Return ``(scaled_image, scale_factor)`` where scale_factor is
    ``scaled / original`` so callers can scale dependent geometry (edit
    boxes, movement bounds) to match.  If the image is already at or
    below ``target_width`` it's returned unchanged with scale 1.0."""
    if image.width <= target_width:
        return image, 1.0
    scale = target_width / float(image.width)
    new_size = (
        max(1, int(round(image.width * scale))),
        max(1, int(round(image.height * scale))),
    )
    return image.resize(new_size, Image.Resampling.LANCZOS), scale


def _ar_scale_edit_plan(plan: Any, scale: float) -> Any:
    """Return a copy of ``FrontSloganEditPlan`` with all box coords
    multiplied by ``scale``.  No-op when ``scale`` is ~1.0."""
    if plan is None or abs(scale - 1.0) < 1e-6:
        return plan

    def _scale_box(
        box: tuple[int, int, int, int],
    ) -> tuple[int, int, int, int]:
        return (
            int(round(box[0] * scale)),
            int(round(box[1] * scale)),
            int(round(box[2] * scale)),
            int(round(box[3] * scale)),
        )

    return FrontSloganEditPlan(
        edit_box=_scale_box(plan.edit_box),
        text_box=_scale_box(plan.text_box),
        region_description=plan.region_description,
        theme=plan.theme,
        estimated_rotation=plan.estimated_rotation,
    )


def _ar_slogan_signature(
    marker_path: str | Path,
    slogan_text: str,
    palette: tuple[str, str, str],
    layout_mode: str = "Auto",
    letter_spacing: str = "Regular",
) -> str:
    """Stable hash keyed on marker, slogan, palette, and slogan graphic options.

    The marker mtime is folded in so swapping out the marker image (even at
    the same path) busts the cache.  Palette is normalized for consistency.
    ``layout_mode`` and ``letter_spacing`` match the postcard-back slogan
    generator so different line/spacing choices get distinct cached PNGs.
    """
    marker = Path(marker_path)
    try:
        marker_mtime = marker.stat().st_mtime_ns
    except Exception:
        marker_mtime = 0
    normalized_palette = sorted(str(c).strip().upper() for c in palette)
    payload = json.dumps(
        {
            "marker": str(marker.resolve()) if marker.exists() else str(marker),
            "mtime": marker_mtime,
            "slogan": " ".join((slogan_text or "").strip().split()),
            "palette": normalized_palette,
            "layout_mode": (layout_mode or "Auto").strip(),
            "letter_spacing": (letter_spacing or "Regular").strip(),
        },
        sort_keys=True,
    )
    return hashlib.sha1(payload.encode("utf-8")).hexdigest()[:20]


def _ar_slogan_cache_file(signature: str) -> Path:
    AR_SLOGAN_CACHE_DIR.mkdir(parents=True, exist_ok=True)
    return AR_SLOGAN_CACHE_DIR / f"{signature}.png"


def _ar_load_cached_ai_slogan(
    marker_path: str | Path,
    slogan_text: str,
    palette: tuple[str, str, str],
    layout_mode: str = "Auto",
    letter_spacing: str = "Regular",
) -> Image.Image | None:
    """Load a previously AI-generated slogan graphic from disk, or ``None``.

    Returns an RGBA image with a transparent background — the stylized
    lettering artwork only, ready to feed into ``compose_slogan_on_front``.
    """
    slogan_clean = (slogan_text or "").strip()
    if not slogan_clean:
        return None
    signature = _ar_slogan_signature(
        marker_path, slogan_clean, palette, layout_mode, letter_spacing
    )
    cache_path = _ar_slogan_cache_file(signature)
    if not cache_path.exists():
        return None
    try:
        with Image.open(cache_path) as image:
            return image.convert("RGBA").copy()
    except Exception:
        return None


def _ar_generate_ai_slogan(
    api_key: str,
    marker_path: str | Path,
    slogan_text: str,
    palette: tuple[str, str, str],
    subject_hint: str,
    layout_mode: str = "Auto",
    letter_spacing: str = "Regular",
) -> Path:
    """Generate a premium AI slogan graphic via OpenAI, cache it to disk,
    and return the cache file path.

    The generated artwork is a transparent PNG of just the stylized
    lettering — scene-free, theme-aware, and designed to match the
    postcard's palette so it truly fits the design.
    """
    if not api_key:
        raise RuntimeError(
            "OPENAI_API_KEY is missing.  Add it to your environment before "
            "generating AI slogan art."
        )
    slogan_clean = " ".join((slogan_text or "").strip().split())
    if not slogan_clean:
        raise ValueError("Type a slogan first — nothing to generate.")

    layout = (layout_mode or "Auto").strip() or "Auto"
    spacing = (letter_spacing or "Regular").strip() or "Regular"
    signature = _ar_slogan_signature(
        marker_path, slogan_clean, palette, layout, spacing
    )
    cache_path = _ar_slogan_cache_file(signature)

    prompt = build_slogan_graphic_prompt(
        slogan_clean,
        palette,
        subject_hint=subject_hint or Path(marker_path).stem,
        layout_mode=layout,
        letter_spacing=spacing,
    )
    client = build_openai_client(api_key)
    generate_slogan_graphic_image(client, prompt, cache_path)
    return cache_path


def _ar_setup_get_heavy_cached(
    marker_path: Path,
    slogan_text: str,
    api_key: str = "",
) -> dict[str, Any]:
    """Compute the expensive marker-and-slogan-dependent bits once per
    (marker, slogan) pair so that dragging a placement slider doesn't
    re-run palette extraction, front-base processing, or the front
    slogan safe-region planner.  Cached on ``st.session_state``.

    Slogan artwork is **auto-generated via OpenAI** the first time a new
    (marker, slogan, palette) combo is seen — same flow the postcard
    finalizer uses.  The transparent PNG is cached to disk so repeat
    renders and slider tweaks are free.  Procedural art is only used as
    a last resort if the API key is missing or the call fails.
    """
    marker_mtime_ns = 0
    try:
        marker_mtime_ns = Path(marker_path).stat().st_mtime_ns
    except Exception:
        pass
    # Invalidation token lets the "regenerate" action force a rebuild
    # without the user retyping the slogan.
    invalidation_token = int(st.session_state.get("_ar_slogan_cache_bust", 0))
    slogan_layout = str(
        st.session_state.get("ar_finalize_slogan_layout_mode", "Auto") or "Auto"
    ).strip() or "Auto"
    slogan_spacing = str(
        st.session_state.get("ar_finalize_slogan_letter_spacing", "Regular")
        or "Regular"
    ).strip() or "Regular"
    color_override_1 = str(st.session_state.get("ar_slogan_color_1") or "").strip()
    color_override_2 = str(st.session_state.get("ar_slogan_color_2") or "").strip()
    color_override_3 = str(st.session_state.get("ar_slogan_color_3") or "").strip()
    # Front-base / final TIFF dimensions follow the active product type.
    # Postcard = 1410×1875 (4.7×6.25"), Sticker = 1200×1500 (4×5"),
    # Screen print = 4200×4500 (14×15").  Including this in the cache key
    # ensures swapping product types reprocesses the base preview at the
    # correct aspect instead of serving a stale postcard-shaped one.
    current_pt_for_heavy = _session_product_type()
    front_target_size = artwork_target_pixels(current_pt_for_heavy)
    cache_key = (
        str(marker_path),
        marker_mtime_ns,
        (slogan_text or "").strip(),
        slogan_layout,
        slogan_spacing,
        invalidation_token,
        color_override_1,
        color_override_2,
        color_override_3,
        front_target_size,
    )
    stash = st.session_state.get("_ar_setup_heavy_cache")
    if stash and stash.get("key") == cache_key:
        return stash["value"]

    try:
        palette = extract_primary_colors_from_design(marker_path)
    except Exception:
        palette = ("#1F3A5F", "#E8C547", "#F6F3EC")

    # Apply user color overrides from the pickers if set.
    palette = (
        color_override_1 or palette[0],
        color_override_2 or palette[1],
        color_override_3 or palette[2],
    )

    try:
        if is_sticker_product(current_pt_for_heavy):
            # Stickers: fit the source into the 4×5" transparent artboard
            # instead of cropping.  Result is RGBA — the slogan / QR
            # compositors and the print TIFF saver below all preserve
            # alpha so the final sticker has no rectangular backdrop.
            front_base = fit_image_into_transparent_artboard(
                marker_path,
                target_size=front_target_size,
            )
        else:
            front_base = load_processed_front_base_preview(
                marker_path,
                target_size=front_target_size,
            )
    except Exception:
        with Image.open(marker_path) as im:
            front_base = im.convert("RGBA" if is_sticker_product(current_pt_for_heavy) else "RGB").copy()

    slogan_text_clean = (slogan_text or "").strip()
    slogan_art: Image.Image | None = None
    edit_plan = None
    slogan_source = "none"
    slogan_error: str | None = None
    if slogan_text_clean:
        # 1. Look for an already-cached AI slogan (disk-backed by signature).
        cached_ai_art = _ar_load_cached_ai_slogan(
            marker_path,
            slogan_text_clean,
            palette,
            layout_mode=slogan_layout,
            letter_spacing=slogan_spacing,
        )

        # 2. Auto-generate if nothing cached and we have the API key.
        if cached_ai_art is None and api_key:
            subject_hint = Path(marker_path).stem
            try:
                with cool_loading(
                    f'Generating slogan artwork for "{slogan_text_clean[:60]}"…',
                    kind="slogan",
                ):
                    _ar_generate_ai_slogan(
                        api_key=api_key,
                        marker_path=marker_path,
                        slogan_text=slogan_text_clean,
                        palette=palette,
                        subject_hint=subject_hint,
                        layout_mode=slogan_layout,
                        letter_spacing=slogan_spacing,
                    )
                cached_ai_art = _ar_load_cached_ai_slogan(
                    marker_path,
                    slogan_text_clean,
                    palette,
                    layout_mode=slogan_layout,
                    letter_spacing=slogan_spacing,
                )
            except Exception as exc:
                slogan_error = str(exc)

        if cached_ai_art is not None:
            try:
                slogan_art = prepare_slogan_art_for_overlay(
                    cached_ai_art,
                    max_width=front_base.width,
                    max_height=int(front_base.height * 0.45),
                )
            except Exception:
                slogan_art = cached_ai_art
            slogan_source = "ai"
        else:
            # Last-resort procedural fallback (no API key, or call failed).
            slogan_art = render_front_slogan_art(
                front_base,
                slogan_text_clean,
                palette=palette,
                subject_hint=Path(marker_path).stem,
                max_width=int(front_base.width * 0.78),
                max_height=int(front_base.height * 0.28),
            )
            slogan_source = "procedural"

        try:
            edit_plan = plan_front_slogan_edit(
                front_base,
                slogan_text_clean,
                palette,
                subject_hint=Path(marker_path).stem,
            )
        except Exception:
            edit_plan = None

    # ── Build preview-resolution companions used by the live-slider
    #    composition pipeline.  Full-res originals stay in the cache for
    #    the publish path (see ``_stage_ar_experience``).
    front_base_preview, preview_scale = _ar_scale_image_for_preview(front_base)
    if slogan_art is not None and preview_scale < 1.0:
        slogan_art_preview = slogan_art.resize(
            (
                max(1, int(round(slogan_art.width * preview_scale))),
                max(1, int(round(slogan_art.height * preview_scale))),
            ),
            Image.Resampling.LANCZOS,
        )
    else:
        slogan_art_preview = slogan_art
    edit_plan_preview = _ar_scale_edit_plan(edit_plan, preview_scale)

    value = {
        "palette": palette,
        "front_base": front_base,
        "slogan_art": slogan_art,
        "edit_plan": edit_plan,
        "slogan_source": slogan_source,
        "slogan_error": slogan_error,
        "front_base_preview": front_base_preview,
        "slogan_art_preview": slogan_art_preview,
        "edit_plan_preview": edit_plan_preview,
        "preview_scale": preview_scale,
        "front_target_size_px": front_target_size,
    }
    st.session_state["_ar_setup_heavy_cache"] = {"key": cache_key, "value": value}

    # A fresh slogan was just produced (either an OpenAI call landed or we
    # fell back to the procedural renderer) — apply the user's locked-in
    # back-slogan placement defaults exactly once per unique slogan.  We
    # match on ``cache_key`` so re-entering the page with the same slogan
    # doesn't stomp any manual tweaks the user made afterwards, but
    # typing a new slogan or hitting "Regenerate" (which bumps the
    # cache-bust token) will reset placement on the next render.
    if slogan_source in {"ai", "procedural"}:
        _ar_apply_back_slogan_defaults(cache_key)

    return value


def _ar_apply_back_slogan_defaults(generation_signature: tuple) -> None:
    """Write ``AR_BACK_SLOGAN_DEFAULTS`` into session state exactly once
    per unique slogan generation signature.

    Called from ``_ar_setup_get_heavy_cached`` after a slogan artwork is
    produced.  Defaults are only applied the first time a given
    signature is seen — subsequent reruns with the same signature leave
    the user's manual slider adjustments untouched.
    """
    last_applied = st.session_state.get("_ar_back_slogan_defaults_applied_for")
    if last_applied == generation_signature:
        return
    for key, default_value in AR_BACK_SLOGAN_DEFAULTS.items():
        st.session_state[key] = default_value
    st.session_state["_ar_back_slogan_defaults_applied_for"] = generation_signature


def _ar_setup_compute_previews(
    marker_path: Path,
    slogan_text: str,
    location_name: str,
    serial_number: int,
    include_qr: bool,
    qr_image: Image.Image | None,
    qr_placement_mode: str,
    qr_badge_scale_pct: int,
    qr_qr_scale_pct: int,
    qr_nudge_x: int,
    qr_nudge_y: int,
    qr_bottom_text: str,
    front_placement: SloganPlacementSettings,
    back_placement: SloganPlacementSettings,
    api_key: str = "",
    skip_back: bool = False,
    outer_ring_color: str = "black",
) -> dict[str, Any]:
    """Build all four preview images the AR setup page needs.

    Returns a dict with ``palette``, ``front_base``, ``front_with_slogan``,
    ``front_with_qr`` (= final front), ``back_with_slogan`` (= final back),
    and ``slogan_art``.  Missing fields fall back to the earlier stage so
    the page can always render *something*.
    """
    heavy = _ar_setup_get_heavy_cached(marker_path, slogan_text, api_key=api_key)
    palette = heavy["palette"]
    # Work at preview resolution for every composition below so sliders
    # stay fluid.  Full-resolution renders only happen at publish time in
    # ``_stage_ar_experience``.
    front_base = heavy.get("front_base_preview") or heavy["front_base"]
    slogan_art = heavy.get("slogan_art_preview") or heavy["slogan_art"]
    edit_plan = heavy.get("edit_plan_preview") or heavy["edit_plan"]
    slogan_text_clean = (slogan_text or "").strip()

    # Last-value memo caches keyed by input signature — so wiggling a
    # slider back to a previous value returns instantly instead of
    # re-running LANCZOS resamples + alpha composites.
    memo = st.session_state.setdefault("_ar_preview_memo", {})

    front_sig = (
        id(front_base),
        id(slogan_art),
        id(edit_plan),
        (
            front_placement.scale_pct,
            front_placement.offset_x_pct,
            front_placement.offset_y_pct,
            front_placement.rotation_deg,
            front_placement.warp_style,
            front_placement.warp_amount,
            front_placement.text_spacing_pct,
            front_placement.line_spacing_pct,
        ),
        bool(slogan_text_clean),
    )
    cached_front = memo.get("front_with_slogan")
    if (
        cached_front is not None
        and cached_front[0] == front_sig
    ):
        front_with_slogan = cached_front[1]
    else:
        front_with_slogan = front_base
        if slogan_art is not None and slogan_text_clean and edit_plan is not None:
            try:
                front_with_slogan = compose_slogan_on_front(
                    front_base,
                    slogan_art,
                    edit_plan,
                    placement=front_placement,
                    movement_bounds=get_front_slogan_movement_box(front_base.size),
                )
            except Exception:
                front_with_slogan = front_base
        memo["front_with_slogan"] = (front_sig, front_with_slogan)

    # Including the product type in the cache signature lets the user
    # switch between Postcard / Sticker without us serving a stale badge
    # tagline ("POSTCARDS COME TO LIFE" vs "STICKERS COME TO LIFE").
    try:
        _qr_surface_key = _session_product_type()
    except Exception:
        _qr_surface_key = ""
    qr_sig = (
        id(front_with_slogan),
        bool(include_qr),
        id(qr_image) if qr_image is not None else None,
        qr_placement_mode,
        int(qr_badge_scale_pct),
        int(qr_qr_scale_pct),
        int(qr_nudge_x),
        int(qr_nudge_y),
        qr_bottom_text,
        _qr_surface_key,
        str(outer_ring_color),
    )
    cached_qr = memo.get("front_with_qr")
    if cached_qr is not None and cached_qr[0] == qr_sig:
        front_with_qr = cached_qr[1]
    else:
        front_with_qr = front_with_slogan
        if include_qr and qr_image is not None:
            # Swap the badge's curved tagline from "POSTCARDS COME TO LIFE"
            # to "STICKERS COME TO LIFE" when the active product is a
            # sticker so the printed QR badge matches what the user is
            # actually shipping.
            try:
                _surface_label_for_badge: str | None = (
                    "STICKERS" if is_sticker_product(_session_product_type()) else None
                )
            except Exception:
                _surface_label_for_badge = None
            try:
                front_with_qr, _placement = render_qr_integrated_front(
                    front_with_slogan,
                    qr_image,
                    palette,
                    placement_mode=qr_placement_mode,
                    badge_scale_pct=int(qr_badge_scale_pct),
                    qr_scale_pct=int(qr_qr_scale_pct),
                    position_offset_x_px=int(qr_nudge_x),
                    position_offset_y_px=int(qr_nudge_y),
                    bottom_text=qr_bottom_text,
                    surface_label=_surface_label_for_badge,
                    outer_ring_color=outer_ring_color,
                )
            except Exception:
                front_with_qr = front_with_slogan
        memo["front_with_qr"] = (qr_sig, front_with_qr)

    # Stickers have no back side — skip the back composition entirely so
    # the panel stays clean and the publish step doesn't write a
    # spurious finalized_back.tiff for a single-side product.
    back_with_slogan: Image.Image | None = None
    if not skip_back:
        back_sig = (
            id(slogan_art),
            location_name.strip(),
            int(max(1, serial_number)),
            tuple(str(c) for c in palette),
            slogan_text_clean,
            (
                back_placement.scale_pct,
                back_placement.offset_x_pct,
                back_placement.offset_y_pct,
                back_placement.rotation_deg,
                back_placement.warp_style,
                back_placement.warp_amount,
                back_placement.text_spacing_pct,
                back_placement.line_spacing_pct,
            ),
        )
        cached_back = memo.get("back_with_slogan")
        if cached_back is not None and cached_back[0] == back_sig:
            back_with_slogan = cached_back[1]
        else:
            try:
                back_config = PostcardBackConfig(
                    location_name=location_name.strip(),
                    slogan_text=slogan_text_clean,
                    serial_number=int(max(1, serial_number)),
                    border_colors=palette,
                )
                back_with_slogan = render_postcard_back_with_slogan_art(
                    back_config,
                    slogan_art=slogan_art if slogan_text_clean else None,
                    slogan_placement=back_placement if slogan_text_clean else None,
                )
            except Exception:
                back_with_slogan = Image.new(
                    "RGB", (BACK_TARGET_WIDTH_PX, BACK_TARGET_HEIGHT_PX), "#f6f3ec"
                )
            memo["back_with_slogan"] = (back_sig, back_with_slogan)

    return {
        "palette": palette,
        "front_base": front_base,
        "slogan_art": slogan_art,
        "front_with_slogan": front_with_slogan,
        "front_with_qr": front_with_qr,
        "back_with_slogan": back_with_slogan,
        "front_target_size_px": heavy.get("front_target_size_px"),
    }


def _ar_setup_marker_picker(current_product_type: str) -> tuple[Path | None, str | None]:
    """Compact inline marker picker for the Slogan section.

    Returns ``(marker_path, label)`` — both ``None`` until the user has
    selected or uploaded a valid image.
    """
    marker_options = _ar_list_marker_options(current_product_type)
    marker_path: Path | None = None
    marker_label: str | None = None

    mode_options = ["From design gallery", "Upload new"]
    if not marker_options:
        st.caption(
            f"No finished {current_product_type} designs found yet — upload one "
            "below or generate one in the Front artwork workspace first."
        )
        marker_mode = "Upload new"
        st.session_state["ar_marker_mode"] = marker_mode
    else:
        marker_mode = st.radio(
            "Marker source",
            mode_options,
            key="ar_marker_mode",
            horizontal=True,
            label_visibility="collapsed",
        )

    if marker_mode == "From design gallery" and marker_options:
        marker_labels = [_ar_marker_option_label(item) for item in marker_options]
        label_to_item = dict(zip(marker_labels, marker_options))
        selected_label = st.selectbox(
            f"Pick a {current_product_type.lower()} design",
            options=marker_labels,
            key="ar_marker_pick",
        )
        chosen = label_to_item.get(selected_label)
        if chosen:
            chosen_path = Path(chosen["image_path"])
            if chosen_path.exists():
                marker_path = chosen_path
                marker_label = chosen.get("filename") or chosen_path.name
            else:
                st.error("The selected design file no longer exists on disk.")
    else:
        if is_sticker_product(current_product_type):
            upload_help = (
                "The physical sticker the user will point their phone camera at. "
                "TIFF / PNG / JPG accepted — upload your final 4 x 5 in "
                "(1200 x 1500 px @ 300 DPI) print-ready file for the cleanest "
                "finalized output."
            )
        else:
            upload_help = (
                "The physical postcard the user will point their phone camera at. "
                "TIFFs are accepted — upload your final 4.7 x 6.25 in (1410 x 1875 px) "
                "print-ready TIFF for the cleanest finalized output."
            )
        upload = st.file_uploader(
            "Marker image (TIFF, PNG, or JPG)",
            type=["tif", "tiff", "png", "jpg", "jpeg", "webp"],
            key="ar_marker_upload",
            help=upload_help,
        )
        if upload is not None:
            tmp_dir = eightwall_publish.AR_OUTPUTS_DIR / "_staging"
            tmp_dir.mkdir(parents=True, exist_ok=True)
            marker_path = _ar_upload_to_disk(
                upload, tmp_dir / f"marker_{upload.name}"
            )
            marker_label = upload.name

    return marker_path, marker_label


def _ar_step_header(step_num: str, title: str, body: str) -> None:
    """Compact step banner used by the two-step AR setup layout."""
    st.markdown(
        f"""
        <div class="pt-section-heading" style="margin-bottom:6px;">
            <div class="pt-section-kicker">Step {escape(step_num)}</div>
            <div class="pt-section-title" style="font-size:19px; margin-bottom:2px;">{escape(title)}</div>
            <div class="pt-section-body" style="font-size:13px; color: var(--text-1);">{escape(body)}</div>
        </div>
        """,
        unsafe_allow_html=True,
    )


def _ar_step_placeholder(message: str) -> None:
    """Dashed placeholder card used inside a step when input is missing."""
    st.markdown(
        f"""
        <div role="note" aria-label="Setup hint" style="
            border: 1px dashed rgba(165,243,252,0.26);
            background: linear-gradient(180deg,
                rgba(165,243,252,0.045) 0%,
                rgba(165,243,252,0.015) 100%);
            border-radius: 14px;
            padding: 40px 22px;
            text-align: center;
            color: var(--text-1);
            font-size: 13px;
            line-height: 1.55;
            letter-spacing: 0.01em;
        ">
            {escape(message)}
        </div>
        """,
        unsafe_allow_html=True,
    )


def _ar_subsection_label(text: str, *, first: bool = False) -> None:
    """Consistent gold micro-label used to head groups of inputs inside a step column."""
    mt = 2 if first else 14
    st.markdown(
        f'<div style="margin:{mt}px 0 4px 0; font-family: var(--font-sans); '
        f'font-size: 10.5px; font-weight: 600; letter-spacing: 0.1em; '
        f'text-transform: uppercase; color: var(--cool);">'
        f'{escape(text)}</div>',
        unsafe_allow_html=True,
    )


def _reset_slogan_offsets(prefix: str) -> None:
    # Zero X/Y so the slogan snaps to its default geometric center within the
    # movement box. Scale and rotation are left alone on purpose.
    st.session_state[f"ar_finalize_{prefix}_slogan_offset_x"] = 0
    st.session_state[f"ar_finalize_{prefix}_slogan_offset_y"] = 0


def _ar_status_chip(level: str, text: str) -> None:
    """Single-line status chip.  `level` ∈ {ok, warn, muted}."""
    border = {
        "ok":    "rgba(103,232,249,0.42)",
        "warn":  "rgba(165,243,252,0.55)",
        "muted": "rgba(248,250,252,0.16)",
    }.get(level, "rgba(248,250,252,0.16)")
    fg = {
        "ok":    "var(--hot)",
        "warn":  "var(--cool)",
        "muted": "var(--text-2)",
    }.get(level, "var(--text-2)")
    st.markdown(
        f'<div role="status" style="display:inline-flex; align-items:center; gap:6px; '
        f'padding:4px 10px; border-radius: 999px; '
        f'border: 1px solid {border}; color: {fg}; '
        f'background: rgba(11,16,32,0.45); '
        f'font-family: SFMono-Regular, Menlo, monospace; '
        f'font-size: 11.5px; letter-spacing: 0.01em; margin: 4px 0 10px 0;">'
        f'<span aria-hidden="true" style="width:6px; height:6px; border-radius:50%; '
        f'background:{fg}; box-shadow:0 0 6px {border};"></span>'
        f'{escape(text)}</div>',
        unsafe_allow_html=True,
    )


def _ar_ships_card(rows: list[tuple[str, str]]) -> None:
    """Dense key/value summary card used by Step 2 right column.

    Values may contain pre-escaped HTML (e.g. ``<code>…</code>``) — keys are
    escaped automatically.  Rows render with a thin separator between them
    and a subtle gold border around the whole card to match the palette.
    """
    body_parts: list[str] = []
    for i, (key, value) in enumerate(rows):
        border_top = (
            "border-top: 1px solid rgba(248,250,252,0.07);" if i > 0 else ""
        )
        body_parts.append(
            '<div style="display:flex; justify-content:space-between; '
            'align-items:baseline; gap:12px; padding:6px 0; '
            f'{border_top}">'
            '<span style="color: var(--text-2); font-size:10.5px; font-weight:600; '
            'letter-spacing:0.09em; text-transform: uppercase;">'
            f'{escape(key)}</span>'
            '<span style="color: var(--text-0); font-family: SFMono-Regular, Menlo, monospace; '
            f'font-size:12px; text-align:right; word-break:break-word;">{value}</span>'
            '</div>'
        )
    st.markdown(
        '<div aria-label="What ships on publish" style="border: 1px solid rgba(103,232,249,0.24); '
        'background: linear-gradient(180deg, rgba(103,232,249,0.06) 0%, '
        'rgba(11,16,32,0.55) 100%); '
        'border-radius: 12px; padding: 8px 14px 6px; '
        'margin: 2px 0 12px 0;">'
        + "".join(body_parts)
        + '</div>',
        unsafe_allow_html=True,
    )


def render_ar_setup_page(api_key: str) -> None:
    """Two-step AR setup page.

    Step 1 — Finalize design: slogan + QR + (for postcards) postcard back
    all in one block, with the finalized front (and back, for postcards)
    previewed in the middle column.

    Step 2 — AR setup: 3D plane editor + chroma + publish flow.

    Works for **postcards and stickers**.  Stickers reuse the exact same
    slogan colour pickers, QR-code-on-front workflow, 3D plane editor,
    chroma key, and Cloudflare publish path — the only differences are
    cosmetic copy and the postcard back (which stickers skip entirely
    since stickers are one-sided).
    """
    current_product_type = _session_product_type()
    is_sticker = is_sticker_product(current_product_type)
    surface_label = "sticker" if is_sticker else "postcard"
    SurfaceLabel = "Sticker" if is_sticker else "Postcard"

    render_section_heading(
        "Workspace",
        "AR setup",
        f"Finalize your {surface_label}, then place the AR animation — two steps.",
    )
    render_status_message()

    # Slogan idea generator pushes its picks into ``ar_finalize_slogan`` via
    # the pending-update channel. Drain that pending value into the actual
    # widget key BEFORE the text_area is rendered, otherwise the user's
    # click would only show up after the next interaction.
    apply_pending_field_update("ar_finalize_slogan")

    last_pt = st.session_state.get("_ar_last_product_type")
    if last_pt is not None and last_pt != current_product_type:
        st.session_state.pop("ar_marker_pick", None)
    st.session_state["_ar_last_product_type"] = current_product_type

    # ═══════════════════════ STEP 1 · FINALIZE DESIGN ════════════════════════
    #
    # Left column  — design picker + slogan copy + QR toggle (+ placement ctl)
    # Middle       — live finalized front (slogan + QR) + finalized back
    # Right        — slogan placement sliders (front / back) + QR nudge sliders
    #
    # Every widget below reuses the existing `ar_finalize_*` session state so
    # swapping layouts doesn't reset the user's tuning.
    with st.container(border=True):
        step1_body = (
            f"Pick the {surface_label}, type the slogan, decide on the QR — "
            "front & back update live."
            if not is_sticker
            else (
                f"Pick the {surface_label}, optionally type a slogan, decide on "
                "the QR — the finalized design updates live."
            )
        )
        _ar_step_header(
            "01",
            "Finalize design",
            step1_body,
        )

        step1_cols = st.columns([1, 2, 1], gap="large")

        # ── LEFT: setup form ──────────────────────────────────────────────
        with step1_cols[0]:
            if is_3d_product(current_product_type):
                # For 3D toys there is no postcard / sticker marker library —
                # the rendered STL itself becomes the AR marker that downstream
                # publish, chroma-keying, and plane-editor code expect.  Skip
                # the standard marker picker entirely.
                _ar_subsection_label("3D model", first=True)
                ar_stl_upload = st.file_uploader(
                    "Upload 3D model (.stl / .3mf / .obj)",
                    type=sorted(ext.lstrip(".") for ext in SUPPORTED_MESH_EXTENSIONS),
                    key="ar_finalize_3d_model_upload",
                    help="Upload the same 3D model file you sent to the printer. We render it onto the chroma stage, then position the animation video over it in the AR plane editor below.",
                )
                _ar_stl_az = st.slider(
                    "Model view — rotation",
                    min_value=-180,
                    max_value=180,
                    value=int(st.session_state.get("ar_finalize_3d_model_azimuth", 30)),
                    key="ar_finalize_3d_model_azimuth",
                )
                _ar_stl_el = st.slider(
                    "Model view — tilt",
                    min_value=-45,
                    max_value=75,
                    value=int(st.session_state.get("ar_finalize_3d_model_elevation", 18)),
                    key="ar_finalize_3d_model_elevation",
                )

                marker_path = None
                marker_label = None
                if ar_stl_upload is not None:
                    try:
                        from PIL import ImageColor as _ARImageColor
                        _ar_bg_hex = st.session_state.get("ar_overlay_chroma_override") or "#00C800"
                        _ar_bg_rgb = _ARImageColor.getrgb(_ar_bg_hex)
                        if hasattr(ar_stl_upload, "seek"):
                            try:
                                ar_stl_upload.seek(0)
                            except Exception:
                                pass
                        with cool_loading("Rendering 3D reference…", kind="render"):
                            _ar_stl_render = render_mesh_to_pil(
                                ar_stl_upload,
                                file_type=Path(ar_stl_upload.name).suffix.lstrip(".").lower(),
                                background_rgb=_ar_bg_rgb,
                                elevation_deg=float(_ar_stl_el),
                                azimuth_deg=float(_ar_stl_az),
                            )
                        # Persist the render to disk so downstream AR setup
                        # code (which expects a marker path on the filesystem)
                        # can consume it just like a postcard or sticker.
                        THREE_D_OUTPUTS_DIR.mkdir(parents=True, exist_ok=True)
                        _stl_stem = sanitize_filename_base(Path(ar_stl_upload.name).stem)
                        _marker_dest = THREE_D_OUTPUTS_DIR / f"{_stl_stem}_marker.png"
                        _ar_stl_render.save(_marker_dest, format="PNG")
                        marker_path = _marker_dest
                        marker_label = Path(ar_stl_upload.name).stem
                        st.session_state["ar_finalize_3d_model_render"] = _ar_stl_render
                        st.session_state["ar_finalize_3d_model_name"] = ar_stl_upload.name
                        st.session_state["ar_finalize_3d_marker_path"] = str(_marker_dest)
                        st.image(
                            _ar_stl_render,
                            caption=f"3D reference — {ar_stl_upload.name}",
                            width="stretch",
                        )
                    except Exception as exc:
                        st.session_state.pop("ar_finalize_3d_model_render", None)
                        st.session_state.pop("ar_finalize_3d_model_name", None)
                        st.session_state.pop("ar_finalize_3d_marker_path", None)
                        st.error(f"Could not render 3D model: {exc}")
                else:
                    _cached_marker = st.session_state.get("ar_finalize_3d_marker_path")
                    _cached_render = st.session_state.get("ar_finalize_3d_model_render")
                    if _cached_marker and Path(_cached_marker).exists() and _cached_render is not None:
                        marker_path = Path(_cached_marker)
                        marker_label = st.session_state.get("ar_finalize_3d_model_name", "3D model")
                        st.image(
                            _cached_render,
                            caption=f"3D reference — {marker_label}",
                            width="stretch",
                        )
                    else:
                        st.caption("Upload a 3D model to render it on the chroma stage.  The render becomes the AR marker and the visual reference for positioning the video.")
            else:
                _ar_subsection_label("Design", first=True)
                marker_path, marker_label = _ar_setup_marker_picker(current_product_type)

                # Sticker-only background removal toggle.  Mirrors the same
                # ``remove_sticker_background`` (rembg) pipeline used by the
                # sticker animation tab so the AR marker is always just the
                # sticker silhouette — no rectangular postcard-style backdrop.
                # Cached by content hash so flipping a slider doesn't re-run
                # rembg on every rerun.
                if is_sticker and marker_path is not None:
                    st.toggle(
                        "Remove background",
                        key="ar_sticker_remove_bg",
                        value=bool(st.session_state.get("ar_sticker_remove_bg", True)),
                        help=(
                            "Strip any white / solid background so only the sticker "
                            "shape is used as the AR marker and baked into the print "
                            "exports. Recommended for stickers with non-transparent "
                            "source files."
                        ),
                    )
                    if st.session_state.get("ar_sticker_remove_bg", True):
                        try:
                            marker_path = _ar_apply_sticker_bg_removal(marker_path)
                        except Exception as bg_exc:
                            st.warning(
                                "Background removal failed for this sticker — "
                                f"using the original image. Details: {bg_exc}"
                            )

        if marker_path is None and not is_3d_product(current_product_type):
            with step1_cols[1]:
                middle_placeholder_copy = (
                    f"Pick a {surface_label} on the left — the finalized front "
                    "and back will render here side-by-side as a matched pair."
                    if not is_sticker
                    else (
                        f"Pick a {surface_label} on the left — the finalized "
                        "design will render here."
                    )
                )
                _ar_step_placeholder(middle_placeholder_copy)
            with step1_cols[2]:
                _ar_step_placeholder(
                    "Slogan and QR placement sliders unlock once a design is selected."
                )
            return

        # For 3D-toy world tracking, skip the rest of Step 1 (slogan / QR
        # placement / postcard back) entirely — none of it applies to a
        # markerless WebAR scene.  Render a minimal preview of the
        # animated GLB in the middle column instead so the user can
        # confirm it's the right toy before publishing in Step 2.
        if is_3d_product(current_product_type):
            with step1_cols[1]:
                _glb_path_str = st.session_state.get("video_3d_last_glb")
                if _glb_path_str and Path(_glb_path_str).exists():
                    try:
                        import base64 as _b64
                        import streamlit.components.v1 as _components
                        _glb_bytes = Path(_glb_path_str).read_bytes()
                        if len(_glb_bytes) <= 12 * 1024 * 1024:
                            _glb_b64 = _b64.b64encode(_glb_bytes).decode("ascii")
                            _components.html(
                                "<script src=\"https://aframe.io/releases/1.5.0/aframe.min.js\"></script>"
                                "<a-scene embedded vr-mode-ui=\"enabled: false\" "
                                "renderer=\"colorManagement: true; physicallyCorrectLights: true; antialias: true\" "
                                "style=\"height: 360px; width: 100%; background: #0f1216;\">"
                                "<a-entity light=\"type: ambient; color: #ffffff; intensity: 0.7\"></a-entity>"
                                "<a-entity light=\"type: directional; color: #ffffff; intensity: 0.9\" position=\"1 1.5 1\"></a-entity>"
                                "<a-entity position=\"0 -0.4 -2.2\">"
                                f"<a-entity gltf-model=\"url(data:model/gltf-binary;base64,{_glb_b64})\" "
                                "animation-mixer=\"clip: *; loop: repeat\"></a-entity>"
                                "</a-entity>"
                                "<a-camera position=\"0 0 0\" look-controls=\"enabled: false\" wasd-controls=\"enabled: false\"></a-camera>"
                                "</a-scene>",
                                height=380,
                            )
                            st.caption(
                                f"Preview of `{Path(_glb_path_str).name}` — "
                                "the user will see the toy at this scale in real-world AR after they tap to place it."
                            )
                        else:
                            st.caption(
                                f"GLB is {len(_glb_bytes) // 1024 // 1024} MB — preview skipped. "
                                "Publish + scan to verify."
                            )
                    except Exception as exc:
                        st.caption(f"(Preview unavailable: {exc})")
                else:
                    st.info(
                        "No animated GLB loaded yet.  Go to **Studio → 3D** and upload one "
                        "(from Mesh2Motion or Mixamo), then come back here."
                    )
            with step1_cols[2]:
                _ar_step_placeholder(
                    "3D toys ship as markerless world-tracking WebAR — no slogan, no QR "
                    "placement, no postcard back.  Jump to **Step 2** to set the toy's "
                    "world-space scale and publish."
                )
            # 3D publish branch in Step 2 doesn't consume marker_path, so
            # leaving it None is fine — but downstream slogan / QR widgets
            # do consume product-type-specific paths.  Subsequent sections
            # check is_3d_product() and bail where appropriate.
            marker_path = None
            marker_label = None

        with step1_cols[0]:
            _ar_subsection_label("Slogan")
            slogan_help_text = (
                "Baked onto both the finalized front and the finalized back."
                if not is_sticker
                else (
                    "Optional. Baked onto the sticker — leave blank to publish "
                    "the sticker without a slogan."
                )
            )
            st.text_area(
                "Slogan text",
                key="ar_finalize_slogan",
                height=90,
                placeholder=(
                    "e.g. Save the Turtles"
                    if not is_sticker
                    else "Optional — e.g. Save the Turtles"
                ),
                help=slogan_help_text,
            )

            # AI Slogan Idea Generator — looks at the picked postcard and
            # brainstorms 6 souvenir-ready slogans in one click.  Renders
            # collapsed by default so the slogan section stays compact;
            # source_id is the marker path so swapping postcards naturally
            # invalidates stale ideas.
            try:
                _slogan_idea_postcard_img: Image.Image | None = None
                try:
                    _slogan_idea_postcard_img = load_processed_front_base_preview(
                        marker_path
                    )
                except Exception:
                    try:
                        with Image.open(marker_path) as _im:
                            _slogan_idea_postcard_img = _im.convert("RGB").copy()
                    except Exception:
                        _slogan_idea_postcard_img = None
                render_slogan_idea_generator(
                    api_key,
                    _slogan_idea_postcard_img,
                    target_field_key="ar_finalize_slogan",
                    source_id=str(marker_path) if marker_path else "",
                )
            except Exception as _slogan_idea_exc:
                st.caption(
                    f"Slogan idea generator unavailable: {_slogan_idea_exc}"
                )

            ar_slogan_opt_cols = st.columns(2, gap="small")
            ar_slogan_opt_cols[0].selectbox(
                "Slogan layout",
                options=SLOGAN_LAYOUT_OPTIONS,
                key="ar_finalize_slogan_layout_mode",
                help=(
                    "How the AI should break the line(s). Single line fits a wide "
                    "title band; multi-line suits longer phrases."
                ),
            )
            ar_slogan_opt_cols[1].selectbox(
                "Letter spacing",
                options=SLOGAN_LETTER_SPACING_OPTIONS,
                key="ar_finalize_slogan_letter_spacing",
            )

            # Slogan color pickers — auto-seeded from the design palette on
            # first load or when the design changes. Works the same way for
            # postcards and stickers; user can override any of the 3 colors.
            _ar_palette_src = str(marker_path) if marker_path else ""
            if st.session_state.get("_ar_slogan_color_palette_source") != _ar_palette_src and _ar_palette_src:
                try:
                    _ar_auto_colors = extract_primary_colors_from_design(marker_path)
                except Exception:
                    _ar_auto_colors = ("#1F3A5F", "#E8C547", "#F6F3EC")
                st.session_state["_ar_slogan_color_palette_source"] = _ar_palette_src
                st.session_state["ar_slogan_color_1"] = _ar_auto_colors[0]
                st.session_state["ar_slogan_color_2"] = _ar_auto_colors[1]
                st.session_state["ar_slogan_color_3"] = _ar_auto_colors[2]
            st.caption(
                f"Slogan colors — auto-matched from the {surface_label}. "
                "Change any picker then regenerate."
            )
            _ar_cpick_cols = st.columns([1, 1, 1, 0.65], gap="small")
            _ar_cpick_cols[0].color_picker("Color 1", key="ar_slogan_color_1")
            _ar_cpick_cols[1].color_picker("Color 2", key="ar_slogan_color_2")
            _ar_cpick_cols[2].color_picker("Color 3", key="ar_slogan_color_3")
            if _ar_cpick_cols[3].button(
                "Reset",
                key="ar_reset_slogan_colors",
                help=f"Reset to auto-detected {surface_label} colors",
                use_container_width=True,
            ):
                try:
                    _ar_auto_colors = extract_primary_colors_from_design(marker_path)
                except Exception:
                    _ar_auto_colors = ("#1F3A5F", "#E8C547", "#F6F3EC")
                st.session_state["ar_slogan_color_1"] = _ar_auto_colors[0]
                st.session_state["ar_slogan_color_2"] = _ar_auto_colors[1]
                st.session_state["ar_slogan_color_3"] = _ar_auto_colors[2]
                st.rerun()

            # ── Sticker-only: outer die-cut ring colour ─────────────
            # Lives between the 3 palette pickers and the publish line
            # picker because that's where the 4th colour belongs
            # narratively: the three palette colours go INSIDE the
            # badge (QR holder ring, "STICKERS COME TO LIFE" band,
            # "SCAN & WATCH" band); this fourth choice sets the die-cut
            # bleed ring that wraps the entire badge silhouette.
            if is_sticker:
                st.markdown("**Outer ring colour**")
                st.radio(
                    "Die-cut ring colour",
                    options=("Black", "White"),
                    key="qr_outer_ring_color_label",
                    horizontal=True,
                    label_visibility="collapsed",
                    help=(
                        "Colour of the thin die-cut ring around the "
                        "entire badge. Use White for stickers placed "
                        "on dark backgrounds where a black ring would "
                        "clash."
                    ),
                )

            # Postcards have a back-of-card postmark + serial number;
            # stickers don't.  Skip those inputs entirely for stickers so
            # the panel stays clean.
            if not is_sticker:
                st.text_input(
                    "Location (name drop)",
                    key="ar_finalize_location",
                    placeholder="City, state, or country",
                    help="Shown as the postmark on the back.",
                )
                st.number_input(
                    "Postcard serial #",
                    min_value=1,
                    step=1,
                    value=int(st.session_state.get("ar_finalize_serial", 1) or 1),
                    key="ar_finalize_serial",
                    help="Shown on the postcard back (e.g. PC024).",
                )

            # ── Line picker — which Cloudflare project + subdomain this
            #    publish lands in.  Each line is an isolated AR gallery.
            _ar_subsection_label("Line")
            _line_options = list(eightwall_publish.LINES.keys())
            _line_labels = {
                k: f"{cfg['label']}  ·  {cfg['subdomain']}"
                for k, cfg in eightwall_publish.LINES.items()
            }
            _current_product = st.session_state.get("product_type", "Postcard")
            _default_line = eightwall_publish.default_line_for_product(_current_product)
            # Initialise once if missing or if product type changed away from current line's products
            if "ar_publish_line" not in st.session_state:
                st.session_state["ar_publish_line"] = _default_line
            st.selectbox(
                "Publish to",
                options=_line_options,
                format_func=lambda k: _line_labels.get(k, k),
                key="ar_publish_line",
                help=(
                    "Each line is an isolated Cloudflare Pages project + its own "
                    "subdomain.  Postcards → postcards.vizualizeronline.com.  "
                    "Sea Life / Mountain Life stickers → their own subdomains.  "
                    "Timberwolf (Alaska custom client work) → timberwolf.vizualizeronline.com."
                ),
            )

            _ar_subsection_label("QR code")
            qr_toggle_label = (
                "Bake shared AR QR on the front"
                if not is_sticker
                else "Bake shared AR QR on the sticker"
            )
            st.toggle(
                qr_toggle_label,
                key="ar_finalize_include_qr",
                value=bool(st.session_state.get("ar_finalize_include_qr", True)),
                help=(
                    "Same QR code used for postcards — scans to the same gallery "
                    "URL so one phone shot pulls up the right AR experience."
                ),
            )
            if st.session_state.get("ar_finalize_include_qr", True):
                st.selectbox(
                    "Placement",
                    options=QR_PLACEMENT_OPTIONS,
                    key="ar_finalize_qr_placement",
                    help=(
                        "`Auto dead-space` scores nine regions for contrast and picks "
                        "the calmest spot; any fixed position overrides it."
                    ),
                )
                st.text_input(
                    "Badge bottom text",
                    key="ar_finalize_qr_bottom_text",
                    value=str(
                        st.session_state.get("ar_finalize_qr_bottom_text", "Scan to watch")
                    ),
                )
                public_url = _ar_gallery_qr_target_url()
                if not public_url:
                    st.caption(
                        "The shared gallery QR isn't deployed yet — it will activate "
                        "after you deploy in Step 2."
                    )

        # ── Compute previews once so both the middle previews and the
        #    right-column readouts see the same snapshot. ──
        qr_image_cached: Image.Image | None = None
        include_qr = bool(st.session_state.get("ar_finalize_include_qr", True))
        if include_qr:
            qr_image_cached = get_ar_gallery_qr_image()
        previews = _ar_setup_compute_previews(
            marker_path=marker_path,
            slogan_text=str(st.session_state.get("ar_finalize_slogan", "")),
            location_name=str(st.session_state.get("ar_finalize_location", "")),
            serial_number=int(st.session_state.get("ar_finalize_serial", 1) or 1),
            include_qr=include_qr and qr_image_cached is not None,
            qr_image=qr_image_cached,
            skip_back=is_sticker,
            qr_placement_mode=str(
                st.session_state.get("ar_finalize_qr_placement", QR_PLACEMENT_AUTO)
            ),
            qr_badge_scale_pct=int(
                st.session_state.get("ar_finalize_qr_badge_scale", QR_BADGE_FIXED_SCALE_PCT)
            ),
            qr_qr_scale_pct=int(
                st.session_state.get("ar_finalize_qr_qr_scale", QR_CODE_FIXED_SCALE_PCT)
            ),
            qr_nudge_x=int(st.session_state.get("ar_finalize_qr_nudge_x", 0)),
            qr_nudge_y=int(st.session_state.get("ar_finalize_qr_nudge_y", 0)),
            qr_bottom_text=str(
                st.session_state.get("ar_finalize_qr_bottom_text", "Scan to watch")
            ),
            front_placement=SloganPlacementSettings(
                scale_pct=int(st.session_state.get("ar_finalize_front_slogan_scale", 78)),
                offset_x_pct=int(st.session_state.get("ar_finalize_front_slogan_offset_x", 0)),
                offset_y_pct=int(st.session_state.get("ar_finalize_front_slogan_offset_y", 0)),
                rotation_deg=float(st.session_state.get("ar_finalize_front_slogan_rot", 0.0)),
            ),
            back_placement=SloganPlacementSettings(
                scale_pct=int(st.session_state.get("ar_finalize_back_slogan_scale", 78)),
                offset_x_pct=int(st.session_state.get("ar_finalize_back_slogan_offset_x", 0)),
                offset_y_pct=int(st.session_state.get("ar_finalize_back_slogan_offset_y", 0)),
                rotation_deg=float(st.session_state.get("ar_finalize_back_slogan_rot", 0.0)),
            ),
            api_key=api_key,
            outer_ring_color=_session_qr_outer_ring_color(),
        )
        st.session_state["_ar_setup_previews"] = previews
        st.session_state["_ar_setup_marker_path"] = str(marker_path)
        st.session_state["_ar_setup_marker_label"] = marker_label or ""

        # ── MIDDLE: finalized front + back previews ───────────────────────
        slogan_text_for_ai = str(st.session_state.get("ar_finalize_slogan", "")).strip()
        heavy_snapshot = st.session_state.get("_ar_setup_heavy_cache", {}).get(
            "value", {}
        )
        slogan_source = heavy_snapshot.get("slogan_source", "none")
        slogan_err = heavy_snapshot.get("slogan_error")

        with step1_cols[1]:
            pair_section_label = (
                f"{SurfaceLabel} pair" if not is_sticker else f"{SurfaceLabel} design"
            )
            _ar_subsection_label(pair_section_label, first=True)

            front_image = (
                previews.get("front_with_qr")
                if include_qr and previews.get("front_with_qr") is not None
                else previews.get("front_with_slogan")
            )
            front_note = (
                "slogan + QR baked"
                if include_qr and previews.get("front_with_qr") is not None
                else ("slogan baked" if slogan_text_for_ai else "design ready")
            )

            # Shared caption bar tying the two previews together as one pair
            # (or one card for stickers).  Drops the back-side reference when
            # the surface has no back.
            pair_summary_parts = [
                f"<span style=\"color:var(--text-0);\">{escape(marker_label or Path(str(marker_path)).stem)}</span>",
                f"<span style=\"color:var(--text-2);\">· {escape(SurfaceLabel.lower())} {escape(front_note)}</span>",
            ]
            if not is_sticker:
                pair_summary_parts.append(
                    "<span style=\"color:var(--text-2);\">· back slogan baked</span>"
                )
            pair_caption_aria = (
                f"{SurfaceLabel} pair caption" if not is_sticker
                else f"{SurfaceLabel} caption"
            )
            st.markdown(
                f'<div aria-label="{pair_caption_aria}" style="'
                'display:flex; justify-content:space-between; align-items:center; '
                'gap:12px; padding:6px 12px; margin-bottom:8px; '
                'border: 1px solid rgba(103,232,249,0.20); '
                'background: linear-gradient(180deg, rgba(103,232,249,0.05), rgba(11,16,32,0.40)); '
                'border-radius: 10px; '
                'font-family: SFMono-Regular, Menlo, monospace; font-size:11.5px; '
                'letter-spacing:0.01em; color: var(--text-1);">'
                f'<span>{" ".join(pair_summary_parts)}</span>'
                '<span style="color: var(--text-2); font-size: 10.5px; letter-spacing:0.08em; '
                'text-transform: uppercase;">Live</span>'
                '</div>',
                unsafe_allow_html=True,
            )

            if slogan_source == "ai":
                _ar_status_chip("ok", "AI slogan artwork ready")
            elif slogan_source == "procedural" and slogan_text_for_ai:
                if slogan_err:
                    st.error(
                        f"Slogan AI generation failed — procedural fallback in use.  "
                        f"Details: {slogan_err}"
                    )
                elif not api_key:
                    _ar_status_chip(
                        "warn",
                        "Procedural fallback · add OPENAI_API_KEY for AI lettering",
                    )
                else:
                    _ar_status_chip("warn", "Slogan art regenerates on next refresh")
            elif not slogan_text_for_ai:
                empty_slogan_msg = (
                    "Type a slogan to bake it onto the pair"
                    if not is_sticker
                    else (
                        "Type a slogan to bake it onto the sticker, or leave "
                        "blank to publish without one"
                    )
                )
                _ar_status_chip("muted", empty_slogan_msg)

            if is_sticker:
                # Single-side surface: show the finalized front centred and
                # full-width — no second column needed.
                if front_image is not None:
                    st.image(
                        front_image,
                        caption=f"{SurfaceLabel} · {front_note}",
                        width="stretch",
                    )
                else:
                    _ar_step_placeholder(f"{SurfaceLabel} preview unavailable.")
            else:
                pair_cols = st.columns(2, gap="small")
                if front_image is not None:
                    pair_cols[0].image(
                        front_image,
                        caption=f"Front · {front_note}",
                        width="stretch",
                    )
                else:
                    with pair_cols[0]:
                        _ar_step_placeholder("Front preview unavailable.")
                if previews.get("back_with_slogan") is not None:
                    pair_cols[1].image(
                        previews["back_with_slogan"],
                        caption="Back · slogan baked",
                        width="stretch",
                    )
                else:
                    with pair_cols[1]:
                        _ar_step_placeholder("Back preview unavailable.")

            st.markdown(
                '<div style="height:1px; background: linear-gradient(90deg, '
                'transparent 0%, rgba(103,232,249,0.25) 50%, transparent 100%); '
                'margin: 10px 0 10px 0;"></div>',
                unsafe_allow_html=True,
            )

            regen_disabled = (
                not slogan_text_for_ai
                or not api_key
                or marker_path is None
                or slogan_source != "ai"
            )
            if st.button(
                "🔄 Regenerate slogan (new variant)",
                key="ar_regen_ai_slogan_btn",
                disabled=regen_disabled,
                width="stretch",
                help=(
                    "Deletes the cached slogan art for this exact slogan and "
                    "generates a fresh variant from OpenAI."
                ),
            ):
                try:
                    sig = _ar_slogan_signature(
                        marker_path,
                        slogan_text_for_ai,
                        previews["palette"],
                        str(
                            st.session_state.get(
                                "ar_finalize_slogan_layout_mode", "Auto"
                            )
                            or "Auto"
                        ),
                        str(
                            st.session_state.get(
                                "ar_finalize_slogan_letter_spacing", "Regular"
                            )
                            or "Regular"
                        ),
                    )
                    cache_file = _ar_slogan_cache_file(sig)
                    if cache_file.exists():
                        cache_file.unlink()
                    st.session_state["_ar_slogan_cache_bust"] = (
                        int(st.session_state.get("_ar_slogan_cache_bust", 0)) + 1
                    )
                    st.rerun()
                except Exception as exc:
                    st.error(f"Couldn't regenerate slogan: {exc}")

        # ── RIGHT: placement sliders ──────────────────────────────────────
        # Slider ranges are deliberately wide.  `compose_slogan_on_front`
        # and `_draw_slogan` both paste via ``alpha_composite_unbounded``,
        # which safely clips off-canvas positions instead of erroring, so
        # the user can push the slogan as far as they want without the UI
        # artificially capping motion.  Scale is a linear multiplier with
        # no hard upper bound; rotation uses ``expand=True``.
        with step1_cols[2]:
            _ar_subsection_label("Front slogan", first=True)
            st.slider(
                "Front scale %",
                min_value=1,
                max_value=400,
                step=1,
                value=int(st.session_state.get("ar_finalize_front_slogan_scale", 78)),
                key="ar_finalize_front_slogan_scale",
            )
            st.slider(
                "Front offset X %",
                min_value=-300,
                max_value=300,
                step=1,
                value=int(st.session_state.get("ar_finalize_front_slogan_offset_x", 0)),
                key="ar_finalize_front_slogan_offset_x",
            )
            st.slider(
                "Front offset Y %",
                min_value=-300,
                max_value=300,
                step=1,
                value=int(st.session_state.get("ar_finalize_front_slogan_offset_y", 0)),
                key="ar_finalize_front_slogan_offset_y",
            )
            st.button(
                "🎯 Center slogan",
                key="ar_finalize_front_slogan_center_btn",
                on_click=_reset_slogan_offsets,
                args=("front",),
                help="Snap the front slogan back to its default geometric center (X = 0, Y = 0). Scale and rotation are unchanged.",
                width="stretch",
            )
            st.slider(
                "Front rotation °",
                min_value=-180.0,
                max_value=180.0,
                step=0.5,
                value=float(st.session_state.get("ar_finalize_front_slogan_rot", 0.0)),
                key="ar_finalize_front_slogan_rot",
            )

            # Stickers don't have a back side, so the back-slogan placement
            # sliders are hidden for the sticker workspace.
            if not is_sticker:
                _ar_subsection_label("Back slogan")
                st.slider(
                    "Back scale %",
                    min_value=1,
                    max_value=400,
                    step=1,
                    value=int(st.session_state.get("ar_finalize_back_slogan_scale", 78)),
                    key="ar_finalize_back_slogan_scale",
                )
                st.slider(
                    "Back offset X %",
                    min_value=-300,
                    max_value=300,
                    step=1,
                    value=int(st.session_state.get("ar_finalize_back_slogan_offset_x", 0)),
                    key="ar_finalize_back_slogan_offset_x",
                )
                st.slider(
                    "Back offset Y %",
                    min_value=-300,
                    max_value=300,
                    step=1,
                    value=int(st.session_state.get("ar_finalize_back_slogan_offset_y", 0)),
                    key="ar_finalize_back_slogan_offset_y",
                )
                st.button(
                    "🎯 Center slogan",
                    key="ar_finalize_back_slogan_center_btn",
                    on_click=_reset_slogan_offsets,
                    args=("back",),
                    help="Snap the back slogan back to its default geometric center (X = 0, Y = 0). Scale and rotation are unchanged.",
                    width="stretch",
                )
                st.slider(
                    "Back rotation °",
                    min_value=-180.0,
                    max_value=180.0,
                    step=0.5,
                    value=float(st.session_state.get("ar_finalize_back_slogan_rot", 0.0)),
                    key="ar_finalize_back_slogan_rot",
                )

            if include_qr:
                _ar_subsection_label("QR position")
                # QR scale and nudge ranges are wide on purpose — the badge
                # compositor at ``qr_integration.render_qr_integrated_front``
                # uses a soft-clamped, off-canvas-safe paste so the user can
                # push the badge all the way to (or past) the postcard edge.
                st.slider(
                    "QR badge size %",
                    min_value=5,
                    max_value=200,
                    step=1,
                    value=int(st.session_state.get("ar_finalize_qr_badge_scale", QR_BADGE_FIXED_SCALE_PCT)),
                    key="ar_finalize_qr_badge_scale",
                )
                st.slider(
                    "QR inside badge %",
                    min_value=10,
                    max_value=400,
                    step=1,
                    value=int(st.session_state.get("ar_finalize_qr_qr_scale", QR_CODE_FIXED_SCALE_PCT)),
                    key="ar_finalize_qr_qr_scale",
                )
                st.slider(
                    "QR nudge X (px)",
                    min_value=-3000,
                    max_value=3000,
                    step=1,
                    value=int(st.session_state.get("ar_finalize_qr_nudge_x", 0)),
                    key="ar_finalize_qr_nudge_x",
                )
                st.slider(
                    "QR nudge Y (px)",
                    min_value=-3000,
                    max_value=3000,
                    step=1,
                    value=int(st.session_state.get("ar_finalize_qr_nudge_y", 0)),
                    key="ar_finalize_qr_nudge_y",
                )

            if not is_sticker:
                st.caption(
                    f"Back export: {BACK_TARGET_WIDTH_PX}×{BACK_TARGET_HEIGHT_PX} px · "
                    f"{BACK_TARGET_WIDTH_INCHES:.2f}×{BACK_TARGET_HEIGHT_INCHES:.2f} in · "
                    f"{BACK_TARGET_DPI} DPI"
                )

    # ══════════════════════════ STEP 2 · AR SETUP ═════════════════════════════
    #
    # Top strip — settings in two slim columns:
    #   · left  · animation picker + experience title + Cloudflare deploy toggle
    #   · right · chroma hex override + keyed status chip
    # Full-width 3D plane editor (with phone preview mode) spans left → right.
    # Bottom strip — "what ships" summary + Publish button.
    #
    # Publish persists the overlay transform into the gallery manifest and
    # saves the finalized front/back TIFFs alongside it — the Library modal
    # in the footer surfaces every published entry.
    with st.container(border=True):
        _ar_step_header(
            "02",
            "AR setup",
            "Align the animation on the 3D plane, then publish to vizualizeronline.com.",
        )

        step2_top_cols = st.columns([2, 1], gap="large")

        overlay_options = _ar_list_overlay_options()
        overlay_path_source: Path | None = None
        overlay_chroma_hex: str | None = None
        overlay_needs_keying = False
        title_val = ""
        slug_preview = ""
        deploy_enabled = False

        # ── TOP-LEFT: animation + experience + deploy ─────────────────────
        with step2_top_cols[0]:
            _ar_subsection_label("Animation", first=True)
            overlay_mode_options = ["From video library", "Upload new"]
            if not overlay_options:
                st.caption(
                    "No videos found yet — upload one below or render something "
                    "in the Video workspace first."
                )
                overlay_mode = "Upload new"
                st.session_state["ar_overlay_mode"] = overlay_mode
            else:
                overlay_mode = st.radio(
                    "Overlay source",
                    overlay_mode_options,
                    key="ar_overlay_mode",
                    horizontal=True,
                    label_visibility="collapsed",
                )

            if overlay_mode == "From video library" and overlay_options:
                overlay_labels = [_ar_overlay_option_label(entry) for entry in overlay_options]
                label_to_entry = dict(zip(overlay_labels, overlay_options))
                selected_overlay_label = st.selectbox(
                    "Pick an overlay video",
                    options=overlay_labels,
                    key="ar_overlay_pick",
                )
                chosen = label_to_entry.get(selected_overlay_label)
                if chosen:
                    chosen_path = Path(chosen["path"])
                    if chosen_path.exists():
                        overlay_path_source = chosen_path
                        overlay_chroma_hex = chosen.get("chroma_hex") or None
                        if chosen.get("kind") == "webm":
                            if not chosen.get("is_transparent"):
                                st.warning(
                                    "This WebM doesn't include `_transparent` — "
                                    "may appear opaque over your marker."
                                )
                            st.caption(
                                f"`{chosen_path.name}` · "
                                f"{chosen.get('size_mb', 0):.1f} MB · ready"
                            )
                        else:
                            chroma_name = chosen.get("chroma_name") or "green"
                            chroma_display = overlay_chroma_hex or "#00ff00"
                            if chosen.get("is_cached"):
                                cached_path = Path(chosen.get("cache_path", ""))
                                overlay_path_source = (
                                    cached_path if cached_path.exists() else chosen_path
                                )
                                st.caption(
                                    f"`{chosen_path.name}` · already keyed"
                                )
                            else:
                                overlay_needs_keying = True
                                st.info(
                                    f"Auto-key **{chroma_name}** (`{chroma_display}`) "
                                    "on Publish."
                                )
                    else:
                        st.error("The selected overlay file no longer exists on disk.")
            else:
                upload = st.file_uploader(
                    "Overlay (WebM with alpha, or MP4/MOV with chroma bg)",
                    type=["webm", "mp4", "mov"],
                    key="ar_overlay_upload",
                )
                if upload is not None:
                    tmp_dir = eightwall_publish.AR_OUTPUTS_DIR / "_staging"
                    tmp_dir.mkdir(parents=True, exist_ok=True)
                    overlay_path_source = _ar_upload_to_disk(
                        upload, tmp_dir / f"overlay_{upload.name}"
                    )
                    if overlay_path_source.suffix.lower() != ".webm":
                        overlay_needs_keying = True
                        st.text_input(
                            "Chroma hex to remove",
                            value=str(
                                st.session_state.get("ar_overlay_upload_chroma", "#00ff00")
                            ),
                            key="ar_overlay_upload_chroma",
                        )
                        overlay_chroma_hex = str(
                            st.session_state.get("ar_overlay_upload_chroma", "#00ff00")
                        ).strip() or "#00ff00"

            _ar_subsection_label("Experience")
            st.text_input(
                "Experience title",
                key="ar_title",
                placeholder="Coastal Sunset Postcard",
                help="Shown on the AR page, the browser tab, and the folder name.",
            )
            title_val = str(st.session_state.get("ar_title", "") or "").strip()
            slug_preview = eightwall_publish.slugify(title_val) if title_val else ""
            if slug_preview:
                st.caption(f"Slug: `{slug_preview}`")

            deploy_enabled = st.toggle(
                "Deploy to Cloudflare on Publish",
                key="ar_deploy_enabled",
                value=bool(st.session_state.get("ar_deploy_enabled", False)),
                help=(
                    "When on: runs `wrangler pages deploy` so the updated "
                    "experience goes live at `vizualizeronline.com`."
                ),
            )
            if deploy_enabled:
                authenticated = eightwall_publish.is_wrangler_authenticated()
                account_id = os.environ.get("CLOUDFLARE_ACCOUNT_ID", "").strip()
                if authenticated and account_id:
                    masked = (
                        f"{account_id[:6]}…{account_id[-4:]}"
                        if len(account_id) > 10 else "set"
                    )
                    st.success(f"wrangler ready · {masked}", icon=None)
                elif authenticated and not account_id:
                    st.warning(
                        "wrangler OK but `CLOUDFLARE_ACCOUNT_ID` not set in `.env`.",
                        icon=None,
                    )
                else:
                    st.warning(
                        "wrangler not authenticated — set `CLOUDFLARE_API_TOKEN` "
                        "in `.env` or run `npx wrangler login`.",
                        icon=None,
                    )

        # ── Prep plane-editor data (needed by top-right chroma panel + editor)
        postcard_for_preview = (
            previews.get("front_with_qr")
            or previews.get("front_with_slogan")
            or previews.get("front_base")
        )
        user_chroma_override = str(
            st.session_state.get("ar_overlay_chroma_override", "") or ""
        ).strip()
        resolved_chroma_hex = _ar_resolve_overlay_chroma_hex(
            overlay_path_source,
            explicit_hex=(overlay_chroma_hex or user_chroma_override or None),
        )

        keyed_frame: Image.Image | None = None
        effective_chroma: str | None = None
        postcard_url: str | None = None
        overlay_url: str | None = None
        marker_aspect_h = 1.0

        if postcard_for_preview is not None and overlay_path_source is not None:
            frame = _ar_extract_first_frame(overlay_path_source)
            if frame is not None:
                keyed_frame, effective_chroma = _ar_chromakey_pil_with_fallback(
                    frame,
                    chroma_hex=resolved_chroma_hex,
                    overlay_path=overlay_path_source,
                )
                if effective_chroma:
                    st.session_state["_ar_overlay_effective_chroma"] = effective_chroma
                else:
                    st.session_state.pop("_ar_overlay_effective_chroma", None)
                marker_aspect_h = (
                    postcard_for_preview.height / max(1, postcard_for_preview.width)
                )
                postcard_url = _ar_image_to_data_url(
                    postcard_for_preview, max_width=720
                )
                overlay_url = _ar_image_to_data_url(keyed_frame, max_width=720)

                # Canvas-fit whenever the overlay or postcard changes so the
                # full video canvas (e.g. 1280×720) shows on the AR plane
                # with the postcard region of the video aligned to the
                # printed marker.  Pure geometry — no bbox scanning — so
                # subjects that break out past the postcard edges always
                # stay visible AND the scale is identical for every card,
                # giving consistent breakout space across the whole gallery.
                _autofit_trigger = (
                    f"{overlay_path_source}|"
                    f"{postcard_for_preview.width}x{postcard_for_preview.height}|"
                    f"{keyed_frame.width}x{keyed_frame.height}"
                )
                if _autofit_trigger != st.session_state.get("_ar_last_autofit_trigger", ""):
                    _fit = _ar_canvas_fit_transform(
                        postcard_w=postcard_for_preview.width,
                        postcard_h=postcard_for_preview.height,
                        canvas_w=keyed_frame.width,
                        canvas_h=keyed_frame.height,
                    )
                    _existing_lift = float(
                        st.session_state.get(
                            "ar_overlay_offset_z",
                            AR_OVERLAY_TRANSFORM_DEFAULTS.get("offset_z", 0.0),
                        )
                    )
                    for _k, _v in _fit.items():
                        if _k != "offset_z":
                            st.session_state[f"ar_overlay_{_k}"] = _v
                    st.session_state["ar_overlay_offset_z"] = _existing_lift
                    st.session_state["_ar_last_autofit_trigger"] = _autofit_trigger

        # ── TOP-RIGHT: chroma override + keyed status chip ─────────────────
        with step2_top_cols[1]:
            _ar_subsection_label("Chroma", first=True)
            # The plane editor's "chroma" action stashes new hex values
            # into ``*_pending_update`` (because Streamlit forbids writing
            # to a widget key after instantiation). Fold any pending value
            # in BEFORE the widget renders so the text_input reflects the
            # live-tuned color from the editor.
            apply_pending_field_update("ar_overlay_chroma_override")
            st.text_input(
                "Chroma key hex (blank = auto)",
                key="ar_overlay_chroma_override",
                value=str(st.session_state.get("ar_overlay_chroma_override", "")),
                placeholder="#a020f0",
                help=(
                    "Auto = infer from run metadata, then sniff the video's "
                    "corners. Override here if the preview still shows the backdrop."
                ),
            )
            if effective_chroma:
                if resolved_chroma_hex and effective_chroma != resolved_chroma_hex:
                    _ar_status_chip(
                        "warn",
                        f"Keyed · {effective_chroma} (fallback from {resolved_chroma_hex})",
                    )
                else:
                    _ar_status_chip("ok", f"Keyed · {effective_chroma}")
            elif keyed_frame is not None:
                _ar_status_chip("ok", "Alpha source · no key needed")
            else:
                _ar_status_chip("muted", "Awaiting overlay")

        # ── FULL-WIDTH 3D plane editor ─────────────────────────────────────
        auto_fit_from_editor = False
        with st.container():
            _ar_subsection_label("3D plane editor", first=True)

            if postcard_for_preview is None:
                _ar_step_placeholder(
                    f"Pick a {surface_label} design in Step 1 to see the 3D editor."
                )
            elif overlay_path_source is None:
                _ar_step_placeholder(
                    "Pick an overlay video on the left to load the 3D editor."
                )
            elif overlay_url is None:
                st.warning(
                    "Couldn't sample a frame from the overlay video. "
                    "Make sure ffmpeg is installed and the file isn't corrupted."
                )
            elif _ar_plane_editor_component is None:
                st.warning(
                    "Interactive 3D editor failed to initialise — check the "
                    "browser console for details."
                )
            else:
                st.caption(
                    "Drag the colored arrows to move · ring rotates · boxes scale. "
                    "Tap **📱 Preview** in the toolbar for the phone mockup."
                )
                overlay_video_url = _ar_video_to_data_url(overlay_path_source)
                preview_chroma_hex = (
                    st.session_state.get("_ar_overlay_effective_chroma")
                    or resolved_chroma_hex
                    or "#a020f0"
                )
                chroma_params = _ar_chroma_params_from_state()
                # ── Fix for post-commit "snap back" on the scale sliders ─
                # A Streamlit component commit ``setComponentValue(V)``
                # triggers a rerun.  In *that same rerun* we call
                # ``ar_plane_editor(...)`` BELOW — but without this block
                # the call reads ``st.session_state["ar_overlay_*"]`` which
                # still holds the *pre-commit* values (the post-call
                # handler further down writes them, which happens after
                # the render event has already been posted to the iframe).
                # Result: the iframe receives a stale ``args.transform``,
                # and because ``cur`` (1.5) != ``t`` (1.0) its guard
                # applies the stale value — you see the overlay jump back
                # to where it was before you released the slider.
                #
                # Fix: Streamlit stores the component's committed value
                # under ``st.session_state[<widget_key>]`` BEFORE the
                # component function runs in the new rerun.  So we read
                # the pending commit here, apply its transform fields to
                # ``ar_overlay_*`` right now, and the component call
                # below sees the fresh values.  The existing post-call
                # handler is already idempotent (same dict) and keeps
                # running unchanged for the non-transform action paths.
                _editor_widget_key = "viz_ar_plane_editor_main_v12"
                _pending_commit = st.session_state.get(_editor_widget_key)
                if isinstance(_pending_commit, dict):
                    _pending_rev = _pending_commit.get("_rev")
                    _applied_rev = st.session_state.get(
                        "_ar_editor_preapplied_rev"
                    )
                    _pending_action = _pending_commit.get("_action", "transform")
                    if (
                        _pending_rev is not None
                        and _pending_rev != _applied_rev
                        # ``autofit`` and ``reset`` also carry transform
                        # fields but those are the *pre-action* values; we
                        # let the post-call handler compute / apply the
                        # correct target state for those.  Only a plain
                        # ``transform`` commit carries the value we want
                        # to preempt into session state.
                        and _pending_action == "transform"
                    ):
                        for _k in AR_OVERLAY_TRANSFORM_DEFAULTS:
                            if _k in _pending_commit:
                                try:
                                    st.session_state[f"ar_overlay_{_k}"] = (
                                        float(_pending_commit[_k])
                                    )
                                except (TypeError, ValueError):
                                    pass
                        st.session_state["_ar_editor_preapplied_rev"] = (
                            _pending_rev
                        )
                editor_value = ar_plane_editor(
                    postcard_data_url=postcard_url,
                    overlay_data_url=overlay_url,
                    video_data_url=overlay_video_url,
                    chroma_hex=preview_chroma_hex,
                    chroma_similarity=chroma_params["similarity"],
                    chroma_smoothness=chroma_params["smoothness"],
                    chroma_spill=chroma_params["spill"],
                    aspect_h=marker_aspect_h,
                    transform=_ar_overlay_transform_from_state(),
                    height=760,
                    # Bumping the key suffix forces Streamlit to remount
                    # the component iframe with a fresh URL, bypassing
                    # the browser's aggressive cache for static
                    # component assets.  Increment the integer whenever
                    # ``assets/ar_plane_editor/index.html`` changes in a
                    # way that must reach the user without requiring a
                    # manual hard-refresh.
                    key="viz_ar_plane_editor_main_v12",
                )
                if isinstance(editor_value, dict):
                    last_rev = st.session_state.get("_ar_editor_last_rev")
                    new_rev = editor_value.get("_rev")
                    if new_rev is not None and new_rev != last_rev:
                        st.session_state["_ar_editor_last_rev"] = new_rev
                        action = editor_value.get("_action", "transform")
                        if action == "autofit":
                            auto_fit_from_editor = True
                        elif action == "reset":
                            for _k, _v in AR_OVERLAY_TRANSFORM_DEFAULTS.items():
                                st.session_state[f"ar_overlay_{_k}"] = _v
                        elif action == "chroma":
                            # Persist live-tuned chroma params so they survive
                            # reruns and reach the manifest at publish time.
                            #
                            # ``ar_overlay_chroma_override`` is bound to a
                            # ``st.text_input`` rendered earlier in this
                            # rerun, so we cannot assign it directly here —
                            # Streamlit forbids writing to a widget's key
                            # after the widget has been instantiated.  Stash
                            # into the ``*_pending_update`` slot instead;
                            # ``apply_pending_field_update("ar_overlay_chroma_override")``
                            # runs at the top of the next rerun (before the
                            # text input renders) and moves the value into
                            # the live key.  The component already triggers
                            # a rerun on ``setComponentValue`` so no extra
                            # ``st.rerun()`` is needed here.
                            hex_val = str(editor_value.get("chroma_hex", "")).strip()
                            if hex_val:
                                st.session_state[
                                    get_pending_field_update_key(
                                        "ar_overlay_chroma_override"
                                    )
                                ] = hex_val
                            for _k in AR_CHROMA_DEFAULTS:
                                _val = editor_value.get(f"chroma_{_k}")
                                if _val is not None:
                                    try:
                                        st.session_state[f"ar_overlay_chroma_{_k}"] = (
                                            float(_val)
                                        )
                                    except (TypeError, ValueError):
                                        pass
                        else:
                            # Transform commits stay silent — Streamlit already
                            # reruns once on ``setComponentValue`` so an extra
                            # ``st.rerun()`` here causes double-render lag on
                            # every gizmo drag.
                            for _k in AR_OVERLAY_TRANSFORM_DEFAULTS:
                                if _k in editor_value:
                                    st.session_state[f"ar_overlay_{_k}"] = (
                                        float(editor_value[_k])
                                    )

        if (
            auto_fit_from_editor
            and keyed_frame is not None
            and postcard_for_preview is not None
        ):
            fit = _ar_auto_fit_transform(
                postcard_for_preview, keyed_frame, padding=0.02
            )
            current_lift = float(
                st.session_state.get(
                    "ar_overlay_offset_z",
                    AR_OVERLAY_TRANSFORM_DEFAULTS["offset_z"],
                )
            )
            for _k, _v in fit.items():
                st.session_state[f"ar_overlay_{_k}"] = _v
            st.session_state["ar_overlay_offset_z"] = current_lift
            st.rerun()

        # ── BOTTOM STRIP: what ships + publish ─────────────────────────────
        plane_transform = _ar_overlay_transform_from_state()
        publish_disabled = (
            marker_path is None
            or overlay_path_source is None
            or not title_val
        )
        step2_bot_cols = st.columns([2, 1], gap="large")

        with step2_bot_cols[0]:
            _ar_subsection_label("What ships", first=True)
            if publish_disabled:
                missing: list[str] = []
                if marker_path is None:
                    missing.append(f"{surface_label} design")
                if overlay_path_source is None:
                    missing.append("overlay video")
                if not title_val:
                    missing.append("experience title")
                _ar_status_chip("warn", "Still needed · " + ", ".join(missing))
            else:
                chroma_display = effective_chroma or resolved_chroma_hex or "auto"
                ship_rows: list[tuple[str, str]] = [
                    ("Title", f"<code>{escape(title_val)}</code>"),
                    ("Slug", f"<code>{escape(slug_preview)}</code>"),
                ]
                if not is_sticker:
                    ship_rows.append(
                        (
                            "Serial",
                            f"<code>#{int(st.session_state.get('ar_finalize_serial', 1) or 1)}</code>",
                        )
                    )
                ship_rows.extend([
                    ("Chroma", f"<code>{escape(chroma_display)}</code>"),
                    (
                        "Scale",
                        f"<code>{plane_transform['scale_x']:.2f} × "
                        f"{plane_transform['scale_y']:.2f}</code>",
                    ),
                    (
                        "Offset",
                        f"<code>{plane_transform['offset_x']:+.2f}, "
                        f"{plane_transform['offset_y']:+.2f}, "
                        f"{plane_transform['offset_z']:+.2f}</code>",
                    ),
                    (
                        "Rotation",
                        f"<code>{plane_transform['rotation_z']:+.1f}°</code>",
                    ),
                ])
                _ar_ships_card(ship_rows)

        with step2_bot_cols[1]:
            _ar_subsection_label("Publish", first=True)
            if is_3d_product(current_product_type):
                # ── 3D-TOY PUBLISH FLOW (markerless world tracking) ──────
                # The animated GLB lives in session_state from the Studio 3D
                # tab.  No image marker — the deployed scene uses 8thwall
                # SLAM xrweb so the user taps to place the toy in real 3D
                # world space (markerless), then walks around it.
                _glb_path_str = st.session_state.get("video_3d_last_glb")
                _glb_meta_str = st.session_state.get("video_3d_last_meta")
                _glb_missing = not _glb_path_str or not Path(_glb_path_str).exists()
                _publish_3d_disabled = _glb_missing
                if _glb_missing:
                    st.caption(
                        "⚠️ No animated GLB in session.  Upload one in **Studio → 3D** "
                        "(Mesh2Motion or Mixamo export), then come back here."
                    )
                # Per-toy scale + Y-offset.  Both are optional tuning knobs;
                # defaults work for normalized GLBs from mesh_pipeline.
                _toy_scale = st.slider(
                    "Toy scale in world space (meters)",
                    min_value=0.05, max_value=2.0,
                    value=float(st.session_state.get("ar_3d_world_scale", 0.4)),
                    step=0.05,
                    key="ar_3d_world_scale",
                    help="How big the toy appears in the real world when the user taps to place it.",
                )
                _toy_y_off = st.slider(
                    "Lift off floor (meters)",
                    min_value=0.0, max_value=0.5,
                    value=float(st.session_state.get("ar_3d_world_y_offset", 0.0)),
                    step=0.01,
                    key="ar_3d_world_y_offset",
                    help="Raise the toy if it's sinking into the floor.",
                )
                if st.button(
                    "Publish 3D toy to toys.vizualizeronline.com",
                    key="ar_setup_publish_3d_button",
                    type="primary",
                    width="stretch",
                    disabled=_publish_3d_disabled,
                ):
                    try:
                        with st.status(
                            "Publishing 3D toy…",
                            expanded=True,
                        ) as _status_3d:
                            total_3d = 2 + (1 if deploy_enabled else 0)
                            _status_3d.update(
                                label=f"Step 1/{total_3d} · Staging 3D experience…"
                            )
                            st.write(
                                "🧊 Bundling GLB into a markerless world-tracking experience…"
                            )
                            _voice_mp3_str = st.session_state.get("video_3d_last_voice_mp3")
                            _voice_mp3 = (
                                _voice_mp3_str
                                if _voice_mp3_str and Path(_voice_mp3_str).exists()
                                else None
                            )
                            if _voice_mp3:
                                st.write(f"🎙️ Voice line: `{Path(_voice_mp3).name}`")
                            _entry_3d = eightwall_publish.add_3d_experience_to_gallery(
                                model_glb=_glb_path_str,
                                slug=title_val,
                                title=title_val,
                                scale=(_toy_scale, _toy_scale, _toy_scale),
                                y_offset=_toy_y_off,
                                voice_mp3=_voice_mp3,
                                line="3d-toys",
                            )
                            st.write(f"✅ Bundled **{_entry_3d['title']}**.")

                            if deploy_enabled:
                                _status_3d.update(
                                    label=f"Step 2/{total_3d} · Deploying to toys.vizualizeronline.com…"
                                )
                                st.write(
                                    "☁️ Pushing the 3D-toys gallery to Cloudflare Pages "
                                    "(this takes ~20–60 seconds)…"
                                )
                                _public_url_3d = eightwall_publish.deploy_gallery(
                                    line="3d-toys"
                                )
                                _experience_url_3d = (
                                    f"{_public_url_3d.rstrip('/')}/"
                                    f"experiences/{_entry_3d['slug']}/"
                                )
                                st.write(f"✅ Live at {_experience_url_3d}")
                                _status_3d.update(
                                    label=f"Step {total_3d}/{total_3d} · Refreshing gallery QR…"
                                )
                                try:
                                    eightwall_publish.generate_qr_png(
                                        _experience_url_3d,
                                        eightwall_publish.gallery_root_for("3d-toys")
                                        / "qr.png",
                                    )
                                    st.write("✅ QR refreshed.")
                                except Exception as _qr_exc:
                                    st.write(f"⚠️ QR generation failed: {_qr_exc}")
                                _status_3d.update(
                                    label="✅ 3D publish complete!",
                                    state="complete",
                                    expanded=False,
                                )
                                st.success(
                                    f"🚀 Published! Scan the marker at:\n\n{_experience_url_3d}"
                                )
                                try:
                                    st.balloons()
                                except Exception:
                                    pass
                            else:
                                _status_3d.update(
                                    label=f"Step {total_3d}/{total_3d} · Staged (deploy off)",
                                    state="complete",
                                )
                                st.info(
                                    "Cloudflare deploy is off — toggle it on above to push live."
                                )
                    except eightwall_publish.ARPublishError as _exc_3d:
                        st.error(str(_exc_3d))
                    except Exception as _exc_3d:
                        st.exception(_exc_3d)
            elif st.button(
                "Publish to vizualizeronline.com",
                key="ar_setup_publish_button",
                type="primary",
                width="stretch",
                disabled=publish_disabled,
            ):
                try:
                    effective_overlay_path = overlay_path_source
                    user_chroma_override = str(
                        st.session_state.get("ar_overlay_chroma_override", "") or ""
                    ).strip()
                    preview_effective = str(
                        st.session_state.get("_ar_overlay_effective_chroma", "") or ""
                    ).strip()
                    publish_chroma_hex = _ar_resolve_overlay_chroma_hex(
                        effective_overlay_path,
                        explicit_hex=(
                            user_chroma_override
                            or preview_effective
                            or overlay_chroma_hex
                            or None
                        ),
                    )

                    # One unified st.status() widget runs every publish
                    # stage with a live spinner + step-by-step log so
                    # the author always knows what's happening and how
                    # close to done we are.  Each stage writes a line
                    # into the status container; ``status.update`` keeps
                    # the headline label in sync with the current step.
                    total_steps = 4 + (1 if deploy_enabled else 0)
                    chroma_params = _ar_chroma_params_from_state()
                    entry = None
                    finalized_info = None
                    public_url = None
                    try:
                        with st.status(
                            "Publishing to vizualizeronline.com…",
                            expanded=True,
                        ) as status:
                            # Step 1 — prep overlay (no-op despill kept
                            # for future use; shader does the keying now)
                            status.update(
                                label=f"Step 1/{total_steps} · Preparing animation…",
                            )
                            st.write(
                                "🎨 Using the exact video you previewed "
                                "(shader handles the chroma at playback)…"
                            )
                            despill_placeholder = st.empty()
                            effective_overlay_path = _ar_prepare_despilled_overlay(
                                effective_overlay_path,
                                publish_chroma_hex,
                                progress_placeholder=despill_placeholder,
                            )
                            despill_placeholder.empty()
                            st.write("✅ Animation ready.")

                            # Step 2 — register in gallery manifest
                            status.update(
                                label=f"Step 2/{total_steps} · Registering in Vizualizer gallery…",
                            )
                            st.write("📇 Adding postcard to the gallery manifest…")
                            entry = eightwall_publish.add_experience_to_gallery(
                                source_image=marker_path,
                                overlay_source=effective_overlay_path,
                                slug=title_val,
                                title=title_val,
                                chroma_hex=publish_chroma_hex,
                                chroma_similarity=chroma_params["similarity"],
                                chroma_smoothness=chroma_params["smoothness"],
                                chroma_spill=chroma_params["spill"],
                                overlay_transform=_ar_overlay_transform_from_state(),
                                line=str(st.session_state.get("ar_publish_line", "")) or None,
                            )
                            st.write(f"✅ Registered **{entry['title']}**.")
                            st.session_state["ar_last_gallery_entry"] = entry

                            # Step 3 — save finalized TIFF pair
                            status.update(
                                label=f"Step 3/{total_steps} · Saving finalized TIFFs…",
                            )
                            st.write("🖨️ Writing print-ready front + back TIFFs…")
                            try:
                                # Stickers are one-sided — pass `None` for the
                                # back so save_finalized_pair skips the back
                                # TIFF entirely instead of writing a blank one.
                                back_for_publish = (
                                    previews.get("back_with_slogan")
                                    if not is_sticker
                                    else None
                                )
                                finalized_info = eightwall_publish.save_finalized_pair(
                                    slug=title_val,
                                    front_image=previews["front_with_qr"],
                                    back_image=back_for_publish,
                                    base_front_image=previews.get("front_base"),
                                    base_back_image=back_for_publish,
                                    slogan_image=previews.get("slogan_art"),
                                    qr_image=qr_image_cached if include_qr else None,
                                    metadata={
                                        "product_type": current_product_type,
                                        "slogan_text": str(
                                            st.session_state.get("ar_finalize_slogan", "")
                                        ).strip(),
                                        "location_name": str(
                                            st.session_state.get("ar_finalize_location", "")
                                        ).strip(),
                                        "serial_number": int(
                                            st.session_state.get("ar_finalize_serial", 1)
                                            or 1
                                        ),
                                        "palette": list(previews["palette"]),
                                        "include_qr": include_qr
                                        and qr_image_cached is not None,
                                        "qr_placement_mode": str(
                                            st.session_state.get(
                                                "ar_finalize_qr_placement",
                                                QR_PLACEMENT_AUTO,
                                            )
                                        ),
                                    },
                                )
                                if is_sticker or "back_path" not in finalized_info:
                                    st.write(
                                        "✅ Finalized sticker saved: "
                                        f"`{Path(finalized_info['front_path']).name}`"
                                    )
                                else:
                                    st.write(
                                        "✅ Finalized pair saved: "
                                        f"`{Path(finalized_info['front_path']).name}` + "
                                        f"`{Path(finalized_info['back_path']).name}`"
                                    )
                                st.session_state[
                                    "ar_last_finalized_pair"
                                ] = finalized_info
                            except Exception as fin_exc:
                                st.write(
                                    "⚠️ Finalized pair failed to save: "
                                    f"{fin_exc}. The AR trigger still works."
                                )

                            # Step 4 — deploy (optional)
                            if deploy_enabled:
                                status.update(
                                    label=(
                                        f"Step 4/{total_steps} · Deploying gallery "
                                        "to Cloudflare Pages…"
                                    ),
                                )
                                st.write(
                                    "☁️ Building and uploading the gallery "
                                    "to Cloudflare (this takes ~20–60 seconds)…"
                                )
                                public_url = eightwall_publish.deploy_gallery(
                                    line=str(st.session_state.get("ar_publish_line", "")) or None,
                                )
                                st.write(f"✅ Live at {public_url}")

                                # Step 5 — gallery QR regen
                                status.update(
                                    label=(
                                        f"Step {total_steps}/{total_steps} · "
                                        "Refreshing gallery QR code…"
                                    ),
                                )
                                st.write("🔲 Regenerating gallery QR code…")
                                try:
                                    eightwall_publish.generate_qr_png(
                                        public_url,
                                        eightwall_publish.gallery_qr_path(),
                                    )
                                    st.write("✅ QR code refreshed.")
                                except Exception as qr_exc:
                                    st.write(f"⚠️ QR generation failed: {qr_exc}")
                            else:
                                status.update(
                                    label=(
                                        f"Step {total_steps}/{total_steps} · "
                                        "Registered (deploy skipped)"
                                    ),
                                )
                                st.write(
                                    "ℹ️ Cloudflare deploy is off — turn it on above "
                                    "to push this postcard live."
                                )

                            status.update(
                                label="✅ Publish complete!",
                                state="complete",
                                expanded=False,
                            )
                    except Exception:
                        # Any exception inside the status block → mark
                        # it errored so the spinner stops + expands for
                        # debugging, then re-raise to the outer handler.
                        try:
                            status.update(
                                label="❌ Publish failed",
                                state="error",
                                expanded=True,
                            )
                        except Exception:
                            pass
                        raise

                    # Final top-level success banner outside the status
                    # widget so it survives the collapsed status card.
                    if deploy_enabled and public_url:
                        st.success(
                            f"🚀 Published! Live at: {public_url} — "
                            "every registered postcard scans to this URL."
                        )
                        # Unambiguous "done" signal — Streamlit toasts surface
                        # in the top-right and don't get swallowed by reruns,
                        # so the user always knows the deploy finished.
                        st.toast(
                            f"🚀 Published to {public_url}",
                            icon="✅",
                        )
                        try:
                            st.balloons()
                        except Exception:
                            pass
                    elif entry is not None:
                        st.success(
                            f"✅ Registered **{entry['title']}** in the gallery. "
                            "Turn on Cloudflare deploy above to push it live."
                        )
                        st.toast(
                            f"Registered: {entry['title']}",
                            icon="📇",
                        )
                except eightwall_publish.ARPublishError as exc:
                    st.error(str(exc))
                except RuntimeError as exc:
                    st.error(str(exc))
                except Exception as exc:
                    st.exception(exc)

            st.caption("Published postcards live under the Library pill in the footer.")


def render_png_converter_workspace() -> None:
    with st.container(border=True):
        render_section_heading("Workspace", "PNG converter", "")
        st.caption(
            "Convert final postcard design AI/PDF/TIFF files into PNG files under 2 MB. "
            f"Output folder: `{PNG_EXPORTS_DIR.resolve()}`"
        )

        final_design_records = list_convertible_tiff_records()
        all_created_tiff_records = list_all_created_tiff_records()
        if not final_design_records and not all_created_tiff_records:
            st.info(
                "No AI, PDF, or TIFF files were found for PNG conversion yet."
            )
            return

        bulk_columns = st.columns([1, 1], gap="large")
        with bulk_columns[0]:
            if st.button(
                "Convert all final designs to PNG",
                type="primary",
                width="stretch",
                disabled=not final_design_records,
            ):
                def _run_png_bulk_final_work() -> None:
                    progress_bar = st.progress(0, text="Starting bulk PNG conversion...")
                    status_placeholder = st.empty()
                    result = convert_png_records_bulk(
                        final_design_records, progress_bar, status_placeholder
                    )
                    st.session_state.latest_png_bulk_conversion = result
                    progress_bar.progress(1.0, text="Bulk PNG conversion complete")
                    if result["failed_count"]:
                        st.warning(
                            f"Converted {result['converted_count']} of {result['total_count']} files. "
                            f"{result['failed_count']} file(s) failed."
                        )
                    else:
                        st.success(
                            f"Converted all {result['converted_count']} files to PNG under 2 MB."
                        )

                schedule_image_generation_dialog(_run_png_bulk_final_work)
        with bulk_columns[1]:
            if st.button(
                "Convert all created TIFFs to PNG",
                type="secondary",
                width="stretch",
                disabled=not all_created_tiff_records,
            ):
                def _run_png_bulk_tiff_work() -> None:
                    progress_bar = st.progress(0, text="Starting bulk TIFF conversion...")
                    status_placeholder = st.empty()
                    result = convert_png_records_bulk(
                        all_created_tiff_records, progress_bar, status_placeholder
                    )
                    st.session_state.latest_png_bulk_conversion = result
                    progress_bar.progress(1.0, text="Bulk TIFF conversion complete")
                    if result["failed_count"]:
                        st.warning(
                            f"Converted {result['converted_count']} of {result['total_count']} TIFFs. "
                            f"{result['failed_count']} file(s) failed."
                        )
                    else:
                        st.success(
                            f"Converted all {result['converted_count']} TIFFs to PNG under 2 MB."
                        )

                schedule_image_generation_dialog(_run_png_bulk_tiff_work)

        count_columns = st.columns([1, 1], gap="large")
        count_columns[0].caption(f"Final design files available: `{len(final_design_records)}`")
        count_columns[1].caption(f"Created TIFF files available: `{len(all_created_tiff_records)}`")

        latest_bulk = st.session_state.latest_png_bulk_conversion
        if latest_bulk:
            with st.expander("Bulk results", expanded=bool(latest_bulk.get("failed_count"))):
                st.caption(f"Output folder: `{latest_bulk['output_folder']}`")
                st.write(
                    f"Converted: {latest_bulk['converted_count']} / {latest_bulk['total_count']} | "
                    f"Failed: {latest_bulk['failed_count']}"
                )
                if latest_bulk.get("failed"):
                    for failed_item in latest_bulk["failed"]:
                        st.error(f"{failed_item['source_path']} - {failed_item['error']}")

        selected_final_record: dict[str, Any] | None = None
        selected_created_tiff_record: dict[str, Any] | None = None

        if final_design_records:
            final_lookup = {record["id"]: record for record in final_design_records}
            final_option_ids = list(final_lookup.keys())
            if st.session_state.png_selected_tiff_path not in final_lookup:
                st.session_state.png_selected_tiff_path = final_option_ids[0]

            selected_final_id = st.selectbox(
                "Select final postcard design to convert",
                options=final_option_ids,
                key="png_selected_tiff_path",
                format_func=lambda item_id: final_lookup[item_id]["label"],
            )
            selected_final_record = final_lookup[selected_final_id]
            if st.button("Convert selected final design", type="primary", width="stretch"):
                def _run_png_single_final_work() -> None:
                    try:
                        selected_path = Path(selected_final_record["path"])
                        output_path = build_unique_png_output_path(selected_path)
                        result = convert_tiff_to_png_under_limit(selected_path, output_path)
                        st.session_state.latest_png_conversion = result
                        st.session_state.status_message = f"PNG saved to {result['output_path']}"
                        st.session_state.status_level = "success"
                        st.success(st.session_state.status_message)
                        st.rerun()
                    except Exception as exc:
                        st.session_state.status_message = f"PNG conversion failed: {exc}"
                        st.session_state.status_level = "error"
                        st.error(st.session_state.status_message)

                schedule_image_generation_dialog(_run_png_single_final_work)
        else:
            st.info("No final design AI/PDF/TIFF files were found.")

        st.markdown("**Every TIFF ever created**")
        if all_created_tiff_records:
            all_tiff_lookup = {record["id"]: record for record in all_created_tiff_records}
            all_tiff_option_ids = list(all_tiff_lookup.keys())
            if st.session_state.png_selected_all_tiff_path not in all_tiff_lookup:
                st.session_state.png_selected_all_tiff_path = all_tiff_option_ids[0]

            selected_all_tiff_id = st.selectbox(
                "Select any created TIFF to convert",
                options=all_tiff_option_ids,
                key="png_selected_all_tiff_path",
                format_func=lambda item_id: all_tiff_lookup[item_id]["label"],
            )
            selected_created_tiff_record = all_tiff_lookup[selected_all_tiff_id]
            if st.button("Convert selected created TIFF", type="secondary", width="stretch"):
                def _run_png_single_created_tiff_work() -> None:
                    try:
                        selected_path = Path(selected_created_tiff_record["path"])
                        output_path = build_unique_png_output_path(selected_path)
                        result = convert_tiff_to_png_under_limit(selected_path, output_path)
                        st.session_state.latest_png_conversion = result
                        st.session_state.status_message = f"PNG saved to {result['output_path']}"
                        st.session_state.status_level = "success"
                        st.success(st.session_state.status_message)
                        st.rerun()
                    except Exception as exc:
                        st.session_state.status_message = f"PNG conversion failed: {exc}"
                        st.session_state.status_level = "error"
                        st.error(st.session_state.status_message)

                schedule_image_generation_dialog(_run_png_single_created_tiff_work)
        else:
            st.info("No created TIFF files were found.")

        preview_columns = st.columns([1, 1], gap="large")
        with preview_columns[0]:
            if selected_created_tiff_record:
                render_png_source_preview(selected_created_tiff_record, "Selected created TIFF")
            elif selected_final_record:
                render_png_source_preview(selected_final_record, "Selected final design")
            else:
                st.caption("No source preview available.")

        with preview_columns[1]:
            st.markdown("**PNG output**")
            latest_conversion = st.session_state.latest_png_conversion
            if latest_conversion:
                latest_path = Path(latest_conversion["output_path"])
                if latest_path.exists():
                    st.image(str(latest_path), width="stretch")
                    st.caption(
                        f"{latest_path.name} | "
                        f"{latest_conversion['output_size_bytes'] / (1024 * 1024):.2f} MB | "
                        f"{latest_conversion['output_pixel_size'][0]} x {latest_conversion['output_pixel_size'][1]} px"
                    )
                else:
                    st.caption("No converted PNG preview yet.")
            else:
                st.caption("No converted PNG preview yet.")

        latest_conversion = st.session_state.latest_png_conversion
        if latest_conversion:
            st.markdown("**Latest PNG path**")
            st.code(latest_conversion["output_path"], language="text")
            st.caption(
                f"Saved under 2 MB: {latest_conversion['output_size_bytes'] / (1024 * 1024):.2f} MB"
            )

def get_mode_copy(generation_mode: str) -> tuple[str, str, str]:
    if generation_mode == "Create Variations":
        return (
            "Iterate from a recent winner",
            "Select a strong existing image, describe the changes you want, and generate "
            "a related version without rebuilding the whole prompt stack.",
            "Generate variation",
        )
    if generation_mode == "Edit Existing":
        return (
            "Refine an existing design",
            "Pick a recent source or TIFF, request a direct change, then keep the same "
            "local crop, resize, validation, and export pipeline.",
            "Apply edit",
        )
    if generation_mode == "From Library":
        return (
            "Convert a library design to screen print",
            "Pick any postcard from Final Postcard Designs, optionally add conversion "
            "instructions, and generate a screen-print-ready artwork plate.",
            "Generate screen print",
        )
    if generation_mode == "Redesign":
        return (
            "Redesign an old sticker",
            "Upload a previous sticker design, describe what you want changed or refreshed, "
            "and generate a new version that keeps the same concept.",
            "Generate redesign",
        )
    _pt = _session_product_type()
    if is_sticker_product(_pt):
        _product_label = "sticker"
    elif is_screen_print_product(_pt):
        _product_label = "screen print"
    else:
        _product_label = "postcard"
    return (
        f"Create a fresh {_product_label} design",
        "Start from a prompt, combine it with the style system, and generate one or more "
        "source images before local TIFF processing.",
        f"Generate {_product_label} artwork",
    )


def initialize_session_state() -> None:
    # NOTE: Do NOT add an early-return guard here based on _session_defaults_applied.
    # The defaults dict is applied with `if key not in st.session_state` (idempotent),
    # so it must always run to pick up new keys added after a hot-reload or code change.
    # An early return here was the root cause of AttributeError on new session-state keys.
    defaults = {
        "media_mode": "Image",
        "product_type": "Postcard",
        "calm_mode": False,
        "fancy_cursor": False,  # perf: opt-in; see magnetic-cursor script
        "video_model_label": "Grok Video",
        # Default to the SHORTEST Grok duration (4 s) for fast
        # iteration — the user's habit is to dial in a 4 s clip,
        # then extend by +8 or +10 s once it's working.  Picking
        # max(15 s) up-front stretched every single iteration to
        # 3-5 min per attempt, which is what "it used to be way
        # quicker" was really about.  See session-log 2026-04-21.
        "video_duration_seconds": min(
            get_video_duration_options_for_model(
                get_video_model_by_label("Grok Video")
            )
        ),
        "video_motion_intensity": "High",
        "video_camera_motion": "None",  # kept for backward compat with saved metadata
        "video_chroma_key_color": "Super light gray",
        "video_resolution": "720p",
        "video_output_size": "1280x720",
        "video_loop_mode": False,
        "video_ar_safe_framing": True,
        "video_export_transparent": True,
        "video_intense_ar_animation": False,
        "video_interactive_breakout": False,
        "video_asset_type": "Postcard",
        "sticker_remove_bg": True,
        "video_source_id": "",
        "video_prompt": "",
        "video_extend_instructions": "",
        "video_extend_seconds": 10,
        "video_model_label_prev": "",
        "video_selected_animation_metadata_path": "",
        "video_director_prompt_transcript": "",
        "video_director_prompt_output": "",
        "video_director_prompt_error": "",
        "video_director_prompt_audio_copy_path": "",
        "video_director_prompt_chunk_count": 0,
        # ── Animation Idea Generator ─────────────────────────
        "animation_ideas_list": [],
        "animation_ideas_source_id": "",
        "animation_ideas_error": "",
        "latest_video_run": None,
        # ── Audio workspace ──────────────────────────────
        "audio_source_mode": "From video gallery",
        "audio_uploaded_video_path": "",
        "audio_selected_video_meta_path": "",
        "audio_analysis": {},
        "audio_sfx_text": "",
        "audio_sfx_duration": 10.0,
        "audio_sfx_prompt_influence": 0.5,
        "audio_sfx_loop": False,
        "audio_voice_text": "",
        "audio_voice_id": "JBFqnCBsd6RMkjVDRZzb",
        "audio_voice_model": "eleven_v3",
        "audio_voice_search": "",
        "audio_music_text": "",
        "audio_music_duration_sec": 15,
        "audio_sfx_path": "",
        "audio_voice_path": "",
        "audio_music_path": "",
        "audio_mixed_path": "",
        "audio_final_video_path": "",
        "audio_sfx_volume": 100,
        "audio_sfx_bass": 0.0,
        "audio_sfx_mid": 0.0,
        "audio_sfx_treble": 0.0,
        "audio_sfx_reverb": 0.0,
        "audio_sfx_reverb_decay": 0.4,
        "audio_sfx_pitch": 0.0,
        "audio_sfx_pan": 0.0,
        "audio_sfx_fade_in": 0.0,
        "audio_sfx_fade_out": 0.0,
        "audio_sfx_offset": 0.0,
        "audio_voice_volume": 100,
        "audio_voice_bass": 0.0,
        "audio_voice_mid": 0.0,
        "audio_voice_treble": 0.0,
        "audio_voice_reverb": 0.0,
        "audio_voice_reverb_decay": 0.4,
        "audio_voice_pitch": 0.0,
        "audio_voice_pan": 0.0,
        "audio_voice_fade_in": 0.0,
        "audio_voice_fade_out": 0.0,
        "audio_voice_offset": 0.0,
        "audio_music_volume": 60,
        "audio_music_bass": 0.0,
        "audio_music_mid": 0.0,
        "audio_music_treble": 0.0,
        "audio_music_reverb": 0.0,
        "audio_music_reverb_decay": 0.4,
        "audio_music_pitch": 0.0,
        "audio_music_pan": 0.0,
        "audio_music_fade_in": 0.0,
        "audio_music_fade_out": 0.0,
        "audio_music_offset": 0.0,
        "audio_master_volume": 100,
        "audio_master_normalize": True,
        "audio_master_compress": False,
        "audio_master_compress_threshold": -20.0,
        "audio_master_compress_ratio": 4.0,
        "audio_lipsync_segments": [],
        "audio_lipsync_path": "",
        "audio_lipsync_sensitivity": 0.12,
        "workspace_page": FRONT_ARTWORK_WORKSPACE,
        "generation_mode": "New",
        "prompt_preset": DEFAULT_PROMPT_PRESET,
        "design_prompt": PROMPT_PRESETS[DEFAULT_PROMPT_PRESET],
        "style_category": DEFAULT_STYLE_CATEGORY,
        "style_preset": DEFAULT_STYLE_PRESET,
        "project_name": "",
        "template_selection": NO_TEMPLATE_LABEL,
        "batch_mode": False,
        "batch_count": BATCH_OPTIONS[0],
        "allow_overwrite": False,
        "variation_instructions": "",
        "variation_strength": VARIATION_STRENGTH_LABELS[0],
        "edit_instructions": "",
        "library_conversion_instructions": "",
        "library_selected_code": "",
        "redesign_instructions": "",
        "redesign_uploaded_path": "",
        "sticker_shape": "Circle",
        RECENT_IMAGE_SELECTION_KEY: "",
        RECENT_IMAGE_WIDGET_KEY: "",
        "show_design_gallery": False,
        "show_video_gallery": False,
        "gallery_bookmarked_only": False,
        "gallery_search": "",
        "right_gallery_search": "",
        COMPARISON_SELECTION_KEY: [],
        "status_message": "",
        "status_level": "info",
        "latest_run": None,
        "back_project_name": "",
        "back_postcard_source_mode": "library",
        "back_uploaded_postcard_path": "",
        "back_uploaded_original_name": "",
        "back_selected_postcard_code": "",
        "back_location_name": "New York",
        "back_slogan": "",
        "back_serial_number": 1,
        "back_border_color_1": "#f6d96a",
        "back_border_color_2": "#f0b657",
        "back_border_color_3": "#5bbf69",
        "back_slogan_layout_mode": "Auto",
        "back_slogan_letter_spacing": "Regular",
        "ar_finalize_slogan_layout_mode": "Auto",
        "ar_finalize_slogan_letter_spacing": "Regular",
        "back_slogan_variant_count": 1,
        "back_slogan_graphic_bytes": b"",
        "back_slogan_graphic_signature": "",
        "back_slogan_graphic_prompt": "",
        "back_slogan_variant_records": [],
        "back_slogan_selected_variant_id": "",
        "front_slogan_scale_pct": 78,
        "front_slogan_offset_x_pct": 0,
        "front_slogan_offset_y_pct": 0,
        "front_slogan_rotation_deg": 0.0,
        "front_slogan_warp_style": "None",
        "front_slogan_warp_amount": 0,
        "front_slogan_text_spacing_pct": 0,
        "front_slogan_line_spacing_pct": 0,
        "front_slogan_last_click_time": 0,
        "back_slogan_scale_pct": BACK_SLOGAN_DEFAULT_SCALE_PCT,
        "back_slogan_offset_x_pct": BACK_SLOGAN_DEFAULT_OFFSET_X_PCT,
        "back_slogan_offset_y_pct": BACK_SLOGAN_DEFAULT_OFFSET_Y_PCT,
        "back_slogan_rotation_deg": 0.0,
        "back_slogan_warp_style": "None",
        "back_slogan_warp_amount": 0,
        "back_slogan_text_spacing_pct": 0,
        "back_slogan_line_spacing_pct": 0,
        "back_slogan_last_click_time": 0,
        "latest_back_run": None,
        "latest_final_pair_run": None,
        "qr_source_type": "Final slogan exports",
        "qr_uploaded_front_path": "",
        "qr_uploaded_front_original_name": "",
        "qr_selected_final_front_id": "",
        "qr_selected_postcard_code": "",
        "qr_bottom_text": "",
        "qr_placement_mode": QR_PLACEMENT_AUTO,
        "qr_badge_scale_pct": QR_BADGE_FIXED_SCALE_PCT,
        "qr_code_scale_pct": QR_CODE_FIXED_SCALE_PCT,
        "qr_badge_offset_x_px": 0,
        "qr_badge_offset_y_px": 0,
        "qr_use_test_code": True,
        "latest_qr_run": None,
        "png_selected_tiff_path": "",
        "png_selected_all_tiff_path": "",
        "latest_png_conversion": None,
        "latest_png_bulk_conversion": None,
    }

    for key, value in defaults.items():
        if key not in st.session_state:
            st.session_state[key] = value

    if is_screen_print_product(st.session_state.get("product_type")):
        if st.session_state.workspace_page in (
            POSTCARD_BACK_WORKSPACE,
            PNG_CONVERTER_WORKSPACE,
        ):
            st.session_state.workspace_page = FRONT_ARTWORK_WORKSPACE

    _legacy_chroma = {
        "Clear": "Super light gray",
        "Green": "Green screen",
        "Purple": "Purple screen",
        "Blue": "Blue screen",
        "Red": "Red screen",
        "Yellow": "Yellow screen",
        "Gray": "Gray screen",
        "Black": "Black screen",
        "White": "White screen",
    }
    _vck = st.session_state.get("video_chroma_key_color", "")
    if _vck in _legacy_chroma:
        st.session_state.video_chroma_key_color = _legacy_chroma[_vck]
    elif _vck not in CHROMA_KEY_OPTIONS:
        st.session_state.video_chroma_key_color = next(iter(CHROMA_KEY_OPTIONS.keys()))

    st.session_state["_session_defaults_applied"] = True


def reset_slogan_editor_controls(target: str) -> None:
    prefix = "front" if target == "front" else "back"
    if prefix == "back":
        st.session_state.back_slogan_scale_pct = BACK_SLOGAN_DEFAULT_SCALE_PCT
        st.session_state.back_slogan_offset_x_pct = BACK_SLOGAN_DEFAULT_OFFSET_X_PCT
        st.session_state.back_slogan_offset_y_pct = BACK_SLOGAN_DEFAULT_OFFSET_Y_PCT
    else:
        st.session_state.front_slogan_scale_pct = 78
        st.session_state.front_slogan_offset_x_pct = 0
        st.session_state.front_slogan_offset_y_pct = 0
    st.session_state[f"{prefix}_slogan_rotation_deg"] = 0.0
    st.session_state[f"{prefix}_slogan_warp_style"] = "None"
    st.session_state[f"{prefix}_slogan_warp_amount"] = 0
    st.session_state[f"{prefix}_slogan_text_spacing_pct"] = 0
    st.session_state[f"{prefix}_slogan_line_spacing_pct"] = 0


def apply_default_back_slogan_placement() -> None:
    st.session_state.back_slogan_scale_pct = BACK_SLOGAN_DEFAULT_SCALE_PCT
    st.session_state.back_slogan_offset_x_pct = BACK_SLOGAN_DEFAULT_OFFSET_X_PCT
    st.session_state.back_slogan_offset_y_pct = BACK_SLOGAN_DEFAULT_OFFSET_Y_PCT
    st.session_state.back_slogan_rotation_deg = 0.0
    st.session_state.back_slogan_warp_style = "None"
    st.session_state.back_slogan_warp_amount = 0
    st.session_state.back_slogan_text_spacing_pct = 0
    st.session_state.back_slogan_line_spacing_pct = 0


def get_front_slogan_movement_box(image_size: tuple[int, int]) -> tuple[int, int, int, int]:
    width, height = image_size
    margin_x = max(12, int(width * 0.018))
    margin_y = max(12, int(height * 0.018))
    return (margin_x, margin_y, width - margin_x, height - margin_y)


def sync_prompt_with_preset() -> None:
    """When the user picks a prompt preset, fill in the prompt text AND auto-select
    the design template + scoped style preset that preset was tagged to.  The
    "Blank custom prompt" option is untagged and leaves the current template /
    style selection alone so the user can freely experiment.
    """
    preset_name = st.session_state.prompt_preset
    st.session_state.design_prompt = PROMPT_PRESETS.get(preset_name, "")

    tagged_template = get_prompt_preset_template(preset_name)
    tagged_style = get_prompt_preset_style(preset_name)
    if not tagged_template:
        return

    if tagged_template in get_design_template_names():
        st.session_state.template_selection = tagged_template
        available_styles = get_style_names_for_design_template(tagged_template)
        if tagged_style and tagged_style in available_styles:
            st.session_state.style_preset = tagged_style
        elif st.session_state.get("style_preset") not in available_styles:
            st.session_state.style_preset = available_styles[0]


def sync_style_with_design_template() -> None:
    available_styles = get_style_names_for_design_template(
        st.session_state.template_selection
    )
    if st.session_state.style_preset not in available_styles:
        st.session_state.style_preset = available_styles[0]


def extract_image_bytes(result: Any) -> bytes:
    if getattr(result, "data", None):
        first_item = result.data[0]
        image_base64 = getattr(first_item, "b64_json", None)
        if image_base64:
            return base64.b64decode(image_base64)

    if hasattr(result, "model_dump"):
        payload = result.model_dump()
        image_base64 = payload.get("data", [{}])[0].get("b64_json")
        if image_base64:
            return base64.b64decode(image_base64)

    if hasattr(result, "json"):
        payload = result.json()
        if isinstance(payload, str):
            payload = json.loads(payload)
        image_base64 = payload.get("data", [{}])[0].get("b64_json")
        if image_base64:
            return base64.b64decode(image_base64)

    raise ValueError("The OpenAI image response did not include base64 PNG data.")


def build_openai_client(api_key: str) -> OpenAI:
    return OpenAI(
        api_key=api_key,
        timeout=OPENAI_REQUEST_TIMEOUT_SECONDS,
        max_retries=OPENAI_REQUEST_MAX_RETRIES,
    )


@contextmanager
def openai_status_updates(callback: Callable[[str], None] | None) -> Iterator[None]:
    global OPENAI_OPERATION_STATUS_CALLBACK
    previous_callback = OPENAI_OPERATION_STATUS_CALLBACK
    OPENAI_OPERATION_STATUS_CALLBACK = callback
    try:
        yield
    finally:
        OPENAI_OPERATION_STATUS_CALLBACK = previous_callback


def emit_openai_status(message: str) -> None:
    callback = OPENAI_OPERATION_STATUS_CALLBACK
    if callback is None:
        return
    try:
        callback(message)
    except Exception:
        return


def format_elapsed_time(total_seconds: int | float) -> str:
    total_seconds = max(0, int(total_seconds))
    minutes, seconds = divmod(total_seconds, 60)
    if minutes >= 60:
        hours, minutes = divmod(minutes, 60)
        return f"{hours:d}:{minutes:02d}:{seconds:02d}"
    return f"{minutes:d}:{seconds:02d}"


def _is_retryable_openai_error(exc: Exception) -> bool:
    if isinstance(exc, (APIConnectionError, APITimeoutError)):
        return True

    if isinstance(exc, APIStatusError):
        return exc.status_code in {408, 409, 429} or exc.status_code >= 500

    lowered = str(exc).lower()
    retryable_markers = (
        "connection error",
        "timed out",
        "timeout",
        "temporarily unavailable",
        "sslv3_alert_bad_record_mac",
        "bad record mac",
        "readerror",
        "connection reset",
        "connection aborted",
        "remote protocol error",
    )
    return any(marker in lowered for marker in retryable_markers)


def _update_retry_status(operation_label: str, attempt: int, max_attempts: int, exc: Exception) -> None:
    retry_message = (
        f"{operation_label} hit a temporary connection issue. "
        f"Retrying {attempt}/{max_attempts - 1}..."
    )
    emit_openai_status(retry_message)
    try:
        st.session_state.status_message = retry_message
        st.session_state.status_level = "warning"
    except Exception:
        _ = exc


def call_openai_with_retry(
    operation_label: str,
    operation: Callable[[], Any],
    max_attempts: int = OPENAI_IMAGE_OPERATION_ATTEMPTS,
) -> Any:
    last_exc: Exception | None = None
    for attempt in range(1, max_attempts + 1):
        try:
            return operation()
        except Exception as exc:
            last_exc = exc
            if not _is_retryable_openai_error(exc):
                raise
            if attempt >= max_attempts:
                raise RuntimeError(
                    f"{operation_label} failed after {max_attempts} attempts because the OpenAI connection kept dropping. "
                    "Please try again."
                ) from exc
            _update_retry_status(operation_label, attempt, max_attempts, exc)
            time.sleep(OPENAI_RETRY_BASE_DELAY_SECONDS * attempt)

    if last_exc is not None:
        raise last_exc
    raise RuntimeError(f"{operation_label} failed before the request could start.")


VEO_HIGH_DEMAND_RETRY_DELAYS_SECONDS = [20, 45, 90]


def _stringify_veo_error(error: Any) -> str:
    if error is None:
        return ""
    if isinstance(error, dict):
        return str(error)

    code = getattr(error, "code", None)
    message = getattr(error, "message", None)
    if code is not None or message:
        payload: dict[str, Any] = {}
        if code is not None:
            payload["code"] = code
        if message:
            payload["message"] = message
        return str(payload)

    return str(error)


def _extract_veo_error_code(error: Any) -> int | None:
    if isinstance(error, dict):
        code = error.get("code")
        return int(code) if isinstance(code, int) or str(code).isdigit() else None

    code = getattr(error, "code", None)
    if isinstance(code, int):
        return code
    if isinstance(code, str) and code.isdigit():
        return int(code)
    return None


def _is_veo_quota_exhausted(error: Any) -> bool:
    """True when the Gemini quota is genuinely used up (billing/plan limit, not a transient spike).

    Quota exhaustion errors should NOT be retried — retrying wastes time and the
    result will be the same until the quota resets or the plan is upgraded.
    """
    error_text = _stringify_veo_error(error).lower()
    quota_markers = (
        "check your plan",
        "billing details",
        "exceeded your current quota",
        "upgrade your plan",
    )
    return any(marker in error_text for marker in quota_markers)


def _is_retryable_veo_error(error: Any) -> bool:
    if _is_veo_quota_exhausted(error):
        return False
    error_text = _stringify_veo_error(error).lower()
    error_code = _extract_veo_error_code(error)
    retryable_markers = (
        "high demand",
        "try again later",
        "resource exhausted",
        "temporarily unavailable",
        "rate limit",
    )
    return error_code == 14 or any(marker in error_text for marker in retryable_markers)


def _update_veo_retry_metadata(
    metadata_payload: dict[str, Any] | None,
    metadata_path: Path | None,
    *,
    attempt_number: int,
    max_attempts: int,
    error: Any,
    status: str,
) -> None:
    if metadata_payload is None or metadata_path is None:
        return
    metadata_payload["video_status"] = status
    metadata_payload["retry_attempt"] = attempt_number
    metadata_payload["retry_max_attempts"] = max_attempts
    metadata_payload["last_error"] = _stringify_veo_error(error)
    save_generation_metadata(metadata_path, metadata_payload)


def _run_google_video_operation_with_retry(
    *,
    create_operation: Callable[[], Any],
    poll_operation: Callable[[Any], Any],
    model_label: str,
    action_label: str,
    metadata_payload: dict[str, Any] | None = None,
    metadata_path: Path | None = None,
    timeout_seconds: int = 1800,
) -> Any:
    max_attempts = len(VEO_HIGH_DEMAND_RETRY_DELAYS_SECONDS) + 1
    last_error_text = ""

    for attempt_index in range(max_attempts):
        try:
            operation = create_operation()
        except Exception as exc:
            if _is_veo_quota_exhausted(exc):
                raise RuntimeError(
                    f"Your Gemini API quota has been exhausted (429 RESOURCE_EXHAUSTED). "
                    f"This is a billing/plan limit — retrying will not help until the quota resets. "
                    f"Options: (1) Wait for your quota to reset (usually midnight Pacific time), "
                    f"(2) Check usage and limits at https://ai.dev/rate-limit, "
                    f"(3) Upgrade your Gemini API plan at https://ai.google.dev/gemini-api/docs/rate-limits. "
                    f"Original error: {_stringify_veo_error(exc)}"
                ) from exc
            if attempt_index < max_attempts - 1 and _is_retryable_veo_error(exc):
                delay_seconds = VEO_HIGH_DEMAND_RETRY_DELAYS_SECONDS[attempt_index]
                _update_veo_retry_metadata(
                    metadata_payload,
                    metadata_path,
                    attempt_number=attempt_index + 1,
                    max_attempts=max_attempts,
                    error=exc,
                    status="retrying",
                )
                emit_openai_status(
                    f"{model_label} is under high demand. Waiting {delay_seconds}s before retrying {action_label.lower()}..."
                )
                time.sleep(delay_seconds)
                last_error_text = _stringify_veo_error(exc)
                continue
            raise

        operation_name = getattr(operation, "name", "") or getattr(operation, "id", "")
        if metadata_payload is not None and metadata_path is not None:
            metadata_payload["operation_name"] = operation_name
            metadata_payload["video_status"] = "running"
            save_generation_metadata(metadata_path, metadata_payload)

        started_at = time.time()
        _VEO_TYPICAL_SECS = 180.0  # Veo averages ~3 min for 8 s clips
        while not getattr(operation, "done", False):
            elapsed_secs = time.time() - started_at
            elapsed = format_elapsed_time(elapsed_secs)
            ratio = elapsed_secs / _VEO_TYPICAL_SECS
            if ratio < 0.15:
                phase_text = "Queued with Google Veo — waiting for a GPU slot."
            elif ratio < 0.35:
                phase_text = "Veo picked up the job and is preparing your scene."
            elif ratio < 0.80:
                phase_text = "Rendering frames — this is where most of the wait happens."
            elif ratio < 1.20:
                phase_text = "Encoding the MP4 — almost there."
            else:
                phase_text = "Taking a little longer than usual — still working, no action needed."
            emit_openai_status(f"{phase_text} · elapsed {elapsed}")
            if time.time() - started_at > timeout_seconds:
                raise RuntimeError(
                    f"{action_label} is still running after 30 minutes. Try again with a shorter or lower-resolution clip."
                )
            time.sleep(10)
            operation = poll_operation(operation)

        operation_error = getattr(operation, "error", None)
        if operation_error:
            if _is_veo_quota_exhausted(operation_error):
                raise RuntimeError(
                    f"Your Gemini API quota has been exhausted (429 RESOURCE_EXHAUSTED). "
                    f"This is a billing/plan limit — retrying will not help until the quota resets. "
                    f"Options: (1) Wait for your quota to reset (usually midnight Pacific time), "
                    f"(2) Check usage and limits at https://ai.dev/rate-limit, "
                    f"(3) Upgrade your Gemini API plan at https://ai.google.dev/gemini-api/docs/rate-limits. "
                    f"Original error: {_stringify_veo_error(operation_error)}"
                )
            if attempt_index < max_attempts - 1 and _is_retryable_veo_error(operation_error):
                delay_seconds = VEO_HIGH_DEMAND_RETRY_DELAYS_SECONDS[attempt_index]
                _update_veo_retry_metadata(
                    metadata_payload,
                    metadata_path,
                    attempt_number=attempt_index + 1,
                    max_attempts=max_attempts,
                    error=operation_error,
                    status="retrying",
                )
                emit_openai_status(
                    f"{model_label} is under high demand. Waiting {delay_seconds}s before retrying {action_label.lower()}..."
                )
                time.sleep(delay_seconds)
                last_error_text = _stringify_veo_error(operation_error)
                continue
            raise RuntimeError(f"{action_label} failed: {_stringify_veo_error(operation_error)}")

        return operation

    raise RuntimeError(
        f"{model_label} is under high demand. The app retried {max_attempts} times but Google kept returning "
        f"a capacity error. Last response: {last_error_text or 'unknown Veo capacity error'}. "
        "Please wait a few minutes and try again, or switch to a different model."
    )


def generate_source_image(
    client: OpenAI,
    full_prompt: str,
    source_image_path: Path,
    transparent_bg: bool = False,
) -> None:
    kwargs: dict[str, Any] = dict(
        model=OPENAI_IMAGE_MODEL,
        prompt=full_prompt,
        size=SOURCE_IMAGE_SIZE,
        output_format="png",
        quality="high",
    )
    if transparent_bg:
        kwargs["background"] = "transparent"
    result = call_openai_with_retry(
        "Source image generation",
        lambda: client.images.generate(**kwargs),
    )
    source_image_path.write_bytes(extract_image_bytes(result))


def generate_slogan_graphic_image(
    client: OpenAI,
    slogan_prompt: str,
    output_path: Path,
) -> None:
    result = call_openai_with_retry(
        "Slogan graphic generation",
        lambda: client.images.generate(
            model=OPENAI_IMAGE_MODEL,
            prompt=slogan_prompt,
            size=SLOGAN_GRAPHIC_SIZE,
            output_format="png",
            quality="high",
            background="transparent",
        ),
    )
    output_path.write_bytes(extract_image_bytes(result))


def edit_source_image(
    client: OpenAI,
    edit_prompt: str,
    base_image_path: str | Path,
    source_image_path: Path,
    transparent_bg: bool = False,
) -> None:
    with prepare_reference_image_file(base_image_path) as prepared_image_path:
        with prepared_image_path.open("rb") as base_image_file:
            kwargs: dict[str, Any] = dict(
                model=OPENAI_IMAGE_MODEL,
                image=base_image_file,
                prompt=edit_prompt,
                size=SOURCE_IMAGE_SIZE,
                output_format="png",
                quality="high",
            )
            if transparent_bg:
                kwargs["background"] = "transparent"
            result = call_openai_with_retry(
                "Image edit",
                lambda: client.images.edit(**kwargs),
            )
    source_image_path.write_bytes(extract_image_bytes(result))


def edit_source_image_with_mask(
    client: OpenAI,
    edit_prompt: str,
    base_image_path: str | Path,
    mask_image: Image.Image,
    source_image_path: Path,
) -> None:
    with prepare_reference_image_file(base_image_path) as prepared_image_path:
        with Image.open(prepared_image_path) as prepared_image:
            prepared_size = prepared_image.size

        prepared_mask = mask_image.convert("RGBA")
        if prepared_mask.size != prepared_size:
            prepared_mask = prepared_mask.resize(prepared_size, Image.Resampling.LANCZOS)

        temp_mask_path = Path(tempfile.NamedTemporaryFile(suffix=".png", delete=False).name)
        try:
            prepared_mask.save(temp_mask_path, format="PNG")

            def request_edit(size_value: str) -> Any:
                with prepared_image_path.open("rb") as base_image_file:
                    with temp_mask_path.open("rb") as mask_file:
                        return client.images.edit(
                            model=OPENAI_IMAGE_MODEL,
                            image=base_image_file,
                            mask=mask_file,
                            prompt=edit_prompt,
                            size=size_value,
                            output_format="png",
                            quality="high",
                        )

            def request_edit_with_fallback() -> Any:
                try:
                    return request_edit("auto")
                except Exception as exc:
                    if "size" not in str(exc).lower():
                        raise
                    return request_edit(SOURCE_IMAGE_SIZE)

            result = call_openai_with_retry(
                "Front slogan image edit",
                request_edit_with_fallback,
            )
        finally:
            temp_mask_path.unlink(missing_ok=True)

    source_image_path.write_bytes(extract_image_bytes(result))


@contextmanager
def prepare_reference_image_file(image_path: str | Path) -> Iterator[Path]:
    source_path = Path(image_path)
    suffix = source_path.suffix.lower()

    if suffix not in {".tif", ".tiff", ".ai", ".pdf"}:
        yield source_path
        return

    temp_path = Path(tempfile.NamedTemporaryFile(suffix=".png", delete=False).name)
    try:
        if suffix in {".ai", ".pdf"}:
            image = load_postcard_design_image(source_path, min_longest_side=2048)
            image.save(temp_path, format="PNG")
        else:
            with Image.open(source_path) as image:
                image.convert("RGB").save(temp_path, format="PNG")
        yield temp_path
    finally:
        temp_path.unlink(missing_ok=True)


def remove_sticker_background(image: Image.Image) -> Image.Image:
    """Strip the background from a sticker image using rembg, returning RGBA."""
    from rembg import remove as rembg_remove

    rgba = image.convert("RGBA")
    return rembg_remove(rgba)


def load_preview_image(image_path: str | Path) -> Image.Image:
    with Image.open(image_path) as image:
        if image.mode in ("RGBA", "LA"):
            return image.copy()
        if image.mode == "P" and "transparency" in image.info:
            return image.convert("RGBA").copy()
        return image.convert("RGB").copy()


@st.cache_data(show_spinner=False)
def load_processed_front_base_preview_bytes(
    source_path: str,
    source_mtime_ns: int,
    target_width_px: int = TARGET_WIDTH_PX,
    target_height_px: int = TARGET_HEIGHT_PX,
) -> bytes:
    _ = source_mtime_ns
    with tempfile.TemporaryDirectory() as temp_dir:
        temp_output_path = Path(temp_dir) / "front_base_preview.tiff"
        with prepare_reference_image_file(source_path) as prepared_source_path:
            process_postcard_image(
                prepared_source_path,
                temp_output_path,
                target_width_px=target_width_px,
                target_height_px=target_height_px,
            )
        with Image.open(temp_output_path) as image:
            buffer = BytesIO()
            image.convert("RGB").save(buffer, format="PNG")
            return buffer.getvalue()


def load_processed_front_base_preview(
    source_path: str | Path,
    target_size: tuple[int, int] | None = None,
) -> Image.Image:
    source_path = str(source_path)
    source_stat = Path(source_path).stat()
    tw, th = target_size if target_size else (TARGET_WIDTH_PX, TARGET_HEIGHT_PX)
    image_bytes = load_processed_front_base_preview_bytes(
        source_path,
        source_stat.st_mtime_ns,
        target_width_px=int(tw),
        target_height_px=int(th),
    )
    with Image.open(BytesIO(image_bytes)) as image:
        return image.convert("RGB").copy()


def fit_image_into_transparent_artboard(
    source_path: str | Path,
    target_size: tuple[int, int],
    padding_pct: float = 0.04,
) -> Image.Image:
    """Letterbox/pillarbox an image into a fixed-size **transparent** canvas.

    Unlike ``process_postcard_image`` which center-crops the source to fill
    the target (chopping off whatever doesn't fit), this preserves the
    full image — fitting it inside the target rectangle with proportional
    scaling and padding the empty sides with transparent pixels.  Used
    for stickers so the entire sticker silhouette is preserved regardless
    of the source file's aspect ratio.

    ``padding_pct`` reserves a small inset on every edge so the sticker
    doesn't touch the artboard border.  Defaults to 4 % of the smaller
    axis, which matches the visual breathing room used in Adobe
    Illustrator sticker artboards.
    """
    target_w, target_h = int(target_size[0]), int(target_size[1])
    if target_w <= 0 or target_h <= 0:
        raise ValueError("target_size dimensions must be positive")

    with Image.open(source_path) as raw_image:
        rgba_image = raw_image.convert("RGBA").copy()

    src_w, src_h = rgba_image.size
    if src_w == 0 or src_h == 0:
        return Image.new("RGBA", (target_w, target_h), (0, 0, 0, 0))

    pad = max(0, int(round(min(target_w, target_h) * max(0.0, padding_pct))))
    inner_w = max(1, target_w - pad * 2)
    inner_h = max(1, target_h - pad * 2)

    scale = min(inner_w / src_w, inner_h / src_h)
    new_w = max(1, int(round(src_w * scale)))
    new_h = max(1, int(round(src_h * scale)))
    resized = rgba_image.resize((new_w, new_h), Image.Resampling.LANCZOS)

    canvas = Image.new("RGBA", (target_w, target_h), (0, 0, 0, 0))
    offset = ((target_w - new_w) // 2, (target_h - new_h) // 2)
    canvas.paste(resized, offset, resized)
    return canvas


def build_slogan_graphic_signature(
    selected_postcard: FinalPostcardDesign,
    slogan_text: str,
    palette: tuple[str, str, str],
    layout_mode: str,
    letter_spacing: str,
) -> str:
    # Normalize so cache keys stay stable across runs (path casing, palette order, hex case).
    normalized_palette = sorted(str(c).strip().upper() for c in palette)
    payload = {
        "postcard_code": selected_postcard.postcard_code,
        "title": selected_postcard.title,
        "source_path": str(Path(selected_postcard.source_path).resolve()),
        "slogan_text": " ".join(slogan_text.strip().split()),
        "palette": normalized_palette,
        "layout_mode": layout_mode,
        "letter_spacing": letter_spacing,
    }
    return json.dumps(payload, sort_keys=True)


def get_slogan_variant_records(signature: str) -> list[dict[str, Any]]:
    records = st.session_state.get("back_slogan_variant_records", [])
    if not isinstance(records, list):
        return []
    return [
        record
        for record in records
        if isinstance(record, dict)
        and record.get("signature") == signature
        and record.get("bytes")
    ]


def get_selected_slogan_variant_record(signature: str) -> dict[str, Any] | None:
    records = get_slogan_variant_records(signature)
    if not records:
        return None
    selected_variant_id = st.session_state.get("back_slogan_selected_variant_id", "")
    selected_record = next(
        (record for record in records if record.get("id") == selected_variant_id),
        None,
    )
    if selected_record is not None:
        return selected_record

    st.session_state.back_slogan_selected_variant_id = records[0]["id"]
    return records[0]


def sync_active_slogan_graphic_from_selected(signature: str) -> dict[str, Any] | None:
    selected_record = get_selected_slogan_variant_record(signature)
    if selected_record is None:
        return None
    st.session_state.back_slogan_graphic_bytes = selected_record["bytes"]
    st.session_state.back_slogan_graphic_signature = signature
    st.session_state.back_slogan_graphic_prompt = selected_record.get("prompt", "")
    return selected_record


def load_cached_slogan_graphic(signature: str) -> Image.Image | None:
    selected_record = sync_active_slogan_graphic_from_selected(signature)
    if selected_record is not None:
        with Image.open(BytesIO(selected_record["bytes"])) as image:
            return image.convert("RGBA").copy()

    cached_signature = st.session_state.get("back_slogan_graphic_signature", "")
    cached_bytes = st.session_state.get("back_slogan_graphic_bytes", b"")
    if cached_signature != signature or not cached_bytes:
        return None
    with Image.open(BytesIO(cached_bytes)) as image:
        return image.convert("RGBA").copy()


def build_slogan_download_filename(
    selected_postcard: FinalPostcardDesign,
    slogan_text: str,
    variant_label: str,
) -> str:
    base_parts = [
        selected_postcard.postcard_code.lower(),
        summarize_text(slogan_text.strip(), max_length=38),
        variant_label,
        "slogan",
    ]
    base_name = sanitize_filename_base("_".join(part for part in base_parts if part))
    return f"{base_name}.png"


def cache_slogan_graphic(
    image: Image.Image,
    signature: str,
    slogan_prompt: str,
) -> None:
    buffer = BytesIO()
    image.convert("RGBA").save(buffer, format="PNG")
    st.session_state.back_slogan_graphic_bytes = buffer.getvalue()
    st.session_state.back_slogan_graphic_signature = signature
    st.session_state.back_slogan_graphic_prompt = slogan_prompt
    variant_id = f"slogan_{int(time.time() * 1000)}_1"
    st.session_state.back_slogan_variant_records = [
        {
            "id": variant_id,
            "label": "Slogan 1",
            "bytes": buffer.getvalue(),
            "prompt": slogan_prompt,
            "signature": signature,
            "index": 1,
        }
    ]
    st.session_state.back_slogan_selected_variant_id = variant_id


def cache_slogan_graphic_variants(
    variants: list[tuple[Image.Image, str]],
    signature: str,
) -> None:
    records: list[dict[str, Any]] = []
    timestamp = int(time.time() * 1000)
    for index, (image, slogan_prompt) in enumerate(variants, start=1):
        buffer = BytesIO()
        image.convert("RGBA").save(buffer, format="PNG")
        records.append(
            {
                "id": f"slogan_{timestamp}_{index}",
                "label": f"Slogan {index}",
                "bytes": buffer.getvalue(),
                "prompt": slogan_prompt,
                "signature": signature,
                "index": index,
            }
        )

    if not records:
        return

    st.session_state.back_slogan_variant_records = records
    st.session_state.back_slogan_selected_variant_id = records[0]["id"]
    st.session_state.back_slogan_graphic_bytes = records[0]["bytes"]
    st.session_state.back_slogan_graphic_signature = signature
    st.session_state.back_slogan_graphic_prompt = records[0]["prompt"]


def clear_cached_slogan_graphic() -> None:
    st.session_state.back_slogan_graphic_bytes = b""
    st.session_state.back_slogan_graphic_signature = ""
    st.session_state.back_slogan_graphic_prompt = ""
    st.session_state.back_slogan_variant_records = []
    st.session_state.back_slogan_selected_variant_id = ""


def build_slogan_placement_settings(prefix: str) -> SloganPlacementSettings:
    return SloganPlacementSettings(
        scale_pct=int(st.session_state.get(f"{prefix}_slogan_scale_pct", 78)),
        offset_x_pct=int(st.session_state.get(f"{prefix}_slogan_offset_x_pct", 0)),
        offset_y_pct=int(st.session_state.get(f"{prefix}_slogan_offset_y_pct", 0)),
        rotation_deg=float(st.session_state.get(f"{prefix}_slogan_rotation_deg", 0.0)),
        warp_style=st.session_state.get(f"{prefix}_slogan_warp_style", "None"),
        warp_amount=int(st.session_state.get(f"{prefix}_slogan_warp_amount", 0)),
        text_spacing_pct=int(st.session_state.get(f"{prefix}_slogan_text_spacing_pct", 0)),
        line_spacing_pct=int(st.session_state.get(f"{prefix}_slogan_line_spacing_pct", 0)),
    )


def render_slogan_editor_controls(
    prefix: str,
    heading: str,
) -> None:
    render_section_heading("Placement", heading, "")
    st.session_state[f"{prefix}_slogan_warp_amount"] = max(
        0,
        min(100, int(st.session_state.get(f"{prefix}_slogan_warp_amount", 0))),
    )

    scale_columns = st.columns(2, gap="medium")
    scale_columns[0].number_input(
        "Scale %",
        min_value=1,
        step=5,
        key=f"{prefix}_slogan_scale_pct",
        help="No upper limit. Larger numbers make the slogan bigger.",
    )
    scale_columns[1].number_input(
        "Rotation degrees",
        step=1.0,
        key=f"{prefix}_slogan_rotation_deg",
        help="No limit. Use any positive or negative degree value.",
    )

    offset_columns = st.columns(2, gap="medium")
    offset_columns[0].number_input(
        "Move left / right",
        step=10,
        key=f"{prefix}_slogan_offset_x_pct",
        help="No limit. Negative moves left; positive moves right.",
    )
    offset_columns[1].number_input(
        "Move up / down",
        step=10,
        key=f"{prefix}_slogan_offset_y_pct",
        help="No limit. Negative moves up; positive moves down.",
    )

    spacing_columns = st.columns(2, gap="medium")
    spacing_columns[0].number_input(
        "Text spacing",
        step=5,
        key=f"{prefix}_slogan_text_spacing_pct",
        help="No limit. Negative tightens the slogan; positive stretches it wider.",
    )
    spacing_columns[1].number_input(
        "Line spacing",
        step=5,
        key=f"{prefix}_slogan_line_spacing_pct",
        help="No limit. Negative compresses vertically; positive stretches vertically.",
    )

    warp_columns = st.columns([1.2, 1], gap="medium")
    warp_columns[0].selectbox(
        "Warp style",
        options=SLOGAN_WARP_OPTIONS,
        key=f"{prefix}_slogan_warp_style",
    )
    warp_columns[1].slider(
        "Warp amount",
        min_value=0,
        max_value=100,
        key=f"{prefix}_slogan_warp_amount",
    )

    if st.button(
        "Reset placement",
        key=f"reset_{prefix}_slogan_controls",
        width="stretch",
    ):
        reset_slogan_editor_controls(prefix)
        st.rerun()


def update_slogan_position_from_click(
    prefix: str,
    anchor_box: tuple[int, int, int, int],
    movement_box: tuple[int, int, int, int],
    preview_image: Image.Image,
    base_art: Image.Image,
    key: str,
    display_width: int | None = None,
) -> None:
    if streamlit_image_coordinates is None:
        st.image(preview_image, width="stretch")
        st.caption("Install `streamlit-image-coordinates` to click directly on the preview.")
        return

    cap = display_width if display_width is not None else SLOGAN_EDITOR_PREVIEW_WIDTH
    click_result = streamlit_image_coordinates(
        preview_image,
        width=min(cap, preview_image.width),
        key=key,
        image_format="PNG",
    )
    if not click_result:
        return
    click_time = int(click_result.get("unix_time", 0))
    last_click_key = f"{prefix}_slogan_last_click_time"
    if click_time and click_time == int(st.session_state.get(last_click_key, 0)):
        return

    display_width = max(1, int(click_result.get("width", preview_image.width)))
    display_height = max(1, int(click_result.get("height", preview_image.height)))
    scale_x = preview_image.width / float(display_width)
    scale_y = preview_image.height / float(display_height)
    click_x = int(round(float(click_result.get("x", 0)) * scale_x))
    click_y = int(round(float(click_result.get("y", 0)) * scale_y))

    placement = build_slogan_placement_settings(prefix)
    transformed_art = transform_slogan_art(
        base_art,
        max_width=max(180, movement_box[2] - movement_box[0]),
        max_height=max(160, movement_box[3] - movement_box[1]),
        placement=placement,
    )
    offset_x_pct, offset_y_pct = placement_from_click(
        anchor_box,
        transformed_art.size,
        click_x,
        click_y,
        movement_bounds=movement_box,
    )
    st.session_state[f"{prefix}_slogan_offset_x_pct"] = offset_x_pct
    st.session_state[f"{prefix}_slogan_offset_y_pct"] = offset_y_pct
    st.session_state[last_click_key] = click_time
    st.rerun()


def render_slogan_preview_card(
    title: str,
    preview_image: Image.Image,
    caption: str,
    prefix: str,
    anchor_box: tuple[int, int, int, int],
    movement_box: tuple[int, int, int, int],
    slogan_art: Image.Image | None,
) -> None:
    with st.container(border=True):
        st.markdown(f"**{title}**")
        # Stretch fills each half-column; fixed-pixel streamlit_image_coordinates caused overflow.
        st.image(preview_image, width="stretch")
        st.caption(caption)
        if slogan_art is not None and streamlit_image_coordinates is not None:
            with st.expander("Click map to nudge slogan", expanded=False):
                update_slogan_position_from_click(
                    prefix=prefix,
                    anchor_box=anchor_box,
                    movement_box=movement_box,
                    preview_image=preview_image,
                    base_art=slogan_art,
                    key=f"{prefix}_slogan_click_target",
                    display_width=SLOGAN_EDITOR_PREVIEW_WIDTH,
                )
        elif slogan_art is not None:
            st.caption(
                "Install `streamlit-image-coordinates` to nudge the slogan by clicking the map."
            )


def build_or_refresh_slogan_graphic(
    api_key: str,
    selected_postcard: FinalPostcardDesign,
    slogan_text: str,
    palette: tuple[str, str, str],
    layout_mode: str,
    letter_spacing: str,
    force: bool = False,
    variant_count: int = 1,
) -> tuple[Image.Image, str, str]:
    signature = build_slogan_graphic_signature(
        selected_postcard,
        slogan_text,
        palette,
        layout_mode,
        letter_spacing,
    )
    cached_art = None if force else load_cached_slogan_graphic(signature)
    if cached_art is not None:
        selected_record = get_selected_slogan_variant_record(signature)
        return (
            cached_art,
            (selected_record or {}).get(
                "prompt",
                st.session_state.get("back_slogan_graphic_prompt", ""),
            ),
            signature,
        )

    if not api_key:
        raise RuntimeError(
            "OPENAI_API_KEY is missing. Add it to your environment before generating slogan art."
        )

    subject_hint = selected_postcard.title or selected_postcard.postcard_code
    slogan_prompt = build_slogan_graphic_prompt(
        slogan_text,
        palette,
        subject_hint=subject_hint,
        layout_mode=layout_mode,
        letter_spacing=letter_spacing,
    )
    client = build_openai_client(api_key)
    normalized_variant_count = max(1, int(variant_count))
    variants: list[tuple[Image.Image, str]] = []
    with tempfile.TemporaryDirectory() as temp_dir:
        temp_dir_path = Path(temp_dir)
        for index in range(1, normalized_variant_count + 1):
            temp_output_path = temp_dir_path / f"slogan_art_{index}.png"
            variant_prompt = slogan_prompt
            if normalized_variant_count > 1:
                variant_prompt = (
                    f"{slogan_prompt}\n\nVariant {index} of {normalized_variant_count}: "
                    "make this option visually distinct from the other variants while preserving the exact slogan words."
                )
            emit_openai_status(
                f"Generating slogan option {index}/{normalized_variant_count}..."
            )
            generate_slogan_graphic_image(client, variant_prompt, temp_output_path)
            with Image.open(temp_output_path) as image:
                variants.append((image.convert("RGBA").copy(), variant_prompt))

    cache_slogan_graphic_variants(variants, signature)
    selected_record = get_selected_slogan_variant_record(signature)
    selected_art = load_cached_slogan_graphic(signature)
    if selected_record is None or selected_art is None:
        raise RuntimeError("Slogan generation finished, but no slogan variant was cached.")
    return selected_art, selected_record["prompt"], signature


def get_pending_field_update_key(field_key: str) -> str:
    return f"{field_key}_pending_update"


def apply_pending_field_update(field_key: str) -> None:
    pending_key = get_pending_field_update_key(field_key)
    if pending_key not in st.session_state:
        return

    st.session_state[field_key] = st.session_state[pending_key]
    del st.session_state[pending_key]


def extract_transcription_text(result: Any) -> str:
    if isinstance(result, str):
        return result.strip()

    text_value = getattr(result, "text", None)
    if isinstance(text_value, str):
        return text_value.strip()

    if hasattr(result, "model_dump"):
        payload = result.model_dump()
        if isinstance(payload, dict):
            dumped_text = payload.get("text")
            if isinstance(dumped_text, str):
                return dumped_text.strip()

    raise ValueError("The transcription response did not include transcript text.")


def transcribe_audio_bytes(
    api_key: str,
    audio_bytes: bytes,
    suffix: str,
    operation_label: str = "Voice transcription",
    max_attempts: int = OPENAI_AUDIO_OPERATION_ATTEMPTS,
) -> str:
    client = build_openai_client(api_key)
    temp_path = Path(tempfile.NamedTemporaryFile(suffix=suffix, delete=False).name)

    try:
        temp_path.write_bytes(audio_bytes)

        def run_transcription() -> Any:
            with temp_path.open("rb") as file_handle:
                return client.audio.transcriptions.create(
                    file=file_handle,
                    model=AUDIO_TRANSCRIPTION_MODEL,
                    response_format="text",
                    timeout=OPENAI_AUDIO_TIMEOUT_SECONDS,
                )

        result = call_openai_with_retry(
            operation_label,
            run_transcription,
            max_attempts=max_attempts,
        )
        transcript = extract_transcription_text(result)
        if not transcript:
            raise ValueError("The microphone recording did not produce any transcript text.")
        return transcript
    finally:
        temp_path.unlink(missing_ok=True)


def transcribe_audio_note(
    api_key: str,
    audio_file: Any,
    operation_label: str = "Voice transcription",
    max_attempts: int = OPENAI_AUDIO_OPERATION_ATTEMPTS,
) -> str:
    suffix = Path(getattr(audio_file, "name", "voice_note.wav")).suffix or ".wav"
    return transcribe_audio_bytes(
        api_key,
        get_audio_file_bytes(audio_file),
        suffix,
        operation_label=operation_label,
        max_attempts=max_attempts,
    )


def get_audio_file_bytes(audio_file: Any) -> bytes:
    if hasattr(audio_file, "getvalue"):
        return audio_file.getvalue()
    if hasattr(audio_file, "read"):
        return audio_file.read()
    raise RuntimeError("Could not read the selected audio file.")


def save_director_prompt_audio_copy(audio_file: Any, audio_bytes: bytes) -> Path:
    briefings_dir = OUTPUTS_VIDEO_DIR / "director_briefings"
    briefings_dir.mkdir(parents=True, exist_ok=True)
    source_name = getattr(audio_file, "name", "director_briefing.wav")
    suffix = Path(source_name).suffix or ".wav"
    base_name = sanitize_filename_base(Path(source_name).stem or "director_briefing")
    timestamp = time.strftime("%Y%m%d_%H%M%S")
    audio_path = briefings_dir / f"{base_name}_{timestamp}{suffix}"
    audio_path.write_bytes(audio_bytes)
    return audio_path


def create_director_audio_chunks(audio_path: Path, working_dir: Path) -> list[Path]:
    try:
        import imageio_ffmpeg
    except ImportError as exc:
        raise RuntimeError(
            "Audio chunking needs imageio-ffmpeg. Run `pip install -r requirements.txt`, then restart Streamlit."
        ) from exc

    chunk_template = working_dir / "director_chunk_%03d.mp3"
    command = [
        imageio_ffmpeg.get_ffmpeg_exe(),
        "-hide_banner",
        "-loglevel",
        "error",
        "-y",
        "-i",
        str(audio_path),
        "-vn",
        "-ac",
        "1",
        "-ar",
        "16000",
        "-b:a",
        "48k",
        "-f",
        "segment",
        "-segment_time",
        str(DIRECTOR_PROMPT_AUDIO_CHUNK_SECONDS),
        "-reset_timestamps",
        "1",
        str(chunk_template),
    ]
    try:
        subprocess.run(
            command,
            check=True,
            capture_output=True,
            text=True,
        )
    except subprocess.CalledProcessError as exc:
        error_output = (exc.stderr or exc.stdout or "").strip()
        raise RuntimeError(f"Could not prepare the audio briefing for transcription. {error_output}") from exc

    chunks = sorted(working_dir.glob("director_chunk_*.mp3"))
    if not chunks:
        raise RuntimeError("Audio chunking finished, but no chunks were created.")
    return chunks


def transcribe_director_prompt_audio(
    api_key: str,
    gemini_api_key: str,
    audio_file: Any,
) -> tuple[str, Path, int]:
    audio_bytes = get_audio_file_bytes(audio_file)
    if len(audio_bytes) > DIRECTOR_PROMPT_MAX_AUDIO_BYTES:
        raise RuntimeError(
            "That audio file is extremely large. Export it as a smaller MP3/M4A or split it into shorter parts, then try again."
        )

    audio_copy_path = save_director_prompt_audio_copy(audio_file, audio_bytes)
    with tempfile.TemporaryDirectory(prefix="director_audio_chunks_") as temp_dir:
        chunk_paths = create_director_audio_chunks(audio_copy_path, Path(temp_dir))
        transcript_parts: list[str] = []
        cloud_errors: list[str] = []
        for index, chunk_path in enumerate(chunk_paths, start=1):
            emit_openai_status(f"Transcribing audio chunk {index}/{len(chunk_paths)}...")
            chunk_label = f"Director prompt audio chunk {index}/{len(chunk_paths)} transcription"
            transcript_part = ""
            openai_curl_error: Exception | None = None
            if api_key:
                try:
                    transcript_part = transcribe_audio_path_with_openai_curl(
                        api_key,
                        chunk_path,
                        chunk_label,
                    )
                except Exception as exc:
                    openai_curl_error = exc

            if not transcript_part:
                if not gemini_api_key:
                    cloud_errors.append(f"{chunk_label}: OpenAI curl failed: {openai_curl_error}")
                    break
                emit_openai_status(f"{chunk_label} failed through curl. Trying Gemini fallback...")
                try:
                    transcript_part = transcribe_audio_chunk_with_gemini(
                        gemini_api_key,
                        chunk_path.read_bytes(),
                        f"Gemini {chunk_label}",
                    )
                except Exception as gemini_error:
                    cloud_errors.append(
                        f"{chunk_label}: OpenAI curl failed: {openai_curl_error}; Gemini failed: {gemini_error}"
                    )
                    break
            if transcript_part:
                transcript_parts.append(transcript_part)

        if cloud_errors or (not transcript_parts and not api_key and not gemini_api_key):
            emit_openai_status("Cloud transcription failed. Switching to local Whisper fallback...")
            transcript = transcribe_audio_path_with_local_whisper(audio_copy_path)
            return transcript, audio_copy_path, 1

    transcript = "\n\n".join(transcript_parts).strip()
    if not transcript:
        raise RuntimeError("The audio briefing was processed, but no transcript text came back.")
    return transcript, audio_copy_path, len(transcript_parts)


def build_video_animation_prompt_from_transcript(
    api_key: str,
    transcript: str,
    context: dict[str, Any],
) -> str:
    client = build_openai_client(api_key)
    system_prompt, user_prompt = get_video_director_prompt_messages(transcript, context)
    response = call_openai_with_retry(
        "Video prompt builder",
        lambda: client.chat.completions.create(
            model=VIDEO_PROMPT_BUILDER_MODEL,
            messages=[
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
            temperature=0.35,
        ),
        max_attempts=OPENAI_IMAGE_OPERATION_ATTEMPTS,
    )
    prompt_text = response.choices[0].message.content if response.choices else ""
    prompt_text = (prompt_text or "").strip().strip('"')
    if not prompt_text:
        raise RuntimeError("The prompt builder did not return a usable prompt.")
    return prompt_text


def get_video_director_prompt_messages(
    transcript: str,
    context: dict[str, Any],
) -> tuple[str, str]:
    asset_type = context.get("asset_type", "Postcard")
    ar_safe = "on" if context.get("ar_safe_framing") else "off"
    intense = "on" if context.get("intense_ar_animation") else "off"
    for_grok = context.get("video_provider") == "xAI"
    if for_grok:
        system_prompt = (
            "You are a senior AR animation prompt director. "
            "Turn a spoken creative brief into ONE compact production prompt for xAI Grok Video. "
            "Grok follows short, concrete, visual sentences better than long essays. "
            "Do not include markdown, bullets, quotation marks, or labels. Return only the final prompt."
        )
        user_prompt = (
            "Create one animation prompt from this transcript.\n\n"
            f"Asset type: {asset_type}\n"
            f"Selected source: {context.get('source_label', 'selected design')}\n"
            f"Motion level: {context.get('motion_intensity', 'Medium')}\n"
            f"Loop mode: {'on' if context.get('loop_mode') else 'off'}\n"
            f"AR safe framing: {ar_safe}\n"
            f"Intense AR Animation: {intense}\n\n"
            "Rules for Grok:\n"
            "- Total length 70-120 words. One or two short paragraphs maximum.\n"
            "- Open with the single most important motion; add at most one secondary beat.\n"
            "- If AR safe framing is on, state clearly that the postcard/sticker plate never scales, "
            "stretches, warps, or drifts — only inner content or approved breakout effects move.\n"
            "- If Intense AR Animation is on, subject/effects may leave the artwork edge; the printed "
            "plate itself still must not stretch or slide.\n"
            "- Do not mention chroma key, purple screen, camera locks, or tripod — the app adds those.\n"
            "- No UI, subtitles, watermarks, or extra text.\n\n"
            f"Transcript:\n{transcript.strip()}"
        )
    else:
        system_prompt = (
            "You are a senior AR animation prompt director for postcard and sticker animations. "
            "Turn a messy spoken creative brief into one polished prompt for a video generation model. "
            "The prompt must be specific, visual, production-ready, and easy for Sora or Veo to follow. "
            "Preserve the user's intent, but remove hesitation, contradictions, filler, and rambling. "
            "Do not include markdown, bullets, quotation marks, labels, or explanations. Return only the final prompt."
        )
        user_prompt = (
            "Create one strong animation prompt from this spoken transcript.\n\n"
            f"Asset type: {asset_type}\n"
            f"Selected source: {context.get('source_label', 'selected design')}\n"
            f"Motion level: {context.get('motion_intensity', 'Medium')}\n"
            f"Camera motion: {context.get('camera_motion', 'None')}\n"
            f"Chroma key color: {context.get('chroma_key_color', 'Green')}\n"
            f"Loop mode: {'on' if context.get('loop_mode') else 'off'}\n"
            f"AR safe framing: {ar_safe}\n"
            f"Intense AR Animation: {intense}\n\n"
            "Rules:\n"
            "- If AR safe framing is on, explicitly keep the postcard or sticker locked in size, position, silhouette, proportions, and tracking shape.\n"
            "- If Intense AR Animation is on, include big action emerging outside the frame while preserving the locked design/sticker itself.\n"
            "- If loop mode is on, make the motion loop-friendly.\n"
            "- Keep the prompt focused on animation direction, not printing instructions.\n"
            "- Mention no UI, no subtitles, no watermarks, and no extra captions.\n"
            "- Keep it between 120 and 220 words.\n\n"
            f"Transcript:\n{transcript.strip()}"
        )
    return system_prompt, user_prompt


def call_google_with_retry(
    operation_label: str,
    operation: Callable[[], Any],
    max_attempts: int = 4,
) -> Any:
    last_exc: Exception | None = None
    for attempt in range(1, max_attempts + 1):
        try:
            return operation()
        except Exception as exc:
            last_exc = exc
            if attempt >= max_attempts:
                raise RuntimeError(
                    f"{operation_label} failed after {max_attempts} attempts. {exc}"
                ) from exc
            emit_openai_status(f"{operation_label} hit a temporary issue. Retrying {attempt}/{max_attempts - 1}...")
            time.sleep(OPENAI_RETRY_BASE_DELAY_SECONDS * attempt)
    if last_exc is not None:
        raise last_exc


def get_gemini_response_text(response: Any) -> str:
    text_value = getattr(response, "text", None)
    if isinstance(text_value, str) and text_value.strip():
        return text_value.strip()
    if hasattr(response, "model_dump"):
        payload = response.model_dump()
        if isinstance(payload, dict):
            candidates = payload.get("candidates") or []
            for candidate in candidates:
                content = candidate.get("content", {}) if isinstance(candidate, dict) else {}
                parts = content.get("parts", []) if isinstance(content, dict) else []
                text_parts = [part.get("text", "") for part in parts if isinstance(part, dict)]
                text = "\n".join(part for part in text_parts if part).strip()
                if text:
                    return text
    raise RuntimeError("Gemini did not return text.")


def transcribe_audio_chunk_with_gemini(
    gemini_api_key: str,
    audio_bytes: bytes,
    chunk_label: str,
) -> str:
    try:
        from google import genai
        from google.genai import types
    except ImportError as exc:
        raise RuntimeError(
            "Gemini transcription needs the Google GenAI SDK. Run `pip install -r requirements.txt`, then restart Streamlit."
        ) from exc

    client = genai.Client(api_key=gemini_api_key)
    prompt = (
        "Transcribe this audio briefing accurately into plain text. "
        "Preserve the speaker's creative intent, but do not summarize or rewrite it yet."
    )
    response = call_google_with_retry(
        chunk_label,
        lambda: client.models.generate_content(
            model=GEMINI_DIRECTOR_PROMPT_MODEL,
            contents=[
                prompt,
                types.Part.from_bytes(data=audio_bytes, mime_type="audio/mp3"),
            ],
        ),
        max_attempts=4,
    )
    return get_gemini_response_text(response)


def transcribe_audio_path_with_openai_curl(
    api_key: str,
    audio_path: Path,
    operation_label: str,
    max_attempts: int = DIRECTOR_PROMPT_AUDIO_OPERATION_ATTEMPTS,
) -> str:
    if not api_key:
        raise RuntimeError("OPENAI_API_KEY is missing.")
    last_error = ""
    for attempt in range(1, max_attempts + 1):
        command = [
            "curl",
            "--silent",
            "--show-error",
            "--fail-with-body",
            "--max-time",
            str(OPENAI_AUDIO_TIMEOUT_SECONDS),
            "https://api.openai.com/v1/audio/transcriptions",
            "-H",
            f"Authorization: Bearer {api_key}",
            "-F",
            f"file=@{audio_path}",
            "-F",
            f"model={AUDIO_TRANSCRIPTION_MODEL}",
            "-F",
            "response_format=text",
        ]
        result = subprocess.run(
            command,
            check=False,
            capture_output=True,
            text=True,
        )
        transcript = (result.stdout or "").strip()
        if result.returncode == 0 and transcript:
            return transcript
        last_error = (result.stderr or result.stdout or "").strip()
        if attempt < max_attempts:
            emit_openai_status(f"{operation_label} failed through curl. Retrying {attempt}/{max_attempts - 1}...")
            time.sleep(OPENAI_RETRY_BASE_DELAY_SECONDS * attempt)

    raise RuntimeError(f"{operation_label} failed through curl after {max_attempts} attempts. {last_error}")


def transcribe_audio_path_with_local_whisper(audio_path: Path) -> str:
    try:
        from faster_whisper import WhisperModel
    except ImportError as exc:
        raise RuntimeError(
            "Local transcription fallback needs faster-whisper. Run `pip install -r requirements.txt`, then restart Streamlit."
        ) from exc

    emit_openai_status("Using local Whisper transcription fallback...")
    model = WhisperModel(LOCAL_WHISPER_MODEL, device="cpu", compute_type="int8")
    segments, _info = model.transcribe(
        str(audio_path),
        vad_filter=True,
        beam_size=5,
    )
    transcript = " ".join(segment.text.strip() for segment in segments if segment.text.strip()).strip()
    if not transcript:
        raise RuntimeError("Local Whisper did not return any transcript text.")
    return transcript


def build_video_animation_prompt_from_transcript_with_gemini(
    gemini_api_key: str,
    transcript: str,
    context: dict[str, Any],
) -> str:
    try:
        from google import genai
    except ImportError as exc:
        raise RuntimeError(
            "Gemini prompt building needs the Google GenAI SDK. Run `pip install -r requirements.txt`, then restart Streamlit."
        ) from exc

    system_prompt, user_prompt = get_video_director_prompt_messages(transcript, context)
    client = genai.Client(api_key=gemini_api_key)
    response = call_google_with_retry(
        "Gemini Director Prompt Builder",
        lambda: client.models.generate_content(
            model=GEMINI_DIRECTOR_PROMPT_MODEL,
            contents=[f"{system_prompt}\n\n{user_prompt}"],
        ),
        max_attempts=4,
    )
    prompt_text = get_gemini_response_text(response).strip().strip('"')
    if not prompt_text:
        raise RuntimeError("Gemini did not return a usable production prompt.")
    return prompt_text


def build_video_animation_prompt_from_transcript_locally(
    transcript: str,
    context: dict[str, Any],
) -> str:
    clean_transcript = " ".join(transcript.split())
    if len(clean_transcript) > 1800:
        clean_transcript = f"{clean_transcript[:1800].rstrip()}..."

    asset_type = context.get("asset_type", "Postcard")
    source_label = context.get("source_label", "selected design")
    motion_level = context.get("motion_intensity", "Medium")
    camera_motion = context.get("camera_motion", "None")
    chroma_key_color = context.get("chroma_key_color", "Super light gray")
    loop_note = (
        "Make the ending return naturally to the starting pose so the animation can loop smoothly."
        if context.get("loop_mode")
        else "The animation can have a clear beginning, middle, and ending instead of looping."
    )
    ar_safe_note = (
        "Keep the postcard or sticker locked in the exact same size, position, silhouette, proportions, and tracking shape; do not zoom, scale, warp, crop, tilt, or move the asset itself."
        if context.get("ar_safe_framing")
        else "Keep the design recognizable while allowing natural animation movement."
    )
    intense_note = (
        "Use intense AR action with energetic elements emerging beyond the asset into the surrounding chroma-key space while preserving the locked asset itself."
        if context.get("intense_ar_animation")
        else "Keep the action controlled, readable, and focused around the asset."
    )

    return (
        f"Create an AR animation for the {asset_type.lower()} source `{source_label}`. "
        f"Use this creative direction from the spoken brief: {clean_transcript} "
        f"Motion intensity: {motion_level}. Camera motion: {camera_motion}. "
        f"The surrounding stage uses {chroma_key_color} chroma-key background that should stay clean and removable. "
        f"{ar_safe_note} {intense_note} {loop_note} "
        "Animate only the intended artwork details and effects; do not add subtitles, UI elements, watermarks, captions, extra text, or unrelated objects. "
        "Make the animation feel polished, intentional, high-energy where appropriate, and production-ready for a MyWebAR-style postcard or sticker activation."
    )


def render_video_director_prompt_result_panel(generated_prompt: str) -> None:
    if not generated_prompt:
        return

    st.session_state.video_director_prompt_error = ""
    st.markdown("#### Production prompt")
    st.success("Production prompt built. Copy it below or use it directly as the Animation prompt.")

    audio_copy_path = st.session_state.get("video_director_prompt_audio_copy_path", "")
    if audio_copy_path:
        st.caption(f"Saved briefing audio copy: `{audio_copy_path}`")
    chunk_count = st.session_state.get("video_director_prompt_chunk_count", 0)
    if chunk_count:
        st.caption(f"Transcribed in {chunk_count} audio pass(es).")

    prompt_path = OUTPUTS_VIDEO_DIR / "latest_director_prompt.txt"
    try:
        prompt_path.write_text(generated_prompt, encoding="utf-8")
        st.caption(f"Also saved to `{prompt_path}`")
    except Exception:
        pass

    st.text_area(
        "Copy-ready production prompt",
        value=generated_prompt,
        height=230,
        key=f"video_director_prompt_copy_area_{abs(hash(generated_prompt))}",
        help="Click inside this box, select all, and copy. The same prompt is also saved as a text file.",
    )

    st.download_button(
        "Download prompt as text",
        data=generated_prompt,
        file_name="animation_production_prompt.txt",
        mime="text/plain",
        width="stretch",
        key=f"video_director_prompt_download_{abs(hash(generated_prompt))}",
    )

    button_columns = st.columns(3, gap="medium")
    if button_columns[0].button("Use as animation prompt", width="stretch"):
        st.session_state[get_pending_field_update_key("video_prompt")] = generated_prompt
        st.rerun()
    if button_columns[1].button("Append to animation prompt", width="stretch"):
        existing_text = st.session_state.get("video_prompt", "").strip()
        next_text = f"{existing_text}\n\n{generated_prompt}" if existing_text else generated_prompt
        st.session_state[get_pending_field_update_key("video_prompt")] = next_text
        st.rerun()
    if button_columns[2].button("Clear built prompt", width="stretch"):
        st.session_state.video_director_prompt_output = ""
        st.session_state.video_director_prompt_transcript = ""
        st.rerun()

    with st.expander("Transcript", expanded=False):
        st.write(st.session_state.get("video_director_prompt_transcript", ""))


def generate_animation_ideas(
    api_key: str,
    postcard_image: "Image.Image",
) -> list[dict[str, str]]:
    """Call GPT-4o vision with the postcard image and return 4 idea dicts.

    Each dict has keys: ``title``, ``hook``, ``prompt``.
    Raises RuntimeError on API failure or bad JSON.
    """
    import openai as _openai
    from io import BytesIO as _BytesIO

    # Encode postcard as a small JPEG so the payload stays fast.
    buf = _BytesIO()
    img = postcard_image.convert("RGB")
    # Resize to max 800px on the longest side — enough detail for idea gen.
    max_side = 800
    w, h = img.size
    if max(w, h) > max_side:
        scale = max_side / max(w, h)
        img = img.resize((int(w * scale), int(h * scale)), Image.LANCZOS)
    img.save(buf, format="JPEG", quality=88, optimize=True)
    b64 = base64.b64encode(buf.getvalue()).decode("ascii")
    data_uri = f"data:image/jpeg;base64,{b64}"

    client = _openai.OpenAI(api_key=api_key)
    response = client.chat.completions.create(
        model=ANIMATION_IDEA_GEN_MODEL,
        max_tokens=1600,
        temperature=1.1,
        messages=[
            {"role": "system", "content": ANIMATION_IDEA_GEN_SYSTEM},
            {
                "role": "user",
                "content": [
                    {
                        "type": "image_url",
                        "image_url": {"url": data_uri, "detail": "high"},
                    },
                    {
                        "type": "text",
                        "text": (
                            "Look carefully at this postcard. Identify the exact subjects, "
                            "people, creatures, and scene elements you see. "
                            "Generate 4 animation directions for this specific artwork. "
                            "Reference the actual visible subjects by what they look like. "
                            "Return ONLY the JSON array — no other text."
                        ),
                    },
                ],
            },
        ],
    )
    raw = (response.choices[0].message.content or "").strip()
    # Strip markdown fences if the model wraps them anyway.
    if raw.startswith("```"):
        raw = raw.split("```")[1]
        if raw.startswith("json"):
            raw = raw[4:]
    raw = raw.strip()
    try:
        ideas = json.loads(raw)
    except Exception as exc:
        raise RuntimeError(f"Could not parse animation ideas JSON: {exc}\n\nRaw:\n{raw}") from exc
    if not isinstance(ideas, list) or not ideas:
        raise RuntimeError(f"Expected a list of ideas, got: {type(ideas)}")
    # Normalise keys so missing fields don't break the UI.
    out: list[dict[str, str]] = []
    for item in ideas[:4]:
        if not isinstance(item, dict):
            continue
        out.append(
            {
                "title": str(item.get("title", "Untitled idea")),
                "hook": str(item.get("hook", "")),
                "prompt": str(item.get("prompt", "")),
            }
        )
    if not out:
        raise RuntimeError("Model returned no usable ideas.")
    return out


def render_animation_idea_generator(
    api_key: str,
    postcard_image: "Image.Image | None",
    source_id: str = "",
) -> None:
    """Animation Idea Generator panel.

    Replaces the old Director Prompt Builder.  Uses GPT-4o vision to look at
    the postcard and brainstorm 3 funny, wow-factor AR animation concepts.
    Each idea can be sent directly to the animation prompt with one click.
    """
    ideas: list[dict[str, str]] = st.session_state.get("animation_ideas_list", [])
    stale = (
        bool(ideas)
        and bool(source_id)
        and st.session_state.get("animation_ideas_source_id", "") != source_id
    )

    with st.expander(
        "Animation Idea Generator",
        expanded=bool(ideas),
    ):
        st.caption(
            "AI looks at your postcard and dreams up 4 funny, wow-factor animation ideas. "
            "Pick one and it'll drop straight into the prompt — then hit **Generate Video**."
        )

        if stale:
            st.info("The postcard changed — regenerate to get ideas for the new one.")

        if not api_key:
            st.warning("OpenAI API key required for Idea Generator.")
            return

        btn_label = "Regenerate ideas" if ideas else "Generate animation ideas"
        if st.button(btn_label, type="primary", width="stretch", disabled=postcard_image is None):
            if postcard_image is None:
                st.warning("Select a postcard source first.")
            else:
                with cool_loading("Dreaming up animation ideas…", kind="prompt"):
                    try:
                        new_ideas = generate_animation_ideas(api_key, postcard_image)
                        st.session_state.animation_ideas_list = new_ideas
                        st.session_state.animation_ideas_source_id = source_id
                        st.session_state.animation_ideas_error = ""
                        ideas = new_ideas
                    except Exception as exc:
                        st.session_state.animation_ideas_error = str(exc)
                        st.error(f"Idea Generator failed: {exc}")

        err = st.session_state.get("animation_ideas_error", "")
        if err and not ideas:
            st.error(f"Idea Generator: {err}")

        if ideas:
            st.markdown("---")
            # 2×2 card grid — easier to scan than 4 narrow columns
            row1_cols = st.columns(2, gap="medium")
            row2_cols = st.columns(2, gap="medium")
            grid = [row1_cols[0], row1_cols[1], row2_cols[0], row2_cols[1]]
            for i, (col, idea) in enumerate(zip(grid, ideas)):
                with col:
                    with st.container(border=True):
                        label = f"**{i + 1}. {idea['title']}**"
                        st.markdown(label)
                        if idea.get("hook"):
                            st.caption(idea["hook"])
                        if st.button(
                            "Use this idea →",
                            key=f"animation_idea_use_{i}_{abs(hash(idea['prompt']))}",
                            type="secondary",
                            width="stretch",
                        ):
                            st.session_state[get_pending_field_update_key("video_prompt")] = idea["prompt"]
                            st.rerun()


def generate_slogan_ideas(
    api_key: str,
    postcard_image: "Image.Image",
) -> list[dict[str, str]]:
    """Call GPT-4o vision with the postcard image and return 6 slogan dicts.

    Each dict has keys ``slogan`` and ``vibe``.  Raises ``RuntimeError`` on
    API failure or unparseable JSON.
    """
    import openai as _openai
    from io import BytesIO as _BytesIO

    buf = _BytesIO()
    img = postcard_image.convert("RGB")
    max_side = 800
    w, h = img.size
    if max(w, h) > max_side:
        scale = max_side / max(w, h)
        img = img.resize((int(w * scale), int(h * scale)), Image.LANCZOS)
    img.save(buf, format="JPEG", quality=88, optimize=True)
    b64 = base64.b64encode(buf.getvalue()).decode("ascii")
    data_uri = f"data:image/jpeg;base64,{b64}"

    client = _openai.OpenAI(api_key=api_key)
    response = client.chat.completions.create(
        model=SLOGAN_IDEA_GEN_MODEL,
        # Slogans are short — 6 short JSON objects fit easily under 600
        # tokens, but bumping to 1200 leaves headroom for longer "vibe"
        # descriptors and prevents accidental truncation.
        max_tokens=1200,
        # Higher temperature pushes the model toward more varied wordplay
        # and stops the same "Sandy Vibes" / "Beach Days" lines coming
        # back across regenerations.
        temperature=1.15,
        messages=[
            {"role": "system", "content": SLOGAN_IDEA_GEN_SYSTEM},
            {
                "role": "user",
                "content": [
                    {
                        "type": "image_url",
                        "image_url": {"url": data_uri, "detail": "high"},
                    },
                    {
                        "type": "text",
                        "text": (
                            "Look carefully at this postcard. Note the exact "
                            "subjects, setting, and mood. Brainstorm 6 short "
                            "souvenir slogans that fit THIS specific artwork — "
                            "not generic Florida copy. Vary the tone across the "
                            "6 (pun, sweet, retro, cheeky, classic, bold). "
                            "Return ONLY the JSON array — no other text."
                        ),
                    },
                ],
            },
        ],
    )
    raw = (response.choices[0].message.content or "").strip()
    if raw.startswith("```"):
        raw = raw.split("```")[1]
        if raw.startswith("json"):
            raw = raw[4:]
    raw = raw.strip()
    try:
        ideas = json.loads(raw)
    except Exception as exc:
        raise RuntimeError(
            f"Could not parse slogan ideas JSON: {exc}\n\nRaw:\n{raw}"
        ) from exc
    if not isinstance(ideas, list) or not ideas:
        raise RuntimeError(f"Expected a list of slogans, got: {type(ideas)}")
    out: list[dict[str, str]] = []
    for item in ideas[:6]:
        if isinstance(item, dict):
            slogan = str(item.get("slogan", "")).strip().strip('"').strip("'")
            vibe = str(item.get("vibe", "")).strip()
        elif isinstance(item, str):
            slogan = item.strip().strip('"').strip("'")
            vibe = ""
        else:
            continue
        if not slogan:
            continue
        out.append({"slogan": slogan, "vibe": vibe})
    if not out:
        raise RuntimeError("Model returned no usable slogans.")
    return out


def render_slogan_idea_generator(
    api_key: str,
    postcard_image: "Image.Image | None",
    target_field_key: str,
    source_id: str = "",
) -> None:
    """Slogan Idea Generator panel.

    Looks at the postcard image with GPT-4o vision and brainstorms 6 short
    souvenir-style slogans.  Each slogan has a one-click "Use this slogan"
    button that drops the text into the slogan input bound to
    ``target_field_key`` (e.g. ``"ar_finalize_slogan"``) via the standard
    pending-field-update plumbing.

    The generator caches its output in session state per ``source_id`` so
    swapping postcards forces a regenerate, and rapid hits of the
    Regenerate button on the same card give back fresh suggestions.
    """
    ideas: list[dict[str, str]] = st.session_state.get("slogan_ideas_list", [])
    stale = (
        bool(ideas)
        and bool(source_id)
        and st.session_state.get("slogan_ideas_source_id", "") != source_id
    )

    with st.expander("💬 Slogan Idea Generator", expanded=False):
        st.caption(
            "AI looks at the postcard and brainstorms 6 short, souvenir-ready "
            "slogans that fit *this* artwork. Hit Regenerate as many times as "
            "you want — each round mixes new wordplay, sweet, retro, and "
            "cheeky angles."
        )

        if not api_key:
            st.warning("OpenAI API key required for the Slogan Idea Generator.")
            return

        if stale:
            st.info("Postcard changed — regenerate to get slogans for the new design.")

        btn_label = "Regenerate slogans" if ideas else "Generate slogan ideas"
        if st.button(
            btn_label,
            key=f"slogan_idea_gen_btn_{target_field_key}",
            type="primary",
            width="stretch",
            disabled=postcard_image is None,
        ):
            if postcard_image is None:
                st.warning("Pick a postcard first.")
            else:
                with cool_loading("Brainstorming slogans…", kind="slogan"):
                    try:
                        new_ideas = generate_slogan_ideas(api_key, postcard_image)
                        st.session_state.slogan_ideas_list = new_ideas
                        st.session_state.slogan_ideas_source_id = source_id
                        st.session_state.slogan_ideas_error = ""
                        ideas = new_ideas
                    except Exception as exc:
                        st.session_state.slogan_ideas_error = str(exc)
                        st.error(f"Slogan generator failed: {exc}")

        err = st.session_state.get("slogan_ideas_error", "")
        if err and not ideas:
            st.error(f"Slogan generator: {err}")

        if ideas:
            st.markdown("---")
            # Render in a 2×3 grid (3 rows of 2). Each card shows the slogan
            # in big readable text + a one-line vibe descriptor + the
            # "Use this slogan" button.  Clicking the button stamps the
            # slogan into the bound text_area via the pending pattern.
            for row_start in range(0, len(ideas), 2):
                row_cols = st.columns(2, gap="medium")
                for col_idx, idea in enumerate(ideas[row_start : row_start + 2]):
                    with row_cols[col_idx]:
                        with st.container(border=True):
                            st.markdown(
                                f"<div style='font-size:1.05rem;font-weight:600;"
                                f"line-height:1.25;margin-bottom:4px;'>"
                                f"{idea['slogan']}</div>",
                                unsafe_allow_html=True,
                            )
                            if idea.get("vibe"):
                                st.caption(idea["vibe"])
                            btn_key = (
                                f"slogan_idea_use_{target_field_key}_"
                                f"{row_start + col_idx}_"
                                f"{abs(hash(idea['slogan']))}"
                            )
                            if st.button(
                                "Use this slogan →",
                                key=btn_key,
                                type="secondary",
                                width="stretch",
                            ):
                                st.session_state[
                                    get_pending_field_update_key(target_field_key)
                                ] = idea["slogan"]
                                st.rerun()


def render_video_director_prompt_builder(
    api_key: str,
    gemini_api_key: str,
    context: dict[str, Any],
) -> None:
    generated_this_run = ""
    with st.expander(
        "Director Prompt Builder",
        expanded=bool(st.session_state.get("video_director_prompt_output", "")),
    ):
        st.caption(
            "Talk through the animation for a few minutes. The app will transcribe it and rewrite it into a clean production prompt."
        )
        if context.get("video_provider") == "xAI":
            st.caption(
                "Grok is selected — the director output is intentionally **shorter** (about one paragraph), "
                "which tends to track better than a long Sora-style brief."
        )
        input_tabs = st.tabs(["Record", "Upload audio"])
        with input_tabs[0]:
            recorded_audio = st.audio_input(
                "Long-form animation brief",
                key="video_director_prompt_audio",
                width="stretch",
            )
        with input_tabs[1]:
            uploaded_audio = st.file_uploader(
                "Upload a saved briefing",
                type=["wav", "mp3", "m4a", "mp4", "mpeg", "mpga", "webm", "ogg"],
                key="video_director_prompt_audio_upload",
                help="Use this if you already recorded a longer briefing outside the app.",
            )
        audio_file = uploaded_audio or recorded_audio
        if st.button("Build production prompt", type="secondary", width="stretch"):
            try:
                if audio_file is None:
                    raise RuntimeError("Record or upload your animation brief first.")
                with cool_loading("Transcribing and building the animation prompt…", kind="prompt"):
                    transcript, audio_copy_path, chunk_count = transcribe_director_prompt_audio(
                        api_key,
                        gemini_api_key,
                        audio_file,
                    )
                    try:
                        if not api_key:
                            raise RuntimeError("OPENAI_API_KEY is missing.")
                        production_prompt = build_video_animation_prompt_from_transcript(
                            api_key,
                            transcript,
                            context,
                        )
                    except Exception as openai_prompt_error:
                        if gemini_api_key:
                            emit_openai_status("OpenAI prompt builder failed. Trying Gemini fallback...")
                            try:
                                production_prompt = build_video_animation_prompt_from_transcript_with_gemini(
                                    gemini_api_key,
                                    transcript,
                                    context,
                                )
                            except Exception as gemini_prompt_error:
                                emit_openai_status(
                                    "Cloud prompt builders failed. Using local prompt fallback..."
                                )
                                production_prompt = build_video_animation_prompt_from_transcript_locally(
                                    transcript,
                                    context,
                                )
                        else:
                            emit_openai_status("OpenAI prompt builder failed. Using local prompt fallback...")
                            production_prompt = build_video_animation_prompt_from_transcript_locally(
                                transcript,
                                context,
                            )
                st.session_state.video_director_prompt_transcript = transcript
                st.session_state.video_director_prompt_output = production_prompt
                st.session_state.video_director_prompt_audio_copy_path = str(audio_copy_path.resolve())
                st.session_state.video_director_prompt_chunk_count = chunk_count
                st.session_state[get_pending_field_update_key("video_prompt")] = production_prompt
                generated_this_run = production_prompt
                st.session_state.status_message = "Built a production animation prompt."
                st.session_state.status_level = "success"
            except Exception as exc:
                st.session_state.video_director_prompt_error = str(exc)
                st.session_state.status_message = f"Director prompt builder failed: {exc}"
                st.session_state.status_level = "error"
                st.error(st.session_state.status_message)

        prompt_error = st.session_state.get("video_director_prompt_error", "")
        if prompt_error and not generated_this_run:
            st.error(f"Director prompt builder failed: {prompt_error}")

        generated_prompt = generated_this_run or st.session_state.get("video_director_prompt_output", "")

    render_video_director_prompt_result_panel(
        generated_this_run or st.session_state.get("video_director_prompt_output", "")
    )


_PREPARE_PROMPT_SYSTEM: dict[str, str] = {
    "image_design": (
        "You are a professional AI prompt engineer specializing in souvenir postcard artwork. "
        "Rewrite the user's raw concept into a polished, specific prompt for an AI image generation model (OpenAI gpt-image-1). "
        "Keep the user's original concept and intent intact, but make every detail concrete and vivid: "
        "describe the exact subject, its pose and defining details; the scene, setting, and background elements; "
        "the lighting quality, color palette, and mood; the visual style and composition approach. "
        "Remove vague or ambiguous language. Write in the imperative, describing exactly what should appear in the image. "
        "Output only the optimized prompt text — no explanations, no preamble, no quotes."
    ),
    "image_variation": (
        "You are a professional AI prompt engineer. The user wants to create a variation of an existing souvenir postcard image. "
        "Rewrite their raw variation instructions into precise, specific directions for an AI image variation model (OpenAI gpt-image-1). "
        "Clearly specify what should change versus what must remain the same. "
        "Be concrete about colors, composition, style elements, and subject details. "
        "Replace vague language with specific visual terms. "
        "Output only the optimized instructions — no explanations, no preamble."
    ),
    "image_edit": (
        "You are a professional AI prompt engineer. The user wants to edit an existing souvenir postcard image. "
        "Rewrite their raw edit instructions into a precise prompt for an AI image editing model (OpenAI gpt-image-1). "
        "Clearly state what should change and exactly how it should look after the edit. "
        "Specify what must be preserved and left unchanged. "
        "Use concrete visual language: colors, shapes, textures, and positions. Remove ambiguous phrasing. "
        "Output only the optimized edit instructions — no explanations, no preamble."
    ),
    "video_animation": (
        "You are a professional AI prompt engineer specializing in short-form AI video animation for AR postcards. "
        "Rewrite the user's raw animation idea into a director-ready prompt for an AI video generation model. "
        "CRITICAL AR RULE: The postcard/sticker must be treated as a frozen, static plate — a fixed AR tracking anchor. "
        "The camera must be completely locked (no zoom, no Ken Burns, no pan, no drift, no dolly, no scale change). "
        "Only elements INSIDE the artwork or effects emerging from it may animate; the postcard rectangle itself "
        "must never move, resize, rotate, reframe, or shift position on screen in any frame. "
        "Describe what moves inside the artwork and what effects emerge, but always reinforce that the outer frame is static. "
        "Include atmospheric detail: lighting changes, particle effects, water ripples, wind, glow, etc. "
        "Use strong action verbs and be precise about timing ('at the opening frame', 'gradually over two seconds', 'at the peak'). "
        "Remove vague language; make every element concrete and actionable for the model. "
        "Keep the total prompt under 3500 characters to stay within API limits. "
        "Output only the optimized animation prompt — no explanations, no preamble."
    ),
    "video_animation_seedance": (
        "You are a prompt engineer specializing in ByteDance Seedance 2.0 image-to-video generation. "
        "Seedance 2.0 is extremely literal and responsive — vague language causes drift and artifacts. "
        "Rewrite the user's raw animation idea into a concise, structured Seedance 2.0 prompt.\n\n"
        "CRITICAL RULES:\n"
        "- Output MUST be 30-80 words maximum. Shorter is always better. One to two sentences often outperform paragraphs.\n"
        "- Structure: Subject description → Action with pace/timing → Style with lighting/color.\n"
        "- Use precise action verbs with duration and direction cues: "
        "'slow ripple for 3 seconds', 'gentle drift leftward', 'subtle glow pulses twice'.\n"
        "- Every motion MUST have pace, direction, and boundary. Unbounded motion causes drift.\n"
        "- Pick ONE primary visual style and reinforce with 2-3 concrete cues "
        "(e.g. 'cinematic, soft contrast, warm grade, filmic grain').\n"
        "- End with 2-3 targeted constraints: "
        "'no identity drift, no sudden zoom, no text overlays, maintain anatomy'.\n"
        "- NEVER use vague words: 'cool', 'nice', 'interesting', 'come alive', 'magical', 'beautiful'. "
        "Replace every one with a specific visual description.\n"
        "- NEVER overload with multiple simultaneous complex actions. One primary motion plus one secondary max.\n"
        "- DO NOT include any camera movement, AR framing, chroma key, or postcard lock instructions "
        "— those are added automatically in a separate layer.\n"
        "- Focus ONLY on what animates inside the artwork and what effects emerge from it.\n"
        "- Add 'cinematic' or '4K' as a quality booster at the end.\n"
        "- For smoother motion, prefer 'slow motion' phrasing over fast actions.\n\n"
        "Output only the optimized animation direction — no explanations, no preamble, no quotes. "
        "Keep it under 400 characters total."
    ),
    "video_animation_grok": (
        "You rewrite animation ideas for xAI Grok Video (image-to-video). "
        "Grok follows SHORT, concrete, visual directions much better than long essays.\n\n"
        "Rules:\n"
        "- Output 40-90 words. One tight paragraph preferred.\n"
        "- State ONE primary motion with timing, then at most ONE secondary detail.\n"
        "- Use specific verbs and materials (paddle dips, ripples spread, light flickers on water).\n"
        "- DO NOT mention camera, zoom, chroma key, purple screen, AR, or postcard framing — "
        "those are injected separately by the app.\n"
        "- DO NOT use filler: magical, beautiful, amazing, epic, cinematic journey, come alive.\n"
        "- No markdown, bullets, quotes, or preamble.\n\n"
        "Output only the rewritten direction."
    ),
}


def optimize_prompt_for_ai(api_key: str, raw_prompt: str, context: str) -> str:
    from openai import OpenAI as _OAI
    client = _OAI(api_key=api_key)
    system = _PREPARE_PROMPT_SYSTEM.get(context, _PREPARE_PROMPT_SYSTEM["image_design"])
    is_seedance = context == "video_animation_seedance"
    is_grok_vid = context == "video_animation_grok"
    response = client.chat.completions.create(
        model="gpt-4o-mini",
        messages=[
            {"role": "system", "content": system},
            {"role": "user", "content": raw_prompt},
        ],
        temperature=0.6 if is_seedance else (0.45 if is_grok_vid else 0.7),
        max_tokens=200 if is_seedance else (220 if is_grok_vid else 600),
    )
    return (response.choices[0].message.content or "").strip()


def render_prepare_prompt_controls(
    field_key: str,
    api_key: str,
    context: str,
) -> None:
    if not st.button(
        "✦ Prepare prompt",
        key=f"{field_key}_prepare_prompt_btn",
        width="stretch",
        help=(
            "Rewrites your prompt into a precise, AI-ready direction. "
            "Human wording is cleaned up and every detail is made specific "
            "so the model produces exactly what you have in mind."
        ),
    ):
        return

    raw = st.session_state.get(field_key, "").strip()
    if not raw:
        st.session_state.status_message = "Enter a prompt first, then click Prepare prompt."
        st.session_state.status_level = "warning"
        st.rerun()
        return
    if not api_key:
        st.session_state.status_message = "OPENAI_API_KEY is required to use Prepare Prompt."
        st.session_state.status_level = "error"
        st.rerun()
        return
    try:
        with cool_loading("Preparing prompt…", kind="prompt"):
            optimized = optimize_prompt_for_ai(api_key, raw, context)
        st.session_state[get_pending_field_update_key(field_key)] = optimized
        st.session_state.status_message = "Prompt prepared — ready to generate."
        st.session_state.status_level = "success"
        st.rerun()
    except Exception as exc:
        st.session_state.status_message = f"Prepare Prompt failed: {exc}"
        st.session_state.status_level = "error"
        st.rerun()


def render_voice_input_controls(
    field_key: str,
    field_label: str,
    api_key: str,
) -> None:
    render_section_heading(
        "Voice input",
        f"Speak into {field_label.lower()}",
        "Record a short voice note and transcribe it into this field. You can either replace the current text or append the new transcript.",
    )

    audio_widget_key = f"{field_key}_audio_input"
    audio_file = st.audio_input(
        f"{field_label} microphone",
        key=audio_widget_key,
        label_visibility="collapsed",
        width="stretch",
    )

    button_columns = st.columns(2, gap="medium")
    replace_clicked = button_columns[0].button(
        "Replace with transcript",
        key=f"{field_key}_replace_transcript",
        width="stretch",
    )
    append_clicked = button_columns[1].button(
        "Append transcript",
        key=f"{field_key}_append_transcript",
        width="stretch",
    )

    if not replace_clicked and not append_clicked:
        return

    try:
        if not api_key:
            raise RuntimeError(
                "OPENAI_API_KEY is missing. Add it to your environment before using microphone transcription."
            )
        if audio_file is None:
            raise RuntimeError("Record a microphone note first, then transcribe it.")

        transcript = transcribe_audio_note(api_key, audio_file)
        existing_text = st.session_state.get(field_key, "").strip()
        if append_clicked and existing_text:
            next_text = f"{existing_text}\n\n{transcript}"
        else:
            next_text = transcript

        st.session_state[get_pending_field_update_key(field_key)] = next_text
        st.session_state.status_message = f"Added microphone transcript to {field_label.lower()}."
        st.session_state.status_level = "success"
        st.rerun()
    except Exception as exc:
        st.session_state.status_message = f"Voice transcription failed: {exc}"
        st.session_state.status_level = "error"
        st.rerun()


def generate_source_image_from_references(
    client: OpenAI,
    full_prompt: str,
    reference_image_paths: list[Path],
    source_image_path: Path,
    transparent_bg: bool = False,
) -> None:
    if not reference_image_paths:
        generate_source_image(client, full_prompt, source_image_path, transparent_bg=transparent_bg)
        return

    with ExitStack() as stack:
        opened_files = [
            stack.enter_context(reference_path.open("rb"))
            for reference_path in reference_image_paths
        ]
        kwargs: dict[str, Any] = dict(
            model=OPENAI_IMAGE_MODEL,
            image=opened_files,
            prompt=full_prompt,
            size=SOURCE_IMAGE_SIZE,
            output_format="png",
            quality="high",
            input_fidelity="high",
        )
        if transparent_bg:
            kwargs["background"] = "transparent"
        result = call_openai_with_retry(
            "Reference-guided image generation",
            lambda: client.images.edit(**kwargs),
        )

    source_image_path.write_bytes(extract_image_bytes(result))


def get_uploaded_file_extension(uploaded_file: Any) -> str:
    return Path(getattr(uploaded_file, "name", "")).suffix.lower()


def summarize_reference_note(text: str) -> str:
    return summarize_text(" ".join(text.strip().split()), max_length=120)


def build_reference_prompt_context(reference_bundle: dict[str, Any]) -> str:
    prompt_lines: list[str] = []
    visual_count = len(reference_bundle.get("api_image_paths", []))
    text_notes = reference_bundle.get("text_notes", [])

    if visual_count:
        prompt_lines.append(
            "Reference guidance: Use the uploaded visual reference assets to inform the "
            "subject details, prop ideas, palette direction, atmosphere, or composition "
            "cues while still creating original postcard artwork."
        )

    for note in text_notes:
        prompt_lines.append(
            f"Reference note ({note['filename']}): {summarize_reference_note(note['text'])}"
        )

    return "\n".join(prompt_lines)


def append_reference_context_to_prompt(
    composed_prompt: str,
    reference_bundle: dict[str, Any] | None,
) -> str:
    if not reference_bundle:
        return composed_prompt

    reference_context = build_reference_prompt_context(reference_bundle)
    if not reference_context:
        return composed_prompt

    return "\n".join([composed_prompt, reference_context])


def extract_video_reference_frames(video_path: Path, working_dir: Path) -> list[dict[str, Any]]:
    try:
        import imageio.v2 as imageio
    except ImportError as exc:
        raise RuntimeError(
            "Video references need the optional video helpers. Run `pip install -r requirements.txt` "
            "to install `imageio` and `imageio-ffmpeg`."
        ) from exc

    try:
        reader = imageio.get_reader(str(video_path))
    except Exception as exc:
        raise RuntimeError(
            f"Could not read the uploaded video reference `{video_path.name}`."
        ) from exc

    frames: list[dict[str, Any]] = []
    try:
        frame_total = reader.count_frames()
    except Exception:
        frame_total = None

    try:
        frame_indexes = [0]
        if frame_total and frame_total > 1:
            mid_index = max(0, frame_total // 2)
            if mid_index not in frame_indexes:
                frame_indexes.append(mid_index)
        elif frame_total in (None, 0):
            frame_indexes = [0]

        for frame_number, frame_index in enumerate(frame_indexes, start=1):
            frame = reader.get_data(frame_index)
            frame_image = Image.fromarray(frame).convert("RGB")
            frame_path = working_dir / f"{sanitize_filename_base(video_path.stem)}_frame_{frame_number}.png"
            frame_image.save(frame_path, format="PNG")
            frames.append(
                {
                    "api_path": frame_path,
                    "bytes": frame_path.read_bytes(),
                    "save_name": frame_path.name,
                    "kind": "video_frame",
                    "label": f"{video_path.name} frame {frame_number}",
                }
            )
    finally:
        reader.close()

    return frames


def prepare_reference_bundle(
    uploaded_files: list[Any],
    working_dir: Path,
) -> dict[str, Any]:
    reference_bundle = {
        "api_image_paths": [],
        "persisted_assets": [],
        "text_notes": [],
        "summary": {
            "image_count": 0,
            "video_count": 0,
            "text_count": 0,
        },
    }

    for index, uploaded_file in enumerate(uploaded_files, start=1):
        file_name = getattr(uploaded_file, "name", f"reference_{index}")
        file_bytes = uploaded_file.getvalue()
        file_extension = get_uploaded_file_extension(uploaded_file)
        file_slug = sanitize_filename_base(Path(file_name).stem or f"reference_{index}")

        if file_extension in REFERENCE_IMAGE_EXTENSIONS:
            temp_path = working_dir / f"reference_{index:02d}_{file_slug}.png"
            with Image.open(uploaded_file) as reference_image:
                reference_image.convert("RGB").save(temp_path, format="PNG")
            uploaded_file.seek(0)
            reference_bundle["api_image_paths"].append(temp_path)
            reference_bundle["persisted_assets"].append(
                {
                    "bytes": file_bytes,
                    "save_name": f"reference_{index:02d}_{file_slug}{file_extension or '.png'}",
                    "kind": "image",
                    "label": file_name,
                }
            )
            reference_bundle["summary"]["image_count"] += 1
            continue

        if file_extension in REFERENCE_VIDEO_EXTENSIONS:
            video_path = working_dir / f"reference_{index:02d}_{file_slug}{file_extension}"
            video_path.write_bytes(file_bytes)
            reference_bundle["persisted_assets"].append(
                {
                    "bytes": file_bytes,
                    "save_name": video_path.name,
                    "kind": "video",
                    "label": file_name,
                }
            )
            extracted_frames = extract_video_reference_frames(video_path, working_dir)
            reference_bundle["persisted_assets"].extend(extracted_frames)
            reference_bundle["api_image_paths"].extend(
                [frame["api_path"] for frame in extracted_frames]
            )
            reference_bundle["summary"]["video_count"] += 1
            continue

        if file_extension in REFERENCE_TEXT_EXTENSIONS:
            text_value = file_bytes.decode("utf-8", errors="ignore").strip()
            if text_value:
                reference_bundle["text_notes"].append(
                    {
                        "filename": file_name,
                        "text": text_value[:MAX_REFERENCE_TEXT_CHARS],
                    }
                )
                reference_bundle["persisted_assets"].append(
                    {
                        "bytes": file_bytes,
                        "save_name": f"reference_{index:02d}_{file_slug}{file_extension}",
                        "kind": "text",
                        "label": file_name,
                    }
                )
                reference_bundle["summary"]["text_count"] += 1
            continue

        raise RuntimeError(
            f"Unsupported reference file type for `{file_name}`. Use images, short video clips, or text notes."
        )

    return reference_bundle


def persist_reference_bundle(
    reference_bundle: dict[str, Any] | None,
    generation_dir: Path,
) -> tuple[list[dict[str, Any]], list[str]]:
    if not reference_bundle:
        return ([], [])

    reference_dir = generation_dir / "reference_assets"
    reference_dir.mkdir(parents=True, exist_ok=True)

    saved_assets: list[dict[str, Any]] = []
    relative_paths: list[str] = []
    for asset in reference_bundle.get("persisted_assets", []):
        save_path = reference_dir / asset["save_name"]
        save_path.write_bytes(asset["bytes"])
        relative_path = str(save_path.relative_to(generation_dir))
        relative_paths.append(relative_path)
        saved_assets.append(
            {
                "filename": save_path.name,
                "path": str(save_path.resolve()),
                "relative_path": relative_path,
                "kind": asset["kind"],
                "label": asset["label"],
            }
        )

    return saved_assets, relative_paths


def render_reference_asset_slot() -> None:
    render_section_heading(
        "Reference assets",
        "Reference assets",
        "",
    )
    uploaded_files = st.file_uploader(
        "Reference assets",
        type=REFERENCE_UPLOAD_TYPES,
        accept_multiple_files=True,
        key=REFERENCE_UPLOADER_KEY,
        help="Images are sent as reference images, videos are converted into still frames locally, and text files are added as prompt notes.",
    )

    if not uploaded_files:
        return

    image_files = [
        file for file in uploaded_files if get_uploaded_file_extension(file) in REFERENCE_IMAGE_EXTENSIONS
    ]
    video_files = [
        file for file in uploaded_files if get_uploaded_file_extension(file) in REFERENCE_VIDEO_EXTENSIONS
    ]
    text_files = [
        file for file in uploaded_files if get_uploaded_file_extension(file) in REFERENCE_TEXT_EXTENSIONS
    ]

    summary_parts: list[str] = []
    if image_files:
        summary_parts.append(f"{len(image_files)} image")
    if video_files:
        summary_parts.append(f"{len(video_files)} video")
    if text_files:
        summary_parts.append(f"{len(text_files)} note")
    if summary_parts:
        st.caption("Attached: " + " | ".join(summary_parts))

    if image_files:
        preview_columns = st.columns(min(3, len(image_files)))
        for index, image_file in enumerate(image_files):
            with preview_columns[index % len(preview_columns)]:
                st.image(image_file, caption=image_file.name, width="stretch")

    if video_files:
        for video_file in video_files:
            with st.expander(video_file.name, expanded=False):
                st.video(video_file)

    if text_files:
        for text_file in text_files:
            text_value = text_file.getvalue().decode("utf-8", errors="ignore").strip()
            if not text_value:
                continue
            with st.expander(text_file.name, expanded=False):
                st.code(text_value[:MAX_REFERENCE_TEXT_CHARS], language="text")


def build_design_template_options(
    _custom_templates: dict[str, str],
) -> dict[str, dict[str, str]]:
    """Fixed design templates; custom_templates kept for API compatibility (unused)."""
    return {
        label: {
            "name": label,
            "text": DESIGN_TEMPLATE_GUIDANCE[label],
            "source": "built_in",
        }
        for label in get_design_template_names()
    }


def get_effective_new_base_name(project_name: str, design_prompt: str) -> str:
    return project_name.strip() or design_prompt.strip() or "postcard_art"


def get_effective_existing_base_name(
    project_name: str,
    selected_recent_image: dict[str, Any] | None,
) -> str:
    if project_name.strip():
        return project_name.strip()
    if selected_recent_image:
        return (
            selected_recent_image.get("file_base")
            or selected_recent_image.get("generation_folder_name")
            or "postcard_art"
        )
    return "postcard_art"


def render_status_message() -> None:
    message = st.session_state.status_message
    if not message:
        return

    if st.session_state.status_level == "success":
        st.success(message)
    elif st.session_state.status_level == "error":
        st.error(message)
    elif st.session_state.status_level == "warning":
        st.warning(message)
    else:
        st.info(message)


def render_template_manager(
    section_title: str,
    templates: dict[str, str],
    key_prefix: str,
    save_function: Callable[[dict[str, str]], None],
    helper_text: str,
    placeholder_text: str,
) -> None:
    st.markdown(f"**{section_title}**")

    editor_options = ["Create new template"] + sorted(templates.keys(), key=str.lower)
    selected_editor_template = st.selectbox(
        "Template editor",
        options=editor_options,
        key=f"{key_prefix}_editor_choice",
    )

    existing_name = (
        ""
        if selected_editor_template == "Create new template"
        else selected_editor_template
    )
    existing_text = templates.get(existing_name, "")

    with st.form(f"{key_prefix}_form", clear_on_submit=False):
        template_name = st.text_input(
            "Template name",
            value=existing_name,
            key=f"{key_prefix}_name_input",
        )
        template_text = st.text_area(
            "Template instructions",
            value=existing_text,
            height=180,
            placeholder=placeholder_text,
            key=f"{key_prefix}_text_input",
        )
        save_clicked = st.form_submit_button("Save template", width="stretch")

    if save_clicked:
        cleaned_name = template_name.strip()
        cleaned_text = template_text.strip()
        if not cleaned_name or not cleaned_text:
            st.error("Templates need both a template name and template text.")
        else:
            updated_templates = dict(templates)
            if existing_name and existing_name != cleaned_name:
                updated_templates.pop(existing_name, None)
            updated_templates[cleaned_name] = cleaned_text
            save_function(updated_templates)
            st.session_state.status_message = f"Saved template: {cleaned_name}"
            st.session_state.status_level = "success"
            st.rerun()

    delete_disabled = not existing_name
    if st.button(
        "Delete selected template",
        disabled=delete_disabled,
        width="stretch",
        key=f"{key_prefix}_delete_button",
    ):
        updated_templates = dict(templates)
        updated_templates.pop(existing_name, None)
        save_function(updated_templates)
        st.session_state.status_message = f"Deleted template: {existing_name}"
        st.session_state.status_level = "success"
        st.rerun()


def build_postcard_back_base_name(
    project_name: str,
    location_name: str,
    serial_number: int,
    selected_postcard: FinalPostcardDesign | None = None,
) -> str:
    serial_code = format_serial_number(serial_number).lower()
    if project_name.strip():
        base_name = project_name.strip()
    elif selected_postcard:
        title_bits = [selected_postcard.postcard_code.lower()]
        if selected_postcard.title:
            title_bits.append(selected_postcard.title)
        base_name = "_".join(title_bits)
    else:
        base_name = location_name.strip() or "postcard_back"
    return f"{base_name}_back_{serial_code}"


def build_postcard_back_summary(
    serial_code: str,
    location_name: str,
    slogan_text: str,
) -> str:
    parts = [serial_code, location_name.strip() or "Location"]
    if slogan_text.strip():
        parts.append(summarize_text(slogan_text.strip(), max_length=60))
    return " | ".join(parts)


def save_postcard_back_design(
    config: PostcardBackConfig,
    selected_postcard: FinalPostcardDesign | None = None,
    slogan_art: Image.Image | None = None,
    slogan_placement: SloganPlacementSettings | None = None,
    slogan_layout_mode: str = "Auto",
    slogan_letter_spacing: str = "Regular",
) -> None:
    serial_code = format_serial_number(config.serial_number)
    base_name = build_postcard_back_base_name(
        st.session_state.back_project_name,
        config.location_name,
        config.serial_number,
        selected_postcard,
    )
    path_bundle = build_static_design_paths(
        OUTPUTS_DIR,
        base_name,
        preview_suffix="_preview.png",
        final_suffix=".tiff",
        metadata_suffix="_metadata.json",
    )
    preview_image = render_postcard_back_with_slogan_art(
        config,
        slogan_art=slogan_art,
        slogan_placement=slogan_placement,
    )
    save_postcard_back_preview(preview_image, path_bundle.preview_path)
    save_postcard_back_tiff(preview_image, path_bundle.final_path)
    validation = validate_output_image(
        path_bundle.final_path,
        expected_width_px=BACK_TARGET_WIDTH_PX,
        expected_height_px=BACK_TARGET_HEIGHT_PX,
        expected_dpi=BACK_TARGET_DPI,
    )
    contained_files = sorted(
        [
            path_bundle.preview_path.name,
            path_bundle.final_path.name,
            path_bundle.metadata_path.name,
        ]
    )

    metadata_payload = {
        "timestamp": path_bundle.timestamp,
        "design_surface": "postcard_back",
        "generation_mode": "postcard_back",
        "display_prompt_summary": build_postcard_back_summary(
            serial_code,
            config.location_name,
            config.slogan_text,
        ),
        "file_base": path_bundle.file_base,
        "generation_folder_name": path_bundle.folder_name,
        "generation_folder_path": str(path_bundle.generation_dir.resolve()),
        "project_name": st.session_state.back_project_name.strip(),
        "selected_postcard_design": (
            {
                "postcard_code": selected_postcard.postcard_code,
                "serial_code": selected_postcard.serial_code,
                "title": selected_postcard.title,
                "source_path": selected_postcard.source_path,
                "folder_path": selected_postcard.folder_path,
                "ai_source_path": selected_postcard.ai_source_path,
            }
            if selected_postcard
            else None
        ),
        "original_user_prompt": config.slogan_text.strip(),
        "generation_request_text": config.slogan_text.strip(),
        "final_composed_prompt": st.session_state.get("back_slogan_graphic_prompt", ""),
        "selected_style_preset": "",
        "selected_style_category": "",
        "selected_style_description": "",
        "selected_template_name": None,
        "selected_template_source": None,
        "selected_template_text": None,
        "selected_custom_template": None,
        "selected_custom_style_template": None,
        "selected_custom_style_template_text": None,
        "base_image_path": None,
        "base_image_kind": None,
        "base_generation_folder_name": None,
        "base_generation_folder_path": None,
        "base_metadata_path": None,
        "variation_instructions": None,
        "edit_instructions": None,
        "change_strength": None,
        "batch_count": 1,
        "output_filenames": [path_bundle.final_path.name],
        "output_paths": [str(path_bundle.final_path.resolve())],
        "source_image_filenames": [path_bundle.preview_path.name],
        "source_image_paths": [str(path_bundle.preview_path.resolve())],
        "metadata_filename": path_bundle.metadata_path.name,
        "contained_files": contained_files,
        "reference_assets": [],
        "reference_asset_filenames": [],
        "reference_asset_paths": [],
        "reference_asset_relative_paths": [],
        "reference_asset_kinds": [],
        "reference_text_note_summaries": [],
        "reference_visual_asset_count": 0,
        "reference_video_count": 0,
        "reference_text_count": 0,
        "bookmarked": False,
        "slogan_editor": {
            "layout_mode": slogan_layout_mode,
            "letter_spacing": slogan_letter_spacing,
            "graphic_signature": st.session_state.get("back_slogan_graphic_signature", ""),
            "selected_variant_id": st.session_state.get("back_slogan_selected_variant_id", ""),
            "variant_count": int(st.session_state.get("back_slogan_variant_count", 1)),
            "placement": (
                {
                    "scale_pct": int(slogan_placement.scale_pct),
                    "offset_x_pct": int(slogan_placement.offset_x_pct),
                    "offset_y_pct": int(slogan_placement.offset_y_pct),
                    "rotation_deg": float(slogan_placement.rotation_deg),
                    "warp_style": slogan_placement.warp_style,
                    "warp_amount": int(slogan_placement.warp_amount),
                    "text_spacing_pct": int(slogan_placement.text_spacing_pct),
                    "line_spacing_pct": int(slogan_placement.line_spacing_pct),
                }
                if slogan_placement
                else None
            ),
        },
        "postcard_back_config": {
            "location_name": config.location_name.strip(),
            "slogan_text": config.slogan_text.strip(),
            "serial_number": int(config.serial_number),
            "serial_code": serial_code,
            "border_colors": list(config.border_colors),
            "border_width_inches": BORDER_WIDTH_INCHES,
            "border_color_source": (
                "selected_postcard_palette" if selected_postcard else "manual"
            ),
            "border_width_px": BORDER_WIDTH_PX,
            "slogan_layout_mode": slogan_layout_mode,
            "slogan_letter_spacing": slogan_letter_spacing,
            "selected_slogan_variant_id": st.session_state.get("back_slogan_selected_variant_id", ""),
            "slogan_variant_count": int(st.session_state.get("back_slogan_variant_count", 1)),
            "source_postcard_code": (
                selected_postcard.postcard_code if selected_postcard else ""
            ),
            "source_postcard_title": selected_postcard.title if selected_postcard else "",
            "source_postcard_path": (
                selected_postcard.source_path if selected_postcard else ""
            ),
            "source_postcard_folder_path": (
                selected_postcard.folder_path if selected_postcard else ""
            ),
            "source_postcard_ai_path": (
                selected_postcard.ai_source_path if selected_postcard else ""
            ),
        },
    }
    save_generation_metadata(path_bundle.metadata_path, metadata_payload)

    st.session_state.latest_back_run = {
        "generation_folder_name": path_bundle.folder_name,
        "generation_folder_path": str(path_bundle.generation_dir.resolve()),
        "preview_path": str(path_bundle.preview_path.resolve()),
        "final_path": str(path_bundle.final_path.resolve()),
        "metadata_path": str(path_bundle.metadata_path.resolve()),
        "contained_files": contained_files,
        "validation": serialize_validation(validation),
        "metadata": metadata_payload,
        "serial_code": serial_code,
        "location_name": config.location_name.strip(),
    }
    st.session_state.status_message = f"Saved postcard back {serial_code}."
    st.session_state.status_level = "success"


def build_final_pair_base_name(
    project_name: str,
    selected_postcard: FinalPostcardDesign,
    slogan_text: str,
) -> str:
    if project_name.strip():
        base_name = project_name.strip()
    else:
        title_parts = [selected_postcard.postcard_code.lower()]
        if selected_postcard.title:
            title_parts.append(selected_postcard.title)
        if slogan_text.strip():
            title_parts.append(summarize_text(slogan_text.strip(), max_length=42))
        base_name = "_".join(title_parts)
    return f"{base_name}_final"


def save_final_postcard_pair(
    api_key: str,
    selected_postcard: FinalPostcardDesign,
    config: PostcardBackConfig,
    slogan_layout_mode: str,
    slogan_letter_spacing: str,
    front_slogan_placement: SloganPlacementSettings,
    back_slogan_placement: SloganPlacementSettings,
) -> None:
    base_name = build_final_pair_base_name(
        st.session_state.back_project_name,
        selected_postcard,
        config.slogan_text,
    )
    path_bundle = build_final_pair_paths(FINAL_PAIRS_LEGACY_DIR, base_name)
    subject_hint = selected_postcard.title or selected_postcard.postcard_code
    progress = st.progress(0.0, text="Preparing final export...")

    with tempfile.TemporaryDirectory() as temp_dir:
        temp_dir_path = Path(temp_dir)
        temp_base_front = temp_dir_path / f"{path_bundle.file_base}_front_base.tiff"

        with prepare_reference_image_file(selected_postcard.source_path) as prepared_source_path:
            progress.progress(0.12, text="Preparing front artwork base...")
            front_process_result = process_postcard_image(
                prepared_source_path,
                temp_base_front,
            )
            base_front_image = load_preview_image(temp_base_front)
            progress.progress(0.24, text="Planning safe slogan placement...")
            edit_plan = plan_front_slogan_edit(
                base_front_image,
                config.slogan_text,
                config.border_colors,
                subject_hint=subject_hint,
            )
            if edit_plan is None:
                raise RuntimeError("Add the slogan before generating the final postcard pair.")
        with openai_status_updates(lambda message: progress.progress(0.42, text=message)):
            generated_slogan_art, slogan_prompt, slogan_signature = build_or_refresh_slogan_graphic(
                api_key=api_key,
                selected_postcard=selected_postcard,
                slogan_text=config.slogan_text,
                palette=config.border_colors,
                layout_mode=slogan_layout_mode,
                letter_spacing=slogan_letter_spacing,
                variant_count=int(st.session_state.get("back_slogan_variant_count", 1)),
            )

        progress.progress(0.66, text="Compositing slogan onto front artwork...")
        final_front_image = compose_slogan_on_front(
            base_front_image,
            generated_slogan_art,
            edit_plan,
            placement=front_slogan_placement,
            movement_bounds=get_front_slogan_movement_box(base_front_image.size),
        )
        final_front_image.convert("RGB").save(
            path_bundle.front_tiff_path,
            format="TIFF",
            dpi=(TARGET_DPI, TARGET_DPI),
            compression="tiff_lzw",
        )

    progress.progress(0.78, text="Rendering postcard back...")
    back_image = render_postcard_back_with_slogan_art(
        config,
        slogan_art=generated_slogan_art,
        slogan_placement=back_slogan_placement,
    )
    save_postcard_back_tiff(back_image, path_bundle.back_tiff_path)
    progress.progress(0.9, text="Validating final TIFF files...")

    front_validation = validate_output_image(path_bundle.front_tiff_path)
    back_validation = validate_output_image(
        path_bundle.back_tiff_path,
        expected_width_px=BACK_TARGET_WIDTH_PX,
        expected_height_px=BACK_TARGET_HEIGHT_PX,
        expected_dpi=BACK_TARGET_DPI,
    )

    contained_files = sorted(
        [
            path_bundle.front_tiff_path.name,
            path_bundle.back_tiff_path.name,
            path_bundle.metadata_path.name,
        ]
    )

    metadata_payload = {
        "timestamp": path_bundle.timestamp,
        "design_surface": "final_pair",
        "generation_mode": "postcard_final_pair",
        "display_prompt_summary": (
            f"{selected_postcard.postcard_code} | {summarize_text(config.slogan_text, max_length=64)}"
        ),
        "file_base": path_bundle.file_base,
        "generation_folder_name": path_bundle.folder_name,
        "generation_folder_path": str(path_bundle.generation_dir.resolve()),
        "project_name": st.session_state.back_project_name.strip(),
        "original_user_prompt": config.slogan_text.strip(),
        "generation_request_text": config.slogan_text.strip(),
        "final_composed_prompt": slogan_prompt,
        "selected_style_preset": "",
        "selected_style_category": "",
        "selected_style_description": "",
        "selected_template_name": None,
        "selected_template_source": None,
        "selected_template_text": None,
        "selected_custom_template": None,
        "selected_custom_style_template": None,
        "selected_custom_style_template_text": None,
        "base_image_path": selected_postcard.source_path,
        "base_image_kind": "postcard_design_library",
        "base_generation_folder_name": selected_postcard.postcard_code,
        "base_generation_folder_path": str(Path(selected_postcard.source_path).parent),
        "base_metadata_path": None,
        "variation_instructions": None,
        "edit_instructions": None,
        "change_strength": None,
        "batch_count": 1,
        "output_filenames": [
            path_bundle.front_tiff_path.name,
            path_bundle.back_tiff_path.name,
        ],
        "output_paths": [
            str(path_bundle.front_tiff_path.resolve()),
            str(path_bundle.back_tiff_path.resolve()),
        ],
        "source_image_filenames": [],
        "source_image_paths": [],
        "metadata_filename": path_bundle.metadata_path.name,
        "contained_files": contained_files,
        "reference_assets": [],
        "reference_asset_filenames": [],
        "reference_asset_paths": [],
        "reference_asset_relative_paths": [],
        "reference_asset_kinds": [],
        "reference_text_note_summaries": [],
        "reference_visual_asset_count": 0,
        "reference_video_count": 0,
        "reference_text_count": 0,
        "bookmarked": False,
        "selected_postcard_design": {
            "postcard_code": selected_postcard.postcard_code,
            "serial_number": selected_postcard.serial_number,
            "serial_code": selected_postcard.serial_code,
            "title": selected_postcard.title,
            "source_path": selected_postcard.source_path,
            "folder_path": selected_postcard.folder_path,
            "ai_source_path": selected_postcard.ai_source_path,
        },
        "front_export": {
            "output_filename": path_bundle.front_tiff_path.name,
            "output_path": str(path_bundle.front_tiff_path.resolve()),
            "final_size": list(front_process_result.final_size),
            "crop_box": list(front_process_result.crop_box),
            "validation": serialize_validation(front_validation),
            "front_slogan_edit": {
                "mode": "transparent_slogan_overlay",
                "edit_box": list(edit_plan.edit_box),
                "text_box": list(edit_plan.text_box),
                "region_description": edit_plan.region_description,
                "theme": edit_plan.theme,
                "estimated_rotation": edit_plan.estimated_rotation,
                "layout_mode": slogan_layout_mode,
                "letter_spacing": slogan_letter_spacing,
                "graphic_signature": slogan_signature,
                "selected_variant_id": st.session_state.get("back_slogan_selected_variant_id", ""),
                "variant_count": int(st.session_state.get("back_slogan_variant_count", 1)),
                "placement": {
                    "scale_pct": int(front_slogan_placement.scale_pct),
                    "offset_x_pct": int(front_slogan_placement.offset_x_pct),
                    "offset_y_pct": int(front_slogan_placement.offset_y_pct),
                    "rotation_deg": float(front_slogan_placement.rotation_deg),
                    "warp_style": front_slogan_placement.warp_style,
                    "warp_amount": int(front_slogan_placement.warp_amount),
                    "text_spacing_pct": int(front_slogan_placement.text_spacing_pct),
                    "line_spacing_pct": int(front_slogan_placement.line_spacing_pct),
                },
            },
            "back_slogan_source": "shared_generated_slogan_art",
        },
        "postcard_back_config": {
            "location_name": config.location_name.strip(),
            "slogan_text": config.slogan_text.strip(),
            "serial_number": int(config.serial_number),
            "serial_code": format_serial_number(config.serial_number),
            "border_colors": list(config.border_colors),
            "border_width_inches": BORDER_WIDTH_INCHES,
            "border_width_px": BORDER_WIDTH_PX,
            "slogan_layout_mode": slogan_layout_mode,
            "slogan_letter_spacing": slogan_letter_spacing,
            "selected_slogan_variant_id": st.session_state.get("back_slogan_selected_variant_id", ""),
            "slogan_variant_count": int(st.session_state.get("back_slogan_variant_count", 1)),
            "slogan_placement": {
                "scale_pct": int(back_slogan_placement.scale_pct),
                "offset_x_pct": int(back_slogan_placement.offset_x_pct),
                "offset_y_pct": int(back_slogan_placement.offset_y_pct),
                "rotation_deg": float(back_slogan_placement.rotation_deg),
                "warp_style": back_slogan_placement.warp_style,
                "warp_amount": int(back_slogan_placement.warp_amount),
                "text_spacing_pct": int(back_slogan_placement.text_spacing_pct),
                "line_spacing_pct": int(back_slogan_placement.line_spacing_pct),
            },
            "validation": serialize_validation(back_validation),
        },
    }
    save_generation_metadata(path_bundle.metadata_path, metadata_payload)
    progress.progress(1.0, text="Final export saved.")

    st.session_state.latest_final_pair_run = {
        "generation_folder_name": path_bundle.folder_name,
        "generation_folder_path": str(path_bundle.generation_dir.resolve()),
        "front_path": str(path_bundle.front_tiff_path.resolve()),
        "back_path": str(path_bundle.back_tiff_path.resolve()),
        "metadata_path": str(path_bundle.metadata_path.resolve()),
        "contained_files": contained_files,
        "front_validation": serialize_validation(front_validation),
        "back_validation": serialize_validation(back_validation),
        "metadata": metadata_payload,
    }
    st.session_state.status_message = (
        f"Saved final postcard pair for {selected_postcard.postcard_code} into {path_bundle.generation_dir.resolve()}."
    )
    st.session_state.status_level = "success"


def render_postcard_back_history() -> None:
    back_history = [
        entry
        for entry in load_recent_generation_history(limit=12)
        if entry.get("design_surface") == "postcard_back"
    ]
    if not back_history:
        st.caption("No postcard backs saved yet.")
        return

    for entry in back_history[:6]:
        preview_path = next(
            (
                path
                for path in entry.get("source_image_paths", [])
                if Path(path).exists()
            ),
            None,
        )
        with st.container(border=True):
            columns = st.columns([0.75, 1.25], gap="medium")
            with columns[0]:
                if preview_path:
                    st.image(load_preview_image(preview_path), width="stretch")
            with columns[1]:
                st.markdown(f"**{entry.get('generation_folder_name', 'Postcard back')}**")
                st.caption(entry.get("display_prompt_summary", ""))
                st.caption(entry.get("generation_folder_path", ""))


def render_latest_back_run(latest_back_run: dict[str, Any]) -> None:
    with st.container(border=True):
        render_section_heading("Back export", "Latest postcard back", "")
        preview_columns = st.columns([1.3, 1], gap="large")
        with preview_columns[0]:
            st.image(
                load_preview_image(latest_back_run["final_path"]),
                caption=Path(latest_back_run["final_path"]).name,
                width="stretch",
            )
        with preview_columns[1]:
            st.text_input("Folder", value=latest_back_run["generation_folder_path"], disabled=True)
            st.text_input("TIFF", value=latest_back_run["final_path"], disabled=True)
            st.text_input("Metadata", value=latest_back_run["metadata_path"], disabled=True)
            render_validation_panel(latest_back_run["validation"])
        with st.expander("Files in this folder", expanded=False):
            st.code("\n".join(latest_back_run["contained_files"]), language="text")
        with st.expander("Metadata", expanded=False):
            st.json(latest_back_run["metadata"])


def render_latest_final_pair_run(latest_run: dict[str, Any]) -> None:
    with st.container(border=True):
        render_section_heading("Final export", "Latest final pair", "")
        preview_columns = st.columns(2, gap="large")
        with preview_columns[0]:
            st.image(
                load_preview_image(latest_run["front_path"]),
                caption=Path(latest_run["front_path"]).name,
                width="stretch",
            )
            render_validation_panel(latest_run["front_validation"])
        with preview_columns[1]:
            st.image(
                load_preview_image(latest_run["back_path"]),
                caption=Path(latest_run["back_path"]).name,
                width="stretch",
            )
            render_validation_panel(latest_run["back_validation"])

        st.text_input(
            "Final export folder",
            value=latest_run["generation_folder_path"],
            disabled=True,
        )
        with st.expander("Files", expanded=False):
            st.code("\n".join(latest_run["contained_files"]), language="text")
        with st.expander("Metadata", expanded=False):
            st.json(latest_run["metadata"])


def render_locked_color_swatches(colors: tuple[str, str, str]) -> None:
    swatch_columns = st.columns(len(colors), gap="small")
    for index, (column, color) in enumerate(zip(swatch_columns, colors), start=1):
        column.markdown(
            f"""
            <div style="
                border: 1px solid rgba(103, 232, 249, 0.16);
                border-radius: 14px;
                background: linear-gradient(180deg, rgba(26, 23, 18, 0.96), rgba(15, 13, 8, 0.98));
                padding: 0.55rem;
            ">
                <div style="
                    height: 40px;
                    border-radius: 10px;
                    background: {color};
                    border: 1px solid rgba(248, 250, 252, 0.10);
                    margin-bottom: 0.4rem;
                "></div>
                <div style="font-size: 0.72rem; color: #7B8AB0;">Color {index}</div>
                <div style="font-size: 0.9rem; font-weight: 700; color: #F8FAFC;">{color.upper()}</div>
            </div>
            """,
            unsafe_allow_html=True,
        )


def render_postcard_back_workspace(api_key: str) -> None:
    render_section_heading("Workspace", "Postcard back", "")
    render_status_message()

    design_dir, library_postcards = list_final_postcard_designs()

    st.radio(
        "Postcard front source",
        options=["library", "upload"],
        format_func=lambda v: "Design library" if v == "library" else "Upload from computer",
        key="back_postcard_source_mode",
        horizontal=True,
        help="Use the scanned library folder, or upload any front artwork file from Finder.",
    )

    selected_postcard: FinalPostcardDesign

    if st.session_state.back_postcard_source_mode == "upload":
        uploaded_front = st.file_uploader(
            "Postcard front artwork",
            type=None,
            key="back_postcard_front_upload",
            help="Any supported design file (e.g. PNG, TIFF, JPEG, AI, PDF).",
        )
        if uploaded_front is not None:
            dest = _persist_user_upload_file(uploaded_front, "postcard_back", "front")
            st.session_state.back_uploaded_postcard_path = str(dest)
            st.session_state.back_uploaded_original_name = uploaded_front.name

        up_path = str(st.session_state.get("back_uploaded_postcard_path", "") or "").strip()
        if not up_path or not Path(up_path).exists():
            missing_folder = (
                str(design_dir.resolve())
                if design_dir
                else "Final Postcard Designs / finalpostcarddesigns"
            )
            st.info(
                "Upload a front artwork file to continue, or switch to **Design library**. "
                f"Library files live in `{missing_folder}`."
            )
            return

        orig_name = str(st.session_state.get("back_uploaded_original_name", "") or Path(up_path).name)
        selected_postcard = _final_postcard_design_from_upload(Path(up_path), orig_name)
    else:
        if not library_postcards:
            missing_folder = (
                str(design_dir.resolve())
                if design_dir
                else "Final Postcard Designs / finalpostcarddesigns"
            )
            st.error(
                "No finished postcard designs were found in the library. Add files like `P1.ai`, `P2.ai`, "
                f"or `P24.ai` inside `{missing_folder}`, or switch to **Upload from computer**."
            )
            return

        postcard_lookup = {
            postcard.postcard_code: postcard
            for postcard in library_postcards
        }
        if (
            not st.session_state.back_selected_postcard_code
            or st.session_state.back_selected_postcard_code not in postcard_lookup
        ):
            st.session_state.back_selected_postcard_code = library_postcards[0].postcard_code

        selected_code = st.selectbox(
            "Select postcard",
            options=[postcard.postcard_code for postcard in library_postcards],
            format_func=lambda code: postcard_lookup[code].label,
            key="back_selected_postcard_code",
        )
        selected_postcard = postcard_lookup[selected_code]

    try:
        source_preview = load_postcard_design_preview(selected_postcard.source_path, max_side=620)
        base_front_preview = load_processed_front_base_preview(selected_postcard.source_path)
        auto_border_colors = extract_primary_colors_from_design(selected_postcard.source_path)
    except Exception as exc:
        st.error(f"Could not load the selected postcard design: {exc}")
        return

    # Reset color overrides whenever the user switches to a different postcard.
    _palette_src_key = str(selected_postcard.source_path)
    if st.session_state.get("_slogan_color_palette_source") != _palette_src_key:
        st.session_state["_slogan_color_palette_source"] = _palette_src_key
        st.session_state["slogan_color_1"] = auto_border_colors[0]
        st.session_state["slogan_color_2"] = auto_border_colors[1]
        st.session_state["slogan_color_3"] = auto_border_colors[2]

    input_columns = st.columns([0.96, 1.04], gap="large")
    with input_columns[0]:
        st.image(source_preview, caption=selected_postcard.label, width="stretch")
        st.caption(f"Using artwork source: {Path(selected_postcard.source_path).name}")
        if selected_postcard.folder_path:
            st.caption(f"Postcard folder: {selected_postcard.folder_path}")

    with input_columns[1]:
        st.text_input(
            "Output project name",
            key="back_project_name",
            placeholder="Optional",
        )
        st.text_input(
            "Name drop",
            key="back_location_name",
            placeholder="City, state, or country",
        )
        st.text_input(
            "Serial",
            value=selected_postcard.serial_code,
            disabled=True,
        )
        st.text_area(
            "Slogan",
            key="back_slogan",
            height=120,
            placeholder="Enter the slogan for the back of this postcard.",
        )

    st.caption("Slogan colors — auto-matched from the postcard. Use the pickers to override.")
    _cpick_cols = st.columns([1, 1, 1, 0.65], gap="small")
    _cpick_cols[0].color_picker("Color 1", key="slogan_color_1")
    _cpick_cols[1].color_picker("Color 2", key="slogan_color_2")
    _cpick_cols[2].color_picker("Color 3", key="slogan_color_3")
    if _cpick_cols[3].button("Reset", key="reset_slogan_colors", help="Reset to auto-detected postcard colors", use_container_width=True):
        st.session_state["slogan_color_1"] = auto_border_colors[0]
        st.session_state["slogan_color_2"] = auto_border_colors[1]
        st.session_state["slogan_color_3"] = auto_border_colors[2]
        st.rerun()
    effective_palette: tuple[str, str, str] = (
        str(st.session_state.get("slogan_color_1") or auto_border_colors[0]),
        str(st.session_state.get("slogan_color_2") or auto_border_colors[1]),
        str(st.session_state.get("slogan_color_3") or auto_border_colors[2]),
    )
    st.caption(
        f"Back export: {BACK_TARGET_WIDTH_PX} x {BACK_TARGET_HEIGHT_PX} px | "
        f"{BACK_TARGET_WIDTH_INCHES:.2f} x {BACK_TARGET_HEIGHT_INCHES:.2f} in | "
        f"{BACK_TARGET_DPI} DPI | {BORDER_WIDTH_INCHES:.3f} in border"
    )
    st.caption(
        f"Final pair export folder: {FINAL_PAIRS_LEGACY_DIR.resolve()} | saves one front TIFF and one back TIFF together"
    )

    config = PostcardBackConfig(
        location_name=st.session_state.back_location_name.strip(),
        slogan_text=st.session_state.back_slogan.strip(),
        serial_number=selected_postcard.serial_number,
        border_colors=auto_border_colors,
    )
    layout_columns = st.columns(2, gap="medium")
    layout_columns[0].selectbox(
        "Slogan layout",
        options=SLOGAN_LAYOUT_OPTIONS,
        key="back_slogan_layout_mode",
    )
    layout_columns[1].selectbox(
        "Spacing preset",
        options=SLOGAN_LETTER_SPACING_OPTIONS,
        key="back_slogan_letter_spacing",
    )
    variant_columns = st.columns([1, 1.4], gap="medium")
    variant_columns[0].number_input(
        "Slogan options",
        min_value=1,
        step=1,
        key="back_slogan_variant_count",
        help="Each option is one OpenAI image request.",
    )
    refresh_art_clicked = variant_columns[1].button(
        "Generate / refresh slogan art",
        key="refresh_slogan_art",
        width="stretch",
        type="primary",
    )

    if refresh_art_clicked:
        def _run_refresh_slogan_art_work() -> None:
            try:
                if not api_key:
                    raise RuntimeError(
                        "OPENAI_API_KEY is missing. Add it to your environment before generating slogan art."
                    )
                if not config.slogan_text:
                    raise RuntimeError("Add the slogan before generating slogan art.")
                status_placeholder = st.empty()
                with openai_status_updates(lambda message: status_placeholder.warning(message)):
                    build_or_refresh_slogan_graphic(
                        api_key=api_key,
                        selected_postcard=selected_postcard,
                        slogan_text=config.slogan_text,
                        palette=effective_palette,
                        layout_mode=st.session_state.back_slogan_layout_mode,
                        letter_spacing=st.session_state.back_slogan_letter_spacing,
                        variant_count=int(st.session_state.back_slogan_variant_count),
                        force=True,
                    )
                apply_default_back_slogan_placement()
                st.session_state.status_message = (
                    "Slogan art refreshed. Choose a slogan option, then adjust the front and back previews."
                )
                st.session_state.status_level = "success"
            except Exception as exc:
                st.session_state.status_message = f"Slogan art failed: {exc}"
                st.session_state.status_level = "error"
                st.error(st.session_state.status_message)

        schedule_image_generation_dialog(_run_refresh_slogan_art_work)


def render_postcard_back_results(api_key: str) -> None:
    _, library_postcards = list_final_postcard_designs()
    mode = st.session_state.get("back_postcard_source_mode", "library")

    if mode == "upload":
        up_path = str(st.session_state.get("back_uploaded_postcard_path", "") or "").strip()
        if not up_path or not Path(up_path).exists():
            return
        orig_name = str(st.session_state.get("back_uploaded_original_name", "") or Path(up_path).name)
        selected_postcard = _final_postcard_design_from_upload(Path(up_path), orig_name)
    else:
        if not library_postcards:
            return
        postcard_lookup = {
            postcard.postcard_code: postcard
            for postcard in library_postcards
        }
        selected_code = st.session_state.get("back_selected_postcard_code", "")
        if selected_code not in postcard_lookup:
            return
        selected_postcard = postcard_lookup[selected_code]

    try:
        base_front_preview = load_processed_front_base_preview(selected_postcard.source_path)
        auto_border_colors = extract_primary_colors_from_design(selected_postcard.source_path)
    except Exception:
        return

    # Use user-overridden colors if they changed any picker; fall back to auto.
    effective_palette: tuple[str, str, str] = (
        str(st.session_state.get("slogan_color_1") or auto_border_colors[0]),
        str(st.session_state.get("slogan_color_2") or auto_border_colors[1]),
        str(st.session_state.get("slogan_color_3") or auto_border_colors[2]),
    )

    config = PostcardBackConfig(
        location_name=st.session_state.get("back_location_name", "").strip(),
        slogan_text=st.session_state.get("back_slogan", "").strip(),
        serial_number=selected_postcard.serial_number,
        border_colors=auto_border_colors,
    )

    current_slogan_signature = ""
    cached_slogan_art: Image.Image | None = None
    variant_records: list[dict[str, Any]] = []
    if config.slogan_text:
        current_slogan_signature = build_slogan_graphic_signature(
            selected_postcard,
            config.slogan_text,
            effective_palette,
            st.session_state.back_slogan_layout_mode,
            st.session_state.back_slogan_letter_spacing,
        )
        variant_records = get_slogan_variant_records(current_slogan_signature)
        if variant_records:
            if st.session_state.get("back_slogan_selected_variant_id") not in {
                record["id"] for record in variant_records
            }:
                st.session_state.back_slogan_selected_variant_id = variant_records[0]["id"]
        cached_slogan_art = load_cached_slogan_graphic(current_slogan_signature)

    cached_signature = st.session_state.get("back_slogan_graphic_signature", "")
    has_stale_slogan_art = bool(st.session_state.get("back_slogan_graphic_bytes")) and (
        bool(current_slogan_signature) and cached_signature != current_slogan_signature
    )

    front_edit_plan = plan_front_slogan_edit(
        base_front_preview,
        config.slogan_text,
        effective_palette,
        subject_hint=selected_postcard.title or selected_postcard.postcard_code,
    )
    front_settings = build_slogan_placement_settings("front")
    back_settings = build_slogan_placement_settings("back")
    front_movement_box = get_front_slogan_movement_box(base_front_preview.size)

    front_preview_image = base_front_preview
    if cached_slogan_art is not None and front_edit_plan is not None:
        front_preview_image = compose_slogan_on_front(
            base_front_preview,
            cached_slogan_art,
            front_edit_plan,
            placement=front_settings,
            movement_bounds=front_movement_box,
        )

    preview_back_config = config
    if config.slogan_text and cached_slogan_art is None:
        preview_back_config = PostcardBackConfig(
            location_name=config.location_name,
            slogan_text="",
            serial_number=config.serial_number,
            border_colors=config.border_colors,
        )
    back_preview_image = render_postcard_back_with_slogan_art(
        preview_back_config,
        slogan_art=cached_slogan_art,
        slogan_placement=back_settings if cached_slogan_art is not None else None,
    )

    has_slogan_art = cached_slogan_art is not None

    front_safe_box = None
    if front_edit_plan is not None:
        front_safe_box = get_front_slogan_safe_box(front_edit_plan)
    back_inner_rect = (
        BORDER_WIDTH_PX,
        BORDER_WIDTH_PX,
        BACK_TARGET_WIDTH_PX - BORDER_WIDTH_PX,
        BACK_TARGET_HEIGHT_PX - BORDER_WIDTH_PX,
    )
    back_divider_y = back_inner_rect[1] + int(round((back_inner_rect[3] - back_inner_rect[1]) * 0.49))
    back_slogan_box = get_back_slogan_box(back_inner_rect, back_divider_y)
    back_slogan_movement_box = get_back_slogan_movement_box(back_inner_rect, back_divider_y)

    if not has_slogan_art:
        if has_stale_slogan_art:
            st.warning(
                "Slogan text, layout, or border colors no longer match the last generated artwork. "
                "In the left panel, click **Generate / refresh slogan art** once to rebuild the transparent "
                "PNG and update the front and back previews here."
            )
        elif config.slogan_text and cached_slogan_art is None:
            st.info(
                "In the left panel, click **Generate / refresh slogan art** to create the transparent "
                "slogan PNG. It will appear here and on the front and back previews below."
            )

        base_preview_cols = st.columns(2, gap="medium")
        with base_preview_cols[0]:
            st.markdown("##### Front artwork preview")
            with st.container(border=True):
                st.image(
                    front_preview_image,
                    caption="Base front (generate slogan art in the left panel to add the overlay).",
                    width="stretch",
                )
        with base_preview_cols[1]:
            st.markdown("##### Postcard back preview")
            with st.container(border=True):
                st.image(
                    back_preview_image,
                    caption="Base back (generate slogan art to preview the slogan on the back).",
                    width="stretch",
                )

    else:
        if has_stale_slogan_art:
            st.warning(
                "Slogan text, layout, or border colors changed. Click **Generate / refresh slogan art** "
                "in the left panel to refresh the transparent PNG and these previews."
            )

        selected_variant_record = (
            get_selected_slogan_variant_record(current_slogan_signature)
            if current_slogan_signature
            else None
        )
        selected_slogan_bytes = (
            selected_variant_record["bytes"]
            if selected_variant_record is not None
            else st.session_state.get("back_slogan_graphic_bytes", b"")
        )
        selected_variant_label = (
            selected_variant_record.get("label", "selected")
            if selected_variant_record is not None
            else "selected"
        )

        _slogan_top_l, slogan_top_mid, _slogan_top_r = st.columns([1, 2.2, 1])
        with slogan_top_mid:
            st.markdown("##### Generated slogan (transparent)")
            st.caption("PNG with alpha — composited on the front and back previews below.")
            st.image(cached_slogan_art, caption="Transparent slogan artwork", width="stretch")
            if selected_slogan_bytes:
                st.download_button(
                    "Download slogan PNG",
                    data=selected_slogan_bytes,
                    file_name=build_slogan_download_filename(
                        selected_postcard,
                        config.slogan_text,
                        selected_variant_label,
                    ),
                    mime="image/png",
                    key="download_selected_slogan_art",
                    width="stretch",
                )

        if variant_records:
            _r_pad, variant_row_mid, _r_pad2 = st.columns([1, 2.2, 1])
            with variant_row_mid:
                st.radio(
                    "Selected slogan option",
                    options=[record["id"] for record in variant_records],
                    key="back_slogan_selected_variant_id",
                    horizontal=True,
                    format_func=lambda variant_id: next(
                        (
                            record["label"]
                            for record in variant_records
                            if record["id"] == variant_id
                        ),
                        variant_id,
                    ),
                )

        st.divider()
        st.markdown("##### Front and back with slogan")
        st.caption("Placement controls are aligned under each preview.")
        preview_columns = st.columns(2, gap="medium", vertical_alignment="top")
        with preview_columns[0]:
            render_slogan_preview_card(
                title="Front artwork preview",
                preview_image=front_preview_image,
                caption=(
                    "Click the artwork to reposition the slogan."
                    if front_safe_box is not None
                    else "Placement controls below."
                ),
                prefix="front",
                anchor_box=front_safe_box or front_movement_box,
                movement_box=front_movement_box,
                slogan_art=cached_slogan_art if front_safe_box is not None else None,
            )
            if config.slogan_text:
                render_slogan_editor_controls("front", "Front artwork")

        with preview_columns[1]:
            render_slogan_preview_card(
                title="Postcard back preview",
                preview_image=back_preview_image,
                caption="Click the back preview to reposition the slogan.",
                prefix="back",
                anchor_box=back_slogan_box,
                movement_box=back_slogan_movement_box,
                slogan_art=cached_slogan_art,
            )
            if config.slogan_text:
                render_slogan_editor_controls("back", "Postcard back")

        if len(variant_records) > 1:
            with st.expander("Slogan options", expanded=False):
                option_columns = st.columns(min(4, len(variant_records)), gap="medium")
                for index, record in enumerate(variant_records):
                    with option_columns[index % len(option_columns)]:
                        with Image.open(BytesIO(record["bytes"])) as variant_image:
                            st.image(
                                variant_image.convert("RGBA"),
                                caption=record["label"],
                                width="stretch",
                            )
                        if st.button(
                            f"Use {record['label']}",
                            key=f"use_slogan_variant_{record['id']}",
                            width="stretch",
                        ):
                            st.session_state.back_slogan_selected_variant_id = record["id"]
                            sync_active_slogan_graphic_from_selected(current_slogan_signature)
                            st.rerun()
                        st.download_button(
                            f"Download {record['label']}",
                            data=record["bytes"],
                            file_name=build_slogan_download_filename(
                                selected_postcard,
                                config.slogan_text,
                                record["label"],
                            ),
                            mime="image/png",
                            key=f"download_slogan_variant_{record['id']}",
                            width="stretch",
                        )

    action_columns = st.columns(2, gap="medium")
    if action_columns[0].button("Generate artwork (Updated Outputs)", type="primary", width="stretch"):
        def _run_final_postcard_pair_work() -> None:
            try:
                if not api_key:
                    raise RuntimeError(
                        "OPENAI_API_KEY is missing. Add it to your environment before generating the final postcard pair."
                    )
                if not config.location_name:
                    raise RuntimeError("Add the postmark name before generating.")
                if not config.slogan_text:
                    raise RuntimeError("Add the slogan before generating.")
                save_final_postcard_pair(
                    api_key,
                    selected_postcard,
                    config,
                    slogan_layout_mode=st.session_state.back_slogan_layout_mode,
                    slogan_letter_spacing=st.session_state.back_slogan_letter_spacing,
                    front_slogan_placement=front_settings,
                    back_slogan_placement=back_settings,
                )
            except Exception as exc:
                st.session_state.status_message = f"Final export failed: {exc}"
                st.session_state.status_level = "error"

        schedule_image_generation_dialog(_run_final_postcard_pair_work)

    if action_columns[1].button("Save backing only (Updated Outputs)", type="secondary", width="stretch"):
        def _run_backing_only_export_work() -> None:
            try:
                if not config.location_name:
                    raise RuntimeError("Add the postmark name before generating.")
                if not config.slogan_text:
                    raise RuntimeError("Add the slogan before generating.")
                back_only_slogan_art = cached_slogan_art
                if back_only_slogan_art is None:
                    if not api_key:
                        raise RuntimeError(
                            "OPENAI_API_KEY is missing. Add it to your environment before generating slogan art."
                        )
                    with openai_status_updates(lambda message: st.warning(message)):
                        back_only_slogan_art, _, _ = build_or_refresh_slogan_graphic(
                            api_key=api_key,
                            selected_postcard=selected_postcard,
                            slogan_text=config.slogan_text,
                            palette=auto_border_colors,
                            layout_mode=st.session_state.back_slogan_layout_mode,
                            letter_spacing=st.session_state.back_slogan_letter_spacing,
                            variant_count=int(st.session_state.back_slogan_variant_count),
                        )
                save_postcard_back_design(
                    config,
                    selected_postcard=selected_postcard,
                    slogan_art=back_only_slogan_art,
                    slogan_placement=back_settings,
                    slogan_layout_mode=st.session_state.back_slogan_layout_mode,
                    slogan_letter_spacing=st.session_state.back_slogan_letter_spacing,
                )
            except Exception as exc:
                st.session_state.status_message = f"Postcard back failed: {exc}"
                st.session_state.status_level = "error"

        schedule_image_generation_dialog(_run_backing_only_export_work)

    with st.expander("Recent backs", expanded=False):
        render_postcard_back_history()



def serialize_validation(validation: Any) -> dict[str, Any]:
    return {
        "width_px": validation.width_px,
        "height_px": validation.height_px,
        "dpi_x": validation.dpi_x,
        "dpi_y": validation.dpi_y,
        "image_format": validation.image_format,
        "mode": validation.mode,
        "compression": validation.compression,
        "width_inches": validation.width_inches,
        "height_inches": validation.height_inches,
        "expected_width_px": validation.expected_width_px,
        "expected_height_px": validation.expected_height_px,
        "expected_dpi": validation.expected_dpi,
        "is_valid": validation.is_valid,
    }


def build_crop_settings(
    crop_box: tuple[int, int, int, int],
    crop_mode: str,
    horizontal_offset_pct: float = 0.0,
    vertical_offset_pct: float = 0.0,
    zoom_factor: float = 1.0,
) -> dict[str, Any]:
    return {
        "crop_mode": crop_mode,
        "horizontal_offset_pct": float(horizontal_offset_pct),
        "vertical_offset_pct": float(vertical_offset_pct),
        "zoom_factor": float(zoom_factor),
        "crop_box": list(crop_box),
    }


def create_variation_record(
    path_set: Any,
    process_result: Any,
    validation: Any,
    crop_settings: dict[str, Any],
) -> dict[str, Any]:
    return {
        "version": path_set.version,
        "source_filename": path_set.source_path.name,
        "source_path": str(path_set.source_path.resolve()),
        "final_filename": path_set.final_path.name,
        "final_path": str(path_set.final_path.resolve()),
        "crop_box": list(process_result.crop_box),
        "source_size": list(process_result.source_size),
        "cropped_size": list(process_result.cropped_size),
        "final_size": list(process_result.final_size),
        "crop_settings": crop_settings,
        "validation": serialize_validation(validation),
    }


def execute_generation_run(
    api_key: str,
    batch_count: int,
    base_name_input: str,
    source_builder: Callable[[OpenAI, Any, int], None],
    metadata_context: dict[str, Any],
    reference_bundle: dict[str, Any] | None = None,
) -> None:
    _is_sticker = is_sticker_product(_session_product_type())
    _final_ext = ".png" if _is_sticker else ".tiff"
    (
        file_base,
        folder_name,
        generation_dir,
        path_sets,
        metadata_path,
        timestamp,
    ) = build_generation_paths(
        primary_image_output_dir(_session_product_type()),
        base_name_input,
        batch_count,
        allow_overwrite=False,
        final_extension=_final_ext,
    )
    saved_reference_assets, saved_reference_relative_paths = persist_reference_bundle(
        reference_bundle,
        generation_dir,
    )

    client = build_openai_client(api_key)
    progress = st.progress(0.0, text="Preparing generation...")
    variations: list[dict[str, Any]] = []

    for index, path_set in enumerate(path_sets, start=1):
        progress_text = f"Generating output {index} of {batch_count}..."
        progress.progress((index - 1) / batch_count, text=progress_text)
        with openai_status_updates(
            lambda message, current_progress=(index - 1) / batch_count: progress.progress(
                current_progress,
                text=message,
            )
        ):
            source_builder(client, path_set, index)
        _tw, _th = artwork_target_pixels(_session_product_type())
        if _is_sticker:
            process_result = process_sticker_image(
                path_set.source_path,
                path_set.final_path,
                target_width_px=_tw,
                target_height_px=_th,
                sticker_shape=_session_sticker_shape(),
            )
        else:
            process_result = process_postcard_image(
                path_set.source_path,
                path_set.final_path,
                target_width_px=_tw,
                target_height_px=_th,
            )
        validation = validate_output_image(
            path_set.final_path,
            expected_width_px=_tw,
            expected_height_px=_th,
        )
        crop_settings = build_crop_settings(process_result.crop_box, crop_mode="auto")
        variations.append(
            create_variation_record(path_set, process_result, validation, crop_settings)
        )

    progress.progress(1.0, text="Saving metadata...")
    contained_files = sorted(
        [path_set.source_path.name for path_set in path_sets]
        + [path_set.final_path.name for path_set in path_sets]
        + [metadata_path.name]
        + saved_reference_relative_paths
    )

    metadata_payload = {
        "timestamp": timestamp,
        "design_surface": "front_artwork",
        "generation_mode": metadata_context["generation_mode"],
        "display_prompt_summary": metadata_context["display_prompt_summary"],
        "file_base": file_base,
        "generation_folder_name": folder_name,
        "generation_folder_path": str(generation_dir.resolve()),
        "project_name": metadata_context["project_name"],
        "original_user_prompt": metadata_context["original_user_prompt"],
        "generation_request_text": metadata_context["generation_request_text"],
        "final_composed_prompt": metadata_context["final_composed_prompt"],
        "selected_style_preset": metadata_context["selected_style_preset"],
        "selected_style_category": metadata_context["selected_style_category"],
        "selected_style_description": metadata_context["selected_style_description"],
        "selected_template_name": metadata_context["selected_template_name"],
        "selected_template_source": metadata_context["selected_template_source"],
        "selected_template_text": metadata_context["selected_template_text"],
        "selected_custom_template": metadata_context["selected_custom_template"],
        "selected_custom_style_template": metadata_context[
            "selected_custom_style_template"
        ],
        "selected_custom_style_template_text": metadata_context[
            "selected_custom_style_template_text"
        ],
        "base_image_path": metadata_context["base_image_path"],
        "base_image_kind": metadata_context["base_image_kind"],
        "base_generation_folder_name": metadata_context["base_generation_folder_name"],
        "base_generation_folder_path": metadata_context["base_generation_folder_path"],
        "base_metadata_path": metadata_context["base_metadata_path"],
        "variation_instructions": metadata_context["variation_instructions"],
        "edit_instructions": metadata_context["edit_instructions"],
        "change_strength": metadata_context["change_strength"],
        "reference_assets": saved_reference_assets,
        "reference_asset_filenames": [asset["filename"] for asset in saved_reference_assets],
        "reference_asset_paths": [asset["path"] for asset in saved_reference_assets],
        "reference_asset_relative_paths": [
            asset["relative_path"] for asset in saved_reference_assets
        ],
        "reference_asset_kinds": [asset["kind"] for asset in saved_reference_assets],
        "reference_text_note_summaries": metadata_context["reference_text_note_summaries"],
        "reference_visual_asset_count": metadata_context["reference_visual_asset_count"],
        "reference_video_count": metadata_context["reference_video_count"],
        "reference_text_count": metadata_context["reference_text_count"],
        "batch_count": batch_count,
        "product_type": _session_product_type(),
        "sticker_shape": _session_sticker_shape(),
        "output_filenames": [variation["final_filename"] for variation in variations],
        "output_paths": [variation["final_path"] for variation in variations],
        "source_image_filenames": [variation["source_filename"] for variation in variations],
        "source_image_paths": [variation["source_path"] for variation in variations],
        "metadata_filename": metadata_path.name,
        "contained_files": contained_files,
        "crop_settings": [variation["crop_settings"] for variation in variations],
    }
    save_generation_metadata(metadata_path, metadata_payload)

    st.session_state.latest_run = {
        "generation_folder_name": folder_name,
        "generation_folder_path": str(generation_dir.resolve()),
        "metadata_path": str(metadata_path.resolve()),
        "contained_files": contained_files,
        "variations": variations,
        "metadata": metadata_payload,
    }
    if _is_sticker:
        st.session_state.status_message = (
            f"Saved {batch_count} sticker source + PNG export(s) at 300 DPI and metadata. "
            "Use crop controls to frame the design inside the die shape."
        )
    else:
        st.session_state.status_message = (
            f"Saved {batch_count} TIFF file(s) and metadata successfully."
        )
    st.session_state.status_level = "success"
    progress.progress(1.0, text="Generation complete.")
    time.sleep(0.2)
    progress.empty()
    st.success(st.session_state.status_message)


# ─────────────────────────────────────────────────────────────────────────────
# Multi-preset batch generation (up to 5 prompt presets queued as one job).
# Runs in a background thread so the Streamlit UI stays responsive; uses the
# same pure-Python primitives as ``execute_generation_run`` so outputs land in
# the normal Designs library and are indistinguishable from single generations.
# ─────────────────────────────────────────────────────────────────────────────

PRESET_BATCH_SESSION_SUFFIX = "::preset_batch"
PRESET_BATCH_MAX = 5


def _preset_batch_session_id() -> str:
    return f"{_get_session_id()}{PRESET_BATCH_SESSION_SUFFIX}"


def _derive_preset_base_name(preset_label: str) -> str:
    """Turn ``"07 · Gulf dawn dolphin pod"`` into a clean filename base."""
    text = (preset_label or "").strip()
    if "·" in text:
        text = text.split("·", 1)[1]
    text = text.strip().strip("-").strip()
    return sanitize_filename_base(text) or "preset_design"


def run_preset_batch_generation(
    api_key: str,
    preset_names: list[str],
    product_type: str,
    session_id: str,
) -> dict[str, Any]:
    """Generate one postcard per prompt preset, serially, at top quality.

    Returns a summary dict the fragment uses to render completion state. Each
    individual generation is saved as its own Designs folder with full metadata
    so failures mid-batch never lose earlier successes.
    """
    if not api_key:
        raise RuntimeError("OPENAI_API_KEY is missing. Add it to your environment and try again.")
    if not preset_names:
        raise RuntimeError("Queue at least one preset before starting a batch.")
    if len(preset_names) > PRESET_BATCH_MAX:
        raise RuntimeError(f"Batches are capped at {PRESET_BATCH_MAX} presets at a time.")

    invalid = [name for name in preset_names if name not in PROMPT_PRESETS]
    if invalid:
        raise RuntimeError(f"Unknown preset(s): {', '.join(invalid)}")

    client = build_openai_client(api_key)
    is_sticker = is_sticker_product(product_type)
    final_ext = ".png" if is_sticker else ".tiff"
    target_width, target_height = artwork_target_pixels(product_type)
    output_dir = primary_image_output_dir(product_type)

    results: list[dict[str, Any]] = []
    errors: list[dict[str, str]] = []
    total = len(preset_names)

    for index, preset_name in enumerate(preset_names, start=1):
        short_label = preset_name.split("·", 1)[-1].strip()
        update_task_progress(
            session_id,
            f"Generating {index}/{total} · {short_label}...",
        )

        try:
            preset_prompt = PROMPT_PRESETS[preset_name].strip()
            if not preset_prompt:
                raise RuntimeError("Preset has an empty prompt body.")

            template_name = PROMPT_PRESET_TEMPLATES.get(preset_name) or NO_TEMPLATE_LABEL
            scoped_style_name = PROMPT_PRESET_STYLE_PRESETS.get(preset_name, "")
            resolved_style = resolve_style_preset_for_prompt(
                scoped_style_name,
                template_name,
            )

            composed_prompt = build_generation_prompt(
                preset_prompt,
                resolved_style["name"],
                product_type=product_type,
                sticker_shape=STICKER_SHAPE_OPTIONS[0] if is_sticker else "",
                design_template_name=template_name if template_name != NO_TEMPLATE_LABEL else "",
            )

            base_name = _derive_preset_base_name(preset_name)
            (
                file_base,
                folder_name,
                generation_dir,
                path_sets,
                metadata_path,
                timestamp,
            ) = build_generation_paths(
                output_dir,
                base_name,
                1,
                allow_overwrite=False,
                final_extension=final_ext,
            )

            path_set = path_sets[0]
            generate_source_image(
                client,
                composed_prompt,
                path_set.source_path,
                transparent_bg=is_sticker,
            )

            if is_sticker:
                process_result = process_sticker_image(
                    path_set.source_path,
                    path_set.final_path,
                    target_width_px=target_width,
                    target_height_px=target_height,
                    sticker_shape=STICKER_SHAPE_OPTIONS[0],
                )
            else:
                process_result = process_postcard_image(
                    path_set.source_path,
                    path_set.final_path,
                    target_width_px=target_width,
                    target_height_px=target_height,
                )
            validation = validate_output_image(
                path_set.final_path,
                expected_width_px=target_width,
                expected_height_px=target_height,
            )
            crop_settings = build_crop_settings(process_result.crop_box, crop_mode="auto")
            variation = create_variation_record(
                path_set, process_result, validation, crop_settings
            )

            metadata_payload = {
                "timestamp": timestamp,
                "design_surface": "front_artwork",
                "generation_mode": "new",
                "display_prompt_summary": preset_prompt,
                "file_base": file_base,
                "generation_folder_name": folder_name,
                "generation_folder_path": str(generation_dir.resolve()),
                "project_name": "",
                "original_user_prompt": preset_prompt,
                "generation_request_text": preset_prompt,
                "final_composed_prompt": composed_prompt,
                "selected_style_preset": resolved_style["name"],
                "selected_style_category": resolved_style["category"],
                "selected_style_description": resolved_style["description"],
                "selected_template_name": template_name if template_name != NO_TEMPLATE_LABEL else None,
                "selected_template_source": "builtin" if template_name != NO_TEMPLATE_LABEL else "none",
                "selected_template_text": None,
                "selected_custom_template": None,
                "selected_custom_style_template": None,
                "selected_custom_style_template_text": None,
                "base_image_path": None,
                "base_image_kind": None,
                "base_generation_folder_name": None,
                "base_generation_folder_path": None,
                "base_metadata_path": None,
                "variation_instructions": None,
                "edit_instructions": None,
                "change_strength": None,
                "reference_assets": [],
                "reference_asset_filenames": [],
                "reference_asset_paths": [],
                "reference_asset_relative_paths": [],
                "reference_asset_kinds": [],
                "reference_text_note_summaries": [],
                "reference_visual_asset_count": 0,
                "reference_video_count": 0,
                "reference_text_count": 0,
                "batch_count": 1,
                "product_type": product_type,
                "sticker_shape": STICKER_SHAPE_OPTIONS[0] if is_sticker else "",
                "output_filenames": [variation["final_filename"]],
                "output_paths": [variation["final_path"]],
                "source_image_filenames": [variation["source_filename"]],
                "source_image_paths": [variation["source_path"]],
                "metadata_filename": metadata_path.name,
                "contained_files": sorted(
                    [
                        path_set.source_path.name,
                        path_set.final_path.name,
                        metadata_path.name,
                    ]
                ),
                "crop_settings": [variation["crop_settings"]],
                "preset_batch_origin": {
                    "preset_name": preset_name,
                    "batch_index": index,
                    "batch_total": total,
                },
            }
            save_generation_metadata(metadata_path, metadata_payload)

            results.append(
                {
                    "preset_name": preset_name,
                    "short_label": short_label,
                    "final_path": variation["final_path"],
                    "source_path": variation["source_path"],
                    "metadata_path": str(metadata_path.resolve()),
                    "generation_folder_path": str(generation_dir.resolve()),
                    "folder_name": folder_name,
                }
            )
        except Exception as exc:
            errors.append({"preset_name": preset_name, "error": str(exc)})

    return {
        "kind": "preset_batch",
        "total": total,
        "success_count": len(results),
        "error_count": len(errors),
        "results": results,
        "errors": errors,
        "product_type": product_type,
    }


def get_recent_image_lookup() -> dict[str, dict[str, Any]]:
    recent_images = load_recent_image_records(
        output_dir=(OUTPUTS_DIR, SCREEN_PRINT_OUTPUTS_DIR, STICKER_OUTPUTS_DIR, LEGACY_OUTPUTS_DIR),
        history_limit=None,
        image_limit=None,
    )
    _pt = _session_product_type()
    filtered = [
        item
        for item in recent_images
        if item.get("product_type", "Postcard") == _pt
    ]
    return {item["id"]: item for item in filtered}


# Stable scratch folder for ad-hoc uploads in the Edit Existing flow.
# We persist uploads here (instead of using ``NamedTemporaryFile``) so the
# path survives Streamlit reruns and the deferred ``schedule_image_generation_dialog``
# work — those run after the script body has already exited, by which time
# a ``NamedTemporaryFile`` would have been GC'd. Hash-keyed names make the
# write idempotent and let the same file re-resolve to the same path.
EDIT_UPLOAD_DIR = Path(tempfile.gettempdir()) / "vizualize_edit_uploads"


def build_uploaded_edit_source(uploaded_file: Any) -> dict[str, Any] | None:
    """Persist an ad-hoc upload and return a ``selected_recent_image``-shaped dict.

    The Edit Existing flow only reads ``image_path`` (for OpenAI),
    ``file_base`` / ``generation_folder_name`` (for default project name),
    and a handful of optional metadata fields used by ``build_edit_prompt``
    (``original_user_prompt``, ``selected_style_preset`` etc.) — all of
    which are safe as empty strings for an uploaded file. So we just
    synthesize the shape rather than threading a separate code path.

    Returns ``None`` if no file was provided.
    """
    if uploaded_file is None:
        return None

    raw_bytes = uploaded_file.getvalue()
    if not raw_bytes:
        return None

    digest = hashlib.sha1(raw_bytes).hexdigest()[:16]
    suffix = Path(uploaded_file.name or "upload").suffix.lower() or ".bin"
    EDIT_UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
    target_path = EDIT_UPLOAD_DIR / f"{digest}{suffix}"
    if not target_path.exists():
        target_path.write_bytes(raw_bytes)

    stem = Path(uploaded_file.name or "uploaded_image").stem or "uploaded_image"
    file_base = sanitize_filename_base(stem) or "uploaded_image"
    return {
        "id": f"upload:{digest}",
        "label": f"Upload | {uploaded_file.name}",
        "product_type": _session_product_type(),
        "image_kind": "uploaded",
        "image_path": str(target_path.resolve()),
        "filename": uploaded_file.name,
        "generation_folder_name": file_base,
        "generation_folder_path": "",
        "timestamp": "Uploaded just now",
        "prompt_summary": "",
        "file_base": file_base,
        "generation_mode": "uploaded",
        "metadata_path": "",
        "original_user_prompt": "",
        "display_prompt_summary": "",
        "selected_style_preset": "",
        "selected_style_category": "",
        "selected_template_name": "",
        "selected_custom_style_template": "",
    }


def get_selected_recent_image(
    recent_image_lookup: dict[str, dict[str, Any]],
) -> dict[str, Any] | None:
    if not recent_image_lookup:
        return None

    selected_id = st.session_state.get(RECENT_IMAGE_SELECTION_KEY, "")
    if selected_id not in recent_image_lookup:
        selected_id = next(iter(recent_image_lookup))
        st.session_state[RECENT_IMAGE_SELECTION_KEY] = selected_id
        st.session_state[RECENT_IMAGE_WIDGET_KEY] = selected_id

    return recent_image_lookup.get(selected_id)


def sync_recent_image_selection() -> None:
    widget_value = st.session_state.get(RECENT_IMAGE_WIDGET_KEY, "")
    st.session_state[RECENT_IMAGE_SELECTION_KEY] = widget_value


def build_crop_key_prefix(variation: dict[str, Any]) -> str:
    folder_name = Path(variation["final_path"]).parent.name
    return sanitize_filename_base(f"{folder_name}_v{variation['version']}")


def ensure_crop_control_state(variation: dict[str, Any]) -> str:
    key_prefix = build_crop_key_prefix(variation)
    saved_crop = variation.get("crop_settings") or build_crop_settings(
        tuple(variation["crop_box"]),
        crop_mode="auto",
    )

    defaults = {
        f"{key_prefix}_horizontal": saved_crop.get("horizontal_offset_pct", 0.0),
        f"{key_prefix}_vertical": saved_crop.get("vertical_offset_pct", 0.0),
        f"{key_prefix}_zoom": saved_crop.get("zoom_factor", 1.0),
    }
    for key, value in defaults.items():
        if key not in st.session_state:
            st.session_state[key] = value

    return key_prefix


def reset_crop_controls_to_saved(variation: dict[str, Any]) -> None:
    key_prefix = build_crop_key_prefix(variation)
    saved_crop = variation.get("crop_settings") or build_crop_settings(
        tuple(variation["crop_box"]),
        crop_mode="auto",
    )
    st.session_state[f"{key_prefix}_horizontal"] = saved_crop.get(
        "horizontal_offset_pct",
        0.0,
    )
    st.session_state[f"{key_prefix}_vertical"] = saved_crop.get(
        "vertical_offset_pct",
        0.0,
    )
    st.session_state[f"{key_prefix}_zoom"] = saved_crop.get("zoom_factor", 1.0)


def reset_crop_controls_to_auto(variation: dict[str, Any]) -> None:
    key_prefix = build_crop_key_prefix(variation)
    st.session_state[f"{key_prefix}_horizontal"] = 0.0
    st.session_state[f"{key_prefix}_vertical"] = 0.0
    st.session_state[f"{key_prefix}_zoom"] = 1.0


def apply_crop_to_latest_run(
    variation_index: int,
    crop_mode: str,
    horizontal_offset_pct: float = 0.0,
    vertical_offset_pct: float = 0.0,
    zoom_factor: float = 1.0,
) -> None:
    latest_run = st.session_state.latest_run
    variation = latest_run["variations"][variation_index]
    source_size = tuple(variation["source_size"])
    tw, th = _artwork_px_from_metadata(latest_run.get("metadata"))

    if crop_mode == "manual":
        crop_box = compute_adjusted_crop_box(
            source_size,
            horizontal_offset_pct=horizontal_offset_pct,
            vertical_offset_pct=vertical_offset_pct,
            zoom_factor=zoom_factor,
            target_width_px=tw,
            target_height_px=th,
        )
    else:
        crop_box = None
        horizontal_offset_pct = 0.0
        vertical_offset_pct = 0.0
        zoom_factor = 1.0

    if is_sticker_product(_session_product_type()):
        _st_shape = (
            (latest_run.get("metadata") or {}).get("sticker_shape") or _session_sticker_shape()
        )
        process_result = process_sticker_image(
            variation["source_path"],
            variation["final_path"],
            crop_box=crop_box,
            target_width_px=tw,
            target_height_px=th,
            sticker_shape=_st_shape,
        )
    else:
        process_result = process_postcard_image(
            variation["source_path"],
            variation["final_path"],
            crop_box=crop_box,
            target_width_px=tw,
            target_height_px=th,
        )
    validation = validate_output_image(
        variation["final_path"],
        expected_width_px=tw,
        expected_height_px=th,
    )

    variation["crop_box"] = list(process_result.crop_box)
    variation["cropped_size"] = list(process_result.cropped_size)
    variation["final_size"] = list(process_result.final_size)
    variation["validation"] = serialize_validation(validation)
    variation["crop_settings"] = build_crop_settings(
        process_result.crop_box,
        crop_mode=crop_mode,
        horizontal_offset_pct=horizontal_offset_pct,
        vertical_offset_pct=vertical_offset_pct,
        zoom_factor=zoom_factor,
    )

    latest_run["metadata"]["crop_settings"] = [
        item["crop_settings"] for item in latest_run["variations"]
    ]
    save_generation_metadata(Path(latest_run["metadata_path"]), latest_run["metadata"])
    st.session_state.latest_run = latest_run
    st.session_state.status_message = (
        f"Updated crop and re-exported {variation['final_filename']} successfully."
    )
    st.session_state.status_level = "success"


def render_validation_panel(
    validation: dict[str, Any],
    product_type: str | None = None,
) -> None:
    render_section_heading(
        "Validation",
        "Output check",
        "",
    )
    st.code(
        "\n".join(
            [
                f"Width: {validation['width_px']} px",
                f"Height: {validation['height_px']} px",
                f"DPI: {validation['dpi_x']:.0f} / {validation['dpi_y']:.0f}",
                f"Format: {validation['image_format']}",
                f"Color mode: {validation['mode']}",
                f"Compression: {validation['compression']}",
                (
                    "Photoshop size: "
                    f"{validation['width_inches']:.2f} x {validation['height_inches']:.2f} in"
                ),
            ]
        ),
        language="text",
    )

    _pt = (product_type or "").strip()
    if validation["is_valid"]:
        if is_sticker_product(_pt):
            st.success(
                "Validated: "
                f"{validation['expected_width_px']} x {validation['expected_height_px']} px, "
                f"{validation['expected_dpi']} DPI, PNG, die-cut shape applied."
            )
        else:
            st.success(
                "Validated: "
                f"{validation['expected_width_px']} x {validation['expected_height_px']} px, "
                f"{validation['expected_dpi']} DPI, TIFF, RGB, TIFF LZW compression."
            )
    else:
        st.error("Validation failed. Review this export before production use.")


def render_crop_editor(
    variation_index: int,
    variation: dict[str, Any],
    latest_run_meta: dict[str, Any] | None = None,
) -> None:
    key_prefix = ensure_crop_control_state(variation)
    source_size = tuple(variation["source_size"])
    current_horizontal = float(st.session_state[f"{key_prefix}_horizontal"])
    current_vertical = float(st.session_state[f"{key_prefix}_vertical"])
    current_zoom = float(st.session_state[f"{key_prefix}_zoom"])
    tw, th = _artwork_px_from_metadata(st.session_state.get("latest_run", {}).get("metadata"))

    current_crop_box = compute_adjusted_crop_box(
        source_size,
        horizontal_offset_pct=current_horizontal,
        vertical_offset_pct=current_vertical,
        zoom_factor=current_zoom,
        target_width_px=tw,
        target_height_px=th,
    )
    saved_crop_box = tuple(variation["crop_box"])
    preview_overlay = create_crop_overlay_preview(
        variation["source_path"],
        current_crop_box,
        target_width_px=tw,
        target_height_px=th,
    )
    crop_preview = create_processed_preview(
        variation["source_path"],
        current_crop_box,
        target_width_px=tw,
        target_height_px=th,
    )
    _meta = latest_run_meta or {}
    _pt = (_meta.get("product_type") or _session_product_type() or "").strip()
    if is_sticker_product(_pt):
        _st_shape = _meta.get("sticker_shape") or st.session_state.get("sticker_shape", "Circle")
        final_export_preview = apply_sticker_die_cut_mask(
            crop_preview.convert("RGBA"),
            _st_shape,
        )
        _right_caption = (
            f"Sticker die-cut preview ({_st_shape}) — use sliders so subjects stay inside the shape"
        )
    else:
        final_export_preview = crop_preview
        _right_caption = "Final crop/export preview"

    render_section_heading(
        "Crop control",
        "Crop",
        "",
    )
    control_columns = st.columns(3)
    control_columns[0].slider(
        "Move crop left / right",
        min_value=-100.0,
        max_value=100.0,
        value=current_horizontal,
        step=1.0,
        key=f"{key_prefix}_horizontal",
    )
    control_columns[1].slider(
        "Move crop up / down",
        min_value=-100.0,
        max_value=100.0,
        value=current_vertical,
        step=1.0,
        key=f"{key_prefix}_vertical",
    )
    control_columns[2].slider(
        "Zoom crop",
        min_value=MIN_ZOOM_FACTOR,
        max_value=MAX_ZOOM_FACTOR,
        value=current_zoom,
        step=0.01,
        key=f"{key_prefix}_zoom",
    )

    preview_columns = st.columns(2)
    with preview_columns[0]:
        st.markdown("**Source image with crop box**")
        st.image(preview_overlay, width="stretch")

    with preview_columns[1]:
        st.markdown(f"**{_right_caption}**")
        st.image(final_export_preview, width="stretch")

    if current_crop_box != saved_crop_box:
        _crop_fmt = "PNG" if is_sticker_product(_pt) else "TIFF"
        st.info(f"The preview shows unsaved crop adjustments. Apply them to update the {_crop_fmt}.")
    else:
        current_mode = variation.get("crop_settings", {}).get("crop_mode", "auto")
        st.caption(f"Current saved crop mode: {current_mode}")

    button_columns = st.columns(3)
    if button_columns[0].button("Use Auto Crop", key=f"{key_prefix}_use_auto"):
        reset_crop_controls_to_auto(variation)
        apply_crop_to_latest_run(variation_index, crop_mode="auto")
        st.rerun()

    if button_columns[1].button("Apply Manual Crop", key=f"{key_prefix}_apply_manual"):
        apply_crop_to_latest_run(
            variation_index,
            crop_mode="manual",
            horizontal_offset_pct=float(st.session_state[f"{key_prefix}_horizontal"]),
            vertical_offset_pct=float(st.session_state[f"{key_prefix}_vertical"]),
            zoom_factor=float(st.session_state[f"{key_prefix}_zoom"]),
        )
        st.rerun()

    if button_columns[2].button("Reset Crop", key=f"{key_prefix}_reset_crop"):
        reset_crop_controls_to_saved(variation)
        st.rerun()


def render_latest_run(latest_run: dict[str, Any]) -> None:
    tabs = st.tabs(
        [f"Version {variation['version']}" for variation in latest_run["variations"]]
    )
    for index, (tab, variation) in enumerate(zip(tabs, latest_run["variations"])):
        with tab:
            crop_column, validation_column = st.columns([1.45, 1], gap="large")
            with crop_column:
                if variation.get("subject_path") and variation.get("background_path"):
                    component_columns = st.columns(3, gap="medium")
                    component_columns[0].image(
                        load_preview_image(variation["background_path"]),
                        caption="Background PNG",
                        width="stretch",
                    )
                    with Image.open(variation["subject_path"]) as subject_preview:
                        component_columns[1].image(
                            subject_preview.convert("RGBA"),
                            caption="Subject PNG",
                            width="stretch",
                        )
                    component_columns[2].image(
                        load_preview_image(variation["source_path"]),
                        caption="Composite source",
                        width="stretch",
                    )
                with st.container(border=True):
                    render_crop_editor(index, variation, latest_run_meta=latest_run.get("metadata"))
            with validation_column:
                with st.container(border=True):
                    render_validation_panel(
                        variation["validation"],
                        product_type=latest_run.get("metadata", {}).get("product_type"),
                    )


def render_recent_generation_gallery() -> None:
    recent_history = load_recent_generation_history(limit=6)

    if not recent_history:
        st.info("No saved generation metadata yet.")
        return

    for entry in recent_history:
        preview_candidates = entry.get("output_paths", []) + entry.get("source_image_paths", [])
        preview_path = next((path for path in preview_candidates if Path(path).exists()), None)
        summary = summarize_text(
            entry.get("display_prompt_summary") or entry.get("original_user_prompt", "")
        )
        with st.container(border=True):
            columns = st.columns([1, 1.35], gap="medium")
            with columns[0]:
                if preview_path:
                    st.image(load_preview_image(preview_path), width="stretch")
            with columns[1]:
                st.markdown(f"**{entry.get('generation_folder_name', 'Unnamed run')}**")
                st.write(f"Mode: {entry.get('generation_mode', 'new')}")
                st.write(f"Timestamp: {entry.get('timestamp', 'Unknown')}")
                st.write(f"Prompt summary: {summary}")
                st.write(
                    "Style: "
                    f"{entry.get('selected_style_preset', '')}"
                    f" [{entry.get('selected_style_category', 'Unknown category')}]"
                )


def render_recent_history() -> None:
    recent_history = load_recent_generation_history(limit=8)

    if not recent_history:
        st.info("No saved generation metadata yet.")
        return

    for entry in recent_history:
        timestamp = entry.get("timestamp", "Unknown timestamp")
        base_name = entry.get("file_base", "postcard_art")
        batch_count = entry.get("batch_count", 1)
        mode_label = entry.get("generation_mode", "new")
        header = f"{timestamp} | {base_name} | {mode_label} | {batch_count} output(s)"
        with st.expander(header, expanded=False):
            st.write(
                entry.get("display_prompt_summary")
                or entry.get("original_user_prompt", "")
            )
            st.caption(entry.get("generation_folder_path", ""))
            st.caption(", ".join(entry.get("output_filenames", [])))
            with st.expander("Full prompt", expanded=False):
                st.code(entry.get("final_composed_prompt", ""), language="text")


def render_recent_image_selector(
    recent_image_lookup: dict[str, dict[str, Any]],
    title: str,
) -> dict[str, Any] | None:
    if not recent_image_lookup:
        st.info("No recent images are available yet. Generate a design first.")
        return None

    option_ids = list(recent_image_lookup.keys())
    selected_id = st.session_state.get(RECENT_IMAGE_SELECTION_KEY, "")
    if selected_id not in recent_image_lookup:
        selected_id = option_ids[0]
        st.session_state[RECENT_IMAGE_SELECTION_KEY] = selected_id

    widget_selected_id = st.session_state.get(RECENT_IMAGE_WIDGET_KEY, "")
    if widget_selected_id not in recent_image_lookup or widget_selected_id != selected_id:
        st.session_state[RECENT_IMAGE_WIDGET_KEY] = selected_id

    render_section_heading(
        "Reference image",
        "Base image",
        "",
    )
    selected_id = st.selectbox(
        title,
        options=option_ids,
        key=RECENT_IMAGE_WIDGET_KEY,
        on_change=sync_recent_image_selection,
        format_func=lambda option_id: recent_image_lookup[option_id]["label"],
    )
    if selected_id not in recent_image_lookup:
        selected_id = option_ids[0]

    st.session_state[RECENT_IMAGE_SELECTION_KEY] = selected_id
    selected_item = recent_image_lookup[selected_id]

    preview_columns = st.columns([2, 1])
    with preview_columns[0]:
        st.image(
            load_preview_image(selected_item["image_path"]),
            caption=selected_item["filename"],
            width="stretch",
        )
    with preview_columns[1]:
        st.markdown(f"**{selected_item['generation_folder_name']}**")
        st.caption(selected_item["filename"])
        st.caption(selected_item["timestamp"])
        if selected_item["prompt_summary"]:
            st.caption(selected_item["prompt_summary"])
        style_label = selected_item.get("selected_style_preset", "")
        category_label = selected_item.get("selected_style_category", "")
        if style_label:
            st.caption(f"{style_label} [{category_label}]")

    return selected_item


def render_brand_lab() -> None:
    """Ephemeral preview surface for all Vizualize marks.

    Accessed via the 'Brand' pill in the top bar (?page=brand-lab). Renders
    every icon at three sizes, the wordmark on light + dark glass, the
    monogram solo, all lockups, the looping signature, and a live placement
    preview (top bar / boot / orb / favicon) that reflects the icon selected
    via ?icon=<key>.
    """
    params = st.query_params
    selected_icon = params.get("icon") or BRAND_PRIMARY_ICON
    if selected_icon not in BRAND_ICON_REGISTRY:
        selected_icon = BRAND_PRIMARY_ICON

    back_href = "?mode=" + (st.session_state.get("media_mode") or "Image")

    hero_signature = signature_animation(size=140)

    icon_cards_html: list[str] = []
    for key, label in BRAND_ICON_LABELS.items():
        is_selected = "is-selected" if key == selected_icon else ""
        card_href = f"?page=brand-lab&amp;icon={key}"
        icon_cards_html.append(
            f'<a href="{card_href}" target="_self" class="vz-lab-card {is_selected}">'
            f'<div class="vz-lab-card-sizes">'
            f'{brand_icon(key, size=16)}'
            f'{brand_icon(key, size=40)}'
            f'{brand_icon(key, size=72)}'
            f'</div>'
            f'<div class="vz-lab-card-label">{escape(label)}</div>'
            f'</a>'
        )
    icon_grid_html = "".join(icon_cards_html)

    wordmark_html = wordmark(size=44)
    wordmark_dark = wordmark(size=44)

    monogram_html = monogram(size=160)

    lockup_rows_html: list[str] = []
    for key, label in BRAND_ICON_LABELS.items():
        lockup_html = lockup(icon=key, size=20)
        lockup_rows_html.append(
            f'<div class="vz-lab-lockup-row">'
            f'<div class="vz-lab-card-label">{escape(label)} lockup</div>'
            f'{lockup_html}'
            f'</div>'
        )
    lockups_html = "".join(lockup_rows_html)

    preview_lockup = lockup(icon=selected_icon, size=18)
    preview_boot = signature_animation(size=120)
    preview_orb_icon = brand_icon(selected_icon, size=180)
    preview_fav_icon = brand_icon(selected_icon, size=28, animate=False)

    st.markdown(
        f'<div class="vz-lab-wrap">'
        f'<a href="{back_href}" target="_self" class="vz-lab-back-link">&larr; Back to app</a>'
        f'<div class="vz-lab-hero">{hero_signature}</div>'

        f'<div class="vz-lab-section">'
        f'<div class="vz-lab-section-title">Icons (click to select)</div>'
        f'<div class="vz-lab-section-body">'
        f'Seven candidate marks, each shown at 16 / 40 / 72 pixels. The selected '
        f'mark drives the placement previews below. To make it the canonical one, '
        f'change <code>BRAND_PRIMARY_ICON</code> near the top of app.py.'
        f'</div>'
        f'<div class="vz-lab-grid">{icon_grid_html}</div>'
        f'</div>'

        f'<div class="vz-lab-section">'
        f'<div class="vz-lab-section-title">Wordmark</div>'
        f'<div class="vz-lab-section-body">On light and dark glass — same SVG, duo gradient baked in.</div>'
        f'<div class="vz-lab-preview-wrap">'
        f'<div class="vz-lab-wordmark-panel is-light">{wordmark_html}</div>'
        f'<div class="vz-lab-wordmark-panel is-dark">{wordmark_dark}</div>'
        f'</div>'
        f'</div>'

        f'<div class="vz-lab-section">'
        f'<div class="vz-lab-section-title">Monogram</div>'
        f'<div class="vz-lab-section-body">Single-letter V, scales from favicon to brand-pad hero.</div>'
        f'<div class="vz-lab-wordmark-panel is-dark" style="min-height:200px;">{monogram_html}</div>'
        f'</div>'

        f'<div class="vz-lab-section">'
        f'<div class="vz-lab-section-title">Lockups</div>'
        f'<div class="vz-lab-section-body">Icon + wordmark paired, one variant per mark.</div>'
        f'<div class="vz-lab-grid">{lockups_html}</div>'
        f'</div>'

        f'<div class="vz-lab-section">'
        f'<div class="vz-lab-section-title">Placement preview — {escape(BRAND_ICON_LABELS[selected_icon])}</div>'
        f'<div class="vz-lab-section-body">How the selected mark looks in each live surface.</div>'
        f'<div class="vz-lab-preview-wrap">'

        f'<div class="vz-lab-preview-card">'
        f'<h4>Top bar</h4>'
        f'<div class="vz-lab-preview-topbar">'
        f'<span style="color:var(--text-2);font-size:12px;">Image &middot; Video &middot; Audio</span>'
        f'{preview_lockup}'
        f'</div>'
        f'</div>'

        f'<div class="vz-lab-preview-card">'
        f'<h4>Boot signature</h4>'
        f'<div class="vz-lab-preview-boot">{preview_boot}</div>'
        f'</div>'

        f'<div class="vz-lab-preview-card">'
        f'<h4>Generation orb slot</h4>'
        f'<div class="vz-lab-preview-orb">{preview_orb_icon}</div>'
        f'</div>'

        f'<div class="vz-lab-preview-card">'
        f'<h4>Browser tab (favicon is always orbital-V)</h4>'
        f'<div class="vz-lab-preview-favicon">'
        f'<div class="vz-lab-preview-favicon-tab">'
        f'{preview_fav_icon}'
        f'<span>Vizualize</span>'
        f'</div>'
        f'<span style="font-family:var(--font-mono);font-size:11px;color:var(--text-2);">'
        f'Favicon is rasterized via PIL in build_favicon_image()'
        f'</span>'
        f'</div>'
        f'</div>'

        f'</div>'
        f'</div>'

        f'</div>',
        unsafe_allow_html=True,
    )


def main() -> None:
    st.set_page_config(
        page_title=DISPLAY_TITLE,
        page_icon=build_favicon_image(128),
        layout="wide",
    )
    ensure_storage()
    initialize_session_state()
    inject_app_styles()
    try:
        _main_body()
    finally:
        render_app_footer()


def _main_body() -> None:

    custom_design_templates = load_custom_templates()
    design_template_options = build_design_template_options(custom_design_templates)
    recent_image_lookup = get_recent_image_lookup()
    all_history = load_recent_generation_history(limit=None)
    gallery_items = build_gallery_items(
        all_history,
        current_product_type=st.session_state.get("product_type", "Postcard"),
    )

    if st.session_state.template_selection not in design_template_options:
        st.session_state.template_selection = get_design_template_names()[0]

    if st.session_state.get("prompt_preset") not in PROMPT_PRESETS:
        st.session_state.prompt_preset = DEFAULT_PROMPT_PRESET

    available_styles = get_style_names_for_design_template(
        st.session_state.template_selection
    )
    if st.session_state.style_preset not in available_styles:
        st.session_state.style_preset = available_styles[0]
    st.session_state.style_category = resolve_style_preset_for_prompt(
        st.session_state.style_preset,
        st.session_state.template_selection,
    )["category"]

    api_key = os.getenv("OPENAI_API_KEY", "").strip()
    gemini_api_key = os.getenv("GEMINI_API_KEY", "").strip()
    xai_api_key = os.getenv("XAI_API_KEY", "").strip()
    kling_access_key = os.getenv("KLING_ACCESS_KEY", "").strip()
    kling_secret_key = os.getenv("KLING_SECRET_KEY", "").strip()
    fal_key = os.getenv("FAL_KEY", "").strip()
    elevenlabs_api_key = os.getenv("ELEVENLABS_API_KEY", "").strip()
    render_app_header()

    # ── Footer Library modal trigger (consumed once, then cleared) ─────────
    # The footer "Library" pill is an ``<a>`` linking to ``?library=1``.  We
    # strip the query param on consumption so a refresh doesn't re-open the
    # dialog; the modal itself is rendered by ``_render_library_dialog``.
    if st.query_params.get("library") == "1":
        try:
            del st.query_params["library"]
        except KeyError:
            pass
        st.session_state["_library_modal_open"] = True
    if st.session_state.pop("_library_modal_open", False):
        try:
            _render_library_dialog()
        except Exception as exc:  # pragma: no cover - defensive UI guard
            st.error(f"Library modal failed to open: {exc}")

    if st.query_params.get("page") == "brand-lab":
        render_brand_lab()
        return

    if st.session_state.media_mode == "Video":
        render_video_workspace(api_key, gemini_api_key, xai_api_key, kling_access_key, kling_secret_key, fal_key, elevenlabs_api_key)
        return
    if st.session_state.media_mode == "Audio":
        AUDIO_OUTPUTS_DIR.mkdir(parents=True, exist_ok=True)
        render_audio_workspace(api_key=api_key, elevenlabs_api_key=elevenlabs_api_key)
        return

    st.markdown('<div class="pt-app-shell"></div>', unsafe_allow_html=True)
    _img = st.session_state.media_mode == "Image"
    _ws = st.session_state.workspace_page

    # AR setup is a single full-width scrolling page — intentionally
    # breaks out of the standard 3-column (controls / center preview /
    # right library) layout so the two stacked steps (Finalize design,
    # AR setup) can each breathe across the viewport.
    if _img and _ws == AR_WORKSPACE:
        _pad_l, _pad_main, _pad_r = st.columns([0.04, 3.92, 0.04], gap="small")
        with _pad_main:
            render_ar_setup_page(api_key)
        return

    if _img and _ws == POSTCARD_BACK_WORKSPACE:
        # Narrower left / wider center so front + back previews fit side by side
        layout_columns = st.columns([0.72, 2.72, 0.72], gap="medium")
    elif _img and _ws == QR_INTEGRATION_WORKSPACE:
        layout_columns = st.columns([0.72, 2.72, 0.72], gap="medium")
    elif _img:
        # Front artwork, PNG: wider left control column
        layout_columns = st.columns([1.08, 2.36, 0.72], gap="large")
    else:
        layout_columns = st.columns([0.72, 2.72, 0.72], gap="medium")

    with layout_columns[0]:
        render_image_control_rail(api_key_present=bool(api_key))
        workspace = st.session_state.workspace_page
        if workspace == FRONT_ARTWORK_WORKSPACE:
            render_front_artwork_controls(
                api_key=api_key,
                design_template_options=design_template_options,
                recent_image_lookup=recent_image_lookup,
                custom_design_templates=custom_design_templates,
            )
        elif workspace == POSTCARD_BACK_WORKSPACE:
            with st.container(border=True):
                render_postcard_back_workspace(api_key)
        elif workspace == QR_INTEGRATION_WORKSPACE:
            render_qr_integration_workspace()
        elif workspace == PNG_CONVERTER_WORKSPACE:
            render_png_converter_workspace()

    with layout_columns[2]:
        render_right_library_panel(gallery_items)

    with layout_columns[1]:
        workspace = st.session_state.workspace_page
        if (
            workspace == FRONT_ARTWORK_WORKSPACE
            and st.session_state.show_design_gallery
        ):
            render_visual_library(gallery_items)
            return

        if workspace == FRONT_ARTWORK_WORKSPACE:
            latest_run = st.session_state.latest_run
            if latest_run:
                render_latest_run(latest_run)
        elif workspace == POSTCARD_BACK_WORKSPACE:
            render_postcard_back_results(api_key)
            latest_final_pair_run = st.session_state.latest_final_pair_run
            if latest_final_pair_run:
                st.divider()
                render_latest_final_pair_run(latest_final_pair_run)
            latest_back_run = st.session_state.latest_back_run
            if latest_back_run:
                st.divider()
                render_latest_back_run(latest_back_run)
        elif workspace == QR_INTEGRATION_WORKSPACE:
            render_qr_integration_center_preview()
            latest_qr_run = st.session_state.latest_qr_run
            if latest_qr_run:
                st.divider()
                render_latest_qr_run(latest_qr_run)
        elif workspace == PNG_CONVERTER_WORKSPACE:
            st.caption("Conversion results will appear here after running the converter.")


if __name__ == "__main__":
    main()
