from __future__ import annotations

import math
from dataclasses import dataclass
from pathlib import Path

from PIL import Image, ImageColor, ImageDraw, ImageFont
from slogan_art import (
    SloganPlacementSettings,
    alpha_composite_unbounded,
    compute_art_position_in_box,
    render_slogan_wordmark,
    transform_slogan_art,
)

BACK_TARGET_DPI = 300
BACK_TARGET_WIDTH_PX = 1500
BACK_TARGET_HEIGHT_PX = 1950
BACK_TARGET_WIDTH_INCHES = BACK_TARGET_WIDTH_PX / BACK_TARGET_DPI
BACK_TARGET_HEIGHT_INCHES = BACK_TARGET_HEIGHT_PX / BACK_TARGET_DPI
BORDER_WIDTH_INCHES = 0.125
BORDER_WIDTH_PX = int(round(BORDER_WIDTH_INCHES * BACK_TARGET_DPI))
INK_COLOR = (33, 33, 33)
INNER_FILL = (250, 250, 248)


@dataclass(frozen=True)
class PostcardBackConfig:
    location_name: str
    slogan_text: str
    serial_number: int
    border_colors: tuple[str, str, str]


def format_serial_number(serial_number: int) -> str:
    number = max(1, int(serial_number))
    return f"PC{number:03d}"


def render_postcard_back(config: PostcardBackConfig) -> Image.Image:
    return render_postcard_back_with_slogan_art(config)


def render_postcard_back_with_slogan_art(
    config: PostcardBackConfig,
    slogan_art: Image.Image | None = None,
    slogan_placement: SloganPlacementSettings | None = None,
) -> Image.Image:
    color_1, color_2, color_3 = [_normalize_color(value) for value in config.border_colors]
    canvas = Image.new("RGB", (BACK_TARGET_WIDTH_PX, BACK_TARGET_HEIGHT_PX), color_1)
    draw = ImageDraw.Draw(canvas)

    _draw_border_pattern(draw, (color_1, color_2, color_3))

    inner_rect = (
        BORDER_WIDTH_PX,
        BORDER_WIDTH_PX,
        BACK_TARGET_WIDTH_PX - BORDER_WIDTH_PX,
        BACK_TARGET_HEIGHT_PX - BORDER_WIDTH_PX,
    )
    draw.rectangle(inner_rect, fill=INNER_FILL)

    _draw_postmark(canvas, config.location_name, inner_rect)
    _draw_address_lines(draw, inner_rect)
    divider_y = _draw_center_divider(draw, inner_rect)
    _draw_slogan(
        canvas,
        config.slogan_text,
        inner_rect,
        divider_y,
        config.border_colors,
        slogan_art=slogan_art,
        slogan_placement=slogan_placement,
    )
    _draw_serial_number(canvas, format_serial_number(config.serial_number), inner_rect)

    return canvas


def save_postcard_back_preview(image: Image.Image, output_path: str | Path) -> Path:
    path = Path(output_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    image.save(path, format="PNG")
    return path


def save_postcard_back_tiff(image: Image.Image, output_path: str | Path) -> Path:
    path = Path(output_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    image.convert("RGB").save(
        path,
        format="TIFF",
        dpi=(BACK_TARGET_DPI, BACK_TARGET_DPI),
        compression="tiff_lzw",
    )
    return path


def _draw_border_pattern(
    draw: ImageDraw.ImageDraw,
    colors: tuple[tuple[int, int, int], tuple[int, int, int], tuple[int, int, int]],
) -> None:
    tile = 210
    depth = BORDER_WIDTH_PX
    slant = 62

    for index, x in enumerate(range(-tile, BACK_TARGET_WIDTH_PX + tile, tile)):
        fill = colors[index % len(colors)]
        draw.polygon(
            [
                (x, 0),
                (x + tile, 0),
                (x + tile - slant, depth),
                (x - slant, depth),
            ],
            fill=fill,
        )
        draw.polygon(
            [
                (x, BACK_TARGET_HEIGHT_PX),
                (x + tile, BACK_TARGET_HEIGHT_PX),
                (x + tile - slant, BACK_TARGET_HEIGHT_PX - depth),
                (x - slant, BACK_TARGET_HEIGHT_PX - depth),
            ],
            fill=fill,
        )

    for index, y in enumerate(range(-tile, BACK_TARGET_HEIGHT_PX + tile, tile)):
        fill = colors[(index + 1) % len(colors)]
        draw.polygon(
            [
                (0, y),
                (depth, y - slant),
                (depth, y + tile - slant),
                (0, y + tile),
            ],
            fill=fill,
        )
        draw.polygon(
            [
                (BACK_TARGET_WIDTH_PX, y),
                (BACK_TARGET_WIDTH_PX - depth, y - slant),
                (BACK_TARGET_WIDTH_PX - depth, y + tile - slant),
                (BACK_TARGET_WIDTH_PX, y + tile),
            ],
            fill=fill,
        )


def _draw_postmark(
    canvas: Image.Image,
    location_name: str,
    inner_rect: tuple[int, int, int, int],
) -> None:
    inner_left, inner_top, _, _ = inner_rect
    stamp_layer = Image.new("RGBA", (230, 420), (0, 0, 0, 0))
    draw = ImageDraw.Draw(stamp_layer)
    scale = 3
    circle_layer = Image.new(
        "RGBA",
        (stamp_layer.width * scale, stamp_layer.height * scale),
        (0, 0, 0, 0),
    )
    circle_draw = ImageDraw.Draw(circle_layer)
    center_x = 92
    center_y = 86
    outer_radius = 84
    inner_radius = 61
    center_x_scaled = center_x * scale
    center_y_scaled = center_y * scale
    outer_radius_scaled = outer_radius * scale
    inner_radius_scaled = inner_radius * scale

    outer_bounds = (
        center_x_scaled - outer_radius_scaled,
        center_y_scaled - outer_radius_scaled,
        center_x_scaled + outer_radius_scaled,
        center_y_scaled + outer_radius_scaled,
    )
    inner_bounds = (
        center_x_scaled - inner_radius_scaled,
        center_y_scaled - inner_radius_scaled,
        center_x_scaled + inner_radius_scaled,
        center_y_scaled + inner_radius_scaled,
    )
    circle_draw.arc(outer_bounds, start=12, end=146, fill=INK_COLOR, width=5 * scale)
    circle_draw.arc(outer_bounds, start=160, end=286, fill=INK_COLOR, width=5 * scale)
    circle_draw.arc(outer_bounds, start=302, end=352, fill=INK_COLOR, width=5 * scale)
    circle_draw.arc(inner_bounds, start=182, end=356, fill=INK_COLOR, width=3 * scale)
    circle_draw.arc(inner_bounds, start=4, end=176, fill=INK_COLOR, width=3 * scale)

    arc_font = _load_font(12 * scale, bold=False)
    _draw_arc_text(
        circle_layer,
        center=(center_x_scaled, center_y_scaled),
        radius=72 * scale,
        text="UNITED STATES",
        font=arc_font,
        fill=INK_COLOR,
        start_angle=202,
        end_angle=336,
    )
    _draw_arc_text(
        circle_layer,
        center=(center_x_scaled, center_y_scaled),
        radius=72 * scale,
        text="OF AMERICA",
        font=arc_font,
        fill=INK_COLOR,
        start_angle=22,
        end_angle=158,
        rotation_offset=-90,
        reverse=True,
    )

    band_half_height = 13
    band_margin = 8
    band_left = (center_x - inner_radius + band_margin) * scale
    band_right = (center_x + inner_radius - band_margin) * scale
    band_top = (center_y - band_half_height) * scale
    band_bottom = (center_y + band_half_height) * scale
    circle_draw.line(
        (band_left, band_top, band_right, band_top),
        fill=INK_COLOR,
        width=3 * scale,
    )
    circle_draw.line(
        (band_left, band_bottom, band_right, band_bottom),
        fill=INK_COLOR,
        width=3 * scale,
    )

    location_text = " ".join(_split_location_text(location_name))
    location_font = _fit_single_line_font(
        circle_draw,
        location_text,
        max_width=(band_right - band_left) - (18 * scale),
        max_font_size=21 * scale,
        min_font_size=10 * scale,
        bold=False,
    )
    location_bbox = circle_draw.textbbox((0, 0), location_text, font=location_font)
    location_width = location_bbox[2] - location_bbox[0]
    location_height = location_bbox[3] - location_bbox[1]
    circle_draw.text(
        (
            center_x_scaled - (location_width / 2),
            center_y_scaled - (location_height / 2) - scale,
        ),
        location_text,
        font=location_font,
        fill=INK_COLOR,
    )

    crop_margin = 8
    circle_bounds = (
        center_x_scaled - ((outer_radius + crop_margin) * scale),
        center_y_scaled - ((outer_radius + crop_margin) * scale),
        center_x_scaled + ((outer_radius + crop_margin) * scale),
        center_y_scaled + ((outer_radius + crop_margin) * scale),
    )
    rotated_circle = circle_layer.crop(circle_bounds).rotate(
        90,
        resample=Image.Resampling.BICUBIC,
        expand=False,
    )
    rotated_circle = rotated_circle.resize(
        (
            (circle_bounds[2] - circle_bounds[0]) // scale,
            (circle_bounds[3] - circle_bounds[1]) // scale,
        ),
        resample=Image.Resampling.LANCZOS,
    )
    stamp_layer.alpha_composite(
        rotated_circle,
        dest=(circle_bounds[0] // scale, circle_bounds[1] // scale),
    )

    _draw_postmark_waves(draw, start_x=48, start_y=188)

    canvas.paste(
        stamp_layer,
        (
            int(inner_left + 26),
            int(inner_top + 28),
        ),
        stamp_layer,
    )


def _draw_postmark_waves(
    draw: ImageDraw.ImageDraw,
    start_x: int,
    start_y: int,
) -> None:
    wave_height = 330
    wave_width = 13
    line_spacing = 18

    for line_index in range(5):
        points: list[tuple[float, float]] = []
        base_x = start_x + line_index * line_spacing
        for step in range(0, wave_height + 1, 8):
            y = start_y + step
            x = base_x + math.sin(step / 32.0) * wave_width + (step * 0.015)
            points.append((x, y))
        draw.line(points, fill=INK_COLOR, width=3)


def _draw_address_lines(draw: ImageDraw.ImageDraw, inner_rect: tuple[int, int, int, int]) -> None:
    _, inner_top, _, _ = inner_rect
    divider_y = _get_divider_y(inner_rect)
    line_top = inner_top + 84
    line_bottom = divider_y - 92
    x_positions = _get_address_line_positions(inner_rect)
    for x_position in x_positions:
        draw.line(
            (x_position, line_top, x_position, line_bottom),
            fill=INK_COLOR,
            width=6,
        )


def _draw_center_divider(
    draw: ImageDraw.ImageDraw,
    inner_rect: tuple[int, int, int, int],
) -> int:
    inner_left, _, inner_right, _ = inner_rect
    divider_y = _get_divider_y(inner_rect)
    dot_radius = 4
    spacing = 18
    for x_position in range(inner_left + 74, inner_right - 74, spacing):
        draw.ellipse(
            (
                x_position - dot_radius,
                divider_y - dot_radius,
                x_position + dot_radius,
                divider_y + dot_radius,
            ),
            fill=INK_COLOR,
        )
    return divider_y


def _draw_slogan(
    canvas: Image.Image,
    slogan_text: str,
    inner_rect: tuple[int, int, int, int],
    divider_y: int,
    palette: tuple[str, str, str],
    slogan_art: Image.Image | None = None,
    slogan_placement: SloganPlacementSettings | None = None,
) -> None:
    cleaned = " ".join(slogan_text.strip().split())
    if not cleaned:
        return

    text_box = get_back_slogan_box(inner_rect, divider_y)
    movement_box = get_back_slogan_movement_box(inner_rect, divider_y)
    if slogan_art is None:
        wordmark = render_slogan_wordmark(
            cleaned,
            palette=palette,
            max_width=max(120, text_box[2] - text_box[0]),
            max_height=max(120, text_box[3] - text_box[1]),
        )
    else:
        placement = slogan_placement or SloganPlacementSettings()
        wordmark = transform_slogan_art(
            slogan_art,
            max_width=max(180, movement_box[2] - movement_box[0]),
            max_height=max(160, movement_box[3] - movement_box[1]),
            placement=placement,
        )
    paste_x, paste_y = compute_art_position_in_box(
        text_box,
        wordmark.size,
        slogan_placement or SloganPlacementSettings(),
        movement_bounds=movement_box,
    )
    alpha_composite_unbounded(canvas, wordmark, (paste_x, paste_y))


def get_back_slogan_box(
    inner_rect: tuple[int, int, int, int],
    divider_y: int,
) -> tuple[int, int, int, int]:
    inner_left, _, inner_right, inner_bottom = inner_rect
    return (
        inner_left + 148,
        divider_y + 148,
        inner_right - 148,
        inner_bottom - 152,
    )


def get_back_slogan_movement_box(
    inner_rect: tuple[int, int, int, int],
    divider_y: int,
) -> tuple[int, int, int, int]:
    inner_left, _, inner_right, inner_bottom = inner_rect
    return (
        inner_left + 56,
        divider_y + 42,
        inner_right - 56,
        inner_bottom - 46,
    )


def _draw_serial_number(
    canvas: Image.Image,
    serial_code: str,
    inner_rect: tuple[int, int, int, int],
) -> None:
    _, _, inner_right, inner_bottom = inner_rect
    right_padding = 10
    bottom_padding = 16
    font = _load_font(44, bold=True)
    label_layer = Image.new("RGBA", (220, 140), (0, 0, 0, 0))
    draw = ImageDraw.Draw(label_layer)
    bbox = draw.textbbox((0, 0), serial_code, font=font)
    text_width = bbox[2] - bbox[0]
    text_height = bbox[3] - bbox[1]
    draw.text(
        (
            (label_layer.width - text_width) / 2,
            (label_layer.height - text_height) / 2,
        ),
        serial_code,
        font=font,
        fill=INK_COLOR,
    )
    rotated = label_layer.rotate(90, resample=Image.Resampling.BICUBIC, expand=True)
    canvas.paste(
        rotated,
        (
            inner_right - rotated.width - right_padding,
            inner_bottom - rotated.height - bottom_padding,
        ),
        rotated,
    )


def _fit_wrapped_text(
    draw: ImageDraw.ImageDraw,
    text: str,
    max_width: int,
    max_height: int,
) -> tuple[str, ImageFont.FreeTypeFont | ImageFont.ImageFont]:
    for font_size in range(102, 37, -4):
        font = _load_font(font_size, bold=True)
        wrapped = _wrap_text(draw, text, font, max_width=max_width)
        bbox = draw.multiline_textbbox(
            (0, 0),
            wrapped,
            font=font,
            spacing=14,
            align="center",
        )
        width = bbox[2] - bbox[0]
        height = bbox[3] - bbox[1]
        if width <= max_width and height <= max_height:
            return wrapped, font

    fallback_font = _load_font(40, bold=True)
    return _wrap_text(draw, text, fallback_font, max_width=max_width), fallback_font


def _fit_single_line_font(
    draw: ImageDraw.ImageDraw,
    text: str,
    max_width: int,
    max_font_size: int,
    min_font_size: int,
    bold: bool,
) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    cleaned_text = " ".join(text.strip().upper().split()) or "LOCATION"
    for font_size in range(max_font_size, min_font_size - 1, -1):
        font = _load_font(font_size, bold=bold)
        bbox = draw.textbbox((0, 0), cleaned_text, font=font)
        if (bbox[2] - bbox[0]) <= max_width:
            return font
    return _load_font(min_font_size, bold=bold)


def _wrap_text(
    draw: ImageDraw.ImageDraw,
    text: str,
    font: ImageFont.FreeTypeFont | ImageFont.ImageFont,
    max_width: int,
) -> str:
    words = text.split()
    if not words:
        return ""

    lines: list[str] = []
    current_line = words[0]
    for word in words[1:]:
        candidate = f"{current_line} {word}"
        bbox = draw.textbbox((0, 0), candidate, font=font)
        if (bbox[2] - bbox[0]) <= max_width:
            current_line = candidate
        else:
            lines.append(current_line)
            current_line = word
    lines.append(current_line)
    return "\n".join(lines)


def _draw_arc_text(
    image: Image.Image,
    center: tuple[int, int],
    radius: int,
    text: str,
    font: ImageFont.FreeTypeFont | ImageFont.ImageFont,
    fill: tuple[int, int, int],
    start_angle: float,
    end_angle: float,
    rotation_offset: float = 90,
    reverse: bool = False,
) -> None:
    if not text:
        return

    if reverse:
        text = text[::-1]

    span = end_angle - start_angle
    angles = [
        start_angle + (span * index / max(len(text) - 1, 1))
        for index in range(len(text))
    ]
    for character, angle in zip(text, angles):
        if character == " ":
            continue

        glyph_box_size = max(140, int(getattr(font, "size", 24) * 4))
        char_layer = Image.new("RGBA", (glyph_box_size, glyph_box_size), (0, 0, 0, 0))
        char_draw = ImageDraw.Draw(char_layer)
        bbox = char_draw.textbbox((0, 0), character, font=font)
        text_width = bbox[2] - bbox[0]
        text_height = bbox[3] - bbox[1]
        char_draw.text(
            (
                (char_layer.width - text_width) / 2,
                (char_layer.height - text_height) / 2,
            ),
            character,
            font=font,
            fill=fill,
        )

        rotated = char_layer.rotate(
            angle + rotation_offset,
            resample=Image.Resampling.BICUBIC,
            expand=True,
        )
        radians = math.radians(angle)
        x_position = center[0] + math.cos(radians) * radius - (rotated.width / 2)
        y_position = center[1] + math.sin(radians) * radius - (rotated.height / 2)
        image.alpha_composite(rotated, (int(x_position), int(y_position)))


def _split_location_text(location_name: str) -> list[str]:
    cleaned = " ".join(location_name.strip().upper().replace(",", " ").split())
    if not cleaned:
        return ["LOCATION"]

    words = cleaned.split()
    if len(words) == 1:
        return [words[0]]
    if len(words) == 2:
        return words

    midpoint = math.ceil(len(words) / 2)
    return [" ".join(words[:midpoint]), " ".join(words[midpoint:])]


def _get_divider_y(inner_rect: tuple[int, int, int, int]) -> int:
    _, inner_top, _, inner_bottom = inner_rect
    return inner_top + int(round((inner_bottom - inner_top) * 0.49))


def _get_address_line_positions(
    inner_rect: tuple[int, int, int, int],
) -> list[int]:
    inner_left, _, _, _ = inner_rect
    return [inner_left + 665 + (index * 116) for index in range(5)]


def _normalize_color(value: str) -> tuple[int, int, int]:
    try:
        return ImageColor.getrgb(value)
    except ValueError:
        return ImageColor.getrgb("#f6d96a")


def _load_font(size: int, bold: bool) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    candidates = [
        "/System/Library/Fonts/Supplemental/Arial Bold.ttf" if bold else "/System/Library/Fonts/Supplemental/Arial.ttf",
        "/System/Library/Fonts/Supplemental/Helvetica.ttc",
        "DejaVuSans-Bold.ttf" if bold else "DejaVuSans.ttf",
    ]
    for candidate in candidates:
        try:
            return ImageFont.truetype(candidate, size=size)
        except OSError:
            continue
    return ImageFont.load_default()
