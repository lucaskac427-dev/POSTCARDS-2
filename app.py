from __future__ import annotations

import base64
import json
import os
import subprocess
import tempfile
import time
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
    compute_adjusted_crop_box,
    create_crop_overlay_preview,
    create_processed_preview,
    process_postcard_image,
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
    BUILT_IN_DESIGN_TEMPLATES,
    DEFAULT_PROMPT_PRESET,
    DEFAULT_STYLE_CATEGORY,
    DEFAULT_STYLE_PRESET,
    NO_CUSTOM_STYLE_TEMPLATE_LABEL,
    NO_TEMPLATE_LABEL,
    PROMPT_PRESETS,
    VARIATION_STRENGTH_LABELS,
    build_edit_prompt,
    build_generation_prompt,
    build_variation_prompt,
    get_prompt_preset_names,
    get_style_category_names,
    get_style_names_for_category,
    get_style_preset_details,
)
from qr_integration import (
    QR_PLACEMENT_AUTO,
    QR_PLACEMENT_OPTIONS,
    create_test_qr_image,
    render_qr_integrated_front,
)
from slogan_art import (
    SloganPlacementSettings,
    build_slogan_graphic_prompt,
    compose_slogan_on_front,
    create_front_slogan_edit_preview,
    get_front_slogan_safe_box,
    placement_from_click,
    plan_front_slogan_edit,
    transform_slogan_art,
)
from utils import (
    CUSTOM_TEMPLATES_PATH,
    OUTPUTS_DIR,
    OUTPUTS_2_DIR,
    OUTPUTS_VIDEO_DIR,
    PNG_OUTPUTS_DIR,
    build_final_pair_paths,
    build_generation_paths,
    build_static_design_paths,
    ensure_storage,
    load_custom_style_templates,
    load_custom_templates,
    load_recent_generation_history,
    load_recent_image_records,
    sanitize_filename_base,
    save_custom_style_templates,
    save_custom_templates,
    save_generation_metadata,
    summarize_text,
)
from video_pipeline import (
    CHROMA_KEY_OPTIONS,
    OPENAI_VIDEO_SIZE_OPTIONS,
    VIDEO_DURATION_OPTIONS,
    VIDEO_CAMERA_MOTION_OPTIONS,
    VIDEO_MODEL_OPTIONS,
    VIDEO_MOTION_OPTIONS,
    build_ar_video_prompt,
    build_video_export_paths,
    create_ar_stage_reference,
    create_sticker_ar_stage_reference,
    get_video_model_by_label,
    get_video_model_labels,
    get_video_resolution_options_for_model,
    get_video_size_options_for_model,
    parse_video_size,
    resolve_video_output_size,
)

APP_TITLE = "postcard-tool"
DISPLAY_TITLE = "Luke's design software"
OPENAI_IMAGE_MODEL = "gpt-image-1.5"
AUDIO_TRANSCRIPTION_MODEL = "gpt-4o-mini-transcribe"
VIDEO_PROMPT_BUILDER_MODEL = "gpt-4o-mini"
GEMINI_DIRECTOR_PROMPT_MODEL = "gemini-3-flash-preview"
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
GENERATION_MODE_OPTIONS = ["New", "Create Variations", "Edit Existing"]
MEDIA_MODE_OPTIONS = ["Image", "Video"]
WORKSPACE_OPTIONS = ["Front artwork", "Postcard back", "PNG converter"]
RECENT_IMAGE_SELECTION_KEY = "recent_image_selection"
RECENT_IMAGE_WIDGET_KEY = "recent_image_selection_widget"
REFERENCE_UPLOADER_KEY = "new_design_reference_assets"
COMPARISON_SELECTION_KEY = "comparison_selection"
POSTCARD_BACK_WORKSPACE = "Postcard back"
FRONT_ARTWORK_WORKSPACE = "Front artwork"
PNG_CONVERTER_WORKSPACE = "PNG converter"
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

load_dotenv()


def inject_app_styles() -> None:
    st.markdown(
        """
        <style>
        :root {
            color-scheme: dark;
            --pt-bg-0: #04070d;
            --pt-bg-1: #08111b;
            --pt-bg-2: #0d1723;
            --pt-bg-3: #111d2d;
            --pt-panel: rgba(9, 16, 27, 0.86);
            --pt-panel-strong: rgba(11, 19, 32, 0.96);
            --pt-border: rgba(106, 226, 255, 0.14);
            --pt-border-strong: rgba(106, 226, 255, 0.28);
            --pt-text-0: #f3f8ff;
            --pt-text-1: #d8e4f2;
            --pt-text-2: #97adc1;
            --pt-accent: #70e6ff;
            --pt-accent-2: #1ed7c2;
            --pt-warm: #ffb454;
        }

        .block-container {
            padding-top: 1rem;
            padding-bottom: 2rem;
            max-width: 1580px;
        }

        [data-testid="stHeader"] {
            background: transparent;
        }

        [data-testid="stToolbar"] {
            right: 1rem;
        }

        [data-testid="stAppViewContainer"] {
            background:
                radial-gradient(circle at top left, rgba(30, 215, 194, 0.18), transparent 22%),
                radial-gradient(circle at top right, rgba(112, 230, 255, 0.16), transparent 24%),
                radial-gradient(circle at 50% 120%, rgba(255, 180, 84, 0.12), transparent 26%),
                linear-gradient(180deg, #060b13 0%, #050912 38%, #04070d 100%);
            color: var(--pt-text-0);
        }

        [data-testid="stAppViewContainer"] * {
            color: inherit;
        }

        .pt-hero {
            padding: 1.1rem 1.2rem;
            border-radius: 26px;
            border: 1px solid rgba(112, 230, 255, 0.14);
            background:
                linear-gradient(135deg, rgba(10, 21, 36, 0.98) 0%, rgba(11, 31, 46, 0.96) 48%, rgba(17, 43, 53, 0.94) 100%);
            color: var(--pt-text-0);
            box-shadow:
                0 16px 38px rgba(0, 0, 0, 0.34),
                inset 0 1px 0 rgba(255, 255, 255, 0.04);
            margin-bottom: 0.7rem;
            position: relative;
            overflow: hidden;
        }

        .pt-hero::after {
            content: "";
            position: absolute;
            inset: auto -8% -45% auto;
            width: 280px;
            height: 280px;
            background: radial-gradient(circle, rgba(112, 230, 255, 0.20), transparent 64%);
            pointer-events: none;
        }

        .pt-hero-title {
            font-size: 1.55rem;
            font-weight: 700;
            letter-spacing: -0.03em;
            margin-bottom: 0.2rem;
            color: var(--pt-text-0);
        }

        .pt-hero-body {
            max-width: 720px;
            font-size: 0.93rem;
            line-height: 1.45;
            color: var(--pt-text-2);
        }

        .pt-section-heading {
            margin-bottom: 0.7rem;
        }

        .pt-stat-card,
        .pt-stat-card-link {
            display: block;
            padding: 0.8rem 0.9rem;
            border-radius: 16px;
            border: 1px solid var(--pt-border);
            background: linear-gradient(180deg, rgba(12, 22, 34, 0.95), rgba(8, 15, 25, 0.96));
            box-shadow: 0 12px 24px rgba(0, 0, 0, 0.22);
            min-height: 84px;
        }

        .pt-stat-card-link {
            text-decoration: none !important;
            transition: transform 140ms ease, border-color 140ms ease, box-shadow 140ms ease;
        }

        .pt-stat-card-link:hover {
            transform: translateY(-1px);
            border-color: var(--pt-border-strong);
            box-shadow: 0 20px 38px rgba(0, 0, 0, 0.34);
        }

        .pt-stat-label {
            color: var(--pt-text-2);
            font-size: 0.74rem;
            font-weight: 600;
            letter-spacing: 0.04em;
            margin-bottom: 0.35rem;
        }

        .pt-stat-value {
            color: var(--pt-text-0);
            font-size: 1.18rem;
            font-weight: 700;
            letter-spacing: -0.03em;
            line-height: 1.12;
            margin-bottom: 0;
        }

        .pt-section-kicker {
            display: none;
        }

        .pt-section-title {
            color: var(--pt-text-0);
            font-size: 1rem;
            font-weight: 700;
            letter-spacing: -0.02em;
            margin-bottom: 0;
        }

        .pt-section-body {
            display: none;
        }

        div[data-testid="stVerticalBlockBorderWrapper"] {
            border-radius: 18px;
            border: 1px solid rgba(112, 230, 255, 0.10);
            background:
                linear-gradient(180deg, rgba(13, 23, 35, 0.90) 0%, rgba(7, 13, 22, 0.96) 100%);
            box-shadow:
                0 10px 26px rgba(0, 0, 0, 0.22),
                inset 0 1px 0 rgba(255, 255, 255, 0.03);
        }

        div[data-testid="stMetric"] {
            background: linear-gradient(180deg, rgba(12, 22, 34, 0.95), rgba(8, 15, 25, 0.96));
            border: 1px solid var(--pt-border);
            border-radius: 18px;
            padding: 0.85rem 0.95rem;
        }

        div[data-testid="stMetricValue"] {
            color: var(--pt-text-0);
        }

        div[data-testid="stMetricLabel"] {
            color: var(--pt-text-2);
        }

        div.stButton > button {
            border-radius: 999px;
            font-weight: 600;
            padding-top: 0.62rem;
            padding-bottom: 0.62rem;
            border: 1px solid rgba(112, 230, 255, 0.18);
            background: linear-gradient(135deg, rgba(12, 23, 37, 0.96), rgba(13, 35, 49, 0.94));
            color: var(--pt-text-0);
            box-shadow: 0 8px 18px rgba(0, 0, 0, 0.18);
        }

        div.stButton > button:hover {
            border-color: var(--pt-border-strong);
            color: #ffffff;
            box-shadow: 0 16px 34px rgba(4, 10, 18, 0.44);
        }

        div.stButton > button[kind="primary"] {
            background: linear-gradient(135deg, rgba(255, 127, 63, 0.98), rgba(255, 184, 76, 0.95));
            border-color: rgba(255, 204, 112, 0.48);
            color: #08111b;
            box-shadow: 0 18px 36px rgba(255, 135, 64, 0.28);
        }

        div[data-baseweb="select"] > div,
        div[data-baseweb="base-input"],
        textarea,
        input {
            background: rgba(8, 15, 25, 0.88) !important;
            color: var(--pt-text-0) !important;
            border-color: rgba(112, 230, 255, 0.12) !important;
        }

        textarea::placeholder,
        input::placeholder {
            color: #6c8498 !important;
        }

        label,
        .stMarkdown,
        .stCaption,
        .stText,
        .stSelectbox,
        .stTextArea,
        .stTextInput,
        .stCheckbox,
        .stRadio,
        .stSlider {
            color: var(--pt-text-1);
        }

        div[data-testid="stCodeBlock"],
        pre,
        code {
            background: rgba(5, 10, 18, 0.96) !important;
            color: #dff7ff !important;
            border-radius: 18px !important;
            border: 1px solid rgba(112, 230, 255, 0.10);
        }

        div[data-testid="stExpander"] details {
            background: rgba(9, 16, 27, 0.78);
            border: 1px solid rgba(112, 230, 255, 0.10);
            border-radius: 18px;
        }

        div[data-baseweb="tab-list"] {
            gap: 0.35rem;
        }

        button[data-baseweb="tab"] {
            border-radius: 999px;
            padding-left: 0.95rem;
            padding-right: 0.95rem;
            background: rgba(9, 16, 27, 0.88);
            color: var(--pt-text-1);
            border: 1px solid rgba(112, 230, 255, 0.10);
        }

        button[data-baseweb="tab"][aria-selected="true"] {
            background: linear-gradient(135deg, rgba(17, 66, 86, 0.96), rgba(16, 103, 109, 0.92));
            color: #f7fdff;
            border-color: rgba(112, 230, 255, 0.24);
        }

        [data-testid="stAlert"] {
            border-radius: 14px;
            border: 1px solid rgba(112, 230, 255, 0.12);
            background: rgba(9, 16, 27, 0.88);
        }

        hr {
            border-color: rgba(112, 230, 255, 0.10);
        }

        .pt-top-strip {
            display: flex;
            align-items: center;
            gap: 0.55rem;
            flex-wrap: wrap;
            margin: 0.75rem 0 0.15rem;
        }

        .pt-spec-pill {
            padding: 0.38rem 0.72rem;
            border-radius: 999px;
            border: 1px solid rgba(112, 230, 255, 0.12);
            background: rgba(7, 13, 22, 0.82);
            color: var(--pt-text-2);
            font-size: 0.8rem;
        }

        .pt-app-shell {
            margin-top: 0.55rem;
        }

        .pt-rail-title,
        .pt-panel-title {
            font-size: 0.78rem;
            letter-spacing: 0.08em;
            text-transform: uppercase;
            color: var(--pt-text-2);
            margin-bottom: 0.65rem;
            font-weight: 800;
        }

        .pt-feature-note {
            color: var(--pt-text-2);
            font-size: 0.82rem;
            line-height: 1.45;
            margin: 0.45rem 0 0.8rem;
        }

        .pt-mini-card {
            border-radius: 16px;
            border: 1px solid rgba(112, 230, 255, 0.12);
            background: linear-gradient(180deg, rgba(9, 17, 29, 0.94), rgba(5, 10, 18, 0.96));
            padding: 0.72rem;
            margin-bottom: 0.7rem;
        }

        .pt-mini-title {
            color: var(--pt-text-0);
            font-size: 0.9rem;
            font-weight: 750;
            letter-spacing: -0.02em;
            margin-bottom: 0.16rem;
        }

        .pt-mini-meta {
            color: var(--pt-text-2);
            font-size: 0.74rem;
            line-height: 1.35;
        }

        .pt-video-soon {
            min-height: 520px;
            border-radius: 30px;
            border: 1px solid rgba(112, 230, 255, 0.16);
            background:
                radial-gradient(circle at 20% 20%, rgba(112, 230, 255, 0.18), transparent 28%),
                radial-gradient(circle at 82% 38%, rgba(255, 180, 84, 0.12), transparent 26%),
                linear-gradient(135deg, rgba(9, 16, 28, 0.96), rgba(6, 12, 22, 0.98));
            display: flex;
            align-items: center;
            justify-content: center;
            text-align: center;
            padding: 2.4rem;
            box-shadow: 0 22px 52px rgba(0, 0, 0, 0.30);
        }

        .pt-video-title {
            color: var(--pt-text-0);
            font-size: clamp(2rem, 5vw, 4.2rem);
            font-weight: 850;
            letter-spacing: -0.07em;
            margin-bottom: 0.45rem;
        }

        .pt-video-body {
            color: var(--pt-text-2);
            font-size: 1rem;
            max-width: 520px;
            margin: 0 auto;
        }
        </style>
        """,
        unsafe_allow_html=True,
    )


def render_section_heading(kicker: str, title: str, body: str) -> None:
    st.markdown(
        f"""
        <div class="pt-section-heading">
            <div class="pt-section-title">{escape(title)}</div>
        </div>
        """,
        unsafe_allow_html=True,
    )


def render_app_header() -> None:
    st.markdown(
        f"""
        <div class="pt-hero">
            <div class="pt-hero-title">{escape(DISPLAY_TITLE)}</div>
        </div>
        """,
        unsafe_allow_html=True,
    )

    media_columns = st.columns([0.9, 0.9, 4.2], gap="medium")
    if media_columns[0].button(
        "Image",
        type="primary" if st.session_state.media_mode == "Image" else "secondary",
        width="stretch",
    ):
        st.session_state.media_mode = "Image"
    if media_columns[1].button(
        "Video",
        type="primary" if st.session_state.media_mode == "Video" else "secondary",
        width="stretch",
    ):
        st.session_state.media_mode = "Video"


def render_top_action_bar() -> None:
    workspace_columns = st.columns([1, 1], gap="medium")
    if workspace_columns[0].button(
        "Front artwork",
        type="secondary",
        width="stretch",
    ):
        st.session_state.workspace_page = FRONT_ARTWORK_WORKSPACE
    if workspace_columns[1].button(
        "Postcard back",
        type="secondary",
        width="stretch",
    ):
        st.session_state.workspace_page = POSTCARD_BACK_WORKSPACE

    if st.session_state.workspace_page != FRONT_ARTWORK_WORKSPACE:
        return

    action_columns = st.columns([1.15, 1, 1, 1], gap="medium")
    gallery_label = (
        "Hide design gallery"
        if st.session_state.show_design_gallery
        else "Open design gallery"
    )
    if action_columns[0].button(
        gallery_label,
        type="secondary",
        width="stretch",
    ):
        st.session_state.show_design_gallery = not st.session_state.show_design_gallery

    mode_buttons = [
        ("New", "New design"),
        ("Create Variations", "Variation"),
        ("Edit Existing", "Edit an existing design"),
    ]
    for column, (mode_value, mode_label) in zip(action_columns[1:], mode_buttons):
        if column.button(
            mode_label,
            type="secondary",
            width="stretch",
        ):
            st.session_state.generation_mode = mode_value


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


def build_video_source_items() -> list[dict[str, Any]]:
    items: list[dict[str, Any]] = []
    seen_paths: set[str] = set()

    for item in build_final_front_export_items():
        source_path = str(Path(item["source_path"]).resolve())
        if source_path in seen_paths:
            continue
        seen_paths.add(source_path)
        items.append({**item, "video_source_group": "Final slogan exports"})

    _, library_postcards = list_final_postcard_designs()
    for postcard in library_postcards:
        source_path = str(Path(postcard.source_path).resolve())
        if source_path in seen_paths:
            continue
        seen_paths.add(source_path)
        items.append(
            {
                "id": f"video_postcard:{postcard.postcard_code}:{source_path}",
                "kind": "postcard_library",
                "label": postcard.label,
                "source_path": source_path,
                "folder_name": Path(source_path).parent.name,
                "folder_path": postcard.folder_path,
                "metadata_path": "",
                "postcard_code": postcard.postcard_code,
                "serial_number": postcard.serial_number,
                "serial_code": postcard.serial_code,
                "title": postcard.title,
                "display_prompt_summary": postcard.label,
                "video_source_group": "Original design library",
            }
        )
    return items


def load_recent_video_runs(limit: int | None = 8) -> list[dict[str, Any]]:
    runs = load_recent_generation_history(output_dir=OUTPUTS_VIDEO_DIR, limit=limit)
    return [
        run
        for run in runs
        if run.get("design_surface") == "video_animation"
        and run.get("output_paths")
    ]


def get_selected_video_run(video_runs: list[dict[str, Any]]) -> dict[str, Any] | None:
    selected_metadata_path = st.session_state.get("video_selected_animation_metadata_path", "")
    if selected_metadata_path:
        for run in video_runs:
            if run.get("metadata_path") == selected_metadata_path:
                return run

    latest_run = st.session_state.latest_video_run
    if latest_run and latest_run.get("metadata"):
        return latest_run["metadata"]

    return video_runs[0] if video_runs else None


def render_video_workspace(api_key: str, gemini_api_key: str) -> None:
    video_sources = build_video_source_items()
    video_runs = load_recent_video_runs(limit=12)
    if st.session_state.get("video_asset_type") not in {"Postcard", "Sticker"}:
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

    video_layout = st.columns([0.82, 1.78, 0.9], gap="large")
    with video_layout[0]:
        with st.container(border=True):
            st.markdown('<div class="pt-rail-title">Animation setup</div>', unsafe_allow_html=True)
            st.segmented_control(
                "Asset",
                options=["Postcard", "Sticker"],
                key="video_asset_type",
                width="stretch",
            )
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
            st.caption(f"{model_details['provider']} | {model_details['note']}")
            st.selectbox(
                "Duration",
                options=VIDEO_DURATION_OPTIONS,
                key="video_duration_seconds",
                help="OpenAI Sora jobs support fixed duration values.",
            )
            st.selectbox(
                "Motion",
                options=VIDEO_MOTION_OPTIONS,
                key="video_motion_intensity",
                help="Controls how energetic the animation prompt should be.",
            )
            st.selectbox(
                "Camera motion",
                options=VIDEO_CAMERA_MOTION_OPTIONS,
                key="video_camera_motion",
                help="Controls the camera movement direction in the prompt.",
            )
            st.selectbox(
                "Chroma key color",
                options=list(CHROMA_KEY_OPTIONS.keys()),
                key="video_chroma_key_color",
                help="Pick the key color that is safest for the selected artwork.",
            )
            st.selectbox(
                "Resolution",
                options=resolution_options,
                key="video_resolution",
                help="Only resolutions supported by the selected model are shown.",
            )
            st.caption(f"Output stage size: `{st.session_state.video_output_size}`")
            st.toggle("Loop mode", key="video_loop_mode")
            st.toggle("AR safe framing", key="video_ar_safe_framing")
            st.toggle(
                "Intense AR Animation",
                key="video_intense_ar_animation",
                help="Allows a bigger AR moment with more action emerging outside the postcard or sticker.",
            )

            if model_details["provider"] == "Google" and not model_details["enabled"]:
                st.warning(
                    "This provider is visible in the tool, but generation wiring is not enabled for it yet."
                )
            elif model_details["provider"] == "Google" and not gemini_api_key:
                st.warning("GEMINI_API_KEY is missing.")
            elif model_details["provider"] == "OpenAI" and not api_key:
                st.warning("OPENAI_API_KEY is missing.")

    with video_layout[1]:
        with st.container(border=True):
            render_section_heading("Video", "AR animation generator", "")
            selected_source: dict[str, Any] | None = None
            stage_preview: Image.Image | None = None
            source_label = "selected source"

            if st.session_state.video_asset_type == "Sticker":
                uploaded_sticker = st.file_uploader(
                    "Upload sticker artwork",
                    type=sorted(extension.lstrip(".") for extension in REFERENCE_IMAGE_EXTENSIONS),
                    key="video_sticker_upload",
                    help="Use a transparent PNG when possible so the real sticker shape is preserved on the chroma stage.",
                )
                if uploaded_sticker:
                    sticker_image = Image.open(uploaded_sticker)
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
                if not video_sources:
                    st.info("Add front postcard designs before generating AR animation references, or switch to Sticker and upload artwork.")
                else:
                    if st.session_state.video_source_id not in source_lookup:
                        st.session_state.video_source_id = video_sources[0]["id"]
                    st.selectbox(
                        "Postcard source",
                        options=list(source_lookup.keys()),
                        key="video_source_id",
                        format_func=lambda item_id: (
                            f"{source_lookup[item_id].get('video_source_group', 'Source')} | "
                            f"{source_lookup[item_id]['label']}"
                        ),
                    )
                    selected_source = source_lookup[st.session_state.video_source_id]
                    source_label = selected_source.get("label", "selected postcard")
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

            composed_prompt = build_ar_video_prompt(
                st.session_state.video_prompt,
                st.session_state.video_chroma_key_color,
                source_label,
                motion_intensity=st.session_state.video_motion_intensity,
                camera_motion=st.session_state.video_camera_motion,
                loop_mode=bool(st.session_state.video_loop_mode),
                ar_safe_framing=bool(st.session_state.video_ar_safe_framing),
                asset_type=st.session_state.video_asset_type,
                intense_ar_animation=bool(st.session_state.video_intense_ar_animation),
            )
            render_video_director_prompt_builder(
                api_key,
                gemini_api_key,
                {
                    "asset_type": st.session_state.video_asset_type,
                    "source_label": source_label,
                    "motion_intensity": st.session_state.video_motion_intensity,
                    "camera_motion": st.session_state.video_camera_motion,
                    "chroma_key_color": st.session_state.video_chroma_key_color,
                    "loop_mode": bool(st.session_state.video_loop_mode),
                    "ar_safe_framing": bool(st.session_state.video_ar_safe_framing),
                    "intense_ar_animation": bool(st.session_state.video_intense_ar_animation),
                },
            )
            apply_pending_field_update("video_prompt")
            st.text_area(
                "Animation prompt",
                key="video_prompt",
                height=130,
                placeholder="Example: Make the character wave, water splash forward, and small details come alive.",
            )
            render_voice_input_controls("video_prompt", "Video prompt", api_key)
            if stage_preview:
                st.image(stage_preview, caption="AR stage preview with chroma-key sides", width="stretch")
            with st.expander("Prompt sent to video model", expanded=False):
                st.code(composed_prompt, language="text")

            generate_disabled = (
                not model_details["enabled"]
                or selected_source is None
                or stage_preview is None
                or (model_details["provider"] == "OpenAI" and not api_key)
                or (model_details["provider"] == "Google" and not gemini_api_key)
            )
            if st.button(
                "Generate AR animation",
                type="primary",
                width="stretch",
                disabled=generate_disabled,
            ):
                generation_started_at = time.time()
                with st.status("Generating AR animation...", expanded=False) as status_box:
                    progress_bar = st.progress(3, text="0%")

                    def update_video_progress(message: str) -> None:
                        _ = message
                        elapsed_seconds = int(time.time() - generation_started_at)
                        estimated_seconds = max(240, int(st.session_state.video_duration_seconds) * 45)
                        progress_value = min(95, 8 + int((elapsed_seconds / estimated_seconds) * 82))
                        progress_bar.progress(
                            progress_value,
                            text=f"{progress_value}%",
                        )

                    try:
                        with openai_status_updates(update_video_progress):
                            if model_details["provider"] == "Google":
                                run_google_veo_generation(
                                    gemini_api_key=gemini_api_key,
                                    model_details=model_details,
                                    selected_source=selected_source,
                                    stage_reference=stage_preview,
                                    prompt=composed_prompt,
                                    duration_seconds=int(st.session_state.video_duration_seconds),
                                    output_size=st.session_state.video_output_size,
                                    chroma_key_name=st.session_state.video_chroma_key_color,
                                    chroma_key_hex=chroma_hex,
                                    motion_intensity=st.session_state.video_motion_intensity,
                                    camera_motion=st.session_state.video_camera_motion,
                                    resolution_label=st.session_state.video_resolution,
                                    loop_mode=bool(st.session_state.video_loop_mode),
                                    ar_safe_framing=bool(st.session_state.video_ar_safe_framing),
                                    asset_type=st.session_state.video_asset_type,
                                    intense_ar_animation=bool(st.session_state.video_intense_ar_animation),
                                )
                            else:
                                run_openai_video_generation(
                                    api_key=api_key,
                                    model_details=model_details,
                                    selected_source=selected_source,
                                    stage_reference=stage_preview,
                                    prompt=composed_prompt,
                                    duration_seconds=int(st.session_state.video_duration_seconds),
                                    output_size=st.session_state.video_output_size,
                                    chroma_key_name=st.session_state.video_chroma_key_color,
                                    chroma_key_hex=chroma_hex,
                                    motion_intensity=st.session_state.video_motion_intensity,
                                    camera_motion=st.session_state.video_camera_motion,
                                    resolution_label=st.session_state.video_resolution,
                                    loop_mode=bool(st.session_state.video_loop_mode),
                                    ar_safe_framing=bool(st.session_state.video_ar_safe_framing),
                                    asset_type=st.session_state.video_asset_type,
                                    intense_ar_animation=bool(st.session_state.video_intense_ar_animation),
                                )
                        progress_bar.progress(100, text="100%")
                        status_box.update(label="AR animation saved", state="complete", expanded=False)
                        st.rerun()
                    except Exception as exc:
                        progress_bar.progress(100, text="Failed")
                        status_box.update(label="Video generation failed", state="error", expanded=True)
                        st.session_state.status_message = f"Video generation failed: {exc}"
                        st.session_state.status_level = "error"
                        st.error(st.session_state.status_message)

            selected_video_run = get_selected_video_run(video_runs)
            if selected_video_run:
                render_video_edit_extend_panel(
                    selected_video_run,
                    api_key=api_key,
                    gemini_api_key=gemini_api_key,
                )

    with video_layout[2]:
        with st.container(border=True):
            st.markdown('<div class="pt-panel-title">Video output</div>', unsafe_allow_html=True)
            st.caption(f"Folder: `{OUTPUTS_VIDEO_DIR.resolve()}`")
            if st.session_state.latest_video_run:
                render_latest_video_run(st.session_state.latest_video_run)
            else:
                st.info("Generated animation previews and files will appear here.")
            render_recent_video_runs(video_runs)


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
    camera_motion: str,
    resolution_label: str,
    loop_mode: bool,
    ar_safe_framing: bool,
    asset_type: str,
    intense_ar_animation: bool,
) -> None:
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
    paths = build_video_export_paths(base_name)
    emit_openai_status("Saving AR stage reference...")
    stage_reference.save(paths.stage_reference_path, format="PNG")
    emit_openai_status(
        f"Creating {model_details['label']} video job at {output_size}. "
        "This can take a few minutes."
    )
    video_job = call_openai_with_retry(
        "Sora video job creation",
        lambda: client.videos.create(
            model=model_details["api_model"],
            prompt=prompt,
            input_reference=paths.stage_reference_path,
            seconds=duration_seconds,
            size=output_size,
            timeout=300,
        ),
        max_attempts=2,
    )

    video_id = getattr(video_job, "id", "")
    if not video_id:
        raise RuntimeError("Sora video job did not return a video id.")

    status = getattr(video_job, "status", "created") or "created"
    started_at = time.time()
    while status not in {"completed", "succeeded"}:
        elapsed = format_elapsed_time(time.time() - started_at)
        emit_openai_status(
            f"Sora job `{video_id}` status: {status}. Still working... ({elapsed})"
        )
        if status in {"failed", "cancelled", "canceled", "expired"}:
            raise RuntimeError(f"Sora video job ended with status `{status}`.")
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
        status = getattr(video_job, "status", "") or status

    emit_openai_status(f"Sora job `{video_id}` completed. Downloading video...")
    content = call_openai_with_retry(
        "Sora video download",
        lambda: client.videos.download_content(video_id, variant="video", timeout=300),
        max_attempts=3,
    )
    content.write_to_file(paths.video_path)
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
        "video_status": status or "completed",
        "duration_seconds": duration_seconds,
        "motion_intensity": motion_intensity,
        "camera_motion": camera_motion,
        "resolution_label": resolution_label,
        "output_size": output_size,
        "chroma_key_name": chroma_key_name,
        "chroma_key_hex": chroma_key_hex,
        "loop_mode": loop_mode,
        "ar_safe_framing": ar_safe_framing,
        "asset_type": asset_type,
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
    save_generation_metadata(paths.metadata_path, metadata_payload)
    st.session_state.latest_video_run = {
        "generation_folder_path": str(paths.generation_dir.resolve()),
        "video_path": str(paths.video_path.resolve()),
        "thumbnail_path": str(paths.thumbnail_path.resolve()),
        "stage_reference_path": str(paths.stage_reference_path.resolve()),
        "metadata_path": str(paths.metadata_path.resolve()),
        "metadata": metadata_payload,
    }
    st.session_state.status_message = f"Saved AR animation into {paths.generation_dir.resolve()}."
    st.session_state.status_level = "success"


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
    camera_motion: str,
    resolution_label: str,
    loop_mode: bool,
    ar_safe_framing: bool,
    asset_type: str,
    intense_ar_animation: bool,
) -> None:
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
    paths = build_video_export_paths(base_name)

    emit_openai_status("Saving AR stage reference for Veo...")
    stage_reference.save(paths.stage_reference_path, format="PNG")

    client = genai.Client(api_key=gemini_api_key)
    resolution_value = "4k" if resolution_label == "4K" else resolution_label
    config = types.GenerateVideosConfig(
        number_of_videos=1,
        duration_seconds=duration_seconds,
        aspect_ratio="16:9",
        resolution=resolution_value,
    )
    stage_image = types.Image.from_file(location=str(paths.stage_reference_path))

    emit_openai_status(
        f"Creating {model_details['label']} job at {resolution_label}. "
        "This can take a few minutes."
    )
    operation = client.models.generate_videos(
        model=model_details["api_model"],
        prompt=prompt,
        image=stage_image,
        config=config,
    )

    operation_name = getattr(operation, "name", "") or getattr(operation, "id", "")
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
        "operation_name": operation_name,
        "video_status": "running",
        "duration_seconds": duration_seconds,
        "motion_intensity": motion_intensity,
        "camera_motion": camera_motion,
        "resolution_label": resolution_label,
        "output_size": output_size,
        "chroma_key_name": chroma_key_name,
        "chroma_key_hex": chroma_key_hex,
        "loop_mode": loop_mode,
        "ar_safe_framing": ar_safe_framing,
        "asset_type": asset_type,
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
    save_generation_metadata(paths.metadata_path, pending_metadata_payload)

    started_at = time.time()
    while not getattr(operation, "done", False):
        elapsed = format_elapsed_time(time.time() - started_at)
        operation_label = f"`{operation_name}`" if operation_name else "Veo"
        emit_openai_status(f"{model_details['label']} job {operation_label} is still working... ({elapsed})")
        if time.time() - started_at > 1800:
            raise RuntimeError(
                "Veo job is still running after 30 minutes. Try checking Google AI Studio, "
                "or generate a shorter/lower-resolution clip."
            )
        time.sleep(10)
        operation = client.operations.get(operation)

    if getattr(operation, "error", None):
        raise RuntimeError(f"Veo generation failed: {operation.error}")

    generated_videos = getattr(getattr(operation, "response", None), "generated_videos", None) or []
    if not generated_videos:
        raise RuntimeError("Veo finished, but did not return a generated video.")

    emit_openai_status(f"{model_details['label']} job completed. Downloading video...")
    generated_video = generated_videos[0]
    client.files.download(file=generated_video.video)
    generated_video.video.save(str(paths.video_path))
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
    st.session_state.latest_video_run = {
        "generation_folder_path": str(paths.generation_dir.resolve()),
        "video_path": str(paths.video_path.resolve()),
        "thumbnail_path": str(paths.thumbnail_path.resolve()),
        "stage_reference_path": str(paths.stage_reference_path.resolve()),
        "metadata_path": str(paths.metadata_path.resolve()),
        "metadata": metadata_payload,
    }
    st.session_state.status_message = f"Saved AR animation into {paths.generation_dir.resolve()}."
    st.session_state.status_level = "success"


def _build_video_followup_base_name(source_run: dict[str, Any], action: str) -> str:
    return "_".join(
        part
        for part in [
            source_run.get("file_base", ""),
            action,
        ]
        if part
    ) or f"video_{action}"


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

    status = getattr(video_job, "status", "created") or "created"
    metadata_payload["video_id"] = video_id
    metadata_payload["video_status"] = status
    save_generation_metadata(paths.metadata_path, metadata_payload)

    started_at = time.time()
    while status not in {"completed", "succeeded"}:
        elapsed = format_elapsed_time(time.time() - started_at)
        emit_openai_status(f"Sora follow-up job `{video_id}` status: {status}. Still working... ({elapsed})")
        if status in {"failed", "cancelled", "canceled", "expired"}:
            raise RuntimeError(f"Sora follow-up video job ended with status `{status}`.")
        if time.time() - started_at > 1800:
            raise RuntimeError("Sora follow-up job is still running after 30 minutes.")
        time.sleep(5)
        video_job = call_openai_with_retry(
            "Sora follow-up video status check",
            lambda: client.videos.retrieve(video_id, timeout=120),
            max_attempts=3,
        )
        status = getattr(video_job, "status", "") or status
        metadata_payload["video_status"] = status
        save_generation_metadata(paths.metadata_path, metadata_payload)

    emit_openai_status("Downloading follow-up video...")
    content = call_openai_with_retry(
        "Sora follow-up video download",
        lambda: client.videos.download_content(video_id, variant="video", timeout=300),
        max_attempts=3,
    )
    content.write_to_file(paths.video_path)
    try:
        thumbnail = client.videos.download_content(video_id, variant="thumbnail", timeout=120)
        thumbnail.write_to_file(paths.thumbnail_path)
    except Exception:
        stage_reference_path = metadata_payload.get("stage_reference_path", "")
        if stage_reference_path and Path(stage_reference_path).exists():
            Image.open(stage_reference_path).save(paths.thumbnail_path, format="PNG")

    metadata_payload.update(
        {
            "video_status": status or "completed",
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
    paths = build_video_export_paths(_build_video_followup_base_name(source_run, action))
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

    paths = build_video_export_paths(_build_video_followup_base_name(source_run, "extend"))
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
    operation = client.models.generate_videos(
        model=api_model,
        prompt=prompt,
        video=source_video,
        config=config,
    )
    operation_name = getattr(operation, "name", "") or getattr(operation, "id", "")
    metadata_payload["operation_name"] = operation_name
    save_generation_metadata(paths.metadata_path, metadata_payload)

    started_at = time.time()
    while not getattr(operation, "done", False):
        elapsed = format_elapsed_time(time.time() - started_at)
        emit_openai_status(f"Veo extension job is still working... ({elapsed})")
        if time.time() - started_at > 1800:
            raise RuntimeError("Veo extension is still running after 30 minutes.")
        time.sleep(10)
        operation = client.operations.get(operation)

    if getattr(operation, "error", None):
        raise RuntimeError(f"Veo extension failed: {operation.error}")

    generated_videos = getattr(getattr(operation, "response", None), "generated_videos", None) or []
    if not generated_videos:
        raise RuntimeError("Veo extension finished, but did not return a generated video.")

    generated_video = generated_videos[0]
    client.files.download(file=generated_video.video)
    generated_video.video.save(str(paths.video_path))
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
    st.text_input("Video", value=video_path, disabled=True)
    st.text_input("Folder", value=latest_video_run.get("generation_folder_path", ""), disabled=True)
    with st.expander("Video metadata", expanded=False):
        st.json(latest_video_run.get("metadata", {}))


def render_recent_video_runs(video_runs: list[dict[str, Any]]) -> None:
    st.divider()
    st.markdown('<div class="pt-panel-title">Recent animations</div>', unsafe_allow_html=True)
    if not video_runs:
        st.caption("No saved animations yet.")
        return

    for index, run in enumerate(video_runs[:8], start=1):
        folder_name = run.get("generation_folder_name", f"animation_{index}")
        provider = run.get("provider", "")
        model = run.get("model_label", "")
        video_path = (run.get("output_paths") or [""])[0]
        with st.container(border=True):
            st.caption(f"{folder_name} | {provider} {model}".strip())
            if video_path and Path(video_path).exists():
                st.video(video_path)
            elif video_path:
                thumbnail_path = run.get("thumbnail_path", "")
                if thumbnail_path and Path(thumbnail_path).exists():
                    st.image(load_preview_image(thumbnail_path), caption="Preview", width="stretch")
                st.caption("Video file was not found locally.")
            if st.button(
                "Edit / extend this",
                key=f"select_recent_video_{index}_{run.get('metadata_path', '')}",
                width="stretch",
            ):
                st.session_state.video_selected_animation_metadata_path = run.get("metadata_path", "")
                st.rerun()


def render_video_edit_extend_panel(
    video_run: dict[str, Any],
    api_key: str,
    gemini_api_key: str,
) -> None:
    metadata_path = video_run.get("metadata_path", "")
    provider = video_run.get("provider", "")
    model_label = video_run.get("model_label", "")
    video_path = (video_run.get("output_paths") or [""])[0]
    panel_key = sanitize_filename_base(metadata_path or video_run.get("generation_folder_name", "video"))

    st.divider()
    with st.container(border=True):
        st.markdown("**Edit / extend animation**")
        st.caption(f"Selected: `{video_run.get('generation_folder_name', 'latest animation')}` | {provider} {model_label}")
        if video_path and Path(video_path).exists():
            st.video(video_path)
        else:
            st.caption("The saved video file was not found locally, but metadata may still allow provider-based edits.")

        edit_supported = provider == "OpenAI" and bool(video_run.get("video_id"))
        extend_supported = (
            (provider == "OpenAI" and bool(video_run.get("video_id")))
            or (
                provider == "Google"
                and bool(video_run.get("google_video_reference"))
                and str(video_run.get("api_model", "")).startswith("veo-3.1")
            )
        )

        edit_tab, extend_tab = st.tabs(["Edit", "Extend"])
        with edit_tab:
            apply_pending_field_update("video_edit_instructions")
            st.text_area(
                "Edit instructions",
                key="video_edit_instructions",
                height=110,
                placeholder="Tell the model what to adjust while preserving the animation.",
            )
            render_voice_input_controls("video_edit_instructions", "Video edit prompt", api_key)
            if not edit_supported:
                st.info("Video edit/remix is currently available only for saved Sora/OpenAI videos with a video id.")
            if st.button(
                "Remix selected animation",
                type="secondary",
                width="stretch",
                disabled=not edit_supported or not api_key,
                key=f"edit_video_{panel_key}",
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
                        run_openai_video_followup_generation(
                            api_key=api_key,
                            source_run=video_run,
                            action="edit",
                            prompt=st.session_state.video_edit_instructions.strip(),
                            extension_seconds=8,
                        )
                    progress_bar.progress(100, text="100%")
                    st.rerun()
                except Exception as exc:
                    progress_bar.progress(100, text="Failed")
                    st.error(f"Video edit failed: {exc}")

        with extend_tab:
            apply_pending_field_update("video_extend_instructions")
            st.text_area(
                "Extension instructions",
                key="video_extend_instructions",
                height=110,
                placeholder="Tell the model what should happen in the next 8 seconds.",
            )
            render_voice_input_controls("video_extend_instructions", "Video extend prompt", api_key)
            extend_options = [8, 16] if provider == "OpenAI" else [8]
            if st.session_state.video_extend_seconds not in extend_options:
                st.session_state.video_extend_seconds = extend_options[0]
            st.selectbox(
                "Extend by",
                options=extend_options,
                key="video_extend_seconds",
                help="Use 8 seconds to turn an 8-second clip into a longer sequence. Sora can also request 16 new seconds.",
            )
            if provider == "Google" and not str(video_run.get("api_model", "")).startswith("veo-3.1"):
                st.info("Google video extension needs a saved Veo 3.1 video reference.")
            elif not extend_supported:
                st.info("Extension needs a saved provider video reference from a completed generation.")
            if st.button(
                "Extend selected animation",
                type="primary",
                width="stretch",
                disabled=not extend_supported or (provider == "OpenAI" and not api_key) or (provider == "Google" and not gemini_api_key),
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


def render_image_control_rail(api_key_present: bool) -> None:
    with st.container(border=True):
        st.markdown('<div class="pt-rail-title">Create</div>', unsafe_allow_html=True)
        if st.button("New design", width="stretch", type="primary" if (
            st.session_state.workspace_page == FRONT_ARTWORK_WORKSPACE
            and st.session_state.generation_mode == "New"
        ) else "secondary"):
            st.session_state.workspace_page = FRONT_ARTWORK_WORKSPACE
            st.session_state.generation_mode = "New"
            st.session_state.show_design_gallery = False
            st.rerun()
        if st.button("Variation", width="stretch", type="primary" if (
            st.session_state.workspace_page == FRONT_ARTWORK_WORKSPACE
            and st.session_state.generation_mode == "Create Variations"
        ) else "secondary"):
            st.session_state.workspace_page = FRONT_ARTWORK_WORKSPACE
            st.session_state.generation_mode = "Create Variations"
            st.session_state.show_design_gallery = False
            st.rerun()
        if st.button("Edit image", width="stretch", type="primary" if (
            st.session_state.workspace_page == FRONT_ARTWORK_WORKSPACE
            and st.session_state.generation_mode == "Edit Existing"
        ) else "secondary"):
            st.session_state.workspace_page = FRONT_ARTWORK_WORKSPACE
            st.session_state.generation_mode = "Edit Existing"
            st.session_state.show_design_gallery = False
            st.rerun()

        st.markdown('<div class="pt-rail-title">Finalize</div>', unsafe_allow_html=True)
        if st.button("Postcard back", width="stretch", type="primary" if (
            st.session_state.workspace_page == POSTCARD_BACK_WORKSPACE
        ) else "secondary"):
            st.session_state.workspace_page = POSTCARD_BACK_WORKSPACE
            st.session_state.show_design_gallery = False
            st.rerun()
        if st.button("QR integration", width="stretch"):
            st.session_state.workspace_page = FRONT_ARTWORK_WORKSPACE
            st.session_state.show_design_gallery = False
            st.session_state.status_message = "QR integration is available below the front-artwork workspace."
            st.session_state.status_level = "info"
            st.rerun()
        if st.button("PNG converter", width="stretch", type="primary" if (
            st.session_state.workspace_page == PNG_CONVERTER_WORKSPACE
        ) else "secondary"):
            st.session_state.workspace_page = PNG_CONVERTER_WORKSPACE
            st.session_state.show_design_gallery = False
            st.rerun()

        st.markdown('<div class="pt-rail-title">Library</div>', unsafe_allow_html=True)
        st.caption("Use the right panel to open the full gallery.")

        status_label = "API ready" if api_key_present else "API key missing"
        st.markdown(
            f"""
            <div class="pt-mini-card">
                <div class="pt-mini-title">{escape(status_label)}</div>
                <div class="pt-mini-meta">{TARGET_WIDTH_PX} x {TARGET_HEIGHT_PX} front TIFF<br>
                {BACK_TARGET_WIDTH_PX} x {BACK_TARGET_HEIGHT_PX} back TIFF<br>
                outputs2 for final pair and QR exports</div>
            </div>
            """,
            unsafe_allow_html=True,
        )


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


def open_gallery_image_in_edit_mode(item: dict[str, Any]) -> None:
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
) -> list[dict[str, Any]]:
    gallery_items: list[dict[str, Any]] = []
    for entry in history_entries:
        if entry.get("design_surface", "front_artwork") != "front_artwork":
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


def build_final_front_export_items() -> list[dict[str, Any]]:
    final_pair_history = [
        entry
        for entry in load_recent_generation_history(OUTPUTS_2_DIR, limit=None)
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


def load_uploaded_qr_image(uploaded_file: Any) -> Image.Image:
    with Image.open(BytesIO(uploaded_file.getvalue())) as image:
        return image.convert("RGB").copy()


def load_qr_front_source_image(source_item: dict[str, Any]) -> Image.Image:
    if source_item["kind"] == "postcard_library":
        return load_processed_front_base_preview(source_item["source_path"])

    image = load_preview_image(source_item["source_path"])
    if image.size != (TARGET_WIDTH_PX, TARGET_HEIGHT_PX):
        image = image.resize((TARGET_WIDTH_PX, TARGET_HEIGHT_PX), Image.Resampling.LANCZOS)
    return image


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
) -> None:
    base_name = build_qr_export_base_name(source_item)
    path_bundle = build_static_design_paths(
        OUTPUTS_2_DIR,
        base_name,
        preview_suffix="_qr_preview.png",
        final_suffix="_qr_front.tiff",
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
    )
    qr_source_path = path_bundle.generation_dir / f"{path_bundle.file_base}_qr_source.png"

    final_image.save(path_bundle.preview_path, format="PNG")
    final_image.convert("RGB").save(
        path_bundle.final_path,
        format="TIFF",
        dpi=(TARGET_DPI, TARGET_DPI),
        compression="tiff_lzw",
    )
    qr_image.convert("RGB").save(qr_source_path, format="PNG")
    validation = validate_output_image(path_bundle.final_path)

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
        with st.expander("Files in this QR export", expanded=False):
            st.code("\n".join(latest_qr_run["contained_files"]), language="text")
        with st.expander("QR metadata", expanded=False):
            st.json(latest_qr_run["metadata"])


def render_qr_integration_workspace() -> None:
    with st.container(border=True):
        render_section_heading("Front artwork", "QR integration", "")
        final_front_items = build_final_front_export_items()
        design_dir, library_postcards = list_final_postcard_designs()

        source_options: list[str] = []
        if final_front_items:
            source_options.append("Final slogan exports")
        if library_postcards:
            source_options.append("Original design library")

        if not source_options:
            missing_folder = (
                str(design_dir.resolve())
                if design_dir
                else "Final Postcard Designs / finalpostcarddesigns"
            )
            st.info(
                "No front designs are available for QR integration yet. Generate a final slogan export "
                f"or add files like `P1.ai` / `P2.tiff` inside `{missing_folder}`."
            )
            return

        if st.session_state.qr_source_type not in source_options:
            st.session_state.qr_source_type = source_options[0]

        setup_columns = st.columns([1, 1], gap="large")
        setup_columns[0].selectbox(
            "QR source",
            options=source_options,
            key="qr_source_type",
            help="Use final slogan exports when you want the QR badge added after the slogan step.",
        )

        source_item: dict[str, Any] | None = None
        if st.session_state.qr_source_type == "Final slogan exports":
            final_lookup = {item["id"]: item for item in final_front_items}
            if (
                not st.session_state.qr_selected_final_front_id
                or st.session_state.qr_selected_final_front_id not in final_lookup
            ):
                st.session_state.qr_selected_final_front_id = final_front_items[0]["id"]
            selected_id = setup_columns[1].selectbox(
                "Select final front",
                options=list(final_lookup.keys()),
                key="qr_selected_final_front_id",
                format_func=lambda item_id: final_lookup[item_id]["label"],
            )
            source_item = final_lookup[selected_id]
        else:
            postcard_lookup = {postcard.postcard_code: postcard for postcard in library_postcards}
            if (
                not st.session_state.qr_selected_postcard_code
                or st.session_state.qr_selected_postcard_code not in postcard_lookup
            ):
                st.session_state.qr_selected_postcard_code = library_postcards[0].postcard_code
            selected_code = setup_columns[1].selectbox(
                "Select postcard",
                options=[postcard.postcard_code for postcard in library_postcards],
                format_func=lambda code: postcard_lookup[code].label,
                key="qr_selected_postcard_code",
            )
            selected_postcard = postcard_lookup[selected_code]
            source_item = {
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

        if source_item is None:
            st.info("Choose a front artwork source to continue.")
            return

        try:
            base_image = load_qr_front_source_image(source_item)
            palette = extract_primary_colors_from_design(source_item["source_path"])
        except Exception as exc:
            st.error(f"Could not load the selected front artwork: {exc}")
            return

        st.caption(f"Output folder: `{OUTPUTS_2_DIR.resolve()}`")
        st.caption(f"Using front source: `{Path(source_item['source_path']).name}`")
        render_locked_color_swatches(palette)

        qr_controls = st.columns([1, 1, 1, 1, 1], gap="large")
        uploaded_qr = qr_controls[0].file_uploader(
            "Import QR code",
            type=QR_UPLOAD_TYPES,
            key="qr_code_upload",
            help="Upload the QR code image that should sit inside the SCAN & WATCH badge.",
        )
        qr_controls[1].toggle(
            "Preview test QR",
            key="qr_use_test_code",
            help="Show a temporary fake QR for live placement previews. Production export still requires a real uploaded QR.",
        )
        qr_controls[2].selectbox(
            "Placement",
            options=QR_PLACEMENT_OPTIONS,
            key="qr_placement_mode",
            help="Auto dead-space scores all nine positions and chooses the quietest area.",
        )
        qr_controls[3].number_input(
            "Move left / right",
            step=1,
            key="qr_badge_offset_x_px",
            help="Fine-tune the fixed-size badge horizontally after choosing a placement zone.",
        )
        qr_controls[4].number_input(
            "Move up / down",
            step=1,
            key="qr_badge_offset_y_px",
            help="Fine-tune the fixed-size badge vertically after choosing a placement zone.",
        )
        st.caption(
            f"Fixed production size: badge scale {QR_BADGE_FIXED_SCALE_PCT}, "
            f"QR scale {QR_CODE_FIXED_SCALE_PCT}. Use the move controls for positioning."
        )
        preview_columns = st.columns(2, gap="large")
        with preview_columns[0]:
            st.image(base_image, caption="Selected front artwork", width="stretch")
        with preview_columns[1]:
            preview_qr_image: Image.Image | None = None
            preview_qr_label = "uploaded QR"
            if st.session_state.qr_use_test_code:
                preview_qr_image = create_test_qr_image(
                    f"{source_item.get('id', '')}|{st.session_state.qr_bottom_text}"
                )
                preview_qr_label = "temporary test QR"
            elif uploaded_qr:
                preview_qr_image = load_uploaded_qr_image(uploaded_qr)

            if preview_qr_image is None:
                st.info("Upload a QR code to preview the scan badge.")
            else:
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
                        bottom_text=st.session_state.qr_bottom_text,
                    )
                    st.image(
                        preview_image,
                        caption=f"Preview with {preview_qr_label} | {placement.position_label}",
                        width="stretch",
                    )
                    st.caption(
                        f"Resolved position: {placement.position_label} | Badge size: {placement.badge_size_px}px"
                    )
                    if st.session_state.qr_use_test_code and not uploaded_qr:
                        st.warning("Test QR is preview-only. Upload the real QR code before exporting.")
                    elif st.session_state.qr_use_test_code and uploaded_qr:
                        st.info("Preview is using the temporary test QR. Turn it off to preview the uploaded QR before export.")
                except Exception as exc:
                    st.error(f"Could not preview the QR badge: {exc}")

        export_disabled = not uploaded_qr
        if st.button(
            "Export QR front to outputs2",
            type="primary",
            width="stretch",
            disabled=export_disabled,
        ):
            try:
                if not uploaded_qr:
                    raise RuntimeError("Upload a QR code before exporting.")
                qr_image = load_uploaded_qr_image(uploaded_qr)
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
                    uploaded_qr_filename=uploaded_qr.name,
                )
                st.rerun()
            except Exception as exc:
                st.session_state.status_message = f"QR export failed: {exc}"
                st.session_state.status_level = "error"
                st.error(st.session_state.status_message)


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
        OUTPUTS_2_DIR,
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
    output_root = PNG_OUTPUTS_DIR.resolve()
    project_root = OUTPUTS_DIR.parent.resolve()

    for search_root in search_roots:
        for image_path in sorted(search_root.rglob("*")):
            if not image_path.is_file() or image_path.suffix.lower() not in supported_extensions:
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


def list_convertible_tiff_records() -> list[dict[str, Any]]:
    return list_convertible_source_records(
        get_png_converter_search_roots(),
        PNG_CONVERTER_SUPPORTED_EXTENSIONS,
    )


def list_all_created_tiff_records() -> list[dict[str, Any]]:
    return list_convertible_source_records(
        get_all_created_tiff_search_roots(),
        {".tif", ".tiff"},
    )


def build_unique_png_output_path(source_path: Path) -> Path:
    PNG_OUTPUTS_DIR.mkdir(parents=True, exist_ok=True)
    base_name = sanitize_filename_base(source_path.stem or "converted_image")
    candidate = PNG_OUTPUTS_DIR / f"{base_name}.png"
    version = 2
    while candidate.exists():
        candidate = PNG_OUTPUTS_DIR / f"{base_name}_v{version}.png"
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
        "output_folder": str(PNG_OUTPUTS_DIR.resolve()),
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


def render_png_converter_workspace() -> None:
    with st.container(border=True):
        render_section_heading("Workspace", "PNG converter", "")
        st.caption(
            "Convert final postcard design AI/PDF/TIFF files into PNG files under 2 MB. "
            f"Output folder: `{PNG_OUTPUTS_DIR.resolve()}`"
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
                progress_bar = st.progress(0, text="Starting bulk PNG conversion...")
                status_placeholder = st.empty()
                result = convert_png_records_bulk(final_design_records, progress_bar, status_placeholder)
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
        with bulk_columns[1]:
            if st.button(
                "Convert all created TIFFs to PNG",
                type="secondary",
                width="stretch",
                disabled=not all_created_tiff_records,
            ):
                progress_bar = st.progress(0, text="Starting bulk TIFF conversion...")
                status_placeholder = st.empty()
                result = convert_png_records_bulk(all_created_tiff_records, progress_bar, status_placeholder)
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

        count_columns = st.columns([1, 1], gap="large")
        count_columns[0].caption(f"Final design files available: `{len(final_design_records)}`")
        count_columns[1].caption(f"Created TIFF files available: `{len(all_created_tiff_records)}`")

        latest_bulk = st.session_state.latest_png_bulk_conversion
        if latest_bulk:
            with st.expander("Latest bulk conversion results", expanded=bool(latest_bulk.get("failed_count"))):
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
    return (
        "Create a fresh postcard design",
        "Start from a prompt, combine it with the style system, and generate one or more "
        "source images before local TIFF processing.",
        "Generate postcard artwork",
    )


def initialize_session_state() -> None:
    defaults = {
        "media_mode": "Image",
        "video_model_label": "Sora 2",
        "video_duration_seconds": VIDEO_DURATION_OPTIONS[0],
        "video_motion_intensity": "Medium",
        "video_camera_motion": "None",
        "video_chroma_key_color": "Green",
        "video_resolution": "720p",
        "video_output_size": "1280x720",
        "video_loop_mode": False,
        "video_ar_safe_framing": True,
        "video_intense_ar_animation": False,
        "video_asset_type": "Postcard",
        "video_source_id": "",
        "video_prompt": "",
        "video_edit_instructions": "",
        "video_extend_instructions": "",
        "video_extend_seconds": 8,
        "video_selected_animation_metadata_path": "",
        "video_director_prompt_transcript": "",
        "video_director_prompt_output": "",
        "video_director_prompt_error": "",
        "video_director_prompt_audio_copy_path": "",
        "video_director_prompt_chunk_count": 0,
        "latest_video_run": None,
        "workspace_page": FRONT_ARTWORK_WORKSPACE,
        "generation_mode": "New",
        "prompt_preset": DEFAULT_PROMPT_PRESET,
        "design_prompt": PROMPT_PRESETS[DEFAULT_PROMPT_PRESET],
        "style_category": DEFAULT_STYLE_CATEGORY,
        "style_preset": DEFAULT_STYLE_PRESET,
        "project_name": "",
        "template_selection": NO_TEMPLATE_LABEL,
        "style_template_selection": NO_CUSTOM_STYLE_TEMPLATE_LABEL,
        "batch_mode": False,
        "batch_count": BATCH_OPTIONS[0],
        "allow_overwrite": False,
        "variation_instructions": "",
        "variation_strength": VARIATION_STRENGTH_LABELS[0],
        "edit_instructions": "",
        RECENT_IMAGE_SELECTION_KEY: "",
        RECENT_IMAGE_WIDGET_KEY: "",
        "show_design_gallery": False,
        "gallery_bookmarked_only": False,
        "gallery_search": "",
        "right_gallery_search": "",
        COMPARISON_SELECTION_KEY: [],
        "status_message": "",
        "status_level": "info",
        "latest_run": None,
        "back_project_name": "",
        "back_selected_postcard_code": "",
        "back_location_name": "New York",
        "back_slogan": "",
        "back_serial_number": 1,
        "back_border_color_1": "#f6d96a",
        "back_border_color_2": "#f0b657",
        "back_border_color_3": "#5bbf69",
        "back_slogan_layout_mode": "Auto",
        "back_slogan_letter_spacing": "Regular",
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
    st.session_state.design_prompt = PROMPT_PRESETS[st.session_state.prompt_preset]


def sync_style_with_category() -> None:
    available_styles = get_style_names_for_category(st.session_state.style_category)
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


def generate_source_image(client: OpenAI, full_prompt: str, source_image_path: Path) -> None:
    result = call_openai_with_retry(
        "Source image generation",
        lambda: client.images.generate(
            model=OPENAI_IMAGE_MODEL,
            prompt=full_prompt,
            size=SOURCE_IMAGE_SIZE,
            output_format="png",
            quality="high",
        ),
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
) -> None:
    with prepare_reference_image_file(base_image_path) as prepared_image_path:
        with prepared_image_path.open("rb") as base_image_file:
            result = call_openai_with_retry(
                "Image edit",
                lambda: client.images.edit(
                    model=OPENAI_IMAGE_MODEL,
                    image=base_image_file,
                    prompt=edit_prompt,
                    size=SOURCE_IMAGE_SIZE,
                    output_format="png",
                    quality="high",
                ),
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


def load_preview_image(image_path: str | Path) -> Image.Image:
    with Image.open(image_path) as image:
        return image.convert("RGB").copy()


@st.cache_data(show_spinner=False)
def load_processed_front_base_preview_bytes(
    source_path: str,
    source_mtime_ns: int,
) -> bytes:
    _ = source_mtime_ns
    with tempfile.TemporaryDirectory() as temp_dir:
        temp_output_path = Path(temp_dir) / "front_base_preview.tiff"
        with prepare_reference_image_file(source_path) as prepared_source_path:
            process_postcard_image(prepared_source_path, temp_output_path)
        with Image.open(temp_output_path) as image:
            buffer = BytesIO()
            image.convert("RGB").save(buffer, format="PNG")
            return buffer.getvalue()


def load_processed_front_base_preview(source_path: str | Path) -> Image.Image:
    source_path = str(source_path)
    source_stat = Path(source_path).stat()
    image_bytes = load_processed_front_base_preview_bytes(source_path, source_stat.st_mtime_ns)
    with Image.open(BytesIO(image_bytes)) as image:
        return image.convert("RGB").copy()


def build_slogan_graphic_signature(
    selected_postcard: FinalPostcardDesign,
    slogan_text: str,
    palette: tuple[str, str, str],
    layout_mode: str,
    letter_spacing: str,
) -> str:
    payload = {
        "postcard_code": selected_postcard.postcard_code,
        "title": selected_postcard.title,
        "source_path": selected_postcard.source_path,
        "slogan_text": " ".join(slogan_text.strip().split()),
        "palette": list(palette),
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
) -> None:
    if streamlit_image_coordinates is None:
        st.image(preview_image, width="stretch")
        st.caption("Install `streamlit-image-coordinates` to click directly on the preview.")
        return

    click_result = streamlit_image_coordinates(
        preview_image,
        width=min(SLOGAN_EDITOR_PREVIEW_WIDTH, preview_image.width),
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
        st.image(preview_image, width="stretch")
        st.caption(caption)
        if slogan_art is not None:
            with st.expander("Click to reposition", expanded=False):
                update_slogan_position_from_click(
                    prefix=prefix,
                    anchor_box=anchor_box,
                    movement_box=movement_box,
                    preview_image=preview_image,
                    base_art=slogan_art,
                    key=f"{prefix}_slogan_click_target",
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
    asset_type = context.get("asset_type", "Postcard")
    ar_safe = "on" if context.get("ar_safe_framing") else "off"
    intense = "on" if context.get("intense_ar_animation") else "off"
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
    chroma_key_color = context.get("chroma_key_color", "Green")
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
                with st.spinner("Transcribing and building the animation prompt..."):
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
) -> None:
    if not reference_image_paths:
        generate_source_image(client, full_prompt, source_image_path)
        return

    with ExitStack() as stack:
        opened_files = [
            stack.enter_context(reference_path.open("rb"))
            for reference_path in reference_image_paths
        ]
        result = call_openai_with_retry(
            "Reference-guided image generation",
            lambda: client.images.edit(
                model=OPENAI_IMAGE_MODEL,
                image=opened_files,
                prompt=full_prompt,
                size=SOURCE_IMAGE_SIZE,
                output_format="png",
                quality="high",
                input_fidelity="high",
            ),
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
    custom_templates: dict[str, str],
) -> dict[str, dict[str, str]]:
    options: dict[str, dict[str, str]] = {
        NO_TEMPLATE_LABEL: {"name": "", "text": "", "source": "none"}
    }

    for name, text in BUILT_IN_DESIGN_TEMPLATES.items():
        options[f"Built-in | {name}"] = {
            "name": name,
            "text": text,
            "source": "built_in",
        }

    for name in sorted(custom_templates.keys(), key=str.lower):
        options[f"Custom | {name}"] = {
            "name": name,
            "text": custom_templates[name],
            "source": "custom",
        }

    return options


def build_custom_style_template_options(
    custom_style_templates: dict[str, str],
) -> dict[str, dict[str, str]]:
    options: dict[str, dict[str, str]] = {
        NO_CUSTOM_STYLE_TEMPLATE_LABEL: {
            "name": "",
            "text": "",
            "source": "none",
        }
    }

    for name in sorted(custom_style_templates.keys(), key=str.lower):
        options[f"Custom Style | {name}"] = {
            "name": name,
            "text": custom_style_templates[name],
            "source": "custom",
        }

    return options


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
    path_bundle = build_final_pair_paths(OUTPUTS_2_DIR, base_name)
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
        with st.expander("Postcard back metadata", expanded=False):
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
        with st.expander("Files in this final export", expanded=False):
            st.code("\n".join(latest_run["contained_files"]), language="text")
        with st.expander("Final pair metadata", expanded=False):
            st.json(latest_run["metadata"])


def render_locked_color_swatches(colors: tuple[str, str, str]) -> None:
    swatch_columns = st.columns(len(colors), gap="small")
    for index, (column, color) in enumerate(zip(swatch_columns, colors), start=1):
        column.markdown(
            f"""
            <div style="
                border: 1px solid rgba(112, 230, 255, 0.16);
                border-radius: 14px;
                background: linear-gradient(180deg, rgba(10, 18, 28, 0.96), rgba(8, 13, 21, 0.98));
                padding: 0.55rem;
            ">
                <div style="
                    height: 40px;
                    border-radius: 10px;
                    background: {color};
                    border: 1px solid rgba(255, 255, 255, 0.10);
                    margin-bottom: 0.4rem;
                "></div>
                <div style="font-size: 0.72rem; color: #97adc1;">Color {index}</div>
                <div style="font-size: 0.9rem; font-weight: 700; color: #f3f8ff;">{color.upper()}</div>
            </div>
            """,
            unsafe_allow_html=True,
        )


def render_postcard_back_workspace(api_key: str) -> None:
    render_section_heading("Workspace", "Postcard back", "")
    render_status_message()

    design_dir, available_postcards = list_final_postcard_designs()
    if not available_postcards:
        missing_folder = (
            str(design_dir.resolve())
            if design_dir
            else "Final Postcard Designs / finalpostcarddesigns"
        )
        st.error(
            "No finished postcard designs were found. Add files like `P1.ai`, `P2.ai`, "
            f"or `P24.ai` inside `{missing_folder}` to enable automatic backing setup."
        )
        return

    postcard_lookup = {
        postcard.postcard_code: postcard
        for postcard in available_postcards
    }
    if (
        not st.session_state.back_selected_postcard_code
        or st.session_state.back_selected_postcard_code not in postcard_lookup
    ):
        st.session_state.back_selected_postcard_code = available_postcards[0].postcard_code

    selected_code = st.selectbox(
        "Select postcard",
        options=[postcard.postcard_code for postcard in available_postcards],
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

    st.caption("Auto-matched border colors from the selected postcard")
    render_locked_color_swatches(auto_border_colors)
    st.caption(
        f"Back export: {BACK_TARGET_WIDTH_PX} x {BACK_TARGET_HEIGHT_PX} px | "
        f"{BACK_TARGET_WIDTH_INCHES:.2f} x {BACK_TARGET_HEIGHT_INCHES:.2f} in | "
        f"{BACK_TARGET_DPI} DPI | {BORDER_WIDTH_INCHES:.3f} in border"
    )
    st.caption(
        f"Final pair export folder: {OUTPUTS_2_DIR.resolve()} | saves one front TIFF and one back TIFF together"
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
                    palette=auto_border_colors,
                    layout_mode=st.session_state.back_slogan_layout_mode,
                    letter_spacing=st.session_state.back_slogan_letter_spacing,
                    variant_count=int(st.session_state.back_slogan_variant_count),
                    force=True,
                )
            apply_default_back_slogan_placement()
            st.session_state.status_message = "Slogan art refreshed. Choose a slogan option, then adjust the front and back previews."
            st.session_state.status_level = "success"
        except Exception as exc:
            st.session_state.status_message = f"Slogan art failed: {exc}"
            st.session_state.status_level = "error"
            st.error(st.session_state.status_message)

    current_slogan_signature = ""
    cached_slogan_art: Image.Image | None = None
    variant_records: list[dict[str, Any]] = []
    if config.slogan_text:
        current_slogan_signature = build_slogan_graphic_signature(
            selected_postcard,
            config.slogan_text,
            auto_border_colors,
            st.session_state.back_slogan_layout_mode,
            st.session_state.back_slogan_letter_spacing,
        )
        variant_records = get_slogan_variant_records(current_slogan_signature)
        if variant_records:
            if st.session_state.get("back_slogan_selected_variant_id") not in {
                record["id"] for record in variant_records
            }:
                st.session_state.back_slogan_selected_variant_id = variant_records[0]["id"]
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
        cached_slogan_art = load_cached_slogan_graphic(current_slogan_signature)

    cached_signature = st.session_state.get("back_slogan_graphic_signature", "")
    has_stale_slogan_art = bool(st.session_state.get("back_slogan_graphic_bytes")) and (
        bool(current_slogan_signature) and cached_signature != current_slogan_signature
    )
    if has_stale_slogan_art:
        st.warning("Slogan text or layout changed. Refresh slogan art to preview the updated version.")
    elif config.slogan_text and cached_slogan_art is None:
        st.info("Generate slogan art first, then click the front or back preview to position it.")

    front_edit_plan = plan_front_slogan_edit(
        base_front_preview,
        config.slogan_text,
        auto_border_colors,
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

    latest_pair_run = st.session_state.get("latest_final_pair_run")
    latest_pair_metadata = latest_pair_run.get("metadata", {}) if latest_pair_run else {}
    latest_pair_postcard = (
        latest_pair_metadata.get("selected_postcard_design", {}).get("postcard_code")
        if latest_pair_metadata
        else None
    )
    latest_pair_slogan = (
        latest_pair_metadata.get("postcard_back_config", {}).get("slogan_text", "").strip()
        if latest_pair_metadata
        else ""
    )
    if (
        latest_pair_run
        and latest_pair_postcard == selected_postcard.postcard_code
        and latest_pair_slogan == config.slogan_text.strip()
    ):
        render_section_heading("Generated result", "Latest generated artwork", "")
        latest_preview_columns = st.columns(2, gap="large")
        latest_preview_columns[0].image(
            load_preview_image(latest_pair_run["front_path"]),
            caption="Latest generated front artwork",
            width="stretch",
        )
        latest_preview_columns[1].image(
            load_preview_image(latest_pair_run["back_path"]),
            caption="Latest generated postcard back",
            width="stretch",
        )

    render_section_heading("Editor", "Slogan placement", "")
    if cached_slogan_art is not None:
        with st.expander("Show generated slogan art", expanded=False):
            st.image(cached_slogan_art, caption="Transparent slogan art", width="stretch")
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
    preview_columns = st.columns(2, gap="large")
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

    with preview_columns[0]:
        render_slogan_preview_card(
            title="Front artwork preview",
            preview_image=front_preview_image,
            caption=(
                "Click the artwork to reposition the slogan."
                if cached_slogan_art is not None and front_safe_box is not None
                else "Generate slogan art to unlock manual front placement."
            ),
            prefix="front",
            anchor_box=front_safe_box or front_movement_box,
            movement_box=front_movement_box,
            slogan_art=cached_slogan_art if front_safe_box is not None else None,
        )
        if front_edit_plan:
            st.caption(f"Safe zone: {front_edit_plan.region_description}")
            with st.expander("Show front slogan safe zone", expanded=False):
                st.image(
                    create_front_slogan_edit_preview(base_front_preview, front_edit_plan),
                    caption="Guide only",
                    width="stretch",
                )

    with preview_columns[1]:
        render_slogan_preview_card(
            title="Postcard back preview",
            preview_image=back_preview_image,
            caption=(
                "Click the back preview to reposition the slogan."
                if cached_slogan_art is not None
                else "Generate slogan art to preview the matching back slogan."
            ),
            prefix="back",
            anchor_box=back_slogan_box,
            movement_box=back_slogan_movement_box,
            slogan_art=cached_slogan_art,
        )

    if config.slogan_text:
        control_tabs = st.tabs(["Front controls", "Back controls"])
        with control_tabs[0]:
            render_slogan_editor_controls("front", "Front artwork")
        with control_tabs[1]:
            render_slogan_editor_controls("back", "Postcard back")

    action_columns = st.columns(2, gap="medium")
    if action_columns[0].button("Generate artwork to outputs2", type="primary", width="stretch"):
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

    if action_columns[1].button("Save backing only to outputs", type="secondary", width="stretch"):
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

    with st.expander("Recent postcard backs", expanded=False):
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
    (
        file_base,
        folder_name,
        generation_dir,
        path_sets,
        metadata_path,
        timestamp,
    ) = build_generation_paths(
        OUTPUTS_DIR,
        base_name_input,
        batch_count,
        allow_overwrite=False,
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
        process_result = process_postcard_image(path_set.source_path, path_set.final_path)
        validation = validate_output_image(path_set.final_path)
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
        "output_filenames": [variation["final_filename"] for variation in variations],
        "output_paths": [variation["final_path"] for variation in variations],
        "source_image_filenames": [
            variation["source_filename"] for variation in variations
        ],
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
    st.session_state.status_message = (
        f"Saved {batch_count} postcard TIFF file(s) and metadata successfully."
    )
    st.session_state.status_level = "success"


def get_recent_image_lookup() -> dict[str, dict[str, Any]]:
    recent_images = load_recent_image_records(
        output_dir=OUTPUTS_DIR,
        history_limit=None,
        image_limit=None,
    )
    return {item["id"]: item for item in recent_images}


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

    if crop_mode == "manual":
        crop_box = compute_adjusted_crop_box(
            source_size,
            horizontal_offset_pct=horizontal_offset_pct,
            vertical_offset_pct=vertical_offset_pct,
            zoom_factor=zoom_factor,
        )
    else:
        crop_box = None
        horizontal_offset_pct = 0.0
        vertical_offset_pct = 0.0
        zoom_factor = 1.0

    process_result = process_postcard_image(
        variation["source_path"],
        variation["final_path"],
        crop_box=crop_box,
    )
    validation = validate_output_image(variation["final_path"])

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


def render_output_summary(latest_run: dict[str, Any]) -> None:
    render_section_heading(
        "Assets",
        "Saved files",
        "",
    )
    st.text_input(
        "Folder",
        value=latest_run["generation_folder_path"],
        disabled=True,
    )
    st.text_input(
        "Metadata",
        value=latest_run["metadata_path"],
        disabled=True,
    )
    with st.expander("Files in this folder", expanded=True):
        st.code("\n".join(latest_run["contained_files"]), language="text")

    for variation in latest_run["variations"]:
        with st.container(border=True):
            st.markdown(f"**Version {variation['version']}**")
            st.code(
                "\n".join(
                    [
                        f"Source PNG: {variation['source_filename']}",
                        f"Source path: {variation['source_path']}",
                        f"Final TIFF: {variation['final_filename']}",
                        f"Final path: {variation['final_path']}",
                    ]
                ),
                language="text",
            )


def render_validation_panel(validation: dict[str, Any]) -> None:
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

    if validation["is_valid"]:
        st.success(
            "Validated: "
            f"{validation['expected_width_px']} x {validation['expected_height_px']} px, "
            f"{validation['expected_dpi']} DPI, TIFF, RGB, TIFF LZW compression."
        )
    else:
        st.error("Validation failed. Review this export before production use.")


def render_crop_editor(variation_index: int, variation: dict[str, Any]) -> None:
    key_prefix = ensure_crop_control_state(variation)
    source_size = tuple(variation["source_size"])
    current_horizontal = float(st.session_state[f"{key_prefix}_horizontal"])
    current_vertical = float(st.session_state[f"{key_prefix}_vertical"])
    current_zoom = float(st.session_state[f"{key_prefix}_zoom"])

    current_crop_box = compute_adjusted_crop_box(
        source_size,
        horizontal_offset_pct=current_horizontal,
        vertical_offset_pct=current_vertical,
        zoom_factor=current_zoom,
    )
    saved_crop_box = tuple(variation["crop_box"])
    preview_overlay = create_crop_overlay_preview(
        variation["source_path"],
        current_crop_box,
    )
    crop_preview = create_processed_preview(variation["source_path"], current_crop_box)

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
        st.markdown("**Final crop/export preview**")
        st.image(crop_preview, width="stretch")

    if current_crop_box != saved_crop_box:
        st.info("The preview shows unsaved crop adjustments. Apply them to update the TIFF.")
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
    with st.container(border=True):
        render_section_heading(
            "Review",
            "Latest run",
            "",
        )
        render_output_summary(latest_run)

    tabs = st.tabs(
        [f"Version {variation['version']}" for variation in latest_run["variations"]]
    )
    for index, (tab, variation) in enumerate(zip(tabs, latest_run["variations"])):
        with tab:
            crop_column, validation_column = st.columns([1.45, 1], gap="large")
            with crop_column:
                with st.container(border=True):
                    render_crop_editor(index, variation)
            with validation_column:
                with st.container(border=True):
                    render_validation_panel(variation["validation"])

    with st.expander("Prompt metadata for this run", expanded=False):
        st.json(latest_run["metadata"])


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
            with st.expander("Composed prompt", expanded=False):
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


def main() -> None:
    st.set_page_config(page_title=DISPLAY_TITLE, layout="wide")
    inject_app_styles()
    ensure_storage()
    initialize_session_state()

    custom_design_templates = load_custom_templates()
    custom_style_templates = load_custom_style_templates()
    design_template_options = build_design_template_options(custom_design_templates)
    custom_style_template_options = build_custom_style_template_options(
        custom_style_templates
    )
    recent_image_lookup = get_recent_image_lookup()
    all_history = load_recent_generation_history(limit=None)
    gallery_items = build_gallery_items(all_history)

    style_categories = get_style_category_names()
    if st.session_state.style_category not in style_categories:
        st.session_state.style_category = DEFAULT_STYLE_CATEGORY

    available_styles = get_style_names_for_category(st.session_state.style_category)
    if st.session_state.style_preset not in available_styles:
        st.session_state.style_preset = available_styles[0]

    if st.session_state.template_selection not in design_template_options:
        st.session_state.template_selection = NO_TEMPLATE_LABEL

    if st.session_state.style_template_selection not in custom_style_template_options:
        st.session_state.style_template_selection = NO_CUSTOM_STYLE_TEMPLATE_LABEL

    api_key = os.getenv("OPENAI_API_KEY", "").strip()
    gemini_api_key = os.getenv("GEMINI_API_KEY", "").strip()
    render_app_header()
    if st.session_state.media_mode == "Video":
        render_video_workspace(api_key, gemini_api_key)
        return

    st.markdown('<div class="pt-app-shell"></div>', unsafe_allow_html=True)
    layout_columns = st.columns([0.74, 2.06, 0.9], gap="large")
    with layout_columns[0]:
        render_image_control_rail(api_key_present=bool(api_key))
    with layout_columns[2]:
        render_right_library_panel(gallery_items)

    with layout_columns[1]:
        if (
            st.session_state.workspace_page == FRONT_ARTWORK_WORKSPACE
            and st.session_state.show_design_gallery
        ):
            render_visual_library(gallery_items)
            return

        if st.session_state.workspace_page == PNG_CONVERTER_WORKSPACE:
            strip_labels = ["TIFF -> PNG", "Under 2 MB", "PNG OUTPUTS", "Local"]
        else:
            strip_labels = [
                f"{TARGET_WIDTH_PX} x {TARGET_HEIGHT_PX}",
                f"{TARGET_DPI} DPI",
                "RGB TIFF",
                "LZW",
            ]
        st.markdown(
            (
                '<div class="pt-top-strip">'
                + "".join(
                    f'<div class="pt-spec-pill">{escape(label)}</div>'
                    for label in strip_labels
                )
                + "</div>"
            ),
            unsafe_allow_html=True,
        )

        if st.session_state.workspace_page == POSTCARD_BACK_WORKSPACE:
            with st.container(border=True):
                render_postcard_back_workspace(api_key)
            latest_final_pair_run = st.session_state.latest_final_pair_run
            if latest_final_pair_run:
                st.divider()
                render_latest_final_pair_run(latest_final_pair_run)
            latest_back_run = st.session_state.latest_back_run
            if latest_back_run:
                st.divider()
                render_latest_back_run(latest_back_run)
            return

        if st.session_state.workspace_page == PNG_CONVERTER_WORKSPACE:
            render_png_converter_workspace()
            return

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

            selected_design_template = design_template_options[
                st.session_state.template_selection
            ]
            selected_custom_style_template = custom_style_template_options[
                st.session_state.style_template_selection
            ]
            selected_style = get_style_preset_details(st.session_state.style_preset)

            if st.session_state.generation_mode == "New":
                top_columns = st.columns([1, 1], gap="large")
                top_columns[0].selectbox(
                    "Prompt preset",
                    options=get_prompt_preset_names(),
                    key="prompt_preset",
                    on_change=sync_prompt_with_preset,
                )
                top_columns[1].text_input(
                    "Project name",
                    key="project_name",
                    placeholder="Optional",
                )
                apply_pending_field_update("design_prompt")
                st.text_area(
                    "Design prompt",
                    key="design_prompt",
                    height=140,
                    placeholder="Describe the postcard artwork you want to create.",
                )
                render_voice_input_controls(
                    "design_prompt",
                    "Design prompt",
                    api_key,
                )

                template_columns = st.columns([1, 1], gap="large")
                template_columns[0].selectbox(
                    "Design template",
                    options=list(design_template_options.keys()),
                    key="template_selection",
                )
                template_columns[1].selectbox(
                    "Custom style template",
                    options=list(custom_style_template_options.keys()),
                    key="style_template_selection",
                )

                style_columns = st.columns([1, 1], gap="large")
                style_columns[0].selectbox(
                    "Style category",
                    options=style_categories,
                    key="style_category",
                    on_change=sync_style_with_category,
                )
                style_columns[1].selectbox(
                    "Style preset",
                    options=get_style_names_for_category(st.session_state.style_category),
                    key="style_preset",
                )

                selected_design_template = design_template_options[
                    st.session_state.template_selection
                ]
                selected_custom_style_template = custom_style_template_options[
                    st.session_state.style_template_selection
                ]
                selected_style = get_style_preset_details(st.session_state.style_preset)

                effective_base = sanitize_filename_base(
                    get_effective_new_base_name(
                        st.session_state.project_name,
                        st.session_state.design_prompt,
                    )
                )
                detail_parts = [f"File base: `{effective_base}`", selected_style["name"]]
                if selected_design_template["name"]:
                    detail_parts.append(selected_design_template["name"])
                if selected_custom_style_template["name"]:
                    detail_parts.append(selected_custom_style_template["name"])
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
                        custom_style_template_name=selected_custom_style_template["name"]
                        or None,
                        custom_style_template_text=selected_custom_style_template["text"]
                        or None,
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
                    try:
                        if not api_key:
                            raise RuntimeError(
                                "OPENAI_API_KEY is missing. Add it to your environment and try again."
                            )
                        if prompt_error:
                            raise RuntimeError(prompt_error)

                        batch_to_run = batch_count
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
                            "selected_template_name": selected_design_template["name"]
                            or None,
                            "selected_template_source": selected_design_template["source"],
                            "selected_template_text": selected_design_template["text"]
                            or None,
                            "selected_custom_template": (
                                selected_design_template["name"]
                                if selected_design_template["source"] == "custom"
                                else None
                            ),
                            "selected_custom_style_template": (
                                selected_custom_style_template["name"] or None
                            ),
                            "selected_custom_style_template_text": (
                                selected_custom_style_template["text"] or None
                            ),
                            "base_image_path": None,
                            "base_image_kind": None,
                            "base_generation_folder_name": None,
                            "base_generation_folder_path": None,
                            "base_metadata_path": None,
                            "variation_instructions": None,
                            "edit_instructions": None,
                            "change_strength": None,
                            "reference_text_note_summaries": [],
                            "reference_visual_asset_count": 0,
                            "reference_video_count": 0,
                            "reference_text_count": 0,
                        }

                        if uploaded_reference_files:
                            with tempfile.TemporaryDirectory() as reference_temp_dir:
                                reference_bundle = prepare_reference_bundle(
                                    list(uploaded_reference_files),
                                    Path(reference_temp_dir),
                                )
                                composed_prompt_with_references = (
                                    append_reference_context_to_prompt(
                                        composed_prompt,
                                        reference_bundle,
                                    )
                                )
                                metadata_context["final_composed_prompt"] = (
                                    composed_prompt_with_references
                                )
                                metadata_context["reference_text_note_summaries"] = [
                                    summarize_reference_note(note["text"])
                                    for note in reference_bundle.get("text_notes", [])
                                ]
                                metadata_context["reference_visual_asset_count"] = len(
                                    reference_bundle.get("api_image_paths", [])
                                )
                                metadata_context["reference_video_count"] = (
                                    reference_bundle["summary"].get("video_count", 0)
                                )
                                metadata_context["reference_text_count"] = (
                                    reference_bundle["summary"].get("text_count", 0)
                                )

                                def new_source_builder(
                                    client: OpenAI,
                                    path_set: Any,
                                    index: int,
                                ) -> None:
                                    _ = index
                                    generate_source_image_from_references(
                                        client,
                                        composed_prompt_with_references,
                                        reference_bundle["api_image_paths"],
                                        path_set.source_path,
                                    )

                                execute_generation_run(
                                    api_key=api_key,
                                    batch_count=batch_to_run,
                                    base_name_input=base_name_input,
                                    source_builder=new_source_builder,
                                    metadata_context=metadata_context,
                                    reference_bundle=reference_bundle,
                                )
                        else:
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
                                )

                            execute_generation_run(
                                api_key=api_key,
                                batch_count=batch_to_run,
                                base_name_input=base_name_input,
                                source_builder=new_source_builder,
                                metadata_context=metadata_context,
                            )
                    except Exception as exc:
                        st.session_state.status_message = f"Generation failed: {exc}"
                        st.session_state.status_level = "error"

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
                        )
                    except ValueError as exc:
                        prompt_error = str(exc)

                with st.expander("Prompt preview", expanded=False):
                    if prompt_error:
                        st.info(prompt_error)
                    elif variation_prompt:
                        st.code(variation_prompt, language="text")

                if st.button(primary_button_label, type="primary", width="stretch"):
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
                render_voice_input_controls(
                    "edit_instructions",
                    "Edit prompt",
                    api_key,
                )
                with st.expander("Edit area selection", expanded=False):
                    st.caption("Coming next")

                prompt_error = ""
                edit_prompt = ""
                if selected_recent_image:
                    try:
                        edit_prompt = build_edit_prompt(
                            selected_recent_image,
                            st.session_state.edit_instructions,
                        )
                    except ValueError as exc:
                        prompt_error = str(exc)

                with st.expander("Prompt preview", expanded=False):
                    if prompt_error:
                        st.info(prompt_error)
                    elif edit_prompt:
                        st.code(edit_prompt, language="text")

                if st.button(primary_button_label, type="primary", width="stretch"):
                    try:
                        if not api_key:
                            raise RuntimeError(
                                "OPENAI_API_KEY is missing. Add it to your environment and try again."
                            )
                        if not selected_recent_image:
                            raise RuntimeError("Please choose a recent image to edit.")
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

        render_qr_integration_workspace()

        latest_qr_run = st.session_state.latest_qr_run
        if latest_qr_run:
            st.divider()
            render_latest_qr_run(latest_qr_run)

        with st.expander("Templates", expanded=False):
            template_tabs = st.tabs(["Design templates", "Style templates"])
            with template_tabs[0]:
                render_template_manager(
                    section_title="Custom Design Templates",
                    templates=custom_design_templates,
                    key_prefix="design_template",
                    save_function=save_custom_templates,
                    helper_text=(
                        "Create reusable design or subject helpers stored in "
                        f"`{CUSTOM_TEMPLATES_PATH.name}`."
                    ),
                    placeholder_text=(
                        "Write reusable subject, scene, or concept instructions that should not "
                        "replace the selected visual style."
                    ),
                )
            with template_tabs[1]:
                render_template_manager(
                    section_title="Custom Style Templates",
                    templates=custom_style_templates,
                    key_prefix="style_template",
                    save_function=save_custom_style_templates,
                    helper_text=(
                        "Create reusable visual-style refinements stored in "
                        f"`{CUSTOM_TEMPLATES_PATH.name}`."
                    ),
                    placeholder_text=(
                        "Write reusable visual style directions such as line quality, rendering "
                        "finish, palette behavior, lighting, or mood."
                    ),
                )

        with st.expander("Recent runs", expanded=False):
            render_recent_history()

        latest_run = st.session_state.latest_run
        if latest_run:
            st.divider()
            render_latest_run(latest_run)


if __name__ == "__main__":
    main()
