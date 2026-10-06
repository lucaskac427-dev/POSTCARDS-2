"""Physical print dimensions and output roots by product type.

Postcard artwork uses the constants in ``image_pipeline`` (1410×1875 @ 300 DPI = 4.7×6.25 in).
Screen print uses 14×15 inches @ 300 DPI → 4200×4500 px.
Sticker artboard is 4×5 inches @ 300 DPI → 1200×1500 px. Actual sticker artwork
must be between 3.5×4.5 in and 3.75×4.75 in, centered with margin on the artboard.
"""

from __future__ import annotations

from pathlib import Path

from image_pipeline import TARGET_HEIGHT_PX, TARGET_WIDTH_PX

ROOT_DIR = Path(__file__).resolve().parent

# ── Screen print ──────────────────────────────────────────────
SCREEN_PRINT_DPI = 300
SCREEN_PRINT_WIDTH_INCHES = 14
SCREEN_PRINT_HEIGHT_INCHES = 15
SCREEN_PRINT_WIDTH_PX = int(SCREEN_PRINT_WIDTH_INCHES * SCREEN_PRINT_DPI)
SCREEN_PRINT_HEIGHT_PX = int(SCREEN_PRINT_HEIGHT_INCHES * SCREEN_PRINT_DPI)

SCREEN_PRINT_OUTPUTS_DIR = ROOT_DIR / "Designs" / "Screen Prints"
OUTPUTS_VIDEO_SCREEN_PRINT_DIR = ROOT_DIR / "Animations" / "Screen Prints"

# ── Sticker ───────────────────────────────────────────────────
STICKER_DPI = 300
STICKER_ARTBOARD_WIDTH_INCHES = 4
STICKER_ARTBOARD_HEIGHT_INCHES = 5
STICKER_WIDTH_INCHES = 4
STICKER_HEIGHT_INCHES = 5
STICKER_WIDTH_PX = int(STICKER_WIDTH_INCHES * STICKER_DPI)
STICKER_HEIGHT_PX = int(STICKER_HEIGHT_INCHES * STICKER_DPI)

STICKER_MAX_WIDTH_INCHES = 3.75
STICKER_MAX_HEIGHT_INCHES = 4.75
STICKER_MIN_WIDTH_INCHES = 3.5
STICKER_MIN_HEIGHT_INCHES = 4.5

STICKER_OUTPUTS_DIR = ROOT_DIR / "Designs" / "Stickers"
OUTPUTS_VIDEO_STICKER_DIR = ROOT_DIR / "Animations" / "Stickers"

# ── 3D model / toy ────────────────────────────────────────────
# The third product slot.  Source is a 3D mesh (.stl / .3mf / .obj) that
# gets rendered to a flat image and then run through the same animation
# pipeline as postcards and stickers.  Rendered canvas matches the postcard
# target so ``stage_reference`` consumers do not need to special-case it.
THREE_D_WIDTH_PX = TARGET_WIDTH_PX
THREE_D_HEIGHT_PX = TARGET_HEIGHT_PX

THREE_D_OUTPUTS_DIR = ROOT_DIR / "Designs" / "3D Models"
OUTPUTS_VIDEO_THREE_D_DIR = ROOT_DIR / "Animations" / "3D Models"


def is_screen_print_product(product_type: str | None) -> bool:
    return (product_type or "").strip() == "Screen print"


def is_sticker_product(product_type: str | None) -> bool:
    return (product_type or "").strip() == "Sticker"


def is_3d_product(product_type: str | None) -> bool:
    return (product_type or "").strip() == "3D"


def artwork_target_pixels(product_type: str | None) -> tuple[int, int]:
    if is_3d_product(product_type):
        return (THREE_D_WIDTH_PX, THREE_D_HEIGHT_PX)
    if is_screen_print_product(product_type):
        return (SCREEN_PRINT_WIDTH_PX, SCREEN_PRINT_HEIGHT_PX)
    if is_sticker_product(product_type):
        return (STICKER_WIDTH_PX, STICKER_HEIGHT_PX)
    return (TARGET_WIDTH_PX, TARGET_HEIGHT_PX)


def artwork_target_dpi(product_type: str | None) -> int:
    """Print resolution the artboard for ``product_type`` is sized against.

    Every surface is currently authored at 300 DPI; this exists so callers can
    stamp a correct DPI tag into exported files (a PNG with no DPI tag is read
    as 72 DPI by Illustrator and most RIPs, which silently turns a 4x5" sticker
    into a 16.7x20.8" one).
    """
    if is_screen_print_product(product_type):
        return SCREEN_PRINT_DPI
    if is_sticker_product(product_type):
        return STICKER_DPI
    return 300


def primary_image_output_dir(product_type: str | None) -> Path:
    if is_3d_product(product_type):
        return THREE_D_OUTPUTS_DIR
    if is_screen_print_product(product_type):
        return SCREEN_PRINT_OUTPUTS_DIR
    if is_sticker_product(product_type):
        return STICKER_OUTPUTS_DIR
    from utils import OUTPUTS_DIR

    return OUTPUTS_DIR


def video_output_dir_for_product(product_type: str | None) -> Path:
    if is_3d_product(product_type):
        return OUTPUTS_VIDEO_THREE_D_DIR
    if is_screen_print_product(product_type):
        return OUTPUTS_VIDEO_SCREEN_PRINT_DIR
    if is_sticker_product(product_type):
        return OUTPUTS_VIDEO_STICKER_DIR
    from utils import OUTPUTS_VIDEO_DIR

    return OUTPUTS_VIDEO_DIR


def video_asset_label_for_product(product_type: str | None) -> str:
    pt = (product_type or "").strip()
    if pt == "3D":
        return "3D"
    if pt == "Screen print":
        return "Screen print"
    if pt == "Sticker":
        return "Sticker"
    return "Postcard"
