"""
Safe CPU-only Earshot Foley & Scene Ambience Bridge
===================================================
Uses ONLY the MIT core `earshot.make` synthesis library (CPU-only, offline, zero network/LLM/MCP).
Renders public-domain learned ambience beds & foley SFX with persistent disk caching.
Gracefully degrades to None if `earshot` is unavailable.
"""

from __future__ import annotations

import hashlib
import logging
import re
from pathlib import Path
from typing import Dict, Optional

logger = logging.getLogger("earshot_sfx_bridge")

BASE_DIR = Path(__file__).resolve().parent.parent
DEFAULT_CACHE_DIR = BASE_DIR / "assets" / "sfx" / "earshot_cache"

FOLEY_CUE_PROMPTS: Dict[str, str] = {
    "whoosh": "fast cinematic cloth air whoosh",
    "whoosh_fast": "short crisp air whoosh",
    "pop": "soft wooden bubble pop",
    "ping": "gentle bright chime bell",
    "impact": "deep theatrical drum thud",
    "boom": "low resonant sub boom",
    "shimmer": "magical shimmering wind chime",
    "footsteps": "two soft footsteps on wooden floor",
    "door_creak": "old wooden door opening creak",
    "page_turn": "paper book page turn",
    "thunder": "distant rolling storm thunder",
    "war_drum": "deep epic war drum hit",
    "wind": "short dramatic wind gust",
    "click": "subtle crisp mechanical click",
}


def is_earshot_available() -> bool:
    try:
        from earshot.make import make as _mk  # noqa: F401
        return True
    except Exception:
        return False


def _slug(text: str) -> str:
    clean = re.sub(r"[^a-z0-9]+", "_", (text or "").lower()).strip("_")[:48]
    h = hashlib.sha1((text or "").encode("utf-8")).hexdigest()[:8]
    return f"{clean or 'sound'}_{h}"


def synthesize_ambience_bed(
    prompt: str,
    duration_sec: float = 16.0,
    cache_dir: Optional[Path] = None,
) -> Optional[Path]:
    """
    Synthesizes (or retrieves cached) a seamless CPU-generated public-domain ambience bed WAV.
    """
    if not prompt or not is_earshot_available():
        return None
    cdir = Path(cache_dir or DEFAULT_CACHE_DIR).resolve()
    cdir.mkdir(parents=True, exist_ok=True)
    target = cdir / f"amb_{_slug(prompt)}.wav"
    if target.exists() and target.stat().st_size > 8192:
        return target

    try:
        from earshot.make import make as earshot_make
        clip_dur = min(20.0, max(8.0, float(duration_sec or 14.0)))
        earshot_make(prompt, out=str(target), dur=clip_dur, lufs=-24.0, loop=True)
        if target.exists() and target.stat().st_size > 8192:
            return target
    except Exception as exc:
        logger.debug(f"[EARSHOT] Ambience synthesis failed for '{prompt}': {exc}")
        target.unlink(missing_ok=True)
    return None


def synthesize_foley_sfx(
    cue_type: str,
    prompt_hint: Optional[str] = None,
    cache_dir: Optional[Path] = None,
) -> Optional[Path]:
    """
    Synthesizes (or retrieves cached) a single Foley SFX WAV matching `cue_type`.
    """
    if not is_earshot_available():
        return None
    key = (cue_type or "whoosh").lower().strip()
    want = (prompt_hint or "").strip() or FOLEY_CUE_PROMPTS.get(key)
    if not want:
        return None

    cdir = Path(cache_dir or DEFAULT_CACHE_DIR).resolve()
    cdir.mkdir(parents=True, exist_ok=True)
    target = cdir / f"sfx_{_slug(f'{key}:{want}')}.wav"
    if target.exists() and target.stat().st_size > 2048:
        return target

    try:
        from earshot.make import make as earshot_make
        earshot_make(want, out=str(target), lufs=-16.0)
        if target.exists() and target.stat().st_size > 2048:
            return target
    except Exception as exc:
        logger.debug(f"[EARSHOT] Foley synthesis failed for '{key}' ({want}): {exc}")
        target.unlink(missing_ok=True)
    return None
