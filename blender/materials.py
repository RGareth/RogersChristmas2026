"""
PBR Material library for the AR Munich Christmas Snow Globe.
Calibrated for Cycles photorealism AND real-time AR viewers
(Apple AR Quick Look / USDZ and Google Scene Viewer / glTF).
"""

import bpy
from textures import generate_all_textures


def _load_image(filepath: str, colorspace: str = "sRGB") -> bpy.types.Image:
    img = bpy.data.images.load(filepath, check_existing=True)
    img.colorspace_settings.name = colorspace
    img.pack()
    return img


def _make_pbr_material(
    name: str,
    base_color=(0.8, 0.8, 0.8, 1.0),
    metallic: float = 0.0,
    roughness: float = 0.5,
    coat_weight: float = 0.0,
    coat_roughness: float = 0.05,
    emission_color=None,
    emission_strength: float = 0.0,
    alpha: float = 1.0,
    specular_ior_level: float = 0.5,
    albedo_path: str = None,
    roughness_path: str = None,
    uv_scale: float = 1.0,
) -> bpy.types.Material:
    mat = bpy.data.materials.new(name=name)
    mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()

    out = nt.nodes.new("ShaderNodeOutputMaterial")
    out.location = (400, 0)

    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    bsdf.location = (100, 0)
    bsdf.inputs["Base Color"].default_value = base_color
    bsdf.inputs["Metallic"].default_value = metallic
    bsdf.inputs["Roughness"].default_value = roughness
    bsdf.inputs["Specular IOR Level"].default_value = specular_ior_level
    bsdf.inputs["Coat Weight"].default_value = coat_weight
    bsdf.inputs["Coat Roughness"].default_value = coat_roughness
    bsdf.inputs["Alpha"].default_value = alpha

    if emission_color is not None and emission_strength > 0.0:
        bsdf.inputs["Emission Color"].default_value = emission_color
        bsdf.inputs["Emission Strength"].default_value = emission_strength

    nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])

    if albedo_path or roughness_path:
        tex_coord = nt.nodes.new("ShaderNodeTexCoord")
        tex_coord.location = (-600, 0)
        mapping = nt.nodes.new("ShaderNodeMapping")
        mapping.location = (-400, 0)
        mapping.inputs["Scale"].default_value = (uv_scale, uv_scale, uv_scale)
        nt.links.new(tex_coord.outputs["UV"], mapping.inputs["Vector"])

        if albedo_path:
            tex_col = nt.nodes.new("ShaderNodeTexImage")
            tex_col.location = (-180, 140)
            tex_col.image = _load_image(albedo_path, "sRGB")
            nt.links.new(mapping.outputs["Vector"], tex_col.inputs["Vector"])
            nt.links.new(tex_col.outputs["Color"], bsdf.inputs["Base Color"])

        if roughness_path:
            tex_r = nt.nodes.new("ShaderNodeTexImage")
            tex_r.location = (-180, -140)
            tex_r.image = _load_image(roughness_path, "Non-Color")
            nt.links.new(mapping.outputs["Vector"], tex_r.inputs["Vector"])
            nt.links.new(tex_r.outputs["Color"], bsdf.inputs["Roughness"])

    if alpha < 1.0:
        if hasattr(mat, "blend_method"):
            mat.blend_method = "BLEND"
        if hasattr(mat, "surface_render_method"):
            mat.surface_render_method = "BLENDED"

    return mat


def create_all_materials() -> dict:
    """Generate textures and build the complete material dictionary."""
    tex = generate_all_textures()
    mats = {}

    # --- Snow Globe Base & Hardware ---
    mats["walnut"] = _make_pbr_material(
        "Mat_WalnutBase",
        base_color=(0.11, 0.055, 0.028, 1.0),
        metallic=0.0,
        roughness=0.28,
        coat_weight=0.45,
        coat_roughness=0.12,
        albedo_path=tex["walnut"]["albedo"],
        roughness_path=tex["walnut"]["roughness"],
        uv_scale=2.0,
    )

    mats["brass"] = _make_pbr_material(
        "Mat_BrushedBrass",
        base_color=(0.82, 0.64, 0.28, 1.0),
        metallic=0.92,
        roughness=0.26,
        coat_weight=0.15,
        coat_roughness=0.15,
    )

    mats["brass_dark"] = _make_pbr_material(
        "Mat_BrassPlaqueRecess",
        base_color=(0.055, 0.038, 0.018, 1.0),
        metallic=0.65,
        roughness=0.48,
    )

    mats["gold_bright"] = _make_pbr_material(
        "Mat_GoldStatue",
        base_color=(0.96, 0.78, 0.28, 1.0),
        metallic=0.98,
        roughness=0.18,
        coat_weight=0.2,
    )

    # --- Photoreal Optical Glass Dome (AR-calibrated, crystal-clear optical glass) ---
    # Deep cool optical tint eliminates milky diffuse haze while Coat + Specular give crisp glass highlights.
    mats["glass_dome"] = _make_pbr_material(
        "Mat_GlassDome",
        base_color=(0.14, 0.20, 0.30, 1.0),
        metallic=0.05,
        roughness=0.02,
        coat_weight=1.0,
        coat_roughness=0.01,
        specular_ior_level=1.0,
        alpha=0.15,
    )

    # --- Marienplatz Diorama ---
    mats["snow"] = _make_pbr_material(
        "Mat_Snow",
        base_color=(0.92, 0.94, 0.98, 1.0),
        metallic=0.0,
        roughness=0.48,
        coat_weight=0.15,
        coat_roughness=0.25,
        albedo_path=tex["snow"]["albedo"],
        roughness_path=tex["snow"]["roughness"],
        uv_scale=3.0,
    )

    mats["snowflake"] = _make_pbr_material(
        "Mat_Snowflake",
        base_color=(0.98, 0.99, 1.0, 1.0),
        metallic=0.0,
        roughness=0.35,
        emission_color=(0.88, 0.93, 1.0, 1.0),
        emission_strength=0.25,
    )

    mats["cobblestone"] = _make_pbr_material(
        "Mat_Cobblestone",
        base_color=(0.35, 0.34, 0.36, 1.0),
        metallic=0.0,
        roughness=0.68,
        albedo_path=tex["cobblestone"]["albedo"],
        roughness_path=tex["cobblestone"]["roughness"],
        uv_scale=2.5,
    )

    mats["brick"] = _make_pbr_material(
        "Mat_FrauenkircheBrick",
        base_color=(0.42, 0.14, 0.09, 1.0),
        metallic=0.0,
        roughness=0.78,
        albedo_path=tex["brick"]["albedo"],
        roughness_path=tex["brick"]["roughness"],
        uv_scale=2.5,
    )

    mats["limestone"] = _make_pbr_material(
        "Mat_RathausLimestone",
        base_color=(0.56, 0.51, 0.43, 1.0),
        metallic=0.0,
        roughness=0.80,
        albedo_path=tex["limestone"]["albedo"],
        roughness_path=tex["limestone"]["roughness"],
        uv_scale=2.0,
    )

    mats["copper_patina"] = _make_pbr_material(
        "Mat_CopperPatina",
        base_color=(0.24, 0.50, 0.42, 1.0),
        metallic=0.55,
        roughness=0.45,
        albedo_path=tex["copper_patina"]["albedo"],
        roughness_path=tex["copper_patina"]["roughness"],
        uv_scale=2.0,
    )

    mats["slate_roof"] = _make_pbr_material(
        "Mat_SlateRoof",
        base_color=(0.14, 0.15, 0.18, 1.0),
        metallic=0.05,
        roughness=0.62,
    )

    mats["marble"] = _make_pbr_material(
        "Mat_Marble",
        base_color=(0.82, 0.79, 0.74, 1.0),
        metallic=0.0,
        roughness=0.32,
        coat_weight=0.25,
    )

    mats["timber"] = _make_pbr_material(
        "Mat_StallTimber",
        base_color=(0.20, 0.11, 0.06, 1.0),
        metallic=0.0,
        roughness=0.74,
    )

    mats["awning_red"] = _make_pbr_material(
        "Mat_AwningRed",
        base_color=(0.58, 0.06, 0.07, 1.0),
        metallic=0.0,
        roughness=0.75,
    )

    mats["pine"] = _make_pbr_material(
        "Mat_PineTree",
        base_color=(0.025, 0.14, 0.055, 1.0),
        metallic=0.0,
        roughness=0.68,
    )

    mats["iron"] = _make_pbr_material(
        "Mat_WroughtIron",
        base_color=(0.07, 0.07, 0.08, 1.0),
        metallic=0.85,
        roughness=0.42,
    )

    # --- Warm Emissive Festive Lights ---
    mats["window_glow"] = _make_pbr_material(
        "Mat_WindowWarmGlow",
        base_color=(1.0, 0.76, 0.30, 1.0),
        metallic=0.0,
        roughness=0.2,
        emission_color=(1.0, 0.68, 0.20, 1.0),
        emission_strength=6.0,
    )

    mats["fairy_light"] = _make_pbr_material(
        "Mat_FairyLightWarm",
        base_color=(1.0, 0.86, 0.48, 1.0),
        metallic=0.0,
        roughness=0.15,
        emission_color=(1.0, 0.78, 0.30, 1.0),
        emission_strength=7.5,
    )

    mats["ornament_red"] = _make_pbr_material(
        "Mat_OrnamentRed",
        base_color=(0.78, 0.04, 0.06, 1.0),
        metallic=0.85,
        roughness=0.16,
        coat_weight=0.8,
    )

    mats["clock_face"] = _make_pbr_material(
        "Mat_ClockFace",
        base_color=(0.98, 0.94, 0.82, 1.0),
        metallic=0.0,
        roughness=0.3,
        emission_color=(1.0, 0.90, 0.65, 1.0),
        emission_strength=2.2,
    )

    # --- Act 1: Luxury Wrapped Gift Box ---
    mats["gift_paper"] = _make_pbr_material(
        "Mat_CrimsonWrapPaper",
        base_color=(0.45, 0.028, 0.04, 1.0),
        metallic=0.0,
        roughness=0.64,
        albedo_path=tex["crimson_paper"]["albedo"],
        roughness_path=tex["crimson_paper"]["roughness"],
        uv_scale=2.0,
    )

    mats["gift_lining"] = _make_pbr_material(
        "Mat_GiftBoxLining",
        base_color=(0.90, 0.86, 0.78, 1.0),
        metallic=0.0,
        roughness=0.78,
    )

    mats["gold_ribbon"] = _make_pbr_material(
        "Mat_GoldSatinRibbon",
        base_color=(0.92, 0.72, 0.26, 1.0),
        metallic=0.82,
        roughness=0.22,
        coat_weight=0.35,
        coat_roughness=0.12,
    )

    mats["gift_tag"] = _make_pbr_material(
        "Mat_GiftTagCream",
        base_color=(0.95, 0.91, 0.82, 1.0),
        metallic=0.0,
        roughness=0.65,
    )

    return mats
