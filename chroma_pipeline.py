"""Advanced chroma-key pipeline for the AR video workflow.

Three stages, three responsibilities:

1. **Canvas preparation** — :func:`prepare_chroma_canvas` /
   :func:`prepare_chroma_canvas_sticker` take the printed artwork and place
   it on a larger solid-chroma canvas so the AI video model has real
   negative space to animate breakout effects into.  This is the single
   biggest lever for "no green on the edges" — if the subject has
   breathing room on the source canvas, there simply are no anti-aliased
   artwork/chroma transition pixels to fight later.

2. **Prompt building** — :func:`build_popout_prompt` (default) and
   :func:`build_popout_prompt_grok` (xAI-specific, uses labeled blocks
   Grok's instruction tuner responds to) emit prompts that *demand*
   hard edges, fixed camera, and zero color-spill on the subject.  The
   model does 80% of the keying work for free when the prompt is right.

3. **Post-process keying** — :func:`export_despilled_mp4` and
   :func:`export_transparent_webm` turn the generated MP4 into either
   a clean chroma-backdrop MP4 (still keyed downstream by our WebGL
   shader) or a true alpha WebM.  The core matte generator combines
   HSV hue distance with RGB Euclidean distance, handles achromatic
   backdrops (gray, black, white), runs morphological cleanup
   (erode → dilate → blur), and applies a channel-agnostic despill
   that works for green/blue/red/magenta/cyan keys.

The friend's module — which inspired this implementation — uses SciPy's
``binary_erosion``/``binary_dilation`` and ``gaussian_filter``.  To keep
runtime dependencies slim we fall through to OpenCV (already in
``requirements.txt``) and only require SciPy when it is actually
installed.
"""
from __future__ import annotations

import colorsys
import math
import shutil as _shutil
import subprocess
import tempfile
from pathlib import Path
from typing import Any, Callable

import numpy as np
from PIL import Image

try:  # Best-effort SciPy import — fall through to OpenCV operations.
    from scipy.ndimage import (  # type: ignore[import-not-found]
        binary_dilation,
        binary_erosion,
        gaussian_filter,
    )
    _HAS_SCIPY = True
except Exception:  # pragma: no cover - SciPy is optional
    _HAS_SCIPY = False

try:
    import cv2  # type: ignore[import-not-found]
    _HAS_CV2 = True
except Exception:  # pragma: no cover - OpenCV is listed in requirements.txt
    _HAS_CV2 = False


# ---------------------------------------------------------------------------
# FFmpeg resolution
# ---------------------------------------------------------------------------

def _get_ffmpeg_exe() -> str:
    """Return the best available ffmpeg binary path.

    Prefers a system-installed ffmpeg (Homebrew / apt) over the
    ``imageio-ffmpeg`` bundled binary because system builds usually
    carry more recent VP9/alpha fixes.
    """
    system = _shutil.which("ffmpeg")
    if system:
        return system
    try:
        import imageio_ffmpeg  # type: ignore[import-not-found]
        return imageio_ffmpeg.get_ffmpeg_exe()
    except Exception as exc:
        raise RuntimeError(
            "FFmpeg is required but not found. Install via `brew install ffmpeg` "
            "or `pip install imageio-ffmpeg`."
        ) from exc


def _get_ffprobe_exe() -> str:
    system = _shutil.which("ffprobe")
    if system:
        return system
    # imageio-ffmpeg doesn't ship ffprobe — callers must handle None.
    raise RuntimeError(
        "ffprobe is required but not found. Install via `brew install ffmpeg`."
    )


# ---------------------------------------------------------------------------
# Hex helpers
# ---------------------------------------------------------------------------

def _normalize_hex(hex_value: str) -> str:
    """Normalize ``"#aabbcc"`` / ``"aabbcc"`` to a lowercase ``#aabbcc``."""
    value = (hex_value or "").strip()
    if not value:
        return "#00ff00"
    if not value.startswith("#"):
        value = "#" + value
    return value.lower()


def _hex_to_rgb(hex_value: str) -> tuple[int, int, int]:
    value = _normalize_hex(hex_value).lstrip("#")
    return (int(value[0:2], 16), int(value[2:4], 16), int(value[4:6], 16))


def _prompt_chroma_label(hex_or_name: str) -> str:
    """Return a short lowercase color label for use in prompts."""
    raw = (hex_or_name or "").strip().lower()
    if raw.startswith("#") or (len(raw) == 6 and all(c in "0123456789abcdef" for c in raw)):
        r, g, b = _hex_to_rgb(raw)
        if max(r, g, b) - min(r, g, b) < 18:  # achromatic
            brightness = (r + g + b) / 3.0
            if brightness < 48:
                return "black"
            if brightness > 207:
                return "white"
            return "gray"
        if g >= r and g >= b and g - max(r, b) > 40:
            return "green"
        if b >= r and b >= g and b - max(r, g) > 40:
            return "blue"
        if r >= g and r >= b and r - max(g, b) > 40:
            return "red"
        if r > 120 and b > 120 and g < 120:
            return "purple"
        if r > 180 and g > 180 and b < 120:
            return "yellow"
        return "chroma"
    # Label path ("green screen", "purple screen", ...)
    return raw.replace(" screen", "").strip() or "chroma"


# ---------------------------------------------------------------------------
# Stage 1: canvas preparation
# ---------------------------------------------------------------------------

CHROMA_CANVAS_DEFAULT_SIZE = (1920, 1080)  # legacy landscape fallback only
CHROMA_CANVAS_SCENE_SCALE_DEFAULT = 0.55  # ~45% breakout space around artwork
CHROMA_CANVAS_SCENE_SCALE_STICKER = 0.50


def artwork_proportional_canvas_size(
    art_w: int,
    art_h: int,
    scene_scale: float = CHROMA_CANVAS_SCENE_SCALE_DEFAULT,
    align: int = 64,
) -> tuple[int, int]:
    """Return a canvas size whose aspect ratio matches the artwork.

    The artwork will occupy exactly ``scene_scale`` of each canvas dimension
    with no distortion, giving uniform breakout space on all sides.  Dimensions
    are rounded up to the nearest ``align`` pixels for GPU/codec compatibility.

    Example: 1000×1316 postcard at scene_scale=0.55 →
        canvas ≈ 1792×2368  (postcard fills 55.8% × 55.6%)
        scale needed in AR: 1/0.558 ≈ 1.79 (both x and y)
    """
    cw = max(align, int(math.ceil(art_w / scene_scale / align)) * align)
    ch = max(align, int(math.ceil(art_h / scene_scale / align)) * align)
    return (cw, ch)
# Sticker-specific: if the input came from a "die-cut" export with a thin
# dark halo, pixels within this luma threshold (0..255) are treated as the
# border and repainted to the chroma color.  Keeps the animated sticker
# edges clean without nuking dark artwork inside the silhouette.
STICKER_BORDER_LUMA_THRESHOLD = 28


def prepare_chroma_canvas(
    artwork: Image.Image,
    chroma_hex: str,
    canvas_size: tuple[int, int] | None = None,
    scene_scale: float = CHROMA_CANVAS_SCENE_SCALE_DEFAULT,
) -> Image.Image:
    """Place ``artwork`` on a chroma canvas with generous breakout space.

    When ``canvas_size`` is *None* (default) the canvas is sized to match the
    artwork's aspect ratio so the postcard fills ``scene_scale`` of **both**
    dimensions uniformly.  This avoids the large ``scale_x`` compensation that
    was required when a portrait postcard was placed on a landscape 1920×1080
    canvas (where the card only filled 23 % of the width, forcing scale_x ≈ 4
    in AR and making the overlay fill the screen).

    Pass an explicit ``canvas_size`` to use the legacy fixed-size behaviour
    (needed for sticker workflows and tests that depend on exact pixel counts).
    """
    artwork_rgba = artwork.convert("RGBA") if artwork.mode != "RGBA" else artwork
    art_w, art_h = artwork_rgba.size
    if art_w <= 0 or art_h <= 0:
        return Image.new("RGB", canvas_size or (1920, 1080), _hex_to_rgb(chroma_hex))

    if canvas_size is None:
        # Artwork-proportional canvas: postcard fills scene_scale × both dims.
        canvas_w, canvas_h = artwork_proportional_canvas_size(art_w, art_h, scene_scale)
        new_w, new_h = art_w, art_h  # no resize required
    else:
        canvas_w, canvas_h = canvas_size
        short_axis = min(canvas_w, canvas_h)
        target_long = max(1, int(round(short_axis * float(scene_scale))))
        if art_w >= art_h:
            scale = target_long / float(art_w)
        else:
            scale = target_long / float(art_h)
        new_w = max(1, int(round(art_w * scale)))
        new_h = max(1, int(round(art_h * scale)))

    chroma_rgb = _hex_to_rgb(chroma_hex)
    canvas = Image.new("RGB", (canvas_w, canvas_h), chroma_rgb)
    resized = (
        artwork_rgba.resize((new_w, new_h), Image.Resampling.LANCZOS)
        if (new_w != art_w or new_h != art_h)
        else artwork_rgba
    )

    left = (canvas_w - new_w) // 2
    top = (canvas_h - new_h) // 2
    mask = resized.split()[-1] if resized.mode == "RGBA" else None
    canvas.paste(resized.convert("RGB"), (left, top), mask=mask)
    return canvas


def prepare_chroma_canvas_sticker(
    sticker: Image.Image,
    chroma_hex: str,
    canvas_size: tuple[int, int] | None = None,  # None = artwork-proportional
    scene_scale: float = CHROMA_CANVAS_SCENE_SCALE_STICKER,
    border_luma_threshold: int = STICKER_BORDER_LUMA_THRESHOLD,
) -> Image.Image:
    """Sticker-aware canvas prep with dark-border scrubbing.

    Die-cut sticker exports routinely carry a 1–3 px near-black ring
    around the artwork.  Under the AI model that ring gets interpreted
    as "this is the subject silhouette" and the chroma-key color seeps
    into it — producing a visible dark halo on the transparent overlay
    at playback.  We pre-emptively repaint any edge-connected pixel
    darker than ``border_luma_threshold`` in the chroma color, *before*
    the sticker hits the canvas, so there is no halo for the model to
    preserve.
    """
    sticker_rgba = sticker.convert("RGBA")
    arr = np.array(sticker_rgba, dtype=np.uint8)

    alpha = arr[..., 3]
    rgb = arr[..., :3].astype(np.float32)
    luma = (0.2126 * rgb[..., 0] + 0.7152 * rgb[..., 1] + 0.0722 * rgb[..., 2])
    dark_mask = luma <= float(border_luma_threshold)
    semi = (alpha > 0) & (alpha < 200)
    border_candidates = dark_mask & (semi | (alpha > 0))
    edge_border = _edge_connected_border_mask(border_candidates)

    if edge_border.any():
        chroma_rgb = np.array(_hex_to_rgb(chroma_hex), dtype=np.uint8)
        arr[edge_border, 0] = chroma_rgb[0]
        arr[edge_border, 1] = chroma_rgb[1]
        arr[edge_border, 2] = chroma_rgb[2]
        arr[edge_border, 3] = 255  # fully opaque chroma so paste doesn't
                                   # leave semi-transparent ghosts.

    cleaned = Image.fromarray(arr, mode="RGBA")
    return prepare_chroma_canvas(
        cleaned,
        chroma_hex,
        canvas_size=canvas_size,
        scene_scale=scene_scale,
    )


def _edge_connected_border_mask(candidate: np.ndarray) -> np.ndarray:
    """Return the subset of ``candidate`` pixels reachable from the image
    border via 4-connectivity.  Interior dark regions (e.g. the pupil of
    an eye in the sticker artwork) are NOT marked as border so we don't
    destroy intentional dark details.
    """
    if not candidate.any():
        return np.zeros_like(candidate, dtype=bool)
    h, w = candidate.shape
    visited = np.zeros_like(candidate, dtype=bool)
    stack: list[tuple[int, int]] = []
    for x in range(w):
        if candidate[0, x]:
            stack.append((0, x))
        if candidate[h - 1, x]:
            stack.append((h - 1, x))
    for y in range(h):
        if candidate[y, 0]:
            stack.append((y, 0))
        if candidate[y, w - 1]:
            stack.append((y, w - 1))
    while stack:
        y, x = stack.pop()
        if visited[y, x]:
            continue
        visited[y, x] = True
        for dy, dx in ((-1, 0), (1, 0), (0, -1), (0, 1)):
            ny, nx = y + dy, x + dx
            if 0 <= ny < h and 0 <= nx < w and candidate[ny, nx] and not visited[ny, nx]:
                stack.append((ny, nx))
    return visited


# ---------------------------------------------------------------------------
# Stage 2: prompt building
# ---------------------------------------------------------------------------

_HARD_EDGE_DIRECTIVES = (
    "SUBJECT EDGES: crisp, high-contrast, fully opaque silhouettes; NO motion "
    "blur, NO transparency halo, NO glow bleed, NO color fringe of any kind. "
    "Every subject pixel is either 100% subject or 100% {chroma} — never a "
    "blended tint."
)
_NO_SPILL_DIRECTIVES = (
    "COLOR SPILL FORBIDDEN: the {chroma} backdrop must NOT tint the subject "
    "or any breakout effect. Particles, splashes, flames, water, light rays, "
    "debris — all carry their OWN colors, never the backdrop's. Keep the "
    "subject's original colors 100% intact."
)
_BACKDROP_DIRECTIVES = (
    "BACKDROP: pure solid {chroma} — flat, uniform, NO gradient, NO shading, "
    "NO texture, NO vignetting, NO atmospheric haze. Every non-subject pixel "
    "is the EXACT same {chroma} value."
)
_CAMERA_LOCK_DIRECTIVES = (
    "CAMERA LOCK: locked tripod. No pan, zoom, push-in, pull-out, dolly, "
    "tilt, parallax, Ken Burns, or re-framing of any kind."
)
# Authored as a single ``{asset}``-parameterised string so it can be re-used
# for stickers / screen prints without wording drift.
_PLATE_LOCK_DIRECTIVES = (
    "{Asset_cap} PLATE LOCK (non-negotiable): the printed {asset} rectangle "
    "is a flat 2D plate glued to the screen like a sticker on glass. Its "
    "four corners occupy the EXACT same pixel coordinates in frame 1 and "
    "the final frame — same pixel width, same pixel height, same position, "
    "every frame. DO NOT scale, grow, shrink, dolly, approach the camera, "
    "or Ken-Burns the {asset}. Artwork inside the rectangle also stays "
    "fixed — no internal zoom or drift."
)
_BREAKOUT_DIRECTIVES = (
    "BREAKOUT: NEW elements (creatures, props, particles, splashes) emerge "
    "from INSIDE the {asset} and reach OUT into the {chroma} area. The "
    "{asset} rectangle itself does NOT grow, scale, or move forward — only "
    "the new elements travel outside. 20-30% of motion energy lives outside "
    "the rectangle, but the rectangle's pixel bounds stay locked. Printed "
    "scene (sky, water, ground) stays inside the {asset}; only subject + "
    "effects leave it."
)
_NO_TEXT_DIRECTIVES = (
    "NO TEXT, NO captions, NO subtitles, NO watermarks, NO UI elements, "
    "NO logos, NO borders."
)


def build_popout_prompt(
    user_prompt: str,
    chroma_hex_or_name: str,
    source_label: str = "postcard",
    asset_type: str = "postcard",
    motion_intensity: str = "Medium",
    loop_mode: bool = False,
    ar_safe_framing: bool = True,
    intense_breakout: bool = True,
    interactive_breakout: bool = False,
) -> str:
    """Standard pop-out prompt for OpenAI Sora, Google Veo, Kling, Seedance.

    The output is a long, explicit directive string that hammers every
    anti-chroma-spill rule we've accumulated.  Models reliably follow
    it in our testing as long as it stays under ~3000 chars.
    """
    chroma = _prompt_chroma_label(chroma_hex_or_name)
    asset_label = (asset_type or "postcard").strip().lower() or "postcard"

    user = (user_prompt or "").strip()
    if interactive_breakout:
        # Clarify "pop out" = subjects extend toward viewer, NOT the card
        # scaling/dollying.  Without this caveat models read "pop out" as
        # a whole-scene dolly-zoom and the postcard grows to fill the frame.
        user = (
            "Subjects and creatures from inside the " + asset_label
            + " physically extend OUT toward the viewer — the "
            + asset_label + " card stays completely flat and the same size. "
            + (user or "Fun, engaging interaction with the viewer.")
        )
    if not user:
        user = "Bring the artwork to life with a short magical animation."
    if "no text" not in user.lower():
        user = user.rstrip(". ") + ". No text at all."

    # "High" motion = subject/particle energy only, never camera energy.
    motion_word = {
        "Subtle": "subtle",
        "High": "bold, high-energy SUBJECT and particle",
    }.get(motion_intensity, "moderate")

    blocks: list[str] = []
    blocks.append(
        f"AR {asset_label} animation from the reference image. Preserve the "
        f"printed design — proportions, subject pose, colors, and composition "
        f"all exactly match the source."
    )
    # Plate lock ALWAYS fires first — before the creative direction — so
    # "pop out" phrasing in the direction can't override the size constraint.
    blocks.append(
        _PLATE_LOCK_DIRECTIVES.format(
            asset=asset_label, Asset_cap=asset_label.upper()
        )
    )
    if ar_safe_framing:
        blocks.append(_CAMERA_LOCK_DIRECTIVES)
    if motion_intensity == "High":
        blocks.append(
            f"HIGH MOTION NOTE: bold/high-energy motion applies ONLY to "
            f"breakout subjects and particles — NOT to camera speed, zoom, "
            f"pan, or {asset_label} scale. Camera = zero motion."
        )
    # User's source label + direction after the hard constraints.
    blocks.append(f"Source: {source_label}. Direction: {user}")
    blocks.append(_BACKDROP_DIRECTIVES.format(chroma=chroma))
    blocks.append(_HARD_EDGE_DIRECTIVES.format(chroma=chroma))
    blocks.append(_NO_SPILL_DIRECTIVES.format(chroma=chroma))
    if intense_breakout:
        blocks.append(
            _BREAKOUT_DIRECTIVES.format(chroma=chroma, asset=asset_label)
        )
    else:
        blocks.append(
            f"All motion stays inside the {asset_label} rectangle; the "
            f"{chroma} area has zero motion."
        )
    blocks.append(
        f"MOTION: {motion_word} motion, cinematic, 4K. Camera = zero motion."
    )
    if loop_mode:
        blocks.append(
            "SEAMLESS LOOP: the final frame must match the opening frame "
            "exactly — identical position, lighting, and motion state. "
            "No abrupt cuts, jumps, or flickers."
        )
    blocks.append(_NO_TEXT_DIRECTIVES)

    return " ".join(blocks)


def build_popout_prompt_grok(
    user_prompt: str,
    chroma_hex_or_name: str,
    source_label: str = "postcard",
    asset_type: str = "postcard",
    motion_intensity: str = "Medium",
    loop_mode: bool = False,
    ar_safe_framing: bool = True,
    intense_breakout: bool = True,
    interactive_breakout: bool = False,
) -> str:
    """xAI Grok Video variant with labeled blocks.

    Grok's instruction tuner gives disproportionately better results
    when directives arrive as uppercase labeled blocks (``CAMERA:``,
    ``BACKDROP:``, ``SUBJECT:``) rather than flowing prose.  Keep each
    block short; Grok drops detail after ~600 tokens.

    Block order matters: PLATE LOCK and CAMERA come *before* DIRECTION
    so the hard constraints are the first thing Grok sees and cannot be
    overridden by the creative direction that follows.
    """
    chroma = _prompt_chroma_label(chroma_hex_or_name)
    asset_label = (asset_type or "postcard").strip().lower() or "postcard"

    user = (user_prompt or "").strip()
    if interactive_breakout:
        # Clarify "pop out" = subjects extend toward viewer, NOT the card
        # scaling/dollying.  Without this caveat Grok reads "pop out" as
        # a whole-scene dolly-zoom and the postcard grows to fill the frame.
        user = (
            "Subjects and creatures from inside the " + asset_label
            + " physically extend OUT toward the viewer — the "
            + asset_label + " card itself stays completely flat, fixed, and "
            "the same size throughout. "
            + (user or "Fun, engaging interaction with the viewer.")
        )
    if not user:
        user = "Bring the artwork to life with a short magical animation."

    # "High" motion = subject/particle energy only, never camera energy.
    # Spell this out explicitly so Grok doesn't translate "bold, high-energy"
    # into a camera dolly or Ken-Burns zoom on the postcard.
    motion_word = {
        "Subtle": "subtle",
        "High": "bold, high-energy SUBJECT and particle",
    }.get(motion_intensity, "moderate")

    lines: list[str] = []

    # ── Task framing — first thing Grok reads ───────────────────────────
    # Frame the task as ADDITIVE (add new elements) rather than TRANSFORMATIVE
    # (animate the scene).  Additive framing prevents Grok from treating the
    # prompt as license to reframe, zoom, or dolly toward the subject.
    # Does the caller actually want anything to leave the plate?  If not, the
    # task must NOT be framed as a "pop-out … extend into the border area":
    # that framing is the first thing Grok reads, it outranks the later
    # "BREAKOUT: none", and Grok resolves the contradiction by dollying the
    # whole plate at the camera (or bursting it) within the first frames.
    wants_breakout = bool(intense_breakout or interactive_breakout)

    if wants_breakout:
        lines.append(
            f"TASK: Augmented-reality pop-out effect. "
            f"The reference image is a STATIC BACKGROUND PLATE — it does NOT "
            f"move, zoom, scale, or change in any way. "
            f"Your job: ADD NEW animated elements that emerge from inside the "
            f"{asset_label} and extend into the {_prompt_chroma_label(chroma_hex_or_name)} "
            f"border area. The {asset_label} rectangle is a flat 2D sticker "
            f"locked to the screen; only the NEW elements you add may move."
        )
    else:
        lines.append(
            f"TASK: Contained in-plate animation. "
            f"The reference image is a STATIC BACKGROUND PLATE — it does NOT "
            f"move, zoom, scale, or change in any way. "
            f"Your job: bring the artwork to life ENTIRELY WITHIN the "
            f"{asset_label} rectangle. NOTHING emerges, extends, pops out, "
            f"grows, or crosses into the "
            f"{_prompt_chroma_label(chroma_hex_or_name)} border area. "
            f"The {asset_label} rectangle is a flat 2D sticker locked to the "
            f"screen at a fixed size."
        )

    # ── Hard constraints ─────────────────────────────────────────────────
    # The anti-dolly caveat.  interactive_breakout already injects its own
    # copy of this into DIRECTION, and the breakout-ON path is known-good
    # (the moose and the single-bear takes both came out right), so it is
    # added ONLY on the contained path — where its absence is what let Grok
    # dolly the plate at the camera.
    if not wants_breakout:
        lines.append(
            f"PLATE SIZE LOCK: The {asset_label} card itself stays completely "
            f"flat, fixed, and exactly the same size throughout — zero zoom, "
            f"zero push-in, zero scaling, no dolly, no approach toward the "
            f"camera, in every single frame including the first."
        )

    if wants_breakout:
        lines.append(
            f"POSTCARD PLATE LOCK: The printed {asset_label} rectangle is a "
            f"fixed 2D element — same pixel position, same pixel size, in EVERY "
            f"frame. Zero zoom. Zero push-in. Zero Ken Burns. Zero drift. "
            f"Artwork inside the rectangle stays still; only NEW breakout "
            f"elements that emerge FROM it may move."
        )
    else:
        lines.append(
            f"POSTCARD PLATE LOCK: The printed {asset_label} rectangle is a "
            f"fixed 2D element — same pixel position, same pixel size, in EVERY "
            f"frame. Zero zoom. Zero push-in. Zero Ken Burns. Zero drift. "
            f"ALL animation happens strictly within the rectangle's pixel "
            f"bounds. No element may cross the rectangle edge."
        )
    if ar_safe_framing:
        lines.append(
            "CAMERA: Locked tripod. No pan, zoom, push-in, pull-out, dolly, "
            "tilt, parallax, or Ken Burns of any kind."
        )
    else:
        lines.append("CAMERA: Locked. No zoom, no camera movement.")
    if motion_intensity == "High":
        lines.append(
            "HIGH MOTION: bold energy applies ONLY to the breakout subjects "
            "and particles — camera stays perfectly still, postcard stays "
            "perfectly still. Only the NEW elements move."
        )

    # ── Creative direction ───────────────────────────────────────────────
    lines.append(f"SOURCE: {source_label}.")
    lines.append(f"DIRECTION: {user}")

    # ── Backdrop / subject quality ───────────────────────────────────────
    lines.append(
        f"BACKDROP: solid {chroma}. Flat, uniform hex value. No gradient, "
        "no shading, no texture, no haze, no vignette."
    )
    lines.append(
        f"SUBJECT: crisp hard edges. Fully opaque. No motion blur, no halo, "
        f"no transparency ramp, no {chroma} tint on the subject pixels."
    )
    lines.append(
        f"SPILL: zero. Subject keeps its original colors. Breakout effects "
        f"carry their own colors — never the {chroma} backdrop."
    )

    # ── Breakout behavior ────────────────────────────────────────────────
    if intense_breakout:
        lines.append(
            f"BREAKOUT: NEW subject elements emerge from inside the "
            f"{asset_label} and reach OUT into the {chroma} area toward the "
            f"viewer. The {asset_label} rectangle itself does NOT move, "
            f"scale, or approach the camera — only the new breakout elements "
            f"travel outside. 20-30% of motion energy lives outside the "
            f"rectangle; the rectangle's pixel bounds remain locked."
        )
    else:
        lines.append(
            f"BREAKOUT: none. All motion stays inside the {asset_label} "
            f"rectangle."
        )
    lines.append(
        f"MOTION: {motion_word} motion, cinematic 4K. Camera = zero motion."
    )
    if loop_mode:
        lines.append(
            "LOOP: seamless. Final frame matches opening frame exactly."
        )
    lines.append("NEGATIVE: no text, no captions, no watermarks, no UI, no borders, "
                 "no camera zoom, no Ken Burns, no postcard scale change.")

    return "\n".join(lines)


# ---------------------------------------------------------------------------
# Stage 3: post-process keying
# ---------------------------------------------------------------------------

def detect_chroma_from_video(video_path: Path | str, sample_frames: int = 5) -> str | None:
    """Sample corner pixels across several frames of ``video_path`` and
    return the most common hex color, or ``None`` if probing fails.

    Useful as a fallback when the run metadata doesn't carry a
    ``chroma_key_hex`` — the four corners are almost always backdrop
    pixels, so a cross-frame majority vote is very reliable.
    """
    path = Path(video_path)
    if not path.exists():
        return None
    ffprobe = _shutil.which("ffprobe")
    ffmpeg = _get_ffmpeg_exe()

    total_frames = 0
    if ffprobe:
        try:
            out = subprocess.run(
                [
                    ffprobe,
                    "-v", "error",
                    "-select_streams", "v:0",
                    "-count_packets",
                    "-show_entries", "stream=nb_read_packets",
                    "-of", "csv=p=0",
                    str(path),
                ],
                capture_output=True,
                text=True,
                timeout=10,
                check=False,
            )
            total_frames = int((out.stdout or "0").strip() or "0")
        except Exception:
            total_frames = 0

    counts: dict[str, int] = {}
    step = max(1, total_frames // max(1, sample_frames)) if total_frames else 5
    for idx in range(sample_frames):
        seek = (idx * step) if total_frames else idx * 0.5
        cmd = [
            ffmpeg,
            "-y",
            "-ss", str(seek if total_frames == 0 else 0),
            "-i", str(path),
            "-vf", (
                f"select='eq(n\\,{idx * step})',crop=8:8:4:4,scale=1:1:flags=lanczos"
                if total_frames
                else "crop=8:8:4:4,scale=1:1:flags=lanczos"
            ),
            "-vframes", "1",
            "-f", "image2pipe",
            "-vcodec", "png",
            "-",
        ]
        try:
            proc = subprocess.run(cmd, capture_output=True, timeout=20, check=False)
        except Exception:
            continue
        if proc.returncode != 0 or not proc.stdout:
            continue
        try:
            from io import BytesIO
            img = Image.open(BytesIO(proc.stdout)).convert("RGB")
        except Exception:
            continue
        r, g, b = img.getpixel((0, 0))
        hex_val = f"#{r:02x}{g:02x}{b:02x}"
        counts[hex_val] = counts.get(hex_val, 0) + 1

    if not counts:
        return None
    return max(counts.items(), key=lambda kv: kv[1])[0]


def _rgb_to_hsv_np(rgb_01: np.ndarray) -> np.ndarray:
    """Vectorised RGB→HSV.  ``rgb_01`` is HxWx3 in [0, 1].  Returns HxWx3 HSV."""
    r = rgb_01[..., 0]
    g = rgb_01[..., 1]
    b = rgb_01[..., 2]
    mx = np.max(rgb_01, axis=-1)
    mn = np.min(rgb_01, axis=-1)
    diff = mx - mn

    h = np.zeros_like(mx)
    mask = diff > 1e-6
    rc = np.where(mask, (mx - r) / np.where(diff == 0, 1, diff), 0)
    gc = np.where(mask, (mx - g) / np.where(diff == 0, 1, diff), 0)
    bc = np.where(mask, (mx - b) / np.where(diff == 0, 1, diff), 0)

    h = np.where((mx == r) & mask, (bc - gc), h)
    h = np.where((mx == g) & mask, 2.0 + (rc - bc), h)
    h = np.where((mx == b) & mask, 4.0 + (gc - rc), h)
    h = (h / 6.0) % 1.0

    s = np.where(mx > 1e-6, diff / np.where(mx == 0, 1, mx), 0)
    v = mx
    return np.stack([h, s, v], axis=-1)


def _is_achromatic(hex_value: str, sat_threshold: float = 0.18) -> bool:
    r, g, b = _hex_to_rgb(hex_value)
    _, s, _ = colorsys.rgb_to_hsv(r / 255.0, g / 255.0, b / 255.0)
    return s < sat_threshold


def _build_chroma_matte(
    frame_rgb_01: np.ndarray,
    chroma_hex: str,
    similarity: float = 0.18,
    smoothness: float = 0.08,
) -> np.ndarray:
    """Return an HxW float matte where 1.0 = subject, 0.0 = backdrop.

    Combines a perceptual HSV hue-distance keyer (robust to lighting
    changes on chromatic backdrops) with an RGB Euclidean distance
    keyer (needed when the backdrop is achromatic — a gray screen has
    no hue to lock onto).  The matte is NOT yet cleaned / despilled; it
    is the raw per-pixel probability that survives morphological
    processing downstream.
    """
    cr, cg, cb = _hex_to_rgb(chroma_hex)
    key_rgb = np.array([cr / 255.0, cg / 255.0, cb / 255.0], dtype=np.float32)
    key_hsv = _rgb_to_hsv_np(key_rgb.reshape(1, 1, 3))[0, 0]

    # RGB distance matte — always reliable, works for any backdrop.
    rgb_dist = np.linalg.norm(frame_rgb_01 - key_rgb.reshape(1, 1, 3), axis=-1)
    rgb_matte = np.clip(
        (rgb_dist - similarity) / max(smoothness, 1e-6), 0.0, 1.0
    )

    if _is_achromatic(chroma_hex):
        return rgb_matte.astype(np.float32)

    # HSV hue-distance matte — better for chromatic keys because the
    # subject's luminance can vary wildly without affecting the key.
    frame_hsv = _rgb_to_hsv_np(frame_rgb_01)
    hue_dist = np.abs(frame_hsv[..., 0] - key_hsv[0])
    hue_dist = np.minimum(hue_dist, 1.0 - hue_dist)  # circular distance
    sat_penalty = 1.0 - frame_hsv[..., 1]
    hue_matte = np.clip(
        (hue_dist * 2.0 + sat_penalty * 0.5 - similarity) / max(smoothness, 1e-6),
        0.0, 1.0,
    )

    # Take the min — a pixel needs to pass BOTH tests to count as
    # subject.  If either test flags it as background, it's background.
    return np.minimum(rgb_matte, hue_matte).astype(np.float32)


def _morphological_cleanup(
    matte: np.ndarray,
    erode_px: int = 1,
    dilate_px: int = 1,
    blur_px: int = 1,
) -> np.ndarray:
    """Erode → dilate → blur the matte to kill speckle and soften edges.

    Uses SciPy when available (cleaner Gaussian blur), falls back to
    OpenCV otherwise.
    """
    binary = matte > 0.5

    if _HAS_SCIPY:
        if erode_px > 0:
            binary = binary_erosion(binary, iterations=erode_px)
        if dilate_px > 0:
            binary = binary_dilation(binary, iterations=dilate_px)
        cleaned = binary.astype(np.float32)
        # Smooth edges by remixing binary cleanup with the original
        # soft matte — keeps anti-aliasing on real subject edges.
        cleaned = np.maximum(cleaned, matte * 0.6)
        if blur_px > 0:
            cleaned = gaussian_filter(cleaned, sigma=float(blur_px))
        return np.clip(cleaned, 0.0, 1.0)

    if _HAS_CV2:
        kernel = cv2.getStructuringElement(cv2.MORPH_RECT, (3, 3))
        mask_u8 = (binary.astype(np.uint8)) * 255
        if erode_px > 0:
            mask_u8 = cv2.erode(mask_u8, kernel, iterations=erode_px)
        if dilate_px > 0:
            mask_u8 = cv2.dilate(mask_u8, kernel, iterations=dilate_px)
        cleaned = mask_u8.astype(np.float32) / 255.0
        cleaned = np.maximum(cleaned, matte * 0.6)
        if blur_px > 0:
            size = blur_px * 2 + 1
            cleaned = cv2.GaussianBlur(cleaned, (size, size), 0)
        return np.clip(cleaned, 0.0, 1.0)

    return np.clip(matte, 0.0, 1.0)


def _despill(
    frame_rgb_01: np.ndarray,
    chroma_hex: str,
    matte: np.ndarray,
    strength: float = 0.75,
) -> np.ndarray:
    """Neutralise residual chroma tint on subject edges (channel-agnostic).

    Instead of hardcoding "reduce green", the despill detects which
    channel the key pushes above the others in each pixel and pulls
    just that channel down toward the mean of the other two.  Works
    for green / blue / red / magenta / cyan keys without touching
    healthy subject pixels.
    """
    cr, cg, cb = _hex_to_rgb(chroma_hex)
    key_max_ch = int(np.argmax([cr, cg, cb]))  # dominant channel of the key

    out = frame_rgb_01.copy()
    r = out[..., 0]
    g = out[..., 1]
    b = out[..., 2]

    # Compute the "other two" mean per-pixel.
    if key_max_ch == 0:  # red-dominant key
        other_mean = (g + b) * 0.5
        elevated = r - other_mean
    elif key_max_ch == 1:  # green-dominant key
        other_mean = (r + b) * 0.5
        elevated = g - other_mean
    else:  # blue-dominant key
        other_mean = (r + g) * 0.5
        elevated = b - other_mean

    elevated = np.clip(elevated, 0.0, 1.0)
    # Only despill in edge regions (matte between 0.1 and 0.9) — the
    # full-subject interior should keep its original colors.
    edge_zone = np.clip(1.0 - np.abs(matte - 0.5) * 2.0, 0.0, 1.0)
    pull = elevated * edge_zone * float(strength)

    if key_max_ch == 0:
        out[..., 0] = np.clip(r - pull, 0.0, 1.0)
    elif key_max_ch == 1:
        out[..., 1] = np.clip(g - pull, 0.0, 1.0)
    else:
        out[..., 2] = np.clip(b - pull, 0.0, 1.0)

    return out


# ---------------------------------------------------------------------------
# Per-frame processing driver
# ---------------------------------------------------------------------------

ProgressCallback = Callable[[int, int], None]


def _process_video_frames(
    video_path: Path,
    output_path: Path,
    chroma_hex: str,
    *,
    mode: str,
    similarity: float,
    smoothness: float,
    despill_strength: float,
    erode_px: int,
    dilate_px: int,
    blur_px: int,
    progress: ProgressCallback | None,
) -> Path:
    """Core per-frame driver used by both WebM and despilled-MP4 exports.

    ``mode`` is either ``"alpha"`` (produce a VP9/YUVA420P WebM with baked
    transparency) or ``"despill"`` (produce an H.264 MP4 that still has the
    chroma backdrop but with zero color spill on the subject — the
    downstream WebGL shader handles the final key at playback time).
    """
    if not video_path.exists():
        raise FileNotFoundError(f"Input video not found: {video_path}")
    output_path.parent.mkdir(parents=True, exist_ok=True)

    ffmpeg = _get_ffmpeg_exe()
    ffprobe = _shutil.which("ffprobe")

    # Probe width/height/framerate/audio.
    width = height = 0
    fps = 30.0
    has_audio = False
    if ffprobe:
        try:
            probe = subprocess.run(
                [
                    ffprobe,
                    "-v", "error",
                    "-select_streams", "v:0",
                    "-show_entries", "stream=width,height,r_frame_rate",
                    "-of", "csv=p=0",
                    str(video_path),
                ],
                capture_output=True, text=True, timeout=10, check=False,
            )
            parts = (probe.stdout or "").strip().split(",")
            if len(parts) >= 3:
                width = int(parts[0])
                height = int(parts[1])
                num, _, den = parts[2].partition("/")
                try:
                    fps = float(num) / float(den) if den else float(num)
                except Exception:
                    fps = 30.0
            audio_probe = subprocess.run(
                [
                    ffprobe,
                    "-v", "error",
                    "-select_streams", "a:0",
                    "-show_entries", "stream=codec_type",
                    "-of", "csv=p=0",
                    str(video_path),
                ],
                capture_output=True, text=True, timeout=10, check=False,
            )
            has_audio = "audio" in (audio_probe.stdout or "")
        except Exception:
            pass

    if width <= 0 or height <= 0:
        # Fall back to reading one frame to get dimensions.
        sample = subprocess.run(
            [ffmpeg, "-y", "-i", str(video_path), "-vframes", "1",
             "-f", "image2pipe", "-vcodec", "png", "-"],
            capture_output=True, timeout=30, check=False,
        )
        if sample.returncode == 0 and sample.stdout:
            from io import BytesIO
            img = Image.open(BytesIO(sample.stdout))
            width, height = img.size

    if width <= 0 or height <= 0:
        raise RuntimeError(f"Could not determine dimensions of {video_path}")

    # Stage 1: extract frames as raw RGBA into a temp directory.
    tmp_root = Path(tempfile.mkdtemp(prefix="chroma_pipeline_"))
    frames_dir = tmp_root / "frames"
    frames_dir.mkdir()
    audio_path = tmp_root / "audio.m4a"

    try:
        extract_cmd = [
            ffmpeg, "-y",
            "-i", str(video_path),
            "-vf", "format=rgb24",
            "-start_number", "0",
            str(frames_dir / "f_%06d.png"),
        ]
        subprocess.run(extract_cmd, check=True, capture_output=True)

        if has_audio:
            subprocess.run(
                [ffmpeg, "-y", "-i", str(video_path),
                 "-vn", "-acodec", "copy", str(audio_path)],
                check=False, capture_output=True,
            )

        frame_paths = sorted(frames_dir.glob("f_*.png"))
        total = len(frame_paths)
        if total == 0:
            raise RuntimeError("ffmpeg extracted zero frames")

        processed_dir = tmp_root / "processed"
        processed_dir.mkdir()

        for idx, fp in enumerate(frame_paths):
            img = Image.open(fp).convert("RGB")
            arr = np.asarray(img, dtype=np.float32) / 255.0
            matte = _build_chroma_matte(arr, chroma_hex, similarity, smoothness)
            matte = _morphological_cleanup(matte, erode_px, dilate_px, blur_px)
            arr = _despill(arr, chroma_hex, matte, despill_strength)

            if mode == "alpha":
                rgba = np.zeros((arr.shape[0], arr.shape[1], 4), dtype=np.uint8)
                rgba[..., :3] = np.clip(arr * 255.0, 0, 255).astype(np.uint8)
                rgba[..., 3] = np.clip(matte * 255.0, 0, 255).astype(np.uint8)
                Image.fromarray(rgba, mode="RGBA").save(
                    processed_dir / fp.name, format="PNG"
                )
            else:  # mode == "despill" — keep backdrop but scrub spill
                cr, cg, cb = _hex_to_rgb(chroma_hex)
                key_rgb = np.array([cr / 255.0, cg / 255.0, cb / 255.0],
                                   dtype=np.float32).reshape(1, 1, 3)
                # Mix: where matte ~0, replace with pure chroma (kills
                # any residual tint from model-generated "shadows" on
                # the backdrop); where matte ~1, keep despilled subject.
                mixed = arr * matte[..., None] + key_rgb * (1.0 - matte[..., None])
                rgb_u8 = np.clip(mixed * 255.0, 0, 255).astype(np.uint8)
                Image.fromarray(rgb_u8, mode="RGB").save(
                    processed_dir / fp.name, format="PNG"
                )

            if progress is not None:
                progress(idx + 1, total)

        # Stage 3: mux frames + audio back together.
        if mode == "alpha":
            encode_cmd = [
                ffmpeg, "-y",
                "-framerate", f"{fps:.4f}",
                "-i", str(processed_dir / "f_%06d.png"),
            ]
            if audio_path.exists():
                encode_cmd += ["-i", str(audio_path)]
            encode_cmd += [
                "-c:v", "libvpx-vp9",
                "-pix_fmt", "yuva420p",
                "-b:v", "3M",
                "-auto-alt-ref", "0",
            ]
            if audio_path.exists():
                encode_cmd += ["-c:a", "libopus", "-b:a", "128k",
                               "-map", "0:v:0", "-map", "1:a:0"]
            encode_cmd.append(str(output_path))
        else:
            encode_cmd = [
                ffmpeg, "-y",
                "-framerate", f"{fps:.4f}",
                "-i", str(processed_dir / "f_%06d.png"),
            ]
            if audio_path.exists():
                encode_cmd += ["-i", str(audio_path)]
            encode_cmd += [
                "-c:v", "libx264",
                "-pix_fmt", "yuv420p",
                "-crf", "18",
                "-preset", "medium",
                "-movflags", "+faststart",
            ]
            if audio_path.exists():
                encode_cmd += ["-c:a", "aac", "-b:a", "192k",
                               "-map", "0:v:0", "-map", "1:a:0"]
            encode_cmd.append(str(output_path))

        subprocess.run(encode_cmd, check=True, capture_output=True)
    finally:
        try:
            _shutil.rmtree(tmp_root, ignore_errors=True)
        except Exception:
            pass

    return output_path


def export_despilled_mp4(
    video_path: Path | str,
    chroma_hex: str,
    output_path: Path | str | None = None,
    *,
    similarity: float = 0.18,
    smoothness: float = 0.08,
    despill_strength: float = 0.75,
    erode_px: int = 1,
    dilate_px: int = 1,
    blur_px: int = 1,
    progress: ProgressCallback | None = None,
) -> Path:
    """Produce a despilled MP4 whose backdrop is still the chroma color.

    Use this before ``add_experience_to_gallery`` — the WebGL shader at
    playback time then has a clean source: the subject interior retains
    its original colors, the backdrop is pure solid chroma, and the
    transition band is narrow (no halo).  Far better keying quality
    than shipping the raw model-generated MP4.
    """
    video_path = Path(video_path)
    if output_path is None:
        output_path = video_path.with_name(video_path.stem + "_despilled.mp4")
    output_path = Path(output_path)
    return _process_video_frames(
        video_path, output_path, _normalize_hex(chroma_hex),
        mode="despill",
        similarity=similarity, smoothness=smoothness,
        despill_strength=despill_strength,
        erode_px=erode_px, dilate_px=dilate_px, blur_px=blur_px,
        progress=progress,
    )


def export_transparent_webm(
    video_path: Path | str,
    chroma_hex: str,
    output_path: Path | str | None = None,
    *,
    similarity: float = 0.18,
    smoothness: float = 0.08,
    despill_strength: float = 0.75,
    erode_px: int = 1,
    dilate_px: int = 1,
    blur_px: int = 1,
    progress: ProgressCallback | None = None,
) -> Path:
    """Produce a VP9/YUVA420P WebM with baked transparency (audio preserved).

    Legacy callers that still want a pre-keyed WebM (e.g. external
    players without a shader) should use this; the Vizualizer gallery
    itself runs shader-keying and prefers :func:`export_despilled_mp4`.
    """
    video_path = Path(video_path)
    if output_path is None:
        output_path = video_path.with_name(video_path.stem + "_transparent.webm")
    output_path = Path(output_path)
    return _process_video_frames(
        video_path, output_path, _normalize_hex(chroma_hex),
        mode="alpha",
        similarity=similarity, smoothness=smoothness,
        despill_strength=despill_strength,
        erode_px=erode_px, dilate_px=dilate_px, blur_px=blur_px,
        progress=progress,
    )


__all__ = [
    "prepare_chroma_canvas",
    "prepare_chroma_canvas_sticker",
    "build_popout_prompt",
    "build_popout_prompt_grok",
    "detect_chroma_from_video",
    "export_despilled_mp4",
    "export_transparent_webm",
    "CHROMA_CANVAS_DEFAULT_SIZE",
    "CHROMA_CANVAS_SCENE_SCALE_DEFAULT",
    "CHROMA_CANVAS_SCENE_SCALE_STICKER",
]
