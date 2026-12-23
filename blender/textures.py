"""
Procedural PBR texture generator for the Munich Christmas Snow Globe (v2).
Generates rich, high-contrast seamless tileable Albedo, Roughness, and OpenGL
Normal/Bump PNG maps in blender/textures/ using numpy so that glTF (.glb),
USDZ (.usdz), and Cycles all share photoreal surface detail.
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
    flat = np.clip(rgba, 0.0, 1.0).astype(np.float32).ravel()
    img.pixels.foreach_set(flat)
    img.filepath_raw = filepath
    img.file_format = "PNG"
    img.save()
    bpy.data.images.remove(img)
    return filepath


def _height_to_normal(height: np.ndarray, strength: float = 2.5) -> np.ndarray:
    """Convert a 2D [0..1] tileable height field into an OpenGL tangent-space RGBA normal map."""
    # Periodic central differences so normal maps tile seamlessly
    dh_dx = (np.roll(height, -1, axis=1) - np.roll(height, 1, axis=1)) * 0.5 * strength
    dh_dy = (np.roll(height, -1, axis=0) - np.roll(height, 1, axis=0)) * 0.5 * strength

    nx = -dh_dx
    ny = -dh_dy
    nz = np.ones_like(height)
    inv_len = 1.0 / np.sqrt(nx * nx + ny * ny + nz * nz + 1e-8)
    nx = nx * inv_len * 0.5 + 0.5
    ny = ny * inv_len * 0.5 + 0.5
    nz = nz * inv_len * 0.5 + 0.5
    return np.stack([nx, ny, nz, np.ones_like(height)], axis=-1)


def _fbm_tileable(w: int, h: int, seed: int = 0, octaves: int = 4, base_freq: int = 4) -> np.ndarray:
    """Fast tileable value-noise fBM using periodic interpolated grid."""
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
    """Rich dark Bavarian walnut wood grain albedo, roughness, and fine pore normal map."""
    y = np.linspace(0, 1, size, endpoint=False)[:, None]
    noise1 = _fbm_tileable(size, size, seed=11, octaves=4, base_freq=4)
    noise2 = _fbm_tileable(size, size, seed=12, octaves=4, base_freq=16)

    rings = np.sin((y * 20.0 + noise1 * 3.4) * math.pi * 2.0) * 0.5 + 0.5
    rings = np.power(rings, 1.35)
    fine_grain = np.sin((y * 130.0 + noise2 * 1.8) * math.pi * 2.0) * 0.5 + 0.5
    grain = rings * 0.68 + fine_grain * 0.22 + noise1 * 0.10

    r = 0.045 + grain * 0.125
    g = 0.020 + grain * 0.062
    b = 0.010 + grain * 0.030
    albedo_path = _save_rgba_png("walnut_albedo", np.stack([r, g, b, np.ones_like(r)], axis=-1))

    rough = 0.18 + (1.0 - grain) * 0.18
    rough_path = _save_rgba_png("walnut_roughness", np.stack([rough, rough, rough, np.ones_like(rough)], axis=-1))

    normal_path = _save_rgba_png("walnut_normal", _height_to_normal(grain, strength=1.8))
    return {"albedo": albedo_path, "roughness": rough_path, "normal": normal_path}


def generate_pine_paper_textures(size: int = 512) -> dict:
    """Luxury deep Bavarian pine-green embossed linen wrapping paper with crisp woven normal map."""
    noise = _fbm_tileable(size, size, seed=21, octaves=4, base_freq=8)
    y = np.linspace(0, size, size, endpoint=False)[:, None]
    x = np.linspace(0, size, size, endpoint=False)[None, :]
    weave_x = np.sin(x * math.pi * 0.5) * 0.5 + 0.5
    weave_y = np.sin(y * math.pi * 0.5) * 0.5 + 0.5
    linen = (weave_x * 0.5 + weave_y * 0.5) * 0.55 + noise * 0.45

    r = 0.014 + linen * 0.022
    g = 0.085 + linen * 0.075
    b = 0.042 + linen * 0.036
    albedo_path = _save_rgba_png("pine_paper_albedo", np.stack([r, g, b, np.ones_like(r)], axis=-1))

    rough = 0.52 + (1.0 - linen) * 0.24
    rough_path = _save_rgba_png("pine_paper_roughness", np.stack([rough, rough, rough, np.ones_like(rough)], axis=-1))

    normal_path = _save_rgba_png("pine_paper_normal", _height_to_normal(linen, strength=2.3))
    return {"albedo": albedo_path, "roughness": rough_path, "normal": normal_path}


def generate_terracotta_roof_textures(size: int = 512) -> dict:
    """Authentic Munich terracotta-red clay roof tiles (Biberschwanz) for Frauenkirche & Altstadt."""
    rows = 28
    cols = 20
    yy = np.linspace(0, rows, size, endpoint=False)[:, None]
    xx = np.linspace(0, cols, size, endpoint=False)[None, :]
    row_idx = np.floor(yy).astype(int)
    xx_s = xx + (row_idx % 2) * 0.5
    col_idx = np.floor(xx_s).astype(int)
    fy = yy - np.floor(yy)
    fx = xx_s - np.floor(xx_s)

    # Scalloped overlapping beaver-tail clay tiles
    tile_edge = np.clip((fy - 0.08) / 0.10, 0.0, 1.0)
    tile_gap = np.clip((fx - 0.05) / 0.06, 0.0, 1.0) * np.clip((0.95 - fx) / 0.06, 0.0, 1.0)
    tile_mask = tile_edge * tile_gap

    rng = np.random.default_rng(103)
    tvar = rng.uniform(0.76, 1.18, size=(rows + 2, cols + 2)).astype(np.float32)
    tv = tvar[row_idx % rows, col_idx % cols]
    noise = _fbm_tileable(size, size, seed=104, octaves=4, base_freq=8)
    weather = _fbm_tileable(size, size, seed=105, octaves=3, base_freq=4)

    r = (0.36 * tv + noise * 0.08) * (0.78 + 0.22 * tile_mask) * (0.85 + 0.15 * weather)
    g = (0.125 * tv + noise * 0.04) * (0.72 + 0.28 * tile_mask) * (0.85 + 0.15 * weather)
    b = (0.078 * tv + noise * 0.025) * (0.72 + 0.28 * tile_mask)
    albedo_path = _save_rgba_png("terracotta_roof_albedo", np.stack([r, g, b, np.ones_like(r)], axis=-1))

    rough = 0.84 - tile_mask * 0.14 + noise * 0.10
    rough_path = _save_rgba_png("terracotta_roof_roughness", np.stack([rough, rough, rough, np.ones_like(rough)], axis=-1))

    height = (1.0 - fy) * 0.55 * tile_mask + noise * 0.20
    normal_path = _save_rgba_png("terracotta_roof_normal", _height_to_normal(height, strength=4.2))
    return {"albedo": albedo_path, "roughness": rough_path, "normal": normal_path}


def generate_plaster_textures(name: str, base_rgb: tuple, seed: int, size: int = 256) -> dict:
    """Historic Munich Altstadt lime-plaster stucco with subtle masonry weathering."""
    noise = _fbm_tileable(size, size, seed=seed, octaves=4, base_freq=6)
    fine = _fbm_tileable(size, size, seed=seed + 1, octaves=3, base_freq=18)
    var = 0.84 + noise * 0.22 + fine * 0.08

    r = np.clip(base_rgb[0] * var, 0.0, 1.0)
    g = np.clip(base_rgb[1] * var, 0.0, 1.0)
    b = np.clip(base_rgb[2] * var, 0.0, 1.0)
    albedo_path = _save_rgba_png(f"plaster_{name}_albedo", np.stack([r, g, b, np.ones_like(r)], axis=-1))

    rough = 0.72 + (1.0 - noise) * 0.16
    rough_path = _save_rgba_png(f"plaster_{name}_roughness", np.stack([rough, rough, rough, np.ones_like(rough)], axis=-1))

    normal_path = _save_rgba_png(f"plaster_{name}_normal", _height_to_normal(noise * 0.65 + fine * 0.35, strength=2.2))
    return {"albedo": albedo_path, "roughness": rough_path, "normal": normal_path}


def generate_brick_textures(size: int = 512) -> dict:
    """Deep Bavarian red brick with dark recessed mortar for Munich's Frauenkirche."""
    rows = 24
    cols = 12
    yy = np.linspace(0, rows, size, endpoint=False)[:, None]
    xx = np.linspace(0, cols, size, endpoint=False)[None, :]
    row_idx = np.floor(yy).astype(int)
    xx_shifted = xx + (row_idx % 2) * 0.5
    col_idx = np.floor(xx_shifted).astype(int)

    fy = yy - np.floor(yy)
    fx = xx_shifted - np.floor(xx_shifted)
    # Soft beveled mortar groove for crisp normal map
    mortar_y = np.clip((fy - 0.09) / 0.06, 0.0, 1.0) * np.clip((0.97 - fy) / 0.04, 0.0, 1.0)
    mortar_x = np.clip((fx - 0.055) / 0.045, 0.0, 1.0) * np.clip((0.98 - fx) / 0.03, 0.0, 1.0)
    brick_mask = mortar_y * mortar_x

    rng = np.random.default_rng(31)
    brick_var = rng.uniform(0.70, 1.24, size=(rows + 2, cols + 2)).astype(np.float32)
    bv = brick_var[row_idx % rows, col_idx % cols]
    noise = _fbm_tileable(size, size, seed=32, octaves=4, base_freq=8)
    soot = _fbm_tileable(size, size, seed=33, octaves=3, base_freq=4)

    # Dark aged mortar vs deep Bavarian terracotta/crimson brick
    m_r, m_g, m_b = 0.14 + noise * 0.05, 0.11 + noise * 0.04, 0.10 + noise * 0.03
    b_r = (0.34 * bv + noise * 0.08) * (0.82 + 0.18 * soot)
    b_g = (0.095 * bv + noise * 0.035) * (0.82 + 0.18 * soot)
    b_b = (0.062 * bv + noise * 0.025) * (0.82 + 0.18 * soot)

    r = m_r * (1.0 - brick_mask) + b_r * brick_mask
    g = m_g * (1.0 - brick_mask) + b_g * brick_mask
    b = m_b * (1.0 - brick_mask) + b_b * brick_mask
    albedo_path = _save_rgba_png("frauenkirche_brick_albedo", np.stack([r, g, b, np.ones_like(r)], axis=-1))

    rough = 0.92 * (1.0 - brick_mask) + (0.68 + noise * 0.18) * brick_mask
    rough_path = _save_rgba_png("frauenkirche_brick_roughness", np.stack([rough, rough, rough, np.ones_like(rough)], axis=-1))

    height = brick_mask * (0.75 + 0.25 * noise)
    normal_path = _save_rgba_png("frauenkirche_brick_normal", _height_to_normal(height, strength=4.5))
    return {"albedo": albedo_path, "roughness": rough_path, "normal": normal_path}


def generate_limestone_textures(size: int = 512) -> dict:
    """Carved Neo-Gothic warm limestone / sandstone with deep ashlar seams for Neues Rathaus."""
    rows = 16
    cols = 8
    yy = np.linspace(0, rows, size, endpoint=False)[:, None]
    xx = np.linspace(0, cols, size, endpoint=False)[None, :]
    row_idx = np.floor(yy).astype(int)
    xx_shifted = xx + (row_idx % 2) * 0.5
    col_idx = np.floor(xx_shifted).astype(int)
    fy = yy - np.floor(yy)
    fx = xx_shifted - np.floor(xx_shifted)

    seam_y = np.clip((fy - 0.05) / 0.04, 0.0, 1.0)
    seam_x = np.clip((fx - 0.035) / 0.03, 0.0, 1.0)
    block_mask = seam_y * seam_x

    rng = np.random.default_rng(43)
    block_var = rng.uniform(0.84, 1.14, size=(rows + 2, cols + 2)).astype(np.float32)
    bv = block_var[row_idx % rows, col_idx % cols]
    noise = _fbm_tileable(size, size, seed=41, octaves=4, base_freq=6)
    grime = _fbm_tileable(size, size, seed=42, octaves=4, base_freq=10)

    base = (0.44 * bv + noise * 0.16 - grime * 0.12)
    seam_val = base * 0.45
    val = seam_val * (1.0 - block_mask) + base * block_mask
    r = val * 1.08
    g = val * 0.96
    b = val * 0.78
    albedo_path = _save_rgba_png("rathaus_limestone_albedo", np.stack([r, g, b, np.ones_like(r)], axis=-1))

    rough = 0.94 * (1.0 - block_mask) + (0.72 + noise * 0.18) * block_mask
    rough_path = _save_rgba_png("rathaus_limestone_roughness", np.stack([rough, rough, rough, np.ones_like(rough)], axis=-1))

    height = block_mask * (0.70 + 0.30 * noise)
    normal_path = _save_rgba_png("rathaus_limestone_normal", _height_to_normal(height, strength=4.0))
    return {"albedo": albedo_path, "roughness": rough_path, "normal": normal_path}


def generate_copper_patina_textures(size: int = 512) -> dict:
    """Weathered verdigris copper-patina with vertical oxidation streaks & standing seams."""
    x = np.linspace(0, 16, size, endpoint=False)[None, :]
    fx = x - np.floor(x)
    rib = np.exp(-((fx - 0.5) * 14.0) ** 2)  # standing copper roof seams

    noise = _fbm_tileable(size, size, seed=51, octaves=4, base_freq=6)
    streaks = _fbm_tileable(size, size, seed=52, octaves=4, base_freq=14)
    patina = np.clip(noise * 0.58 + streaks * 0.42, 0.0, 1.0)

    # Vivid emerald-green Munich copper patina (Frauenkirche onion domes & Alter Peter)
    r = 0.10 + patina * 0.15 - rib * 0.03
    g = 0.38 + patina * 0.30 - rib * 0.06
    b = 0.25 + patina * 0.18 - rib * 0.04
    albedo_path = _save_rgba_png("copper_patina_albedo", np.stack([r, g, b, np.ones_like(r)], axis=-1))

    rough = 0.34 + patina * 0.34
    rough_path = _save_rgba_png("copper_patina_roughness", np.stack([rough, rough, rough, np.ones_like(rough)], axis=-1))

    height = rib * 0.55 + patina * 0.45
    normal_path = _save_rgba_png("copper_patina_normal", _height_to_normal(height, strength=3.2))
    return {"albedo": albedo_path, "roughness": rough_path, "normal": normal_path}


def generate_cobblestone_snow_textures(size: int = 512) -> dict:
    """Marienplatz Bavarian granite cobblestones with bright snow in crevices & deep bump."""
    rows = 18
    cols = 18
    yy = np.linspace(0, rows, size, endpoint=False)[:, None]
    xx = np.linspace(0, cols, size, endpoint=False)[None, :]
    row_idx = np.floor(yy).astype(int)
    xx_shifted = xx + (row_idx % 2) * 0.5
    col_idx = np.floor(xx_shifted).astype(int)
    fy = yy - np.floor(yy)
    fx = xx_shifted - np.floor(xx_shifted)

    dx = (fx - 0.5) * 2.0
    dy = (fy - 0.5) * 2.0
    dist = np.sqrt(dx * dx + dy * dy)
    stone_dome = np.clip(1.0 - (dist / 0.88) ** 2, 0.0, 1.0)
    crevice = dist > 0.78

    rng = np.random.default_rng(61)
    stone_var = rng.uniform(0.68, 1.18, size=(rows + 2, cols + 2)).astype(np.float32)
    sv = stone_var[row_idx % rows, col_idx % cols]
    noise = _fbm_tileable(size, size, seed=62, octaves=4, base_freq=8)
    snow_patch = noise > 0.64

    is_snow = crevice | snow_patch
    r = np.where(is_snow, 0.86 + noise * 0.12, 0.19 * sv + noise * 0.05)
    g = np.where(is_snow, 0.89 + noise * 0.10, 0.18 * sv + noise * 0.05)
    b = np.where(is_snow, 0.94 + noise * 0.06, 0.21 * sv + noise * 0.05)
    albedo_path = _save_rgba_png("cobblestone_snow_albedo", np.stack([r, g, b, np.ones_like(r)], axis=-1))

    rough = np.where(is_snow, 0.44, 0.55 + noise * 0.18)
    rough_path = _save_rgba_png("cobblestone_snow_roughness", np.stack([rough, rough, rough, np.ones_like(rough)], axis=-1))

    height = np.where(is_snow, 0.25 + noise * 0.15, 0.35 + stone_dome * 0.60 + noise * 0.05)
    normal_path = _save_rgba_png("cobblestone_snow_normal", _height_to_normal(height, strength=4.8))
    return {"albedo": albedo_path, "roughness": rough_path, "normal": normal_path}


def generate_snow_sparkle_textures(size: int = 512) -> dict:
    """Fresh winter snow with crisp micro-sparkle roughness and soft wind-drift normal map."""
    noise = _fbm_tileable(size, size, seed=71, octaves=4, base_freq=6)
    fine = _fbm_tileable(size, size, seed=73, octaves=3, base_freq=24)
    rng = np.random.default_rng(72)
    sparkles = (rng.random((size, size)) > 0.962).astype(np.float32)

    r = 0.86 + noise * 0.10 + sparkles * 0.04
    g = 0.89 + noise * 0.09 + sparkles * 0.02
    b = 0.95 + noise * 0.05
    albedo_path = _save_rgba_png("snow_albedo", np.stack([r, g, b, np.ones_like(r)], axis=-1))

    rough = np.where(sparkles > 0.5, 0.06, 0.48 + noise * 0.20)
    rough_path = _save_rgba_png("snow_roughness", np.stack([rough, rough, rough, np.ones_like(rough)], axis=-1))

    height = noise * 0.72 + fine * 0.28
    normal_path = _save_rgba_png("snow_normal", _height_to_normal(height, strength=1.6))
    return {"albedo": albedo_path, "roughness": rough_path, "normal": normal_path}


def generate_timber_textures(size: int = 512) -> dict:
    """Rich dark Bavarian Christkindlmarkt timber planks with grain & plank grooves."""
    planks = 8
    yy = np.linspace(0, planks, size, endpoint=False)[:, None]
    fy = yy - np.floor(yy)
    plank_idx = np.floor(yy).astype(int)
    groove = np.clip((fy - 0.04) / 0.03, 0.0, 1.0) * np.clip((0.97 - fy) / 0.03, 0.0, 1.0)

    rng = np.random.default_rng(81)
    pvar = rng.uniform(0.75, 1.20, size=(planks + 1,)).astype(np.float32)[plank_idx]
    noise = _fbm_tileable(size, size, seed=82, octaves=4, base_freq=8)
    grain = np.sin((yy * 14.0 + noise * 4.5) * math.pi * 2.0) * 0.5 + 0.5

    val = (0.14 + grain * 0.10 + noise * 0.06) * pvar * (0.35 + 0.65 * groove)
    r = val * 1.15
    g = val * 0.62
    b = val * 0.34
    albedo_path = _save_rgba_png("stall_timber_albedo", np.stack([r, g, b, np.ones_like(r)], axis=-1))

    rough = 0.88 * (1.0 - groove) + (0.64 + (1.0 - grain) * 0.20) * groove
    rough_path = _save_rgba_png("stall_timber_roughness", np.stack([rough, rough, rough, np.ones_like(rough)], axis=-1))

    height = groove * (0.65 + 0.35 * grain)
    normal_path = _save_rgba_png("stall_timber_normal", _height_to_normal(height, strength=3.6))
    return {"albedo": albedo_path, "roughness": rough_path, "normal": normal_path}


def generate_awning_striped_textures(size: int = 512) -> dict:
    """Classic Bavarian Christkindlmarkt crimson-red and warm cream striped fabric awning."""
    stripes = 10
    xx = np.linspace(0, stripes, size, endpoint=False)[None, :]
    fx = xx - np.floor(xx)
    is_red = (fx < 0.52).astype(np.float32)

    noise = _fbm_tileable(size, size, seed=91, octaves=3, base_freq=12)
    y = np.linspace(0, size, size, endpoint=False)[:, None]
    x = np.linspace(0, size, size, endpoint=False)[None, :]
    weave = (np.sin(x * math.pi * 0.5) * 0.5 + 0.5) * 0.5 + (np.sin(y * math.pi * 0.5) * 0.5 + 0.5) * 0.5

    r = np.where(is_red > 0.5, 0.58 + noise * 0.08, 0.90 + noise * 0.06)
    g = np.where(is_red > 0.5, 0.045 + noise * 0.02, 0.85 + noise * 0.06)
    b = np.where(is_red > 0.5, 0.055 + noise * 0.02, 0.74 + noise * 0.06)
    albedo_path = _save_rgba_png("awning_striped_albedo", np.stack([r, g, b, np.ones_like(r)], axis=-1))

    rough = 0.72 + (1.0 - weave) * 0.16
    rough_path = _save_rgba_png("awning_striped_roughness", np.stack([rough, rough, rough, np.ones_like(rough)], axis=-1))

    normal_path = _save_rgba_png("awning_striped_normal", _height_to_normal(weave * 0.7 + noise * 0.3, strength=2.0))
    return {"albedo": albedo_path, "roughness": rough_path, "normal": normal_path}


def generate_clock_face_texture(size: int = 256) -> dict:
    """Detailed illuminated Neues Rathaus Glockenspiel clock face with gold ring & dark hands."""
    coords = np.linspace(-1.0, 1.0, size)
    yy, xx = np.meshgrid(coords, coords, indexing="ij")
    rr = np.sqrt(xx * xx + yy * yy)
    ang = np.arctan2(yy, xx)  # -pi..pi

    # Warm illuminated parchment/ivory clock face
    r = np.full((size, size), 0.96, dtype=np.float32)
    g = np.full((size, size), 0.90, dtype=np.float32)
    b = np.full((size, size), 0.72, dtype=np.float32)

    # Outer dark gothic bezel ring & gold chapter ring
    outer_ring = (rr > 0.86) & (rr <= 0.98)
    inner_ring = (rr > 0.62) & (rr <= 0.67)
    r = np.where(outer_ring, 0.12, r)
    g = np.where(outer_ring, 0.09, g)
    b = np.where(outer_ring, 0.06, b)

    r = np.where(inner_ring, 0.72, r)
    g = np.where(inner_ring, 0.54, g)
    b = np.where(inner_ring, 0.18, b)

    # 12 dark hour tick marks around the dial
    for h_idx in range(12):
        theta = h_idx * (math.pi / 6.0)
        # Signed distance to ray
        ca, sa = math.cos(theta), math.sin(theta)
        proj = xx * ca + yy * sa
        perp = np.abs(-xx * sa + yy * ca)
        w_tick = 0.036 if (h_idx % 3 == 0) else 0.022
        tick = (proj > 0.66) & (proj < 0.85) & (perp < w_tick)
        r = np.where(tick, 0.08, r)
        g = np.where(tick, 0.06, g)
        b = np.where(tick, 0.05, b)

    # Ornate dark clock hands set to 11:05 (classic Munich Glockenspiel hour!)
    def draw_hand(theta_rad, length, width):
        nonlocal r, g, b
        ca, sa = math.cos(theta_rad), math.sin(theta_rad)
        proj = xx * ca + yy * sa
        perp = np.abs(-xx * sa + yy * ca)
        mask = (proj > -0.08) & (proj < length) & (perp < width)
        r = np.where(mask, 0.07, r)
        g = np.where(mask, 0.05, g)
        b = np.where(mask, 0.04, b)

    draw_hand(math.radians(120.0), 0.48, 0.032)  # Hour hand (~11:00)
    draw_hand(math.radians(60.0), 0.68, 0.020)   # Minute hand (~:05)

    # Center brass boss
    center = rr < 0.08
    r = np.where(center, 0.85, r)
    g = np.where(center, 0.65, g)
    b = np.where(center, 0.20, b)

    albedo_path = _save_rgba_png("rathaus_clock_face", np.stack([r, g, b, np.ones_like(r)], axis=-1))
    return {"albedo": albedo_path}


def generate_all_textures() -> dict:
    """Generate all procedural PBR texture maps and return their file paths."""
    return {
        "walnut": generate_walnut_textures(512),
        "pine_paper": generate_pine_paper_textures(512),
        "brick": generate_brick_textures(256),
        "terracotta_roof": generate_terracotta_roof_textures(256),
        "limestone": generate_limestone_textures(256),
        "copper_patina": generate_copper_patina_textures(256),
        "plaster_ochre": generate_plaster_textures("ochre", (0.76, 0.56, 0.30), seed=111, size=256),
        "plaster_cream": generate_plaster_textures("cream", (0.82, 0.76, 0.64), seed=121, size=256),
        "plaster_rose": generate_plaster_textures("rose", (0.64, 0.36, 0.30), seed=131, size=256),
        "cobblestone": generate_cobblestone_snow_textures(256),
        "snow": generate_snow_sparkle_textures(256),
        "timber": generate_timber_textures(256),
        "awning_striped": generate_awning_striped_textures(256),
        "clock_face": generate_clock_face_texture(256),
    }
