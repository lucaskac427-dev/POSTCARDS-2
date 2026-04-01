from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from PIL import Image

TARGET_WIDTH_PX = 1425
TARGET_HEIGHT_PX = 1875
TARGET_RATIO = TARGET_WIDTH_PX / TARGET_HEIGHT_PX
TARGET_DPI = 300
TARGET_WIDTH_INCHES = TARGET_WIDTH_PX / TARGET_DPI
TARGET_HEIGHT_INCHES = TARGET_HEIGHT_PX / TARGET_DPI


@dataclass(frozen=True)
class ProcessedArtworkResult:
    output_path: Path
    source_size: tuple[int, int]
    cropped_size: tuple[int, int]
    final_size: tuple[int, int]


def process_postcard_image(
    source_image_path: str | Path,
    output_image_path: str | Path,
) -> ProcessedArtworkResult:
    source_path = Path(source_image_path)
    output_path = Path(output_image_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)

    with Image.open(source_path) as source_image:
        working_image = source_image.convert("RGB")

    source_width, source_height = working_image.size
    source_ratio = source_width / source_height

    if source_ratio > TARGET_RATIO:
        crop_width = int(round(source_height * TARGET_RATIO))
        left = (source_width - crop_width) // 2
        crop_box = (left, 0, left + crop_width, source_height)
    elif source_ratio < TARGET_RATIO:
        crop_height = int(round(source_width / TARGET_RATIO))
        top = (source_height - crop_height) // 2
        crop_box = (0, top, source_width, top + crop_height)
    else:
        crop_box = (0, 0, source_width, source_height)

    cropped_image = working_image.crop(crop_box)
    resized_image = cropped_image.resize(
        (TARGET_WIDTH_PX, TARGET_HEIGHT_PX),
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
    )
