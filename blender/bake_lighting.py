"""
Cycles Shadow, Ambient Occlusion & Warm Christkindlmarkt Lighting Baker.
Bakes photoreal contact shadows, AO, and warm golden point-light pools from
the market stalls, street lamps, Christmas tree, and glowing windows directly
into the diorama & walnut base albedo textures so real-time AR viewers
(.glb and .usdz) display rich, photoreal depth and warm snow glow!
"""

import os
import math
import bpy
from mathutils import Vector


BAKE_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "textures", "baked")

# Target diorama & base objects to receive baked Cycles lighting + shadows
BAKE_TARGETS = [
    ("Diorama_SnowGround", 1024),
    ("Diorama_CobblestonePlaza", 512),
    ("Frauenkirche_Brick", 512),
    ("Frauenkirche_TerracottaRoof", 512),
    ("Rathaus_Limestone", 512),
    ("AlterPeter_TowerCream", 512),
    ("Altstadt_HousesOchre", 512),
    ("Altstadt_HousesCream", 512),
    ("Altstadt_HousesRose", 512),
    ("Altstadt_TerracottaRoofs", 512),
    ("Christkindlmarkt_Timber", 512),
    ("Christkindlmarkt_SnowRoofs", 512),
    ("SnowGlobe_WalnutBase", 1024),
]


def _ensure_bake_uv(obj: bpy.types.Object, uv_name: str = "UVMap_Bake"):
    """Create a clean non-overlapping Smart-UV-Projected lightmap UV layer while keeping original UVMap."""
    mesh = obj.data
    if uv_name in mesh.uv_layers:
        uv_layer = mesh.uv_layers[uv_name]
    else:
        uv_layer = mesh.uv_layers.new(name=uv_name)

    mesh.uv_layers.active = uv_layer
    bpy.ops.object.select_all(action="DESELECT")
    obj.select_set(True)
    bpy.context.view_layer.objects.active = obj

    bpy.ops.object.mode_set(mode="EDIT")
    bpy.ops.mesh.select_all(action="SELECT")
    bpy.ops.uv.smart_project(
        angle_limit=math.radians(66.0),
        island_margin=0.025,
        area_weight=0.0,
        correct_aspect=True,
        scale_to_bounds=True,
    )
    bpy.ops.object.mode_set(mode="OBJECT")
    return uv_layer


def _create_bake_lights(col: bpy.types.Collection) -> list:
    """Create warm golden Christkindlmarkt point lights + soft winter sky key for baking."""
    lights = []

    def add_point(name, loc, energy, color, radius=0.008):
        ld = bpy.data.lights.new(name=name, type="POINT")
        ld.energy = energy
        ld.color = color
        ld.shadow_soft_size = radius
        lo = bpy.data.objects.new(name=name, object_data=ld)
        lo.location = loc
        col.objects.link(lo)
        lights.append(lo)

    # Warm golden pools at the 4 Christkindlmarkt stalls
    stall_lights = [
        ( 0.020, -0.017, 0.053, 0.14),
        ( 0.026, -0.002, 0.053, 0.14),
        (-0.018, -0.004, 0.053, 0.14),
        ( 0.008, -0.028, 0.053, 0.14),
    ]
    for i, (x, y, z, e) in enumerate(stall_lights):
        add_point(f"Bake_StallGlow_{i}", (x, y, z), e, (1.0, 0.62, 0.18), radius=0.006)

    # Warm golden streetlamp pools on Marienplatz snow & cobblestones
    lamp_lights = [
        (-0.013, -0.025, 0.060, 0.11),
        ( 0.013, -0.003, 0.060, 0.11),
        (-0.014,  0.003, 0.060, 0.10),
        ( 0.000, -0.032, 0.060, 0.11),
    ]
    for i, (x, y, z, e) in enumerate(lamp_lights):
        add_point(f"Bake_LampGlow_{i}", (x, y, z), e, (1.0, 0.72, 0.28), radius=0.005)

    # Warm Christmas tree fairy-light glow
    add_point("Bake_TreeGlow", (-0.014, -0.023, 0.068), 0.16, (1.0, 0.74, 0.26), radius=0.012)

    # Soft golden glow near Rathaus Glockenspiel, Frauenkirche front & Alter Peter
    add_point("Bake_RathausGlow", (0.020, 0.006, 0.072), 0.12, (1.0, 0.70, 0.24), radius=0.010)
    add_point("Bake_FrauenkircheGlow", (-0.020, 0.006, 0.072), 0.09, (1.0, 0.68, 0.24), radius=0.010)
    add_point("Bake_AlterPeterGlow", (-0.030, -0.022, 0.068), 0.08, (1.0, 0.70, 0.28), radius=0.009)

    # Crisp cool-winter sky directional key light casting realistic contact shadows across Marienplatz
    sun_d = bpy.data.lights.new(name="Bake_WinterSkyKey", type="SUN")
    sun_d.energy = 0.85
    sun_d.color = (0.88, 0.93, 1.0)
    sun_d.angle = math.radians(14.0)  # soft realistic shadow penumbra
    sun_o = bpy.data.objects.new(name="Bake_WinterSkyKey", object_data=sun_d)
    direction = Vector((0.0, 0.0, 0.05)) - Vector((-0.35, -0.25, 0.55))
    sun_o.rotation_euler = direction.to_track_quat("-Z", "Y").to_euler()
    col.objects.link(sun_o)
    lights.append(sun_o)

    return lights


def bake_diorama_lighting(handles: dict):
    """
    Bake Cycles DIFFUSE (Direct + Indirect + Color) lighting, shadows, AO, and
    warm Christkindlmarkt point-light pools into each target mesh's texture,
    then swap its Base Color to use the baked texture so AR viewers get photoreal
    baked lighting while preserving Normal & Roughness detail!
    """
    os.makedirs(BAKE_DIR, exist_ok=True)
    scene = bpy.context.scene

    # Hide GiftBox, Snowfall, GlassDome, and Studio lights during baking
    cols = handles["collections"]
    hidden_objs = []
    for col_key in ("gift", "snow", "studio"):
        for obj in cols[col_key].objects:
            hidden_objs.append((obj, obj.hide_render, obj.hide_viewport))
            obj.hide_render = True
            obj.hide_viewport = True

    glass = bpy.data.objects.get("SnowGlobe_GlassDome")
    if glass:
        hidden_objs.append((glass, glass.hide_render, glass.hide_viewport))
        glass.hide_render = True
        glass.hide_viewport = True

    # Temporarily set a balanced cool-twilight bake world so shadows are rich (not pitch black)
    orig_world = scene.world
    bake_world = bpy.data.worlds.new("_BakeWorld")
    bake_world.use_nodes = True
    bnt = bake_world.node_tree
    bg = bnt.nodes.get("Background")
    if bg:
        bg.inputs["Color"].default_value = (0.45, 0.56, 0.78, 1.0)
        bg.inputs["Strength"].default_value = 0.45
    scene.world = bake_world

    # Create temporary collection for bake lights + matte contact-AO ground plane
    bake_col = bpy.data.collections.new("_BakeLightsTmp")
    scene.collection.children.link(bake_col)
    bake_lights = _create_bake_lights(bake_col)

    # Subtle matte floor at z=0 during baking so the bottom rim of the walnut base gets authentic contact AO
    bpy.ops.mesh.primitive_plane_add(size=0.60, location=(0.0, 0.0, -0.0002))
    floor_obj = bpy.context.active_object
    floor_obj.name = "_BakeContactFloorTmp"
    for c in list(floor_obj.users_collection):
        c.objects.unlink(floor_obj)
    bake_col.objects.link(floor_obj)
    floor_mat = bpy.data.materials.new("_BakeContactFloorMat")
    floor_mat.use_nodes = True
    f_bsdf = floor_mat.node_tree.nodes.get("Principled BSDF")
    if f_bsdf:
        f_bsdf.inputs["Base Color"].default_value = (0.04, 0.04, 0.045, 1.0)
        f_bsdf.inputs["Roughness"].default_value = 0.95
    floor_obj.data.materials.append(floor_mat)
    bake_lights.append(floor_obj)

    # Configure fast, clean Cycles CPU baking
    scene.render.engine = "CYCLES"
    scene.cycles.device = "CPU"
    scene.cycles.samples = 32
    scene.cycles.use_adaptive_sampling = True
    scene.cycles.use_denoising = True
    scene.cycles.max_bounces = 4
    scene.cycles.diffuse_bounces = 2
    scene.cycles.glossy_bounces = 1
    scene.render.bake.use_pass_direct = True
    scene.render.bake.use_pass_indirect = True
    scene.render.bake.use_pass_color = True
    scene.render.bake.margin = 4
    scene.render.bake.use_clear = True

    baked_count = 0
    for obj_name, res in BAKE_TARGETS:
        obj = bpy.data.objects.get(obj_name)
        if not obj or obj.type != "MESH" or not obj.data.materials:
            continue

        orig_mat = obj.data.materials[0]
        # Give each baked object its own material copy so shared materials (like Mat_Snow) stay independent
        mat = orig_mat.copy()
        mat.name = f"{orig_mat.name}_{obj_name}_Baked"
        obj.data.materials[0] = mat

        # Ensure original UVMap is used by existing tiled texture nodes before adding UVMap_Bake
        orig_uv_name = obj.data.uv_layers[0].name if obj.data.uv_layers else "UVMap"
        nt = mat.node_tree
        for node in list(nt.nodes):
            if node.type == "TEX_COORD":
                # Replace TexCoord UV output with explicit UVMap node pointing to original tiled UVs
                uv_node = nt.nodes.new("ShaderNodeUVMap")
                uv_node.uv_map = orig_uv_name
                uv_node.location = node.location
                for link in list(node.outputs["UV"].links):
                    nt.links.new(uv_node.outputs["UV"], link.to_socket)

        # Create non-overlapping lightmap UV channel & set it active + active_render for Cycles baking
        bake_uv = _ensure_bake_uv(obj, "UVMap_Bake")
        bake_uv.active = True
        bake_uv.active_render = True
        obj.data.uv_layers.active = bake_uv
        obj.data.uv_layers.active_index = obj.data.uv_layers.find("UVMap_Bake")

        # Create target bake image
        img_name = f"baked_{obj_name}"
        bake_img = bpy.data.images.new(name=img_name, width=res, height=res, alpha=False)
        bake_img.colorspace_settings.name = "sRGB"

        # Add temporary unselected? No, SELECTED active Image Texture node for Cycles bake target
        tex_bake = nt.nodes.new("ShaderNodeTexImage")
        tex_bake.image = bake_img
        tex_bake.location = (-240, 440)
        for n in nt.nodes:
            n.select = False
        tex_bake.select = True
        nt.nodes.active = tex_bake

        # For the walnut base, multiply high-definition Cycles Ambient Occlusion into Base Color
        # BEFORE baking so the turned moldings, brass ring crevices, bottom contact lip, and
        # "MÜNCHEN" plaque recess get crisp, sculptural AO definition in AR & WebAR!
        if obj_name == "SnowGlobe_WalnutBase":
            bsdf_pre = next((n for n in nt.nodes if n.type == "BSDF_PRINCIPLED"), None)
            if bsdf_pre:
                ao_node = nt.nodes.new("ShaderNodeAmbientOcclusion")
                ao_node.samples = 16
                ao_node.only_local = False
                ao_node.inputs["Distance"].default_value = 0.026
                ao_node.location = (-360, 320)

                ao_pow = nt.nodes.new("ShaderNodeMath")
                ao_pow.operation = "POWER"
                ao_pow.inputs[1].default_value = 1.65  # deepen crevice contrast cleanly
                ao_pow.location = (-160, 320)
                nt.links.new(ao_node.outputs["AO"], ao_pow.inputs[0])

                ao_mix = nt.nodes.new("ShaderNodeMix")
                ao_mix.data_type = "RGBA"
                ao_mix.blend_type = "MULTIPLY"
                ao_mix.inputs["Factor"].default_value = 0.88
                ao_mix.location = (-20, 260)

                bc_in = bsdf_pre.inputs["Base Color"]
                if bc_in.is_linked:
                    src_sock = bc_in.links[0].from_socket
                    nt.links.remove(bc_in.links[0])
                    nt.links.new(src_sock, ao_mix.inputs["A"])
                else:
                    ao_mix.inputs["A"].default_value = tuple(bc_in.default_value)
                nt.links.new(ao_pow.outputs["Value"], ao_mix.inputs["B"])
                nt.links.new(ao_mix.outputs["Result"], bc_in)

        # Bake DIFFUSE (Direct + Indirect + Color)
        bpy.ops.object.select_all(action="DESELECT")
        obj.select_set(True)
        bpy.context.view_layer.objects.active = obj
        bpy.ops.object.bake(type="DIFFUSE")

        # Save baked image as compact sRGB JPEG (quality 90) without AgX double-tonemapping
        jpg_path = os.path.join(BAKE_DIR, f"{img_name}.jpg")
        orig_vt = scene.view_settings.view_transform
        orig_exp = scene.view_settings.exposure
        scene.view_settings.view_transform = "Standard"
        scene.view_settings.exposure = 0.0
        scene.render.image_settings.file_format = "JPEG"
        scene.render.image_settings.quality = 90
        bake_img.filepath_raw = jpg_path
        bake_img.save_render(jpg_path, scene=scene)
        scene.view_settings.view_transform = orig_vt
        scene.view_settings.exposure = orig_exp

        packed_img = bpy.data.images.load(jpg_path, check_existing=False)
        packed_img.colorspace_settings.name = "sRGB"
        packed_img.pack()
        tex_bake.image = packed_img
        bpy.data.images.remove(bake_img)

        # Wire baked image through explicit UVMap_Bake node into Principled BSDF Base Color
        bake_uv_node = nt.nodes.new("ShaderNodeUVMap")
        bake_uv_node.uv_map = "UVMap_Bake"
        bake_uv_node.location = (-460, 440)
        nt.links.new(bake_uv_node.outputs["UV"], tex_bake.inputs["Vector"])

        bsdf = next((n for n in nt.nodes if n.type == "BSDF_PRINCIPLED"), None)
        if bsdf:
            # Disconnect old albedo input and plug in baked diffuse+shadows+warm glow!
            for link in list(bsdf.inputs["Base Color"].links):
                nt.links.remove(link)
            nt.links.new(tex_bake.outputs["Color"], bsdf.inputs["Base Color"])

        # Make UVMap_Bake the primary active UV layer for maximum compatibility
        obj.data.uv_layers.active = bake_uv
        baked_count += 1
        print(f"[BAKE] Baked shadows + warm market lighting: {obj_name} ({res}x{res})")

    # Restore visibility, world, and remove temporary bake lights
    for lo in bake_lights:
        bpy.data.objects.remove(lo, do_unlink=True)
    bpy.data.collections.remove(bake_col)
    scene.world = orig_world
    bpy.data.worlds.remove(bake_world)

    for obj, hr, hv in hidden_objs:
        obj.hide_render = hr
        obj.hide_viewport = hv

    print(f"[BAKE] Completed Cycles lighting & shadow baking for {baked_count} meshes.")
