#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$(cd "${SCRIPT_DIR}/.." && pwd)"

RAW_USDZ="${1:-${REPO_ROOT}/web/assets/munich-snowglobe-raw.usdz}"
AUDIO_M4A="${REPO_ROOT}/audio/christmas_loop.m4a"
OUT_USDZ="${2:-${REPO_ROOT}/web/assets/munich-snowglobe.usdz}"

if [[ "${3:-}" == "--rebuild-audio" || ! -f "${AUDIO_M4A}" ]]; then
  echo "==> Synthesizing spatial Christmas audio..."
  python3 "${REPO_ROOT}/audio/synthesize_music.py"
fi

if [[ ! -f "${RAW_USDZ}" ]]; then
  echo "Error: Raw USDZ not found at ${RAW_USDZ}" >&2
  echo "Run the Blender export pipeline first to generate munich-snowglobe-raw.usdz." >&2
  exit 1
fi

echo "==> Packaging USDZ with SpatialAudio..."
python3 "${REPO_ROOT}/pipeline/embed_usdz_audio.py" \
  --input "${RAW_USDZ}" \
  --audio "${AUDIO_M4A}" \
  --output "${OUT_USDZ}"

echo "==> Final USDZ contents:"
usdzip -d - "${OUT_USDZ}"
ls -lh "${OUT_USDZ}"
