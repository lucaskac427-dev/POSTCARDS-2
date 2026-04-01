from __future__ import annotations

import base64
import json
import os
import re
from datetime import datetime
from pathlib import Path
from typing import Any

import streamlit as st
from dotenv import load_dotenv
from openai import OpenAI
from PIL import Image

from image_pipeline import (
    TARGET_DPI,
    TARGET_HEIGHT_INCHES,
    TARGET_HEIGHT_PX,
    TARGET_WIDTH_INCHES,
    TARGET_WIDTH_PX,
    process_postcard_image,
)
from prompts import (
    DEFAULT_PROMPT_PRESET,
    DEFAULT_STYLE_PRESET,
    PROMPT_PRESETS,
    STYLE_PRESETS,
    build_generation_prompt,
    get_prompt_preset_names,
    get_style_preset_names,
)

APP_TITLE = "postcard-tool"
OPENAI_IMAGE_MODEL = "gpt-image-1.5"
SOURCE_IMAGE_SIZE = "1024x1536"
OUTPUTS_DIR = Path(__file__).resolve().parent / "outputs"

load_dotenv()


def ensure_outputs_dir() -> None:
    OUTPUTS_DIR.mkdir(parents=True, exist_ok=True)


def initialize_session_state() -> None:
    if "prompt_preset" not in st.session_state:
        st.session_state.prompt_preset = DEFAULT_PROMPT_PRESET

    if "design_prompt" not in st.session_state:
        st.session_state.design_prompt = PROMPT_PRESETS[DEFAULT_PROMPT_PRESET]

    if "style_preset" not in st.session_state:
        st.session_state.style_preset = DEFAULT_STYLE_PRESET

    if "status_message" not in st.session_state:
        st.session_state.status_message = ""

    if "output_path" not in st.session_state:
        st.session_state.output_path = ""

    if "source_image_path" not in st.session_state:
        st.session_state.source_image_path = ""

    if "final_image_path" not in st.session_state:
        st.session_state.final_image_path = ""


def sync_prompt_with_preset() -> None:
    selected_preset = st.session_state.prompt_preset
    st.session_state.design_prompt = PROMPT_PRESETS[selected_preset]


def slugify(text: str, max_length: int = 60) -> str:
    slug = re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")
    if not slug:
        return "postcard-art"
    return slug[:max_length].strip("-") or "postcard-art"


def build_output_paths(design_prompt: str) -> tuple[Path, Path]:
    timestamp = datetime.now().strftime("%Y%m%d-%H%M%S-%f")
    prompt_slug = slugify(design_prompt)
    base_name = f"{timestamp}-{prompt_slug}"
    source_path = OUTPUTS_DIR / f"{base_name}-source.png"
    final_path = OUTPUTS_DIR / f"{base_name}-postcard.tiff"
    return source_path, final_path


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


def generate_source_image(
    client: OpenAI,
    full_prompt: str,
    source_image_path: Path,
) -> None:
    result = client.images.generate(
        model=OPENAI_IMAGE_MODEL,
        prompt=full_prompt,
        size=SOURCE_IMAGE_SIZE,
        output_format="png",
        quality="high",
    )
    source_image_path.write_bytes(extract_image_bytes(result))


def load_preview_image(image_path: str | Path) -> Image.Image:
    with Image.open(image_path) as image:
        return image.convert("RGB").copy()


def render_previews(source_image_path: Path, final_image_path: Path) -> None:
    source_preview = load_preview_image(source_image_path)
    final_preview = load_preview_image(final_image_path)

    source_column, final_column = st.columns(2)

    with source_column:
        st.subheader("Generated source image")
        st.image(
            source_preview,
            caption="OpenAI source PNG at 1024 x 1536",
            use_container_width=True,
        )

    with final_column:
        st.subheader("Final processed postcard artwork")
        st.image(
            final_preview,
            caption=(
                f"TIFF at {TARGET_WIDTH_PX} x {TARGET_HEIGHT_PX} px, "
                f"{TARGET_WIDTH_INCHES:.2f} x {TARGET_HEIGHT_INCHES:.2f} inches, "
                f"{TARGET_DPI} DPI"
            ),
            use_container_width=True,
        )


def main() -> None:
    st.set_page_config(page_title=APP_TITLE, layout="wide")
    ensure_outputs_dir()
    initialize_session_state()

    st.title(APP_TITLE)
    st.caption(
        "Generate postcard artwork with OpenAI, then crop, resize, and export a "
        "full-bleed TIFF locally for Photoshop."
    )

    api_key = os.getenv("OPENAI_API_KEY", "").strip()
    if not api_key:
        st.warning(
            "OPENAI_API_KEY is not set. Add it to your environment or a local .env "
            "file before generating artwork."
        )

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
    st.selectbox(
        "Style preset",
        options=get_style_preset_names(),
        key="style_preset",
    )
    st.caption(STYLE_PRESETS[st.session_state.style_preset])

    if st.button("Generate postcard artwork", type="primary", use_container_width=True):
        try:
            if not api_key:
                raise RuntimeError(
                    "OPENAI_API_KEY is missing. Add it to your environment and try again."
                )

            full_prompt = build_generation_prompt(
                st.session_state.design_prompt,
                st.session_state.style_preset,
            )
            source_image_path, final_image_path = build_output_paths(
                st.session_state.design_prompt
            )

            with st.spinner("Generating artwork and exporting TIFF..."):
                client = OpenAI(api_key=api_key)
                generate_source_image(client, full_prompt, source_image_path)
                process_postcard_image(source_image_path, final_image_path)

            st.session_state.source_image_path = str(source_image_path.resolve())
            st.session_state.final_image_path = str(final_image_path.resolve())
            st.session_state.output_path = str(final_image_path.resolve())
            st.session_state.status_message = "Saved postcard TIFF successfully."
        except Exception as exc:
            st.session_state.status_message = ""
            st.error(f"Generation failed: {exc}")

    if st.session_state.status_message:
        st.success(st.session_state.status_message)

    st.text_input(
        "Output path",
        value=st.session_state.output_path,
        disabled=True,
    )

    if st.session_state.source_image_path and st.session_state.final_image_path:
        render_previews(
            Path(st.session_state.source_image_path),
            Path(st.session_state.final_image_path),
        )


if __name__ == "__main__":
    main()
