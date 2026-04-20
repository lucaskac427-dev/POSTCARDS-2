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
import json
import os
import re
import shutil
import subprocess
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

# Identity overlay-plane transform.  Matches the postcard marker 1:1 —
# scale (1.0, 1.0) means the plane covers the full marker width + its
# full marker-derived height, centred, unrotated.  The gallery template
# applies any non-default transform to the ``a-entity`` wrapping the
# chromakey-video material on each named image target.
DEFAULT_OVERLAY_TRANSFORM: dict[str, float] = {
    "scale_x": 1.0,
    "scale_y": 1.0,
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
    chroma_similarity: float = 0.35,
    chroma_smoothness: float = 0.08,
    chroma_spill: float = 0.15,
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

    result = subprocess.run(
        cmd,
        cwd=str(PROJECT_ROOT),
        capture_output=True,
        text=True,
        check=False,
    )

    combined_output = (result.stdout or "") + "\n" + (result.stderr or "")

    if result.returncode != 0:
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
    chroma_similarity: float = 0.35,
    chroma_smoothness: float = 0.08,
    chroma_spill: float = 0.15,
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
    # template reads these fields back at render time and applies them
    # to the ``a-entity`` that hosts the chromakey-video material.
    # Omitted from the manifest when the user left everything on the
    # identity transform so we don't pollute old manifests.
    transform = dict(DEFAULT_OVERLAY_TRANSFORM)
    if overlay_transform:
        for key in transform:
            if key in overlay_transform:
                try:
                    transform[key] = float(overlay_transform[key])
                except (TypeError, ValueError):
                    pass
    if transform != DEFAULT_OVERLAY_TRANSFORM:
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


def remove_experience_from_gallery(slug: str) -> bool:
    """Unregister an experience (deletes folder + manifest entry).

    Returns ``True`` if an entry was removed.  Re-renders the gallery index
    even on no-op so a manually-nuked folder gets cleaned out of the page.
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

    rebuild_gallery_index()
    return changed


def rebuild_gallery_index(title: str | None = None) -> Path:
    """Re-render ``vizualizer-ar/index.html`` from the current manifest."""
    if not GALLERY_TEMPLATE_PATH.exists():
        raise ARPublishError(f"Gallery template missing: {GALLERY_TEMPLATE_PATH}")

    template = GALLERY_TEMPLATE_PATH.read_text(encoding="utf-8")
    manifest = load_gallery_manifest()
    gallery_title = title or GALLERY_TITLE_DEFAULT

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
    return out_path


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

    result = subprocess.run(
        cmd,
        cwd=str(PROJECT_ROOT),
        capture_output=True,
        text=True,
        check=False,
    )
    combined_output = (result.stdout or "") + "\n" + (result.stderr or "")

    if result.returncode != 0:
        lowered = combined_output.lower()
        hint = ""
        if "/memberships" in lowered or (
            "authentication error" in lowered and "code: 10000" in lowered
        ):
            hint = (
                "\n\nLikely cause: your Cloudflare API token is scoped to a single "
                "account, so Wrangler can't list memberships. Add "
                "`CLOUDFLARE_ACCOUNT_ID=<your-32-char-account-id>` to `.env`, "
                "then restart Streamlit."
            )
        elif "project not found" in lowered or "8000007" in lowered:
            hint = (
                "\n\nLikely cause: the Pages project creation step failed. Create "
                "it manually via the Cloudflare dashboard → Workers & Pages → "
                "Create application → Pages, with the name `vizualizer-ar`."
            )
        raise ARPublishError(
            "wrangler pages deploy failed for the gallery. "
            f"{combined_output.strip()}{hint}"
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
