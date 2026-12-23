"""
Animates the AR Munich Christmas Snow Globe timeline (30 fps, frames 0..360 = 12.0s):
- Act 1 (0.0s - 4.5s, frames 0..135):
    * 0.0s - 1.0s (0..30): Closed luxury present pause
    * 1.0s - 2.2s (30..66): Gold bow & tag untie, twist, lift upward & shrink away
    * 2.0s - 3.2s (60..96): Box lid lifts smoothly away & shrinks to zero
    * 2.2s - 3.5s (66..105): 4 box walls hinge outward 90° flat like an explosion gift box
    * 3.5s - 4.5s (105..135): Unfolded walls & box bottom shrink smoothly beneath the walnut base
- Act 2 (3.5s - 12.0s, continuous helical snowfall across 0..360):
    * ~200 snowflakes gently swirling and falling inside the glass dome with seamless
      scale-out/wrap/scale-in transitions so snow loops cleanly in both .glb and .usdz.
"""

import math
import random
import bpy
from build_scene import GLOBE_CENTER_Z, GLOBE_RADIUS, GROUND_Z


FPS = 30
FRAME_START = 0
FRAME_END = 360  # 12.0 seconds at 30 fps


def _iter_object_fcurves(obj: bpy.types.Object):
    """Yield all F-Curves for an object, compatible with Blender 4.x and 5.x slotted Actions."""
    ad = obj.animation_data
    if not ad or not ad.action:
        return
    action = ad.action
    if hasattr(action, "fcurves") and action.fcurves:
        for fc in action.fcurves:
            yield fc
        return
    # Blender 5.x layered/slotted action API
    if hasattr(action, "layers"):
        for layer in action.layers:
            for strip in layer.strips:
                if hasattr(strip, "channelbags"):
                    for bag in strip.channelbags:
                        for fc in bag.fcurves:
                            yield fc


def _set_interpolation(obj: bpy.types.Object, interp: str = "BEZIER"):
    for fc in _iter_object_fcurves(obj):
        for kp in fc.keyframe_points:
            kp.interpolation = interp
            if interp == "BEZIER":
                kp.handle_left_type = "AUTO_CLAMPED"
                kp.handle_right_type = "AUTO_CLAMPED"


def _key_transform(obj: bpy.types.Object, frame: int):
    obj.keyframe_insert(data_path="location", frame=frame)
    obj.keyframe_insert(data_path="rotation_euler", frame=frame)
    obj.keyframe_insert(data_path="scale", frame=frame)


def animate_gift_unwrap(gift_parts: dict):
    """Keyframe Act 1 (0.0s - 4.5s) luxury gift unwrap with clean end-state through 12.0s."""
    bow = gift_parts["bow"]
    lid = gift_parts["lid"]
    bottom = gift_parts["bottom"]
    walls = gift_parts["walls"]

    # --- 1. Gold Bow & Gift Tag (frames 0..30 hold, 30..66 untie, lift & shrink) ---
    bow_start_loc = tuple(bow.location)
    bow.location = bow_start_loc
    bow.rotation_euler = (0.0, 0.0, 0.0)
    bow.scale = (1.0, 1.0, 1.0)
    _key_transform(bow, 0)
    _key_transform(bow, 30)

    # Slight flourish lift & untwist
    bow.location = (bow_start_loc[0], bow_start_loc[1], bow_start_loc[2] + 0.055)
    bow.rotation_euler = (0.0, 0.0, math.radians(35.0))
    bow.scale = (1.08, 1.08, 1.08)
    _key_transform(bow, 44)

    # Lift higher and vanish smoothly
    bow.location = (bow_start_loc[0], bow_start_loc[1], bow_start_loc[2] + 0.145)
    bow.rotation_euler = (0.0, 0.0, math.radians(95.0))
    bow.scale = (0.0001, 0.0001, 0.0001)
    _key_transform(bow, 66)
    _key_transform(bow, FRAME_END)
    _set_interpolation(bow, "BEZIER")

    # --- 2. Box Lid (frames 0..60 hold, 60..96 lift upward & shrink away) ---
    lid_start_loc = tuple(lid.location)
    lid.location = lid_start_loc
    lid.rotation_euler = (0.0, 0.0, 0.0)
    lid.scale = (1.0, 1.0, 1.0)
    _key_transform(lid, 0)
    _key_transform(lid, 60)

    # Clear the top of the box
    lid.location = (0.0, 0.0, lid_start_loc[2] + 0.085)
    lid.rotation_euler = (math.radians(-6.0), math.radians(5.0), math.radians(8.0))
    lid.scale = (0.95, 0.95, 0.95)
    _key_transform(lid, 76)

    # Lift away and shrink smoothly to zero
    lid.location = (0.0, 0.0, lid_start_loc[2] + 0.185)
    lid.rotation_euler = (math.radians(-14.0), math.radians(10.0), math.radians(18.0))
    lid.scale = (0.0001, 0.0001, 0.0001)
    _key_transform(lid, 96)
    _key_transform(lid, FRAME_END)
    _set_interpolation(lid, "BEZIER")

    # --- 3. Four Hinged Explosion Walls (66..105 fold 90° flat, 105..135 shrink beneath base) ---
    # Verified right-hand rule outward fold rotations:
    # Front (Y = -half): +90° around X folds +Z toward -Y
    # Back  (Y = +half): -90° around X folds +Z toward +Y
    # Left  (X = -half): -90° around Y folds +Z toward -X
    # Right (X = +half): +90° around Y folds +Z toward +X
    fold_rotations = {
        "Front": (math.radians(90.0), 0.0, 0.0),
        "Back":  (math.radians(-90.0), 0.0, 0.0),
        "Left":  (0.0, math.radians(-90.0), 0.0),
        "Right": (0.0, math.radians(90.0), 0.0),
    }

    for wname, wall in walls.items():
        w_start_loc = tuple(wall.location)
        wall.location = w_start_loc
        wall.rotation_euler = (0.0, 0.0, 0.0)
        wall.scale = (1.0, 1.0, 1.0)
        _key_transform(wall, 0)
        _key_transform(wall, 66)

        # Fold outward flat onto the table
        wall.location = w_start_loc
        wall.rotation_euler = fold_rotations[wname]
        wall.scale = (1.0, 1.0, 1.0)
        _key_transform(wall, 105)

        # Slide gently inward & shrink smoothly to zero beneath the walnut base
        wall.location = (0.0, 0.0, 0.001)
        wall.rotation_euler = fold_rotations[wname]
        wall.scale = (0.0001, 0.0001, 0.0001)
        _key_transform(wall, 135)
        _key_transform(wall, FRAME_END)
        _set_interpolation(wall, "BEZIER")

    # --- 4. Gift Box Bottom Pad (holds through fold, shrinks beneath walnut base 105..135) ---
    bottom.location = (0.0, 0.0, 0.0)
    bottom.rotation_euler = (0.0, 0.0, 0.0)
    bottom.scale = (1.0, 1.0, 1.0)
    _key_transform(bottom, 0)
    _key_transform(bottom, 105)

    bottom.location = (0.0, 0.0, 0.0005)
    bottom.scale = (0.0001, 0.0001, 0.0001)
    _key_transform(bottom, 135)
    _key_transform(bottom, FRAME_END)
    _set_interpolation(bottom, "BEZIER")


def animate_snowfall(snowflakes: list):
    """
    Animate ~200 snowflakes with gentle helical falling + swirl inside the glass dome.
    Uses integer cycles over FRAME_START..FRAME_END so the snowfall loops seamlessly
    and stays strictly inside the glass sphere at every frame.
    """
    rng = random.Random(2027)
    safe_r = GLOBE_RADIUS - 0.0085  # 0.0815 m max radius
    z_floor = GROUND_Z + 0.0055     # 0.0495 m

    step = 15  # keyframe every 0.5s (24 samples per flake -> ultra-compact & silky smooth)
    sample_frames = list(range(FRAME_START, FRAME_END + 1, step))

    for idx, flake in enumerate(snowflakes):
        base_scale = flake.scale[0]
        # Random cylindrical radius inside the dome
        r_orbit = rng.uniform(0.008, safe_r * 0.86)
        # Max vertical ceiling at this radial distance inside sphere
        z_span_top = GLOBE_CENTER_Z + math.sqrt(max(1e-6, safe_r * safe_r - r_orbit * r_orbit)) - 0.004
        z_top = max(z_floor + 0.025, z_span_top)
        z_height = z_top - z_floor

        # Staggered starting phase [0..1), 1 or 2 full falls over the 12s loop
        phase0 = rng.uniform(0.0, 1.0)
        cycles = 1 if (idx % 3 != 0) else 2
        angle0 = rng.uniform(0.0, 2.0 * math.pi)
        swirl_dir = 1.0 if (idx % 2 == 0) else -1.0
        swirl_turns = rng.uniform(0.5, 1.5) * swirl_dir
        wobble_amp = rng.uniform(0.002, 0.006)
        wobble_freq = rng.choice([1, 2, 3])

        prev_wrap_count = int(math.floor(phase0))

        for f in sample_frames:
            u = f / float(FRAME_END)  # 0.0 .. 1.0
            total_progress = phase0 + cycles * u
            wrap_count = int(math.floor(total_progress))
            frac = total_progress - wrap_count  # 0 (top) -> 1 (bottom)

            # If a wrap occurred between previous sample and this sample, insert a clean
            # invisible teleport (scale to 0 at bottom, jump to top at scale 0, scale back up)
            if wrap_count > prev_wrap_count and f > FRAME_START:
                f_prev = f - step
                # Compute exact wrap frame
                u_wrap = (wrap_count - phase0) / float(cycles)
                f_wrap = max(f_prev + 1, min(f - 1, int(round(u_wrap * FRAME_END))))

                # Shrink at bottom right before wrap
                ang_w = angle0 + swirl_turns * 2.0 * math.pi * u_wrap
                r_w = min(r_orbit, math.sqrt(max(1e-6, safe_r * safe_r - (z_floor - GLOBE_CENTER_Z) ** 2)) - 0.003)
                flake.location = (r_w * math.cos(ang_w), r_w * math.sin(ang_w), z_floor)
                flake.scale = (0.0001, 0.0001, 0.0001)
                flake.keyframe_insert(data_path="location", frame=f_wrap)
                flake.keyframe_insert(data_path="scale", frame=f_wrap)

                # Teleport to top at next frame while still scale 0
                f_reappear = min(f, f_wrap + 1)
                r_top = min(r_orbit, math.sqrt(max(1e-6, safe_r * safe_r - (z_top - GLOBE_CENTER_Z) ** 2)) - 0.003)
                flake.location = (r_top * math.cos(ang_w), r_top * math.sin(ang_w), z_top)
                flake.scale = (0.0001, 0.0001, 0.0001)
                flake.keyframe_insert(data_path="location", frame=f_reappear)
                flake.keyframe_insert(data_path="scale", frame=f_reappear)

            prev_wrap_count = wrap_count

            z = z_top - frac * z_height
            # Clamp radial distance dynamically to stay strictly inside the sphere
            max_r_here = math.sqrt(max(1e-6, safe_r * safe_r - (z - GLOBE_CENTER_Z) ** 2)) - 0.003
            r_cur = min(r_orbit + wobble_amp * math.sin(2.0 * math.pi * wobble_freq * u), max(0.003, max_r_here))
            ang = angle0 + swirl_turns * 2.0 * math.pi * u

            # Soft fade-in near top & fade-out near bottom
            edge_fade = 1.0
            if frac < 0.08:
                edge_fade = max(0.05, frac / 0.08)
            elif frac > 0.92:
                edge_fade = max(0.05, (1.0 - frac) / 0.08)
            sc = base_scale * edge_fade

            flake.location = (r_cur * math.cos(ang), r_cur * math.sin(ang), z)
            flake.scale = (sc, sc, sc)
            flake.keyframe_insert(data_path="location", frame=f)
            flake.keyframe_insert(data_path="scale", frame=f)

        _set_interpolation(flake, "LINEAR")


def setup_animation(scene_handles: dict):
    scene = bpy.context.scene
    scene.render.fps = FPS
    scene.frame_start = FRAME_START
    scene.frame_end = FRAME_END
    scene.frame_set(FRAME_START)

    animate_gift_unwrap(scene_handles["gift_parts"])
    animate_snowfall(scene_handles["snowflakes"])
    scene.frame_set(0)
