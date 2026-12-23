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
USDZ_FPS = 10         # 10 fps natively interpolated at 60/120Hz by RealityKit/Quick Look
USDZ_END = 600        # 60.0s at 10 fps (compact ~13.5MB USDZ with full 60s continuous snow!)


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

    # 6. Christkindlmarkt stalls snow roofs (3 stalls; front-center cleared for Family Rogers)
    stalls = [(0.022, -0.015), (0.029, -0.001), (-0.020, -0.002)]
    for sx, sy in stalls:
        if math.sqrt((x - sx) ** 2 + (y - sy) ** 2) < 0.0078:
            return GROUND_Z + 0.0165

    return z_ground


def _generate_flake_params(snowflakes: list) -> list:
    """
    Deterministic fluid-vortex & clumping snowflake parameters shared across GLB and USDZ.
    ~68% of flakes are organized into 42 natural snow clusters/wisps (3-9 flakes per cluster)
    that swirl together through coherent convective eddies and gradually disperse/settle;
    ~32% are independent fluttering snow-dust stragglers.
    """
    rng = random.Random(2029)
    safe_r = GLOBE_RADIUS - 0.0085

    # Build 42 coherent snow clusters (organic clumping + fluid vortex ribbons)
    num_clusters = 42
    clusters = []
    for c_idx in range(num_clusters):
        r_start = rng.uniform(0.010, safe_r * 0.80)
        z_ceil = GLOBE_CENTER_Z + math.sqrt(max(1e-6, safe_r * safe_r - r_start * r_start)) - 0.008
        z_start = rng.uniform(GROUND_Z + 0.042, max(GROUND_Z + 0.052, z_ceil))
        angle0 = rng.uniform(0.0, 2.0 * math.pi)

        r_land = rng.uniform(0.006, 0.056)
        # Coherent dominant counter-clockwise fluid vortex with natural variance
        vortex_turns = rng.uniform(1.8, 3.6) * (1.0 if c_idx % 5 != 0 else -0.75)
        angle_land = angle0 + vortex_turns * 2.0 * math.pi * 0.45 + rng.uniform(-0.8, 0.8)

        # Secondary turbulent eddy parameters shared across the cluster
        eddy_amp = rng.uniform(0.006, 0.015)
        eddy_freq = rng.uniform(1.6, 3.2)
        eddy_phase = rng.uniform(0.0, 2.0 * math.pi)
        updraft_amp = rng.uniform(0.006, 0.016)
        settle_frac = rng.uniform(0.56, 0.92)
        # Heavier clumps settle slightly faster than wispy dust clusters
        is_plump_clump = (c_idx % 3 == 0)

        clusters.append({
            "r_start": r_start,
            "z_start": z_start,
            "angle0": angle0,
            "r_land": r_land,
            "angle_land": angle_land,
            "vortex_turns": vortex_turns,
            "eddy_amp": eddy_amp,
            "eddy_freq": eddy_freq,
            "eddy_phase": eddy_phase,
            "updraft_amp": updraft_amp,
            "settle_frac": settle_frac,
            "is_plump_clump": is_plump_clump,
        })

    params = []
    n_clustered = int(len(snowflakes) * 0.68)

    for idx, flake in enumerate(snowflakes):
        base_scale = flake.scale[0]
        if idx < n_clustered:
            cl = clusters[idx % num_clusters]
            # Tight organic clump offset around the cluster's swirling center
            clump_r_off = rng.uniform(-0.0055, 0.0055)
            clump_ang_off = rng.uniform(-0.18, 0.18)
            clump_z_off = rng.uniform(-0.0060, 0.0060)

            r_start = max(0.005, min(safe_r * 0.85, cl["r_start"] + clump_r_off))
            z_start = max(GROUND_Z + 0.028, min(GLOBE_CENTER_Z + safe_r - 0.006, cl["z_start"] + clump_z_off))
            angle0 = cl["angle0"] + clump_ang_off
            r_land = max(0.004, min(0.058, cl["r_land"] + rng.uniform(-0.007, 0.007)))
            angle_land = cl["angle_land"] + rng.uniform(-0.24, 0.24)
            x_land = r_land * math.cos(angle_land)
            y_land = r_land * math.sin(angle_land)
            z_land = _compute_settle_z(x_land, y_land)

            swirl_turns = cl["vortex_turns"] + rng.uniform(-0.14, 0.14)
            eddy_amp = cl["eddy_amp"] * rng.uniform(0.88, 1.12)
            eddy_freq = cl["eddy_freq"]
            eddy_phase = cl["eddy_phase"] + rng.uniform(-0.22, 0.22)
            updraft_amp = cl["updraft_amp"] * rng.uniform(0.85, 1.15)
            flutter_amp = rng.uniform(0.0018, 0.0042)
            flutter_phase = rng.uniform(0.0, 2.0 * math.pi)
            settle_frac = max(0.48, min(0.96, cl["settle_frac"] + rng.uniform(-0.04, 0.04)))
            if cl["is_plump_clump"]:
                base_scale = min(1.85, base_scale * rng.uniform(1.10, 1.32))
        else:
            # Independent fine sparkling stragglers dancing lazily in upper eddies
            r_start = rng.uniform(0.006, safe_r * 0.84)
            z_ceil = GLOBE_CENTER_Z + math.sqrt(max(1e-6, safe_r * safe_r - r_start * r_start)) - 0.005
            z_start = rng.uniform(GROUND_Z + 0.036, max(GROUND_Z + 0.046, z_ceil))
            angle0 = rng.uniform(0.0, 2.0 * math.pi)
            r_land = rng.uniform(0.004, 0.058)
            swirl_turns = rng.uniform(1.5, 3.4) * (1.0 if idx % 4 != 0 else -1.0)
            angle_land = angle0 + swirl_turns * 2.0 * math.pi * 0.4 + rng.uniform(-1.0, 1.0)
            x_land = r_land * math.cos(angle_land)
            y_land = r_land * math.sin(angle_land)
            z_land = _compute_settle_z(x_land, y_land)

            eddy_amp = rng.uniform(0.005, 0.013)
            eddy_freq = rng.uniform(1.8, 3.6)
            eddy_phase = rng.uniform(0.0, 2.0 * math.pi)
            updraft_amp = rng.uniform(0.005, 0.014)
            flutter_amp = rng.uniform(0.0025, 0.0055)
            flutter_phase = rng.uniform(0.0, 2.0 * math.pi)
            settle_frac = rng.uniform(0.68, 0.98)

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
            "eddy_amp": eddy_amp,
            "eddy_freq": eddy_freq,
            "eddy_phase": eddy_phase,
            "updraft_amp": updraft_amp,
            "flutter_amp": flutter_amp,
            "flutter_phase": flutter_phase,
            "settle_frac": settle_frac,
        })
    return params


def _keyframe_gift_unwrap_action(gift_parts: dict, rest_poses: dict, end_frame: int, action_suffix: str, fps: int = FPS) -> dict:
    """Keyframe the luxury present unwrap (0..4.5s) and hold hidden through end_frame."""
    actions = {}
    s = fps / 30.0  # Scale frame numbers cleanly for 30 fps (GLB) or 15 fps (USDZ)
    f_bow_start = int(round(30 * s))
    f_bow_mid = int(round(44 * s))
    f_bow_end = int(round(66 * s))
    f_lid_start = int(round(60 * s))
    f_lid_mid = int(round(76 * s))
    f_lid_end = int(round(96 * s))
    f_wall_start = int(round(66 * s))
    f_wall_mid = int(round(105 * s))
    f_wall_end = int(round(135 * s))

    fold_rotations = {
        "Front": (math.radians(90.0), 0.0, 0.0),
        "Back":  (math.radians(-90.0), 0.0, 0.0),
        "Left":  (0.0, math.radians(-90.0), 0.0),
        "Right": (0.0, math.radians(90.0), 0.0),
    }

    # 1. Bow & Tag
    bow = gift_parts["bow"]
    act_bow = bpy.data.actions.new(f"GiftBox_GoldBow_{action_suffix}")
    bow.animation_data_create().action = act_bow
    b0 = rest_poses["bow"]
    bow.location = b0
    bow.rotation_euler = (0.0, 0.0, 0.0)
    bow.scale = (1.0, 1.0, 1.0)
    _key_transform(bow, 0)
    _key_transform(bow, f_bow_start)

    bow.location = (b0[0], b0[1], b0[2] + 0.055)
    bow.rotation_euler = (0.0, 0.0, math.radians(35.0))
    bow.scale = (1.08, 1.08, 1.08)
    _key_transform(bow, f_bow_mid)

    bow.location = (b0[0], b0[1], b0[2] + 0.145)
    bow.rotation_euler = (0.0, 0.0, math.radians(95.0))
    bow.scale = (0.0001, 0.0001, 0.0001)
    _key_transform(bow, f_bow_end)
    if end_frame > f_bow_end:
        _key_transform(bow, end_frame)
    _set_action_interp(act_bow, "BEZIER")
    actions[bow] = act_bow

    # 2. Lid
    lid = gift_parts["lid"]
    act_lid = bpy.data.actions.new(f"GiftBox_Lid_{action_suffix}")
    lid.animation_data_create().action = act_lid
    l0 = rest_poses["lid"]
    lid.location = l0
    lid.rotation_euler = (0.0, 0.0, 0.0)
    lid.scale = (1.0, 1.0, 1.0)
    _key_transform(lid, 0)
    _key_transform(lid, f_lid_start)

    lid.location = (0.0, 0.0, l0[2] + 0.085)
    lid.rotation_euler = (math.radians(-6.0), math.radians(5.0), math.radians(8.0))
    lid.scale = (0.95, 0.95, 0.95)
    _key_transform(lid, f_lid_mid)

    lid.location = (0.0, 0.0, l0[2] + 0.185)
    lid.rotation_euler = (math.radians(-14.0), math.radians(10.0), math.radians(18.0))
    lid.scale = (0.0001, 0.0001, 0.0001)
    _key_transform(lid, f_lid_end)
    if end_frame > f_lid_end:
        _key_transform(lid, end_frame)
    _set_action_interp(act_lid, "BEZIER")
    actions[lid] = act_lid

    # 3. Four Hinged Walls
    for wname, wall in gift_parts["walls"].items():
        act_w = bpy.data.actions.new(f"GiftBox_Wall_{wname}_{action_suffix}")
        wall.animation_data_create().action = act_w
        w0 = rest_poses["walls"][wname]
        wall.location = w0
        wall.rotation_euler = (0.0, 0.0, 0.0)
        wall.scale = (1.0, 1.0, 1.0)
        _key_transform(wall, 0)
        _key_transform(wall, f_wall_start)

        wall.location = w0
        wall.rotation_euler = fold_rotations[wname]
        wall.scale = (1.0, 1.0, 1.0)
        _key_transform(wall, f_wall_mid)

        wall.location = (0.0, 0.0, 0.001)
        wall.rotation_euler = fold_rotations[wname]
        wall.scale = (0.0001, 0.0001, 0.0001)
        _key_transform(wall, f_wall_end)
        if end_frame > f_wall_end:
            _key_transform(wall, end_frame)
        _set_action_interp(act_w, "BEZIER")
        actions[wall] = act_w

    # 4. Bottom Pad
    bottom = gift_parts["bottom"]
    act_bot = bpy.data.actions.new(f"GiftBox_Bottom_{action_suffix}")
    bottom.animation_data_create().action = act_bot
    bottom.location = rest_poses["bottom"]
    bottom.rotation_euler = (0.0, 0.0, 0.0)
    bottom.scale = (1.0, 1.0, 1.0)
    _key_transform(bottom, 0)
    _key_transform(bottom, f_wall_mid)

    bottom.location = (0.0, 0.0, 0.0005)
    bottom.scale = (0.0001, 0.0001, 0.0001)
    _key_transform(bottom, f_wall_end)
    if end_frame > f_wall_end:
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
    Evaluate realistic fluid-vortex snowflake position at normalized progress u_fall in [0..1].
    Combines:
      1. Fast initial liquid-shake swirl vortex that smoothly decays via viscous drag
      2. Coherent convective turbulent eddies shared across snow clumps (organic ribbons & billowing)
      3. Buoyant updraft gusts + gentle leaf-like lateral flutter before landing softly on roofs/tree/ground
    """
    sf = p["settle_frac"]
    if u_fall >= sf:
        return (p["x_land"], p["y_land"], p["z_land"])

    t = u_fall / sf  # 0.0 (brisk fluid swirl) -> 1.0 (settled)
    # Viscous fluid drag damping: fast swirl initially, leisurely settling tail
    ease_t = 1.0 - (1.0 - t) ** 2.35
    turb_env = (1.0 - t) ** 1.45

    # Buoyant shake updraft + convective eddy vertical wave
    burst_lift = p["updraft_amp"] * math.sin(min(1.0, t * 3.8) * math.pi) * (1.0 - t)
    eddy_z = (p["eddy_amp"] * 0.65) * turb_env * math.sin(2.0 * math.pi * p["eddy_freq"] * t + p["eddy_phase"])
    z = p["z_start"] * (1.0 - ease_t) + p["z_land"] * ease_t + burst_lift + eddy_z
    z = max(p["z_land"], min(GLOBE_CENTER_Z + safe_r - 0.004, z))

    # Coherent radial vortex breathing + individual leaf-like flutter
    eddy_r = p["eddy_amp"] * turb_env * math.cos(2.0 * math.pi * p["eddy_freq"] * t + p["eddy_phase"])
    flutter = p["flutter_amp"] * ((1.0 - t) ** 1.2) * math.sin(2.0 * math.pi * 4.5 * t + p["flutter_phase"])
    r_target = p["r_start"] * (1.0 - ease_t) + p["r_land"] * ease_t + eddy_r + flutter
    max_r_here = math.sqrt(max(1e-6, safe_r * safe_r - (z - GLOBE_CENTER_Z) ** 2)) - 0.003
    r_cur = max(0.002, min(r_target, max_r_here))

    # Swirling fluid angle + local eddy angular curl
    remaining = 1.0 - ease_t
    ang_eddy = 0.28 * turb_env * math.sin(2.0 * math.pi * (p["eddy_freq"] * 0.85) * t + p["eddy_phase"])
    ang = p["angle_land"] - p["swirl_turns"] * 2.0 * math.pi * remaining + ang_eddy
    return (r_cur * math.cos(ang), r_cur * math.sin(ang), z)


def _keyframe_family_waving(family_arms: list, start_frame: int, end_frame: int, action_suffix: str, push_nla_track: str | None = None, fps: int = FPS):
    """Animate the 4 tiny Family Rogers figures waving warmly toward the camera."""
    if not family_arms:
        return
    step = max(3, int(round(fps / 5.0)))  # 5 Hz sampling -> super smooth waving with minimal keyframes
    frames = list(range(start_frame, end_frame + 1, step))
    if frames[-1] != end_frame:
        frames.append(end_frame)

    for info in family_arms:
        obj = info["obj"]
        yaw = info["base_yaw"]
        phase = info["phase"]
        freq = info["freq"]
        act = bpy.data.actions.new(f"{obj.name}_{action_suffix}")
        if obj.animation_data is None:
            obj.animation_data_create()
        obj.animation_data.action = act

        for f in frames:
            t_sec = f / float(fps)
            # Friendly lively wave modulated by a gentle natural pause envelope (waves in 4-5s bursts)
            burst = 0.45 + 0.55 * math.sin(2.0 * math.pi * 0.14 * t_sec + phase)
            wave_deg = 22.0 + 20.0 * burst * math.sin(2.0 * math.pi * freq * t_sec + phase)
            # Subtle forward-back hand tilt for natural charm
            pitch_deg = 5.0 * math.cos(2.0 * math.pi * freq * t_sec + phase)
            obj.rotation_euler = (math.radians(pitch_deg), math.radians(wave_deg), yaw)
            obj.keyframe_insert(data_path="rotation_euler", frame=f)

        _set_action_interp(act, "BEZIER")
        if push_nla_track:
            _push_action_to_nla(obj, push_nla_track, act, end_frame)


def setup_glb_nla_animations(scene_handles: dict):
    """
    Build TWO named NLA animation tracks across all animated objects for glTF (.glb):
      1. 'Unwrap'   (0..135, 4.5s): Present unwraps while snow bursts into swirl & family waves.
      2. 'Snowfall' (0..600, 20.0s): Present hidden; clumped snow swirls in turbulent eddies & settles while family waves!
    """
    scene = bpy.context.scene
    scene.render.fps = FPS
    scene.frame_start = 0
    scene.frame_end = SNOWFALL_END

    gift_parts = scene_handles["gift_parts"]
    snowflakes = scene_handles["snowflakes"]
    family_arms = scene_handles.get("family_arms", [])
    rest_poses = scene_handles.setdefault("gift_rest_poses", _capture_gift_rest_poses(gift_parts))
    flake_params = scene_handles.setdefault("flake_params", _generate_flake_params(snowflakes))

    # Clear any prior animation data
    all_gift = [gift_parts["bow"], gift_parts["lid"], gift_parts["bottom"]] + list(gift_parts["walls"].values())
    all_arms = [a["obj"] for a in family_arms]
    for obj in all_gift + snowflakes + all_arms:
        _clear_object_anim(obj)

    # --- Track 1 (bottom): 'Snowfall' (0..600 = 20.0s) ---
    gift_hidden_acts = _keyframe_gift_hidden_action(gift_parts, SNOWFALL_END, "Snowfall")
    for obj, act in gift_hidden_acts.items():
        _push_action_to_nla(obj, "Snowfall", act, SNOWFALL_END)

    _keyframe_family_waving(family_arms, 0, SNOWFALL_END, "Snowfall", push_nla_track="Snowfall")

    safe_r = GLOBE_RADIUS - 0.0085
    # Sample every 20 frames (31 samples over 20s) for silky-smooth turbulent vortex & clumping ribbons
    snow_frames = list(range(0, SNOWFALL_END + 1, 20))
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

    _keyframe_family_waving(family_arms, 0, UNWRAP_END, "Unwrap", push_nla_track="Unwrap")

    unwrap_snow_frames = [0, 27, 54, 81, 108, 135]
    for idx, p in enumerate(flake_params):
        flake = p["flake"]
        act = bpy.data.actions.new(f"{flake.name}_Unwrap")
        flake.animation_data_create().action = act
        sc = p["base_scale"]
        for f in unwrap_snow_frames:
            u = f / float(UNWRAP_END)
            # Lively swirl burst during unwrap leading seamlessly into Snowfall frame 0!
            ang = p["angle_land"] - p["swirl_turns"] * 2.0 * math.pi * (1.0 + 0.42 * (1.0 - u))
            eddy_r = p["eddy_amp"] * math.cos(p["eddy_phase"]) * u
            z = p["z_start"] - 0.016 * (1.0 - u) * math.cos(u * math.pi)
            z = max(GROUND_Z + 0.012, min(GLOBE_CENTER_Z + safe_r - 0.005, z))
            max_r_here = math.sqrt(max(1e-6, safe_r * safe_r - (z - GLOBE_CENTER_Z) ** 2)) - 0.003
            r_cur = min(max(0.003, p["r_start"] + eddy_r), max(0.003, max_r_here))
            flake.location = (r_cur * math.cos(ang), r_cur * math.sin(ang), z)
            flake.scale = (sc, sc, sc)
            flake.keyframe_insert(data_path="location", frame=f)
            flake.keyframe_insert(data_path="scale", frame=f)
        _set_action_interp(act, "LINEAR")
        _push_action_to_nla(flake, "Unwrap", act, UNWRAP_END)

    scene.frame_set(0)
    print("[ANIM] Configured dual NLA tracks for GLB: 'Unwrap' (0..135) and 'Snowfall' (0..600) with fluid clumping & waving family.")


def setup_usdz_single_timeline(scene_handles: dict):
    """
    Build a single continuous 60-second timeline (0..900 at 15 fps, smoothly interpolated
    at 60/120Hz by Apple RealityKit / AR Quick Look) for USDZ:
      * 0..68   (0.0-4.5s):  Present unwraps once; snowflakes burst into swirl; family waves.
      * 68..900 (4.5-60.0s): Continuous swirling, clumping winter snowfall (never freezes!)
                             while Family Rogers waves warmly toward the viewer.
    """
    scene = bpy.context.scene
    scene.render.fps = USDZ_FPS
    scene.frame_start = 0
    scene.frame_end = USDZ_END

    gift_parts = scene_handles["gift_parts"]
    snowflakes = scene_handles["snowflakes"]
    family_arms = scene_handles.get("family_arms", [])
    rest_poses = scene_handles.setdefault("gift_rest_poses", _capture_gift_rest_poses(gift_parts))
    flake_params = scene_handles.setdefault("flake_params", _generate_flake_params(snowflakes))

    all_gift = [gift_parts["bow"], gift_parts["lid"], gift_parts["bottom"]] + list(gift_parts["walls"].values())
    all_arms = [a["obj"] for a in family_arms]
    for obj in all_gift + snowflakes + all_arms:
        _clear_object_anim(obj)

    # 1. Present unwraps 0..68 (0..4.5s) and stays hidden through 900 (60.0s)
    _keyframe_gift_unwrap_action(gift_parts, rest_poses, USDZ_END, "USDZ", fps=USDZ_FPS)

    # 1b. Family Rogers waves warmly throughout the full 60s AR Quick Look timeline
    _keyframe_family_waving(family_arms, 0, USDZ_END, "USDZ", push_nla_track=None, fps=USDZ_FPS)

    # 2. Continuous swirling & clumping snowfall across the full 60s AR Quick Look timeline!
    #    Every flake swirls down through 3 graceful 18.5-second cycles so snow is ALWAYS
    #    visibly falling & swirling in Apple AR Quick Look (with smooth fade-scale wraparound).
    safe_r = GLOBE_RADIUS - 0.0085
    usdz_unwrap_end = int(round(4.5 * USDZ_FPS))  # 45 frames = 4.5s at 10 fps
    cycle_frames = 18.5 * USDZ_FPS                # 185 frames = 18.5s per snowfall drift cycle
    sample_frames = list(range(0, USDZ_END + 1, USDZ_FPS))  # 1 sample/sec -> compact & smooth!
    if sample_frames[-1] != USDZ_END:
        sample_frames.append(USDZ_END)

    for idx, p in enumerate(flake_params):
        flake = p["flake"]
        act = bpy.data.actions.new(f"{flake.name}_USDZ")
        flake.animation_data_create().action = act
        sc = p["base_scale"]
        # Stagger each cluster's cycle phase slightly so the dome is ALWAYS evenly filled with falling snow!
        phase_off = (p["eddy_phase"] / (2.0 * math.pi)) * 0.65

        for f in sample_frames:
            if f <= usdz_unwrap_end:
                u = f / float(usdz_unwrap_end)
                ang = p["angle_land"] - p["swirl_turns"] * 2.0 * math.pi * (1.0 + 0.42 * (1.0 - u))
                eddy_r = p["eddy_amp"] * math.cos(p["eddy_phase"]) * u
                z = p["z_start"] - 0.016 * (1.0 - u) * math.cos(u * math.pi)
                z = max(GROUND_Z + 0.012, min(GLOBE_CENTER_Z + safe_r - 0.005, z))
                max_r_here = math.sqrt(max(1e-6, safe_r * safe_r - (z - GLOBE_CENTER_Z) ** 2)) - 0.003
                r_cur = min(max(0.003, p["r_start"] + eddy_r), max(0.003, max_r_here))
                flake.location = (r_cur * math.cos(ang), r_cur * math.sin(ang), z)
                flake.scale = (sc, sc, sc)
            else:
                # Continuous cyclical swirling snow drift (u_cyc in [0..1))
                u_raw = ((f - usdz_unwrap_end) / cycle_frames + phase_off) % 1.0
                # Softly fade scale to 0.0001 at wraparound (u_raw > 0.92 or < 0.05) so teleport back up is invisible!
                if u_raw < 0.05:
                    s_cur = sc * (0.01 + 0.99 * (u_raw / 0.05))
                elif u_raw > 0.92:
                    s_cur = sc * max(0.001, (1.0 - u_raw) / 0.08)
                else:
                    s_cur = sc
                u_eff = min(0.99, u_raw / 0.92) * p["settle_frac"]
                loc = _sample_swirl_and_settle(p, u_eff, safe_r)
                flake.location = loc
                flake.scale = (s_cur, s_cur, s_cur)

            flake.keyframe_insert(data_path="location", frame=f)
            flake.keyframe_insert(data_path="scale", frame=f)

        _set_action_interp(act, "LINEAR")

    scene.frame_set(0)
    print("[ANIM] Configured 60s continuous snowfall + waving family timeline (0..900 @ 15fps) for USDZ export.")
