"""
Master Blender 5.3.1 build, animate, export, and Cycles render script for the
AR Munich Christmas Snow Globe.

Produces:
- blender/munich_snowglobe.blend
- web/assets/munich-snowglobe.glb
- web/assets/munich-snowglobe-raw.usdz
- web/assets/poster.webp (crisp Cycles hero render of the revealed Munich Snow Globe)
- Optional preview copy if MUNICH_PREVIEW_OUT env var is set.
"""

import os
import sys
import shutil
import bpy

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
from animate_unwrap import setup_animation


def _select_exportable_objects(studio_col: bpy.types.Collection):
    """Select all snow globe, diorama, snowfall, and gift box objects (exclude studio lights/camera)."""
    bpy.ops.object.select_all(action="DESELECT")
    studio_objs = set(studio_col.objects)
    for obj in bpy.context.scene.objects:
        if obj not in studio_objs and obj.type == "MESH":
            obj.select_set(True)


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
        export_animation_mode="SCENE",
        export_anim_scene_split_object=False,
        export_frame_range=True,
        export_frame_step=1,
        export_force_sampling=True,
        export_optimize_animation_size=True,
        export_cameras=False,
        export_lights=False,
    )
    size_mb = os.path.getsize(GLB_OUT) / (1024.0 * 1024.0)
    print(f"[EXPORT] GLB written: {GLB_OUT} ({size_mb:.2f} MB)")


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


def render_cycles_poster():
    """Render a photoreal Cycles hero shot of the revealed Munich Snow Globe (frame 180 = 6.0s)."""
    scene = bpy.context.scene
    scene.frame_set(180)  # Gift box gone, snowfall mid-swirl!

    scene.render.engine = "CYCLES"
    scene.cycles.device = "CPU"
    scene.cycles.samples = 96
    scene.cycles.use_adaptive_sampling = True
    scene.cycles.adaptive_threshold = 0.02
    scene.cycles.use_denoising = True
    scene.cycles.max_bounces = 8
    scene.cycles.transparent_max_bounces = 12
    scene.cycles.glossy_bounces = 4

    scene.render.resolution_x = 1200
    scene.render.resolution_y = 1200
    scene.render.resolution_percentage = 100
    scene.render.film_transparent = False

    # Color management: AgX / Filmic with crisp contrast
    scene.view_settings.view_transform = "AgX"
    try:
        scene.view_settings.look = "AgX - Medium High Contrast"
    except Exception:
        pass
    scene.view_settings.exposure = 0.25

    # Render PNG first (for lossless inspection & optional preview copy), then WEBP for web poster
    tmp_png = os.path.join(WEB_ASSETS_DIR, "_poster_tmp.png")
    scene.render.image_settings.file_format = "PNG"
    scene.render.filepath = tmp_png
    bpy.ops.render.render(write_still=True)

    # Save crisp WebP poster for web/assets/poster.webp
    img = bpy.data.images.load(tmp_png)
    scene.render.image_settings.file_format = "WEBP"
    scene.render.image_settings.quality = 90
    img.save_render(POSTER_WEBP_OUT, scene=scene)
    bpy.data.images.remove(img)

    if PREVIEW_PNG_OUT:
        os.makedirs(os.path.dirname(PREVIEW_PNG_OUT), exist_ok=True)
        shutil.copy2(tmp_png, PREVIEW_PNG_OUT)
        print(f"[RENDER] Preview PNG copied: {PREVIEW_PNG_OUT}")

    if os.path.exists(tmp_png):
        os.remove(tmp_png)

    size_kb = os.path.getsize(POSTER_WEBP_OUT) / 1024.0
    print(f"[RENDER] Cycles poster written: {POSTER_WEBP_OUT} ({size_kb:.1f} KB)")


def main():
    print("=== Building AR Munich Christmas Snow Globe ===")
    handles = build_complete_scene()
    setup_animation(handles)

    # Pack all generated textures and save reproducible .blend
    bpy.ops.file.pack_all()
    bpy.ops.wm.save_as_mainfile(filepath=BLEND_OUT)
    print(f"[SAVE] Blend file saved: {BLEND_OUT}")

    studio_col = handles["collections"]["studio"]
    export_glb(studio_col)
    export_usdz(studio_col)
    render_cycles_poster()
    print("=== 3D Pipeline Complete ===")


if __name__ == "__main__":
    main()
