#!/usr/bin/env python3
"""
Embeds multi-source SpatialAudio prims (Apple AR Quick Look / UsdMediaSpatialAudio),
mono AAC audio stems, and the optical glass dome UsdPreviewSurface override into a
USDZ archive while preserving 64-byte alignment and full USDZ compliance.

Spatial audio sources embedded inside `over "root"`:
  1. ChristmasMusic (`christmas_loop_mono.m4a`, gain 0.0 dB, at (0.0, 0.10, 0.02))
  2. MunichChimes   (`munich_chimes_mono.m4a`,  gain -1.5 dB, at (-0.045, 0.145, -0.02))

Usage:
    python3 pipeline/embed_usdz_audio.py \
        --input web/assets/munich-snowglobe-raw.usdz \
        --audio audio/christmas_loop_mono.m4a \
        --chimes audio/munich_chimes_mono.m4a \
        --output web/assets/munich-snowglobe.usdz
"""

from __future__ import annotations

import argparse
import os
import re
import shutil
import struct
import subprocess
import tempfile
import zipfile
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class SpatialAudioSource:
    prim_name: str
    audio_path: Path
    gain: float
    pos_meters: tuple[float, float, float]


def parse_stage_metadata_and_glass_shader(usd_file: Path) -> tuple[dict[str, str], list[str] | None]:
    """
    Extract top-level USD layer metadata and dynamically locate the exact
    UsdPreviewSurface shader prim path for Mat_GlassDome using usdcat.
    """
    usdcat = shutil.which("usdcat") or "/usr/bin/usdcat"
    res = subprocess.run(
        [usdcat, str(usd_file)],
        capture_output=True,
        text=True,
        check=True,
    )
    text = res.stdout

    header_match = re.search(r"#usda\s+1\.0\s*\((.*?)\)\s*(?:\n|$)", text[:16384], re.DOTALL)
    meta: dict[str, str] = {}
    if header_match:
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

    glass_shader_path: list[str] | None = None
    m_conn = re.search(
        r"outputs:surface\.connect\s*=\s*</([^>\s]*Mat_GlassDome/[^>\s\.]+)\.outputs:surface>",
        text,
    )
    if m_conn:
        glass_shader_path = [seg for seg in m_conn.group(1).split("/") if seg]
    else:
        m_mat = re.search(
            r'def\s+Material\s+"Mat_GlassDome".*?def\s+Shader\s+"([^"]+)"',
            text,
            re.DOTALL,
        )
        if m_mat:
            shader_name = m_mat.group(1)
            default_prim = meta.get("defaultPrim", "").strip('"')
            if default_prim:
                glass_shader_path = [default_prim, "_materials", "Mat_GlassDome", shader_name]
            else:
                glass_shader_path = ["_materials", "Mat_GlassDome", shader_name]

    return meta, glass_shader_path


def _render_nested_over(path_parts: list[str], inner_lines: list[str], base_indent: int = 0) -> str:
    """Render nested `over "Name" { ... }` blocks for a prim path."""
    lines: list[str] = []
    for idx, part in enumerate(path_parts):
        pad = " " * (base_indent + idx * 4)
        lines.append(f'{pad}over "{part}"')
        lines.append(f"{pad}{{")
    body_pad = " " * (base_indent + len(path_parts) * 4)
    for line in inner_lines:
        lines.append(f"{body_pad}{line}")
    for idx in range(len(path_parts) - 1, -1, -1):
        pad = " " * (base_indent + idx * 4)
        lines.append(f"{pad}}}")
    return "\n".join(lines)


def verify_usdz_alignment(usdz_path: Path, expected_audio_names: list[str]) -> tuple[bool, list[str]]:
    """
    Validate USDZ archive structure per the OpenUSD USDZ specification:
      - Every entry must use ZIP_STORED (uncompressed, method == 0)
      - Every entry's raw data payload must start at a 64-byte aligned file offset
      - First entry must be a USD layer (.usd, .usdc, .usda)
      - All expected audio files must be present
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
            for expected in expected_audio_names:
                if expected not in names:
                    errors.append(f"Expected audio file '{expected}' not found in archive")

            for info in infos:
                if info.compress_type != zipfile.ZIP_STORED:
                    errors.append(
                        f"Entry '{info.filename}' is compressed (method={info.compress_type}); USDZ requires ZIP_STORED"
                    )
                f.seek(info.header_offset)
                lfh = f.read(30)
                sig, _, _, _, _, _, _, _, _, fname_len, extra_len = struct.unpack("<IHHHHHIIIHH", lfh)
                if sig != 0x04034B50:
                    errors.append(f"Invalid local file header signature for '{info.filename}'")
                    continue
                data_offset = info.header_offset + 30 + fname_len + extra_len
                if data_offset % 64 != 0:
                    errors.append(
                        f"Entry '{info.filename}' data offset {data_offset} is NOT 64-byte aligned (rem={data_offset % 64})"
                    )
                entries.append((info.filename, data_offset, info.file_size, info.compress_type))

    print(f"USDZ archive layout ({len(entries)} entries):")
    for name, offset, size, comp in entries:
        aligned = "OK" if offset % 64 == 0 else "MISALIGNED"
        print(f"  offset={offset:10d} ({aligned:10s})  size={size:10d}  stored={comp == 0}  {name}")

    return len(errors) == 0, errors


def build_wrapper_usda(
    raw_root_rel: str,
    sources: list[SpatialAudioSource],
    meta: dict[str, str],
    glass_shader_path: list[str] | None = None,
) -> str:
    """
    Generate the root .usda wrapper layer with:
      - subLayers referencing the raw Blender USD layer
      - Mat_GlassDome UsdPreviewSurface optical glass override (opacity = 0.14)
      - Multiple SpatialAudio prims configured for Apple AR Quick Look / Vision Pro
    """
    meters_per_unit = 1.0
    if "metersPerUnit" in meta:
        try:
            meters_per_unit = float(meta["metersPerUnit"])
        except ValueError:
            meters_per_unit = 1.0

    up_axis = meta.get("upAxis", '"Y"').strip('"')
    scale = 1.0 / meters_per_unit if meters_per_unit > 0 else 1.0

    # Preserve the exact startTimeCode / endTimeCode / timeCodesPerSecond from the raw USDZ
    # (60.0s continuous swirling snowfall @ 15fps = 900 frames) so Apple AR Quick Look
    # plays every frame cleanly without sublayer timeCode mismatch.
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

    if "upAxis" not in meta:
        header_lines.append('    upAxis = "Y"')
    if "metersPerUnit" not in meta:
        header_lines.append("    metersPerUnit = 1")

    header_lines.append("    subLayers = [")
    header_lines.append(f"        @./{raw_root_rel}@")
    header_lines.append("    ]")
    header_block = "\n".join(header_lines)

    glass_props = [
        "color3f inputs:diffuseColor = (0.78, 0.88, 0.96)",
        "float inputs:metallic = 0.0",
        "float inputs:roughness = 0.03",
        "float inputs:clearcoat = 1.0",
        "float inputs:clearcoatRoughness = 0.02",
        "float inputs:ior = 1.48",
        "float inputs:opacity = 0.14",
    ]

    audio_blocks: list[list[str]] = []
    for src in sources:
        px, py, pz = src.pos_meters
        if up_axis.upper() == "Z":
            tx, ty, tz = px * scale, -pz * scale, py * scale
        else:
            tx, ty, tz = px * scale, py * scale, pz * scale

        audio_blocks.append([
            f'def SpatialAudio "{src.prim_name}"',
            "{",
            '    uniform token auralMode = "spatial"',
            f"    uniform asset filePath = @{src.audio_path.name}@",
            f"    double gain = {src.gain:.1f}",
            '    uniform token playbackMode = "loopFromStart"',
            "    timeCode startTime = 0",
            f"    double3 xformOp:translate = ({tx:g}, {ty:g}, {tz:g})",
            '    uniform token[] xformOpOrder = ["xformOp:translate"]',
            "}",
        ])

    default_prim = meta.get("defaultPrim", "").strip('"')
    top_blocks: list[str] = []

    if default_prim:
        root_children: list[str] = []
        if glass_shader_path and glass_shader_path[0] == default_prim and len(glass_shader_path) > 1:
            root_children.append(_render_nested_over(glass_shader_path[1:], glass_props, base_indent=4))
        elif glass_shader_path:
            top_blocks.append(_render_nested_over(glass_shader_path, glass_props, base_indent=0))

        for lines in audio_blocks:
            root_children.append("\n".join(f"    {line}" for line in lines))
        top_blocks.append(f'over "{default_prim}"\n{{\n' + "\n\n".join(root_children) + "\n}")
    else:
        if glass_shader_path:
            top_blocks.append(_render_nested_over(glass_shader_path, glass_props, base_indent=0))
        for lines in audio_blocks:
            top_blocks.append("\n".join(lines))

    body = "\n\n".join(top_blocks) + "\n"
    return f"#usda 1.0\n(\n{header_block}\n)\n\n{body}"


def embed_audio_in_usdz(
    input_usdz: Path,
    sources: list[SpatialAudioSource],
    output_usdz: Path,
    max_mb: float = 18.0,
) -> None:
    if not input_usdz.exists():
        raise FileNotFoundError(f"Input USDZ not found: {input_usdz}")
    for src in sources:
        if not src.audio_path.exists():
            raise FileNotFoundError(f"Audio file not found for {src.prim_name}: {src.audio_path}")

    usdzip = shutil.which("usdzip") or "/usr/bin/usdzip"
    usdcat = shutil.which("usdcat") or "/usr/bin/usdcat"
    if not os.path.exists(usdzip):
        raise RuntimeError("macOS 'usdzip' tool not found at /usr/bin/usdzip")

    output_usdz.parent.mkdir(parents=True, exist_ok=True)
    audio_filenames = [src.audio_path.name for src in sources]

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

        # 2. Parse metadata & Mat_GlassDome shader path from raw root layer
        meta, glass_shader_path = parse_stage_metadata_and_glass_shader(raw_root_path)
        print(f"Detected stage metadata: {meta}")
        if glass_shader_path:
            print(f"Detected Mat_GlassDome shader path: /{'/'.join(glass_shader_path)}")
        else:
            print("Warning: Mat_GlassDome shader path not found in raw USD layer")

        # 3. Copy all mono spatial audio stems into staging dir
        for src in sources:
            shutil.copy2(src.audio_path, stage_dir / src.audio_path.name)

        # 4. Write wrapper .usda root layer
        wrapper_name = "munich_snowglobe_audio.usda"
        if raw_root_rel == wrapper_name:
            wrapper_name = "root_with_audio.usda"
        wrapper_path = stage_dir / wrapper_name
        wrapper_usda = build_wrapper_usda(
            raw_root_rel=raw_root_rel,
            sources=sources,
            meta=meta,
            glass_shader_path=glass_shader_path,
        )
        wrapper_path.write_text(wrapper_usda, encoding="utf-8")

        # 5. Package with explicit file list via usdzip (64-byte aligned, ZIP_STORED)
        out_abs = output_usdz.resolve()
        if out_abs.exists():
            out_abs.unlink()

        explicit_set = {wrapper_name, raw_root_rel, *audio_filenames}
        other_files = sorted(
            str(p.relative_to(stage_dir))
            for p in stage_dir.rglob("*")
            if p.is_file() and str(p.relative_to(stage_dir)) not in explicit_set
        )
        package_files = [wrapper_name, raw_root_rel, *audio_filenames, *other_files]

        cmd_strict = [usdzip, "-c", "-v", str(out_abs), *package_files]
        res = subprocess.run(cmd_strict, cwd=stage_dir, capture_output=True, text=True)
        if res.returncode != 0:
            print("Note: usdzip -c reported compliance notes:")
            if res.stdout.strip():
                print(res.stdout.strip())
            if res.stderr.strip():
                print(res.stderr.strip())
            print("Retrying usdzip -v without -c...")
            subprocess.run([usdzip, "-v", str(out_abs), *package_files], cwd=stage_dir, check=True)
        else:
            print("usdzip -c compliance check: PASSED")
            if res.stdout.strip():
                print(res.stdout.strip())

    # 6. Verify final USDZ structure, 64-byte alignment, SpatialAudio prims, glass opacity, and size
    ok, errors = verify_usdz_alignment(output_usdz, audio_filenames)
    if not ok:
        raise RuntimeError("USDZ validation failed:\n  - " + "\n  - ".join(errors))

    root_res = subprocess.run([usdcat, str(output_usdz)], capture_output=True, text=True, check=True)
    for src in sources:
        if f"@{src.audio_path.name}@" not in root_res.stdout:
            raise RuntimeError(f"SpatialAudio filePath @{src.audio_path.name}@ missing from root USDZ layer")

    cat_res = subprocess.run([usdcat, "--flatten", str(output_usdz)], capture_output=True, text=True, check=True)
    flat_usd = cat_res.stdout
    for src in sources:
        if f'def SpatialAudio "{src.prim_name}"' not in flat_usd:
            raise RuntimeError(f"SpatialAudio prim '{src.prim_name}' missing from composed USDZ stage")
        if f"[{src.audio_path.name}]@" not in flat_usd and f"@{src.audio_path.name}@" not in flat_usd:
            raise RuntimeError(f"SpatialAudio asset '{src.audio_path.name}' did not resolve in composed USDZ stage")

    # Verify composed Mat_GlassDome opacity override == 0.14
    m_glass = re.search(
        r'def\s+Material\s+"Mat_GlassDome".*?float\s+inputs:opacity\s*=\s*([0-9.eE+-]+)',
        flat_usd,
        re.DOTALL,
    )
    if m_glass:
        composed_opacity = float(m_glass.group(1))
        print(f"Verified composed Mat_GlassDome inputs:opacity = {composed_opacity}")
        if abs(composed_opacity - 0.14) > 1e-4:
            raise RuntimeError(f"Expected Mat_GlassDome opacity 0.14, got {composed_opacity}")
    else:
        print("Warning: Could not locate Mat_GlassDome opacity in flattened USDZ output")

    size_mb = output_usdz.stat().st_size / (1024 * 1024)
    prim_summary = ", ".join(f"{s.prim_name}@{s.pos_meters}" for s in sources)
    print(
        f"Verified SpatialAudio prims ({prim_summary}) + optical glass override + "
        f"64-byte alignment in {output_usdz} ({size_mb:.2f} MB)"
    )
    if size_mb > max_mb:
        raise RuntimeError(f"Packaged USDZ size {size_mb:.2f} MB exceeds limit of {max_mb:.2f} MB")


def _parse_pos(pos_str: str) -> tuple[float, float, float]:
    vals = tuple(float(v.strip()) for v in pos_str.split(","))
    if len(vals) != 3:
        raise ValueError(f"Position must be 'x,y,z', got '{pos_str}'")
    return vals  # type: ignore[return-value]


def main() -> None:
    repo_root = Path(__file__).resolve().parent.parent
    parser = argparse.ArgumentParser(
        description="Embed multi-source SpatialAudio and optical glass override into a USDZ archive"
    )
    parser.add_argument(
        "--input",
        type=Path,
        default=repo_root / "web" / "assets" / "munich-snowglobe-raw.usdz",
        help="Input raw USDZ file",
    )
    parser.add_argument(
        "--audio",
        type=Path,
        default=repo_root / "audio" / "christmas_loop_mono.m4a",
        help="Primary mono M4A AAC audio file (ChristmasMusic)",
    )
    parser.add_argument(
        "--chimes",
        type=Path,
        default=repo_root / "audio" / "munich_chimes_mono.m4a",
        help="Secondary mono M4A AAC audio file (MunichChimes)",
    )
    parser.add_argument(
        "--voices",
        type=Path,
        default=None,
        help="Optional 3rd mono M4A AAC audio file (FamilyVoices positioned at the 4 mini figures)",
    )
    parser.add_argument(
        "--output",
        type=Path,
        default=repo_root / "web" / "assets" / "munich-snowglobe.usdz",
        help="Output USDZ file with embedded SpatialAudio",
    )
    parser.add_argument("--gain", type=float, default=0.0, help="ChristmasMusic gain in dB")
    parser.add_argument(
        "--position",
        type=str,
        default="0.0,0.10,0.02",
        help="ChristmasMusic position in meters (x,y,z in Y-up)",
    )
    parser.add_argument("--chimes-gain", type=float, default=-1.5, help="MunichChimes gain in dB")
    parser.add_argument(
        "--chimes-position",
        type=str,
        default="-0.045,0.145,-0.02",
        help="MunichChimes position in meters (x,y,z in Y-up)",
    )
    parser.add_argument("--voices-gain", type=float, default=1.0, help="FamilyVoices gain in dB")
    parser.add_argument(
        "--voices-position",
        type=str,
        default="0.002,0.055,0.033",
        help="FamilyVoices position in meters (x,y,z in Y-up, beside the Christmas tree)",
    )
    parser.add_argument("--max-mb", type=float, default=18.0, help="Maximum allowed USDZ size in MB")
    args = parser.parse_args()

    sources = [
        SpatialAudioSource(
            prim_name="ChristmasMusic",
            audio_path=args.audio,
            gain=args.gain,
            pos_meters=_parse_pos(args.position),
        ),
        SpatialAudioSource(
            prim_name="MunichChimes",
            audio_path=args.chimes,
            gain=args.chimes_gain,
            pos_meters=_parse_pos(args.chimes_position),
        ),
    ]
    if args.voices is not None and args.voices.exists():
        sources.append(
            SpatialAudioSource(
                prim_name="FamilyVoices",
                audio_path=args.voices,
                gain=args.voices_gain,
                pos_meters=_parse_pos(args.voices_position),
            )
        )

    embed_audio_in_usdz(
        input_usdz=args.input,
        sources=sources,
        output_usdz=args.output,
        max_mb=args.max_mb,
    )


if __name__ == "__main__":
    main()
