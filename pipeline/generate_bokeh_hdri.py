#!/usr/bin/env python3
"""
Generates a photorealistic 32-bit Radiance HDR (.hdr / RGBE) equirectangular
light probe of a Munich Christkindlmarkt winter evening with warm golden bokeh
fairy lights, soft studio dome highlights, and deep Bavarian twilight sky.

Designed specifically for <model-viewer environment-image="..."> so the snow globe's
glass dome gets crisp glossy bokeh reflections and the brushed brass rings,
gold ribbon bow, and embossed "MÜNCHEN" plaque gleam naturally.

Output:
  web/assets/christkindlmarkt-bokeh.hdr (1024x512 RGBE HDRI)
"""

from __future__ import annotations

import os
import sys
import math
from pathlib import Path

try:
    import numpy as np
except ImportError:
    blender_py = "/Applications/Blender.app/Contents/Resources/5.3/python/bin/python3.13"
    if os.path.exists(blender_py) and os.path.realpath(sys.executable) != os.path.realpath(blender_py):
        os.execv(blender_py, [blender_py, *sys.argv])
    raise


def write_rgbe_hdr(path: Path, img_rgb: np.ndarray) -> None:
    """Write a float32 (H, W, 3) linear RGB array to standard Radiance .hdr (RGBE, RLE-compressed)."""
    h, w, _ = img_rgb.shape
    rgb = np.maximum(img_rgb.astype(np.float32), 0.0)
    max_c = np.max(rgb, axis=2)

    rgbe = np.zeros((h, w, 4), dtype=np.uint8)
    mask = max_c > 1e-32
    mantissa, exponent = np.frexp(max_c[mask])
    scale = (mantissa * 256.0) / max_c[mask]

    rgbe[mask, 0] = np.clip(rgb[mask, 0] * scale, 0, 255).astype(np.uint8)
    rgbe[mask, 1] = np.clip(rgb[mask, 1] * scale, 0, 255).astype(np.uint8)
    rgbe[mask, 2] = np.clip(rgb[mask, 2] * scale, 0, 255).astype(np.uint8)
    rgbe[mask, 3] = np.clip(exponent + 128, 0, 255).astype(np.uint8)

    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "wb") as f:
        header = (
            "#?RADIANCE\n"
            "# Munich Christkindlmarkt Bokeh Light Probe\n"
            "FORMAT=32-bit_rle_rgbe\n"
            "\n"
            f"-Y {h} +X {w}\n"
        )
        f.write(header.encode("ascii"))
        # Write uncompressed scanlines (clean, universally supported by Three.js RGBELoader)
        f.write(rgbe.tobytes())


def generate_bokeh_hdri(width: int = 1024, height: int = 512) -> np.ndarray:
    """Synthesize a high-dynamic-range equirectangular Christkindlmarkt bokeh light probe."""
    rng = np.random.default_rng(20261224)

    # Spherical directions for each pixel (u in [0..1] -> az in [-pi..pi], v in [0..1] -> el in [pi/2..-pi/2])
    u = (np.arange(width, dtype=np.float32) + 0.5) / width
    v = (np.arange(height, dtype=np.float32) + 0.5) / height
    az = (u * 2.0 - 1.0) * math.pi          # shape (W,)
    el = (0.5 - v) * math.pi                # shape (H,), +pi/2 zenith, -pi/2 nadir

    cos_el = np.cos(el)[:, None]
    sin_el = np.sin(el)[:, None]
    dx = cos_el * np.sin(az)[None, :]
    dy = sin_el * np.ones((1, width), dtype=np.float32)
    dz = cos_el * np.cos(az)[None, :]

    img = np.zeros((height, width, 3), dtype=np.float32)

    # 1. Base ambient sky-to-ground gradient:
    #    Deep Bavarian winter night zenith -> warm amber market horizon -> dark pine-wood table bounce
    sky_t = np.clip((dy + 0.08) / 1.08, 0.0, 1.0)
    horizon_glow = np.exp(-((dy - 0.02) / 0.24) ** 2)
    ground_t = np.clip((-dy) / 0.9, 0.0, 1.0)

    # Cool alpine winter night sky + warm Christkindlmarkt horizon bounce
    img[:, :, 0] = 0.09 * (1.0 - sky_t) + 0.06 * sky_t + 0.34 * horizon_glow + 0.10 * ground_t
    img[:, :, 1] = 0.13 * (1.0 - sky_t) + 0.10 * sky_t + 0.24 * horizon_glow + 0.09 * ground_t
    img[:, :, 2] = 0.22 * (1.0 - sky_t) + 0.20 * sky_t + 0.12 * horizon_glow + 0.08 * ground_t

    def add_bokeh_orb(az_deg: float, el_deg: float, radius_deg: float, color: tuple[float, float, float], intensity: float, ring: float = 0.32):
        """Add an optically realistic out-of-focus bokeh disc with subtle bright aperture rim."""
        a = math.radians(az_deg)
        e = math.radians(el_deg)
        lx = math.cos(e) * math.sin(a)
        ly = math.sin(e)
        lz = math.cos(e) * math.cos(a)

        dot = np.clip(dx * lx + dy * ly + dz * lz, -1.0, 1.0)
        ang = np.arccos(dot)
        r = math.radians(radius_deg)
        # Soft-edged aperture disc + subtle bright rim + wide atmospheric halo
        t = ang / max(r, 1e-4)
        disc = 1.0 / (1.0 + np.exp(np.clip((t - 1.0) * 14.0, -40.0, 40.0)))
        rim = np.exp(-((t - 0.88) / 0.14) ** 2) * ring
        halo = np.exp(-0.5 * (t / 1.85) ** 2) * 0.22
        profile = (disc * (0.82 + rim) + halo) * intensity

        img[:, :, 0] += profile * color[0]
        img[:, :, 1] += profile * color[1]
        img[:, :, 2] += profile * color[2]

    def add_soft_panel(az_deg: float, el_deg: float, w_deg: float, h_deg: float, color: tuple[float, float, float], intensity: float):
        """Add a soft studio/window specular panel for crisp glossy glass dome curves."""
        a0 = math.radians(az_deg)
        e0 = math.radians(el_deg)
        da = np.arctan2(np.sin(az[None, :] - a0), np.cos(az[None, :] - a0))
        de = el[:, None] - e0
        sig_a = math.radians(w_deg)
        sig_e = math.radians(h_deg)
        profile = np.exp(-0.5 * ((da / sig_a) ** 2 + (de / sig_e) ** 2)) * intensity
        img[:, :, 0] += profile * color[0]
        img[:, :, 1] += profile * color[1]
        img[:, :, 2] += profile * color[2]

    # 2. Hero glossy glass dome reflections (clean curved highlights on upper-left & upper-right of dome!)
    #    Warm champagne-gold key window (upper front-left)
    add_soft_panel(az_deg=-38.0, el_deg=38.0, w_deg=11.0, h_deg=15.0, color=(1.0, 0.90, 0.72), intensity=5.8)
    #    Crisp cool winter-sky rim reflection (upper back-right)
    add_soft_panel(az_deg=+135.0, el_deg=44.0, w_deg=16.0, h_deg=14.0, color=(0.76, 0.88, 1.0), intensity=4.2)
    #    Gentle front-right fill for the walnut base & "MÜNCHEN" brass nameplate readability
    add_soft_panel(az_deg=+32.0, el_deg=20.0, w_deg=24.0, h_deg=18.0, color=(1.0, 0.92, 0.80), intensity=2.1)
    #    Overhead cathedral lantern canopy fill
    add_soft_panel(az_deg=0.0, el_deg=76.0, w_deg=45.0, h_deg=18.0, color=(0.90, 0.92, 1.0), intensity=1.45)

    # 3. Signature Christkindlmarkt warm golden fairy-light bokeh garlands (arching across upper horizon)
    garland_palette = [
        (1.00, 0.78, 0.36),  # champagne gold
        (1.00, 0.66, 0.24),  # warm Glühwein amber
        (1.00, 0.90, 0.66),  # warm incandescent white
        (1.00, 0.56, 0.20),  # deep candle gold
        (0.95, 0.34, 0.26),  # subtle ruby ornament accent
        (0.42, 0.86, 0.62),  # subtle pine-emerald accent
    ]

    # Draped overhead fairy-light strings (24 crisp glowing bokeh bulbs)
    for i in range(24):
        az_d = -175.0 + i * (350.0 / 24.0) + float(rng.uniform(-3.0, 3.0))
        sag = 10.0 * abs(math.sin(math.radians(az_d * 2.0)))
        el_d = 18.0 + sag + float(rng.uniform(-2.5, 2.5))
        rad_d = float(rng.uniform(2.2, 4.4))
        col = garland_palette[i % 4]
        inten = float(rng.uniform(4.5, 9.5))
        add_bokeh_orb(az_d, el_d, rad_d, col, inten, ring=0.40)

    # Market-stall background bokeh cluster near horizon (-6 deg to +22 deg elevation)
    for i in range(55):
        az_d = float(rng.uniform(-180.0, 180.0))
        el_d = float(rng.uniform(-6.0, 24.0))
        rad_d = float(rng.uniform(2.0, 6.2))
        w = float(rng.random())
        if w < 0.78:
            col = garland_palette[int(rng.integers(0, 4))]
            inten = float(rng.uniform(1.8, 5.5))
        elif w < 0.90:
            col = garland_palette[4]  # ruby
            inten = float(rng.uniform(1.2, 3.0))
        else:
            col = garland_palette[5]  # emerald
            inten = float(rng.uniform(1.0, 2.4))
        add_bokeh_orb(az_d, el_d, rad_d, col, inten, ring=0.35)

    # Soft lower-hemisphere table bounce orbs so underside of brass rings & walnut moldings pick up warm sheen
    for az_d in (-120.0, -45.0, 15.0, 85.0, 155.0):
        add_bokeh_orb(az_d, -26.0, 18.0, (0.95, 0.74, 0.45), 0.55, ring=0.0)

    return img


def main() -> None:
    repo_root = Path(__file__).resolve().parent.parent
    out_hdr = repo_root / "web" / "assets" / "christkindlmarkt-bokeh.hdr"
    print("Generating Christkindlmarkt bokeh HDRI light probe (512x256)...")
    img = generate_bokeh_hdri(512, 256)
    write_rgbe_hdr(out_hdr, img)
    size_kb = out_hdr.stat().st_size / 1024.0
    print(f"Wrote {out_hdr} ({size_kb:.1f} KB, peak luminance={float(np.max(img)):.2f})")


if __name__ == "__main__":
    main()
