"""Migrate every already-published gallery overlay to the shader-keying
pipeline (raw MP4 + WebGL chroma-key) and redeploy the gallery.

Why this exists
---------------
Our original pipeline pre-keyed the overlay into a VP9 WebM-with-alpha
file at publish time.  ffmpeg's ``libvpx-vp9`` encoder produces an alpha
WebM that only ffmpeg's ``libvpx-vp9`` decoder can read — the native VP9
decoders browsers ship with (including iOS Safari's) treat the file as
opaque and render the full chroma backdrop.

The fix is to stop baking alpha into the video at all: serve the raw
H.264 MP4 (audio intact, universal browser support) and key the
backdrop out per-pixel in a WebGL fragment shader at playback time.

This script:

  1. Reads ``AR OUTPUTS/vizualizer-ar/manifest.json``.
  2. For each experience:
     - Finds the source MP4 (via staged ``overlay_<stem>.mp4`` or a
       fuzzy-token scan of the slug against ``outputs_video/``).
     - Reads the ``chroma_key_hex`` from run metadata — falls back to
       ``detect_chroma_backdrop_hex`` when metadata is missing.
     - Copies the MP4 into ``experiences/<slug>/overlay.mp4``.
     - Removes stale ``overlay.webm`` files (backed up once).
     - Updates the manifest entry with ``overlay_relpath`` → ``.mp4``
       and ``chroma_hex`` / ``chroma_similarity`` / ``chroma_smoothness``
       / ``chroma_spill`` so the gallery page's shader keys it.
  3. Saves the manifest + rebuilds ``index.html`` from the template.
  4. Calls :func:`eightwall_publish.deploy_gallery` to push the update.

Run with::

    python tools/ar/rekey_gallery_overlays.py

Pass ``--dry-run`` to update the local gallery folder but skip the
Cloudflare deploy, and ``--only <slug>`` to restrict to a single
experience (e.g. ``alligator-final``).
"""
from __future__ import annotations

import argparse
import json
import shutil
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(PROJECT_ROOT))

import eightwall_publish  # noqa: E402

try:
    import chroma_pipeline  # noqa: E402
    _HAS_CHROMA_PIPELINE = True
except Exception as _chroma_exc:  # pragma: no cover - best-effort
    _HAS_CHROMA_PIPELINE = False
    _chroma_pipeline_import_error = str(_chroma_exc)


GALLERY_DIR = eightwall_publish.GALLERY_DIR
MANIFEST_PATH = GALLERY_DIR / eightwall_publish.GALLERY_MANIFEST_FILENAME
EXPERIENCES_DIR = GALLERY_DIR / eightwall_publish.GALLERY_EXPERIENCES_SUBDIR
VIDEO_RUN_ROOTS = [
    PROJECT_ROOT / "outputs_video",
    PROJECT_ROOT / "Animations",
]


def _iter_video_runs() -> list[dict]:
    """Scan the known video-output roots for ``*_metadata.json`` files and
    return the subset that actually describe a video run.  We avoid
    importing Streamlit-backed ``load_all_video_runs`` so the script stays
    runnable standalone from ``python ...``.
    """
    runs: list[dict] = []
    for root in VIDEO_RUN_ROOTS:
        if not root.exists():
            continue
        for meta_path in root.rglob("*_metadata.json"):
            try:
                data = json.loads(meta_path.read_text(encoding="utf-8"))
            except Exception:
                continue
            if not isinstance(data, dict):
                continue
            if data.get("design_surface") != "video_animation":
                continue
            runs.append(data)
    return runs


def _resolve_source_mp4(
    overlay_filename_stem: str, runs: list[dict]
) -> tuple[Path | None, str | None]:
    """Match ``overlay_<stem>`` against ``run.output_paths`` and return
    ``(source_mp4_path, chroma_key_hex)``.  Either element may be ``None``
    if the run or hex isn't found.
    """
    candidates = {overlay_filename_stem}
    if overlay_filename_stem.startswith("overlay_"):
        candidates.add(overlay_filename_stem[len("overlay_"):])
    if overlay_filename_stem.endswith("_transparent"):
        candidates.add(overlay_filename_stem[: -len("_transparent")])

    for run in runs:
        for raw in run.get("output_paths", []) or []:
            try:
                path = Path(str(raw))
            except Exception:
                continue
            if path.stem in candidates and path.suffix.lower() in (".mp4", ".mov"):
                if path.exists():
                    return path, (run.get("chroma_key_hex") or None)
    return None, None


def _find_marker_source_image(experience_dir: Path) -> Path | None:
    """Return the best marker image to use for aspect-ratio probing.

    Each experience's ``image-targets/`` folder carries four variants
    written by ``@8thwall/image-target-cli``: ``_original``, ``_cropped``,
    ``_luminance``, and ``_thumbnail``.  The cropped TIFF is the exact
    rectangle the tracker recognises, so its aspect ratio is the one
    the overlay plane must match.  We fall back to ``_original`` and
    ``_thumbnail`` if a run is missing files.
    """
    marker_dir = experience_dir / eightwall_publish.IMAGE_TARGETS_SUBDIR
    if not marker_dir.exists():
        return None
    for suffix in ("_cropped.tiff", "_original.tiff", "_thumbnail.tiff",
                   "_cropped.png", "_original.png"):
        for candidate in marker_dir.glob(f"*{suffix}"):
            return candidate
    return None


def _find_staged_mp4_for(experience_slug: str) -> Path | None:
    """Look under ``AR OUTPUTS/_staging/`` for the MP4 that most likely
    produced this experience's overlay.  We score every candidate by how
    many of the slug's content tokens appear in its lowercased filename,
    tolerating missing tokens (e.g. the slug ``t3-turtle-underwater``
    still matches ``overlay_p20_turtleunderwater_..._animation.mp4``
    because ``turtle`` + ``underwater`` both substring-match).
    """
    staging = PROJECT_ROOT / "AR OUTPUTS" / "_staging"
    if not staging.exists():
        return None
    raw_tokens = [
        t.lower() for t in experience_slug.replace("-", "_").split("_") if t
    ]
    tokens = [t for t in raw_tokens if len(t) >= 4 and t.isalpha()]
    if not tokens:
        tokens = raw_tokens
    if not tokens:
        return None

    best: tuple[int, Path] | None = None
    for path in staging.glob("overlay_*.mp4"):
        lowered = path.name.lower()
        score = sum(1 for tok in tokens if tok in lowered)
        if score <= 0:
            continue
        if best is None or score > best[0]:
            best = (score, path)
    return best[1] if best else None


def _find_source_mp4(entry: dict, runs: list[dict]) -> tuple[Path | None, str | None]:
    """Resolve ``(source_mp4, chroma_hex)`` for a manifest entry using a
    layered strategy: staged filename → fuzzy slug match.  The staged
    path is preferred because it carries the exact stem that keys the
    run metadata.
    """
    slug = entry["slug"]
    staged = _find_staged_mp4_for(slug)
    chroma_hex: str | None = None
    source_mp4: Path | None = None
    if staged is not None:
        source_mp4 = staged
        resolved, chroma_hex = _resolve_source_mp4(staged.stem, runs)
        if resolved is not None and resolved.exists():
            source_mp4 = resolved
    return source_mp4, chroma_hex


def migrate_experience(entry: dict, runs: list[dict]) -> dict:
    """Migrate a single experience to the shader-keying pipeline.

    Replaces ``experiences/<slug>/overlay.webm`` with ``overlay.mp4``,
    adds ``chroma_hex`` (+ default similarity / smoothness / spill) to
    the entry, and returns the updated entry dict.  Returns a status
    key so the caller can report per-row progress.
    """
    slug = entry["slug"]
    exp_dir = EXPERIENCES_DIR / slug
    if not exp_dir.exists():
        return {
            "entry": entry,
            "status": "skipped",
            "reason": f"experience folder missing ({exp_dir})",
        }

    source_mp4, chroma_hex = _find_source_mp4(entry, runs)
    if source_mp4 is None or not source_mp4.exists():
        return {
            "entry": entry,
            "status": "failed",
            "reason": "could not locate source MP4",
        }

    # Chroma color: metadata → auto-detect → skip (leave opaque).
    if not chroma_hex:
        try:
            chroma_hex = eightwall_publish.detect_chroma_backdrop_hex(source_mp4)
        except Exception:
            chroma_hex = None
    if not chroma_hex and _HAS_CHROMA_PIPELINE:
        try:
            chroma_hex = chroma_pipeline.detect_chroma_from_video(source_mp4)
        except Exception:
            pass

    # Stage the MP4 + nuke the stale webm.  Back it up once so we can
    # roll back if ever needed (shader path doesn't look at it).
    overlay_mp4 = exp_dir / eightwall_publish.OVERLAY_MP4_FILENAME
    overlay_webm = exp_dir / eightwall_publish.OVERLAY_LEGACY_WEBM_FILENAME
    if overlay_webm.exists():
        backup = exp_dir / "overlay.webm.bak"
        if not backup.exists():
            try:
                shutil.copy2(overlay_webm, backup)
            except OSError:
                pass
        overlay_webm.unlink(missing_ok=True)

    # Despill the MP4 before staging.  This scrubs color fringe off
    # subject edges and flattens the backdrop to pure chroma so the
    # WebGL shader at playback time has a clean source.  Falls back
    # to a raw copy if chroma_pipeline is unavailable or the chroma
    # color couldn't be determined.
    despilled = False
    if _HAS_CHROMA_PIPELINE and chroma_hex:
        try:
            chroma_pipeline.export_despilled_mp4(
                source_mp4,
                chroma_hex=chroma_hex,
                output_path=overlay_mp4,
            )
            despilled = True
        except Exception as exc:
            print(f"    despill failed ({exc}); falling back to raw copy")
    if not despilled:
        shutil.copy2(source_mp4, overlay_mp4)

    # Manifest plumbing: point at the MP4, attach chroma params, strip
    # stale flags that only made sense when the overlay was pre-keyed.
    entry["overlay_relpath"] = (
        f"{eightwall_publish.GALLERY_EXPERIENCES_SUBDIR}/{slug}/"
        f"{eightwall_publish.OVERLAY_MP4_FILENAME}"
    )
    # Plane aspect must track the MARKER (postcard), not the video, so
    # the animation fills the whole postcard.  We find the marker image
    # via the image-target folder — whichever PNG sits next to the
    # generated target JSON is the original source.
    marker_image = _find_marker_source_image(exp_dir)
    if marker_image is not None:
        aspect = eightwall_publish.probe_image_aspect(marker_image)
    else:
        aspect = eightwall_publish.probe_video_aspect(overlay_mp4)
    entry["aspect_w"] = aspect[0]
    entry["aspect_h"] = aspect[1]
    entry["overlay_pix_fmt"] = eightwall_publish.probe_video_pix_fmt(overlay_mp4)
    entry["overlay_has_alpha"] = False

    if chroma_hex:
        hex_val = chroma_hex.strip().lower()
        if not hex_val.startswith("#"):
            hex_val = "#" + hex_val
        entry["chroma_hex"] = hex_val
        entry["chroma_similarity"] = 0.35
        entry["chroma_smoothness"] = 0.08
        entry["chroma_spill"] = 0.15
    else:
        for k in ("chroma_hex", "chroma_similarity", "chroma_smoothness", "chroma_spill"):
            entry.pop(k, None)

    # Preserve whatever plane transform the author already set via the
    # Streamlit plane editor — this script is a pipeline migration, not
    # a re-align.  Missing or identity transforms are dropped from the
    # manifest so legacy entries stay clean.
    existing_xform = entry.get("overlay_transform") or {}
    clean_xform: dict[str, float] = {}
    for key, default in eightwall_publish.DEFAULT_OVERLAY_TRANSFORM.items():
        try:
            clean_xform[key] = float(existing_xform.get(key, default))
        except (TypeError, ValueError):
            clean_xform[key] = default
    if clean_xform != eightwall_publish.DEFAULT_OVERLAY_TRANSFORM:
        entry["overlay_transform"] = clean_xform
    else:
        entry.pop("overlay_transform", None)

    return {
        "entry": entry,
        "status": "updated",
        "source_mp4": str(source_mp4),
        "chroma_hex": chroma_hex,
        "new_size_kb": overlay_mp4.stat().st_size // 1024,
        "despilled": despilled,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Update the local gallery folder but skip the Cloudflare deploy.",
    )
    parser.add_argument(
        "--only",
        default=None,
        help="Restrict to a single slug (e.g. ``alligator-final``).",
    )
    args = parser.parse_args()

    if not MANIFEST_PATH.exists():
        print(f"ERROR: manifest not found at {MANIFEST_PATH}")
        return 1

    manifest_raw = json.loads(MANIFEST_PATH.read_text(encoding="utf-8"))
    experiences = manifest_raw.get("experiences", []) if isinstance(manifest_raw, dict) else list(manifest_raw)
    if args.only:
        experiences = [e for e in experiences if e.get("slug") == args.only]

    print(f"Migrating {len(experiences)} experience(s) to shader-keying pipeline...")
    runs = _iter_video_runs()
    results = []
    updated_entries: list[dict] = []
    for entry in experiences:
        slug = entry.get("slug", "<?>")
        print(f"  · {slug}  ...", end="", flush=True)
        result = migrate_experience(entry, runs)
        reason = result.get("reason")
        if reason:
            detail = reason
        else:
            chroma = result.get("chroma_hex") or "NONE"
            size_kb = result.get("new_size_kb")
            despill_tag = "despilled" if result.get("despilled") else "raw-copy"
            detail = f"chroma={chroma}, mp4={size_kb} KB, {despill_tag}"
        print(f"  {result['status']}  ({detail})")
        results.append(result)
        if result["status"] == "updated":
            updated_entries.append(result["entry"])

    failures = [r for r in results if r["status"] == "failed"]
    updates = [r for r in results if r["status"] == "updated"]
    print()
    print(f"Summary: {len(updates)} updated, {len(failures)} failed.")
    if failures:
        for f in failures:
            print(f"  FAILED {f['entry'].get('slug')}: {f['reason']}")

    # Even on partial failure, save the entries we DID migrate so the
    # next deploy picks them up; unmigrated entries retain their old
    # (broken) state until a full re-publish.
    if updates:
        full_manifest = eightwall_publish.load_gallery_manifest()
        updated_by_slug = {e["slug"]: e for e in updated_entries}
        merged = [updated_by_slug.get(e.get("slug"), e) for e in full_manifest]
        # Preserve any migrated-but-missing entries (shouldn't happen,
        # but be defensive).
        existing_slugs = {e.get("slug") for e in merged}
        for entry in updated_entries:
            if entry["slug"] not in existing_slugs:
                merged.append(entry)
        eightwall_publish.save_gallery_manifest(merged)
        eightwall_publish.rebuild_gallery_index()
        print("Manifest + gallery index rebuilt.")

    if args.dry_run:
        print("Dry run — skipping Cloudflare deploy.")
        return 0 if not failures else 2

    if not updates:
        print("Nothing to deploy.")
        return 0 if not failures else 2

    print("Deploying gallery to Cloudflare Pages...")
    public_url = eightwall_publish.deploy_gallery()
    print(f"Deploy complete: {public_url}")
    return 0 if not failures else 2


if __name__ == "__main__":
    raise SystemExit(main())
