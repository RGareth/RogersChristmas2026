"""
Builds the complete AR Munich Christmas Snow Globe scene in Blender 5.3.1:
- Real-world tabletop scale (meters), origin (0,0,0) at bottom center.
- Turned dark walnut wood base, brushed brass trim rings, embossed MÜNCHEN plaque.
- Detailed Marienplatz winter diorama:
    * Frauenkirche (red brick nave, twin copper-patina onion domes with snow caps)
    * Neues Rathaus (Neo-Gothic limestone facade, Glockenspiel clock tower & spire, glowing windows)
    * Mariensäule (marble pedestal, fluted column, golden Virgin Mary statue)
    * Christkindlmarkt (4 timber stalls with snow roofs, red awnings, warm fairy lights)
    * Marienplatz Christmas tree (snow-dusted spruce, glowing ornaments & golden star)
    * Wrought-iron Munich street lanterns & snowy cobblestone ground
- AR-calibrated photoreal optical glass dome (18 cm diameter).
- Luxury wrapped gift box (24 cm) with crimson linen paper, cream lining,
  4 hinged walls, removable lid, sculpted gold satin bow, and festive gift tag.
- 200 low-poly snowflakes distributed inside the glass dome for Act 2 animation.
"""

import math
import random
import bpy
import bmesh
from mathutils import Vector, Matrix, Euler

from materials import create_all_materials


# Global geometry constants (meters)
GLOBE_CENTER_Z = 0.106
GLOBE_RADIUS = 0.090
GROUND_Z = 0.044
BOX_HALF = 0.120       # 24 cm wide
BOX_HEIGHT = 0.228     # 22.8 cm tall walls
BOX_THICK = 0.004


def clear_scene():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene
    scene.unit_settings.system = "METRIC"
    scene.unit_settings.scale_length = 1.0


def ensure_collection(name: str, parent=None) -> bpy.types.Collection:
    if name in bpy.data.collections:
        return bpy.data.collections[name]
    col = bpy.data.collections.new(name)
    if parent is None:
        bpy.context.scene.collection.children.link(col)
    else:
        parent.children.link(col)
    return col


def _apply_box_uv(bm: bmesh.types.BMesh, scale: float = 10.0):
    """Assign clean triplanar/box UV coordinates so textures never stretch."""
    uv_layer = bm.loops.layers.uv.verify()
    for face in bm.faces:
        n = face.normal
        ax, ay, az = abs(n.x), abs(n.y), abs(n.z)
        for loop in face.loops:
            co = loop.vert.co
            if az >= ax and az >= ay:
                u, v = co.x * scale, co.y * scale
            elif ax >= ay and ax >= az:
                u, v = co.y * scale, co.z * scale
            else:
                u, v = co.x * scale, co.z * scale
            loop[uv_layer].uv = (u, v)


def _create_mesh_obj(
    name: str,
    bm: bmesh.types.BMesh,
    mat: bpy.types.Material,
    collection: bpy.types.Collection,
    smooth: bool = False,
    uv_scale: float = 10.0,
    location=(0.0, 0.0, 0.0),
) -> bpy.types.Object:
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    _apply_box_uv(bm, scale=uv_scale)
    mesh = bpy.data.meshes.new(name)
    bm.to_mesh(mesh)
    bm.free()

    if smooth:
        mesh.polygons.foreach_set("use_smooth", [True] * len(mesh.polygons))
    else:
        mesh.polygons.foreach_set("use_smooth", [False] * len(mesh.polygons))
    mesh.update()

    obj = bpy.data.objects.new(name, mesh)
    obj.location = location
    if mat is not None:
        obj.data.materials.append(mat)
    collection.objects.link(obj)
    return obj


def _make_lathe_mesh(
    name: str,
    profile_rz: list,
    segments: int,
    mat: bpy.types.Material,
    collection: bpy.types.Collection,
    smooth: bool = True,
    cap_bottom: bool = True,
    cap_top: bool = True,
    uv_scale: float = 8.0,
    location=(0.0, 0.0, 0.0),
) -> bpy.types.Object:
    """Create a surface of revolution from a list of (radius, z) points."""
    bm = bmesh.new()
    rings = []
    for r, z in profile_rz:
        if r <= 1e-6:
            v = bm.verts.new((0.0, 0.0, z))
            rings.append([v])
        else:
            ring = []
            for i in range(segments):
                ang = (2.0 * math.pi * i) / segments
                ring.append(bm.verts.new((r * math.cos(ang), r * math.sin(ang), z)))
            rings.append(ring)

    for idx in range(len(rings) - 1):
        r0 = rings[idx]
        r1 = rings[idx + 1]
        if len(r0) == 1 and len(r1) > 1:
            for i in range(segments):
                j = (i + 1) % segments
                bm.faces.new((r0[0], r1[j], r1[i]))
        elif len(r0) > 1 and len(r1) == 1:
            for i in range(segments):
                j = (i + 1) % segments
                bm.faces.new((r0[i], r0[j], r1[0]))
        elif len(r0) > 1 and len(r1) > 1:
            for i in range(segments):
                j = (i + 1) % segments
                bm.faces.new((r0[i], r0[j], r1[j], r1[i]))

    if cap_bottom and len(rings[0]) > 1:
        bm.faces.new(list(reversed(rings[0])))
    if cap_top and len(rings[-1]) > 1:
        bm.faces.new(rings[-1])

    # Cylindrical UVs for lathe objects
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    uv_layer = bm.loops.layers.uv.verify()
    for face in bm.faces:
        for loop in face.loops:
            co = loop.vert.co
            u = (math.atan2(co.y, co.x) / (2.0 * math.pi) + 0.5) * 2.0
            v = co.z * uv_scale
            loop[uv_layer].uv = (u, v)

    mesh = bpy.data.meshes.new(name)
    bm.to_mesh(mesh)
    bm.free()
    mesh.polygons.foreach_set("use_smooth", [smooth] * len(mesh.polygons))
    mesh.update()

    obj = bpy.data.objects.new(name, mesh)
    obj.location = location
    if mat is not None:
        obj.data.materials.append(mat)
    collection.objects.link(obj)
    return obj


def _add_box_to_bm(bm: bmesh.types.BMesh, center, size, rot_z: float = 0.0):
    """Add an axis-aligned or Z-rotated box to an existing bmesh."""
    mat = Matrix.Translation(Vector(center)) @ Matrix.Rotation(rot_z, 4, "Z") @ Matrix.Diagonal((size[0], size[1], size[2], 1.0))
    bmesh.ops.create_cube(bm, size=1.0, matrix=mat)


def _add_cylinder_to_bm(bm: bmesh.types.BMesh, center, radius1, radius2, depth, segments=16, rot=(0.0, 0.0, 0.0)):
    mat = Matrix.Translation(Vector(center)) @ Euler(rot, "XYZ").to_matrix().to_4x4()
    bmesh.ops.create_cone(
        bm,
        cap_ends=True,
        cap_tris=False,
        segments=segments,
        radius1=radius1,
        radius2=radius2,
        depth=depth,
        matrix=mat,
    )


def _add_gable_roof_to_bm(bm: bmesh.types.BMesh, center_bottom, width, length, height, rot_z: float = 0.0):
    """Add a triangular-prism gable roof (ridge along Y before rot_z) to bm."""
    hw = width * 0.5
    hl = length * 0.5
    pts = [
        Vector((-hw, -hl, 0.0)),
        Vector((hw, -hl, 0.0)),
        Vector((0.0, -hl, height)),
        Vector((-hw, hl, 0.0)),
        Vector((hw, hl, 0.0)),
        Vector((0.0, hl, height)),
    ]
    mat = Matrix.Translation(Vector(center_bottom)) @ Matrix.Rotation(rot_z, 4, "Z")
    verts = [bm.verts.new(mat @ p) for p in pts]
    bm.faces.new((verts[0], verts[1], verts[2]))          # front gable
    bm.faces.new((verts[4], verts[3], verts[5]))          # back gable
    bm.faces.new((verts[0], verts[2], verts[5], verts[3]))  # left slope
    bm.faces.new((verts[1], verts[4], verts[5], verts[2]))  # right slope
    bm.faces.new((verts[0], verts[3], verts[4], verts[1]))  # bottom


def _add_hipped_roof_to_bm(bm: bmesh.types.BMesh, center_bottom, width, length, height, hip_inset: float = 0.006, rot_z: float = 0.0):
    """Add a steep hipped roof (ridge along Y before rot_z, tapered at both ends like Frauenkirche)."""
    hw = width * 0.5
    hl = length * 0.5
    rl = max(0.001, hl - hip_inset)
    pts = [
        Vector((-hw, -hl, 0.0)),
        Vector(( hw, -hl, 0.0)),
        Vector(( hw,  hl, 0.0)),
        Vector((-hw,  hl, 0.0)),
        Vector((0.0, -rl, height)),
        Vector((0.0,  rl, height)),
    ]
    mat = Matrix.Translation(Vector(center_bottom)) @ Matrix.Rotation(rot_z, 4, "Z")
    verts = [bm.verts.new(mat @ p) for p in pts]
    bm.faces.new((verts[0], verts[1], verts[4]))            # front hip
    bm.faces.new((verts[2], verts[3], verts[5]))            # back hip
    bm.faces.new((verts[3], verts[0], verts[4], verts[5]))  # left slope
    bm.faces.new((verts[1], verts[2], verts[5], verts[4]))  # right slope
    bm.faces.new((verts[0], verts[3], verts[2], verts[1]))  # bottom


def _add_clock_dial_to_bm(bm_clock: bmesh.types.BMesh, bm_gold: bmesh.types.BMesh, center, radius: float, rot_z: float):
    """Add a circular clock dial with exact [0..1] planar UVs and a golden rim bezel."""
    uv_clock = bm_clock.loops.layers.uv.verify()
    segs = 20
    rot_m = Matrix.Translation(Vector(center)) @ Matrix.Rotation(rot_z, 4, "Z")
    center_v = bm_clock.verts.new(rot_m @ Vector((0.0, -0.00045, 0.0)))
    rim_vs = []
    for si in range(segs):
        dial_ang = (2.0 * math.pi * si) / segs
        rim_vs.append(bm_clock.verts.new(rot_m @ Vector((radius * math.cos(dial_ang), -0.00045, radius * math.sin(dial_ang)))))
    for si in range(segs):
        sj = (si + 1) % segs
        f = bm_clock.faces.new((center_v, rim_vs[sj], rim_vs[si]))
        ang_i = (2.0 * math.pi * si) / segs
        ang_j = (2.0 * math.pi * sj) / segs
        f.loops[0][uv_clock].uv = (0.5, 0.5)
        f.loops[1][uv_clock].uv = (0.5 + 0.49 * math.cos(ang_j), 0.5 + 0.49 * math.sin(ang_j))
        f.loops[2][uv_clock].uv = (0.5 + 0.49 * math.cos(ang_i), 0.5 + 0.49 * math.sin(ang_i))
    _add_cylinder_to_bm(
        bm_gold,
        center,
        radius * 1.15,
        radius * 1.15,
        0.00055,
        segments=20,
        rot=(math.pi * 0.5, 0.0, rot_z),
    )


# ---------------------------------------------------------------------------
# 1. Snow Globe Base & Embossed Brass Nameplate
# ---------------------------------------------------------------------------

def build_walnut_base(mats: dict, col: bpy.types.Collection):
    # Turned dark walnut pedestal profile (r, z)
    profile = [
        (0.088, 0.000),
        (0.088, 0.006),
        (0.085, 0.009),
        (0.081, 0.013),
        (0.078, 0.020),
        (0.077, 0.027),
        (0.079, 0.034),
        (0.075, 0.039),
        (0.068, 0.043),
        (0.065, 0.044),
    ]
    base_obj = _make_lathe_mesh("SnowGlobe_WalnutBase", profile, 64, mats["walnut"], col, smooth=True, uv_scale=12.0)

    # Lower brushed brass trim ring
    lower_ring_profile = [
        (0.0845, 0.0075),
        (0.0865, 0.0090),
        (0.0865, 0.0110),
        (0.0835, 0.0125),
    ]
    _make_lathe_mesh("SnowGlobe_BrassRingLower", lower_ring_profile, 64, mats["brass"], col, smooth=True, cap_bottom=False, cap_top=False)

    # Upper brushed brass bezel ring gripping the glass dome
    upper_ring_profile = [
        (0.0755, 0.0375),
        (0.0785, 0.0395),
        (0.0780, 0.0425),
        (0.0705, 0.0450),
        (0.0655, 0.0445),
    ]
    _make_lathe_mesh("SnowGlobe_BrassRingUpper", upper_ring_profile, 64, mats["brass"], col, smooth=True, cap_bottom=False, cap_top=False)

    # Embossed Brass Nameplate on the front (-Y) waist of the walnut base
    # Outer brass frame + recessed dark bronze inner plate + 3D raised brass "MÜNCHEN"
    plaque_y = -0.0785
    plaque_z = 0.023

    # Curved-ish beveled brass frame
    bm_frame = bmesh.new()
    _add_box_to_bm(bm_frame, (0.0, plaque_y, plaque_z), (0.056, 0.0035, 0.0145))
    bmesh.ops.bevel(bm_frame, geom=bm_frame.edges[:], offset=0.0012, segments=2, affect="EDGES")
    _create_mesh_obj("SnowGlobe_PlaqueFrame", bm_frame, mats["brass"], col, smooth=False)

    # Dark recessed face for high contrast
    bm_recess = bmesh.new()
    _add_box_to_bm(bm_recess, (0.0, plaque_y - 0.0014, plaque_z), (0.050, 0.0014, 0.0105))
    _create_mesh_obj("SnowGlobe_PlaqueRecess", bm_recess, mats["brass_dark"], col, smooth=False)

    # Corner decorative brass rivets
    bm_rivets = bmesh.new()
    for sx in (-0.0245, 0.0245):
        for sz in (-0.0046, 0.0046):
            bmesh.ops.create_icosphere(
                bm_rivets,
                subdivisions=2,
                radius=0.0010,
                matrix=Matrix.Translation((sx, plaque_y - 0.0018, plaque_z + sz)),
            )
    _create_mesh_obj("SnowGlobe_PlaqueRivets", bm_rivets, mats["brass"], col, smooth=True)

    # 3D embossed text "MÜNCHEN" converted to clean mesh (crisp raised bevel for high contrast)
    font_curve = bpy.data.curves.new(type="FONT", name="SnowGlobe_PlaqueTextCurve")
    font_curve.body = "MÜNCHEN"
    font_curve.align_x = "CENTER"
    font_curve.align_y = "CENTER"
    font_curve.size = 0.0086
    font_curve.space_character = 1.12
    font_curve.extrude = 0.00095
    font_curve.bevel_depth = 0.00022
    font_curve.bevel_resolution = 1

    text_obj = bpy.data.objects.new("SnowGlobe_PlaqueText", font_curve)
    col.objects.link(text_obj)
    text_obj.rotation_euler = (math.pi * 0.5, 0.0, 0.0)
    text_obj.location = (0.0, plaque_y - 0.0023, plaque_z)

    # Convert font curve to mesh cleanly
    bpy.context.view_layer.objects.active = text_obj
    text_obj.select_set(True)
    bpy.ops.object.convert(target="MESH")
    text_obj.select_set(False)
    text_obj.data.materials.append(mats["gold_bright"])

    return base_obj


# ---------------------------------------------------------------------------
# 2. Snowy Ground & Marienplatz Cobblestone Plaza
# ---------------------------------------------------------------------------

def build_snow_ground(mats: dict, col: bpy.types.Collection):
    # Sculpted circular snow terrain sitting inside the brass bezel
    bm = bmesh.new()
    rings = 14
    segs = 48
    max_r = 0.0655

    center_v = bm.verts.new((0.0, 0.0, GROUND_Z + 0.0012))
    ring_verts = []
    for ri in range(1, rings + 1):
        frac = ri / rings
        r = max_r * frac
        ring = []
        for si in range(segs):
            ang = (2.0 * math.pi * si) / segs
            x = r * math.cos(ang)
            y = r * math.sin(ang)
            # Gentle snowdrifts higher near edges and behind buildings, flat in plaza center
            drift = 0.0
            if frac > 0.55:
                drift += 0.0038 * ((frac - 0.55) / 0.45) ** 1.6 * (0.65 + 0.35 * math.sin(ang * 3.0 + 0.7))
            if y > 0.015:
                drift += 0.0018 * min(1.0, (y - 0.015) / 0.04)
            # Subtle organic undulation
            drift += 0.0005 * math.sin(x * 95.0) * math.cos(y * 85.0)
            z = GROUND_Z + 0.0008 + drift
            ring.append(bm.verts.new((x, y, z)))
        ring_verts.append(ring)

    # Center fan
    for si in range(segs):
        sj = (si + 1) % segs
        bm.faces.new((center_v, ring_verts[0][si], ring_verts[0][sj]))

    # Concentric quads
    for ri in range(len(ring_verts) - 1):
        for si in range(segs):
            sj = (si + 1) % segs
            bm.faces.new((
                ring_verts[ri][si],
                ring_verts[ri + 1][si],
                ring_verts[ri + 1][sj],
                ring_verts[ri][sj],
            ))

    # Skirt down into base so no gap shows from below
    bottom_ring = []
    for v in ring_verts[-1]:
        bottom_ring.append(bm.verts.new((v.co.x, v.co.y, GROUND_Z - 0.004)))
    for si in range(segs):
        sj = (si + 1) % segs
        bm.faces.new((ring_verts[-1][si], bottom_ring[si], bottom_ring[sj], ring_verts[-1][sj]))

    _create_mesh_obj("Diorama_SnowGround", bm, mats["snow"], col, smooth=True, uv_scale=18.0)

    # Cobblestone Marienplatz plaza inset in the foreground/center
    bm_plaza = bmesh.new()
    bmesh.ops.create_cone(
        bm_plaza,
        cap_ends=True,
        cap_tris=False,
        segments=36,
        radius1=0.036,
        radius2=0.035,
        depth=0.0016,
        matrix=Matrix.Translation((0.0, -0.010, GROUND_Z + 0.0011)) @ Matrix.Diagonal((1.15, 0.88, 1.0, 1.0)),
    )
    _create_mesh_obj("Diorama_CobblestonePlaza", bm_plaza, mats["cobblestone"], col, smooth=False, uv_scale=28.0)


# ---------------------------------------------------------------------------
# 3. Frauenkirche (Munich Cathedral with Terracotta Hipped Roof & Twin Onion Domes)
# ---------------------------------------------------------------------------

def build_frauenkirche(mats: dict, col: bpy.types.Collection):
    """Build Munich's iconic Frauenkirche matching the Munich skyline reference:
    massive steep terracotta-red hipped nave roof (snow-dusted along ridge/eaves),
    tall vertical arched Gothic lancet windows & buttresses, plus twin brick towers
    with small clock faces beneath vivid emerald-green copper onion domes."""
    root_x, root_y, root_z = -0.022, 0.020, GROUND_Z + 0.001
    rot_z = math.radians(-16.0)
    xform = Matrix.Translation((root_x, root_y, root_z)) @ Matrix.Rotation(rot_z, 4, "Z")

    bm_brick = bmesh.new()
    bm_arch = bmesh.new()
    bm_roof = bmesh.new()
    bm_snow = bmesh.new()
    bm_win = bmesh.new()
    bm_clock = bmesh.new()
    bm_gold = bmesh.new()

    # Main brick nave (longitudinal along Y, width along X)
    nave_w, nave_l, nave_h = 0.0185, 0.031, 0.026
    _add_box_to_bm(bm_brick, (0.0, 0.003, nave_h * 0.5), (nave_w, nave_l, nave_h))

    # Tall vertical buttresses & recessed Gothic lancet windows along nave sides
    for sx in (-nave_w * 0.52, nave_w * 0.52):
        for by in (-0.009, -0.002, 0.005, 0.012, 0.018):
            _add_box_to_bm(bm_brick, (sx, by, nave_h * 0.48), (0.0018, 0.0018, nave_h * 0.96))
    for sx_s in (-1.0, 1.0):
        for by in (-0.0055, 0.0015, 0.0085, 0.015):
            # Dark recessed tall arched lancet bay
            _add_box_to_bm(bm_arch, (sx_s * (nave_w * 0.502), by, nave_h * 0.50), (0.0007, 0.0032, 0.0165))
            # Warm glowing stained-glass lancet inside recess
            _add_box_to_bm(bm_win, (sx_s * (nave_w * 0.507), by, nave_h * 0.48), (0.0006, 0.0020, 0.0135))

    # Massive steep terracotta-red hipped nave roof (iconic Munich skyline feature!)
    roof_h = 0.0165
    _add_hipped_roof_to_bm(bm_roof, (0.0, 0.003, nave_h), nave_w + 0.0018, nave_l + 0.0014, roof_h, hip_inset=0.0055)
    # Snow-dusted ridge cap & soft eave snow strips (leaving rich terracotta tiles clearly visible!)
    _add_box_to_bm(bm_snow, (0.0, 0.003, nave_h + roof_h + 0.0003), (0.0024, nave_l - 0.009, 0.0014))
    for sx_s in (-1.0, 1.0):
        _add_box_to_bm(bm_snow, (sx_s * (nave_w * 0.5 + 0.0006), 0.003, nave_h + 0.0006), (0.0022, nave_l + 0.001, 0.0014))

    # Twin Bell Towers at front (-Y) end of nave
    tower_h = 0.056
    tower_w = 0.0082
    tower_y = -0.0125
    tower_xs = (-0.0062, 0.0062)

    for tx in tower_xs:
        # Lower square brick/plaster shaft with horizontal stringcourse bands
        _add_box_to_bm(bm_brick, (tx, tower_y, tower_h * 0.5), (tower_w, tower_w, tower_h))
        for band_z in (0.018, 0.032, 0.044, tower_h - 0.004):
            _add_box_to_bm(bm_brick, (tx, tower_y, band_z), (tower_w + 0.0010, tower_w + 0.0010, 0.0012))

        # Octagonal upper belfry drum
        _add_cylinder_to_bm(bm_brick, (tx, tower_y, tower_h + 0.0035), tower_w * 0.50, tower_w * 0.48, 0.007, segments=8)

        # Dark recessed arched belfry openings & warm lancet glow
        for wy_s in (-1.0, 1.0):
            wy = tower_y + wy_s * (tower_w * 0.506)
            _add_box_to_bm(bm_arch, (tx, wy, tower_h - 0.0085), (0.0034, 0.0006, 0.0065))
            _add_box_to_bm(bm_win, (tx, wy + wy_s * 0.0002, tower_h - 0.0085), (0.0020, 0.0005, 0.0048))
            _add_box_to_bm(bm_win, (tx, wy, tower_h * 0.42), (0.0018, 0.0006, 0.0055))

        # Small iconic clock faces on front & sides beneath the onion domes!
        for c_ang in (0.0, math.pi * 0.5, math.pi * 1.5):
            cx = tx + math.sin(c_ang) * (tower_w * 0.515)
            cy = tower_y - math.cos(c_ang) * (tower_w * 0.515)
            _add_clock_dial_to_bm(bm_clock, bm_gold, (cx, cy, tower_h - 0.0165), 0.00185, c_ang)

        # Golden finial cross atop each onion dome
        cross_z = tower_h + 0.007 + 0.0155
        _add_box_to_bm(bm_gold, (tx, tower_y, cross_z), (0.00055, 0.00055, 0.0040))
        _add_box_to_bm(bm_gold, (tx, tower_y, cross_z + 0.0008), (0.0022, 0.00055, 0.00055))

    # Transform all Frauenkirche parts into world placement
    for bm in (bm_brick, bm_arch, bm_roof, bm_snow, bm_win, bm_clock, bm_gold):
        bmesh.ops.transform(bm, matrix=xform, verts=bm.verts)

    _create_mesh_obj("Frauenkirche_Brick", bm_brick, mats["brick"], col, smooth=False, uv_scale=35.0)
    _create_mesh_obj("Frauenkirche_Arches", bm_arch, mats["gothic_arch_dark"], col, smooth=False)
    _create_mesh_obj("Frauenkirche_TerracottaRoof", bm_roof, mats["terracotta_roof"], col, smooth=False, uv_scale=38.0)
    _create_mesh_obj("Frauenkirche_RoofSnow", bm_snow, mats["snow"], col, smooth=False, uv_scale=25.0)
    _create_mesh_obj("Frauenkirche_Windows", bm_win, mats["window_glow"], col, smooth=False)
    _create_mesh_obj("Frauenkirche_Crosses", bm_gold, mats["gold_bright"], col, smooth=False)

    bmesh.ops.recalc_face_normals(bm_clock, faces=bm_clock.faces)
    fk_clock_mesh = bpy.data.meshes.new("Frauenkirche_ClockFaces")
    bm_clock.to_mesh(fk_clock_mesh)
    bm_clock.free()
    fk_clock_obj = bpy.data.objects.new("Frauenkirche_ClockFaces", fk_clock_mesh)
    fk_clock_obj.data.materials.append(mats["clock_face"])
    col.objects.link(fk_clock_obj)

    # Iconic Vivid Emerald-Green Copper-Patina Onion Domes (Zwiebeltürme) + Subtle Snow Caps
    onion_profile = [
        (0.0041, 0.0000),
        (0.0049, 0.0018),
        (0.0054, 0.0044),
        (0.0051, 0.0070),
        (0.0041, 0.0094),
        (0.0026, 0.0114),
        (0.0013, 0.0132),
        (0.0005, 0.0146),
        (0.0000, 0.0155),
    ]
    snow_cap_profile = [
        (0.0038, 0.0098),
        (0.0027, 0.0116),
        (0.0014, 0.0134),
        (0.0000, 0.0156),
    ]
    for idx, tx in enumerate(tower_xs):
        local_pos = Vector((tx, tower_y, tower_h + 0.0066))
        world_pos = xform @ local_pos
        _make_lathe_mesh(
            f"Frauenkirche_OnionDome_{idx+1}",
            onion_profile,
            24,
            mats["copper_patina"],
            col,
            smooth=True,
            cap_bottom=True,
            cap_top=False,
            uv_scale=40.0,
            location=world_pos,
        )
        _make_lathe_mesh(
            f"Frauenkirche_DomeSnowCap_{idx+1}",
            snow_cap_profile,
            24,
            mats["snow"],
            col,
            smooth=True,
            cap_bottom=False,
            cap_top=False,
            uv_scale=30.0,
            location=world_pos + Vector((0.0, 0.0, 0.0002)),
        )


# ---------------------------------------------------------------------------
# 4. Neues Rathaus (Neo-Gothic Limestone Palace & Glockenspiel Clock Tower)
# ---------------------------------------------------------------------------

def build_neues_rathaus(mats: dict, col: bpy.types.Collection):
    """Build Munich's Neues Rathaus with dramatic Neo-Gothic stepped gables,
    sharp pinnacles/turrets, steep dark slate roofs, glowing window arcades,
    and tall ornate central Glockenspiel tower & lacy spire."""
    root_x, root_y, root_z = 0.020, 0.018, GROUND_Z + 0.001
    rot_z = math.radians(14.0)
    xform = Matrix.Translation((root_x, root_y, root_z)) @ Matrix.Rotation(rot_z, 4, "Z")

    bm_stone = bmesh.new()
    bm_arch = bmesh.new()
    bm_slate = bmesh.new()
    bm_snow = bmesh.new()
    bm_copper = bmesh.new()
    bm_win = bmesh.new()
    bm_clock = bmesh.new()
    bm_gold = bmesh.new()

    # Main Neo-Gothic facade wings
    fw, fd, fh = 0.046, 0.0145, 0.028
    _add_box_to_bm(bm_stone, (0.0, 0.0, fh * 0.5), (fw, fd, fh))

    # Dark recessed Neo-Gothic ground-floor arcade arches & pointed window reveals
    for ax in (-0.019, -0.014, -0.009, 0.009, 0.014, 0.019):
        _add_box_to_bm(bm_arch, (ax, -fd * 0.502, 0.0038), (0.0032, 0.0008, 0.0068))
        _add_gable_roof_to_bm(bm_arch, (ax, -fd * 0.502, 0.0072), 0.0032, 0.0008, 0.0020)
    for wx in (-0.0185, -0.0115, 0.0115, 0.0185):
        for wz in (0.0135, 0.0215):
            _add_box_to_bm(bm_arch, (wx, -fd * 0.503, wz), (0.0038, 0.0007, 0.0054))
            _add_gable_roof_to_bm(bm_arch, (wx, -fd * 0.503, wz + 0.0027), 0.0038, 0.0007, 0.0016)
    # Central recessed Gothic tower portal arch
    tw = 0.0108
    tower_h = 0.062
    _add_box_to_bm(bm_arch, (0.0, -0.001 - tw * 0.505, 0.0052), (0.0048, 0.0009, 0.0090))
    _add_gable_roof_to_bm(bm_arch, (0.0, -0.001 - tw * 0.505, 0.0097), 0.0048, 0.0009, 0.0028)

    # Projecting stepped Neo-Gothic side gables & sharp corner pinnacles/turrets
    for gx in (-0.0175, 0.0175):
        _add_box_to_bm(bm_stone, (gx, -fd * 0.52, fh * 0.55), (0.0082, 0.0024, fh * 1.10))
        _add_gable_roof_to_bm(bm_stone, (gx, -fd * 0.52, fh * 1.10), 0.0082, 0.0024, 0.0078)
        # Sharp Neo-Gothic gable pinnacle finial
        _add_cylinder_to_bm(bm_stone, (gx, -fd * 0.52, fh * 1.10 + 0.0095), 0.0009, 0.00015, 0.0055, segments=6)
        _add_gable_roof_to_bm(bm_snow, (gx, -fd * 0.52, fh * 1.10 + 0.0007), 0.0085, 0.0026, 0.0076)

    # Corner Neo-Gothic turrets at the far left & right ends of the palace
    for tx_end in (-fw * 0.50, fw * 0.50):
        _add_cylinder_to_bm(bm_stone, (tx_end, -fd * 0.48, fh * 0.58), 0.0024, 0.0022, fh * 1.16, segments=8)
        _add_cylinder_to_bm(bm_slate, (tx_end, -fd * 0.48, fh * 1.16 + 0.0055), 0.0026, 0.0002, 0.0115, segments=8)
        _add_cylinder_to_bm(bm_gold, (tx_end, -fd * 0.48, fh * 1.16 + 0.0118), 0.0005, 0.0001, 0.0022, segments=6)

    # Vertical Neo-Gothic pilasters & roof pinnacles along the facade
    for px in (-0.022, -0.014, -0.0075, 0.0075, 0.014, 0.022):
        _add_box_to_bm(bm_stone, (px, -fd * 0.51, fh * 0.5), (0.0012, 0.0015, fh + 0.002))
        _add_cylinder_to_bm(bm_stone, (px, -fd * 0.51, fh + 0.0042), 0.00075, 0.00012, 0.0062, segments=6)

    # Steep dark slate-grey roof along main facade (ridge along X -> rot_z = pi/2)
    _add_gable_roof_to_bm(bm_slate, (0.0, 0.0, fh), fd + 0.0016, fw + 0.0012, 0.0125, rot_z=math.pi * 0.5)
    # Snow-dusted roof ridge & eaves (keeps the dramatic dark slate-grey roof visible!)
    _add_box_to_bm(bm_snow, (0.0, 0.0, fh + 0.0127), (fw - 0.002, 0.0022, 0.0012))
    for sy_s in (-1.0, 1.0):
        _add_box_to_bm(bm_snow, (0.0, sy_s * (fd * 0.5 + 0.0005), fh + 0.0006), (fw + 0.001, 0.0020, 0.0012))

    # Warm glowing Neo-Gothic windows (3 stories across facade + back)
    for wx in (-0.0185, -0.0115, 0.0115, 0.0185):
        for wz in (0.0065, 0.0135, 0.0215):
            _add_box_to_bm(bm_win, (wx, -fd * 0.506, wz), (0.0026, 0.0007, 0.0042))
        for wz in (0.009, 0.019):
            _add_box_to_bm(bm_win, (wx, fd * 0.506, wz), (0.0026, 0.0007, 0.0042))

    # Central Rathausturm (Glockenspiel Tower)
    _add_box_to_bm(bm_stone, (0.0, -0.001, tower_h * 0.5), (tw, tw, tower_h))
    # Horizontal Gothic gallery cornices on the tower
    for bz in (0.028, 0.044, 0.055, tower_h):
        _add_box_to_bm(bm_stone, (0.0, -0.001, bz), (tw + 0.0018, tw + 0.0018, 0.0014))

    # Cantilevered Glockenspiel bay / balcony facing Marienplatz (-Y)
    _add_box_to_bm(bm_stone, (0.0, -tw * 0.62, 0.034), (0.0078, 0.0042, 0.012))
    _add_box_to_bm(bm_win, (0.0, -tw * 0.84, 0.034), (0.0052, 0.0009, 0.0080))
    _add_gable_roof_to_bm(bm_stone, (0.0, -tw * 0.62, 0.040), 0.0084, 0.0048, 0.0050)
    _add_gable_roof_to_bm(bm_snow, (0.0, -tw * 0.62, 0.0406), 0.0086, 0.0050, 0.0050)

    # Illuminated circular golden-rimmed clock faces on all 4 sides of tower
    clock_z = 0.050
    for c_ang in (0.0, math.pi * 0.5, math.pi, math.pi * 1.5):
        cx = math.sin(c_ang) * (tw * 0.515)
        cy = -0.001 - math.cos(c_ang) * (tw * 0.515)
        _add_clock_dial_to_bm(bm_clock, bm_gold, (cx, cy, clock_z), 0.0029, c_ang)

    # Ornate Neo-Gothic tower crown: 4 tall corner pinnacles + octagonal lantern stage
    for sx in (-tw * 0.52, tw * 0.52):
        for sy in (-tw * 0.52, tw * 0.52):
            _add_cylinder_to_bm(bm_stone, (sx, -0.001 + sy, tower_h + 0.0065), 0.0014, 0.0002, 0.012, segments=6)

    # Octagonal limestone upper belfry lantern with glowing lancet slits
    _add_cylinder_to_bm(bm_stone, (0.0, -0.001, tower_h + 0.006), 0.0044, 0.0038, 0.011, segments=8)
    for lang in (0.0, math.pi * 0.5, math.pi, math.pi * 1.5):
        lx = math.sin(lang) * 0.0041
        ly = -0.001 - math.cos(lang) * 0.0041
        _add_box_to_bm(bm_win, (lx, ly, tower_h + 0.006), (0.0012, 0.0012, 0.0055))

    # Tall slender lacy Neo-Gothic spire + golden Münchner Kindl finial (strictly using tower_h!)
    _add_cylinder_to_bm(bm_stone, (0.0, -0.001, tower_h + 0.019), 0.0036, 0.0005, 0.017, segments=8)
    _add_cylinder_to_bm(bm_copper, (0.0, -0.001, tower_h + 0.025), 0.0014, 0.0003, 0.008, segments=8)
    _add_cylinder_to_bm(bm_gold, (0.0, -0.001, tower_h + 0.0305), 0.0008, 0.0002, 0.0035, segments=8)

    for bm in (bm_stone, bm_arch, bm_slate, bm_snow, bm_copper, bm_win, bm_clock, bm_gold):
        bmesh.ops.transform(bm, matrix=xform, verts=bm.verts)

    _create_mesh_obj("Rathaus_Limestone", bm_stone, mats["limestone"], col, smooth=False, uv_scale=30.0)
    _create_mesh_obj("Rathaus_GothicArches", bm_arch, mats["gothic_arch_dark"], col, smooth=False)
    _create_mesh_obj("Rathaus_SlateRoof", bm_slate, mats["slate_roof"], col, smooth=False)
    _create_mesh_obj("Rathaus_RoofSnow", bm_snow, mats["snow"], col, smooth=False, uv_scale=25.0)
    _create_mesh_obj("Rathaus_CopperSpire", bm_copper, mats["copper_patina"], col, smooth=False, uv_scale=30.0)
    _create_mesh_obj("Rathaus_Windows", bm_win, mats["window_glow"], col, smooth=False)

    bmesh.ops.recalc_face_normals(bm_clock, faces=bm_clock.faces)
    clock_mesh = bpy.data.meshes.new("Rathaus_ClockFaces")
    bm_clock.to_mesh(clock_mesh)
    bm_clock.free()
    clock_obj = bpy.data.objects.new("Rathaus_ClockFaces", clock_mesh)
    clock_obj.data.materials.append(mats["clock_face"])
    col.objects.link(clock_obj)

    _create_mesh_obj("Rathaus_GoldDetails", bm_gold, mats["gold_bright"], col, smooth=False)


# ---------------------------------------------------------------------------
# 4b. St. Peter ("Alter Peter", Iconic Front-Left Munich Landmark!)
# ---------------------------------------------------------------------------

def build_alter_peter(mats: dict, col: bpy.types.Collection):
    """Build Munich's beloved St. Peter ('Alter Peter') in the front-left foreground
    matching the reference panorama: warm cream/ochre square tower, observation gallery,
    vivid green copper-patina clock hood with large golden-rimmed clock faces on all 4 sides,
    open arched copper lantern belfry, bulbous copper cupola, and slender needle spire
    with golden orb & cross!"""
    root_x, root_y, root_z = -0.035, -0.017, GROUND_Z + 0.001
    rot_z = math.radians(-22.0)
    xform = Matrix.Translation((root_x, root_y, root_z)) @ Matrix.Rotation(rot_z, 4, "Z")

    bm_cream = bmesh.new()
    bm_ochre = bmesh.new()
    bm_iron = bmesh.new()
    bm_copper = bmesh.new()
    bm_clock = bmesh.new()
    bm_gold = bmesh.new()
    bm_win = bmesh.new()
    bm_arch = bmesh.new()

    tw = 0.0108
    shaft_h = 0.036

    # Warm cream/ochre plastered square tower shaft with architectural moldings
    _add_box_to_bm(bm_cream, (0.0, 0.0, shaft_h * 0.5), (tw, tw, shaft_h))
    # Subtle recessed arched windows on shaft
    for w_ang in (0.0, math.pi * 0.5, math.pi, math.pi * 1.5):
        wx = math.sin(w_ang) * (tw * 0.505)
        wy = -math.cos(w_ang) * (tw * 0.505)
        for wz in (0.012, 0.023):
            _add_box_to_bm(bm_win, (wx, wy, wz), (0.0018, 0.0007, 0.0038), rot_z=w_ang)
    # Warm ochre cornice bands & corner quoins near top of shaft
    for bz in (0.017, 0.028, shaft_h - 0.0015):
        _add_box_to_bm(bm_ochre, (0.0, 0.0, bz), (tw + 0.0014, tw + 0.0014, 0.0014))

    # Wrought-iron observation gallery balustrade encircling the top of the square tower
    gal_z = shaft_h + 0.0012
    gal_w = tw + 0.0022
    for sy in (-gal_w * 0.5, gal_w * 0.5):
        _add_box_to_bm(bm_iron, (0.0, sy, gal_z), (gal_w, 0.00045, 0.0018))
    for sx in (-gal_w * 0.5, gal_w * 0.5):
        _add_box_to_bm(bm_iron, (sx, 0.0, gal_z), (0.00045, gal_w, 0.0018))

    # Vivid green copper-patina sloped clock hood (tapered square pyramid frustum)
    hood_h = 0.0105
    hood_z = shaft_h + 0.0004
    _add_cylinder_to_bm(bm_copper, (0.0, 0.0, hood_z + hood_h * 0.5), tw * 0.72, tw * 0.42, hood_h, segments=4, rot=(0.0, 0.0, math.pi * 0.25))

    # Large iconic golden-rimmed clock faces on all 4 sides of the copper hood!
    clock_z = hood_z + hood_h * 0.45
    for c_ang in (0.0, math.pi * 0.5, math.pi, math.pi * 1.5):
        cx = math.sin(c_ang) * (tw * 0.44)
        cy = -math.cos(c_ang) * (tw * 0.44)
        _add_clock_dial_to_bm(bm_clock, bm_gold, (cx, cy, clock_z), 0.0033, c_ang)

    # Open arched green copper-patina lantern belfry (8 slender pillars + dark interior)
    lantern_z = hood_z + hood_h
    lantern_h = 0.0095
    lantern_r = 0.0033
    # Dark interior core recessed inside the open lantern arches
    _add_cylinder_to_bm(bm_arch, (0.0, 0.0, lantern_z + lantern_h * 0.5), lantern_r * 0.58, lantern_r * 0.58, lantern_h * 0.92, segments=8)
    # 8 copper lantern pillars around perimeter
    for pi in range(8):
        pang = (2.0 * math.pi * pi) / 8.0
        px = lantern_r * math.cos(pang)
        py = lantern_r * math.sin(pang)
        _add_cylinder_to_bm(bm_copper, (px, py, lantern_z + lantern_h * 0.5), 0.00055, 0.00050, lantern_h, segments=6)
    # Top cornice ring of lantern
    _add_cylinder_to_bm(bm_copper, (0.0, 0.0, lantern_z + lantern_h), lantern_r * 1.18, lantern_r * 1.15, 0.0012, segments=12)

    # Tall slender green copper-patina needle spire above the cupola (cupola added as lathe below!)
    cupola_z = lantern_z + lantern_h + 0.0004
    cupola_h = 0.0095
    spire_z = cupola_z + cupola_h - 0.001
    spire_h = 0.0205
    _add_cylinder_to_bm(bm_copper, (0.0, 0.0, spire_z + spire_h * 0.5), 0.0021, 0.00035, spire_h, segments=10)

    # Golden finial sphere + ornate golden cross at the tip of Alter Peter!
    orb_z = spire_z + spire_h + 0.0006
    bmesh.ops.create_icosphere(bm_gold, subdivisions=2, radius=0.00105, matrix=Matrix.Translation((0.0, 0.0, orb_z)))
    _add_box_to_bm(bm_gold, (0.0, 0.0, orb_z + 0.0028), (0.00045, 0.00045, 0.0044))
    _add_box_to_bm(bm_gold, (0.0, 0.0, orb_z + 0.0036), (0.0022, 0.00045, 0.00045))
    _add_box_to_bm(bm_gold, (0.0, 0.0, orb_z + 0.0024), (0.0015, 0.00045, 0.00045))

    for bm in (bm_cream, bm_ochre, bm_iron, bm_copper, bm_clock, bm_gold, bm_win, bm_arch):
        bmesh.ops.transform(bm, matrix=xform, verts=bm.verts)

    _create_mesh_obj("AlterPeter_TowerCream", bm_cream, mats["plaster_cream"], col, smooth=False, uv_scale=32.0)
    _create_mesh_obj("AlterPeter_TrimOchre", bm_ochre, mats["plaster_ochre"], col, smooth=False, uv_scale=32.0)
    _create_mesh_obj("AlterPeter_Balustrade", bm_iron, mats["iron"], col, smooth=False)
    _create_mesh_obj("AlterPeter_CopperSpire", bm_copper, mats["copper_patina"], col, smooth=False, uv_scale=35.0)
    _create_mesh_obj("AlterPeter_Windows", bm_win, mats["window_glow"], col, smooth=False)
    _create_mesh_obj("AlterPeter_LanternRecess", bm_arch, mats["gothic_arch_dark"], col, smooth=False)
    _create_mesh_obj("AlterPeter_GoldCross", bm_gold, mats["gold_bright"], col, smooth=True)

    bmesh.ops.recalc_face_normals(bm_clock, faces=bm_clock.faces)
    ap_clock_mesh = bpy.data.meshes.new("AlterPeter_ClockFaces")
    bm_clock.to_mesh(ap_clock_mesh)
    bm_clock.free()
    ap_clock_obj = bpy.data.objects.new("AlterPeter_ClockFaces", ap_clock_mesh)
    ap_clock_obj.data.materials.append(mats["clock_face"])
    col.objects.link(ap_clock_obj)

    # Bulbous emerald-green copper cupola (lathed profile between lantern and needle spire)
    cupola_profile = [
        (0.0036, 0.0000),
        (0.0044, 0.0018),
        (0.0046, 0.0038),
        (0.0039, 0.0058),
        (0.0028, 0.0076),
        (0.0021, 0.0095),
    ]
    cupola_world = xform @ Vector((0.0, 0.0, cupola_z))
    _make_lathe_mesh(
        "AlterPeter_CopperCupola",
        cupola_profile,
        20,
        mats["copper_patina"],
        col,
        smooth=True,
        cap_bottom=True,
        cap_top=True,
        uv_scale=40.0,
        location=cupola_world,
    )


# ---------------------------------------------------------------------------
# 4c. Munich Altstadt Townhouses (Curving Historic Bavarian City Block)
# ---------------------------------------------------------------------------

def build_altstadt_townhouses(mats: dict, col: bpy.types.Collection):
    """Build 6 charming miniature historic Bavarian Altstadt townhouses curving around
    the back and sides of Marienplatz (warm ochre, cream, dusty terracotta-rose facades,
    pitched snow-dusted terracotta-red tile roofs, warm glowing windows)."""
    # (x, y, rot_deg, width, depth, height, roof_h, plaster_key)
    houses = [
        (-0.043,  0.004, -76.0, 0.0145, 0.0105, 0.0185, 0.0085, "plaster_ochre"),
        (-0.036,  0.034, -36.0, 0.0140, 0.0100, 0.0175, 0.0080, "plaster_cream"),
        (-0.004,  0.038,   2.0, 0.0155, 0.0105, 0.0205, 0.0092, "plaster_rose"),
        ( 0.031,  0.036,  32.0, 0.0140, 0.0100, 0.0180, 0.0082, "plaster_cream"),
        ( 0.044,  0.010,  78.0, 0.0145, 0.0105, 0.0190, 0.0088, "plaster_ochre"),
        ( 0.041, -0.016, 114.0, 0.0135, 0.0098, 0.0165, 0.0078, "plaster_rose"),
    ]

    bm_by_plaster = {
        "plaster_ochre": bmesh.new(),
        "plaster_cream": bmesh.new(),
        "plaster_rose": bmesh.new(),
    }
    bm_roof = bmesh.new()
    bm_snow = bmesh.new()
    bm_win = bmesh.new()

    for hx, hy, hrot_deg, hw, hd, hh, hrh, pkey in houses:
        m = Matrix.Translation((hx, hy, GROUND_Z + 0.0012)) @ Matrix.Rotation(math.radians(hrot_deg), 4, "Z")

        bm_tmp = bmesh.new()
        _add_box_to_bm(bm_tmp, (0.0, 0.0, hh * 0.5), (hw, hd, hh))
        # Subtle cornice trim
        _add_box_to_bm(bm_tmp, (0.0, 0.0, hh - 0.0008), (hw + 0.0008, hd + 0.0008, 0.0012))
        bmesh.ops.transform(bm_tmp, matrix=m, verts=bm_tmp.verts)
        target_bm = bm_by_plaster[pkey]
        vmap = {v: target_bm.verts.new(v.co) for v in bm_tmp.verts}
        for f in bm_tmp.faces:
            target_bm.faces.new([vmap[v] for v in f.verts])
        bm_tmp.free()

        # Pitched terracotta-red tile roof (ridge along X -> rot_z = pi/2)
        bm_r = bmesh.new()
        _add_gable_roof_to_bm(bm_r, (0.0, 0.0, hh), hd + 0.0014, hw + 0.0010, hrh, rot_z=math.pi * 0.5)
        bmesh.ops.transform(bm_r, matrix=m, verts=bm_r.verts)
        vmap = {v: bm_roof.verts.new(v.co) for v in bm_r.verts}
        for f in bm_r.faces:
            bm_roof.faces.new([vmap[v] for v in f.verts])
        bm_r.free()

        # Snow dusting along roof ridge & eaves (keeps terracotta tiles visible!)
        bm_s = bmesh.new()
        _add_box_to_bm(bm_s, (0.0, 0.0, hh + hrh + 0.0002), (hw + 0.0006, 0.0020, 0.0012))
        for sy_s in (-1.0, 1.0):
            _add_box_to_bm(bm_s, (0.0, sy_s * (hd * 0.5 + 0.0004), hh + 0.0005), (hw + 0.0008, 0.0018, 0.0011))
        bmesh.ops.transform(bm_s, matrix=m, verts=bm_s.verts)
        vmap = {v: bm_snow.verts.new(v.co) for v in bm_s.verts}
        for f in bm_s.faces:
            bm_snow.faces.new([vmap[v] for v in f.verts])
        bm_s.free()

        # Warm glowing windows on front (-Y) and back (+Y)
        bm_w = bmesh.new()
        for wx in (-hw * 0.28, 0.0, hw * 0.28):
            for wz in (hh * 0.34, hh * 0.70):
                _add_box_to_bm(bm_w, (wx, -hd * 0.506, wz), (0.0020, 0.0006, 0.0030))
                _add_box_to_bm(bm_w, (wx,  hd * 0.506, wz), (0.0018, 0.0006, 0.0028))
        bmesh.ops.transform(bm_w, matrix=m, verts=bm_w.verts)
        vmap = {v: bm_win.verts.new(v.co) for v in bm_w.verts}
        for f in bm_w.faces:
            bm_win.faces.new([vmap[v] for v in f.verts])
        bm_w.free()

    _create_mesh_obj("Altstadt_HousesOchre", bm_by_plaster["plaster_ochre"], mats["plaster_ochre"], col, smooth=False, uv_scale=30.0)
    _create_mesh_obj("Altstadt_HousesCream", bm_by_plaster["plaster_cream"], mats["plaster_cream"], col, smooth=False, uv_scale=30.0)
    _create_mesh_obj("Altstadt_HousesRose", bm_by_plaster["plaster_rose"], mats["plaster_rose"], col, smooth=False, uv_scale=30.0)
    _create_mesh_obj("Altstadt_TerracottaRoofs", bm_roof, mats["terracotta_roof"], col, smooth=False, uv_scale=42.0)
    _create_mesh_obj("Altstadt_RoofSnow", bm_snow, mats["snow"], col, smooth=False, uv_scale=25.0)
    _create_mesh_obj("Altstadt_Windows", bm_win, mats["window_glow"], col, smooth=False)


# ---------------------------------------------------------------------------
# 5. Mariensäule (Golden Marian Column in Center of Marienplatz)
# ---------------------------------------------------------------------------

def build_mariensaeule(mats: dict, col: bpy.types.Collection):
    cx, cy, cz = 0.003, -0.012, GROUND_Z + 0.0018

    # Stepped marble pedestal + fluted column
    bm_marble = bmesh.new()
    _add_box_to_bm(bm_marble, (cx, cy, cz + 0.0015), (0.0110, 0.0110, 0.0030))
    _add_box_to_bm(bm_marble, (cx, cy, cz + 0.0055), (0.0076, 0.0076, 0.0055))
    _add_box_to_bm(bm_marble, (cx, cy, cz + 0.0090), (0.0084, 0.0084, 0.0016))
    # Slender column shaft
    _add_cylinder_to_bm(bm_marble, (cx, cy, cz + 0.0220), 0.0019, 0.0016, 0.025, segments=16)
    _create_mesh_obj("Mariensaeule_Column", bm_marble, mats["marble"], col, smooth=True)

    # Golden Corinthian capital + Virgin Mary statue + 4 bronze corner putti
    bm_gold = bmesh.new()
    # Capital
    _add_cylinder_to_bm(bm_gold, (cx, cy, cz + 0.0352), 0.0018, 0.0030, 0.0024, segments=12)
    # Sculpted silhouette of golden Patronin Bayerns statue
    _add_cylinder_to_bm(bm_gold, (cx, cy, cz + 0.0392), 0.0018, 0.0011, 0.0058, segments=12)
    bmesh.ops.create_icosphere(
        bm_gold,
        subdivisions=2,
        radius=0.0012,
        matrix=Matrix.Translation((cx, cy, cz + 0.0430)),
    )
    # Subtle halo ring above statue
    _add_cylinder_to_bm(bm_gold, (cx, cy, cz + 0.0445), 0.0016, 0.0016, 0.0004, segments=12)
    # 4 corner pedestal figures
    for sx in (-0.0040, 0.0040):
        for sy in (-0.0040, 0.0040):
            _add_cylinder_to_bm(bm_gold, (cx + sx, cy + sy, cz + 0.0045), 0.0009, 0.0006, 0.0034, segments=8)
    _create_mesh_obj("Mariensaeule_GoldStatue", bm_gold, mats["gold_bright"], col, smooth=True)


# ---------------------------------------------------------------------------
# 6. Marienplatz Christmas Tree (Snow-Dusted Spruce with Glowing Ornaments)
# ---------------------------------------------------------------------------

def build_christmas_tree(mats: dict, col: bpy.types.Collection):
    tx, ty, tz = -0.014, -0.023, GROUND_Z + 0.0015
    rng = random.Random(42)

    bm_trunk = bmesh.new()
    _add_cylinder_to_bm(bm_trunk, (tx, ty, tz + 0.004), 0.0020, 0.0014, 0.008, segments=10)
    _create_mesh_obj("ChristmasTree_Trunk", bm_trunk, mats["timber"], col, smooth=True)

    bm_pine = bmesh.new()
    bm_snow = bmesh.new()
    bm_lights = bmesh.new()
    bm_red = bmesh.new()
    bm_gold_orb = bmesh.new()

    tiers = [
        (0.007, 0.0122, 0.0095),
        (0.013, 0.0106, 0.0092),
        (0.019, 0.0090, 0.0086),
        (0.024, 0.0074, 0.0080),
        (0.029, 0.0058, 0.0074),
        (0.034, 0.0042, 0.0066),
        (0.038, 0.0028, 0.0058),
    ]
    for idx, (z_off, rad, h) in enumerate(tiers):
        _add_cylinder_to_bm(bm_pine, (tx, ty, tz + z_off + h * 0.5), rad, rad * 0.14, h, segments=14)
        # Snow dusting cap on each branch tier
        _add_cylinder_to_bm(bm_snow, (tx, ty, tz + z_off + h * 0.62), rad * 0.94, rad * 0.16, h * 0.36, segments=14)

        # Warm glowing fairy lights + ruby red & metallic gold baubles around tier rim
        count = max(5, 12 - idx)
        for i in range(count):
            ang = (2.0 * math.pi * i) / count + idx * 0.55
            r_orb = rad * 0.88
            ox = tx + r_orb * math.cos(ang)
            oy = ty + r_orb * math.sin(ang)
            oz = tz + z_off + 0.0015 + rng.uniform(-0.0007, 0.0011)
            if i % 3 == 0:
                bmesh.ops.create_icosphere(bm_red, subdivisions=1, radius=0.00105, matrix=Matrix.Translation((ox, oy, oz)))
            elif i % 3 == 1:
                bmesh.ops.create_icosphere(bm_gold_orb, subdivisions=1, radius=0.00100, matrix=Matrix.Translation((ox, oy, oz)))
            else:
                bmesh.ops.create_icosphere(bm_lights, subdivisions=1, radius=0.00080, matrix=Matrix.Translation((ox, oy, oz)))

    # Glowing golden star on top of the Christmas tree
    star_z = tz + 0.0445
    bmesh.ops.create_icosphere(bm_lights, subdivisions=1, radius=0.0020, matrix=Matrix.Translation((tx, ty, star_z)))

    _create_mesh_obj("ChristmasTree_Foliage", bm_pine, mats["pine"], col, smooth=False)
    _create_mesh_obj("ChristmasTree_SnowDust", bm_snow, mats["snow"], col, smooth=True)
    _create_mesh_obj("ChristmasTree_FairyLights", bm_lights, mats["fairy_light"], col, smooth=True)
    _create_mesh_obj("ChristmasTree_OrnamentsRed", bm_red, mats["ornament_red"], col, smooth=True)
    _create_mesh_obj("ChristmasTree_OrnamentsGold", bm_gold_orb, mats["ornament_gold"], col, smooth=True)


# ---------------------------------------------------------------------------
# 7. Christkindlmarkt Stalls & Munich Street Lamps
# ---------------------------------------------------------------------------

def build_christkindlmarkt(mats: dict, col: bpy.types.Collection):
    stalls = [
        ( 0.022, -0.015, math.radians(145.0)),
        ( 0.029, -0.001, math.radians(102.0)),
        (-0.020, -0.002, math.radians(-78.0)),
    ]

    bm_timber = bmesh.new()
    bm_snow = bmesh.new()
    bm_awning = bmesh.new()
    bm_glow = bmesh.new()

    for sx, sy, srot in stalls:
        m = Matrix.Translation((sx, sy, GROUND_Z + 0.0015)) @ Matrix.Rotation(srot, 4, "Z")

        # Temporary local bmeshes transformed into world
        def add_local_box(target_bm, c, sz):
            mat = m @ Matrix.Translation(Vector(c)) @ Matrix.Diagonal((sz[0], sz[1], sz[2], 1.0))
            bmesh.ops.create_cube(target_bm, size=1.0, matrix=mat)

        # Stall lower counter & back/side walls
        add_local_box(bm_timber, (0.0, 0.0, 0.0032), (0.013, 0.0085, 0.0064))
        add_local_box(bm_timber, (0.0, 0.0036, 0.0072), (0.013, 0.0014, 0.0080))
        add_local_box(bm_timber, (-0.0058, 0.0, 0.0072), (0.0014, 0.0085, 0.0080))
        add_local_box(bm_timber, (0.0058, 0.0, 0.0072), (0.0014, 0.0085, 0.0080))
        # Red festive awning overhang in front
        add_local_box(bm_awning, (0.0, -0.0048, 0.0108), (0.0136, 0.0032, 0.0012))
        # Warm glowing stall interior, hanging corner lanterns & fairy-light strip under eaves
        add_local_box(bm_glow, (0.0, 0.0015, 0.0082), (0.0102, 0.0035, 0.0036))
        for lx in (-0.0052, -0.0026, 0.0, 0.0026, 0.0052):
            pos = m @ Vector((lx, -0.0052, 0.0102))
            bmesh.ops.create_icosphere(bm_glow, subdivisions=1, radius=0.00055, matrix=Matrix.Translation(pos))
        # Hanging warm glowing market lanterns at front left & right corners
        for lx in (-0.0062, 0.0062):
            pos = m @ Vector((lx, -0.0056, 0.0088))
            bmesh.ops.create_icosphere(bm_glow, subdivisions=1, radius=0.00095, matrix=Matrix.Translation(pos))

        # Snow-laden pitched gable roof
        bm_tmp = bmesh.new()
        _add_gable_roof_to_bm(bm_tmp, (0.0, 0.0, 0.0112), 0.0115, 0.0150, 0.0056, rot_z=math.pi * 0.5)
        bmesh.ops.transform(bm_tmp, matrix=m, verts=bm_tmp.verts)
        # Copy into bm_snow
        vmap = {v: bm_snow.verts.new(v.co) for v in bm_tmp.verts}
        for f in bm_tmp.faces:
            bm_snow.faces.new([vmap[v] for v in f.verts])
        bm_tmp.free()

    _create_mesh_obj("Christkindlmarkt_Timber", bm_timber, mats["timber"], col, smooth=False, uv_scale=45.0)
    _create_mesh_obj("Christkindlmarkt_Awnings", bm_awning, mats["awning_striped"], col, smooth=False, uv_scale=75.0)
    _create_mesh_obj("Christkindlmarkt_SnowRoofs", bm_snow, mats["snow"], col, smooth=False, uv_scale=25.0)
    _create_mesh_obj("Christkindlmarkt_Lights", bm_glow, mats["fairy_light"], col, smooth=True)

    # 4 Wrought-Iron Munich Street Lamps around Marienplatz
    lamps = [(-0.013, -0.025), (0.013, -0.003), (-0.014, 0.003), (0.000, -0.032)]
    bm_iron = bmesh.new()
    bm_bulbs = bmesh.new()
    for lx, ly in lamps:
        lz = GROUND_Z + 0.0018
        _add_cylinder_to_bm(bm_iron, (lx, ly, lz + 0.0075), 0.0007, 0.00045, 0.015, segments=8)
        _add_cylinder_to_bm(bm_iron, (lx, ly, lz + 0.0168), 0.0015, 0.0003, 0.0014, segments=8)
        bmesh.ops.create_icosphere(bm_bulbs, subdivisions=1, radius=0.0011, matrix=Matrix.Translation((lx, ly, lz + 0.0155)))
    _create_mesh_obj("Marienplatz_StreetLampPosts", bm_iron, mats["iron"], col, smooth=True)
    _create_mesh_obj("Marienplatz_StreetLampGlow", bm_bulbs, mats["fairy_light"], col, smooth=True)


# ---------------------------------------------------------------------------
# 7b. Family Rogers (4 Tiny Animated Winter Figures Waving Next to the Tree)
# ---------------------------------------------------------------------------

def build_family_figures(mats: dict, col: bpy.types.Collection) -> list:
    """
    Build 4 charming miniature winter figures standing together beside the
    Christmas tree on Marienplatz, facing toward the camera (-Y) and waving:
      - Dad (navy wool coat, burgundy scarf, dark beanie)
      - Mom (cranberry winter coat, cream scarf & collar trim, warm brown hair)
      - Daughter / Girl (emerald-teal parka, cream knit beanie with pom-pom)
      - Son / Boy (camel duffle coat, forest-green scarf, dark knit cap)
    Returns a list of waving-arm pivot metadata dicts for animation!
    """
    specs = [
        {
            "name": "Son",
            "pos": (-0.0042, -0.0338),
            "height": 0.0144,
            "coat": mats["family_coat_boy"],
            "scarf": mats["pine"],
            "hat": mats["family_coat_dad"],
            "pom": False,
            "long_hair": False,
            "yaw": math.radians(-10.0),
            "phase": 0.9,
            "freq": 2.35,
        },
        {
            "name": "Dad",
            "pos": (0.0005, -0.0348),
            "height": 0.0152,
            "coat": mats["family_coat_dad"],
            "scarf": mats["family_scarf_burgundy"],
            "hat": mats["family_boots"],
            "pom": False,
            "long_hair": False,
            "yaw": math.radians(-2.0),
            "phase": 0.0,
            "freq": 2.05,
        },
        {
            "name": "Mom",
            "pos": (0.0052, -0.0344),
            "height": 0.0138,
            "coat": mats["family_coat_mom"],
            "scarf": mats["family_scarf_cream"],
            "hat": None,
            "pom": False,
            "long_hair": True,
            "yaw": math.radians(6.0),
            "phase": 1.7,
            "freq": 2.25,
        },
        {
            "name": "Daughter",
            "pos": (0.0096, -0.0326),
            "height": 0.0134,
            "coat": mats["family_coat_girl"],
            "scarf": mats["family_scarf_cream"],
            "hat": mats["family_scarf_cream"],
            "pom": True,
            "long_hair": True,
            "yaw": math.radians(14.0),
            "phase": 2.5,
            "freq": 2.55,
        },
    ]

    bm_boots = bmesh.new()
    bm_skin = bmesh.new()
    bm_hair = bmesh.new()
    wave_arms = []

    for sp in specs:
        fx, fy = sp["pos"]
        h = sp["height"]
        yaw = sp["yaw"]
        z0 = GROUND_Z + 0.0018

        rot_m = Matrix.Rotation(yaw, 4, "Z")
        base_m = Matrix.Translation((fx, fy, z0)) @ rot_m

        # 1. Winter boots + lower legs
        for lx in (-0.00085, 0.00085):
            bmesh.ops.create_cone(
                bm_boots, cap_ends=True, cap_tris=False, segments=8,
                radius1=0.00072, radius2=0.00060, depth=h * 0.24,
                matrix=base_m @ Matrix.Translation((lx, 0.0, h * 0.12)),
            )

        # 2. Sculpted winter coat torso + resting left arm (per-figure coat material)
        bm_coat = bmesh.new()
        bmesh.ops.create_cone(
            bm_coat, cap_ends=True, cap_tris=False, segments=12,
            radius1=h * 0.185, radius2=h * 0.125, depth=h * 0.50,
            matrix=base_m @ Matrix.Translation((0.0, 0.0, h * 0.45)),
        )
        # Resting left arm tucked slightly by side
        arm_l_m = (
            base_m
            @ Matrix.Translation((-h * 0.155, -h * 0.015, h * 0.56))
            @ Matrix.Rotation(math.radians(14.0), 4, "Y")
        )
        bmesh.ops.create_cone(
            bm_coat, cap_ends=True, cap_tris=False, segments=8,
            radius1=h * 0.044, radius2=h * 0.036, depth=h * 0.24,
            matrix=arm_l_m,
        )
        _create_mesh_obj(f"Family_{sp['name']}_Coat", bm_coat, sp["coat"], col, smooth=True)

        # 3. Cozy winter scarf around neck + hanging front tail
        bm_scarf = bmesh.new()
        bmesh.ops.create_cone(
            bm_scarf, cap_ends=True, cap_tris=False, segments=12,
            radius1=h * 0.118, radius2=h * 0.112, depth=h * 0.075,
            matrix=base_m @ Matrix.Translation((0.0, 0.0, h * 0.715)),
        )
        scarf_tail_m = (
            base_m
            @ Matrix.Translation((0.0, -h * 0.105, h * 0.625))
            @ Matrix.Diagonal((h * 0.065, h * 0.032, h * 0.16, 1.0))
        )
        bmesh.ops.create_cube(bm_scarf, size=1.0, matrix=scarf_tail_m)
        _create_mesh_obj(f"Family_{sp['name']}_Scarf", bm_scarf, sp["scarf"], col, smooth=True)

        # 4. Head (warm skin) + hair / knit beanie
        head_z = h * 0.845
        head_r = h * 0.112
        bmesh.ops.create_icosphere(
            bm_skin, subdivisions=2, radius=head_r,
            matrix=base_m @ Matrix.Translation((0.0, 0.0, head_z)),
        )
        # Hair cap / long hair in back
        bmesh.ops.create_icosphere(
            bm_hair, subdivisions=2, radius=head_r * 1.06,
            matrix=base_m @ Matrix.Translation((0.0, head_r * 0.18, head_z + head_r * 0.14)),
        )
        if sp["long_hair"]:
            bmesh.ops.create_cone(
                bm_hair, cap_ends=True, cap_tris=False, segments=10,
                radius1=head_r * 1.15, radius2=head_r * 0.92, depth=h * 0.18,
                matrix=base_m @ Matrix.Translation((0.0, head_r * 0.36, head_z - h * 0.06)),
            )

        if sp["hat"] is not None:
            bm_hat = bmesh.new()
            bmesh.ops.create_icosphere(
                bm_hat, subdivisions=2, radius=head_r * 1.12,
                matrix=base_m @ Matrix.Translation((0.0, head_r * 0.04, head_z + head_r * 0.42))
                @ Matrix.Diagonal((1.0, 1.0, 0.85, 1.0)),
            )
            if sp["pom"]:
                bmesh.ops.create_icosphere(
                    bm_hat, subdivisions=2, radius=head_r * 0.42,
                    matrix=base_m @ Matrix.Translation((0.0, head_r * 0.05, head_z + head_r * 1.42)),
                )
            _create_mesh_obj(f"Family_{sp['name']}_Hat", bm_hat, sp["hat"], col, smooth=True)

        # 5. SEPARATE ANIMATED WAVING RIGHT ARM (origin at shoulder joint, raised upward toward camera!)
        shoulder_local = Vector((h * 0.135, -h * 0.020, h * 0.655))
        shoulder_world = base_m @ shoulder_local

        bm_arm = bmesh.new()
        arm_len = h * 0.255
        # Arm extends upward (+Z) & slightly forward (-Y) from origin (0,0,0) shoulder pivot
        bmesh.ops.create_cone(
            bm_arm, cap_ends=True, cap_tris=False, segments=8,
            radius1=h * 0.044, radius2=h * 0.036, depth=arm_len,
            matrix=Matrix.Translation((0.0, -h * 0.025, arm_len * 0.48))
            @ Matrix.Rotation(math.radians(-12.0), 4, "X"),
        )
        # Warm mitten/hand at tip of raised arm
        bmesh.ops.create_icosphere(
            bm_arm, subdivisions=1, radius=h * 0.046,
            matrix=Matrix.Translation((0.0, -h * 0.052, arm_len * 1.02)),
        )
        arm_obj = _create_mesh_obj(f"Family_{sp['name']}_WaveArm", bm_arm, sp["coat"], col, smooth=True)
        arm_obj.location = tuple(shoulder_world)
        # Base raised wave pose: tilted slightly outward (~22 deg) so waving oscillates naturally
        arm_obj.rotation_euler = (0.0, math.radians(22.0), yaw)

        wave_arms.append({
            "obj": arm_obj,
            "base_yaw": yaw,
            "phase": sp["phase"],
            "freq": sp["freq"],
        })

    _create_mesh_obj("Family_Boots", bm_boots, mats["family_boots"], col, smooth=True)
    _create_mesh_obj("Family_Heads", bm_skin, mats["family_skin"], col, smooth=True)
    _create_mesh_obj("Family_Hair", bm_hair, mats["family_hair_brown"], col, smooth=True)
    return wave_arms


# ---------------------------------------------------------------------------
# 8. Photoreal Optical Glass Dome (AR-Calibrated)
# ---------------------------------------------------------------------------

def build_glass_dome(mats: dict, col: bpy.types.Collection):
    bm = bmesh.new()
    bmesh.ops.create_uvsphere(
        bm,
        u_segments=48,
        v_segments=32,
        radius=GLOBE_RADIUS,
        matrix=Matrix.Translation((0.0, 0.0, GLOBE_CENTER_Z)),
    )
    # Trim vertices strictly below the brass bezel seat (Z = 0.041)
    to_del = [v for v in bm.verts if v.co.z < 0.0405]
    if to_del:
        bmesh.ops.delete(bm, geom=to_del, context="VERTS")

    dome_obj = _create_mesh_obj("SnowGlobe_GlassDome", bm, mats["glass_dome"], col, smooth=True, uv_scale=4.0)
    return dome_obj


# ---------------------------------------------------------------------------
# 9. Act 2: Snowflakes Inside the Glass Dome (~200 low-poly octahedrons)
# ---------------------------------------------------------------------------

def build_snowflakes(mats: dict, col: bpy.types.Collection, count: int = 460) -> list:
    """Create ~460 varied-size lightweight snowflakes sharing a single 8-tri octahedron mesh."""
    bm = bmesh.new()
    bmesh.ops.create_icosphere(bm, subdivisions=1, radius=0.00130)
    # Slightly flatten into a crisp crystalline snowflake disc/octahedron
    for v in bm.verts:
        v.co.z *= 0.55
    shared_mesh = bpy.data.meshes.new("Snowflake_SharedMesh")
    bm.to_mesh(shared_mesh)
    bm.free()
    shared_mesh.materials.append(mats["snowflake"])

    rng = random.Random(2026)
    flakes = []
    safe_r = GLOBE_RADIUS - 0.0075  # 0.0825 m inner clearance

    for i in range(count):
        # Uniform random point inside the dome above the snow ground
        while True:
            x = rng.uniform(-safe_r, safe_r)
            y = rng.uniform(-safe_r, safe_r)
            z = rng.uniform(GROUND_Z + 0.006, GLOBE_CENTER_Z + safe_r - 0.003)
            dist = math.sqrt(x * x + y * y + (z - GLOBE_CENTER_Z) ** 2)
            if dist < safe_r:
                break

        obj = bpy.data.objects.new(f"Snowflake_{i:03d}", shared_mesh)
        obj.location = (x, y, z)
        # Varied sizes: fine snow dust (45%), medium flakes (38%), soft larger flakes (17%)
        tier_roll = rng.random()
        if tier_roll < 0.45:
            scale = rng.uniform(0.45, 0.78)
        elif tier_roll < 0.83:
            scale = rng.uniform(0.80, 1.20)
        else:
            scale = rng.uniform(1.22, 1.62)
        obj.scale = (scale, scale, scale)
        obj.rotation_euler = (rng.uniform(0, 6.28), rng.uniform(0, 6.28), rng.uniform(0, 6.28))
        col.objects.link(obj)
        flakes.append(obj)

    return flakes


# ---------------------------------------------------------------------------
# 10. Act 1: Luxury Wrapped Gift Box, Hinged Explosion Walls, Lid, Bow & Tag
# ---------------------------------------------------------------------------

def _make_ribbon_loop(bm: bmesh.types.BMesh, length: float, height: float, width: float, rot_z: float, tilt_y: float = 0.0):
    """Create a sculpted satin bow loop as a smooth closed ribbon band."""
    steps = 20
    ring_verts = []
    rot_m = Matrix.Rotation(rot_z, 4, "Z") @ Matrix.Rotation(tilt_y, 4, "Y")

    for i in range(steps):
        t = (2.0 * math.pi * i) / steps
        # Teardrop / satin bow loop profile in XZ plane
        x = length * 0.5 * (1.0 - math.cos(t))
        z = height * math.sin(t) * (0.55 + 0.45 * math.sin(t * 0.5))
        if z < 0.0:
            z *= 0.25
        # Width tapers neatly into the center knot
        w = width * (0.28 + 0.72 * (x / max(length, 1e-4)) ** 0.5)
        p1 = rot_m @ Vector((x, -w * 0.5, z))
        p2 = rot_m @ Vector((x, w * 0.5, z))
        ring_verts.append((bm.verts.new(p1), bm.verts.new(p2)))

    for i in range(steps):
        j = (i + 1) % steps
        v00, v01 = ring_verts[i]
        v10, v11 = ring_verts[j]
        bm.faces.new((v00, v10, v11, v01))

    # Give the ribbon realistic thickness via solidify
    bmesh.ops.solidify(bm, geom=bm.faces[:], thickness=0.0012)


def build_gift_box(mats: dict, col: bpy.types.Collection) -> dict:
    """
    Build the luxury 24 cm crimson wrapped gift box with:
    - Bottom pad (Z = 0.000..0.003)
    - 4 hinged explosion walls with origins at their bottom inner edges
      so rotating ±90° folds them flat onto the table!
    - Removable lid with crossed gold satin ribbons
    - Sculpted multi-loop gold satin bow + cream-and-gold festive gift tag
    """
    parts = {}

    # 1. Gift box bottom base pad
    bm_bottom = bmesh.new()
    _add_box_to_bm(bm_bottom, (0.0, 0.0, 0.0015), (BOX_HALF * 2.0, BOX_HALF * 2.0, 0.003))
    parts["bottom"] = _create_mesh_obj("GiftBox_Bottom", bm_bottom, mats["gift_paper"], col, smooth=False, uv_scale=6.0)

    # 2. Four hinged walls (pivot at bottom edge so they fold flat outward!)
    wall_defs = [
        ("Front", (0.0, -BOX_HALF, 0.002), (0.0, 0.0, BOX_HEIGHT * 0.5), (BOX_HALF * 2.0, BOX_THICK, BOX_HEIGHT), True),
        ("Back",  (0.0,  BOX_HALF, 0.002), (0.0, 0.0, BOX_HEIGHT * 0.5), (BOX_HALF * 2.0, BOX_THICK, BOX_HEIGHT), True),
        ("Left",  (-BOX_HALF, 0.0, 0.002), (0.0, 0.0, BOX_HEIGHT * 0.5), (BOX_THICK, BOX_HALF * 2.0, BOX_HEIGHT), False),
        ("Right", ( BOX_HALF, 0.0, 0.002), (0.0, 0.0, BOX_HEIGHT * 0.5), (BOX_THICK, BOX_HALF * 2.0, BOX_HEIGHT), False),
    ]

    parts["walls"] = {}
    for wname, pivot, local_center, dims, is_front_back in wall_defs:
        # Outer crimson wall
        bm_w = bmesh.new()
        _add_box_to_bm(bm_w, local_center, dims)
        wall_obj = _create_mesh_obj(f"GiftBox_Wall_{wname}", bm_w, mats["gift_paper"], col, smooth=False, uv_scale=6.0, location=pivot)

        # Cream interior lining (slightly inset)
        bm_lin = bmesh.new()
        inward = (0.0, 0.0022 if wname == "Front" else (-0.0022 if wname == "Back" else 0.0), 0.0)
        if wname == "Left":
            inward = (0.0022, 0.0, 0.0)
        elif wname == "Right":
            inward = (-0.0022, 0.0, 0.0)
        lin_dims = (
            dims[0] - (0.004 if is_front_back else 0.0028),
            dims[1] - (0.0028 if is_front_back else 0.004),
            dims[2] - 0.004,
        )
        _add_box_to_bm(bm_lin, (local_center[0] + inward[0], local_center[1] + inward[1], local_center[2]), lin_dims)
        lin_obj = _create_mesh_obj(f"GiftBox_Lining_{wname}", bm_lin, mats["gift_lining"], col, smooth=False)
        lin_obj.parent = wall_obj

        # Vertical gold satin ribbon strip on the outside of each wall
        bm_rib = bmesh.new()
        outward = (-inward[0] * 1.15, -inward[1] * 1.15, 0.0)
        rib_dims = (0.026, 0.0014, BOX_HEIGHT + 0.001) if is_front_back else (0.0014, 0.026, BOX_HEIGHT + 0.001)
        _add_box_to_bm(bm_rib, (local_center[0] + outward[0], local_center[1] + outward[1], local_center[2]), rib_dims)
        rib_obj = _create_mesh_obj(f"GiftBox_WallRibbon_{wname}", bm_rib, mats["gold_ribbon"], col, smooth=False)
        rib_obj.parent = wall_obj

        parts["walls"][wname] = wall_obj

    # 3. Removable Box Lid (slightly oversized overhanging lip)
    lid_w = BOX_HALF * 2.0 + 0.010
    lid_h = 0.036
    lid_z = BOX_HEIGHT - 0.022  # bottom of lid skirt
    bm_lid = bmesh.new()
    # Top slab
    _add_box_to_bm(bm_lid, (0.0, 0.0, lid_h - 0.003), (lid_w, lid_w, 0.006))
    # 4 lid skirts (stop cleanly beneath top slab so zero coplanar Z-fighting!)
    skirt_h = lid_h - 0.006
    _add_box_to_bm(bm_lid, (0.0, -lid_w * 0.5 + 0.002, skirt_h * 0.5), (lid_w, 0.004, skirt_h))
    _add_box_to_bm(bm_lid, (0.0,  lid_w * 0.5 - 0.002, skirt_h * 0.5), (lid_w, 0.004, skirt_h))
    _add_box_to_bm(bm_lid, (-lid_w * 0.5 + 0.002, 0.0, skirt_h * 0.5), (0.004, lid_w - 0.008, skirt_h))
    _add_box_to_bm(bm_lid, ( lid_w * 0.5 - 0.002, 0.0, skirt_h * 0.5), (0.004, lid_w - 0.008, skirt_h))
    lid_obj = _create_mesh_obj("GiftBox_Lid", bm_lid, mats["gift_paper"], col, smooth=False, uv_scale=6.0, location=(0.0, 0.0, lid_z))
    parts["lid"] = lid_obj

    # Crossed gold satin ribbons wrapped over the lid
    bm_lid_rib = bmesh.new()
    _add_box_to_bm(bm_lid_rib, (0.0, 0.0, lid_h + 0.0005), (0.028, lid_w + 0.002, 0.0018))
    _add_box_to_bm(bm_lid_rib, (0.0, 0.0, lid_h + 0.0007), (lid_w + 0.002, 0.028, 0.0018))
    # Side wraps on lid skirts
    for sy in (-lid_w * 0.5 - 0.0006, lid_w * 0.5 + 0.0006):
        _add_box_to_bm(bm_lid_rib, (0.0, sy, lid_h * 0.5), (0.028, 0.0016, lid_h + 0.001))
    for sx in (-lid_w * 0.5 - 0.0006, lid_w * 0.5 + 0.0006):
        _add_box_to_bm(bm_lid_rib, (sx, 0.0, lid_h * 0.5), (0.0016, 0.028, lid_h + 0.001))
    lid_rib_obj = _create_mesh_obj("GiftBox_LidRibbon", bm_lid_rib, mats["gold_ribbon"], col, smooth=False)
    lid_rib_obj.parent = lid_obj

    # 4. Sculpted Gold Satin Bow on top of the lid (independent object so it unties & lifts first!)
    bow_z = lid_z + lid_h + 0.002
    bm_bow = bmesh.new()
    # 4 main outer loops
    for i in range(4):
        ang = math.radians(45.0 + i * 90.0)
        bm_tmp = bmesh.new()
        _make_ribbon_loop(bm_tmp, length=0.068, height=0.038, width=0.024, rot_z=ang, tilt_y=math.radians(-8.0))
        vmap = {v: bm_bow.verts.new(v.co) for v in bm_tmp.verts}
        for f in bm_tmp.faces:
            bm_bow.faces.new([vmap[v] for v in f.verts])
        bm_tmp.free()
    # 4 smaller inner loops offset by 45°
    for i in range(4):
        ang = math.radians(i * 90.0)
        bm_tmp = bmesh.new()
        _make_ribbon_loop(bm_tmp, length=0.046, height=0.032, width=0.018, rot_z=ang, tilt_y=math.radians(-16.0))
        vmap = {v: bm_bow.verts.new(v.co) for v in bm_tmp.verts}
        for f in bm_tmp.faces:
            bm_bow.faces.new([vmap[v] for v in f.verts])
        bm_tmp.free()
    # Center sculpted knot
    bmesh.ops.create_icosphere(
        bm_bow,
        subdivisions=2,
        radius=0.014,
        matrix=Matrix.Translation((0.0, 0.0, 0.011)) @ Matrix.Diagonal((1.1, 1.1, 0.78, 1.0)),
    )
    # 2 trailing ribbon tails draping outward
    for sgn in (-1.0, 1.0):
        _add_box_to_bm(bm_bow, (sgn * 0.048, -0.035, 0.0025), (0.064, 0.020, 0.0014), rot_z=sgn * math.radians(-32.0))

    bow_obj = _create_mesh_obj("GiftBox_GoldBow", bm_bow, mats["gold_ribbon"], col, smooth=True, location=(0.0, 0.0, bow_z))
    parts["bow"] = bow_obj

    # 5. Festive Gift Tag resting beside the bow (parented to bow so it lifts with the bow!)
    bm_tag = bmesh.new()
    _add_box_to_bm(bm_tag, (0.052, -0.054, 0.003), (0.044, 0.026, 0.0014), rot_z=math.radians(24.0))
    tag_obj = _create_mesh_obj("GiftBox_Tag", bm_tag, mats["gift_tag"], col, smooth=False)
    tag_obj.parent = bow_obj

    bm_tag_border = bmesh.new()
    _add_box_to_bm(bm_tag_border, (0.052, -0.054, 0.0038), (0.039, 0.021, 0.0005), rot_z=math.radians(24.0))
    tag_trim = _create_mesh_obj("GiftBox_TagGoldTrim", bm_tag_border, mats["gold_ribbon"], col, smooth=False)
    tag_trim.parent = bow_obj

    return parts


# ---------------------------------------------------------------------------
# 11. Studio Lighting & Camera for Cycles Hero Poster Render
# ---------------------------------------------------------------------------

def setup_studio_render_rig(col: bpy.types.Collection):
    """Set up warm festive lighting, world environment, and hero camera for Cycles poster."""
    scene = bpy.context.scene

    # Warm Münchner Christkindlmarkt twilight studio world (deep roasted-chestnut / mulled-wine warmth)
    world = bpy.data.worlds.new("MunichChristkindlmarktNight")
    scene.world = world
    world.use_nodes = True
    nt = world.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputWorld")
    bg = nt.nodes.new("ShaderNodeBackground")
    bg.inputs["Color"].default_value = (0.042, 0.018, 0.015, 1.0)
    bg.inputs["Strength"].default_value = 0.85
    nt.links.new(bg.outputs["Background"], out.inputs["Surface"])

    # Helper to add circular studio area lights (clean curved reflections on glass dome)
    def add_area_light(name, loc, target, energy, color, size):
        ldata = bpy.data.lights.new(name=name, type="AREA")
        ldata.shape = "DISK"
        ldata.energy = energy
        ldata.color = color
        ldata.size = size
        lobj = bpy.data.objects.new(name=name, object_data=ldata)
        lobj.location = loc
        direction = Vector(target) - Vector(loc)
        lobj.rotation_euler = direction.to_track_quat("-Z", "Y").to_euler()
        col.objects.link(lobj)
        return lobj

    # Warm golden key light (upper front-left) — balanced so baked shadows & warm pools shine
    add_area_light("Studio_KeyLight", (-0.52, -0.34, 0.56), (0.0, 0.0, 0.11), 16.0, (1.0, 0.88, 0.70), 0.24)
    # Cool winter-moonlight rim light (upper back-right) — outlines snow dome & onion domes
    add_area_light("Studio_RimLight", (0.50, 0.42, 0.48), (0.0, 0.0, 0.11), 18.0, (0.62, 0.80, 1.0), 0.24)
    # Soft warm fill light (front-right low) — illuminates walnut base & MÜNCHEN nameplate without glass glare
    fill_obj = add_area_light("Studio_FillLight", (0.36, -0.44, 0.14), (0.0, 0.0, 0.04), 7.5, (1.0, 0.84, 0.64), 0.32)
    fill_obj.visible_glossy = False

    # Interior warm cozy point light hovering above Marienplatz inside the globe
    pdata = bpy.data.lights.new(name="Studio_PlazaWarmGlow", type="POINT")
    pdata.energy = 0.18
    pdata.color = (1.0, 0.70, 0.28)
    pdata.shadow_soft_size = 0.016
    pobj = bpy.data.objects.new(name="Studio_PlazaWarmGlow", object_data=pdata)
    pobj.location = (0.0, -0.012, 0.088)
    col.objects.link(pobj)

    # Hero Camera framing the Munich Snow Globe cleanly
    cdata = bpy.data.cameras.new(name="HeroCamera")
    cdata.lens = 58.0
    cdata.sensor_width = 36.0
    cdata.dof.use_dof = False
    cobj = bpy.data.objects.new(name="HeroCamera", object_data=cdata)
    cobj.location = (0.035, -0.44, 0.175)
    direction = Vector((0.0, 0.0, 0.098)) - cobj.location
    cobj.rotation_euler = direction.to_track_quat("-Z", "Y").to_euler()
    col.objects.link(cobj)
    scene.camera = cobj


def build_complete_scene() -> dict:
    """Build the entire Munich Christmas Snow Globe scene and return animation handles."""
    clear_scene()
    mats = create_all_materials()

    col_globe = ensure_collection("SnowGlobe")
    col_diorama = ensure_collection("MarienplatzDiorama")
    col_snow = ensure_collection("Snowfall")
    col_gift = ensure_collection("GiftBox")
    col_studio = ensure_collection("StudioRenderOnly")

    build_walnut_base(mats, col_globe)
    build_snow_ground(mats, col_diorama)
    build_frauenkirche(mats, col_diorama)
    build_neues_rathaus(mats, col_diorama)
    build_alter_peter(mats, col_diorama)
    build_altstadt_townhouses(mats, col_diorama)
    build_mariensaeule(mats, col_diorama)
    build_christmas_tree(mats, col_diorama)
    build_christkindlmarkt(mats, col_diorama)
    family_arms = build_family_figures(mats, col_diorama)
    build_glass_dome(mats, col_globe)

    snowflakes = build_snowflakes(mats, col_snow, count=460)
    gift_parts = build_gift_box(mats, col_gift)
    setup_studio_render_rig(col_studio)

    return {
        "gift_parts": gift_parts,
        "snowflakes": snowflakes,
        "family_arms": family_arms,
        "collections": {
            "globe": col_globe,
            "diorama": col_diorama,
            "snow": col_snow,
            "gift": col_gift,
            "studio": col_studio,
        },
    }
