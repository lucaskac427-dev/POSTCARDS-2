from __future__ import annotations

from dataclasses import dataclass
import math

from PIL import Image, ImageChops, ImageColor, ImageDraw, ImageEnhance, ImageFilter, ImageFont, ImageStat


@dataclass(frozen=True)
class FrontPlacement:
    x: int
    y: int
    score: float
    rotation: float


@dataclass(frozen=True)
class FrontSloganEditPlan:
    edit_box: tuple[int, int, int, int]
    text_box: tuple[int, int, int, int]
    region_description: str
    theme: str
    estimated_rotation: float


@dataclass(frozen=True)
class SloganPlacementSettings:
    scale_pct: int = 78
    offset_x_pct: int = 0
    offset_y_pct: int = 0
    rotation_deg: float = 0.0
    warp_style: str = "None"
    warp_amount: int = 0
    text_spacing_pct: int = 0
    line_spacing_pct: int = 0


def render_slogan_wordmark(
    slogan_text: str,
    palette: tuple[str | tuple[int, int, int], str | tuple[int, int, int], str | tuple[int, int, int]],
    max_width: int,
    max_height: int,
) -> Image.Image:
    cleaned = " ".join(slogan_text.strip().split())
    if not cleaned:
        return Image.new("RGBA", (max(1, max_width), max(1, max_height)), (0, 0, 0, 0))

    color_1, color_2, color_3 = [_normalize_color(color) for color in palette]
    outline_color = (20, 24, 32, 255)
    shadow_color = (10, 10, 14, 160)
    highlight_color = (255, 255, 255, 120)

    dummy_image = Image.new("RGBA", (max_width, max_height), (0, 0, 0, 0))
    dummy_draw = ImageDraw.Draw(dummy_image)
    wrapped_text, font, stroke_width, line_spacing = _fit_wordmark_layout(
        dummy_draw,
        cleaned.upper(),
        max_width=max_width,
        max_height=max_height,
    )

    text_bbox = dummy_draw.multiline_textbbox(
        (0, 0),
        wrapped_text,
        font=font,
        align="center",
        spacing=line_spacing,
        stroke_width=stroke_width,
    )
    text_width = text_bbox[2] - text_bbox[0]
    text_height = text_bbox[3] - text_bbox[1]

    padding_x = max(30, stroke_width * 5)
    padding_y = max(24, stroke_width * 4)
    canvas_width = min(max_width, text_width + (padding_x * 2) + 20)
    canvas_height = min(max_height, text_height + (padding_y * 2) + 16)
    wordmark = Image.new("RGBA", (canvas_width, canvas_height), (0, 0, 0, 0))

    text_origin = (
        (canvas_width - text_width) / 2,
        (canvas_height - text_height) / 2 - (stroke_width * 0.4),
    )

    plate_left = max(6, int(text_origin[0] - padding_x * 0.42))
    plate_top = max(8, int(text_origin[1] - padding_y * 0.30))
    plate_right = min(canvas_width - 6, int(text_origin[0] + text_width + padding_x * 0.42))
    plate_bottom = min(canvas_height - 8, int(text_origin[1] + text_height + padding_y * 0.30))
    _draw_bubble_plate(
        wordmark,
        bounds=(plate_left, plate_top, plate_right, plate_bottom),
        palette=(color_1, color_2, color_3),
    )

    shadow_layer = Image.new("RGBA", wordmark.size, (0, 0, 0, 0))
    shadow_draw = ImageDraw.Draw(shadow_layer)
    shadow_draw.multiline_text(
        (text_origin[0] + stroke_width * 0.8, text_origin[1] + stroke_width * 0.95),
        wrapped_text,
        font=font,
        fill=shadow_color,
        align="center",
        spacing=line_spacing,
        stroke_width=stroke_width + 2,
        stroke_fill=(12, 12, 16, 90),
    )
    wordmark.alpha_composite(shadow_layer)

    fill_mask = Image.new("L", wordmark.size, 0)
    fill_mask_draw = ImageDraw.Draw(fill_mask)
    fill_mask_draw.multiline_text(
        text_origin,
        wrapped_text,
        font=font,
        fill=255,
        align="center",
        spacing=line_spacing,
    )

    outline_layer = Image.new("RGBA", wordmark.size, (0, 0, 0, 0))
    outline_draw = ImageDraw.Draw(outline_layer)
    outline_draw.multiline_text(
        text_origin,
        wrapped_text,
        font=font,
        fill=(255, 255, 255, 255),
        align="center",
        spacing=line_spacing,
        stroke_width=stroke_width,
        stroke_fill=outline_color,
    )
    wordmark.alpha_composite(outline_layer)

    gradient_fill = _build_vertical_gradient(
        wordmark.size,
        top_color=_lighten_color(color_1, 0.14),
        mid_color=_lighten_color(color_2, 0.08),
        bottom_color=_darken_color(color_3, 0.08),
    )
    gradient_fill.putalpha(fill_mask)
    wordmark.alpha_composite(gradient_fill)

    inner_gloss = Image.new("RGBA", wordmark.size, (0, 0, 0, 0))
    gloss_draw = ImageDraw.Draw(inner_gloss)
    gloss_draw.multiline_text(
        (text_origin[0], text_origin[1] - max(2, stroke_width // 3)),
        wrapped_text,
        font=font,
        fill=highlight_color,
        align="center",
        spacing=line_spacing,
        stroke_width=max(1, stroke_width // 3),
        stroke_fill=(255, 255, 255, 0),
    )
    wordmark.alpha_composite(inner_gloss)

    underline_layer = Image.new("RGBA", wordmark.size, (0, 0, 0, 0))
    underline_draw = ImageDraw.Draw(underline_layer)
    underline_width = max(90, int(canvas_width * 0.48))
    underline_height = max(12, stroke_width + 2)
    underline_left = (canvas_width - underline_width) / 2
    underline_top = min(
        canvas_height - underline_height - 8,
        text_origin[1] + text_height + max(8, stroke_width // 2),
    )
    underline_draw.rounded_rectangle(
        (
            underline_left,
            underline_top,
            underline_left + underline_width,
            underline_top + underline_height,
        ),
        radius=underline_height,
        fill=(*_darken_color(color_2, 0.05), 210),
    )
    underline_draw.rounded_rectangle(
        (
            underline_left + 10,
            underline_top + 2,
            underline_left + underline_width - 10,
            underline_top + underline_height - 4,
        ),
        radius=max(4, underline_height - 4),
        fill=(*_lighten_color(color_1, 0.20), 160),
    )
    wordmark.alpha_composite(underline_layer)
    _draw_sparkles(
        wordmark,
        bounds=(plate_left, plate_top, plate_right, plate_bottom),
        color=(*_lighten_color(color_1, 0.45), 255),
        shadow_color=(20, 24, 32, 255),
    )
    return wordmark


def apply_slogan_to_front_design(
    base_image: Image.Image,
    slogan_text: str,
    palette: tuple[str | tuple[int, int, int], str | tuple[int, int, int], str | tuple[int, int, int]],
    subject_hint: str = "",
) -> Image.Image:
    canvas = base_image.convert("RGBA")
    placement_choice: tuple[Image.Image, FrontPlacement] | None = None
    size_profiles = [
        (0.54, 0.21),
        (0.48, 0.19),
        (0.42, 0.17),
    ]

    for width_ratio, height_ratio in size_profiles:
        slogan_art = render_front_slogan_art(
            canvas,
            slogan_text,
            palette=palette,
            subject_hint=subject_hint,
            max_width=int(canvas.width * width_ratio),
            max_height=int(canvas.height * height_ratio),
        )
        if slogan_art.getbbox() is None:
            continue
        placement = _find_best_front_placement(canvas, slogan_art)
        size_bonus = (slogan_art.width * slogan_art.height) / float(canvas.width * canvas.height)
        placement = FrontPlacement(
            x=placement.x,
            y=placement.y,
            score=placement.score - (size_bonus * 18.0),
            rotation=placement.rotation,
        )
        if placement_choice is None or placement.score < placement_choice[1].score:
            placement_choice = (slogan_art, placement)

    if placement_choice is None:
        return canvas.convert("RGB")

    slogan_art, placement = placement_choice
    if abs(placement.rotation) > 0.1:
        placed_art = slogan_art.rotate(
            placement.rotation,
            resample=Image.Resampling.BICUBIC,
            expand=True,
        )
        x_position = int(max(12, min(canvas.width - placed_art.width - 12, placement.x - ((placed_art.width - slogan_art.width) / 2))))
        y_position = int(max(12, min(canvas.height - placed_art.height - 12, placement.y - ((placed_art.height - slogan_art.height) / 2))))
    else:
        placed_art = slogan_art
        x_position = placement.x
        y_position = placement.y

    glow = placed_art.copy().filter(ImageFilter.GaussianBlur(radius=max(8, placed_art.width // 80)))
    glow.putalpha(glow.getchannel("A").point(lambda value: min(120, int(value * 0.40))))
    canvas.alpha_composite(glow, dest=(x_position - 2, y_position + 10))
    canvas.alpha_composite(placed_art, dest=(x_position, y_position))
    return canvas.convert("RGB")


def plan_front_slogan_edit(
    base_image: Image.Image,
    slogan_text: str,
    palette: tuple[str | tuple[int, int, int], str | tuple[int, int, int], str | tuple[int, int, int]],
    subject_hint: str = "",
) -> FrontSloganEditPlan | None:
    canvas = base_image.convert("RGB")
    cleaned = " ".join(slogan_text.strip().split())
    if not cleaned:
        return None

    placement_choice: tuple[Image.Image, FrontPlacement] | None = None
    size_profiles = [
        (0.66, 0.28),
        (0.60, 0.25),
        (0.54, 0.22),
    ]

    for width_ratio, height_ratio in size_profiles:
        slogan_art = render_front_slogan_art(
            canvas,
            cleaned,
            palette=palette,
            subject_hint=subject_hint,
            max_width=int(canvas.width * width_ratio),
            max_height=int(canvas.height * height_ratio),
        )
        if slogan_art.getbbox() is None:
            continue

        placement = _find_best_front_placement(canvas, slogan_art)
        size_bonus = (slogan_art.width * slogan_art.height) / float(canvas.width * canvas.height)
        placement = FrontPlacement(
            x=placement.x,
            y=placement.y,
            score=placement.score - (size_bonus * 22.0),
            rotation=placement.rotation,
        )
        if placement_choice is None or placement.score < placement_choice[1].score:
            placement_choice = (slogan_art, placement)

    if placement_choice is None:
        fallback_box = (
            int(canvas.width * 0.16),
            int(canvas.height * 0.10),
            int(canvas.width * 0.84),
            int(canvas.height * 0.26),
        )
        return FrontSloganEditPlan(
            edit_box=fallback_box,
            text_box=fallback_box,
            region_description="upper center negative space",
            theme=_detect_theme(subject_hint),
            estimated_rotation=0.0,
        )

    slogan_art, placement = placement_choice
    text_box = (
        placement.x,
        placement.y,
        placement.x + slogan_art.width,
        placement.y + slogan_art.height,
    )
    pad_x = max(28, int(slogan_art.width * 0.10))
    pad_top = max(24, int(slogan_art.height * 0.20))
    pad_bottom = max(28, int(slogan_art.height * 0.24))
    edit_box = (
        max(14, text_box[0] - pad_x),
        max(14, text_box[1] - pad_top),
        min(canvas.width - 14, text_box[2] + pad_x),
        min(canvas.height - 14, text_box[3] + pad_bottom),
    )
    return FrontSloganEditPlan(
        edit_box=edit_box,
        text_box=text_box,
        region_description=_describe_region(edit_box, canvas.size),
        theme=_detect_theme(subject_hint),
        estimated_rotation=placement.rotation,
    )


def create_front_slogan_edit_mask(
    image_size: tuple[int, int],
    plan: FrontSloganEditPlan,
) -> Image.Image:
    width, height = image_size
    mask_alpha = Image.new("L", (width, height), 255)
    draw = ImageDraw.Draw(mask_alpha)
    left, top, right, bottom = plan.edit_box
    corner_radius = max(30, min(right - left, bottom - top) // 6)
    draw.rounded_rectangle(
        (left, top, right, bottom),
        radius=corner_radius,
        fill=0,
    )
    feather_radius = max(12, min(width, height) // 80)
    mask_alpha = mask_alpha.filter(ImageFilter.GaussianBlur(radius=feather_radius))

    mask_image = Image.new("RGBA", (width, height), (255, 255, 255, 255))
    mask_image.putalpha(mask_alpha)
    return mask_image


def create_front_slogan_edit_preview(
    base_image: Image.Image,
    plan: FrontSloganEditPlan | None,
) -> Image.Image:
    preview = base_image.convert("RGBA")
    if plan is None:
        return preview.convert("RGB")

    overlay = Image.new("RGBA", preview.size, (0, 0, 0, 0))
    draw = ImageDraw.Draw(overlay)
    left, top, right, bottom = plan.edit_box
    draw.rounded_rectangle(
        (left, top, right, bottom),
        radius=max(24, min(right - left, bottom - top) // 6),
        fill=(112, 230, 255, 58),
        outline=(112, 230, 255, 210),
        width=max(3, preview.width // 220),
    )

    text_left, text_top, text_right, text_bottom = plan.text_box
    draw.rounded_rectangle(
        (text_left, text_top, text_right, text_bottom),
        radius=max(18, min(text_right - text_left, text_bottom - text_top) // 8),
        outline=(255, 180, 84, 220),
        width=max(2, preview.width // 260),
    )
    preview.alpha_composite(overlay)
    return preview.convert("RGB")


def build_front_slogan_edit_prompt(
    slogan_text: str,
    palette: tuple[str | tuple[int, int, int], str | tuple[int, int, int], str | tuple[int, int, int]],
    subject_hint: str,
    plan: FrontSloganEditPlan,
) -> str:
    cleaned = " ".join(slogan_text.strip().split())
    palette_text = ", ".join(_format_color_for_prompt(color) for color in palette)
    theme_guidance = _theme_prompt_guidance(plan.theme)

    instructions = [
        "Use the provided postcard artwork as the base image.",
        "Preserve the existing composition, subject, scenery, lighting, rendering style, and all artwork outside the masked edit area.",
        f'In the masked area only, integrate the slogan "{cleaned}" directly into the illustration so it feels like original souvenir title art that belongs in the scene.',
        "Do not place a sticker, flat label, textbox, caption strip, translucent banner, or generic text overlay on top of the art.",
        f"Place the slogan naturally in the {plan.region_description} and blend it into the image with dimensional illustration detail, shadows, highlights, texture, and color harmony.",
        "Keep the full slogan comfortably inside the artwork with strong safe margins from the top edge and all outer borders. Do not crop or let the title touch the edge of the postcard.",
        theme_guidance,
        f"Use the postcard palette as anchors: {palette_text}.",
        "The slogan may be arranged on one or two lines if that improves the composition.",
        "Keep the main subject untouched and fully readable. Make minimal changes outside the slogan treatment.",
        "Avoid plain typography, faded text, thin lettering, handwriting, stickers, or modern UI labels.",
    ]

    cleaned_hint = " ".join(subject_hint.strip().split())
    if cleaned_hint:
        instructions.insert(
            4,
            f"Match the subject and mood of the artwork: {cleaned_hint}.",
        )

    return "\n".join(instructions)


def build_slogan_graphic_prompt(
    slogan_text: str,
    palette: tuple[str | tuple[int, int, int], str | tuple[int, int, int], str | tuple[int, int, int]],
    subject_hint: str,
    layout_mode: str = "Auto",
    letter_spacing: str = "Regular",
    text_spacing_value: int = 0,
    line_spacing_value: int = 0,
) -> str:
    cleaned = " ".join(slogan_text.strip().split())
    palette_text = ", ".join(_format_color_for_prompt(color) for color in palette)
    theme = _detect_theme(subject_hint)
    theme_guidance = _theme_prompt_guidance(theme)
    subject_line = " ".join(subject_hint.strip().split())

    instructions = [
        f'Create a custom souvenir postcard slogan design that contains only the exact words "{cleaned.upper()}".',
        "Transparent background. No scene, no sky, no landscape, no animal body, no postcard, no sign, no banner, no sticker backing, no border frame, and no extra objects.",
        "Only create the stylized lettering artwork itself, with generous transparent padding around it so no part of the title is cropped.",
        "Make the slogan feel bold, premium, playful, dimensional, and retail-ready for a souvenir postcard.",
        theme_guidance,
        f"Use these palette anchors: {palette_text}.",
        "Do not include any extra words, punctuation changes, or decorative scene elements behind the text.",
        "The full phrase must be fully visible inside the canvas with clean edges.",
    ]
    if subject_line:
        instructions.insert(4, f"Match the visual vibe of this subject: {subject_line}.")
    instructions.append(_layout_mode_prompt_guidance(layout_mode))
    instructions.append(_letter_spacing_prompt_guidance(letter_spacing))
    instructions.append(_numeric_text_spacing_prompt_guidance(text_spacing_value))
    instructions.append(_numeric_line_spacing_prompt_guidance(line_spacing_value))
    return "\n".join(instructions)


def prepare_slogan_art_for_overlay(
    slogan_art: Image.Image,
    max_width: int,
    max_height: int,
) -> Image.Image:
    working = slogan_art.convert("RGBA")
    alpha = working.getchannel("A")
    bbox = alpha.getbbox()
    if bbox is not None:
        working = working.crop(bbox)

    if _needs_white_background_key(working):
        working = _remove_white_background(working)
        alpha = working.getchannel("A")
        bbox = alpha.getbbox()
        if bbox is not None:
            working = working.crop(bbox)

    if working.width <= max_width and working.height <= max_height:
        return working

    scale = min(max_width / float(working.width), max_height / float(working.height))
    return working.resize(
        (
            max(1, int(round(working.width * scale))),
            max(1, int(round(working.height * scale))),
        ),
        Image.Resampling.LANCZOS,
    )


def compose_slogan_on_front(
    base_image: Image.Image,
    slogan_art: Image.Image,
    plan: FrontSloganEditPlan,
    placement: SloganPlacementSettings | None = None,
    movement_bounds: tuple[int, int, int, int] | None = None,
) -> Image.Image:
    # Preserve alpha when the base already has it (stickers come in as
    # RGBA with a transparent backdrop and must stay transparent through
    # this composite — collapsing to RGB at the end would flatten the
    # transparent pixels onto BLACK).
    base_has_alpha = base_image.mode in ("RGBA", "LA") or (
        base_image.mode == "P" and "transparency" in base_image.info
    )
    canvas = base_image.convert("RGBA")
    safe_box = get_front_slogan_safe_box(plan)
    resolved_movement_bounds = movement_bounds or (
        max(18, int(canvas.width * 0.02)),
        max(18, int(canvas.height * 0.02)),
        canvas.width - max(18, int(canvas.width * 0.02)),
        canvas.height - max(18, int(canvas.height * 0.02)),
    )
    prepared_art = transform_slogan_art(
        slogan_art,
        max_width=max(180, resolved_movement_bounds[2] - resolved_movement_bounds[0]),
        max_height=max(160, resolved_movement_bounds[3] - resolved_movement_bounds[1]),
        placement=placement or SloganPlacementSettings(),
    )
    paste_x, paste_y = compute_art_position_in_box(
        safe_box,
        prepared_art.size,
        placement or SloganPlacementSettings(),
        movement_bounds=resolved_movement_bounds,
    )
    alpha_composite_unbounded(canvas, prepared_art, (paste_x, paste_y))
    return canvas if base_has_alpha else canvas.convert("RGB")


def get_front_slogan_safe_box(
    plan: FrontSloganEditPlan,
) -> tuple[int, int, int, int]:
    return _inset_box(
        plan.edit_box,
        inset_x=max(34, (plan.edit_box[2] - plan.edit_box[0]) // 14),
        inset_y=max(30, (plan.edit_box[3] - plan.edit_box[1]) // 10),
    )


def transform_slogan_art(
    slogan_art: Image.Image,
    max_width: int,
    max_height: int,
    placement: SloganPlacementSettings,
) -> Image.Image:
    working = prepare_slogan_art_for_overlay(
        slogan_art,
        max_width=max(60, max_width * 4),
        max_height=max(60, max_height * 4),
    )

    base_fit_scale = min(
        max_width / float(max(1, working.width)),
        max_height / float(max(1, working.height)),
    )
    desired_multiplier = max(0.01, placement.scale_pct / 100.0)
    target_scale = max(0.05, base_fit_scale * desired_multiplier)
    resized = working.resize(
        (
            max(1, int(round(working.width * target_scale))),
            max(1, int(round(working.height * target_scale))),
        ),
        Image.Resampling.LANCZOS,
    )

    text_spacing_multiplier = max(0.01, 1.0 + (placement.text_spacing_pct / 100.0))
    line_spacing_multiplier = max(0.01, 1.0 + (placement.line_spacing_pct / 100.0))
    if abs(text_spacing_multiplier - 1.0) > 0.001 or abs(line_spacing_multiplier - 1.0) > 0.001:
        resized = resized.resize(
            (
                max(1, int(round(resized.width * text_spacing_multiplier))),
                max(1, int(round(resized.height * line_spacing_multiplier))),
            ),
            Image.Resampling.LANCZOS,
        )

    warped = apply_warp_effect(
        resized,
        placement.warp_style,
        placement.warp_amount,
    )
    if abs(placement.rotation_deg) > 0.1:
        warped = warped.rotate(
            placement.rotation_deg,
            resample=Image.Resampling.BICUBIC,
            expand=True,
        )

    bbox = warped.getbbox()
    if bbox is not None:
        warped = warped.crop(bbox)

    return warped


def alpha_composite_unbounded(
    canvas: Image.Image,
    overlay: Image.Image,
    position: tuple[int, int],
) -> None:
    overlay_rgba = overlay.convert("RGBA")
    paste_x, paste_y = position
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
    visible_overlay = overlay_rgba.crop((crop_left, crop_top, crop_right, crop_bottom))
    canvas.paste(visible_overlay, (visible_left, visible_top), visible_overlay)


def compute_art_position_in_box(
    box: tuple[int, int, int, int],
    art_size: tuple[int, int],
    placement: SloganPlacementSettings,
    movement_bounds: tuple[int, int, int, int] | None = None,
) -> tuple[int, int]:
    left, top, right, bottom = box
    art_width, art_height = art_size
    movement_left, movement_top, movement_right, movement_bottom = movement_bounds or box

    default_x = left + ((right - left - art_width) / 2.0)
    default_y = top + ((bottom - top - art_height) / 2.0)

    x_travel = max(40.0, (movement_right - movement_left) / 2.0)
    y_travel = max(40.0, (movement_bottom - movement_top) / 2.0)
    x_shift = (placement.offset_x_pct / 100.0) * x_travel
    y_shift = (placement.offset_y_pct / 100.0) * y_travel

    x_position = int(round(default_x + x_shift))
    y_position = int(round(default_y + y_shift))

    return x_position, y_position


def placement_from_click(
    box: tuple[int, int, int, int],
    art_size: tuple[int, int],
    click_x: int,
    click_y: int,
    movement_bounds: tuple[int, int, int, int] | None = None,
) -> tuple[int, int]:
    left, top, right, bottom = box
    art_width, art_height = art_size
    movement_left, movement_top, movement_right, movement_bottom = movement_bounds or box

    default_left = left + ((right - left - art_width) / 2.0)
    default_top = top + ((bottom - top - art_height) / 2.0)

    desired_left = int(round(click_x - (art_width / 2.0)))
    desired_top = int(round(click_y - (art_height / 2.0)))

    x_travel = max(40.0, (movement_right - movement_left) / 2.0)
    y_travel = max(40.0, (movement_bottom - movement_top) / 2.0)

    offset_x = int(round(((desired_left - default_left) / x_travel) * 100.0))
    offset_y = int(round(((desired_top - default_top) / y_travel) * 100.0))
    return (offset_x, offset_y)


def render_front_slogan_art(
    base_image: Image.Image,
    slogan_text: str,
    palette: tuple[str | tuple[int, int, int], str | tuple[int, int, int], str | tuple[int, int, int]],
    subject_hint: str,
    max_width: int,
    max_height: int,
) -> Image.Image:
    cleaned = " ".join(slogan_text.strip().split())
    if not cleaned:
        return Image.new("RGBA", (max(1, max_width), max(1, max_height)), (0, 0, 0, 0))

    color_1, color_2, color_3 = [_normalize_color(color) for color in palette]
    theme = _detect_theme(subject_hint)
    lines = _build_front_lines(cleaned.upper())
    layout = _fit_front_layout(lines, max_width=max_width, max_height=max_height)
    if layout is None:
        return Image.new("RGBA", (max(1, max_width), max(1, max_height)), (0, 0, 0, 0))

    line_specs, total_width, total_height = layout
    padding_x = max(16, int(total_width * 0.06))
    padding_y = max(12, int(total_height * 0.07))
    canvas_width = min(max_width, total_width + (padding_x * 2))
    canvas_height = min(max_height, total_height + (padding_y * 2))
    art = Image.new("RGBA", (canvas_width, canvas_height), (0, 0, 0, 0))

    texture_size = (max(300, canvas_width * 2), max(220, canvas_height * 2))
    texture = _build_texture_fill(
        base_image,
        texture_size,
        (color_1, color_2, color_3),
        theme,
    )

    start_y = (canvas_height - total_height) / 2
    for line_text, font, stroke_width, line_height, y_offset in line_specs:
        line_bbox = ImageDraw.Draw(art).textbbox(
            (0, 0),
            line_text,
            font=font,
            stroke_width=stroke_width,
        )
        line_width = line_bbox[2] - line_bbox[0]
        origin_x = int((canvas_width - line_width) / 2)
        origin_y = int(start_y + y_offset)
        _draw_front_line(
            art,
            line_text=line_text,
            font=font,
            stroke_width=stroke_width,
            origin=(origin_x, origin_y),
            texture=texture,
            palette=(color_1, color_2, color_3),
            theme=theme,
        )

    text_bounds = _compute_non_transparent_bounds(art)
    if text_bounds:
        _draw_front_theme_accents(
            art,
            bounds=text_bounds,
            palette=(color_1, color_2, color_3),
            theme=theme,
        )
    return art


def _draw_front_line(
    art: Image.Image,
    line_text: str,
    font: ImageFont.FreeTypeFont | ImageFont.ImageFont,
    stroke_width: int,
    origin: tuple[int, int],
    texture: Image.Image,
    palette: tuple[tuple[int, int, int], tuple[int, int, int], tuple[int, int, int]],
    theme: str,
) -> None:
    draw = ImageDraw.Draw(art)
    outline_color = (20, 24, 32, 255)
    cream_outline = (250, 246, 232, 240)
    shadow_fill = (*_darken_color(palette[2], 0.55), 180)
    x_origin, y_origin = origin

    shadow_layer = Image.new("RGBA", art.size, (0, 0, 0, 0))
    shadow_draw = ImageDraw.Draw(shadow_layer)
    shadow_draw.text(
        (x_origin + stroke_width, y_origin + int(stroke_width * 1.1)),
        line_text,
        font=font,
        fill=shadow_fill,
        stroke_width=stroke_width + 2,
        stroke_fill=(*_darken_color(palette[2], 0.62), 210),
    )
    shadow_layer = shadow_layer.filter(ImageFilter.GaussianBlur(radius=max(2, stroke_width // 2)))
    art.alpha_composite(shadow_layer)

    outer_outline = Image.new("RGBA", art.size, (0, 0, 0, 0))
    ImageDraw.Draw(outer_outline).text(
        (x_origin, y_origin),
        line_text,
        font=font,
        fill=(255, 255, 255, 255),
        stroke_width=stroke_width + 2,
        stroke_fill=outline_color,
    )
    art.alpha_composite(outer_outline)

    inner_outline = Image.new("RGBA", art.size, (0, 0, 0, 0))
    ImageDraw.Draw(inner_outline).text(
        (x_origin, y_origin),
        line_text,
        font=font,
        fill=cream_outline,
        stroke_width=max(2, stroke_width // 2),
        stroke_fill=cream_outline,
    )
    art.alpha_composite(inner_outline)

    fill_mask = Image.new("L", art.size, 0)
    ImageDraw.Draw(fill_mask).text(
        (x_origin, y_origin),
        line_text,
        font=font,
        fill=255,
    )

    line_texture = texture.crop((0, 0, art.width, art.height))
    fill_layer = Image.new("RGBA", art.size, (0, 0, 0, 0))
    fill_layer.alpha_composite(line_texture)

    gradient_overlay = _build_vertical_gradient(
        art.size,
        top_color=_lighten_color(palette[0], 0.28),
        mid_color=_lighten_color(palette[1], 0.15),
        bottom_color=_darken_color(palette[2], 0.06),
    )
    gradient_overlay.putalpha(fill_mask.point(lambda value: min(120, value)))
    fill_layer.alpha_composite(gradient_overlay)

    pattern_overlay = _build_theme_pattern(art.size, theme, palette)
    pattern_overlay.putalpha(fill_mask.point(lambda value: min(110, value)))
    fill_layer.alpha_composite(pattern_overlay)

    fill_layer.putalpha(fill_mask)
    art.alpha_composite(fill_layer)

    gloss_layer = Image.new("RGBA", art.size, (0, 0, 0, 0))
    ImageDraw.Draw(gloss_layer).text(
        (x_origin, y_origin - max(2, stroke_width // 3)),
        line_text,
        font=font,
        fill=(255, 255, 255, 155),
        stroke_width=max(1, stroke_width // 3),
        stroke_fill=(255, 255, 255, 0),
    )
    art.alpha_composite(gloss_layer)


def _fit_front_layout(
    lines: list[str],
    max_width: int,
    max_height: int,
) -> tuple[list[tuple[str, ImageFont.FreeTypeFont | ImageFont.ImageFont, int, int, int]], int, int] | None:
    probe = Image.new("RGBA", (max_width, max_height), (0, 0, 0, 0))
    draw = ImageDraw.Draw(probe)
    line_count = len(lines)
    for base_size in range(min(max_height, max_width // 3), 28, -4):
        if line_count == 1:
            size_plan = [base_size]
        else:
            size_plan = [max(30, int(base_size * 0.62)), base_size]

        line_specs: list[tuple[str, ImageFont.FreeTypeFont | ImageFont.ImageFont, int, int, int]] = []
        widths: list[int] = []
        heights: list[int] = []
        for line_text, size in zip(lines, size_plan):
            font = _load_display_font(size)
            stroke_width = max(4, int(size * 0.09))
            bbox = draw.textbbox((0, 0), line_text, font=font, stroke_width=stroke_width)
            widths.append(bbox[2] - bbox[0])
            heights.append(bbox[3] - bbox[1])
            line_specs.append((line_text, font, stroke_width, bbox[3] - bbox[1], 0))

        gap = max(4, int(base_size * 0.06))
        total_height = sum(heights) + (gap * (line_count - 1))
        total_width = max(widths)
        if total_width <= max_width and total_height <= max_height:
            y_offset = 0
            adjusted_specs: list[tuple[str, ImageFont.FreeTypeFont | ImageFont.ImageFont, int, int, int]] = []
            for spec, height in zip(line_specs, heights):
                adjusted_specs.append((spec[0], spec[1], spec[2], spec[3], y_offset))
                y_offset += height + gap
            return adjusted_specs, total_width, total_height
    return None


def _build_front_lines(text: str) -> list[str]:
    words = text.split()
    if len(words) <= 2:
        return [text]
    if len(words) == 3:
        return [" ".join(words[:2]), words[2]]
    if len(words) == 4:
        return [" ".join(words[:3]), words[3]]
    midpoint = math.ceil(len(words) / 2)
    return [" ".join(words[:midpoint]), " ".join(words[midpoint:])]


def _build_texture_fill(
    base_image: Image.Image,
    size: tuple[int, int],
    palette: tuple[tuple[int, int, int], tuple[int, int, int], tuple[int, int, int]],
    theme: str,
) -> Image.Image:
    crop = _extract_texture_crop(base_image.convert("RGB"), theme)
    texture = crop.resize(size, Image.Resampling.LANCZOS).convert("RGBA")
    texture = ImageEnhance.Color(texture).enhance(1.20)
    texture = ImageEnhance.Contrast(texture).enhance(1.18)
    tint_layer = _build_horizontal_gradient(
        size,
        left_color=_lighten_color(palette[0], 0.08),
        right_color=_lighten_color(palette[1], 0.12),
        alpha=90,
    )
    texture.alpha_composite(tint_layer)
    return texture


def _extract_texture_crop(base_image: Image.Image, theme: str) -> Image.Image:
    width, height = base_image.size
    if theme == "reptile":
        crop_box = (
            int(width * 0.18),
            int(height * 0.30),
            int(width * 0.78),
            int(height * 0.88),
        )
    elif theme == "aquatic":
        crop_box = (
            int(width * 0.16),
            int(height * 0.34),
            int(width * 0.84),
            int(height * 0.92),
        )
    else:
        crop_box = (
            int(width * 0.18),
            int(height * 0.24),
            int(width * 0.82),
            int(height * 0.86),
        )
    return base_image.crop(crop_box)


def _build_theme_pattern(
    size: tuple[int, int],
    theme: str,
    palette: tuple[tuple[int, int, int], tuple[int, int, int], tuple[int, int, int]],
) -> Image.Image:
    overlay = Image.new("RGBA", size, (0, 0, 0, 0))
    draw = ImageDraw.Draw(overlay)
    width, height = size
    accent = (*_darken_color(palette[2], 0.20), 120)
    highlight = (*_lighten_color(palette[1], 0.22), 90)

    if theme == "reptile":
        scale_width = max(18, width // 12)
        scale_height = max(16, height // 7)
        for y_position in range(-scale_height // 2, height + scale_height, scale_height):
            x_offset = 0 if (y_position // scale_height) % 2 == 0 else scale_width // 2
            for x_position in range(-scale_width, width + scale_width, scale_width):
                left = x_position + x_offset
                top = y_position
                draw.arc(
                    (left, top, left + scale_width, top + scale_height),
                    start=180,
                    end=360,
                    fill=accent,
                    width=max(2, scale_width // 10),
                )
                draw.arc(
                    (left + 4, top + 4, left + scale_width - 4, top + scale_height - 4),
                    start=180,
                    end=330,
                    fill=highlight,
                    width=max(1, scale_width // 14),
                )
        return overlay

    if theme == "aquatic":
        wave_spacing = max(18, height // 6)
        amplitude = max(10, height // 12)
        for index, y_base in enumerate(range(0, height + wave_spacing, wave_spacing)):
            points: list[tuple[float, float]] = []
            for x_position in range(-20, width + 24, 14):
                wave = math.sin((x_position / 48.0) + (index * 0.7)) * amplitude
                points.append((x_position, y_base + wave))
            draw.line(points, fill=accent, width=max(2, height // 22))
            shifted_points = [(x, y + max(4, height // 28)) for x, y in points]
            draw.line(shifted_points, fill=highlight, width=max(1, height // 30))
        return overlay

    stripe_width = max(24, width // 10)
    for x_position in range(-height, width + height, stripe_width):
        draw.line(
            (x_position, 0, x_position + height, height),
            fill=accent,
            width=max(8, stripe_width // 3),
        )
    return overlay


def _draw_front_theme_accents(
    image: Image.Image,
    bounds: tuple[int, int, int, int],
    palette: tuple[tuple[int, int, int], tuple[int, int, int], tuple[int, int, int]],
    theme: str,
) -> None:
    left, top, right, bottom = bounds
    accent_layer = Image.new("RGBA", image.size, (0, 0, 0, 0))
    draw = ImageDraw.Draw(accent_layer)
    accent = (*_lighten_color(palette[1], 0.28), 220)
    shadow = (*_darken_color(palette[2], 0.35), 180)

    if theme == "reptile":
        tooth_width = max(18, (right - left) // 12)
        baseline = bottom + max(8, (bottom - top) // 18)
        for index in range(3):
            x_start = right - ((index + 1) * tooth_width * 2)
            points = [
                (x_start, baseline),
                (x_start + tooth_width, baseline - tooth_width),
                (x_start + (tooth_width * 2), baseline),
            ]
            draw.polygon(points, fill=shadow)
            draw.polygon(
                [
                    (x_start + 3, baseline - 2),
                    (x_start + tooth_width, baseline - tooth_width + 4),
                    (x_start + (tooth_width * 2) - 3, baseline - 2),
                ],
                fill=accent,
            )
    elif theme == "aquatic":
        center_y = bottom + max(14, (bottom - top) // 14)
        points: list[tuple[float, float]] = []
        for x_position in range(left + 10, right - 10, 14):
            wave = math.sin((x_position - left) / 38.0) * max(10, (bottom - top) // 10)
            points.append((x_position, center_y + wave))
        draw.line(points, fill=shadow, width=max(6, (bottom - top) // 16))
        shifted = [(x, y - max(4, (bottom - top) // 24)) for x, y in points]
        draw.line(shifted, fill=accent, width=max(4, (bottom - top) // 22))
    else:
        _draw_sparkles(
            accent_layer,
            bounds=bounds,
            color=accent,
            shadow_color=shadow,
        )

    image.alpha_composite(accent_layer)


def _find_best_front_placement(base_image: Image.Image, slogan_art: Image.Image) -> FrontPlacement:
    analysis = base_image.convert("RGB")
    edge_map = analysis.convert("L").filter(ImageFilter.FIND_EDGES).filter(ImageFilter.GaussianBlur(radius=2))
    hsv_image = analysis.convert("HSV")
    grayscale = analysis.convert("L")

    padding_x = max(22, slogan_art.width // 11)
    padding_y = max(18, slogan_art.height // 10)
    margin_x = max(34, int(base_image.width * 0.08))
    margin_y = max(74, int(base_image.height * 0.16))
    x_fractions = [0.12, 0.22, 0.34, 0.48]
    y_fractions = [0.18, 0.24, 0.32, 0.58, 0.72]
    best: FrontPlacement | None = None

    for y_fraction in y_fractions:
        y_position = int(round(y_fraction * base_image.height))
        for x_fraction in x_fractions:
            x_position = int(round(x_fraction * base_image.width))
            x_position = min(max(margin_x, x_position), base_image.width - slogan_art.width - margin_x)
            y_position = min(max(margin_y, y_position), base_image.height - slogan_art.height - margin_y)
            score = _score_candidate_region(
                edge_map=edge_map,
                hsv_image=hsv_image,
                grayscale=grayscale,
                x_position=x_position,
                y_position=y_position,
                width=slogan_art.width,
                height=slogan_art.height,
                padding_x=padding_x,
                padding_y=padding_y,
                canvas_size=base_image.size,
            )
            rotation = _rotation_for_position(
                x_position=x_position,
                y_position=y_position,
                art_size=slogan_art.size,
                canvas_size=base_image.size,
            )
            candidate = FrontPlacement(
                x=x_position,
                y=y_position,
                score=score,
                rotation=rotation,
            )
            if best is None or candidate.score < best.score:
                best = candidate

    if best is None:
        fallback_x = max(margin_x, (base_image.width - slogan_art.width) // 2)
        fallback_y = max(margin_y, int(base_image.height * 0.22))
        return FrontPlacement(fallback_x, fallback_y, 999.0, 0.0)
    return best


def extract_front_slogan_art(
    base_image: Image.Image,
    generated_image: Image.Image,
    plan: FrontSloganEditPlan | None = None,
) -> Image.Image | None:
    base_rgb = base_image.convert("RGB")
    generated_rgba = generated_image.convert("RGBA")

    if base_rgb.size != generated_rgba.size:
        base_rgb = base_rgb.resize(generated_rgba.size, Image.Resampling.LANCZOS)

    diff = ImageChops.difference(generated_rgba.convert("RGB"), base_rgb)
    diff_luma = ImageEnhance.Contrast(diff.convert("L")).enhance(2.1)
    alpha = diff_luma.point(
        lambda value: 0 if value < 10 else min(255, int((value - 10) * 8.5))
    )
    alpha = alpha.filter(ImageFilter.MaxFilter(7))
    alpha = alpha.filter(ImageFilter.GaussianBlur(radius=2))

    if plan is not None:
        region_mask = Image.new("L", generated_rgba.size, 0)
        region_draw = ImageDraw.Draw(region_mask)
        left, top, right, bottom = plan.edit_box
        region_draw.rounded_rectangle(
            (left, top, right, bottom),
            radius=max(24, min(right - left, bottom - top) // 6),
            fill=255,
        )
        alpha = ImageChops.multiply(alpha, region_mask)

    bbox = alpha.getbbox()
    if bbox is None:
        return None

    margin_x = max(12, (bbox[2] - bbox[0]) // 16)
    margin_y = max(10, (bbox[3] - bbox[1]) // 14)
    crop_box = (
        max(0, bbox[0] - margin_x),
        max(0, bbox[1] - margin_y),
        min(generated_rgba.width, bbox[2] + margin_x),
        min(generated_rgba.height, bbox[3] + margin_y),
    )
    extracted = generated_rgba.crop(crop_box)
    extracted_alpha = alpha.crop(crop_box)
    extracted.putalpha(extracted_alpha)

    trimmed_box = extracted.getbbox()
    if trimmed_box is not None:
        trimmed = extracted.crop(trimmed_box)
        if (
            plan is None
            or (
                trimmed.width >= int((plan.text_box[2] - plan.text_box[0]) * 0.82)
                and trimmed.height >= int((plan.text_box[3] - plan.text_box[1]) * 0.82)
            )
        ):
            return trimmed

    if plan is None:
        return None

    snapshot_margin_x = max(18, (plan.edit_box[2] - plan.edit_box[0]) // 18)
    snapshot_margin_y = max(14, (plan.edit_box[3] - plan.edit_box[1]) // 14)
    snapshot_box = (
        max(0, plan.edit_box[0] - snapshot_margin_x),
        max(0, plan.edit_box[1] - snapshot_margin_y),
        min(generated_rgba.width, plan.edit_box[2] + snapshot_margin_x),
        min(generated_rgba.height, plan.edit_box[3] + snapshot_margin_y),
    )
    snapshot = generated_rgba.crop(snapshot_box)
    snapshot_mask = Image.new("L", snapshot.size, 0)
    snapshot_draw = ImageDraw.Draw(snapshot_mask)
    snapshot_draw.rounded_rectangle(
        (0, 0, snapshot.width, snapshot.height),
        radius=max(18, min(snapshot.width, snapshot.height) // 10),
        fill=255,
    )
    snapshot_mask = snapshot_mask.filter(ImageFilter.GaussianBlur(radius=2))
    snapshot.putalpha(snapshot_mask)
    return snapshot


def _score_candidate_region(
    edge_map: Image.Image,
    hsv_image: Image.Image,
    grayscale: Image.Image,
    x_position: int,
    y_position: int,
    width: int,
    height: int,
    padding_x: int,
    padding_y: int,
    canvas_size: tuple[int, int],
) -> float:
    left = max(0, x_position - padding_x)
    top = max(0, y_position - padding_y)
    right = min(canvas_size[0], x_position + width + padding_x)
    bottom = min(canvas_size[1], y_position + height + padding_y)

    edge_crop = edge_map.crop((left, top, right, bottom))
    edge_mean = ImageStat.Stat(edge_crop).mean[0] / 255.0

    saturation_crop = hsv_image.crop((left, top, right, bottom)).split()[1]
    saturation_mean = ImageStat.Stat(saturation_crop).mean[0] / 255.0

    gray_crop = grayscale.crop((left, top, right, bottom))
    gray_stats = ImageStat.Stat(gray_crop)
    brightness_mean = gray_stats.mean[0] / 255.0
    brightness_std = gray_stats.stddev[0] / 255.0

    region_center_x = x_position + (width / 2)
    region_center_y = y_position + (height / 2)
    canvas_center_x = canvas_size[0] / 2

    normalized_x = abs(region_center_x - canvas_center_x) / canvas_center_x
    normalized_y = region_center_y / canvas_size[1]
    lower_half_penalty = max(0.0, normalized_y - 0.50) * 0.45

    central_subject_penalty = 0.0
    subject_left = canvas_size[0] * 0.22
    subject_right = canvas_size[0] * 0.78
    subject_top = canvas_size[1] * 0.22
    subject_bottom = canvas_size[1] * 0.88
    if left < subject_right and right > subject_left and top < subject_bottom and bottom > subject_top:
        overlap_width = max(0.0, min(right, subject_right) - max(left, subject_left))
        overlap_height = max(0.0, min(bottom, subject_bottom) - max(top, subject_top))
        overlap_ratio = (overlap_width * overlap_height) / max(1.0, (right - left) * (bottom - top))
        central_subject_penalty = overlap_ratio * 1.15

    bright_hotspot_penalty = 0.0
    if brightness_mean > 0.80 and saturation_mean > 0.18:
        bright_hotspot_penalty = 0.42

    return (
        (edge_mean * 1.75)
        + (brightness_std * 0.95)
        + (saturation_mean * 0.12)
        + lower_half_penalty
        + central_subject_penalty
        + bright_hotspot_penalty
        - (normalized_x * 0.05)
    )


def _rotation_for_position(
    x_position: int,
    y_position: int,
    art_size: tuple[int, int],
    canvas_size: tuple[int, int],
) -> float:
    region_center_x = x_position + (art_size[0] / 2)
    region_center_y = y_position + (art_size[1] / 2)
    normalized_x = (region_center_x / canvas_size[0]) - 0.5
    normalized_y = (region_center_y / canvas_size[1]) - 0.5
    base_rotation = normalized_x * 6.0
    if normalized_y < -0.10:
        base_rotation *= 0.72
    return max(-4.2, min(4.2, base_rotation))


def _draw_bubble_plate(
    image: Image.Image,
    bounds: tuple[int, int, int, int],
    palette: tuple[tuple[int, int, int], tuple[int, int, int], tuple[int, int, int]],
) -> None:
    left, top, right, bottom = bounds
    plate = Image.new("RGBA", image.size, (0, 0, 0, 0))
    draw = ImageDraw.Draw(plate)
    color_1, color_2, color_3 = palette

    shadow_offset = max(8, (bottom - top) // 14)
    shadow_bounds = (
        left + shadow_offset,
        top + shadow_offset,
        right + shadow_offset,
        bottom + shadow_offset,
    )
    draw.rounded_rectangle(
        shadow_bounds,
        radius=max(24, (bottom - top) // 2),
        fill=(*_darken_color(color_3, 0.48), 118),
    )

    bubble_layer = Image.new("RGBA", image.size, (0, 0, 0, 0))
    bubble_draw = ImageDraw.Draw(bubble_layer)
    bubble_draw.rounded_rectangle(
        bounds,
        radius=max(28, (bottom - top) // 2),
        fill=(*_lighten_color(color_1, 0.18), 155),
        outline=(*_darken_color(color_3, 0.12), 245),
        width=max(4, (bottom - top) // 16),
    )
    bubble_draw.rounded_rectangle(
        (
            left + 12,
            top + 10,
            right - 12,
            bottom - 12,
        ),
        radius=max(24, (bottom - top) // 2 - 8),
        outline=(*_lighten_color(color_2, 0.34), 165),
        width=max(2, (bottom - top) // 24),
    )

    for center_x, center_y, radius, fill_color in (
        (left + 18, top + 18, max(14, (bottom - top) // 7), _lighten_color(color_2, 0.18)),
        (right - 26, top + 16, max(12, (bottom - top) // 8), _lighten_color(color_1, 0.26)),
        (right - 20, bottom - 18, max(11, (bottom - top) // 9), _lighten_color(color_2, 0.14)),
    ):
        bubble_draw.ellipse(
            (
                center_x - radius,
                center_y - radius,
                center_x + radius,
                center_y + radius,
            ),
            fill=(*fill_color, 150),
            outline=(*_darken_color(fill_color, 0.16), 170),
            width=2,
        )

    stripe_height = max(10, (bottom - top) // 10)
    bubble_draw.rounded_rectangle(
        (
            left + 18,
            top + 18,
            right - 18,
            top + 18 + stripe_height,
        ),
        radius=max(10, stripe_height // 2),
        fill=(*_lighten_color(color_1, 0.38), 118),
    )

    image.alpha_composite(plate)
    image.alpha_composite(bubble_layer)


def _draw_sparkles(
    image: Image.Image,
    bounds: tuple[int, int, int, int],
    color: tuple[int, int, int, int],
    shadow_color: tuple[int, int, int, int],
) -> None:
    left, top, right, bottom = bounds
    sparkle_layer = Image.new("RGBA", image.size, (0, 0, 0, 0))
    draw = ImageDraw.Draw(sparkle_layer)
    sparkle_specs = [
        (left + 24, top - 6, 10),
        (right - 20, top + 6, 8),
        (right - 6, bottom - 12, 9),
        (left + 48, bottom + 4, 7),
    ]
    for center_x, center_y, size in sparkle_specs:
        _draw_star(draw, center_x, center_y, size + 2, shadow_color)
        _draw_star(draw, center_x, center_y, size, color)
    image.alpha_composite(sparkle_layer)


def _draw_star(
    draw: ImageDraw.ImageDraw,
    center_x: int,
    center_y: int,
    size: int,
    color: tuple[int, int, int, int],
) -> None:
    draw.line((center_x - size, center_y, center_x + size, center_y), fill=color, width=max(2, size // 3))
    draw.line((center_x, center_y - size, center_x, center_y + size), fill=color, width=max(2, size // 3))
    draw.line(
        (center_x - int(size * 0.7), center_y - int(size * 0.7), center_x + int(size * 0.7), center_y + int(size * 0.7)),
        fill=color,
        width=max(1, size // 4),
    )
    draw.line(
        (center_x - int(size * 0.7), center_y + int(size * 0.7), center_x + int(size * 0.7), center_y - int(size * 0.7)),
        fill=color,
        width=max(1, size // 4),
    )


def _fit_wordmark_layout(
    draw: ImageDraw.ImageDraw,
    text: str,
    max_width: int,
    max_height: int,
) -> tuple[str, ImageFont.FreeTypeFont | ImageFont.ImageFont, int, int]:
    for font_size in range(min(max_height, max_width // 4), 30, -4):
        font = _load_display_font(font_size)
        for max_lines in (2, 3, 4):
            wrapped = _wrap_words(draw, text, font, max_width=max_width - 24, max_lines=max_lines)
            line_count = wrapped.count("\n") + 1
            stroke_width = max(4, int(font_size * 0.10))
            line_spacing = max(6, int(font_size * 0.08))
            bbox = draw.multiline_textbbox(
                (0, 0),
                wrapped,
                font=font,
                align="center",
                spacing=line_spacing,
                stroke_width=stroke_width,
            )
            width = bbox[2] - bbox[0]
            height = bbox[3] - bbox[1]
            if width <= max_width and height <= max_height and line_count <= max_lines:
                return wrapped, font, stroke_width, line_spacing

    fallback_font = _load_display_font(30)
    fallback_text = _wrap_words(draw, text, fallback_font, max_width=max_width - 24, max_lines=4)
    return fallback_text, fallback_font, 4, 6


def _wrap_words(
    draw: ImageDraw.ImageDraw,
    text: str,
    font: ImageFont.FreeTypeFont | ImageFont.ImageFont,
    max_width: int,
    max_lines: int,
) -> str:
    words = text.split()
    if not words:
        return ""

    best_lines: list[str] | None = None
    for target_lines in range(1, max_lines + 1):
        lines: list[str] = []
        current = words[0]
        for word in words[1:]:
            candidate = f"{current} {word}"
            bbox = draw.textbbox((0, 0), candidate, font=font)
            if (bbox[2] - bbox[0]) <= max_width or len(lines) + 1 >= target_lines:
                current = candidate
            else:
                lines.append(current)
                current = word
        lines.append(current)
        if len(lines) <= target_lines:
            best_lines = lines
            break

    wrapped_lines = best_lines or [text]
    return "\n".join(wrapped_lines[:max_lines])


def _load_display_font(size: int) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    candidates = [
        "/System/Library/Fonts/Supplemental/Arial Rounded Bold.ttf",
        "/System/Library/Fonts/Supplemental/Arial Black.ttf",
        "/System/Library/Fonts/Supplemental/Impact.ttf",
        "/System/Library/Fonts/Supplemental/Trebuchet MS Bold.ttf",
        "/System/Library/Fonts/Supplemental/Arial Bold.ttf",
        "DejaVuSans-Bold.ttf",
    ]
    for candidate in candidates:
        try:
            return ImageFont.truetype(candidate, size=size)
        except OSError:
            continue
    return ImageFont.load_default()


def _detect_theme(subject_hint: str) -> str:
    lowered = subject_hint.lower()
    if any(keyword in lowered for keyword in ("alligator", "croc", "crocodile", "iguana", "lizard", "reptile", "axolotl")):
        return "reptile"
    if any(keyword in lowered for keyword in ("shark", "dolphin", "turtle", "manatee", "fish", "sea", "ocean", "mermaid", "starfish", "jellyfish", "lionfish")):
        return "aquatic"
    return "generic"


def _describe_region(
    bounds: tuple[int, int, int, int],
    canvas_size: tuple[int, int],
) -> str:
    left, top, right, bottom = bounds
    center_x = (left + right) / 2.0
    center_y = (top + bottom) / 2.0
    width, height = canvas_size

    if center_x < width * 0.34:
        horizontal = "left"
    elif center_x > width * 0.66:
        horizontal = "right"
    else:
        horizontal = "center"

    if center_y < height * 0.26:
        vertical = "upper"
    elif center_y > height * 0.68:
        vertical = "lower"
    else:
        vertical = "middle"

    descriptors = {
        ("upper", "left"): "upper left negative space",
        ("upper", "center"): "upper center negative space",
        ("upper", "right"): "upper right negative space",
        ("middle", "left"): "left-side open space",
        ("middle", "center"): "center negative space",
        ("middle", "right"): "right-side open space",
        ("lower", "left"): "lower left open space",
        ("lower", "center"): "lower center open space",
        ("lower", "right"): "lower right open space",
    }
    return descriptors.get((vertical, horizontal), "open negative space")


def _theme_prompt_guidance(theme: str) -> str:
    if theme == "reptile":
        return (
            "Make the lettering bold, playful, and premium with reptile-inspired forms, scale-like texture, "
            "swampy or sunlit Florida color nuance, and dimensional souvenir-poster energy."
        )
    if theme == "aquatic":
        return (
            "Make the lettering feel fluid, bright, and dimensional with wave or sea-life influence, "
            "coastal travel-poster energy, and polished souvenir-shop appeal."
        )
    return (
        "Make the lettering feel like custom-designed souvenir title art with confident dimensional shapes, "
        "illustrated texture, strong outlines, and polished retail-ready energy."
    )


def _layout_mode_prompt_guidance(layout_mode: str) -> str:
    lowered = layout_mode.strip().lower()
    postcard_fit = (
        "Compose for a wide postcard title band: favor width over height, "
        "keep the wordmark legible at small print sizes, and leave transparent margin so nothing clips."
    )
    if lowered == "single line":
        return (
            "Layout: ONE horizontal line only — the full slogan as a single uninterrupted baseline, "
            "no wrapping and no second line. "
            "Size letters to read well across the width of a postcard front (landscape title strip), "
            "not a tall poster stack. "
            + postcard_fit
        )
    if lowered == "two line":
        return (
            "Layout: exactly two lines — balanced breaks between words, roughly similar line lengths. "
            + postcard_fit
        )
    if lowered == "three line":
        return (
            "Layout: exactly three stacked lines — clear hierarchy, even spacing, no extra lines. "
            + postcard_fit
        )
    if lowered == "stacked":
        return (
            "Layout: bold stacked souvenir-title blocks (one word or tight phrase per row is fine). "
            + postcard_fit
        )
    return (
        "Layout: choose the best line breaks automatically for a wide postcard title — "
        "readable, balanced, and compact in height. "
        + postcard_fit
    )


def _letter_spacing_prompt_guidance(letter_spacing: str) -> str:
    lowered = letter_spacing.strip().lower()
    if lowered == "tight":
        return "Use tight but readable letter spacing."
    if lowered == "wide":
        return "Use wider tracking with clean spacing between letters."
    return "Use normal premium display-letter spacing."


def _numeric_text_spacing_prompt_guidance(text_spacing_value: int) -> str:
    spacing = int(text_spacing_value)
    if spacing > 0:
        return (
            f"Text spacing control: use noticeably wider letter spacing/tracking with intensity {spacing}. "
            "Keep the words readable and do not crop any letters."
        )
    if spacing < 0:
        return (
            f"Text spacing control: use noticeably tighter letter spacing/tracking with intensity {abs(spacing)}. "
            "Keep letters readable and avoid overlapping into an unreadable blob."
        )
    return "Text spacing control: use the natural spacing for this slogan style."


def _numeric_line_spacing_prompt_guidance(line_spacing_value: int) -> str:
    spacing = int(line_spacing_value)
    if spacing > 0:
        return (
            f"Line spacing control: if the slogan uses multiple lines, increase vertical space between lines "
            f"with intensity {spacing}."
        )
    if spacing < 0:
        return (
            f"Line spacing control: if the slogan uses multiple lines, tighten vertical space between lines "
            f"with intensity {abs(spacing)} while keeping every word readable."
        )
    return "Line spacing control: use balanced natural vertical spacing between slogan lines."


def _format_color_for_prompt(value: str | tuple[int, int, int]) -> str:
    if isinstance(value, tuple):
        return "#{:02X}{:02X}{:02X}".format(*value)
    normalized = value.strip()
    return normalized.upper() if normalized.startswith("#") else f"#{normalized.upper()}"


def _needs_white_background_key(image: Image.Image) -> bool:
    alpha = image.getchannel("A")
    extrema = alpha.getextrema()
    if extrema != (255, 255):
        return False
    corners = [
        image.getpixel((0, 0))[:3],
        image.getpixel((image.width - 1, 0))[:3],
        image.getpixel((0, image.height - 1))[:3],
        image.getpixel((image.width - 1, image.height - 1))[:3],
    ]
    return all(sum(pixel) / 3.0 >= 245 for pixel in corners)


def _remove_white_background(image: Image.Image) -> Image.Image:
    working = image.convert("RGBA")
    pixels = working.load()
    for y_position in range(working.height):
        for x_position in range(working.width):
            red, green, blue, alpha = pixels[x_position, y_position]
            if alpha == 0:
                continue
            if red >= 242 and green >= 242 and blue >= 242:
                pixels[x_position, y_position] = (red, green, blue, 0)
            elif red >= 228 and green >= 228 and blue >= 228:
                softened = max(0, int(alpha * 0.35))
                pixels[x_position, y_position] = (red, green, blue, softened)
    return working


def _inset_box(
    bounds: tuple[int, int, int, int],
    inset_x: int,
    inset_y: int,
) -> tuple[int, int, int, int]:
    left, top, right, bottom = bounds
    return (
        left + inset_x,
        top + inset_y,
        right - inset_x,
        bottom - inset_y,
    )


def apply_warp_effect(
    image: Image.Image,
    warp_style: str,
    warp_amount: int,
) -> Image.Image:
    normalized_style = warp_style.strip().lower()
    normalized_amount = max(0, min(100, int(warp_amount)))
    if normalized_style in {"", "none"} or normalized_amount == 0:
        return image

    if normalized_style == "arch up":
        return _warp_columns_vertically(image, normalized_amount, direction=-1)
    if normalized_style == "arch down":
        return _warp_columns_vertically(image, normalized_amount, direction=1)
    if normalized_style == "wave":
        return _warp_rows_horizontally(image, normalized_amount, phase_shift=0.0)
    if normalized_style == "flag":
        return _warp_rows_horizontally(image, normalized_amount, phase_shift=0.8)
    if normalized_style == "pinch":
        return _warp_pinch(image, normalized_amount)
    return image


def _warp_columns_vertically(
    image: Image.Image,
    amount: int,
    direction: int,
) -> Image.Image:
    working = image.convert("RGBA")
    width, height = working.size
    max_shift = max(8, int(height * (amount / 100.0) * 0.28))
    canvas = Image.new("RGBA", (width, height + (max_shift * 2)), (0, 0, 0, 0))
    for x_position in range(width):
        normalized_x = ((x_position / max(1, width - 1)) - 0.5) * 2.0
        parabola = 1.0 - (normalized_x * normalized_x)
        shift = int(round(parabola * max_shift * direction))
        column = working.crop((x_position, 0, x_position + 1, height))
        canvas.alpha_composite(column, dest=(x_position, max_shift + shift))
    bbox = canvas.getbbox()
    return canvas.crop(bbox) if bbox else working


def _warp_rows_horizontally(
    image: Image.Image,
    amount: int,
    phase_shift: float,
) -> Image.Image:
    working = image.convert("RGBA")
    width, height = working.size
    max_shift = max(10, int(width * (amount / 100.0) * 0.18))
    canvas = Image.new("RGBA", (width + (max_shift * 2), height), (0, 0, 0, 0))
    for y_position in range(height):
        phase = ((y_position / max(1, height - 1)) * math.pi * 2.0) + phase_shift
        shift = int(round(math.sin(phase) * max_shift))
        row = working.crop((0, y_position, width, y_position + 1))
        canvas.alpha_composite(row, dest=(max_shift + shift, y_position))
    bbox = canvas.getbbox()
    return canvas.crop(bbox) if bbox else working


def _warp_pinch(
    image: Image.Image,
    amount: int,
) -> Image.Image:
    working = image.convert("RGBA")
    width, height = working.size
    canvas = Image.new("RGBA", (width, height), (0, 0, 0, 0))
    intensity = amount / 100.0
    for y_position in range(height):
        normalized_y = ((y_position / max(1, height - 1)) - 0.5) * 2.0
        horizontal_scale = 1.0 - ((1.0 - abs(normalized_y)) * intensity * 0.24)
        row_width = max(1, int(round(width * horizontal_scale)))
        row = working.crop((0, y_position, width, y_position + 1)).resize(
            (row_width, 1),
            Image.Resampling.BICUBIC,
        )
        x_position = int(round((width - row_width) / 2))
        canvas.alpha_composite(row, dest=(x_position, y_position))
    bbox = canvas.getbbox()
    return canvas.crop(bbox) if bbox else working


def _compute_non_transparent_bounds(image: Image.Image) -> tuple[int, int, int, int] | None:
    alpha = image.getchannel("A")
    return alpha.getbbox()


def _build_vertical_gradient(
    size: tuple[int, int],
    top_color: tuple[int, int, int],
    mid_color: tuple[int, int, int],
    bottom_color: tuple[int, int, int],
) -> Image.Image:
    width, height = size
    gradient = Image.new("RGBA", size, (0, 0, 0, 0))
    draw = ImageDraw.Draw(gradient)
    for y_position in range(height):
        blend = 0.0 if height <= 1 else y_position / float(height - 1)
        if blend < 0.46:
            local_blend = blend / 0.46 if 0.46 else 0.0
            red, green, blue = _lerp_color(top_color, mid_color, local_blend)
        else:
            local_blend = (blend - 0.46) / 0.54
            red, green, blue = _lerp_color(mid_color, bottom_color, local_blend)
        draw.line((0, y_position, width, y_position), fill=(red, green, blue, 255))
    return gradient


def _build_horizontal_gradient(
    size: tuple[int, int],
    left_color: tuple[int, int, int],
    right_color: tuple[int, int, int],
    alpha: int,
) -> Image.Image:
    width, height = size
    gradient = Image.new("RGBA", size, (0, 0, 0, 0))
    draw = ImageDraw.Draw(gradient)
    for x_position in range(width):
        blend = 0.0 if width <= 1 else x_position / float(width - 1)
        red, green, blue = _lerp_color(left_color, right_color, blend)
        draw.line((x_position, 0, x_position, height), fill=(red, green, blue, alpha))
    return gradient


def _normalize_color(value: str | tuple[int, int, int]) -> tuple[int, int, int]:
    if isinstance(value, tuple):
        return value
    return ImageColor.getrgb(value)


def _lighten_color(color: tuple[int, int, int], amount: float) -> tuple[int, int, int]:
    return tuple(min(255, int(channel + ((255 - channel) * amount))) for channel in color)


def _darken_color(color: tuple[int, int, int], amount: float) -> tuple[int, int, int]:
    return tuple(max(0, int(channel * (1.0 - amount))) for channel in color)


def _lerp_color(
    color_a: tuple[int, int, int],
    color_b: tuple[int, int, int],
    amount: float,
) -> tuple[int, int, int]:
    clamped = max(0.0, min(1.0, amount))
    return tuple(
        int(channel_a + ((channel_b - channel_a) * clamped))
        for channel_a, channel_b in zip(color_a, color_b)
    )
