#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$(cd "${SCRIPT_DIR}/.." && pwd)"

RAW_USDZ="${1:-${REPO_ROOT}/web/assets/munich-snowglobe-raw.usdz}"
AUDIO_M4A="${REPO_ROOT}/audio/christmas_loop_mono.m4a"
CHIMES_M4A="${REPO_ROOT}/audio/munich_chimes_mono.m4a"
OUT_USDZ="${2:-${REPO_ROOT}/web/assets/munich-snowglobe.usdz}"

if [[ "${3:-}" == "--rebuild-audio" || ! -f "${AUDIO_M4A}" || ! -f "${CHIMES_M4A}" ]]; then
  echo "==> Synthesizing 3D binaural Christmas audio + 2 mono USDZ stems + shake SFX..."
  python3 "${REPO_ROOT}/audio/synthesize_music.py"
fi

if [[ ! -f "${RAW_USDZ}" ]]; then
  echo "Error: Raw USDZ not found at ${RAW_USDZ}" >&2
  echo "Run the Blender export pipeline first to generate munich-snowglobe-raw.usdz." >&2
  exit 1
fi

echo "==> Packaging USDZ with dual SpatialAudio (ChristmasMusic + MunichChimes) & optical glass override..."
python3 "${REPO_ROOT}/pipeline/embed_usdz_audio.py" \
  --input "${RAW_USDZ}" \
  --audio "${AUDIO_M4A}" \
  --chimes "${CHIMES_M4A}" \
  --gain 0.0 \
  --position "0.0,0.10,0.02" \
  --chimes-gain -1.5 \
  --chimes-position "-0.045,0.145,-0.02" \
  --max-mb 18.0 \
  --output "${OUT_USDZ}"

echo "==> Final USDZ contents:"
usdzip -d - "${OUT_USDZ}"
ls -lh "${OUT_USDZ}"
