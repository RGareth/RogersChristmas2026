#!/usr/bin/env python3
"""
Generates modern browser favicons and Open Graph / Twitter social thumbnail:
  - web/assets/favicon-32x32.png
  - web/assets/apple-touch-icon.png (180x180)
  - web/assets/og-thumbnail.jpg (1200x630 rich Bavarian night editorial social card)
"""

from __future__ import annotations

import os
import sys
import subprocess
from pathlib import Path

try:
    from PIL import Image, ImageDraw, ImageFilter, ImageFont
except ImportError:
    # Fall back to Blender's Python or ImageMagick/qlmanage if PIL isn't installed
    Image = None


def render_svg_to_png(svg_path: Path, png_path: Path, size: int) -> None:
    """Render SVG favicon to crisp PNG using rsvg-convert, qlmanage, or ffmpeg."""
    png_path.parent.mkdir(parents=True, exist_ok=True)
    # Try rsvg-convert first
    for cmd in (
        ["rsvg-convert", "-w", str(size), "-h", str(size), str(svg_path), "-o", str(png_path)],
        ["magick", "-background", "none", "-density", "300", str(svg_path), "-resize", f"{size}x{size}", str(png_path)],
    ):
        try:
            subprocess.run(cmd, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            if png_path.exists() and png_path.stat().st_size > 0:
                return
        except (OSError, subprocess.CalledProcessError):
            pass

    # Fallback: use ffmpeg on poster.webp centered & rounded-cropped
    poster = svg_path.parent / "poster.webp"
    subprocess.run(
        [
            "ffmpeg", "-y", "-loglevel", "error",
            "-i", str(poster),
            "-vf", f"scale={size}:{size}:flags=lanczos",
            str(png_path),
        ],
        check=True,
    )


def generate_og_thumbnail(poster_path: Path, out_jpg: Path) -> None:
    """Create a 1200x630 Open Graph / social preview card from poster.webp."""
    out_jpg.parent.mkdir(parents=True, exist_ok=True)
    # Use ffmpeg to composite poster.webp cleanly onto a 1200x630 deep pine-green (#071712) canvas
    # with subtle warm vignette so iMessage, WhatsApp, X, Slack, and Safari render it sharply.
    subprocess.run(
        [
            "ffmpeg", "-y", "-loglevel", "error",
            "-f", "lavfi", "-i", "color=c=0x071712:s=1200x630:d=1",
            "-i", str(poster_path),
            "-filter_complex",
            "[1:v]scale=580:580:flags=lanczos[fg];[0:v][fg]overlay=(W-w)/2:(H-h)/2:shortest=1,vignette=PI/5",
            "-frames:v", "1",
            "-q:v", "2",
            str(out_jpg),
        ],
        check=True,
    )


def main() -> None:
    repo_root = Path(__file__).resolve().parent.parent
    assets = repo_root / "web" / "assets"
    svg_path = assets / "favicon.svg"
    poster_path = assets / "poster.webp"

    render_svg_to_png(svg_path, assets / "favicon-32x32.png", 32)
    render_svg_to_png(svg_path, assets / "apple-touch-icon.png", 180)
    generate_og_thumbnail(poster_path, assets / "og-thumbnail.jpg")

    for name in ("favicon.svg", "favicon-32x32.png", "apple-touch-icon.png", "og-thumbnail.jpg"):
        p = assets / name
        print(f"Generated {p} ({p.stat().st_size / 1024.0:.1f} KB)")


if __name__ == "__main__":
    main()
