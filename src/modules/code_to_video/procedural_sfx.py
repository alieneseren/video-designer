"""
Zero-Copyright Physics & Comedy SFX Synthesizer + 4x True-Peak Limiter
Adapted cleanly for yt-oto-video (48 kHz mono/stereo, NumPy + SciPy).
Supports both Egg-Head 3D Toon Shorts (`story_audio_mixer.py`) and BluhBox (`story_studio_lib.py`).
"""

from __future__ import annotations

import math
from typing import Any, Dict, List, Optional, Tuple

import numpy as np

try:
    from scipy import ndimage, signal
except Exception:  # pragma: no cover - scipy verified in .venv, keep graceful fallback
    ndimage = None
    signal = None

SR = 48000

AVAILABLE_PROCEDURAL_SFX: Tuple[str, ...] = (
    "gunshot",
    "bullet_whiz",
    "rocket_ignite",
    "whoosh",
    "whip_pan",
    "oof",
    "whoa",
    "babble",
    "applause",
    "boot_stomp",
    "wood_crack",
    "bolt_snap",
    "splash_big",
    "clink",
    "coin_clink",
    "bird_chirps",
    "breeze",
    "tire_skid",
    "crash_impact",
)

_ALIAS_MAP: Dict[str, str] = {
    "skid": "tire_skid",
    "brake_screech": "tire_skid",
    "fren": "tire_skid",
    "crash": "crash_impact",
    "bike_crash": "crash_impact",
    "collision": "crash_impact",
    "carpma": "crash_impact",
    "shot": "gunshot",
    "revolver": "gunshot",
    "pistol": "gunshot",
    "bullet": "bullet_whiz",
    "ricochet": "bullet_whiz",
    "whiz": "bullet_whiz",
    "rocket": "rocket_ignite",
    "launch": "rocket_ignite",
    "thruster": "rocket_ignite",
    "whip": "whip_pan",
    "whip_pan": "whip_pan",
    "whoosh_fast": "whoosh",
    "grunt": "oof",
    "ouch": "oof",
    "gasp": "whoa",
    "shock": "whoa",
    "chatter": "babble",
    "crowd_talk": "babble",
    "clap": "applause",
    "cheer": "applause",
    "stomp": "boot_stomp",
    "step_heavy": "boot_stomp",
    "crack": "wood_crack",
    "snap": "bolt_snap",
    "splash": "splash_big",
    "water_splash": "splash_big",
    "coin": "clink",
    "coin_clink": "clink",
    "metal_clink": "clink",
    "birds": "bird_chirps",
    "chirp": "bird_chirps",
    "wind": "breeze",
}


def _bandpass(x: np.ndarray, lo: float, hi: float, sr: int = SR) -> np.ndarray:
    if len(x) < 16:
        return x.astype(np.float32)
    nyq = 0.5 * sr
    lo_n = max(1e-4, min(0.95, float(lo) / nyq))
    hi_n = max(lo_n + 0.01, min(0.99, float(hi) / nyq))
    if signal is not None:
        sos = signal.butter(2, [lo_n, hi_n], btype="bandpass", output="sos")
        return signal.sosfilt(sos, x).astype(np.float32)
    spec = np.fft.rfft(x)
    freqs = np.fft.rfftfreq(len(x), 1.0 / sr)
    mask = ((freqs >= lo) & (freqs <= hi)).astype(np.float32)
    return np.fft.irfft(spec * mask, len(x)).astype(np.float32)


def _lowpass(x: np.ndarray, cutoff: float, sr: int = SR) -> np.ndarray:
    if len(x) < 16:
        return x.astype(np.float32)
    nyq = 0.5 * sr
    wn = max(1e-4, min(0.98, float(cutoff) / nyq))
    if signal is not None:
        sos = signal.butter(2, wn, btype="lowpass", output="sos")
        return signal.sosfilt(sos, x).astype(np.float32)
    spec = np.fft.rfft(x)
    freqs = np.fft.rfftfreq(len(x), 1.0 / sr)
    mask = (freqs <= cutoff).astype(np.float32)
    return np.fft.irfft(spec * mask, len(x)).astype(np.float32)


def _highpass(x: np.ndarray, cutoff: float, sr: int = SR) -> np.ndarray:
    if len(x) < 16:
        return x.astype(np.float32)
    nyq = 0.5 * sr
    wn = max(1e-4, min(0.98, float(cutoff) / nyq))
    if signal is not None:
        sos = signal.butter(2, wn, btype="highpass", output="sos")
        return signal.sosfilt(sos, x).astype(np.float32)
    return x.astype(np.float32)


def _formant_filter(src: np.ndarray, formants: List[Tuple[float, float]], sr: int = SR) -> np.ndarray:
    """Shapes an excitation waveform through parallel resonant formant bands (vocal oof/whoa/babble)."""
    out = np.zeros_like(src, dtype=np.float32)
    for freq, bw in formants:
        lo = max(60.0, float(freq) - float(bw) * 0.65)
        hi = min(sr * 0.45, float(freq) + float(bw) * 0.65)
        out += _bandpass(src, lo, hi, sr=sr)
    return out


def _apply_fades(x: np.ndarray, fade_in_sec: float = 0.004, fade_out_sec: float = 0.018, sr: int = SR) -> np.ndarray:
    if len(x) < 8:
        return x
    out = x.astype(np.float32, copy=True)
    fi = min(len(out) // 4, max(2, int(fade_in_sec * sr)))
    fo = min(len(out) // 3, max(2, int(fade_out_sec * sr)))
    out[:fi] *= np.linspace(0.0, 1.0, fi, dtype=np.float32)
    out[-fo:] *= np.linspace(1.0, 0.0, fo, dtype=np.float32)
    peak = float(np.max(np.abs(out)))
    if peak > 0.92:
        out *= (0.90 / peak)
    elif 0.0 < peak < 0.08:
        out *= (0.55 / peak)
    return np.nan_to_num(out, nan=0.0, posinf=0.0, neginf=0.0).astype(np.float32)


def _canonical_kind(kind: str) -> str:
    k = str(kind or "").lower().strip().replace("-", "_").replace(" ", "_")
    return _ALIAS_MAP.get(k, k)


def is_procedural_sfx_supported(kind: str) -> bool:
    return _canonical_kind(kind) in AVAILABLE_PROCEDURAL_SFX


def synthesize_sfx(
    kind: str,
    duration_sec: Optional[float] = None,
    seed: int = 42,
    sr: int = SR,
) -> Optional[np.ndarray]:
    """
    Synthesizes a 48 kHz mono float32 physical/comedy SFX clip cleanly without external copyright risk.
    Returns None if `kind` is not recognized as a procedural SFX.
    """
    ck = _canonical_kind(kind)
    if ck not in AVAILABLE_PROCEDURAL_SFX:
        return None

    rng = np.random.default_rng(int(seed))

    if ck == "gunshot":
        dur = float(duration_sec or 0.48)
        n = max(int(0.25 * sr), int(dur * sr))
        t = np.arange(n, dtype=np.float32) / float(sr)
        # Sharp hammer/muzzle crack + punchy chest thump + desert slapback tail
        noise = rng.standard_normal(n).astype(np.float32)
        crack = _bandpass(noise, 700.0, 5200.0, sr=sr) * np.exp(-t * 44.0) * 1.15
        punch = np.sin(2.0 * np.pi * (95.0 * np.exp(-t * 28.0) + 42.0) * t) * np.exp(-t * 18.0) * 0.72
        tail = _lowpass(noise, 1400.0, sr=sr) * np.exp(-np.maximum(0.0, t - 0.03) * 8.5) * 0.34
        sig = crack + punch + tail
        # Single slapback canyon echo at ~95ms
        d_tap = int(0.095 * sr)
        if n > d_tap + 64:
            sig[d_tap:] += _lowpass(sig[:-d_tap], 1200.0, sr=sr) * 0.24
        return _apply_fades(sig, fade_in_sec=0.001, fade_out_sec=0.05, sr=sr)

    if ck == "bullet_whiz":
        dur = float(duration_sec or 0.55)
        n = max(int(0.25 * sr), int(dur * sr))
        t = np.arange(n, dtype=np.float32) / float(sr)
        u = t / max(0.05, float(t[-1]))
        # Doppler pitch drop + turbulent air wake
        f_inst = 2150.0 * np.exp(-2.1 * u) + 340.0
        phase = np.cumsum(2.0 * np.pi * f_inst / float(sr))
        sine_whine = np.sin(phase) * (0.42 + 0.18 * np.sin(phase * 1.98))
        air = _bandpass(rng.standard_normal(n).astype(np.float32), 650.0, 3600.0, sr=sr)
        env = np.maximum(0.0, np.sin(np.pi * u)) ** 1.15
        sig = env * (0.55 * sine_whine + 0.48 * air)
        return _apply_fades(sig, fade_in_sec=0.008, fade_out_sec=0.03, sr=sr)

    if ck == "rocket_ignite":
        dur = float(duration_sec or 1.2)
        n = max(int(0.5 * sr), int(dur * sr))
        t = np.arange(n, dtype=np.float32) / float(sr)
        u = t / max(0.05, float(t[-1]))
        noise = rng.standard_normal(n).astype(np.float32)
        rumble = _lowpass(noise, 260.0, sr=sr) * 0.95
        crackle = _bandpass(noise, 800.0, 4400.0, sr=sr) * (0.35 + 0.25 * np.abs(np.sin(2.0 * np.pi * 24.0 * t)))
        sub = np.sin(2.0 * np.pi * (44.0 + 38.0 * (u ** 0.7)) * t) * 0.40
        # Ignition transient pop at t=0.03 followed by surging thrust
        env = (1.0 - np.exp(-t * 16.0)) * np.minimum(1.0, (1.0 - u) * 5.0)
        pulse = np.exp(-((t - 0.035) ** 2) / (2.0 * 0.015 ** 2)) * 0.55
        sig = (env + pulse) * (rumble + crackle + sub)
        return _apply_fades(sig, fade_in_sec=0.006, fade_out_sec=0.08, sr=sr)

    if ck in ("whoosh", "whip_pan"):
        dur = float(duration_sec or (0.28 if ck == "whip_pan" else 0.36))
        n = max(int(0.15 * sr), int(dur * sr))
        t = np.arange(n, dtype=np.float32) / float(sr)
        u = t / max(0.02, float(t[-1]))
        noise = rng.standard_normal(n).astype(np.float32)
        air_lo = _bandpass(noise, 240.0, 1400.0, sr=sr)
        air_hi = _bandpass(noise, 900.0, 3800.0, sr=sr)
        env = np.maximum(0.0, np.sin(np.pi * u)) ** (1.4 if ck == "whip_pan" else 1.8)
        mix_w = (1.0 - u) * air_lo + u * air_hi
        if ck == "whip_pan":
            mix_w += 0.22 * np.sin(2.0 * np.pi * (280.0 + 480.0 * u) * t)
        return _apply_fades(mix_w * env * 1.4, fade_in_sec=0.008, fade_out_sec=0.025, sr=sr)

    if ck == "oof":
        dur = float(duration_sec or 0.28)
        n = max(int(0.15 * sr), int(dur * sr))
        t = np.arange(n, dtype=np.float32) / float(sr)
        u = t / max(0.02, float(t[-1]))
        f0 = 155.0 - 52.0 * (u ** 0.8)
        ph = np.cumsum(2.0 * np.pi * f0 / float(sr))
        saw = (ph / np.pi) % 2.0 - 1.0
        exc = 0.72 * saw + 0.14 * rng.standard_normal(n).astype(np.float32)
        vox = _formant_filter(exc, [(430.0, 140.0), (880.0, 200.0), (2200.0, 350.0)], sr=sr)
        env = (1.0 - np.exp(-t * 140.0)) * np.exp(-t * 9.5)
        return _apply_fades(vox * env * 1.35, fade_in_sec=0.004, fade_out_sec=0.03, sr=sr)

    if ck == "whoa":
        dur = float(duration_sec or 0.42)
        n = max(int(0.2 * sr), int(dur * sr))
        t = np.arange(n, dtype=np.float32) / float(sr)
        u = t / max(0.02, float(t[-1]))
        f0 = 175.0 + 95.0 * np.sin(np.pi * u) - 35.0 * u
        ph = np.cumsum(2.0 * np.pi * f0 / float(sr))
        saw = (ph / np.pi) % 2.0 - 1.0
        exc = 0.75 * saw + 0.12 * rng.standard_normal(n).astype(np.float32)
        vox = _formant_filter(exc, [(580.0, 180.0), (1120.0, 260.0), (2450.0, 380.0)], sr=sr)
        env = np.maximum(0.0, np.sin(np.pi * u)) ** 0.75
        return _apply_fades(vox * env * 1.3, fade_in_sec=0.008, fade_out_sec=0.04, sr=sr)

    if ck == "babble":
        dur = float(duration_sec or 0.65)
        n = max(int(0.25 * sr), int(dur * sr))
        t = np.arange(n, dtype=np.float32) / float(sr)
        syll = np.maximum(0.0, np.sin(2.0 * np.pi * 6.2 * t + 0.4)) ** 0.7
        f0 = 210.0 + 55.0 * np.sin(2.0 * np.pi * 3.1 * t)
        ph = np.cumsum(2.0 * np.pi * f0 / float(sr))
        saw = (ph / np.pi) % 2.0 - 1.0
        vox = _formant_filter(saw, [(620.0, 220.0), (1450.0, 320.0), (2600.0, 400.0)], sr=sr)
        return _apply_fades(vox * syll * 1.1, fade_in_sec=0.01, fade_out_sec=0.04, sr=sr)

    if ck == "applause":
        dur = float(duration_sec or 1.35)
        n = max(int(0.4 * sr), int(dur * sr))
        out = np.zeros(n, dtype=np.float32)
        n_claps = max(24, int(dur * 48))
        clap_len = int(0.045 * sr)
        tc = np.arange(clap_len, dtype=np.float32) / float(sr)
        clap_env = np.exp(-tc * 95.0)
        for _ in range(n_claps):
            pos = int(rng.integers(0, max(1, n - clap_len)))
            c = _bandpass(rng.standard_normal(clap_len).astype(np.float32), 700.0, 3400.0, sr=sr) * clap_env
            out[pos : pos + clap_len] += c * float(rng.uniform(0.35, 1.0))
        u = np.arange(n, dtype=np.float32) / float(max(1, n - 1))
        out *= np.maximum(0.0, np.sin(np.pi * u)) ** 0.6
        return _apply_fades(out, fade_in_sec=0.03, fade_out_sec=0.14, sr=sr)

    if ck == "boot_stomp":
        dur = float(duration_sec or 0.22)
        n = max(int(0.10 * sr), int(dur * sr))
        t = np.arange(n, dtype=np.float32) / float(sr)
        thump = np.sin(2.0 * np.pi * (102.0 * np.exp(-t * 14.0) + 46.0) * t) * np.exp(-t * 28.0)
        grit = _bandpass(rng.standard_normal(n).astype(np.float32), 350.0, 2400.0, sr=sr) * np.exp(-t * 55.0) * 0.45
        return _apply_fades(thump * 0.8 + grit, fade_in_sec=0.002, fade_out_sec=0.02, sr=sr)

    if ck in ("wood_crack", "bolt_snap"):
        dur = float(duration_sec or 0.34)
        n = max(int(0.15 * sr), int(dur * sr))
        t = np.arange(n, dtype=np.float32) / float(sr)
        modes = (
            0.55 * np.sin(2.0 * np.pi * (420.0 if ck == "wood_crack" else 980.0) * t) * np.exp(-t * 36.0)
            + 0.40 * np.sin(2.0 * np.pi * (1180.0 if ck == "wood_crack" else 2350.0) * t) * np.exp(-t * 48.0)
            + 0.30 * _highpass(rng.standard_normal(n).astype(np.float32), 900.0, sr=sr) * np.exp(-t * 60.0)
        )
        return _apply_fades(modes, fade_in_sec=0.001, fade_out_sec=0.03, sr=sr)

    if ck == "splash_big":
        dur = float(duration_sec or 0.85)
        n = max(int(0.3 * sr), int(dur * sr))
        t = np.arange(n, dtype=np.float32) / float(sr)
        noise = rng.standard_normal(n).astype(np.float32)
        low_hit = _lowpass(noise, 380.0, sr=sr) * np.exp(-t * 9.0) * 0.9
        spray = _bandpass(noise, 700.0, 4800.0, sr=sr) * np.exp(-t * 4.8) * 0.85
        bub = np.zeros(n, dtype=np.float32)
        blen = int(0.035 * sr)
        tb = np.arange(blen, dtype=np.float32) / float(sr)
        for _ in range(18):
            pos = int(rng.integers(int(0.05 * sr), max(int(0.06 * sr), n - blen)))
            fb = float(rng.uniform(320.0, 1400.0)) * np.exp(tb * 14.0)
            bub[pos : pos + blen] += np.sin(2.0 * np.pi * fb * tb) * np.exp(-tb * 45.0) * 0.25
        return _apply_fades(low_hit + spray + bub, fade_in_sec=0.003, fade_out_sec=0.08, sr=sr)

    if ck == "clink":
        dur = float(duration_sec or 0.25)
        n = max(int(0.12 * sr), int(dur * sr))
        t = np.arange(n, dtype=np.float32) / float(sr)
        sig = np.zeros(n, dtype=np.float32)
        for mult, amp, dec in [(1.0, 0.55, 18.0), (1.76, 0.35, 24.0), (2.52, 0.25, 32.0), (3.41, 0.15, 42.0)]:
            sig += amp * np.sin(2.0 * np.pi * 1680.0 * mult * t) * np.exp(-t * dec)
        return _apply_fades(sig, fade_in_sec=0.001, fade_out_sec=0.03, sr=sr)

    if ck == "bird_chirps":
        dur = float(duration_sec or 0.9)
        n = max(int(0.3 * sr), int(dur * sr))
        out = np.zeros(n, dtype=np.float32)
        chirp_n = int(0.075 * sr)
        tc = np.arange(chirp_n, dtype=np.float32) / float(sr)
        for st in (0.04, 0.16, 0.42, 0.55, 0.72):
            pos = int(st * sr)
            if pos + chirp_n >= n:
                break
            f0 = float(rng.uniform(2600.0, 3800.0))
            f_ch = f0 + 950.0 * np.sin(2.0 * np.pi * 16.0 * tc)
            ph = np.cumsum(2.0 * np.pi * f_ch / float(sr))
            out[pos : pos + chirp_n] += np.sin(ph) * (np.maximum(0.0, np.sin(np.pi * tc / float(tc[-1]))) ** 1.4) * 0.45
        return _apply_fades(out, fade_in_sec=0.005, fade_out_sec=0.05, sr=sr)

    if ck == "tire_skid":
        dur = float(duration_sec or 0.65)
        n = max(int(0.25 * sr), int(dur * sr))
        t = np.arange(n, dtype=np.float32) / float(sr)
        u = t / max(0.05, float(t[-1]))
        f_screech = 1880.0 - 620.0 * (u ** 0.85) + 45.0 * np.sin(2.0 * np.pi * 29.0 * t)
        ph = np.cumsum(2.0 * np.pi * f_screech / float(sr))
        screech = 0.48 * np.sin(ph) + 0.22 * np.sin(ph * 1.97)
        screech = _bandpass(screech, 950.0, 2600.0, sr=sr)
        gravel = _bandpass(rng.standard_normal(n).astype(np.float32), 450.0, 2800.0, sr=sr) * 0.35
        env = np.maximum(0.0, np.sin(np.pi * u)) ** 0.55
        return _apply_fades((screech + gravel) * env * 1.15, fade_in_sec=0.015, fade_out_sec=0.05, sr=sr)

    if ck == "crash_impact":
        dur = float(duration_sec or 0.78)
        n = max(int(0.30 * sr), int(dur * sr))
        t = np.arange(n, dtype=np.float32) / float(sr)
        # Body/frame thump + bicycle metal frame clatter + pavement slide grit
        thump = np.sin(2.0 * np.pi * (88.0 * np.exp(-t * 15.0) + 38.0) * t) * np.exp(-t * 14.0) * 0.95
        metal = (
            0.34 * np.sin(2.0 * np.pi * 490.0 * t) * np.exp(-t * 18.0)
            + 0.28 * np.sin(2.0 * np.pi * 915.0 * t) * np.exp(-t * 24.0)
            + 0.22 * np.sin(2.0 * np.pi * 1520.0 * np.maximum(0.0, t - 0.06)) * np.exp(-np.maximum(0.0, t - 0.06) * 20.0)
        )
        grit = _bandpass(rng.standard_normal(n).astype(np.float32), 320.0, 3200.0, sr=sr) * np.exp(-t * 6.5) * 0.65
        return _apply_fades(thump + metal + grit, fade_in_sec=0.002, fade_out_sec=0.08, sr=sr)

    # breeze
    dur = float(duration_sec or 1.2)
    n = max(int(0.4 * sr), int(dur * sr))
    t = np.arange(n, dtype=np.float32) / float(sr)
    u = t / max(0.05, float(t[-1]))
    wind = _bandpass(rng.standard_normal(n).astype(np.float32), 180.0, 950.0, sr=sr)
    env = np.maximum(0.0, np.sin(np.pi * u)) ** 1.1
    return _apply_fades(wind * env * 1.1, fade_in_sec=0.04, fade_out_sec=0.12, sr=sr)


def build_word_duck_envelope(
    words: List[Dict[str, Any]],
    total_samples: int,
    sr: int = SR,
    duck_db: float = -3.5,
    pre: float = 0.08,
    post: float = 0.12,
    att: float = 0.07,
    rel: float = 0.45,
) -> np.ndarray:
    """
    Produces a smooth per-sample gain multiplier (0..1) keyed to word timestamps (`start`/`s`, `end`/`e`),
    merging tight word gaps (<0.30s) so music dips naturally only during spoken sentences.
    """
    n = max(1, int(total_samples))
    if not words:
        return np.ones(n, dtype=np.float32)

    spans: List[List[float]] = []
    for w in words:
        if not isinstance(w, dict):
            continue
        s = float(w.get("start", w.get("s", 0.0)) or 0.0)
        e = float(w.get("end", w.get("e", s)) or s)
        if e <= s:
            continue
        if spans and s - spans[-1][1] < 0.30:
            spans[-1][1] = max(spans[-1][1], e)
        else:
            spans.append([s, e])

    if not spans:
        return np.ones(n, dtype=np.float32)

    # Smooth mask in db
    env_db = np.zeros(n, dtype=np.float32)
    a_smp = max(1, int(att * sr))
    r_smp = max(1, int(rel * sr))
    for s, e in spans:
        i0 = max(0, int((s - pre) * sr))
        i1 = min(n, int((e + post) * sr))
        if i1 <= i0:
            continue
        env_db[i0:i1] = 1.0
        # Ramp attack before i0 if room
        ra0 = max(0, i0 - a_smp)
        if i0 > ra0:
            env_db[ra0:i0] = np.maximum(env_db[ra0:i0], np.linspace(0.0, 1.0, i0 - ra0, dtype=np.float32))
        rr1 = min(n, i1 + r_smp)
        if rr1 > i1:
            env_db[i1:rr1] = np.maximum(env_db[i1:rr1], np.linspace(1.0, 0.0, rr1 - i1, dtype=np.float32))

    if ndimage is not None:
        sigma = max(1.0, 0.025 * sr)
        env_db = ndimage.gaussian_filter1d(env_db, sigma=sigma).astype(np.float32)
        env_db = np.clip(env_db, 0.0, 1.0)

    gain = np.power(10.0, (env_db * float(duck_db)) / 20.0).astype(np.float32)
    return gain


def limit_true_peak(
    stereo: np.ndarray,
    ceil_dbtp: float = -1.2,
    sr: int = SR,
    lookahead_sec: float = 0.005,
    release_sec: float = 0.060,
) -> np.ndarray:
    """
    4x-oversampled look-ahead true-peak limiter capping stereo audio at `ceil_dbtp` (e.g. -1.2 dBTP).
    Accepts shape (N, 2) or (2, N) or (N,) and preserves input layout/dtype float32.
    """
    arr = np.asarray(stereo, dtype=np.float32)
    was_1d = arr.ndim == 1
    transposed = False
    if was_1d:
        buf = np.stack([arr, arr], axis=1)
    elif arr.shape[0] == 2 and arr.shape[1] != 2:
        buf = arr.T.copy()
        transposed = True
    else:
        buf = arr.copy()

    ceil_lin = float(10.0 ** (float(ceil_dbtp) / 20.0))
    n = buf.shape[0]
    if n < 8:
        peak = max(1e-8, float(np.max(np.abs(buf))))
        out = buf * min(1.0, ceil_lin / peak)
    else:
        # 4x oversampling to catch inter-sample true peaks cleanly
        if signal is not None:
            up = signal.resample_poly(buf, 4, 1, axis=0)
            peak_up = np.max(np.abs(up), axis=1)
            # Downsample peak envelope back to base rate by 4-sample block max
            m = (len(peak_up) // 4) * 4
            env = peak_up[:m].reshape(-1, 4).max(axis=1)
            if len(env) < n:
                env = np.pad(env, (0, n - len(env)), mode="edge")
            else:
                env = env[:n]
        else:
            env = np.max(np.abs(buf), axis=1)

        la = max(1, int(lookahead_sec * sr))
        rel = max(1, int(release_sec * sr))
        if ndimage is not None:
            env_hold = ndimage.maximum_filter1d(env, size=la * 2 + 1)
            req_gain = np.minimum(1.0, ceil_lin / np.maximum(env_hold, 1e-8)).astype(np.float32)
            # Smooth gain recovery
            smooth_g = ndimage.uniform_filter1d(req_gain, size=max(3, rel // 4))
            gain = np.minimum(req_gain, smooth_g).astype(np.float32)
        else:
            peak = max(1e-8, float(np.max(env)))
            gain = np.full(n, min(1.0, ceil_lin / peak), dtype=np.float32)

        out = buf * gain[:, None]
        # Hard safety trim on any residual inter-sample peak above ceil_lin
        post_peak = float(np.max(np.abs(out)))
        if post_peak > ceil_lin:
            out *= (ceil_lin * 0.995) / post_peak

    out = np.nan_to_num(out, nan=0.0, posinf=0.0, neginf=0.0).astype(np.float32)
    if was_1d:
        return out[:, 0]
    if transposed:
        return out.T
    return out
