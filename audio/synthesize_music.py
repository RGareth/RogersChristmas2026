#!/usr/bin/env python3
"""
Synthesizes an immersive, unmistakably 3D binaural spatial 48-second seamless
Christmas arrangement blending "Stille Nacht" (Silent Night) and "O Tannenbaum"
in F Major (3/4, 90 BPM) for the Munich Christmas Snow Globe.

3D Binaural Soundstage (genuine HRTF ITD up to +-0.65 ms, frequency-dependent
head-shadow ILD low-pass filtering, front/back & elevation pinna cues, early
Marienplatz square reflections, and distance attenuation):
  - Music-box celesta lead: continuous 360-degree orbit around the listener
  - Munich Glockenspiel / Alter Peter cathedral chimes: elevated back-left
    (azimuth ~ -55 deg, elevation +32 deg) echoing across Marienplatz
  - Concert harp arpeggios: wide cascading left-right motion (-70 deg <-> +70 deg)
  - Warm chamber string ensemble: lush wide surround bed framing the snow globe
  - Sleigh-bell & winter wind-chime shimmer: elevated left-to-right sweep

Outputs:
  - audio/christmas_loop.wav (48 kHz, 16-bit stereo binaural spatial mix, -1.0 dBFS)
  - web/assets/christmas_loop.mp3 (48 kHz stereo, 192 kbps, -1.0 dBFS)
  - audio/christmas_loop.m4a & web/assets/christmas_loop.m4a (48 kHz stereo AAC 192 kbps)
  - audio/christmas_loop_mono.m4a (48 kHz mono AAC 128 kbps — main music-box/harp/strings stem)
  - audio/munich_chimes_mono.m4a (48 kHz mono AAC 96 kbps — Glockenspiel/chimes/sleigh-bell stem)
  - web/assets/shake_sfx.mp3 (~1.25s crisp wide-spatial snow-globe shake + sleigh-bell SFX)
"""

from __future__ import annotations

import os
import sys
import math
import wave
import shutil
import tempfile
import subprocess
from pathlib import Path

# Auto-reexec with Blender's bundled Python if numpy isn't in the current interpreter
try:
    import numpy as np
except ImportError:
    blender_py = "/Applications/Blender.app/Contents/Resources/5.3/python/bin/python3.13"
    if os.path.exists(blender_py) and os.path.realpath(sys.executable) != os.path.realpath(blender_py):
        os.execv(blender_py, [blender_py, *sys.argv])
    raise

SAMPLE_RATE = 48000
BPM = 90.0
BEAT_SEC = 60.0 / BPM          # 0.6666667 s per quarter note
BAR_BEATS = 3.0                # 3/4 waltz time
BAR_SEC = BEAT_SEC * BAR_BEATS # 2.0000000 s per bar
NUM_BARS = 24
DURATION = NUM_BARS * BAR_SEC  # 48.000000 s exact
N_SAMPLES = int(round(DURATION * SAMPLE_RATE))

NOTE_OFFSETS = {
    "C": 0, "C#": 1, "Db": 1, "D": 2, "D#": 3, "Eb": 3,
    "E": 4, "F": 5, "F#": 6, "Gb": 6, "G": 7, "G#": 8,
    "Ab": 8, "A": 9, "A#": 10, "Bb": 10, "B": 11,
}


def note_to_midi(name: str) -> int:
    if len(name) >= 2 and name[1] in ("#", "b"):
        pitch, octave = name[:2], int(name[2:])
    else:
        pitch, octave = name[0], int(name[1:])
    return 12 * (octave + 1) + NOTE_OFFSETS[pitch]


def midi_to_freq(midi: float) -> float:
    return 440.0 * (2.0 ** ((midi - 69.0) / 12.0))


def add_circular_stereo(buf: np.ndarray, start_idx: int, sig_l: np.ndarray, sig_r: np.ndarray) -> None:
    """Add stereo signal into circular buffer of shape (2, N_SAMPLES)."""
    n = len(sig_l)
    start_idx = start_idx % N_SAMPLES
    end_idx = start_idx + n
    if end_idx <= N_SAMPLES:
        buf[0, start_idx:end_idx] += sig_l
        buf[1, start_idx:end_idx] += sig_r
    else:
        first = N_SAMPLES - start_idx
        buf[0, start_idx:] += sig_l[:first]
        buf[1, start_idx:] += sig_r[:first]
        rem = n - first
        buf[0, :rem] += sig_l[first:]
        buf[1, :rem] += sig_r[first:]


def add_circular_mono(buf: np.ndarray, start_idx: int, sig: np.ndarray) -> None:
    """Add mono signal into circular buffer of shape (N_SAMPLES,)."""
    n = len(sig)
    start_idx = start_idx % N_SAMPLES
    end_idx = start_idx + n
    if end_idx <= N_SAMPLES:
        buf[start_idx:end_idx] += sig
    else:
        first = N_SAMPLES - start_idx
        buf[start_idx:] += sig[:first]
        rem = n - first
        buf[:rem] += sig[first:]


def _fractional_delay(sig: np.ndarray, delay_samples: float, circular: bool = False) -> np.ndarray:
    """Apply smooth fractional sample delay using linear interpolation."""
    if delay_samples <= 1e-6:
        return sig.copy()
    n = len(sig)
    idx = np.arange(n, dtype=np.float64) - delay_samples
    if circular:
        i0 = np.floor(idx).astype(np.int64) % n
        i1 = (i0 + 1) % n
        frac = idx - np.floor(idx)
        return (1.0 - frac) * sig[i0] + frac * sig[i1]
    else:
        i0 = np.floor(idx).astype(np.int64)
        frac = idx - i0
        valid0 = (i0 >= 0) & (i0 < n)
        valid1 = ((i0 + 1) >= 0) & ((i0 + 1) < n)
        out = np.zeros(n, dtype=np.float64)
        out[valid0] += (1.0 - frac[valid0]) * sig[i0[valid0]]
        out[valid1] += frac[valid1] * sig[(i0 + 1)[valid1]]
        return out


def _freq_filter(sig: np.ndarray, curve: np.ndarray) -> np.ndarray:
    return np.fft.irfft(np.fft.rfft(sig) * curve, n=len(sig))


def binaural_spatialize(
    mono: np.ndarray,
    azimuth_deg: float,
    elevation_deg: float = 0.0,
    distance_m: float = 1.4,
    early_reflections: float = 0.16,
) -> tuple[np.ndarray, np.ndarray]:
    """
    Genuine binaural HRTF-inspired 3D spatializer for static/note-level placement:
      - Woodworth spherical-head ITD up to +-0.65 ms (~31.2 samples at 48 kHz)
      - Frequency-dependent head-shadow ILD low-pass filtering on the far ear
      - Broadband ILD attenuation (up to ~10.5 dB at +-90 deg)
      - Elevation pinna air-lift & spectral shaping
      - Front/back hemisphere pinna warmth cue
      - Distance attenuation + air absorption
      - Directional early wall/square reflections for out-of-head externalization

    azimuth_deg: 0 = front, -90 = hard left, +90 = hard right, +-180 = back.
    """
    # Normalize azimuth to [-180, +180]
    az_deg = ((azimuth_deg + 180.0) % 360.0) - 180.0
    az = math.radians(az_deg)
    el = math.radians(max(-60.0, min(80.0, elevation_deg)))

    # Lateral angle projection onto interaural axis: sin(az) * cos(el) in [-1, 1]
    lateral = math.sin(az) * math.cos(el)
    abs_lat = abs(lateral)
    front_back = math.cos(az) * math.cos(el)  # +1 front, -1 back

    # Distance attenuation + air absorption
    dist = max(0.5, distance_m)
    dist_gain = 1.0 / (1.0 + 0.32 * max(0.0, dist - 1.0))

    n = len(mono)
    freqs = np.fft.rfftfreq(n, d=1.0 / SAMPLE_RATE)
    spec = np.fft.rfft(mono)

    # Distance air absorption (gentle rolloff for farther sources)
    air_fc = max(4500.0, 18000.0 / (1.0 + 0.45 * max(0.0, dist - 1.0)))
    air_lpf = 1.0 / np.sqrt(1.0 + (freqs / air_fc) ** 2)

    # Elevation pinna cue: elevated sources gain crisp 7.5 kHz air + subtle 4.8 kHz notch shift
    elev_norm = max(-1.0, min(1.0, elevation_deg / 45.0))
    elev_boost = 1.0 + 0.24 * max(0.0, elev_norm) * np.exp(-0.5 * ((freqs - 7800.0) / 2200.0) ** 2)
    elev_notch = 1.0 - 0.16 * max(0.0, elev_norm) * np.exp(-0.5 * ((freqs - 4600.0) / 700.0) ** 2)

    # Front/back pinna cue: rear sources get warmer treble + slight 7.5 kHz pinna dip
    rear_amt = max(0.0, -front_back)
    rear_lpf = 1.0 / np.sqrt(1.0 + (freqs / (12000.0 - 6800.0 * rear_amt)) ** 2)
    rear_notch = 1.0 - 0.28 * rear_amt * np.exp(-0.5 * ((freqs - 7200.0) / 1400.0) ** 2)

    common_curve = air_lpf * elev_boost * elev_notch * rear_lpf * rear_notch * dist_gain

    # Frequency-dependent head-shadowing on the far ear:
    # Cutoff drops from 18 kHz (center) down to ~1.7 kHz (hard side +-90 deg)
    shadow_fc = 18000.0 * ((1700.0 / 18000.0) ** (abs_lat ** 0.85))
    far_shadow = 1.0 / np.sqrt(1.0 + (freqs / shadow_fc) ** 2)

    # Near ear gets a subtle head-diffraction presence lift (+1.6 dB around 2.8 kHz)
    near_lift = 1.0 + 0.20 * abs_lat * np.exp(-0.5 * ((freqs - 2800.0) / 1400.0) ** 2)

    # Broadband ILD: strong, unmistakable L/R separation (up to ~10.5 dB difference)
    near_gain = 0.76 + 0.34 * abs_lat
    far_gain = 0.76 * (1.0 - 0.68 * (abs_lat ** 0.9))

    # Woodworth spherical-head ITD up to +-0.65 ms (31.2 samples at 48 kHz)
    # Using exact lateral angle for smooth 360-degree continuity
    theta_lat = math.asin(max(-1.0, min(1.0, abs_lat)))
    itd_sec = 0.00065 * (math.sin(theta_lat) + theta_lat) / (1.0 + 0.5 * math.pi)
    itd_samples = itd_sec * SAMPLE_RATE

    near_sig = np.fft.irfft(spec * common_curve * near_lift, n=n) * near_gain
    far_sig_undelayed = np.fft.irfft(spec * common_curve * far_shadow, n=n) * far_gain
    far_sig = _fractional_delay(far_sig_undelayed, itd_samples, circular=False)

    if lateral >= 0.0:
        # Source on right -> right is near ear, left is far ear
        sig_l, sig_r = far_sig, near_sig
    else:
        # Source on left -> left is near ear, right is far ear
        sig_l, sig_r = near_sig, far_sig

    # Directional early wall/square reflections for realistic 3D externalization
    if early_reflections > 0.0:
        # Opposite-side early bounce (11 ms) + rear-wall bounce (23 ms)
        refl_base = np.fft.irfft(spec * common_curve * (1.0 / np.sqrt(1.0 + (freqs / 3400.0) ** 2)), n=n)
        d1 = _fractional_delay(refl_base, 0.0115 * SAMPLE_RATE, circular=False) * (early_reflections * 0.65)
        d2 = _fractional_delay(refl_base, 0.0235 * SAMPLE_RATE, circular=False) * (early_reflections * 0.45)
        if lateral >= 0.0:
            sig_l = sig_l + d1 * 1.15 + d2 * 0.85
            sig_r = sig_r + d1 * 0.65 + d2 * 1.05
        else:
            sig_l = sig_l + d1 * 0.65 + d2 * 1.05
            sig_r = sig_r + d1 * 1.15 + d2 * 0.85

    return sig_l, sig_r


def binaural_orbit_bus(
    mono_bus: np.ndarray,
    azimuth_rad_t: np.ndarray,
    elevation_deg: float = 10.0,
    distance_m: float = 1.25,
    early_reflections: float = 0.14,
) -> tuple[np.ndarray, np.ndarray]:
    """
    Continuous time-varying 360-degree binaural HRTF orbit applied to a circular
    48-second mono bus. Produces unmistakably smooth 3D movement even during
    sustained notes, with continuous ITD (+-0.65 ms), frequency-dependent
    head-shadow ILD crossfade, front/back pinna warmth, and early reflections.
    """
    n = len(mono_bus)
    freqs = np.fft.rfftfreq(n, d=1.0 / SAMPLE_RATE)
    spec = np.fft.rfft(mono_bus)

    # Pre-filter 3 spectral states for fast, artifact-free continuous HRTF crossfading:
    #   1. bright_near: direct near-ear + elevation air
    #   2. shadowed_far: head-shadowed far ear (~1.8 kHz LPF)
    #   3. rear_warm: back-hemisphere pinna warmth (~4.8 kHz LPF + 7.2 kHz dip)
    el_norm = max(0.0, min(1.0, elevation_deg / 45.0))
    el_air = 1.0 + 0.22 * el_norm * np.exp(-0.5 * ((freqs - 7800.0) / 2200.0) ** 2)
    near_curve = el_air * (1.0 + 0.16 * np.exp(-0.5 * ((freqs - 2800.0) / 1400.0) ** 2))
    far_curve = 1.0 / np.sqrt(1.0 + (freqs / 1850.0) ** 2)
    rear_curve = (
        (1.0 / np.sqrt(1.0 + (freqs / 4600.0) ** 2))
        * (1.0 - 0.30 * np.exp(-0.5 * ((freqs - 7200.0) / 1400.0) ** 2))
    )
    refl_curve = 1.0 / np.sqrt(1.0 + (freqs / 3200.0) ** 2)

    sig_near = np.fft.irfft(spec * near_curve, n=n)
    sig_far = np.fft.irfft(spec * far_curve, n=n)
    sig_rear = np.fft.irfft(spec * rear_curve, n=n)
    sig_refl = np.fft.irfft(spec * refl_curve, n=n)

    el_rad = math.radians(elevation_deg)
    lateral = np.sin(azimuth_rad_t) * math.cos(el_rad)   # -1 left .. +1 right
    front_back = np.cos(azimuth_rad_t) * math.cos(el_rad)  # +1 front .. -1 back
    rear_amt = np.clip(-front_back, 0.0, 1.0)

    # Blend front/back warmth smoothly
    base_near = (1.0 - 0.55 * rear_amt) * sig_near + (0.55 * rear_amt) * sig_rear
    base_far = (1.0 - 0.45 * rear_amt) * sig_far + (0.45 * rear_amt) * sig_rear

    # Per-ear continuous fractional ITD delay (0 on near ear, up to 0.65 ms on far ear)
    abs_lat = np.abs(lateral)
    theta_lat = np.arcsin(np.clip(abs_lat, 0.0, 1.0))
    itd_samples = (0.00065 * SAMPLE_RATE) * (np.sin(theta_lat) + theta_lat) / (1.0 + 0.5 * math.pi)

    delay_l = np.where(lateral > 0.0, itd_samples, 0.0)
    delay_r = np.where(lateral < 0.0, itd_samples, 0.0)

    # Circular fractional lookup per sample
    t_idx = np.arange(n, dtype=np.float64)

    def sample_delayed(sig: np.ndarray, d: np.ndarray) -> np.ndarray:
        pos = t_idx - d
        i0 = np.floor(pos).astype(np.int64) % n
        i1 = (i0 + 1) % n
        frac = pos - np.floor(pos)
        return (1.0 - frac) * sig[i0] + frac * sig[i1]

    # Left ear: near when lateral < 0, shadowed far when lateral > 0
    shadow_l = np.clip(lateral, 0.0, 1.0) ** 0.85
    shadow_r = np.clip(-lateral, 0.0, 1.0) ** 0.85

    raw_l = (1.0 - shadow_l) * base_near + shadow_l * base_far
    raw_r = (1.0 - shadow_r) * base_near + shadow_r * base_far

    ear_l = sample_delayed(raw_l, delay_l)
    ear_r = sample_delayed(raw_r, delay_r)

    # Broadband ILD gains (strong, unmistakable 360-degree L/R sweep)
    pos_lat = np.clip(lateral, 0.0, 1.0)
    neg_lat = np.clip(-lateral, 0.0, 1.0)
    gain_l = np.where(
        lateral <= 0.0,
        0.78 + 0.34 * neg_lat,
        0.78 * (1.0 - 0.66 * (pos_lat ** 0.9)),
    )
    gain_r = np.where(
        lateral >= 0.0,
        0.78 + 0.34 * pos_lat,
        0.78 * (1.0 - 0.66 * (neg_lat ** 0.9)),
    )

    dist_gain = 1.0 / (1.0 + 0.32 * max(0.0, distance_m - 1.0))
    out_l = ear_l * gain_l * dist_gain
    out_r = ear_r * gain_r * dist_gain

    # Add opposing early square reflections for externalized 3D depth
    if early_reflections > 0.0:
        d1_n = int(round(0.0125 * SAMPLE_RATE))
        d2_n = int(round(0.0245 * SAMPLE_RATE))
        r1 = np.roll(sig_refl, d1_n) * (early_reflections * 0.60 * dist_gain)
        r2 = np.roll(sig_refl, d2_n) * (early_reflections * 0.42 * dist_gain)
        # Opposite-hemisphere bias increases when source is lateral or behind
        opp_l = 0.75 + 0.45 * np.clip(lateral, 0.0, 1.0) + 0.25 * rear_amt
        opp_r = 0.75 + 0.45 * np.clip(-lateral, 0.0, 1.0) + 0.25 * rear_amt
        out_l += r1 * opp_l + r2 * (0.85 + 0.25 * rear_amt)
        out_r += r1 * opp_r + r2 * (0.85 + 0.25 * rear_amt)

    return out_l, out_r


def synth_celesta(freq: float, dur: float, vel: float = 0.85) -> np.ndarray:
    """Warm, crystalline German music-box / celesta note with soft felt hammer."""
    total_dur = max(dur + 1.45, 1.85)
    n = int(total_dur * SAMPLE_RATE)
    t = np.arange(n, dtype=np.float64) / SAMPLE_RATE

    attack = np.minimum(t / 0.0035, 1.0)
    decay_rate = 1.60 + (freq / 1200.0) * 1.05

    sig = (
        1.00 * np.sin(2.0 * math.pi * freq * t) * np.exp(-decay_rate * t)
        + 0.34 * np.sin(2.0 * math.pi * (2.0 * freq) * t + 0.2) * np.exp(-(decay_rate * 2.1) * t)
        + 0.13 * np.sin(2.0 * math.pi * (3.0 * freq) * t + 0.5) * np.exp(-(decay_rate * 3.6) * t)
        # Crystalline music-box tine partials (decays crisply for strong localization cues)
        + 0.11 * np.sin(2.0 * math.pi * (2.756 * freq) * t) * np.exp(-14.5 * t)
        + 0.05 * np.sin(2.0 * math.pi * (5.404 * freq) * t) * np.exp(-26.0 * t)
    )

    hammer = 0.055 * np.sin(2.0 * math.pi * (freq * 0.5) * t) * np.exp(-52.0 * t)
    out = (sig + hammer) * attack * vel * 0.30

    fade = min(int(0.05 * SAMPLE_RATE), n)
    out[-fade:] *= np.linspace(1.0, 0.0, fade)
    return out


def synth_cathedral_chime(freq: float, dur: float, vel: float = 0.78) -> np.ndarray:
    """
    Munich Glockenspiel / Alter Peter & Frauenkirche resonant bronze bell chime.
    Features authentic carillon/bronze partials (hum, prime, fifth, octave, shimmer)
    with a soft felt-covered bronze clapper strike and warm resonant bloom.
    """
    total_dur = max(dur + 2.8, 3.4)
    n = int(total_dur * SAMPLE_RATE)
    t = np.arange(n, dtype=np.float64) / SAMPLE_RATE

    attack = np.minimum(t / 0.008, 1.0)
    base_decay = 0.85 + (freq / 1400.0) * 0.55

    # Authentic festive carillon bronze bell partials
    sig = (
        0.38 * np.sin(2.0 * math.pi * (0.5 * freq) * t) * np.exp(-(base_decay * 0.65) * t)
        + 1.00 * np.sin(2.0 * math.pi * freq * t) * np.exp(-base_decay * t)
        + 0.26 * np.sin(2.0 * math.pi * (1.498 * freq) * t + 0.4) * np.exp(-(base_decay * 1.5) * t)
        + 0.48 * np.sin(2.0 * math.pi * (2.002 * freq) * t + 0.1) * np.exp(-(base_decay * 1.9) * t)
        + 0.22 * np.sin(2.0 * math.pi * (2.756 * freq) * t + 0.7) * np.exp(-(base_decay * 3.2) * t)
        + 0.11 * np.sin(2.0 * math.pi * (4.070 * freq) * t + 1.1) * np.exp(-(base_decay * 5.2) * t)
    )

    # Subtle bronze bell beating (natural acoustic shimmer)
    shimmer = 1.0 + 0.08 * np.sin(2.0 * math.pi * 3.1 * t)
    # Soft strike transient
    strike = 0.12 * np.sin(2.0 * math.pi * (3.14 * freq) * t) * np.exp(-38.0 * t)

    out = (sig * shimmer + strike) * attack * vel * 0.24
    fade = min(int(0.12 * SAMPLE_RATE), n)
    out[-fade:] *= np.linspace(1.0, 0.0, fade)
    return out


def synth_harp(freq: float, dur: float, vel: float = 0.72) -> np.ndarray:
    """Crisp, sparkling plucked concert harp note."""
    total_dur = max(dur + 1.15, 1.55)
    n = int(total_dur * SAMPLE_RATE)
    t = np.arange(n, dtype=np.float64) / SAMPLE_RATE

    attack = np.minimum(t / 0.005, 1.0)
    base_decay = 1.85 + (freq / 900.0) * 0.85

    sig = (
        1.00 * np.sin(2.0 * math.pi * freq * t) * np.exp(-base_decay * t)
        + 0.46 * np.sin(2.0 * math.pi * 2.0 * freq * t) * np.exp(-(base_decay * 1.75) * t)
        + 0.22 * np.sin(2.0 * math.pi * 3.0 * freq * t) * np.exp(-(base_decay * 2.75) * t)
        + 0.10 * np.sin(2.0 * math.pi * 4.0 * freq * t) * np.exp(-(base_decay * 4.2) * t)
        + 0.04 * np.sin(2.0 * math.pi * 5.0 * freq * t) * np.exp(-(base_decay * 6.0) * t)
    )
    out = sig * attack * vel * 0.165
    fade = min(int(0.05 * SAMPLE_RATE), n)
    out[-fade:] *= np.linspace(1.0, 0.0, fade)
    return out


def synth_string_voice(freq: float, dur: float, vel: float = 0.6, seed: int = 0) -> np.ndarray:
    """Warm, lush chamber string pad voice with gentle detuning and vibrato."""
    release = 0.65
    total_dur = dur + release
    n = int(total_dur * SAMPLE_RATE)
    t = np.arange(n, dtype=np.float64) / SAMPLE_RATE

    att_t = min(0.45, dur * 0.45)
    env = np.ones(n, dtype=np.float64)
    att_n = int(att_t * SAMPLE_RATE)
    if att_n > 0:
        env[:att_n] = 0.5 - 0.5 * np.cos(math.pi * np.linspace(0.0, 1.0, att_n))
    rel_start = int(dur * SAMPLE_RATE)
    rel_n = n - rel_start
    if rel_n > 0:
        env[rel_start:] = 0.5 + 0.5 * np.cos(math.pi * np.linspace(0.0, 1.0, rel_n))

    vib_depth = 0.0022 * np.minimum(t / 0.8, 1.0)
    vib = np.sin(2.0 * math.pi * 4.7 * t + seed * 1.3) * vib_depth

    sig = np.zeros(n, dtype=np.float64)
    detunes = (-0.0032, 0.0, +0.0034)
    for idx, d in enumerate(detunes):
        f_inst = freq * (1.0 + d)
        phase = 2.0 * math.pi * f_inst * (t + vib / (2.0 * math.pi * 4.7)) + (seed + idx) * 1.7
        sig += (
            1.00 * np.sin(phase)
            + 0.42 * np.sin(2.0 * phase)
            + 0.18 * np.sin(3.0 * phase)
            + 0.07 * np.sin(4.0 * phase)
            + 0.03 * np.sin(5.0 * phase)
        )
    sig /= len(detunes)
    return sig * env * vel * 0.072


def synth_sleigh_bell(vel: float = 0.55, rng: np.random.Generator | None = None) -> np.ndarray:
    """Delicate, sparkling winter sleigh-bell shimmer."""
    if rng is None:
        rng = np.random.default_rng(42)
    dur = 0.44
    n = int(dur * SAMPLE_RATE)
    t = np.arange(n, dtype=np.float64) / SAMPLE_RATE

    sig = np.zeros(n, dtype=np.float64)
    base_freqs = [3220.0, 4180.0, 5310.0, 6540.0, 7960.0, 9240.0]
    for f0 in base_freqs:
        f = f0 * rng.uniform(0.97, 1.03)
        decay = rng.uniform(10.5, 17.5)
        amp = rng.uniform(0.55, 1.0) / len(base_freqs)
        shake = 1.0 + 0.38 * np.sin(2.0 * math.pi * 24.0 * t) * np.exp(-7.5 * t)
        sig += amp * np.sin(2.0 * math.pi * f * t + rng.uniform(0, 6.28)) * np.exp(-decay * t) * shake

    attack = np.minimum(t / 0.005, 1.0)
    out = sig * attack * vel * 0.11
    fade = int(0.03 * SAMPLE_RATE)
    out[-fade:] *= np.linspace(1.0, 0.0, fade)
    return out


def synth_wind_chime(freq: float, vel: float = 0.45) -> np.ndarray:
    """Crystalline winter wind-chime tube sparkle."""
    dur = 0.95
    n = int(dur * SAMPLE_RATE)
    t = np.arange(n, dtype=np.float64) / SAMPLE_RATE
    attack = np.minimum(t / 0.003, 1.0)
    sig = (
        1.00 * np.sin(2.0 * math.pi * freq * t) * np.exp(-3.6 * t)
        + 0.30 * np.sin(2.0 * math.pi * (2.756 * freq) * t) * np.exp(-7.5 * t)
        + 0.12 * np.sin(2.0 * math.pi * (5.404 * freq) * t) * np.exp(-14.0 * t)
    )
    out = sig * attack * vel * 0.095
    fade = int(0.05 * SAMPLE_RATE)
    out[-fade:] *= np.linspace(1.0, 0.0, fade)
    return out


def make_hall_ir(ir_sec: float = 2.6) -> tuple[np.ndarray, np.ndarray]:
    """Synthesize a spacious, warm stereo Marienplatz / concert-hall impulse response."""
    rng = np.random.default_rng(2027)
    n = int(ir_sec * SAMPLE_RATE)
    t = np.arange(n, dtype=np.float64) / SAMPLE_RATE

    decay_l = np.exp(-2.45 * t)
    decay_r = np.exp(-2.40 * t)
    noise_l = rng.standard_normal(n) * decay_l
    noise_r = rng.standard_normal(n) * decay_r

    # Pre-delay 22 ms for clear direct-sound localization before diffuse tail
    predelay = int(0.022 * SAMPLE_RATE)
    ir_l = np.zeros(n, dtype=np.float64)
    ir_r = np.zeros(n, dtype=np.float64)
    buildup = np.minimum(t[:-predelay] / 0.055, 1.0)
    ir_l[predelay:] = noise_l[:-predelay] * buildup
    ir_r[predelay:] = noise_r[:-predelay] * buildup

    # Marienplatz facade & timber-hall early reflections
    early_taps = [
        (0.024, 0.25, 0.13),
        (0.039, 0.12, 0.24),
        (0.057, 0.20, 0.11),
        (0.078, 0.10, 0.19),
        (0.104, 0.13, 0.12),
    ]
    for sec, gl, gr in early_taps:
        idx = int(sec * SAMPLE_RATE)
        ir_l[idx] += gl
        ir_r[idx] += gr

    freqs = np.fft.rfftfreq(n, d=1.0 / SAMPLE_RATE)
    lpf = 1.0 / (1.0 + (freqs / 3400.0) ** 2)
    hpf = (freqs ** 2) / (freqs ** 2 + 95.0 ** 2)
    filt = lpf * hpf

    ir_l = np.fft.irfft(np.fft.rfft(ir_l) * filt, n=n)
    ir_r = np.fft.irfft(np.fft.rfft(ir_r) * filt, n=n)

    energy = math.sqrt(np.sum(ir_l ** 2 + ir_r ** 2) * 0.5)
    ir_l /= energy
    ir_r /= energy
    return ir_l, ir_r


def apply_circular_reverb_stereo(dry: np.ndarray, wet_mix: float = 0.30) -> np.ndarray:
    """Apply circular FFT stereo reverb with low cross-feed to preserve crisp 3D panning."""
    ir_l, ir_r = make_hall_ir(2.6)
    ir_l_pad = np.zeros(N_SAMPLES, dtype=np.float64)
    ir_r_pad = np.zeros(N_SAMPLES, dtype=np.float64)
    ir_l_pad[:len(ir_l)] = ir_l
    ir_r_pad[:len(ir_r)] = ir_r

    spec_l = np.fft.rfft(dry[0])
    spec_r = np.fft.rfft(dry[1])
    h_l = np.fft.rfft(ir_l_pad)
    h_r = np.fft.rfft(ir_r_pad)

    # Subtle 12% cross-feed keeps stereo localization wide while gluing the acoustic space
    wet_l = np.fft.irfft(spec_l * h_l + 0.12 * spec_r * h_r, n=N_SAMPLES)
    wet_r = np.fft.irfft(spec_r * h_r + 0.12 * spec_l * h_l, n=N_SAMPLES)

    out = np.empty_like(dry)
    out[0] = dry[0] * (1.0 - 0.12 * wet_mix) + wet_l * wet_mix
    out[1] = dry[1] * (1.0 - 0.12 * wet_mix) + wet_r * wet_mix
    return out


def apply_circular_reverb_mono(dry: np.ndarray, wet_mix: float = 0.24) -> np.ndarray:
    """Apply circular FFT mono reverb for clean USDZ SpatialAudio stems."""
    ir_l, ir_r = make_hall_ir(2.2)
    ir_m = 0.5 * (ir_l + ir_r)
    ir_m /= max(math.sqrt(float(np.sum(ir_m ** 2))), 1e-9)
    ir_pad = np.zeros(N_SAMPLES, dtype=np.float64)
    ir_pad[:len(ir_m)] = ir_m

    wet = np.fft.irfft(np.fft.rfft(dry) * np.fft.rfft(ir_pad), n=N_SAMPLES)
    return dry * (1.0 - 0.10 * wet_mix) + wet * wet_mix


def apply_warm_master_eq_stereo(stereo: np.ndarray) -> np.ndarray:
    """Gentle master polish: crisp air up to 12 kHz + warm low-mid body + sub cleanup."""
    freqs = np.fft.rfftfreq(N_SAMPLES, d=1.0 / SAMPLE_RATE)
    lpf = 1.0 / np.sqrt(1.0 + (freqs / 12000.0) ** 4)
    warm_bump = 1.0 + 0.12 * np.exp(-0.5 * ((freqs - 210.0) / 130.0) ** 2)
    hpf = (freqs ** 2) / (freqs ** 2 + 32.0 ** 2)
    curve = lpf * warm_bump * hpf

    out = np.empty_like(stereo)
    out[0] = np.fft.irfft(np.fft.rfft(stereo[0]) * curve, n=N_SAMPLES)
    out[1] = np.fft.irfft(np.fft.rfft(stereo[1]) * curve, n=N_SAMPLES)
    return out


def apply_warm_master_eq_mono(mono: np.ndarray) -> np.ndarray:
    freqs = np.fft.rfftfreq(N_SAMPLES, d=1.0 / SAMPLE_RATE)
    lpf = 1.0 / np.sqrt(1.0 + (freqs / 12000.0) ** 4)
    warm_bump = 1.0 + 0.10 * np.exp(-0.5 * ((freqs - 210.0) / 130.0) ** 2)
    hpf = (freqs ** 2) / (freqs ** 2 + 35.0 ** 2)
    return np.fft.irfft(np.fft.rfft(mono) * (lpf * warm_bump * hpf), n=N_SAMPLES)


def normalize_peak_dbfs(sig: np.ndarray, peak_dbfs: float = -1.0, soft_sat: float = 1.06) -> np.ndarray:
    target = 10.0 ** (peak_dbfs / 20.0)
    peak = float(np.max(np.abs(sig)))
    if peak > 0.0:
        sig = sig * (target / peak)
    if soft_sat > 1.0:
        sig = np.tanh(sig * soft_sat) / math.tanh(soft_sat)
        peak2 = float(np.max(np.abs(sig)))
        if peak2 > 0.0:
            sig = sig * (target / peak2)
    return sig


def build_score():
    """
    24-bar score in F Major (3/4, 90 BPM, 2.0s/bar = 48.0s total).
      Bars 0..11:  Stille Nacht (Silent Night)
      Bars 12..23: O Tannenbaum
    """
    melody = [
        # --- Stille Nacht (Bars 0..11, beats 0..36) ---
        (0.0, 1.5, "C5", 0.88), (1.5, 0.5, "D5", 0.78), (2.0, 1.0, "C5", 0.82),
        (3.0, 3.0, "A4", 0.85),
        (6.0, 1.5, "C5", 0.88), (7.5, 0.5, "D5", 0.78), (8.0, 1.0, "C5", 0.82),
        (9.0, 3.0, "A4", 0.85),
        (12.0, 2.0, "G5", 0.94), (14.0, 1.0, "G5", 0.86),
        (15.0, 3.0, "E5", 0.90),
        (18.0, 2.0, "F5", 0.92), (20.0, 1.0, "F5", 0.84),
        (21.0, 3.0, "C5", 0.86),
        (24.0, 2.0, "D5", 0.90), (26.0, 1.0, "D5", 0.84),
        (27.0, 1.5, "F5", 0.94), (28.5, 0.5, "E5", 0.82), (29.0, 1.0, "D5", 0.86),
        (30.0, 1.5, "C5", 0.88), (31.5, 0.5, "A4", 0.80), (32.0, 1.0, "G4", 0.82),
        (33.0, 2.0, "F4", 0.84), (35.0, 1.0, "C5", 0.82),

        # --- O Tannenbaum (Bars 12..23, beats 36..72) ---
        (36.0, 0.75, "F5", 0.92), (36.75, 0.25, "F5", 0.76), (37.0, 1.0, "F5", 0.88), (38.0, 1.0, "G5", 0.86),
        (39.0, 0.75, "A5", 0.95), (39.75, 0.25, "A5", 0.78), (40.0, 1.5, "A5", 0.90), (41.5, 0.5, "A5", 0.80),
        (42.0, 0.5, "G5", 0.84), (42.5, 0.5, "A5", 0.86), (43.0, 1.0, "Bb5", 0.92), (44.0, 1.0, "E5", 0.86),
        (45.0, 1.0, "G5", 0.88), (46.0, 1.5, "F5", 0.90), (47.5, 0.5, "C6", 0.85),
        (48.0, 0.5, "C6", 0.92), (48.5, 0.5, "A5", 0.84), (49.0, 1.5, "D6", 0.96), (50.5, 0.5, "C6", 0.84),
        (51.0, 0.5, "C6", 0.88), (51.5, 0.5, "Bb5", 0.84), (52.0, 1.5, "Bb5", 0.90), (53.5, 0.5, "Bb5", 0.80),
        (54.0, 0.5, "Bb5", 0.88), (54.5, 0.5, "G5", 0.82), (55.0, 1.5, "C6", 0.94), (56.5, 0.5, "Bb5", 0.82),
        (57.0, 0.5, "Bb5", 0.86), (57.5, 0.5, "A5", 0.84), (58.0, 1.0, "A5", 0.88), (59.0, 1.0, "C5", 0.82),
        (60.0, 0.75, "F5", 0.92), (60.75, 0.25, "F5", 0.76), (61.0, 1.0, "F5", 0.88), (62.0, 1.0, "G5", 0.86),
        (63.0, 0.75, "A5", 0.95), (63.75, 0.25, "A5", 0.78), (64.0, 1.5, "A5", 0.90), (65.5, 0.5, "A5", 0.80),
        (66.0, 0.5, "G5", 0.84), (66.5, 0.5, "A5", 0.86), (67.0, 1.0, "Bb5", 0.92), (68.0, 1.0, "E5", 0.86),
        (69.0, 1.0, "G5", 0.86), (70.0, 2.0, "F5", 0.90),
    ]

    # Munich Glockenspiel / Alter Peter cathedral chimes counter-part (beats, dur, note, vel)
    # Resonant bronze carillon tolls echoing across Marienplatz on key harmonic pillars
    chimes = [
        # Stille Nacht cathedral bells (bars 0..11)
        (0.0, 3.0, "F4", 0.72),
        (3.0, 2.5, "C5", 0.62), (4.5, 1.5, "F5", 0.54),
        (6.0, 3.0, "F4", 0.68),
        (9.0, 2.5, "A4", 0.60), (10.5, 1.5, "C5", 0.54),
        (12.0, 3.0, "C4", 0.78), (15.0, 2.0, "G4", 0.68), (16.5, 1.5, "C5", 0.58),
        (18.0, 3.0, "F4", 0.76), (21.0, 2.0, "A4", 0.64), (22.5, 1.5, "F5", 0.56),
        (24.0, 3.0, "Bb4", 0.76), (27.0, 2.0, "F5", 0.68), (28.5, 1.5, "D5", 0.58),
        (30.0, 3.0, "C4", 0.78), (33.0, 3.0, "F4", 0.80),

        # O Tannenbaum Munich Glockenspiel carillon chimes (bars 12..23)
        (36.0, 2.0, "F4", 0.78), (38.0, 1.0, "C5", 0.66),
        (39.0, 2.0, "D4", 0.74), (41.0, 1.0, "A4", 0.64),
        (42.0, 1.5, "G4", 0.72), (43.5, 1.5, "C5", 0.70),
        (45.0, 3.0, "F4", 0.80),
        (48.0, 2.0, "F4", 0.76), (49.5, 1.5, "A4", 0.66),
        (51.0, 2.0, "G4", 0.74), (52.5, 1.5, "Bb4", 0.66),
        (54.0, 2.0, "C4", 0.78), (55.5, 1.5, "G4", 0.66),
        (57.0, 2.0, "F4", 0.76), (58.5, 1.5, "C5", 0.62),
        (60.0, 2.0, "F4", 0.80), (62.0, 1.0, "C5", 0.68),
        (63.0, 2.0, "D4", 0.76), (65.0, 1.0, "A4", 0.66),
        (66.0, 1.5, "G4", 0.74), (67.5, 1.5, "C5", 0.72),
        (69.0, 1.0, "C5", 0.68), (70.0, 2.0, "F4", 0.84),
    ]

    chords = [
        # Stille Nacht (0..11)
        (["F2", "C3", "F3", "A3"], ["F3", "C4", "F4", "A4", "F4", "C4"]),
        (["F2", "C3", "F3", "A3"], ["F3", "C4", "A4", "F4", "C4", "A3"]),
        (["F2", "C3", "F3", "A3"], ["F3", "C4", "F4", "A4", "F4", "C4"]),
        (["F2", "C3", "F3", "A3"], ["F3", "C4", "A4", "F4", "C4", "A3"]),
        (["C2", "G2", "E3", "Bb3"], ["C3", "G3", "E4", "Bb4", "E4", "G3"]),
        (["C2", "G2", "E3", "Bb3"], ["C3", "G3", "Bb3", "E4", "G4", "E4"]),
        (["F2", "C3", "F3", "A3"], ["F3", "C4", "F4", "A4", "C5", "A4"]),
        (["F2", "C3", "F3", "A3"], ["F3", "C4", "F4", "A4", "F4", "C4"]),
        (["Bb2", "F3", "Bb3", "D4"], ["Bb3", "F4", "Bb4", "D5", "Bb4", "F4"]),
        (["Bb2", "F3", "Bb3", "D4"], ["Bb3", "F4", "D5", "Bb4", "F4", "D4"]),
        (["C2", "G2", "E3", "Bb3"], ["C3", "G3", "E4", "Bb4", "G4", "E4"]),
        (["F2", "C3", "F3", "A3"], ["F3", "C4", "F4", "A4", "F4", "C4"]),

        # O Tannenbaum (12..23)
        (["F2", "C3", "F3", "A3"], ["F3", "C4", "F4", "A4", "F4", "C4"]),
        (["D2", "A2", "F3", "C4"], ["D3", "A3", "F4", "A4", "F4", "A3"]),
        (["G2", "D3", "Bb3", "E4"], ["G3", "D4", "Bb4", "C4", "G4", "E4"]),
        (["F2", "C3", "F3", "A3"], ["F3", "C4", "F4", "A4", "C5", "A4"]),
        (["F2", "C3", "A3", "D4"], ["F3", "C4", "A4", "D4", "A4", "F4"]),
        (["G2", "D3", "Bb3", "F4"], ["G3", "D4", "Bb4", "D5", "Bb4", "G4"]),
        (["C2", "G2", "E3", "Bb3"], ["C3", "G3", "E4", "Bb4", "G4", "E4"]),
        (["F2", "C3", "F3", "A3"], ["F3", "C4", "F4", "A4", "F4", "C4"]),
        (["F2", "C3", "F3", "A3"], ["F3", "C4", "F4", "A4", "F4", "C4"]),
        (["D2", "A2", "F3", "C4"], ["D3", "A3", "F4", "A4", "F4", "A3"]),
        (["G2", "D3", "Bb3", "E4"], ["G3", "D4", "Bb4", "C4", "G4", "E4"]),
        (["F2", "C3", "F3", "A3"], ["F3", "C4", "F4", "A4", "C5", "F4"]),
    ]
    return melody, chimes, chords


def render_all_buses() -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """
    Render three mathematically seamless 48.0-second buses simultaneously:
      1. stereo_mix (2, N_SAMPLES): full 3D binaural spatial mix (-1.0 dBFS)
      2. main_mono  (N_SAMPLES,):   mono music-box + harp + strings stem (-1.0 dBFS)
      3. chimes_mono (N_SAMPLES,):  mono Glockenspiel chimes + sleigh-bell stem (-1.0 dBFS)
    """
    rng = np.random.default_rng(1225)
    stereo_mix = np.zeros((2, N_SAMPLES), dtype=np.float64)
    main_mono = np.zeros(N_SAMPLES, dtype=np.float64)
    chimes_mono = np.zeros(N_SAMPLES, dtype=np.float64)

    # Separate mono buses for continuous 360-deg orbiting instruments
    celesta_mono = np.zeros(N_SAMPLES, dtype=np.float64)
    celesta_spark_mono = np.zeros(N_SAMPLES, dtype=np.float64)
    sleigh_mono = np.zeros(N_SAMPLES, dtype=np.float64)

    melody, chimes, chords = build_score()

    # 1. Warm Chamber String Ensemble — wide surround bed framing the snow globe
    #    Bass centered warm (0 deg), inner voices at +-58 deg, outer voices at +-112 deg
    string_azimuths = [0.0, -58.0, +58.0, -112.0]
    for bar_idx, (pad_notes, _) in enumerate(chords):
        start_idx = int(round(bar_idx * BAR_SEC * SAMPLE_RATE))
        for v_idx, n_name in enumerate(pad_notes):
            freq = midi_to_freq(note_to_midi(n_name))
            vel = 0.72 if v_idx == 0 else 0.56
            voice = synth_string_voice(freq, BAR_SEC, vel=vel, seed=bar_idx * 7 + v_idx)
            az = string_azimuths[v_idx % len(string_azimuths)]
            if bar_idx % 2 == 1 and v_idx == 3:
                az = +112.0
            l, r = binaural_spatialize(voice, azimuth_deg=az, elevation_deg=-4.0, distance_m=1.85, early_reflections=0.14)
            add_circular_stereo(stereo_mix, start_idx, l, r)
            add_circular_mono(main_mono, start_idx, voice * 0.92)

    # 2. Concert Harp Arpeggios — wide cascading left-right stereo motion (-70 deg <-> +70 deg)
    for bar_idx, (_, arp_notes) in enumerate(chords):
        for step, n_name in enumerate(arp_notes):
            beat_time = bar_idx * BAR_BEATS + step * 0.5
            t_sec = beat_time * BEAT_SEC + rng.uniform(-0.004, 0.004)
            start_idx = int(round(t_sec * SAMPLE_RATE))
            freq = midi_to_freq(note_to_midi(n_name))
            accent = 0.86 if step == 0 else (0.72 if step in (2, 4) else 0.60)
            harp = synth_harp(freq, 0.85, vel=accent)
            # Sweeping cascade across -70 deg .. +70 deg
            az = -70.0 + 140.0 * (step / 5.0)
            if bar_idx % 2 == 1:
                az = -az
            l, r = binaural_spatialize(harp, azimuth_deg=az, elevation_deg=+6.0, distance_m=1.35, early_reflections=0.16)
            add_circular_stereo(stereo_mix, start_idx, l, r)
            add_circular_mono(main_mono, start_idx, harp * 0.95)

    # 3. Music-Box Celesta Lead — builds mono bus then orbits smoothly in a full 360-degree arc
    for beat_start, beat_dur, n_name, vel in melody:
        t_sec = beat_start * BEAT_SEC
        start_idx = int(round(t_sec * SAMPLE_RATE))
        freq = midi_to_freq(note_to_midi(n_name))
        dur_sec = beat_dur * BEAT_SEC
        cel = synth_celesta(freq, dur_sec, vel=vel)
        add_circular_mono(celesta_mono, start_idx, cel)
        add_circular_mono(main_mono, start_idx, cel * 1.05)

        # Delicate octave-up music-box sparkle counter-orbiting on key downbeats
        if beat_start % 6.0 == 0.0 and beat_dur >= 0.75:
            spark = synth_celesta(freq * 2.0, dur_sec * 0.7, vel=vel * 0.26)
            add_circular_mono(celesta_spark_mono, start_idx + int(0.012 * SAMPLE_RATE), spark)
            add_circular_mono(main_mono, start_idx + int(0.012 * SAMPLE_RATE), spark * 0.85)

    # Continuous 360-degree binaural orbit: 2 full 360-degree revolutions over 48s
    # Starts front-left (-45 deg) -> front (0 deg) -> right (+90 deg) -> back (180 deg) -> left (-90 deg)
    t_norm = np.arange(N_SAMPLES, dtype=np.float64) / N_SAMPLES
    cel_az_rad = (-0.25 * math.pi) + (2.0 * math.pi * 2.0 * t_norm)
    cel_l, cel_r = binaural_orbit_bus(
        celesta_mono,
        azimuth_rad_t=cel_az_rad,
        elevation_deg=12.0,
        distance_m=1.18,
        early_reflections=0.14,
    )
    stereo_mix[0] += cel_l
    stereo_mix[1] += cel_r

    # Counter-orbiting octave sparkle (180 deg opposite)
    spark_l, spark_r = binaural_orbit_bus(
        celesta_spark_mono,
        azimuth_rad_t=cel_az_rad + math.pi,
        elevation_deg=26.0,
        distance_m=1.40,
        early_reflections=0.14,
    )
    stereo_mix[0] += spark_l
    stereo_mix[1] += spark_r

    # 4. Munich Glockenspiel / Alter Peter Cathedral Chimes
    #    Placed distinctly back-left & elevated (azimuth ~ -55 deg, elevation +32 deg)
    #    with a gentle Marienplatz square echo across to the right (+48 deg)
    for beat_start, beat_dur, n_name, vel in chimes:
        t_sec = beat_start * BEAT_SEC
        start_idx = int(round(t_sec * SAMPLE_RATE))
        freq = midi_to_freq(note_to_midi(n_name))
        dur_sec = beat_dur * BEAT_SEC
        bell = synth_cathedral_chime(freq, dur_sec, vel=vel)

        # Direct elevated cathedral tower bell at azimuth ~ -55 deg
        cl, cr = binaural_spatialize(
            bell,
            azimuth_deg=-55.0,
            elevation_deg=+32.0,
            distance_m=2.15,
            early_reflections=0.22,
        )
        add_circular_stereo(stereo_mix, start_idx, cl, cr)

        # Subtle Marienplatz facade echo (145 ms later, far-right +52 deg)
        echo_delay = int(round(0.145 * SAMPLE_RATE))
        el, er = binaural_spatialize(
            bell * 0.24,
            azimuth_deg=+52.0,
            elevation_deg=+18.0,
            distance_m=3.6,
            early_reflections=0.10,
        )
        add_circular_stereo(stereo_mix, start_idx + echo_delay, el, er)

        # Clean mono stem for Apple USDZ SpatialAudio ("MunichChimes")
        add_circular_mono(chimes_mono, start_idx, bell * 1.10)

    # 5. Delicate Sleigh-Bell & Winter Wind-Chime Shimmer sweeping across upper soundstage
    wind_notes = ["F6", "A6", "C7", "D7", "F7", "C7"]
    for bar_idx in range(NUM_BARS):
        t1 = bar_idx * BAR_SEC
        idx1 = int(round(t1 * SAMPLE_RATE))
        bell1 = synth_sleigh_bell(vel=0.58 if bar_idx >= 12 else 0.44, rng=rng)
        add_circular_mono(sleigh_mono, idx1, bell1)
        add_circular_mono(chimes_mono, idx1, bell1 * 0.80)

        if bar_idx % 2 == 1:
            t3 = bar_idx * BAR_SEC + 2.0 * BEAT_SEC
            idx3 = int(round(t3 * SAMPLE_RATE))
            bell3 = synth_sleigh_bell(vel=0.34, rng=rng)
            add_circular_mono(sleigh_mono, idx3, bell3)
            add_circular_mono(chimes_mono, idx3, bell3 * 0.65)

        # Crystalline wind-chime sweep on phrase transitions (every 4 bars)
        if bar_idx % 4 == 3:
            for k, wn in enumerate(wind_notes):
                tw = bar_idx * BAR_SEC + 1.15 + k * 0.11
                idxw = int(round(tw * SAMPLE_RATE))
                wc = synth_wind_chime(midi_to_freq(note_to_midi(wn)), vel=0.42)
                # Sweep cleanly left-to-right (-75 deg -> +75 deg) overhead (+42 deg)
                az_w = -75.0 + 150.0 * (k / max(1, len(wind_notes) - 1))
                if (bar_idx // 4) % 2 == 1:
                    az_w = -az_w
                wl, wr = binaural_spatialize(wc, azimuth_deg=az_w, elevation_deg=+42.0, distance_m=1.45, early_reflections=0.14)
                add_circular_stereo(stereo_mix, idxw, wl, wr)
                add_circular_mono(chimes_mono, idxw, wc * 0.72)

    # Continuous upper-soundstage left-to-right sweep for sleigh bells (-80 deg <-> +80 deg, 4 cycles)
    sleigh_az_rad = np.radians(80.0 * np.sin(2.0 * math.pi * 4.0 * t_norm))
    sl_l, sl_r = binaural_orbit_bus(
        sleigh_mono,
        azimuth_rad_t=sleigh_az_rad,
        elevation_deg=38.0,
        distance_m=1.30,
        early_reflections=0.12,
    )
    stereo_mix[0] += sl_l
    stereo_mix[1] += sl_r

    # 6. Lush circular reverb + warm master EQ + -1.0 dBFS peak normalization
    stereo_mix = apply_circular_reverb_stereo(stereo_mix, wet_mix=0.28)
    stereo_mix = apply_warm_master_eq_stereo(stereo_mix)
    stereo_mix = normalize_peak_dbfs(stereo_mix, peak_dbfs=-1.0, soft_sat=1.06)

    main_mono = apply_circular_reverb_mono(main_mono, wet_mix=0.22)
    main_mono = apply_warm_master_eq_mono(main_mono)
    main_mono = normalize_peak_dbfs(main_mono, peak_dbfs=-1.0, soft_sat=1.05)

    chimes_mono = apply_circular_reverb_mono(chimes_mono, wet_mix=0.26)
    chimes_mono = apply_warm_master_eq_mono(chimes_mono)
    chimes_mono = normalize_peak_dbfs(chimes_mono, peak_dbfs=-1.0, soft_sat=1.04)

    return stereo_mix, main_mono, chimes_mono


def write_wav(path: Path, stereo: np.ndarray) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    n_frames = stereo.shape[1]
    interleaved = np.empty(n_frames * 2, dtype=np.int16)
    interleaved[0::2] = np.clip(np.round(stereo[0] * 32767.0), -32768, 32767).astype(np.int16)
    interleaved[1::2] = np.clip(np.round(stereo[1] * 32767.0), -32768, 32767).astype(np.int16)
    with wave.open(str(path), "wb") as wf:
        wf.setnchannels(2)
        wf.setsampwidth(2)
        wf.setframerate(SAMPLE_RATE)
        wf.writeframes(interleaved.tobytes())


def write_mono_wav(path: Path, mono: np.ndarray) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    samples = np.clip(np.round(mono * 32767.0), -32768, 32767).astype(np.int16)
    with wave.open(str(path), "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(SAMPLE_RATE)
        wf.writeframes(samples.tobytes())


def encode_mono_m4a(mono: np.ndarray, mono_m4a_path: Path, bitrate_kbps: int = 128) -> None:
    """Encode a 48 kHz mono numpy signal to AAC M4A via macOS afconvert (or ffmpeg)."""
    rms = math.sqrt(float(np.mean(mono ** 2)))
    rms_db = 20.0 * math.log10(max(rms, 1e-9))
    peak_db = 20.0 * math.log10(max(float(np.max(np.abs(mono))), 1e-9))

    mono_m4a_path.parent.mkdir(parents=True, exist_ok=True)
    afconvert = shutil.which("afconvert") or "/usr/bin/afconvert"
    ffmpeg = shutil.which("ffmpeg") or "/opt/homebrew/bin/ffmpeg"

    with tempfile.TemporaryDirectory(prefix="mono_audio_") as tmp:
        mono_wav = Path(tmp) / f"{mono_m4a_path.stem}.wav"
        write_mono_wav(mono_wav, mono)

        if os.path.exists(afconvert):
            subprocess.run(
                [
                    afconvert, "-f", "m4af", "-d", "aac",
                    "-c", "1", "-b", str(bitrate_kbps * 1000), "-q", "127",
                    str(mono_wav), str(mono_m4a_path),
                ],
                check=True,
            )
        else:
            subprocess.run(
                [
                    ffmpeg, "-y", "-loglevel", "error",
                    "-i", str(mono_wav),
                    "-codec:a", "aac", "-b:a", f"{bitrate_kbps}k",
                    "-ar", str(SAMPLE_RATE), "-ac", "1",
                    str(mono_m4a_path),
                ],
                check=True,
            )

    print(
        f"Wrote {mono_m4a_path} ({mono_m4a_path.stat().st_size / 1e3:.1f} KB, "
        f"mono 48kHz {bitrate_kbps}kbps, peak={peak_db:.2f} dBFS, RMS={rms_db:.2f} dBFS)"
    )


def render_shake_sfx(dur_sec: float = 1.25) -> np.ndarray:
    """
    Synthesize a crisp, wide-spatial ~1.25s stereo snow-globe shake + sleigh-bell
    and crystalline shimmer sound effect.
    """
    rng = np.random.default_rng(20271225)
    n = int(round(dur_sec * SAMPLE_RATE))
    t = np.arange(n, dtype=np.float64) / SAMPLE_RATE
    mix = np.zeros((2, n), dtype=np.float64)

    def add_slice(start_sec: float, sig_l: np.ndarray, sig_r: np.ndarray) -> None:
        s = int(round(start_sec * SAMPLE_RATE))
        if s >= n:
            return
        end = min(n, s + len(sig_l))
        length = end - s
        if length > 0:
            mix[0, s:end] += sig_l[:length]
            mix[1, s:end] += sig_r[:length]

    # 1. Wide stereo liquid-in-glass snow-globe swish (two shake strokes + settling swirl)
    freqs = np.fft.rfftfreq(n, d=1.0 / SAMPLE_RATE)
    white_l = rng.standard_normal(n)
    white_r = rng.standard_normal(n)
    bp = ((freqs / 420.0) ** 2 / (1.0 + (freqs / 420.0) ** 2)) / (1.0 + (freqs / 1850.0) ** 2)
    swirl_l = np.fft.irfft(np.fft.rfft(white_l) * bp, n=n)
    swirl_r = np.fft.irfft(np.fft.rfft(white_r) * bp, n=n)
    swirl_l /= max(float(np.max(np.abs(swirl_l))), 1e-9)
    swirl_r /= max(float(np.max(np.abs(swirl_r))), 1e-9)

    env_swish = (
        0.58 * np.exp(-0.5 * ((t - 0.09) / 0.055) ** 2)
        + 0.76 * np.exp(-0.5 * ((t - 0.27) / 0.075) ** 2)
        + 0.36 * np.exp(-0.5 * ((t - 0.50) / 0.17) ** 2)
    )
    # Wide left-to-right stereo slosh
    pan_slosh = 0.75 * np.sin(2.0 * math.pi * 2.8 * t)
    mix[0] += swirl_l * env_swish * (0.55 - 0.42 * pan_slosh) * 0.28
    mix[1] += swirl_r * env_swish * (0.55 + 0.42 * pan_slosh) * 0.28

    # 2. Glass dome crystal resonance ping on onset
    glass_t = np.arange(int(0.35 * SAMPLE_RATE), dtype=np.float64) / SAMPLE_RATE
    glass_att = np.minimum(glass_t / 0.004, 1.0)
    glass_sig = (
        0.58 * np.sin(2.0 * math.pi * 1980.0 * glass_t) * np.exp(-15.0 * glass_t)
        + 0.38 * np.sin(2.0 * math.pi * 3190.0 * glass_t) * np.exp(-21.0 * glass_t)
    ) * glass_att * 0.10
    gl, gr = binaural_spatialize(glass_sig, azimuth_deg=-25.0, elevation_deg=15.0, distance_m=1.1, early_reflections=0.10)
    add_slice(0.03, gl, gr)

    # 3. Wide spatial sleigh-bell jingles on the shake strokes
    bell_hits = [
        (0.05, 0.82, -65.0),
        (0.16, 0.60, +42.0),
        (0.25, 0.96, +72.0),
        (0.37, 0.66, -54.0),
        (0.50, 0.42, +32.0),
    ]
    for onset, vel, az in bell_hits:
        bell = synth_sleigh_bell(vel=vel * 1.4, rng=rng)
        bl, br = binaural_spatialize(bell, azimuth_deg=az, elevation_deg=32.0, distance_m=1.15, early_reflections=0.12)
        add_slice(onset, bl, br)

    # 4. Enchanting F-major crystalline music-box cascade sweeping across the dome
    sparkle_notes = [
        (0.14, "F6", 0.42, -70.0),
        (0.22, "A6", 0.48, +58.0),
        (0.30, "C7", 0.54, -46.0),
        (0.39, "D7", 0.46, +66.0),
        (0.48, "F7", 0.50, -28.0),
        (0.60, "C7", 0.34, +38.0),
    ]
    for onset, note_name, vel, az in sparkle_notes:
        freq = midi_to_freq(note_to_midi(note_name))
        sp_dur = 0.55
        sp_n = int(sp_dur * SAMPLE_RATE)
        st = np.arange(sp_n, dtype=np.float64) / SAMPLE_RATE
        sp_att = np.minimum(st / 0.003, 1.0)
        sp = (
            1.00 * np.sin(2.0 * math.pi * freq * st) * np.exp(-6.5 * st)
            + 0.25 * np.sin(2.0 * math.pi * (2.0 * freq) * st) * np.exp(-12.0 * st)
            + 0.10 * np.sin(2.0 * math.pi * (2.756 * freq) * st) * np.exp(-18.0 * st)
        ) * sp_att * vel * 0.24
        sl, sr = binaural_spatialize(sp, azimuth_deg=az, elevation_deg=28.0, distance_m=1.2, early_reflections=0.12)
        add_slice(onset, sl, sr)

    # 5. Clean fade-in (5ms) and smooth fade-out (last 180ms)
    fade_in = int(0.005 * SAMPLE_RATE)
    fade_out = int(0.180 * SAMPLE_RATE)
    mix[:, :fade_in] *= np.linspace(0.0, 1.0, fade_in)
    mix[:, -fade_out:] *= 0.5 + 0.5 * np.cos(math.pi * np.linspace(0.0, 1.0, fade_out))

    # Normalize to -1.0 dBFS (0.891)
    peak = float(np.max(np.abs(mix)))
    if peak > 0.0:
        mix *= 0.891 / peak

    return mix


def generate_shake_sfx_mp3(mp3_path: Path) -> None:
    """Synthesize and encode web/assets/shake_sfx.mp3 (48 kHz stereo, 192 kbps)."""
    sfx = render_shake_sfx(dur_sec=1.25)
    mp3_path.parent.mkdir(parents=True, exist_ok=True)
    ffmpeg = shutil.which("ffmpeg") or "/opt/homebrew/bin/ffmpeg"

    with tempfile.TemporaryDirectory(prefix="shake_sfx_") as tmp:
        sfx_wav = Path(tmp) / "shake_sfx.wav"
        write_wav(sfx_wav, sfx)
        subprocess.run(
            [
                ffmpeg, "-y", "-loglevel", "error",
                "-i", str(sfx_wav),
                "-codec:a", "libmp3lame", "-b:a", "192k",
                "-ar", str(SAMPLE_RATE), "-ac", "2",
                str(mp3_path),
            ],
            check=True,
        )

    peak_db = 20.0 * math.log10(max(float(np.max(np.abs(sfx))), 1e-9))
    print(f"Wrote {mp3_path} ({mp3_path.stat().st_size / 1e3:.1f} KB, 1.25s stereo, peak={peak_db:.2f} dBFS)")


def main() -> None:
    repo_root = Path(__file__).resolve().parent.parent
    wav_path = repo_root / "audio" / "christmas_loop.wav"
    m4a_audio_path = repo_root / "audio" / "christmas_loop.m4a"
    m4a_mono_path = repo_root / "audio" / "christmas_loop_mono.m4a"
    chimes_mono_path = repo_root / "audio" / "munich_chimes_mono.m4a"
    m4a_web_path = repo_root / "web" / "assets" / "christmas_loop.m4a"
    mp3_web_path = repo_root / "web" / "assets" / "christmas_loop.mp3"
    shake_mp3_path = repo_root / "web" / "assets" / "shake_sfx.mp3"

    print(f"Synthesizing {DURATION:.1f}s 3D binaural spatial Christmas arrangement + 2 mono USDZ stems at {SAMPLE_RATE} Hz...")
    stereo, main_mono, chimes_mono = render_all_buses()

    # Diagnostics: loop boundary continuity, loudness, and stereo width (L-R side energy)
    diff_l = abs(float(stereo[0, 0] - stereo[0, -1]))
    diff_r = abs(float(stereo[1, 0] - stereo[1, -1]))
    rms = math.sqrt(float(np.mean(stereo ** 2)))
    rms_db = 20.0 * math.log10(max(rms, 1e-9))
    peak_db = 20.0 * math.log10(max(float(np.max(np.abs(stereo))), 1e-9))
    mid = 0.5 * (stereo[0] + stereo[1])
    side = 0.5 * (stereo[0] - stereo[1])
    side_ratio = math.sqrt(float(np.mean(side ** 2))) / max(math.sqrt(float(np.mean(mid ** 2))), 1e-9)

    write_wav(wav_path, stereo)
    print(f"Wrote {wav_path} ({wav_path.stat().st_size / 1e6:.2f} MB)")
    print(
        f"Stereo stats: peak={peak_db:.2f} dBFS, RMS={rms_db:.2f} dBFS, "
        f"side/mid={side_ratio:.2f}, loop_seam_diff=({diff_l:.5f}, {diff_r:.5f})"
    )

    mp3_web_path.parent.mkdir(parents=True, exist_ok=True)
    ffmpeg = shutil.which("ffmpeg") or "/opt/homebrew/bin/ffmpeg"
    afconvert = shutil.which("afconvert") or "/usr/bin/afconvert"

    # Encode stereo binaural MP3 (192 kbps) for Web & Android Scene Viewer
    subprocess.run(
        [
            ffmpeg, "-y", "-loglevel", "error",
            "-i", str(wav_path),
            "-codec:a", "libmp3lame", "-b:a", "192k",
            "-ar", str(SAMPLE_RATE), "-ac", "2",
            str(mp3_web_path),
        ],
        check=True,
    )
    print(f"Wrote {mp3_web_path} ({mp3_web_path.stat().st_size / 1e3:.1f} KB)")

    # Encode stereo M4A (AAC 192 kbps)
    if os.path.exists(afconvert):
        subprocess.run(
            [
                afconvert, "-f", "m4af", "-d", "aac",
                "-b", "192000", "-q", "127",
                str(wav_path), str(m4a_audio_path),
            ],
            check=True,
        )
    else:
        subprocess.run(
            [
                ffmpeg, "-y", "-loglevel", "error",
                "-i", str(wav_path),
                "-codec:a", "aac", "-b:a", "192k",
                "-ar", str(SAMPLE_RATE), "-ac", "2",
                str(m4a_audio_path),
            ],
            check=True,
        )
    shutil.copy2(m4a_audio_path, m4a_web_path)
    print(f"Wrote {m4a_audio_path} & {m4a_web_path} ({m4a_audio_path.stat().st_size / 1e3:.1f} KB)")

    # Encode the TWO separate mono spatial stems for Apple USDZ SpatialAudio
    encode_mono_m4a(main_mono, m4a_mono_path, bitrate_kbps=128)
    encode_mono_m4a(chimes_mono, chimes_mono_path, bitrate_kbps=96)

    # Generate wide-spatial snow-globe shake + sleigh-bell shimmer SFX
    generate_shake_sfx_mp3(shake_mp3_path)


if __name__ == "__main__":
    main()
