#!/usr/bin/env python3
"""
Renders a studio-grade, full symphonic orchestral 48-second seamless 3D binaural
Christmas arrangement blending "Stille Nacht" (Silent Night) and "O Tannenbaum"
in F Major (3/4, 90 BPM) for the Munich Christmas Snow Globe.

Powered by Apple Logic Pro / GarageBand studio multi-sampled orchestral instruments
and CoreAudio DLS rendered offline at 48 kHz / 32-bit float via `audio/render_stem.swift`,
then spatially staged in a 3D binaural concert hall with circular seamless tail-folding:
  - Symphonic Violins I & II (Logic Strings.exs) — soaring legato lead & divisi
  - Violas, Cellos & Contrabasses (Logic String Ensemble.exs) — rich 4-part foundation
  - Solo Concert Flute (Logic Flute Solo Legato.exs) — lyrical descant & winter air
  - Solo Oboe & Clarinet Choir (Logic Oboe & Clarinet Solo Legato.exs) — pastoral warmth
  - Noble French Horn Section (Logic French Horns Legato.exs) — golden Alpine brass swells
  - Concert Harp (Logic Harp.exs) — shimmering sustained waltz arpeggios & glissandi
  - Crystalline Celesta (CoreAudio DLS Celesta) — continuous 360-degree binaural snow-globe orbit
  - Orchestral Glockenspiel (Logic Glockenspiel.exs) — festive sparkling highlights
  - Ethereal Classical Choir (Logic Classical Ensemble+.exs) — cathedral loft halo on climaxes
  - Munich Cathedral Chimes (DLS Tubular Bells + bronze carillon) & Sleigh Bells — elevated Marienplatz spatial stem

Outputs:
  - audio/christmas_loop.wav (48 kHz, 16-bit stereo binaural orchestral mix, -1.0 dBFS)
  - web/assets/christmas_loop.mp3 (48 kHz stereo, 256 kbps, -1.0 dBFS)
  - audio/christmas_loop.m4a & web/assets/christmas_loop.m4a (48 kHz stereo AAC 256 kbps)
  - audio/christmas_loop_mono.m4a (48 kHz mono AAC 128 kbps — main orchestral USDZ SpatialAudio stem)
  - audio/munich_chimes_mono.m4a (48 kHz mono AAC 96 kbps — cathedral chimes/glockenspiel/sleigh-bell USDZ stem)
  - web/assets/shake_sfx.mp3 (~1.35s orchestral harp glissando + glockenspiel + snow-globe shake SFX)
"""

from __future__ import annotations

import os
import sys
import json
import math
import wave
import struct
import shutil
import tempfile
import subprocess
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor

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
BEAT_SEC = 60.0 / BPM           # 0.6666667 s per quarter note
BAR_BEATS = 3.0                 # 3/4 waltz time
BAR_SEC = BEAT_SEC * BAR_BEATS  # 2.0000000 s per bar
NUM_BARS = 24
DURATION = NUM_BARS * BAR_SEC   # 48.000000 s exact
TAIL_SEC = 6.0                  # Extra tail folded circularly for 100% seamless looping
RENDER_DURATION = DURATION + TAIL_SEC
N_SAMPLES = int(round(DURATION * SAMPLE_RATE))

LOGIC_ORCH = "/Library/Application Support/Logic/Sampler Instruments/09 Orchestral"
DLS_BANK = "/System/Library/Components/CoreAudio.component/Contents/Resources/gs_instruments.dls"

INSTRUMENTS = {
    "violins": ("exs", f"{LOGIC_ORCH}/09 Strings/Strings.exs", None),
    "low_strings": ("exs", f"{LOGIC_ORCH}/09 Strings/String Ensemble.exs", None),
    "flute": ("exs", f"{LOGIC_ORCH}/01 Woodwinds/Flute Solo Legato.exs", None),
    "oboe": ("exs", f"{LOGIC_ORCH}/01 Woodwinds/Oboe Solo Legato.exs", None),
    "clarinet": ("exs", f"{LOGIC_ORCH}/01 Woodwinds/Clarinet Solo Legato.exs", None),
    "bassoon": ("exs", f"{LOGIC_ORCH}/01 Woodwinds/Bassoon Solo Legato.exs", None),
    "horns": ("exs", f"{LOGIC_ORCH}/02 Brass/French Horns Legato.exs", None),
    "harp": ("exs", f"{LOGIC_ORCH}/06 Harp/Harp.exs", None),
    "glockenspiel": ("exs", f"{LOGIC_ORCH}/04 Tuned Percussion/Glockenspiel.exs", None),
    "choir": ("exs", f"{LOGIC_ORCH}/08 Choir/Classical Ensemble+.exs", None),
    "celesta": ("dls", DLS_BANK, 8),
    "tubular_bells": ("dls", DLS_BANK, 14),
    "timpani": ("dls", DLS_BANK, 47),
}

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


def ensure_swift_renderer(repo_root: Path) -> Path:
    src = repo_root / "audio" / "render_stem.swift"
    bin_dir = repo_root / "audio" / ".build"
    bin_path = bin_dir / "render_stem"
    bin_dir.mkdir(parents=True, exist_ok=True)
    if not bin_path.exists() or src.stat().st_mtime > bin_path.stat().st_mtime:
        print("Compiling Swift offline orchestral renderer (audio/render_stem.swift)...")
        subprocess.run(
            [
                "swiftc", "-O",
                "-module-cache-path", "/tmp/swift-module-cache",
                str(src), "-o", str(bin_path),
            ],
            check=True,
        )
    return bin_path


def read_float32_stereo_wav(path: Path) -> np.ndarray:
    """Read an IEEE float32 stereo WAV written by render_stem into shape (2, N) float64."""
    raw = path.read_bytes()
    if raw[:4] != b"RIFF" or raw[8:12] != b"WAVE":
        raise ValueError(f"Invalid WAV header: {path}")
    pos = 12
    data_bytes = None
    while pos + 8 <= len(raw):
        chunk_id = raw[pos:pos + 4]
        chunk_size = struct.unpack_from("<I", raw, pos + 4)[0]
        pos += 8
        if chunk_id == b"data":
            data_bytes = raw[pos:pos + chunk_size]
            break
        pos += chunk_size + (chunk_size & 1)
    if data_bytes is None:
        raise ValueError(f"No data chunk in WAV: {path}")
    arr = np.frombuffer(data_bytes, dtype="<f4").astype(np.float64)
    n_frames = len(arr) // 2
    out = np.empty((2, n_frames), dtype=np.float64)
    out[0] = arr[0::2][:n_frames]
    out[1] = arr[1::2][:n_frames]
    return out


def fold_circular_stereo(sig: np.ndarray) -> np.ndarray:
    """Fold a (2, N_SAMPLES + tail) rendered stem circularly into exact (2, N_SAMPLES)."""
    out = np.zeros((2, N_SAMPLES), dtype=np.float64)
    n = sig.shape[1]
    base = min(n, N_SAMPLES)
    out[:, :base] += sig[:, :base]
    if n > N_SAMPLES:
        tail = n - N_SAMPLES
        offset = 0
        while offset < tail:
            chunk = min(N_SAMPLES, tail - offset)
            out[:, :chunk] += sig[:, N_SAMPLES + offset:N_SAMPLES + offset + chunk]
            offset += chunk
    return out


def render_exs_stem(
    renderer_bin: Path,
    stem_name: str,
    inst_key: str,
    notes: list[tuple[float, float, str, int]],
    ccs: list[tuple[float, int, int]] | None = None,
    duration: float = RENDER_DURATION,
    gain: float = 1.0,
) -> np.ndarray:
    """Render one orchestral stem offline at 48 kHz float32 and fold circularly if loop."""
    inst_type, inst_path, dls_prog = INSTRUMENTS[inst_key]
    midi_notes = [
        [float(start), float(dur), float(note_to_midi(n_name)), float(max(1, min(127, vel)))]
        for (start, dur, n_name, vel) in notes
    ]
    cc_list = [[float(t), float(ctrl), float(val)] for (t, ctrl, val) in (ccs or [])]
    spec = {
        "instrument_type": inst_type,
        "instrument_path": inst_path,
        "dls_program": dls_prog,
        "sample_rate": float(SAMPLE_RATE),
        "duration": float(duration),
        "gain": float(gain),
        "notes": midi_notes,
        "ccs": cc_list,
    }

    with tempfile.TemporaryDirectory(prefix=f"stem_{stem_name}_") as tmp:
        spec_path = Path(tmp) / f"{stem_name}.json"
        wav_path = Path(tmp) / f"{stem_name}.wav"
        spec_path.write_text(json.dumps(spec), encoding="utf-8")

        last_err = None
        for attempt in range(2):
            res = subprocess.run(
                [str(renderer_bin), str(spec_path), str(wav_path)],
                capture_output=True,
                text=True,
            )
            if res.returncode == 0 and wav_path.exists():
                audio = read_float32_stereo_wav(wav_path)
                peak = float(np.max(np.abs(audio)))
                print(f"  Rendered stem '{stem_name}' ({inst_key}, {len(notes)} notes, peak={peak:.3f})")
                return audio
            last_err = res.stderr.strip()
        raise RuntimeError(f"Failed rendering stem '{stem_name}': {last_err}")


def add_circular_stereo(buf: np.ndarray, start_idx: int, sig_l: np.ndarray, sig_r: np.ndarray) -> None:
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


def binaural_spatialize(
    mono: np.ndarray,
    azimuth_deg: float,
    elevation_deg: float = 0.0,
    distance_m: float = 1.5,
    early_reflections: float = 0.14,
    circular: bool = False,
) -> tuple[np.ndarray, np.ndarray]:
    """Genuine binaural HRTF-inspired 3D spatializer for point sources."""
    az_deg = ((azimuth_deg + 180.0) % 360.0) - 180.0
    az = math.radians(az_deg)
    el = math.radians(max(-60.0, min(80.0, elevation_deg)))

    lateral = math.sin(az) * math.cos(el)
    abs_lat = abs(lateral)
    front_back = math.cos(az) * math.cos(el)

    dist = max(0.5, distance_m)
    dist_gain = 1.0 / (1.0 + 0.28 * max(0.0, dist - 1.0))

    n = len(mono)
    freqs = np.fft.rfftfreq(n, d=1.0 / SAMPLE_RATE)
    spec = np.fft.rfft(mono)

    air_fc = max(12000.0, 21000.0 / (1.0 + 0.14 * max(0.0, dist - 1.0)))
    air_lpf = 1.0 / np.sqrt(1.0 + (freqs / air_fc) ** 2)

    elev_norm = max(-1.0, min(1.0, elevation_deg / 45.0))
    elev_boost = 1.0 + 0.18 * max(0.0, elev_norm) * np.exp(-0.5 * ((freqs - 7800.0) / 2400.0) ** 2)
    elev_notch = 1.0 - 0.10 * max(0.0, elev_norm) * np.exp(-0.5 * ((freqs - 4600.0) / 700.0) ** 2)

    rear_amt = max(0.0, -front_back)
    rear_lpf = 1.0 / np.sqrt(1.0 + (freqs / (16500.0 - 5000.0 * rear_amt)) ** 2)
    rear_notch = 1.0 - 0.16 * rear_amt * np.exp(-0.5 * ((freqs - 7200.0) / 1400.0) ** 2)

    common_curve = air_lpf * elev_boost * elev_notch * rear_lpf * rear_notch * dist_gain

    shadow_fc = 19500.0 * ((5200.0 / 19500.0) ** (abs_lat ** 0.85))
    far_shadow = 1.0 / np.sqrt(1.0 + (freqs / shadow_fc) ** 2)
    near_lift = 1.0 + 0.16 * abs_lat * np.exp(-0.5 * ((freqs - 2800.0) / 1400.0) ** 2)

    near_gain = 0.78 + 0.30 * abs_lat
    far_gain = 0.78 * (1.0 - 0.62 * (abs_lat ** 0.9))

    theta_lat = math.asin(max(-1.0, min(1.0, abs_lat)))
    itd_sec = 0.00062 * (math.sin(theta_lat) + theta_lat) / (1.0 + 0.5 * math.pi)
    itd_samples = itd_sec * SAMPLE_RATE

    near_sig = np.fft.irfft(spec * common_curve * near_lift, n=n) * near_gain
    far_sig_undelayed = np.fft.irfft(spec * common_curve * far_shadow, n=n) * far_gain
    far_sig = _fractional_delay(far_sig_undelayed, itd_samples, circular=circular)

    if lateral >= 0.0:
        sig_l, sig_r = far_sig, near_sig
    else:
        sig_l, sig_r = near_sig, far_sig

    if early_reflections > 0.0:
        refl_base = np.fft.irfft(spec * common_curve * (1.0 / np.sqrt(1.0 + (freqs / 3800.0) ** 2)), n=n)
        d1 = _fractional_delay(refl_base, 0.0135 * SAMPLE_RATE, circular=circular) * (early_reflections * 0.62)
        d2 = _fractional_delay(refl_base, 0.0265 * SAMPLE_RATE, circular=circular) * (early_reflections * 0.44)
        if lateral >= 0.0:
            sig_l = sig_l + d1 * 1.15 + d2 * 0.85
            sig_r = sig_r + d1 * 0.65 + d2 * 1.05
        else:
            sig_l = sig_l + d1 * 0.65 + d2 * 1.05
            sig_r = sig_r + d1 * 1.15 + d2 * 0.85

    return sig_l, sig_r


def spatialize_orchestral_section(
    stereo_stem: np.ndarray,
    center_az_deg: float,
    spread_deg: float = 28.0,
    elevation_deg: float = 0.0,
    distance_m: float = 1.8,
    early_reflections: float = 0.12,
) -> tuple[np.ndarray, np.ndarray]:
    """
    Place a stereo studio-recorded orchestral section onto the 3D binaural concert stage
    while preserving its natural stereo width (L placed at center_az - spread/2,
    R placed at center_az + spread/2).
    """
    ll, lr = binaural_spatialize(
        stereo_stem[0],
        azimuth_deg=center_az_deg - 0.5 * spread_deg,
        elevation_deg=elevation_deg,
        distance_m=distance_m,
        early_reflections=early_reflections,
        circular=True,
    )
    rl, rr = binaural_spatialize(
        stereo_stem[1],
        azimuth_deg=center_az_deg + 0.5 * spread_deg,
        elevation_deg=elevation_deg,
        distance_m=distance_m,
        early_reflections=early_reflections,
        circular=True,
    )
    return 0.55 * (ll + rl), 0.55 * (lr + rr)


def binaural_orbit_bus(
    mono_bus: np.ndarray,
    azimuth_rad_t: np.ndarray,
    elevation_deg: float = 14.0,
    distance_m: float = 1.25,
    early_reflections: float = 0.14,
) -> tuple[np.ndarray, np.ndarray]:
    """Continuous 360-degree binaural HRTF orbit applied to a 48s circular mono bus."""
    n = len(mono_bus)
    freqs = np.fft.rfftfreq(n, d=1.0 / SAMPLE_RATE)
    spec = np.fft.rfft(mono_bus)

    el_norm = max(0.0, min(1.0, elevation_deg / 45.0))
    el_air = 1.0 + 0.22 * el_norm * np.exp(-0.5 * ((freqs - 7800.0) / 2200.0) ** 2)
    near_curve = el_air * (1.0 + 0.15 * np.exp(-0.5 * ((freqs - 2800.0) / 1400.0) ** 2))
    far_curve = 1.0 / np.sqrt(1.0 + (freqs / 1950.0) ** 2)
    rear_curve = (
        (1.0 / np.sqrt(1.0 + (freqs / 4800.0) ** 2))
        * (1.0 - 0.28 * np.exp(-0.5 * ((freqs - 7200.0) / 1400.0) ** 2))
    )
    refl_curve = 1.0 / np.sqrt(1.0 + (freqs / 3400.0) ** 2)

    sig_near = np.fft.irfft(spec * near_curve, n=n)
    sig_far = np.fft.irfft(spec * far_curve, n=n)
    sig_rear = np.fft.irfft(spec * rear_curve, n=n)
    sig_refl = np.fft.irfft(spec * refl_curve, n=n)

    el_rad = math.radians(elevation_deg)
    lateral = np.sin(azimuth_rad_t) * math.cos(el_rad)
    front_back = np.cos(azimuth_rad_t) * math.cos(el_rad)
    rear_amt = np.clip(-front_back, 0.0, 1.0)

    base_near = (1.0 - 0.50 * rear_amt) * sig_near + (0.50 * rear_amt) * sig_rear
    base_far = (1.0 - 0.42 * rear_amt) * sig_far + (0.42 * rear_amt) * sig_rear

    abs_lat = np.abs(lateral)
    theta_lat = np.arcsin(np.clip(abs_lat, 0.0, 1.0))
    itd_samples = (0.00062 * SAMPLE_RATE) * (np.sin(theta_lat) + theta_lat) / (1.0 + 0.5 * math.pi)

    delay_l = np.where(lateral > 0.0, itd_samples, 0.0)
    delay_r = np.where(lateral < 0.0, itd_samples, 0.0)
    t_idx = np.arange(n, dtype=np.float64)

    def sample_delayed(sig: np.ndarray, d: np.ndarray) -> np.ndarray:
        pos = t_idx - d
        i0 = np.floor(pos).astype(np.int64) % n
        i1 = (i0 + 1) % n
        frac = pos - np.floor(pos)
        return (1.0 - frac) * sig[i0] + frac * sig[i1]

    shadow_l = np.clip(lateral, 0.0, 1.0) ** 0.85
    shadow_r = np.clip(-lateral, 0.0, 1.0) ** 0.85

    ear_l = sample_delayed((1.0 - shadow_l) * base_near + shadow_l * base_far, delay_l)
    ear_r = sample_delayed((1.0 - shadow_r) * base_near + shadow_r * base_far, delay_r)

    pos_lat = np.clip(lateral, 0.0, 1.0)
    neg_lat = np.clip(-lateral, 0.0, 1.0)
    gain_l = np.where(lateral <= 0.0, 0.78 + 0.32 * neg_lat, 0.78 * (1.0 - 0.62 * (pos_lat ** 0.9)))
    gain_r = np.where(lateral >= 0.0, 0.78 + 0.32 * pos_lat, 0.78 * (1.0 - 0.62 * (neg_lat ** 0.9)))

    dist_gain = 1.0 / (1.0 + 0.28 * max(0.0, distance_m - 1.0))
    out_l = ear_l * gain_l * dist_gain
    out_r = ear_r * gain_r * dist_gain

    if early_reflections > 0.0:
        d1_n = int(round(0.013 * SAMPLE_RATE))
        d2_n = int(round(0.025 * SAMPLE_RATE))
        r1 = np.roll(sig_refl, d1_n) * (early_reflections * 0.58 * dist_gain)
        r2 = np.roll(sig_refl, d2_n) * (early_reflections * 0.40 * dist_gain)
        opp_l = 0.75 + 0.42 * pos_lat + 0.22 * rear_amt
        opp_r = 0.75 + 0.42 * neg_lat + 0.22 * rear_amt
        out_l += r1 * opp_l + r2 * (0.85 + 0.22 * rear_amt)
        out_r += r1 * opp_r + r2 * (0.85 + 0.22 * rear_amt)

    return out_l, out_r


def synth_sleigh_bell(vel: float = 0.55, rng: np.random.Generator | None = None) -> np.ndarray:
    """Delicate, sparkling silver orchestral sleigh-bell shimmer."""
    if rng is None:
        rng = np.random.default_rng(42)
    dur = 0.46
    n = int(dur * SAMPLE_RATE)
    t = np.arange(n, dtype=np.float64) / SAMPLE_RATE

    sig = np.zeros(n, dtype=np.float64)
    base_freqs = [3340.0, 4290.0, 5480.0, 6720.0, 8140.0, 9680.0, 11400.0]
    for f0 in base_freqs:
        f = f0 * rng.uniform(0.97, 1.03)
        decay = rng.uniform(10.0, 17.0)
        amp = rng.uniform(0.55, 1.0) / len(base_freqs)
        shake = 1.0 + 0.36 * np.sin(2.0 * math.pi * 22.0 * t) * np.exp(-7.0 * t)
        sig += amp * np.sin(2.0 * math.pi * f * t + rng.uniform(0, 6.28)) * np.exp(-decay * t) * shake

    attack = np.minimum(t / 0.005, 1.0)
    out = sig * attack * vel * 0.105
    fade = int(0.03 * SAMPLE_RATE)
    out[-fade:] *= np.linspace(1.0, 0.0, fade)
    return out


def synth_cathedral_chime(freq: float, dur: float, vel: float = 0.75) -> np.ndarray:
    """Bronze carillon bell resonance layered with DLS Tubular Bells for Munich cathedral warmth."""
    total_dur = max(dur + 2.8, 3.4)
    n = int(total_dur * SAMPLE_RATE)
    t = np.arange(n, dtype=np.float64) / SAMPLE_RATE
    attack = np.minimum(t / 0.008, 1.0)
    base_decay = 0.82 + (freq / 1400.0) * 0.50

    sig = (
        0.40 * np.sin(2.0 * math.pi * (0.5 * freq) * t) * np.exp(-(base_decay * 0.62) * t)
        + 1.00 * np.sin(2.0 * math.pi * freq * t) * np.exp(-base_decay * t)
        + 0.24 * np.sin(2.0 * math.pi * (1.498 * freq) * t + 0.4) * np.exp(-(base_decay * 1.45) * t)
        + 0.45 * np.sin(2.0 * math.pi * (2.002 * freq) * t + 0.1) * np.exp(-(base_decay * 1.85) * t)
        + 0.18 * np.sin(2.0 * math.pi * (2.756 * freq) * t + 0.7) * np.exp(-(base_decay * 3.1) * t)
    )
    shimmer = 1.0 + 0.07 * np.sin(2.0 * math.pi * 2.9 * t)
    strike = 0.10 * np.sin(2.0 * math.pi * (3.14 * freq) * t) * np.exp(-36.0 * t)
    out = (sig * shimmer + strike) * attack * vel * 0.19
    fade = min(int(0.12 * SAMPLE_RATE), n)
    out[-fade:] *= np.linspace(1.0, 0.0, fade)
    return out


def make_symphony_hall_ir(ir_sec: float = 2.9) -> tuple[np.ndarray, np.ndarray]:
    """
    Synthesize a silky, lush European Symphony Hall (Herkulessaal / Musikverein)
    stereo impulse response with frequency-dependent damping (warm lows, silky air).
    """
    rng = np.random.default_rng(202701)
    n = int(ir_sec * SAMPLE_RATE)
    t = np.arange(n, dtype=np.float64) / SAMPLE_RATE

    # Two-band decay: warm low/mid tail (2.9s) + silky airy high tail (1.5s)
    noise_l = rng.standard_normal(n)
    noise_r = rng.standard_normal(n)
    low_l = noise_l * np.exp(-2.15 * t)
    low_r = noise_r * np.exp(-2.10 * t)
    hi_l = rng.standard_normal(n) * np.exp(-4.10 * t)
    hi_r = rng.standard_normal(n) * np.exp(-4.00 * t)

    freqs = np.fft.rfftfreq(n, d=1.0 / SAMPLE_RATE)
    xo_low = 1.0 / (1.0 + (freqs / 2600.0) ** 2)
    xo_hi = (1.0 - xo_low) * (1.0 / (1.0 + (freqs / 9500.0) ** 2))
    hpf = (freqs ** 2) / (freqs ** 2 + 85.0 ** 2)

    tail_l = np.fft.irfft((np.fft.rfft(low_l) * xo_low + np.fft.rfft(hi_l) * xo_hi * 0.72) * hpf, n=n)
    tail_r = np.fft.irfft((np.fft.rfft(low_r) * xo_low + np.fft.rfft(hi_r) * xo_hi * 0.72) * hpf, n=n)

    predelay = int(0.026 * SAMPLE_RATE)
    ir_l = np.zeros(n, dtype=np.float64)
    ir_r = np.zeros(n, dtype=np.float64)
    buildup = np.minimum(t[:-predelay] / 0.065, 1.0)
    ir_l[predelay:] = tail_l[:-predelay] * buildup
    ir_r[predelay:] = tail_r[:-predelay] * buildup

    # Shoebox concert-hall early reflections (side walls, ceiling canopy, rear balcony)
    early_taps = [
        (0.019, 0.24, 0.11),
        (0.027, 0.10, 0.25),
        (0.038, 0.20, 0.14),
        (0.051, 0.13, 0.21),
        (0.066, 0.16, 0.15),
        (0.084, 0.12, 0.14),
        (0.108, 0.10, 0.11),
    ]
    for sec, gl, gr in early_taps:
        idx = int(sec * SAMPLE_RATE)
        if idx < n:
            ir_l[idx] += gl
            ir_r[idx] += gr

    # Gently smooth early taps
    smooth = (1.0 / np.sqrt(1.0 + (freqs / 7200.0) ** 2)) * hpf
    ir_l = np.fft.irfft(np.fft.rfft(ir_l) * smooth, n=n)
    ir_r = np.fft.irfft(np.fft.rfft(ir_r) * smooth, n=n)

    energy = math.sqrt(float(np.sum(ir_l ** 2 + ir_r ** 2)) * 0.5)
    ir_l /= max(energy, 1e-9)
    ir_r /= max(energy, 1e-9)
    return ir_l, ir_r


def apply_circular_reverb_stereo(dry: np.ndarray, wet_mix: float = 0.30) -> np.ndarray:
    ir_l, ir_r = make_symphony_hall_ir(2.9)
    ir_l_pad = np.zeros(N_SAMPLES, dtype=np.float64)
    ir_r_pad = np.zeros(N_SAMPLES, dtype=np.float64)
    ir_l_pad[:len(ir_l)] = ir_l
    ir_r_pad[:len(ir_r)] = ir_r

    spec_l = np.fft.rfft(dry[0])
    spec_r = np.fft.rfft(dry[1])
    h_l = np.fft.rfft(ir_l_pad)
    h_r = np.fft.rfft(ir_r_pad)

    # 16% cross-feed blends the concert hall space while preserving wide binaural imaging
    wet_l = np.fft.irfft(spec_l * h_l + 0.16 * spec_r * h_r, n=N_SAMPLES)
    wet_r = np.fft.irfft(spec_r * h_r + 0.16 * spec_l * h_l, n=N_SAMPLES)

    out = np.empty_like(dry)
    out[0] = dry[0] * (1.0 - 0.12 * wet_mix) + wet_l * wet_mix
    out[1] = dry[1] * (1.0 - 0.12 * wet_mix) + wet_r * wet_mix
    return out


def apply_circular_reverb_mono(dry: np.ndarray, wet_mix: float = 0.24) -> np.ndarray:
    ir_l, ir_r = make_symphony_hall_ir(2.5)
    ir_m = 0.5 * (ir_l + ir_r)
    ir_m /= max(math.sqrt(float(np.sum(ir_m ** 2))), 1e-9)
    ir_pad = np.zeros(N_SAMPLES, dtype=np.float64)
    ir_pad[:len(ir_m)] = ir_m

    wet = np.fft.irfft(np.fft.rfft(dry) * np.fft.rfft(ir_pad), n=N_SAMPLES)
    return dry * (1.0 - 0.10 * wet_mix) + wet * wet_mix


def apply_orchestral_master_eq_stereo(stereo: np.ndarray) -> np.ndarray:
    """
    Open, hi-fi studio orchestral mastering EQ (eliminates boxy AM-radio midrange):
      - Clean 28 Hz sub-sonic HPF
      - Rich contrabass & cello foundation (+1.5 dB @ 85 Hz)
      - Transparent boxy-midrange scoop (-2.2 dB @ 420 Hz)
      - Open orchestral string/woodwind presence (+2.4 dB @ 3.2 kHz)
      - Silky concert-hall air sheen (+4.2 dB shelf above 6.8 kHz)
      - Smooth ultrasonic rolloff at 19.0 kHz
    """
    freqs = np.fft.rfftfreq(N_SAMPLES, d=1.0 / SAMPLE_RATE)
    hpf = (freqs ** 2) / (freqs ** 2 + 28.0 ** 2)
    lpf = 1.0 / np.sqrt(1.0 + (freqs / 19000.0) ** 4)
    sub_warmth = 1.0 + 0.19 * np.exp(-0.5 * ((freqs - 85.0) / 55.0) ** 2)
    boxy_dip = 1.0 - 0.22 * np.exp(-0.5 * ((freqs - 420.0) / 170.0) ** 2)
    presence = 1.0 + 0.32 * np.exp(-0.5 * ((freqs - 3200.0) / 1450.0) ** 2)
    air = 1.0 + 0.62 / (1.0 + (6800.0 / np.maximum(freqs, 1.0)) ** 2)
    curve = hpf * lpf * sub_warmth * boxy_dip * presence * air

    out = np.empty_like(stereo)
    out[0] = np.fft.irfft(np.fft.rfft(stereo[0]) * curve, n=N_SAMPLES)
    out[1] = np.fft.irfft(np.fft.rfft(stereo[1]) * curve, n=N_SAMPLES)
    return out


def apply_orchestral_master_eq_mono(mono: np.ndarray) -> np.ndarray:
    freqs = np.fft.rfftfreq(N_SAMPLES, d=1.0 / SAMPLE_RATE)
    hpf = (freqs ** 2) / (freqs ** 2 + 30.0 ** 2)
    lpf = 1.0 / np.sqrt(1.0 + (freqs / 18500.0) ** 4)
    sub_warmth = 1.0 + 0.16 * np.exp(-0.5 * ((freqs - 90.0) / 55.0) ** 2)
    boxy_dip = 1.0 - 0.20 * np.exp(-0.5 * ((freqs - 420.0) / 170.0) ** 2)
    presence = 1.0 + 0.28 * np.exp(-0.5 * ((freqs - 3200.0) / 1450.0) ** 2)
    air = 1.0 + 0.52 / (1.0 + (6800.0 / np.maximum(freqs, 1.0)) ** 2)
    return np.fft.irfft(np.fft.rfft(mono) * (hpf * lpf * sub_warmth * boxy_dip * presence * air), n=N_SAMPLES)


def normalize_peak_dbfs(sig: np.ndarray, peak_dbfs: float = -1.0, soft_sat: float = 1.12) -> np.ndarray:
    """Warm analog-style soft-knee mastering bus normalization."""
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


def build_expression_curve(keyframes: list[tuple[float, int]], step_sec: float = 0.10) -> list[tuple[float, int, int]]:
    """Interpolate (beat, cc11_value) keyframes into smooth MIDI CC11 events."""
    pts = [(b * BEAT_SEC, float(v)) for b, v in keyframes]
    ccs: list[tuple[float, int, int]] = []
    t = 0.0
    while t <= DURATION + 0.001:
        # Linear interpolation across keyframes
        if t <= pts[0][0]:
            val = pts[0][1]
        elif t >= pts[-1][0]:
            val = pts[-1][1]
        else:
            val = pts[-1][1]
            for i in range(len(pts) - 1):
                t0, v0 = pts[i]
                t1, v1 = pts[i + 1]
                if t0 <= t <= t1:
                    alpha = (t - t0) / max(t1 - t0, 1e-9)
                    val = v0 + (v1 - v0) * (0.5 - 0.5 * math.cos(math.pi * alpha))
                    break
        ccs.append((t, 11, int(round(max(20, min(127, val))))))
        t += step_sec
    return ccs


def build_orchestral_score():
    """
    Full symphonic orchestral score in F Major (3/4, 90 BPM, 24 bars = 48.000s):
      Bars  0..11 (beats  0..36): Stille Nacht (Silent Night)
      Bars 12..23 (beats 36..72): O Tannenbaum
    """
    rng = np.random.default_rng(12252027)

    # Core melody (beat_start, beat_dur, note, vel_0_1)
    melody = [
        # --- Stille Nacht (Bars 0..11, beats 0..36) ---
        (0.0, 1.5, "C5", 0.78), (1.5, 0.5, "D5", 0.70), (2.0, 1.0, "C5", 0.74),
        (3.0, 3.0, "A4", 0.76),
        (6.0, 1.5, "C5", 0.82), (7.5, 0.5, "D5", 0.74), (8.0, 1.0, "C5", 0.78),
        (9.0, 3.0, "A4", 0.80),
        (12.0, 2.0, "G5", 0.90), (14.0, 1.0, "G5", 0.82),
        (15.0, 3.0, "E5", 0.86),
        (18.0, 2.0, "F5", 0.90), (20.0, 1.0, "F5", 0.82),
        (21.0, 3.0, "C5", 0.84),
        (24.0, 2.0, "D5", 0.90), (26.0, 1.0, "D5", 0.84),
        (27.0, 1.5, "F5", 0.94), (28.5, 0.5, "E5", 0.82), (29.0, 1.0, "D5", 0.86),
        (30.0, 1.5, "C5", 0.86), (31.5, 0.5, "A4", 0.78), (32.0, 1.0, "G4", 0.80),
        (33.0, 2.0, "F4", 0.80), (35.0, 1.0, "C5", 0.78),

        # --- O Tannenbaum (Bars 12..23, beats 36..72) ---
        (36.0, 0.75, "F5", 0.88), (36.75, 0.25, "F5", 0.74), (37.0, 1.0, "F5", 0.86), (38.0, 1.0, "G5", 0.84),
        (39.0, 0.75, "A5", 0.92), (39.75, 0.25, "A5", 0.76), (40.0, 1.5, "A5", 0.88), (41.5, 0.5, "A5", 0.78),
        (42.0, 0.5, "G5", 0.82), (42.5, 0.5, "A5", 0.84), (43.0, 1.0, "Bb5", 0.90), (44.0, 1.0, "E5", 0.84),
        (45.0, 1.0, "G5", 0.86), (46.0, 1.5, "F5", 0.88), (47.5, 0.5, "C6", 0.84),
        (48.0, 0.5, "C6", 0.90), (48.5, 0.5, "A5", 0.82), (49.0, 1.5, "D6", 0.95), (50.5, 0.5, "C6", 0.84),
        (51.0, 0.5, "C6", 0.86), (51.5, 0.5, "Bb5", 0.82), (52.0, 1.5, "Bb5", 0.88), (53.5, 0.5, "Bb5", 0.78),
        (54.0, 0.5, "Bb5", 0.86), (54.5, 0.5, "G5", 0.80), (55.0, 1.5, "C6", 0.92), (56.5, 0.5, "Bb5", 0.82),
        (57.0, 0.5, "Bb5", 0.84), (57.5, 0.5, "A5", 0.82), (58.0, 1.0, "A5", 0.86), (59.0, 1.0, "C5", 0.80),
        (60.0, 0.75, "F5", 0.92), (60.75, 0.25, "F5", 0.78), (61.0, 1.0, "F5", 0.90), (62.0, 1.0, "G5", 0.88),
        (63.0, 0.75, "A5", 0.96), (63.75, 0.25, "A5", 0.80), (64.0, 1.5, "A5", 0.92), (65.5, 0.5, "A5", 0.82),
        (66.0, 0.5, "G5", 0.86), (66.5, 0.5, "A5", 0.88), (67.0, 1.0, "Bb5", 0.94), (68.0, 1.0, "E5", 0.86),
        (69.0, 1.0, "G5", 0.84), (70.0, 2.0, "F5", 0.84),
    ]

    # Harmonic progression per bar (pad_chords for low/mid strings, harp_arp for concert harp)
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

    # 1. VIOLINS I & II (Soaring legato lead + warm harmonic thirds underneath)
    violin_notes: list[tuple[float, float, str, int]] = []
    for beat_start, beat_dur, n_name, vel in melody:
        t0 = beat_start * BEAT_SEC
        # Slight legato overlap (+0.05s) so Logic Strings crossfade smoothly
        dur = beat_dur * BEAT_SEC + 0.05
        # Soft mp entry in bars 0-3, fuller expressive arco from bar 4 onward
        dyn = 0.72 if beat_start < 12.0 else (0.95 if beat_start < 36.0 else 0.98)
        v_midi = int(round(vel * dyn * 104))
        violin_notes.append((t0, dur, n_name, v_midi))

    # Add warm Violins II harmonic divisi on key emotional bars
    divisi_harmonies = [
        (12.0, 3.0, "E5", 66), (15.0, 3.0, "C5", 64),
        (18.0, 3.0, "C5", 68), (21.0, 3.0, "A4", 64),
        (24.0, 3.0, "Bb4", 72), (27.0, 3.0, "D5", 74),
        (30.0, 3.0, "Bb4", 68), (33.0, 3.0, "A4", 64),
        (36.0, 3.0, "C5", 66), (39.0, 3.0, "F5", 70),
        (42.0, 3.0, "E5", 68), (45.0, 3.0, "C5", 66),
        (48.0, 3.0, "A5", 74), (51.0, 3.0, "G5", 70),
        (54.0, 3.0, "G5", 72), (57.0, 3.0, "F5", 68),
        (60.0, 3.0, "C5", 72), (63.0, 3.0, "F5", 76),
        (66.0, 3.0, "E5", 74), (69.0, 3.0, "C5", 68),
    ]
    for b0, bd, n_name, v in divisi_harmonies:
        violin_notes.append((b0 * BEAT_SEC, bd * BEAT_SEC + 0.08, n_name, v))

    violin_ccs = build_expression_curve([
        (0.0, 74), (6.0, 82), (12.0, 96), (18.0, 102), (24.0, 108),
        (28.5, 114), (33.0, 84), (36.0, 96), (42.0, 104), (48.0, 112),
        (54.0, 108), (60.0, 112), (66.0, 116), (70.0, 90), (72.0, 74),
    ])

    # 2. LOW & MID STRINGS (Violas, Cellos, Contrabasses — rich 4-part foundation)
    low_string_notes: list[tuple[float, float, str, int]] = []
    for bar_idx, (pad_notes, _) in enumerate(chords):
        t0 = bar_idx * BAR_SEC
        dur = BAR_SEC + 0.08
        for v_idx, n_name in enumerate(pad_notes):
            base_v = 86 if v_idx == 0 else (76 if v_idx == 1 else 68)
            if bar_idx in (8, 9, 16, 20, 21, 22):
                base_v += 10
            low_string_notes.append((t0 + rng.uniform(0.0, 0.008), dur, n_name, base_v))

    low_string_ccs = build_expression_curve([
        (0.0, 82), (6.0, 88), (12.0, 96), (24.0, 108), (30.0, 100),
        (33.0, 86), (36.0, 96), (48.0, 106), (60.0, 110), (68.0, 106),
        (71.0, 84), (72.0, 82),
    ])

    # 3. SOLO CONCERT FLUTE (Airy lyrical descant & winter sparkle)
    flute_notes: list[tuple[float, float, str, int]] = [
        # Stille Nacht: delicate opening duet & soaring descant
        (0.0, 1.5, "C5", 74), (1.5, 0.5, "D5", 68), (2.0, 1.0, "C5", 70), (3.0, 2.8, "A4", 72),
        (12.0, 2.0, "G5", 82), (14.0, 1.0, "G5", 76), (15.0, 2.8, "E5", 80),
        (18.0, 2.0, "F5", 84), (20.0, 1.0, "F5", 78), (21.0, 2.8, "C5", 76),
        (27.0, 1.5, "F5", 88), (28.5, 0.5, "E5", 80), (29.0, 1.0, "D5", 82),
        (30.0, 1.5, "C5", 80), (31.5, 0.5, "A4", 74), (32.0, 1.0, "G4", 74), (33.0, 2.6, "F4", 72),
        # O Tannenbaum: bright festive woodwind lead & high harmony
        (36.0, 0.75, "F5", 84), (36.75, 0.25, "F5", 72), (37.0, 1.0, "F5", 82), (38.0, 1.0, "G5", 82),
        (39.0, 0.75, "A5", 88), (39.75, 0.25, "A5", 74), (40.0, 1.5, "A5", 84), (41.5, 0.5, "A5", 76),
        (48.0, 0.5, "C6", 88), (48.5, 0.5, "A5", 80), (49.0, 1.5, "D6", 92), (50.5, 0.5, "C6", 82),
        (51.0, 0.5, "C6", 84), (51.5, 0.5, "Bb5", 80), (52.0, 1.5, "Bb5", 84),
        (54.0, 0.5, "Bb5", 84), (54.5, 0.5, "G5", 78), (55.0, 1.5, "C6", 90), (56.5, 0.5, "Bb5", 80),
        (60.0, 0.75, "F5", 88), (60.75, 0.25, "F5", 76), (61.0, 1.0, "F5", 86), (62.0, 1.0, "G5", 84),
        (63.0, 0.75, "A5", 92), (63.75, 0.25, "A5", 78), (64.0, 1.5, "A5", 88),
        (66.0, 0.5, "G5", 84), (66.5, 0.5, "A5", 86), (67.0, 1.0, "Bb5", 90), (68.0, 1.0, "E5", 82),
        (69.0, 1.0, "G5", 80), (70.0, 2.0, "F5", 78),
    ]
    flute_notes_sec = [(b * BEAT_SEC, d * BEAT_SEC + 0.03, n, v) for b, d, n, v in flute_notes]
    flute_ccs = build_expression_curve([
        (0.0, 78), (12.0, 92), (27.0, 102), (33.0, 78),
        (36.0, 96), (48.0, 108), (60.0, 108), (70.0, 82), (72.0, 78),
    ])

    # 4. SOLO OBOE (Pastoral Bavarian warmth on phrase 2 of Stille Nacht & O Tannenbaum counter-lines)
    oboe_notes = [
        (6.0, 1.5, "C5", 76), (7.5, 0.5, "D5", 70), (8.0, 1.0, "C5", 74), (9.0, 2.8, "A4", 74),
        (15.0, 1.5, "C5", 70), (16.5, 1.5, "Bb4", 68), (18.0, 2.8, "A4", 72),
        (24.0, 2.0, "D5", 82), (26.0, 1.0, "D5", 78), (27.0, 2.8, "Bb4", 78),
        (42.0, 0.5, "G5", 78), (42.5, 0.5, "A5", 80), (43.0, 1.0, "Bb5", 84), (44.0, 1.0, "E5", 78),
        (45.0, 1.0, "G5", 78), (46.0, 1.8, "F5", 80),
        (57.0, 0.5, "Bb5", 78), (57.5, 0.5, "A5", 76), (58.0, 1.8, "A5", 80),
        (66.0, 1.0, "G4", 78), (67.0, 1.0, "Bb4", 82), (68.0, 1.0, "C5", 80), (69.0, 1.0, "E5", 76), (70.0, 2.0, "F5", 74),
    ]
    oboe_notes_sec = [(b * BEAT_SEC, d * BEAT_SEC + 0.03, n, v) for b, d, n, v in oboe_notes]
    oboe_ccs = build_expression_curve([
        (0.0, 78), (6.0, 86), (24.0, 96), (42.0, 94), (66.0, 98), (72.0, 78),
    ])

    # 5. CLARINET CHOIR (Velvety inner harmonies & gentle waltz flow)
    clarinet_notes = [
        (0.0, 3.0, "A4", 64), (3.0, 3.0, "F4", 62),
        (6.0, 3.0, "A4", 66), (9.0, 3.0, "F4", 64),
        (12.0, 3.0, "Bb4", 72), (15.0, 3.0, "G4", 70),
        (18.0, 3.0, "A4", 72), (21.0, 3.0, "F4", 68),
        (24.0, 3.0, "F4", 74), (27.0, 3.0, "Bb4", 76),
        (30.0, 3.0, "G4", 72), (33.0, 3.0, "A4", 66),
        # O Tannenbaum warm woodwind waltz pulse
        (36.0, 1.5, "A4", 70), (37.5, 1.5, "C5", 68),
        (39.0, 1.5, "A4", 72), (40.5, 1.5, "F4", 68),
        (42.0, 1.5, "G4", 72), (43.5, 1.5, "Bb4", 74),
        (45.0, 2.8, "A4", 72),
        (48.0, 1.5, "F5", 76), (49.5, 1.5, "D5", 74),
        (51.0, 1.5, "D5", 74), (52.5, 1.5, "Bb4", 70),
        (54.0, 1.5, "E5", 76), (55.5, 1.5, "C5", 72),
        (57.0, 2.8, "C5", 72),
        (60.0, 1.5, "A4", 74), (61.5, 1.5, "C5", 74),
        (63.0, 1.5, "A4", 76), (64.5, 1.5, "F4", 72),
        (66.0, 1.5, "G4", 76), (67.5, 1.5, "Bb4", 78),
        (69.0, 1.0, "Bb4", 72), (70.0, 2.0, "A4", 68),
    ]
    clarinet_notes_sec = [(b * BEAT_SEC, d * BEAT_SEC + 0.04, n, v) for b, d, n, v in clarinet_notes]

    # 6. NOBLE FRENCH HORNS (Warm Alpine golden Christmas brass swells & counter-melody)
    horn_notes = [
        # Stille Nacht: warm glowing sustained fifths & counter-line
        (0.0, 6.0, "F3", 64), (0.0, 6.0, "C4", 60),
        (6.0, 6.0, "F3", 68), (6.0, 6.0, "C4", 64),
        (12.0, 3.0, "G3", 78), (12.0, 3.0, "C4", 74),
        (15.0, 3.0, "E3", 76), (15.0, 3.0, "Bb3", 72),
        (18.0, 3.0, "F3", 80), (18.0, 3.0, "A3", 76),
        (21.0, 3.0, "F3", 74), (21.0, 3.0, "C4", 72),
        (24.0, 3.0, "Bb3", 86), (24.0, 3.0, "F4", 82),
        (27.0, 3.0, "D4", 88), (27.0, 3.0, "Bb3", 82),
        (30.0, 3.0, "C4", 82), (30.0, 3.0, "G3", 76),
        (33.0, 3.0, "F3", 72), (33.0, 3.0, "A3", 68),
        # O Tannenbaum: majestic golden Bavarian horn choir
        (36.0, 3.0, "F3", 82), (36.0, 3.0, "C4", 78),
        (39.0, 3.0, "D3", 80), (39.0, 3.0, "A3", 78),
        (42.0, 1.5, "G3", 80), (43.5, 1.5, "C4", 82),
        (45.0, 3.0, "F3", 84), (45.0, 3.0, "C4", 80),
        (48.0, 3.0, "F3", 86), (48.0, 3.0, "A3", 82),
        (51.0, 3.0, "G3", 84), (51.0, 3.0, "Bb3", 80),
        (54.0, 3.0, "C4", 86), (54.0, 3.0, "G3", 82),
        (57.0, 3.0, "F3", 82), (57.0, 3.0, "C4", 78),
        (60.0, 3.0, "F3", 90), (60.0, 3.0, "C4", 88),
        (63.0, 3.0, "D3", 88), (63.0, 3.0, "A3", 86),
        (66.0, 1.5, "G3", 88), (67.5, 1.5, "C4", 90),
        (69.0, 1.0, "C4", 82), (70.0, 2.0, "F3", 78), (70.0, 2.0, "C4", 72),
    ]
    horn_notes_sec = [(b * BEAT_SEC, d * BEAT_SEC + 0.06, n, v) for b, d, n, v in horn_notes]
    horn_ccs = build_expression_curve([
        (0.0, 72), (12.0, 88), (24.0, 108), (33.0, 76),
        (36.0, 92), (48.0, 102), (60.0, 114), (67.5, 116), (70.5, 82), (72.0, 72),
    ])

    # 7. CONCERT HARP (Cascading waltz arpeggios + shimmering glissandi with CC64 sustain pedal)
    harp_notes_sec: list[tuple[float, float, str, int]] = []
    harp_ccs: list[tuple[float, int, int]] = []
    for bar_idx, (_, arp_notes) in enumerate(chords):
        bar_t = bar_idx * BAR_SEC
        # Release and re-depress sustain pedal cleanly on each barline
        if bar_idx > 0:
            harp_ccs.append((max(0.0, bar_t - 0.025), 64, 0))
        harp_ccs.append((bar_t + 0.010, 64, 127))
        for step, n_name in enumerate(arp_notes):
            beat_time = bar_idx * BAR_BEATS + step * 0.5
            t_sec = beat_time * BEAT_SEC + rng.uniform(-0.005, 0.005)
            vel = 94 if step == 0 else (80 if step in (2, 4) else 68)
            harp_notes_sec.append((max(0.0, t_sec), 1.15, n_name, vel))

    # Glistening F-major harp glissandi leading into O Tannenbaum (bar 11->12) and Grand Reprise (bar 19->20)
    gliss_scale = ["F4", "G4", "A4", "Bb4", "C5", "D5", "E5", "F5", "G5", "A5", "C6"]
    for target_bar in (12, 20):
        base_t = target_bar * BAR_SEC - 0.55
        for k, gn in enumerate(gliss_scale):
            harp_notes_sec.append((base_t + k * 0.046, 1.3, gn, 64 + k * 3))

    # 8. CRYSTALLINE CELESTA (Snow-globe fairy-tale sparkle orbiting 360 deg!)
    celesta_notes_sec: list[tuple[float, float, str, int]] = []
    for beat_start, beat_dur, n_name, vel in melody:
        t0 = beat_start * BEAT_SEC
        dur = beat_dur * BEAT_SEC + 0.12
        # Play in crystalline upper octave where appropriate
        celesta_notes_sec.append((t0, dur, n_name, int(round(vel * 102))))
        if beat_start % 6.0 == 0.0 and beat_dur >= 0.75:
            # Octave-up snow-globe starlight ping
            midi_hi = min(108, note_to_midi(n_name) + 12)
            # Convert midi back to note string
            pc = ["C", "C#", "D", "Eb", "E", "F", "F#", "G", "Ab", "A", "Bb", "B"][midi_hi % 12]
            oct_hi = (midi_hi // 12) - 1
            celesta_notes_sec.append((t0 + 0.015, dur * 0.8, f"{pc}{oct_hi}", int(round(vel * 70))))

    # 9. ORCHESTRAL GLOCKENSPIEL (Festive sparkling highlights in O Tannenbaum & Stille Nacht peaks)
    glock_notes_sec: list[tuple[float, float, str, int]] = []
    for beat_start, beat_dur, n_name, vel in melody:
        if beat_start >= 36.0 or beat_start in (12.0, 18.0, 24.0, 27.0):
            if beat_dur >= 0.75:
                glock_notes_sec.append((beat_start * BEAT_SEC, beat_dur * BEAT_SEC + 0.25, n_name, int(round(vel * 84))))

    # 10. ETHEREAL CLASSICAL CHOIR (Gossamer cathedral loft halo on emotional climaxes)
    choir_chords = [
        # Stille Nacht phrase 2 & climax (bars 4..10)
        (12.0, 6.0, ["C4", "E4", "G4"], 62),
        (18.0, 6.0, ["C4", "F4", "A4"], 66),
        (24.0, 6.0, ["D4", "F4", "Bb4"], 74),
        (30.0, 3.0, ["C4", "E4", "G4"], 64),
        (33.0, 3.0, ["C4", "F4", "A4"], 58),
        # O Tannenbaum grand reprise (bars 16..23)
        (48.0, 3.0, ["C4", "F4", "A4"], 68),
        (51.0, 3.0, ["D4", "G4", "Bb4"], 68),
        (54.0, 3.0, ["E4", "G4", "C5"], 70),
        (57.0, 3.0, ["C4", "F4", "A4"], 66),
        (60.0, 3.0, ["C4", "F4", "A4"], 76),
        (63.0, 3.0, ["D4", "F4", "A4"], 76),
        (66.0, 3.0, ["D4", "G4", "Bb4"], 78),
        (69.0, 3.0, ["C4", "F4", "A4"], 66),
    ]
    choir_notes_sec: list[tuple[float, float, str, int]] = []
    for b0, bd, notes_list, v in choir_chords:
        for n_name in notes_list:
            choir_notes_sec.append((b0 * BEAT_SEC, bd * BEAT_SEC + 0.12, n_name, v))
    choir_ccs = build_expression_curve([
        (0.0, 50), (12.0, 84), (24.0, 102), (33.0, 64),
        (48.0, 88), (60.0, 106), (68.0, 100), (71.5, 58), (72.0, 50),
    ])

    # 11. TIMPANI (Warm, soft orchestral bass-drum/kettle-drum punctuation on grand cadences)
    timpani_notes = [
        (0.0, 2.0, "F2", 62),
        (12.0, 2.0, "C2", 72),
        (18.0, 2.0, "F2", 74),
        (24.0, 2.0, "Bb2", 82),
        (30.0, 2.0, "C2", 78),
        (33.0, 2.5, "F2", 76),
        (36.0, 1.5, "F2", 80),
        (42.0, 1.5, "C2", 74),
        (45.0, 2.0, "F2", 80),
        (54.0, 1.5, "C2", 78),
        (57.0, 1.5, "F2", 76),
        (60.0, 2.0, "F2", 86),
        (66.0, 1.5, "C2", 82),
        (69.0, 1.0, "C2", 76),
        (70.0, 2.0, "F2", 88),
    ]
    timpani_notes_sec = [(b * BEAT_SEC, d * BEAT_SEC, n, v) for b, d, n, v in timpani_notes]

    # 12. MUNICH CATHEDRAL CHIMES / TUBULAR BELLS (Harmonic pillars echoing across Marienplatz)
    chimes_raw = [
        (0.0, 3.0, "F4", 0.72), (3.0, 2.5, "C5", 0.62), (4.5, 1.5, "F5", 0.52),
        (6.0, 3.0, "F4", 0.68), (9.0, 2.5, "A4", 0.60), (10.5, 1.5, "C5", 0.52),
        (12.0, 3.0, "C4", 0.76), (15.0, 2.0, "G4", 0.66), (16.5, 1.5, "C5", 0.56),
        (18.0, 3.0, "F4", 0.76), (21.0, 2.0, "A4", 0.64), (22.5, 1.5, "F5", 0.54),
        (24.0, 3.0, "Bb4", 0.76), (27.0, 2.0, "F5", 0.66), (28.5, 1.5, "D5", 0.56),
        (30.0, 3.0, "C4", 0.78), (33.0, 3.0, "F4", 0.80),

        (36.0, 2.0, "F4", 0.78), (38.0, 1.0, "C5", 0.66),
        (39.0, 2.0, "D4", 0.74), (41.0, 1.0, "A4", 0.62),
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
    tubular_notes_sec = [(b * BEAT_SEC, d * BEAT_SEC + 0.5, n, int(round(v * 98))) for b, d, n, v in chimes_raw]

    return {
        "violins": (violin_notes, violin_ccs),
        "low_strings": (low_string_notes, low_string_ccs),
        "flute": (flute_notes_sec, flute_ccs),
        "oboe": (oboe_notes_sec, oboe_ccs),
        "clarinet": (clarinet_notes_sec, None),
        "horns": (horn_notes_sec, horn_ccs),
        "harp": (harp_notes_sec, harp_ccs),
        "celesta": (celesta_notes_sec, None),
        "glockenspiel": (glock_notes_sec, None),
        "choir": (choir_notes_sec, choir_ccs),
        "timpani": (timpani_notes_sec, None),
        "tubular_bells": (tubular_notes_sec, None),
        "chimes_raw": chimes_raw,
    }


def load_tiny_voice(aiff_path: Path, pitch_ratio: float = 1.42) -> np.ndarray:
    """
    Convert a native macOS speech clip into a charming, intelligible 'very small person
    inside a snow globe' voice using formant+pitch upward scaling (smaller vocal tract)
    and gentle glass-dome micro-chamber EQ.
    """
    if not aiff_path.exists():
        return np.zeros(0, dtype=np.float64)
    ffmpeg = shutil.which("ffmpeg") or "/opt/homebrew/bin/ffmpeg"
    inv_tempo = max(0.5, min(2.0, 1.0 / pitch_ratio))
    af = (
        f"aresample={SAMPLE_RATE},"
        f"asetrate={int(round(SAMPLE_RATE * pitch_ratio))},"
        f"aresample={SAMPLE_RATE},"
        f"atempo={inv_tempo:.5f},"
        f"highpass=f=280,"
        f"equalizer=f=2900:t=q:w=1.4:g=3.0,"
        f"lowpass=f=11500"
    )
    with tempfile.TemporaryDirectory(prefix="tiny_voice_") as tmp:
        wav_out = Path(tmp) / "voice.wav"
        subprocess.run(
            [
                ffmpeg, "-y", "-loglevel", "error",
                "-i", str(aiff_path),
                "-af", af,
                "-f", "wav", "-acodec", "pcm_f32le",
                "-ar", str(SAMPLE_RATE), "-ac", "1",
                str(wav_out),
            ],
            check=True,
        )
        raw = wav_out.read_bytes()
        pos = 12
        sig = np.zeros(0, dtype=np.float64)
        while pos + 8 <= len(raw):
            cid = raw[pos:pos + 4]
            csz = struct.unpack_from("<I", raw, pos + 4)[0]
            pos += 8
            if cid == b"data":
                sig = np.frombuffer(raw[pos:pos + csz], dtype="<f4").astype(np.float64)
                break
            pos += csz + (csz & 1)

    if len(sig) == 0:
        return sig

    # Trim leading/trailing silence cleanly
    peak = float(np.max(np.abs(sig)))
    if peak < 1e-6:
        return np.zeros(0, dtype=np.float64)
    nz = np.where(np.abs(sig) > peak * 0.015)[0]
    if len(nz) > 0:
        pad = int(0.025 * SAMPLE_RATE)
        i0 = max(0, int(nz[0]) - pad)
        i1 = min(len(sig), int(nz[-1]) + pad)
        sig = sig[i0:i1].copy()

    # Subtle glass-dome micro-chamber slap (16 ms & 29 ms) so it sounds like they're inside the globe!
    pad_tail = int(0.06 * SAMPLE_RATE)
    out = np.zeros(len(sig) + pad_tail, dtype=np.float64)
    out[:len(sig)] += sig
    d1 = int(0.016 * SAMPLE_RATE)
    d2 = int(0.029 * SAMPLE_RATE)
    out[d1:d1 + len(sig)] += sig * 0.14
    out[d2:d2 + len(sig)] += sig * 0.08

    # Smooth 12 ms fade-in / 24 ms fade-out & normalize to 0.85
    fi = min(int(0.012 * SAMPLE_RATE), len(out) // 4)
    fo = min(int(0.024 * SAMPLE_RATE), len(out) // 3)
    if fi > 1:
        out[:fi] *= np.linspace(0.0, 1.0, fi)
    if fo > 1:
        out[-fo:] *= np.linspace(1.0, 0.0, fo)
    p2 = float(np.max(np.abs(out)))
    if p2 > 1e-6:
        out *= 0.85 / p2
    return out


def render_family_voices_bus(repo_root: Path) -> tuple[np.ndarray, np.ndarray]:
    """
    Build the 48s tiny-person Family Rogers greeting bus (English, German, Finnish):
      - Dad (en_GB, 'Happy Christmas!')
      - Mom (de_DE, 'Frohe Weihnachten!')
      - Daughter (fi_FI, 'Hyvää joulua!')
      - Son (en_US youthful, 'Happy Christmas!')
    Returns (voices_stereo (2, N), voices_mono (N,)).
    """
    voices_dir = repo_root / "audio" / "voices"
    clips = {
        "dad": load_tiny_voice(voices_dir / "en_dad.aiff", pitch_ratio=1.44),
        "mom": load_tiny_voice(voices_dir / "de_mom.aiff", pitch_ratio=1.38),
        "daughter": load_tiny_voice(voices_dir / "fi_daughter.aiff", pitch_ratio=1.44),
        "son": load_tiny_voice(voices_dir / "en_junior.aiff", pitch_ratio=1.28),
    }

    voices_stereo = np.zeros((2, N_SAMPLES), dtype=np.float64)
    voices_mono = np.zeros(N_SAMPLES, dtype=np.float64)

    # 3 heartwarming rounds across the 48s loop (Round 1 starts right after the 4.5s unwrap!)
    schedule = [
        # Round 1: right after unwrap reveal!
        (5.3,  "dad",      -14.0, 0.44),
        (7.1,  "mom",      +14.0, 0.44),
        (9.1,  "daughter", +26.0, 0.44),
        # Round 2: warm mid-piece greeting as O Tannenbaum begins
        (23.2, "mom",      +14.0, 0.42),
        (25.1, "daughter", +26.0, 0.42),
        (26.9, "son",      -24.0, 0.44),
        # Round 3: cozy finale before seamless loop
        (39.4, "daughter", +24.0, 0.42),
        (41.1, "dad",      -14.0, 0.42),
        (42.9, "mom",      +14.0, 0.42),
    ]

    placed = 0
    for start_sec, who, az_deg, gain in schedule:
        clip = clips.get(who)
        if clip is None or len(clip) == 0:
            continue
        start_idx = int(round(start_sec * SAMPLE_RATE))
        vl, vr = binaural_spatialize(
            clip * gain, azimuth_deg=az_deg, elevation_deg=6.0, distance_m=1.12, early_reflections=0.08, circular=False
        )
        add_circular_stereo(voices_stereo, start_idx, vl, vr)
        add_circular_mono(voices_mono, start_idx, clip * gain)
        placed += 1

    print(f"  Mixed {placed} tiny Family Rogers greetings (English / German / Finnish) into snow globe audio.")
    return voices_stereo, voices_mono


def render_all_buses(repo_root: Path) -> tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
    """
    Render all orchestral stems via Apple Logic Pro / CoreAudio offline sampler,
    fold tails circularly for 100% seamless looping, and mix into:
      1. stereo_mix  (2, N_SAMPLES): full 3D binaural symphonic orchestra (-1.0 dBFS)
      2. main_mono   (N_SAMPLES,):   mono orchestral USDZ SpatialAudio stem (-1.0 dBFS)
      3. chimes_mono (N_SAMPLES,):   mono Munich chimes + glockenspiel + sleigh-bell USDZ stem (-1.0 dBFS)
    """
    renderer_bin = ensure_swift_renderer(repo_root)
    score = build_orchestral_score()
    rng = np.random.default_rng(1225)

    stem_jobs = [
        ("violins", "violins", score["violins"][0], score["violins"][1]),
        ("low_strings", "low_strings", score["low_strings"][0], score["low_strings"][1]),
        ("flute", "flute", score["flute"][0], score["flute"][1]),
        ("oboe", "oboe", score["oboe"][0], score["oboe"][1]),
        ("clarinet", "clarinet", score["clarinet"][0], score["clarinet"][1]),
        ("horns", "horns", score["horns"][0], score["horns"][1]),
        ("harp", "harp", score["harp"][0], score["harp"][1]),
        ("celesta", "celesta", score["celesta"][0], score["celesta"][1]),
        ("glockenspiel", "glockenspiel", score["glockenspiel"][0], score["glockenspiel"][1]),
        ("choir", "choir", score["choir"][0], score["choir"][1]),
        ("timpani", "timpani", score["timpani"][0], score["timpani"][1]),
        ("tubular_bells", "tubular_bells", score["tubular_bells"][0], score["tubular_bells"][1]),
    ]

    print(f"Rendering {len(stem_jobs)} studio orchestral stems offline at {SAMPLE_RATE} Hz (32-bit float)...")
    rendered: dict[str, np.ndarray] = {}
    with ThreadPoolExecutor(max_workers=3) as pool:
        futures = {
            name: pool.submit(render_exs_stem, renderer_bin, name, key, notes, ccs)
            for (name, key, notes, ccs) in stem_jobs
        }
        for name, fut in futures.items():
            raw_stem = fut.result()
            rendered[name] = fold_circular_stereo(raw_stem)

    # Normalize each stem gently by its own peak? No — preserve natural dynamics,
    # and apply carefully calibrated orchestral fader levels!
    def stem_mono(name: str) -> np.ndarray:
        s = rendered[name]
        return 0.5 * (s[0] + s[1])

    stereo_mix = np.zeros((2, N_SAMPLES), dtype=np.float64)
    main_mono = np.zeros(N_SAMPLES, dtype=np.float64)
    chimes_mono = np.zeros(N_SAMPLES, dtype=np.float64)

    # --- Concert Hall 3D Binaural Seating Plan ---
    # 1. Violins I & II (front-left concert wing, lush wide stereo)
    v_l, v_r = spatialize_orchestral_section(
        rendered["violins"] * 0.56, center_az_deg=-34.0, spread_deg=36.0, elevation_deg=2.0, distance_m=1.60
    )
    stereo_mix[0] += v_l
    stereo_mix[1] += v_r
    main_mono += stem_mono("violins") * 0.54

    # 2. Low & Mid Strings — Violas, Cellos, Contrabasses (right-center to surround)
    ls_l, ls_r = spatialize_orchestral_section(
        rendered["low_strings"] * 1.15, center_az_deg=+28.0, spread_deg=54.0, elevation_deg=-4.0, distance_m=1.70
    )
    stereo_mix[0] += ls_l
    stereo_mix[1] += ls_r
    main_mono += stem_mono("low_strings") * 1.10

    # 3. Solo Concert Flute (center-left woodwind desk)
    fl_l, fl_r = binaural_spatialize(
        stem_mono("flute") * 0.82, azimuth_deg=-20.0, elevation_deg=10.0, distance_m=1.80, early_reflections=0.14, circular=True
    )
    stereo_mix[0] += fl_l
    stereo_mix[1] += fl_r
    main_mono += stem_mono("flute") * 0.78

    # 4. Solo Oboe (center-right woodwind desk)
    ob_l, ob_r = binaural_spatialize(
        stem_mono("oboe") * 0.72, azimuth_deg=+18.0, elevation_deg=9.0, distance_m=1.85, early_reflections=0.14, circular=True
    )
    stereo_mix[0] += ob_l
    stereo_mix[1] += ob_r
    main_mono += stem_mono("oboe") * 0.68

    # 5. Clarinet Choir (warm center-left woodwinds)
    cl_l, cl_r = binaural_spatialize(
        stem_mono("clarinet") * 0.62, azimuth_deg=-12.0, elevation_deg=7.0, distance_m=1.95, early_reflections=0.12, circular=True
    )
    stereo_mix[0] += cl_l
    stereo_mix[1] += cl_r
    main_mono += stem_mono("clarinet") * 0.58

    # 6. Noble French Horns (elevated rear-left brass terrace)
    hrn_l, hrn_r = spatialize_orchestral_section(
        rendered["horns"] * 0.88, center_az_deg=-30.0, spread_deg=26.0, elevation_deg=16.0, distance_m=2.15
    )
    stereo_mix[0] += hrn_l
    stereo_mix[1] += hrn_r
    main_mono += stem_mono("horns") * 0.84

    # 7. Concert Harp (left orchestral wing, wide sparkling bloom)
    hp_l, hp_r = spatialize_orchestral_section(
        rendered["harp"] * 0.92, center_az_deg=-54.0, spread_deg=34.0, elevation_deg=8.0, distance_m=1.42
    )
    stereo_mix[0] += hp_l
    stereo_mix[1] += hp_r
    main_mono += stem_mono("harp") * 0.88

    # 8. Ethereal Classical Choir (wide elevated cathedral loft behind orchestra)
    ch_l, ch_r = spatialize_orchestral_section(
        rendered["choir"] * 0.42, center_az_deg=0.0, spread_deg=84.0, elevation_deg=26.0, distance_m=2.55
    )
    stereo_mix[0] += ch_l
    stereo_mix[1] += ch_r
    main_mono += stem_mono("choir") * 0.40

    # 9. Timpani (warm centered rear percussion foundation)
    tp_l, tp_r = binaural_spatialize(
        stem_mono("timpani") * 0.52, azimuth_deg=-8.0, elevation_deg=4.0, distance_m=2.35, early_reflections=0.10, circular=True
    )
    stereo_mix[0] += tp_l
    stereo_mix[1] += tp_r
    main_mono += stem_mono("timpani") * 0.50

    # 10. Crystalline Celesta — gentle continuous 360-degree binaural snow-globe orbit (1 full revolution / 48s)
    t_norm = np.arange(N_SAMPLES, dtype=np.float64) / N_SAMPLES
    cel_az_rad = (-0.25 * math.pi) + (2.0 * math.pi * 1.0 * t_norm)
    cel_m = stem_mono("celesta") * 0.72
    cel_l, cel_r = binaural_orbit_bus(
        cel_m, azimuth_rad_t=cel_az_rad, elevation_deg=18.0, distance_m=1.22, early_reflections=0.14
    )
    stereo_mix[0] += cel_l
    stereo_mix[1] += cel_r
    main_mono += cel_m * 0.78

    # 11. Orchestral Glockenspiel (right-elevated sparkling percussion -> also feeds MunichChimes stem!)
    gl_m = stem_mono("glockenspiel") * 0.62
    gl_l, gl_r = binaural_spatialize(
        gl_m, azimuth_deg=+48.0, elevation_deg=24.0, distance_m=1.55, early_reflections=0.16, circular=True
    )
    stereo_mix[0] += gl_l
    stereo_mix[1] += gl_r
    chimes_mono += gl_m * 0.95

    # 12. Munich Cathedral Chimes (DLS Tubular Bells layered with bronze carillon resonance)
    #     Placed elevated back-left (-55 deg, +32 deg) with Marienplatz square echo (+52 deg)
    bronze_bus = np.zeros(N_SAMPLES, dtype=np.float64)
    for beat_start, beat_dur, n_name, vel in score["chimes_raw"]:
        start_idx = int(round(beat_start * BEAT_SEC * SAMPLE_RATE))
        bell = synth_cathedral_chime(midi_to_freq(note_to_midi(n_name)), beat_dur * BEAT_SEC, vel=vel)
        add_circular_mono(bronze_bus, start_idx, bell)

    chime_hybrid = stem_mono("tubular_bells") * 0.62 + bronze_bus * 0.55
    bell_l, bell_r = binaural_spatialize(
        chime_hybrid, azimuth_deg=-55.0, elevation_deg=32.0, distance_m=2.15, early_reflections=0.20, circular=True
    )
    stereo_mix[0] += bell_l
    stereo_mix[1] += bell_r

    # Subtle Marienplatz facade echo (145 ms later, right-elevated +52 deg)
    echo_delay = int(round(0.145 * SAMPLE_RATE))
    echo_src = np.roll(chime_hybrid * 0.22, echo_delay)
    el, er = binaural_spatialize(
        echo_src, azimuth_deg=+52.0, elevation_deg=18.0, distance_m=3.5, early_reflections=0.10, circular=True
    )
    stereo_mix[0] += el
    stereo_mix[1] += er
    chimes_mono += chime_hybrid * 1.05

    # 13. Delicate Silver Orchestral Sleigh Bells (sweeping gently overhead during O Tannenbaum & phrases)
    sleigh_mono = np.zeros(N_SAMPLES, dtype=np.float64)
    for bar_idx in range(NUM_BARS):
        t1 = bar_idx * BAR_SEC
        idx1 = int(round(t1 * SAMPLE_RATE))
        vel1 = 0.55 if bar_idx >= 12 else 0.28
        add_circular_mono(sleigh_mono, idx1, synth_sleigh_bell(vel=vel1, rng=rng))
        if bar_idx >= 12 and bar_idx % 2 == 1:
            idx3 = int(round((t1 + 2.0 * BEAT_SEC) * SAMPLE_RATE))
            add_circular_mono(sleigh_mono, idx3, synth_sleigh_bell(vel=0.32, rng=rng))

    sleigh_az_rad = np.radians(72.0 * np.sin(2.0 * math.pi * 2.0 * t_norm))
    sl_l, sl_r = binaural_orbit_bus(
        sleigh_mono * 0.85, azimuth_rad_t=sleigh_az_rad, elevation_deg=38.0, distance_m=1.35, early_reflections=0.12
    )
    stereo_mix[0] += sl_l
    stereo_mix[1] += sl_r
    chimes_mono += sleigh_mono * 0.65

    # --- 14. Lush Symphony Hall Convolution Reverb + Studio Mastering EQ + Tiny Family Voices ---
    print("Applying Symphony Hall convolution reverb & orchestral mastering chain...")
    stereo_mix = apply_circular_reverb_stereo(stereo_mix, wet_mix=0.29)
    stereo_mix = apply_orchestral_master_eq_stereo(stereo_mix)

    # Layer the 4 tiny Family Rogers voices (English, German, Finnish) cleanly in front of the
    # hall reverb so every tiny greeting ("Happy Christmas!", "Frohe Weihnachten!", "Hyvää joulua!")
    # stays crisp, adorable, and intelligible inside the snow globe!
    voices_stereo, voices_mono = render_family_voices_bus(repo_root)
    stereo_mix += voices_stereo * 0.62
    stereo_mix = normalize_peak_dbfs(stereo_mix, peak_dbfs=-1.0, soft_sat=1.10)

    main_mono = apply_circular_reverb_mono(main_mono, wet_mix=0.24)
    main_mono = apply_orchestral_master_eq_mono(main_mono)
    main_mono = normalize_peak_dbfs(main_mono, peak_dbfs=-1.0, soft_sat=1.08)

    chimes_mono = apply_circular_reverb_mono(chimes_mono, wet_mix=0.28)
    chimes_mono = apply_orchestral_master_eq_mono(chimes_mono)
    chimes_mono = normalize_peak_dbfs(chimes_mono, peak_dbfs=-1.0, soft_sat=1.05)

    if float(np.max(np.abs(voices_mono))) > 1e-6:
        voices_mono = normalize_peak_dbfs(voices_mono, peak_dbfs=-1.2, soft_sat=1.04)

    return stereo_mix, main_mono, chimes_mono, voices_mono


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


def render_shake_sfx(repo_root: Path, dur_sec: float = 2.15) -> np.ndarray:
    """
    Glitch-free, silky studio snow-globe shake SFX combining real Logic Concert Harp
    glissando + warm crystalline Celesta shimmer + smooth stereo snow-swish & gentle
    silver sleigh bells with natural fade-out and soft-knee limiting (zero mallet spikes).
    """
    renderer_bin = ensure_swift_renderer(repo_root)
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

    # 1. Real Logic Concert Harp upward F-major magic glissando (silky velocities, full decay)
    gliss = ["F4", "A4", "C5", "D5", "F5", "A5", "C6", "D6", "F6"]
    harp_ev = [(0.08 + i * 0.048, 1.25, note, 66 + i * 3) for i, note in enumerate(gliss)]
    harp_sfx = render_exs_stem(renderer_bin, "sfx_harp", "harp", harp_ev, [(0.0, 64, 127)], duration=dur_sec)
    mix += harp_sfx[:, :n] * 0.72

    # 2. Crystalline Celesta sparkle (replaces harsh high-octave Glockenspiel mallet spikes)
    cel_ev = [(0.16, 1.0, "F5", 72), (0.28, 1.0, "A5", 76), (0.40, 1.1, "C6", 80), (0.54, 1.2, "F6", 74)]
    cel_sfx = render_exs_stem(renderer_bin, "sfx_celesta", "celesta", cel_ev, None, duration=dur_sec)
    mix += cel_sfx[:, :n] * 0.62

    # 3. Wide stereo liquid-in-glass snow-globe swish (silky band-pass, zero clicks)
    freqs = np.fft.rfftfreq(n, d=1.0 / SAMPLE_RATE)
    white_l = rng.standard_normal(n)
    white_r = rng.standard_normal(n)
    bp = ((freqs / 380.0) ** 2 / (1.0 + (freqs / 380.0) ** 2)) / (1.0 + (freqs / 2400.0) ** 2)
    swirl_l = np.fft.irfft(np.fft.rfft(white_l) * bp, n=n)
    swirl_r = np.fft.irfft(np.fft.rfft(white_r) * bp, n=n)
    swirl_l /= max(float(np.max(np.abs(swirl_l))), 1e-9)
    swirl_r /= max(float(np.max(np.abs(swirl_r))), 1e-9)

    env_swish = (
        0.52 * np.exp(-0.5 * ((t - 0.11) / 0.065) ** 2)
        + 0.70 * np.exp(-0.5 * ((t - 0.30) / 0.085) ** 2)
        + 0.36 * np.exp(-0.5 * ((t - 0.58) / 0.22) ** 2)
    )
    pan_slosh = 0.68 * np.sin(2.0 * math.pi * 2.5 * t)
    mix[0] += swirl_l * env_swish * (0.55 - 0.38 * pan_slosh) * 0.22
    mix[1] += swirl_r * env_swish * (0.55 + 0.38 * pan_slosh) * 0.22

    # 4. Gentle spatial silver sleigh bells (softened attacks, zero harsh peaks)
    bell_hits = [
        (0.06, 0.62, -55.0),
        (0.18, 0.48, +38.0),
        (0.29, 0.72, +62.0),
        (0.44, 0.50, -45.0),
    ]
    for onset, vel, az in bell_hits:
        bell = synth_sleigh_bell(vel=vel, rng=rng)
        bl, br = binaural_spatialize(bell, azimuth_deg=az, elevation_deg=28.0, distance_m=1.25, early_reflections=0.10)
        add_slice(onset, bl, br)

    # Gentle DC removal + smooth ultrasonic polish (eliminates any micro-clicks)
    spec_l = np.fft.rfft(mix[0])
    spec_r = np.fft.rfft(mix[1])
    polish = ((freqs ** 2) / (freqs ** 2 + 35.0 ** 2)) / np.sqrt(1.0 + (freqs / 16000.0) ** 4)
    mix[0] = np.fft.irfft(spec_l * polish, n=n)
    mix[1] = np.fft.irfft(spec_r * polish, n=n)

    # Smooth fade-in (18 ms) and natural cosine fade-out (480 ms)
    fade_in = int(0.018 * SAMPLE_RATE)
    fade_out = int(0.480 * SAMPLE_RATE)
    mix[:, :fade_in] *= 0.5 - 0.5 * np.cos(math.pi * np.linspace(0.0, 1.0, fade_in))
    mix[:, -fade_out:] *= 0.5 + 0.5 * np.cos(math.pi * np.linspace(0.0, 1.0, fade_out))

    # Soft-knee limiting & normalization to -1.5 dBFS
    mix = normalize_peak_dbfs(mix, peak_dbfs=-1.5, soft_sat=1.08)
    return mix


def generate_shake_sfx_mp3(repo_root: Path, mp3_path: Path) -> None:
    sfx = render_shake_sfx(repo_root, dur_sec=2.15)
    mp3_path.parent.mkdir(parents=True, exist_ok=True)
    ffmpeg = shutil.which("ffmpeg") or "/opt/homebrew/bin/ffmpeg"

    with tempfile.TemporaryDirectory(prefix="shake_sfx_") as tmp:
        sfx_wav = Path(tmp) / "shake_sfx.wav"
        write_wav(sfx_wav, sfx)
        subprocess.run(
            [
                ffmpeg, "-y", "-loglevel", "error",
                "-i", str(sfx_wav),
                "-codec:a", "libmp3lame", "-b:a", "256k",
                "-ar", str(SAMPLE_RATE), "-ac", "2",
                str(mp3_path),
            ],
            check=True,
        )

    peak_db = 20.0 * math.log10(max(float(np.max(np.abs(sfx))), 1e-9))
    print(f"Wrote {mp3_path} ({mp3_path.stat().st_size / 1e3:.1f} KB, 2.15s stereo 256kbps, peak={peak_db:.2f} dBFS)")


def main() -> None:
    repo_root = Path(__file__).resolve().parent.parent
    wav_path = repo_root / "audio" / "christmas_loop.wav"
    m4a_audio_path = repo_root / "audio" / "christmas_loop.m4a"
    m4a_mono_path = repo_root / "audio" / "christmas_loop_mono.m4a"
    chimes_mono_path = repo_root / "audio" / "munich_chimes_mono.m4a"
    voices_mono_path = repo_root / "audio" / "family_voices_mono.m4a"
    m4a_web_path = repo_root / "web" / "assets" / "christmas_loop.m4a"
    mp3_web_path = repo_root / "web" / "assets" / "christmas_loop.mp3"
    shake_mp3_path = repo_root / "web" / "assets" / "shake_sfx.mp3"

    print(f"Synthesizing {DURATION:.1f}s Full Symphonic Orchestral 3D Binaural Christmas arrangement + Tiny Family Voices at {SAMPLE_RATE} Hz...")
    stereo, main_mono, chimes_mono, voices_mono = render_all_buses(repo_root)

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
        f"Orchestral Stereo stats: peak={peak_db:.2f} dBFS, RMS={rms_db:.2f} dBFS, "
        f"side/mid={side_ratio:.2f}, loop_seam_diff=({diff_l:.5f}, {diff_r:.5f})"
    )

    mp3_web_path.parent.mkdir(parents=True, exist_ok=True)
    ffmpeg = shutil.which("ffmpeg") or "/opt/homebrew/bin/ffmpeg"
    afconvert = shutil.which("afconvert") or "/usr/bin/afconvert"

    # Encode high-fidelity stereo binaural MP3 (256 kbps) for Web & Android Scene Viewer
    subprocess.run(
        [
            ffmpeg, "-y", "-loglevel", "error",
            "-i", str(wav_path),
            "-codec:a", "libmp3lame", "-b:a", "256k",
            "-ar", str(SAMPLE_RATE), "-ac", "2",
            str(mp3_web_path),
        ],
        check=True,
    )
    print(f"Wrote {mp3_web_path} ({mp3_web_path.stat().st_size / 1e3:.1f} KB, 256 kbps)")

    # Encode high-fidelity stereo M4A (AAC 256 kbps)
    if os.path.exists(afconvert):
        subprocess.run(
            [
                afconvert, "-f", "m4af", "-d", "aac",
                "-b", "256000", "-q", "127",
                str(wav_path), str(m4a_audio_path),
            ],
            check=True,
        )
    else:
        subprocess.run(
            [
                ffmpeg, "-y", "-loglevel", "error",
                "-i", str(wav_path),
                "-codec:a", "aac", "-b:a", "256k",
                "-ar", str(SAMPLE_RATE), "-ac", "2",
                str(m4a_audio_path),
            ],
            check=True,
        )
    shutil.copy2(m4a_audio_path, m4a_web_path)
    print(f"Wrote {m4a_audio_path} & {m4a_web_path} ({m4a_audio_path.stat().st_size / 1e3:.1f} KB, 256 kbps)")

    # Encode the THREE separate mono spatial stems for Apple USDZ SpatialAudio
    encode_mono_m4a(main_mono, m4a_mono_path, bitrate_kbps=128)
    encode_mono_m4a(chimes_mono, chimes_mono_path, bitrate_kbps=96)
    if float(np.max(np.abs(voices_mono))) > 1e-6:
        encode_mono_m4a(voices_mono, voices_mono_path, bitrate_kbps=96)

    # Generate orchestral snow-globe shake SFX
    generate_shake_sfx_mp3(repo_root, shake_mp3_path)


if __name__ == "__main__":
    main()
