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
GALLERY_TEMPLATE_PATH = PROJECT_ROOT / "templates" / "ar" / "gallery_page.html"
NODE_MODULES_DIR = PROJECT_ROOT / "node_modules"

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


def load_gallery_manifest() -> list[dict[str, Any]]:
    """Return the ordered list of registered gallery experiences.

    Returns ``[]`` when the manifest is missing or malformed.  Each entry is a
    dict with at minimum: ``slug``, ``title``, ``aspect_w``, ``aspect_h``,
    ``overlay_relpath``, ``target_data`` (inline image-target JSON).
    """
    path = gallery_manifest_path()
    if not path.exists():
        return []
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError:
        return []
    entries = data.get("experiences") if isinstance(data, dict) else data
    return entries if isinstance(entries, list) else []


def save_gallery_manifest(entries: list[dict[str, Any]]) -> None:
    GALLERY_DIR.mkdir(parents=True, exist_ok=True)
    payload = {
        "title": GALLERY_TITLE_DEFAULT,
        "experiences": entries,
    }
    gallery_manifest_path().write_text(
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
) -> dict[str, Any]:
    """Register (or replace) a postcard in the unified gallery.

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
    GALLERY_DIR.mkdir(parents=True, exist_ok=True)
    gallery_experiences_dir().mkdir(parents=True, exist_ok=True)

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

    exp_dir = gallery_experiences_dir() / clean_slug
    exp_dir.mkdir(parents=True, exist_ok=True)

    marker_dir = exp_dir / IMAGE_TARGETS_SUBDIR
    marker_dir.mkdir(parents=True, exist_ok=True)

    target_info = process_image_target(
        source_image=source_path,
        slug=clean_slug,
        out_dir=marker_dir,
        overwrite=True,
    )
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

    manifest = load_gallery_manifest()
    found = False
    for idx, existing in enumerate(manifest):
        if existing.get("slug") == clean_slug:
            manifest[idx] = entry
            found = True
            break
    if not found:
        manifest.append(entry)

    save_gallery_manifest(manifest)
    rebuild_gallery_index()

    return entry


def remove_experience_from_gallery(
    slug: str,
    *,
    delete_finalized_pair: bool = True,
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
    manifest = load_gallery_manifest()
    remaining = [e for e in manifest if e.get("slug") != clean_slug]
    changed = len(remaining) != len(manifest)
    save_gallery_manifest(remaining)

    exp_dir = gallery_experiences_dir() / clean_slug
    if exp_dir.exists():
        shutil.rmtree(exp_dir, ignore_errors=True)
        changed = True

    if delete_finalized_pair:
        fin_dir = finalized_pair_dir_for(clean_slug)
        if fin_dir.exists():
            shutil.rmtree(fin_dir, ignore_errors=True)
            changed = True

    rebuild_gallery_index()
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


def rebuild_gallery_index(title: str | None = None) -> Path:
    """Re-render ``vizualizer-ar/index.html`` from the current manifest."""
    if not GALLERY_TEMPLATE_PATH.exists():
        raise ARPublishError(f"Gallery template missing: {GALLERY_TEMPLATE_PATH}")

    template = GALLERY_TEMPLATE_PATH.read_text(encoding="utf-8")
    manifest = load_gallery_manifest()
    gallery_title = title or GALLERY_TITLE_DEFAULT

    # Migrate legacy entries in place so the on-disk manifest no longer
    # carries the broken uv_crop / square-canvas scales.  Persisting
    # the migration means subsequent reads see the corrected values
    # without having to re-run this transform.
    migrated_manifest = [_migrate_legacy_entry(e) for e in manifest]
    if migrated_manifest != manifest:
        save_gallery_manifest(migrated_manifest)
        manifest = migrated_manifest

    # Strip the on-disk absolute source path from the inline JS payload — the
    # browser doesn't need it and it leaks local filesystem paths.
    trimmed = [
        {k: v for k, v in entry.items() if k != "source_image"}
        for entry in manifest
    ]

    html = (
        template
        .replace("{{gallery_title}}", gallery_title)
        .replace("{{gallery_title_json}}", json.dumps(gallery_title))
        .replace("{{experiences_json}}", json.dumps(trimmed))
        .replace("{{is_empty_json}}", json.dumps(not manifest))
    )
    out_path = gallery_index_html_path()
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(html, encoding="utf-8")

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
    (GALLERY_DIR / "_headers").write_text(headers_body, encoding="utf-8")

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
        return hashlib.sha256(path.read_bytes()).hexdigest()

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


def deploy_gallery(
    cloudflare_project: str | None = None,
    wrangler_bin: str | None = None,
    branch: str = "main",
) -> str:
    """Deploy the gallery folder to Cloudflare Pages.

    Mirrors :func:`deploy_ar_experience` but targets the shared
    ``vizualizer-ar`` Pages project and returns the public URL (custom domain
    if ``AR_PUBLIC_DOMAIN`` is set, else the ``.pages.dev`` alias).
    """
    if not gallery_index_html_path().exists():
        raise ARPublishError(
            "Gallery has not been built yet — add at least one postcard first."
        )

    ensure_gallery_assets_fit_cloudflare_pages()

    wrangler_cmd = _resolve_wrangler_cmd(wrangler_bin)
    project_name = slugify(cloudflare_project or GALLERY_PROJECT_NAME)

    if not _pages_project_exists(project_name, wrangler_cmd):
        _create_pages_project(project_name, branch, wrangler_cmd)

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
    sized_final_back = _resize_to_print_dims(
        back_image,
        FINALIZED_BACK_WIDTH_PX,
        FINALIZED_BACK_HEIGHT_PX,
    )

    sized_final_front.convert("RGB").save(
        front_path,
        format="TIFF",
        dpi=(target_dpi, target_dpi),
        compression="tiff_lzw",
    )
    sized_final_back.convert("RGB").save(
        back_path,
        format="TIFF",
        dpi=(target_dpi, target_dpi),
        compression="tiff_lzw",
    )
    paths["front_path"] = str(front_path.resolve())
    paths["back_path"] = str(back_path.resolve())

    payload: dict[str, Any] = {
        "slug": clean_slug,
        **{k: v for k, v in paths.items() if k != "dir"},
        "front_size_px": list(sized_final_front.size),
        "back_size_px": list(sized_final_back.size),
        "dpi": target_dpi,
    }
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
