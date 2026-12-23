"""
Master Blender 5.3.1 build, bake, animate, export, and Cycles render script for
the AR Munich Christmas Snow Globe (v2).

Produces:
- blender/munich_snowglobe.blend (with baked shadows/warm glow + dual NLA clips)
- web/assets/munich-snowglobe.glb (TWO named animations: 'Unwrap' 4.5s + 'Snowfall' 20.0s)
- web/assets/munich-snowglobe-raw.usdz (single 30s continuous unwrap + settling snow timeline)
- web/assets/poster.webp (Frame 0 WRAPPED luxury crimson-and-gold present in warm Christkindlmarkt lighting)
- Revealed snow globe Cycles preview PNG (if MUNICH_PREVIEW_OUT is set)
"""

import os
import sys
import json
import struct
import bpy
from mathutils import Vector

# Ensure blender/ directory is importable
SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
if SCRIPT_DIR not in sys.path:
    sys.path.insert(0, SCRIPT_DIR)

PROJECT_ROOT = os.path.dirname(SCRIPT_DIR)
WEB_ASSETS_DIR = os.path.join(PROJECT_ROOT, "web", "assets")
BLEND_OUT = os.path.join(SCRIPT_DIR, "munich_snowglobe.blend")
GLB_OUT = os.path.join(WEB_ASSETS_DIR, "munich-snowglobe.glb")
USDZ_OUT = os.path.join(WEB_ASSETS_DIR, "munich-snowglobe-raw.usdz")
POSTER_WEBP_OUT = os.path.join(WEB_ASSETS_DIR, "poster.webp")
PREVIEW_PNG_OUT = os.environ.get("MUNICH_PREVIEW_OUT", "")

from build_scene import build_complete_scene
from bake_lighting import bake_diorama_lighting
from animate_unwrap import setup_glb_nla_animations, setup_usdz_single_timeline


def _select_exportable_objects(studio_col: bpy.types.Collection):
    """Select all snow globe, diorama, snowfall, and gift box objects (exclude studio lights/camera)."""
    bpy.ops.object.select_all(action="DESELECT")
    studio_objs = set(studio_col.objects)
    for obj in bpy.context.scene.objects:
        if obj not in studio_objs and obj.type == "MESH":
            obj.select_set(True)


def _verify_glb_animations(glb_path: str):
    """Parse GLB binary JSON chunk to verify both 'Unwrap' and 'Snowfall' clips exist."""
    with open(glb_path, "rb") as f:
        magic, version, length = struct.unpack("<4sII", f.read(12))
        chunk_len, chunk_type = struct.unpack("<I4s", f.read(8))
        gltf = json.loads(f.read(chunk_len).decode("utf-8"))

    anim_names = [a.get("name", "<unnamed>") for a in gltf.get("animations", [])]
    print(f"[VERIFY] GLB animations found: {anim_names}")
    if "Unwrap" not in anim_names or "Snowfall" not in anim_names:
        raise RuntimeError(f"Expected both 'Unwrap' and 'Snowfall' in GLB animations, got: {anim_names}")


def export_glb(studio_col: bpy.types.Collection):
    os.makedirs(WEB_ASSETS_DIR, exist_ok=True)
    bpy.context.scene.frame_set(0)
    _select_exportable_objects(studio_col)

    bpy.ops.export_scene.gltf(
        filepath=GLB_OUT,
        export_format="GLB",
        use_selection=True,
        export_yup=True,
        export_apply=False,
        export_texcoords=True,
        export_normals=True,
        export_materials="EXPORT",
        export_image_format="AUTO",
        export_animations=True,
        export_animation_mode="NLA_TRACKS",
        export_nla_strips=True,
        export_anim_slide_to_zero=True,
        export_frame_step=1,
        export_force_sampling=True,
        export_optimize_animation_size=True,
        export_cameras=False,
        export_lights=False,
    )
    size_mb = os.path.getsize(GLB_OUT) / (1024.0 * 1024.0)
    print(f"[EXPORT] GLB written: {GLB_OUT} ({size_mb:.2f} MB)")
    _verify_glb_animations(GLB_OUT)


def export_usdz(studio_col: bpy.types.Collection):
    os.makedirs(WEB_ASSETS_DIR, exist_ok=True)
    bpy.context.scene.frame_set(0)
    _select_exportable_objects(studio_col)

    bpy.ops.wm.usd_export(
        filepath=USDZ_OUT,
        selected_objects_only=True,
        export_animation=True,
        export_uvmaps=True,
        export_normals=True,
        export_materials=True,
        generate_preview_surface=True,
        export_textures_mode="NEW",
        convert_orientation=True,
        export_global_forward_selection="NEGATIVE_Z",
        export_global_up_selection="Y",
        export_meshes=True,
        export_lights=False,
        export_cameras=False,
        convert_scene_units="METERS",
    )
    size_mb = os.path.getsize(USDZ_OUT) / (1024.0 * 1024.0)
    print(f"[EXPORT] USDZ written: {USDZ_OUT} ({size_mb:.2f} MB)")


def _configure_cycles_render(samples: int = 80, res: int = 1200):
    scene = bpy.context.scene
    scene.render.engine = "CYCLES"
    scene.cycles.device = "CPU"
    scene.cycles.samples = samples
    scene.cycles.use_adaptive_sampling = True
    scene.cycles.adaptive_threshold = 0.02
    scene.cycles.use_denoising = True
    scene.cycles.max_bounces = 8
    scene.cycles.transparent_max_bounces = 12
    scene.cycles.glossy_bounces = 4

    scene.render.resolution_x = res
    scene.render.resolution_y = res
    scene.render.resolution_percentage = 100
    scene.render.film_transparent = False

    scene.view_settings.view_transform = "AgX"
    try:
        scene.view_settings.look = "AgX - Medium High Contrast"
    except Exception:
        pass
    scene.view_settings.exposure = 0.25


def _aim_camera(cam_obj: bpy.types.Object, loc: tuple, target: tuple, lens: float):
    cam_obj.data.lens = lens
    cam_obj.location = loc
    direction = Vector(target) - Vector(loc)
    cam_obj.rotation_euler = direction.to_track_quat("-Z", "Y").to_euler()


def render_present_poster():
    """
    Render web/assets/poster.webp at Frame 0: the closed luxury crimson-and-gold
    present in warm Christkindlmarkt lighting so the webpage never spoils the surprise!
    """
    scene = bpy.context.scene
    scene.frame_set(0)
    _configure_cycles_render(samples=72, res=1080)

    cam = scene.camera
    # Frame the full 24cm box + tall sculpted gold bow with warm festive breathing room
    _aim_camera(cam, (0.28, -0.54, 0.28), (0.0, 0.0, 0.125), lens=50.0)

    tmp_png = os.path.join(WEB_ASSETS_DIR, "_poster_present_tmp.png")
    scene.render.image_settings.file_format = "PNG"
    scene.render.filepath = tmp_png
    bpy.ops.render.render(write_still=True)

    img = bpy.data.images.load(tmp_png)
    scene.render.image_settings.file_format = "WEBP"
    scene.render.image_settings.quality = 90
    img.save_render(POSTER_WEBP_OUT, scene=scene)
    bpy.data.images.remove(img)

    if os.path.exists(tmp_png):
        os.remove(tmp_png)

    size_kb = os.path.getsize(POSTER_WEBP_OUT) / 1024.0
    print(f"[RENDER] Wrapped-present poster written: {POSTER_WEBP_OUT} ({size_kb:.1f} KB)")


def render_revealed_globe_preview():
    """
    Render a high-res Cycles preview of the revealed Munich Snow Globe (frame 165 on
    the 30s timeline: gift box gone, snowflakes swirling briskly over baked shadows).
    """
    if not PREVIEW_PNG_OUT:
        return

    scene = bpy.context.scene
    scene.frame_set(165)
    _configure_cycles_render(samples=88, res=1200)
    scene.view_settings.exposure = 0.05

    # In Cycles, disable diffuse & shadow rays on the thin AR-calibrated glass sphere so it
    # renders as crystal-clear optical glass with crisp coat highlights (no milky diffuse veil).
    # (GLB and USDZ were already exported above with the exact Mat_GlassDome material!)
    glass = bpy.data.objects.get("SnowGlobe_GlassDome")
    if glass:
        glass.visible_diffuse = False
        glass.visible_shadow = False
        if glass.data.materials:
            nt = glass.data.materials[0].node_tree
            bsdf = next((n for n in nt.nodes if n.type == "BSDF_PRINCIPLED"), None)
            if bsdf:
                bsdf.inputs["Base Color"].default_value = (0.08, 0.14, 0.22, 1.0)
                bsdf.inputs["Alpha"].default_value = 0.08

    cam = scene.camera
    _aim_camera(cam, (0.035, -0.44, 0.175), (0.0, 0.0, 0.098), lens=58.0)

    os.makedirs(os.path.dirname(PREVIEW_PNG_OUT), exist_ok=True)
    scene.render.image_settings.file_format = "PNG"
    scene.render.filepath = PREVIEW_PNG_OUT
    bpy.ops.render.render(write_still=True)
    size_kb = os.path.getsize(PREVIEW_PNG_OUT) / 1024.0
    print(f"[RENDER] Revealed snow globe preview written: {PREVIEW_PNG_OUT} ({size_kb:.1f} KB)")


def main():
    print("=== Building AR Munich Christmas Snow Globe (v2) ===")
    handles = build_complete_scene()

    # 1. Bake Cycles Shadows, AO & Warm Christkindlmarkt Lighting onto diorama & base
    bake_diorama_lighting(handles)

    # 2. Setup dual NLA tracks ('Unwrap' + 'Snowfall') for GLB & save reproducible .blend
    setup_glb_nla_animations(handles)
    bpy.ops.file.pack_all()
    bpy.ops.wm.save_as_mainfile(filepath=BLEND_OUT)
    print(f"[SAVE] Blend file saved: {BLEND_OUT}")

    studio_col = handles["collections"]["studio"]
    export_glb(studio_col)

    # 3. Switch to single 30-second continuous timeline for USDZ export & renders
    setup_usdz_single_timeline(handles)
    export_usdz(studio_col)

    # 4. Render Frame 0 wrapped-present poster + revealed snow globe inspection preview
    render_present_poster()
    render_revealed_globe_preview()
    print("=== 3D Pipeline v2 Complete ===")


if __name__ == "__main__":
    main()
