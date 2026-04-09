from __future__ import annotations

import json
import re
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Any

ROOT_DIR = Path(__file__).resolve().parent
OUTPUTS_DIR = ROOT_DIR / "outputs"
OUTPUTS_2_DIR = ROOT_DIR / "outputs2"
OUTPUTS_VIDEO_DIR = ROOT_DIR / "outputs_video"
PNG_OUTPUTS_DIR = ROOT_DIR / "PNG OUTPUTS"
CUSTOM_TEMPLATES_PATH = ROOT_DIR / "custom_templates.json"


@dataclass(frozen=True)
class GenerationPathSet:
    version: int
    source_path: Path
    final_path: Path


@dataclass(frozen=True)
class StaticDesignPaths:
    file_base: str
    folder_name: str
    generation_dir: Path
    preview_path: Path
    final_path: Path
    metadata_path: Path
    timestamp: str


@dataclass(frozen=True)
class FinalPairPaths:
    file_base: str
    folder_name: str
    generation_dir: Path
    front_tiff_path: Path
    back_tiff_path: Path
    metadata_path: Path
    timestamp: str


def ensure_storage() -> None:
    OUTPUTS_DIR.mkdir(parents=True, exist_ok=True)
    OUTPUTS_2_DIR.mkdir(parents=True, exist_ok=True)
    OUTPUTS_VIDEO_DIR.mkdir(parents=True, exist_ok=True)
    PNG_OUTPUTS_DIR.mkdir(parents=True, exist_ok=True)
    if not CUSTOM_TEMPLATES_PATH.exists():
        save_template_store({}, {})


def load_template_store(path: Path = CUSTOM_TEMPLATES_PATH) -> dict[str, dict[str, str]]:
    empty_store = {"design_templates": {}, "style_templates": {}}
    if not path.exists():
        return empty_store

    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError:
        return empty_store

    if not isinstance(payload, dict):
        return empty_store

    if "design_templates" in payload or "style_templates" in payload:
        design_templates = _load_template_section(payload.get("design_templates"))
        style_templates = _load_template_section(payload.get("style_templates"))
        if not design_templates and "templates" in payload:
            design_templates = _load_template_section(payload.get("templates"))
        return {
            "design_templates": design_templates,
            "style_templates": style_templates,
        }

    if "templates" in payload:
        return {
            "design_templates": _load_template_section(payload.get("templates")),
            "style_templates": {},
        }

    return {
        "design_templates": _load_template_section(payload),
        "style_templates": {},
    }


def save_template_store(
    design_templates: dict[str, str],
    style_templates: dict[str, str],
    path: Path = CUSTOM_TEMPLATES_PATH,
) -> None:
    payload = {
        "design_templates": _serialize_template_section(design_templates),
        "style_templates": _serialize_template_section(style_templates),
    }
    path.write_text(json.dumps(payload, indent=2), encoding="utf-8")


def load_custom_templates(path: Path = CUSTOM_TEMPLATES_PATH) -> dict[str, str]:
    return load_template_store(path)["design_templates"]


def save_custom_templates(
    templates: dict[str, str],
    path: Path = CUSTOM_TEMPLATES_PATH,
) -> None:
    template_store = load_template_store(path)
    save_template_store(templates, template_store["style_templates"], path)


def load_custom_style_templates(path: Path = CUSTOM_TEMPLATES_PATH) -> dict[str, str]:
    return load_template_store(path)["style_templates"]


def save_custom_style_templates(
    templates: dict[str, str],
    path: Path = CUSTOM_TEMPLATES_PATH,
) -> None:
    template_store = load_template_store(path)
    save_template_store(template_store["design_templates"], templates, path)


def sanitize_filename_base(text: str, max_length: int = 80) -> str:
    normalized = text.strip().lower()
    normalized = normalized.replace("&", " and ")
    normalized = re.sub(r"['’]", "", normalized)
    normalized = re.sub(r"[^a-z0-9]+", "_", normalized)
    normalized = re.sub(r"_+", "_", normalized).strip("_")

    if not normalized:
        return "postcard_art"

    return normalized[:max_length].strip("_") or "postcard_art"


def build_generation_paths(
    output_dir: Path,
    base_name: str,
    batch_count: int,
    allow_overwrite: bool = False,
) -> tuple[str, str, Path, list[GenerationPathSet], Path, str]:
    _ = allow_overwrite
    output_dir.mkdir(parents=True, exist_ok=True)
    sanitized_base = sanitize_filename_base(base_name)
    folder_name = _next_generation_folder_name(output_dir, sanitized_base)
    generation_dir = output_dir / folder_name
    generation_dir.mkdir(parents=True, exist_ok=False)
    timestamp = datetime.now().strftime("%Y%m%d-%H%M%S")

    path_sets: list[GenerationPathSet] = []
    for version in range(1, batch_count + 1):
        source_path = generation_dir / f"{sanitized_base}_v{version}_source.png"
        final_path = generation_dir / f"{sanitized_base}_v{version}.tiff"
        path_sets.append(
            GenerationPathSet(
                version=version,
                source_path=source_path,
                final_path=final_path,
            )
        )

    metadata_path = generation_dir / f"{sanitized_base}_metadata.json"
    return sanitized_base, folder_name, generation_dir, path_sets, metadata_path, timestamp


def build_static_design_paths(
    output_dir: Path,
    base_name: str,
    preview_suffix: str = "_preview.png",
    final_suffix: str = ".tiff",
    metadata_suffix: str = "_metadata.json",
) -> StaticDesignPaths:
    output_dir.mkdir(parents=True, exist_ok=True)
    sanitized_base = sanitize_filename_base(base_name)
    folder_name = _next_generation_folder_name(output_dir, sanitized_base)
    generation_dir = output_dir / folder_name
    generation_dir.mkdir(parents=True, exist_ok=False)
    timestamp = datetime.now().strftime("%Y%m%d-%H%M%S")

    return StaticDesignPaths(
        file_base=sanitized_base,
        folder_name=folder_name,
        generation_dir=generation_dir,
        preview_path=generation_dir / f"{sanitized_base}{preview_suffix}",
        final_path=generation_dir / f"{sanitized_base}{final_suffix}",
        metadata_path=generation_dir / f"{sanitized_base}{metadata_suffix}",
        timestamp=timestamp,
    )


def build_final_pair_paths(
    output_dir: Path,
    base_name: str,
) -> FinalPairPaths:
    output_dir.mkdir(parents=True, exist_ok=True)
    sanitized_base = sanitize_filename_base(base_name)
    folder_name = _next_generation_folder_name(output_dir, sanitized_base)
    generation_dir = output_dir / folder_name
    generation_dir.mkdir(parents=True, exist_ok=False)
    timestamp = datetime.now().strftime("%Y%m%d-%H%M%S")

    return FinalPairPaths(
        file_base=sanitized_base,
        folder_name=folder_name,
        generation_dir=generation_dir,
        front_tiff_path=generation_dir / f"{sanitized_base}_front.tiff",
        back_tiff_path=generation_dir / f"{sanitized_base}_back.tiff",
        metadata_path=generation_dir / f"{sanitized_base}_metadata.json",
        timestamp=timestamp,
    )


def next_available_path(path: Path) -> Path:
    if not path.exists():
        return path

    counter = 2
    while True:
        candidate = path.with_name(f"{path.stem}_{counter}{path.suffix}")
        if not candidate.exists():
            return candidate
        counter += 1


def save_generation_metadata(metadata_path: Path, payload: dict[str, Any]) -> None:
    metadata_path.write_text(json.dumps(payload, indent=2), encoding="utf-8")


def load_recent_generation_history(
    output_dir: Path = OUTPUTS_DIR,
    limit: int | None = 8,
) -> list[dict[str, Any]]:
    if not output_dir.exists():
        return []

    history_items: list[dict[str, Any]] = []
    for metadata_path in sorted(
        output_dir.rglob("*_metadata.json"),
        key=lambda item: item.stat().st_mtime,
        reverse=True,
    ):
        try:
            payload = json.loads(metadata_path.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            continue

        if not isinstance(payload, dict):
            continue

        payload["metadata_path"] = str(metadata_path.resolve())
        payload.setdefault("generation_folder_name", metadata_path.parent.name)
        payload.setdefault("generation_folder_path", str(metadata_path.parent.resolve()))
        history_items.append(payload)
        if limit is not None and len(history_items) >= limit:
            break

    return history_items


def load_recent_image_records(
    output_dir: Path = OUTPUTS_DIR,
    history_limit: int | None = 12,
    image_limit: int | None = 24,
    design_surface: str | None = "front_artwork",
) -> list[dict[str, Any]]:
    records: list[dict[str, Any]] = []
    seen_paths: set[str] = set()

    for entry in load_recent_generation_history(output_dir, limit=history_limit):
        if design_surface and entry.get("design_surface", "front_artwork") != design_surface:
            continue
        timestamp = entry.get("timestamp", "Unknown timestamp")
        folder_name = entry.get("generation_folder_name", "unknown_folder")
        file_base = entry.get("file_base") or folder_name
        prompt_summary = summarize_text(
            entry.get("display_prompt_summary") or entry.get("original_user_prompt", "")
        )
        generation_mode = entry.get("generation_mode", "new")

        for image_kind, path_key, filename_key in (
            ("source", "source_image_paths", "source_image_filenames"),
            ("final", "output_paths", "output_filenames"),
        ):
            paths = entry.get(path_key, [])
            filenames = entry.get(filename_key, [])
            if not isinstance(paths, list):
                continue

            for index, raw_path in enumerate(paths):
                if not raw_path or raw_path in seen_paths:
                    continue

                image_path = Path(raw_path)
                if not image_path.exists():
                    continue

                seen_paths.add(raw_path)
                filename = (
                    filenames[index]
                    if isinstance(filenames, list) and index < len(filenames)
                    else image_path.name
                )
                label = (
                    f"{image_kind.title()} | {folder_name} | {timestamp} | "
                    f"{prompt_summary or filename}"
                )
                records.append(
                    {
                        "id": f"{image_kind}:{raw_path}",
                        "label": label,
                        "image_kind": image_kind,
                        "image_path": str(image_path.resolve()),
                        "filename": filename,
                        "generation_folder_name": folder_name,
                        "generation_folder_path": entry.get("generation_folder_path", ""),
                        "timestamp": timestamp,
                        "prompt_summary": prompt_summary,
                        "file_base": file_base,
                        "generation_mode": generation_mode,
                        "metadata_path": entry.get("metadata_path", ""),
                        "original_user_prompt": entry.get("original_user_prompt", ""),
                        "display_prompt_summary": entry.get(
                            "display_prompt_summary",
                            "",
                        ),
                        "selected_style_preset": entry.get("selected_style_preset", ""),
                        "selected_style_category": entry.get(
                            "selected_style_category",
                            "",
                        ),
                        "selected_template_name": entry.get("selected_template_name", ""),
                        "selected_custom_style_template": entry.get(
                            "selected_custom_style_template",
                            "",
                        ),
                    }
                )
                if image_limit is not None and len(records) >= image_limit:
                    return records

    return records


def summarize_text(text: str, max_length: int = 70) -> str:
    cleaned = " ".join(text.strip().split())
    if len(cleaned) <= max_length:
        return cleaned
    return cleaned[: max_length - 3].rstrip() + "..."


def _load_template_section(raw_section: object) -> dict[str, str]:
    templates: dict[str, str] = {}

    if isinstance(raw_section, list):
        for item in raw_section:
            if not isinstance(item, dict):
                continue
            name = str(item.get("name", "")).strip()
            text = str(item.get("text", "")).strip()
            if name and text:
                templates[name] = text
        return templates

    if isinstance(raw_section, dict):
        for name, text in raw_section.items():
            if isinstance(name, str) and isinstance(text, str):
                cleaned_name = name.strip()
                cleaned_text = text.strip()
                if cleaned_name and cleaned_text:
                    templates[cleaned_name] = cleaned_text
        return templates

    return templates


def _serialize_template_section(templates: dict[str, str]) -> list[dict[str, str]]:
    return [
        {
            "name": name,
            "text": text,
            "updated_at": datetime.now().isoformat(timespec="seconds"),
        }
        for name, text in sorted(templates.items(), key=lambda item: item[0].lower())
    ]


def _next_generation_folder_name(output_dir: Path, base_name: str) -> str:
    base_dir = output_dir / base_name
    if not base_dir.exists():
        return base_name

    pattern = re.compile(rf"^{re.escape(base_name)}_v(?P<version>\d+)$")
    highest_version = 1
    for item in output_dir.iterdir():
        if not item.is_dir():
            continue

        match = pattern.match(item.name)
        if match:
            highest_version = max(highest_version, int(match.group("version")))

    return f"{base_name}_v{highest_version + 1}"
