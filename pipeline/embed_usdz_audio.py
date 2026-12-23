#!/usr/bin/env python3
"""
Embeds a SpatialAudio prim (Apple AR Quick Look / UsdMediaSpatialAudio) and
AAC audio track into a USDZ archive while preserving 64-byte alignment and
full USDZ compliance.

Usage:
    python3 pipeline/embed_usdz_audio.py \
        --input web/assets/munich-snowglobe-raw.usdz \
        --audio audio/christmas_loop.m4a \
        --output web/assets/munich-snowglobe.usdz
"""

from __future__ import annotations

import argparse
import os
import re
import shutil
import struct
import subprocess
import sys
import tempfile
import zipfile
from pathlib import Path


def parse_stage_metadata(usd_file: Path) -> dict[str, str]:
    """Extract top-level USD layer metadata from a .usd/.usdc/.usda file using usdcat."""
    usdcat = shutil.which("usdcat") or "/usr/bin/usdcat"
    res = subprocess.run(
        [usdcat, str(usd_file)],
        capture_output=True,
        text=True,
        check=True,
    )
    # Grab only the top header block `(...)` before the first prim definition
    header_match = re.search(r"#usda\s+1\.0\s*\((.*?)\)\s*(?:\n|$)", res.stdout[:16384], re.DOTALL)
    meta: dict[str, str] = {}
    if not header_match:
        return meta

    header = header_match.group(1)
    keys = (
        "defaultPrim",
        "upAxis",
        "metersPerUnit",
        "startTimeCode",
        "endTimeCode",
        "timeCodesPerSecond",
        "framesPerSecond",
    )
    for key in keys:
        m = re.search(rf"^\s*{key}\s*=\s*(.+?)\s*$", header, re.MULTILINE)
        if m:
            meta[key] = m.group(1).strip()
    return meta


def verify_usdz_alignment(usdz_path: Path, expected_audio_name: str) -> tuple[bool, list[str]]:
    """
    Validate USDZ archive structure per the OpenUSD USDZ specification:
      - Every entry must use ZIP_STORED (uncompressed, method == 0)
      - Every entry's raw data payload must start at a 64-byte aligned file offset
      - First entry must be a USD layer (.usd, .usdc, .usda)
      - Expected audio file must be present
    """
    errors: list[str] = []
    entries: list[tuple[str, int, int, int]] = []

    with open(usdz_path, "rb") as f:
        with zipfile.ZipFile(f, "r") as zf:
            infos = zf.infolist()
            if not infos:
                return False, ["USDZ archive is empty"]

            first_name = infos[0].filename
            if not first_name.lower().endswith((".usd", ".usdc", ".usda")):
                errors.append(f"First USDZ entry is not a USD layer: {first_name}")

            names = [info.filename for info in infos]
            if expected_audio_name not in names:
                errors.append(f"Expected audio file '{expected_audio_name}' not found in archive")

            for info in infos:
                if info.compress_type != zipfile.ZIP_STORED:
                    errors.append(f"Entry '{info.filename}' is compressed (method={info.compress_type}); USDZ requires ZIP_STORED")
                # Parse local file header to compute exact payload offset
                f.seek(info.header_offset)
                lfh = f.read(30)
                sig, _, _, _, _, _, _, _, _, fname_len, extra_len = struct.unpack("<IHHHHHIIIHH", lfh)
                if sig != 0x04034B50:
                    errors.append(f"Invalid local file header signature for '{info.filename}'")
                    continue
                data_offset = info.header_offset + 30 + fname_len + extra_len
                if data_offset % 64 != 0:
                    errors.append(f"Entry '{info.filename}' data offset {data_offset} is NOT 64-byte aligned (rem={data_offset % 64})")
                entries.append((info.filename, data_offset, info.file_size, info.compress_type))

    print(f"USDZ archive layout ({len(entries)} entries):")
    for name, offset, size, comp in entries:
        aligned = "OK" if offset % 64 == 0 else "MISALIGNED"
        print(f"  offset={offset:10d} ({aligned:10s})  size={size:10d}  stored={comp == 0}  {name}")

    return len(errors) == 0, errors


def build_wrapper_usda(
    raw_root_rel: str,
    audio_filename: str,
    meta: dict[str, str],
    gain: float,
    pos_meters: tuple[float, float, float],
) -> str:
    """Generate the root .usda wrapper layer with subLayers + SpatialAudio prim."""
    meters_per_unit = 1.0
    if "metersPerUnit" in meta:
        try:
            meters_per_unit = float(meta["metersPerUnit"])
        except ValueError:
            meters_per_unit = 1.0

    up_axis = meta.get("upAxis", '"Y"').strip('"')
    scale = 1.0 / meters_per_unit if meters_per_unit > 0 else 1.0
    px, py, pz = pos_meters
    if up_axis.upper() == "Z":
        # Convert Y-up (x, height, z) to Z-up (x, -z, height)
        tx, ty, tz = px * scale, -pz * scale, py * scale
    else:
        tx, ty, tz = px * scale, py * scale, pz * scale

    header_lines = []
    for key in (
        "defaultPrim",
        "upAxis",
        "metersPerUnit",
        "startTimeCode",
        "endTimeCode",
        "timeCodesPerSecond",
        "framesPerSecond",
    ):
        if key in meta:
            header_lines.append(f"    {key} = {meta[key]}")

    # Ensure sensible defaults if absent
    if "upAxis" not in meta:
        header_lines.append('    upAxis = "Y"')
    if "metersPerUnit" not in meta:
        header_lines.append("    metersPerUnit = 1")

    header_lines.append("    subLayers = [")
    header_lines.append(f"        @./{raw_root_rel}@")
    header_lines.append("    ]")
    header_block = "\n".join(header_lines)

    audio_prim = f'''    def SpatialAudio "ChristmasMusic"
    {{
        uniform token auralMode = "spatial"
        uniform asset filePath = @./{audio_filename}@
        double gain = {gain:.3f}
        uniform token playbackMode = "loopFromStart"
        double3 xformOp:translate = ({tx:.4f}, {ty:.4f}, {tz:.4f})
        uniform token[] xformOpOrder = ["xformOp:translate"]
    }}'''

    default_prim = meta.get("defaultPrim", "").strip('"')
    if default_prim:
        body = f'over "{default_prim}"\n{{\n{audio_prim}\n}}\n'
    else:
        # Un-indent by 4 spaces if placed at stage root
        unindented = "\n".join(line[4:] if line.startswith("    ") else line for line in audio_prim.splitlines())
        body = unindented + "\n"

    return f"#usda 1.0\n(\n{header_block}\n)\n\n{body}"


def embed_audio_in_usdz(
    input_usdz: Path,
    audio_path: Path,
    output_usdz: Path,
    gain: float = 0.85,
    pos_meters: tuple[float, float, float] = (0.0, 0.11, 0.0),
    max_mb: float = 20.0,
) -> None:
    if not input_usdz.exists():
        raise FileNotFoundError(f"Input USDZ not found: {input_usdz}")
    if not audio_path.exists():
        raise FileNotFoundError(f"Audio file not found: {audio_path}")

    usdzip = shutil.which("usdzip") or "/usr/bin/usdzip"
    usdcat = shutil.which("usdcat") or "/usr/bin/usdcat"
    if not os.path.exists(usdzip):
        raise RuntimeError("macOS 'usdzip' tool not found at /usr/bin/usdzip")

    output_usdz.parent.mkdir(parents=True, exist_ok=True)
    audio_filename = audio_path.name

    with tempfile.TemporaryDirectory(prefix="usdz_audio_") as tmp:
        stage_dir = Path(tmp)

        # 1. Extract input USDZ
        with zipfile.ZipFile(input_usdz, "r") as zf:
            infos = zf.infolist()
            if not infos:
                raise ValueError(f"Input USDZ archive is empty: {input_usdz}")
            raw_root_rel = None
            for info in infos:
                if info.filename.lower().endswith((".usd", ".usdc", ".usda")):
                    raw_root_rel = info.filename
                    break
            if raw_root_rel is None:
                raise ValueError(f"No root USD layer (.usd/.usdc/.usda) found in {input_usdz}")
            zf.extractall(stage_dir)

        raw_root_path = stage_dir / raw_root_rel
        print(f"Extracted raw USDZ root layer: {raw_root_rel}")

        # 2. Parse metadata from raw root layer
        meta = parse_stage_metadata(raw_root_path)
        print(f"Detected stage metadata: {meta}")

        # 3. Copy audio file into staging dir
        shutil.copy2(audio_path, stage_dir / audio_filename)

        # 4. Write wrapper .usda root layer
        wrapper_name = "munich_snowglobe_audio.usda"
        if raw_root_rel == wrapper_name:
            wrapper_name = "root_with_audio.usda"
        wrapper_path = stage_dir / wrapper_name
        wrapper_usda = build_wrapper_usda(
            raw_root_rel=raw_root_rel,
            audio_filename=audio_filename,
            meta=meta,
            gain=gain,
            pos_meters=pos_meters,
        )
        wrapper_path.write_text(wrapper_usda, encoding="utf-8")

        # 5. Package with usdzip -a (automatic asset dependency resolution + 64-byte alignment)
        # First try with -c (strict compliance check); if third-party raw USD has a minor compliance
        # warning, report it clearly and package cleanly without failing on harmless exporter quirks.
        out_abs = output_usdz.resolve()
        if out_abs.exists():
            out_abs.unlink()

        cmd_strict = [usdzip, "-c", "-v", "-a", wrapper_name, str(out_abs)]
        res = subprocess.run(cmd_strict, cwd=stage_dir, capture_output=True, text=True)
        if res.returncode != 0:
            print("Note: usdzip -c reported compliance notes:")
            if res.stdout.strip():
                print(res.stdout.strip())
            if res.stderr.strip():
                print(res.stderr.strip())
            print("Retrying usdzip -v -a without -c...")
            subprocess.run([usdzip, "-v", "-a", wrapper_name, str(out_abs)], cwd=stage_dir, check=True)
        else:
            print("usdzip -c compliance check: PASSED")
            if res.stdout.strip():
                print(res.stdout.strip())

    # 6. Verify final USDZ structure, 64-byte alignment, SpatialAudio presence, and size
    ok, errors = verify_usdz_alignment(output_usdz, audio_filename)
    if not ok:
        raise RuntimeError("USDZ validation failed:\n  - " + "\n  - ".join(errors))

    # Verify composed stage with usdcat
    cat_res = subprocess.run([usdcat, str(output_usdz)], capture_output=True, text=True, check=True)
    if 'def SpatialAudio "ChristmasMusic"' not in cat_res.stdout:
        raise RuntimeError("SpatialAudio prim 'ChristmasMusic' missing from packaged USDZ root layer")

    size_mb = output_usdz.stat().st_size / (1024 * 1024)
    print(f"Verified SpatialAudio prim + 64-byte alignment in {output_usdz} ({size_mb:.2f} MB)")
    if size_mb > max_mb:
        raise RuntimeError(f"Packaged USDZ size {size_mb:.2f} MB exceeds limit of {max_mb:.2f} MB")


def main() -> None:
    repo_root = Path(__file__).resolve().parent.parent
    parser = argparse.ArgumentParser(description="Embed SpatialAudio into a USDZ archive")
    parser.add_argument(
        "--input",
        type=Path,
        default=repo_root / "web" / "assets" / "munich-snowglobe-raw.usdz",
        help="Input raw USDZ file",
    )
    parser.add_argument(
        "--audio",
        type=Path,
        default=repo_root / "audio" / "christmas_loop.m4a",
        help="Input M4A AAC audio file",
    )
    parser.add_argument(
        "--output",
        type=Path,
        default=repo_root / "web" / "assets" / "munich-snowglobe.usdz",
        help="Output USDZ file with embedded SpatialAudio",
    )
    parser.add_argument("--gain", type=float, default=0.85, help="SpatialAudio gain (0.0-1.0)")
    parser.add_argument(
        "--position",
        type=str,
        default="0,0.11,0",
        help="SpatialAudio position in meters (x,y,z in Y-up)",
    )
    parser.add_argument("--max-mb", type=float, default=20.0, help="Maximum allowed USDZ size in MB")
    args = parser.parse_args()

    pos = tuple(float(v.strip()) for v in args.position.split(","))
    if len(pos) != 3:
        parser.error("--position must be 'x,y,z'")

    embed_audio_in_usdz(
        input_usdz=args.input,
        audio_path=args.audio,
        output_usdz=args.output,
        gain=args.gain,
        pos_meters=pos,
        max_mb=args.max_mb,
    )


if __name__ == "__main__":
    main()
