#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$(cd "${SCRIPT_DIR}/.." && pwd)"

RAW_USDZ="${1:-${REPO_ROOT}/web/assets/munich-snowglobe-raw.usdz}"
AUDIO_M4A="${REPO_ROOT}/audio/christmas_loop_mono.m4a"
CHIMES_M4A="${REPO_ROOT}/audio/munich_chimes_mono.m4a"
VOICES_M4A="${REPO_ROOT}/audio/family_voices_mono.m4a"
OUT_USDZ="${2:-${REPO_ROOT}/web/assets/munich-snowglobe.usdz}"

if [[ "${3:-}" == "--rebuild-audio" || ! -f "${AUDIO_M4A}" || ! -f "${CHIMES_M4A}" ]]; then
  echo "==> Synthesizing 3D binaural Christmas audio + mono USDZ stems + tiny family voices..."
  python3 "${REPO_ROOT}/audio/synthesize_music.py"
fi

if [[ ! -f "${RAW_USDZ}" ]]; then
  echo "Error: Raw USDZ not found at ${RAW_USDZ}" >&2
  echo "Run the Blender export pipeline first to generate munich-snowglobe-raw.usdz." >&2
  exit 1
fi

echo "==> Packaging USDZ with 3D SpatialAudio (ChristmasMusic + MunichChimes + FamilyVoices) & optical glass override..."
# Note: root Xform in munich-snowglobe-raw.usdc applies rotateXYZ=(-90,0,0) (Z-up -> Y-up),
# so local coordinates inside over "root" are in Blender Z-up meters:
#   ChristmasMusic: (0.0, 0.0, 0.10)  -> exact 3D center of the glass globe
#   MunichChimes:   (-0.02, 0.02, 0.12) -> Frauenkirche bell towers inside the globe
#   FamilyVoices:   (0.002, -0.034, 0.055) -> exact spot of the 4 tiny waving figures
VOICES_ARGS=()
if [[ -f "${VOICES_M4A}" ]]; then
  VOICES_ARGS+=(--voices "${VOICES_M4A}" --voices-gain 1.0 --voices-position "0.002,-0.034,0.055")
fi

python3 "${REPO_ROOT}/pipeline/embed_usdz_audio.py" \
  --input "${RAW_USDZ}" \
  --audio "${AUDIO_M4A}" \
  --chimes "${CHIMES_M4A}" \
  "${VOICES_ARGS[@]}" \
  --gain 0.0 \
  --position "0.0,0.0,0.10" \
  --chimes-gain -1.5 \
  --chimes-position "-0.02,0.02,0.12" \
  --max-mb 18.0 \
  --output "${OUT_USDZ}"

echo "==> Final USDZ contents:"
usdzip -d - "${OUT_USDZ}"
ls -lh "${OUT_USDZ}"
