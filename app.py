from __future__ import annotations

import base64
import json
import os
import tempfile
from contextlib import contextmanager
from pathlib import Path
from typing import Any, Callable, Iterator

import streamlit as st
from dotenv import load_dotenv
from openai import OpenAI
from PIL import Image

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
from utils import (
    CUSTOM_TEMPLATES_PATH,
    OUTPUTS_DIR,
    build_generation_paths,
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

APP_TITLE = "postcard-tool"
OPENAI_IMAGE_MODEL = "gpt-image-1.5"
SOURCE_IMAGE_SIZE = "1024x1536"
BATCH_OPTIONS = [2, 4, 6, 8]
GENERATION_MODE_OPTIONS = ["New", "Create Variations", "Edit Existing"]
RECENT_IMAGE_SELECTION_KEY = "recent_image_selection"
RECENT_IMAGE_WIDGET_KEY = "recent_image_selection_widget"

load_dotenv()


def initialize_session_state() -> None:
    defaults = {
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
        "status_message": "",
        "status_level": "info",
        "latest_run": None,
    }

    for key, value in defaults.items():
        if key not in st.session_state:
            st.session_state[key] = value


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


def generate_source_image(client: OpenAI, full_prompt: str, source_image_path: Path) -> None:
    result = client.images.generate(
        model=OPENAI_IMAGE_MODEL,
        prompt=full_prompt,
        size=SOURCE_IMAGE_SIZE,
        output_format="png",
        quality="high",
    )
    source_image_path.write_bytes(extract_image_bytes(result))


def edit_source_image(
    client: OpenAI,
    edit_prompt: str,
    base_image_path: str | Path,
    source_image_path: Path,
) -> None:
    with prepare_reference_image_file(base_image_path) as prepared_image_path:
        with prepared_image_path.open("rb") as base_image_file:
            result = client.images.edit(
                model=OPENAI_IMAGE_MODEL,
                image=base_image_file,
                prompt=edit_prompt,
                size=SOURCE_IMAGE_SIZE,
                output_format="png",
                quality="high",
            )
    source_image_path.write_bytes(extract_image_bytes(result))


@contextmanager
def prepare_reference_image_file(image_path: str | Path) -> Iterator[Path]:
    source_path = Path(image_path)
    suffix = source_path.suffix.lower()

    if suffix not in {".tif", ".tiff"}:
        yield source_path
        return

    temp_path = Path(tempfile.NamedTemporaryFile(suffix=".png", delete=False).name)
    try:
        with Image.open(source_path) as image:
            image.convert("RGB").save(temp_path, format="PNG")
        yield temp_path
    finally:
        temp_path.unlink(missing_ok=True)


def load_preview_image(image_path: str | Path) -> Image.Image:
    with Image.open(image_path) as image:
        return image.convert("RGB").copy()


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
    with st.expander(section_title, expanded=False):
        st.caption(helper_text)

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
            save_clicked = st.form_submit_button("Save template")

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
            use_container_width=True,
            key=f"{key_prefix}_delete_button",
        ):
            updated_templates = dict(templates)
            updated_templates.pop(existing_name, None)
            save_function(updated_templates)
            st.session_state.status_message = f"Deleted template: {existing_name}"
            st.session_state.status_level = "success"
            st.rerun()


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

    client = OpenAI(api_key=api_key)
    progress = st.progress(0.0, text="Preparing generation...")
    variations: list[dict[str, Any]] = []

    for index, path_set in enumerate(path_sets, start=1):
        progress_text = f"Generating output {index} of {batch_count}..."
        progress.progress((index - 1) / batch_count, text=progress_text)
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
    )

    metadata_payload = {
        "timestamp": timestamp,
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
    recent_images = load_recent_image_records(output_dir=OUTPUTS_DIR, history_limit=16)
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
    st.subheader("Saved files")
    st.text_input(
        "Generation folder",
        value=latest_run["generation_folder_path"],
        disabled=True,
    )
    st.text_input(
        "Metadata file",
        value=latest_run["metadata_path"],
        disabled=True,
    )
    st.markdown("**Files in this folder**")
    st.code("\n".join(latest_run["contained_files"]), language="text")

    for variation in latest_run["variations"]:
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
    st.markdown("**Output validation**")
    columns = st.columns(3)
    columns[0].metric("Width", f"{validation['width_px']} px")
    columns[1].metric("Height", f"{validation['height_px']} px")
    columns[2].metric("DPI", f"{validation['dpi_x']:.0f} / {validation['dpi_y']:.0f}")

    columns = st.columns(3)
    columns[0].metric("Format", validation["image_format"])
    columns[1].metric("Color Mode", validation["mode"])
    columns[2].metric("Compression", validation["compression"])

    st.caption(
        "Photoshop size check: "
        f"{validation['width_inches']:.2f} x {validation['height_inches']:.2f} inches at "
        f"{validation['dpi_x']:.0f} DPI."
    )

    if validation["is_valid"]:
        st.success(
            "Validated: 1425 x 1875 px, 300 DPI, TIFF, RGB, TIFF LZW compression."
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

    st.markdown("**Manual crop control**")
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
        st.image(preview_overlay, use_container_width=True)

    with preview_columns[1]:
        st.markdown("**Final crop/export preview**")
        st.image(crop_preview, use_container_width=True)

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
    st.subheader("Generation results")
    render_output_summary(latest_run)

    tabs = st.tabs(
        [f"Version {variation['version']}" for variation in latest_run["variations"]]
    )
    for index, (tab, variation) in enumerate(zip(tabs, latest_run["variations"])):
        with tab:
            render_crop_editor(index, variation)
            render_validation_panel(variation["validation"])

    with st.expander("Prompt metadata for this run", expanded=False):
        st.json(latest_run["metadata"])


def render_recent_generation_gallery() -> None:
    recent_history = load_recent_generation_history(limit=6)
    st.subheader("Recent generations")

    if not recent_history:
        st.info("No saved generation metadata yet.")
        return

    for entry in recent_history:
        preview_candidates = entry.get("output_paths", []) + entry.get("source_image_paths", [])
        preview_path = next((path for path in preview_candidates if Path(path).exists()), None)
        summary = summarize_text(
            entry.get("display_prompt_summary") or entry.get("original_user_prompt", "")
        )
        columns = st.columns([1, 2])
        with columns[0]:
            if preview_path:
                st.image(load_preview_image(preview_path), use_container_width=True)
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
    st.subheader("Recent generation history")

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
                "Prompt summary: "
                + (
                    entry.get("display_prompt_summary")
                    or entry.get("original_user_prompt", "")
                )
            )
            st.write(
                "Style preset: "
                f"{entry.get('selected_style_preset', '')}"
                f" [{entry.get('selected_style_category', 'Unknown category')}]"
            )
            st.write(
                "Design template: "
                f"{entry.get('selected_template_name') or NO_TEMPLATE_LABEL}"
            )
            st.write(
                "Custom style template: "
                f"{entry.get('selected_custom_style_template') or NO_CUSTOM_STYLE_TEMPLATE_LABEL}"
            )
            st.write(f"Generation folder: {entry.get('generation_folder_path', '')}")
            st.write(f"Metadata file: {entry.get('metadata_path', '')}")
            st.write("Outputs: " + ", ".join(entry.get("output_filenames", [])))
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
            use_container_width=True,
        )
    with preview_columns[1]:
        st.markdown(f"**{selected_item['generation_folder_name']}**")
        st.write(f"Kind: {selected_item['image_kind']}")
        st.write(f"Timestamp: {selected_item['timestamp']}")
        st.write(f"Prompt summary: {selected_item['prompt_summary']}")
        style_label = selected_item.get("selected_style_preset", "")
        category_label = selected_item.get("selected_style_category", "")
        if style_label:
            st.write(f"Style: {style_label} [{category_label}]")

    return selected_item


def main() -> None:
    st.set_page_config(page_title=APP_TITLE, layout="wide")
    ensure_storage()
    initialize_session_state()

    custom_design_templates = load_custom_templates()
    custom_style_templates = load_custom_style_templates()
    design_template_options = build_design_template_options(custom_design_templates)
    custom_style_template_options = build_custom_style_template_options(
        custom_style_templates
    )
    recent_image_lookup = get_recent_image_lookup()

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

    st.title(APP_TITLE)
    st.caption(
        "Generate new postcard art, build variations from recent images, edit existing "
        "designs, and fine-tune the crop before final TIFF signoff."
    )

    api_key = os.getenv("OPENAI_API_KEY", "").strip()
    if not api_key:
        st.warning(
            "OPENAI_API_KEY is not set. Add it to your environment or local .env file "
            "before generating artwork."
        )

    st.selectbox(
        "Generation Mode",
        options=GENERATION_MODE_OPTIONS,
        key="generation_mode",
    )

    control_column, history_column = st.columns([2, 1])

    with control_column:
        st.subheader("Create artwork")

        selected_design_template = design_template_options[st.session_state.template_selection]
        selected_custom_style_template = custom_style_template_options[
            st.session_state.style_template_selection
        ]
        selected_style = get_style_preset_details(st.session_state.style_preset)

        if st.session_state.generation_mode == "New":
            st.selectbox(
                "Prompt preset",
                options=get_prompt_preset_names(),
                key="prompt_preset",
                on_change=sync_prompt_with_preset,
            )
            st.text_area(
                "Design prompt",
                key="design_prompt",
                height=140,
                placeholder="Describe the postcard artwork you want to create.",
            )
            st.text_input(
                "Project name / filename base",
                key="project_name",
                placeholder="Optional. Leave blank to auto-name from the prompt.",
            )

            effective_base = sanitize_filename_base(
                get_effective_new_base_name(
                    st.session_state.project_name,
                    st.session_state.design_prompt,
                )
            )
            st.caption(f"Filename base preview: `{effective_base}`")

            template_column, style_column = st.columns([1, 1])
            with template_column:
                st.selectbox(
                    "Design template",
                    options=list(design_template_options.keys()),
                    key="template_selection",
                )
                selected_design_template = design_template_options[
                    st.session_state.template_selection
                ]
                if selected_design_template["text"]:
                    st.caption(selected_design_template["text"])
                else:
                    st.caption("No extra design template instructions will be added.")

            with style_column:
                st.selectbox(
                    "Style category",
                    options=style_categories,
                    key="style_category",
                    on_change=sync_style_with_category,
                )
                st.selectbox(
                    "Style preset",
                    options=get_style_names_for_category(st.session_state.style_category),
                    key="style_preset",
                )
                selected_style = get_style_preset_details(st.session_state.style_preset)
                st.markdown(f"**{selected_style['name']}**")
                st.caption(
                    f"{selected_style['category']}: {selected_style['description']}"
                )

            batch_column, style_template_column = st.columns([1, 1])
            with batch_column:
                st.checkbox(
                    "Batch generation mode",
                    key="batch_mode",
                    help="Generate multiple source image variations in one run.",
                )
                if st.session_state.batch_mode:
                    st.selectbox(
                        "Number of variations",
                        options=BATCH_OPTIONS,
                        key="batch_count",
                    )
                    batch_count = int(st.session_state.batch_count)
                else:
                    batch_count = 1
                    st.caption("Single generation mode will create 1 version.")

            with style_template_column:
                st.selectbox(
                    "Custom style template",
                    options=list(custom_style_template_options.keys()),
                    key="style_template_selection",
                )
                selected_custom_style_template = custom_style_template_options[
                    st.session_state.style_template_selection
                ]
                if selected_custom_style_template["text"]:
                    st.caption(selected_custom_style_template["text"])
                else:
                    st.caption("No extra custom style refinement will be added.")

            prompt_error = ""
            composed_prompt = ""
            try:
                composed_prompt = build_generation_prompt(
                    st.session_state.design_prompt,
                    st.session_state.style_preset,
                    design_template_name=selected_design_template["name"] or None,
                    design_template_text=selected_design_template["text"] or None,
                    custom_style_template_name=selected_custom_style_template["name"] or None,
                    custom_style_template_text=selected_custom_style_template["text"] or None,
                )
            except ValueError as exc:
                prompt_error = str(exc)

            with st.expander("Final composed prompt", expanded=False):
                if prompt_error:
                    st.info(prompt_error)
                else:
                    st.code(composed_prompt, language="text")

            if st.button("Generate postcard artwork", type="primary", use_container_width=True):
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

                    def new_source_builder(client: OpenAI, path_set: Any, index: int) -> None:
                        _ = index
                        generate_source_image(client, composed_prompt, path_set.source_path)

                    execute_generation_run(
                        api_key=api_key,
                        batch_count=batch_to_run,
                        base_name_input=base_name_input,
                        source_builder=new_source_builder,
                        metadata_context={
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
                        },
                    )
                except Exception as exc:
                    st.session_state.status_message = f"Generation failed: {exc}"
                    st.session_state.status_level = "error"

        elif st.session_state.generation_mode == "Create Variations":
            selected_recent_image = render_recent_image_selector(
                recent_image_lookup,
                title="Recent image selector",
            )
            st.text_input(
                "Project name / filename base",
                key="project_name",
                placeholder="Optional. Leave blank to keep the base project naming.",
            )
            effective_base = sanitize_filename_base(
                get_effective_existing_base_name(
                    st.session_state.project_name,
                    selected_recent_image,
                )
            )
            st.caption(f"Related output folder base: `{effective_base}`")
            st.text_area(
                "Variation instructions",
                key="variation_instructions",
                height=120,
                placeholder="Describe what should change while staying related to the original image.",
            )
            st.selectbox(
                "Change strength",
                options=VARIATION_STRENGTH_LABELS,
                key="variation_strength",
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

            with st.expander("Variation prompt preview", expanded=False):
                if prompt_error:
                    st.info(prompt_error)
                elif variation_prompt:
                    st.code(variation_prompt, language="text")

            if st.button("Generate variation", type="primary", use_container_width=True):
                try:
                    if not api_key:
                        raise RuntimeError(
                            "OPENAI_API_KEY is missing. Add it to your environment and try again."
                        )
                    if not selected_recent_image:
                        raise RuntimeError("Please choose a recent image to build from.")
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
                "Project name / filename base",
                key="project_name",
                placeholder="Optional. Leave blank to keep the base project naming.",
            )
            effective_base = sanitize_filename_base(
                get_effective_existing_base_name(
                    st.session_state.project_name,
                    selected_recent_image,
                )
            )
            st.caption(f"Related output folder base: `{effective_base}`")
            st.text_area(
                "Edit instructions",
                key="edit_instructions",
                height=140,
                placeholder="Describe exactly what should change while preserving the existing image.",
            )
            with st.container(border=True):
                st.markdown("**Edit Area Selection (coming next)**")
                st.caption(
                    "This section is prepared for future area-based editing. For now, the "
                    "edit applies to the whole selected image while preserving as much of "
                    "the original as possible."
                )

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

            with st.expander("Edit prompt preview", expanded=False):
                if prompt_error:
                    st.info(prompt_error)
                elif edit_prompt:
                    st.code(edit_prompt, language="text")

            if st.button("Apply edit", type="primary", use_container_width=True):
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
                        },
                    )
                except Exception as exc:
                    st.session_state.status_message = f"Edit failed: {exc}"
                    st.session_state.status_level = "error"

        render_status_message()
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

    with history_column:
        st.subheader("Production spec")
        st.write(f"Final size: {TARGET_WIDTH_PX} x {TARGET_HEIGHT_PX} px")
        st.write(
            f"Photoshop size: {TARGET_WIDTH_INCHES:.2f} x {TARGET_HEIGHT_INCHES:.2f} inches"
        )
        st.write(f"Resolution: {TARGET_DPI} DPI")
        st.write("Mode: RGB")
        st.write("Format: TIFF")
        st.write("Compression: TIFF LZW")
        render_recent_generation_gallery()
        render_recent_history()

    latest_run = st.session_state.latest_run
    if latest_run:
        st.divider()
        render_latest_run(latest_run)


if __name__ == "__main__":
    main()
