"""
Dynamic Royalty-Free Audio Provider (Openverse Audio API + Local Cache + Auto-Attribution)
========================================================================================
- Fetches fresh, non-repetitive BGM tracks per channel and video mood from Openverse REST API.
- Strictly enforces commercial licensing:
  - Allows CC0 / PDM (Public Domain Mark) -> no attribution required.
  - Allows CC-BY (with `allow_cc_by=True`) -> mandatory automatic YouTube description attribution.
  - HARD BLOCKS NC / ND / SA / unknown licenses (`by-nc`, `by-nd`, `by-nc-nd`, `by-nc-sa`, `by-sa`, `sampling+`).
- Supports channel-scoped anti-repeat history and multi-mood crossfaded mixes for 55s-180s videos.
"""

from __future__ import annotations

import hashlib
import json
import logging
import re
import subprocess
import tempfile
import threading
import time
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import requests

logger = logging.getLogger("dynamic_audio_provider")

BASE_DIR = Path(__file__).resolve().parent.parent
DEFAULT_CACHE_DIR = BASE_DIR / "assets" / "music" / "dynamic_cache"
DEFAULT_HISTORY_FILE = BASE_DIR / "data" / "bgm_usage_history.json"
OPENVERSE_AUDIO_API = "https://api.openverse.org/v1/audio/"
USER_AGENT = "YTOtoVideo-Studio/2.3 (+https://github.com/alienes)"

FREE_LICENSES = {"cc0", "pdm"}
ATTR_LICENSES = {"by"}
BLOCKED_LICENSES = {
    "by-nc",
    "by-nd",
    "by-nc-nd",
    "by-nc-sa",
    "by-sa",
    "nc",
    "nd",
    "sa",
    "sampling+",
    "plus",
}
_SPOKEN_EXCLUSIONS = {
    "speech",
    "voice",
    "podcast",
    "talking",
    "audiobook",
    "lecture",
    "narration",
    "scream",
    "cough",
    "dialogue",
    "spoken",
}
_HISTORY_LOCK = threading.Lock()


def is_license_allowed(license_code: str, allow_cc_by: bool = True) -> Tuple[bool, bool]:
    """
    Validates a track's license for commercial YouTube monetization.
    Returns (allowed, requires_attribution).
    """
    lic = (license_code or "").strip().lower()
    if lic.startswith("cc-"):
        lic = lic[3:]
    elif lic.startswith("cc "):
        lic = lic[3:].strip()
    if not lic or lic in BLOCKED_LICENSES:
        return False, False
    tokens = set(re.split(r"[-_\s/+]+", lic))
    if tokens & {"nc", "nd", "sa", "sampling"}:
        return False, False
    if lic in FREE_LICENSES:
        return True, False
    if lic in ATTR_LICENSES:
        return (True, True) if allow_cc_by else (False, False)
    return False, False


def _credit_identity(c: Dict[str, Any]) -> str:
    tid = str(c.get("track_id") or c.get("id") or "").strip()
    if tid:
        return tid
    return f"{c.get('title', '').strip().lower()}::{c.get('creator', '').strip().lower()}"


def format_bgm_credits_block(credits: List[Dict[str, Any]]) -> str:
    """Formats unique CC-BY credits into a clean YouTube description block."""
    seen: set[str] = set()
    lines: List[str] = []
    for c in credits or []:
        if not isinstance(c, dict) or not c.get("requires_attribution"):
            continue
        ident = _credit_identity(c)
        if not ident or ident in seen:
            continue
        seen.add(ident)
        title = str(c.get("title") or "Untitled Track").strip()
        creator = str(c.get("creator") or "Unknown Artist").strip()
        lic = str(c.get("license") or "by").strip().upper()
        ver = str(c.get("license_version") or "4.0").strip()
        lic_label = f"CC {lic} {ver}".strip() if not lic.startswith("CC") else f"{lic} {ver}".strip()
        lic_url = str(c.get("license_url") or f"https://creativecommons.org/licenses/by/{ver}/").strip()
        landing = str(c.get("foreign_landing_url") or c.get("url") or "").strip()
        src_part = f" | Source: {landing}" if landing else ""
        lines.append(f'• "{title}" by {creator} — {lic_label} ({lic_url}){src_part}')
    if not lines:
        return ""
    return "🎵 Music Credits:\n" + "\n".join(lines)


def format_bgm_attribution(credits: List[Dict[str, Any]]) -> str:
    """Alias for format_bgm_credits_block."""
    return format_bgm_credits_block(credits)


def append_attribution_to_description(description: str, credits: List[Dict[str, Any]]) -> str:
    """
    Idempotently appends required CC-BY credits to a video description.
    Tracks without attribution requirements (CC0/PDM/local) leave description unchanged.
    """
    base = (description or "").strip()
    block = format_bgm_credits_block(credits)
    if not block:
        return description or ""
    if "🎵 Music Credits:" in base:
        existing_lines = set(base.splitlines())
        new_lines = [ln for ln in block.splitlines()[1:] if ln and ln not in existing_lines]
        if not new_lines:
            return base
        return base + "\n" + "\n".join(new_lines)
    if not base:
        return block
    return f"{base}\n\n{block}"


def _build_credit_record(item: Dict[str, Any], requires_attr: bool) -> Dict[str, Any]:
    return {
        "track_id": str(item.get("id") or item.get("track_id") or ""),
        "title": str(item.get("title") or "Untitled").strip(),
        "creator": str(item.get("creator") or "Unknown Artist").strip(),
        "license": str(item.get("license") or "").lower().strip(),
        "license_version": str(item.get("license_version") or "4.0").strip(),
        "license_url": str(item.get("license_url") or "").strip(),
        "foreign_landing_url": str(item.get("foreign_landing_url") or "").strip(),
        "source": str(item.get("source") or item.get("provider") or "openverse").strip(),
        "requires_attribution": bool(requires_attr),
    }


def _probe_audio_duration(path: Path) -> float:
    try:
        out = subprocess.check_output(
            [
                "ffprobe",
                "-v",
                "error",
                "-show_entries",
                "format=duration",
                "-of",
                "default=noprint_wrappers=1:nokey=1",
                str(path),
            ],
            stderr=subprocess.DEVNULL,
            text=True,
            timeout=10,
        ).strip()
        return float(out or 0.0)
    except Exception:
        return 0.0


def _query_openverse_once(
    q_clean: str,
    *,
    allow_cc_by: bool,
    min_duration_ms: int,
    max_results: int,
    req_timeout: Tuple[float, float],
) -> List[Dict[str, Any]]:
    """Executes one Openverse query across CC0/PDM and optional CC-BY batches."""
    collected: List[Dict[str, Any]] = []
    seen_ids: set[str] = set()

    license_batches = ["cc0,pdm"]
    if allow_cc_by:
        license_batches.append("by")

    for lic_batch in license_batches:
        if len(collected) >= max_results:
            break
        param_variants = [
            {"q": q_clean, "license": lic_batch, "page_size": 20, "mature": "false"},
            {"q": q_clean, "license_type": "commercial", "page_size": 20, "mature": "false"},
        ]
        results_raw: List[Dict[str, Any]] = []
        for params in param_variants:
            try:
                resp = requests.get(
                    OPENVERSE_AUDIO_API,
                    params=params,
                    headers={"User-Agent": USER_AGENT, "Accept": "application/json"},
                    timeout=req_timeout,
                )
                if resp.status_code == 200:
                    results_raw = (resp.json() or {}).get("results") or []
                    break
                logger.debug(f"[OPENVERSE] Query '{q_clean}' HTTP {resp.status_code} (params={params})")
            except Exception as req_err:
                logger.debug(f"[OPENVERSE] Query '{q_clean}' failed: {req_err}")
                continue

        for item in results_raw:
            tid = str(item.get("id") or "").strip()
            url = str(item.get("url") or "").strip()
            if not tid or tid in seen_ids or not url.startswith(("http://", "https://")):
                continue
            allowed, req_attr = is_license_allowed(str(item.get("license") or ""), allow_cc_by=allow_cc_by)
            if not allowed:
                continue
            dur_ms = int(item.get("duration") or 0)
            if dur_ms < int(min_duration_ms):
                continue
            title_low = str(item.get("title") or "").lower()
            tags_low = {str(t.get("name") or t).lower() for t in (item.get("tags") or []) if t}
            if (tags_low & _SPOKEN_EXCLUSIONS) or any(w in title_low for w in ("podcast", "interview", "speech only")):
                continue

            seen_ids.add(tid)
            entry = dict(item)
            entry["requires_attribution"] = req_attr
            entry["credit_record"] = _build_credit_record(item, req_attr)
            collected.append(entry)
            if len(collected) >= max_results:
                break

        if lic_batch == "cc0,pdm" and len(collected) >= 3:
            break

    return collected


def search_openverse_audio(
    query: str,
    *,
    allow_cc_by: bool = True,
    min_duration_ms: int = 25000,
    max_results: int = 12,
    timeout: int = 8,
) -> List[Dict[str, Any]]:
    """
    Searches Openverse Audio REST API for commercial-safe tracks matching `query`.
    Prioritizes CC0/PDM first, then falls back to CC-BY (`allow_cc_by=True`),
    relaxing multi-word AND queries automatically if initial search returns 0 tracks.
    Never returns NC / ND / SA licensed or spoken-word files.
    """
    q_clean = re.sub(r"\s+", " ", (query or "").strip())
    if not q_clean:
        return []

    words = q_clean.split()
    candidate_queries = [q_clean]
    if len(words) >= 3:
        candidate_queries.append(" ".join(words[-2:]))
    if len(words) >= 2:
        candidate_queries.append(words[-1])

    req_timeout = (min(4.0, float(timeout)), float(timeout))
    seen_q: set[str] = set()
    for q_try in candidate_queries:
        if q_try in seen_q:
            continue
        seen_q.add(q_try)
        found = _query_openverse_once(
            q_try,
            allow_cc_by=allow_cc_by,
            min_duration_ms=min_duration_ms,
            max_results=max_results,
            req_timeout=req_timeout,
        )
        if found:
            return found

    return []


def download_and_cache_track(
    item: Dict[str, Any],
    cache_dir: Optional[Path] = None,
    timeout: int = 20,
) -> Optional[Path]:
    """Downloads an Openverse audio track to local disk cache, validates duration, and stores `.meta.json`."""
    cdir = Path(cache_dir or DEFAULT_CACHE_DIR).resolve()
    cdir.mkdir(parents=True, exist_ok=True)
    tid = re.sub(r"[^a-zA-Z0-9_-]", "_", str(item.get("id") or hashlib.sha1(str(item.get("url", "")).encode()).hexdigest()[:12]))
    target_mp3 = cdir / f"ov_{tid}.mp3"
    meta_json = cdir / f"ov_{tid}.meta.json"
    credit = item.get("credit_record") or _build_credit_record(item, bool(item.get("requires_attribution")))

    if target_mp3.exists() and target_mp3.stat().st_size > 16384:
        if not meta_json.exists():
            meta_json.write_text(json.dumps(credit, ensure_ascii=False, indent=2), encoding="utf-8")
        return target_mp3

    url = str(item.get("url") or "").strip()
    if not url:
        return None

    connect_t = min(5.0, float(timeout))
    read_t = min(8.0, float(timeout))
    max_read_sec = min(20.0, float(timeout))
    max_bytes = 20 * 1024 * 1024

    try:
        with requests.get(
            url,
            headers={"User-Agent": USER_AGENT},
            timeout=(connect_t, read_t),
            stream=True,
        ) as resp:
            if resp.status_code != 200:
                return None
            raw_ext = "." + str(item.get("filetype") or "mp3").lower().lstrip(".").replace("mp32", "mp3")
            if raw_ext not in (".mp3", ".wav", ".ogg", ".flac", ".m4a"):
                raw_ext = ".mp3"
            deadline = time.monotonic() + max_read_sec
            total_bytes = 0
            with tempfile.TemporaryDirectory(prefix="ov_dl_") as td:
                raw_path = Path(td) / f"raw{raw_ext}"
                with open(raw_path, "wb") as fh:
                    for chunk in resp.iter_content(chunk_size=32768):
                        if time.monotonic() > deadline:
                            logger.debug(f"[OPENVERSE] Stream read deadline exceeded ({max_read_sec:.1f}s) for {url}")
                            return None
                        if chunk:
                            total_bytes += len(chunk)
                            if total_bytes > max_bytes:
                                logger.debug(f"[OPENVERSE] Stream exceeded 20MB cap for {url}")
                                return None
                            fh.write(chunk)
                if not raw_path.exists() or raw_path.stat().st_size < 16384:
                    return None
                dur = _probe_audio_duration(raw_path)
                if dur < 12.0:
                    return None
                if raw_ext == ".mp3":
                    target_mp3.write_bytes(raw_path.read_bytes())
                else:
                    subprocess.run(
                        [
                            "ffmpeg",
                            "-y",
                            "-v",
                            "error",
                            "-i",
                            str(raw_path),
                            "-vn",
                            "-c:a",
                            "libmp3lame",
                            "-b:a",
                            "192k",
                            str(target_mp3),
                        ],
                        check=True,
                        timeout=30,
                    )
        if target_mp3.exists() and target_mp3.stat().st_size > 16384:
            meta_json.write_text(json.dumps(credit, ensure_ascii=False, indent=2), encoding="utf-8")
            return target_mp3
    except Exception as exc:
        logger.debug(f"[OPENVERSE] Download failed for {url}: {exc}")
        target_mp3.unlink(missing_ok=True)
    return None


def load_bgm_history(history_file: Optional[Path] = None) -> Dict[str, List[str]]:
    hf = Path(history_file or DEFAULT_HISTORY_FILE)
    with _HISTORY_LOCK:
        if not hf.exists():
            return {}
        try:
            data = json.loads(hf.read_text(encoding="utf-8"))
            return data if isinstance(data, dict) else {}
        except Exception:
            return {}


def record_bgm_usage(
    channel_id: str,
    track_ids: List[str],
    history_file: Optional[Path] = None,
    max_keep: int = 15,
) -> None:
    if not channel_id or not track_ids:
        return
    hf = Path(history_file or DEFAULT_HISTORY_FILE)
    hf.parent.mkdir(parents=True, exist_ok=True)
    with _HISTORY_LOCK:
        try:
            data = json.loads(hf.read_text(encoding="utf-8")) if hf.exists() else {}
            if not isinstance(data, dict):
                data = {}
        except Exception:
            data = {}
        prev = list(data.get(channel_id) or [])
        for tid in track_ids:
            if tid:
                prev = [x for x in prev if x != tid]
                prev.append(str(tid))
        data[channel_id] = prev[-max_keep:]
        hf.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")


def infer_mood_queries(
    topic: str = "",
    title: str = "",
    category: str = "story",
    duration_sec: float = 30.0,
) -> List[Dict[str, str]]:
    """
    Infers 1 (short video) or 2-3 (55s..180s multi-mood video) English search queries
    from channel category + Turkish/English topic hints.
    """
    cat = (category or "story").lower().strip()
    txt = f"{title} {topic}".lower()

    if cat == "basketball_analysis":
        base_q = ["hip hop beat", "epic orchestral", "electronic beat"]
    elif cat == "aviation":
        base_q = ["dark ambient", "suspense", "documentary"]
    elif cat == "crayon_combat":
        base_q = ["cinematic drums", "suspense", "epic orchestral"]
    elif cat in ("what_if", "whatif", "ya_soyle_olsaydi", "alternate_history"):
        if any(k in txt for k in ("fatih", "osmanlı", "ottoman", "sultan", "roma", "rome", "empire", "tarih", "history", "1481", "fetih", "savaş")):
            base_q = ["epic historical orchestral", "cinematic suspense", "documentary"]
        elif any(k in txt for k in ("matrix", "simülasyon", "simulation", "işlem gücü", "compute", "quantum", "kuantum", "ai")):
            base_q = ["sci fi dark ambient", "cinematic synth", "suspense"]
        else:
            base_q = ["cinematic mystery", "documentary suspense", "orchestral"]
    elif cat == "space":
        base_q = ["space ambient", "sci fi", "ambient"]
    elif cat == "travel":
        base_q = ["acoustic guitar", "uplifting", "chill"]
    elif cat == "reddit_stories":
        base_q = ["lofi", "dark ambient", "piano"]
    elif cat == "whatsapp_stories":
        base_q = ["playful", "acoustic", "groove"]
    elif cat in ("comedy", "gaming"):
        if any(k in txt for k in ("gta", "heist", "car", "street", "police", "store", "soda", "rob", "cash", "driving")):
            base_q = ["funk hip hop beat", "west coast hip hop instrumental", "groove beat"]
        elif any(k in txt for k in ("silksong", "elden", "fantasy", "medieval", "sword", "boss", "knight", "hollow")):
            base_q = ["epic fantasy orchestral", "adventure orchestral", "dark orchestral"]
        elif any(k in txt for k in ("minecraft", "couch", "girlfriend", "chill", "cozy", "logic", "bedroom", "living room")):
            base_q = ["lofi chill hip hop", "chillhop beat", "playful jazz"]
        elif any(k in txt for k in ("doom", "laser", "explosion", "shooter", "superhero", "action", "fps", "cyberpunk")):
            base_q = ["electronic rock", "synthwave action", "cyberpunk beat"]
        else:
            base_q = ["funky groove", "upbeat funk instrumental", "playful hip hop"]
    else:
        # Story & Fairytale: detect specific sub-mood from Turkish/English keywords
        if any(k in txt for k in ("savaş", "kale", "sultan", "gemi", "fetih", "destan", "war", "siege", "battle", "medieval")):
            base_q = ["medieval", "epic drums", "orchestral"]
        elif any(k in txt for k in ("bulut", "yıldız", "masal", "rüya", "fener", "peri", "star", "dream", "cloud", "fairy")):
            base_q = ["mystery ambient", "fantasy", "orchestral"]
        elif any(k in txt for k in ("korku", "karanlık", "gizem", "lanet", "hayalet", "mezar", "horror", "ghost", "dark")):
            base_q = ["dark ambient", "suspense", "mystery ambient"]
        elif any(k in txt for k in ("iq", "beyin", "zeka", "bilim", "gelecek", "yapay zeka", "ai")):
            base_q = ["electronic", "cinematic", "synthwave"]
        else:
            base_q = ["cinematic", "piano", "orchestral"]

    if float(duration_sec or 30.0) < 55.0:
        return [{"phase": "full", "query": base_q[0]}]
    if float(duration_sec or 30.0) < 110.0:
        return [{"phase": "opening", "query": base_q[0]}, {"phase": "climax", "query": base_q[1]}]
    return [
        {"phase": "opening", "query": base_q[0]},
        {"phase": "rising", "query": base_q[1]},
        {"phase": "climax", "query": base_q[2]},
    ]


def compile_multi_mood_bgm(
    track_paths: List[Path],
    total_duration_sec: float,
    out_wav: Path,
    crossfade_sec: float = 1.5,
) -> Optional[Path]:
    """Crossfades 2-3 distinct mood tracks smoothly across `total_duration_sec`."""
    valid = [Path(p).resolve() for p in track_paths if p and Path(p).exists() and Path(p).stat().st_size > 1024]
    if not valid:
        return None
    if len(valid) == 1:
        return valid[0]

    out_wav = Path(out_wav).resolve()
    out_wav.parent.mkdir(parents=True, exist_ok=True)
    dur_total = max(6.0, float(total_duration_sec or 60.0))
    n_seg = len(valid)
    seg_dur = dur_total / n_seg
    fade_s = min(float(crossfade_sec), max(0.5, seg_dur * 0.25))

    inputs: List[str] = []
    filters: List[str] = []
    for i, tp in enumerate(valid):
        extra = fade_s if i < n_seg - 1 else 0.0
        clip_d = round(seg_dur + extra + 0.2, 3)
        inputs.extend(["-stream_loop", "-1", "-t", f"{clip_d:.3f}", "-i", str(tp)])
        filters.append(f"[{i}:a]aformat=sample_rates=48000:channel_layouts=stereo[a{i}]")

    cur_label = "[a0]"
    for i in range(1, n_seg):
        nxt_label = f"[a{i}]"
        out_label = "[aout]" if i == n_seg - 1 else f"[m{i}]"
        filters.append(f"{cur_label}{nxt_label}acrossfade=d={fade_s:.2f}:c1=tri:c2=tri{out_label}")
        cur_label = out_label

    cmd = [
        "ffmpeg",
        "-y",
        "-v",
        "error",
        *inputs,
        "-filter_complex",
        ";".join(filters),
        "-map",
        cur_label,
        "-t",
        f"{dur_total:.3f}",
        "-c:a",
        "pcm_s16le",
        str(out_wav),
    ]
    try:
        subprocess.run(cmd, check=True, timeout=60)
        if out_wav.exists() and out_wav.stat().st_size > 4096:
            return out_wav
    except Exception as exc:
        logger.warning(f"[DYNAMIC-BGM] Crossfade compilation failed, falling back to first track: {exc}")
        return valid[0]
    return valid[0]


def _local_fallback_rotation(
    category: str,
    recent_ids: set[str],
    base_dir: Path,
) -> Optional[Path]:
    music_dir = base_dir / "assets" / "music"
    if not music_dir.exists():
        return None
    preferred_map = {
        "story": ["lofi_storyteller.mp3", "borderless.mp3", "dramatic_suspense.mp3", "desert_caravan.mp3"],
        "basketball_analysis": ["underworld.mp3", "schizo.mp3", "timeturner.mp3"],
        "aviation": ["dramatic_suspense.mp3", "borderless.mp3", "timeturner.mp3", "underworld.mp3"],
        "crayon_combat": ["dramatic_suspense.mp3", "sneaky_snitch.mp3", "underworld.mp3", "timeturner.mp3"],
        "what_if": ["dramatic_suspense.mp3", "timeturner.mp3", "borderless.mp3", "space_walk.mp3"],
        "space": ["space_walk.mp3", "borderless.mp3"],
        "travel": ["sunny_days.mp3", "desert_caravan.mp3"],
        "reddit_stories": ["reddit_official_bgm.mp3", "lofi_storyteller.mp3", "dramatic_suspense.mp3"],
        "whatsapp_stories": ["sneaky_snitch.mp3", "sunny_days.mp3"],
        "comedy": ["sunny_days.mp3", "underworld.mp3", "lofi_storyteller.mp3", "borderless.mp3", "schizo.mp3"],
        "gaming": ["underworld.mp3", "schizo.mp3", "space_walk.mp3", "borderless.mp3", "sunny_days.mp3"],
    }
    ordered_names = preferred_map.get(category, []) + sorted(p.name for p in music_dir.glob("*.mp3"))
    # Include cached Openverse tracks too so offline rotation stays varied
    cache_dir = music_dir / "dynamic_cache"
    cache_tracks = sorted(cache_dir.glob("ov_*.mp3")) if cache_dir.exists() else []
    seen: set[str] = set()
    candidates: List[Path] = []
    for name in ordered_names:
        if name in seen:
            continue
        seen.add(name)
        p = music_dir / name
        if p.exists() and p.stat().st_size > 10240:
            candidates.append(p)
    for cp in cache_tracks:
        if cp.exists() and cp.stat().st_size > 10240:
            candidates.append(cp)
    for c in candidates:
        if f"local:{c.stem}" not in recent_ids and c.stem not in recent_ids:
            return c
    return candidates[0] if candidates else None


def resolve_dynamic_bgm_package(
    *,
    topic: str = "",
    title: str = "",
    category: str = "story",
    channel_id: str = "default",
    duration_sec: float = 30.0,
    work_dir: Optional[Path] = None,
    base_dir: Optional[Path] = None,
    allow_cc_by: bool = True,
    prefer_multi_mood: bool = True,
) -> Dict[str, Any]:
    """
    End-to-end dynamic BGM resolution with:
    1. Category + topic mood query inference (1-3 phases for multi-mood)
    2. Live Openverse commercial-safe search (CC0/PDM prioritized, CC-BY auto-credited, NC/ND blocked)
    3. Channel-scoped anti-repeat history (`data/bgm_usage_history.json`)
    4. Multi-mood crossfade compilation for longer videos (>= 55s)
    5. Graceful offline rotation using dynamic_cache or local `assets/music/`
    """
    root = Path(base_dir or BASE_DIR).resolve()
    cache_dir = root / "assets" / "music" / "dynamic_cache"
    history_file = root / "data" / "bgm_usage_history.json"
    history = load_bgm_history(history_file)
    recent_ids = set(history.get(channel_id or "default") or [])

    phases = infer_mood_queries(topic=topic, title=title, category=category, duration_sec=duration_sec)
    if not prefer_multi_mood:
        phases = phases[:1]

    selected_paths: List[Path] = []
    selected_credits: List[Dict[str, Any]] = []
    selected_ids: List[str] = []
    picked_this_run: set[str] = set()

    for ph in phases:
        items = search_openverse_audio(
            ph["query"],
            allow_cc_by=allow_cc_by,
            min_duration_ms=25000,
            max_results=12,
        )
        # Prefer unseen by this channel & unseen in earlier phases of this video,
        # favoring compact 25s-180s tracks ahead of giant 10-minute files for fast download.
        unseen_items = [
            it for it in items
            if str(it.get("id")) not in recent_ids and str(it.get("id")) not in picked_this_run
        ]
        seen_fallback = [
            it for it in items
            if str(it.get("id")) not in picked_this_run and str(it.get("id")) in recent_ids
        ]
        ordered_items = sorted(
            unseen_items,
            key=lambda it: 0 if 25000 <= int(it.get("duration") or 0) <= 180000 else 1,
        ) + sorted(
            seen_fallback,
            key=lambda it: 0 if 25000 <= int(it.get("duration") or 0) <= 180000 else 1,
        )

        chosen_path: Optional[Path] = None
        chosen_item: Optional[Dict[str, Any]] = None
        for cand in ordered_items[:3]:
            dl = download_and_cache_track(cand, cache_dir=cache_dir, timeout=20)
            if dl and dl.exists():
                chosen_path = dl
                chosen_item = cand
                break

        if chosen_path and chosen_item:
            tid = str(chosen_item.get("id") or chosen_path.stem)
            picked_this_run.add(tid)
            selected_ids.append(tid)
            selected_paths.append(chosen_path)
            selected_credits.append(chosen_item.get("credit_record") or _build_credit_record(chosen_item, bool(chosen_item.get("requires_attribution"))))

    # Offline cache fallback before static rotation
    if not selected_paths and cache_dir.exists():
        for mp3 in sorted(cache_dir.glob("ov_*.mp3")):
            meta_f = mp3.with_suffix(".meta.json")
            meta = {}
            if meta_f.exists():
                try:
                    meta = json.loads(meta_f.read_text(encoding="utf-8"))
                except Exception:
                    meta = {}
            tid = str(meta.get("track_id") or mp3.stem)
            if tid not in recent_ids and (allow_cc_by or not meta.get("requires_attribution")):
                selected_paths.append(mp3)
                selected_ids.append(tid)
                if meta:
                    selected_credits.append(meta)
                break

    if not selected_paths:
        local_p = _local_fallback_rotation(category=category, recent_ids=recent_ids, base_dir=root)
        if local_p:
            lid = f"local:{local_p.stem}"
            record_bgm_usage(channel_id, [lid], history_file=history_file)
            return {
                "path": local_p,
                "track_id": local_p.stem,
                "track_title": local_p.stem.replace("_", " ").title(),
                "source": "local_rotation",
                "credits": [],
                "attribution_text": "",
                "multi_mood": False,
            }
        return {
            "path": None,
            "track_id": "",
            "track_title": "",
            "source": "none",
            "credits": [],
            "attribution_text": "",
            "multi_mood": False,
        }

    final_path = selected_paths[0]
    is_multi = False
    if len(selected_paths) >= 2 and float(duration_sec or 0.0) >= 55.0:
        mix_dir = Path(work_dir).resolve() if work_dir else cache_dir
        mix_out = mix_dir / f"dynamic_bgm_mix_{channel_id}_{abs(hash(tuple(selected_ids))) % 100000}.wav"
        compiled = compile_multi_mood_bgm(selected_paths, total_duration_sec=duration_sec, out_wav=mix_out)
        if compiled and compiled.exists():
            final_path = compiled
            is_multi = len(selected_paths) >= 2 and final_path == mix_out

    record_bgm_usage(channel_id, selected_ids, history_file=history_file)
    attr_text = format_bgm_credits_block(selected_credits)
    titles = [c.get("title") or "Openverse Track" for c in selected_credits]

    return {
        "path": final_path,
        "track_id": selected_ids[0] if selected_ids else final_path.stem,
        "track_title": " + ".join(titles[:3]),
        "source": "openverse_api",
        "credits": selected_credits,
        "attribution_text": attr_text,
        "multi_mood": is_multi,
    }
