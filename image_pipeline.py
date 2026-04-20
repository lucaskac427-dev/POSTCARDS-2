from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from PIL import Image, ImageChops, ImageDraw

TARGET_WIDTH_PX = 1410
TARGET_HEIGHT_PX = 1875
TARGET_RATIO = TARGET_WIDTH_PX / TARGET_HEIGHT_PX
TARGET_DPI = 300
TARGET_WIDTH_INCHES = TARGET_WIDTH_PX / TARGET_DPI
TARGET_HEIGHT_INCHES = TARGET_HEIGHT_PX / TARGET_DPI

TIFF_COMPRESSION_TAG = 259
TIFF_COMPRESSION_LZW = 5
MIN_ZOOM_FACTOR = 1.0
MAX_ZOOM_FACTOR = 1.35

# Legacy: max sticker box minor side @ 300 DPI (3.75 in). Kept for docs / future caps.
STICKER_MAX_DIE_PX = int(min(3.75, 4.75) * 300)


def apply_sticker_die_cut_mask(
    rgba: Image.Image,
    sticker_shape: str | None,
) -> Image.Image:
    """Clip sticker artwork to one circle or one rounded square matching the artboard shape.

    Uses the largest circle (or square) that fits inside the output canvas so the die aligns
    with the 4×5 artboard geometry — same aspect as the preview.
    """
    w, h = rgba.size
    shape = (sticker_shape or "Circle").strip().lower()
    mask = Image.new("L", (w, h), 0)
    draw = ImageDraw.Draw(mask)
    # Inscribed circle/square on this canvas (e.g. 1200×1500 → diameter/side 1200, centered).
    d = min(w, h)
    x0 = (w - d) // 2
    y0 = (h - d) // 2
    x1 = x0 + d
    y1 = y0 + d

    if shape == "square":
        radius = max(10, int(d * 0.06))
        draw.rounded_rectangle((x0, y0, x1, y1), radius=radius, fill=255)
    else:
        draw.ellipse((x0, y0, x1, y1), fill=255)

    r, g, b, a = rgba.split()
    a_out = ImageChops.multiply(a, mask)
    return Image.merge("RGBA", (r, g, b, a_out))


@dataclass(frozen=True)
class ProcessedArtworkResult:
    output_path: Path
    source_size: tuple[int, int]
    cropped_size: tuple[int, int]
    final_size: tuple[int, int]
    crop_box: tuple[int, int, int, int]


@dataclass(frozen=True)
class OutputValidation:
    output_path: Path
    width_px: int
    height_px: int
    dpi_x: float
    dpi_y: float
    image_format: str
    mode: str
    compression: str
    width_inches: float
    height_inches: float
    expected_width_px: int
    expected_height_px: int
    expected_dpi: int
    is_valid: bool


def compute_crop_box(
    image_size: tuple[int, int],
    target_width_px: int = TARGET_WIDTH_PX,
    target_height_px: int = TARGET_HEIGHT_PX,
) -> tuple[int, int, int, int]:
    source_width, source_height = image_size
    source_ratio = source_width / source_height
    target_ratio = target_width_px / float(target_height_px)

    if source_ratio > target_ratio:
        crop_width = int(round(source_height * target_ratio))
        left = (source_width - crop_width) // 2
        return (left, 0, left + crop_width, source_height)

    if source_ratio < target_ratio:
        crop_height = int(round(source_width / target_ratio))
        top = (source_height - crop_height) // 2
        return (0, top, source_width, top + crop_height)

    return (0, 0, source_width, source_height)


def compute_adjusted_crop_box(
    image_size: tuple[int, int],
    horizontal_offset_pct: float = 0.0,
    vertical_offset_pct: float = 0.0,
    zoom_factor: float = 1.0,
    target_width_px: int = TARGET_WIDTH_PX,
    target_height_px: int = TARGET_HEIGHT_PX,
) -> tuple[int, int, int, int]:
    source_width, source_height = image_size
    target_ratio = target_width_px / float(target_height_px)
    auto_crop_box = compute_crop_box(image_size, target_width_px, target_height_px)
    auto_crop_width = auto_crop_box[2] - auto_crop_box[0]
    auto_crop_height = auto_crop_box[3] - auto_crop_box[1]

    normalized_zoom = max(MIN_ZOOM_FACTOR, min(float(zoom_factor), MAX_ZOOM_FACTOR))
    crop_width = max(1, int(round(auto_crop_width / normalized_zoom)))
    crop_height = max(1, int(round(auto_crop_height / normalized_zoom)))

    crop_width = min(crop_width, source_width)
    crop_height = min(crop_height, source_height)

    if abs((crop_width / crop_height) - target_ratio) > 1e-6:
        crop_height = min(source_height, max(1, int(round(crop_width / target_ratio))))
        crop_width = min(source_width, max(1, int(round(crop_height * target_ratio))))

    max_left = max(0, source_width - crop_width)
    max_top = max(0, source_height - crop_height)
    horizontal_normalized = _normalize_percentage(horizontal_offset_pct)
    vertical_normalized = _normalize_percentage(vertical_offset_pct)

    left = int(round(max_left * horizontal_normalized))
    top = int(round(max_top * vertical_normalized))
    return (left, top, left + crop_width, top + crop_height)


def process_postcard_image(
    source_image_path: str | Path,
    output_image_path: str | Path,
    crop_box: tuple[int, int, int, int] | None = None,
    target_width_px: int = TARGET_WIDTH_PX,
    target_height_px: int = TARGET_HEIGHT_PX,
) -> ProcessedArtworkResult:
    source_path = Path(source_image_path)
    output_path = Path(output_image_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)

    with Image.open(source_path) as source_image:
        working_image = source_image.convert("RGB")

    resolved_crop_box = _resolve_crop_box(
        working_image.size, crop_box, target_width_px, target_height_px
    )
    cropped_image = working_image.crop(resolved_crop_box)
    resized_image = cropped_image.resize(
        (target_width_px, target_height_px),
        Image.Resampling.LANCZOS,
    )
    resized_image.save(
        output_path,
        format="TIFF",
        dpi=(TARGET_DPI, TARGET_DPI),
        compression="tiff_lzw",
    )

    return ProcessedArtworkResult(
        output_path=output_path,
        source_size=working_image.size,
        cropped_size=cropped_image.size,
        final_size=resized_image.size,
        crop_box=resolved_crop_box,
    )


def process_sticker_image(
    source_image_path: str | Path,
    output_image_path: str | Path,
    crop_box: tuple[int, int, int, int] | None = None,
    target_width_px: int = TARGET_WIDTH_PX,
    target_height_px: int = TARGET_HEIGHT_PX,
    sticker_shape: str | None = None,
) -> ProcessedArtworkResult:
    """Process a sticker source image to a 300-DPI PNG preserving transparency."""
    source_path = Path(source_image_path)
    output_path = Path(output_image_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)

    with Image.open(source_path) as source_image:
        working_image = source_image.convert("RGBA")

    resolved_crop_box = _resolve_crop_box(
        working_image.size, crop_box, target_width_px, target_height_px
    )
    cropped_image = working_image.crop(resolved_crop_box)
    resized_image = cropped_image.resize(
        (target_width_px, target_height_px),
        Image.Resampling.LANCZOS,
    )
    resized_image = apply_sticker_die_cut_mask(resized_image, sticker_shape)
    resized_image.save(
        output_path,
        format="PNG",
        dpi=(TARGET_DPI, TARGET_DPI),
        optimize=True,
    )

    return ProcessedArtworkResult(
        output_path=output_path,
        source_size=working_image.size,
        cropped_size=cropped_image.size,
        final_size=resized_image.size,
        crop_box=resolved_crop_box,
    )


def create_crop_overlay_preview(
    source_image_path: str | Path,
    crop_box: tuple[int, int, int, int] | None = None,
    target_width_px: int = TARGET_WIDTH_PX,
    target_height_px: int = TARGET_HEIGHT_PX,
) -> Image.Image:
    with Image.open(source_image_path) as source_image:
        preview_image = source_image.convert("RGBA")

    left, top, right, bottom = crop_box or compute_crop_box(
        preview_image.size, target_width_px, target_height_px
    )
    overlay = Image.new("RGBA", preview_image.size, (0, 0, 0, 0))
    draw = ImageDraw.Draw(overlay)
    shade = (12, 36, 68, 110)
    border = (255, 220, 64, 255)
    border_width = max(4, preview_image.width // 220)

    draw.rectangle((0, 0, preview_image.width, top), fill=shade)
    draw.rectangle((0, bottom, preview_image.width, preview_image.height), fill=shade)
    draw.rectangle((0, top, left, bottom), fill=shade)
    draw.rectangle((right, top, preview_image.width, bottom), fill=shade)
    draw.rectangle((left, top, right - 1, bottom - 1), outline=border, width=border_width)

    return Image.alpha_composite(preview_image, overlay)


def create_processed_preview(
    source_image_path: str | Path,
    crop_box: tuple[int, int, int, int] | None = None,
    target_width_px: int = TARGET_WIDTH_PX,
    target_height_px: int = TARGET_HEIGHT_PX,
) -> Image.Image:
    with Image.open(source_image_path) as source_image:
        if source_image.mode in ("RGBA", "LA") or (
            source_image.mode == "P" and "transparency" in source_image.info
        ):
            working_image = source_image.convert("RGBA")
        else:
            working_image = source_image.convert("RGB")

    resolved_crop_box = _resolve_crop_box(
        working_image.size, crop_box, target_width_px, target_height_px
    )
    cropped_image = working_image.crop(resolved_crop_box)
    return cropped_image.resize(
        (target_width_px, target_height_px),
        Image.Resampling.LANCZOS,
    )


def validate_output_image(
    output_image_path: str | Path,
    expected_width_px: int = TARGET_WIDTH_PX,
    expected_height_px: int = TARGET_HEIGHT_PX,
    expected_dpi: int = TARGET_DPI,
) -> OutputValidation:
    output_path = Path(output_image_path)

    with Image.open(output_path) as image:
        width_px, height_px = image.size
        dpi_value = image.info.get("dpi", (0, 0))
        dpi_x, dpi_y = _normalize_dpi(dpi_value)
        image_format = image.format or ""
        mode = image.mode
        tiff_tag_v2 = getattr(image, "tag_v2", None)
        compression = _normalize_compression(
            image.info.get("compression"),
            tiff_tag_v2.get(TIFF_COMPRESSION_TAG) if tiff_tag_v2 else None,
        )

    width_inches = width_px / dpi_x if dpi_x else 0.0
    height_inches = height_px / dpi_y if dpi_y else 0.0
    _fmt_upper = image_format.upper()
    if _fmt_upper == "PNG":
        is_valid = (
            width_px == expected_width_px
            and height_px == expected_height_px
            and abs(dpi_x - expected_dpi) < 0.01
            and abs(dpi_y - expected_dpi) < 0.01
            and mode in ("RGBA", "RGB")
        )
    else:
        is_valid = (
            width_px == expected_width_px
            and height_px == expected_height_px
            and abs(dpi_x - expected_dpi) < 0.01
            and abs(dpi_y - expected_dpi) < 0.01
            and _fmt_upper == "TIFF"
            and mode == "RGB"
            and compression == "tiff_lzw"
        )

    return OutputValidation(
        output_path=output_path,
        width_px=width_px,
        height_px=height_px,
        dpi_x=dpi_x,
        dpi_y=dpi_y,
        image_format=image_format,
        mode=mode,
        compression=compression,
        width_inches=width_inches,
        height_inches=height_inches,
        expected_width_px=expected_width_px,
        expected_height_px=expected_height_px,
        expected_dpi=expected_dpi,
        is_valid=is_valid,
    )


def _resolve_crop_box(
    image_size: tuple[int, int],
    crop_box: tuple[int, int, int, int] | None,
    target_width_px: int = TARGET_WIDTH_PX,
    target_height_px: int = TARGET_HEIGHT_PX,
) -> tuple[int, int, int, int]:
    if crop_box is None:
        return compute_crop_box(image_size, target_width_px, target_height_px)

    left, top, right, bottom = crop_box
    source_width, source_height = image_size
    left = max(0, min(int(left), source_width - 1))
    top = max(0, min(int(top), source_height - 1))
    right = max(left + 1, min(int(right), source_width))
    bottom = max(top + 1, min(int(bottom), source_height))
    return (left, top, right, bottom)


def _normalize_percentage(value: float) -> float:
    clamped = max(-100.0, min(float(value), 100.0))
    return (clamped + 100.0) / 200.0


def _normalize_dpi(dpi_value: object) -> tuple[float, float]:
    if isinstance(dpi_value, tuple) and len(dpi_value) >= 2:
        return (float(dpi_value[0]), float(dpi_value[1]))
    if isinstance(dpi_value, (int, float)):
        dpi_number = float(dpi_value)
        return (dpi_number, dpi_number)
    return (0.0, 0.0)


def _normalize_compression(
    info_compression: object,
    tag_compression: object,
) -> str:
    if isinstance(info_compression, str):
        return info_compression.lower()

    if tag_compression == TIFF_COMPRESSION_LZW:
        return "tiff_lzw"

    if isinstance(tag_compression, str):
        return tag_compression.lower()

    return "unknown"


