"""Sticker AR pipeline integrity check — run before any deploy to catch
the gotchas that took us 4 hours to chase on 2026-06-19:

  1. Every sticker image-target binary is PNG OR JPEG-in-TIFF (compression
     tag 7), never LZW (tag 5).
  2. Every binary is RGB mode (3 channels), never RGBA (4 channels) —
     a single RGBA TIFF crashes 8thwall's xrextras-image-target
     component and takes down tracking for the ENTIRE gallery.
  3. Every gallery has ≤25 active experiences — iOS xrextras gets slow
     above this and starts blocking 10+ seconds before recognition.
  4. The legacy `vizualizer-ar` gallery only contains the 4 historical
     timberwolf stickers whose QRs point to the bare root domain.  Any
     new line MUST publish to its dedicated subdomain.

Usage:
  python tools/ar/verify_sticker_pipeline.py
  python tools/ar/verify_sticker_pipeline.py --line timberwolf
  python tools/ar/verify_sticker_pipeline.py --strict   # exit non-zero on warnings too
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from PIL import Image

STUDIO = Path(__file__).resolve().parent.parent.parent
AR_OUT = STUDIO / "AR OUTPUTS"

MAX_TARGETS_PER_GALLERY = 25
ALLOWED_LEGACY_SLUGS = {"bigfoot", "sea-life-collage", "alaskan-cruise", "sticker-dogsled"}


def check_binary(p: Path) -> tuple[bool, str]:
    """Return (ok, reason) for an image-target binary.

    Format rules locked in 2026-06-19:
      - PNG: any colour mode is fine.  The 8thwall CLI natively emits PNG
             with RGBA when the source has transparency (e.g. sticker-dogsled),
             and the WebKit/iOS xrextras path decodes them correctly.
      - TIFF: must be 3-channel RGB AND compression=7 (JPEG-in-TIFF).
             LZW (tag 5) and RGBA mode both silently fail in WebKit; one
             bad TIFF crashes the entire xrextras-image-target registry
             and kills tracking for the whole gallery.
    """
    try:
        with Image.open(p) as im:
            mode = im.mode
            fmt = im.format
            comp = im.tag_v2.get(259, "?") if fmt == "TIFF" and hasattr(im, "tag_v2") else None
    except Exception as e:
        return False, f"unreadable: {e}"

    if fmt == "TIFF":
        if mode not in ("RGB", "L"):
            return False, f"TIFF mode={mode} (must be RGB or L — RGBA TIFF crashes xrextras)"
        if comp != 7:
            return False, f"TIFF compression={comp} (must be 7 = JPEG-in-TIFF; LZW=5 silently fails on iOS Safari)"
    elif fmt != "PNG":
        return False, f"format={fmt} (must be PNG or JPEG-in-TIFF)"
    # PNG: any mode acceptable

    return True, "ok"


def check_gallery(gallery_dir: Path) -> list[str]:
    """Return list of problems found in the gallery."""
    problems: list[str] = []
    manifest_path = gallery_dir / "manifest.json"
    if not manifest_path.exists():
        return [f"{gallery_dir.name}: missing manifest.json"]

    manifest = json.loads(manifest_path.read_text())
    exps = manifest.get("experiences", [])

    if len(exps) > MAX_TARGETS_PER_GALLERY:
        problems.append(
            f"{gallery_dir.name}: {len(exps)} experiences > {MAX_TARGETS_PER_GALLERY} cap "
            f"(iOS xrextras gets slow above this; split the gallery)"
        )

    for entry in exps:
        slug = entry.get("slug", "?")
        td = entry.get("target_data", {})

        for key in ("imagePath", "name", "resources"):
            if not td.get(key):
                problems.append(f"{gallery_dir.name}/{slug}: target_data.{key} missing")

        rel = td.get("imagePath", "")
        if rel:
            binary = gallery_dir / rel
            if not binary.exists():
                problems.append(f"{gallery_dir.name}/{slug}: imagePath {rel} does not exist on disk")
            else:
                ok, reason = check_binary(binary)
                if not ok:
                    problems.append(f"{gallery_dir.name}/{slug}: {rel} — {reason}")

        for res_key in ("originalImage", "croppedImage", "thumbnailImage", "luminanceImage"):
            res_name = td.get("resources", {}).get(res_key, "")
            if res_name:
                # Resource paths are bare filenames; resolve to image-targets dir
                bin_path = gallery_dir / "experiences" / slug / "image-targets" / Path(res_name).name
                if not bin_path.exists():
                    continue
                ok, reason = check_binary(bin_path)
                if not ok:
                    problems.append(f"{gallery_dir.name}/{slug}: {bin_path.name} — {reason}")

    return problems


def check_legacy_gallery(gallery_dir: Path) -> list[str]:
    """Legacy gallery has stricter rules — only the 4 grandfathered stickers."""
    problems: list[str] = []
    manifest = json.loads((gallery_dir / "manifest.json").read_text())
    slugs = {e["slug"] for e in manifest.get("experiences", [])}

    extra = slugs - ALLOWED_LEGACY_SLUGS
    if extra:
        problems.append(
            f"vizualizer-ar (LEGACY): contains non-grandfathered slugs {sorted(extra)}.\n"
            f"  Only the 4 timberwolf stickers shipped with bare-root QRs are allowed here.\n"
            f"  New lines must publish to their dedicated subdomain (postcards / sealife-stickers / "
            f"mountainlife-stickers / timberwolf)."
        )

    missing = ALLOWED_LEGACY_SLUGS - slugs
    if missing:
        problems.append(
            f"vizualizer-ar (LEGACY): missing grandfathered slugs {sorted(missing)}.\n"
            f"  Pre-line-split sticker QRs in customer hands depend on these being in legacy."
        )

    return problems


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--line", help="Check only a specific line (default: all)")
    parser.add_argument("--strict", action="store_true", help="Exit non-zero on warnings")
    args = parser.parse_args()

    problems: list[str] = []
    galleries = sorted(AR_OUT.glob("vizualizer-*"))
    if args.line:
        galleries = [AR_OUT / f"vizualizer-{args.line}"]
        if not galleries[0].exists():
            print(f"  no gallery at {galleries[0]}", file=sys.stderr)
            return 2

    for g in galleries:
        if not g.is_dir():
            continue
        print(f"── {g.name} ──")
        gprobs = check_gallery(g)
        if g.name == "vizualizer-ar":
            gprobs.extend(check_legacy_gallery(g))
        if not gprobs:
            print("  ✓ clean")
        else:
            for p in gprobs:
                print(f"  ✗ {p}")
        problems.extend(gprobs)

    print()
    if problems:
        print(f"FAIL: {len(problems)} problem(s) found.")
        return 1
    print("PASS: all galleries clean.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
