#!/usr/bin/env python3
"""
Synthesizes a warm, lush ~48-second seamless spatial Christmas audio loop
blending "Stille Nacht" (Silent Night) and "O Tannenbaum" in F Major (3/4, 90 BPM).

Arrangement:
  - Celesta / German music-box lead (subtly orbiting stereo/binaural field)
  - Plucked concert harp arpeggios (wide stereo)
  - Warm detuned chamber string pad (lush harmonic bed)
  - Delicate winter sleigh-bell shimmer (counter-orbiting sparkles)
  - Circular FFT lush warm hall reverb (mathematically seamless loop boundary)

Outputs:
  - audio/christmas_loop.wav (48 kHz, 16-bit stereo)
  - web/assets/christmas_loop.mp3 (192 kbps stereo via ffmpeg)
  - audio/christmas_loop.m4a (192 kbps AAC stereo via afconvert/ffmpeg)
  - web/assets/christmas_loop.m4a (copy for web / USDZ tooling)
  - audio/christmas_loop_mono.m4a (48 kHz, 1-ch mono AAC 128 kbps, -1.0 dBFS peak for Apple USDZ SpatialAudio)
  - web/assets/shake_sfx.mp3 (~1.25s snow-globe shake + sleigh-bell shimmer SFX)
"""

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


def add_circular(buf: np.ndarray, start_idx: int, sig_l: np.ndarray, sig_r: np.ndarray) -> None:
    """Add stereo signal into circular buffer of length N_SAMPLES."""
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


def spatial_pan(mono: np.ndarray, pan: float) -> tuple[np.ndarray, np.ndarray]:
    """
    Gentle binaural-inspired stereo panning with constant-power ILD,
    subtle interaural time difference (ITD up to ~0.30 ms), and mild head-shadowing.
    pan in [-1.0 (left), +1.0 (right)].
    """
    pan = max(-1.0, min(1.0, pan))
    angle = (pan + 1.0) * 0.25 * math.pi
    gain_l = math.cos(angle)
    gain_r = math.sin(angle)

    # Subtle ITD shift (up to ~14 samples = 0.29 ms at 48 kHz)
    delay_samples = int(round(abs(pan) * 14))
    if delay_samples > 0:
        delayed = np.empty_like(mono)
        delayed[:delay_samples] = 0.0
        delayed[delay_samples:] = mono[:-delay_samples]
        # Simple 1-pole head-shadow low-pass on the far ear
        alpha = 0.18 * abs(pan)
        shadowed = (1.0 - alpha) * delayed + alpha * np.roll(delayed, 1)
        shadowed[0] = delayed[0]
        if pan > 0:
            return shadowed * gain_l, mono * gain_r
        else:
            return mono * gain_l, shadowed * gain_r
    return mono * gain_l, mono * gain_r


def synth_celesta(freq: float, dur: float, vel: float = 0.85) -> np.ndarray:
    """Warm German music-box / celesta note with soft felt hammer transient."""
    total_dur = max(dur + 1.4, 1.8)
    n = int(total_dur * SAMPLE_RATE)
    t = np.arange(n, dtype=np.float64) / SAMPLE_RATE

    # Soft attack (4ms) + warm bell decay
    attack = np.minimum(t / 0.004, 1.0)
    # Slightly faster decay for higher notes
    decay_rate = 1.65 + (freq / 1200.0) * 1.1

    sig = (
        1.00 * np.sin(2.0 * math.pi * freq * t) * np.exp(-decay_rate * t)
        + 0.32 * np.sin(2.0 * math.pi * (2.0 * freq) * t + 0.2) * np.exp(-(decay_rate * 2.2) * t)
        + 0.11 * np.sin(2.0 * math.pi * (3.0 * freq) * t + 0.5) * np.exp(-(decay_rate * 3.8) * t)
        # Subtle celesta/tine metallic shimmer partial (decays rapidly)
        + 0.09 * np.sin(2.0 * math.pi * (2.756 * freq) * t) * np.exp(-16.0 * t)
        + 0.04 * np.sin(2.0 * math.pi * (5.404 * freq) * t) * np.exp(-28.0 * t)
    )

    # Gentle woody hammer thump at onset
    hammer = 0.05 * np.sin(2.0 * math.pi * (freq * 0.5) * t) * np.exp(-55.0 * t)
    out = (sig + hammer) * attack * vel * 0.28

    # Smooth tail fade-out
    fade = min(int(0.05 * SAMPLE_RATE), n)
    out[-fade:] *= np.linspace(1.0, 0.0, fade)
    return out


def synth_harp(freq: float, dur: float, vel: float = 0.7) -> np.ndarray:
    """Warm plucked concert harp note."""
    total_dur = max(dur + 1.1, 1.5)
    n = int(total_dur * SAMPLE_RATE)
    t = np.arange(n, dtype=np.float64) / SAMPLE_RATE

    attack = np.minimum(t / 0.007, 1.0)
    base_decay = 1.9 + (freq / 900.0) * 0.9

    sig = (
        1.00 * np.sin(2.0 * math.pi * freq * t) * np.exp(-base_decay * t)
        + 0.42 * np.sin(2.0 * math.pi * 2.0 * freq * t) * np.exp(-(base_decay * 1.8) * t)
        + 0.18 * np.sin(2.0 * math.pi * 3.0 * freq * t) * np.exp(-(base_decay * 2.9) * t)
        + 0.07 * np.sin(2.0 * math.pi * 4.0 * freq * t) * np.exp(-(base_decay * 4.5) * t)
    )
    out = sig * attack * vel * 0.14
    fade = min(int(0.05 * SAMPLE_RATE), n)
    out[-fade:] *= np.linspace(1.0, 0.0, fade)
    return out


def synth_string_voice(freq: float, dur: float, vel: float = 0.6, seed: int = 0) -> np.ndarray:
    """Warm, lush chamber string pad voice with gentle detuning and vibrato."""
    release = 0.65
    total_dur = dur + release
    n = int(total_dur * SAMPLE_RATE)
    t = np.arange(n, dtype=np.float64) / SAMPLE_RATE

    # Smooth ADSR envelope
    att_t = min(0.45, dur * 0.45)
    env = np.ones(n, dtype=np.float64)
    att_n = int(att_t * SAMPLE_RATE)
    if att_n > 0:
        env[:att_n] = 0.5 - 0.5 * np.cos(math.pi * np.linspace(0.0, 1.0, att_n))
    rel_start = int(dur * SAMPLE_RATE)
    rel_n = n - rel_start
    if rel_n > 0:
        env[rel_start:] = 0.5 + 0.5 * np.cos(math.pi * np.linspace(0.0, 1.0, rel_n))

    # Gentle vibrato ramping in softly
    vib_depth = 0.0022 * np.minimum(t / 0.8, 1.0)
    vib = np.sin(2.0 * math.pi * 4.7 * t + seed * 1.3) * vib_depth

    sig = np.zeros(n, dtype=np.float64)
    detunes = (-0.0030, 0.0, +0.0032)
    for idx, d in enumerate(detunes):
        f_inst = freq * (1.0 + d)
        phase = 2.0 * math.pi * f_inst * (t + vib / (2.0 * math.pi * 4.7)) + (seed + idx) * 1.7
        # Warm bowed string spectrum (soft rolloff, no harsh highs)
        sig += (
            1.00 * np.sin(phase)
            + 0.42 * np.sin(2.0 * phase)
            + 0.18 * np.sin(3.0 * phase)
            + 0.07 * np.sin(4.0 * phase)
            + 0.03 * np.sin(5.0 * phase)
        )
    sig /= len(detunes)
    return sig * env * vel * 0.075


def synth_sleigh_bell(vel: float = 0.5, rng: np.random.Generator | None = None) -> np.ndarray:
    """Delicate, sparkling winter sleigh-bell shimmer."""
    if rng is None:
        rng = np.random.default_rng(42)
    dur = 0.42
    n = int(dur * SAMPLE_RATE)
    t = np.arange(n, dtype=np.float64) / SAMPLE_RATE

    # Cluster of small jingle bell metallic modes
    sig = np.zeros(n, dtype=np.float64)
    base_freqs = [3180.0, 4120.0, 5240.0, 6480.0, 7910.0, 9150.0]
    for f0 in base_freqs:
        f = f0 * rng.uniform(0.97, 1.03)
        decay = rng.uniform(11.0, 18.0)
        amp = rng.uniform(0.5, 1.0) / len(base_freqs)
        # Subtle multi-shake micro-bursts
        shake = 1.0 + 0.35 * np.sin(2.0 * math.pi * 24.0 * t) * np.exp(-8.0 * t)
        sig += amp * np.sin(2.0 * math.pi * f * t + rng.uniform(0, 6.28)) * np.exp(-decay * t) * shake

    attack = np.minimum(t / 0.006, 1.0)
    out = sig * attack * vel * 0.085
    fade = int(0.03 * SAMPLE_RATE)
    out[-fade:] *= np.linspace(1.0, 0.0, fade)
    return out


def make_hall_ir(ir_sec: float = 2.4) -> tuple[np.ndarray, np.ndarray]:
    """Synthesize a lush, warm stereo concert-hall impulse response."""
    rng = np.random.default_rng(2027)
    n = int(ir_sec * SAMPLE_RATE)
    t = np.arange(n, dtype=np.float64) / SAMPLE_RATE

    # Smooth exponential velvet noise tail
    decay_l = np.exp(-2.7 * t)
    decay_r = np.exp(-2.65 * t)
    noise_l = rng.standard_normal(n) * decay_l
    noise_r = rng.standard_normal(n) * decay_r

    # Pre-delay 18 ms + soft build-up (no harsh slap)
    predelay = int(0.018 * SAMPLE_RATE)
    ir_l = np.zeros(n, dtype=np.float64)
    ir_r = np.zeros(n, dtype=np.float64)
    buildup = np.minimum(t[:-predelay] / 0.045, 1.0)
    ir_l[predelay:] = noise_l[:-predelay] * buildup
    ir_r[predelay:] = noise_r[:-predelay] * buildup

    # Warm early reflections (classic wooden hall)
    early_taps = [
        (0.021, 0.24, 0.16),
        (0.034, 0.15, 0.23),
        (0.049, 0.19, 0.13),
        (0.067, 0.12, 0.18),
        (0.089, 0.13, 0.11),
    ]
    for sec, gl, gr in early_taps:
        idx = int(sec * SAMPLE_RATE)
        ir_l[idx] += gl
        ir_r[idx] += gr

    # Warm low-pass damping on the hall IR via frequency domain (~3.2 kHz rolloff)
    freqs = np.fft.rfftfreq(n, d=1.0 / SAMPLE_RATE)
    lpf = 1.0 / (1.0 + (freqs / 3200.0) ** 2)
    hpf = (freqs ** 2) / (freqs ** 2 + 90.0 ** 2)
    filt = lpf * hpf

    ir_l = np.fft.irfft(np.fft.rfft(ir_l) * filt, n=n)
    ir_r = np.fft.irfft(np.fft.rfft(ir_r) * filt, n=n)

    # Normalize IR energy
    energy = math.sqrt(np.sum(ir_l ** 2 + ir_r ** 2) * 0.5)
    ir_l /= energy
    ir_r /= energy
    return ir_l, ir_r


def apply_circular_reverb(dry: np.ndarray, wet_mix: float = 0.34) -> np.ndarray:
    """Apply circular FFT stereo reverb so the loop wraps with mathematical perfection."""
    ir_l, ir_r = make_hall_ir(2.4)
    ir_l_pad = np.zeros(N_SAMPLES, dtype=np.float64)
    ir_r_pad = np.zeros(N_SAMPLES, dtype=np.float64)
    ir_l_pad[:len(ir_l)] = ir_l
    ir_r_pad[:len(ir_r)] = ir_r

    spec_l = np.fft.rfft(dry[0])
    spec_r = np.fft.rfft(dry[1])
    h_l = np.fft.rfft(ir_l_pad)
    h_r = np.fft.rfft(ir_r_pad)

    # Slight cross-feed between L and R for natural hall spaciousness
    wet_l = np.fft.irfft(spec_l * h_l + 0.25 * spec_r * h_r, n=N_SAMPLES)
    wet_r = np.fft.irfft(spec_r * h_r + 0.25 * spec_l * h_l, n=N_SAMPLES)

    out = np.empty_like(dry)
    out[0] = dry[0] * (1.0 - 0.15 * wet_mix) + wet_l * wet_mix
    out[1] = dry[1] * (1.0 - 0.15 * wet_mix) + wet_r * wet_mix
    return out


def apply_warm_master_eq(stereo: np.ndarray) -> np.ndarray:
    """Gentle master warmth: soft rolloff above 10.5 kHz + sub-bass cleanup below 32 Hz."""
    freqs = np.fft.rfftfreq(N_SAMPLES, d=1.0 / SAMPLE_RATE)
    # Gentle musical low-pass warmth
    lpf = 1.0 / np.sqrt(1.0 + (freqs / 10500.0) ** 4)
    # Warm low-mid body (+1.2 dB around 220 Hz)
    warm_bump = 1.0 + 0.14 * np.exp(-0.5 * ((freqs - 220.0) / 140.0) ** 2)
    # Clean DC & sub-rumble
    hpf = (freqs ** 2) / (freqs ** 2 + 32.0 ** 2)
    curve = lpf * warm_bump * hpf

    out = np.empty_like(stereo)
    out[0] = np.fft.irfft(np.fft.rfft(stereo[0]) * curve, n=N_SAMPLES)
    out[1] = np.fft.irfft(np.fft.rfft(stereo[1]) * curve, n=N_SAMPLES)
    return out


def build_score():
    """
    24-bar score in F Major (3/4, 90 BPM, 2.0s/bar = 48.0s total).
      Bars 0..11:  Stille Nacht (Silent Night)
      Bars 12..23: O Tannenbaum
    """
    # Melody notes: (bar_beat_start_in_beats, duration_in_beats, note_name, velocity)
    # Total beats = 24 * 3 = 72 beats
    melody = [
        # --- Stille Nacht (Bars 0..11, beats 0..36) ---
        # Bar 0 (F): C5. D5 C5
        (0.0, 1.5, "C5", 0.88), (1.5, 0.5, "D5", 0.78), (2.0, 1.0, "C5", 0.82),
        # Bar 1 (F): A4---
        (3.0, 3.0, "A4", 0.85),
        # Bar 2 (F): C5. D5 C5
        (6.0, 1.5, "C5", 0.88), (7.5, 0.5, "D5", 0.78), (8.0, 1.0, "C5", 0.82),
        # Bar 3 (F): A4---
        (9.0, 3.0, "A4", 0.85),
        # Bar 4 (C7): G5- G5
        (12.0, 2.0, "G5", 0.94), (14.0, 1.0, "G5", 0.86),
        # Bar 5 (C7): E5---
        (15.0, 3.0, "E5", 0.90),
        # Bar 6 (F): F5- F5
        (18.0, 2.0, "F5", 0.92), (20.0, 1.0, "F5", 0.84),
        # Bar 7 (F): C5---
        (21.0, 3.0, "C5", 0.86),
        # Bar 8 (Bb): D5- D5
        (24.0, 2.0, "D5", 0.90), (26.0, 1.0, "D5", 0.84),
        # Bar 9 (Bb): F5. E5 D5
        (27.0, 1.5, "F5", 0.94), (28.5, 0.5, "E5", 0.82), (29.0, 1.0, "D5", 0.86),
        # Bar 10 (F/C -> C7): C5. A4 G4
        (30.0, 1.5, "C5", 0.88), (31.5, 0.5, "A4", 0.80), (32.0, 1.0, "G4", 0.82),
        # Bar 11 (F -> pickup C5): F4-- | C5 (pickup to O Tannenbaum)
        (33.0, 2.0, "F4", 0.84), (35.0, 1.0, "C5", 0.82),

        # --- O Tannenbaum (Bars 12..23, beats 36..72) ---
        # Bar 12 (F): F5. F5 F5 G5
        (36.0, 0.75, "F5", 0.92), (36.75, 0.25, "F5", 0.76), (37.0, 1.0, "F5", 0.88), (38.0, 1.0, "G5", 0.86),
        # Bar 13 (F/Dm7): A5. A5 A5- A5
        (39.0, 0.75, "A5", 0.95), (39.75, 0.25, "A5", 0.78), (40.0, 1.5, "A5", 0.90), (41.5, 0.5, "A5", 0.80),
        # Bar 14 (Gm7 -> C7): G5 A5 Bb5 E5
        (42.0, 0.5, "G5", 0.84), (42.5, 0.5, "A5", 0.86), (43.0, 1.0, "Bb5", 0.92), (44.0, 1.0, "E5", 0.86),
        # Bar 15 (F): G5 F5- C6
        (45.0, 1.0, "G5", 0.88), (46.0, 1.5, "F5", 0.90), (47.5, 0.5, "C6", 0.85),
        # Bar 16 (F -> Dm): C6 A5 D6- C6
        (48.0, 0.5, "C6", 0.92), (48.5, 0.5, "A5", 0.84), (49.0, 1.5, "D6", 0.96), (50.5, 0.5, "C6", 0.84),
        # Bar 17 (Gm7 -> C7): C6 Bb5 Bb5- Bb5
        (51.0, 0.5, "C6", 0.88), (51.5, 0.5, "Bb5", 0.84), (52.0, 1.5, "Bb5", 0.90), (53.5, 0.5, "Bb5", 0.80),
        # Bar 18 (C7): Bb5 G5 C6- Bb5
        (54.0, 0.5, "Bb5", 0.88), (54.5, 0.5, "G5", 0.82), (55.0, 1.5, "C6", 0.94), (56.5, 0.5, "Bb5", 0.82),
        # Bar 19 (F): Bb5 A5 A5 C5
        (57.0, 0.5, "Bb5", 0.86), (57.5, 0.5, "A5", 0.84), (58.0, 1.0, "A5", 0.88), (59.0, 1.0, "C5", 0.82),
        # Bar 20 (F): F5. F5 F5 G5
        (60.0, 0.75, "F5", 0.92), (60.75, 0.25, "F5", 0.76), (61.0, 1.0, "F5", 0.88), (62.0, 1.0, "G5", 0.86),
        # Bar 21 (F/Dm7): A5. A5 A5- A5
        (63.0, 0.75, "A5", 0.95), (63.75, 0.25, "A5", 0.78), (64.0, 1.5, "A5", 0.90), (65.5, 0.5, "A5", 0.80),
        # Bar 22 (Gm7 -> C7): G5 A5 Bb5 E5
        (66.0, 0.5, "G5", 0.84), (66.5, 0.5, "A5", 0.86), (67.0, 1.0, "Bb5", 0.92), (68.0, 1.0, "E5", 0.86),
        # Bar 23 (F): G5 F5-- (warm cadence back to Bar 0)
        (69.0, 1.0, "G5", 0.86), (70.0, 2.0, "F5", 0.90),
    ]

    # Harmony progression per bar: (pad_notes, harp_arp_notes)
    # 24 bars total
    chords = [
        # Stille Nacht (0..11)
        (["F2", "C3", "F3", "A3"], ["F3", "C4", "F4", "A4", "F4", "C4"]),  # 0: F
        (["F2", "C3", "F3", "A3"], ["F3", "C4", "A4", "F4", "C4", "A3"]),  # 1: F
        (["F2", "C3", "F3", "A3"], ["F3", "C4", "F4", "A4", "F4", "C4"]),  # 2: F
        (["F2", "C3", "F3", "A3"], ["F3", "C4", "A4", "F4", "C4", "A3"]),  # 3: F
        (["C2", "G2", "E3", "Bb3"], ["C3", "G3", "E4", "Bb4", "E4", "G3"]), # 4: C7
        (["C2", "G2", "E3", "Bb3"], ["C3", "G3", "Bb3", "E4", "G4", "E4"]), # 5: C7
        (["F2", "C3", "F3", "A3"], ["F3", "C4", "F4", "A4", "C5", "A4"]),  # 6: F
        (["F2", "C3", "F3", "A3"], ["F3", "C4", "F4", "A4", "F4", "C4"]),  # 7: F
        (["Bb2", "F3", "Bb3", "D4"], ["Bb3", "F4", "Bb4", "D5", "Bb4", "F4"]), # 8: Bb
        (["Bb2", "F3", "Bb3", "D4"], ["Bb3", "F4", "D5", "Bb4", "F4", "D4"]),  # 9: Bb
        (["C2", "G2", "E3", "Bb3"], ["C3", "G3", "E4", "Bb4", "G4", "E4"]), # 10: C7
        (["F2", "C3", "F3", "A3"], ["F3", "C4", "F4", "A4", "F4", "C4"]),  # 11: F

        # O Tannenbaum (12..23)
        (["F2", "C3", "F3", "A3"], ["F3", "C4", "F4", "A4", "F4", "C4"]),  # 12: F
        (["D2", "A2", "F3", "C4"], ["D3", "A3", "F4", "A4", "F4", "A3"]),  # 13: Dm7
        (["G2", "D3", "Bb3", "E4"], ["G3", "D4", "Bb4", "C4", "G4", "E4"]), # 14: Gm7 -> C7
        (["F2", "C3", "F3", "A3"], ["F3", "C4", "F4", "A4", "C5", "A4"]),  # 15: F
        (["F2", "C3", "A3", "D4"], ["F3", "C4", "A4", "D4", "A4", "F4"]),  # 16: F -> Dm
        (["G2", "D3", "Bb3", "F4"], ["G3", "D4", "Bb4", "D5", "Bb4", "G4"]), # 17: Gm7
        (["C2", "G2", "E3", "Bb3"], ["C3", "G3", "E4", "Bb4", "G4", "E4"]), # 18: C7
        (["F2", "C3", "F3", "A3"], ["F3", "C4", "F4", "A4", "F4", "C4"]),  # 19: F
        (["F2", "C3", "F3", "A3"], ["F3", "C4", "F4", "A4", "F4", "C4"]),  # 20: F
        (["D2", "A2", "F3", "C4"], ["D3", "A3", "F4", "A4", "F4", "A3"]),  # 21: Dm7
        (["G2", "D3", "Bb3", "E4"], ["G3", "D4", "Bb4", "C4", "G4", "E4"]), # 22: Gm7 -> C7
        (["F2", "C3", "F3", "A3"], ["F3", "C4", "F4", "A4", "C5", "F4"]),  # 23: F
    ]
    return melody, chords


def render_audio() -> np.ndarray:
    rng = np.random.default_rng(1225)
    mix = np.zeros((2, N_SAMPLES), dtype=np.float64)
    melody, chords = build_score()

    # 1. Warm Chamber String Pad (1 bar per chord, smooth overlap)
    for bar_idx, (pad_notes, _) in enumerate(chords):
        start_sec = bar_idx * BAR_SEC
        start_idx = int(round(start_sec * SAMPLE_RATE))
        for v_idx, n_name in enumerate(pad_notes):
            freq = midi_to_freq(note_to_midi(n_name))
            # Bass centered, upper voices gently spread in stereo
            pan = 0.0 if v_idx == 0 else (-0.42 if v_idx % 2 == 1 else +0.42)
            vel = 0.72 if v_idx == 0 else 0.56
            voice = synth_string_voice(freq, BAR_SEC, vel=vel, seed=bar_idx * 7 + v_idx)
            l, r = spatial_pan(voice, pan)
            add_circular(mix, start_idx, l, r)

    # 2. Flowing Concert Harp Arpeggios (6 eighth notes per 3/4 bar)
    for bar_idx, (_, arp_notes) in enumerate(chords):
        for step, n_name in enumerate(arp_notes):
            beat_time = bar_idx * BAR_BEATS + step * 0.5
            # Tiny humanization (+-4 ms)
            t_sec = beat_time * BEAT_SEC + rng.uniform(-0.004, 0.004)
            start_idx = int(round(t_sec * SAMPLE_RATE))
            freq = midi_to_freq(note_to_midi(n_name))
            accent = 0.82 if step == 0 else (0.68 if step in (2, 4) else 0.56)
            harp = synth_harp(freq, 0.85, vel=accent)
            # Gentle stereo sway across the arpeggio
            pan = -0.45 + 0.90 * (step / 5.0)
            if bar_idx % 2 == 1:
                pan = -pan
            l, r = spatial_pan(harp, pan)
            add_circular(mix, start_idx, l, r)

    # 3. Celesta / Music-Box Melody (gently orbiting around the snow globe)
    for idx, (beat_start, beat_dur, n_name, vel) in enumerate(melody):
        t_sec = beat_start * BEAT_SEC
        start_idx = int(round(t_sec * SAMPLE_RATE))
        freq = midi_to_freq(note_to_midi(n_name))
        dur_sec = beat_dur * BEAT_SEC
        cel = synth_celesta(freq, dur_sec, vel=vel)
        # Slow spatial orbit around listener (2 full gentle sweeps over 48s)
        orbit_pan = 0.42 * math.sin(2.0 * math.pi * (t_sec / DURATION) * 2.0)
        l, r = spatial_pan(cel, orbit_pan)
        add_circular(mix, start_idx, l, r)

        # Delicate octave-up music-box sparkle on key downbeats
        if beat_start % 6.0 == 0.0 and beat_dur >= 0.75:
            spark = synth_celesta(freq * 2.0, dur_sec * 0.7, vel=vel * 0.24)
            sl, sr = spatial_pan(spark, -orbit_pan * 0.8)
            add_circular(mix, start_idx + int(0.012 * SAMPLE_RATE), sl, sr)

    # 4. Delicate Winter Sleigh-Bell Shimmer (counter-orbiting)
    for bar_idx in range(NUM_BARS):
        # Soft sparkle on beat 1 of every bar, lighter echo on beat 3 of alternating bars
        t1 = bar_idx * BAR_SEC
        pan1 = -0.58 * math.cos(2.0 * math.pi * (t1 / DURATION) * 3.0)
        bell1 = synth_sleigh_bell(vel=0.52 if bar_idx >= 12 else 0.38, rng=rng)
        l, r = spatial_pan(bell1, pan1)
        add_circular(mix, int(round(t1 * SAMPLE_RATE)), l, r)

        if bar_idx % 2 == 1:
            t3 = bar_idx * BAR_SEC + 2.0 * BEAT_SEC
            bell3 = synth_sleigh_bell(vel=0.28, rng=rng)
            l3, r3 = spatial_pan(bell3, -pan1 * 0.7)
            add_circular(mix, int(round(t3 * SAMPLE_RATE)), l3, r3)

    # 5. Lush circular stereo hall reverb + warm master EQ
    mix = apply_circular_reverb(mix, wet_mix=0.36)
    mix = apply_warm_master_eq(mix)

    # 6. Soft peak limiting & normalization to -1.5 dBFS (0.841)
    peak = float(np.max(np.abs(mix)))
    if peak > 0:
        mix = mix * (0.84 / peak)
    # Gentle tanh soft-saturation polish
    mix = np.tanh(mix * 1.06) / math.tanh(1.06)
    peak2 = float(np.max(np.abs(mix)))
    if peak2 > 0:
        mix = mix * (0.841 / peak2)

    return mix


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


def generate_mono_m4a_from_wav(wav_path: Path, mono_m4a_path: Path, peak_dbfs: float = -1.0) -> None:
    """
    Create a 48 kHz, 1-channel mono AAC 128 kbps M4A normalized to `peak_dbfs`
    from a stereo 16-bit WAV file. Required for Apple RealityKit / AR Quick Look
    SpatialAudio with auralMode = "spatial".
    """
    with wave.open(str(wav_path), "rb") as wf:
        n_channels = wf.getnchannels()
        sr = wf.getframerate()
        n_frames = wf.getnframes()
        raw = wf.readframes(n_frames)
    if sr != SAMPLE_RATE:
        raise ValueError(f"Expected {SAMPLE_RATE} Hz WAV, got {sr} Hz")

    data = np.frombuffer(raw, dtype=np.int16).astype(np.float64) / 32768.0
    if n_channels == 2:
        mono = 0.5 * (data[0::2] + data[1::2])
    else:
        mono = data

    # Normalize to exact target peak (-1.0 dBFS = 0.89125)
    target_peak = 10.0 ** (peak_dbfs / 20.0)
    peak = float(np.max(np.abs(mono)))
    if peak > 0.0:
        mono = mono * (target_peak / peak)

    rms = math.sqrt(float(np.mean(mono ** 2)))
    rms_db = 20.0 * math.log10(max(rms, 1e-9))
    peak_db = 20.0 * math.log10(max(float(np.max(np.abs(mono))), 1e-9))

    mono_m4a_path.parent.mkdir(parents=True, exist_ok=True)
    afconvert = shutil.which("afconvert") or "/usr/bin/afconvert"
    ffmpeg = shutil.which("ffmpeg") or "/opt/homebrew/bin/ffmpeg"

    with tempfile.TemporaryDirectory(prefix="mono_audio_") as tmp:
        mono_wav = Path(tmp) / "christmas_loop_mono.wav"
        write_mono_wav(mono_wav, mono)

        if os.path.exists(afconvert):
            subprocess.run(
                [
                    afconvert, "-f", "m4af", "-d", "aac",
                    "-c", "1", "-b", "128000", "-q", "127",
                    str(mono_wav), str(mono_m4a_path),
                ],
                check=True,
            )
        else:
            subprocess.run(
                [
                    ffmpeg, "-y", "-loglevel", "error",
                    "-i", str(mono_wav),
                    "-codec:a", "aac", "-b:a", "128k",
                    "-ar", str(SAMPLE_RATE), "-ac", "1",
                    str(mono_m4a_path),
                ],
                check=True,
            )

    print(
        f"Wrote {mono_m4a_path} ({mono_m4a_path.stat().st_size / 1e3:.1f} KB, "
        f"mono 48kHz 128kbps, peak={peak_db:.2f} dBFS, RMS={rms_db:.2f} dBFS)"
    )


def render_shake_sfx(dur_sec: float = 1.25) -> np.ndarray:
    """
    Synthesize a charming ~1.25s stereo snow-globe shake + delicate sleigh-bell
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

    # 1. Liquid-in-glass snow-globe swish (two tactile shake pulses + settling swirl)
    freqs = np.fft.rfftfreq(n, d=1.0 / SAMPLE_RATE)
    white_l = rng.standard_normal(n)
    white_r = rng.standard_normal(n)
    # Band-pass water/glass swirl noise (320 Hz - 1900 Hz, silky slope)
    bp = ((freqs / 420.0) ** 2 / (1.0 + (freqs / 420.0) ** 2)) / (1.0 + (freqs / 1650.0) ** 2)
    swirl_l = np.fft.irfft(np.fft.rfft(white_l) * bp, n=n)
    swirl_r = np.fft.irfft(np.fft.rfft(white_r) * bp, n=n)
    swirl_l /= max(float(np.max(np.abs(swirl_l))), 1e-9)
    swirl_r /= max(float(np.max(np.abs(swirl_r))), 1e-9)

    # Two distinct shake strokes (0.08s and 0.28s) + soft swirling tail (0.55s)
    env_swish = (
        0.55 * np.exp(-0.5 * ((t - 0.09) / 0.055) ** 2)
        + 0.72 * np.exp(-0.5 * ((t - 0.27) / 0.075) ** 2)
        + 0.34 * np.exp(-0.5 * ((t - 0.50) / 0.17) ** 2)
    )
    # Gentle left-to-right stereo slosh motion
    pan_slosh = 0.45 * np.sin(2.0 * math.pi * 2.8 * t)
    mix[0] += swirl_l * env_swish * (0.5 - 0.35 * pan_slosh) * 0.26
    mix[1] += swirl_r * env_swish * (0.5 + 0.35 * pan_slosh) * 0.26

    # 2. Subtle glass dome crystal resonance ping on onset
    glass_t = np.arange(int(0.35 * SAMPLE_RATE), dtype=np.float64) / SAMPLE_RATE
    glass_att = np.minimum(glass_t / 0.005, 1.0)
    glass_sig = (
        0.55 * np.sin(2.0 * math.pi * 1980.0 * glass_t) * np.exp(-16.0 * glass_t)
        + 0.35 * np.sin(2.0 * math.pi * 3190.0 * glass_t) * np.exp(-22.0 * glass_t)
    ) * glass_att * 0.09
    gl, gr = spatial_pan(glass_sig, -0.15)
    add_slice(0.03, gl, gr)

    # 3. Delicate sleigh-bell jingles on the shake strokes
    bell_hits = [
        (0.05, 0.78, -0.45),
        (0.16, 0.55, +0.25),
        (0.25, 0.92, +0.48),
        (0.37, 0.62, -0.30),
        (0.50, 0.36, +0.18),
    ]
    for onset, vel, pan in bell_hits:
        bell = synth_sleigh_bell(vel=vel * 1.45, rng=rng)
        bl, br = spatial_pan(bell, pan)
        add_slice(onset, bl, br)

    # 4. Enchanting F-major crystalline music-box / fairy-dust cascade
    sparkle_notes = [
        (0.14, "F6", 0.38, -0.40),
        (0.22, "A6", 0.44, +0.35),
        (0.30, "C7", 0.50, -0.25),
        (0.39, "D7", 0.42, +0.42),
        (0.48, "F7", 0.46, -0.15),
        (0.60, "C7", 0.30, +0.22),
    ]
    for onset, note_name, vel, pan in sparkle_notes:
        freq = midi_to_freq(note_to_midi(note_name))
        sp_dur = 0.55
        sp_n = int(sp_dur * SAMPLE_RATE)
        st = np.arange(sp_n, dtype=np.float64) / SAMPLE_RATE
        sp_att = np.minimum(st / 0.003, 1.0)
        sp = (
            1.00 * np.sin(2.0 * math.pi * freq * st) * np.exp(-6.5 * st)
            + 0.25 * np.sin(2.0 * math.pi * (2.0 * freq) * st) * np.exp(-12.0 * st)
            + 0.10 * np.sin(2.0 * math.pi * (2.756 * freq) * st) * np.exp(-18.0 * st)
        ) * sp_att * vel * 0.22
        sl, sr = spatial_pan(sp, pan)
        add_slice(onset, sl, sr)

    # 5. Clean fade-in (5ms) and smooth fade-out (last 180ms)
    fade_in = int(0.005 * SAMPLE_RATE)
    fade_out = int(0.180 * SAMPLE_RATE)
    mix[:, :fade_in] *= np.linspace(0.0, 1.0, fade_in)
    mix[:, -fade_out:] *= 0.5 + 0.5 * np.cos(math.pi * np.linspace(0.0, 1.0, fade_out))

    # Normalize to -1.5 dBFS (0.841)
    peak = float(np.max(np.abs(mix)))
    if peak > 0.0:
        mix *= 0.841 / peak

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
    m4a_web_path = repo_root / "web" / "assets" / "christmas_loop.m4a"
    mp3_web_path = repo_root / "web" / "assets" / "christmas_loop.mp3"
    shake_mp3_path = repo_root / "web" / "assets" / "shake_sfx.mp3"

    fast_mode = "--mono-and-sfx-only" in sys.argv and wav_path.exists()

    if not fast_mode:
        print(f"Synthesizing {DURATION:.1f}s stereo spatial Christmas loop at {SAMPLE_RATE} Hz...")
        stereo = render_audio()

        # Check loop boundary continuity
        diff_l = abs(float(stereo[0, 0] - stereo[0, -1]))
        diff_r = abs(float(stereo[1, 0] - stereo[1, -1]))
        rms = math.sqrt(float(np.mean(stereo ** 2)))
        rms_db = 20.0 * math.log10(max(rms, 1e-9))
        peak_db = 20.0 * math.log10(max(float(np.max(np.abs(stereo))), 1e-9))

        write_wav(wav_path, stereo)
        print(f"Wrote {wav_path} ({wav_path.stat().st_size / 1e6:.2f} MB)")
        print(f"Stats: peak={peak_db:.2f} dBFS, RMS={rms_db:.2f} dBFS, loop_seam_diff=({diff_l:.5f}, {diff_r:.5f})")

        mp3_web_path.parent.mkdir(parents=True, exist_ok=True)

        # Encode MP3 (192 kbps) via ffmpeg
        ffmpeg = shutil.which("ffmpeg") or "/opt/homebrew/bin/ffmpeg"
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

        # Encode stereo M4A (AAC 192 kbps) via macOS afconvert
        afconvert = shutil.which("afconvert") or "/usr/bin/afconvert"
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

    # Generate mono 48 kHz 128 kbps AAC (-1.0 dBFS peak) for Apple USDZ SpatialAudio
    generate_mono_m4a_from_wav(wav_path, m4a_mono_path, peak_dbfs=-1.0)

    # Generate snow-globe shake + sleigh-bell shimmer SFX
    generate_shake_sfx_mp3(shake_mp3_path)


if __name__ == "__main__":
    main()
