"""
Procedural PBR texture generator for the Munich Christmas Snow Globe.
Generates seamless tileable PNG textures in blender/textures/ using numpy
so that glTF (.glb), USDZ (.usdz), and Cycles all share rich surface detail.
"""

import os
import math
import numpy as np
import bpy


TEX_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "textures")


def _save_rgba_png(name: str, rgba: np.ndarray) -> str:
    """Save a (H, W, 4) float32 [0..1] array to PNG via Blender's image API."""
    os.makedirs(TEX_DIR, exist_ok=True)
    filepath = os.path.join(TEX_DIR, f"{name}.png")
    h, w, _ = rgba.shape
    img = bpy.data.images.new(name=f"_tmp_{name}", width=w, height=h, alpha=True)
    # Blender expects bottom-to-top flat RGBA float buffer
    flat = np.clip(rgba, 0.0, 1.0).astype(np.float32).ravel()
    img.pixels.foreach_set(flat)
    img.filepath_raw = filepath
    img.file_format = "PNG"
    img.save()
    bpy.data.images.remove(img)
    return filepath


def _fbm_tileable(w: int, h: int, seed: int = 0, octaves: int = 4, base_freq: int = 4) -> np.ndarray:
    """Fast tileable value-noise fBM using periodic trigonometric + interpolated grid."""
    rng = np.random.default_rng(seed)
    out = np.zeros((h, w), dtype=np.float32)
    amp = 0.5
    total_amp = 0.0
    for o in range(octaves):
        freq = base_freq * (2 ** o)
        grid = rng.random((freq, freq)).astype(np.float32)
        ys = np.linspace(0, freq, h, endpoint=False)
        xs = np.linspace(0, freq, w, endpoint=False)
        y0 = np.floor(ys).astype(int) % freq
        x0 = np.floor(xs).astype(int) % freq
        y1 = (y0 + 1) % freq
        x1 = (x0 + 1) % freq
        fy = (ys - np.floor(ys))[:, None]
        fx = (xs - np.floor(xs))[None, :]
        # Smoothstep
        sy = fy * fy * (3.0 - 2.0 * fy)
        sx = fx * fx * (3.0 - 2.0 * fx)
        v00 = grid[np.ix_(y0, x0)]
        v10 = grid[np.ix_(y0, x1)]
        v01 = grid[np.ix_(y1, x0)]
        v11 = grid[np.ix_(y1, x1)]
        interp = (v00 * (1 - sx) + v10 * sx) * (1 - sy) + (v01 * (1 - sx) + v11 * sx) * sy
        out += interp * amp
        total_amp += amp
        amp *= 0.5
    return out / total_amp


def generate_walnut_textures(size: int = 512) -> dict:
    """Rich dark walnut wood grain albedo + roughness."""
    y = np.linspace(0, 1, size, endpoint=False)[:, None]
    x = np.linspace(0, 1, size, endpoint=False)[None, :]
    noise1 = _fbm_tileable(size, size, seed=11, octaves=4, base_freq=4)
    noise2 = _fbm_tileable(size, size, seed=12, octaves=3, base_freq=16)

    # Wood rings stretched horizontally
    rings = np.sin((y * 18.0 + noise1 * 2.8) * math.pi * 2.0) * 0.5 + 0.5
    fine_grain = np.sin((y * 110.0 + noise2 * 1.5) * math.pi * 2.0) * 0.5 + 0.5
    grain = rings * 0.72 + fine_grain * 0.18 + noise1 * 0.10

    # Deep dark walnut palette
    r = 0.065 + grain * 0.115
    g = 0.032 + grain * 0.058
    b = 0.018 + grain * 0.030
    rgba = np.stack([r, g, b, np.ones_like(r)], axis=-1)
    albedo_path = _save_rgba_png("walnut_albedo", rgba)

    rough = 0.22 + (1.0 - grain) * 0.16
    rough_rgba = np.stack([rough, rough, rough, np.ones_like(rough)], axis=-1)
    rough_path = _save_rgba_png("walnut_roughness", rough_rgba)
    return {"albedo": albedo_path, "roughness": rough_path}


def generate_crimson_paper_textures(size: int = 512) -> dict:
    """Luxury crimson-red matte textured linen wrapping paper."""
    noise = _fbm_tileable(size, size, seed=21, octaves=4, base_freq=8)
    y = np.linspace(0, size, size, endpoint=False)[:, None]
    x = np.linspace(0, size, size, endpoint=False)[None, :]
    weave_x = np.sin(x * math.pi * 0.5) * 0.5 + 0.5
    weave_y = np.sin(y * math.pi * 0.5) * 0.5 + 0.5
    linen = (weave_x * 0.5 + weave_y * 0.5) * 0.35 + noise * 0.65

    # Rich deep Bavarian Christmas crimson
    r = 0.38 + linen * 0.11
    g = 0.022 + linen * 0.015
    b = 0.032 + linen * 0.018
    rgba = np.stack([r, g, b, np.ones_like(r)], axis=-1)
    albedo_path = _save_rgba_png("crimson_paper_albedo", rgba)

    rough = 0.58 + (1.0 - linen) * 0.20
    rough_rgba = np.stack([rough, rough, rough, np.ones_like(rough)], axis=-1)
    rough_path = _save_rgba_png("crimson_paper_roughness", rough_rgba)
    return {"albedo": albedo_path, "roughness": rough_path}


def generate_brick_textures(size: int = 512) -> dict:
    """Munich Frauenkirche warm aged red-brick wall texture."""
    rows = 24
    cols = 12
    yy = np.linspace(0, rows, size, endpoint=False)[:, None]
    xx = np.linspace(0, cols, size, endpoint=False)[None, :]
    row_idx = np.floor(yy).astype(int)
    xx_shifted = xx + (row_idx % 2) * 0.5
    col_idx = np.floor(xx_shifted).astype(int)

    fy = yy - np.floor(yy)
    fx = xx_shifted - np.floor(xx_shifted)
    mortar = (fy < 0.10) | (fx < 0.06)

    # Per-brick color variation
    rng = np.random.default_rng(31)
    brick_var = rng.uniform(0.82, 1.18, size=(rows + 2, cols + 2)).astype(np.float32)
    bv = brick_var[row_idx % rows, col_idx % cols]
    noise = _fbm_tileable(size, size, seed=32, octaves=4, base_freq=8)

    r = np.where(mortar, 0.42, 0.36 * bv + noise * 0.08)
    g = np.where(mortar, 0.38, 0.125 * bv + noise * 0.04)
    b = np.where(mortar, 0.34, 0.085 * bv + noise * 0.03)
    rgba = np.stack([r, g, b, np.ones_like(r)], axis=-1)
    albedo_path = _save_rgba_png("frauenkirche_brick_albedo", rgba)

    rough = np.where(mortar, 0.88, 0.72 + noise * 0.15)
    rough_rgba = np.stack([rough, rough, rough, np.ones_like(rough)], axis=-1)
    rough_path = _save_rgba_png("frauenkirche_brick_roughness", rough_rgba)
    return {"albedo": albedo_path, "roughness": rough_path}


def generate_limestone_textures(size: int = 512) -> dict:
    """Neues Rathaus Neo-Gothic weathered warm limestone / sandstone."""
    rows = 16
    cols = 8
    yy = np.linspace(0, rows, size, endpoint=False)[:, None]
    xx = np.linspace(0, cols, size, endpoint=False)[None, :]
    row_idx = np.floor(yy).astype(int)
    xx_shifted = xx + (row_idx % 2) * 0.5
    fy = yy - np.floor(yy)
    fx = xx_shifted - np.floor(xx_shifted)
    seam = (fy < 0.05) | (fx < 0.035)

    noise = _fbm_tileable(size, size, seed=41, octaves=4, base_freq=6)
    grime = _fbm_tileable(size, size, seed=42, octaves=3, base_freq=12)

    base = 0.46 + noise * 0.16 - grime * 0.08
    r = np.where(seam, base * 0.68, base * 1.04)
    g = np.where(seam, base * 0.64, base * 0.96)
    b = np.where(seam, base * 0.56, base * 0.82)
    rgba = np.stack([r, g, b, np.ones_like(r)], axis=-1)
    albedo_path = _save_rgba_png("rathaus_limestone_albedo", rgba)

    rough = np.where(seam, 0.92, 0.76 + noise * 0.14)
    rough_rgba = np.stack([rough, rough, rough, np.ones_like(rough)], axis=-1)
    rough_path = _save_rgba_png("rathaus_limestone_roughness", rough_rgba)
    return {"albedo": albedo_path, "roughness": rough_path}


def generate_copper_patina_textures(size: int = 512) -> dict:
    """Oxidized Bavarian copper patina for Frauenkirche onion domes & Rathaus spire."""
    noise = _fbm_tileable(size, size, seed=51, octaves=4, base_freq=6)
    streaks = _fbm_tileable(size, size, seed=52, octaves=3, base_freq=14)
    patina = np.clip(noise * 0.65 + streaks * 0.35, 0.0, 1.0)

    # Rich verdigris turquoise-green with subtle bronze undertones
    r = 0.16 + patina * 0.14
    g = 0.38 + patina * 0.22
    b = 0.33 + patina * 0.18
    rgba = np.stack([r, g, b, np.ones_like(r)], axis=-1)
    albedo_path = _save_rgba_png("copper_patina_albedo", rgba)

    rough = 0.42 + patina * 0.28
    rough_rgba = np.stack([rough, rough, rough, np.ones_like(rough)], axis=-1)
    rough_path = _save_rgba_png("copper_patina_roughness", rough_rgba)
    return {"albedo": albedo_path, "roughness": rough_path}


def generate_cobblestone_snow_textures(size: int = 512) -> dict:
    """Marienplatz winter cobblestone plaza dusted with snow in crevices."""
    rows = 20
    cols = 20
    yy = np.linspace(0, rows, size, endpoint=False)[:, None]
    xx = np.linspace(0, cols, size, endpoint=False)[None, :]
    row_idx = np.floor(yy).astype(int)
    xx_shifted = xx + (row_idx % 2) * 0.5
    col_idx = np.floor(xx_shifted).astype(int)
    fy = yy - np.floor(yy)
    fx = xx_shifted - np.floor(xx_shifted)
    # Rounded stone mask
    dx = (fx - 0.5) * 2.0
    dy = (fy - 0.5) * 2.0
    dist = np.sqrt(dx * dx + dy * dy)
    crevice = dist > 0.82

    rng = np.random.default_rng(61)
    stone_var = rng.uniform(0.75, 1.15, size=(rows + 2, cols + 2)).astype(np.float32)
    sv = stone_var[row_idx % rows, col_idx % cols]
    noise = _fbm_tileable(size, size, seed=62, octaves=4, base_freq=8)
    snow_patch = noise > 0.62

    is_snow = crevice | snow_patch
    r = np.where(is_snow, 0.88 + noise * 0.10, 0.24 * sv + noise * 0.05)
    g = np.where(is_snow, 0.90 + noise * 0.09, 0.23 * sv + noise * 0.05)
    b = np.where(is_snow, 0.95 + noise * 0.05, 0.25 * sv + noise * 0.05)
    rgba = np.stack([r, g, b, np.ones_like(r)], axis=-1)
    albedo_path = _save_rgba_png("cobblestone_snow_albedo", rgba)

    rough = np.where(is_snow, 0.45, 0.68 + noise * 0.15)
    rough_rgba = np.stack([rough, rough, rough, np.ones_like(rough)], axis=-1)
    rough_path = _save_rgba_png("cobblestone_snow_roughness", rough_rgba)
    return {"albedo": albedo_path, "roughness": rough_path}


def generate_snow_sparkle_textures(size: int = 512) -> dict:
    """Fresh winter snow with subtle blue shadow tint and micro-sparkle roughness."""
    noise = _fbm_tileable(size, size, seed=71, octaves=4, base_freq=8)
    rng = np.random.default_rng(72)
    sparkles = (rng.random((size, size)) > 0.965).astype(np.float32)

    r = 0.86 + noise * 0.10 + sparkles * 0.04
    g = 0.89 + noise * 0.09 + sparkles * 0.02
    b = 0.95 + noise * 0.05
    rgba = np.stack([r, g, b, np.ones_like(r)], axis=-1)
    albedo_path = _save_rgba_png("snow_albedo", rgba)

    # Sparkle glints have very low roughness
    rough = np.where(sparkles > 0.5, 0.08, 0.52 + noise * 0.18)
    rough_rgba = np.stack([rough, rough, rough, np.ones_like(rough)], axis=-1)
    rough_path = _save_rgba_png("snow_roughness", rough_rgba)
    return {"albedo": albedo_path, "roughness": rough_path}


def generate_all_textures() -> dict:
    """Generate all procedural PBR texture maps and return their file paths."""
    return {
        "walnut": generate_walnut_textures(512),
        "crimson_paper": generate_crimson_paper_textures(512),
        "brick": generate_brick_textures(512),
        "limestone": generate_limestone_textures(512),
        "copper_patina": generate_copper_patina_textures(512),
        "cobblestone": generate_cobblestone_snow_textures(512),
        "snow": generate_snow_sparkle_textures(512),
    }
