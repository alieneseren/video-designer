"""
audio_mixer.py — Mixes multi-voice dialogue, comedy SFX (reusing assets/sfx/crayon/
plus custom comedic stomach-growl & munching foley), and ducked BGM into -14 LUFS mix.wav.
"""

from __future__ import annotations

import logging
import subprocess
import tempfile
from pathlib import Path
from typing import Any, Dict, List, Optional

import numpy as np

from src.modules.puppet_comedy import BASE_DIR

logger = logging.getLogger("puppet_comedy.audio_mixer")

SR = 48000
MUSIC_DIR = BASE_DIR / "assets" / "music"


def _synth_stomach_growl(dur: float = 1.25, seed: int = 7) -> np.ndarray:
    """Comedic low resonant gurgling stomach rumble."""
    n = int(max(0.4, dur) * SR)
    t = np.arange(n, dtype=np.float32) / SR
    rng = np.random.default_rng(seed)

    # Descending low-frequency wobble with bubbly AM modulation
    f0 = 78.0 - 26.0 * (t / max(dur, 0.1)) + 11.0 * np.sin(2 * np.pi * 6.5 * t)
    phase = 2 * np.pi * np.cumsum(f0) / SR
    rumble = 0.65 * np.sin(phase) + 0.30 * np.sin(phase * 2.02) + 0.15 * np.sin(phase * 3.01)

    # Bubbly gurgle envelope
    bubbles = 0.55 + 0.45 * np.sin(2 * np.pi * 13.0 * t + 1.5 * np.sin(2 * np.pi * 3.2 * t))
    noise = rng.standard_normal(n).astype(np.float32)
    X = np.fft.rfft(noise)
    freqs = np.fft.rfftfreq(n, 1.0 / SR)
    bp = np.exp(-0.5 * ((freqs - 210.0) / 95.0) ** 2)
    gurgle_noise = np.fft.irfft(X * bp, n).astype(np.float32)

    env = np.minimum(1.0, t / 0.12) * np.minimum(1.0, np.maximum(0.0, (dur - t) / 0.22))
    out = (rumble * bubbles + gurgle_noise * 1.4 * bubbles) * env
    peak = max(1e-4, float(np.max(np.abs(out))))
    return (out / peak * 0.85).astype(np.float32)


def _synth_munch_fast(dur: float = 1.6, seed: int = 19) -> np.ndarray:
    """Comedic rapid cartoon crunch/nom-nom-nom foley."""
    n = int(max(0.4, dur) * SR)
    out = np.zeros(n, dtype=np.float32)
    rng = np.random.default_rng(seed)
    step = 0.145
    t_cur = 0.02
    idx = 0
    while t_cur < dur - 0.1:
        cn = int(0.11 * SR)
        tt = np.arange(cn, dtype=np.float32) / SR
        # Crispy mid-band crunch + playful pitch pop
        nz = rng.standard_normal(cn).astype(np.float32)
        X = np.fft.rfft(nz)
        freqs = np.fft.rfftfreq(cn, 1.0 / SR)
        bp = np.exp(-0.5 * ((freqs - (1100.0 + (idx % 3) * 280.0)) / 520.0) ** 2)
        crunch = np.fft.irfft(X * bp, cn).astype(np.float32)
        pop_f = 240.0 + (idx % 2) * 70.0 + 140.0 * np.exp(-tt * 35.0)
        pop = np.sin(2 * np.pi * np.cumsum(pop_f) / SR) * 0.35
        env = np.minimum(1.0, tt / 0.008) * np.exp(-tt / 0.032)
        burst = (crunch * 3.5 + pop) * env

        i0 = int(t_cur * SR)
        i1 = min(n, i0 + cn)
        out[i0:i1] += burst[: i1 - i0]
        t_cur += step
        idx += 1

    peak = max(1e-4, float(np.max(np.abs(out))))
    return (out / peak * 0.72).astype(np.float32)


CUSTOM_FOLEY = {
    "stomach_growl": _synth_stomach_growl,
    "munch_fast": _synth_munch_fast,
}


def mix_episode_audio(
    voice_wav: Path,
    sfx_cues: List[Dict[str, Any]],
    duration_sec: float,
    out_mix_wav: Path,
    bgm_name: str = "sneaky_snitch.mp3",
    bgm_level: str = "subtle",
    words: Optional[List[Dict[str, Any]]] = None,
) -> Dict[str, Any]:
    """
    Overlays custom comedic foley (stomach growl / rapid munching) and delegates
    standard SFX + ducked BGM + -14 LUFS mastering to story_audio_mixer.mix_story_audio.
    """
    from src.modules.code_to_video.story_audio_mixer import (
        _load_mono_48k,
        _put_mix,
        mix_story_audio,
    )

    out_mix_wav = Path(out_mix_wav).resolve()
    out_mix_wav.parent.mkdir(parents=True, exist_ok=True)

    std_cues: List[Dict[str, Any]] = []
    custom_cues: List[Dict[str, Any]] = []
    for c in sfx_cues or []:
        ctype = str(c.get("type", "pop")).lower().strip()
        if ctype in CUSTOM_FOLEY:
            custom_cues.append(c)
        else:
            std_cues.append(c)

    bgm_path = MUSIC_DIR / bgm_name if bgm_name else None
    if bgm_path and not bgm_path.exists():
        bgm_path = MUSIC_DIR / "sunny_days.mp3"
    if bgm_path and not bgm_path.exists():
        bgm_path = None

    with tempfile.TemporaryDirectory(prefix="pc_mix_") as td:
        base_mix = Path(td) / "base_mix.wav"
        result = mix_story_audio(
            voice_wav=Path(voice_wav),
            cues=std_cues,
            duration_sec=duration_sec,
            out_mix_wav=base_mix,
            bgm_source_path=bgm_path,
            bgm_level=bgm_level,
            music_style="modern",
            words=words,
        )

        if not custom_cues:
            subprocess.run(["cp", str(base_mix), str(out_mix_wav)], check=True)
            result["out_wav"] = str(out_mix_wav)
            return result

        # Layer custom foley cleanly onto base_mix and re-normalize to -14 LUFS
        mono = _load_mono_48k(base_mix)
        for idx, cc in enumerate(custom_cues):
            ctype = str(cc["type"]).lower().strip()
            dur_c = float(cc.get("dur", 1.2))
            gain_c = float(cc.get("gain", 0.55))
            clip = CUSTOM_FOLEY[ctype](dur=dur_c, seed=31 + idx)
            _put_mix(mono, float(cc.get("t", 0.0)), clip, gain=gain_c * 0.45)

        mono = np.clip(mono, -0.98, 0.98)
        subprocess.run(
            [
                "ffmpeg",
                "-v",
                "error",
                "-y",
                "-f",
                "f32le",
                "-ar",
                str(SR),
                "-ac",
                "1",
                "-i",
                "-",
                "-af",
                "aformat=sample_rates=48000:channel_layouts=stereo,loudnorm=I=-14:TP=-1.2:LRA=9",
                "-ar",
                "48000",
                "-ac",
                "2",
                "-c:a",
                "pcm_s16le",
                str(out_mix_wav),
            ],
            input=mono.astype(np.float32).tobytes(),
            check=True,
            timeout=90,
        )
        result["out_wav"] = str(out_mix_wav)
        result["custom_sfx_placed"] = len(custom_cues)
        return result
