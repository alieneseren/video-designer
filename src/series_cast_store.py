"""
series_cast_store.py
====================
1) Temiz (yasaksız) ses klon kataloğunu cinsiyet/aksan/melez bilgisiyle sağlar.
2) Devam eden seriler için karakter -> klon ses eşleştirmelerini kalıcı olarak
   saklar (`data/series_voice_casts.json`), böylece sonraki bölümlerde aynı
   karakterler otomatik kilitlenir ve yalnızca yeni karakterler için soru sorulur.
"""

from __future__ import annotations

import json
import re
import threading
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional

try:
    from src.voice_clone_manager import (
        BANNED_CLONE_IDS,
        BLOCKED_COPYRIGHT_CLONE_IDS,
        VoiceCloneManager,
    )
except ImportError:
    from voice_clone_manager import (
        BANNED_CLONE_IDS,
        BLOCKED_COPYRIGHT_CLONE_IDS,
        VoiceCloneManager,
    )

BASE_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = BASE_DIR / "data"
SERIES_CASTS_FILE = DATA_DIR / "series_voice_casts.json"

_LOCK = threading.Lock()

ALL_EXCLUDED_CLONE_IDS = set(BANNED_CLONE_IDS) | set(BLOCKED_COPYRIGHT_CLONE_IDS)

# Kullanıcı tarafından onaylanmış temiz Türkçe ve melez ses öncelik sıraları
PREFERRED_MALE_CLONE_ORDER = [
    "vc_1796243800",      # Yapildi 1 (Ana TR erkek)
    "vc_1796243880",      # Erkek_2
    "vc_1796244111",      # Erkek_4 (Otoriter / Anlatıcı)
    "vc_1796244160",      # Erkek_5 (Olgun / Tecrübeli)
    "vc_hybrid_tr_m1",
    "vc_hybrid_tr_m2",
    "vc_hybrid_tr_m3",
    "vc_hybrid_tr_m4",
    "vc_hybrid_tr_m5",
    "vc_hybrid_tr_m6",
    "vc_hybrid_tr_m7",
    "vc_story_cast_male_warm",
    "vc_story_cast_male_deep",
    "vc_story_cast_elder_bass",
    "vc_1792006785",
]

PREFERRED_FEMALE_CLONE_ORDER = [
    "vc_1796157431",      # kadin-1 (Ana TR kadın)
    "vc_1796157884",      # kadin-3 (İkinci TR kadın)
    "vc_hybrid_tr_f1",
    "vc_hybrid_tr_f2",
    "vc_hybrid_tr_f3",
    "vc_story_cast_female_young",
    "vc_story_cast_female_warm",
    "vc_1796157722",      # kadin-2 (Yabancı aksanlı TR / EN kadın)
]

FOREIGN_ACCENT_FEMALE_IDS = {"vc_1796157722"}

# Yalnızca "Klasörden Stickman & 3D" bölümünde yasaktan muaf tutulan klonlar (Yeni Kayıt 3).
FOLDER_STUDIO_EXTRA_CLONE_IDS = frozenset({"vc_1792868444"})

_TR_ASCII_MAP = str.maketrans("çğıöşüÇĞİÖŞÜ", "cgiosuCGIOSU")


def slugify_series(name: str) -> str:
    raw = (name or "").strip().translate(_TR_ASCII_MAP).lower()
    slug = re.sub(r"[^a-z0-9]+", "-", raw).strip("-")
    return slug or "genel-seri"


def infer_clone_gender(clone: Dict[str, Any]) -> str:
    explicit = str(clone.get("gender") or "").strip().lower()
    if explicit in ("male", "erkek", "m"):
        return "male"
    if explicit in ("female", "kadin", "kadın", "f"):
        return "female"
    tags = [str(t).lower() for t in (clone.get("tags") or [])]
    if any(t in ("female", "lead_female", "secondary_female", "en_native", "foreign_accent_tr") for t in tags):
        return "female"
    if any(t in ("male", "hero_lead", "antagonist_rival", "authority", "elder_warm") for t in tags):
        return "male"
    hay = f"{clone.get('id', '')} {clone.get('name', '')} {clone.get('description', '')}".lower()
    if any(tok in hay for tok in ("kadin", "kadın", "female", "woman", "girl", "f1", "f2", "f3")):
        return "female"
    return "male"


def infer_clone_accent(clone: Dict[str, Any]) -> str:
    cid = str(clone.get("id") or "")
    tags = [str(t).lower() for t in (clone.get("tags") or [])]
    if cid in FOREIGN_ACCENT_FEMALE_IDS or "foreign_accent_tr" in tags:
        return "foreign_tr_en"
    return "tr_native"


def normalize_clean_clone(clone: Dict[str, Any], include_ids=None) -> Optional[Dict[str, Any]]:
    cid = str(clone.get("id") or "").strip()
    if not cid or (cid in ALL_EXCLUDED_CLONE_IDS and cid not in (include_ids or ())):
        return None
    prompt_avail = clone.get("voice_prompt_available")
    if prompt_avail is None:
        prompt_avail = any(
            p and Path(str(p)).is_file()
            for p in (clone.get("voice_pt_path"), clone.get("voice_wav_path"))
        )
    gender = infer_clone_gender(clone)
    accent = infer_clone_accent(clone)
    preview_path = str(clone.get("preview_audio_path") or clone.get("preview_wav_path") or "")
    has_preview = bool(preview_path and Path(preview_path).is_file())
    return {
        "id": cid,
        "name": str(clone.get("name") or cid),
        "description": str(clone.get("description") or ""),
        "gender": gender,
        "accent": accent,
        "is_hybrid": bool(clone.get("is_hybrid") or cid.startswith("vc_hybrid_")),
        "tags": list(clone.get("tags") or [gender]),
        "note": str(clone.get("note") or ""),
        "voice_prompt_available": bool(prompt_avail),
        "available": bool(prompt_avail),
        "has_preview": has_preview,
        "preview_url": f"/api/voice-clones/{cid}/preview" if has_preview else "",
        "voice_pt_path": clone.get("voice_pt_path"),
        "voice_wav_path": clone.get("voice_wav_path"),
    }


def _sort_clean_clones(items: List[Dict[str, Any]], preferred_order: List[str]) -> List[Dict[str, Any]]:
    rank = {cid: idx for idx, cid in enumerate(preferred_order)}
    return sorted(
        items,
        key=lambda c: (
            0 if c["available"] else 1,
            rank.get(c["id"], 999),
            c["name"].lower(),
        ),
    )


def get_clean_voice_catalog(clones: Optional[List[Dict[str, Any]]] = None, include_ids=None) -> Dict[str, Any]:
    if clones is None:
        clones = VoiceCloneManager().list_clones()

    normalized: List[Dict[str, Any]] = []
    seen_ids = set()
    for raw in clones or []:
        item = normalize_clean_clone(raw, include_ids)
        if not item or item["id"] in seen_ids:
            continue
        seen_ids.add(item["id"])
        normalized.append(item)

    male = _sort_clean_clones(
        [c for c in normalized if c["gender"] == "male"],
        list(include_ids or ()) + PREFERRED_MALE_CLONE_ORDER,
    )
    female = _sort_clean_clones(
        [c for c in normalized if c["gender"] == "female"],
        PREFERRED_FEMALE_CLONE_ORDER,
    )
    foreign_female = [c for c in female if c["accent"] == "foreign_tr_en"]
    all_sorted = male + female

    return {
        "all": all_sorted,
        "male": male,
        "female": female,
        "foreign_female": foreign_female,
        "excluded_ids": sorted(ALL_EXCLUDED_CLONE_IDS),
    }


def _read_store(store_file: Path = SERIES_CASTS_FILE) -> Dict[str, Any]:
    if not store_file.is_file():
        return {"series": {}}
    try:
        data = json.loads(store_file.read_text(encoding="utf-8"))
        if isinstance(data, dict) and isinstance(data.get("series"), dict):
            return data
    except Exception:
        pass
    return {"series": {}}


def _write_store(data: Dict[str, Any], store_file: Path = SERIES_CASTS_FILE) -> None:
    store_file.parent.mkdir(parents=True, exist_ok=True)
    tmp = store_file.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    tmp.replace(store_file)


def _series_key(channel_id: str, series_slug: str) -> str:
    ch = (channel_id or "default").strip() or "default"
    sl = slugify_series(series_slug)
    return f"{ch}::{sl}"


def list_series_casts(
    channel_id: Optional[str] = None,
    store_file: Path = SERIES_CASTS_FILE,
) -> List[Dict[str, Any]]:
    with _LOCK:
        store = _read_store(store_file)
        items = list(store.get("series", {}).values())
    if channel_id:
        items = [it for it in items if str(it.get("channel_id") or "") == str(channel_id)]
    return sorted(items, key=lambda it: str(it.get("updated_at") or ""), reverse=True)


def get_series_cast(
    channel_id: str,
    series_slug: str,
    store_file: Path = SERIES_CASTS_FILE,
) -> Optional[Dict[str, Any]]:
    if not series_slug:
        return None
    key = _series_key(channel_id, series_slug)
    with _LOCK:
        store = _read_store(store_file)
        record = store.get("series", {}).get(key)
        if record:
            return dict(record)
        # Fallback: kanal bağımsız aynı slug eşleşmesi varsa dön
        sl = slugify_series(series_slug)
        for item in store.get("series", {}).values():
            if item.get("series_slug") == sl:
                return dict(item)
    return None


def save_series_cast(
    channel_id: str,
    series_slug: str,
    series_title: str,
    voice_map: Dict[str, str],
    character_meta: Optional[Dict[str, Dict[str, Any]]] = None,
    store_file: Path = SERIES_CASTS_FILE,
    include_ids=None,
) -> Dict[str, Any]:
    clean_slug = slugify_series(series_slug or series_title)
    clean_title = (series_title or clean_slug).strip()
    ch = (channel_id or "default").strip() or "default"
    key = _series_key(ch, clean_slug)
    now = datetime.now().isoformat(timespec="seconds")

    filtered_map: Dict[str, str] = {}
    for sp, cid in (voice_map or {}).items():
        sp_clean = str(sp or "").strip()
        cid_clean = str(cid or "").strip()
        if sp_clean and cid_clean and (cid_clean not in ALL_EXCLUDED_CLONE_IDS or cid_clean in (include_ids or ())):
            filtered_map[sp_clean] = cid_clean

    with _LOCK:
        store = _read_store(store_file)
        existing = store["series"].get(key) or {}
        merged_map = dict(existing.get("voice_map") or {})
        merged_map.update(filtered_map)

        merged_meta = dict(existing.get("character_meta") or {})
        for sp, meta in (character_meta or {}).items():
            if isinstance(meta, dict):
                merged_meta[str(sp)] = meta

        record = {
            "channel_id": ch,
            "series_slug": clean_slug,
            "series_title": clean_title,
            "voice_map": merged_map,
            "character_meta": merged_meta,
            "episode_count": int(existing.get("episode_count") or 0) + 1,
            "created_at": existing.get("created_at") or now,
            "updated_at": now,
        }
        store["series"][key] = record
        _write_store(store, store_file)
        return dict(record)


def delete_series_cast(
    channel_id: str,
    series_slug: str,
    store_file: Path = SERIES_CASTS_FILE,
) -> bool:
    key = _series_key(channel_id, series_slug)
    with _LOCK:
        store = _read_store(store_file)
        if key in store.get("series", {}):
            del store["series"][key]
            _write_store(store, store_file)
            return True
    return False
