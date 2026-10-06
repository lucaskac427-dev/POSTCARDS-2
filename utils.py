from __future__ import annotations

import base64
import json
import re
import shutil
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Any

from product_specs import (
    OUTPUTS_VIDEO_SCREEN_PRINT_DIR,
    OUTPUTS_VIDEO_STICKER_DIR,
    OUTPUTS_VIDEO_THREE_D_DIR,
    SCREEN_PRINT_OUTPUTS_DIR,
    STICKER_OUTPUTS_DIR,
    THREE_D_OUTPUTS_DIR,
)

ROOT_DIR = Path(__file__).resolve().parent

# ─── New canonical folder layout ─────────────────────────────────────────
# All new work is written under these three top-level directories.  The
# per-product buckets mirror each other so downloaders/writers can
# consistently route by product type.
DESIGNS_DIR = ROOT_DIR / "Designs"
DESIGNS_POSTCARDS_DIR = DESIGNS_DIR / "Postcards"
DESIGNS_STICKERS_DIR = DESIGNS_DIR / "Stickers"
DESIGNS_SCREEN_PRINTS_DIR = DESIGNS_DIR / "Screen Prints"
DESIGNS_THREE_D_DIR = THREE_D_OUTPUTS_DIR

ANIMATIONS_DIR = ROOT_DIR / "Animations"
ANIMATIONS_POSTCARDS_DIR = ANIMATIONS_DIR / "Postcards"
ANIMATIONS_STICKERS_DIR = ANIMATIONS_DIR / "Stickers"
ANIMATIONS_SCREEN_PRINTS_DIR = ANIMATIONS_DIR / "Screen Prints"
ANIMATIONS_THREE_D_DIR = OUTPUTS_VIDEO_THREE_D_DIR

# Flat archive of every generated animation MP4 (canonical ``*_animation.mp4``
# only — thumbnails, metadata, muxed ``*_with_audio`` clips stay elsewhere).
MP4S_FLAT_ARCHIVE_DIR = ROOT_DIR / "MP4s"

LIVE_PRODUCTS_DIR = ROOT_DIR / "Live Products"
LIVE_POSTCARD_SEA_LIFE_DIR = LIVE_PRODUCTS_DIR / "Postcard Sea Life Line"

AUDIO_DIR = ROOT_DIR / "Audio"

# ─── Legacy locations (read-only — kept so historical work still shows up
# in galleries but nothing new is written here).
LEGACY_OUTPUTS_DIR = ROOT_DIR / "outputs"
LEGACY_OUTPUTS_VIDEO_DIR = ROOT_DIR / "outputs_video"

# ─── Aliases ─────────────────────────────────────────────────────────────
# Historic names still referenced throughout the codebase.  They now point
# at the new canonical locations so existing callers route to the right
# product bucket without any per-call changes.
OUTPUTS_DIR = DESIGNS_POSTCARDS_DIR
OUTPUTS_VIDEO_DIR = ANIMATIONS_POSTCARDS_DIR

# Secondary write locations for workspaces that still exist but aren't
# surfaced in the main nav (consolidated into AR setup).  They live under
# `Designs/` so everything stays tidy inside the new tree.
FINAL_PAIRS_LEGACY_DIR = DESIGNS_DIR / "_final_pairs"
PNG_EXPORTS_DIR = DESIGNS_DIR / "_png_exports"
TRANSPARENT_CACHE_DIR = ANIMATIONS_DIR / "_transparent_cache"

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
    # New canonical buckets
    for _dir in (
        DESIGNS_POSTCARDS_DIR,
        DESIGNS_STICKERS_DIR,
        DESIGNS_SCREEN_PRINTS_DIR,
        DESIGNS_THREE_D_DIR,
        ANIMATIONS_POSTCARDS_DIR,
        ANIMATIONS_STICKERS_DIR,
        ANIMATIONS_SCREEN_PRINTS_DIR,
        ANIMATIONS_THREE_D_DIR,
        LIVE_POSTCARD_SEA_LIFE_DIR,
        AUDIO_DIR,
    ):
        _dir.mkdir(parents=True, exist_ok=True)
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
    final_extension: str = ".tiff",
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
        final_path = generation_dir / f"{sanitized_base}_v{version}{final_extension}"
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
    metadata_path.write_text(
        json.dumps(_make_json_serializable(payload), indent=2),
        encoding="utf-8",
    )
    # Every provider funnels its completion metadata through here, so this is
    # the one place that sees all of them.  ``payload['timestamp']`` is minted
    # at job start by build_video_export_paths, so now-minus-that is true
    # wall-clock duration including queue wait.  Import is local + fully
    # guarded: telemetry must never be able to break a finished render.
    try:
        from generation_timing import record_from_metadata
        record_from_metadata(payload)
    except Exception:
        pass


def load_recent_generation_history(
    output_dir: Path | list[Path] | tuple[Path, ...] = (
        DESIGNS_POSTCARDS_DIR,
        DESIGNS_STICKERS_DIR,
        DESIGNS_SCREEN_PRINTS_DIR,
        LEGACY_OUTPUTS_DIR,
    ),
    limit: int | None = 8,
) -> list[dict[str, Any]]:
    history_items: list[dict[str, Any]] = []
    metadata_paths: list[Path] = []
    for search_dir in _normalize_history_dirs(output_dir):
        if not search_dir.exists():
            continue
        metadata_paths.extend(search_dir.rglob("*_metadata.json"))

    seen_metadata_paths: set[str] = set()
    for metadata_path in sorted(
        metadata_paths,
        key=lambda item: item.stat().st_mtime,
        reverse=True,
    ):
        resolved_metadata_path = str(metadata_path.resolve())
        if resolved_metadata_path in seen_metadata_paths:
            continue
        seen_metadata_paths.add(resolved_metadata_path)
        try:
            payload = json.loads(metadata_path.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            continue

        if not isinstance(payload, dict):
            continue

        payload = _restore_json_special_types(payload)

        payload["metadata_path"] = str(metadata_path.resolve())
        payload.setdefault("generation_folder_name", metadata_path.parent.name)
        payload.setdefault("generation_folder_path", str(metadata_path.parent.resolve()))
        history_items.append(payload)
        if limit is not None and len(history_items) >= limit:
            break

    return history_items


def load_recent_image_records(
    output_dir: Path | list[Path] | tuple[Path, ...] = (
        DESIGNS_POSTCARDS_DIR,
        DESIGNS_STICKERS_DIR,
        DESIGNS_SCREEN_PRINTS_DIR,
        LEGACY_OUTPUTS_DIR,
    ),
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
                        "product_type": entry.get("product_type", "Postcard"),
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


def _normalize_history_dirs(
    output_dir: Path | list[Path] | tuple[Path, ...],
) -> list[Path]:
    if isinstance(output_dir, Path):
        return [output_dir]
    return [Path(item) for item in output_dir]


def _make_json_serializable(value: Any) -> Any:
    if value is None or isinstance(value, (str, int, float, bool)):
        return value

    if isinstance(value, bytes):
        return {
            "__type__": "bytes",
            "base64": base64.b64encode(value).decode("ascii"),
        }

    if isinstance(value, bytearray):
        return {
            "__type__": "bytes",
            "base64": base64.b64encode(bytes(value)).decode("ascii"),
        }

    if isinstance(value, Path):
        return str(value.resolve())

    if isinstance(value, dict):
        return {
            str(key): _make_json_serializable(item_value)
            for key, item_value in value.items()
        }

    if isinstance(value, (list, tuple, set)):
        return [_make_json_serializable(item) for item in value]

    if hasattr(value, "model_dump"):
        try:
            return _make_json_serializable(value.model_dump(exclude_none=True))
        except Exception:
            return str(value)

    if hasattr(value, "tolist"):
        try:
            return _make_json_serializable(value.tolist())
        except Exception:
            return str(value)

    return str(value)


def _restore_json_special_types(value: Any) -> Any:
    if isinstance(value, list):
        return [_restore_json_special_types(item) for item in value]

    if not isinstance(value, dict):
        return value

    if value.get("__type__") == "bytes" and isinstance(value.get("base64"), str):
        try:
            return base64.b64decode(value["base64"])
        except Exception:
            return value["base64"]

    return {
        key: _restore_json_special_types(item_value)
        for key, item_value in value.items()
    }


def mirror_animation_mp4_to_flat_archive(source: Path | str) -> Path | None:
    """Copy a finished ``*_animation.mp4`` into :data:`MP4S_FLAT_ARCHIVE_DIR`.

    Only files whose stem ends with ``_animation`` are mirrored so muxed
    exports, uploads, and cache artefacts are never duplicated here.

    Returns the path written under ``MP4s/``, or ``None`` if nothing was
    copied (missing file, wrong shape, or I/O error).
    """
    src = Path(source)
    try:
        if (
            not src.is_file()
            or src.suffix.lower() != ".mp4"
            or not src.stem.endswith("_animation")
        ):
            return None
    except OSError:
        return None

    MP4S_FLAT_ARCHIVE_DIR.mkdir(parents=True, exist_ok=True)
    dest = MP4S_FLAT_ARCHIVE_DIR / src.name

    try:
        src_resolved = src.resolve()
    except OSError:
        src_resolved = src

    try:
        if dest.exists():
            try:
                if dest.resolve() == src_resolved:
                    return dest
            except OSError:
                pass
            try:
                if dest.stat().st_size == src.stat().st_size:
                    return dest
            except OSError:
                pass
            stem, ext = src.stem, src.suffix
            n = 2
            while True:
                candidate = MP4S_FLAT_ARCHIVE_DIR / f"{stem}__{n}{ext}"
                if not candidate.exists():
                    dest = candidate
                    break
                try:
                    if candidate.stat().st_size == src.stat().st_size:
                        return candidate
                except OSError:
                    pass
                n += 1
        shutil.copy2(src, dest)
        return dest
    except OSError:
        return None
