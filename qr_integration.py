from __future__ import annotations

from dataclasses import dataclass
from functools import lru_cache
import hashlib
import math

import numpy as np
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

# Sticker variant — pre-rendered PNG containing the exact "STICKERS
# COME TO LIFE" text the user supplied as reference.  Using this PNG
# directly (rather than synthesising curved text at runtime) guarantees
# the typography matches the reference one-for-one; the auto-recolour
# pipeline still tints the three ribbons to match the artwork palette
# the same way it does for the postcard PSD.
STICKER_QR_TEMPLATE_PATH = (
    Path(__file__).resolve().parent
    / "assets"
    / "qr_templates"
    / "sticker_scan_watch_template.png"
)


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
    surface_label: str | None = None,
    outer_ring_color: str = "black",
) -> tuple[Image.Image, QRPlacementResult]:
    """Render a local QR badge on top of a finished front postcard image.

    ``surface_label`` swaps the curved word at the bottom of the badge
    ("POSTCARDS COME TO LIFE") for an arbitrary product noun — pass
    ``"STICKERS"`` for sticker products so the printed badge reads
    ``STICKERS COME TO LIFE``.  ``None`` (default) keeps the baked-in
    PSD text untouched.

    ``outer_ring_color`` toggles the die-cut bleed ring around sticker
    badges between ``"black"`` (default) and ``"white"``.  Non-sticker
    surfaces ignore this parameter because they don't get a bleed ring.
    """
    # Preserve alpha when the base already has it (stickers come in as
    # RGBA with a transparent backdrop and need to stay transparent so
    # the printed sticker is die-cut, not a rectangular slab).
    base_has_alpha = base_image.mode in ("RGBA", "LA") or (
        base_image.mode == "P" and "transparency" in base_image.info
    )
    canvas = base_image.convert("RGBA")
    normalized_palette = _normalize_palette(palette)
    badge_size = _compute_badge_size(canvas.size, badge_scale_pct)
    badge = render_scan_watch_badge(
        qr_image,
        normalized_palette,
        size_px=badge_size,
        qr_scale_pct=qr_scale_pct,
        bottom_text=bottom_text,
        surface_label=surface_label,
        outer_ring_color=outer_ring_color,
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
    return (canvas if base_has_alpha else canvas.convert("RGB")), placement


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


_BADGE_MEMO: dict[tuple, Image.Image] = {}


def render_scan_watch_badge(
    qr_image: Image.Image,
    palette: tuple[str, str, str],
    size_px: int,
    qr_scale_pct: int = 100,
    bottom_text: str = "",
    surface_label: str | None = None,
    outer_ring_color: str = "black",
) -> Image.Image:
    """Create a color-matched QR badge from the PSD template.

    ``outer_ring_color`` controls the colour of the die-cut bleed
    ring that wraps sticker badges — ``"black"`` (default) or
    ``"white"``.  Has no visible effect on non-sticker surfaces
    because the ring is only added when the sticker template is in
    use.
    """
    _ = bottom_text
    size_px = max(120, int(size_px))

    # Memoised on the full set of inputs that affect the pixels.  Dragging the
    # placement / nudge sliders does not change ANY of them — only where the
    # finished badge gets composited — so a drag re-uses one render instead of
    # rebuilding the template, recolour and bleed ring on every rerun.  Keyed on
    # the QR's actual content (not identity) because callers rebuild the QR
    # image object each run.
    try:
        _qr_key = (
            qr_image.mode,
            qr_image.size,
            hashlib.blake2b(qr_image.tobytes(), digest_size=16).hexdigest(),
        )
        badge_key = (
            _qr_key,
            tuple(_normalize_palette(palette)),
            size_px,
            int(qr_scale_pct),
            str(surface_label),
            str(outer_ring_color),
        )
    except Exception:
        badge_key = None

    if badge_key is not None:
        cached = _BADGE_MEMO.get(badge_key)
        if cached is not None:
            return cached.copy()

    try:
        built = _render_psd_template_badge(
            qr_image,
            palette,
            size_px,
            qr_scale_pct,
            surface_label=surface_label,
            outer_ring_color=outer_ring_color,
        )
    except Exception:
        built = _render_fallback_scan_watch_badge(qr_image, palette, size_px, qr_scale_pct)

    if badge_key is not None:
        if len(_BADGE_MEMO) > 24:
            _BADGE_MEMO.clear()
        _BADGE_MEMO[badge_key] = built
        return built.copy()
    return built


def _render_psd_template_badge(
    qr_image: Image.Image,
    palette: tuple[str, str, str],
    size_px: int,
    qr_scale_pct: int,
    surface_label: str | None = None,
    outer_ring_color: str = "black",
) -> Image.Image:
    # Sticker badges load a separate PNG variant of the scan-watch
    # template that ships with "STICKERS COME TO LIFE" and "SCAN &
    # WATCH" already baked into the artwork in the exact typography
    # the reference image specifies.  For stickers we therefore use a
    # palette-blend recolour that maps every source pixel onto a
    # weighted mix of the two nearest canonical anchor colours
    # (black / white / red / green / yellow), preserving anti-aliased
    # edges cleanly so the recoloured badge is a pixel-faithful
    # recolour of the reference rather than a posterised approximation
    # or a runtime-redrawn approximation.
    use_sticker_template = (
        surface_label
        and str(surface_label).strip().upper() == "STICKERS"
        and STICKER_QR_TEMPLATE_PATH.exists()
    )
    template = _load_scan_watch_template(
        "sticker" if use_sticker_template else "postcard"
    )
    color_1, color_2, color_3 = [_hex_to_rgb(color) for color in _normalize_palette(palette)]
    colors = (color_1, color_2, color_3)
    outline_color = _choose_outline_color(colors)
    if use_sticker_template:
        recolored = _recolor_sticker_template(template, colors, outline_color)
    else:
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
    if use_sticker_template:
        # Wrap the sticker badge in a smooth circular bleed so the
        # outermost silhouette reads as a clean die-cut circle
        # instead of the jagged sawtooth tips.  Matches how the rest
        # of the sticker line uses a thin outline.  Ring colour is
        # user-selectable (black or white) — black is the historical
        # default, white is for product-photo / light-background
        # stickers where a black ring would clash.
        recolored = _wrap_with_circle_bleed(
            recolored,
            ring_color=outer_ring_color,
        )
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


def _wrap_with_circle_bleed(
    badge: Image.Image,
    *,
    bleed_ratio: float = 0.018,
    supersample: int = 4,
    ring_color: str = "black",
) -> Image.Image:
    """Wrap the sticker badge in a smooth circular bleed ring.

    The sticker template's outermost silhouette is a sawtooth star,
    which reads as jagged at every scale because the points and
    valleys never form a true circle.  This helper renders a filled
    disc behind the badge at a supersampled resolution, then
    downsamples so the outer edge is a clean anti-aliased circle.

    The disc's radius is sized to fully encompass the badge's
    outermost sawtooth tips and is then expanded by ``bleed_ratio``
    (a fraction of the badge diameter) so a thin ring is visible
    past the tips — matching the die-cut outline used by the rest
    of the sticker line.

    ``ring_color`` selects the ring fill — ``"black"`` (default,
    matches the historical sticker look) or ``"white"`` (alternative
    requested for product-photo / light-background stickers).

    Returns an RGBA image slightly larger than the input (the extra
    ``bleed`` is added on every side) so the final resize step
    preserves the bleed in the output.
    """
    if str(ring_color).strip().lower() == "white":
        ring_fill = (255, 255, 255, 255)
    else:
        ring_fill = (0, 0, 0, 255)
    badge_rgba = badge.convert("RGBA")
    width, height = badge_rgba.size
    diameter = min(width, height)
    ss = max(1, int(supersample))

    # Measure the badge's actual outer radius — the maximum distance
    # from the badge's geometric centre to any opaque pixel.  This
    # is the radius the sawtooth tips actually reach, which we use
    # as the inner edge of the bleed ring (so the bleed always
    # surrounds the artwork, never crops it).
    cx = (width - 1) / 2.0
    cy = (height - 1) / 2.0
    # Vectorised equivalent of the original per-pixel scan for the furthest
    # opaque pixel from the badge centre.
    alpha_arr = np.asarray(badge_rgba)[..., 3]
    opaque = alpha_arr != 0
    if opaque.any():
        dxs = np.arange(width, dtype=np.float64)[None, :] - cx
        dys = np.arange(height, dtype=np.float64)[:, None] - cy
        max_r_sq = float((dxs * dxs + dys * dys)[opaque].max())
    else:
        max_r_sq = 0.0
    badge_outer_r = math.sqrt(max_r_sq) if max_r_sq > 0 else (diameter / 2.0)

    bleed_px = max(2, int(round(diameter * bleed_ratio)))
    final_radius = badge_outer_r + bleed_px
    pad = int(math.ceil(final_radius - min(cx, cy))) + 1
    pad = max(pad, bleed_px)
    new_w = width + 2 * pad
    new_h = height + 2 * pad

    # Render the circle at supersampled resolution for a crisp edge.
    big_w = new_w * ss
    big_h = new_h * ss
    canvas = Image.new("RGBA", (big_w, big_h), (0, 0, 0, 0))
    draw = ImageDraw.Draw(canvas)
    big_cx = big_w / 2.0
    big_cy = big_h / 2.0
    big_r = final_radius * ss
    draw.ellipse(
        (big_cx - big_r, big_cy - big_r, big_cx + big_r, big_cy + big_r),
        fill=ring_fill,
    )
    # Composite the badge in the centre of the new canvas.
    badge_big = badge_rgba.resize((width * ss, height * ss), Image.Resampling.LANCZOS)
    paste_x = (big_w - badge_big.width) // 2
    paste_y = (big_h - badge_big.height) // 2
    canvas.alpha_composite(badge_big, (paste_x, paste_y))
    return canvas.resize((new_w, new_h), Image.Resampling.LANCZOS)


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


@lru_cache(maxsize=2)
def _load_scan_watch_template(surface_kind: str = "postcard") -> Image.Image:
    """Load the scan-watch badge template for a given surface.

    ``surface_kind`` controls which source asset is loaded:
      * ``"postcard"`` (default) → the layered PSD whose bottom ribbon
        reads "POSTCARDS COME TO LIFE".
      * ``"sticker"`` → the pre-rendered PNG variant whose bottom
        ribbon reads "STICKERS COME TO LIFE", supplied as the reference
        the sticker QR badge should match one-for-one.

    Both templates are returned with transparent backgrounds, cropped
    to their visible content bbox so the recolour pipeline operates on
    pixel coordinates that align with the badge geometry constants
    (``QR_TEMPLATE_QR_BOX_RATIO`` etc.).
    """
    if surface_kind == "sticker" and STICKER_QR_TEMPLATE_PATH.exists():
        with Image.open(STICKER_QR_TEMPLATE_PATH) as template_file:
            template = template_file.convert("RGBA")
        bbox = template.getbbox()
        if bbox:
            return template.crop(bbox)
        return template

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


# Exact palette that means "sweep a real rainbow around the badge" rather
# than "fill three bands with these three colours".  Matched on the nose so
# that nudging any picker drops straight back to normal 3-colour behaviour.
RAINBOW_PALETTE = ("#FF2D2D", "#FFD400", "#7B2FF7")


@lru_cache(maxsize=1)
def _rainbow_lut() -> tuple[tuple[int, int, int], ...]:
    """360 evenly spaced spectrum steps, indexed by degree."""
    import colorsys

    out = []
    for deg in range(360):
        r, g, b = colorsys.hsv_to_rgb(deg / 360.0, 0.95, 1.0)
        out.append((int(r * 255), int(g * 255), int(b * 255)))
    return tuple(out)


def _is_rainbow_palette(
    colors: tuple[tuple[int, int, int], tuple[int, int, int], tuple[int, int, int]],
) -> bool:
    # Resolved lazily: _hex_to_rgb is defined further down this module.
    return tuple(colors) == tuple(_hex_to_rgb(c) for c in RAINBOW_PALETTE)


def _recolor_sticker_template_rainbow(
    template: Image.Image,
    outline_color: tuple[int, int, int],
) -> Image.Image:
    """Sweep a continuous spectrum around the badge.

    Same anchor logic as the flat recolour, except the two ring anchors
    (red sawtooth ribbon, yellow bottom band) take their colour from the
    pixel's ANGLE around the badge centre instead of a fixed RGB.  That
    is what makes it read as an actual rainbow rather than three stripes.
    Black stays the outline and white stays white so the QR holder and
    lettering keep their contrast.
    """
    # Vectorised with NumPy.  The previous implementation walked all ~3.7M
    # template pixels in pure Python, which cost ~6s per render and was the
    # single biggest reason the QR workspace could not preview at full print
    # resolution.  Output is bit-identical to that loop — every branch,
    # truncation and rounding rule below mirrors it exactly:
    #   * ``int(math.degrees(...)) % 360`` truncates toward zero -> np.trunc
    #   * ``int(rain[i] * 0.82)`` truncates    -> np.trunc
    #   * ``int(round(v))``  is half-to-even   -> np.round
    lut = np.asarray(_rainbow_lut(), dtype=np.float64)
    source = template.convert("RGBA")
    width, height = source.size
    cx, cy = width / 2.0, height / 2.0
    centre_color = (58, 22, 104)          # deep indigo disc so the QR pops

    arr = np.asarray(source)
    red = arr[..., 0].astype(np.float64)
    grn = arr[..., 1].astype(np.float64)
    blu = arr[..., 2].astype(np.float64)
    alpha = arr[..., 3]

    lum = (red * 0.299 + grn * 0.587 + blu * 0.114) / 255.0
    highest = np.maximum(np.maximum(arr[..., 0], arr[..., 1]), arr[..., 2]).astype(np.float64)
    lowest = np.minimum(np.minimum(arr[..., 0], arr[..., 1]), arr[..., 2]).astype(np.float64)
    sat = np.where(highest == 0, 0.0, (highest - lowest) / np.where(highest == 0, 1.0, highest))

    dxs = np.arange(width, dtype=np.float64)[None, :] - cx
    dys = np.arange(height, dtype=np.float64)[:, None] - cy
    deg = np.trunc(np.degrees(np.arctan2(dys, dxs))).astype(np.int64) % 360
    rain = lut[deg]

    base = rain.copy()
    ribbon = (red > 165) & (grn > 145) & (blu < 145)
    base[ribbon] = np.trunc(rain[ribbon] * 0.82)
    centre = (grn > red) & (grn > blu) & (grn > 95)
    base[centre] = np.asarray(centre_color, dtype=np.float64)

    def _cov(value, lo, hi):
        if hi <= lo:
            return np.zeros_like(value)
        return np.clip((value - lo) / (hi - lo), 0.0, 1.0)

    # Pure black ink, full strength, soft only at the true edge.
    b_cov = _cov(0.34 - lum, 0.0, 0.16)[..., None]
    base = base + (np.asarray(outline_color, dtype=np.float64) - base) * b_cov
    # Pure white ink, full strength, desaturated pixels only.
    w_cov = (_cov(lum, 0.70, 0.90) * _cov(0.42 - sat, 0.0, 0.18))[..., None]
    base = base + (255.0 - base) * w_cov

    out = np.empty_like(arr)
    out[..., :3] = np.clip(np.round(base), 0, 255).astype(np.uint8)
    out[..., 3] = alpha
    out[alpha == 0] = (0, 0, 0, 0)        # fully transparent pixels were skipped
    return Image.fromarray(out, "RGBA")


_STICKER_RECOLOR_MEMO: dict[tuple, Image.Image] = {}


def _recolor_sticker_template(
    template: Image.Image,
    colors: tuple[tuple[int, int, int], tuple[int, int, int], tuple[int, int, int]],
    outline_color: tuple[int, int, int],
) -> Image.Image:
    # The recolour depends only on the template, palette and outline colour —
    # never on badge size, QR scale or placement.  Memoising it means dragging
    # the placement / scale sliders re-uses one render instead of repeating it.
    # Callers mutate the result (they draw the QR holder onto it), so hand back
    # a copy and keep the pristine original in the memo.
    memo_key = (id(template), template.size, tuple(colors), tuple(outline_color))
    cached = _STICKER_RECOLOR_MEMO.get(memo_key)
    if cached is not None:
        return cached.copy()
    if _is_rainbow_palette(colors):
        result = _recolor_sticker_template_rainbow(template, outline_color)
        if len(_STICKER_RECOLOR_MEMO) > 8:
            _STICKER_RECOLOR_MEMO.clear()
        _STICKER_RECOLOR_MEMO[memo_key] = result
        return result.copy()
    """Recolour the sticker badge template by anchor-blend mapping.

    The sticker template ships with five canonical pixel colours —
    black (text outlines), white (white text + QR holder), red (top
    sawtooth ribbon), green (centre disc) and yellow (bottom band).
    For each opaque source pixel we find the two nearest anchors and
    output a weighted mix of their *target* colours, where weights
    are based on the pixel's distance to each anchor.  This preserves
    the source artwork's anti-aliased edges cleanly — every halo
    pixel that previously fell through the postcard recolour's
    zone-based ``else: unchanged`` branch now resolves to a clean
    blend of its two nearest target colours, so the recoloured badge
    looks like a true colour swap of the reference image instead of
    a noisy approximation.

    Mapping:
      * black anchor   → ``outline_color``
      * white anchor   → white (kept unchanged so QR holder + white
                          text contrast both stay readable)
      * red anchor     → top band colour from
                          :func:`_assign_template_colors`
      * green anchor   → centre disc colour
      * yellow anchor  → bottom band colour
    """
    top_color, center_color, bottom_color = _assign_template_colors(colors)
    anchors: list[tuple[tuple[int, int, int], tuple[int, int, int]]] = [
        ((0, 0, 0), outline_color),
        ((255, 255, 255), (255, 255, 255)),
        ((228, 69, 66), top_color),
        ((40, 148, 80), center_color),
        ((255, 240, 115), bottom_color),
    ]

    source = template.convert("RGBA")
    width, height = source.size
    output = Image.new("RGBA", source.size, (0, 0, 0, 0))
    source_pixels = source.load()
    output_pixels = output.load()

    for y in range(height):
        for x in range(width):
            r, g, b, alpha = source_pixels[x, y]
            if alpha == 0:
                continue

            nearest_idx = -1
            nearest_dist_sq = -1
            second_idx = -1
            second_dist_sq = -1
            for idx, (anchor_rgb, _target) in enumerate(anchors):
                dr = r - anchor_rgb[0]
                dg = g - anchor_rgb[1]
                db = b - anchor_rgb[2]
                d_sq = dr * dr + dg * dg + db * db
                if nearest_idx == -1 or d_sq < nearest_dist_sq:
                    second_idx = nearest_idx
                    second_dist_sq = nearest_dist_sq
                    nearest_idx = idx
                    nearest_dist_sq = d_sq
                elif second_idx == -1 or d_sq < second_dist_sq:
                    second_idx = idx
                    second_dist_sq = d_sq

            if nearest_dist_sq == 0 or second_idx == -1:
                target = anchors[nearest_idx][1]
                output_pixels[x, y] = (target[0], target[1], target[2], alpha)
                continue

            # Inverse-distance blend between the two nearest anchors.
            # ``d1`` and ``d2`` are euclidean distances to the
            # nearest / second-nearest anchors; weights are based on
            # the *other* distance so a pixel closer to anchor 1
            # leans more on its target colour.
            d1 = math.sqrt(nearest_dist_sq)
            d2 = math.sqrt(second_dist_sq)
            total = d1 + d2
            if total <= 0:
                target = anchors[nearest_idx][1]
                output_pixels[x, y] = (target[0], target[1], target[2], alpha)
                continue
            w1 = d2 / total
            w2 = d1 / total
            t1 = anchors[nearest_idx][1]
            t2 = anchors[second_idx][1]
            blended_r = int(round(w1 * t1[0] + w2 * t2[0]))
            blended_g = int(round(w1 * t1[1] + w2 * t2[1]))
            blended_b = int(round(w1 * t1[2] + w2 * t2[2]))
            output_pixels[x, y] = (
                max(0, min(255, blended_r)),
                max(0, min(255, blended_g)),
                max(0, min(255, blended_b)),
                alpha,
            )
    return output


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


# Geometry of the bottom yellow ribbon in the scan-watch PSD template,
# measured from the bbox-cropped template (the badge fills ~the whole
# canvas).  Centre is at (0.5, 0.5).  These ratios were calibrated by
# sampling the rendered template — see ``_replace_bottom_arc_text``.
_BOTTOM_ARC_INNER_RADIUS_RATIO = 0.295
_BOTTOM_ARC_OUTER_RADIUS_RATIO = 0.46
# Position the **baseline** of the curved text at this radius — letters
# extend INWARD from the baseline (their tops point toward the badge
# centre) so their visible mass sits between the inner ribbon edge and
# ``_BOTTOM_ARC_BASELINE_RADIUS``.  This is the same orientation the
# baked PSD lettering uses: baseline on the OUTER side of the band,
# ascenders reaching toward the green centre disc.
_BOTTOM_ARC_BASELINE_RADIUS_RATIO = 0.405
_BOTTOM_ARC_START_ANGLE_DEG = 148.0
_BOTTOM_ARC_END_ANGLE_DEG = 32.0
_BOTTOM_ARC_ERASE_ANGLE_LO_DEG = 12.0
_BOTTOM_ARC_ERASE_ANGLE_HI_DEG = 168.0
# Glyph cap height as a fraction of the badge's smaller side.  Tuned to
# match the visual weight of the baked-in PSD lettering.
_BOTTOM_ARC_FONT_HEIGHT_RATIO = 0.072
# Supersample factor for the per-glyph render → rotate → downsample
# pipeline.  Higher values produce crisper rotated glyphs at the cost of
# slightly more memory and CPU per badge.
_BOTTOM_ARC_SUPERSAMPLE = 4


def _replace_bottom_arc_text(
    template: Image.Image,
    *,
    outline_color: tuple[int, int, int],
    band_color: tuple[int, int, int],
    new_text: str,
) -> Image.Image:
    """Repaint the bottom yellow ribbon's curved text on the scan-watch
    badge with ``new_text``.

    The PSD ships with "POSTCARDS COME TO LIFE" rasterised into the
    ribbon.  This helper:
      1. Erases the existing text by replacing outline-coloured pixels
         inside the ribbon's radial annulus with the ribbon's fill.
      2. Draws ``new_text`` along the same curve using a high-quality
         supersampled arc-text renderer (see
         :func:`_draw_curved_text_clean`) so the replacement is sharp,
         consistently spaced, and visually matches the baked PSD text.

    The ring-sector mask is constrained to the lower arc (atan2 angle
    roughly 25°–155° in image-down coords) so the upper red "SCAN &
    WATCH" ribbon is never touched.
    """
    if not new_text:
        return template

    canvas = template.convert("RGBA").copy()
    width, height = canvas.size
    cx = width / 2.0
    cy = height / 2.0
    min_side = float(min(width, height))
    r_inner = min_side * _BOTTOM_ARC_INNER_RADIUS_RATIO
    r_outer = min_side * _BOTTOM_ARC_OUTER_RADIUS_RATIO

    # Step 1 — erase the baked-in text inside the ribbon's annulus.
    pixels = canvas.load()
    or_, og_, ob_ = outline_color
    band_rgba = (*band_color, 255)
    color_tolerance = 80
    r_inner_sq = r_inner * r_inner
    r_outer_sq = r_outer * r_outer
    angle_lo = _BOTTOM_ARC_ERASE_ANGLE_LO_DEG
    angle_hi = _BOTTOM_ARC_ERASE_ANGLE_HI_DEG
    y_start = int(max(0, cy))
    y_end = int(min(height, cy + r_outer + 2))
    for y in range(y_start, y_end):
        dy = y - cy
        dy_sq = dy * dy
        for x in range(width):
            dx = x - cx
            r_sq = dx * dx + dy_sq
            if r_sq < r_inner_sq or r_sq > r_outer_sq:
                continue
            ang_deg = math.degrees(math.atan2(dy, dx))
            if ang_deg < angle_lo or ang_deg > angle_hi:
                continue
            pr, pg, pb, pa = pixels[x, y]
            if pa == 0:
                continue
            if (
                abs(pr - or_) <= color_tolerance
                and abs(pg - og_) <= color_tolerance
                and abs(pb - ob_) <= color_tolerance
            ):
                pixels[x, y] = band_rgba

    # Step 2 — draw the replacement text using the clean curved-text
    # renderer.  Baseline radius is INNER side of the band so glyph
    # cap-height extends outward into the ribbon, matching how the PSD
    # original sits.
    baseline_radius = min_side * _BOTTOM_ARC_BASELINE_RADIUS_RATIO
    target_font_size = max(14, int(round(min_side * _BOTTOM_ARC_FONT_HEIGHT_RATIO)))
    _draw_curved_text_clean(
        canvas,
        new_text.upper(),
        center=(cx, cy),
        baseline_radius=baseline_radius,
        start_angle=_BOTTOM_ARC_START_ANGLE_DEG,
        end_angle=_BOTTOM_ARC_END_ANGLE_DEG,
        font_size=target_font_size,
        fill=(*outline_color, 255),
        supersample=_BOTTOM_ARC_SUPERSAMPLE,
    )
    return canvas


def _repaint_sticker_bottom_text(
    *,
    source_template: Image.Image,
    recolored: Image.Image,
    band_color: tuple[int, int, int],
    outline_color: tuple[int, int, int],
    new_text: str,
) -> Image.Image:
    """Wipe the baked-in bottom-band lettering on the sticker badge and
    redraw ``new_text`` cleanly along the same arc.

    The sticker template PNG ships with "STICKERS COME TO LIFE"
    rasterised into the lower yellow ribbon, but the source artwork
    has soft anti-aliased halos around every letter.  When the auto-
    recolour pipeline retints the ribbon, those halo pixels fall
    outside every classification branch and stay as muddy olive
    specks, which the user sees as "white areas all around" the
    black text.

    Solution: use the ORIGINAL untouched template's bottom-ring annulus
    to identify every pixel that is NOT pure yellow (i.e., text + every
    halo pixel around it), and on the RECOLOURED copy, overwrite those
    pixels with the freshly chosen ``band_color`` — leaving a clean
    band underneath.  Then draw the new word with the supersampled
    curved-text renderer so the lettering is crisp and halo-free.

    The mask is strictly confined to the lower arc sector, so the
    upper "SCAN & WATCH" ribbon is never touched.
    """
    if not new_text:
        return recolored

    canvas = recolored.convert("RGBA").copy()
    source = source_template.convert("RGBA")
    width, height = canvas.size
    if source.size != canvas.size:
        source = source.resize(canvas.size, Image.Resampling.LANCZOS)

    cx = width / 2.0
    cy = height / 2.0
    min_side = float(min(width, height))
    r_inner = min_side * _BOTTOM_ARC_INNER_RADIUS_RATIO
    r_outer = min_side * _BOTTOM_ARC_OUTER_RADIUS_RATIO
    r_inner_sq = r_inner * r_inner
    r_outer_sq = r_outer * r_outer
    angle_lo = _BOTTOM_ARC_ERASE_ANGLE_LO_DEG
    angle_hi = _BOTTOM_ARC_ERASE_ANGLE_HI_DEG

    source_pixels = source.load()
    canvas_pixels = canvas.load()
    band_rgba = (*band_color, 255)

    # Reference yellow used in the sticker template's bottom band —
    # measured from the source PNG.  Anti-aliased text halos sit far
    # enough from this reference for a generous distance threshold to
    # cleanly separate them from band fill.
    yellow_ref = (255, 240, 115)
    yr, yg, yb = yellow_ref
    # Squared euclidean distance threshold.  ~110² covers everything
    # from pure black text (dist ≈ 380) down through dark-olive halo
    # pixels (dist ≈ 110) while leaving honest yellow-band pixels
    # (dist < 60) untouched.
    distance_threshold_sq = 110 * 110

    y_start = int(max(0, cy))
    y_end = int(min(height, cy + r_outer + 2))
    for y in range(y_start, y_end):
        dy = y - cy
        dy_sq = dy * dy
        for x in range(width):
            dx = x - cx
            r_sq = dx * dx + dy_sq
            if r_sq < r_inner_sq or r_sq > r_outer_sq:
                continue
            ang_deg = math.degrees(math.atan2(dy, dx))
            if ang_deg < angle_lo or ang_deg > angle_hi:
                continue
            sr, sg, sb, sa = source_pixels[x, y]
            if sa == 0:
                continue
            dr = sr - yr
            dg = sg - yg
            db = sb - yb
            if (dr * dr + dg * dg + db * db) > distance_threshold_sq:
                canvas_pixels[x, y] = band_rgba

    baseline_radius = min_side * _BOTTOM_ARC_BASELINE_RADIUS_RATIO
    target_font_size = max(14, int(round(min_side * _BOTTOM_ARC_FONT_HEIGHT_RATIO)))
    _draw_curved_text_clean(
        canvas,
        new_text.upper(),
        center=(cx, cy),
        baseline_radius=baseline_radius,
        start_angle=_BOTTOM_ARC_START_ANGLE_DEG,
        end_angle=_BOTTOM_ARC_END_ANGLE_DEG,
        font_size=target_font_size,
        fill=(*outline_color, 255),
        supersample=_BOTTOM_ARC_SUPERSAMPLE,
    )
    return canvas


def _draw_curved_text_clean(
    canvas: Image.Image,
    text: str,
    *,
    center: tuple[float, float],
    baseline_radius: float,
    start_angle: float,
    end_angle: float,
    font_size: int,
    fill: tuple[int, int, int, int],
    supersample: int = 4,
) -> None:
    """Render ``text`` along an arc with crisp, supersampled glyphs.

    Unlike :func:`_draw_arc_text` (which rotates a small per-glyph layer
    with BICUBIC interpolation — soft for rotated bold lettering), this
    helper renders every glyph at ``supersample`` × the target size,
    rotates the high-res glyph, then downsamples with LANCZOS so the
    final composite has minimal rotation blur.

    Glyphs are baseline-aligned: each glyph's baseline rests on the
    circle of radius ``baseline_radius``, with ascenders extending
    radially outward (toward the badge edge).  Letter spacing is
    advance-width based with proportional kerning along the arc so the
    text reads with even rhythm regardless of length.
    """
    cleaned = text.strip()
    if not cleaned:
        return
    ss = max(1, int(supersample))
    ss_font_size = max(8, int(font_size) * ss)
    font = _load_bold_font(ss_font_size)

    # Measure advance widths and ascent for baseline alignment.
    measure_draw = ImageDraw.Draw(Image.new("RGBA", (1, 1)))
    ascent, descent = font.getmetrics() if hasattr(font, "getmetrics") else (ss_font_size, 0)
    glyphs: list[tuple[str, float]] = []  # (char, advance_in_supersampled_px)
    space_advance_px = max(
        ss_font_size * 0.36,
        float(measure_draw.textlength(" ", font=font))
        if hasattr(measure_draw, "textlength")
        else ss_font_size * 0.36,
    )
    for char in cleaned:
        if char == " ":
            glyphs.append((char, space_advance_px))
            continue
        try:
            advance_px = float(measure_draw.textlength(char, font=font))
        except Exception:
            bbox = measure_draw.textbbox((0, 0), char, font=font)
            advance_px = float(max(1, bbox[2] - bbox[0]))
        glyphs.append((char, max(1.0, advance_px)))

    # Convert each glyph's advance from supersampled pixels into degrees
    # of arc.  Baseline radius (in supersampled units) determines the
    # angular subtension of each letter so spacing reads evenly along
    # the curve.
    arc_radius_ss = baseline_radius * ss
    advances_deg: list[float] = []
    for _char, advance_px in glyphs:
        advances_deg.append(math.degrees(advance_px / max(1.0, arc_radius_ss)))

    requested_span = abs(end_angle - start_angle)
    direction = 1.0 if end_angle >= start_angle else -1.0
    total_advance = sum(advances_deg)

    # If the natural advance exceeds the available arc, compress letter
    # spacing uniformly so every character still fits.  If we have room
    # to spare, distribute the surplus as even tracking between chars so
    # the text is centred along the arc.
    if total_advance > requested_span and total_advance > 0:
        compression = requested_span / total_advance
        advances_deg = [a * compression for a in advances_deg]
        gap_deg = 0.0
    elif len(glyphs) > 1 and total_advance < requested_span:
        gap_deg = (requested_span - total_advance) / (len(glyphs) - 1)
    else:
        gap_deg = 0.0

    # Compute the centre angle for each glyph along the arc.
    glyph_angles: list[float] = []
    cursor = float(start_angle)
    for index, advance_deg in enumerate(advances_deg):
        cursor += direction * (advance_deg / 2.0)
        glyph_angles.append(cursor)
        if index < len(glyphs) - 1:
            cursor += direction * ((advance_deg / 2.0) + gap_deg)

    cx, cy = center
    # Glyph layer size: we always pad enough so that the baseline-centre
    # of any character sits at the exact CENTRE of its own layer.  That
    # way ``rotate(angle, expand=True)`` keeps the baseline-centre at
    # the centre of the rotated bounding box, and we can paste with a
    # simple (target - rotated_center) offset.
    pad_ss = max(8, int(ss_font_size * 0.30))
    max_glyph_advance = max((adv for _c, adv in glyphs), default=ss_font_size)
    glyph_half_extent = max(ascent + descent, ss_font_size) + pad_ss
    layer_side_ss = int(
        math.ceil(2 * max(max_glyph_advance / 2 + pad_ss, glyph_half_extent))
    )
    # Ensure even — PIL ``expand=True`` rotation centres around (w/2,h/2).
    if layer_side_ss % 2 == 1:
        layer_side_ss += 1
    half_ss = layer_side_ss / 2.0

    for (char, advance_px), angle_deg in zip(glyphs, glyph_angles):
        if char == " ":
            continue

        layer = Image.new("RGBA", (layer_side_ss, layer_side_ss), (0, 0, 0, 0))
        layer_draw = ImageDraw.Draw(layer)
        # Draw with anchor="ms" (middle-baseline) so the glyph's
        # horizontal centre lands at x=half_ss and its baseline at
        # y=half_ss.  This puts the baseline-centre exactly at the
        # layer's geometric centre — the rotation pivot.
        layer_draw.text(
            (half_ss, half_ss),
            char,
            font=font,
            fill=fill,
            anchor="ms",
        )

        # PIL ``rotate(α)`` is CCW math-wise (which visually appears CW
        # in y-down image space).  We want each glyph at angle θ along
        # the bottom arc to have its TOP pointing radially INWARD —
        # i.e., toward the badge centre — matching the baked PSD text
        # where letters sit on the outer ring with caps reaching toward
        # the green centre disc.  Solving the rotation matrix gives
        # ``pil_rotation = θ − 90``: 0° at θ=90 (upright at bottom),
        # +62° at θ=152 (top points up-and-toward-centre at lower
        # left), −62° at θ=28 (top points up-and-toward-centre at
        # lower right).
        pil_rotation = angle_deg - 90.0
        rotated = layer.rotate(
            pil_rotation,
            resample=Image.Resampling.BICUBIC,
            expand=True,
        )

        # After ``expand=True`` the baseline-centre is at the centre of
        # the rotated image.  Downsample with LANCZOS for crisp edges.
        target_w = max(1, int(round(rotated.width / ss)))
        target_h = max(1, int(round(rotated.height / ss)))
        downsampled = rotated.resize(
            (target_w, target_h), Image.Resampling.LANCZOS
        )
        rot_cx = downsampled.width / 2.0
        rot_cy = downsampled.height / 2.0

        # Position the glyph so its baseline-centre lands on the arc at
        # the glyph's centre angle.
        radians = math.radians(angle_deg)
        target_x = cx + math.cos(radians) * baseline_radius
        target_y = cy + math.sin(radians) * baseline_radius
        paste_x = int(round(target_x - rot_cx))
        paste_y = int(round(target_y - rot_cy))
        canvas.alpha_composite(downsampled, (paste_x, paste_y))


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
