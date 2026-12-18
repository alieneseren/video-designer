"""
Studio Story Audio Mixer for Hollywood Egg-Head 3D Story Engine
- Combines trimmed multi-voice narration with ducked BGM (real file or procedural score)
- Places studio SFX from assets/sfx/crayon/ + procedural boom/shimmer/wind at word-pinned cue times
- Outputs -14 LUFS broadcast-mastered 48kHz stereo mix.wav via shell=False subprocess calls
"""

from __future__ import annotations

import logging
import subprocess
import tempfile
from pathlib import Path
from typing import Any, Dict, List, Optional

import numpy as np

logger = logging.getLogger("code_to_video.story_audio_mixer")

BASE_DIR = Path(__file__).resolve().parents[3]
SFX_CRAYON_DIR = BASE_DIR / "assets" / "sfx" / "crayon"
SR = 48000

SFX_FILE_MAP: Dict[str, str] = {
    "whoosh": "whoosh_cinematic.mp3",
    "whoosh_fast": "whoosh.mp3",
    "pop": "pop.mp3",
    "ping": "ping.mp3",
    "impact": "impact.mp3",
    "lock": "stamp.wav",
    "stamp": "stamp.wav",
    "boing": "cartoon_boing.wav",
    "click": "click.mp3",
    "glitch": "glitch.mp3",
    "sonar": "sonar_ping.wav",
    "cash": "cash_register.wav",
    "scribble": "marker_scribble.wav",
}


def _load_mono_48k(path: Path) -> np.ndarray:
    raw = subprocess.run(
        ["ffmpeg", "-v", "error", "-i", str(path), "-ac", "1", "-ar", str(SR), "-f", "f32le", "-"],
        capture_output=True,
        check=True,
    ).stdout
    return np.frombuffer(raw, np.float32).copy()


def _band_pass(x: np.ndarray, lo: float, hi: float) -> np.ndarray:
    if len(x) == 0:
        return x
    X = np.fft.rfft(x)
    f = np.fft.rfftfreq(len(x), 1.0 / SR)
    mask = 1.0 / (1.0 + (lo / np.maximum(f, 1.0)) ** 4) / (1.0 + (f / hi) ** 4)
    return np.fft.irfft(X * mask, len(x)).astype(np.float32)


def _env_ad(n: int, a: float, d: float) -> np.ndarray:
    t = np.arange(n, dtype=np.float32) / SR
    return (np.minimum(1.0, t / max(a, 1e-4)) * np.exp(-t / max(d, 1e-4))).astype(np.float32)


def _put_mix(buf: np.ndarray, t_sec: float, clip: np.ndarray, gain: float = 1.0) -> None:
    i = max(0, int(round(t_sec * SR)))
    j = min(len(buf), i + len(clip))
    if j > i:
        buf[i:j] += clip[: j - i] * float(gain)


def _synth_procedural_bgm(n_samples: int, style: str = "modern") -> np.ndarray:
    """Generates clean, loop-friendly ambient pulse or plucked storytelling score when no BGM file is supplied."""
    out = np.zeros(n_samples, dtype=np.float32)
    dur_sec = n_samples / float(SR)
    rng = np.random.default_rng(19)

    if style == "historical":
        notes = [293.7, 311.1, 370.0, 311.1, 293.7, 261.6, 233.1, 220.0]
        beat = 60.0 / 102.0
    else:
        notes = [220.0, 261.6, 329.6, 293.7, 220.0, 246.9, 392.0, 329.6]
        beat = 60.0 / 112.0

    # Warm sub pad across track
    t_all = np.arange(n_samples, dtype=np.float32) / SR
    f0 = 73.4 if style == "historical" else 55.0
    pad = np.sin(2 * np.pi * f0 * t_all) * 0.35 + np.sin(2 * np.pi * f0 * 2.0 * t_all) * 0.2
    pad *= np.minimum(1.0, np.minimum(t_all / 0.6, np.maximum(0.0, dur_sec - t_all) / 0.6))
    out += pad.astype(np.float32) * 0.08

    t = 0.0
    idx = 0
    while t < dur_sec - 0.35:
        freq = notes[idx % len(notes)]
        nd = 0.85
        nn = int(nd * SR)
        tt = np.arange(nn, dtype=np.float32) / SR
        tone = (
            np.sin(2 * np.pi * freq * tt) * 0.65
            + np.sin(2 * np.pi * freq * 2.0 * tt) * 0.25
        ) * _env_ad(nn, 0.008, 0.38)
        _put_mix(out, t, tone, 0.22)
        if idx % 2 == 0:
            dn = int(0.25 * SR)
            td = np.arange(dn, dtype=np.float32) / SR
            kick = np.sin(2 * np.pi * (62 + 55 * np.exp(-td * 28)) * td) * _env_ad(dn, 0.002, 0.14)
            _put_mix(out, t, kick, 0.38)
        if idx % 4 == 2:
            sn = int(0.18 * SR)
            hat = _band_pass(rng.standard_normal(sn).astype(np.float32), 2000, 7500) * _env_ad(sn, 0.001, 0.04)
            _put_mix(out, t, hat, 0.22)
        idx += 1
        t += beat
    return out


def _synth_leitmotif_phrase(motif: str, duration_sec: float, sr: int = SR) -> np.ndarray:
    """
    Synthesizes an operatic/thematic musical leitmotif phrase using pure NumPy/SciPy.
    Supports: tension_ostinato, betrayal_minor, hero_essence, relief_warm,
    comic_mischief, military_brass, mystery_drone.
    """
    dur = max(0.4, min(12.0, float(duration_sec or 3.0)))
    n = max(1, int(round(dur * sr)))
    tt = np.arange(n, dtype=np.float32) / float(sr)
    out = np.zeros(n, dtype=np.float32)
    m = (motif or "tension_ostinato").lower().strip()

    if m == "betrayal_minor":
        # Falling Hicaz/harmonic minor phrase + dark sub drone
        notes = [392.0, 349.23, 311.13, 277.18, 246.94, 220.0]
        step = dur / len(notes)
        for i, freq in enumerate(notes):
            t0 = i * step
            nn = min(n - int(t0 * sr), int(max(0.25, step * 1.45) * sr))
            if nn <= 4:
                continue
            tl = np.arange(nn, dtype=np.float32) / float(sr)
            sig = (np.sin(2 * np.pi * freq * tl) * 0.65 + np.sin(2 * np.pi * freq * 0.5 * tl) * 0.35) * _env_ad(nn, 0.02, max(0.08, nn / sr - 0.03))
            _put_mix(out, t0, sig, 0.5)
        out += np.sin(2 * np.pi * 110.0 * tt) * 0.25
    elif m == "hero_essence":
        # Ascending major fifths resolve
        notes = [220.0, 277.18, 329.63, 440.0, 554.37]
        step = dur / len(notes)
        for i, freq in enumerate(notes):
            t0 = i * step
            nn = min(n - int(t0 * sr), int(max(0.35, step * 1.6) * sr))
            if nn <= 4:
                continue
            tl = np.arange(nn, dtype=np.float32) / float(sr)
            sig = (np.sin(2 * np.pi * freq * tl) * 0.6 + np.sin(2 * np.pi * freq * 1.5 * tl) * 0.22) * _env_ad(nn, 0.025, max(0.1, nn / sr - 0.04))
            _put_mix(out, t0, sig, 0.52)
    elif m == "relief_warm":
        # Warm sustained suspended -> major pad (catharsis)
        freqs = [196.0, 246.94, 293.66, 392.0]
        for freq in freqs:
            out += np.sin(2 * np.pi * freq * tt) * 0.22
    elif m == "comic_mischief":
        # Snappy staccato pizzicato bounce
        notes = [329.63, 392.0, 349.23, 440.0, 392.0, 523.25]
        step = dur / len(notes)
        for i, freq in enumerate(notes):
            t0 = i * step
            nn = min(n - int(t0 * sr), int(0.22 * sr))
            if nn <= 4:
                continue
            tl = np.arange(nn, dtype=np.float32) / float(sr)
            sig = (np.sin(2 * np.pi * freq * tl) * 0.7 + np.sin(2 * np.pi * freq * 2.0 * tl) * 0.3) * _env_ad(nn, 0.004, 0.14)
            _put_mix(out, t0, sig, 0.65)
    elif m == "military_brass":
        # Low filtered sawtooth tactical fifth motif
        notes = [110.0, 110.0, 164.81, 146.83]
        step = dur / len(notes)
        for i, freq in enumerate(notes):
            t0 = i * step
            nn = min(n - int(t0 * sr), int(max(0.28, step * 1.2) * sr))
            if nn <= 4:
                continue
            tl = np.arange(nn, dtype=np.float32) / float(sr)
            raw_saw = (
                np.sin(2 * np.pi * freq * tl) * 0.55
                + np.sin(2 * np.pi * freq * 2.0 * tl) * 0.28
                + np.sin(2 * np.pi * freq * 3.0 * tl) * 0.14
            )
            sig = _band_pass(raw_saw.astype(np.float32), 80.0, 950.0) * _env_ad(nn, 0.018, max(0.08, nn / sr - 0.025))
            _put_mix(out, t0, sig, 0.7)
    elif m == "mystery_drone":
        # Shimmering fifth + minor 9th glassy drone
        out = (
            np.sin(2 * np.pi * 130.81 * tt) * 0.42
            + np.sin(2 * np.pi * 196.0 * tt) * 0.30
            + np.sin(2 * np.pi * 277.18 * tt) * 0.14
        ).astype(np.float32)
    else:
        # tension_ostinato: rhythmic minor pulse
        notes = [146.83, 174.61, 146.83, 220.0, 146.83, 207.65]
        step = dur / len(notes)
        for i, freq in enumerate(notes):
            t0 = i * step
            nn = min(n - int(t0 * sr), int(max(0.18, step * 0.95) * sr))
            if nn <= 4:
                continue
            tl = np.arange(nn, dtype=np.float32) / float(sr)
            sig = (np.sin(2 * np.pi * freq * tl) * 0.72 + np.sin(2 * np.pi * freq * 2.0 * tl) * 0.22) * _env_ad(nn, 0.008, max(0.06, nn / sr - 0.015))
            _put_mix(out, t0, sig, 0.62)

    fade_n = max(4, min(n // 4, int(0.18 * sr)))
    env = np.ones(n, dtype=np.float32)
    env[:fade_n] = np.linspace(0.0, 1.0, fade_n, dtype=np.float32)
    env[-fade_n:] = np.linspace(1.0, 0.0, fade_n, dtype=np.float32)
    out = out * env
    pk = float(np.abs(out).max()) if n > 0 else 0.0
    if pk > 1e-6:
        out = out / pk * 0.85
    return out.astype(np.float32)


def mix_story_audio(
    voice_wav: Path,
    cues: List[Dict[str, Any]],
    duration_sec: float,
    out_mix_wav: Path,
    bgm_source_path: Optional[Path] = None,
    bgm_level: str = "balanced",
    music_style: str = "modern",
    ambience_source_path: Optional[Path] = None,
    words: Optional[List[Dict[str, Any]]] = None,
    leitmotif_cues: Optional[List[Dict[str, Any]]] = None,
) -> Dict[str, Any]:
    """
    Mixes voice_wav + BGM (ducked during active speech) + optional scene ambience bed + cues SFX -> -14 LUFS 48kHz stereo out_mix_wav.
    """
    voice_wav = Path(voice_wav).resolve()
    out_mix_wav = Path(out_mix_wav).resolve()
    out_mix_wav.parent.mkdir(parents=True, exist_ok=True)

    n_samples = max(SR, int(round(float(duration_sec) * SR)))
    voice = _load_mono_48k(voice_wav)
    if len(voice) < n_samples:
        voice = np.pad(voice, (0, n_samples - len(voice)))
    else:
        voice = voice[:n_samples]

    def _rms(arr: np.ndarray) -> float:
        nz = arr[np.abs(arr) > 1e-5]
        return float(np.sqrt(np.mean(nz ** 2))) if len(nz) > 0 else 1e-4

    v_rms = max(1e-4, _rms(voice))

    # Ducking envelope (word-timestamp envelope merged smoothly with 50ms RMS detection)
    win = int(0.05 * SR)
    ve = np.sqrt(np.convolve(voice ** 2, np.ones(win, dtype=np.float32) / win, mode="same"))
    active = np.convolve((ve > 0.018).astype(np.float32), np.ones(int(0.25 * SR), dtype=np.float32) / int(0.25 * SR), mode="same")
    duck = 1.0 - 0.50 * np.clip(active, 0.0, 1.0)
    if words:
        try:
            from src.modules.code_to_video.procedural_sfx import build_word_duck_envelope
            w_duck = build_word_duck_envelope(words, n_samples, sr=SR, duck_db=-4.2)
            duck = np.minimum(duck, w_duck)
        except Exception as wd_err:
            logger.debug(f"[MIXER] Word duck envelope skipped: {wd_err}")

    # Background music layer
    lvl = (bgm_level or "balanced").lower().strip()
    if lvl == "off":
        music = np.zeros(n_samples, dtype=np.float32)
    else:
        if bgm_source_path and Path(bgm_source_path).exists():
            raw_bgm = _load_mono_48k(Path(bgm_source_path).resolve())
            if len(raw_bgm) > 0:
                reps = int(np.ceil(n_samples / len(raw_bgm)))
                music = np.tile(raw_bgm, reps)[:n_samples]
            else:
                music = _synth_procedural_bgm(n_samples, style=music_style)
        else:
            music = _synth_procedural_bgm(n_samples, style=music_style)
        target_db = -17.5 if lvl == "balanced" else -22.0
        m_rms = max(1e-5, _rms(music))
        music = music * (v_rms / m_rms) * (10.0 ** (target_db / 20.0)) * duck

    # Scene ambience bed layer (e.g. Earshot wind/hearth/ocean/forest under speech)
    ambience = np.zeros(n_samples, dtype=np.float32)
    ambience_used = False
    if ambience_source_path and Path(ambience_source_path).exists():
        try:
            raw_amb = _load_mono_48k(Path(ambience_source_path).resolve())
            if len(raw_amb) > 0:
                reps_a = int(np.ceil(n_samples / len(raw_amb)))
                amb_tiled = np.tile(raw_amb, reps_a)[:n_samples]
                a_rms = max(1e-5, _rms(amb_tiled))
                duck_amb = 1.0 - 0.45 * np.clip(active, 0.0, 1.0)
                ambience = amb_tiled * (v_rms / a_rms) * (10.0 ** (-28.0 / 20.0)) * duck_amb
                ambience_used = True
        except Exception as amb_err:
            logger.debug(f"[MIXER] Ambience load skipped: {amb_err}")

    # SFX cues layer
    sfx = np.zeros(n_samples, dtype=np.float32)
    sfx_cache: Dict[str, np.ndarray] = {}
    rng = np.random.default_rng(13)
    placed_sfx = 0

    for idx_cue, c in enumerate(cues or []):
        t0 = float(c.get("t", 0.0))
        ctype = str(c.get("type", "whoosh")).lower().strip()
        dur_c = float(c.get("dur", 0.6))
        gain_c = float(c.get("gain", 0.85))
        fname = SFX_FILE_MAP.get(ctype)
        clip: Optional[np.ndarray] = None

        # Prefer bespoke physics/comedy synthesis for dedicated procedural SFX kinds
        try:
            from src.modules.code_to_video.procedural_sfx import (
                is_procedural_sfx_supported,
                synthesize_sfx,
            )
            if is_procedural_sfx_supported(ctype):
                p_key = f"proc:{ctype}:{round(dur_c, 2)}:{idx_cue % 5}"
                if p_key not in sfx_cache:
                    proc_clip = synthesize_sfx(ctype, duration_sec=dur_c if dur_c > 0.12 else None, seed=101 + idx_cue)
                    if proc_clip is not None:
                        sfx_cache[p_key] = proc_clip
                clip = sfx_cache.get(p_key)
        except Exception as proc_err:
            logger.debug(f"[MIXER] Procedural SFX skipped: {proc_err}")

        if clip is None and fname:
            fpath = (SFX_CRAYON_DIR / fname).resolve()
            if fpath.exists():
                if fname not in sfx_cache:
                    sfx_cache[fname] = _load_mono_48k(fpath)
                clip = sfx_cache[fname]

        if clip is None:
            try:
                from src.earshot_sfx_bridge import synthesize_foley_sfx
                es_key = f"earshot:{ctype}"
                if es_key not in sfx_cache:
                    es_path = synthesize_foley_sfx(ctype, prompt_hint=c.get("prompt"))
                    if es_path and es_path.exists():
                        sfx_cache[es_key] = _load_mono_48k(es_path)
                if es_key in sfx_cache:
                    clip = sfx_cache[es_key]
            except Exception:
                pass

        if clip is None:
            if ctype == "boom":
                nb = int(1.0 * SR)
                tt = np.arange(nb, dtype=np.float32) / SR
                clip = (np.sin(2 * np.pi * (46 + 32 * np.exp(-tt * 7)) * tt) * _env_ad(nb, 0.003, 0.35)).astype(np.float32)
            elif ctype == "shimmer":
                nb = int(1.6 * SR)
                tt = np.arange(nb, dtype=np.float32) / SR
                clip = (sum(np.sin(2 * np.pi * f * tt) * _env_ad(nb, 0.01 + i * 0.05, 0.65) for i, f in enumerate([1046.5, 1318.5, 1568.0, 2093.0])) / 4.0).astype(np.float32)
            else:
                nb = max(int(0.35 * SR), int(min(1.5, dur_c) * SR))
                tt = np.arange(nb, dtype=np.float32) / SR
                clip = _band_pass(rng.standard_normal(nb).astype(np.float32), 280, 2800) * (np.sin(np.pi * tt / (nb / SR)) ** 2)

        c_rms = max(1e-5, _rms(clip))
        norm_clip = clip * (v_rms / c_rms) * (10.0 ** (-12.0 / 20.0)) * gain_c
        _put_mix(sfx, t0, norm_clip, 1.0)
        placed_sfx += 1

    # Leitmotif stem layer (operatic pre-notification motifs ducked cleanly behind voice)
    leitmotif_bus = np.zeros(n_samples, dtype=np.float32)
    placed_leitmotifs = 0
    if leitmotif_cues and lvl != "off":
        for lc in leitmotif_cues:
            if not isinstance(lc, dict):
                continue
            motif_name = str(lc.get("motif") or "tension_ostinato")
            if lc.get("start_sec") is not None:
                t_start = max(0.0, float(lc.get("start_sec", 0.0)))
            else:
                t_start = max(0.0, float(lc.get("trigger_sec", 0.0)) - float(lc.get("preroll_sec", 1.5)))
            lc_dur = max(0.5, float(lc.get("duration_sec", 3.0)))
            lc_int = max(0.1, min(1.0, float(lc.get("intensity", 0.65))))
            phrase = _synth_leitmotif_phrase(motif_name, lc_dur, sr=SR)
            p_rms = max(1e-5, _rms(phrase))
            scaled = phrase * (v_rms / p_rms) * (10.0 ** (-19.5 / 20.0)) * lc_int
            _put_mix(leitmotif_bus, t_start, scaled, 1.0)
            placed_leitmotifs += 1
        leitmotif_bus *= duck

    mix = voice + music + ambience + leitmotif_bus + sfx
    fade = np.ones(n_samples, dtype=np.float32)
    fl = min(n_samples // 4, int(0.25 * SR))
    if fl > 1:
        fade[-fl:] = np.linspace(1.0, 0.0, fl, dtype=np.float32)
    mix *= fade
    peak = max(1e-5, float(np.abs(mix).max()))
    mix = mix / peak * 0.72
    stereo = np.stack([mix, mix], axis=1).astype(np.float32)
    try:
        from src.modules.code_to_video.procedural_sfx import limit_true_peak
        stereo = limit_true_peak(stereo, ceil_dbtp=-1.2, sr=SR)
    except Exception:
        pass

    with tempfile.TemporaryDirectory(prefix="egghead_mix_") as td:
        premix = Path(td) / "premix.wav"
        subprocess.run(
            ["ffmpeg", "-v", "error", "-y", "-f", "f32le", "-ar", str(SR), "-ac", "2", "-i", "-", str(premix)],
            input=stereo.tobytes(),
            check=True,
        )
        subprocess.run(
            [
                "ffmpeg",
                "-v",
                "error",
                "-y",
                "-i",
                str(premix),
                "-af",
                "loudnorm=I=-14:TP=-2.0:LRA=11,aresample=48000",
                "-ar",
                str(SR),
                "-ac",
                "2",
                "-c:a",
                "pcm_s16le",
                str(out_mix_wav),
            ],
            check=True,
        )

    return {
        "mixed": True,
        "mix_wav": str(out_mix_wav),
        "duration_sec": round(n_samples / float(SR), 3),
        "sfx_count": placed_sfx,
        "leitmotif_count": placed_leitmotifs,
        "bgm_level": lvl,
        "ambience_used": ambience_used,
    }
