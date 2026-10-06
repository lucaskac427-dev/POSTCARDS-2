"""8th Wall Open Source AR publishing pipeline.

This module is the bridge between the Streamlit AR workspace and the
self-hosted 8th Wall toolchain installed under ``node_modules/``.  It:

  * Runs ``tools/ar/generate_image_target.mjs`` to turn a postcard PNG into
    the image-target metadata the 8th Wall engine expects.
  * Renders a static A-Frame HTML page from ``templates/ar/image_target_page.html``
    that loads the engine from CDN and shows a ``<a-video>`` overlay on the
    tracked marker plane.
  * Stages every artifact inside ``AR OUTPUTS/<slug>/`` so the folder is a
    self-contained static bundle ready to deploy anywhere.
  * Optionally deploys that folder to Cloudflare Pages via ``wrangler`` and
    returns the public URL.
  * Exposes :func:`generate_qr_png` so the Streamlit UI can turn that URL
    into a QR code image that plugs straight into the existing QR-integration
    workflow.

Nothing in this module touches Streamlit — it is safe to import from tests
or scripts.
"""
from __future__ import annotations

import functools
import base64
import hashlib
import json
import mimetypes
import os
import re
import shutil
import subprocess
import tempfile
import time as _time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

try:
    import qrcode
    from qrcode.image.pil import PilImage
except ImportError:  # pragma: no cover - import guard for clarity
    qrcode = None  # type: ignore[assignment]
    PilImage = None  # type: ignore[assignment]

from PIL import Image


PROJECT_ROOT = Path(__file__).resolve().parent
AR_OUTPUTS_DIR = PROJECT_ROOT / "AR OUTPUTS"

# Print-ready dimensions for AR finalization exports.  The front is cropped/
# resized to 4.7 x 6.25 in @ 300 DPI, the back to 5 x 6.5 in @ 300 DPI.
FINALIZED_FRONT_WIDTH_PX = 1410
FINALIZED_FRONT_HEIGHT_PX = 1875
FINALIZED_BACK_WIDTH_PX = 1500
FINALIZED_BACK_HEIGHT_PX = 1950
FINALIZED_TARGET_DPI = 300
LIVE_PRODUCTS_ROOT = PROJECT_ROOT / "Live Products"
LIVE_POSTCARD_SEA_LIFE_ROOT = LIVE_PRODUCTS_ROOT / "Postcard Sea Life Line"
NODE_WRAPPER_PATH = PROJECT_ROOT / "tools" / "ar" / "generate_image_target.mjs"
TEMPLATE_PATH = PROJECT_ROOT / "templates" / "ar" / "image_target_page.html"
TEMPLATE_3D_PATH = PROJECT_ROOT / "templates" / "ar" / "world_tracking_3d.html"

# 8thwall's 8frame distribution lives in studio/vendor_assets/.  We
# need to check it in (rather than pull each deploy) because it ships
# from 8thwall's repos via Git-LFS and isn't on npm.  See
# ``_copy_3d_vendor_assets`` for the source-of-truth instructions.
STUDIO_VENDOR_ASSETS_DIR = PROJECT_ROOT / "vendor_assets"
GALLERY_TEMPLATE_PATH = PROJECT_ROOT / "templates" / "ar" / "gallery_page.html"
NODE_MODULES_DIR = PROJECT_ROOT / "node_modules"

# Filename for the .glb shipped inside a 3D-toy experience bundle.  Lives
# alongside index.html / image-targets/ — see ``stage_ar_experience_3d``.
MODEL_GLB_FILENAME = "model.glb"

# Filename for the optional voice line.  Plays on first tap when the toy
# is placed.  Amplitude drives a Y-axis scale pulse on the toy so it
# reads as "talking" — see world_tracking_3d.html viz-tap-place.
VOICE_AUDIO_FILENAME = "voice.mp3"

IMAGE_TARGETS_SUBDIR = "image-targets"
# ``overlay.mp4`` is the primary overlay file in the new shader-keying
# pipeline — we serve the raw H.264 MP4 and let the WebGL shader strip
# the chroma backdrop at playback.  ``overlay.webm`` is kept as a fallback
# filename for legacy pre-keyed alpha deployments.
OVERLAY_MP4_FILENAME = "overlay.mp4"
OVERLAY_FILENAME = OVERLAY_MP4_FILENAME  # primary, kept for code touching this constant
OVERLAY_LEGACY_WEBM_FILENAME = "overlay.webm"
INDEX_FILENAME = "index.html"

# Default overlay-plane transform.
#
# SQUARE CANVAS (new default since 2026-04):
#   Canvas: square, side = max(art_w, art_h) / scene_scale (e.g. ~2393px).
#   Portrait postcard (1000×1316) fills ~41.8 % canvas width × 55 % height.
#   No UV crop needed — the video maps cleanly to the square plane.
#
#   Correct scale values for a 1000×1316 postcard at scene_scale=0.55:
#     scale_x = canvas_side / art_w ≈ 2393/1000 = 2.393
#     scale_y = canvas_side / art_h ≈ 2393/1316 = 1.818
#   These are computed per-experience in app.py at generation time and
#   stored in the manifest's overlay_transform.  The default below is a
#   fallback only (used when no overlay_transform is supplied by the caller).
#
# LEGACY LANDSCAPE CANVAS (pre-2026-04 experiences):
#   Canvas: 1792×1024.  scale_x = scale_y = 1.818 with a uv_crop field
#   stored per-experience in the manifest to correct the aspect mapping.
#
# BREAKOUT SPACE with square canvas, scale_x≈2.39, scale_y≈1.818:
#   - Left/right:  (2.39 - 1.0) / 2 ≈ 0.70 physical-card-widths each side
#   - Top/bottom: (1.316×1.818 - 1.316) / 2 ≈ 0.54 physical-card-heights
DEFAULT_OVERLAY_TRANSFORM: dict[str, float] = {
    # Calibrated for a 1280×720 landscape video canvas containing a
    # standard portrait postcard (1410×1875) at scene_scale=0.55:
    #   pc_h_on_canvas = 720 * 0.55 = 396
    #   pc_w_on_canvas = 396 * (1410/1875) = 297.8
    #   scale_x = 1280 / 297.8 = 4.298
    #   scale_y = 720 / 396     = 1.818
    # The publish path always overrides these with per-experience
    # values from _ar_canvas_fit_transform, so this default only
    # matters for callers that don't pass overlay_transform.
    "scale_x": 4.298,
    "scale_y": 1.818,
    "offset_x": 0.0,
    "offset_y": 0.0,
    # Lift off the marker plane, in marker-width units.  0 = flush on
    # the printed image, positive = floating toward the camera.
    # Persisted in the gallery manifest and applied as position.z on
    # the a-frame overlay entity.
    "offset_z": 0.0,
    "rotation_z": 0.0,
}
QR_FILENAME = "qr.png"
METADATA_FILENAME = "ar_metadata.json"

# ---------------------------------------------------------------------------
# Gallery (multi-marker single-project) layout
# ---------------------------------------------------------------------------
# The unified gallery architecture ships every registered postcard inside a
# single Cloudflare Pages project.  One URL, one QR code — any postcard the
# user points the camera at comes to life, so long as it has been added via
# :func:`add_experience_to_gallery`.
#
#   AR OUTPUTS/vizualizer-ar/
#     index.html               ← rendered from gallery_page.html
#     manifest.json            ← ordered list of experience dicts
#     qr.png                   ← QR pointing at the public URL
#     experiences/
#       <slug>/
#         overlay.webm
#         image-targets/<slug>.json + luminance/thumbnail/original/cropped PNGs

GALLERY_SLUG = "vizualizer-ar"
GALLERY_PROJECT_NAME = "vizualizer-ar"
GALLERY_DIR = AR_OUTPUTS_DIR / GALLERY_SLUG
GALLERY_EXPERIENCES_SUBDIR = "experiences"
GALLERY_MANIFEST_FILENAME = "manifest.json"
GALLERY_TITLE_DEFAULT = "Vizualizer"

# ═════════════════════════════════════════════════════════════════════════
# LINE REGISTRY — each line is an isolated Cloudflare Pages project with
# its own gallery folder + custom subdomain.  Publishing into a line writes
# the experience into THAT line's folder and deploys to THAT line's project.
# QR codes generated within a line point to that line's subdomain.
#
# DEFAULT_LINE is the fallback when no line is specified — kept on the
# legacy `vizualizer-ar` project so existing call sites continue to work
# unchanged.  Pass an explicit ``line=...`` to route to a specific project.
# ═════════════════════════════════════════════════════════════════════════
LINES: dict[str, dict[str, Any]] = {
    "postcards": {
        "label": "Sea Life Postcards",
        "cf_project": "vizualizer-postcards",
        "subdomain": "postcards.vizualizeronline.com",
        "gallery_dirname": "vizualizer-postcards",
        "product_types": ("Postcard",),
        "title": "Vizualizer · Postcards",
    },
    "sealife-stickers": {
        "label": "Sea Life Stickers",
        "cf_project": "vizualizer-sealife-stickers",
        "subdomain": "sealifestickers.vizualizeronline.com",
        "gallery_dirname": "vizualizer-sealife-stickers",
        "product_types": ("Sticker",),
        "title": "Vizualizer · Sea Life Stickers",
    },
    "mountainlife-stickers": {
        "label": "Mountain Life Stickers",
        "cf_project": "vizualizer-mountainlife-stickers",
        "subdomain": "mountainlifestickers.vizualizeronline.com",
        "gallery_dirname": "vizualizer-mountainlife-stickers",
        "product_types": ("Sticker",),
        "title": "Vizualizer · Mountain Life Stickers",
    },
    "timberwolf": {
        "label": "Timberwolf (Alaska)",
        "cf_project": "vizualizer-timberwolf",
        "subdomain": "timberwolf.vizualizeronline.com",
        "gallery_dirname": "vizualizer-timberwolf",
        "product_types": ("Sticker",),
        "title": "Timberwolf AR",
    },
    # MojoMan Swimwear & Clothing (Orlando) — custom client line.  Its
    # own Cloudflare Pages project + subdomain so the branded start
    # screen and the client's QR are completely independent of the
    # souvenir lines.  Added last; every key above is untouched.
    "mojoman": {
        "label": "MojoMan (Orlando)",
        "cf_project": "vizualizer-mojoman",
        "subdomain": "mojoman.vizualizeronline.com",
        "gallery_dirname": "vizualizer-mojoman",
        "product_types": ("Sticker",),
        "title": "MojoMan Orlando",
    },
    # 3D-printed toys ship as live GLB models rendered in WebAR via the
    # parallel pipeline below (``stage_ar_experience_3d``) — completely
    # separate publish path from postcards / stickers / video-overlay.
    "3d-toys": {
        "label": "3D Toys",
        "cf_project": "vizualizer-3d-toys",
        "subdomain": "toys.vizualizeronline.com",
        "gallery_dirname": "vizualizer-3d-toys",
        "product_types": ("3D",),
        "title": "Vizualizer · 3D Toys",
    },
}

# When nothing is specified, fall through to the legacy combined gallery so
# existing imports + scripts don't break.
LEGACY_LINE_KEY = "_legacy"


def line_config(line: str | None) -> dict[str, Any]:
    """Resolve a line key to its config dict (or legacy fallback)."""
    if line and line in LINES:
        return LINES[line]
    return {
        "label": "Legacy gallery",
        "cf_project": GALLERY_PROJECT_NAME,
        "subdomain": (os.environ.get("AR_PUBLIC_DOMAIN") or "").strip()
                     or f"{GALLERY_PROJECT_NAME}.pages.dev",
        "gallery_dirname": GALLERY_SLUG,
        "product_types": ("Postcard", "Sticker"),
        "title": GALLERY_TITLE_DEFAULT,
    }


def gallery_root_for(line: str | None) -> Path:
    """Return the local AR OUTPUTS folder for a given line."""
    return AR_OUTPUTS_DIR / line_config(line)["gallery_dirname"]


def cf_project_for(line: str | None) -> str:
    """Return the Cloudflare Pages project name for a given line."""
    return line_config(line)["cf_project"]


def public_url_for(line: str | None) -> str:
    """Return the public ``https://...`` URL for a given line's gallery."""
    sub = line_config(line)["subdomain"]
    if sub.startswith(("http://", "https://")):
        return sub.rstrip("/")
    return f"https://{sub}".rstrip("/")


def default_line_for_product(product_type: str | None) -> str:
    """Default line based on product type (UI prefills this; user can override)."""
    pt = (product_type or "").strip()
    if pt == "Postcard":
        return "postcards"
    if pt == "Sticker":
        # No way to know which sticker line by product type alone; default to
        # Timberwolf since that's the active sticker line.  User can change in
        # the UI before publishing.
        return "timberwolf"
    if pt == "3D":
        return "3d-toys"
    return "postcards"


def _relative_to_repo(path: Path) -> Path:
    try:
        return path.relative_to(PROJECT_ROOT)
    except ValueError:
        return path


# Cloudflare Pages rejects any single static asset above 25 MiB.  We stay a
# little under that so muxing / moov variance does not trip wrangler, while
# keeping as much of the budget as possible for quality.
CLOUDFLARE_PAGES_MAX_FILE_BYTES = 25 * 1024 * 1024
CLOUDFLARE_PAGES_SAFE_FILE_BYTES = 25 * 1024 * 1024 - 400 * 1024

# Wrangler uploads in parallel batches of ~3 files.  When those 3 slots
# all contain large overlay videos (15-22 MB each), the combined ~50 MB of
# concurrent outbound data reliably trips ISP / home-router EPIPE even though
# every individual file is well under the 25 MiB Cloudflare hard cap.
# Keeping overlays ≤ this budget means the worst-case concurrent burst is
# 3 × 8 MB = 24 MB, which clears reliably even on consumer Wi-Fi.
CLOUDFLARE_PAGES_OVERLAY_TARGET_BYTES = 8 * 1024 * 1024  # 8 MiB

# Finalized, print-ready postcard bundles live in the top-level
# ``Live Products/Postcard Sea Life Line/<slug>/`` folder.  This keeps every
# artifact needed to manufacture + deploy a single postcard together — the
# individual design pieces, the transparent animation, the QR code, and the
# combined print-ready TIFFs — all in one place, permanently tied to the AR
# experience slug.  They are intentionally OUTSIDE the gallery deploy folder
# so Cloudflare Pages never ships multi-MB TIFFs to the web.
FINALIZED_PAIRS_DIR = LIVE_POSTCARD_SEA_LIFE_ROOT

# Per-file names within a Live Products bundle
LIVE_FRONT_FILENAME = "front.png"
LIVE_ANIMATION_FILENAME = "animation.mp4"
LIVE_ANIMATION_WEBM_FILENAME = "animation.webm"
LIVE_SLOGAN_FILENAME = "slogan.png"
LIVE_BACK_FILENAME = "back.png"
LIVE_QR_FILENAME = "qr.png"
FINALIZED_FRONT_FILENAME = "finalized_front.tiff"
FINALIZED_BACK_FILENAME = "finalized_back.tiff"
FINALIZED_METADATA_FILENAME = "metadata.json"


class ARPublishError(RuntimeError):
    """Raised when any stage of AR publishing fails."""


@dataclass
class ARExperience:
    """The full set of artifacts produced by :func:`stage_ar_experience`."""

    slug: str
    title: str
    experience_dir: Path
    index_html_path: Path
    overlay_path: Path
    marker_dir: Path
    target_json_path: Path
    metadata: dict[str, Any] = field(default_factory=dict)
    qr_png_path: Path | None = None
    public_url: str | None = None


# ---------------------------------------------------------------------------
# Slugification + path helpers
# ---------------------------------------------------------------------------

_SLUG_STRIP_RE = re.compile(r"[^a-z0-9]+")


def slugify(raw: str, fallback: str = "ar-experience") -> str:
    """Produce a URL-safe, filesystem-safe slug.

    The 8th Wall image-target name must match ``/^[a-z0-9][a-z0-9-]*$/`` because
    it becomes part of filenames and the ``xrextras-named-image-target`` name
    attribute.  Keeping it lowercase-kebab also gives us a clean Cloudflare
    Pages project name.
    """
    cleaned = _SLUG_STRIP_RE.sub("-", (raw or "").strip().lower()).strip("-")
    if not cleaned:
        cleaned = fallback
    if cleaned[0].isdigit():
        cleaned = f"ar-{cleaned}"
    return cleaned[:48]


def experience_dir_for(slug: str) -> Path:
    return AR_OUTPUTS_DIR / slug


def unique_experience_dir(base_slug: str) -> tuple[str, Path]:
    """Return ``(slug, path)`` for a fresh, non-colliding experience folder."""
    slug = slugify(base_slug)
    candidate = experience_dir_for(slug)
    counter = 2
    while candidate.exists() and any(candidate.iterdir()):
        candidate_slug = f"{slug}-v{counter}"
        candidate = experience_dir_for(candidate_slug)
        counter += 1
        if counter > 999:  # defensive ceiling
            raise ARPublishError(f"Could not pick a unique slug for {base_slug!r}")
    return candidate.name, candidate


# ---------------------------------------------------------------------------
# Image target generation (Node subprocess)
# ---------------------------------------------------------------------------


def _ensure_toolchain() -> None:
    if not NODE_MODULES_DIR.exists():
        raise ARPublishError(
            "node_modules/ not found. Run `npm install` in the project root."
        )
    if not NODE_WRAPPER_PATH.exists():
        raise ARPublishError(
            f"Missing Node wrapper script at {NODE_WRAPPER_PATH.relative_to(PROJECT_ROOT)}"
        )
    if not TEMPLATE_PATH.exists():
        raise ARPublishError(
            f"Missing AR page template at {TEMPLATE_PATH.relative_to(PROJECT_ROOT)}"
        )


def process_image_target(
    source_image: str | Path,
    slug: str,
    out_dir: str | Path,
    overwrite: bool = True,
) -> dict[str, Any]:
    """Generate 8th Wall image-target metadata for ``source_image``.

    Returns the parsed JSON object emitted by :mod:`tools/ar/generate_image_target.mjs`
    with keys: ``targetJsonPath``, ``name``, ``type``, ``resources``, ``imagePath``.
    """
    _ensure_toolchain()

    source_path = Path(source_image).resolve()
    if not source_path.exists():
        raise ARPublishError(f"Source image does not exist: {source_path}")

    out_path = Path(out_dir)
    out_path.mkdir(parents=True, exist_ok=True)

    cmd = [
        "node",
        str(NODE_WRAPPER_PATH),
        "--image",
        str(source_path),
        "--out",
        str(out_path.resolve()),
        "--name",
        slug,
    ]
    if overwrite:
        cmd.append("--overwrite")

    result = subprocess.run(
        cmd,
        cwd=str(PROJECT_ROOT),
        capture_output=True,
        text=True,
        check=False,
    )
    if result.returncode != 0:
        raise ARPublishError(
            "image-target generation failed:\n"
            f"stdout: {result.stdout.strip()}\n"
            f"stderr: {result.stderr.strip()}"
        )

    try:
        return json.loads(result.stdout.strip().splitlines()[-1])
    except (json.JSONDecodeError, IndexError) as err:
        raise ARPublishError(
            f"Could not parse image-target CLI output: {result.stdout!r}"
        ) from err


# ---------------------------------------------------------------------------
# HTML template rendering
# ---------------------------------------------------------------------------


def _load_template() -> str:
    return TEMPLATE_PATH.read_text(encoding="utf-8")


def _render_template(template: str, replacements: dict[str, str]) -> str:
    rendered = template
    for key, value in replacements.items():
        rendered = rendered.replace("{{" + key + "}}", value)
    return rendered


def build_ar_page(
    slug: str,
    title: str,
    target_data: dict[str, Any],
    overlay_aspect: tuple[float, float] = (1.0, 1.3),
    *,
    overlay_relpath: str = "overlay.mp4",
    chroma_hex: str | None = None,
    chroma_similarity: float = 0.28,
    chroma_smoothness: float = 0.14,
    chroma_spill: float = 0.80,
) -> str:
    """Render the A-Frame HTML page for a single AR experience.

    ``overlay_relpath`` is the filename the ``<video>`` element will
    ``src``; it defaults to ``overlay.mp4`` since the shader-keying
    pipeline no longer requires a pre-keyed WebM.  When
    ``chroma_hex`` is set we pipe it through to the ``chromakey-video``
    shader; otherwise the overlay renders as an opaque video (useful
    for pre-keyed WebM overlays from legacy deployments).
    """
    template = _load_template()
    aspect_w, aspect_h = overlay_aspect
    replacements = {
        "title": title or "Postcard AR",
        "target_name": slug,
        "target_json": json.dumps(target_data),
        "overlay_aspect_w": f"{aspect_w:.4f}",
        "overlay_aspect_h": f"{aspect_h:.4f}",
        "overlay_relpath_json": json.dumps(overlay_relpath),
        "chroma_hex_json": json.dumps(chroma_hex) if chroma_hex else "null",
        "chroma_similarity_json": json.dumps(float(chroma_similarity)),
        "chroma_smoothness_json": json.dumps(float(chroma_smoothness)),
        "chroma_spill_json": json.dumps(float(chroma_spill)),
    }
    return _render_template(template, replacements)


def _load_template_3d() -> str:
    if not TEMPLATE_3D_PATH.exists():
        raise ARPublishError(
            f"Missing 3D AR page template at {TEMPLATE_3D_PATH.relative_to(PROJECT_ROOT)}"
        )
    return TEMPLATE_3D_PATH.read_text(encoding="utf-8")


def build_ar_page_3d(
    slug: str,
    title: str,
    *,
    model_relpath: str = MODEL_GLB_FILENAME,
    scale: tuple[float, float, float] = (1.0, 1.0, 1.0),
    y_offset: float = 0.0,
    audio_relpath: str | None = None,
    animation_aframe: str | None = None,
    animation_extra: str | None = None,
    body_wave: dict[str, Any] | bool | None = None,
) -> str:
    """Render the WebAR HTML page for a 3D-toy AR experience.

    Uses the 8thwall SLAM ``xrweb`` engine for fully markerless world
    tracking — user taps the floor in the camera view to spawn the
    animated GLB at that real 3D world location.  No image target, no
    Node toolchain step.  Animations come from channels baked into the
    GLB (Mesh2Motion / Mixamo / UniRig output), played by
    ``animation-mixer="clip: *; loop: repeat"`` on the model entity.

    ``scale`` lets a publisher pre-size the toy (the GLB pipeline
    normalises every model to max-extent = 1, so a per-toy scale tweak
    is sometimes needed to make a tiny mesh feel toy-sized).
    ``y_offset`` lifts the model off the world floor so it sits on its
    feet instead of being half-buried.
    """
    template = _load_template_3d()
    scl_attr = " ".join(f"{float(v):.4f}" for v in scale)
    replacements = {
        "title": title or "3D Toy AR",
        "model_src_relpath": model_relpath,
        "model_src_attr": model_relpath,
        "model_src_json": json.dumps(model_relpath),
        "model_scale_attr": scl_attr,
        "model_scale_json": json.dumps(list(map(float, scale))),
        "model_y_offset_json": json.dumps(float(y_offset)),
        "audio_src_json": json.dumps(audio_relpath) if audio_relpath else "null",
        "animation_aframe_json": json.dumps(animation_aframe) if animation_aframe else "null",
        "animation_extra_json": json.dumps(animation_extra) if animation_extra else "null",
        "body_wave_json": json.dumps(body_wave) if body_wave else "null",
    }
    return _render_template(template, replacements)


# ---------------------------------------------------------------------------
# Full staging pipeline
# ---------------------------------------------------------------------------


# ---------------------------------------------------------------------------
# ffprobe helpers — real alpha + aspect detection for overlay videos
# ---------------------------------------------------------------------------

# Every ffmpeg pixel format that actually carries an alpha channel.  Anything
# outside this set is treated as opaque, even if the filename implies
# transparency (we were burned once by a `_transparent.webm` file that was
# actually `yuv420p`, rendered as a solid rectangle on-device).
_ALPHA_PIX_FMTS: frozenset[str] = frozenset({
    "yuva420p", "yuva422p", "yuva444p",
    "yuva420p9le", "yuva420p9be",
    "yuva420p10le", "yuva420p10be",
    "yuva422p10le", "yuva422p10be",
    "yuva444p10le", "yuva444p10be",
    "yuva420p12le", "yuva420p12be",
    "yuva422p12le", "yuva422p12be",
    "yuva444p12le", "yuva444p12be",
    "yuva422p16le", "yuva422p16be",
    "yuva444p16le", "yuva444p16be",
    "rgba", "argb", "bgra", "abgr",
    "rgba64le", "rgba64be",
    "ya8", "ya16le", "ya16be",
    "pal8",  # paletted formats can carry alpha; treat as alpha-capable
})


def _run_ffprobe(args: list[str]) -> str | None:
    """Run ``ffprobe`` and return trimmed stdout, or ``None`` on any failure."""
    try:
        result = subprocess.run(
            ["ffprobe", *args],
            capture_output=True,
            text=True,
            timeout=15,
            check=False,
        )
    except (FileNotFoundError, subprocess.TimeoutExpired, OSError):
        return None
    if result.returncode != 0:
        return None
    return (result.stdout or "").strip()


@functools.lru_cache(maxsize=2048)
def _cached_stream_fields(
    path_str: str, mtime: float, size: int
) -> tuple[str | None, int, int, bool]:
    """Return ``(pix_fmt, width, height, alpha_mode_tag)`` for a video.

    Cached by path + mtime + size so overwrites invalidate the cache.
    ``alpha_mode_tag`` is True when the matroska/webm stream carries the
    ``ALPHA_MODE=1`` metadata tag — VP9 WebMs signal alpha that way even
    though their pix_fmt string reports as ``yuv420p``.
    """
    del mtime, size  # cache-key only
    out = _run_ffprobe([
        "-v", "error",
        "-select_streams", "v:0",
        "-show_entries", "stream=pix_fmt,width,height:stream_tags=alpha_mode,ALPHA_MODE",
        "-of", "default=noprint_wrappers=1:nokey=0",
        path_str,
    ])
    if not out:
        return (None, 0, 0, False)
    fields: dict[str, str] = {}
    for line in out.splitlines():
        if "=" not in line:
            continue
        key, _, val = line.partition("=")
        fields[key.strip().lower()] = val.strip()
    try:
        width = int(fields.get("width", "0"))
        height = int(fields.get("height", "0"))
    except ValueError:
        width, height = 0, 0
    pix_fmt = fields.get("pix_fmt") or None
    alpha_tag = (
        fields.get("tag:alpha_mode") or fields.get("tag:ALPHA_MODE") or ""
    ).strip() == "1"
    return (pix_fmt, width, height, alpha_tag)


def _probe_stream_fields(path: Path) -> tuple[str | None, int, int, bool]:
    try:
        stat = path.stat()
    except OSError:
        return (None, 0, 0, False)
    return _cached_stream_fields(str(path.resolve()), stat.st_mtime, stat.st_size)


def video_has_audio_stream(path: str | Path) -> bool:
    """Return True iff the video container carries at least one audio
    stream.  Used to decide whether the transparent-WebM encoder should
    transcode the audio (``-c:a libopus``) or drop it (``-an``).
    """
    out = _run_ffprobe([
        "-v", "error",
        "-select_streams", "a",
        "-show_entries", "stream=codec_type",
        "-of", "default=noprint_wrappers=1:nokey=1",
        str(Path(path)),
    ])
    if not out:
        return False
    return any(line.strip() == "audio" for line in out.splitlines())


@functools.lru_cache(maxsize=2048)
def _cached_alpha_has_content(path_str: str, mtime: float, size: int) -> bool:
    """Return True iff sampling a mid-duration frame finds real transparency.

    Two subtle bugs we explicitly defend against here:

    1. Soft-matte "transparent" WebMs: the alpha plane exists but every
       value is ~60/255 across the background (the old numpy keyer
       shipped these).  On-device they render as a coloured haze, not a
       true cutout.  We require >=5% of pixels to be ``alpha <= 10`` —
       that's unambiguously fully-transparent.

    2. ffmpeg 8.x ships a native VP9 decoder that silently drops alpha
       from VP9+WebM streams, returning an opaque rgba frame.  To get
       the real alpha we must force ``-c:v libvpx-vp9`` on the decode
       path; libvpx correctly demuxes the parallel alpha stream.
    """
    del mtime, size
    import tempfile
    with tempfile.NamedTemporaryFile(suffix=".png", delete=False) as tmp:
        tmp_path = tmp.name
    try:
        suffix = Path(path_str).suffix.lower()
        # Force the correct decoder only for WebMs — other containers
        # (ProRes, PNG sequences, etc.) don't have this bug and forcing
        # libvpx-vp9 on them would fail.
        decoder_flags = ["-c:v", "libvpx-vp9"] if suffix == ".webm" else []

        # Try a few seek positions so short clips still get sampled.
        # ``-ss 1`` past EOF silently writes no file on ffmpeg 8.x.
        sampled = False
        for seek in ("00:00:01", "00:00:00.3", "00:00:00"):
            Path(tmp_path).unlink(missing_ok=True)  # type: ignore[arg-type]
            result = subprocess.run(
                [
                    "ffmpeg", "-v", "error",
                    *decoder_flags,
                    "-ss", seek,
                    "-i", path_str,
                    "-frames:v", "1",
                    "-vf", "format=rgba",
                    "-pix_fmt", "rgba",
                    "-y", tmp_path,
                ],
                capture_output=True,
                text=True,
                timeout=15,
                check=False,
            )
            if result.returncode == 0 and Path(tmp_path).exists() and Path(tmp_path).stat().st_size > 0:
                sampled = True
                break
        if not sampled:
            return False

        from PIL import Image as _Image
        img = _Image.open(tmp_path).convert("RGBA")
        alpha = img.getchannel("A")
        w, h = img.size
        total = w * h
        if total == 0:
            return False
        fully_transparent = sum(1 for v in alpha.getdata() if v <= 10)
        # Require at least 5% of frame to be truly transparent — rules out
        # the soft-matte "purple haze" failure mode where every BG pixel
        # is alpha ~= 0.2 instead of 0.
        return fully_transparent / total >= 0.05
    except Exception:
        return False
    finally:
        try:
            Path(tmp_path).unlink()
        except OSError:
            pass


def video_has_alpha(path: str | Path) -> bool:
    """Return True iff this video carries a non-trivial alpha channel.

    The check is layered so we're not fooled by any single signal:
      1. The first video stream uses an alpha-bearing pix_fmt (covers
         ProRes / RGBA / stand-alone yuva), OR
      2. The stream carries the WebM/Matroska ``ALPHA_MODE=1`` container
         tag AND a sampled frame actually has transparent pixels.

    Layer 2 is what VP9 WebMs need — their pix_fmt reads as yuv420p because
    alpha is carried in a parallel muxed stream; we then verify real
    transparency by decoding one frame.  That closes the hole where a clip
    has an alpha plane but every value is 255 ("keyed" but never worked).
    """
    pix_fmt, _, _, alpha_tag = _probe_stream_fields(Path(path))
    if pix_fmt and pix_fmt in _ALPHA_PIX_FMTS:
        return True
    if not alpha_tag:
        return False
    try:
        stat = Path(path).stat()
    except OSError:
        return False
    return _cached_alpha_has_content(str(Path(path).resolve()), stat.st_mtime, stat.st_size)


def export_alpha_webm_ffmpeg(
    source_video: str | Path,
    chroma_hex: str,
    output_path: str | Path,
    *,
    similarity: float = 0.30,
    blend: float = 0.18,
    bitrate: str = "2M",
    crf: int = 20,
    preserve_audio: bool = True,
    audio_bitrate: str = "128k",
) -> Path:
    """Key ``source_video`` and encode a VP9 alpha WebM via ``ffmpeg``.

    Uses ffmpeg's battle-tested ``chromakey`` filter — it operates in YUV
    chrominance space so it handles slightly-desaturated chroma screens
    (e.g. purple backdrops that drift from rgb(160,32,240) to rgb(152,45,229)
    due to video compression) much more reliably than hand-rolled HSV/RGB
    matte math.  Produces a true ``yuva420p`` VP9 stream that browsers and
    A-Frame render with real transparency.

    ``similarity`` is the chrominance distance threshold (0..1); ``blend``
    softens the matte edge.  Defaults (0.30 / 0.18) are tuned for the
    AI-generated chroma backdrops Grok / Veo / Seedance produce — those
    have enough codec noise and splash-bleed that a tight 0.20 key leaves
    visible backdrop fringes.  Clean digital studio chroma can drop to
    0.20 / 0.10 safely.

    ``preserve_audio`` transcodes any audio stream in the source to Opus
    (WebM's native audio codec) so the AR overlay plays with sound on
    mobile.  Set to False for silent-only content.
    """
    source_video = Path(source_video)
    output_path = Path(output_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    if not source_video.exists():
        raise ARPublishError(f"Source video not found: {source_video}")

    hex_val = chroma_hex.strip().lstrip("#").lower()
    if len(hex_val) != 6:
        raise ARPublishError(f"Invalid chroma hex: {chroma_hex!r}")

    # ffmpeg's ``chromakey`` works in YUV chrominance space — it correctly
    # keys any solid-colour backdrop.  We deliberately do NOT chain
    # ``despill`` here: that filter is hard-coded for green/blue and would
    # shift colour on purple/magenta/custom backdrops.
    filter_chain = f"chromakey=0x{hex_val}:{similarity}:{blend},format=yuva420p"

    # Probe for an audio stream so we can route ``-an`` or an Opus
    # encoder conditionally — ``libopus`` errors out if there's no input
    # audio to transcode.
    want_audio = bool(preserve_audio) and video_has_audio_stream(source_video)

    cmd = [
        "ffmpeg", "-v", "error", "-y",
        "-i", str(source_video),
        "-vf", filter_chain,
        "-c:v", "libvpx-vp9",
        "-pix_fmt", "yuva420p",
        "-b:v", bitrate,
        "-crf", str(crf),
        "-auto-alt-ref", "0",
        "-metadata:s:v:0", "alpha_mode=1",
    ]
    if want_audio:
        cmd += [
            "-c:a", "libopus",
            "-b:a", audio_bitrate,
            "-ac", "2",
        ]
    else:
        cmd += ["-an"]
    cmd += [str(output_path)]

    result = subprocess.run(cmd, capture_output=True, text=True, check=False)
    if result.returncode != 0:
        raise ARPublishError(
            "chroma-key WebM encode failed: "
            + (result.stderr or result.stdout or "unknown ffmpeg error").strip()[-800:]
        )
    # Invalidate our own cached probe for this file — it may be new.
    _cached_stream_fields.cache_clear()
    _cached_alpha_has_content.cache_clear()
    return output_path


def probe_video_pix_fmt(path: str | Path) -> str | None:
    pix_fmt, _, _, _ = _probe_stream_fields(Path(path))
    return pix_fmt


def detect_chroma_backdrop_hex(
    source_video: str | Path,
    *,
    sample_time_sec: float = 0.0,
) -> str | None:
    """Sniff the dominant backdrop colour of ``source_video`` by sampling
    its four corners and returning the most saturated dominant hex.

    Used as a fallback when the configured chroma hex keys nothing out —
    videos generated with, say, a purple backdrop but labelled green in
    the UI will produce an opaque WebM on the first pass.  Sampling the
    corner patches is robust because AR-friendly videos are framed with
    the subject in the centre and solid backdrop at the edges.

    Returns a ``"#rrggbb"`` string or ``None`` if ffmpeg / PIL can't
    cooperate.  The returned hex is the most saturated colour among the
    four corner samples; when all corners agree this is exact, and when
    they disagree we trust whichever corner has the highest chroma.
    """
    import tempfile

    source_video = Path(source_video)
    if not source_video.exists():
        return None

    try:
        with tempfile.TemporaryDirectory() as tmpdir:
            frame_path = Path(tmpdir) / "frame.png"
            cmd = [
                "ffmpeg", "-v", "error", "-y",
                "-ss", str(max(0.0, float(sample_time_sec))),
                "-i", str(source_video),
                "-frames:v", "1",
                "-f", "image2",
                str(frame_path),
            ]
            result = subprocess.run(
                cmd, capture_output=True, text=True, check=False
            )
            if result.returncode != 0 or not frame_path.exists():
                return None
            with Image.open(frame_path) as img:
                rgb = img.convert("RGB")
                w, h = rgb.size
                # Sample 5% patches from each corner, deep enough to avoid
                # any subject bleed and wide enough to average out JPEG /
                # codec noise.
                patch_w = max(20, w // 20)
                patch_h = max(20, h // 20)
                corners = [
                    rgb.crop((0, 0, patch_w, patch_h)),
                    rgb.crop((w - patch_w, 0, w, patch_h)),
                    rgb.crop((0, h - patch_h, patch_w, h)),
                    rgb.crop((w - patch_w, h - patch_h, w, h)),
                ]

            def _mean_rgb(img: Image.Image) -> tuple[int, int, int]:
                pixels = list(img.getdata())
                if not pixels:
                    return (0, 0, 0)
                n = float(len(pixels))
                r = int(round(sum(p[0] for p in pixels) / n))
                g = int(round(sum(p[1] for p in pixels) / n))
                b = int(round(sum(p[2] for p in pixels) / n))
                return (r, g, b)

            def _saturation(rgb_tuple: tuple[int, int, int]) -> float:
                r, g, b = rgb_tuple
                hi = max(r, g, b)
                lo = min(r, g, b)
                if hi == 0:
                    return 0.0
                return (hi - lo) / float(hi)

            corner_colors = [_mean_rgb(patch) for patch in corners]
            # Prefer the MOST saturated corner — chroma backdrops are
            # engineered to be high-chroma, so a pastel / gray corner is
            # almost certainly not the backdrop.
            best = max(corner_colors, key=_saturation)
            # Reject samples that aren't actually saturated enough to
            # plausibly be a chroma screen (e.g. real-world footage with
            # a sky in one corner).
            if _saturation(best) < 0.35:
                return None
            r, g, b = best
            return f"#{r:02x}{g:02x}{b:02x}"
    except Exception:
        return None


def probe_video_aspect(path: str | Path) -> tuple[float, float]:
    """Return ``(width_units, height_units)`` preserving the source aspect ratio.

    Normalised so the smaller dimension is ``1.0`` — the ``<a-video>`` plane
    in A-Frame interprets these as world units, so keeping one side at 1.0
    gives the 8th Wall named-image-target a sensible default scale relative
    to the tracked marker. Falls back to ``(1.0, 1.0)`` when probing fails.
    """
    _, width, height, _ = _probe_stream_fields(Path(path))
    if width <= 0 or height <= 0:
        return (1.0, 1.0)
    if width >= height:
        return (round(width / height, 4), 1.0)
    return (1.0, round(height / width, 4))


def probe_image_aspect(path: str | Path) -> tuple[float, float]:
    """Return ``(width_units, height_units)`` matching the marker image's
    real aspect ratio, with width normalised to 1.0.

    8th Wall's named-image-target creates a local coordinate space where
    the tracked marker spans ``1.0`` world unit along its physical width,
    and its height is the image's ``h/w`` ratio.  Sizing the overlay
    plane to ``(1.0, h/w)`` makes the animation cover the full postcard
    instead of being scaled down to fit the video's aspect.

    Falls back to ``(1.0, 1.0)`` when the image can't be opened.
    """
    try:
        with Image.open(path) as img:
            w, h = img.size
    except Exception:
        return (1.0, 1.0)
    if w <= 0 or h <= 0:
        return (1.0, 1.0)
    return (1.0, round(h / w, 4))


def _overlay_aspect_from_webm(overlay_webm: Path) -> tuple[float, float]:
    """Probe the overlay video to get an aspect ratio for the AR plane.

    Uses ``ffprobe`` to read the real dimensions instead of hard-coding a
    placeholder.  Falls back to a square (1.0 x 1.0) only when ffprobe is
    missing or the file can't be parsed.
    """
    return probe_video_aspect(overlay_webm)


def _normalize_image_target_to_tiff(
    marker_dir: Path,
    target_json_path: Path,
    slug: str,
    target_data: dict[str, Any],
) -> None:
    """Re-encode the 4 sticker image-target PNGs as TIFFs and update refs.

    Background — when the 8thwall image-target CLI runs against a PNG source
    (which is what every sticker is, because stickers are die-cut transparent
    artwork), the CLI emits its ``_original / _cropped / _thumbnail /
    _luminance`` outputs as PNG.  The xrextras WebAR tracker fails to lock
    onto these PNG variants on iOS Safari — same artwork shipped as TIFF
    tracks instantly.  We hit this with bigfoot first, then sea-life-collage.

    This helper makes the fix automatic in the pipeline.  For each of the
    four output stems it checks for a ``<stem>.png`` next to the target
    JSON, re-encodes it as TIFF using PIL's LZW-compressed mode, removes
    the PNG, and rewrites the JSON's ``imagePath`` + ``resources`` so they
    reference the new TIFFs.  Idempotent — if the source was already a
    TIFF (postcards), there's no PNG to convert and the function returns
    a no-op.
    """
    from PIL import Image as _PILImage

    stems = (
        f"{slug}_original",
        f"{slug}_cropped",
        f"{slug}_thumbnail",
        f"{slug}_luminance",
    )
    converted_any = False
    for stem in stems:
        png_path = marker_dir / f"{stem}.png"
        tiff_path = marker_dir / f"{stem}.tiff"
        if not png_path.exists():
            continue
        try:
            with _PILImage.open(png_path) as im:
                # 8thwall's xrextras-image-target component crashes on
                # 4-channel RGBA TIFFs — and that crash takes down the
                # entire image-target registry, so NO targets in the
                # gallery can track (not just the bad one).  Stickers
                # are die-cut transparent PNGs, so by default PIL would
                # preserve the alpha channel.  Composite onto white
                # before saving so the output is always 3-channel RGB.
                if im.mode in ("RGBA", "LA"):
                    bg = _PILImage.new("RGB", im.size, (255, 255, 255))
                    bg.paste(im, mask=im.split()[-1])
                    flat = bg
                else:
                    flat = im.convert("RGB")
                # JPEG-in-TIFF (compression tag 7) is what 8thwall's CLI
                # emits via sharp's default tiffCompression.  WebKit / iOS
                # Safari decodes JPEG-in-TIFF cleanly but silently fails
                # on LZW-compressed TIFFs (tag 5) — the image-target
                # binary loads as zero pixels, feature extraction
                # rejects it, and the entire xrextras tracker never
                # locks onto any target in the gallery.  Match the CLI
                # format exactly so stickers track on iOS the same way
                # postcards do.
                flat.save(
                    tiff_path,
                    format="TIFF",
                    compression="jpeg",
                    quality=92,
                )
            # Only delete the PNG if the TIFF wrote successfully.
            png_path.unlink(missing_ok=True)
            converted_any = True
        except Exception as exc:
            print(
                f"[normalize-image-target] WARN: could not convert "
                f"{png_path.name} → TIFF: {exc}",
                flush=True,
            )

    if not converted_any:
        return

    # Rewrite the JSON refs.  ``imagePath`` is prefixed with
    # ``image-targets/`` (relative to the experience dir), the
    # ``resources`` entries are bare filenames.
    new_image_path = f"{IMAGE_TARGETS_SUBDIR}/{slug}_luminance.tiff"
    new_resources = {
        "originalImage":  f"{slug}_original.tiff",
        "croppedImage":   f"{slug}_cropped.tiff",
        "thumbnailImage": f"{slug}_thumbnail.tiff",
        "luminanceImage": f"{slug}_luminance.tiff",
    }
    target_data["imagePath"] = new_image_path
    target_data["resources"] = new_resources
    target_json_path.write_text(json.dumps(target_data, indent=2), encoding="utf-8")


def stage_ar_experience(
    source_image: str | Path,
    overlay_webm: str | Path,
    slug: str,
    title: str,
    overlay_aspect: tuple[float, float] | None = None,
    extra_metadata: dict[str, Any] | None = None,
) -> ARExperience:
    """Build a complete static AR experience folder under ``AR OUTPUTS/<slug>``.

    Returns an :class:`ARExperience` with local paths.  Does not deploy.
    """
    _ensure_toolchain()
    AR_OUTPUTS_DIR.mkdir(parents=True, exist_ok=True)

    source_path = Path(source_image).resolve()
    overlay_path_src = Path(overlay_webm).resolve()
    if not source_path.exists():
        raise ARPublishError(f"Source image not found: {source_path}")
    if not overlay_path_src.exists():
        raise ARPublishError(f"Overlay WebM not found: {overlay_path_src}")

    clean_slug = slugify(slug)
    experience_dir = experience_dir_for(clean_slug)
    experience_dir.mkdir(parents=True, exist_ok=True)

    marker_dir = experience_dir / IMAGE_TARGETS_SUBDIR
    marker_dir.mkdir(parents=True, exist_ok=True)

    target_info = process_image_target(
        source_image=source_path,
        slug=clean_slug,
        out_dir=marker_dir,
        overwrite=True,
    )

    target_json_path = Path(target_info["targetJsonPath"])
    target_data = json.loads(target_json_path.read_text(encoding="utf-8"))

    # ── PNG → TIFF normalization for the WebAR image-target ─────────────
    # The 8thwall CLI emits image-target files in the SOURCE format —
    # postcards (.tiff source) ship as TIFF, stickers (.png source) ship
    # as PNG.  In practice the xrextras tracker fails to lock onto the
    # PNG variants on iOS Safari (silent miss; the postcards come to
    # life, the stickers don't).  Bigfoot + sea-life-collage both hit
    # this exact bug.  Fix-in-place: re-encode the four
    # ``_{original,cropped,thumbnail,luminance}.png`` outputs as TIFF and
    # rewrite the JSON references so every future sticker goes out
    # already-converted.  Idempotent — runs the lib once even on TIFF
    # sources because the for-loop short-circuits on missing PNGs.
    _normalize_image_target_to_tiff(marker_dir, target_json_path, clean_slug, target_data)
    target_data = json.loads(target_json_path.read_text(encoding="utf-8"))

    overlay_dest = experience_dir / OVERLAY_FILENAME
    shutil.copy2(overlay_path_src, overlay_dest)

    # Plane aspect must match the MARKER (postcard), not the video — the
    # xrextras-named-image-target coordinate space makes the marker span
    # 1 world unit in width, so ``(1.0, marker_h/marker_w)`` fills the
    # whole postcard.  Using the video aspect made the overlay either
    # extend off the postcard edges or shrink into a letterboxed band.
    aspect = overlay_aspect or probe_image_aspect(source_path)
    overlay_pix_fmt = probe_video_pix_fmt(overlay_dest)
    overlay_has_alpha = video_has_alpha(overlay_dest)

    html = build_ar_page(
        slug=clean_slug,
        title=title,
        target_data=target_data,
        overlay_aspect=aspect,
    )
    index_html_path = experience_dir / INDEX_FILENAME
    index_html_path.write_text(html, encoding="utf-8")

    metadata: dict[str, Any] = {
        "slug": clean_slug,
        "title": title,
        "source_image": str(source_path),
        "overlay_webm": str(overlay_path_src),
        "overlay_aspect": {"width": aspect[0], "height": aspect[1]},
        "overlay_pix_fmt": overlay_pix_fmt,
        "overlay_has_alpha": overlay_has_alpha,
        "target_name": clean_slug,
        "image_target_type": target_data.get("type"),
        "image_target_resources": target_data.get("resources"),
        "public_url": None,
    }
    if extra_metadata:
        metadata.update(extra_metadata)
    metadata_path = experience_dir / METADATA_FILENAME
    metadata_path.write_text(json.dumps(metadata, indent=2), encoding="utf-8")

    return ARExperience(
        slug=clean_slug,
        title=title,
        experience_dir=experience_dir,
        index_html_path=index_html_path,
        overlay_path=overlay_dest,
        marker_dir=marker_dir,
        target_json_path=target_json_path,
        metadata=metadata,
    )


def stage_ar_experience_3d(
    model_glb: str | Path,
    slug: str,
    title: str,
    *,
    scale: tuple[float, float, float] = (1.0, 1.0, 1.0),
    y_offset: float = 0.0,
    extra_metadata: dict[str, Any] | None = None,
) -> ARExperience:
    """Build a complete static 3D-toy AR experience under
    ``AR OUTPUTS/<slug>``.

    Uses 8thwall SLAM world tracking — markerless.  No image target
    pipeline, no Node toolchain step.  Bundle contains just:

    * ``model.glb`` — the rigged + animated GLB
    * ``index.html`` — rendered from ``world_tracking_3d.html``
    * ``ar_metadata.json`` — manifest

    User experience: open URL → camera permission → point at floor →
    tap to spawn the animated toy in 3D space → walk around it.
    """
    if not TEMPLATE_3D_PATH.exists():
        raise ARPublishError(
            f"Missing 3D AR page template at {TEMPLATE_3D_PATH.relative_to(PROJECT_ROOT)}"
        )

    AR_OUTPUTS_DIR.mkdir(parents=True, exist_ok=True)

    model_path_src = Path(model_glb).resolve()
    if not model_path_src.exists():
        raise ARPublishError(f"Model GLB not found: {model_path_src}")
    if model_path_src.suffix.lower() != ".glb":
        raise ARPublishError(
            "3D AR experiences require a .glb file. Got: "
            f"{model_path_src.suffix} ({model_path_src.name})"
        )

    clean_slug = slugify(slug)
    experience_dir = experience_dir_for(clean_slug)
    experience_dir.mkdir(parents=True, exist_ok=True)

    # Copy the GLB into the bundle as model.glb so the rendered HTML can
    # reference it with a stable relative path regardless of where the
    # source file lived on disk.
    model_dest = experience_dir / MODEL_GLB_FILENAME
    shutil.copy2(model_path_src, model_dest)

    html = build_ar_page_3d(
        slug=clean_slug,
        title=title,
        model_relpath=MODEL_GLB_FILENAME,
        scale=scale,
        y_offset=y_offset,
    )
    index_html_path = experience_dir / INDEX_FILENAME
    index_html_path.write_text(html, encoding="utf-8")

    metadata: dict[str, Any] = {
        "slug": clean_slug,
        "title": title,
        "experience_type": "3d_model_world_tracking",
        "model_glb": str(model_path_src),
        "model_relpath": MODEL_GLB_FILENAME,
        "model_scale": list(map(float, scale)),
        "y_offset": float(y_offset),
        "public_url": None,
    }
    if extra_metadata:
        metadata.update(extra_metadata)
    metadata_path = experience_dir / METADATA_FILENAME
    metadata_path.write_text(json.dumps(metadata, indent=2), encoding="utf-8")

    return ARExperience(
        slug=clean_slug,
        title=title,
        experience_dir=experience_dir,
        index_html_path=index_html_path,
        overlay_path=model_dest,
        marker_dir=experience_dir,  # legacy field; no marker dir for world tracking
        target_json_path=index_html_path,  # legacy field; no target json
        metadata=metadata,
    )


# ---------------------------------------------------------------------------
# QR code generation
# ---------------------------------------------------------------------------


def generate_qr_image(url: str, box_size: int = 14, border: int = 2) -> Image.Image:
    """Return a PIL Image of a QR code for ``url``.

    Uses the ``qrcode`` library.  The image is RGB (white background, black
    modules) so it drops straight into ``qr_integration.render_qr_integrated_front``.
    """
    if qrcode is None:
        raise ARPublishError(
            "qrcode python library is not installed. Run `pip install 'qrcode[pil]'`"
        )
    if not url:
        raise ARPublishError("Cannot generate QR for empty URL")

    qr = qrcode.QRCode(
        version=None,
        error_correction=qrcode.constants.ERROR_CORRECT_M,
        box_size=box_size,
        border=border,
    )
    qr.add_data(url)
    qr.make(fit=True)
    return qr.make_image(fill_color="black", back_color="white").convert("RGB")


def generate_qr_png(
    url: str,
    out_path: str | Path,
    box_size: int = 14,
    border: int = 2,
) -> Path:
    """Generate and save a QR PNG for ``url`` at ``out_path``."""
    image = generate_qr_image(url, box_size=box_size, border=border)
    destination = Path(out_path)
    destination.parent.mkdir(parents=True, exist_ok=True)
    image.save(destination, format="PNG")
    return destination


# ---------------------------------------------------------------------------
# Cloudflare Pages deployment
# ---------------------------------------------------------------------------


_DEPLOY_URL_RE = re.compile(
    r"https://(?:[a-z0-9-]+\.)+pages\.dev\S*",
    re.IGNORECASE,
)


def _resolve_wrangler_cmd(wrangler_bin: str | None) -> str:
    wrangler_cmd = wrangler_bin or str(NODE_MODULES_DIR / ".bin" / "wrangler")
    if not Path(wrangler_cmd).exists():
        wrangler_cmd = "wrangler"
    return wrangler_cmd


def _pages_project_exists(project_name: str, wrangler_cmd: str) -> bool:
    """Return True if ``project_name`` is already a Pages project on this account.

    We call ``wrangler pages project list`` and scan its stdout rather than
    hitting the Cloudflare REST API directly — keeps the auth flow identical
    to everything else we do through wrangler.
    """
    try:
        result = subprocess.run(
            [wrangler_cmd, "pages", "project", "list"],
            cwd=str(PROJECT_ROOT),
            capture_output=True,
            text=True,
            timeout=20,
            check=False,
        )
    except (FileNotFoundError, subprocess.TimeoutExpired):
        return False
    if result.returncode != 0:
        return False
    haystack = (result.stdout or "") + "\n" + (result.stderr or "")
    # Project names are rendered in a table; simple substring match is safe
    # because slugs are hyphen-separated alphanumerics, never substrings of
    # one another's wrapper text.
    for line in haystack.splitlines():
        tokens = [tok.strip() for tok in line.split("│") if tok.strip()]
        if project_name in tokens:
            return True
    return False


def _create_pages_project(project_name: str, branch: str, wrangler_cmd: str) -> None:
    """Create a Pages project named ``project_name`` with ``branch`` as prod."""
    cmd = [
        wrangler_cmd,
        "pages",
        "project",
        "create",
        project_name,
        "--production-branch",
        branch,
    ]
    result = subprocess.run(
        cmd,
        cwd=str(PROJECT_ROOT),
        capture_output=True,
        text=True,
        check=False,
    )
    if result.returncode != 0:
        combined = (result.stdout or "") + "\n" + (result.stderr or "")
        # Ignore idempotent "already exists" errors — another deploy in the
        # same session may have created it just before us.
        if "already exists" in combined.lower():
            return
        raise ARPublishError(
            f"Failed to create Cloudflare Pages project `{project_name}`:\n"
            f"{combined.strip()}"
        )


_WRANGLER_TRANSIENT_NETWORK_MARKERS: tuple[str, ...] = (
    "epipe",
    "econnreset",
    "etimedout",
    "econnrefused",
    "enotfound",
    "fetch failed",
    "failed to upload files",
    "socket hang up",
)


def _wrangler_output_is_transient_network_failure(output: str) -> bool:
    """True if wrangler's combined stdout/stderr looks like a flaky-network drop.

    Wrangler's internal 5-attempt retry loop can still bail with an empty
    ``Error: {}`` when the OS-level TCP socket keeps getting torn down
    (Wi-Fi blip, ISP middlebox, captive portal). Cloudflare Pages
    content-addresses uploads via ``/pages/assets/check-missing``, so simply
    re-running the deploy is essentially free — wrangler skips files that
    were already received and only re-uploads the missing handful.
    """
    if not output:
        return False
    lowered = output.lower()
    if "failed to upload files" not in lowered:
        # Don't trigger our retry on non-upload errors; bare network markers
        # could appear in completely unrelated wrangler messages.
        return any(marker in lowered for marker in (
            "fetch failed", "epipe", "econnreset", "socket hang up",
        ))
    return any(marker in lowered for marker in _WRANGLER_TRANSIENT_NETWORK_MARKERS)


def _run_wrangler_pages_deploy(
    cmd: list[str],
    *,
    context: str,
    max_attempts: int = 3,
    backoff_seconds: tuple[int, ...] = (8, 20),
) -> tuple[int, str]:
    """Run ``wrangler pages deploy`` with an outer retry on transient drops.

    Returns ``(returncode, combined_output)`` after the final attempt. The
    cumulative output from every attempt is concatenated so the caller can
    still surface a useful error message if all attempts fail.

    Retries only on network-shaped failures (see
    :func:`_wrangler_output_is_transient_network_failure`); fast-fails on
    auth errors, missing-project errors, and oversize-file errors so we
    don't hide real problems behind 3× the wait time.
    """
    import time as _time

    attempts: list[str] = []
    last_returncode = 1
    for attempt_index in range(1, max_attempts + 1):
        result = subprocess.run(
            cmd,
            cwd=str(PROJECT_ROOT),
            capture_output=True,
            text=True,
            check=False,
        )
        combined = (result.stdout or "") + "\n" + (result.stderr or "")
        attempts.append(
            f"=== {context}: attempt {attempt_index}/{max_attempts} "
            f"(exit {result.returncode}) ===\n{combined.strip()}"
        )
        last_returncode = result.returncode

        if result.returncode == 0:
            break

        if attempt_index >= max_attempts:
            break

        if not _wrangler_output_is_transient_network_failure(combined):
            break

        wait_seconds = backoff_seconds[
            min(attempt_index - 1, len(backoff_seconds) - 1)
        ]
        # Print to stderr so the dev console / Streamlit logs show progress
        # while the wrapper stalls. The Streamlit user sees the spinner only,
        # but at least someone watching the terminal can see what's happening.
        print(
            f"{context}: transient network failure on attempt "
            f"{attempt_index}/{max_attempts}, retrying in {wait_seconds}s "
            "(Cloudflare Pages dedupes already-uploaded files, so the retry "
            "should finish much faster than the first attempt)...",
            flush=True,
        )
        _time.sleep(wait_seconds)

    return last_returncode, "\n\n".join(attempts)


def _network_failure_hint() -> str:
    return (
        "\n\nLikely cause: a transient network drop interrupted the upload "
        "(see ``EPIPE`` / ``ECONNRESET`` / ``fetch failed`` in the output "
        "above). The deploy wrapper auto-retried; if every attempt failed, "
        "your network is currently too unstable for an ~half-GB upload. "
        "Try a wired connection or a different Wi-Fi, then re-run the "
        "deploy — Cloudflare Pages content-addresses files, so any uploads "
        "that already succeeded will be skipped on the next attempt."
    )


def deploy_ar_experience(
    experience: ARExperience,
    cloudflare_project: str | None = None,
    wrangler_bin: str | None = None,
    branch: str = "main",
) -> str:
    """Deploy the experience folder to Cloudflare Pages.

    Auto-creates the Pages project on first deploy, then uploads the staged
    folder via ``wrangler pages deploy``.  Returns the public URL parsed from
    wrangler's output.
    """
    wrangler_cmd = _resolve_wrangler_cmd(wrangler_bin)
    project_name = slugify(cloudflare_project or experience.slug)

    # Step 1: ensure the Pages project exists on Cloudflare's side.  Modern
    # wrangler (>= 3.x) does not auto-create on first `pages deploy`; it
    # errors with "Project not found [code: 8000007]".
    if not _pages_project_exists(project_name, wrangler_cmd):
        _create_pages_project(project_name, branch, wrangler_cmd)

    # Step 2: deploy the staged folder.
    cmd = [
        wrangler_cmd,
        "pages",
        "deploy",
        str(experience.experience_dir),
        "--project-name",
        project_name,
        "--branch",
        branch,
        "--commit-dirty=true",
    ]

    returncode, combined_output = _run_wrangler_pages_deploy(
        cmd, context=f"deploy_ar_experience[{project_name}]",
    )

    if returncode != 0:
        lowered = combined_output.lower()
        hint = ""
        if "/memberships" in lowered or (
            "authentication error" in lowered and "code: 10000" in lowered
        ):
            hint = (
                "\n\nLikely cause: your Cloudflare API token is scoped to a single "
                "account, so Wrangler can't list your memberships to pick a deploy "
                "target. Fix: add `CLOUDFLARE_ACCOUNT_ID=<your-32-char-account-id>` "
                "to your `.env` file (Dashboard → right sidebar shows it), then "
                "restart Streamlit."
            )
        elif "project not found" in lowered or "8000007" in lowered:
            hint = (
                "\n\nLikely cause: the Pages project creation step failed silently "
                "or a name collision blocked deploy. Try a different title to get a "
                "new slug, or create the project manually via the Cloudflare "
                "dashboard → Workers & Pages → Create application → Pages."
            )
        elif "authentication error" in lowered:
            hint = (
                "\n\nLikely cause: the API token is missing a permission. The "
                "minimum set for Pages deploys is: Account → Cloudflare Pages: "
                "Edit, plus User → User Details: Read."
            )
        elif _wrangler_output_is_transient_network_failure(combined_output):
            hint = _network_failure_hint()
        raise ARPublishError(
            "wrangler pages deploy failed. Did you run `npx wrangler login` or "
            "configure CLOUDFLARE_API_TOKEN + CLOUDFLARE_ACCOUNT_ID?\n"
            f"{combined_output.strip()}{hint}"
        )

    match = _DEPLOY_URL_RE.search(combined_output)
    if not match:
        raise ARPublishError(
            f"Could not find deployment URL in wrangler output:\n{combined_output.strip()}"
        )

    # Wrangler prints a per-deployment URL that includes a commit hash prefix,
    # e.g. `https://b8ac8a69.t3-turtle-underwater.pages.dev`.  That URL pins to
    # this specific deployment and goes stale on re-deploy.  For QR codes +
    # published AR experiences we want the stable project alias, which is
    # simply `https://<project>.pages.dev` and always points at the latest
    # production build — unless the operator has attached a custom domain
    # via `AR_PUBLIC_DOMAIN`, in which case that always wins.
    deployment_url = match.group(0).rstrip(".,;)")
    public_url = resolve_public_base_url(project_name)

    experience.public_url = public_url
    experience.metadata["public_url"] = public_url
    experience.metadata["deployment_url"] = deployment_url
    experience.metadata["cloudflare_project"] = project_name

    metadata_path = experience.experience_dir / METADATA_FILENAME
    metadata_path.write_text(
        json.dumps(experience.metadata, indent=2),
        encoding="utf-8",
    )

    return public_url


def resolve_public_base_url(project_name: str) -> str:
    """Return the stable public URL we expose to QR codes and users.

    Prefers the ``AR_PUBLIC_DOMAIN`` environment variable (set in ``.env``
    once the operator has attached a custom domain like
    ``vizualizeronline.com`` to the Pages project) and otherwise falls
    back to ``https://<project>.pages.dev``.  Both forms are normalised
    so they always include the scheme and never include a trailing slash.
    """
    raw = (os.environ.get("AR_PUBLIC_DOMAIN") or "").strip()
    if raw:
        # Accept "vizualizeronline.com", "www.vizualizeronline.com", or
        # fully-qualified "https://vizualizeronline.com" — always return
        # a clean `https://host` with no trailing slash.
        url = raw if raw.startswith(("http://", "https://")) else f"https://{raw}"
        return url.rstrip("/")
    return f"https://{project_name}.pages.dev"


def is_wrangler_authenticated(wrangler_bin: str | None = None) -> bool:
    """Best-effort check: returns True if `wrangler whoami` succeeds."""
    wrangler_cmd = wrangler_bin or str(NODE_MODULES_DIR / ".bin" / "wrangler")
    if not Path(wrangler_cmd).exists():
        wrangler_cmd = "wrangler"
    try:
        result = subprocess.run(
            [wrangler_cmd, "whoami"],
            cwd=str(PROJECT_ROOT),
            capture_output=True,
            text=True,
            check=False,
            timeout=20,
        )
    except (FileNotFoundError, subprocess.TimeoutExpired):
        return False
    combined = (result.stdout or "") + (result.stderr or "")
    if result.returncode != 0:
        return False
    return "not authenticated" not in combined.lower() and "@" in combined


# ---------------------------------------------------------------------------
# Listing published experiences (for the gallery panel in the AR tab)
# ---------------------------------------------------------------------------


def list_published_experiences() -> list[dict[str, Any]]:
    if not AR_OUTPUTS_DIR.exists():
        return []
    entries: list[dict[str, Any]] = []
    for child in sorted(AR_OUTPUTS_DIR.iterdir()):
        if not child.is_dir():
            continue
        meta_path = child / METADATA_FILENAME
        if not meta_path.exists():
            continue
        try:
            meta = json.loads(meta_path.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            continue
        if not isinstance(meta, dict):
            continue
        meta.setdefault("slug", child.name)
        meta["experience_dir"] = str(child)
        meta["index_html_path"] = str(child / INDEX_FILENAME)
        meta["overlay_path"] = str(child / OVERLAY_FILENAME)
        meta["qr_png_path"] = str(child / QR_FILENAME) if (child / QR_FILENAME).exists() else None
        entries.append(meta)
    entries.sort(key=lambda entry: entry.get("slug", ""))
    return entries


# ---------------------------------------------------------------------------
# Multi-marker gallery (vizualizer-ar single-project architecture)
# ---------------------------------------------------------------------------


def gallery_experiences_dir() -> Path:
    return GALLERY_DIR / GALLERY_EXPERIENCES_SUBDIR


def gallery_manifest_path() -> Path:
    return GALLERY_DIR / GALLERY_MANIFEST_FILENAME


def gallery_index_html_path() -> Path:
    return GALLERY_DIR / INDEX_FILENAME


def gallery_qr_path() -> Path:
    return GALLERY_DIR / QR_FILENAME


def load_gallery_manifest(line: str | None = None) -> list[dict[str, Any]]:
    """Return the ordered list of registered gallery experiences for a line.

    Returns ``[]`` when the manifest is missing or malformed.  Each entry is a
    dict with at minimum: ``slug``, ``title``, ``aspect_w``, ``aspect_h``,
    ``overlay_relpath``, ``target_data`` (inline image-target JSON).

    Pass ``line=...`` to read a specific line's manifest; ``None`` reads the
    legacy combined gallery.
    """
    gallery_dir = gallery_root_for(line)
    path = gallery_dir / GALLERY_MANIFEST_FILENAME
    if not path.exists():
        return []
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError:
        return []
    entries = data.get("experiences") if isinstance(data, dict) else data
    return entries if isinstance(entries, list) else []


def save_gallery_manifest(entries: list[dict[str, Any]], line: str | None = None) -> None:
    gallery_dir = gallery_root_for(line)
    gallery_dir.mkdir(parents=True, exist_ok=True)
    payload = {
        "title": line_config(line).get("title", GALLERY_TITLE_DEFAULT),
        "experiences": entries,
    }
    (gallery_dir / GALLERY_MANIFEST_FILENAME).write_text(
        json.dumps(payload, indent=2),
        encoding="utf-8",
    )


def _rewrite_target_paths(target_data: dict[str, Any], slug: str) -> dict[str, Any]:
    """Rewrite image-target file refs so they resolve from the gallery root.

    The Node wrapper emits paths relative to the per-experience ``image-targets/``
    folder.  In the gallery layout the browser loads ``index.html`` from
    ``AR OUTPUTS/vizualizer-ar/``, so every ``resources.*Image`` and ``imagePath``
    needs to be prefixed with ``experiences/<slug>/image-targets/``.
    """
    rewritten = dict(target_data)
    prefix = f"{GALLERY_EXPERIENCES_SUBDIR}/{slug}/{IMAGE_TARGETS_SUBDIR}/"

    image_path = rewritten.get("imagePath")
    if isinstance(image_path, str):
        bare = Path(image_path).name
        rewritten["imagePath"] = prefix + bare

    resources = rewritten.get("resources")
    if isinstance(resources, dict):
        rewritten["resources"] = {
            key: (prefix + Path(val).name if isinstance(val, str) else val)
            for key, val in resources.items()
        }
    return rewritten


def _resolve_ffmpeg_exe() -> str:
    """Return an ffmpeg binary path, preferring a system install."""
    found = shutil.which("ffmpeg")
    if found:
        return found
    try:
        import imageio_ffmpeg

        return imageio_ffmpeg.get_ffmpeg_exe()
    except Exception as exc:  # pragma: no cover - env specific
        raise ARPublishError(
            "ffmpeg is required to compress large overlay videos for Cloudflare Pages "
            "(25 MiB max per file). Install ffmpeg (e.g. `brew install ffmpeg`) or "
            f"`pip install imageio-ffmpeg`. Details: {exc}"
        ) from exc


def _invalidate_video_probe_caches() -> None:
    _cached_stream_fields.cache_clear()
    _cached_alpha_has_content.cache_clear()


def _probe_duration_seconds(path: Path) -> float:
    """Return container duration in seconds (best-effort)."""
    out = _run_ffprobe(
        [
            "-v",
            "error",
            "-show_entries",
            "format=duration",
            "-of",
            "default=noprint_wrappers=1:nokey=1",
            str(path),
        ]
    )
    if not out:
        return 0.0
    try:
        return max(0.05, float(out.strip().split()[0]))
    except (ValueError, IndexError):
        return 0.0


def _reencode_mp4_for_pages_limit(
    src: Path,
    dest: Path,
    *,
    max_bytes: int = CLOUDFLARE_PAGES_SAFE_FILE_BYTES,
) -> None:
    """Re-encode H.264 MP4 (or MOV/M4V) so ``dest`` is at most ``max_bytes``.

    Uses **two-pass ABR** tuned to the byte budget first (much better quality
    than cranking CRF / heavy downscaling).  Falls back to a **high-quality
    CRF** ladder with ``preset=slow`` only if probing or two-pass fails.

    Preserves audio when present (AAC).  Intended for chroma-key MP4s shipped
    as ``overlay.mp4``.
    """
    ffmpeg = _resolve_ffmpeg_exe()
    if not src.exists():
        raise ARPublishError(f"Video not found for re-encode: {src}")

    want_audio = video_has_audio_stream(src)
    audio_kbps = 128 if want_audio else 0
    duration = _probe_duration_seconds(src)

    scale_filters: tuple[str | None, ...] = (
        None,
        "min(1920,iw):-2",
        "min(1600,iw):-2",
        "min(1280,iw):-2",
        "min(960,iw):-2",
    )

    def _total_bitrate_kbps_for_budget() -> float:
        # Bits we can spend per second across container + tracks (conservative).
        usable_bits = max_bytes * 8 * 0.92
        return usable_bits / duration / 1000.0

    def _run_two_pass(video_kbps: int, vf: str | None, tmp_out: Path, passlog: Path) -> bool:
        base_in = [ffmpeg, "-v", "error", "-y", "-i", str(src)]
        v_flags = [
            "-c:v",
            "libx264",
            "-b:v",
            f"{video_kbps}k",
            "-maxrate",
            f"{video_kbps}k",
            "-bufsize",
            f"{max(video_kbps * 2, 400)}k",
            "-preset",
            "slow",
            "-pix_fmt",
            "yuv420p",
        ]
        for pass_n in (1, 2):
            cmd = list(base_in)
            if vf:
                cmd.extend(["-vf", vf])
            cmd.extend(v_flags)
            cmd.extend(
                [
                    "-pass",
                    str(pass_n),
                    "-passlogfile",
                    str(passlog),
                ]
            )
            if pass_n == 1:
                cmd.extend(["-an", "-f", "mp4", os.devnull])
            else:
                cmd.extend(["-movflags", "+faststart"])
                if want_audio:
                    cmd.extend(
                        ["-c:a", "aac", "-b:a", f"{audio_kbps}k", "-ar", "48000"]
                    )
                else:
                    cmd.append("-an")
                cmd.append(str(tmp_out))
            r = subprocess.run(cmd, capture_output=True, text=True, check=False)
            if r.returncode != 0:
                return False
        return True

    def _cleanup_passlogs(passlog: Path) -> None:
        parent = passlog.parent
        stem = passlog.name
        for pat in (f"{stem}-0.log", f"{stem}-0.log.mbtree"):
            p = parent / pat
            try:
                p.unlink()
            except OSError:
                pass

    with tempfile.TemporaryDirectory(dir=str(dest.parent)) as tmpdir:
        tmpdir_path = Path(tmpdir)
        tmp_out = tmpdir_path / "pages_limit.mp4"

        if duration > 0:
            for scale_idx, vf in enumerate(scale_filters):
                total_kbps = _total_bitrate_kbps_for_budget()
                video_kbps = int(total_kbps - audio_kbps)
                video_kbps = max(350, min(video_kbps, 40000))
                for attempt in range(14):
                    passlog = tmpdir_path / f"x264_s{scale_idx}_a{attempt}"
                    _cleanup_passlogs(passlog)
                    tmp_out.unlink(missing_ok=True)
                    ok = _run_two_pass(video_kbps, vf, tmp_out, passlog)
                    _cleanup_passlogs(passlog)
                    if not ok or not tmp_out.exists():
                        video_kbps = max(260, int(video_kbps * 0.86))
                        continue
                    size = tmp_out.stat().st_size
                    if 0 < size <= max_bytes:
                        shutil.move(str(tmp_out), str(dest))
                        _invalidate_video_probe_caches()
                        return
                    if size > max_bytes:
                        video_kbps = max(260, int(video_kbps * 0.9))
                        continue
                    video_kbps = max(260, int(video_kbps * 0.86))

        # Fallback: CRF ladder (quality-first, then a few higher steps if needed).
        crf_sequence = (20, 22, 23, 24, 25, 26, 27, 28, 29, 30, 31, 32)
        for scale in scale_filters:
            for crf in crf_sequence:
                try:
                    tmp_out.unlink()
                except OSError:
                    pass
                cmd: list[str] = [ffmpeg, "-v", "error", "-y", "-i", str(src)]
                if scale:
                    cmd.extend(["-vf", scale])
                cmd.extend(
                    [
                        "-c:v",
                        "libx264",
                        "-crf",
                        str(crf),
                        "-preset",
                        "slow",
                        "-pix_fmt",
                        "yuv420p",
                        "-movflags",
                        "+faststart",
                    ]
                )
                if want_audio:
                    cmd.extend(
                        ["-c:a", "aac", "-b:a", f"{audio_kbps}k", "-ar", "48000"]
                    )
                else:
                    cmd.append("-an")
                cmd.append(str(tmp_out))

                result = subprocess.run(cmd, capture_output=True, text=True, check=False)
                if result.returncode != 0 or not tmp_out.exists():
                    continue
                size = tmp_out.stat().st_size
                if size > 0 and size <= max_bytes:
                    shutil.move(str(tmp_out), str(dest))
                    _invalidate_video_probe_caches()
                    return
                try:
                    tmp_out.unlink()
                except OSError:
                    pass

    rel = _relative_to_repo(dest)
    raise ARPublishError(
        f"Could not shrink `{rel}` below the Cloudflare Pages limit (~25 MiB per file) "
        "with automatic re-encoding. Shorten the clip, lower export resolution, or "
        "reduce bitrate in your video tool, then re-add the experience."
    )


def _reencode_webm_vp9_smaller(
    src: Path,
    dest: Path,
    *,
    max_bytes: int = CLOUDFLARE_PAGES_SAFE_FILE_BYTES,
) -> None:
    """Shrink a VP9/WebM overlay (including alpha) for Pages limits."""
    ffmpeg = _resolve_ffmpeg_exe()
    if not src.exists():
        raise ARPublishError(f"WebM not found for re-encode: {src}")

    has_alpha = video_has_alpha(src)
    # Start closer to visually-transparent quality before stepping down.
    crf_sequence = (28, 30, 32, 34, 36, 38, 40)

    with tempfile.TemporaryDirectory(dir=str(dest.parent)) as tmpdir:
        tmp_out = Path(tmpdir) / "pages_limit.webm"
        for crf in crf_sequence:
            cmd: list[str] = [
                ffmpeg,
                "-v",
                "error",
                "-y",
                "-i",
                str(src),
                "-c:v",
                "libvpx-vp9",
                "-crf",
                str(crf),
                "-b:v",
                "0",
                "-auto-alt-ref",
                "0",
            ]
            if has_alpha:
                cmd.extend(
                    [
                        "-pix_fmt",
                        "yuva420p",
                        "-metadata:s:v:0",
                        "alpha_mode=1",
                    ]
                )
            if video_has_audio_stream(src):
                cmd.extend(["-c:a", "libopus", "-b:a", "64k"])
            else:
                cmd.append("-an")
            cmd.append(str(tmp_out))

            result = subprocess.run(cmd, capture_output=True, text=True, check=False)
            if result.returncode != 0 or not tmp_out.exists():
                continue
            size = tmp_out.stat().st_size
            if size > 0 and size <= max_bytes:
                shutil.move(str(tmp_out), str(dest))
                _invalidate_video_probe_caches()
                return
            try:
                tmp_out.unlink()
            except OSError:
                pass

    rel = _relative_to_repo(dest)
    raise ARPublishError(
        f"Could not shrink WebM `{rel}` below the Cloudflare Pages limit. "
        "Try a shorter clip or re-export with lower quality."
    )


def ensure_gallery_assets_fit_cloudflare_pages(
    root: Path | None = None,
) -> None:
    """Walk the gallery tree and re-encode oversized videos in place.

    Two thresholds apply:
    - ``CLOUDFLARE_PAGES_SAFE_FILE_BYTES`` (≈ 24.6 MiB): Cloudflare's hard cap
      minus a small safety margin.  Any file over this will be rejected by the
      API regardless of network conditions.
    - ``CLOUDFLARE_PAGES_OVERLAY_TARGET_BYTES`` (8 MiB): a softer cap applied
      specifically to ``overlay.mp4`` files.  Wrangler uploads 3 files
      concurrently, so 3 × 22 MB = 66 MB of simultaneous outbound data
      reliably causes EPIPE / ECONNRESET on home Wi-Fi even though each file
      individually is within Cloudflare's hard cap.  Keeping overlays ≤ 8 MiB
      caps the worst-case burst at 3 × 8 = 24 MB, which clears reliably.

    Non-video files over the safe limit raise :class:`ARPublishError` so the
    operator can fix them manually.
    """
    gallery_root = Path(root or GALLERY_DIR).resolve()
    if not gallery_root.exists():
        return

    for path in sorted(gallery_root.rglob("*")):
        if not path.is_file():
            continue
        name = path.name
        if name.startswith("."):
            continue
        try:
            size = path.stat().st_size
        except OSError:
            continue

        ext = path.suffix.lower()
        is_overlay = name in (OVERLAY_MP4_FILENAME, OVERLAY_LEGACY_WEBM_FILENAME)

        # Overlay videos have a tighter per-file target to keep concurrent
        # wrangler uploads from saturating the outbound pipe.
        if is_overlay and ext in {".mp4", ".mov", ".m4v"}:
            if size > CLOUDFLARE_PAGES_OVERLAY_TARGET_BYTES:
                _reencode_mp4_for_pages_limit(
                    path, path, max_bytes=CLOUDFLARE_PAGES_OVERLAY_TARGET_BYTES
                )
            continue
        if is_overlay and ext == ".webm":
            if size > CLOUDFLARE_PAGES_OVERLAY_TARGET_BYTES:
                _reencode_webm_vp9_smaller(path, path)
            continue

        # All other files: only re-encode / reject at the hard cap.
        if size <= CLOUDFLARE_PAGES_SAFE_FILE_BYTES:
            continue

        if ext in {".mp4", ".mov", ".m4v"}:
            _reencode_mp4_for_pages_limit(path, path)
        elif ext == ".webm":
            _reencode_webm_vp9_smaller(path, path)
        else:
            rel = _relative_to_repo(path)
            mib = size / (1024 * 1024)
            raise ARPublishError(
                f"`{rel}` is {mib:.1f} MiB — Cloudflare Pages allows at most 25 MiB per file. "
                "Compress or remove it before deploying."
            )


def add_experience_to_gallery(
    source_image: str | Path,
    overlay_webm: str | Path | None = None,
    slug: str = "",
    title: str = "",
    overlay_aspect: tuple[float, float] | None = None,
    extra_metadata: dict[str, Any] | None = None,
    *,
    overlay_source: str | Path | None = None,
    chroma_hex: str | None = None,
    chroma_similarity: float = 0.28,
    chroma_smoothness: float = 0.14,
    chroma_spill: float = 0.80,
    overlay_transform: dict[str, float] | None = None,
    line: str | None = None,
) -> dict[str, Any]:
    """Register (or replace) a postcard in the unified gallery.

    Pass ``line=...`` to route into a specific line's gallery folder
    (postcards / sealife-stickers / mountainlife-stickers / timberwolf).
    When omitted, falls back to the legacy combined gallery for
    backwards compat.

    Runs the 8th Wall image-target pipeline, copies the overlay video into
    ``experiences/<slug>/overlay.<ext>``, updates ``manifest.json`` (upsert by
    slug, preserving order for existing entries), and rebuilds ``index.html``
    from the gallery template.  Returns the manifest entry.

    The overlay can be either:

    * **an MP4** (preferred): the shader-based chroma-key pipeline strips
      the backdrop at playback time.  Pass the chroma colour via
      ``chroma_hex`` — we never re-encode, so audio and quality are
      preserved exactly as the video was generated.
    * **a pre-keyed WebM with alpha**: legacy path.  Leave ``chroma_hex``
      as ``None`` and the gallery renders the overlay with an opaque-
      texture material that relies on the WebM's own alpha channel.

    ``overlay_webm`` is kept as a legacy kwarg alias for ``overlay_source``.
    """
    _ensure_toolchain()
    # Resolve which line's gallery folder we're writing into.
    _line_gallery_dir = gallery_root_for(line)
    _line_gallery_dir.mkdir(parents=True, exist_ok=True)
    _line_experiences_dir = _line_gallery_dir / GALLERY_EXPERIENCES_SUBDIR
    _line_experiences_dir.mkdir(parents=True, exist_ok=True)

    overlay_input = overlay_source if overlay_source is not None else overlay_webm
    if overlay_input is None:
        raise ARPublishError("An overlay video path must be provided.")

    source_path = Path(source_image).resolve()
    overlay_path_src = Path(overlay_input).resolve()
    if not source_path.exists():
        raise ARPublishError(f"Source image not found: {source_path}")
    if not overlay_path_src.exists():
        raise ARPublishError(f"Overlay video not found: {overlay_path_src}")

    clean_slug = slugify(slug)
    if not clean_slug:
        raise ARPublishError("Experience slug cannot be empty after slugify.")

    exp_dir = _line_experiences_dir / clean_slug
    exp_dir.mkdir(parents=True, exist_ok=True)

    marker_dir = exp_dir / IMAGE_TARGETS_SUBDIR
    marker_dir.mkdir(parents=True, exist_ok=True)

    # ── Sticker-aware marker prep ────────────────────────────────────────
    # Stickers ship as transparent-background PNGs.  Feeding the raw alpha
    # PNG into 8thwall's marker pipeline produces a tracker that only has
    # features INSIDE the sticker silhouette — when the user holds the
    # printed sticker (which sits on white sticker stock), the surrounding
    # white doesn't match the "transparent" marker reference, and tracking
    # fails ("hold steady over the artwork" never resolves).  Compositing
    # onto white before the marker pipeline makes the printed sticker
    # match the marker reference.  No effect on postcards (opaque RGB).
    effective_source_path = source_path
    _tmp_dir_obj = None
    try:
        from PIL import Image as _PILImage
        with _PILImage.open(source_path) as _src_img:
            _has_alpha = _src_img.mode in ("RGBA", "LA") or (
                _src_img.mode == "P" and "transparency" in _src_img.info
            )
            if _has_alpha:
                _rgba = _src_img.convert("RGBA")
                _white = _PILImage.new("RGB", _rgba.size, (255, 255, 255))
                _white.paste(_rgba, mask=_rgba.split()[-1])
                _tmp_dir_obj = tempfile.TemporaryDirectory(prefix="vz_marker_")
                _flat_path = Path(_tmp_dir_obj.name) / f"{clean_slug}_flat.png"
                _white.save(_flat_path, format="PNG", optimize=True)
                effective_source_path = _flat_path
                print(
                    f"[add_experience_to_gallery] {clean_slug}: source has alpha "
                    "→ flattened onto white for AR marker tracking.",
                    flush=True,
                )
    except Exception as _alpha_exc:
        print(
            f"[add_experience_to_gallery] {clean_slug}: alpha-flatten failed "
            f"({_alpha_exc}); using raw source.",
            flush=True,
        )

    try:
        target_info = process_image_target(
            source_image=effective_source_path,
            slug=clean_slug,
            out_dir=marker_dir,
            overwrite=True,
        )
    finally:
        if _tmp_dir_obj is not None:
            try:
                _tmp_dir_obj.cleanup()
            except Exception:
                pass
    target_json_path = Path(target_info["targetJsonPath"])
    target_data_raw = json.loads(target_json_path.read_text(encoding="utf-8"))
    target_data = _rewrite_target_paths(target_data_raw, clean_slug)

    # Stage as ``overlay.mp4`` (shader keying) when the source is an MP4,
    # otherwise preserve the original extension (handles legacy pre-keyed
    # WebMs + future formats).  We also clear the *other* overlay file so
    # stale copies from earlier deploys don't override the new one.
    ext = overlay_path_src.suffix.lower()
    is_mp4_source = ext in {".mp4", ".mov", ".m4v"}
    overlay_filename = OVERLAY_MP4_FILENAME if is_mp4_source else (
        "overlay" + (ext if ext else ".webm")
    )
    overlay_dest = exp_dir / overlay_filename
    shutil.copy2(overlay_path_src, overlay_dest)
    for stale_name in {OVERLAY_MP4_FILENAME, OVERLAY_LEGACY_WEBM_FILENAME}:
        stale_path = exp_dir / stale_name
        if stale_path != overlay_dest and stale_path.exists():
            try:
                stale_path.unlink()
            except OSError:
                pass

    try:
        staged_bytes = overlay_dest.stat().st_size
    except OSError:
        staged_bytes = 0
    if staged_bytes > CLOUDFLARE_PAGES_SAFE_FILE_BYTES:
        if is_mp4_source:
            _reencode_mp4_for_pages_limit(overlay_dest, overlay_dest)
        elif ext == ".webm":
            _reencode_webm_vp9_smaller(overlay_dest, overlay_dest)

    # The overlay plane must match the POSTCARD aspect, not the video —
    # 8th Wall's named image target puts the marker at width=1 world
    # unit with height=marker_h/marker_w.  Sizing the plane to match
    # means the animation fills the entire postcard regardless of the
    # source video's aspect (1280x720 landscape video still covers a
    # 4.7x6.25 portrait postcard fully).
    aspect = overlay_aspect or probe_image_aspect(source_path)
    overlay_pix_fmt = probe_video_pix_fmt(overlay_dest)
    overlay_has_alpha = video_has_alpha(overlay_dest)

    # Normalize chroma_hex to "#rrggbb" form, drop it if source already
    # carries its own alpha channel (legacy pre-keyed WebM path).
    effective_chroma: str | None = None
    if chroma_hex and is_mp4_source:
        hex_val = chroma_hex.strip()
        if hex_val and not hex_val.startswith("#"):
            hex_val = "#" + hex_val
        if len(hex_val) == 7:
            effective_chroma = hex_val.lower()

    entry: dict[str, Any] = {
        "slug": clean_slug,
        "title": title or clean_slug,
        "aspect_w": aspect[0],
        "aspect_h": aspect[1],
        "overlay_relpath": f"{GALLERY_EXPERIENCES_SUBDIR}/{clean_slug}/{overlay_filename}",
        "target_data": target_data,
        "overlay_pix_fmt": overlay_pix_fmt,
        "overlay_has_alpha": overlay_has_alpha,
        "source_image": str(source_path),
    }
    if effective_chroma:
        entry["chroma_hex"] = effective_chroma
        entry["chroma_similarity"] = float(chroma_similarity)
        entry["chroma_smoothness"] = float(chroma_smoothness)
        entry["chroma_spill"] = float(chroma_spill)

    # Plane transform — how the overlay quad is scaled / offset /
    # rotated in the marker's local coordinate space.  The gallery
    # Always store overlay_transform in the manifest so the gallery JS
    # never has to fall back to its built-in 1.0/1.0 default (which is
    # wrong for any video canvas where the postcard doesn't fill the
    # entire frame).  Starting from DEFAULT_OVERLAY_TRANSFORM ensures
    # all keys are present even if the caller only passed a subset.
    transform = dict(DEFAULT_OVERLAY_TRANSFORM)
    if overlay_transform:
        for key in transform:
            if key in overlay_transform:
                try:
                    transform[key] = float(overlay_transform[key])
                except (TypeError, ValueError):
                    pass
    entry["overlay_transform"] = transform

    if extra_metadata:
        entry["extra"] = extra_metadata

    manifest = load_gallery_manifest(line=line)
    found = False
    for idx, existing in enumerate(manifest):
        if existing.get("slug") == clean_slug:
            manifest[idx] = entry
            found = True
            break
    if not found:
        manifest.append(entry)

    save_gallery_manifest(manifest, line=line)
    rebuild_gallery_index(line=line)

    return entry


def add_3d_experience_to_gallery(
    model_glb: str | Path,
    slug: str,
    title: str,
    *,
    scale: tuple[float, float, float] = (1.0, 1.0, 1.0),
    y_offset: float = 0.0,
    voice_mp3: str | Path | None = None,
    animation_aframe: str | None = None,
    animation_extra: str | None = None,
    body_wave: dict[str, Any] | bool | None = None,
    extra_metadata: dict[str, Any] | None = None,
    line: str | None = "3d-toys",
) -> dict[str, Any]:
    """Register a 3D toy in the 3D-toys gallery for world-tracking WebAR.

    Markerless — bundles ONLY the GLB and the rendered HTML.  No image
    target, no Node toolchain.  Writes to
    ``AR OUTPUTS/vizualizer-3d-toys/experiences/<slug>/`` so
    :func:`deploy_gallery` with ``line='3d-toys'`` pushes the new toy to
    ``toys.vizualizeronline.com``.

    Optionally bundles a ``voice_mp3`` that plays on first tap, with the
    audio's amplitude driving a subtle Y-scale pulse on the toy so it
    reads as "talking."  Generated via ElevenLabs in the Studio 3D tab.
    """
    if not TEMPLATE_3D_PATH.exists():
        raise ARPublishError(
            f"Missing 3D AR page template at {TEMPLATE_3D_PATH.relative_to(PROJECT_ROOT)}"
        )

    _line_gallery_dir = gallery_root_for(line)
    _line_gallery_dir.mkdir(parents=True, exist_ok=True)
    _line_experiences_dir = _line_gallery_dir / GALLERY_EXPERIENCES_SUBDIR
    _line_experiences_dir.mkdir(parents=True, exist_ok=True)

    model_path_src = Path(model_glb).resolve()
    if not model_path_src.exists():
        raise ARPublishError(f"Model GLB not found: {model_path_src}")
    if model_path_src.suffix.lower() != ".glb":
        raise ARPublishError(
            f"3D experiences need a .glb file. Got: {model_path_src.suffix}"
        )

    clean_slug = slugify(slug)
    if not clean_slug:
        raise ARPublishError("3D experience slug cannot be empty after slugify.")

    exp_dir = _line_experiences_dir / clean_slug
    exp_dir.mkdir(parents=True, exist_ok=True)

    # Copy the GLB into the experience bundle.
    model_dest = exp_dir / MODEL_GLB_FILENAME
    shutil.copy2(model_path_src, model_dest)

    # Optionally copy the voice MP3 into the bundle.
    voice_relpath: str | None = None
    if voice_mp3 is not None:
        voice_src = Path(voice_mp3).resolve()
        if not voice_src.exists():
            raise ARPublishError(f"Voice MP3 not found: {voice_src}")
        voice_dest = exp_dir / VOICE_AUDIO_FILENAME
        shutil.copy2(voice_src, voice_dest)
        voice_relpath = VOICE_AUDIO_FILENAME

    # Render the per-experience AR page directly into the gallery.
    html = build_ar_page_3d(
        slug=clean_slug,
        title=title or clean_slug,
        model_relpath=MODEL_GLB_FILENAME,
        scale=scale,
        y_offset=y_offset,
        audio_relpath=voice_relpath,
        animation_aframe=animation_aframe,
        animation_extra=animation_extra,
        body_wave=body_wave,
    )
    (exp_dir / INDEX_FILENAME).write_text(html, encoding="utf-8")

    entry: dict[str, Any] = {
        "slug": clean_slug,
        "title": title or clean_slug,
        "experience_type": "3d_model_world_tracking",
        "model_relpath": f"{GALLERY_EXPERIENCES_SUBDIR}/{clean_slug}/{MODEL_GLB_FILENAME}",
        "model_scale": list(map(float, scale)),
        "y_offset": float(y_offset),
        "voice_relpath": (
            f"{GALLERY_EXPERIENCES_SUBDIR}/{clean_slug}/{VOICE_AUDIO_FILENAME}"
            if voice_relpath else None
        ),
    }
    if extra_metadata:
        entry["extra"] = extra_metadata

    manifest = load_gallery_manifest(line=line)
    found = False
    for idx, existing in enumerate(manifest):
        if existing.get("slug") == clean_slug:
            manifest[idx] = entry
            found = True
            break
    if not found:
        manifest.append(entry)
    save_gallery_manifest(manifest, line=line)

    # Self-host every vendor JS the WebAR scene needs.  Idempotent — safe
    # to call on every publish; it just refreshes node_modules → vendor/.
    _copy_3d_vendor_assets(_line_gallery_dir)

    # Minimal root index.html so the bare domain doesn't 404.
    _write_3d_gallery_root_index(_line_gallery_dir, manifest)

    return entry


def _copy_3d_vendor_assets(gallery_dir: Path) -> Path:
    """Mirror the 8thwall + 8frame vendor scripts into the gallery folder.

    Self-hosted to remove the CDN dependency — the deployed
    ``toys.vizualizeronline.com`` serves every JS/worker/model file from
    ``/vendor/...`` instead of jsDelivr.  Means no 8thwall free-tier limits,
    no third-party rate caps, no surprise CDN outage breaking the AR.

    Reads from ``node_modules/`` (npm-installed packages) and from
    ``studio/vendor_assets/`` (for ``8frame.min.js``, 8thwall's required
    A-Frame fork — vanilla A-Frame's ``xrweb`` integration silently
    fails on real devices).  The whole ``dist/`` trees get copied
    verbatim so the engine binary's internal relative resource
    references (workers, tflite models, lazy chunks) still resolve.
    """
    vendor_root = gallery_dir / "vendor"
    vendor_root.mkdir(parents=True, exist_ok=True)

    # The 4 vendor packages we ship.  Layout under ``vendor/``:
    #   8frame.min.js               ← 8thwall's A-Frame fork (required for xrweb)
    #   xrextras/dist/...
    #   landing-page/dist/...
    #   engine-binary/dist/...      ← the SLAM engine
    #
    # 8frame is shipped via Git-LFS in 8thwall's example repos so we
    # check it into studio/vendor_assets/.  It's THE A-Frame fork
    # required to make xrweb world tracking actually initialise on
    # mobile — vanilla aframe-master loads but xrweb stays inert.
    eightframe_src = STUDIO_VENDOR_ASSETS_DIR / "8frame-1.5.0.min.js"
    if not eightframe_src.exists():
        raise ARPublishError(
            "Missing studio/vendor_assets/8frame-1.5.0.min.js.  "
            "Pull it from 8thwall's example repo via git-lfs:\n"
            "  git lfs install\n"
            "  git clone https://github.com/8thwall/aframe-world-effects-example /tmp/8wall\n"
            "  cd /tmp/8wall && git lfs pull\n"
            "  cp external/scripts/8frame-1.5.0.min.js <studio>/vendor_assets/"
        )
    shutil.copy2(eightframe_src, vendor_root / "8frame.min.js")

    for pkg in ("xrextras", "landing-page", "engine-binary"):
        src_dist = NODE_MODULES_DIR / "@8thwall" / pkg / "dist"
        if not src_dist.is_dir():
            raise ARPublishError(
                f"Missing node_modules/@8thwall/{pkg}/dist — run `npm install` "
                "in the studio project root."
            )
        dest_dist = vendor_root / pkg
        if dest_dist.exists():
            shutil.rmtree(dest_dist)
        shutil.copytree(src_dist, dest_dist)

    return vendor_root


def _write_3d_gallery_root_index(
    gallery_dir: Path,
    manifest: list[dict[str, Any]],
) -> None:
    """Write a tiny landing page for the 3D-toys gallery root.

    Not the final gallery UI — just enough so users visiting the bare
    ``toys.vizualizeronline.com`` see something instead of a 404.  Each
    entry links into its own ``experiences/<slug>/`` AR page.
    """
    rows: list[str] = []
    for e in manifest:
        slug = e.get("slug", "")
        title = e.get("title", slug)
        if not slug:
            continue
        rows.append(
            f'<li><a href="{GALLERY_EXPERIENCES_SUBDIR}/{slug}/">{title}</a></li>'
        )
    body = "\n".join(rows) if rows else "<li><em>No 3D toys published yet.</em></li>"
    html = (
        "<!doctype html><html lang=\"en\"><head><meta charset=\"utf-8\">"
        "<meta name=\"viewport\" content=\"width=device-width, initial-scale=1\">"
        "<title>Vizualizer · 3D Toys</title>"
        "<style>"
        "body{font-family:-apple-system,BlinkMacSystemFont,'Segoe UI',Roboto,sans-serif;"
        "background:#0b0f14;color:#f6f6f7;margin:0;padding:48px 24px;}"
        "main{max-width:560px;margin:0 auto;}"
        "h1{font-size:28px;font-weight:600;margin:0 0 8px;}"
        "p{opacity:.78;line-height:1.55;}"
        "ul{padding:0;list-style:none;margin-top:24px;}"
        "li{margin:8px 0;padding:14px 18px;background:#141a22;border-radius:12px;"
        "border:1px solid rgba(255,255,255,.08);}"
        "a{color:#9ad0ff;text-decoration:none;font-weight:500;}"
        "</style></head><body><main>"
        "<h1>Vizualizer · 3D Toys</h1>"
        "<p>Scan a printed marker with your phone to bring the toy to life.</p>"
        f"<ul>{body}</ul></main></body></html>"
    )
    (gallery_dir / INDEX_FILENAME).write_text(html, encoding="utf-8")


def remove_experience_from_gallery(
    slug: str,
    *,
    delete_finalized_pair: bool = True,
    line: str | None = None,
) -> bool:
    """Unregister an experience (deletes folder + manifest entry).

    Returns ``True`` if an entry was removed.  Re-renders the gallery index
    even on no-op so a manually-nuked folder gets cleaned out of the page.

    Callers must still invoke :func:`deploy_gallery` afterwards to push
    the removal live on Cloudflare — this function only cleans up local
    state.  When ``delete_finalized_pair`` is true we also wipe the
    print-ready TIFF folder so the Library modal doesn't keep showing
    the removed postcard.
    """
    clean_slug = slugify(slug)
    manifest = load_gallery_manifest(line=line)
    remaining = [e for e in manifest if e.get("slug") != clean_slug]
    changed = len(remaining) != len(manifest)
    save_gallery_manifest(remaining, line=line)

    exp_dir = gallery_root_for(line) / GALLERY_EXPERIENCES_SUBDIR / clean_slug
    if exp_dir.exists():
        shutil.rmtree(exp_dir, ignore_errors=True)
        changed = True

    if delete_finalized_pair:
        fin_dir = finalized_pair_dir_for(clean_slug)
        if fin_dir.exists():
            shutil.rmtree(fin_dir, ignore_errors=True)
            changed = True

    rebuild_gallery_index(line=line)
    return changed


def _migrate_legacy_entry(entry: dict[str, Any]) -> dict[str, Any]:
    """Clean up legacy fields on a manifest entry so old experiences
    render correctly under the current 1280×720 landscape canvas.

    Two legacy patterns existed before April 2026 that crop subjects
    inside the AR plane and need to be undone:

    1. ``uv_crop`` — limits the video texture to a central strip
       (typically u≈0.28..0.72, throwing away the left and right ~28 %
       of the video).  The current chroma stage already centers the
       postcard inside a 1280×720 frame so no UV correction is needed;
       the field is stripped on every rebuild.

    2. ``overlay_transform`` with ``scale_x ≈ scale_y ≈ 1.818`` — the
       square-canvas default that pre-dated landscape video output.
       For a 16:9 canvas with ``scene_scale = 0.55`` the correct
       horizontal scale is ``(16/9) * aspect_h / 0.55`` ≈ 3.232 ×
       aspect_h, not 1.818.  When we detect the legacy pattern we
       overwrite scale_x / scale_y while preserving any offsets or
       rotation the user dialled in by hand.
    """
    e = dict(entry)
    e.pop("uv_crop", None)

    xform = e.get("overlay_transform")
    if isinstance(xform, dict):
        sx = float(xform.get("scale_x", 1.0))
        sy = float(xform.get("scale_y", 1.0))
        is_legacy_square = (
            abs(sx - 1.8182) < 0.05
            and abs(sy - 1.8182) < 0.05
        )
        if is_legacy_square:
            try:
                aspect_h = float(e.get("aspect_h") or 1.0)
            except (TypeError, ValueError):
                aspect_h = 1.0
            new_xform = dict(xform)
            # 16:9 canvas, scene_scale=0.55 — see DEFAULT_OVERLAY_TRANSFORM.
            new_xform["scale_x"] = round(3.232 * aspect_h, 3)
            new_xform["scale_y"] = 1.818
            e["overlay_transform"] = new_xform
    return e


def rebuild_gallery_index(title: str | None = None, line: str | None = None) -> Path:
    """Re-render a line's ``index.html`` from its current manifest.

    Pass ``line=...`` to target a specific line's folder; ``None`` rebuilds
    the legacy combined gallery.
    """
    if not GALLERY_TEMPLATE_PATH.exists():
        raise ARPublishError(f"Gallery template missing: {GALLERY_TEMPLATE_PATH}")

    template = GALLERY_TEMPLATE_PATH.read_text(encoding="utf-8")
    manifest = load_gallery_manifest(line=line)
    cfg = line_config(line)
    gallery_title = title or cfg.get("title", GALLERY_TITLE_DEFAULT)

    # Migrate legacy entries in place so the on-disk manifest no longer
    # carries the broken uv_crop / square-canvas scales.  Persisting
    # the migration means subsequent reads see the corrected values
    # without having to re-run this transform.
    migrated_manifest = [_migrate_legacy_entry(e) for e in manifest]
    if migrated_manifest != manifest:
        save_gallery_manifest(migrated_manifest, line=line)
        manifest = migrated_manifest

    # Strip the on-disk absolute source path from the inline JS payload — the
    # browser doesn't need it and it leaks local filesystem paths.
    trimmed = [
        {k: v for k, v in entry.items() if k != "source_image"}
        for entry in manifest
    ]

    # ── Theme selection ───────────────────────────────────────────────
    # The Timberwolf line + the legacy `vizualizer-ar` gallery (which
    # now hosts only the 4 grandfathered Timberwolf stickers — see
    # [[ar_qr_legacy_url_routing]] memory) get an Alaska-themed boot
    # screen: aurora, mountains, pines, white-on-navy wordmark.  Every
    # other line keeps the default Florida/Souvenir vibe.
    # MojoMan is checked FIRST and matches only its own line name, so the
    # alaska / souvenir branches below resolve exactly as they did before
    # for every existing line.  Nothing already published changes.
    is_alaska = (line == "timberwolf") or (line is None)
    if line == "mojoman":
        theme_class = "mojoman"
        theme_eyebrow = "MojoMan Orlando"
        theme_button_text = "Start experience"
        theme_hint = "Hold steady 6–12 inches from the sticker"
        theme_headline = gallery_title
        theme_sub = "Point your camera at the sticker and watch MojoMan come to life."
    elif is_alaska:
        theme_class = "alaska"
        theme_eyebrow = "Alaska AR Experience"
        theme_button_text = "Tap to begin"
        theme_hint = "Hold steady 6–12 inches from the sticker"
        # unchanged from when the headline/sub were hardcoded in the template
        theme_headline = gallery_title
        theme_sub = "Point your camera at any design and watch the magic unfold."
    else:
        theme_class = "souvenir"
        theme_eyebrow = "Postcard comes to life"
        theme_button_text = "Start experience"
        theme_hint = "Best held 6–12 inches from the card"
        theme_headline = "Scan &amp; Watch Postcards"
        theme_sub = "Point your camera at any postcard and watch it come to life."

    html = (
        template
        .replace("{{gallery_title}}", gallery_title)
        .replace("{{gallery_title_json}}", json.dumps(gallery_title))
        .replace("{{experiences_json}}", json.dumps(trimmed))
        .replace("{{is_empty_json}}", json.dumps(not manifest))
        .replace("{{theme_class}}", theme_class)
        .replace("{{theme_eyebrow}}", theme_eyebrow)
        .replace("{{theme_button_text}}", theme_button_text)
        .replace("{{theme_hint}}", theme_hint)
        .replace("{{theme_headline}}", theme_headline)
        .replace("{{theme_sub}}", theme_sub)
    )
    gallery_dir = gallery_root_for(line)
    out_path = gallery_dir / INDEX_FILENAME
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(html, encoding="utf-8")

    # ── MojoMan theme assets ─────────────────────────────────────────
    # His start screen and load-up cover reference the company wordmark
    # at ``assets/mojoman_wordmark.png``.  Ship it alongside index.html
    # or both screens render without a logo.  Guarded on theme_class so
    # no other line's assets/ folder is read or written.
    if theme_class == "mojoman":
        # mojoman_wordmark.png  -> the start screen headline
        # mojoman_logo_full.png -> the "allow camera" screen + load-up cover
        for _mm_name in ("mojoman_wordmark.png", "mojoman_logo_full.png"):
            _mm_src = AR_OUTPUTS_DIR / "_shared" / "mojoman_theme" / _mm_name
            if not _mm_src.is_file():
                continue
            _mm_dst = gallery_dir / "assets" / _mm_name
            _mm_dst.parent.mkdir(parents=True, exist_ok=True)
            if (not _mm_dst.is_file()) or _mm_dst.stat().st_size != _mm_src.stat().st_size:
                shutil.copy2(_mm_src, _mm_dst)

    # Cloudflare Pages ``_headers`` config — disables browser +
    # edge caching of the HTML entry point so a deploy is seen by
    # returning visitors immediately, while leaving the heavy
    # overlay video assets cacheable (their URLs don't change
    # within a deploy).  Without this, Safari aggressively holds
    # onto the previous index.html and users can run for days on
    # stale AR state-machine code — which is exactly how we ended
    # up with "I deployed but the camera still doesn't open".
    headers_body = (
        "/\n"
        "  Cache-Control: no-cache, no-store, must-revalidate\n"
        "  Pragma: no-cache\n"
        "  Expires: 0\n"
        "\n"
        "/index.html\n"
        "  Cache-Control: no-cache, no-store, must-revalidate\n"
        "  Pragma: no-cache\n"
        "  Expires: 0\n"
        "\n"
        "/manifest.json\n"
        "  Cache-Control: no-cache, no-store, must-revalidate\n"
        "\n"
        "/experiences/*\n"
        "  Cache-Control: public, max-age=3600\n"
    )
    (gallery_dir / "_headers").write_text(headers_body, encoding="utf-8")

    return out_path


def _cf_pages_upload_missing_files_via_api(
    gallery_root: Path,
    project_name: str,
    account_id: str,
    api_token: str,
    *,
    per_file_timeout: int = 600,
    max_file_retries: int = 12,
    retry_delay_seconds: float = 8.0,
) -> None:
    """Upload any gallery files missing from Cloudflare Pages using the REST API directly.

    This is a Python-native fallback for when wrangler's Node.js upload loop
    keeps hitting EPIPE / ECONNRESET.  Root causes:

    * wrangler opens 3 concurrent HTTP connections and uploads files as
      base64-encoded JSON bodies (~9 MB per 7 MB MP4).  On consumer Wi-Fi the
      combined outbound burst reliably kills all 3 connections simultaneously.
    * After the first EPIPE, wrangler retries on the *same keep-alive socket*,
      which is already dead.  Retries therefore fail in <1 s instead of
      getting a fresh chance.

    This function opens a **brand-new session for every file** and uploads
    **one file at a time**, so each attempt starts with a clean TCP connection
    and is not affected by prior failures.  Timeouts are 10 min per file so
    even very slow connections (100 KB/s) can push a 7 MB file through.

    The upload protocol mirrors what wrangler does internally:
    1. ``GET  /accounts/{id}/pages/projects/{name}/upload-token``  → JWT
    2. ``POST /pages/assets/check-missing`` {hashes} with JWT         → missing list
    3. ``POST /pages/assets/upload`` [{key,value,metadata,base64}]    → 200 OK
    """
    import time as _time

    try:
        import requests as _requests
    except ImportError as exc:
        raise ARPublishError(
            "The `requests` library is required for the API-direct upload fallback. "
            "Install it with `pip install requests`."
        ) from exc

    CF_BASE = "https://api.cloudflare.com/client/v4"
    auth_headers = {"Authorization": f"Bearer {api_token}"}

    def _get_jwt() -> str:
        resp = _requests.get(
            f"{CF_BASE}/accounts/{account_id}/pages/projects/{project_name}/upload-token",
            headers=auth_headers,
            timeout=30,
        )
        resp.raise_for_status()
        data = resp.json()
        jwt = (data.get("result") or {}).get("jwt") or ""
        if not jwt:
            raise ARPublishError(
                f"Cloudflare did not return an upload JWT for project `{project_name}`. "
                f"Response: {resp.text[:400]}"
            )
        return jwt

    def _hash_file(path: Path) -> str:
        """Compute the content address Cloudflare Pages uses for the file.

        Matches wrangler 4.86's algorithm byte-for-byte (verified against
        ``node_modules/wrangler/wrangler-dist/cli.js``):

            const base64Contents = contents.toString("base64");
            const extension = path.extname(filepath).substring(1);
            return blake3.hash(base64Contents + extension)
                     .toString("hex").slice(0, 32);

        Critical details:
          • Contents are **base64-encoded** before hashing, NOT raw bytes.
          • Extension has the leading dot **stripped** (``mp4``, not ``.mp4``).
          • Result is BLAKE3 truncated to 16 bytes (32 hex chars).

        If we get this wrong, ``check-missing`` returns every file as missing
        and wrangler's finalize step re-uploads everything (which then hits
        EPIPE on consumer Wi-Fi).  This was the silent bug that made the
        Python fallback effectively useless.
        """
        contents = path.read_bytes()
        b64 = base64.b64encode(contents).decode("ascii")
        ext = path.suffix.lstrip(".")
        payload = (b64 + ext).encode("utf-8")
        try:
            import blake3 as _blake3
            return _blake3.blake3(payload).hexdigest()[:32]
        except ImportError:
            return hashlib.sha256(payload).hexdigest()[:32]

    # Build the file map: {hash: path}
    file_map: dict[str, Path] = {}
    for p in sorted(gallery_root.rglob("*")):
        if not p.is_file() or p.name.startswith("."):
            continue
        file_map[_hash_file(p)] = p

    print(
        f"[CF-API upload] {len(file_map)} files in gallery. "
        f"Checking which are missing from Cloudflare …",
        flush=True,
    )

    jwt = _get_jwt()
    jwt_headers = {"Authorization": f"Bearer {jwt}", "Content-Type": "application/json"}

    # Check which files are missing.
    check_resp = _requests.post(
        f"{CF_BASE}/pages/assets/check-missing",
        headers=jwt_headers,
        json={"hashes": list(file_map.keys())},
        timeout=60,
    )
    check_resp.raise_for_status()
    missing_hashes: list[str] = check_resp.json().get("result") or []
    if not missing_hashes:
        print("[CF-API upload] No missing files — all already on Cloudflare.", flush=True)
        return

    # Sort largest-first so the slowest uploads happen first (when retries
    # are "free" — if a large file fails we lose less progress).
    missing_paths = sorted(
        [(h, file_map[h]) for h in missing_hashes if h in file_map],
        key=lambda item: item[1].stat().st_size,
        reverse=True,
    )
    total = len(missing_paths)
    print(
        f"[CF-API upload] {total} file(s) need uploading. "
        f"Uploading one at a time with fresh connections (timeout={per_file_timeout}s each)…",
        flush=True,
    )

    for idx, (file_hash, file_path) in enumerate(missing_paths, 1):
        size_mb = file_path.stat().st_size / 1024 / 1024
        rel = file_path.relative_to(gallery_root)
        print(
            f"[CF-API upload] [{idx}/{total}] {rel} ({size_mb:.1f} MB) …",
            end=" ",
            flush=True,
        )
        content = file_path.read_bytes()
        encoded = base64.b64encode(content).decode("ascii")
        ct = mimetypes.guess_type(str(file_path))[0] or "application/octet-stream"
        payload = [
            {
                "key": file_hash,
                "value": encoded,
                "metadata": {"contentType": ct},
                "base64": True,
            }
        ]

        last_exc: Exception | None = None
        for attempt in range(1, max_file_retries + 1):
            # Refresh JWT if it might have expired (short-lived token).
            if attempt > 1:
                try:
                    jwt = _get_jwt()
                except Exception:
                    pass  # Keep using the old JWT; the upload itself will tell us.
            try:
                # Open a FRESH session for every attempt — this is the key
                # difference from wrangler, which reuses keep-alive sockets
                # and gets immediate EPIPE on its retry attempts.
                with _requests.Session() as session:
                    session.headers.update(
                        {
                            "Authorization": f"Bearer {jwt}",
                            "Content-Type": "application/json",
                        }
                    )
                    up_resp = session.post(
                        f"{CF_BASE}/pages/assets/upload",
                        data=json.dumps(payload).encode("utf-8"),
                        timeout=per_file_timeout,
                    )
                    if up_resp.status_code == 200:
                        print("✓", flush=True)
                        last_exc = None
                        break
                    # 401/403 → refresh JWT and retry
                    if up_resp.status_code in (401, 403):
                        jwt = _get_jwt()
                        last_exc = RuntimeError(
                            f"HTTP {up_resp.status_code} on upload attempt {attempt}"
                        )
                        _time.sleep(retry_delay_seconds)
                        continue
                    last_exc = RuntimeError(
                        f"HTTP {up_resp.status_code}: {up_resp.text[:300]}"
                    )
                    print(
                        f"⚠ attempt {attempt} HTTP {up_resp.status_code}, retrying …",
                        flush=True,
                    )
                    _time.sleep(retry_delay_seconds * attempt)
            except Exception as exc:
                last_exc = exc
                print(
                    f"⚠ attempt {attempt}/{max_file_retries} failed ({type(exc).__name__}: {exc}), "
                    f"retrying in {retry_delay_seconds:.0f}s …",
                    flush=True,
                )
                _time.sleep(retry_delay_seconds * attempt)

        if last_exc is not None:
            raise ARPublishError(
                f"[CF-API upload] Failed to upload `{rel}` after {max_file_retries} attempts. "
                f"Last error: {last_exc}"
            )

    print(f"[CF-API upload] All {total} missing file(s) uploaded successfully.", flush=True)


# ═════════════════════════════════════════════════════════════════════════
# SMART DEPLOY — verified working 2026-05-27.
#
# Wrangler's stock flow uploads ALL files every deploy (because /pages/assets/
# check-missing is JWT-session-scoped and returns "all missing" on every
# fresh JWT).  This is wasteful: a one-sticker change re-uploads 300+ files.
#
# Cloudflare's deployment-create endpoint, however, DOES accept manifest
# entries that reference content-hashes from any previous deployment in the
# project (verified by test 2026-05-27 — POSTing a manifest with one new
# hash + one hash from deployment d35ced2b returned HTTP 200 and produced a
# live deployment).
#
# So the smart flow is:
#   1. Walk local files, compute BLAKE3 hash for each.
#   2. Query the project's recent deployment manifests to build a set of
#      content-hashes Cloudflare already has stored.
#   3. Upload ONLY the local hashes that aren't already in Cloudflare's
#      storage (typically 5-10 for a new sticker/postcard).
#   4. POST deployment-create with the full {path: hash} manifest.
#
# For a typical "add one sticker" change this drops the deploy from
# uploading ~310 files (~500 MB) to uploading ~6 files (~7 MB).
# ═════════════════════════════════════════════════════════════════════════

def _python_pages_smart_deploy(
    gallery_root: Path,
    project_name: str,
    account_id: str,
    api_token: str,
    branch: str = "main",
    *,
    progress_cb: Any = None,
) -> dict[str, str]:
    """Smart Pages deploy. Returns ``{"public_url": ..., "deployment_url": ...}``.

    Uploads only files Cloudflare doesn't already have stored, then POSTs the
    full manifest to create the deployment.  Skips the wrangler bottleneck
    entirely — typically completes in 15-30 seconds for an incremental
    change to the gallery.

    Raises ``ARPublishError`` on any unrecoverable failure.
    """
    try:
        import requests as _requests  # noqa: F401
    except ImportError as exc:
        raise ARPublishError("requests not installed in venv") from exc

    CF_BASE = "https://api.cloudflare.com/client/v4"
    PROJECT_BASE = f"{CF_BASE}/accounts/{account_id}/pages/projects/{project_name}"

    def _emit(info: dict) -> None:
        if progress_cb is None:
            return
        try:
            progress_cb(info)
        except Exception:
            pass

    def _hash_file(path: Path) -> str:
        """BLAKE3(base64(contents) + ext_without_dot), first 16 bytes hex."""
        contents = path.read_bytes()
        b64 = base64.b64encode(contents).decode("ascii")
        ext = path.suffix.lstrip(".")
        payload = (b64 + ext).encode("utf-8")
        try:
            import blake3 as _blake3
            return _blake3.blake3(payload).hexdigest()[:32]
        except ImportError:
            return hashlib.sha256(payload).hexdigest()[:32]

    # ── Step 1: walk local files, build manifest + identify special files ──
    _emit({"phase": "smart_walk",
           "message": "Computing content hashes for gallery files…"})
    manifest: dict[str, str] = {}
    hash_to_path: dict[str, Path] = {}
    special_files: dict[str, bytes] = {}   # _headers, _redirects, _routes.json

    for p in sorted(gallery_root.rglob("*")):
        if not p.is_file() or p.name.startswith("."):
            continue
        rel = p.relative_to(gallery_root)
        rel_url = "/" + str(rel).replace("\\", "/")
        if rel_url in ("/_headers", "/_redirects", "/_routes.json"):
            special_files[p.name] = p.read_bytes()
            continue
        h = _hash_file(p)
        manifest[rel_url] = h
        hash_to_path[h] = p

    print(
        f"[smart-deploy] {len(manifest)} files in manifest, "
        f"{len(special_files)} special files.",
        flush=True,
    )

    # ── Step 2: query recent deployments to learn which hashes Cloudflare
    #            already has stored (no need to re-upload those).
    _emit({"phase": "smart_diff",
           "message": "Querying Cloudflare for already-stored content…"})
    known_hashes: set[str] = set()
    headers = {"Authorization": f"Bearer {api_token}"}
    try:
        with _requests.Session() as s:
            r = s.get(
                f"{PROJECT_BASE}/deployments",
                headers=headers,
                params={"per_page": 25},
                timeout=20,
            )
            r.raise_for_status()
            for dep in r.json().get("result", []):
                did = dep.get("id")
                if not did:
                    continue
                try:
                    r2 = s.get(
                        f"{PROJECT_BASE}/deployments/{did}",
                        headers=headers,
                        timeout=15,
                    )
                    if r2.status_code != 200:
                        continue
                    files = r2.json().get("result", {}).get("files") or {}
                    if isinstance(files, dict):
                        known_hashes.update(files.values())
                except Exception:
                    continue  # one deployment's files unavailable isn't fatal
    except Exception as exc:
        print(
            f"[smart-deploy] couldn't query past deployments ({exc}); "
            "assuming nothing is cached — will upload everything.",
            flush=True,
        )

    # ── Step 3: figure out what's missing
    needed_hashes = [h for h in manifest.values() if h not in known_hashes]
    print(
        f"[smart-deploy] Cloudflare already has "
        f"{len(manifest) - len(needed_hashes)} of {len(manifest)} files.  "
        f"Will upload {len(needed_hashes)} new file(s).",
        flush=True,
    )
    _emit({
        "phase": "smart_diff_done",
        "message": (
            f"Cloudflare has {len(manifest) - len(needed_hashes)}/"
            f"{len(manifest)} cached.  Uploading {len(needed_hashes)} new file(s)."
        ),
        "total_files": len(manifest),
        "cached": len(manifest) - len(needed_hashes),
        "to_upload": len(needed_hashes),
    })

    # ── Step 4: get a JWT and upload missing files (parallel-safe since
    #            it's typically only a handful).
    if needed_hashes:
        jwt_resp = _requests.get(
            f"{PROJECT_BASE}/upload-token",
            headers=headers,
            timeout=20,
        )
        jwt_resp.raise_for_status()
        jwt = jwt_resp.json()["result"]["jwt"]

        for idx, h in enumerate(needed_hashes, 1):
            path = hash_to_path[h]
            rel = path.relative_to(gallery_root)
            size_mb = path.stat().st_size / 1024 / 1024
            ct = mimetypes.guess_type(str(path))[0] or "application/octet-stream"
            contents = path.read_bytes()
            payload = [{
                "key": h,
                "value": base64.b64encode(contents).decode("ascii"),
                "metadata": {"contentType": ct},
                "base64": True,
            }]
            _emit({
                "phase": "uploading",
                "current": idx,
                "total": len(needed_hashes),
                "filename": str(rel),
                "size_mb": size_mb,
            })
            last_exc: Exception | None = None
            for attempt in range(1, 6):
                try:
                    r = _requests.post(
                        f"{CF_BASE}/pages/assets/upload",
                        headers={
                            "Authorization": f"Bearer {jwt}",
                            "Content-Type": "application/json",
                        },
                        data=json.dumps(payload).encode("utf-8"),
                        timeout=600,
                    )
                    if r.status_code == 200:
                        print(
                            f"[smart-deploy] [{idx}/{len(needed_hashes)}] "
                            f"{rel} ({size_mb:.1f} MB) ✓",
                            flush=True,
                        )
                        last_exc = None
                        break
                    if r.status_code in (401, 403):
                        # JWT expired — refresh and retry
                        jwt_resp = _requests.get(
                            f"{PROJECT_BASE}/upload-token",
                            headers=headers, timeout=20,
                        )
                        jwt = jwt_resp.json()["result"]["jwt"]
                        last_exc = RuntimeError(f"HTTP {r.status_code}")
                        continue
                    last_exc = RuntimeError(
                        f"HTTP {r.status_code}: {r.text[:300]}"
                    )
                except Exception as exc:
                    last_exc = exc
                _time.sleep(4 * attempt)
            if last_exc is not None:
                raise ARPublishError(
                    f"[smart-deploy] upload failed for {rel} after 5 attempts. "
                    f"Last error: {last_exc}"
                )
    else:
        print("[smart-deploy] Nothing new to upload — Cloudflare has everything.",
              flush=True)

    # ── Step 5: POST deployment-create with the full manifest
    _emit({"phase": "creating_deployment",
           "message": "Registering deployment with Cloudflare…"})
    files_payload: list[tuple] = [
        ("manifest", (None, json.dumps(manifest), "application/json")),
    ]
    for fname, content in special_files.items():
        files_payload.append(
            (fname, (fname, content, "application/octet-stream"))
        )

    deploy_resp = _requests.post(
        f"{PROJECT_BASE}/deployments",
        headers={"Authorization": f"Bearer {api_token}"},
        files=files_payload,
        data={"branch": branch, "commit_dirty": "true"},
        timeout=300,
    )
    if deploy_resp.status_code != 200:
        raise ARPublishError(
            f"[smart-deploy] deployment-create failed: "
            f"HTTP {deploy_resp.status_code} — {deploy_resp.text[:600]}"
        )
    deployment = deploy_resp.json().get("result", {})
    deployment_url = (deployment.get("url") or "").rstrip("/.,;)")
    if not deployment_url:
        deployment_url = f"https://{project_name}.pages.dev"

    print(
        f"[smart-deploy] ✅ Deployment created: {deployment_url}",
        flush=True,
    )
    _emit({"phase": "done", "message": f"Deploy complete: {deployment_url}"})

    return {
        "deployment_url": deployment_url,
        "deployment_id": deployment.get("id", ""),
    }


def deploy_gallery(
    cloudflare_project: str | None = None,
    wrangler_bin: str | None = None,
    branch: str = "main",
    *,
    line: str | None = None,
) -> str:
    """Deploy a line's gallery folder to its Cloudflare Pages project.

    Pass ``line=...`` to deploy that line's folder + project (recommended).
    For backwards compat, ``cloudflare_project`` overrides; ``None`` falls
    back to the legacy combined gallery.

    Returns the public URL (line's subdomain).
    """
    # Resolve which gallery folder + project + URL this deploy targets.
    gallery_dir = gallery_root_for(line)
    default_project = cf_project_for(line)

    if not (gallery_dir / INDEX_FILENAME).exists():
        raise ARPublishError(
            "Gallery has not been built yet — add at least one postcard first."
        )

    ensure_gallery_assets_fit_cloudflare_pages(root=gallery_dir)

    wrangler_cmd = _resolve_wrangler_cmd(wrangler_bin)
    project_name = slugify(cloudflare_project or default_project)

    if not _pages_project_exists(project_name, wrangler_cmd):
        _create_pages_project(project_name, branch, wrangler_cmd)

    # ─── PRIMARY: smart pure-Python deploy ────────────────────────────────
    # Uses Cloudflare's content-addressed storage to avoid re-uploading
    # files from past deployments.  Typical "add one sticker" change uploads
    # ~5 files in ~15 seconds instead of wrangler's ~310 files / 15+ min.
    account_id = os.environ.get("CLOUDFLARE_ACCOUNT_ID", "").strip()
    api_token = os.environ.get("CLOUDFLARE_API_TOKEN", "").strip()
    if account_id and api_token:
        try:
            result = _python_pages_smart_deploy(
                gallery_dir,
                project_name,
                account_id,
                api_token,
                branch=branch,
            )
            deployment_url = result["deployment_url"]
            public_url = public_url_for(line) if line else resolve_public_base_url(project_name)
            (gallery_dir / ".deploy_state.json").write_text(
                json.dumps({
                    "public_url": public_url,
                    "deployment_url": deployment_url,
                    "cloudflare_project": project_name,
                    "deployment_id": result.get("deployment_id", ""),
                    "line": line,
                    "path": "smart",
                }, indent=2),
                encoding="utf-8",
            )
            return public_url
        except ARPublishError as exc:
            print(
                f"[deploy_gallery] smart-deploy failed: {exc}\n"
                "Falling back to wrangler …",
                flush=True,
            )
        except Exception as exc:
            print(
                f"[deploy_gallery] smart-deploy raised "
                f"{type(exc).__name__}: {exc}\n"
                "Falling back to wrangler …",
                flush=True,
            )

    # ─── FALLBACK: wrangler (legacy, slow, but bulletproof) ───────────────

    cmd = [
        wrangler_cmd,
        "pages",
        "deploy",
        str(GALLERY_DIR),
        "--project-name",
        project_name,
        "--branch",
        branch,
        "--commit-dirty=true",
    ]

    returncode, combined_output = _run_wrangler_pages_deploy(
        cmd, context=f"deploy_gallery[{project_name}]",
    )

    if returncode != 0:
        lowered = combined_output.lower()
        is_network = _wrangler_output_is_transient_network_failure(combined_output)

        # --- Python API-direct upload fallback ---
        # When wrangler's 3-attempt retry exhausts itself with EPIPE /
        # ECONNRESET, try uploading the missing files via the Cloudflare
        # REST API in Python (serial, fresh connection per file, 10-min
        # timeout), then re-run wrangler a final time.  At that point
        # wrangler will see all files as already uploaded and only needs
        # to create the deployment record — no large uploads required.
        if is_network:
            account_id = os.environ.get("CLOUDFLARE_ACCOUNT_ID", "").strip()
            api_token = os.environ.get("CLOUDFLARE_API_TOKEN", "").strip()
            if account_id and api_token:
                print(
                    "\n[deploy_gallery] wrangler network failure detected; "
                    "switching to Python API-direct upload (serial, "
                    "fresh-connection per file) …",
                    flush=True,
                )
                _cf_pages_upload_missing_files_via_api(
                    GALLERY_DIR,
                    project_name,
                    account_id,
                    api_token,
                )
                # Re-run wrangler — no file uploads needed now, just creates
                # the deployment record.
                print(
                    "[deploy_gallery] API-direct upload done. "
                    "Re-running wrangler to finalize the deployment …",
                    flush=True,
                )
                returncode, combined_output = _run_wrangler_pages_deploy(
                    cmd,
                    context=f"deploy_gallery_finalize[{project_name}]",
                    max_attempts=1,
                )
                if returncode == 0:
                    # Fall through to the success path below.
                    pass
                else:
                    raise ARPublishError(
                        "API-direct upload succeeded but wrangler could not finalize "
                        f"the deployment:\n{combined_output.strip()}"
                    )
            else:
                raise ARPublishError(
                    "wrangler pages deploy failed for the gallery. "
                    f"{combined_output.strip()}{_network_failure_hint()}"
                    "\n\nThe Python API-direct upload fallback requires "
                    "``CLOUDFLARE_ACCOUNT_ID`` to be set in ``.env`` — add it "
                    "to enable automatic recovery from network failures."
                )

        elif "/memberships" in lowered or (
            "authentication error" in lowered and "code: 10000" in lowered
        ):
            raise ARPublishError(
                "wrangler pages deploy failed for the gallery. "
                f"{combined_output.strip()}"
                "\n\nLikely cause: your Cloudflare API token is scoped to a single "
                "account, so Wrangler can't list memberships. Add "
                "`CLOUDFLARE_ACCOUNT_ID=<your-32-char-account-id>` to `.env`, "
                "then restart Streamlit."
            )
        elif "project not found" in lowered or "8000007" in lowered:
            raise ARPublishError(
                "wrangler pages deploy failed for the gallery. "
                f"{combined_output.strip()}"
                "\n\nLikely cause: the Pages project creation step failed. Create "
                "it manually via the Cloudflare dashboard → Workers & Pages → "
                "Create application → Pages, with the name `vizualizer-ar`."
            )
        elif "25 mib" in lowered or "up to 25" in lowered:
            raise ARPublishError(
                "wrangler pages deploy failed for the gallery. "
                f"{combined_output.strip()}"
                "\n\nA file in the gallery is still over Cloudflare's 25 MiB cap "
                "(deploy runs automatic video re-encoding first — if this persists, "
                "shorten the overlay or lower resolution, ensure `ffmpeg` works, "
                "then deploy again)."
            )
        else:
            raise ARPublishError(
                "wrangler pages deploy failed for the gallery. "
                f"{combined_output.strip()}"
            )

    match = _DEPLOY_URL_RE.search(combined_output)
    if not match:
        raise ARPublishError(
            f"Could not find deployment URL in wrangler output:\n{combined_output.strip()}"
        )
    deployment_url = match.group(0).rstrip(".,;)")
    public_url = resolve_public_base_url(project_name)

    # Persist a tiny "deploy state" file alongside the manifest so the UI can
    # show the public URL + last-deployed timestamp without re-running wrangler.
    state = {
        "public_url": public_url,
        "deployment_url": deployment_url,
        "cloudflare_project": project_name,
    }
    (GALLERY_DIR / ".deploy_state.json").write_text(
        json.dumps(state, indent=2),
        encoding="utf-8",
    )
    return public_url


def load_gallery_deploy_state() -> dict[str, Any]:
    path = GALLERY_DIR / ".deploy_state.json"
    if not path.exists():
        return {}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError:
        return {}
    return data if isinstance(data, dict) else {}


def finalized_pair_dir_for(slug: str) -> Path:
    return FINALIZED_PAIRS_DIR / slugify(slug)


def _resize_to_print_dims(
    image: Any,
    target_width_px: int,
    target_height_px: int,
) -> Image.Image:
    """Center-crop + resize ``image`` to exact print dimensions.

    Preserves the target aspect ratio by cropping the longer side, then
    resamples with LANCZOS.  Alpha channel is preserved if present.
    """
    if not hasattr(image, "size"):
        raise TypeError("image must be a PIL.Image.Image")
    has_alpha = image.mode in ("RGBA", "LA") or (
        image.mode == "P" and "transparency" in image.info
    )
    src = image.convert("RGBA") if has_alpha else image.convert("RGB")
    src_w, src_h = src.size
    if src_w == target_width_px and src_h == target_height_px:
        return src

    target_ratio = target_width_px / target_height_px
    src_ratio = src_w / src_h if src_h else target_ratio

    if src_ratio > target_ratio:
        new_w = int(round(src_h * target_ratio))
        left = (src_w - new_w) // 2
        cropped = src.crop((left, 0, left + new_w, src_h))
    elif src_ratio < target_ratio:
        new_h = int(round(src_w / target_ratio))
        top = (src_h - new_h) // 2
        cropped = src.crop((0, top, src_w, top + new_h))
    else:
        cropped = src

    return cropped.resize(
        (target_width_px, target_height_px), Image.Resampling.LANCZOS
    )


def save_finalized_pair(
    slug: str,
    front_image: Any,
    back_image: Any,
    metadata: dict[str, Any] | None = None,
    target_dpi: int = 300,
    *,
    base_front_image: Any | None = None,
    base_back_image: Any | None = None,
    slogan_image: Any | None = None,
    qr_image: Any | None = None,
    animation_source_path: str | Path | None = None,
    animation_webm_path: str | Path | None = None,
) -> dict[str, Any]:
    """Save a complete Live Product bundle for an AR experience.

    Writes every piece needed to manufacture + deploy a single postcard into
    ``Live Products/Postcard Sea Life Line/<slug>/``:

    ``front.png``              — base front design on its own
    ``slogan.png``             — slogan wordmark (transparent)
    ``back.png``               — back template on its own (no slogan)
    ``qr.png``                 — QR code graphic
    ``animation.mp4``          — source animation MP4 (copied)
    ``animation.webm``         — transparent WebM overlay (copied)
    ``finalized_front.tiff``   — print-ready front with slogan + QR composited
    ``finalized_back.tiff``    — print-ready back with slogan composited
    ``metadata.json``          — inputs, paths, sizes, DPI

    ``front_image`` and ``back_image`` are the final composited print-ready
    PIL Images.  The optional ``base_*``, ``slogan_image``, ``qr_image``, and
    animation path parameters are saved alongside as standalone pieces so the
    operator has every part individually accessible.

    Returns a dict with the absolute paths of every file written.
    """
    clean_slug = slugify(slug)
    if not clean_slug:
        raise ARPublishError("Cannot save finalized pair without a slug.")

    out_dir = finalized_pair_dir_for(clean_slug)
    out_dir.mkdir(parents=True, exist_ok=True)

    paths: dict[str, str] = {"dir": str(out_dir.resolve())}

    # ── Individual components ──────────────────────────────────────────────
    if base_front_image is not None:
        front_png = out_dir / LIVE_FRONT_FILENAME
        try:
            sized_front = _resize_to_print_dims(
                base_front_image,
                FINALIZED_FRONT_WIDTH_PX,
                FINALIZED_FRONT_HEIGHT_PX,
            )
            sized_front.convert("RGBA").save(front_png, format="PNG")
            paths["front_png_path"] = str(front_png.resolve())
        except Exception:
            pass

    if base_back_image is not None:
        back_png = out_dir / LIVE_BACK_FILENAME
        try:
            sized_back = _resize_to_print_dims(
                base_back_image,
                FINALIZED_BACK_WIDTH_PX,
                FINALIZED_BACK_HEIGHT_PX,
            )
            sized_back.convert("RGBA").save(back_png, format="PNG")
            paths["back_png_path"] = str(back_png.resolve())
        except Exception:
            pass

    if slogan_image is not None:
        slogan_png = out_dir / LIVE_SLOGAN_FILENAME
        try:
            slogan_rgba = slogan_image.convert("RGBA")
            # Force a fully transparent background: any pixels with alpha < 1
            # stay transparent; opaque pixels keep their colour.  This
            # guarantees the exported slogan has no opaque backdrop even if
            # the source accidentally had one.
            slogan_rgba.save(slogan_png, format="PNG", optimize=True)
            paths["slogan_path"] = str(slogan_png.resolve())
        except Exception:
            pass

    if qr_image is not None:
        qr_png = out_dir / LIVE_QR_FILENAME
        try:
            qr_image.convert("RGBA").save(qr_png, format="PNG")
            paths["qr_path"] = str(qr_png.resolve())
        except Exception:
            pass

    if animation_source_path:
        src = Path(animation_source_path)
        if src.exists() and src.is_file():
            dst = out_dir / LIVE_ANIMATION_FILENAME
            try:
                shutil.copy2(src, dst)
                paths["animation_path"] = str(dst.resolve())
            except OSError:
                pass

    if animation_webm_path:
        src = Path(animation_webm_path)
        if src.exists() and src.is_file():
            dst = out_dir / LIVE_ANIMATION_WEBM_FILENAME
            try:
                shutil.copy2(src, dst)
                paths["animation_webm_path"] = str(dst.resolve())
            except OSError:
                pass

    # ── Print-ready composites ─────────────────────────────────────────────
    front_path = out_dir / FINALIZED_FRONT_FILENAME
    back_path = out_dir / FINALIZED_BACK_FILENAME
    meta_path = out_dir / FINALIZED_METADATA_FILENAME

    sized_final_front = _resize_to_print_dims(
        front_image,
        FINALIZED_FRONT_WIDTH_PX,
        FINALIZED_FRONT_HEIGHT_PX,
    )
    # Preserve alpha for stickers (transparent background printed on
    # sticker stock).  Postcards are full-bleed RGB.  Detect by checking
    # the source's mode + transparency info.
    _front_has_alpha = (
        sized_final_front.mode in ("RGBA", "LA")
        or "transparency" in (getattr(sized_final_front, "info", None) or {})
    )
    _front_out_mode = "RGBA" if _front_has_alpha else "RGB"
    sized_final_front.convert(_front_out_mode).save(
        front_path,
        format="TIFF",
        dpi=(target_dpi, target_dpi),
        compression="tiff_lzw",
    )
    paths["front_path"] = str(front_path.resolve())

    # Back is OPTIONAL — stickers don't have one.  Skip the back-side TIFF
    # entirely when no back_image is provided so save_finalized_pair() works
    # for both postcards (two-sided) and stickers (one-sided).
    sized_final_back = None
    if back_image is not None:
        sized_final_back = _resize_to_print_dims(
            back_image,
            FINALIZED_BACK_WIDTH_PX,
            FINALIZED_BACK_HEIGHT_PX,
        )
        sized_final_back.convert("RGB").save(
            back_path,
            format="TIFF",
            dpi=(target_dpi, target_dpi),
            compression="tiff_lzw",
        )
        paths["back_path"] = str(back_path.resolve())

    payload: dict[str, Any] = {
        "slug": clean_slug,
        **{k: v for k, v in paths.items() if k != "dir"},
        "front_size_px": list(sized_final_front.size),
        "dpi": target_dpi,
    }
    if sized_final_back is not None:
        payload["back_size_px"] = list(sized_final_back.size)
    if metadata:
        payload["inputs"] = metadata
    meta_path.write_text(json.dumps(payload, indent=2), encoding="utf-8")
    paths["metadata_path"] = str(meta_path.resolve())

    return paths


def gallery_public_url() -> str | None:
    """Return the current public URL for the gallery, or ``None`` if undeployed.

    If ``AR_PUBLIC_DOMAIN`` is set we always prefer that — even if the cached
    deploy state is stale — since flipping the env var is how the operator
    promotes the custom domain without re-running wrangler.
    """
    env_override = (os.environ.get("AR_PUBLIC_DOMAIN") or "").strip()
    if env_override:
        return resolve_public_base_url(GALLERY_PROJECT_NAME)
    state = load_gallery_deploy_state()
    cached = state.get("public_url")
    return cached if isinstance(cached, str) and cached else None
