from __future__ import annotations

import math
import re
import subprocess
import sys
import tempfile
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

from PIL import Image

DEFAULT_BORDER_COLORS = ("#f6d96a", "#f0b657", "#5bbf69")
SUPPORTED_RASTER_EXTENSIONS = {".png", ".jpg", ".jpeg", ".webp", ".bmp", ".tif", ".tiff"}
SUPPORTED_DOCUMENT_EXTENSIONS = {".ai", ".pdf"}
SUPPORTED_POSTCARD_EXTENSIONS = SUPPORTED_RASTER_EXTENSIONS | SUPPORTED_DOCUMENT_EXTENSIONS
POSTCARD_FOLDER_CANDIDATES = (
    "Final Postcard Designs",
    "finalpostcarddesigns",
    "final_postcard_designs",
    "FinalPostcardDesigns",
)
POSTCARD_FILE_PATTERN = re.compile(r"^(P(?P<number>\d+))(?:\((?P<title>[^)]*)\))?$", re.IGNORECASE)


@dataclass(frozen=True)
class FinalPostcardDesign:
    postcard_code: str
    serial_number: int
    serial_code: str
    title: str
    label: str
    source_path: str
    folder_path: str = ""
    ai_source_path: str = ""


def resolve_final_postcard_designs_dir(root_dir: Path | None = None) -> Path | None:
    base_dir = (root_dir or Path(__file__).resolve().parent).resolve()
    for candidate in POSTCARD_FOLDER_CANDIDATES:
        folder_path = base_dir / candidate
        if folder_path.exists() and folder_path.is_dir():
            return folder_path

    target_name = _normalize_name("Final Postcard Designs")
    for child in base_dir.iterdir():
        if child.is_dir() and _normalize_name(child.name) == target_name:
            return child

    return None


def list_final_postcard_designs(root_dir: Path | None = None) -> tuple[Path | None, list[FinalPostcardDesign]]:
    design_dir = resolve_final_postcard_designs_dir(root_dir)
    if not design_dir:
        return None, []

    design_records: dict[int, dict[str, object]] = {}
    for candidate in sorted(design_dir.iterdir(), key=lambda item: item.name.lower()):
        if candidate.name.startswith(("~", ".")):
            continue
        if candidate.is_dir():
            directory_match = POSTCARD_FILE_PATTERN.match(candidate.name)
            if not directory_match:
                continue
            serial_number = int(directory_match.group("number"))
            record = design_records.setdefault(
                serial_number,
                _build_empty_design_record(serial_number),
            )
            record["folder_path"] = str(candidate.resolve())
            for nested in sorted(candidate.iterdir(), key=lambda item: item.name.lower()):
                if not nested.is_file() or nested.name.startswith(("~", ".")):
                    continue
                if nested.suffix.lower() not in SUPPORTED_POSTCARD_EXTENSIONS:
                    continue
                _add_design_asset(record, nested)
            continue

        if not candidate.is_file():
            continue
        if candidate.suffix.lower() not in SUPPORTED_POSTCARD_EXTENSIONS:
            continue

        match = POSTCARD_FILE_PATTERN.match(candidate.stem)
        if not match:
            continue

        serial_number = int(match.group("number"))
        record = design_records.setdefault(
            serial_number,
            _build_empty_design_record(serial_number),
        )
        _add_design_asset(record, candidate)

    designs: list[FinalPostcardDesign] = []
    for serial_number in sorted(design_records.keys()):
        record = design_records[serial_number]
        title = str(record["title"]).strip()
        postcard_code = f"P{serial_number}"
        label = postcard_code if not title else f"{postcard_code} | {title}"

        folder_assets = list(record["folder_assets"])  # type: ignore[arg-type]
        root_assets = list(record["root_assets"])  # type: ignore[arg-type]
        preferred_raster = _pick_preferred_asset(folder_assets, raster_only=True) or _pick_preferred_asset(
            root_assets,
            raster_only=True,
        )
        preferred_document = _pick_preferred_asset(folder_assets) or _pick_preferred_asset(root_assets)
        preferred_source = preferred_raster or preferred_document
        if not preferred_source:
            continue

        ai_source = _pick_preferred_document_asset(folder_assets) or _pick_preferred_document_asset(root_assets)
        designs.append(
            FinalPostcardDesign(
                postcard_code=postcard_code,
                serial_number=serial_number,
                serial_code=f"PC{serial_number:03d}",
                title=title,
                label=label,
                source_path=str(preferred_source.resolve()),
                folder_path=str(record["folder_path"]),
                ai_source_path=str(ai_source.resolve()) if ai_source else "",
            )
        )

    designs.sort(key=lambda item: item.serial_number)
    return design_dir, designs


def _build_empty_design_record(serial_number: int) -> dict[str, object]:
    return {
        "serial_number": serial_number,
        "title": "",
        "folder_path": "",
        "folder_assets": [],
        "root_assets": [],
    }


def _add_design_asset(record: dict[str, object], asset_path: Path) -> None:
    asset_match = POSTCARD_FILE_PATTERN.match(asset_path.stem)
    if asset_match and not record["title"]:
        record["title"] = _clean_title(asset_match.group("title") or "")

    target_key = "folder_assets" if str(record["folder_path"]) and asset_path.parent.resolve() == Path(str(record["folder_path"])).resolve() else "root_assets"
    cast_list = list(record[target_key])  # type: ignore[arg-type]
    cast_list.append(asset_path.resolve())
    record[target_key] = cast_list


def _pick_preferred_asset(
    assets: list[Path],
    raster_only: bool = False,
) -> Path | None:
    filtered_assets = [
        asset
        for asset in assets
        if asset.suffix.lower() in (SUPPORTED_RASTER_EXTENSIONS if raster_only else SUPPORTED_POSTCARD_EXTENSIONS)
    ]
    if not filtered_assets:
        return None
    return sorted(filtered_assets, key=_asset_priority)[0]


def _pick_preferred_document_asset(assets: list[Path]) -> Path | None:
    candidates = [
        asset
        for asset in assets
        if asset.suffix.lower() in SUPPORTED_DOCUMENT_EXTENSIONS
    ]
    if not candidates:
        return None
    return sorted(candidates, key=_asset_priority)[0]


def _asset_priority(asset_path: Path) -> tuple[int, int, str]:
    extension = asset_path.suffix.lower()
    extension_rank = {
        ".tiff": 0,
        ".tif": 1,
        ".png": 2,
        ".jpg": 3,
        ".jpeg": 4,
        ".webp": 5,
        ".bmp": 6,
        ".ai": 7,
        ".pdf": 8,
    }.get(extension, 99)
    folder_rank = 0 if re.fullmatch(r"p\d+", asset_path.parent.name, flags=re.IGNORECASE) else 1
    return (folder_rank, extension_rank, asset_path.name.lower())


def load_postcard_design_preview(
    source_path: str | Path,
    max_side: int = 520,
) -> Image.Image:
    image = _load_design_image_cached(str(Path(source_path).resolve()), max_side)
    preview = image.copy()
    longest_side = max(preview.size)
    if longest_side > max_side:
        scale = max_side / float(longest_side)
        preview = preview.resize(
            (
                max(1, int(round(preview.width * scale))),
                max(1, int(round(preview.height * scale))),
            ),
            Image.Resampling.LANCZOS,
        )
    return preview


def load_postcard_design_image(
    source_path: str | Path,
    min_longest_side: int = 1900,
) -> Image.Image:
    return _load_design_image_cached(str(Path(source_path).resolve()), min_longest_side).copy()


def extract_primary_colors_from_design(
    source_path: str | Path,
    count: int = 3,
    variant: int = 0,
) -> tuple[str, str, str]:
    """Pick ``count`` primary colours out of a design.

    ``variant`` rotates through the ranked palette so the Redo button can
    offer a different combination each press.  ``variant=0`` returns the
    original top-``count`` selection unchanged.
    """
    image = _load_design_image_cached(str(Path(source_path).resolve()), 420)
    working = image.copy().convert("RGB")
    working.thumbnail((240, 240), Image.Resampling.LANCZOS)

    quantized = working.quantize(colors=18, method=Image.Quantize.MEDIANCUT)
    palette = quantized.getpalette() or []
    candidates: list[tuple[float, tuple[int, int, int]]] = []

    for pixel_count, palette_index in sorted(quantized.getcolors() or [], reverse=True):
        red, green, blue = palette[palette_index * 3 : palette_index * 3 + 3]
        color = (red, green, blue)
        luminance = _compute_luminance(color)
        saturation = _compute_saturation(color)
        if luminance >= 0.97:
            continue
        if luminance <= 0.10:
            continue
        if saturation < 0.06 and 0.18 < luminance < 0.92:
            continue

        score = pixel_count * (1.0 + (saturation * 0.85))
        if luminance < 0.18:
            score *= 0.72
        candidates.append((score, color))

    # Collect a deeper pool than we need so ``variant`` has somewhere to
    # rotate to; the first ``count`` entries are still the original picks.
    pool_target = max(count * 3, count + 6)
    selected_colors: list[tuple[int, int, int]] = []
    for _, color in sorted(candidates, key=lambda item: item[0], reverse=True):
        if all(_color_distance(color, chosen) >= 58 for chosen in selected_colors):
            selected_colors.append(color)
        if len(selected_colors) >= pool_target:
            break

    if len(selected_colors) < count:
        for _, color in sorted(candidates, key=lambda item: item[0], reverse=True):
            if color not in selected_colors:
                selected_colors.append(color)
            if len(selected_colors) == count:
                break

    while len(selected_colors) < count:
        fallback_color = DEFAULT_BORDER_COLORS[len(selected_colors) % len(DEFAULT_BORDER_COLORS)]
        selected_colors.append(_hex_to_rgb(fallback_color))

    if variant and len(selected_colors) > count:
        offset = variant % len(selected_colors)
        selected_colors = selected_colors[offset:] + selected_colors[:offset]

    return tuple(_rgb_to_hex(color) for color in selected_colors[:count])  # type: ignore[return-value]


def extract_slogan_palette(
    source_path: str | Path,
    variant: int = 0,
) -> tuple[str, str, str]:
    """Build a 3-stop gradient ramp for slogan lettering.

    ``render_slogan_wordmark`` uses the three colours as a vertical
    gradient down the letterforms - top, middle, bottom - inside a
    near-black outline.  Three unrelated dominant colours therefore
    produce a muddy, incoherent ramp, which is why picking the design's
    top-3 colours reads badly as type.

    Instead this borrows a *hue* the design actually contains and builds
    a coherent pale -> vivid -> deep ramp from it, which is how souvenir
    lettering is normally drawn.  ``variant`` steps to the next hue in
    the design, then to two dependable fallback ramps.
    """
    import colorsys

    image = _load_design_image_cached(str(Path(source_path).resolve()), 420)
    working = image.copy().convert("RGB")
    working.thumbnail((240, 240), Image.Resampling.LANCZOS)
    quantized = working.quantize(colors=18, method=Image.Quantize.MEDIANCUT)
    palette = quantized.getpalette() or []

    hues: list[tuple[float, float]] = []
    for _, palette_index in sorted(quantized.getcolors() or [], reverse=True):
        red, green, blue = palette[palette_index * 3 : palette_index * 3 + 3]
        hue, sat, val = colorsys.rgb_to_hsv(red / 255, green / 255, blue / 255)
        if sat < 0.25 or val < 0.25:
            continue
        if any(min(abs(hue - h), 1 - abs(hue - h)) < 0.06 for h, _ in hues):
            continue
        hues.append((hue, sat))
        if len(hues) >= 5:
            break

    def _ramp(hue: float, sat: float) -> tuple[str, str, str]:
        sat = max(0.45, min(1.0, sat))
        stops = ((hue, sat * 0.40, 1.00), (hue, min(1.0, sat), 0.93), (hue, min(1.0, sat * 1.05), 0.58))
        return tuple(  # type: ignore[return-value]
            _rgb_to_hex(tuple(int(round(c * 255)) for c in colorsys.hsv_to_rgb(*stop)))
            for stop in stops
        )

    ramps: list[tuple[str, str, str]] = [_ramp(h, s) for h, s in hues]
    if hues:
        # A single-hue design (an all-blue ocean scene, say) yields only one
        # ramp, so derive a few more that still belong to the artwork:
        # the complementary hue reads as a deliberate accent, and a small
        # analogous shift stays in family while looking different.
        base_hue, base_sat = hues[0]
        ramps.append(_ramp((base_hue + 0.50) % 1.0, max(0.70, base_sat)))
        ramps.append(_ramp((base_hue + 0.08) % 1.0, max(0.60, base_sat)))
        ramps.append(_ramp((base_hue - 0.08) % 1.0, max(0.60, base_sat)))
    ramps.append(("#FFF3C4", "#F2B12C", "#8A4A12"))   # classic souvenir gold
    ramps.append(("#FFE9E3", "#E8543F", "#7A1E14"))   # warm coral
    ramps.append(("#EAF2FF", "#3E7BD6", "#152F5E"))   # deep marine blue
    if not ramps:
        return ("#FFF3C4", "#F2B12C", "#8A4A12")
    return ramps[variant % len(ramps)]


@lru_cache(maxsize=128)
def _load_design_image_cached(source_path: str, longest_side: int) -> Image.Image:
    path = Path(source_path)
    if path.suffix.lower() in SUPPORTED_RASTER_EXTENSIONS:
        with Image.open(path) as image:
            working = image.convert("RGB").copy()
            if max(working.size) < longest_side:
                return working
            return _resize_to_max_side(working, longest_side)

    if path.suffix.lower() in SUPPORTED_DOCUMENT_EXTENSIONS:
        return _render_document_preview(path, longest_side=longest_side)

    raise ValueError(f"Unsupported postcard design file: {path.name}")


def _render_document_preview(path: Path, longest_side: int) -> Image.Image:
    direct_error: Exception | None = None
    try:
        import fitz  # type: ignore[import-not-found]

        return _render_document_with_fitz(path, longest_side, fitz_module=fitz)
    except Exception as exc:  # pragma: no cover - fallback path is the main runtime path in this env
        direct_error = exc

    try:
        return _render_document_with_external_python(path, longest_side)
    except Exception as exc:
        raise RuntimeError(
            "Could not read the selected postcard design. Install PyMuPDF with "
            "`pip install -r requirements.txt` to enable Illustrator/PDF color extraction."
        ) from (direct_error or exc)


def _render_document_with_fitz(path: Path, longest_side: int, fitz_module: object) -> Image.Image:
    document = fitz_module.open(path)
    try:
        page = document[0]
        page_rect = page.rect
        base_longest_side = max(float(page_rect.width), float(page_rect.height))
        scale = max(1.0, float(longest_side) / base_longest_side)
        matrix = fitz_module.Matrix(scale, scale)
        pixmap = page.get_pixmap(matrix=matrix, alpha=False)
        return Image.frombytes("RGB", (pixmap.width, pixmap.height), pixmap.samples)
    finally:
        document.close()


def _render_document_with_external_python(path: Path, longest_side: int) -> Image.Image:
    python_candidates = [Path("/usr/bin/python3")]
    if sys.executable:
        python_candidates.append(Path(sys.executable))

    script = (
        "import fitz, sys\n"
        "doc = fitz.open(sys.argv[1])\n"
        "page = doc[0]\n"
        "page_rect = page.rect\n"
        "scale = max(1.0, float(sys.argv[3]) / max(float(page_rect.width), float(page_rect.height)))\n"
        "pix = page.get_pixmap(matrix=fitz.Matrix(scale, scale), alpha=False)\n"
        "pix.save(sys.argv[2])\n"
    )

    last_error: RuntimeError | None = None
    for python_path in python_candidates:
        if not python_path.exists():
            continue
        temp_path = Path(tempfile.NamedTemporaryFile(suffix=".png", delete=False).name)
        try:
            result = subprocess.run(
                [str(python_path), "-c", script, str(path), str(temp_path), str(longest_side)],
                capture_output=True,
                text=True,
                check=False,
            )
            if result.returncode != 0:
                last_error = RuntimeError(result.stderr.strip() or result.stdout.strip() or "Unknown render error")
                continue

            with Image.open(temp_path) as image:
                return image.convert("RGB").copy()
        finally:
            temp_path.unlink(missing_ok=True)

    raise last_error or RuntimeError("No available Python interpreter could render the postcard design.")


def _resize_to_max_side(image: Image.Image, max_side: int) -> Image.Image:
    preview = image.copy()
    longest_side = max(preview.size)
    if longest_side <= max_side:
        return preview
    scale = max_side / float(longest_side)
    return preview.resize(
        (
            max(1, int(round(preview.width * scale))),
            max(1, int(round(preview.height * scale))),
        ),
        Image.Resampling.LANCZOS,
    )


def _normalize_name(value: str) -> str:
    return re.sub(r"[^a-z0-9]+", "", value.lower())


def _clean_title(value: str) -> str:
    return " ".join(value.replace("_", " ").replace("-", " ").split())


def _compute_luminance(color: tuple[int, int, int]) -> float:
    red, green, blue = color
    return ((red * 0.299) + (green * 0.587) + (blue * 0.114)) / 255.0


def _compute_saturation(color: tuple[int, int, int]) -> float:
    highest = max(color)
    lowest = min(color)
    if highest == 0:
        return 0.0
    return (highest - lowest) / float(highest)


def _color_distance(color_a: tuple[int, int, int], color_b: tuple[int, int, int]) -> float:
    return math.sqrt(sum((channel_a - channel_b) ** 2 for channel_a, channel_b in zip(color_a, color_b)))


def _rgb_to_hex(color: tuple[int, int, int]) -> str:
    return "#{:02x}{:02x}{:02x}".format(*color)


def _hex_to_rgb(color: str) -> tuple[int, int, int]:
    cleaned = color.strip().lstrip("#")
    return tuple(int(cleaned[index : index + 2], 16) for index in (0, 2, 4))  # type: ignore[return-value]
