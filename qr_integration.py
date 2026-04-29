from __future__ import annotations

from dataclasses import dataclass
from functools import lru_cache
import math
from pathlib import Path

from PIL import Image, ImageColor, ImageDraw, ImageFilter, ImageFont, ImageOps, ImageStat


QR_PLACEMENT_AUTO = "Auto dead-space"
QR_PLACEMENT_OPTIONS = [
    QR_PLACEMENT_AUTO,
    "Top left",
    "Top center",
    "Top right",
    "Middle left",
    "Center",
    "Middle right",
    "Bottom left",
    "Bottom center",
    "Bottom right",
]
QR_TEMPLATE_PATH = Path(__file__).resolve().parent / "assets" / "qr_templates" / "scan_watch_template.psd"
QR_TEMPLATE_FRAME_INDEX = 1
QR_TEMPLATE_QR_BOX_RATIO = (0.278, 0.288, 0.722, 0.728)
QR_TEMPLATE_QR_VERTICAL_NUDGE_RATIO = -0.004


@dataclass(frozen=True)
class QRPlacementResult:
    requested_mode: str
    position_label: str
    box: tuple[int, int, int, int]
    score: float
    badge_size_px: int
    palette: tuple[str, str, str]


def render_qr_integrated_front(
    base_image: Image.Image,
    qr_image: Image.Image,
    palette: tuple[str, str, str],
    placement_mode: str = QR_PLACEMENT_AUTO,
    badge_scale_pct: int = 30,
    qr_scale_pct: int = 100,
    position_offset_x_px: int = 0,
    position_offset_y_px: int = 0,
    bottom_text: str = "",
) -> tuple[Image.Image, QRPlacementResult]:
    """Render a local QR badge on top of a finished front postcard image."""
    canvas = base_image.convert("RGBA")
    normalized_palette = _normalize_palette(palette)
    badge_size = _compute_badge_size(canvas.size, badge_scale_pct)
    badge = render_scan_watch_badge(
        qr_image,
        normalized_palette,
        size_px=badge_size,
        qr_scale_pct=qr_scale_pct,
        bottom_text=bottom_text,
    )
    placement = choose_qr_placement(
        canvas.convert("RGB"),
        badge.size,
        normalized_palette,
        placement_mode=placement_mode,
    )
    placement = _offset_placement(
        placement,
        canvas.size,
        position_offset_x_px,
        position_offset_y_px,
    )
    _safe_alpha_composite(canvas, badge, (placement.box[0], placement.box[1]))
    return canvas.convert("RGB"), placement


def create_test_qr_image(seed_text: str = "postcard-tool") -> Image.Image:
    """Create a fake QR-looking image for placement previews only."""
    module_count = 33
    quiet_modules = 3
    module_px = 14
    size_px = (module_count + (quiet_modules * 2)) * module_px
    image = Image.new("RGB", (size_px, size_px), "white")
    draw = ImageDraw.Draw(image)

    def draw_module(module_x: int, module_y: int, fill: str = "black") -> None:
        x = (module_x + quiet_modules) * module_px
        y = (module_y + quiet_modules) * module_px
        draw.rectangle((x, y, x + module_px - 1, y + module_px - 1), fill=fill)

    def draw_finder(module_x: int, module_y: int) -> None:
        for y in range(7):
            for x in range(7):
                absolute_x = module_x + x
                absolute_y = module_y + y
                is_outer = x in {0, 6} or y in {0, 6}
                is_inner = 2 <= x <= 4 and 2 <= y <= 4
                draw_module(absolute_x, absolute_y, "black" if is_outer or is_inner else "white")

    reserved: set[tuple[int, int]] = set()
    for start_x, start_y in ((0, 0), (module_count - 7, 0), (0, module_count - 7)):
        draw_finder(start_x, start_y)
        for y in range(start_y - 1, start_y + 8):
            for x in range(start_x - 1, start_x + 8):
                if 0 <= x < module_count and 0 <= y < module_count:
                    reserved.add((x, y))

    seed_number = sum((index + 3) * ord(char) for index, char in enumerate(seed_text))
    for module_y in range(module_count):
        for module_x in range(module_count):
            if (module_x, module_y) in reserved:
                continue
            value = (
                (module_x * 17)
                + (module_y * 31)
                + ((module_x ^ module_y) * 7)
                + seed_number
            ) % 11
            if value in {0, 2, 3, 7}:
                draw_module(module_x, module_y)

    return image


def render_scan_watch_badge(
    qr_image: Image.Image,
    palette: tuple[str, str, str],
    size_px: int,
    qr_scale_pct: int = 100,
    bottom_text: str = "",
) -> Image.Image:
    """Create a color-matched QR badge from the PSD template."""
    _ = bottom_text
    size_px = max(120, int(size_px))
    try:
        return _render_psd_template_badge(qr_image, palette, size_px, qr_scale_pct)
    except Exception:
        return _render_fallback_scan_watch_badge(qr_image, palette, size_px, qr_scale_pct)


def _render_psd_template_badge(
    qr_image: Image.Image,
    palette: tuple[str, str, str],
    size_px: int,
    qr_scale_pct: int,
) -> Image.Image:
    template = _load_scan_watch_template()
    color_1, color_2, color_3 = [_hex_to_rgb(color) for color in _normalize_palette(palette)]
    colors = (color_1, color_2, color_3)
    outline_color = _choose_outline_color(colors)
    recolored = _recolor_scan_watch_template(template, colors, outline_color)

    qr_box = _scale_qr_box(recolored.size)
    qr_padding = max(2, int(min(recolored.size) * 0.006))
    qr_square = _prepare_qr_square(
        qr_image,
        _compute_inner_qr_size(
            min(qr_box[2] - qr_box[0], qr_box[3] - qr_box[1]) - (qr_padding * 2),
            qr_scale_pct,
        ),
    )
    draw = ImageDraw.Draw(recolored)
    draw.rectangle(
        qr_box,
        fill=(255, 255, 255, 255),
        outline=(*outline_color, 255),
        width=max(1, int(min(recolored.size) * 0.004)),
    )
    qr_x = qr_box[0] + ((qr_box[2] - qr_box[0] - qr_square.width) // 2)
    qr_y = qr_box[1] + ((qr_box[3] - qr_box[1] - qr_square.height) // 2)
    qr_y += int(round(recolored.height * QR_TEMPLATE_QR_VERTICAL_NUDGE_RATIO))
    # ``_safe_alpha_composite`` handles over-sized / negative placements so
    # users can push the QR scale well past the holder without crashing.
    _safe_alpha_composite(recolored, qr_square, (qr_x, qr_y))
    return recolored.resize((size_px, size_px), Image.Resampling.LANCZOS)


def _render_fallback_scan_watch_badge(
    qr_image: Image.Image,
    palette: tuple[str, str, str],
    size_px: int,
    qr_scale_pct: int,
) -> Image.Image:
    """Fallback if the PSD template cannot be loaded."""
    scale = 4
    size = size_px * scale
    color_1, color_2, color_3 = [_hex_to_rgb(color) for color in _normalize_palette(palette)]
    colors = (color_1, color_2, color_3)
    gradient_start, gradient_end = _pick_gradient_pair(colors)
    ink_color = (12, 14, 18)

    badge = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    draw = ImageDraw.Draw(badge)

    body_bounds = (
        int(size * 0.18),
        int(size * 0.09),
        int(size * 0.82),
        int(size * 0.88),
    )
    body_radius = int(size * 0.065)
    shadow_offset = int(size * 0.018)
    draw.rounded_rectangle(
        (
            body_bounds[0] + shadow_offset,
            body_bounds[1] + shadow_offset,
            body_bounds[2] + shadow_offset,
            body_bounds[3] + shadow_offset,
        ),
        radius=body_radius,
        fill=(0, 0, 0, 48),
    )
    body_mask = Image.new("L", (size, size), 0)
    body_mask_draw = ImageDraw.Draw(body_mask)
    body_mask_draw.rounded_rectangle(body_bounds, radius=body_radius, fill=255)
    body_fill = _build_diagonal_gradient(
        (size, size),
        start_color=_build_gradient_display_color(gradient_start),
        end_color=_build_gradient_display_color(gradient_end),
    )
    body_fill.putalpha(body_mask)
    badge.alpha_composite(body_fill)

    draw = ImageDraw.Draw(badge)
    draw.rounded_rectangle(
        body_bounds,
        radius=body_radius,
        outline=(*ink_color, 255),
        width=max(4, int(size * 0.012)),
    )

    title_text = "SCAN & WATCH"
    title_font = _fit_horizontal_font(
        title_text,
        max_width=int((body_bounds[2] - body_bounds[0]) * 0.88),
        target_size=int(size * 0.052),
    )
    title_bbox = draw.textbbox((0, 0), title_text, font=title_font)
    title_width = title_bbox[2] - title_bbox[0]
    title_height = title_bbox[3] - title_bbox[1]
    title_x = int(round((size - title_width) / 2.0))
    title_y = body_bounds[1] + int(size * 0.053)
    draw.text(
        (title_x, title_y),
        title_text,
        font=title_font,
        fill=(*ink_color, 255),
    )

    holder_bounds = (
        body_bounds[0] + int(size * 0.050),
        title_y + title_height + int(size * 0.042),
        body_bounds[2] - int(size * 0.050),
        body_bounds[3] - int(size * 0.055),
    )
    holder_radius = int(size * 0.060)
    draw.rounded_rectangle(
        holder_bounds,
        radius=holder_radius,
        fill=(255, 255, 255, 255),
        outline=(*ink_color, 255),
        width=max(4, int(size * 0.012)),
    )

    qr_box_size = int(
        min(
            holder_bounds[2] - holder_bounds[0],
            holder_bounds[3] - holder_bounds[1],
        )
        * 0.94
    )
    qr_box_size = _compute_inner_qr_size(qr_box_size, qr_scale_pct)
    qr_square = _prepare_qr_square(qr_image, qr_box_size)
    qr_x = int(round((holder_bounds[0] + holder_bounds[2] - qr_box_size) / 2.0))
    qr_y = int(round((holder_bounds[1] + holder_bounds[3] - qr_box_size) / 2.0))
    _safe_alpha_composite(badge, qr_square, (qr_x, qr_y))

    return badge.resize((size_px, size_px), Image.Resampling.LANCZOS)


def choose_qr_placement(
    base_image: Image.Image,
    badge_size: tuple[int, int],
    palette: tuple[str, str, str],
    placement_mode: str = QR_PLACEMENT_AUTO,
) -> QRPlacementResult:
    candidates = _build_placement_candidates(base_image.size, badge_size)
    requested_mode = placement_mode if placement_mode in QR_PLACEMENT_OPTIONS else QR_PLACEMENT_AUTO
    if requested_mode != QR_PLACEMENT_AUTO:
        candidate_box = candidates[requested_mode]
        score = _score_region(base_image, candidate_box)
        return QRPlacementResult(
            requested_mode=requested_mode,
            position_label=requested_mode,
            box=candidate_box,
            score=score,
            badge_size_px=badge_size[0],
            palette=_normalize_palette(palette),
        )

    scored_candidates = [
        (label, box, _score_region(base_image, box) + _placement_penalty(label))
        for label, box in candidates.items()
    ]
    best_label, best_box, best_score = min(scored_candidates, key=lambda item: item[2])
    return QRPlacementResult(
        requested_mode=requested_mode,
        position_label=best_label,
        box=best_box,
        score=best_score,
        badge_size_px=badge_size[0],
        palette=_normalize_palette(palette),
    )


def _offset_placement(
    placement: QRPlacementResult,
    image_size: tuple[int, int],
    offset_x_px: int,
    offset_y_px: int,
) -> QRPlacementResult:
    # Historical behaviour fully clamped the badge inside the image, which
    # prevented the AR finalize "Nudge X/Y" sliders from moving the badge
    # past the postcard edge.  We keep a *soft* clamp — at least one pixel
    # of the badge must remain on the canvas so the paste target is valid —
    # but otherwise respect whatever offset the user dialled in.  The
    # compositor caller uses ``_safe_alpha_composite`` below to handle any
    # residual off-canvas paste coordinates.
    left, top, right, bottom = placement.box
    width = right - left
    height = bottom - top
    image_width, image_height = image_size
    min_left = 1 - width
    min_top = 1 - height
    max_left = max(min_left, image_width - 1)
    max_top = max(min_top, image_height - 1)
    raw_left = left + int(offset_x_px)
    raw_top = top + int(offset_y_px)
    offset_left = max(min_left, min(raw_left, max_left))
    offset_top = max(min_top, min(raw_top, max_top))
    offset_box = (
        offset_left,
        offset_top,
        offset_left + width,
        offset_top + height,
    )
    return QRPlacementResult(
        requested_mode=placement.requested_mode,
        position_label=placement.position_label,
        box=offset_box,
        score=placement.score,
        badge_size_px=placement.badge_size_px,
        palette=placement.palette,
    )


def _safe_alpha_composite(
    canvas: Image.Image,
    overlay: Image.Image,
    position: tuple[int, int],
) -> None:
    """Alpha-composite ``overlay`` onto ``canvas`` at an arbitrary position.

    PIL's ``Image.alpha_composite(im, dest)`` only accepts non-negative
    destination coordinates and destinations that fully contain ``im``.
    The AR finalize QR nudge sliders intentionally allow partial off-canvas
    placement so the user can tuck the badge past a postcard edge.  This
    helper mirrors ``slogan_art.alpha_composite_unbounded`` — it crops the
    overlay to the visible rectangle and pastes only that slice.
    """
    overlay_rgba = overlay.convert("RGBA")
    paste_x, paste_y = int(position[0]), int(position[1])
    visible_left = max(0, paste_x)
    visible_top = max(0, paste_y)
    visible_right = min(canvas.width, paste_x + overlay_rgba.width)
    visible_bottom = min(canvas.height, paste_y + overlay_rgba.height)
    if visible_right <= visible_left or visible_bottom <= visible_top:
        return

    crop_left = visible_left - paste_x
    crop_top = visible_top - paste_y
    crop_right = crop_left + (visible_right - visible_left)
    crop_bottom = crop_top + (visible_bottom - visible_top)
    visible_overlay = overlay_rgba.crop(
        (crop_left, crop_top, crop_right, crop_bottom)
    )
    canvas.paste(visible_overlay, (visible_left, visible_top), visible_overlay)


def _compute_badge_size(image_size: tuple[int, int], badge_scale_pct: int) -> int:
    width, height = image_size
    normalized_scale = max(8.0, float(badge_scale_pct))
    return max(110, int(round(min(width, height) * (normalized_scale / 100.0))))


def _compute_inner_qr_size(base_size: int, qr_scale_pct: int) -> int:
    # The UI deliberately exposes a very wide scale range (1–400%+) so
    # users can push the QR beyond the badge holder if they want a
    # stylized / bleed look.  We still floor at 10% to keep the QR
    # scannable and avoid zero-sized pastes, but no longer cap the upper
    # bound — downstream paste is handled by ``_safe_alpha_composite``
    # which tolerates oversized overlays.
    normalized_scale = max(10.0, float(qr_scale_pct)) / 100.0
    return max(24, int(round(base_size * normalized_scale)))


@lru_cache(maxsize=1)
def _load_scan_watch_template() -> Image.Image:
    with Image.open(QR_TEMPLATE_PATH) as template_file:
        try:
            template_file.seek(QR_TEMPLATE_FRAME_INDEX)
        except EOFError:
            pass
        template = template_file.convert("RGBA")
    bbox = template.getbbox()
    if not bbox:
        raise ValueError("The scan-watch PSD template did not contain visible artwork.")
    return template.crop(bbox)


def _scale_qr_box(template_size: tuple[int, int]) -> tuple[int, int, int, int]:
    width, height = template_size
    left, top, right, bottom = QR_TEMPLATE_QR_BOX_RATIO
    return (
        int(round(width * left)),
        int(round(height * top)),
        int(round(width * right)),
        int(round(height * bottom)),
    )


def _recolor_scan_watch_template(
    template: Image.Image,
    colors: tuple[tuple[int, int, int], tuple[int, int, int], tuple[int, int, int]],
    outline_color: tuple[int, int, int],
) -> Image.Image:
    source = template.convert("RGBA")
    width, height = source.size
    output = Image.new("RGBA", source.size, (0, 0, 0, 0))
    source_pixels = source.load()
    output_pixels = output.load()
    top_color, center_color, bottom_color = _assign_template_colors(colors)

    for y in range(height):
        for x in range(width):
            red, green, blue, alpha = source_pixels[x, y]
            if alpha == 0:
                continue
            color = (red, green, blue)
            luminance = _luminance(color)
            saturation = _saturation(color)

            if luminance < 0.18:
                output_pixels[x, y] = (*outline_color, alpha)
            elif luminance > 0.88 and saturation < 0.22:
                output_pixels[x, y] = (255, 255, 255, alpha)
            elif red > 165 and green < 150 and blue < 150:
                output_pixels[x, y] = (*top_color, alpha)
            elif green > red and green > blue and green > 95:
                output_pixels[x, y] = (*center_color, alpha)
            elif red > 165 and green > 145 and blue < 145:
                output_pixels[x, y] = (*bottom_color, alpha)
            else:
                output_pixels[x, y] = (red, green, blue, alpha)
    return output


def _assign_template_colors(
    colors: tuple[tuple[int, int, int], tuple[int, int, int], tuple[int, int, int]],
) -> tuple[tuple[int, int, int], tuple[int, int, int], tuple[int, int, int]]:
    ordered_by_warmth = sorted(
        colors,
        key=lambda color: (color[0] * 0.72) + (color[1] * 0.34) - (color[2] * 0.38),
        reverse=True,
    )
    top_color = _build_template_fill_color(ordered_by_warmth[0])
    bottom_color = _build_template_fill_color(ordered_by_warmth[1])
    center_color = _build_template_fill_color(ordered_by_warmth[2])

    # If the palette is mostly similar, keep the center clearly different enough to hold the QR.
    if _color_distance(center_color, top_color) < 36 and _color_distance(center_color, bottom_color) < 36:
        center_color = _darken(center_color, 0.18) if _luminance(center_color) > 0.52 else _lighten(center_color, 0.24)
    return top_color, center_color, bottom_color


def _build_template_fill_color(color: tuple[int, int, int]) -> tuple[int, int, int]:
    luminance = _luminance(color)
    if luminance < 0.22:
        return _lighten(color, 0.35)
    if luminance > 0.82:
        return _darken(color, 0.24)
    return color


def _choose_outline_color(
    colors: tuple[tuple[int, int, int], tuple[int, int, int], tuple[int, int, int]],
) -> tuple[int, int, int]:
    average_luminance = sum(_luminance(color) for color in colors) / len(colors)
    darkest_luminance = min(_luminance(color) for color in colors)
    if average_luminance < 0.34 or darkest_luminance < 0.16:
        return (255, 255, 255)
    return (10, 12, 14)


def _build_placement_candidates(
    image_size: tuple[int, int],
    badge_size: tuple[int, int],
) -> dict[str, tuple[int, int, int, int]]:
    width, height = image_size
    badge_width, badge_height = badge_size
    margin_x = max(22, int(width * 0.035))
    margin_y = max(28, int(height * 0.028))
    center_x = int(round((width - badge_width) / 2))
    center_y = int(round((height - badge_height) / 2))
    left_x = margin_x
    right_x = width - badge_width - margin_x
    top_y = margin_y
    bottom_y = height - badge_height - margin_y
    middle_y = center_y

    raw_candidates = {
        "Top left": (left_x, top_y),
        "Top center": (center_x, top_y),
        "Top right": (right_x, top_y),
        "Middle left": (left_x, middle_y),
        "Center": (center_x, center_y),
        "Middle right": (right_x, middle_y),
        "Bottom left": (left_x, bottom_y),
        "Bottom center": (center_x, bottom_y),
        "Bottom right": (right_x, bottom_y),
    }
    return {
        label: _clamped_box(x, y, badge_width, badge_height, image_size)
        for label, (x, y) in raw_candidates.items()
    }


def _clamped_box(
    x: int,
    y: int,
    width: int,
    height: int,
    image_size: tuple[int, int],
) -> tuple[int, int, int, int]:
    image_width, image_height = image_size
    max_x = max(0, image_width - width)
    max_y = max(0, image_height - height)
    left = max(0, min(int(x), max_x))
    top = max(0, min(int(y), max_y))
    return (left, top, left + width, top + height)


def _score_region(image: Image.Image, box: tuple[int, int, int, int]) -> float:
    region = image.crop(box).convert("L")
    region.thumbnail((180, 180), Image.Resampling.LANCZOS)
    edges = region.filter(ImageFilter.FIND_EDGES)
    edge_stat = ImageStat.Stat(edges)
    region_stat = ImageStat.Stat(region)
    mean_edge = float(edge_stat.mean[0])
    variance = float(region_stat.stddev[0])
    brightness = float(region_stat.mean[0])
    brightness_penalty = 0.0
    if brightness < 38:
        brightness_penalty = 14.0
    elif brightness > 236:
        brightness_penalty = 8.0
    return mean_edge + (variance * 0.18) + brightness_penalty


def _placement_penalty(label: str) -> float:
    penalties = {
        "Top center": 2.0,
        "Bottom center": 2.5,
        "Middle left": 4.0,
        "Middle right": 4.0,
        "Center": 18.0,
    }
    return penalties.get(label, 0.0)


def _draw_scalloped_disc(
    draw: ImageDraw.ImageDraw,
    cx: float,
    cy: float,
    radius: float,
    fill: tuple[int, int, int, int],
) -> None:
    points: list[tuple[float, float]] = []
    tooth_count = 84
    for index in range(tooth_count * 2):
        angle = (math.tau * index) / (tooth_count * 2)
        point_radius = radius if index % 2 == 0 else radius * 0.94
        points.append(
            (
                cx + math.cos(angle) * point_radius,
                cy + math.sin(angle) * point_radius,
            )
        )
    draw.polygon(points, fill=fill)


def _draw_sawtooth_disc(
    draw: ImageDraw.ImageDraw,
    cx: float,
    cy: float,
    radius: float,
    inner_radius: float,
    tooth_count: int,
    fill: tuple[int, int, int, int],
) -> None:
    points: list[tuple[float, float]] = []
    for index in range(tooth_count * 2):
        angle = (math.tau * index) / (tooth_count * 2)
        point_radius = radius if index % 2 == 0 else inner_radius
        points.append(
            (
                cx + math.cos(angle) * point_radius,
                cy + math.sin(angle) * point_radius,
            )
        )
    draw.polygon(points, fill=fill)


def _draw_arc_text(
    image: Image.Image,
    text: str,
    center: tuple[float, float],
    radius: float,
    start_angle: float,
    end_angle: float,
    font: ImageFont.ImageFont,
    fill: tuple[int, int, int, int],
    stroke_fill: tuple[int, int, int, int],
    stroke_width: int,
    rotation_offset: float,
) -> None:
    cleaned = text.upper()
    if not cleaned:
        return

    chars = list(cleaned)
    direction = 1.0 if end_angle >= start_angle else -1.0
    requested_span = abs(end_angle - start_angle)
    measure_draw = ImageDraw.Draw(Image.new("RGBA", (1, 1)))
    advances: list[float] = []
    for char in chars:
        if char == " ":
            advances.append(max(2.0, math.degrees((font.size * 0.42) / radius) if hasattr(font, "size") else 4.0))
            continue
        char_bbox = measure_draw.textbbox((0, 0), char, font=font, stroke_width=stroke_width)
        char_width = max(1, char_bbox[2] - char_bbox[0])
        advances.append(max(2.0, math.degrees((char_width * 0.88) / radius)))

    total_advance = sum(advances)
    gap = 0.0
    if len(chars) > 1 and total_advance < requested_span:
        gap = (requested_span - total_advance) / (len(chars) - 1)

    angles: list[float] = []
    cursor = float(start_angle)
    for index, advance in enumerate(advances):
        cursor += direction * (advance / 2.0)
        angles.append(cursor)
        if index < len(advances) - 1:
            cursor += direction * ((advance / 2.0) + gap)

    cx, cy = center
    for char, angle in zip(chars, angles):
        if char == " ":
            continue
        char_bbox = measure_draw.textbbox(
            (0, 0),
            char,
            font=font,
            stroke_width=stroke_width,
        )
        char_width = char_bbox[2] - char_bbox[0]
        char_height = char_bbox[3] - char_bbox[1]
        char_layer = Image.new(
            "RGBA",
            (
                max(24, char_width + (stroke_width * 6)),
                max(24, char_height + (stroke_width * 6)),
            ),
            (0, 0, 0, 0),
        )
        char_draw = ImageDraw.Draw(char_layer)
        char_draw.text(
            (
                (char_layer.width - char_width) / 2 - char_bbox[0],
                (char_layer.height - char_height) / 2 - char_bbox[1],
            ),
            char,
            font=font,
            fill=fill,
            stroke_width=stroke_width,
            stroke_fill=stroke_fill,
        )
        radians = math.radians(angle)
        x = cx + math.cos(radians) * radius
        y = cy + math.sin(radians) * radius
        rotated = char_layer.rotate(
            angle + rotation_offset,
            resample=Image.Resampling.BICUBIC,
            expand=True,
        )
        image.alpha_composite(
            rotated,
            (
                int(round(x - rotated.width / 2)),
                int(round(y - rotated.height / 2)),
            ),
        )


def _prepare_qr_square(qr_image: Image.Image, size: int) -> Image.Image:
    quiet_zone_px = max(4, int(round(size * 0.035)))
    content_size = max(24, size - (quiet_zone_px * 2))
    qr_source = _trim_qr_quiet_zone(qr_image.convert("RGB"))
    qr_working = ImageOps.contain(
        qr_source,
        (content_size, content_size),
        method=Image.Resampling.NEAREST,
    )
    qr_square = Image.new("RGBA", (size, size), (255, 255, 255, 255))
    qr_square.alpha_composite(
        qr_working.convert("RGBA"),
        (
            (size - qr_working.width) // 2,
            (size - qr_working.height) // 2,
        ),
    )
    return qr_square


def _trim_qr_quiet_zone(qr_image: Image.Image) -> Image.Image:
    grayscale = qr_image.convert("L")
    thresholded = grayscale.point(lambda pixel: 255 if pixel < 245 else 0)
    bbox = thresholded.getbbox()
    if not bbox:
        return qr_image
    return qr_image.crop(bbox)


def _load_bold_font(size: int) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    font_paths = [
        "/System/Library/Fonts/Supplemental/Arial Black.ttf",
        "/System/Library/Fonts/Supplemental/Impact.ttf",
        "/System/Library/Fonts/Supplemental/Arial Bold.ttf",
        "/Library/Fonts/Arial Bold.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
    ]
    for font_path in font_paths:
        try:
            return ImageFont.truetype(font_path, size=size)
        except OSError:
            continue
    return ImageFont.load_default()


def _fit_horizontal_font(
    text: str,
    max_width: int,
    target_size: int,
) -> ImageFont.ImageFont:
    font_size = max(10, int(target_size))
    while font_size >= 9:
        font = _load_bold_font(font_size)
        bbox = ImageDraw.Draw(Image.new("RGBA", (1, 1))).textbbox((0, 0), text, font=font)
        if (bbox[2] - bbox[0]) <= max_width:
            return font
        font_size -= 2
    return _load_bold_font(9)


def _circle_bounds(cx: float, cy: float, radius: float) -> tuple[float, float, float, float]:
    return (cx - radius, cy - radius, cx + radius, cy + radius)


def _build_vertical_gradient(
    size: tuple[int, int],
    top_color: tuple[int, int, int],
    bottom_color: tuple[int, int, int],
) -> Image.Image:
    width, height = size
    gradient = Image.new("RGBA", size, (0, 0, 0, 0))
    draw = ImageDraw.Draw(gradient)
    for y in range(height):
        ratio = y / max(1, height - 1)
        color = tuple(
            int(round(top_channel + ((bottom_channel - top_channel) * ratio)))
            for top_channel, bottom_channel in zip(top_color, bottom_color)
        )
        draw.line((0, y, width, y), fill=(*color, 255))
    return gradient


def _build_diagonal_gradient(
    size: tuple[int, int],
    start_color: tuple[int, int, int],
    end_color: tuple[int, int, int],
) -> Image.Image:
    width, height = size
    side = int(math.ceil(math.sqrt((width * width) + (height * height))))
    mask = Image.linear_gradient("L").resize((side, side), Image.Resampling.BICUBIC)
    mask = mask.rotate(45, expand=False, resample=Image.Resampling.BICUBIC)
    left = (side - width) // 2
    top = (side - height) // 2
    mask = mask.crop((left, top, left + width, top + height))
    return ImageOps.colorize(mask, black=start_color, white=end_color).convert("RGBA")


def _pick_gradient_pair(
    colors: tuple[tuple[int, int, int], tuple[int, int, int], tuple[int, int, int]],
) -> tuple[tuple[int, int, int], tuple[int, int, int]]:
    first = max(colors, key=lambda color: _saturation(color) + (_luminance(color) * 0.28))
    second = max(
        colors,
        key=lambda color: _color_distance(color, first) + (_saturation(color) * 45.0),
    )
    if _color_distance(first, second) < 40:
        second = _lighten(first, 0.32) if _luminance(first) < 0.52 else _darken(first, 0.22)
    return first, second


def _build_gradient_display_color(color: tuple[int, int, int]) -> tuple[int, int, int]:
    luminance = _luminance(color)
    if luminance < 0.28:
        return _lighten(color, 0.34)
    if luminance > 0.78:
        return _darken(color, 0.24)
    return color


def _normalize_palette(palette: tuple[str, str, str]) -> tuple[str, str, str]:
    normalized = []
    for color in palette:
        try:
            normalized.append(_rgb_to_hex(ImageColor.getrgb(color)))
        except ValueError:
            continue
    while len(normalized) < 3:
        normalized.append(("#2d8bd8", "#61d0f2", "#f0a85f")[len(normalized)])
    return tuple(normalized[:3])  # type: ignore[return-value]


def _hex_to_rgb(color: str) -> tuple[int, int, int]:
    return ImageColor.getrgb(color)


def _rgb_to_hex(color: tuple[int, int, int]) -> str:
    return "#{:02x}{:02x}{:02x}".format(*color)


def _luminance(color: tuple[int, int, int]) -> float:
    red, green, blue = color
    return ((red * 0.299) + (green * 0.587) + (blue * 0.114)) / 255.0


def _pick_ink_color(colors: tuple[tuple[int, int, int], tuple[int, int, int], tuple[int, int, int]]) -> tuple[int, int, int]:
    darkest = min(colors, key=_luminance)
    if _luminance(darkest) < 0.35:
        return _darken(darkest, 0.30)
    return (18, 30, 38)


def _pick_accent_color(colors: tuple[tuple[int, int, int], tuple[int, int, int], tuple[int, int, int]]) -> tuple[int, int, int]:
    return max(colors, key=lambda color: _saturation(color) + (_luminance(color) * 0.25))


def _pick_center_color(colors: tuple[tuple[int, int, int], tuple[int, int, int], tuple[int, int, int]]) -> tuple[int, int, int]:
    return max(
        colors,
        key=lambda color: ((color[0] * 0.72) + (color[1] * 0.34) - (color[2] * 0.28)) + (_luminance(color) * 90.0),
    )


def _pick_second_accent(
    colors: tuple[tuple[int, int, int], tuple[int, int, int], tuple[int, int, int]],
    accent_color: tuple[int, int, int],
) -> tuple[int, int, int]:
    return max(
        colors,
        key=lambda color: _color_distance(color, accent_color) + (_saturation(color) * 80.0),
    )


def _build_soft_light(color: tuple[int, int, int]) -> tuple[int, int, int]:
    return _lighten(color, 0.74)


def _build_center_color(color: tuple[int, int, int]) -> tuple[int, int, int]:
    if _luminance(color) < 0.52:
        return _lighten(color, 0.48)
    return _darken(color, 0.10)


def _build_holder_color(color: tuple[int, int, int]) -> tuple[int, int, int]:
    luminance = _luminance(color)
    if luminance < 0.30:
        return _lighten(color, 0.34)
    if luminance > 0.72:
        return _darken(color, 0.30)
    return color


def _saturation(color: tuple[int, int, int]) -> float:
    highest = max(color)
    lowest = min(color)
    return 0.0 if highest == 0 else (highest - lowest) / float(highest)


def _color_distance(
    color_a: tuple[int, int, int],
    color_b: tuple[int, int, int],
) -> float:
    return math.sqrt(
        sum((channel_a - channel_b) ** 2 for channel_a, channel_b in zip(color_a, color_b))
    )


def _lighten(color: tuple[int, int, int], amount: float) -> tuple[int, int, int]:
    return tuple(
        max(0, min(255, int(round(channel + ((255 - channel) * amount)))))
        for channel in color
    )  # type: ignore[return-value]


def _darken(color: tuple[int, int, int], amount: float) -> tuple[int, int, int]:
    return tuple(
        max(0, min(255, int(round(channel * (1.0 - amount)))))
        for channel in color
    )  # type: ignore[return-value]
