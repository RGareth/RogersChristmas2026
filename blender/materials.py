"""
PBR Material library for the AR Munich Christmas Snow Globe (v2).
Includes rich Albedo, Roughness, and Normal/Bump maps, calibrated for Cycles
photorealism AND real-time AR viewers (Apple AR Quick Look / USDZ and
Google Scene Viewer / glTF).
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
    transmission_weight: float = 0.0,
    ior: float = 1.45,
    specular_ior_level: float = 0.5,
    backface_culling: bool = False,
    albedo_path: str = None,
    roughness_path: str = None,
    normal_path: str = None,
    normal_strength: float = 0.85,
    emission_tex_path: str = None,
    uv_scale: float = 1.0,
) -> bpy.types.Material:
    mat = bpy.data.materials.new(name=name)
    mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()

    out = nt.nodes.new("ShaderNodeOutputMaterial")
    out.location = (480, 0)

    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    bsdf.location = (140, 0)
    bsdf.inputs["Base Color"].default_value = base_color
    bsdf.inputs["Metallic"].default_value = metallic
    bsdf.inputs["Roughness"].default_value = roughness
    bsdf.inputs["IOR"].default_value = ior
    bsdf.inputs["Specular IOR Level"].default_value = specular_ior_level
    bsdf.inputs["Coat Weight"].default_value = coat_weight
    bsdf.inputs["Coat Roughness"].default_value = coat_roughness
    bsdf.inputs["Alpha"].default_value = alpha
    if "Transmission Weight" in bsdf.inputs and transmission_weight > 0.0:
        bsdf.inputs["Transmission Weight"].default_value = transmission_weight
    if backface_culling:
        mat.use_backface_culling = True

    if emission_color is not None and emission_strength > 0.0:
        bsdf.inputs["Emission Color"].default_value = emission_color
        bsdf.inputs["Emission Strength"].default_value = emission_strength

    nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])

    if albedo_path or roughness_path or normal_path or emission_tex_path:
        tex_coord = nt.nodes.new("ShaderNodeTexCoord")
        tex_coord.location = (-720, 0)
        mapping = nt.nodes.new("ShaderNodeMapping")
        mapping.location = (-520, 0)
        mapping.inputs["Scale"].default_value = (uv_scale, uv_scale, uv_scale)
        nt.links.new(tex_coord.outputs["UV"], mapping.inputs["Vector"])

        if albedo_path:
            tex_col = nt.nodes.new("ShaderNodeTexImage")
            tex_col.location = (-240, 220)
            tex_col.image = _load_image(albedo_path, "sRGB")
            nt.links.new(mapping.outputs["Vector"], tex_col.inputs["Vector"])
            nt.links.new(tex_col.outputs["Color"], bsdf.inputs["Base Color"])
            if emission_tex_path == albedo_path and emission_strength > 0.0:
                nt.links.new(tex_col.outputs["Color"], bsdf.inputs["Emission Color"])

        if roughness_path:
            tex_r = nt.nodes.new("ShaderNodeTexImage")
            tex_r.location = (-240, -40)
            tex_r.image = _load_image(roughness_path, "Non-Color")
            nt.links.new(mapping.outputs["Vector"], tex_r.inputs["Vector"])
            nt.links.new(tex_r.outputs["Color"], bsdf.inputs["Roughness"])

        if normal_path:
            tex_n = nt.nodes.new("ShaderNodeTexImage")
            tex_n.location = (-280, -320)
            tex_n.image = _load_image(normal_path, "Non-Color")
            nmap = nt.nodes.new("ShaderNodeNormalMap")
            nmap.location = (-40, -300)
            nmap.inputs["Strength"].default_value = normal_strength
            nt.links.new(mapping.outputs["Vector"], tex_n.inputs["Vector"])
            nt.links.new(tex_n.outputs["Color"], nmap.inputs["Color"])
            nt.links.new(nmap.outputs["Normal"], bsdf.inputs["Normal"])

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
        base_color=(0.11, 0.052, 0.024, 1.0),
        metallic=0.0,
        roughness=0.24,
        coat_weight=0.70,
        coat_roughness=0.07,
        albedo_path=tex["walnut"]["albedo"],
        roughness_path=tex["walnut"]["roughness"],
        normal_path=tex["walnut"]["normal"],
        normal_strength=0.78,
        uv_scale=2.2,
    )

    mats["brass"] = _make_pbr_material(
        "Mat_BrushedBrass",
        base_color=(0.88, 0.70, 0.31, 1.0),
        metallic=0.95,
        roughness=0.18,
        coat_weight=0.30,
        coat_roughness=0.08,
    )

    mats["brass_dark"] = _make_pbr_material(
        "Mat_BrassPlaqueRecess",
        base_color=(0.020, 0.013, 0.007, 1.0),
        metallic=0.22,
        roughness=0.66,
    )

    mats["gold_bright"] = _make_pbr_material(
        "Mat_GoldStatue",
        base_color=(0.98, 0.81, 0.29, 1.0),
        metallic=0.98,
        roughness=0.12,
        coat_weight=0.35,
        coat_roughness=0.05,
    )

    # --- True Physical Glossy Optical Glass Dome (KHR_materials_transmission for WebGL/GLB) ---
    # Uses Transmission Weight=0.97 + Alpha=1.0 + Coat=1.0 + IOR=1.50 so <model-viewer> renders
    # full-strength crisp Fresnel bokeh reflections on the sphere instead of a flat alpha-blended veil!
    # (Apple AR Quick Look USDZ keeps its dedicated UsdPreviewSurface override via embed_usdz_audio.py.)
    mats["glass_dome"] = _make_pbr_material(
        "Mat_GlassDome",
        base_color=(0.97, 0.99, 1.0, 1.0),
        metallic=0.0,
        roughness=0.015,
        coat_weight=1.0,
        coat_roughness=0.012,
        transmission_weight=0.97,
        ior=1.50,
        specular_ior_level=0.95,
        alpha=1.0,
        backface_culling=True,
    )

    # --- Marienplatz Diorama ---
    mats["snow"] = _make_pbr_material(
        "Mat_Snow",
        base_color=(0.93, 0.95, 0.99, 1.0),
        metallic=0.0,
        roughness=0.40,
        coat_weight=0.32,
        coat_roughness=0.16,
        albedo_path=tex["snow"]["albedo"],
        roughness_path=tex["snow"]["roughness"],
        normal_path=tex["snow"]["normal"],
        normal_strength=0.48,
        uv_scale=3.0,
    )

    mats["snowflake"] = _make_pbr_material(
        "Mat_Snowflake",
        base_color=(0.98, 0.99, 1.0, 1.0),
        metallic=0.0,
        roughness=0.32,
        emission_color=(0.90, 0.94, 1.0, 1.0),
        emission_strength=0.28,
    )

    mats["cobblestone"] = _make_pbr_material(
        "Mat_Cobblestone",
        base_color=(0.30, 0.29, 0.32, 1.0),
        metallic=0.0,
        roughness=0.64,
        albedo_path=tex["cobblestone"]["albedo"],
        roughness_path=tex["cobblestone"]["roughness"],
        normal_path=tex["cobblestone"]["normal"],
        normal_strength=0.95,
        uv_scale=2.5,
    )

    mats["brick"] = _make_pbr_material(
        "Mat_FrauenkircheBrick",
        base_color=(0.38, 0.11, 0.07, 1.0),
        metallic=0.0,
        roughness=0.76,
        albedo_path=tex["brick"]["albedo"],
        roughness_path=tex["brick"]["roughness"],
        normal_path=tex["brick"]["normal"],
        normal_strength=0.90,
        uv_scale=2.5,
    )

    mats["limestone"] = _make_pbr_material(
        "Mat_RathausLimestone",
        base_color=(0.54, 0.48, 0.39, 1.0),
        metallic=0.0,
        roughness=0.78,
        albedo_path=tex["limestone"]["albedo"],
        roughness_path=tex["limestone"]["roughness"],
        normal_path=tex["limestone"]["normal"],
        normal_strength=0.85,
        uv_scale=2.0,
    )

    mats["gothic_arch_dark"] = _make_pbr_material(
        "Mat_GothicArchRecess",
        base_color=(0.06, 0.05, 0.045, 1.0),
        metallic=0.0,
        roughness=0.90,
    )

    mats["terracotta_roof"] = _make_pbr_material(
        "Mat_TerracottaRoof",
        base_color=(0.44, 0.15, 0.09, 1.0),
        metallic=0.0,
        roughness=0.72,
        albedo_path=tex["terracotta_roof"]["albedo"],
        roughness_path=tex["terracotta_roof"]["roughness"],
        normal_path=tex["terracotta_roof"]["normal"],
        normal_strength=0.85,
        uv_scale=2.2,
    )

    mats["plaster_ochre"] = _make_pbr_material(
        "Mat_AltstadtOchre",
        base_color=(0.76, 0.56, 0.30, 1.0),
        metallic=0.0,
        roughness=0.76,
        albedo_path=tex["plaster_ochre"]["albedo"],
        roughness_path=tex["plaster_ochre"]["roughness"],
        normal_path=tex["plaster_ochre"]["normal"],
        normal_strength=0.55,
        uv_scale=2.0,
    )

    mats["plaster_cream"] = _make_pbr_material(
        "Mat_AltstadtCream",
        base_color=(0.82, 0.76, 0.64, 1.0),
        metallic=0.0,
        roughness=0.76,
        albedo_path=tex["plaster_cream"]["albedo"],
        roughness_path=tex["plaster_cream"]["roughness"],
        normal_path=tex["plaster_cream"]["normal"],
        normal_strength=0.55,
        uv_scale=2.0,
    )

    mats["plaster_rose"] = _make_pbr_material(
        "Mat_AltstadtRose",
        base_color=(0.64, 0.36, 0.30, 1.0),
        metallic=0.0,
        roughness=0.78,
        albedo_path=tex["plaster_rose"]["albedo"],
        roughness_path=tex["plaster_rose"]["roughness"],
        normal_path=tex["plaster_rose"]["normal"],
        normal_strength=0.55,
        uv_scale=2.0,
    )

    mats["copper_patina"] = _make_pbr_material(
        "Mat_CopperPatina",
        base_color=(0.18, 0.56, 0.36, 1.0),
        metallic=0.52,
        roughness=0.38,
        albedo_path=tex["copper_patina"]["albedo"],
        roughness_path=tex["copper_patina"]["roughness"],
        normal_path=tex["copper_patina"]["normal"],
        normal_strength=0.75,
        uv_scale=2.0,
    )

    mats["slate_roof"] = _make_pbr_material(
        "Mat_SlateRoof",
        base_color=(0.12, 0.13, 0.16, 1.0),
        metallic=0.08,
        roughness=0.58,
    )

    mats["marble"] = _make_pbr_material(
        "Mat_Marble",
        base_color=(0.82, 0.78, 0.72, 1.0),
        metallic=0.0,
        roughness=0.28,
        coat_weight=0.30,
    )

    mats["timber"] = _make_pbr_material(
        "Mat_StallTimber",
        base_color=(0.16, 0.085, 0.042, 1.0),
        metallic=0.0,
        roughness=0.72,
        albedo_path=tex["timber"]["albedo"],
        roughness_path=tex["timber"]["roughness"],
        normal_path=tex["timber"]["normal"],
        normal_strength=0.80,
        uv_scale=2.0,
    )

    mats["awning_striped"] = _make_pbr_material(
        "Mat_AwningStriped",
        base_color=(0.68, 0.12, 0.12, 1.0),
        metallic=0.0,
        roughness=0.74,
        albedo_path=tex["awning_striped"]["albedo"],
        roughness_path=tex["awning_striped"]["roughness"],
        normal_path=tex["awning_striped"]["normal"],
        normal_strength=0.55,
        uv_scale=1.0,
    )

    mats["pine"] = _make_pbr_material(
        "Mat_PineTree",
        base_color=(0.018, 0.115, 0.042, 1.0),
        metallic=0.0,
        roughness=0.64,
    )

    mats["iron"] = _make_pbr_material(
        "Mat_WroughtIron",
        base_color=(0.055, 0.055, 0.065, 1.0),
        metallic=0.88,
        roughness=0.38,
    )

    # --- Warm Emissive Festive Lights ---
    mats["window_glow"] = _make_pbr_material(
        "Mat_WindowWarmGlow",
        base_color=(1.0, 0.76, 0.30, 1.0),
        metallic=0.0,
        roughness=0.2,
        emission_color=(1.0, 0.66, 0.18, 1.0),
        emission_strength=6.5,
    )

    mats["fairy_light"] = _make_pbr_material(
        "Mat_FairyLightWarm",
        base_color=(1.0, 0.86, 0.48, 1.0),
        metallic=0.0,
        roughness=0.15,
        emission_color=(1.0, 0.76, 0.28, 1.0),
        emission_strength=8.0,
    )

    mats["ornament_red"] = _make_pbr_material(
        "Mat_OrnamentRed",
        base_color=(0.76, 0.03, 0.05, 1.0),
        metallic=0.88,
        roughness=0.14,
        coat_weight=0.85,
    )

    mats["ornament_gold"] = _make_pbr_material(
        "Mat_OrnamentGold",
        base_color=(0.95, 0.74, 0.22, 1.0),
        metallic=0.95,
        roughness=0.14,
        coat_weight=0.80,
    )

    mats["clock_face"] = _make_pbr_material(
        "Mat_ClockFace",
        base_color=(0.96, 0.90, 0.74, 1.0),
        metallic=0.0,
        roughness=0.3,
        albedo_path=tex["clock_face"]["albedo"],
        emission_tex_path=tex["clock_face"]["albedo"],
        emission_color=(1.0, 0.90, 0.65, 1.0),
        emission_strength=2.2,
        uv_scale=1.0,
    )

    # --- Act 1: Luxury Wrapped Gift Box (Deep Bavarian Pine-Green Linen + Champagne Gold Ribbon) ---
    mats["gift_paper"] = _make_pbr_material(
        "Mat_PineGreenWrapPaper",
        base_color=(0.024, 0.125, 0.060, 1.0),
        metallic=0.0,
        roughness=0.60,
        albedo_path=tex["pine_paper"]["albedo"],
        roughness_path=tex["pine_paper"]["roughness"],
        normal_path=tex["pine_paper"]["normal"],
        normal_strength=0.68,
        uv_scale=2.5,
    )

    mats["gift_lining"] = _make_pbr_material(
        "Mat_GiftBoxLining",
        base_color=(0.94, 0.90, 0.82, 1.0),
        metallic=0.0,
        roughness=0.74,
    )

    mats["gold_ribbon"] = _make_pbr_material(
        "Mat_ChampagneGoldRibbon",
        base_color=(0.96, 0.81, 0.43, 1.0),
        metallic=0.92,
        roughness=0.15,
        coat_weight=0.55,
        coat_roughness=0.06,
    )

    mats["gift_tag"] = _make_pbr_material(
        "Mat_GiftTagCream",
        base_color=(0.96, 0.92, 0.83, 1.0),
        metallic=0.0,
        roughness=0.62,
    )

    # --- Family Rogers Miniature Winter Figures (next to the Christmas tree) ---
    mats["family_skin"] = _make_pbr_material(
        "Mat_FamilySkin",
        base_color=(0.86, 0.67, 0.54, 1.0),
        metallic=0.0,
        roughness=0.52,
    )
    mats["family_coat_dad"] = _make_pbr_material(
        "Mat_CoatDadNavy",
        base_color=(0.045, 0.085, 0.165, 1.0),
        metallic=0.0,
        roughness=0.74,
    )
    mats["family_coat_mom"] = _make_pbr_material(
        "Mat_CoatMomCranberry",
        base_color=(0.48, 0.055, 0.085, 1.0),
        metallic=0.0,
        roughness=0.68,
    )
    mats["family_coat_girl"] = _make_pbr_material(
        "Mat_CoatGirlTeal",
        base_color=(0.06, 0.29, 0.25, 1.0),
        metallic=0.0,
        roughness=0.66,
    )
    mats["family_coat_boy"] = _make_pbr_material(
        "Mat_CoatBoyCamel",
        base_color=(0.50, 0.34, 0.18, 1.0),
        metallic=0.0,
        roughness=0.72,
    )
    mats["family_scarf_cream"] = _make_pbr_material(
        "Mat_ScarfCream",
        base_color=(0.93, 0.88, 0.78, 1.0),
        metallic=0.0,
        roughness=0.82,
    )
    mats["family_scarf_burgundy"] = _make_pbr_material(
        "Mat_ScarfBurgundy",
        base_color=(0.56, 0.07, 0.10, 1.0),
        metallic=0.0,
        roughness=0.80,
    )
    mats["family_hair_brown"] = _make_pbr_material(
        "Mat_HairBrown",
        base_color=(0.14, 0.085, 0.048, 1.0),
        metallic=0.0,
        roughness=0.58,
    )
    mats["family_boots"] = _make_pbr_material(
        "Mat_WinterBoots",
        base_color=(0.05, 0.04, 0.035, 1.0),
        metallic=0.0,
        roughness=0.45,
        coat_weight=0.25,
    )

    return mats
