#!/bin/bash
# Batch-flexi every clean mesh in studio/scripts/clean_meshes/ into
# studio/scripts/flexi_output/.
#
# Usage:  ./run_flexi_on_folder.sh
#
# Supported input formats:  .glb .gltf .fbx .obj .stl
# Output:  one .stl per input (single-mesh captive-joint flexi)

set -e

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
IN_DIR="$SCRIPT_DIR/clean_meshes"
OUT_DIR="$SCRIPT_DIR/flexi_output"
BLENDER="/Applications/Blender.app/Contents/MacOS/Blender"
FLEXI="$SCRIPT_DIR/flexi_blender.py"

mkdir -p "$OUT_DIR"

if [ ! -d "$IN_DIR" ]; then
  echo "✗ Input directory not found: $IN_DIR"
  exit 1
fi

shopt -s nullglob
files=("$IN_DIR"/*.glb "$IN_DIR"/*.gltf "$IN_DIR"/*.fbx "$IN_DIR"/*.obj "$IN_DIR"/*.stl)
if [ ${#files[@]} -eq 0 ]; then
  echo "⚠ No input meshes found in $IN_DIR"
  echo "  Drop clean .glb/.fbx/.obj/.stl files in there and re-run this script."
  exit 0
fi

echo "▶ Found ${#files[@]} input mesh(es)"
echo

for input in "${files[@]}"; do
  name=$(basename "$input")
  stem="${name%.*}"
  output="$OUT_DIR/${stem}.flexi.stl"

  echo "═══ $name ═══"
  "$BLENDER" --background --python "$FLEXI" -- \
    --input "$input" \
    --output "$output" \
    --segments 4 \
    --air-gap-mm 0.40 \
    --joint-radius-mm 3.5 \
    --target-length-mm 80 \
    --no-remesh \
    2>&1 | grep -E "^\[flexi\]|Error|✓"
  echo
done

echo "═══ Done ═══"
echo "Output flexi STLs in: $OUT_DIR"
ls -lh "$OUT_DIR"
