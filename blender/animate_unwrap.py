"""
Animates the AR Munich Christmas Snow Globe (v2):
- Dual-clip NLA mode for glTF (.glb):
    1. 'Unwrap' (0.0s - 4.5s, frames 0..135 at 30 fps):
       Luxury present unties, lid lifts, walls unfold 90 deg & tuck beneath base,
       while ~220 snowflakes burst into a lively swirl inside the glass dome.
    2. 'Snowfall' (0.0s - 20.0s, frames 0..600 at 30 fps):
       Present stays permanently hidden (scale = 0.0001). The ~220 snowflakes
       swirl briskly in the upper dome (as if freshly unwrapped or shaken), then
       gradually slow down, drift downward, and settle naturally onto the snowy
       ground, roofs, and Christmas tree by t = 18..20s!
- Single 30-second continuous timeline for USDZ (.usdz) (frames 0..900 at 30 fps):
    * 0.0s - 4.5s  (0..135):   Present unwraps once; snowflakes burst into swirl.
    * 4.5s - 26.0s (135..780): Snowflakes swirl and gradually drift down to settle
                               on the ground, roofs, and Christmas tree.
    * 26.0s - 30.0s (780..900): Calm settled snow scene (sparse keyframes).
"""

import math
import random
import bpy
from build_scene import GLOBE_CENTER_Z, GLOBE_RADIUS, GROUND_Z


FPS = 30
UNWRAP_END = 135      # 4.5s at 30 fps
SNOWFALL_END = 600    # 20.0s at 30 fps
USDZ_END = 900        # 30.0s at 30 fps


def _iter_action_fcurves(action: bpy.types.Action):
    """Yield all F-Curves from an Action, compatible with Blender 4.x and 5.x slotted Actions."""
    if action is None:
        return
    if hasattr(action, "fcurves") and action.fcurves:
        for fc in action.fcurves:
            yield fc
        return
    if hasattr(action, "layers"):
        for layer in action.layers:
            for strip in layer.strips:
                if hasattr(strip, "channelbags"):
                    for bag in strip.channelbags:
                        for fc in bag.fcurves:
                            yield fc


def _set_action_interp(action: bpy.types.Action, interp: str = "BEZIER"):
    for fc in _iter_action_fcurves(action):
        for kp in fc.keyframe_points:
            kp.interpolation = interp
            if interp == "BEZIER":
                kp.handle_left_type = "AUTO_CLAMPED"
                kp.handle_right_type = "AUTO_CLAMPED"


def _clear_object_anim(obj: bpy.types.Object):
    if obj.animation_data:
        obj.animation_data_clear()


def _key_transform(obj: bpy.types.Object, frame: int):
    obj.keyframe_insert(data_path="location", frame=frame)
    obj.keyframe_insert(data_path="rotation_euler", frame=frame)
    obj.keyframe_insert(data_path="scale", frame=frame)


def _push_action_to_nla(obj: bpy.types.Object, track_name: str, action: bpy.types.Action, frame_end: int):
    ad = obj.animation_data
    if ad is None:
        ad = obj.animation_data_create()
    track = ad.nla_tracks.new()
    track.name = track_name
    strip = track.strips.new(name=track_name, start=0, action=action)
    strip.action_frame_start = 0
    strip.action_frame_end = frame_end
    strip.frame_start = 0
    strip.frame_end = frame_end
    ad.action = None


def _capture_gift_rest_poses(gift_parts: dict) -> dict:
    """Capture original frame-0 rest locations so multiple animation setups stay exact."""
    poses = {
        "bow": tuple(gift_parts["bow"].location),
        "lid": tuple(gift_parts["lid"].location),
        "bottom": tuple(gift_parts["bottom"].location),
        "walls": {k: tuple(w.location) for k, w in gift_parts["walls"].items()},
    }
    return poses


def _compute_settle_z(x: float, y: float) -> float:
    """
    Compute realistic landing Z height for a snowflake settling at (x, y) inside the dome:
    lands softly on the Christmas tree, Frauenkirche roof, Neues Rathaus roof,
    Christkindlmarkt stall roofs, or the sculpted Marienplatz snow ground!
    """
    # Base snow ground height (matches build_snow_ground terrain)
    r = math.sqrt(x * x + y * y)
    frac = min(1.0, r / 0.0655)
    ang = math.atan2(y, x)
    drift = 0.0
    if frac > 0.55:
        drift += 0.0038 * ((frac - 0.55) / 0.45) ** 1.6 * (0.65 + 0.35 * math.sin(ang * 3.0 + 0.7))
    if y > 0.015:
        drift += 0.0018 * min(1.0, (y - 0.015) / 0.04)
    z_ground = GROUND_Z + 0.0022 + drift

    # 1. Christmas tree cone at (-0.014, -0.023), radius ~0.0125
    dt = math.sqrt((x + 0.014) ** 2 + (y + 0.023) ** 2)
    if dt < 0.0125:
        tree_h = 0.008 + (1.0 - dt / 0.0125) * 0.035
        return GROUND_Z + 0.002 + tree_h

    # 2. Frauenkirche nave & steep hipped roof around (-0.022, 0.020)
    dx_f = x + 0.022
    dy_f = y - 0.020
    if abs(dx_f) < 0.0095 and abs(dy_f) < 0.016:
        ridge_factor = max(0.0, 1.0 - abs(dx_f) / 0.0095)
        return GROUND_Z + 0.027 + ridge_factor * 0.016

    # 3. Neues Rathaus main facade & pitched roof around (0.020, 0.018)
    dx_r = x - 0.020
    dy_r = y - 0.018
    if abs(dx_r) < 0.023 and abs(dy_r) < 0.008:
        ridge_factor = max(0.0, 1.0 - abs(dy_r) / 0.008)
        return GROUND_Z + 0.029 + ridge_factor * 0.012

    # 4. Alter Peter tower gallery at (-0.035, -0.017)
    if math.sqrt((x + 0.035) ** 2 + (y + 0.017) ** 2) < 0.007:
        return GROUND_Z + 0.038

    # 5. Munich Altstadt townhouses around perimeter
    houses = [
        (-0.043, 0.004, 0.026), (-0.036, 0.034, 0.025), (-0.004, 0.038, 0.029),
        ( 0.031, 0.036, 0.026), ( 0.044, 0.010, 0.027), ( 0.041, -0.016, 0.024),
    ]
    for hx, hy, hh in houses:
        if math.sqrt((x - hx) ** 2 + (y - hy) ** 2) < 0.0085:
            return GROUND_Z + hh

    # 6. Christkindlmarkt stalls snow roofs
    stalls = [(0.022, -0.015), (0.029, -0.001), (-0.020, -0.002), (0.009, -0.031)]
    for sx, sy in stalls:
        if math.sqrt((x - sx) ** 2 + (y - sy) ** 2) < 0.0078:
            return GROUND_Z + 0.0165

    return z_ground


def _generate_flake_params(snowflakes: list) -> list:
    """Deterministic per-snowflake physics parameters shared across GLB and USDZ."""
    rng = random.Random(2028)
    safe_r = GLOBE_RADIUS - 0.0085
    params = []

    for idx, flake in enumerate(snowflakes):
        base_scale = flake.scale[0]
        # Starting position in upper/mid dome for lively swirl
        r_start = rng.uniform(0.006, safe_r * 0.84)
        z_ceiling = GLOBE_CENTER_Z + math.sqrt(max(1e-6, safe_r * safe_r - r_start * r_start)) - 0.005
        z_start = rng.uniform(GROUND_Z + 0.035, max(GROUND_Z + 0.045, z_ceiling))
        angle0 = rng.uniform(0.0, 2.0 * math.pi)

        # Landing position inside the walkable snow ground radius (<= 0.059 m)
        r_land = rng.uniform(0.004, 0.058)
        angle_land = angle0 + rng.uniform(1.4, 3.6) * (1.0 if idx % 2 == 0 else -1.0)
        x_land = r_land * math.cos(angle_land)
        y_land = r_land * math.sin(angle_land)
        z_land = _compute_settle_z(x_land, y_land)

        swirl_dir = 1.0 if (idx % 2 == 0) else -1.0
        swirl_turns = rng.uniform(1.2, 2.6) * swirl_dir
        wobble_amp = rng.uniform(0.002, 0.0065)
        wobble_phase = rng.uniform(0.0, 2.0 * math.pi)
        # Staggered settle fraction [0.55 .. 0.96] of the snowfall duration
        settle_frac = rng.uniform(0.55, 0.96)

        params.append({
            "flake": flake,
            "base_scale": base_scale,
            "r_start": r_start,
            "z_start": z_start,
            "angle0": angle0,
            "r_land": r_land,
            "angle_land": angle_land,
            "x_land": x_land,
            "y_land": y_land,
            "z_land": z_land,
            "swirl_turns": swirl_turns,
            "wobble_amp": wobble_amp,
            "wobble_phase": wobble_phase,
            "settle_frac": settle_frac,
        })
    return params


def _keyframe_gift_unwrap_action(gift_parts: dict, rest_poses: dict, end_frame: int, action_suffix: str) -> dict:
    """Keyframe the luxury present unwrap (0..135) and hold hidden through end_frame."""
    actions = {}
    fold_rotations = {
        "Front": (math.radians(90.0), 0.0, 0.0),
        "Back":  (math.radians(-90.0), 0.0, 0.0),
        "Left":  (0.0, math.radians(-90.0), 0.0),
        "Right": (0.0, math.radians(90.0), 0.0),
    }

    # 1. Bow & Tag (0..30 hold, 30..66 lift, twist & vanish)
    bow = gift_parts["bow"]
    act_bow = bpy.data.actions.new(f"GiftBox_GoldBow_{action_suffix}")
    bow.animation_data_create().action = act_bow
    b0 = rest_poses["bow"]
    bow.location = b0
    bow.rotation_euler = (0.0, 0.0, 0.0)
    bow.scale = (1.0, 1.0, 1.0)
    _key_transform(bow, 0)
    _key_transform(bow, 30)

    bow.location = (b0[0], b0[1], b0[2] + 0.055)
    bow.rotation_euler = (0.0, 0.0, math.radians(35.0))
    bow.scale = (1.08, 1.08, 1.08)
    _key_transform(bow, 44)

    bow.location = (b0[0], b0[1], b0[2] + 0.145)
    bow.rotation_euler = (0.0, 0.0, math.radians(95.0))
    bow.scale = (0.0001, 0.0001, 0.0001)
    _key_transform(bow, 66)
    if end_frame > 66:
        _key_transform(bow, end_frame)
    _set_action_interp(act_bow, "BEZIER")
    actions[bow] = act_bow

    # 2. Lid (0..60 hold, 60..96 lift & vanish)
    lid = gift_parts["lid"]
    act_lid = bpy.data.actions.new(f"GiftBox_Lid_{action_suffix}")
    lid.animation_data_create().action = act_lid
    l0 = rest_poses["lid"]
    lid.location = l0
    lid.rotation_euler = (0.0, 0.0, 0.0)
    lid.scale = (1.0, 1.0, 1.0)
    _key_transform(lid, 0)
    _key_transform(lid, 60)

    lid.location = (0.0, 0.0, l0[2] + 0.085)
    lid.rotation_euler = (math.radians(-6.0), math.radians(5.0), math.radians(8.0))
    lid.scale = (0.95, 0.95, 0.95)
    _key_transform(lid, 76)

    lid.location = (0.0, 0.0, l0[2] + 0.185)
    lid.rotation_euler = (math.radians(-14.0), math.radians(10.0), math.radians(18.0))
    lid.scale = (0.0001, 0.0001, 0.0001)
    _key_transform(lid, 96)
    if end_frame > 96:
        _key_transform(lid, end_frame)
    _set_action_interp(act_lid, "BEZIER")
    actions[lid] = act_lid

    # 3. Four Hinged Walls (0..66 hold, 66..105 fold 90 deg, 105..135 tuck & vanish)
    for wname, wall in gift_parts["walls"].items():
        act_w = bpy.data.actions.new(f"GiftBox_Wall_{wname}_{action_suffix}")
        wall.animation_data_create().action = act_w
        w0 = rest_poses["walls"][wname]
        wall.location = w0
        wall.rotation_euler = (0.0, 0.0, 0.0)
        wall.scale = (1.0, 1.0, 1.0)
        _key_transform(wall, 0)
        _key_transform(wall, 66)

        wall.location = w0
        wall.rotation_euler = fold_rotations[wname]
        wall.scale = (1.0, 1.0, 1.0)
        _key_transform(wall, 105)

        wall.location = (0.0, 0.0, 0.001)
        wall.rotation_euler = fold_rotations[wname]
        wall.scale = (0.0001, 0.0001, 0.0001)
        _key_transform(wall, 135)
        if end_frame > 135:
            _key_transform(wall, end_frame)
        _set_action_interp(act_w, "BEZIER")
        actions[wall] = act_w

    # 4. Bottom Pad (0..105 hold, 105..135 shrink beneath walnut base)
    bottom = gift_parts["bottom"]
    act_bot = bpy.data.actions.new(f"GiftBox_Bottom_{action_suffix}")
    bottom.animation_data_create().action = act_bot
    bottom.location = rest_poses["bottom"]
    bottom.rotation_euler = (0.0, 0.0, 0.0)
    bottom.scale = (1.0, 1.0, 1.0)
    _key_transform(bottom, 0)
    _key_transform(bottom, 105)

    bottom.location = (0.0, 0.0, 0.0005)
    bottom.scale = (0.0001, 0.0001, 0.0001)
    _key_transform(bottom, 135)
    if end_frame > 135:
        _key_transform(bottom, end_frame)
    _set_action_interp(act_bot, "BEZIER")
    actions[bottom] = act_bot

    return actions


def _keyframe_gift_hidden_action(gift_parts: dict, end_frame: int, action_suffix: str) -> dict:
    """Keep all present parts permanently hidden inside the walnut base for the Snowfall clip.
    Uses a tiny-but-non-trivial scale pulse (0.0001 -> 0.0015 -> 0.0001, max 0.36 mm inside the
    opaque walnut base) so glTF export_optimize_animation_size NEVER strips the scale channels
    (if stripped, Three.js/<model-viewer> falls back to rest scale 1.0 and pops the box back in!)."""
    actions = {}
    all_parts = [gift_parts["bow"], gift_parts["lid"], gift_parts["bottom"]] + list(gift_parts["walls"].values())
    mid_frame = max(2, end_frame // 2)
    for obj in all_parts:
        act = bpy.data.actions.new(f"{obj.name}_{action_suffix}")
        obj.animation_data_create().action = act
        obj.location = (0.0, 0.0, 0.0005)
        obj.rotation_euler = (0.0, 0.0, 0.0)
        obj.scale = (0.0001, 0.0001, 0.0001)
        _key_transform(obj, 0)
        obj.location = (0.0, 0.0, 0.0006)
        obj.scale = (0.0015, 0.0015, 0.0015)
        _key_transform(obj, mid_frame)
        obj.location = (0.0, 0.0, 0.0005)
        obj.scale = (0.0001, 0.0001, 0.0001)
        _key_transform(obj, end_frame)
        _set_action_interp(act, "LINEAR")
        actions[obj] = act
    return actions


def _sample_swirl_and_settle(p: dict, u_fall: float, safe_r: float):
    """
    Evaluate snowflake position at normalized snowfall progress u_fall in [0..1].
    Starts swirling briskly in upper/mid dome, then gradually decelerates and settles
    softly onto (x_land, y_land, z_land) by u_fall = p['settle_frac'].
    """
    sf = p["settle_frac"]
    if u_fall >= sf:
        return (p["x_land"], p["y_land"], p["z_land"])

    t = u_fall / sf  # 0.0 (start) -> 1.0 (settled)
    # Smooth ease-out swirl damping: brisk at start, gently comes to rest
    ease_t = 1.0 - (1.0 - t) ** 2.2
    # Vertical descent with gentle upward buoyancy lift at the very beginning (shake burst!)
    burst_lift = 0.012 * math.sin(min(1.0, t * 4.5) * math.pi) * (1.0 - t)
    z = p["z_start"] * (1.0 - ease_t) + p["z_land"] * ease_t + burst_lift
    z = max(p["z_land"], min(GLOBE_CENTER_Z + safe_r - 0.004, z))

    # Radius blends from start orbit to landing radius + damped wobble
    wobble = p["wobble_amp"] * (1.0 - t) ** 1.5 * math.sin(2.0 * math.pi * 3.0 * t + p["wobble_phase"])
    r_target = p["r_start"] * (1.0 - ease_t) + p["r_land"] * ease_t + wobble
    max_r_here = math.sqrt(max(1e-6, safe_r * safe_r - (z - GLOBE_CENTER_Z) ** 2)) - 0.003
    r_cur = max(0.002, min(r_target, max_r_here))

    # Angle spirals smoothly into angle_land as swirl energy decays
    remaining = (1.0 - ease_t)
    ang = p["angle_land"] - p["swirl_turns"] * 2.0 * math.pi * remaining
    return (r_cur * math.cos(ang), r_cur * math.sin(ang), z)


def setup_glb_nla_animations(scene_handles: dict):
    """
    Build TWO named NLA animation tracks across all animated objects for glTF (.glb):
      1. 'Unwrap'   (0..135, 4.5s): Present unwraps while snow bursts into swirl.
      2. 'Snowfall' (0..600, 20.0s): Present hidden; snow swirls briskly and settles on ground/roofs/tree.
    """
    scene = bpy.context.scene
    scene.render.fps = FPS
    scene.frame_start = 0
    scene.frame_end = SNOWFALL_END

    gift_parts = scene_handles["gift_parts"]
    snowflakes = scene_handles["snowflakes"]
    rest_poses = scene_handles.setdefault("gift_rest_poses", _capture_gift_rest_poses(gift_parts))
    flake_params = scene_handles.setdefault("flake_params", _generate_flake_params(snowflakes))

    # Clear any prior animation data
    all_gift = [gift_parts["bow"], gift_parts["lid"], gift_parts["bottom"]] + list(gift_parts["walls"].values())
    for obj in all_gift + snowflakes:
        _clear_object_anim(obj)

    # --- Track 1 (bottom): 'Snowfall' (0..600 = 20.0s) ---
    gift_hidden_acts = _keyframe_gift_hidden_action(gift_parts, SNOWFALL_END, "Snowfall")
    for obj, act in gift_hidden_acts.items():
        _push_action_to_nla(obj, "Snowfall", act, SNOWFALL_END)

    safe_r = GLOBE_RADIUS - 0.0085
    # Sparse keyframes every 30 frames (21 samples max over 20s -> compact & silky smooth for 460 flakes)
    snow_frames = list(range(0, SNOWFALL_END + 1, 30))
    for p in flake_params:
        flake = p["flake"]
        act = bpy.data.actions.new(f"{flake.name}_Snowfall")
        flake.animation_data_create().action = act
        sc = p["base_scale"]
        settled = False
        for f in snow_frames:
            u_fall = f / float(SNOWFALL_END)
            if u_fall >= p["settle_frac"]:
                if not settled:
                    # Insert exact settle frame + final hold frame (sparse!)
                    f_settle = min(SNOWFALL_END, int(round(p["settle_frac"] * SNOWFALL_END)))
                    flake.location = (p["x_land"], p["y_land"], p["z_land"])
                    flake.scale = (sc, sc, sc)
                    flake.keyframe_insert(data_path="location", frame=f_settle)
                    flake.keyframe_insert(data_path="scale", frame=f_settle)
                    settled = True
                continue
            loc = _sample_swirl_and_settle(p, u_fall, safe_r)
            flake.location = loc
            flake.scale = (sc, sc, sc)
            flake.keyframe_insert(data_path="location", frame=f)
            flake.keyframe_insert(data_path="scale", frame=f)

        # Final hold keyframe at SNOWFALL_END
        flake.location = (p["x_land"], p["y_land"], p["z_land"])
        flake.scale = (sc, sc, sc)
        flake.keyframe_insert(data_path="location", frame=SNOWFALL_END)
        flake.keyframe_insert(data_path="scale", frame=SNOWFALL_END)
        _set_action_interp(act, "LINEAR")
        _push_action_to_nla(flake, "Snowfall", act, SNOWFALL_END)

    # --- Track 2 (top): 'Unwrap' (0..135 = 4.5s) so Frame 0 rest pose shows closed wrapped gift box! ---
    gift_unwrap_acts = _keyframe_gift_unwrap_action(gift_parts, rest_poses, UNWRAP_END, "Unwrap")
    for obj, act in gift_unwrap_acts.items():
        _push_action_to_nla(obj, "Unwrap", act, UNWRAP_END)

    unwrap_snow_frames = [0, 34, 68, 102, 135]
    for idx, p in enumerate(flake_params):
        flake = p["flake"]
        act = bpy.data.actions.new(f"{flake.name}_Unwrap")
        flake.animation_data_create().action = act
        sc = p["base_scale"]
        for f in unwrap_snow_frames:
            u = f / float(UNWRAP_END)
            # Lively swirl burst during unwrap leading seamlessly into Snowfall frame 0!
            ang = p["angle_land"] - p["swirl_turns"] * 2.0 * math.pi * (1.0 + 0.35 * (1.0 - u))
            z = p["z_start"] - 0.015 * (1.0 - u) * math.cos(u * math.pi)
            z = max(GROUND_Z + 0.012, min(GLOBE_CENTER_Z + safe_r - 0.005, z))
            max_r_here = math.sqrt(max(1e-6, safe_r * safe_r - (z - GLOBE_CENTER_Z) ** 2)) - 0.003
            r_cur = min(p["r_start"], max(0.003, max_r_here))
            flake.location = (r_cur * math.cos(ang), r_cur * math.sin(ang), z)
            flake.scale = (sc, sc, sc)
            flake.keyframe_insert(data_path="location", frame=f)
            flake.keyframe_insert(data_path="scale", frame=f)
        _set_action_interp(act, "LINEAR")
        _push_action_to_nla(flake, "Unwrap", act, UNWRAP_END)

    scene.frame_set(0)
    print("[ANIM] Configured dual NLA tracks for GLB: 'Unwrap' (0..135) and 'Snowfall' (0..600).")


def setup_usdz_single_timeline(scene_handles: dict):
    """
    Build a single continuous 30-second timeline (0..900 at 30 fps) for USDZ:
      * 0..135   (0.0-4.5s):  Present unwraps once; snowflakes burst into swirl.
      * 135..780 (4.5-26.0s): Snowflakes swirl briskly, then gradually drift down & settle.
      * 780..900 (26.0-30.0s): Calm settled snow scene (sparse keyframes for compact USDZ).
    """
    scene = bpy.context.scene
    scene.render.fps = FPS
    scene.frame_start = 0
    scene.frame_end = USDZ_END

    gift_parts = scene_handles["gift_parts"]
    snowflakes = scene_handles["snowflakes"]
    rest_poses = scene_handles.setdefault("gift_rest_poses", _capture_gift_rest_poses(gift_parts))
    flake_params = scene_handles.setdefault("flake_params", _generate_flake_params(snowflakes))

    all_gift = [gift_parts["bow"], gift_parts["lid"], gift_parts["bottom"]] + list(gift_parts["walls"].values())
    for obj in all_gift + snowflakes:
        _clear_object_anim(obj)

    # 1. Present unwraps 0..135 and stays hidden through 900
    _keyframe_gift_unwrap_action(gift_parts, rest_poses, USDZ_END, "USDZ")

    # 2. Snowflakes swirl during unwrap (0..135), then swirl & settle (135..780), then hold calm (780..900)
    safe_r = GLOBE_RADIUS - 0.0085
    usdz_fall_start = 135
    usdz_fall_end = 780
    fall_span = float(usdz_fall_end - usdz_fall_start)
    sample_frames = [0, 45, 90, 135] + list(range(170, usdz_fall_end + 1, 35))

    for p in flake_params:
        flake = p["flake"]
        act = bpy.data.actions.new(f"{flake.name}_USDZ")
        flake.animation_data_create().action = act
        sc = p["base_scale"]
        settled = False

        for f in sample_frames:
            if f < usdz_fall_start:
                u = f / float(usdz_fall_start)
                ang = p["angle_land"] - p["swirl_turns"] * 2.0 * math.pi * (1.0 + 0.35 * (1.0 - u))
                z = p["z_start"] - 0.015 * (1.0 - u) * math.cos(u * math.pi)
                z = max(GROUND_Z + 0.012, min(GLOBE_CENTER_Z + safe_r - 0.005, z))
                max_r_here = math.sqrt(max(1e-6, safe_r * safe_r - (z - GLOBE_CENTER_Z) ** 2)) - 0.003
                r_cur = min(p["r_start"], max(0.003, max_r_here))
                flake.location = (r_cur * math.cos(ang), r_cur * math.sin(ang), z)
                flake.scale = (sc, sc, sc)
                flake.keyframe_insert(data_path="location", frame=f)
                flake.keyframe_insert(data_path="scale", frame=f)
            else:
                u_fall = (f - usdz_fall_start) / fall_span
                if u_fall >= p["settle_frac"]:
                    if not settled:
                        f_settle = min(usdz_fall_end, int(round(usdz_fall_start + p["settle_frac"] * fall_span)))
                        flake.location = (p["x_land"], p["y_land"], p["z_land"])
                        flake.scale = (sc, sc, sc)
                        flake.keyframe_insert(data_path="location", frame=f_settle)
                        flake.keyframe_insert(data_path="scale", frame=f_settle)
                        settled = True
                    continue
                loc = _sample_swirl_and_settle(p, u_fall, safe_r)
                flake.location = loc
                flake.scale = (sc, sc, sc)
                flake.keyframe_insert(data_path="location", frame=f)
                flake.keyframe_insert(data_path="scale", frame=f)

        # Hold calm settled snow through frame 900 (30.0s)
        flake.location = (p["x_land"], p["y_land"], p["z_land"])
        flake.scale = (sc, sc, sc)
        flake.keyframe_insert(data_path="location", frame=USDZ_END)
        flake.keyframe_insert(data_path="scale", frame=USDZ_END)
        _set_action_interp(act, "LINEAR")

    scene.frame_set(0)
    print("[ANIM] Configured single 30s timeline (0..900) for USDZ export.")
