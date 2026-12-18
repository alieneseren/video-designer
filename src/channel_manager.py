"""
channel_manager.py
Birden fazla kanalın yapılandırmasını yönetir.
channels.json dosyasını okur/yazar.
"""

from __future__ import annotations
import json
import re
from pathlib import Path
from datetime import datetime


_PROJ_ROOT = Path(__file__).resolve().parent.parent
DEFAULT_CHANNELS_FILE = str(_PROJ_ROOT / "config" / "channels.json")


# Kanal başına ayarlanabilen edit alanları ve varsayılanları
DEFAULT_EDIT_OPTIONS = {
    "subtitle_preset": None,        # None → global settings'ten al
    "subtitle_animation": None,
    "bgm_path": None,
    "bgm_volume": None,
    "watermark_path": None,
    "watermark_text": None,
    "watermark_position": None,
    "intro_clip_path": None,
    "outro_clip_path": None,
    "kenburns_intensity": None,
    "transition_dur": None,
    "video_duration": None,
    "censor_faces": None,
    "auto_editor": None,
    "censor_logo_path": None,
    "reddit_avatar_path": None,
    "reddit_username": None,
    "enable_i2v": False,
    "i2v_model_quality": "distilled_q4",
    "i2v_fps_multiplier": 4,
    "music_genre": "emotional",
    "music_theme": "cosmic",
    "music_duration": 180,
    "enable_hyperframes_hook": False,
    "hyperframes_hook_badge": "YENİ VİDEO",
    "auto_ai_qa_enabled": False,
    "voice_clone_id": None,          # None → global aktif ses klonu kullanılır
}

def _clean_str_list(val) -> list[str]:
    if isinstance(val, str):
        items = [x.strip() for x in val.split(",") if x.strip()]
    elif isinstance(val, list):
        items = [str(x).strip() for x in val if str(x).strip()]
    else:
        return []
    seen = set()
    out = []
    for item in items:
        key = item.lower()
        if key not in seen:
            seen.add(key)
            out.append(item)
    return out


def normalize_code_video_style(raw: dict | None) -> dict:
    """Normalizes and validates a channel's custom Gemini Code-to-Video style profile."""
    if not isinstance(raw, dict):
        raise ValueError("Stil verisi geçerli bir JSON nesnesi olmalıdır.")

    mascot_raw = raw.get("mascot_and_host") if isinstance(raw.get("mascot_and_host"), dict) else {}
    vis_raw = raw.get("visual_direction") if isinstance(raw.get("visual_direction"), dict) else {}
    narr_raw = raw.get("narration_style") if isinstance(raw.get("narration_style"), dict) else {}
    meta_raw = raw.get("metadata_rules") if isinstance(raw.get("metadata_rules"), dict) else {}

    style_name = str(raw.get("style_name") or raw.get("name") or "Özel Kanal Stili").strip()[:100]
    summary = str(raw.get("summary") or "").strip()[:500]
    if not style_name:
        style_name = "Özel Kanal Stili"

    try:
        pacing_wpm = int(narr_raw.get("pacing_wpm") or 125)
    except (TypeError, ValueError):
        pacing_wpm = 125
    pacing_wpm = max(80, min(200, pacing_wpm))

    def _safe_hex(val, default):
        s = str(val or "").strip()
        if len(s) in (4, 7, 9) and s.startswith("#"):
            return s
        return default

    return {
        "style_name": style_name,
        "summary": summary,
        "mascot_and_host": {
            "has_mascot": bool(mascot_raw.get("has_mascot", False)),
            "name": str(mascot_raw.get("name") or "").strip()[:100],
            "visual_description": str(mascot_raw.get("visual_description") or "").strip()[:600],
            "placement": str(mascot_raw.get("placement") or "").strip()[:200],
        },
        "visual_direction": {
            "theme_color": _safe_hex(vis_raw.get("theme_color"), "#8b5cf6"),
            "accent_color": _safe_hex(vis_raw.get("accent_color"), "#06b6d4"),
            "background_mood": str(vis_raw.get("background_mood") or "").strip()[:300],
            "typography_and_hud": str(vis_raw.get("typography_and_hud") or "").strip()[:300],
            "animation_pacing": str(vis_raw.get("animation_pacing") or "").strip()[:300],
            "media_preference": str(vis_raw.get("media_preference") or "").strip()[:200],
        },
        "narration_style": {
            "tone": str(narr_raw.get("tone") or "").strip()[:300],
            "pacing_wpm": pacing_wpm,
            "hook_formula": str(narr_raw.get("hook_formula") or "").strip()[:300],
            "outro_formula": str(narr_raw.get("outro_formula") or "").strip()[:300],
            "forbidden_elements": _clean_str_list(narr_raw.get("forbidden_elements")),
        },
        "metadata_rules": {
            "title_format": str(meta_raw.get("title_format") or "").strip()[:200],
            "description_template": str(meta_raw.get("description_template") or "").strip()[:600],
            "default_hashtags": _clean_str_list(meta_raw.get("default_hashtags")),
            "default_tags": _clean_str_list(meta_raw.get("default_tags")),
            "forbidden_tags": _clean_str_list(meta_raw.get("forbidden_tags")),
        },
        "gemini_prompt_directives": str(raw.get("gemini_prompt_directives") or "").strip()[:2000],
        "updated_at": datetime.now().isoformat(),
    }


STORY_HOST_ARCHETYPES = [
    {"id": "lantern_traveler", "label": "Fenerli Gezgin (Karanlık Pelerin)", "default_env": "fireplace_library"},
    {"id": "wise_storyteller", "label": "Bilge Masalcı (Sakallı Üstat)", "default_env": "fireplace_library"},
    {"id": "arcane_librarian", "label": "Kütüphaneci / Gizemci (Cübbeli)", "default_env": "ancient_vault"},
    {"id": "gothic_chronicler", "label": "Gotik Kronikçi (Şapkalı/Pelerinli)", "default_env": "cobblestone_alley"},
    {"id": "modern_narrator", "label": "Modern Stüdyo Hikayecisi", "default_env": "stormy_lighthouse"},
]

STORY_STUDIO_ENVIRONMENTS = [
    {"id": "fireplace_library", "label": "Şömineli Eski Kütüphane (Sunucu Stüdyosu)"},
    {"id": "cobblestone_alley", "label": "Sisli Galata / Taş Sokak"},
    {"id": "dark_forest", "label": "Ay Işıklı Karanlık Orman"},
    {"id": "ancient_vault", "label": "Yeraltı Taş Mahzeni & Mumlar"},
    {"id": "stormy_lighthouse", "label": "Fırtınalı Deniz Feneri"},
]

STORY_PRESENTATION_MODES = [
    {"id": "dramatic_reenactment", "label": "Olay Canlandırma + Köşe PiP Sunucu (Önerilen)"},
    {"id": "in_scene_guide", "label": "Sahne İçi Maskot Sunucu (@CourtRat Tarzı)"},
    {"id": "host_bookends", "label": "Açılış / Geçiş / Kapanış Sunucu"},
    {"id": "corner_pip", "label": "Köşe PiP (Sürekli Küçük Sunucu Çerçevesi)"},
]

STORY_MASCOT_SPECIES = [
    {
        "id": "lantern_cat",
        "label": "Fenerli Kedi (Turuncu Kedi + Monokl)",
        "default_name": "Fenerli Kedi",
        "fur_hex": "#d98842",
        "belly_hex": "#f7e3c4",
        "cloak_hex": "#1c2a48",
        "accent_hex": "#f59e0b",
        "eyewear": "monocle",
        "signature_prop": "lantern",
    },
    {
        "id": "court_mouse",
        "label": "Kraliyet Faresi (@CourtRat Tarzı)",
        "default_name": "Kraliyet Faresi",
        "fur_hex": "#a66e46",
        "belly_hex": "#f5e6cf",
        "cloak_hex": "#5e1a28",
        "accent_hex": "#eab308",
        "eyewear": "monocle",
        "signature_prop": "pointer",
    },
    {
        "id": "wise_owl",
        "label": "Bilge Baykuş (Gözlüklü Üstat)",
        "default_name": "Bilge Baykuş",
        "fur_hex": "#6d5444",
        "belly_hex": "#ede0cc",
        "cloak_hex": "#283655",
        "accent_hex": "#fbbf24",
        "eyewear": "round",
        "signature_prop": "book",
    },
    {
        "id": "clever_fox",
        "label": "Kurnaz Tilki (Kızıl Kürk + Fular)",
        "default_name": "Kurnaz Tilki",
        "fur_hex": "#d96528",
        "belly_hex": "#fff3e0",
        "cloak_hex": "#1f4a3d",
        "accent_hex": "#f59e0b",
        "eyewear": "none",
        "signature_prop": "pointer",
    },
    {
        "id": "mystic_crow",
        "label": "Gizemci Karga (Şapkalı Kronikçi)",
        "default_name": "Gizemci Karga",
        "fur_hex": "#262b44",
        "belly_hex": "#454e78",
        "cloak_hex": "#2c1e4a",
        "accent_hex": "#c084fc",
        "eyewear": "monocle",
        "signature_prop": "scroll",
    },
    {
        "id": "pocket_dragon",
        "label": "Masal Ejderhası (Zümrüt Kanatlı)",
        "default_name": "Masal Ejderhası",
        "fur_hex": "#2c8c6c",
        "belly_hex": "#e8f5d8",
        "cloak_hex": "#3b234a",
        "accent_hex": "#fbbf24",
        "eyewear": "none",
        "signature_prop": "wand",
    },
    {
        "id": "clockwork_bot",
        "label": "Kurmalı Robot (Pirinç Kaşif)",
        "default_name": "Kurmalı Kaşif",
        "fur_hex": "#b88b3a",
        "belly_hex": "#e6cf99",
        "cloak_hex": "#1e293b",
        "accent_hex": "#38bdf8",
        "eyewear": "none",
        "signature_prop": "magnifying_glass",
    },
    {
        "id": "egghead_host",
        "label": "Klasik Yumurta-Kafa Gezgin",
        "default_name": "Yumurta Gezgin",
        "fur_hex": "#ffffff",
        "belly_hex": "#e6e1f4",
        "cloak_hex": "#162038",
        "accent_hex": "#f59e0b",
        "eyewear": "none",
        "signature_prop": "lantern",
    },
    {
        "id": "wise_uncle",
        "label": "Niyaz Dayı / Üstat (Gümüş Saç, Bıyık & Tespih)",
        "default_name": "Niyaz Bağrıyanık",
        "fur_hex": "#d9a984",
        "belly_hex": "#f4ede1",
        "cloak_hex": "#1c1b22",
        "accent_hex": "#9b2226",
        "eyewear": "vintage_tinted",
        "signature_prop": "tespih",
    },
    {
        "id": "custom_sprite",
        "label": "Özel Yüklenen Maskot (.png / .webp)",
        "default_name": "Özel Maskot",
        "fur_hex": "#d98842",
        "belly_hex": "#f7e3c4",
        "cloak_hex": "#162038",
        "accent_hex": "#f59e0b",
        "eyewear": "none",
        "signature_prop": "pointer",
    },
]

STORY_NARRATION_STYLES = [
    {"id": "staccato_hud_ab", "label": "Staccato & Canlı HUD (@maveratropi Stili — Önerilen)"},
    {"id": "sen_deneyi", "label": "2. Tekil Şahıs & Geri Sayım (@merakettiler Stili)"},
    {"id": "hibrit_viral", "label": "Hibrit Viral Masal (Kısa Cümle + Diyalog)"},
    {"id": "classic_storybook", "label": "Klasik Edebi Masal"},
]


def pick_unique_story_mascot(existing_channels: list[dict] | None) -> dict:
    """Picks an unused mascot preset for newly created story channels so every channel has its own host."""
    selectable = [m for m in STORY_MASCOT_SPECIES if m["id"] != "custom_sprite"]
    used_species: set[str] = set()
    story_count = 0
    for ch in existing_channels or []:
        if str(ch.get("topic_category", "")).lower() == "story":
            story_count += 1
            sp = ((ch.get("story_profile") or {}).get("host") or {}).get("species")
            if sp:
                used_species.add(str(sp))
    for item in selectable:
        if item["id"] not in used_species:
            return dict(item)
    return dict(selectable[story_count % len(selectable)])


DEFAULT_STORY_PROFILE = {
    "visual_engine": "egghead_toon_story",  # "egghead_toon_story" | "blender_3d_code" | "hybrid_25d_blender" | "gemini_ai"
    "presentation_mode": "host_bookends",
    "audio_reactive_host": True,
    "render_fps": 24,
    "egghead_fps": 30,
    "render_samples": 12,
    "viral_tempo": 1.04,
    "narration_style": "staccato_hud_ab",
    "interactive_choice_ending": True,
    "caption_style": "karaoke_phrase",
    "character_style": "egghead_toon",
    "ardy_motion": True,
    "hollywood_arc": True,
    "show_comic_badges": True,
    "host": {
        "name": "Fenerli Kedi",
        "archetype": "lantern_traveler",
        "species": "lantern_cat",
        "persona_style": None,
        "persona_prompt": None,
        "studio_env": "fireplace_library",
        "source_type": "archetype",  # "archetype" | "upload" | "gemini_bpy"
        "fur_hex": "#d98842",
        "belly_hex": "#f7e3c4",
        "cloak_hex": "#1c2a48",
        "accent_hex": "#f59e0b",
        "eye_glow_hex": "#fbbf24",
        "eyewear": "monocle",
        "signature_prop": "lantern",
        "custom_sprite_path": None,
        "custom_asset_path": None,
        "custom_bpy_code": None,
        "blend_path": None,
    },
    "voice_cast": {
        "narrator": "vc_1792868444",
        "male_1": "vc_1792868444",
        "male_2": "vc_story_cast_male_deep",
        "female_1": "vc_story_cast_female_young",
        "female_2": "vc_story_cast_female_warm",
        "elder_mystery": "vc_story_cast_elder_bass",
    },
    "subtitle_speaker_colors": {
        "narrator": "#fbbf24",
        "male_1": "#38bdf8",
        "male_2": "#34d399",
        "female_1": "#f472b6",
        "female_2": "#c084fc",
        "elder_mystery": "#fb7185",
    },
}


def _deep_merge_dict(base: dict, override: dict) -> dict:
    out = json.loads(json.dumps(base))
    if not isinstance(override, dict):
        return out
    for k, v in override.items():
        if isinstance(v, dict) and isinstance(out.get(k), dict):
            out[k] = _deep_merge_dict(out[k], v)
        elif v is not None:
            out[k] = v
    return out

# ── Konu Kategorilerine Göre İdeal Kanal & Video Ayar Profilleri ──
CATEGORY_PRESETS: dict[str, dict] = {
    "whatsapp_stories": {
        "shorts_mode": True,
        "schedule_hour": 19,
        "transition": "fade",
        "edit_options": {
            "video_duration": "40",
            "hook_intro_effect": True,
            "normalize_audio_loudness": True,
            "enable_hyperframes_hook": True,
            "hyperframes_hook_badge": "WHATSAPP SHORTS",
            "youtube_category": "comedy",
            "intro_clip_path": None,
            "outro_clip_path": None,
        }
    },
    "reddit_stories": {
        "shorts_mode": True,
        "schedule_hour": 19,
        "transition": "fade",
        "edit_options": {
            "video_duration": "48",
            "hook_intro_effect": True,
            "normalize_audio_loudness": True,
            "enable_hyperframes_hook": False,
            "youtube_category": "entertainment",
            "intro_clip_path": None,
            "outro_clip_path": None,
        }
    },
    "aviation": {
        "shorts_mode": False,
        "schedule_hour": 19,
        "transition": "parallax",
        "edit_options": {
            "video_duration": "600",
            "kenburns_intensity": "0.04",
            "hook_intro_effect": True,
            "normalize_audio_loudness": True,
            "youtube_category": "entertainment",
            "intro_clip_path": None,
            "outro_clip_path": None,
        }
    },
    "music": {
        "shorts_mode": False,
        "schedule_hour": 19,
        "transition": "parallax",
        "edit_options": {
            "video_duration": "180",
            "music_duration": 180,
            "music_genre": "emotional",
            "music_theme": "cosmic",
            "normalize_audio_loudness": True,
            "youtube_category": "music",
            "intro_clip_path": None,
            "outro_clip_path": None,
        }
    },
    "space": {
        "shorts_mode": True,
        "schedule_hour": 19,
        "transition": "kenburns",
        "edit_options": {
            "video_duration": "50",
            "kenburns_intensity": "0.05",
            "hook_intro_effect": True,
            "normalize_audio_loudness": True,
            "youtube_category": "science",
            "intro_clip_path": None,
            "outro_clip_path": None,
        }
    },
    "story": {
        "shorts_mode": True,
        "schedule_hour": 19,
        "transition": "fade",
        "edit_options": {
            "video_duration": "50",
            "hook_intro_effect": True,
            "normalize_audio_loudness": True,
            "youtube_category": "entertainment",
            "intro_clip_path": None,
            "outro_clip_path": None,
        }
    },
    "travel": {
        "shorts_mode": True,
        "schedule_hour": 19,
        "transition": "fade",
        "edit_options": {
            "video_duration": "42",
            "subtitle_preset": "tiktok_bold_yellow",
            "subtitle_animation": "pop",
            "kenburns_intensity": "0.08",
            "transition_dur": "0.4",
            "hook_intro_effect": True,
            "enable_hyperframes_hook": True,
            "hyperframes_hook_badge": None,
            "normalize_audio_loudness": True,
            "youtube_category": "travel",
            "music_genre": "travel_acoustic",
            "music_theme": "inspiring",
            "music_duration": 45,
            "intro_clip_path": None,
            "outro_clip_path": None,
        }
    },
    "crayon_combat": {
        "shorts_mode": False,
        "schedule_hour": 19,
        "transition": "parallax",
        "edit_options": {
            "video_duration": "390",
            "kenburns_intensity": "0.03",
            "hook_intro_effect": True,
            "normalize_audio_loudness": True,
            "youtube_category": "entertainment",
            "intro_clip_path": None,
            "outro_clip_path": None,
        }
    },
    "tech_finance_essay": {
        "shorts_mode": False,
        "schedule_hour": 19,
        "transition": "fade",
        "edit_options": {
            "video_duration": "420",
            "kenburns_intensity": "0.02",
            "hook_intro_effect": True,
            "normalize_audio_loudness": True,
            "youtube_category": "education",
            "intro_clip_path": None,
            "outro_clip_path": None,
        }
    },
    "what_if": {
        "shorts_mode": False,
        "schedule_hour": 19,
        "transition": "parallax",
        "edit_options": {
            "video_duration": "480",
            "kenburns_intensity": "0.025",
            "hook_intro_effect": True,
            "normalize_audio_loudness": True,
            "youtube_category": "education",
            "intro_clip_path": None,
            "outro_clip_path": None,
        }
    },
    "absurd_science": {
        "shorts_mode": False,
        "schedule_hour": 18,
        "transition": "parallax",
        "edit_options": {
            "video_duration": "600",
            "kenburns_intensity": "0.02",
            "hook_intro_effect": True,
            "normalize_audio_loudness": True,
            "youtube_category": "education",
            "intro_clip_path": None,
            "outro_clip_path": None,
        }
    },
    "basketball_analysis": {
        "shorts_mode": True,
        "schedule_hour": 19,
        "transition": "fade",
        "edit_options": {
            "video_duration": "42",
            "hook_intro_effect": True,
            "normalize_audio_loudness": True,
            "enable_hyperframes_hook": True,
            "hyperframes_hook_badge": "🏀 MUST WATCH",
            "youtube_category": "sports",
            "intro_clip_path": None,
            "outro_clip_path": None,
            "kenburns_intensity": "0.08",
            "bgm_volume": "0.18",
            "music_genre": "hiphop_sports",
            "music_theme": "energetic",
            "music_duration": 45,
            "auto_ai_qa_enabled": True,
        }
    }
}


def normalize_category_name(category: str) -> str:
    """Kategori eş anlamlılarını ve varyasyonlarını standart formata çevirir."""
    c = (category or "").lower().strip()
    if c in ("basketball", "basketball_analysis", "nba", "sports", "basketbol", "thebasketballshows"):
        return "basketball_analysis"
    if c in ("whatsapp", "whatsapp_chat", "whatsapp_stories"):
        return "whatsapp_stories"
    if c in ("reddit", "reddit_stories"):
        return "reddit_stories"
    if c in ("aviation", "blackbox", "havacilik", "flight", "flight_disaster", "air_crash", "kara_kutu", "cvr", "atc"):
        return "aviation"
    if c in ("crayon_combat", "military", "military_tech", "askeri", "savunma", "crayon_military", "stickman", "copadam", "cop_adam", "boskafa", "bos_kafa"):
        return "crayon_combat"
    if c in ("tech_finance_essay", "crayon_capital", "finans", "finance", "ekonomi", "tech_essay"):
        return "tech_finance_essay"
    if c in ("what_if", "whatif", "ya_soyle_olsaydi", "eger_olsaydi", "alternate_history", "alternatif_tarih"):
        return "what_if"
    if c in ("absurd_science", "simulasyon", "simulation", "absurd_engineering", "fizik", "bilim_deneyi"):
        return "absurd_science"
    if c in ("music", "muzik", "connectome", "sinek_beyni"):
        return "music"
    if c in ("space", "uzay", "cosmos"):
        return "space"
    if c in ("travel", "gezi", "letstravel", "letstraveii"):
        return "travel"
    if c in ("story", "hikaye"):
        return "story"
    return c or "space"


def get_category_preset(topic_category: str, language: str = "tr", channel_name: str = "") -> dict:
    """Konu kategorisine göre en ideal kanal ve video ayarlarını döner."""
    import copy
    norm_cat = normalize_category_name(topic_category)
    preset = copy.deepcopy(CATEGORY_PRESETS.get(norm_cat, CATEGORY_PRESETS["space"]))
    
    is_tr = (language or "tr").lower().startswith("tr")
    if norm_cat == "whatsapp_stories":
        preset["edit_options"]["hyperframes_hook_badge"] = "YAZANYAZANA" if is_tr else "WAIT FOR IT 💀"
    
    clean_watermark = "".join([c for c in (channel_name or "").title() if c.isalnum()])
    if clean_watermark:
        preset["edit_options"]["watermark_text"] = clean_watermark
        
    return preset




def get_localized_metadata(
    title: str,
    language: str = "tr",
    category: str = "reddit_stories",
    hook_summary: str = "",
    channel_config: dict | None = None,
) -> tuple[str, list[str]]:
    """Kanal diline, video kategorisine ve kanal kurallarına göre yerelleştirilmiş YouTube açıklama ve etiketlerini üretir."""
    lang = (language or "tr").lower().strip()
    cat = (category or "reddit_stories").lower().strip()
    if cat in ("", "yuklenecek", "yuklenen", "arsiv") and isinstance(channel_config, dict):
        cat = (channel_config.get("topic_category") or "reddit_stories").lower().strip()
    clean_title = (title or "Shorts").strip()
    hook_part = f"{hook_summary.strip()}...\n\n" if (hook_summary and len(hook_summary.strip()) > 20) else ""

    ch_cfg = channel_config if isinstance(channel_config, dict) else {}
    ch_name = str(ch_cfg.get("name") or "").strip()
    ch_handle = str(ch_cfg.get("youtube_handle") or "").strip()
    style_obj = ch_cfg.get("code_video_style") if isinstance(ch_cfg.get("code_video_style"), dict) else {}
    meta_rules = style_obj.get("metadata_rules") if isinstance(style_obj.get("metadata_rules"), dict) else {}
    rule_tags = [str(t).strip() for t in (meta_rules.get("default_tags") or []) if str(t).strip()]
    rule_hashtags = [str(h).strip() for h in (meta_rules.get("default_hashtags") or []) if str(h).strip()]
    forbidden_set = {str(t).strip().lower() for t in (meta_rules.get("forbidden_tags") or []) if str(t).strip()}

    def _title_keywords(text: str, max_items: int = 4) -> list[str]:
        stop_words = {
            "ve", "ile", "bir", "bu", "şu", "için", "gibi", "daha", "çok", "ama", "fakat", "ya", "da",
            "bölüm", "bolum", "part", "shorts", "film", "uzun", "video", "the", "and", "for", "with", "from", "into",
        }
        words = re.findall(r"[^\W_]{3,}", text, flags=re.UNICODE)
        out: list[str] = []
        seen: set[str] = set()
        for w in words:
            lw = w.lower()
            if lw in stop_words or lw in seen:
                continue
            seen.add(lw)
            out.append(w)
            if len(out) >= max_items:
                break
        return out

    # 1. Reddit Hikayeleri
    if cat in ("reddit_stories", "reddit"):
        if lang == "en":
            desc = (
                f"{clean_title}\n\n"
                f"{hook_part}"
                "Unbelievable Reddit confessions, true mysteries, and compelling life stories. What would you have done in this situation? Let us know in the comments below! 👇\n\n"
                "Don't forget to like, subscribe, and hit the bell for authentic daily Reddit stories! 🔔\n\n"
                "#Reddit #RedditStories #AskReddit #Storytime #RedditConfessions #AITAH #TrueStories"
            )
            tags = [
                "Reddit", "RedditStories", "AskReddit", "RedditConfessions", "Storytime",
                "Confessions", "AITAH", "TrueStories", "LifeStories", "CrazyStories"
            ]
        elif lang == "de":
            desc = f"{clean_title}\n\n{hook_part}Unglaubliche Reddit-Geschichten, Beichten und spannende Erlebnisse direkt aus der Community! Was hättest du getan? Schreib es in die Kommentare! 👇\n\nVergiss nicht zu abonnieren für tägliche Geschichten! 🔔\n\n#Reddit #RedditGeschichten #AskRedditDeutsch #Geschichten #Beichte #Storytime"
            tags = ["Reddit", "RedditGeschichten", "AskRedditDeutsch", "Geschichten", "Beichte", "Storytime", "Erlebnisse"]
        elif lang == "es":
            desc = f"{clean_title}\n\n{hook_part}¡Historias increíbles de Reddit, confesiones y anécdotas impactantes! ¿Qué habrías hecho tú? ¡Cuéntanos en los comentarios! 👇\n\n¡No olvides suscribirte para más historias reales! 🔔\n\n#Reddit #HistoriasDeReddit #AskRedditEspanol #Historias #Confesiones #Relatos"
            tags = ["Reddit", "HistoriasDeReddit", "AskRedditEspanol", "Historias", "Confesiones", "Storytime", "Relatos"]
        elif lang == "fr":
            desc = f"{clean_title}\n\n{hook_part}Histoires incroyables de Reddit, confessions et mystères captivants! Qu'auriez-vous fait? Dites-le nous en commentaire! 👇\n\nN'oubliez pas de vous abonner pour ne rien manquer! 🔔\n\n#Reddit #HistoiresReddit #AskRedditFR #Histoires #Confessions #Mystere"
            tags = ["Reddit", "HistoiresReddit", "AskRedditFR", "Histoires", "Confessions", "Temoignage"]
        else:
            desc = (
                f"{clean_title}\n\n"
                f"{hook_part}"
                "En popüler Reddit itirafları, gizemli sırlar ve şaşırtıcı hayat hikayeleri bu anlatımda bir araya geliyor. Siz bu durumda kalsaydınız ne yapardınız? Yorumlarda buluşalım! 👇\n\n"
                "Gerçek Reddit itirafları ve sürükleyici hikayeler için abone olmayı ve bildirimleri açmayı unutmayın! 🔔\n\n"
                "#Reddit #RedditHikayeleri #AskReddit #RedditTR #İtiraf #HikayeZamanı #GerçekHikayeler"
            )
            tags = ["Reddit", "RedditHikayeleri", "AskReddit", "RedditTR", "İtiraf", "HikayeZamanı", "GerçekHikayeler", "YaşanmışOlaylar", "AileSırları"]

    # 2. WhatsApp Hikayeleri / Mesajlaşma
    elif cat in ("whatsapp_stories", "whatsapp", "whatsapp_chat"):
        if lang == "en":
            desc = f"{clean_title}\n\nHilarious text messages and funny chat stories that went completely off the rails! Send this to someone who texts like this 😂👇\n\nDon't forget to like, subscribe, and turn on notifications! 🔔\n\n#TextStory #FunnyTexts #ChatStory #Comedy #Humor #WhatsAppStories"
            tags = ["TextStory", "FunnyTexts", "ChatStory", "Comedy", "Humor", "WhatsAppStories", "FunnyMessages"]
        elif lang == "de":
            desc = f"{clean_title}\n\nLustige WhatsApp-Chats und humorvolle Momente! Teile das mit deinen Freunden 😂👇\n\nAbonniere den Kanal und aktiviere die Glocke für mehr Unterhaltung! 🔔\n\n#WhatsApp #Lustig #Humor #Komödie #ChatGeschichten"
            tags = ["WhatsApp", "Lustig", "Humor", "Komödie", "ChatGeschichten", "Nachrichten"]
        elif lang == "es":
            desc = f"{clean_title}\n\n¡Mensajes divertidos de WhatsApp y momentos cómicos! Compártelo con ese amigo que siempre responde así 😂👇\n\n¡Suscríbete para más comedia diaria! 🔔\n\n#WhatsApp #Comedia #Humor #MensajesDivertidos #ChatStories"
            tags = ["WhatsApp", "Comedia", "Humor", "MensajesDivertidos", "ChatStories"]
        elif lang == "fr":
            desc = f"{clean_title}\n\nMessages WhatsApp hilarants et conversations amusantes! Partagez avec vos amis 😂👇\n\nAbonnez-vous et activez la cloche! 🔔\n\n#WhatsApp #Drole #Humour #MessagesDrole #ChatStory"
            tags = ["WhatsApp", "Drole", "Humour", "MessagesDrole", "ChatStory"]
        else:
            desc = (
                f"{clean_title}\n\n"
                "Merhaba! Bu kanalda kendi yazmış ve seslendirmiş olduğumuz özgün ve eğlenceli mesajlaşma diyaloglarını paylaşıyoruz. "
                "Konuşmaların ve dublajların hepsi gerçek olaylardan esinlenilmiş ve tarafımıza aittir. "
                "Bu durumu yaşayan arkadaşına göndermeyi unutma! Herkese iyi seyirler! 😊👇\n\n"
                "#WhatsApp #Diyalog #Seslendirme #Dublaj #Komedi #Mizah #EğlenceliMesajlar"
            )
            tags = [
                "konuşma", "diyalog", "seslendirme", "türkçe", "türkçe dublaj",
                "whatsapp", "komik", "komedi", "mizah", "mesaj hikayeleri", "eğlenceli sohbet"
            ]

    # 3. Havacılık (Aviation)
    elif cat in ("aviation", "blackbox"):
        if lang == "en":
            desc = f"{clean_title}\n\nReal cockpit voice recorder (CVR) audio and ATC radio transcripts analyzing critical aviation incidents and flight safety investigations. Subscribe for weekly aviation breakdowns! 🔔\n\n#Aviation #ATC #AirCrash #CockpitAudio #FlightSafety #NTSB"
            tags = ["Aviation", "ATC", "Pilot", "Cockpit", "EmergencyLanding", "Boeing", "Airbus", "FlightSafety", "BlackBox"]
        else:
            desc = f"{clean_title}\n\nGerçek kokpit kayıtları ve kule telsiz görüşmeleri ile havacılık olayları ve uçuş güvenliği incelemesi. Daha fazlası için abone olun! 🔔\n\n#Havacılık #Uçak #Pilot #ATC #KaraKutu #UçuşGüvenliği"
            tags = ["Havacılık", "Uçak", "Pilot", "Kokpit", "Kule", "ATC", "KaraKutu", "UçuşGüvenliği"]

    # 4. Sinek Beyni Biyo-AI Müzik (Music / Connectome)
    elif cat in ("music", "muzik", "connectome", "sinek_beyni"):
        if lang == "en":
            desc = f"{clean_title}\n\nHarmonic neo-classical piano and orchestral music synthesized directly from biological synapse firings of 139,255 Drosophila melanogaster brain neurons. The intersection of neuroscience, bio-AI, and musical art! Don't forget to like and subscribe! 🔔\n\n#Music #BioAI #Neuroscience #Piano #AI #Connectome #FlyWire #Drosophila #Ambient #Classical"
            tags = ["Music", "Piano", "BioAI", "Neuroscience", "AI", "Connectome", "FlyWire", "Drosophila", "Ambient", "Classical"]
        elif lang == "de":
            desc = f"{clean_title}\n\nHarmonische neoklassische Klaviermusik, synthetisiert aus den biologischen Synapsenfeuerungen von 139.255 Neuronen des Drosophila-Gehirns. Bio-KI trifft Neurowissenschaften und Kunst! 🔔\n\n#Musik #BioKI #Neurowissenschaften #Klavier #KI #Connectome #FlyWire"
            tags = ["Musik", "Klavier", "BioKI", "Neurowissenschaften", "KI", "Connectome", "FlyWire"]
        elif lang == "es":
            desc = f"{clean_title}\n\nMúsica neoclásica de piano y orquesta sintetizada a partir de los disparos sinápticos biológicos de 139.255 neuronas de Drosophila. ¡Ciencia y arte unidos por bio-IA! 🔔\n\n#Música #Piano #BioIA #Neurociencia #IA #Connectome #FlyWire"
            tags = ["Música", "Piano", "BioIA", "Neurociencia", "IA", "Connectome", "FlyWire"]
        elif lang == "fr":
            desc = f"{clean_title}\n\nMusique de piano néoclassique et symphonique générée à partir des connexions synaptiques de 139 255 neurones de drosophile. La rencontre de la bio-IA et des neurosciences! 🔔\n\n#Musique #Piano #BioIA #Neurosciences #IA #Connectome #FlyWire"
            tags = ["Musique", "Piano", "BioIA", "Neurosciences", "IA", "Connectome", "FlyWire"]
        else:
            desc = f"{clean_title}\n\nDrosophila melanogaster (meyve sineği) beyninin 139.255 nöronluk konnektom haritasındaki biyolojik sinaps ateşlemelerinden üretilen armonik neo-klasik piyano ve senfoni müziği. Bilim ve sanatın buluştuğu biyo-yapay zeka deneyimi! Beğenmeyi ve abone olmayı unutmayın! 🔔\n\n#Müzik #YapayZeka #Nörobilim #Piyano #BiyoAI #Drosophila #Connectome #FlyWire"
            tags = ["Müzik", "Piyano", "YapayZeka", "Nörobilim", "BiyoAI", "Drosophila", "Connectome", "FlyWire", "Avangart", "KlasikMüzik"]

    # 5. Askeri Araçlar & Çöp Adam Hicvi (Crayon Combat)
    elif cat in ("crayon_combat", "military", "military_tech"):
        if lang == "en":
            desc = f"{clean_title}\n\nSatirical military tech breakdown and defense contractor reality check featuring tactical blueprint schematics and stickman animations. Don't forget to like, subscribe, and hit the bell for weekly military exposes! 🔔\n\n#Military #FighterJet #Defense #Aviation #TechBreakdown #Documentary #Warfare"
            tags = ["Military", "FighterJet", "DefenseTech", "Aviation", "Documentary", "CrayonCombat", "Engineering", "Stealth", "Warfare"]
        else:
            desc = f"{clean_title}\n\nSavaş uçakları, tanklar, askeri donanımlar ve savunma bütçelerinin perde arkası! Çöp adam hicvi ve taktik blueprint teknik analizleri. Abone olmayı ve bildirimleri açmayı unutmayın! 🔔\n\n#Askeri #SavaşUçağı #SavunmaSanayii #Mühendislik #Belgesel #Hiciv"
            tags = ["Askeri", "SavaşUçağı", "SavunmaSanayii", "Mühendislik", "Havacılık", "Belgesel", "Hiciv"]

    # 6. Teknoloji & Finans Belgeseli (Crayon Capital)
    elif cat in ("tech_finance_essay", "crayon_capital"):
        if lang == "en":
            desc = f"{clean_title}\n\nForensic financial breakdowns, tech bubble exposes, and corporate autopsies with data-driven charts and forensic analysis. Subscribe for weekly deep-dive business essays! 🔔\n\n#Finance #Tech #Documentary #AI #VentureCapital #Economy #VideoEssay"
            tags = ["Finance", "Tech", "Business", "Documentary", "VideoEssay", "Economy", "AI", "VentureCapital", "SiliconValley"]
        else:
            desc = f"{clean_title}\n\nTeknoloji devlerinin çöküşleri, yapay zekâ balonu ve borsa skandallarının perde arkası. Derinlemesine araştırılmış finans ve teknoloji belgeselleri için abone olun! 🔔\n\n#Finans #Teknoloji #Ekonomi #Belgesel #YapayZeka #Girişimcilik #VideoEssay"
            tags = ["Finans", "Teknoloji", "Ekonomi", "Borsa", "YapayZeka", "Belgesel", "Girişimcilik", "VideoEssay"]

    # 7. Ya Şöyle Olsaydı? (What If — Alternatif Tarih & Bilimsel Düşünce Deneyleri)
    elif cat in ("what_if", "whatif", "ya_soyle_olsaydi", "alternate_history", "alternatif_tarih"):
        if lang == "en":
            desc = (
                f"{clean_title}\n\n"
                f"{hook_part}"
                "What if key moments in history took a completely different turn — or reality itself ran as a massive simulation? "
                "Deep counterfactual timelines, hard mathematical estimates, and vivid visual breakdowns exploring history, physics, and technology.\n\n"
                "Subscribe and hit the bell for weekly 'What If' deep dives! 🔔\n\n"
                "#WhatIf #AlternateHistory #SimulationTheory #ThoughtExperiment #History #Science #Documentary"
            )
            tags = [
                "WhatIf", "AlternateHistory", "SimulationTheory", "ThoughtExperiment",
                "History", "Science", "Documentary", "CounterfactualHistory", "Physics"
            ]
        else:
            desc = (
                f"{clean_title}\n\n"
                f"{hook_part}"
                "Tarihin dönüm noktaları bambaşka gelişseydi ne olurdu? Ya da tüm bu yaşam devasa bir Matrix simülasyonu olsaydı ne kadar işlem gücü gerekirdi? "
                "Alternatif tarih senaryoları, bilimsel düşünce deneyleri ve matematiksel hesaplamalarla derinlemesine analizler! 🔔\n\n"
                "#YaŞöyleOlsaydı #WhatIf #AlternatifTarih #Simülasyon #Matrix #Tarih #Bilim #DüşünceDeneyi"
            )
            tags = [
                "YaŞöyleOlsaydı", "WhatIf", "AlternatifTarih", "Simülasyon",
                "Matrix", "Tarih", "Bilim", "DüşünceDeneyi", "Belgesel"
            ]

    # 8. Absürt Fizik & "Eğer Gerçek Olsaydı" (Absurd Science)
    elif cat in ("absurd_science", "absurd_engineering"):
        if lang == "en":
            desc = f"{clean_title}\n\nWhat if the universe is a simulation? What if everyone jumped at once? Mind-bending scientific thought experiments, mathematical breakdowns, and physics anomalies animated with stickman diagrams and blueprint schematics. Subscribe and hit the bell for weekly deep dives! 🔔\n\n#Physics #Science #WhatIf #Simulation #ThoughtExperiment #DeepDive #Documentary"
            tags = ["Physics", "Science", "WhatIf", "SimulationTheory", "ThoughtExperiment", "QuantumPhysics", "Engineering", "KurzgesagtStyle", "VideoEssay"]
        else:
            desc = f"{clean_title}\n\nEvren bir simülasyonsa kaç GB RAM gerekirdi? Tüm insanlık aynı anda zıplarsa ne olur? Bilimsel düşünce deneyleri, absürt fizik ve mühendislik hesaplamaları çöp adam animasyonları ve infografiklerle karşınızda! Abone olup zili açmayı unutmayın! 🔔\n\n#Bilim #Fizik #EğerOlsaydı #Simülasyon #DüşünceDeneyi #Mühendislik #Belgesel #BoşKafa"
            tags = ["Bilim", "Fizik", "EğerOlsaydı", "Simülasyon", "DüşünceDeneyi", "Kuantum", "Mühendislik", "Belgesel", "BoşKafa"]

    # 8. Basketbol & Spor Hikayeleri (Basketball Analysis)
    elif cat in ("basketball_analysis", "basketball", "sports", "nba"):
        if lang == "en":
            desc = (
                f"{clean_title}\n\n"
                f"{hook_part}"
                "Unbelievable NBA moments, tactical play breakdowns, and untold basketball stories that changed the game forever.\n\n"
                "🏀 Subscribe to The Basketball Show for daily deep-dive basketball shorts, mind-blowing records, and clutch highlights!\n\n"
                "Which player or play should we break down next? Drop your thoughts in the comments below! 👇\n\n"
                "#Basketball #NBA #TheBasketballShow #NBAShorts #BasketballAnalysis #Hoops #ClutchPlays #NBAHistory"
            )
            tags = [
                "Basketball", "NBA", "TheBasketballShow", "NBAShorts", "BasketballAnalysis",
                "NBAHighlights", "Hoops", "ClutchPlays", "NBAHistory", "BasketballStories"
            ]
        else:
            desc = (
                f"{clean_title}\n\n"
                f"{hook_part}"
                "Tarihin en akıl almaz NBA anları, taktiksel oyun kırılımları ve basketbol tarihini değiştiren gizli hikayeler!\n\n"
                "🏀 Günlük basketbol analizleri, rekorlar ve efsanevi anlar için The Basketball Show kanalına abone olmayı unutmayın! 🔔\n\n"
                "Sizce bir sonraki videoda hangi oyuncuyu veya pozisyonu inceleyelim? Yorumlarda belirtin! 👇\n\n"
                "#Basketbol #NBA #TheBasketballShow #BasketbolAnaliz #NBATürkiye #EfsaneAnlar #SporHaberleri"
            )
            tags = [
                "Basketbol", "NBA", "TheBasketballShow", "BasketbolAnaliz", "NBATürkiye",
                "EfsaneAnlar", "SporHaberleri", "BasketbolHikayeleri", "KobeBryant", "LeBronJames"
            ]

    # 9. Seyahat & Şehir Keşifleri (Travel Guide & Exploration)
    elif cat in ("travel", "gezi", "letstravel", "letstraveii"):
        if lang == "en":
            desc = (
                f"{clean_title}\n\n"
                f"{hook_part}"
                "Discover the world's most incredible travel destinations, hidden gems, and authentic street food!\n\n"
                "✈️ Subscribe to Let's Travel for weekly immersive city guides, budget travel hacks, and breathtaking cultural experiences! 🔔\n\n"
                "Which destination should we explore next? Let us know in the comments! 👇\n\n"
                "#Travel #TravelShorts #ExploreTheWorld #LetsTravel #Wanderlust #StreetFood #HiddenGems #CityGuide #TravelHacks"
            )
            tags = [
                "Travel", "TravelShorts", "ExploreTheWorld", "LetsTravel", "Wanderlust",
                "StreetFood", "HiddenGems", "CityGuide", "TravelHacks", "Vacation", "WorldTour"
            ]
        else:
            desc = (
                f"{clean_title}\n\n"
                f"{hook_part}"
                "Dünyanın en büyüleyici seyahat rotaları, gizli kalmış cennetleri ve eşsiz sokak lezzetleri!\n\n"
                "✈️ Haftalık şehir rehberleri, bütçe dostu seyahat tüyoları ve maceralar için Let's Travel kanalına abone olun! 🔔\n\n"
                "Bir sonraki rotamız neresi olsun? Yorumlarda buluşalım! 👇\n\n"
                "#Seyahat #GeziRehberi #DünyaTuru #Tatil #SokakLezzetleri #Gezgin #LetsTravel #Keşfet"
            )
            tags = [
                "Seyahat", "GeziRehberi", "DünyaTuru", "Tatil", "SokakLezzetleri",
                "Gezgin", "LetsTravel", "Keşfet", "SeyahatTüyoları", "ŞehirRehberi"
            ]

    # 10. Hikâye & Kısa Film (story)
    elif cat in ("story", "stories", "hikaye", "masal", "short_story"):
        ch_line_tr = f"Kanal: {ch_name}" + (f" ({ch_handle})" if ch_handle else "") + "\n" if ch_name else ""
        ch_line_en = f"Channel: {ch_name}" + (f" ({ch_handle})" if ch_handle else "") + "\n" if ch_name else ""
        if lang == "en":
            desc = (
                f"{clean_title}\n\n"
                f"{hook_part}"
                "An unforgettable real-life inspired story filled with emotion and unexpected turns. Subscribe and turn on notifications for new episodes! 🔔\n\n"
                f"{ch_line_en}#TrueStory #AnimatedStory #ShortStory #Storytime #LifeStories"
            )
            tags = ["True Story", "Animated Story", "Short Story", "Storytime", "Life Stories"]
        else:
            desc = (
                f"{clean_title}\n\n"
                f"{hook_part}"
                "Yaşanmış duygulardan ve gerçek hayat kesitlerinden ilham alan bu hikâyenin devamını kaçırmamak için abone olmayı unutmayın! 🔔\n\n"
                f"{ch_line_tr}#GerçekHikaye #SesliHikaye #HayatHikayeleri #Hikaye #AnimasyonHikaye"
            )
            tags = ["Gerçek Hikaye", "Sesli Hikaye", "Hayat Hikayeleri", "Kısa Hikaye", "Animasyon Hikaye", "Türkçe Hikaye"]

    # 11. Komedi & Skeç (comedy)
    elif cat in ("comedy", "komedi", "humor", "mizah", "sketch"):
        if lang == "en":
            desc = f"{clean_title}\n\n{hook_part}Hilarious animated comedy and relatable sketches! Subscribe for daily laughs! 😂🔔\n\n#Comedy #FunnyAnimation #Humor #SketchComedy"
            tags = ["Comedy", "Funny Animation", "Humor", "Sketch Comedy", "Animated Comedy"]
        else:
            desc = f"{clean_title}\n\n{hook_part}Eğlenceli animasyon skeçler ve kahkaha dolu anlar! Abone olmayı unutmayın! 😂🔔\n\n#Komedi #Mizah #Eğlence #AnimasyonKomedi"
            tags = ["Komedi", "Mizah", "Eğlence", "Animasyon Komedi", "Komik Hikaye"]

    # 12. Oyun (gaming)
    elif cat in ("gaming", "game", "games", "oyun", "gta"):
        if lang == "en":
            desc = f"{clean_title}\n\n{hook_part}Epic gaming moments and highlights! Subscribe and hit the bell for more gameplay! 🎮🔔\n\n#Gaming #Gameplay #VideoGames #GamingMoments"
            tags = ["Gaming", "Gameplay", "GTA", "Gaming Moments", "Video Games"]
        else:
            desc = f"{clean_title}\n\n{hook_part}Efsane oyun anları ve eğlenceli sahneler! Abone olmayı unutmayın! 🎮🔔\n\n#Oyun #Gaming #OyunAnları #OyunHikayeleri"
            tags = ["Oyun", "Gaming", "Oyun Anları", "Oyun Hikayeleri"]

    # 13. Uzay & Bilimkurgu (space)
    elif cat in ("space", "uzay", "astronomy", "cosmos"):
        if lang == "en":
            desc = f"{clean_title}\n\n{hook_part}Explore the wonders of space, astronomy, and the cosmos. Subscribe for more cosmic discoveries! 🚀🔔\n\n#Space #Astronomy #Universe #Cosmos #Science"
            tags = ["Space", "Astronomy", "Universe", "Cosmos", "Astrophysics"]
        else:
            desc = f"{clean_title}\n\n{hook_part}Uzayın derinlikleri, astronomi ve evrenin sırları! Abone olmayı unutmayın! 🚀🔔\n\n#Uzay #Astronomi #Evren #Bilim #Kozmos"
            tags = ["Uzay", "Astronomi", "Evren", "Bilim", "Kozmos"]

    # 14. Açıkça Belgesel Kategorisi (documentary / belgesel)
    elif cat in ("documentary", "belgesel"):
        if lang == "en":
            desc = f"{clean_title}\n\n{hook_part}In-depth documentary breakdown and research. Subscribe for more! 🔔\n\n#Documentary #DeepDive #Investigation"
            tags = ["Documentary", "DeepDive", "Investigation", "History"]
        else:
            desc = f"{clean_title}\n\n{hook_part}Derinlemesine araştırma ve belgesel incelemesi. Abone olmayı unutmayın! 🔔\n\n#Belgesel #Araştırma #İnceleme"
            tags = ["Belgesel", "Araştırma", "İnceleme", "Bilgi"]

    # 15. Güvenli Nötr Fallback (Asla otomatik "Belgesel, İnceleme, Eğitim, Bilgi, DetaylıAnaliz" basmaz)
    else:
        title_kws = _title_keywords(clean_title, max_items=4)
        base_prefix = [ch_name] if ch_name else []
        if lang == "en":
            desc = f"{clean_title}\n\n{hook_part}Watch till the end and share your thoughts in the comments! Subscribe for new videos! 🔔\n\n#Animation #Story #ShortFilm"
            tags = base_prefix + title_kws + ["Animation", "Story", "Short Film"]
        elif lang == "de":
            desc = f"{clean_title}\n\n{hook_part}Abonniere den Kanal und aktiviere die Glocke für mehr Videos! 🔔\n\n#Animation #Geschichte #Kurzfilm"
            tags = base_prefix + title_kws + ["Animation", "Geschichte", "Kurzfilm"]
        elif lang == "es":
            desc = f"{clean_title}\n\n{hook_part}¡Suscríbete y activa las notificaciones para más videos! 🔔\n\n#Animación #Historia #Cortometraje"
            tags = base_prefix + title_kws + ["Animación", "Historia", "Cortometraje"]
        elif lang == "fr":
            desc = f"{clean_title}\n\n{hook_part}Abonnez-vous et activez la cloche pour plus de vidéos! 🔔\n\n#Animation #Histoire #CourtMétrage"
            tags = base_prefix + title_kws + ["Animation", "Histoire", "CourtMétrage"]
        else:
            desc = f"{clean_title}\n\n{hook_part}Yeni videolar için abone olmayı ve bildirimleri açmayı unutmayın! 🔔\n\n#Animasyon #Hikaye #Türkçeİçerik"
            tags = base_prefix + title_kws + ["Animasyon", "Hikaye", "Türkçe İçerik"]

    # Kanal metadata_rules önceliklendirme ve yasaklı etiket temizliği
    if rule_hashtags:
        missing_hs = [h for h in rule_hashtags if h.lower() not in desc.lower()]
        if missing_hs:
            lines = desc.rstrip().splitlines()
            if lines and lines[-1].strip().startswith("#"):
                existing_hs = lines[-1].split()
                combined = list(dict.fromkeys(rule_hashtags + existing_hs))
                lines[-1] = " ".join(combined[:6])
                desc = "\n".join(lines)
            else:
                desc = f"{desc.rstrip()}\n\n{' '.join(rule_hashtags)}"

    if rule_tags:
        merged: list[str] = []
        seen_tags: set[str] = set()
        for t in (rule_tags + list(tags)):
            t_clean = str(t).strip()
            if not t_clean:
                continue
            t_low = t_clean.lower()
            if t_low in forbidden_set or t_low in seen_tags:
                continue
            seen_tags.add(t_low)
            merged.append(t_clean)
        tags = merged[:15]
    else:
        deduped: list[str] = []
        seen_tags = set()
        for t in list(tags):
            t_clean = str(t).strip()
            if not t_clean:
                continue
            t_low = t_clean.lower()
            if t_low in forbidden_set or t_low in seen_tags:
                continue
            seen_tags.add(t_low)
            deduped.append(t_clean)
        tags = deduped[:15]

    return desc, tags


def is_bogus_fallback(desc: str, tags: list, language: str = "tr", category: str = "reddit_stories") -> bool:
    """
    Verilen açıklama veya etiketlerin kanalın diline ve kategorisine uymayan, 
    karışık veya eski hardcoded varsayılan içerip içermediğini kontrol eder.
    """
    desc_str = str(desc or "")
    tags_list = tags if isinstance(tags, list) else []
    tags_str = " ".join([str(t) for t in tags_list]).lower()
    desc_lower = desc_str.lower()
    lang = (language or "tr").lower().strip()
    cat = (category or "reddit_stories").lower().strip()

    # 1. Kategori WhatsApp değilse yalnızca bilinen eski WhatsApp/BiDublaj şablon sızıntılarını yakala
    #    (Gerçek hikâye özetlerinde "WhatsApp mesajı/şakası" gibi normal olay anlatımları reddedilmez)
    if cat not in ("whatsapp_stories", "whatsapp", "whatsapp_chat"):
        leaked_whatsapp_signatures = (
            "gülmekten kırıp geçiren",
            "kendi yazmış ve seslendirmiş olduğumuz özgün ve eğlenceli mesajlaşma diyaloglarını",
            "eğlenceli mesajlaşma diyaloglarını paylaşıyoruz",
            "#whatsapp #diyalog",
            "#whatsapp #komedi",
            "bidublaj",
        )
        if any(sig in desc_lower for sig in leaked_whatsapp_signatures):
            return True
        if any(str(t).lower().strip() in ("bidublaj", "whatsapp", "whatsappstories", "whatsapp stories") for t in tags_list):
            return True

    # 2. Dil Türkçe DEĞİLSE (örn: en, de, es, fr kanallarında):
    if lang != "tr":
        # Türkçe'ye özgü harfler (ç, ğ, ı, ş, İ, Ğ, Ş, Ç; İngilizce için ö, ü dahil)
        tr_exclusive_chars = ["ç", "ğ", "ı", "ş", "İ", "Ğ", "Ş", "Ç"]
        if lang == "en":
            tr_exclusive_chars += ["ö", "ü", "Ö", "Ü"]
            
        if any(c in desc_str for c in tr_exclusive_chars):
            return True
        if any(any(c in str(t) for c in tr_exclusive_chars) for t in tags_list):
            return True

        # Açıklamada belirgin Türkçe kalıplar, sorular, bağlaçlar veya Türkçe hashtagler varsa kesinlikle hatalıdır:
        tr_phrases = [
            "abone ol", "unutmayın", "yorumlar", "itiraf", "hikaye", "hikayeler",
            "gülmekten", "kırıp geçiren", "siz aileniz", "ne yapardınız", "buluşalım",
            "konuşma", "seslendirme", "dublaj", "öğrendiğiniz", "en tuhaf sır",
            "bu durumda", "olaylar", "merhaba", "herkese iyi", "kurgusal", "gerçek olaylar",
            "bize aittir", "tarafımızca", "seslendirmiş", "izleyin", "göz atın",
            "#reddittr", "#reddithikayeleri", "#itiraf", "#hikayezamanı", "#keşfet", "#keşfetteyiz"
        ]
        if any(p in desc_lower for p in tr_phrases):
            return True

        # Türkçe yaygın bağlaç ve kelimeler (boşluklu arama)
        tr_common_words = [
            " ve ", " bir ", " bu ", " için ", " ile ", " gibi ", " çok ", " kadar ", 
            " ama ", " fakat ", " çünkü ", " ancak ", " sonra ", " önce ", " siz ", 
            " biz ", " ben ", " veya ", " ya da ", " yok ", " var ", " olan ", 
            " olduğunu ", " olarak ", " benim ", " senin ", " onun ", " yorum ", 
            " takip ", " beğen ", " paylaş ", " olay "
        ]
        padded_desc = f" {desc_lower} "
        if any(w in padded_desc for w in tr_common_words):
            return True

        # Etiketlerde Türkçe anahtar kelimeler varsa hatalıdır:
        tr_tags = [
            "hikayeleri", "türkiye", "itiraflar", "sırları", "türkçe", "seslendirme",
            "dublaj", "keşfet", "keşfetteyiz", "komedi", "mizah", "troll", "bidublaj",
            "konuşma", "diyalog", "eğlence", "itiraf", "gerçek hikayeler", "hikaye",
            "gizem", "korku", "gerilim", "olay", "olaylar", "aile", "sır", "sırlar",
            "hayat", "anılar", "takip", "beğen"
        ]
        for tg in tags_list:
            tg_clean = str(tg).lower().strip()
            if tg_clean in tr_tags or any(w in tg_clean for w in ["hikaye", "itiraf", "türk"]):
                return True

    # 3. Dil Türkçe İSE ama açıklamada açıkça yabancı dilde fallback/hashtag kalmışsa:
    elif lang == "tr":
        if "unbelievable reddit confessions" in desc_lower or "what would you have done" in desc_lower or "#redditstories" in desc_lower or "don't forget to like, subscribe" in desc_lower:
            return True

    return False


class ChannelManager:
    def __init__(self, config_path: str = DEFAULT_CHANNELS_FILE):
        self.config_path = Path(config_path)
        self.config_path.parent.mkdir(parents=True, exist_ok=True)
        self._data = self._load()

    def _load(self) -> dict:
        if self.config_path.exists():
            with open(self.config_path) as f:
                data = json.load(f)
                if "channels" not in data:
                    data["channels"] = []
                if "groups" not in data:
                    data["groups"] = []
                return data
        return {"channels": [], "groups": []}

    def _save(self):
        with open(self.config_path, "w", encoding="utf-8") as f:
            json.dump(self._data, f, ensure_ascii=False, indent=2)

    # ── CRUD (Kanallar) ──────────────────────────────────

    def add_channel(
        self,
        channel_id: str,
        name: str,
        language: str,
        topic_category: str = "space",
        custom_topics: list = None,
        schedule_hour: int = 9,
        privacy: str = "public",
        active: bool = True,
        shorts_mode: bool = False,
        transition: str = "fade",
        edit_options: dict = None,
        voice_clone_id: str | None = None,
        instagram: bool | None = None,
        instagram_username: str = None,
        instagram_user_id: str = None,
        youtube_handle: str | None = None,
        youtube_url: str | None = None,
    ) -> dict:
        """Yeni kanal ekler. edit_options kanal-bazlı video edit override'ları içerir."""
        existing_channel = self.get_channel(channel_id) or {}
        
        # Konu kategorisi profiline göre en ideal ayarları çek
        preset = get_category_preset(topic_category, language=language, channel_name=name)
        eff_shorts_mode = shorts_mode if (shorts_mode is True or shorts_mode is False and not existing_channel) else preset["shorts_mode"]
        eff_schedule_hour = schedule_hour if schedule_hour != 9 else preset.get("schedule_hour", 19)
        eff_transition = transition if (transition and transition != "fade") else preset.get("transition", "fade")
        
        merged_edit_opts = {**DEFAULT_EDIT_OPTIONS, **preset.get("edit_options", {}), **(existing_channel.get("edit_options") or {}), **(edit_options or {})}
        if voice_clone_id is not None:
            merged_edit_opts["voice_clone_id"] = voice_clone_id or None
        eff_voice_clone_id = merged_edit_opts.get("voice_clone_id") or existing_channel.get("voice_clone_id")

        channel = {
            "channel_id": channel_id,
            "name": name,
            "language": language,
            "topic_category": topic_category,
            "custom_topics": custom_topics or [],
            "schedule_hour": eff_schedule_hour,
            "privacy": privacy,
            "active": active,
            "shorts_mode": eff_shorts_mode,
            "transition": eff_transition,
            "voice_clone_id": eff_voice_clone_id,
            "edit_options": merged_edit_opts,
            "instagram": bool(existing_channel.get("instagram", False) if instagram is None else instagram),
            "instagram_username": (instagram_username or "").strip().lstrip("@") or existing_channel.get("instagram_username", ""),
            "instagram_user_id": (instagram_user_id or "").strip() or existing_channel.get("instagram_user_id", ""),
            "youtube_handle": (youtube_handle or "").strip() or existing_channel.get("youtube_handle", ""),
            "youtube_url": (youtube_url or "").strip() or existing_channel.get("youtube_url", ""),
            "created_at": existing_channel.get("created_at") or datetime.now().isoformat(),
            "last_run": existing_channel.get("last_run"),
            "video_count": existing_channel.get("video_count", 0),
        }
        if existing_channel.get("code_video_style"):
            channel["code_video_style"] = existing_channel["code_video_style"]
        if existing_channel.get("cadence") is not None:
            channel["cadence"] = existing_channel["cadence"]
        if existing_channel.get("preferred_studio") is not None:
            channel["preferred_studio"] = existing_channel["preferred_studio"]
        if existing_channel.get("pulse_notes") is not None:
            channel["pulse_notes"] = existing_channel["pulse_notes"]
        if existing_channel.get("story_profile"):
            channel["story_profile"] = _deep_merge_dict(DEFAULT_STORY_PROFILE, existing_channel.get("story_profile") or {})
        elif str(topic_category).lower() == "story":
            picked = pick_unique_story_mascot(
                [c for c in self._data.get("channels", []) if c.get("channel_id") != channel_id]
            )
            channel["story_profile"] = _deep_merge_dict(
                DEFAULT_STORY_PROFILE,
                {
                    "host": {
                        "name": picked["default_name"],
                        "species": picked["id"],
                        "fur_hex": picked["fur_hex"],
                        "belly_hex": picked["belly_hex"],
                        "cloak_hex": picked["cloak_hex"],
                        "accent_hex": picked["accent_hex"],
                        "eyewear": picked["eyewear"],
                        "signature_prop": picked["signature_prop"],
                    }
                },
            )
        # Var mı kontrol et
        out_dir = self.ensure_channel_output_dirs(channel_id)
        self._data["channels"] = [
            c for c in self._data["channels"] if c["channel_id"] != channel_id
        ]
        self._data["channels"].append(channel)
        self._save()
        print(f"[MANAGER] Kanal eklendi: {name} ({channel_id}) -> {out_dir}")

        # Çöp adam veya infografik kanalları için özel anlatıcı ve profil avatarını otomatik oluştur
        norm_cat = normalize_category_name(topic_category)
        if norm_cat in ("crayon_combat", "tech_finance_essay", "stickman", "boskafa") or any(k in channel_id.lower() for k in ("crayon", "stickman", "boskafa", "copadam")):
            try:
                from stickman_engine.channel_narrator_factory import ChannelNarratorFactory
                narrator_profile = ChannelNarratorFactory.ensure_channel_narrator(
                    channel_id=channel_id,
                    topic_category=topic_category,
                    channel_name=name
                )
                channel["narrator_profile"] = narrator_profile
                self._save()
            except Exception as e_fac:
                print(f"[MANAGER] Narrator factory note: {e_fac}")

        # Otomatik 3D Blender Karakter Kadrosunu Sentezle
        try:
            from stickman_engine.blender_character_forge import BlenderCharacterForge
            forge = BlenderCharacterForge()
            if forge.is_available():
                cast_res = forge.forge_channel_cast(channel_id=channel_id, topic_category=topic_category)
                channel["character_profile"] = {
                    "style": "stylized_3d",
                    "cast": cast_res.get("cast", {})
                }
                self._save()
        except Exception as e_3d:
            print(f"[MANAGER] 3D Character Forge note: {e_3d}")

        return channel

    def remove_channel(self, channel_id: str):
        # Kanal silinirse bulunduğu gruptan da çıkar
        for g in self._data.get("groups", []):
            if channel_id in g.get("channel_ids", []):
                g["channel_ids"].remove(channel_id)
        self._data["channels"] = [
            c for c in self._data["channels"] if c["channel_id"] != channel_id
        ]
        self._save()

    def get_channel(self, channel_id: str) -> dict | None:
        for c in self._data["channels"]:
            if c["channel_id"] == channel_id:
                return c
        return None

    def get_active_channels(self) -> list[dict]:
        return [c for c in self._data["channels"] if c.get("active", True)]

    def all_channels(self) -> list[dict]:
        return self._data["channels"]

    def update_last_run(self, channel_id: str):
        for c in self._data["channels"]:
            if c["channel_id"] == channel_id:
                c["last_run"] = datetime.now().isoformat()
                c["video_count"] = c.get("video_count", 0) + 1
        self._save()

    def set_active(self, channel_id: str, active: bool):
        for c in self._data["channels"]:
            if c["channel_id"] == channel_id:
                c["active"] = active
        self._save()

    def _resolve_output_root(self) -> Path:
        """Kanal çıktı klasörlerinin kök dizinini (prod ayar veya test izole dizin) döner."""
        if self.config_path.resolve() == Path(DEFAULT_CHANNELS_FILE).resolve():
            cfg_out = "output"
            try:
                try:
                    from src.settings_manager import SettingsManager
                except ImportError:
                    from settings_manager import SettingsManager
                cfg_out = SettingsManager().get("output_dir", "output") or "output"
            except Exception:
                cfg_out = "output"
            p = Path(cfg_out)
            return p.resolve() if p.is_absolute() else (_PROJ_ROOT / p).resolve()
        return (self.config_path.resolve().parent.parent / "output").resolve()

    def ensure_channel_output_dirs(
        self,
        channel_id: str,
        output_root: Path | str | None = None,
    ) -> Path:
        """Kanalın output/<channel_id>/ ve standart alt klasörlerini (yuklenecek, yuklenen, kontrol) oluşturur."""
        if not isinstance(channel_id, str):
            raise ValueError("Geçersiz kanal kimliği.")
        cid = channel_id.strip()
        if not cid or cid in (".", "..") or cid.startswith(".") or "/" in cid or "\\" in cid or ".." in cid:
            raise ValueError(f"Güvensiz veya geçersiz kanal kimliği: {channel_id!r}")

        base = Path(output_root).resolve() if output_root is not None else self._resolve_output_root()
        ch_dir = (base / cid).resolve()
        if not ch_dir.is_relative_to(base) or ch_dir == base:
            raise ValueError(f"Geçersiz kanal çıktı yolu: {channel_id!r}")

        ch_dir.mkdir(parents=True, exist_ok=True)
        for sub in ("yuklenecek", "yuklenen", "kontrol"):
            (ch_dir / sub).mkdir(exist_ok=True)
        return ch_dir

    VALID_CADENCES = {"daily", "every_2_days", "twice_weekly", "weekly", "paused"}
    VALID_PREFERRED_STUDIOS = {
        "",
        "stickman_folder",
        "automation",
        "story_studio",
        "sim_film_studio",
        "dashboard",
    }

    def update_channel_pulse_settings(
        self,
        channel_id: str,
        cadence: str | None = None,
        preferred_studio: str | None = None,
        pulse_notes: str | None = None,
        active: bool | None = None,
    ) -> dict | None:
        """Kanal Nabzı (tempo, varsayılan stüdyo, notlar, aktiflik) ayarlarını günceller."""
        if cadence is not None and cadence not in self.VALID_CADENCES:
            raise ValueError(f"Geçersiz tempo değeri: {cadence}")
        if preferred_studio is not None and preferred_studio not in self.VALID_PREFERRED_STUDIOS:
            raise ValueError(f"Geçersiz stüdyo değeri: {preferred_studio}")

        ch = self.get_channel(channel_id)
        if not ch:
            return None

        if cadence is not None:
            ch["cadence"] = cadence
        if preferred_studio is not None:
            ch["preferred_studio"] = preferred_studio
        if pulse_notes is not None:
            ch["pulse_notes"] = str(pulse_notes)
        if active is not None:
            ch["active"] = bool(active)

        self._save()
        return ch

    def get_resolved_edit_options(self, channel_id: str) -> dict:
        """
        Kanal-bazlı edit_options + global settings birleşimini döner.
        Kanal None olan alanlar için global SettingsManager'a düşer.
        """
        from settings_manager import SettingsManager
        settings = SettingsManager()
        channel = self.get_channel(channel_id) or {}
        merged = {}
        for k, default in DEFAULT_EDIT_OPTIONS.items():
            chan_val = channel.get("edit_options", {}).get(k)
            if chan_val is not None and chan_val != "":
                merged[k] = chan_val
            else:
                merged[k] = settings.get(k, default or "")

        # Grup ayarlarından devralma (özellikle Reddit / WhatsApp ayarları)
        grp = self.get_channel_group(channel_id)
        if grp:
            if not merged.get("reddit_avatar_path") and grp.get("reddit_avatar_path"):
                merged["reddit_avatar_path"] = grp.get("reddit_avatar_path")
            if not merged.get("reddit_username") and grp.get("reddit_username"):
                merged["reddit_username"] = grp.get("reddit_username")

        # Avatar hala boşsa kanalın logo veya filigran yolunu avatar olarak kullan
        if not merged.get("reddit_avatar_path"):
            merged["reddit_avatar_path"] = merged.get("censor_logo_path") or merged.get("watermark_path")

        return merged

    def apply_category_preset(self, channel_id: str, overwrite_custom: bool = False) -> dict | None:
        """
        Kanalın konu kategorisine (topic_category) göre en ideal viral YouTube & Shorts
        ayarlarını (shorts_mode, süre, yayın saati, ses standardı, hook, kategori vb.) otomatik uygular.
        """
        channel = self.get_channel(channel_id)
        if not channel:
            return None

        cat = channel.get("topic_category", "space")
        lang = channel.get("language", "tr")
        ch_name = channel.get("name") or channel_id
        preset = get_category_preset(cat, language=lang, channel_name=ch_name)

        channel["shorts_mode"] = preset["shorts_mode"]
        channel["schedule_hour"] = preset["schedule_hour"]
        if preset.get("transition") and (overwrite_custom or not channel.get("transition")):
            channel["transition"] = preset["transition"]

        if "edit_options" not in channel or not isinstance(channel["edit_options"], dict):
            channel["edit_options"] = {}

        for k, v in preset.get("edit_options", {}).items():
            if overwrite_custom or channel["edit_options"].get(k) is None or channel["edit_options"].get(k) == "":
                channel["edit_options"][k] = v
            # Outro ve süre kritik kuralları: Shorts ise ve outro varsa temizle
            if k == "outro_clip_path" and preset["shorts_mode"]:
                channel["edit_options"]["outro_clip_path"] = None
            if k == "video_duration" and preset["shorts_mode"]:
                curr_dur = channel["edit_options"].get("video_duration")
                try:
                    if not curr_dur or float(curr_dur) > 60.0:
                        channel["edit_options"]["video_duration"] = v
                except Exception:
                    channel["edit_options"]["video_duration"] = v

        # Filigran yoksa otomatik temiz isim ekle
        if not channel["edit_options"].get("watermark_text") and preset.get("edit_options", {}).get("watermark_text"):
            channel["edit_options"]["watermark_text"] = preset["edit_options"]["watermark_text"]

        self._save()
        print(f"[MANAGER] '{channel.get('name')}' ({channel_id}) kanalı '{cat}' kategorisine göre optimize edildi.")
        return channel

    def apply_all_category_presets(self, overwrite_custom: bool = False) -> list[dict]:
        """Sistemdeki tüm kanalları kendi konu kategorilerine göre optimize eder."""
        updated = []
        for ch in list(self._data.get("channels", [])):
            res = self.apply_category_preset(ch["channel_id"], overwrite_custom=overwrite_custom)
            if res:
                updated.append(res)
        return updated

    # ── CRUD (Kanal Grupları) ────────────────────────────

    def all_groups(self) -> list[dict]:
        """Tüm kanal gruplarını döner."""
        return self._data.get("groups", [])

    def get_group(self, group_id: str) -> dict | None:
        """Belirtilen ID'ye sahip grubu döner."""
        for g in self._data.get("groups", []):
            if g.get("id") == group_id:
                return g
        return None

    def get_grouped_channel_ids(self) -> set[str]:
        """Herhangi bir gruba dahil olan kanal ID'leri kümesini döner."""
        grouped = set()
        for g in self._data.get("groups", []):
            for cid in g.get("channel_ids", []):
                grouped.add(cid)
        return grouped

    def get_channel_group(self, channel_id: str) -> dict | None:
        """Belirtilen kanalın üyesi olduğu grubu döner."""
        for g in self._data.get("groups", []):
            if channel_id in g.get("channel_ids", []):
                return g
        return None

    def add_group(
        self,
        name: str,
        topic_category: str,
        channel_ids: list[str],
        group_id: str = None,
        reddit_avatar_path: str = None,
        reddit_username: str = None,
    ) -> dict:
        """
        Yeni kanal grubu oluşturur.
        Kural 1: Tüm kanalların topic_category değeri aynı olmalıdır.
        Kural 2: Gruba eklenecek kanalların bireysel içerik planı boş olmalıdır (üretilmemiş konu olmamalıdır).
        """
        if not name or not name.strip():
            raise ValueError("Grup adı boş olamaz.")
        
        if not channel_ids or len(channel_ids) < 1:
            raise ValueError("Grupta en az 1 kanal bulunmalıdır.")

        if not group_id:
            import re
            import time
            slug = re.sub(r'[^a-zA-Z0-9_]', '_', name.lower().strip())
            group_id = f"grp_{slug}_{int(time.time())}"

        # 1. Kategori kontrolü
        category_norm = topic_category.strip().lower()
        selected_channels = []
        for cid in channel_ids:
            ch = self.get_channel(cid)
            if not ch:
                raise ValueError(f"Kanal bulunamadı: {cid}")
            ch_cat = (ch.get("topic_category") or "").strip().lower()
            if ch_cat != category_norm:
                raise ValueError(
                    f"Kanal '{ch.get('name')}' ({ch_cat}) grup kategorisi ({category_norm}) ile eşleşmiyor! "
                    f"Bir gruba yalnızca aynı konu kategorisine sahip kanallar eklenebilir."
                )
            selected_channels.append(ch)

        # 2. Boş içerik planı kontrolü
        from content_planner import ContentPlanner
        from settings_manager import SettingsManager
        settings = SettingsManager()
        out_base = Path(settings.get("output_dir", "output"))

        for ch in selected_channels:
            cid = ch["channel_id"]
            chan_dir = out_base / cid
            planner = ContentPlanner(chan_dir)
            if planner.plan_exists():
                plan_rows = planner.get_plan()
                unproduced = [
                    r for r in plan_rows 
                    if str(r.get("uretildi", "")).strip().lower() not in ("evet", "true", "1")
                ]
                if len(unproduced) > 0:
                    raise ValueError(
                        f"'{ch.get('name')}' kanalının mevcut içerik planında {len(unproduced)} adet üretilmemiş konu bulunmaktadır. "
                        f"Kanalı ortak bir gruba eklemek için bireysel içerik planı boş olmalıdır. "
                        f"Lütfen önce kanalın içerik planını temizleyin."
                    )

        # Grubu oluştur / güncelle
        if "groups" not in self._data:
            self._data["groups"] = []

        # Eğer kanallar başka gruptaysa oradan çıkar
        for g in self._data["groups"]:
            if g.get("id") != group_id:
                g["channel_ids"] = [cid for cid in g.get("channel_ids", []) if cid not in channel_ids]

        group = {
            "id": group_id,
            "name": name.strip(),
            "topic_category": category_norm,
            "channel_ids": channel_ids,
            "reddit_avatar_path": reddit_avatar_path,
            "reddit_username": reddit_username,
            "created_at": datetime.now().isoformat(),
        }

        self._data["groups"] = [g for g in self._data["groups"] if g.get("id") != group_id]
        self._data["groups"].append(group)
        self._save()

        # Ortak grup klasörünü ve boş CSV'sini oluştur
        grp_dir = out_base / "groups" / group_id
        grp_dir.mkdir(parents=True, exist_ok=True)
        grp_planner = ContentPlanner(grp_dir)
        if not grp_planner.plan_exists():
            grp_planner._write_all([])

        print(f"[MANAGER] Kanal grubu oluşturuldu: {name} ({group_id}) - {len(channel_ids)} kanal")
        return group

    def update_group(
        self,
        group_id: str,
        name: str,
        channel_ids: list[str],
        reddit_avatar_path: str = None,
        reddit_username: str = None,
    ) -> dict:
        """Mevcut grubu günceller."""
        grp = self.get_group(group_id)
        if not grp:
            raise ValueError("Grup bulunamadı.")
        return self.add_group(
            name=name,
            topic_category=grp.get("topic_category", "reddit_stories"),
            channel_ids=channel_ids,
            group_id=group_id,
            reddit_avatar_path=reddit_avatar_path if reddit_avatar_path is not None else grp.get("reddit_avatar_path"),
            reddit_username=reddit_username if reddit_username is not None else grp.get("reddit_username"),
        )

    def delete_group(self, group_id: str):
        """Grubu siler."""
        if "groups" in self._data:
            self._data["groups"] = [g for g in self._data["groups"] if g.get("id") != group_id]
            self._save()
            print(f"[MANAGER] Kanal grubu silindi: {group_id}")

    def get_story_profile(self, channel_id: str) -> dict:
        """Kanalın 3D Anlatıcı + Çoklu Klon Ses Kadrosu standart profilini döner."""
        ch = self.get_channel(channel_id) or {}
        profile = _deep_merge_dict(DEFAULT_STORY_PROFILE, ch.get("story_profile") or {})
        host_dir = _PROJ_ROOT / "assets" / "story_hosts" / channel_id
        blend_file = host_dir / "host.blend"
        preview_file = host_dir / "preview.png"
        if not profile["host"].get("blend_path") and blend_file.exists():
            profile["host"]["blend_path"] = str(blend_file)
        profile["host_forged"] = preview_file.exists()
        profile["preview_url"] = (
            f"/api/channels/{channel_id}/story-host/preview?t={int(preview_file.stat().st_mtime)}"
            if preview_file.exists()
            else ""
        )
        return profile

    def update_story_profile(self, channel_id: str, patch: dict) -> dict:
        """Kanalın story_profile yapılandırmasını günceller ve config/channels.json'a kaydeder."""
        ch = self.get_channel(channel_id)
        if not ch:
            raise ValueError(f"Kanal bulunamadı: {channel_id}")
        merged = _deep_merge_dict(DEFAULT_STORY_PROFILE, ch.get("story_profile") or {})
        if isinstance(patch, dict) and patch:
            merged = _deep_merge_dict(merged, patch)
        ch["story_profile"] = merged
        self._save()
        return self.get_story_profile(channel_id)

    def get_code_video_style(self, channel_id: str) -> dict | None:
        """Kanalın sohbetle belirlenmiş özel Kodla Video stil profilini döner."""
        ch = self.get_channel(channel_id) or {}
        style = ch.get("code_video_style")
        return style if isinstance(style, dict) and style else None

    def update_code_video_style(self, channel_id: str, style_data: dict) -> dict:
        """Kanalın özel Kodla Video stil profilini doğrular ve config/channels.json'a kaydeder."""
        ch = self.get_channel(channel_id)
        if not ch:
            raise ValueError(f"Kanal bulunamadı: {channel_id}")
        normalized = normalize_code_video_style(style_data)
        ch["code_video_style"] = normalized
        self._save()
        return normalized

    def delete_code_video_style(self, channel_id: str) -> bool:
        """Kanalın özel Kodla Video stil profilini kaldırır (varsayılana döndürür)."""
        ch = self.get_channel(channel_id)
        if not ch:
            raise ValueError(f"Kanal bulunamadı: {channel_id}")
        existed = "code_video_style" in ch
        ch.pop("code_video_style", None)
        if existed:
            self._save()
        return existed

    def summary(self) -> str:
        lines = ["=" * 60, "KANAL VE GRUP ÖZETİ", "=" * 60]
        for c in self._data["channels"]:
            status = "✅ Aktif" if c.get("active") else "⏸ Pasif"
            grp = self.get_channel_group(c["channel_id"])
            grp_str = f" [Grup: {grp['name']}]" if grp else ""
            lines.append(
                f"{status}  {c['name']} [{c['channel_id']}]{grp_str}\n"
                f"       Dil: {c['language']}  |  Konu: {c['topic_category']}\n"
                f"       Toplam video: {c.get('video_count', 0)}  |  Son çalışma: {c.get('last_run', '-')}"
            )
        lines.append("=" * 60)
        return "\n".join(lines)
