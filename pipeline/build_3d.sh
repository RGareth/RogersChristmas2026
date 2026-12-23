#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "$0")/.." && pwd)"
BLENDER_BIN="${BLENDER_BIN:-/opt/homebrew/bin/blender}"

if [[ ! -x "$BLENDER_BIN" ]]; then
  echo "Error: Blender not found at $BLENDER_BIN" >&2
  exit 1
fi

echo "==> Running Blender 5.3.1 3D pipeline..."
"$BLENDER_BIN" -b --python-exit-code 1 --python "$ROOT_DIR/blender/export_assets.py"

echo "==> Verifying generated 3D outputs..."
for f in \
  "$ROOT_DIR/blender/munich_snowglobe.blend" \
  "$ROOT_DIR/web/assets/munich-snowglobe.glb" \
  "$ROOT_DIR/web/assets/munich-snowglobe-raw.usdz" \
  "$ROOT_DIR/web/assets/poster.webp"; do
  if [[ ! -s "$f" ]]; then
    echo "Error: Expected output missing or empty: $f" >&2
    exit 1
  fi
  ls -lh "$f"
done

echo "==> 3D build & export succeeded!"
