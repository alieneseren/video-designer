"""
Hollywood 6-Phase Story Shot Director for Egg-Head 3D Toon Engine
- Integrates Blake Snyder's SaveTheCatAdapter (6 Micro-Phases) & Michael Hauge / John Truby Character Arc
- Negative-context-aware weighted set selection across 16 modular 3D sets (Modern + Fantasy/Atmospheric)
- Single-world camera continuity for fantasy stories (no unrelated room teleportation)
- Shot boundaries locked directly to every speaker_timeline turn start for 100% lip/speaker sync
- Genre-aware comic overlays & word-pinned SFX cues
"""

from __future__ import annotations

import re
from typing import Any, Dict, List, Optional, Tuple

from src.narrative_engine.character_arc_truby import CharacterArcTruby
from src.narrative_engine.save_the_cat_adapter import SaveTheCatAdapter, ShortMicroPhase
from src.narrative_engine.narrative_blueprint import (
    build_narrative_blueprint,
    compute_scaled_sequences,
)
from src.narrative_engine.tension_and_retention import (
    CameraFraming,
    EmotionalCurveState,
    derive_neurocognition_for_shot,
    infer_dramatic_motor,
    plan_leitmotif_cues,
)
from src.narrative_engine.shot_production_schema import (
    AuditoryDesignSpec,
    DramaBlueprint,
    NarrativeBeatSpec,
    PipelineRoute,
    SequenceMetadataSpec,
    ShotProductionSchema,
    VisualGenerationSpec,
)
from src.narrative_engine.diagnostic_validator import NarrativeDiagnosticValidator

MODERN_SETS = [
    "bedroom_desk",
    "kitchen_tea",
    "cafe_okey",
    "office_boardroom",
    "server_corridor",
    "world_podium",
    "neon_rooftop",
    "bus_stop_morning",
    "city_bus_interior",
    "school_classroom",
    "park_morning_run",
    "rainy_street_night",
    "bedroom_night",
    "neighborhood_street",
]
FANTASY_SETS = [
    "fireplace_library",
    "clockmaker_workshop",
    "forest_clearing",
    "castle_hall",
    "village_square",
    "stormy_lighthouse",
    "cloud_tower",
    "starry_observatory",
    "ancient_desert",
    "wild_west_town",
    "historic_bridge",
    "rooftop_moon_workshop",
]
ALL_SETS = MODERN_SETS + FANTASY_SETS

VALID_EXPRS = {
    "neutral",
    "smile",
    "smug",
    "focused",
    "angry",
    "proud",
    "surprised",
    "worried",
    "laugh",
    "grin",
    "tense",
    "scared",
    "shocked",
    "grim",
    "determined",
}

VALID_PROPS = {
    "brush",
    "lantern",
    "scroll",
    "pen",
    "book",
    "phone",
    "radio",
    "tea_glass",
    "coffee",
    "key",
    "clock",
    "magnifying_glass",
    "brain_glow",
    "wand",
    "laptop_tablet",
    "trophy",
    "pointer",
    "quill",
    "tespih",
    "bus_card",
    "phone_chat",
    "paper_note",
    "dumbbell",
    "umbrella",
    "revolver",
    "rocket_mini",
    "telescope",
    "wrench",
    "flag_pole",
    "durum_wrap",
}

SET_AMBIENCE_MAP: Dict[str, str] = {
    "cloud_tower": "soft high altitude wind ambience",
    "starry_observatory": "quiet night observatory air ambience",
    "ancient_desert": "desert wind blowing across sand",
    "stormy_lighthouse": "ocean waves crashing on rocky shore",
    "forest_clearing": "night forest crickets and gentle leaves",
    "castle_hall": "deep stone hall room tone with distant hearth",
    "fireplace_library": "crackling wooden fireplace hearth",
    "clockmaker_workshop": "soft mechanical clock ticking workshop",
    "village_square": "calm evening village street atmosphere",
    "bedroom_desk": "quiet cozy study room ambience",
    "kitchen_tea": "warm cozy kitchen morning ambience",
    "cafe_okey": "quiet warm cafe interior murmur",
    "office_boardroom": "clean modern office room tone",
    "server_corridor": "low data center server fan hum",
    "world_podium": "soft large auditorium room ambience",
    "neon_rooftop": "gentle night rain on city rooftop",
    "bus_stop_morning": "quiet morning street breeze at bus stop",
    "city_bus_interior": "gentle city bus cabin ride hum",
    "school_classroom": "calm sunlit high school classroom ambience",
    "park_morning_run": "morning park birds and gentle wind",
    "rainy_street_night": "steady night rain falling on city pavement",
    "bedroom_night": "quiet night bedroom clock ambience",
    "neighborhood_street": "warm late afternoon neighborhood street breeze and distant footsteps",
    "wild_west_town": "dry desert wind on dusty western street",
    "historic_bridge": "gentle river water flowing beneath stone and iron bridge",
    "rooftop_moon_workshop": "quiet starry night rooftop breeze over city lights",
}

SET_KEYWORDS: Dict[str, Tuple[str, ...]] = {
    # Fantasy / Atmospheric Sets
    "cloud_tower": (
        "bulut", "bulutların", "gökyüzü", "gök", "yıldız tozu", "stardust", "cloud", "sky",
        "rüya", "rüyalar", "dilek", "uyku", "fener kulesi", "altın ışık", "yükselen",
    ),
    "starry_observatory": (
        "uzay", "yıldız", "galaksi", "gezegen", "teleskop", "rasathane", "gözlemevi",
        "ay", "kozmos", "astronomi", "nebula", "gökbilim", "observatory", "cosmos",
    ),
    "ancient_desert": (
        "çöl", "kum", "piramit", "firavun", "kervan", "vaha", "sıcak", "desert", "pyramid", "dune",
    ),
    "stormy_lighthouse": (
        "deniz", "okyanus", "fırtına", "gemi", "ada", "kaptan", "dalga", "liman",
        "denizci", "ocean", "ship", "storm", "sea", "lighthouse", "fener",
    ),
    "forest_clearing": (
        "orman", "ağaç", "büyü", "cadı", "ejderha", "peri", "masal", "sihir",
        "ateş böceği", "kurt", "forest", "wizard", "magic", "witch", "woods",
    ),
    "castle_hall": (
        "şato", "kale", "saray", "kral", "kraliçe", "prenses", "taht", "şövalye",
        "zindan", "castle", "kingdom", "palace", "king", "throne",
    ),
    "fireplace_library": (
        "kütüphane", "şömine", "eski kitap", "parşömen", "mimar", "sinan", "bilge",
        "efsane", "tarih", "kandil", "library", "archive", "fireplace", "parchment",
    ),
    "clockmaker_workshop": (
        "saat", "saatçi", "zaman", "çark", "atölye", "pusula", "dişli", "mühendis",
        "icat", "clock", "time", "workshop", "gear",
    ),
    "village_square": (
        "köy", "kasaba", "meydan", "taş sokak", "pazar", "fırın", "handa",
        "village", "town", "square", "cobblestone",
    ),
    # Modern / What-If Sets
    "server_corridor": (
        "ai", "yapay zeka", "sunucu", "server", "kod", "algoritma", "siber",
        "veri", "bilgisayar", "robot", "hacker", "yazılım", "sistem",
    ),
    "bedroom_desk": (
        "iq", "iq'n", "beyin", "zeka", "dahi", "1000 sayfa", "1.000.000", "okuma",
        "odak", "hafıza", "ders", "sınav", "masa", "kitap", "bilim insanı",
    ),
    "kitchen_tea": (
        "çay", "kahvaltı", "mutfak", "sofra", "simit", "bardak", "tea", "kitchen",
    ),
    "cafe_okey": (
        "kahve", "kıraathane", "kafe", "sohbet", "cafe", "coffee",
    ),
    "office_boardroom": (
        "ofis", "ofiste", "patron", "şirket", "toplantı", "milyon", "para", "yatırım",
        "ekonomi", "borsa", "iş", "bilim insanları", "office", "money",
    ),
    "world_podium": (
        "dünya", "küresel", "rekor", "ödül", "şampiyon", "insanlık",
        "tarihi", "world", "global", "stage", "record",
    ),
    "neon_rooftop": (
        "çatı", "neon", "gökdelen", "metropol", "şehir", "rooftop", "skyline", "cyber",
    ),
    "bus_stop_morning": (
        "otobüs durağ", "durağ", "durak", "durakta", "boş durak", "nefes buhar", "bus stop",
    ),
    "city_bus_interior": (
        "otobüsün kapı", "otobüs kapı", "otobüs içi", "otobüse bin", "otobüs",
        "kartını okut", "kartını bas", "kartı", "yetersiz bakiye", "bakiye", "koltuk", "city bus",
    ),
    "school_classroom": (
        "sınıf", "sınıfta", "okul", "okulun", "lise", "sıra", "sırasına", "zil", "tüyo",
        "tahta", "classroom", "school",
    ),
    "park_morning_run": (
        "koşu", "koşuları", "koştu", "sabah koş", "zayıfla", "kilo", "kilodan", "kiloya",
        "doksan", "seksen", "90 kg", "80 kg", "park", "jogging", "değişim",
    ),
    "rainy_street_night": (
        "yağmur", "yağmurlu", "karanlık akşam", "ıslak sokak", "hıçkıra", "ağladı",
        "tek başına ağla", "rain", "rainy",
    ),
    "bedroom_night": (
        "ayna", "eve koş", "eve gitti", "odasında", "yatak", "whatsapp", "ekran",
        "gelen cevap", "mesaj", "telefon", "tamam yaz", "bedroom", "mirror",
    ),
    "neighborhood_street": (
        "dürüm", "dürümcü", "kebap", "kaldırım", "mahalle", "elektrikli bisiklet", "bisiklet",
        "scooter", "motosiklet", "kurye", "çarp", "fren", "tekerlek", "kaza", "kapakland",
        "takla", "fırın", "daracık sokak", "neighborhood", "sidewalk", "ebike", "bicycle", "delivery",
    ),
    "wild_west_town": (
        "kovboy", "vahşi batı", "saloon", "şerif", "düello", "tabanca", "altıpatlar",
        "mermi", "kurşun", "western", "cowboy", "sheriff", "revolver", "duel", "bullet",
    ),
    "historic_bridge": (
        "köprü", "asma köprü", "asker", "tabur", "yürüyüş", "broughton", "nehir",
        "rezonans", "bridge", "soldiers", "march", "regiment", "river", "suspension",
    ),
    "rooftop_moon_workshop": (
        "ay'a", "aya gitmek", "roket", "küçük robot", "mucit", "fırlatma", "rampa",
        "ay ışığı", "moon", "rocket", "little robot", "launchpad", "inventor",
    ),
}

DEFAULT_PROP_BY_SET: Dict[str, str] = {
    "cloud_tower": "lantern",
    "starry_observatory": "magnifying_glass",
    "ancient_desert": "scroll",
    "stormy_lighthouse": "lantern",
    "forest_clearing": "wand",
    "castle_hall": "scroll",
    "fireplace_library": "book",
    "clockmaker_workshop": "clock",
    "village_square": "lantern",
    "server_corridor": "laptop_tablet",
    "bedroom_desk": "book",
    "kitchen_tea": "tea_glass",
    "cafe_okey": "tea_glass",
    "office_boardroom": "laptop_tablet",
    "world_podium": "trophy",
    "neon_rooftop": "phone",
    "bus_stop_morning": "book",
    "city_bus_interior": "bus_card",
    "school_classroom": "paper_note",
    "park_morning_run": "dumbbell",
    "rainy_street_night": "umbrella",
    "bedroom_night": "phone_chat",
    "neighborhood_street": "durum_wrap",
    "wild_west_town": "revolver",
    "historic_bridge": "flag_pole",
    "rooftop_moon_workshop": "rocket_mini",
}

_NEGATION_RE = re.compile(
    r"\b(?:değil|değildi|değildir|olmayan|olmaksızın|yerine|not\s+in|never\s+in|instead\s+of|rather\s+than)\b",
    flags=re.IGNORECASE,
)


def _strip_negated_clauses(text: str) -> str:
    """
    Removes negatively contrasted clauses such as 'Denizin ortasında değil, bulutların tam üstünde'
    -> keeps 'bulutların tam üstünde' and drops 'Denizin ortasında değil' before keyword scoring.
    """
    if not text:
        return ""
    clauses = re.split(r"[,.;:!?\n]+", text)
    kept: List[str] = []
    for cl in clauses:
        cl_s = cl.strip()
        if not cl_s:
            continue
        if _NEGATION_RE.search(cl_s):
            continue
        kept.append(cl_s)
    return " ".join(kept)


def compute_hollywood_phases(duration_sec: float, lang: str = "tr") -> List[Dict[str, Any]]:
    """
    Safely maps ANY story duration (e.g. 8s..180s) onto Blake Snyder's 6 Short Micro-Phases
    and Michael Hauge's 6 psychological arc stages without triggering SaveTheCat [15s, 60s] bounds error.
    """
    eff_dur = max(6.0, float(duration_sec or 30.0))
    dur_clamped = max(15.0, min(60.0, eff_dur))
    scale = eff_dur / dur_clamped

    adapter = SaveTheCatAdapter()
    truby = CharacterArcTruby()
    clusters = adapter.calculate_micro_clusters(dur_clamped, language=lang or "tr")

    out: List[Dict[str, Any]] = []
    for cl in clusters:
        s_sec = round(cl.start_sec * scale, 3)
        e_sec = round(eff_dur if cl.phase_index == 6 else cl.end_sec * scale, 3)
        mid_pct = (cl.start_pct + cl.end_pct) * 0.5
        h_stage, t_step, id_w, es_w = truby.get_stage_for_progress(mid_pct)
        out.append(
            {
                "phase": cl.phase.value,
                "phase_index": cl.phase_index,
                "title_tr": cl.title_tr,
                "title_en": cl.title_en,
                "start_pct": cl.start_pct,
                "end_pct": cl.end_pct,
                "start_sec": s_sec,
                "end_sec": e_sec,
                "hauge_stage": h_stage.value,
                "truby_step": t_step.value,
                "identity_weight": id_w,
                "essence_weight": es_w,
                "recommended_emotion": cl.recommended_emotion,
            }
        )
    return out


def compute_sequence_timeline(duration_sec: float, lang: str = "tr") -> List[Dict[str, Any]]:
    """Computes scaled USC 8-Sequence breakdown for long-form stories (>= 120s)."""
    return compute_scaled_sequences(duration_sec, lang=lang)


def _has_story_drama_cues(text_low: str) -> bool:
    cues = (
        "otobüs", "durak", "durağ", "lise", "sınıf", "kanka", "whatsapp", "kuzen",
        "aşık", "sevgili", "kilo", "yetersiz bakiye", "numara", "ağla", "hıçkıra",
        "ali", "kız", "kalbi", "duygular", "tuzak", "reddet",
        "baba", "anne", "dede", "yaşlı", "tren", "istasyon", "bavul", "mektup",
        "avukat", "polis", "hastane", "kafe", "sokak", "yabancı", "mesaj", "telefon",
        "komşu", "patron", "ofis", "kardeş", "arkadaş",
    )
    return sum(1 for c in cues if c in text_low) >= 2


def _has_youth_school_cues(text_low: str) -> bool:
    cues = ("lise", "okul", "sınıf", "otobüs", "durak", "durağ", "kanka", "whatsapp", "kuzen", "ali")
    return sum(1 for c in cues if c in text_low) >= 2


def _infer_story_roles(narration_text: str, scene_beats: Optional[List[Dict[str, Any]]] = None) -> List[str]:
    raw_blob = f" {(narration_text or '')} " + " ".join(str(b.get("description") or "") for b in (scene_beats or []))
    low = f" {raw_blob.lower()} "
    extra: List[str] = []

    male1_cues = (
        "ali", "çocuk", "genç", "oğlan", "oğlum", "kendisi", "kilodan", "sesi kıs",
        "adam ", "erkek ", "kardeş", "yolcu", "çıktım", "açtım", "gittim", "baktım",
        "gördüm", "koştum", "boy ", "man ", "son ",
    )
    female1_cues = (
        "kız", "kadın", "anne", "annem", "abla", "eşim", "karısı", "aşık olacağı",
        "gülüms", "reddet", "sevgili", "selamlaş", "hemşire", "öğretmen", "gelin",
        "woman", "girl", "mother", "wife",
    )
    male2_cues = (
        "arkadaş", "kanka", "dost", "sınıfta", "tüyo", "numarasını", "avukat",
        "komşu", "müdür", "patron", "polis", "doktor", "garson", "şoför",
        "işçi", "memur", "kurye", "friend", "lawyer", "officer", "boss", "doctor",
    )
    elder_cues = (
        "kuzen", "bilader", "gelen cevap", "sevgilisi var", "baba", "babam",
        "dede", "dedem", "yaşlı", "ihtiyar", "amca", "dayı", "yabancı",
        "gizemli", "bilge", "üstat", "father", "grandfather", "old man", "elder", "stranger",
    )
    female2_cues = ("anneanne", "babaanne", "nine", "teyze", "yaşlı kadın", "kız kardeş", "grandmother", "aunt")

    if any(k in low for k in male1_cues):
        extra.append("male_1")
    if any(k in low for k in female1_cues):
        extra.append("female_1")
    if any(k in low for k in male2_cues):
        extra.append("male_2")
    if any(k in low for k in female2_cues):
        extra.append("female_2")
    if any(k in low for k in elder_cues):
        extra.append("elder_mystery")

    # Guarantee at least one story actor for multi-sentence narratives with action verbs/dialogue
    if not extra and len(raw_blob.split()) >= 16:
        if any(v in low for v in ("dedi", "söyledi", "geldi", "gitti", "kaldı", "buldu", "açtı", "oturdu", "bekliyor", "said", "walked", "waited", "looked")):
            extra.append("male_1")
    return extra


def select_story_sets(
    title: str,
    narration_text: str,
    story_profile: Optional[Dict[str, Any]] = None,
    scene_beats: Optional[List[Dict[str, Any]]] = None,
) -> Tuple[bool, List[str], str]:
    """
    Selects (is_modern, ordered_sets[1..5], primary_prop) from the 22-set library using:
    1. Negation-stripped clauses (so 'denizin ortasında değil, bulutların üstünde' rejects sea!)
    2. Title (3x) + body + scene_beats keyword scoring with thematic coherence
    3. Grounded drama/location selection (never pads romance/school stories with unrelated boardroom/podium!)
    """
    beats_blob = " ".join(str(b.get("description") or "") for b in (scene_beats or []))
    clean_title = _strip_negated_clauses(re.sub(r"\[[^\]]+\]:?", " ", title or ""))
    clean_body = _strip_negated_clauses(re.sub(r"\[[^\]]+\]:?", " ", f"{(narration_text or '')[:1600]} {beats_blob}"))
    title_low = f" {clean_title.lower()} "
    body_low = f" {clean_body.lower()} "
    combined_low = f"{title_low} {body_low}"

    pref_env = str(((story_profile or {}).get("host") or {}).get("studio_env") or "").strip()

    def _cnt(text_low: str, kw: str) -> int:
        return len(re.findall(rf"(?<!\w){re.escape(kw)}(?!\w)", text_low))

    scores: Dict[str, int] = {}
    for sid in ALL_SETS:
        sc = 0
        for kw in SET_KEYWORDS.get(sid, ()):
            sc += _cnt(title_low, kw) * 3 + min(3, _cnt(body_low, kw))
        scores[sid] = sc

    # Sky/Cloud + Tower/Lighthouse synergy ("Bulutların Üstündeki Kayıp Fener Kulesi" -> cloud_tower, NOT stormy_lighthouse)
    has_sky_cloud = any(_cnt(combined_low, kw) > 0 for kw in ("bulut", "bulutların", "gökyüzü", "yıldız tozu", "cloud", "sky", "stardust"))
    has_tower_beacon = any(_cnt(combined_low, kw) > 0 for kw in ("fener", "kule", "kulesi", "lighthouse", "altın ışık", "beacon"))
    has_real_sea = any(_cnt(combined_low, kw) > 0 for kw in ("gemi", "kaptan", "fırtına", "dalga", "ada", "okyanus", "ship", "storm", "ocean"))
    if has_sky_cloud and has_tower_beacon:
        scores["cloud_tower"] = scores.get("cloud_tower", 0) + 9
        if not has_real_sea:
            scores["stormy_lighthouse"] = 0

    best_set = max(ALL_SETS, key=lambda s: scores.get(s, 0))
    best_score = scores.get(best_set, 0)
    has_drama = _has_story_drama_cues(combined_low) or bool(scene_beats)

    if best_score == 0:
        if pref_env in MODERN_SETS:
            return True, [pref_env, "kitchen_tea", "world_podium"], DEFAULT_PROP_BY_SET.get(pref_env, "book")
        if pref_env in FANTASY_SETS:
            return False, [pref_env], DEFAULT_PROP_BY_SET.get(pref_env, "lantern")
        if has_drama:
            return True, ["bus_stop_morning", "bedroom_night"], "book"
        return True, ["bedroom_desk", "cafe_okey", "world_podium"], "book"

    is_modern = best_set in MODERN_SETS
    if is_modern:
        ranked_modern = sorted(
            [s for s in MODERN_SETS if scores.get(s, 0) > 0 or s == best_set],
            key=lambda s: (-scores.get(s, 0), MODERN_SETS.index(s)),
        )
        ordered: List[str] = [best_set]
        if has_drama:
            for cand in ranked_modern:
                if cand not in ordered:
                    ordered.append(cand)
                if len(ordered) >= 5:
                    break
        else:
            default_chain = ["bedroom_desk", "kitchen_tea", "office_boardroom", "world_podium"]
            for cand in ranked_modern + default_chain:
                if cand not in ordered:
                    ordered.append(cand)
                if len(ordered) >= 4:
                    break
        if any(_cnt(combined_low, k) > 0 for k in ("iq", "iq'n", "beyin", "zeka", "dahi")):
            hero_prop = "brain_glow"
        else:
            hero_prop = DEFAULT_PROP_BY_SET.get(best_set, "book")
        return True, ordered, hero_prop

    # Fantasy / Atmospheric single-world continuity: only add secondary sets if independently grounded (>= 3 score)
    ordered_fant: List[str] = [best_set]
    for s in sorted(FANTASY_SETS, key=lambda x: -scores.get(x, 0)):
        if s != best_set and scores.get(s, 0) >= 3 and len(ordered_fant) < 3:
            ordered_fant.append(s)

    hero_prop = DEFAULT_PROP_BY_SET.get(best_set, "lantern")
    return False, ordered_fant, hero_prop


def _build_cast_looks(
    roles: List[str],
    is_modern: bool,
    story_profile: Optional[Dict[str, Any]] = None,
    story_text: str = "",
) -> Dict[str, Dict[str, Any]]:
    host_cfg = (story_profile or {}).get("host") or {}
    cloak = host_cfg.get("cloak_hex") or ("#2b5b8c" if is_modern else "#1c2a48")
    accent = host_cfg.get("accent_hex") or "#f59e0b"
    host_species = str(host_cfg.get("species") or "lantern_cat").strip()
    is_mascot = host_species not in ("", "egghead", "egghead_host")
    sig_prop = str(host_cfg.get("signature_prop") or "lantern").strip()
    if sig_prop not in VALID_PROPS:
        sig_prop = "lantern"

    low_ctx = f" {(story_text or '').lower()} "
    is_youth_school = _has_youth_school_cues(low_ctx)
    has_tough_cousin = any(k in low_ctx for k in ("kuzen", "bilader", "sevgilisi var", "tuzak", "tehdit"))
    is_wise_elder = any(k in low_ctx for k in ("baba", "babam", "dede", "yaşlı", "ihtiyar", "amca", "father", "old man"))
    pres_mode = str((story_profile or {}).get("presentation_mode") or "in_scene_guide").strip()
    use_human_actors = bool(
        pres_mode in ("dramatic_reenactment", "host_bookends", "corner_pip")
        or _has_story_drama_cues(low_ctx)
        or is_youth_school
    )
    actor_species = "human_actor" if use_human_actors else "egghead"

    modern_presets: Dict[str, Dict[str, Any]] = {
        "narrator": {
            "species": host_species if is_mascot else "egghead",
            "furColor": host_cfg.get("fur_hex") or "#d98842",
            "bellyColor": host_cfg.get("belly_hex") or "#f7e3c4",
            "eyewear": host_cfg.get("eyewear") or "monocle",
            "signatureProp": sig_prop,
            "outfit": "hoodie",
            "cloth": cloak,
            "trim": accent,
            "glasses": "round",
            "hairStyle": "spiky",
            "hairColor": "#2c2238",
            "hat": None,
            "height": 1.56 if host_species == "wise_uncle" else (1.38 if is_mascot else 1.72),
        },
        "male_1": {
            "species": actor_species,
            "archetype": "student_boy" if is_youth_school else "modern_adult_m",
            "skinColor": "#efc3a0",
            "hairColor": "#261c24",
            "cloth": "#2d4a6e" if is_youth_school else "#2f6b5d",
            "bellyColor": "#f8f4ec",
            "pantsColor": "#25344f",
            "backpack": is_youth_school,
            "height": 1.72,
        },
        "male_2": {
            "species": actor_species,
            "archetype": "friend_boy" if is_youth_school else "modern_adult_m",
            "skinColor": "#e8ba94",
            "hairColor": "#2b211c",
            "cloth": "#3d6b59" if is_youth_school else "#344478",
            "bellyColor": "#f4f1ea",
            "pantsColor": "#2c3442",
            "height": 1.74,
        },
        "female_1": {
            "species": actor_species,
            "archetype": "student_girl" if is_youth_school else "modern_adult_f",
            "skinColor": "#f4cdb0",
            "hairColor": "#3b232d",
            "cloth": "#9b3d5c",
            "bellyColor": "#fdf8f0",
            "pantsColor": "#272a42",
            "accent": "#fbbf24",
            "skirt": is_youth_school,
            "backpack": is_youth_school,
            "height": 1.65,
        },
        "female_2": {
            "species": actor_species,
            "archetype": "student_girl" if is_youth_school else "modern_adult_f",
            "skinColor": "#f0c4a4",
            "hairColor": "#241b29",
            "cloth": "#5d4685",
            "bellyColor": "#f8f4ec",
            "pantsColor": "#1f2538",
            "accent": "#38bdf8",
            "skirt": False,
            "backpack": False,
            "height": 1.66,
        },
        "elder_mystery": {
            "species": actor_species,
            "archetype": "cousin_tough" if (not is_wise_elder and (is_youth_school or has_tough_cousin)) else "modern_adult_m",
            "skinColor": "#dfb08c" if (not is_wise_elder and (is_youth_school or has_tough_cousin)) else "#e6bfa0",
            "hairColor": "#cbd5e1" if is_wise_elder else ("#1e202b" if (is_youth_school or has_tough_cousin) else "#64748b"),
            "cloth": "#334155" if is_wise_elder else ("#1f2433" if (is_youth_school or has_tough_cousin) else "#2a2b4c"),
            "bellyColor": "#e2e8f0" if is_wise_elder else ("#141720" if (is_youth_school or has_tough_cousin) else "#f1ede4"),
            "pantsColor": "#1e293b" if is_wise_elder else "#1a1d28",
            "eyewear": "round" if is_wise_elder else ("vintage_tinted" if (is_youth_school or has_tough_cousin) else "round"),
            "beard": "#cbd5e1" if is_wise_elder else None,
            "height": 1.69 if is_wise_elder else 1.77,
        },
    }

    fantasy_presets: Dict[str, Dict[str, Any]] = {
        "narrator": {
            "species": host_species if is_mascot else "egghead",
            "furColor": host_cfg.get("fur_hex") or "#d98842",
            "bellyColor": host_cfg.get("belly_hex") or "#f7e3c4",
            "eyewear": host_cfg.get("eyewear") or "monocle",
            "signatureProp": sig_prop,
            "outfit": "cloak",
            "body": "robe",
            "cloth": cloak,
            "trim": accent,
            "hat": None if is_mascot else "hood",
            "hatColor": cloak,
            "height": 1.56 if host_species == "wise_uncle" else (1.38 if is_mascot else 1.74),
        },
        "male_1": {
            "species": actor_species,
            "archetype": "modern_adult_m",
            "outfit": "coat",
            "cloth": "#8f4a2e",
            "height": 1.72,
        },
        "male_2": {
            "species": actor_species,
            "archetype": "modern_adult_m",
            "outfit": "coat",
            "cloth": "#28587a",
            "height": 1.75,
        },
        "female_1": {
            "species": actor_species,
            "archetype": "modern_adult_f",
            "outfit": "coat",
            "cloth": "#9e3458",
            "hairStyle": "long",
            "hairColor": "#3e2236",
            "height": 1.66,
        },
        "female_2": {
            "species": actor_species,
            "archetype": "modern_adult_f",
            "outfit": "coat",
            "cloth": "#3c7a62",
            "hairStyle": "bun",
            "hairColor": "#2d2030",
            "height": 1.67,
        },
        "elder_mystery": {
            "species": actor_species,
            "archetype": "modern_adult_m",
            "outfit": "coat",
            "cloth": "#443b35",
            "hairColor": "#a7a29a",
            "beard": "#a7a29a",
            "height": 1.78,
        },
    }

    has_explicit_wizard = any(
        cue in low_ctx for cue in ("büyücü", "sihirbaz", "wizard", "sorcerer")
    )
    source = modern_presets if is_modern else fantasy_presets
    cast: Dict[str, Dict[str, Any]] = {}
    used = list(dict.fromkeys(["narrator", *(roles or ["narrator"])]))
    for role in used:
        cast[role] = dict(source.get(role) or source["narrator"])
    if has_explicit_wizard and "elder_mystery" in cast:
        cast["elder_mystery"].update(
            {
                "outfit": "robe",
                "body": "robe",
                "cloth": "#44306e",
                "trim": "#e6b84c",
                "hat": "wizard",
                "hatColor": "#36255c",
                "beard": "#dde2f0",
                "beardLen": 0.78,
            }
        )
    # Thematic headwear for Reel-style outdoor genres
    if any(k in low_ctx for k in ("kovboy", "cowboy", "vahşi batı", "saloon", "şerif", "sheriff", "düello", "duel")):
        for r_idx, r_name in enumerate([r for r in cast.keys() if r != "narrator"][:3]):
            cast[r_name]["hat"] = "cowboy_hat"
            cast[r_name]["hatColor"] = "#4a3020" if r_idx % 2 == 0 else "#a1622e"
    elif any(k in low_ctx for k in ("roket", "rocket", "küçük robot", "little robot")):
        for r_name in [r for r in cast.keys() if r != "narrator"][:1]:
            cast[r_name]["hat"] = "robot_antenna"
            cast[r_name]["hatColor"] = "#38bdf8"
            cast[r_name]["cloth"] = "#475569"
    elif any(k in low_ctx for k in ("asker", "soldier", "regiment", "tabur", "broughton")):
        for r_name in [r for r in cast.keys() if r != "narrator"][:2]:
            cast[r_name]["hat"] = "soldier_shako"
            cast[r_name]["hatColor"] = "#1e293b"
    return cast


def _find_phrase_time(
    phrase: str,
    words: List[Dict[str, Any]],
    duration_sec: float,
    fallback_pos_ratio: float = 0.5,
) -> float:
    """Finds the best real word timestamp matching `phrase` (or falls back proportionally)."""
    clean_tokens = [re.sub(r"[^\wçğıöşü]", "", tok.lower()) for tok in (phrase or "").split() if re.sub(r"[^\wçğıöşü]", "", tok.lower())]
    if words and clean_tokens:
        target0 = clean_tokens[0]
        target1 = clean_tokens[1] if len(clean_tokens) > 1 else None
        for idx, w in enumerate(words):
            wt = re.sub(r"[^\wçğıöşü]", "", str(w.get("word") or "").lower())
            if not wt:
                continue
            if wt == target0 or (len(target0) >= 4 and wt.startswith(target0[:4])):
                if target1 is None:
                    return round(float(w.get("start", 0.0)), 3)
                if idx + 1 < len(words):
                    nt = re.sub(r"[^\wçğıöşü]", "", str(words[idx + 1].get("word") or "").lower())
                    if nt == target1 or (len(target1) >= 4 and nt.startswith(target1[:4])):
                        return round(float(w.get("start", 0.0)), 3)
        # Single first-token pass
        for w in words:
            wt = re.sub(r"[^\wçğıöşü]", "", str(w.get("word") or "").lower())
            if wt == target0:
                return round(float(w.get("start", 0.0)), 3)
    return round(max(0.15, min(max(0.5, duration_sec - 0.5), duration_sec * fallback_pos_ratio)), 3)


def _extract_comic_overlays(
    title: str,
    narration_text: str,
    duration_sec: float,
    phases: List[Dict[str, Any]],
    is_modern: bool = True,
    words_data: Optional[Dict[str, Any]] = None,
    story_profile: Optional[Dict[str, Any]] = None,
    lang: str = "tr",
) -> Dict[str, Any]:
    """
    Builds clean genre-aware overlays + 6 viral staccato HUD/overlay layers (@maveratropi & @merakettiler):
    - `status_hud`: Top day/episode + numeric target/remaining + alert badge
    - `chip_stacks`: Popping pill chips for comma-separated staccato item lists
    - `quote_bubbles`: Punchy quote/verdict badges ('KAYITLARDA YOK.', 'ONAYLANDI!')
    - `message_cards`: Notification card when phone/screen message hits
    - `ecg_pulses`: Animated heart-rate / shock waveform
    - `choice_cards`: Interactive A/B ending card ONLY when allowed by `interactive_choice_ending`
    - `strike_escalations` & `countdowns` + backward-compatible `badges`, `counters`, `bursts`
    """
    badges: List[Dict[str, Any]] = []
    counters: List[Dict[str, Any]] = []
    bursts: List[Dict[str, Any]] = []
    chip_stacks: List[Dict[str, Any]] = []
    quote_bubbles: List[Dict[str, Any]] = []
    message_cards: List[Dict[str, Any]] = []
    ecg_pulses: List[Dict[str, Any]] = []
    strike_escalations: List[Dict[str, Any]] = []
    countdowns: List[Dict[str, Any]] = []
    choice_cards: List[Dict[str, Any]] = []
    status_hud: Optional[Dict[str, Any]] = None

    raw_src = f"{title} {narration_text}"
    clean_narr = re.sub(r"\[[A-Za-zÇĞİÖŞÜçğıöşü0-9_\-\s]+\]\s*:?\s*", " ", narration_text or "")
    clean_narr = re.sub(r"\s+", " ", clean_narr).strip()
    clean_title = re.sub(r"\[[A-Za-zÇĞİÖŞÜçğıöşü0-9_\-\s]+\]:?", "", title or "")
    clean_title = re.sub(r"[*`#_~]+", "", clean_title)
    clean_title = re.sub(r"(?i)^\s*(?:video\s+ba[şs]l[ıi][ğg][ıi]|ba[şs]l[ıi]k|title)\s*:?\s*", "", clean_title).strip()
    words = list((words_data or {}).get("words") or [])
    sp_cfg = dict(story_profile or {})
    narr_style = str(sp_cfg.get("narration_style") or "staccato_hud_ab").strip()
    allow_choice_ending = sp_cfg.get("interactive_choice_ending", True) is not False
    is_tr = not str(lang or "tr").lower().startswith("en")

    def _up(s: str) -> str:
        txt = str(s or "")
        return txt.replace("i", "İ").replace("ı", "I").upper() if is_tr else txt.upper()

    def _fit_words(s: str, max_chars: int = 44) -> str:
        s_clean = re.sub(r"\s+", " ", s or "").strip()
        if len(s_clean) <= max_chars:
            return _up(s_clean or "YENİ HİKAYE")
        acc: List[str] = []
        for w in s_clean.split():
            cand = " ".join(acc + [w])
            if len(cand) <= max_chars or not acc:
                acc.append(w)
            else:
                break
        return _up(" ".join(acc) if acc else "YENİ HİKAYE")

    short_badge = _fit_words(clean_title, 44)
    if is_modern:
        badges.append({"text": f"⚡ {short_badge}", "start": 0.15, "end": min(4.2, duration_sec * 0.25)})
    else:
        badges.append({"text": f"✦ {short_badge}", "start": 0.15, "end": min(3.2, duration_sec * 0.20)})

    # 1. Status HUD extraction (Day X/Y + currency/counter milestones + alert cues)
    m_day_slash = re.search(r"\b(\d{1,2})\s*/\s*(\d{1,2})\b", clean_narr)
    m_day_num = re.search(r"\b(\d{1,2})\.\s*g[uü]n\b|\bg[uü]n\s*(\d{1,2})\b|\b(\d{1,2})\s*g[uü]n\b", clean_narr, re.IGNORECASE)
    money_matches = list(re.finditer(
        r"(\$?\s*\d[\d\.\,]*\s*(?:milyon|milyar|bin|million|billion)?\s*(?:dolar|tl|euro|\$))",
        clean_narr,
        flags=re.IGNORECASE,
    ))
    kural_m = re.search(r"\b(kural\s*\d*|son uyar[ıi]|uyar[ıi]\s*\d*/?\d*)\b", clean_narr, re.IGNORECASE)
    if narr_style != "classic_storybook" and (m_day_slash or m_day_num or money_matches or kural_m):
        day_lbl = (
            f"GÜN {m_day_slash.group(1)}/{m_day_slash.group(2)}"
            if m_day_slash
            else (f"GÜN {m_day_num.group(1) or m_day_num.group(2) or m_day_num.group(3)}" if m_day_num else "BÖLÜM")
        )
        hud_steps: List[Dict[str, Any]] = []
        last_main_val = ""
        for idx_m, mm in enumerate(money_matches[:6]):
            val_txt = _up(re.sub(r"\s+", " ", mm.group(1)).strip())
            pos_r = mm.start() / max(1, len(clean_narr))
            t_hit = 0.0 if idx_m == 0 else _find_phrase_time(mm.group(1), words, duration_sec, pos_r)
            win_ctx = clean_narr[max(0, mm.start() - 28) : min(len(clean_narr), mm.end() + 28)].lower()
            is_rem = any(w in win_ctx for w in ("kalan", "remaining", "bakiye", "left"))
            is_expense = (idx_m > 0) and (not is_rem) and any(
                w in win_ctx for w in ("ücret", "ucret", "fatura", "kesildi", "ceza", "harcanan", "harcadı", "ödedi", "fee", "spent", "cost", "fine", "tax", "vergi")
            )
            if is_expense and last_main_val:
                hud_steps.append({
                    "t": round(t_hit, 2),
                    "main": last_main_val,
                    "sub": f"SON HARCAMA: {val_txt}",
                })
            else:
                last_main_val = val_txt
                hud_steps.append({
                    "t": round(t_hit, 2),
                    "main": val_txt,
                    "sub": ("KALAN / GÜNCEL DURUM" if is_rem else (_up(clean_title[:28]) if clean_title else "")),
                })
        init_main = hud_steps[0]["main"] if hud_steps else _fit_words(clean_title, 26)
        alert_lbl = _up(kural_m.group(1).strip()) if kural_m else ""
        if kural_m and not any(st.get("alert") for st in hud_steps):
            t_al = _find_phrase_time(kural_m.group(1), words, duration_sec, kural_m.start() / max(1, len(clean_narr)))
            hud_steps.append({"t": round(t_al, 2), "alert": f"⚠ {alert_lbl}"})
        status_hud = {
            "day_label": day_lbl,
            "value_label": init_main,
            "sub_label": hud_steps[0]["sub"] if hud_steps else "",
            "alert_label": "",
            "steps": hud_steps,
            "start": 0.25,
            "end": round(max(2.0, duration_sec - 0.15), 2),
        }

    # 2. Extract comma-separated feature/item lists into popping chip_stacks (3-5 crisp items)
    sentences = [s.strip() for s in re.split(r"(?<=[.!?…])\s+", clean_narr) if s.strip()]
    for sent in sentences:
        if len(chip_stacks) >= 3:
            break
        parts = [p.strip(" .!?\"") for p in sent.split(",") if p.strip(" .!?\"")]
        if 3 <= len(parts) <= 5 and all(1 <= len(p.split()) <= 3 for p in parts):
            sent_pos = clean_narr.find(sent)
            base_r = max(0.05, sent_pos / max(1, len(clean_narr)))
            items_cs: List[Dict[str, Any]] = []
            for idx_p, part_txt in enumerate(parts):
                t_part = _find_phrase_time(part_txt, words, duration_sec, min(0.92, base_r + idx_p * 0.025))
                items_cs.append({
                    "label": _up(part_txt[:26]),
                    "t": round(t_part, 2),
                    "tone": "dark" if idx_p == len(parts) - 1 else "light",
                })
            t_start = items_cs[0]["t"]
            t_end = min(duration_sec - 0.4, items_cs[-1]["t"] + 1.85)
            chip_stacks.append({"items": items_cs, "start": round(max(0.2, t_start - 0.08), 2), "end": round(max(t_start + 1.2, t_end), 2)})

    # 3. Punchy verdict / quote bubbles ('ONAYLANDI', 'KAYITLARDA YOK', short <=4w exclamation or quoted lines)
    verdict_patterns = [
        (r"\b(onayland[ıi]|kabul edildi)\b", "ok"),
        (r"\b(kay[ıi]tlarda(?:\s+\w+)?\s+yok|yasak|reddedildi|uyar[ıi])\b", "danger"),
        (r"\b(deniz tutmas[ıi]|piyango\??|ne yaps[ıi]n\??)\b", "gold"),
    ]
    for pat, st_tone in verdict_patterns:
        for vm in re.finditer(pat, clean_narr, flags=re.IGNORECASE):
            if len(quote_bubbles) >= 3:
                break
            t_v = _find_phrase_time(vm.group(1), words, duration_sec, vm.start() / max(1, len(clean_narr)))
            quote_bubbles.append({
                "text": _up(vm.group(1).strip()),
                "style": st_tone,
                "start": round(max(0.2, t_v - 0.08), 2),
                "end": round(min(duration_sec - 0.25, t_v + 1.9), 2),
            })

    # 4. Phone/Screen Message cards (classic 'mesaj geldi' + dramatic WhatsApp incoming reply e.g. [GIZEMLI])
    msg_m = re.search(r"(?:telefonuna|ekran[ıi]nda|ekranda)?\s*bir\s+mesaj(?:\s+daha)?\s*(?:geldi|belirdi|g[oö]r[uü]nd[uü])[:.,]?\s*([^.!?\n]{4,75})?", clean_narr, flags=re.IGNORECASE)
    if msg_m:
        idx_ms = msg_m.start()
        t_ms = _find_phrase_time("mesaj", words, duration_sec, idx_ms / max(1, len(clean_narr)))
        body_raw = (msg_m.group(1) or "").strip(" :.,\"“”")
        if not body_raw:
            after_tail = clean_narr[msg_m.end():].strip()
            nxt_sent = re.split(r"[.!?…]", after_tail)[0].strip()
            body_raw = nxt_sent[:58] if nxt_sent else "YENİ BİLDİRİM ALINDI"
        message_cards.append({
            "header": "📩 YENİ MESAJ",
            "body": _up(body_raw[:54]),
            "start": round(max(0.3, t_ms - 0.10), 2),
            "end": round(min(duration_sec - 0.3, t_ms + 3.2), 2),
        })
    elif "whatsapp" in clean_narr.lower() or "gelen cevap" in clean_narr.lower() or (
        "[gizemli]" in (narration_text or "").lower()
        and any(w in clean_narr.lower() for w in ("mesaj", "telefon", "ekran", "bildirim", "yazdı"))
    ):
        m_wa = re.search(r"\[(?:GIZEMLI|GİZEMLİ)\]\s*:?\s*[\"“]?([^\"”\n]{4,140})[\"”]?", narration_text or "", flags=re.IGNORECASE)
        if m_wa:
            wa_txt = m_wa.group(1).strip()
            t_ms = _find_phrase_time(wa_txt[:22], words, duration_sec, 0.72)
            message_cards.append({
                "header": "💬 WHATSAPP — YENİ MESAJ",
                "style": "whatsapp",
                "body": wa_txt[:110],
                "start": round(max(0.3, t_ms - 0.25), 2),
                "end": round(min(duration_sec - 0.3, t_ms + 3.8), 2),
            })

    # Drama-specific highlights ("Yetersiz Bakiye!", "2.5 AYDA 90 KG -> 80 KG")
    has_drama_overlay = _has_story_drama_cues(clean_narr.lower())
    m_bakiye = re.search(r"\b(yetersiz\s+bakiye)\b", clean_narr, flags=re.IGNORECASE)
    if m_bakiye:
        t_bk = _find_phrase_time("yetersiz bakiye", words, duration_sec, m_bakiye.start() / max(1, len(clean_narr)))
        quote_bubbles.append({
            "text": "⛔ YETERSİZ BAKİYE!",
            "style": "danger",
            "start": round(max(0.3, t_bk - 0.12), 2),
            "end": round(min(duration_sec - 0.25, t_bk + 2.4), 2),
        })
    m_kg = re.search(r"(?:doksan|90)\s*kilo\w*\s*(?:seksen|80)\s*kilo\w*", clean_narr, flags=re.IGNORECASE)
    if m_kg:
        t_kg = _find_phrase_time(m_kg.group(0)[:18], words, duration_sec, m_kg.start() / max(1, len(clean_narr)))
        quote_bubbles.append({
            "text": "🏃 2.5 AYDA: 90 KG → 80 KG",
            "style": "gold",
            "start": round(max(0.3, t_kg - 0.35), 2),
            "end": round(min(duration_sec - 0.25, t_kg + 2.6), 2),
        })
    m_true_end = re.search(r"(gerçek\s+bir\s+hik[aâ]ye\w*|hik[aâ]ye\w*\s+sonu)", clean_narr, flags=re.IGNORECASE)
    if m_true_end:
        t_te = _find_phrase_time(
            m_true_end.group(0)[:20],
            words,
            duration_sec,
            max(0.84, m_true_end.start() / max(1, len(clean_narr))),
        )
        end_te = min(round(duration_sec - 0.1, 2), max(round(t_te + 2.8, 2), round(duration_sec - 0.15, 2)))
        quote_bubbles.append({
            "text": "✦ GERÇEK BİR HİKAYEDİR — HİKAYENİN SONU",
            "style": "gold",
            "start": round(max(0.5, min(t_te - 0.35, end_te - 1.2)), 2),
            "end": end_te,
        })

    # 5. ECG Pulse / Heartbeat spike
    ecg_m = re.search(r"\b(kalbi[nm]|donup kal|ağz[ıi] kurudu|nefes\w* kesil|nabz[ıi])\b", clean_narr, flags=re.IGNORECASE)
    if ecg_m:
        t_e = _find_phrase_time(ecg_m.group(1), words, duration_sec, ecg_m.start() / max(1, len(clean_narr)))
        ecg_pulses.append({
            "bpm": 168,
            "start": round(max(0.3, t_e - 0.08), 2),
            "end": round(min(duration_sec - 0.3, t_e + 2.6), 2),
        })

    # 6. Strike escalations ("100 değil, 1.000 değil, 1.000.000") & Countdowns ("10 9 8" / "3 2 1")
    strike_m = re.search(r"(\d[\d\.\,]*)\s+de[gğ]il[,;\s]+(\d[\d\.\,]*)", clean_narr, flags=re.IGNORECASE)
    if strike_m:
        t_st = _find_phrase_time(strike_m.group(1), words, duration_sec, strike_m.start() / max(1, len(clean_narr)))
        strike_escalations.append({
            "old_text": strike_m.group(1).strip(),
            "new_text": strike_m.group(2).strip(),
            "start": round(max(0.2, t_st - 0.08), 2),
            "end": round(min(duration_sec - 0.4, t_st + 2.5), 2),
        })

    cd_m = re.search(r"\b(10|9|5|3)[\s,]+(9|8|4|2)[\s,]+(8|7|3|1)\b", clean_narr)
    if cd_m:
        t_cd = _find_phrase_time(cd_m.group(1), words, duration_sec, cd_m.start() / max(1, len(clean_narr)))
        for idx_c, g_val in enumerate(cd_m.groups()):
            countdowns.append({
                "text": g_val,
                "start": round(t_cd + idx_c * 0.8, 2),
                "end": round(min(duration_sec - 0.2, t_cd + (idx_c + 1) * 0.8), 2),
            })

    # 7. Interactive A/B choice cards ONLY when allowed (`interactive_choice_ending` != False) AND choices exist in text
    def _clean_choice(raw_opt: str, max_len: int = 48) -> str:
        txt = re.split(r"\s+(?:[AB][.:)]|Yorumlara\b|Comment\b)", raw_opt or "", maxsplit=1, flags=re.IGNORECASE)[0]
        return re.sub(r"\s+", " ", txt).strip(" .,:;!?\"“”")[:max_len]

    if allow_choice_ending:
        m_a = re.search(r"(?:^|\n|\s)A[.:)]\s*([^\n.!?]{4,75})", clean_narr)
        m_b = re.search(r"(?:^|\n|\s)B[.:)]\s*([^\n.!?]{4,75})", clean_narr)
        if m_a and m_b:
            opt_a_clean = _clean_choice(m_a.group(1), 48)
            opt_b_clean = _clean_choice(m_b.group(1), 48)
            if opt_a_clean and opt_b_clean:
                t_ab = _find_phrase_time(opt_a_clean, words, duration_sec, max(0.68, m_a.start() / max(1, len(clean_narr))))
                choice_cards.append({
                    "option_a": opt_a_clean,
                    "option_b": opt_b_clean,
                    "cta": "YORUMLARA A YA DA B YAZIN!",
                    "start": round(max(1.5, t_ab - 0.18), 2),
                    "end": round(duration_sec, 2),
                })

    # Animated counter when Status HUD isn't already occupying top (skip on emotional love/school drama stories unless money/IQ)
    num_matches = re.findall(r"(\d[\d\.\,]{1,10})\s*(iq|sayfa|kat|saat|yıl|gün|dk|milyon|katı)?", raw_src, flags=re.IGNORECASE)
    if num_matches and not status_hud and not strike_escalations and not (has_drama_overlay and not any(u in raw_src.lower() for u in ("milyon", "dolar", "iq", "sayfa"))):
        raw_num, unit = num_matches[0]
        digits = re.sub(r"[^\d]", "", raw_num)
        try:
            target_val = int(digits)
        except ValueError:
            target_val = 100
        if target_val >= 10:
            t_mid = next((p["start_sec"] for p in phases if p["phase"] == ShortMicroPhase.DEBATE_AND_FUN.value), duration_sec * 0.25)
            counters.append(
                {
                    "prefix": "🚀 ",
                    "from": max(1, target_val // 20),
                    "to": target_val,
                    "suffix": _up(unit or ""),
                    "start": round(max(1.2, t_mid), 2),
                    "end": round(min(duration_sec - 1.5, max(1.2, t_mid) + 3.4), 2),
                }
            )

    if is_modern and narr_style != "classic_storybook" and not has_drama_overlay:
        p_mid = next((p for p in phases if p["phase"] == ShortMicroPhase.MIDPOINT_TWIST.value), None)
        if p_mid:
            if not status_hud:
                badges.append(
                    {
                        "text": f"🔥 {_fit_words(clean_title, 34)}",
                        "start": round(p_mid["start_sec"], 2),
                        "end": round(min(duration_sec - 1.2, p_mid["end_sec"]), 2),
                    }
                )
            bursts.append(
                {
                    "text": "TERS KÖŞE!",
                    "start": round(p_mid["start_sec"], 2),
                    "end": round(min(duration_sec - 0.5, p_mid["start_sec"] + 1.15), 2),
                    "x": 0.5,
                    "y": 0.23,
                    "rot": -4,
                    "color": "#ffe03b",
                }
            )

    return {
        "badges": badges,
        "counters": counters,
        "bursts": bursts,
        "status_hud": status_hud,
        "chip_stacks": chip_stacks,
        "quote_bubbles": quote_bubbles,
        "message_cards": message_cards,
        "ecg_pulses": ecg_pulses,
        "strike_escalations": strike_escalations,
        "countdowns": countdowns,
        "choice_cards": choice_cards,
    }


def _extract_beat_context_text(
    s_t: float,
    e_t: float,
    words: List[Dict[str, Any]],
    clean_timeline: List[Dict[str, Any]],
    scene_beats: Optional[List[Dict[str, Any]]],
    dur: float,
) -> str:
    parts: List[str] = []
    if words:
        bw = [str(w.get("word") or "") for w in words if float(w.get("start", 0.0)) >= s_t - 0.12 and float(w.get("start", 0.0)) <= e_t + 0.12]
        if bw:
            parts.append(" ".join(bw))
    if not parts and clean_timeline:
        mid = (s_t + e_t) * 0.5
        tr = next((t for t in clean_timeline if t["start_sec"] <= mid <= t["end_sec"]), None)
        if tr:
            parts.append(str(tr.get("text") or ""))
    if scene_beats:
        mid_norm = ((s_t + e_t) * 0.5) / max(1.0, dur)
        for sb_item in scene_beats:
            bs = sb_item.get("start_sec")
            be = sb_item.get("end_sec")
            if bs is not None and be is not None and bs <= ((s_t + e_t) * 0.5) <= be + 0.5:
                parts.append(str(sb_item.get("description") or ""))
                break
        else:
            sb_idx = min(len(scene_beats) - 1, int(mid_norm * len(scene_beats)))
            parts.append(str(scene_beats[sb_idx].get("description") or ""))
    return " ".join(parts).strip()


def _match_beat_set(
    beat_text: str,
    is_modern: bool,
    prev_set: str,
    fallback_set: str,
) -> str:
    """Matches an individual shot beat's exact text/location onto the best 3D set."""
    low = f" {(beat_text or '').lower()} "
    if not is_modern:
        return fallback_set
    rules: List[Tuple[str, Tuple[str, ...]]] = [
        ("city_bus_interior", ("otobüsün kapı", "otobüs kapı", "otobüse bin", "otobüs içi", "kartını okut", "kartını bas", "yetersiz bakiye", "koltuk", "yerime basabilir")),
        ("bus_stop_morning", ("otobüs durağ", "boş durak", "aynı durak", "boş kalan durak", "durakta", "durak", "uzaktan geçen okul otobüs", "okul otobüsüne son")),
        ("city_bus_interior", ("otobüs",)),
        ("park_morning_run", ("koşu", "sabah koş", "doksan kilodan", "seksen kiloya", "90 kg", "80 kg", "zayıfla", "değişim sürec")),
        ("rainy_street_night", ("yağmur", "yağmurlu", "karanlık akşam", "hıçkıra", "tek başına ağla")),
        ("bedroom_night", ("ayna", "eve koş", "eve gitti", "odasında", "ekran", "bildirim", "bilader", "kuzenimin", "tamam yaz")),
        ("school_classroom", ("sınıf", "sınıfta", "okul", "lise 3", "sırasına", "zil", "tüyo", "akıl verd")),
        ("bedroom_night", ("whatsapp",)),
        ("cafe_okey", ("kafe", "kahve", "kıraathane")),
        ("kitchen_tea", ("çay", "kahvaltı", "mutfak")),
        ("office_boardroom", ("ofis", "patron", "şirket", "toplantı", "milyon dolar")),
        ("world_podium", ("dünya rekor", "dünya şampiyon", "podyum", "ödül tören", "şampiyonluk", "rekor kırd")),
    ]
    for set_name, kws in rules:
        if any(k in low for k in kws):
            return set_name
    return prev_set or fallback_set


def _choreograph_beat_actors(
    beat_text: str,
    sp_role: str,
    cur_set: str,
    cast: Dict[str, Any],
    prev_actors: Dict[str, Any],
    switched_set: bool,
    is_modern: bool,
    story_text: str = "",
) -> Dict[str, Any]:
    """Builds acting choreography (cast placement, expressions, animations, and props) for story action beats."""
    low = f" {(beat_text or '').lower()} "
    ctx_all = f" {(story_text or '').lower()} {low} "

    is_mystery_thriller = any(k in ctx_all for k in (
        "fener", "fırtına", "telsiz", "kayıp", "cinayet", "gizem", "karanlık",
        "tehlike", "sis", "cep saati", "sinyal", "kayalık", "ihanet", "şüphe",
        "kilitli", "bodrum", "saatçi", "dişli", "kaset", "tekne",
    ))
    is_romance_ctx = any(k in ctx_all for k in (
        "aşık", "flört", "sevgili", "ilk görüş", "kalbine gömdü", "hoşlan",
        "numara tutuştur", "kalbinin", "evlenme",
    ))
    is_bus_card_ctx = any(k in ctx_all for k in (
        "otobüs", "yetersiz bakiye", "kartını okut", "bakiye kalmamış", "basabilir misin",
    ))

    # Detect offscreen radio/recording/phone voice so a remote speaker (e.g. missing father on radio) is NOT spawned physically next to the hero
    _offscreen_cues = ("telsiz", "çağrı kodu", "kayıttan", "kaset", "hoparlör", "frekans", "sinyal", "hatta", "boğuk", "radyo", "cızırd")
    _physical_arrival_cues = ("karşılaştı", "güvertede", "kapıda karşı", "içeri girdi", "önünde dur")
    is_offscreen_voice = (
        sp_role in ("male_2", "elder_mystery")
        and any(k in low for k in _offscreen_cues)
        and not any(k in low for k in _physical_arrival_cues)
    )

    has_female = "female_1" in cast and (
        sp_role == "female_1"
        or any(k in low for k in (
            "kız", "kadın", "anne", "abla", "eşim", "karısı", "ece",
            "reddet", "sevgili", "kartını bas", "hemşire", "öğretmen",
            "ikisi", "beraber", "harita", "woman", "girl", "mother",
        ))
    )
    has_female_2 = "female_2" in cast and (
        sp_role == "female_2"
        or any(k in low for k in ("teyze", "nine", "anneanne", "babaanne", "yaşlı kadın", "kız kardeş", "grandmother", "aunt"))
    )
    has_friend = "male_2" in cast and (not is_offscreen_voice) and (
        sp_role == "male_2"
        or any(k in low for k in (
            "arkadaş", "kanka", "dost", "sınıfta", "tüyo", "akıl verd", "numarasını",
            "uzat", "yaklaştı", "avukat", "polis", "doktor", "patron", "komşu",
            "müdür", "garson", "şoför", "memur", "kardeşim", "lawyer", "officer", "friend",
        ))
        or (any(k in low for k in _physical_arrival_cues) and "cem" in low)
    )
    has_cousin = "elder_mystery" in cast and (not is_offscreen_voice) and (
        sp_role == "elder_mystery"
        or (
            not is_mystery_thriller
            and any(k in low for k in (
                "kuzen", "bilader", "gelen cevap", "sevgilisi var", "şaka", "yazma",
                "baba", "babam", "dede", "yaşlı", "ihtiyar", "amca", "dayı", "yabancı",
                "gizemli", "father", "old man", "elder", "stranger",
            ))
        )
        or (
            is_mystery_thriller
            and any(k in low for k in ("yaşlı adam", "ihtiyar", "yabancı", "kapıda biri", "siluet"))
        )
    )

    is_crying = any(k in low for k in ("ağla", "hıçkıra", "çaresiz", "yıkılan", "yılmıştı", "vazgeç", "gözyaş"))
    is_running = (cur_set == "park_morning_run") or (
        cur_set not in ("bus_stop_morning", "city_bus_interior", "neighborhood_street", "clockmaker_workshop", "stormy_lighthouse")
        and any(k in low for k in ("koş", "90", "80", "kilo"))
    )
    is_bakiye = is_bus_card_ctx and any(k in low for k in ("yetersiz bakiye", "kartını okut", "bakiye kalmamış", "basabilir misin"))
    is_girl_tap = "kartını basıp" in low or "kartını basar" in low
    is_heart = is_romance_ctx and any(k in low for k in ("aşık", "kalbi", "ilk görüş", "kalbinin", "havalara", "flört", "sevgili"))
    is_reject = (is_romance_ctx or is_bus_card_ctx) and any(k in low for k in (
        "reddet", "hayır", "soğuk", "dünyasını başına", "tuzak", "şaka", "kuzen", "bilader",
        "tamam", "hançer", "paramparça", "kalbine gömdü", "canı yanıyordu", "üzülmesini istemedi", "kırgın",
    ))
    is_radio = any(k in low for k in ("telsiz", "frekans", "çağrı kodu", "sinyal", "hoparlör", "kaset"))
    is_watch = any(k in low for k in ("cep saati", "saat", "dişli", "çark", "yay"))
    is_phone = (not is_radio) and (
        cur_set == "bedroom_night"
        or (any(k in low for k in ("whatsapp", "mesaj", "telefon", "ekran", "cevap", "numara")) and "numarayı veren" not in low)
    )
    is_note = any(k in low for k in ("al bu numarası", "numara tutuştur", "bir telefon numarası", "notunu buldu", "notu"))
    is_slumped = is_crying or any(k in low for k in ("sırasına oturmuş", "başını koymuş", "vazgeçmeyi", "donup kaldı"))
    is_relief = any(k in low for k in ("gülümsedi", "kurtuldu", "güvende", "gün doğarken", "doğru liman", "yatış"))

    def _lead_spec(
        pos_x: float,
        look_dir: float,
        is_lead_speaking: bool,
        partner_speaking: bool = False,
    ) -> Dict[str, Any]:
        if is_offscreen_voice:
            expr = "shocked" if any(k in low for k in ("sakın", "kayıp", "hâlâ", "hala", "durma")) else "tense"
        elif partner_speaking:
            expr = "tense" if is_mystery_thriller else ("worried" if (is_crying or is_reject or is_bakiye or is_slumped) else "focused")
        elif is_mystery_thriller:
            if is_relief:
                expr = "proud"
            elif any(k in low for k in ("vuruldu", "kapan", "kesildi", "koptu", "karardı", "sarsıldı", "belirdi")):
                expr = "shocked"
            elif any(k in low for k in ("tehlike", "fırtına", "sürüklen", "karanlık", "panik", "korku", "sakın")):
                expr = "scared"
            else:
                expr = "tense"
        else:
            expr = "worried" if (is_crying or is_reject or is_bakiye or is_slumped) else (
                "surprised" if (is_heart or "donup" in low or "cevap" in low) else (
                    "focused" if is_running else ("smile" if is_lead_speaking else "focused")
                )
            )
        prop_r: Optional[str] = None
        if is_bakiye:
            prop_r = "bus_card"
        elif is_watch and cur_set in ("clockmaker_workshop", "stormy_lighthouse") and not is_offscreen_voice:
            prop_r = "clock"
        elif is_note:
            prop_r = "paper_note"
        elif is_radio and (is_offscreen_voice or sp_role != "female_1"):
            prop_r = "radio"
        elif is_phone and not is_running and not is_crying:
            prop_r = "phone_chat"
        elif is_running:
            prop_r = "dumbbell" if ("ayna" in low and cur_set in ("park_morning_run", "bedroom_night")) else None
        elif cur_set == "stormy_lighthouse":
            prop_r = "lantern"
        elif cur_set == "clockmaker_workshop":
            prop_r = "clock"
        spec: Dict[str, Any] = {
            "pos": [pos_x, 0.0, -0.46],
            "expr": expr,
            "look": look_dir,
            "propR": prop_r,
        }
        if is_running:
            spec["action"] = "jog"
            spec["sweat"] = 0.85
        if is_crying:
            spec["tears"] = 1.0
        if is_slumped and not is_running:
            spec["slumped"] = True
        if is_heart and not is_reject and not is_crying:
            spec["blush"] = 0.85
            spec["heart"] = 0.9
        if is_reject or (is_crying and not is_heart and (is_romance_ctx or is_bus_card_ctx)):
            spec["heartbreak"] = 0.92
        if cur_set in ("bus_stop_morning", "stormy_lighthouse", "rainy_street_night") and any(k in low for k in ("sabah", "buhar", "soğuk", "fırtına", "sis")):
            spec["breath"] = 0.85
        if is_bakiye:
            spec["blush"] = 0.75
            spec["sweat"] = 0.85
            spec["reachWorldR"] = [0.78, 1.24, -0.78]
        return spec

    actors: Dict[str, Any] = {}
    non_narr = [r for r in cast.keys() if r != "narrator"]
    lead_role = "male_1" if "male_1" in cast else (non_narr[0] if non_narr else sp_role)
    partner_role: Optional[str] = None
    if sp_role not in ("narrator", lead_role) and sp_role in cast and not is_offscreen_voice:
        partner_role = sp_role
    elif has_cousin and lead_role != "elder_mystery":
        partner_role = "elder_mystery"
    elif has_friend and not is_bakiye and not is_reject and lead_role != "male_2":
        partner_role = "male_2"
    elif has_female and not is_crying and lead_role != "female_1":
        partner_role = "female_1"
    elif has_female_2 and lead_role != "female_2":
        partner_role = "female_2"

    if partner_role:
        partner_is_speaking = (sp_role == partner_role) and not is_offscreen_voice
        actors[lead_role] = _lead_spec(-0.42, 0.42, sp_role == lead_role, partner_speaking=partner_is_speaking)
        if is_mystery_thriller:
            p_expr = (
                "shocked" if is_offscreen_voice else (
                    "scared" if any(k in low for k in ("kapalı fener", "tehlike", "dikkat", "kayalık", "kesildi")) else (
                        "proud" if is_relief else "tense"
                    )
                )
            )
            p_prop = (
                "radio" if (partner_role == "female_1" and (is_radio or cur_set in ("rainy_street_night", "stormy_lighthouse"))) else (
                    "paper_note" if is_note else (
                        "lantern" if cur_set == "stormy_lighthouse" else None
                    )
                )
            )
        else:
            p_expr = (
                "angry" if (partner_role == "elder_mystery" or "hayır" in low or "reddet" in low or "soğuk" in low or (partner_role == "male_2" and any(k in low for k in ("saygısızlık", "hesabını soralım", "öfkeli", "toplanın")))) else
                "worried" if (partner_role == "male_2" and any(k in low for k in ("mahcup", "yalan söylemiş", "sonradan haberim"))) else
                "grin" if (partner_role == "male_2" and "kanka" in low) else
                "smile"
            )
            p_prop = (
                "phone_chat" if (partner_role == "elder_mystery" or (partner_role == "male_2" and "whatsapp" in low)) else
                "paper_note" if (partner_role == "male_2" and is_note) else
                "bus_card" if (partner_role == "female_1" and is_girl_tap) else
                ("book" if partner_role == "female_1" else None)
            )
        p_spec: Dict[str, Any] = {
            "pos": [0.42, 0.0, -0.46],
            "expr": p_expr,
            "look": -0.42,
            "propR": p_prop,
        }
        if partner_role == "female_1" and is_girl_tap:
            p_spec["reachWorldR"] = [0.78, 1.24, -0.78]
        if not switched_set and partner_role not in prev_actors:
            p_spec["enter"] = "right"
        actors[partner_role] = p_spec
    else:
        actors[lead_role] = _lead_spec(0.0, 0.08, sp_role == lead_role)

    return actors


_ARDY_VALID_PRESETS = ("walk_stop_turn", "walk_right", "walk_left", "jog_park", "idle_talk")


def _assign_ardy_clips(
    shots: List[Dict[str, Any]],
    cast: Dict[str, Any],
    scene_beats: Optional[List[Dict[str, Any]]],
    dur: float,
) -> Dict[str, Dict[str, Any]]:
    """Assigns local NVIDIA ARDY 27-joint motion clips to eligible Egg-Head actors per shot."""
    ardy_requests: Dict[str, Dict[str, Any]] = {}
    beats_list = list(scene_beats or [])

    for idx, sh in enumerate(shots):
        s_t = float(sh.get("start") or 0.0)
        e_t = float(sh.get("end") or dur)
        mid_t = (s_t + e_t) * 0.5
        beat_match = None
        for bt in beats_list:
            if not isinstance(bt, dict):
                continue
            bs = float(bt.get("start_sec") or 0.0)
            be = float(bt.get("end_sec") or dur)
            if bs <= mid_t <= be:
                beat_match = bt
                break

        beat_motion = str((beat_match or {}).get("ardy_motion") or "").strip().lower()
        beat_wps = (beat_match or {}).get("ardy_waypoints")
        actors = sh.get("actors") or {}
        prev_set_name = shots[idx - 1].get("set") if idx > 0 else None
        switched_stage = bool(prev_set_name and prev_set_name != sh.get("set"))
        for role, spec in actors.items():
            if not isinstance(spec, dict):
                continue
            species = str((cast.get(role) or {}).get("species") or "egghead").strip().lower()
            if species not in ("egghead", "human_actor", "wise_uncle"):
                continue
            if spec.get("slumped") or spec.get("reachWorldR") or spec.get("reachWorldL"):
                continue

            if spec.get("ardy_clip"):
                continue

            chosen_clip: Optional[str] = None
            if isinstance(beat_wps, list) and len(beat_wps) >= 2:
                chosen_clip = f"custom_beat_{idx}"
                ardy_requests[chosen_clip] = {
                    "waypoints": beat_wps,
                    "duration_sec": max(3.0, round(e_t - s_t, 2)),
                }
            elif beat_motion in _ARDY_VALID_PRESETS:
                chosen_clip = beat_motion
            elif spec.get("action") == "jog":
                chosen_clip = "jog_park"
            elif spec.get("enter") == "left":
                chosen_clip = "walk_right"
            elif spec.get("enter") == "right":
                chosen_clip = "walk_left"
            elif switched_stage and len(actors) == 1 and (e_t - s_t) >= 2.0:
                chosen_clip = "walk_right"
            elif (
                len(actors) == 1
                and role != "narrator"
                and (e_t - s_t) >= 2.2
                and sh.get("set") in (
                    "bus_stop_morning", "rainy_street_night", "village_square",
                    "park_morning_run", "school_hallway", "bedroom_night",
                    "bedroom_desk", "cafe_okey", "office_boardroom", "kitchen_tea",
                    "cobblestone_alley", "dark_forest",
                )
            ):
                chosen_clip = "walk_stop_turn"
                spec["ardy_move_root"] = True
            else:
                chosen_clip = "idle_talk"

            spec["ardy_clip"] = chosen_clip
            if chosen_clip not in ardy_requests and chosen_clip in _ARDY_VALID_PRESETS:
                ardy_requests[chosen_clip] = {"duration_sec": max(3.5, round(e_t - s_t, 2))}

    return ardy_requests


_VALID_GAITS = ("walk_normal", "walk_tired", "walk_sneak", "walk_happy", "jog", "run")
_VALID_POSES = ("idle_stand", "sit_chair", "sit_slumped", "hold_phone_ear", "hand_over", "shock_jump", "cry_kneel")


def _infer_gait_from_text(low_text: str, action: str = "") -> str:
    if action == "run" or any(k in low_text for k in ("koşarak", "koştu", "kaçtı", "panikle koş", "fırladı")):
        return "run"
    if action == "jog" or any(k in low_text for k in ("koşu", "jogging", "tempolu")):
        return "jog"
    if any(k in low_text for k in ("yorgun", "bitkin", "yağmur", "ağır ağır", "sürüklen", "halsiz", "gece")):
        return "walk_tired"
    if any(k in low_text for k in ("sessiz", "uyurken", "parmak uc", "gizlice", "süzül", "dikkatle")):
        return "walk_sneak"
    if any(k in low_text for k in ("neşeli", "mutlu", "sevinçle", "coşkuyla")):
        return "walk_happy"
    return "walk_normal"


def _assign_locomotion_and_poses(
    shots: List[Dict[str, Any]],
    cast: Dict[str, Any],
    scene_beats: Optional[List[Dict[str, Any]]],
    speaker_timeline: List[Dict[str, Any]],
    dur: float,
) -> None:
    """Assigns zero-slip locomotion paths (from_pos/to_pos + gait) and contextual 2-bone IK poses."""
    beats_list = list(scene_beats or [])
    turns = list(speaker_timeline or [])
    traversal_sets = {
        "bus_stop_morning",
        "rainy_street_night",
        "park_morning_run",
        "cobblestone_alley",
        "dark_forest",
        "neighborhood_street",
        "school_hallway",
    }

    for idx, sh in enumerate(shots):
        s_t = float(sh.get("start") or 0.0)
        e_t = float(sh.get("end") or dur)
        span = max(0.2, e_t - s_t)
        mid_t = (s_t + e_t) * 0.5
        cur_set = str(sh.get("set") or "")
        prev_set = str(shots[idx - 1].get("set") or "") if idx > 0 else ""
        switched_stage = bool(prev_set and prev_set != cur_set)

        beat_match: Optional[Dict[str, Any]] = None
        for bt in beats_list:
            if isinstance(bt, dict) and float(bt.get("start_sec") or 0.0) <= mid_t <= float(bt.get("end_sec") or dur):
                beat_match = bt
                break

        spoken_parts = [
            str(tr.get("text") or "")
            for tr in turns
            if float(tr.get("end_sec") or 0.0) >= s_t + 0.08 and float(tr.get("start_sec") or 0.0) <= e_t - 0.08
        ]
        low_text = (" ".join(spoken_parts) + " " + str((beat_match or {}).get("caption") or "")).lower()

        beat_gait = str((beat_match or {}).get("gait") or "").strip().lower()
        beat_pose = str((beat_match or {}).get("pose") or "").strip().lower()
        beat_from = (beat_match or {}).get("from_pos")
        beat_to = (beat_match or {}).get("to_pos")

        actors = sh.get("actors") or {}
        for role, spec in actors.items():
            if not isinstance(spec, dict):
                continue

            # Remove blind ARDY root shift unless caller opted into ARDY explicitly
            if not spec.get("use_ardy") and "ardy_move_root" in spec:
                spec.pop("ardy_move_root", None)

            # 1. Contextual expressive IK pose (stationary or paired with upper-body action)
            if not spec.get("pose"):
                if beat_pose in _VALID_POSES:
                    spec["pose"] = beat_pose
                elif spec.get("slumped"):
                    spec["pose"] = "sit_slumped" if any(k in low_text for k in ("masa", "fatura", "otur", "kahve", "gece")) else "idle_stand"
                elif any(k in low_text for k in ("telefon", "aradı", "alo", "ahize")) and not spec.get("reachWorldR"):
                    spec["pose"] = "hold_phone_ear"
                elif any(k in low_text for k in ("masa", "fatura", "kahvehane", "kahvaltı", "otur")) and cur_set in (
                    "cafe_okey", "bedroom_desk", "kitchen_tea", "office_boardroom", "bakery_counter",
                ):
                    spec["pose"] = "sit_chair"
                elif any(k in low_text for k in ("uzat", "verdi", "çikolata", "ikram")) and not spec.get("reachWorldR"):
                    spec["pose"] = "hand_over"
                elif any(k in low_text for k in ("eyvah", "şok", "irkil", "sıçra")) and role != "narrator":
                    spec["pose"] = "shock_jump"

            # 2. Stride-locked traversal ONLY when genuinely moving (never treadmill walk in place!)
            already_has_path = isinstance(spec.get("from_pos"), list) and isinstance(spec.get("to_pos"), list)
            explicit_path = isinstance(beat_from, list) and isinstance(beat_to, list)
            has_walk_cue = any(k in low_text for k in ("yürü", "yürürken", "adım", "adımla", "koş", "gidiyor", "çıkıyor", "geliyor", "sokak", "yolda"))
            should_walk = bool(
                already_has_path
                or explicit_path
                or beat_gait in _VALID_GAITS
                or (
                    span >= 0.65
                    and role != "narrator"
                    and not spec.get("enter")
                    and not spec.get("reachWorldR")
                    and spec.get("pose") not in ("sit_chair", "sit_slumped", "cry_kneel")
                    and (
                        spec.get("action") in ("jog", "run", "walk")
                        or (has_walk_cue and not spec.get("pose") in ("hold_phone_ear", "hand_over"))
                        or (span >= 1.6 and cur_set in traversal_sets and switched_stage and len(actors) == 1)
                    )
                )
            )

            if should_walk:
                if not already_has_path:
                    if explicit_path:
                        spec["from_pos"] = list(beat_from)
                        spec["to_pos"] = list(beat_to)
                    else:
                        end_p = list(spec.get("pos") or [0.0, 0.0, -0.46])
                        walk_dx = 0.72 if float(spec.get("look") or 0.0) >= 0 else -0.72
                        spec["from_pos"] = [round(end_p[0] - walk_dx, 3), end_p[1], end_p[2]]
                        spec["to_pos"] = [round(end_p[0], 3), end_p[1], end_p[2]]
                if not spec.get("gait"):
                    spec["gait"] = beat_gait if beat_gait in _VALID_GAITS else _infer_gait_from_text(
                        low_text,
                        str(spec.get("action") or ""),
                    )
            elif not spec.get("gait"):
                spec["gait"] = beat_gait if beat_gait in _VALID_GAITS else _infer_gait_from_text(low_text, str(spec.get("action") or ""))


def build_hollywood_storyboard(
    title: str,
    narration_text: str,
    speaker_timeline: List[Dict[str, Any]],
    words_data: Dict[str, Any],
    duration_sec: float,
    lang: str = "tr",
    story_profile: Optional[Dict[str, Any]] = None,
    storyboard_override: Optional[Dict[str, Any]] = None,
    fps: int = 30,
    scene_beats: Optional[List[Dict[str, Any]]] = None,
    custom_sets: Optional[Dict[str, Any]] = None,
    aspect_ratio: str = "9:16",
) -> Dict[str, Any]:
    """
    Constructs the complete Hollywood-directed storyboard.json & audio SFX cues.
    Guarantees:
    - Exact speaker_timeline embedded in storyboard.json so Three.js looks up active speaker live at t
    - Shots locked strictly to speaker turns AND sentence-aligned acting beats in dramatic_reenactment mode
    - Per-beat real-world set matching + bespoke story custom_sets + humanized cast acting
    - Safe corner PiP host overlay + 9:16/16:9 adaptive camera framing + word-pinned SFX cues
    """
    dur = max(6.0, float(duration_sec or words_data.get("duration") or 20.0))
    is_widescreen = str(aspect_ratio or "9:16").strip() == "16:9"
    phases = compute_hollywood_phases(dur, lang=lang)
    story_category = str((story_profile or {}).get("category") or "story").strip()
    blueprint_dict = build_narrative_blueprint(
        duration_sec=dur,
        title=title,
        narration_text=narration_text,
        lang=lang,
        category=story_category,
        pipeline_route=PipelineRoute.THREEJS_3D_BENDY,
    )
    blueprint_sequences = blueprint_dict.get("sequences") or []
    dramatic_motor_enum = infer_dramatic_motor(f"{title or ''} {narration_text or ''}", category=story_category)
    beats_blob = " ".join(str(b.get("description") or "") for b in (scene_beats or []))
    full_story_ctx = f"{title or ''} {narration_text or ''} {beats_blob}"
    is_modern, sets, hero_prop = select_story_sets(title, narration_text, story_profile=story_profile, scene_beats=scene_beats)

    raw_custom_sets = dict(custom_sets or {})
    if isinstance(storyboard_override, dict) and isinstance(storyboard_override.get("custom_sets"), dict):
        raw_custom_sets.update(storyboard_override["custom_sets"])

    _ALLOWED_CUSTOM_PROP_KINDS = {
        "table", "counter", "chair", "sofa", "bed", "desk", "tree", "bush",
        "streetlamp", "bench", "pillar", "crate", "bookshelf", "window_arch",
        "counter_glass", "sign_board", "arcade", "cauldron", "terminal", "easel",
        "desk_lamp", "pendant_lamp", "fireplace", "crystal", "portal_ring",
    }
    clean_custom_sets: Dict[str, Any] = {}
    for raw_k, raw_v in raw_custom_sets.items():
        if not isinstance(raw_v, dict):
            continue
        safe_k = re.sub(r"[^a-zA-Z0-9_-]", "_", str(raw_k)).strip("_")
        if not safe_k:
            continue
        sanitized_set = dict(raw_v)
        raw_props = raw_v.get("props")
        if isinstance(raw_props, list):
            clean_props = []
            for p in raw_props:
                if not isinstance(p, dict):
                    continue
                p_kind = str(p.get("kind") or "").strip().lower()
                if p_kind in _ALLOWED_CUSTOM_PROP_KINDS:
                    clean_p = dict(p)
                    clean_p["kind"] = p_kind
                    clean_props.append(clean_p)
                if len(clean_props) >= 28:
                    break
            sanitized_set["props"] = clean_props
        else:
            clean_props = []
        # Reject empty placeholder custom_sets that contain < 2 actual 3D props so built-in rich 3D sets win
        if len(clean_props) >= 2:
            clean_custom_sets[safe_k] = sanitized_set

    custom_set_ids = list(clean_custom_sets.keys())
    valid_set_pool = set(ALL_SETS) | set(custom_set_ids)

    if isinstance(storyboard_override, dict):
        override_sets = [s for s in (storyboard_override.get("sets") or []) if s in valid_set_pool]
        if override_sets:
            sets = override_sets[:6]
    if custom_set_ids:
        sets = custom_set_ids[:6] + [s for s in sets if s not in custom_set_ids][: max(0, 6 - len(custom_set_ids))]

    clean_timeline: List[Dict[str, Any]] = []
    for tr in speaker_timeline or []:
        entry: Dict[str, Any] = {
            "role": tr.get("role") or "narrator",
            "start_sec": round(float(tr.get("start_sec", 0.0)), 3),
            "end_sec": round(float(tr.get("end_sec", 0.0)), 3),
            "color": tr.get("color") or "#fbbf24",
            "text": (tr.get("text") or "").strip(),
        }
        if tr.get("display_name"):
            entry["display_name"] = str(tr["display_name"]).strip()
        clean_timeline.append(entry)

    roles_in_timeline = [t["role"] for t in clean_timeline] or ["narrator"]
    extra_roles = _infer_story_roles(narration_text, scene_beats)
    cast = _build_cast_looks(list(dict.fromkeys(roles_in_timeline + extra_roles)), is_modern=is_modern, story_profile=story_profile, story_text=full_story_ctx)

    words = words_data.get("words") or []
    host_cfg = (story_profile or {}).get("host") or {}
    host_species = str(host_cfg.get("species") or "").strip()
    pres_mode = str((story_profile or {}).get("presentation_mode") or "in_scene_guide").strip()
    studio_env = str(host_cfg.get("studio_env") or "fireplace_library").strip()
    if studio_env not in ALL_SETS:
        studio_env = sets[0] if sets else "fireplace_library"
    sp_cfg = story_profile or {}
    narr_mode = str(sp_cfg.get("narrator_mode") or "").strip().lower()
    has_narr_turns = any(t.get("role") == "narrator" for t in clean_timeline) if clean_timeline else True
    hide_narrator = (
        narr_mode in ("none", "off", "disabled", "no_narrator")
        or pres_mode in ("no_narrator", "characters_only")
        or bool(sp_cfg.get("disable_narrator"))
        or (sp_cfg.get("show_narrator") is False)
        or (bool(clean_timeline) and not has_narr_turns)
    )
    if hide_narrator:
        cast.pop("narrator", None)

    non_narrator_roles = [r for r in cast.keys() if r != "narrator"]
    has_drama = _has_story_drama_cues(full_story_ctx.lower()) or bool(scene_beats)
    use_dramatic_reenactment = bool(
        non_narrator_roles
        and (
            hide_narrator
            or pres_mode == "dramatic_reenactment"
            or (pres_mode in ("host_bookends", "corner_pip") and is_modern)
            or (host_species == "wise_uncle" and pres_mode != "in_scene_guide")
        )
    )

    def _turn_at(t_sec: float) -> Optional[Dict[str, Any]]:
        for tr in clean_timeline:
            if tr["start_sec"] <= t_sec <= tr["end_sec"] + 0.02:
                return tr
        if not clean_timeline:
            return None
        return min(clean_timeline, key=lambda tr: min(abs(t_sec - tr["start_sec"]), abs(t_sec - tr["end_sec"])))

    def _snap_to_word(target_t: float, early_sec: float = 0.067) -> float:
        if not words:
            return round(max(0.0, target_t), 3)
        best = min(words, key=lambda w: abs(float(w.get("start", 0.0)) - target_t))
        snapped = max(0.0, float(best.get("start", target_t)) - early_sec)
        return round(min(dur - 0.2, snapped), 3)

    # Build shot beat anchors strictly respecting EVERY speaker turn boundary!
    raw_anchors: List[Dict[str, Any]] = []

    if clean_timeline:
        for idx_t, tr in enumerate(clean_timeline):
            ts = round(max(0.0, tr["start_sec"] - (0.04 if idx_t > 0 else 0.0)), 3)
            te = tr["end_sec"]
            turn_dur = te - ts
            raw_anchors.append({"t": ts, "role": tr["role"], "is_turn_start": True, "turn_idx": idx_t})

            if use_dramatic_reenactment and tr["role"] == "narrator" and turn_dur > 4.0 and words:
                # Split narration on exact spoken sentence boundaries so every story event gets its own shot!
                turn_words = [w for w in words if float(w.get("start", 0.0)) >= ts - 0.05 and float(w.get("start", 0.0)) <= te + 0.05]
                last_split = ts
                for wi, w in enumerate(turn_words[:-1]):
                    w_txt = str(w.get("word") or "").strip()
                    if w_txt.endswith((".", "!", "?", "…")) or (idx_t == 0 and w_txt.endswith(";")):
                        nxt_start = round(max(0.0, float(turn_words[wi + 1].get("start", 0.0)) - 0.05), 3)
                        if nxt_start - last_split >= 1.9 and te - nxt_start >= 1.5:
                            raw_anchors.append({"t": nxt_start, "role": tr["role"], "is_turn_start": False, "turn_idx": idx_t})
                            last_split = nxt_start
                # Also subdivide any single >6.0s sentence cleanly
                cur_t = ts
                added = sorted([a["t"] for a in raw_anchors if a["turn_idx"] == idx_t] + [te])
                for p0, p1 in zip(added, added[1:]):
                    if p1 - p0 > 6.2:
                        mid = _snap_to_word((p0 + p1) * 0.5, early_sec=0.05)
                        if mid - p0 >= 1.8 and p1 - mid >= 1.8:
                            raw_anchors.append({"t": mid, "role": tr["role"], "is_turn_start": False, "turn_idx": idx_t})
            elif idx_t == 0:
                hook_window_end = min(5.0, max(3.2, te - 0.5))
                if hook_window_end >= 2.2:
                    t1 = _snap_to_word(min(1.45, hook_window_end * 0.36))
                    t2 = _snap_to_word(min(2.95, hook_window_end * 0.72))
                    if t1 > ts + 0.65 and t1 < te - 0.45:
                        raw_anchors.append({"t": t1, "role": tr["role"], "is_turn_start": False, "turn_idx": idx_t})
                    if t2 > max(t1, ts) + 0.65 and t2 < te - 0.45:
                        raw_anchors.append({"t": t2, "role": tr["role"], "is_turn_start": False, "turn_idx": idx_t})
                    bakin = next(
                        (
                            w for w in words
                            if ts + 1.8 <= float(w.get("start", 0.0)) <= min(6.2, te - 0.45)
                            and re.sub(r"[^\wçğıöşü]", "", w["word"].lower()) in ("bakın", "ama", "işte", "peki")
                        ),
                        None,
                    )
                    if bakin:
                        tb = round(float(bakin["start"]) - 0.05, 3)
                        if tb > max(t2, ts) + 0.55:
                            raw_anchors.append({"t": tb, "role": tr["role"], "is_turn_start": False, "turn_idx": idx_t})
                last_t = max([a["t"] for a in raw_anchors if a["turn_idx"] == idx_t], default=ts)
                while te - last_t > 3.6:
                    next_sub = _snap_to_word(last_t + min(3.4, (te - last_t) * 0.52), early_sec=0.04)
                    if next_sub <= last_t + 0.8 or next_sub >= te - 0.8:
                        break
                    raw_anchors.append({"t": next_sub, "role": tr["role"], "is_turn_start": False, "turn_idx": idx_t})
                    last_t = next_sub
            elif turn_dur > 4.2:
                last_t = ts
                while te - last_t > 4.0:
                    mid_sub = _snap_to_word(last_t + (te - last_t) * 0.50, early_sec=0.04)
                    if mid_sub <= last_t + 1.0 or mid_sub >= te - 0.9:
                        break
                    raw_anchors.append({"t": mid_sub, "role": tr["role"], "is_turn_start": False, "turn_idx": idx_t})
                    last_t = mid_sub
    else:
        raw_anchors = [
            {"t": 0.0, "role": "narrator", "is_turn_start": True, "turn_idx": 0},
            {"t": round(min(1.45, dur * 0.14), 3), "role": "narrator", "is_turn_start": False, "turn_idx": 0},
            {"t": round(min(2.95, dur * 0.28), 3), "role": "narrator", "is_turn_start": False, "turn_idx": 0},
        ]

    if len(raw_anchors) < 5 and dur >= 7.0:
        for frac in (0.48, 0.70, 0.85):
            cand_t = _snap_to_word(dur * frac)
            if all(abs(cand_t - a["t"]) > 0.75 for a in raw_anchors) and cand_t < dur - 0.5:
                tr_at = _turn_at(cand_t)
                raw_anchors.append({"t": cand_t, "role": (tr_at or {}).get("role", "narrator"), "is_turn_start": False, "turn_idx": 0})

    raw_anchors.sort(key=lambda x: (x["t"], 0 if x["is_turn_start"] else 1))
    clean_beats: List[Dict[str, Any]] = []
    for a in raw_anchors:
        if a["t"] >= dur - 0.35 and clean_beats:
            continue
        if clean_beats and (a["t"] - clean_beats[-1]["t"]) < 0.45:
            if a["is_turn_start"] and not clean_beats[-1]["is_turn_start"]:
                clean_beats[-1] = a
            continue
        clean_beats.append(a)

    SINGLE_CAM_CYCLE = ["closeup_hero", "wide_reveal", "tight_punch", "low_tension", "hero_finale"]

    if is_widescreen:
        CAM_PRESETS: Dict[str, Dict[str, Any]] = {
            "closeup_hero":      {"pos": [-0.18, 1.46, 2.75], "look": [0.0, 1.32, -0.45],  "fov": 42, "dur": 0.65},
            "wide_reveal":       {"pos": [0.95, 1.62, 4.35],  "look": [0.0, 1.22, -0.85],  "fov": 46, "dur": 0.85},
            "tight_punch":       {"pos": [0.18, 1.48, 2.50],  "look": [0.0, 1.34, -0.45],  "fov": 40, "dur": 0.55},
            "medium_two_shot":   {"pos": [0.10, 1.52, 4.05],  "look": [0.0, 1.28, -0.55],  "fov": 44, "dur": 0.65},
            "closeup_right":     {"pos": [0.62, 1.48, 2.80],  "look": [0.64, 1.32, -0.45], "fov": 40, "dur": 0.65},
            "closeup_left":      {"pos": [-0.62, 1.48, 2.80], "look": [-0.64, 1.32, -0.45], "fov": 40, "dur": 0.65},
            "wide_two_shot":     {"pos": [-0.28, 1.58, 4.25], "look": [0.0, 1.26, -0.58],  "fov": 46, "dur": 0.75},
            "low_tension":       {"pos": [-0.22, 1.24, 3.35], "look": [0.0, 1.34, -0.45],  "fov": 43, "dur": 0.80},
            "hero_finale":       {"pos": [0.10, 1.54, 4.00],  "look": [0.0, 1.28, -0.60],  "fov": 45, "dur": 0.75},
        }
    else:
        CAM_PRESETS = {
            "closeup_hero":      {"pos": [-0.14, 1.44, 2.45], "look": [0.0, 1.36, -0.45],  "fov": 45, "dur": 0.65},
            "wide_reveal":       {"pos": [0.72, 1.56, 4.05],  "look": [0.0, 1.26, -0.85],  "fov": 50, "dur": 0.85},
            "tight_punch":       {"pos": [0.14, 1.46, 2.25],  "look": [0.0, 1.38, -0.45],  "fov": 43, "dur": 0.55},
            "medium_two_shot":   {"pos": [0.08, 1.50, 3.70],  "look": [0.0, 1.32, -0.55],  "fov": 48, "dur": 0.65},
            "closeup_right":     {"pos": [0.58, 1.44, 2.38],  "look": [0.46, 1.32, -0.46], "fov": 42, "dur": 0.65},
            "closeup_left":      {"pos": [-0.58, 1.44, 2.38], "look": [-0.46, 1.32, -0.46], "fov": 42, "dur": 0.65},
            "wide_two_shot":     {"pos": [-0.24, 1.54, 3.85], "look": [0.0, 1.30, -0.58],  "fov": 49, "dur": 0.75},
            "low_tension":       {"pos": [-0.16, 1.24, 3.10], "look": [0.0, 1.38, -0.45],  "fov": 46, "dur": 0.80},
            "hero_finale":       {"pos": [0.08, 1.52, 3.65],  "look": [0.0, 1.32, -0.60],  "fov": 48, "dur": 0.75},
            "prop_macro":        {"pos": [0.16, 1.44, 2.28],  "look": [0.0, 1.30, -0.55],  "fov": 42, "dur": 0.55},
        }

    camera_keys: List[Dict[str, Any]] = []
    shots: List[Dict[str, Any]] = []
    cues: List[Dict[str, Any]] = []
    kicks: List[Dict[str, Any]] = []
    set_events: Dict[str, Any] = {}

    n_beats = len(clean_beats)
    active_companion: Optional[str] = None
    guest_sub_idx = 0
    prev_story_set = sets[0] if sets else "bus_stop_morning"

    for idx, b in enumerate(clean_beats):
        s_t = round(b["t"], 3)
        e_t = round(clean_beats[idx + 1]["t"] if idx + 1 < n_beats else dur, 3)
        sp_role = b["role"]
        beat_text = _extract_beat_context_text(s_t, e_t, words, clean_timeline, scene_beats, dur)
        beat_low = beat_text.lower()

        is_opening_bookend = (
            not hide_narrator
            and use_dramatic_reenactment
            and idx == 0
            and sp_role == "narrator"
            and (e_t - s_t) <= 6.5
            and not any(k in beat_low for k in ("otobüs", "sınıf", "sırasına"))
        )
        has_finale_signoff = any(
            k in beat_low
            for k in ("yeğen", "gerçek bir hikâye", "gerçek bir hikaye", "hikâyesinin sonu", "hikayesinin sonu", "hikayenin sonu", "hikâyenin sonu")
        )
        is_closing_bookend = (
            not hide_narrator
            and use_dramatic_reenactment
            and idx == n_beats - 1
            and n_beats >= 4
            and sp_role == "narrator"
            and (has_finale_signoff or not any(k in beat_low for k in ("ağla", "hıçkıra", "yağmur", "otobüs", "koş", "kartını", "tamam")))
        )

        mid_bt = (s_t + e_t) * 0.5
        explicit_set = None
        for bt in (scene_beats or []):
            if isinstance(bt, dict) and float(bt.get("start_sec") or 0.0) <= mid_bt <= float(bt.get("end_sec") or dur):
                cand_s = re.sub(r"[^a-zA-Z0-9_-]", "_", str(bt.get("set") or "")).strip("_")
                if cand_s and cand_s in valid_set_pool:
                    explicit_set = cand_s
                break

        if explicit_set:
            cur_set = explicit_set
            prev_story_set = cur_set
        elif custom_set_ids:
            set_idx = min(len(custom_set_ids) - 1, int((idx * len(custom_set_ids)) / max(1, n_beats)))
            cur_set = custom_set_ids[set_idx]
            prev_story_set = cur_set
        elif use_dramatic_reenactment:
            if is_opening_bookend or is_closing_bookend:
                cur_set = studio_env
            else:
                cur_set = _match_beat_set(beat_text, is_modern=is_modern, prev_set=prev_story_set, fallback_set=sets[0])
                prev_story_set = cur_set
        else:
            set_idx = min(len(sets) - 1, int((idx * len(sets)) / max(1, n_beats))) if len(sets) > 1 else 0
            cur_set = sets[set_idx]

        prev_set = camera_keys[-1]["set"] if camera_keys else cur_set
        prev_actors = shots[-1]["actors"] if shots else {}
        switched_set = idx > 0 and cur_set != prev_set

        phase_match = next((p for p in phases if p["start_sec"] <= s_t <= p["end_sec"] + 0.05), phases[-1])
        rec_expr = phase_match.get("recommended_emotion") or "focused"
        if idx == 0:
            rec_expr = "focused"
        elif idx == 2 and not use_dramatic_reenactment:
            rec_expr = "surprised"
        elif idx == n_beats - 1:
            rec_expr = "proud" if is_modern else "smile"
        active_expr = rec_expr if rec_expr in VALID_EXPRS else "neutral"

        host_prop = str((cast.get("narrator") or {}).get("signatureProp") or hero_prop or "lantern")
        if host_prop not in VALID_PROPS:
            host_prop = "lantern"

        actors_frame: Dict[str, Any] = {}
        show_narr_pip = False

        if use_dramatic_reenactment:
            if is_opening_bookend or is_closing_bookend:
                solo_spec: Dict[str, Any] = {
                    "pos": [0.0, 0.0, -0.42],
                    "expr": "focused" if is_opening_bookend else "proud",
                    "look": 0.08,
                    "lookY": -0.02,
                    "propR": host_prop,
                }
                if (cast.get("narrator") or {}).get("species") == "wise_uncle" and cur_set in ("fireplace_library", "cafe_okey", "kitchen_tea") and host_prop != "tea_glass":
                    solo_spec["propL"] = "tea_glass"
                actors_frame["narrator"] = solo_spec
                show_narr_pip = False
                cam_name = "closeup_hero" if is_opening_bookend else "hero_finale"
                look_target = [0.0, CAM_PRESETS[cam_name]["look"][1], CAM_PRESETS[cam_name]["look"][2]]
            else:
                actors_frame = _choreograph_beat_actors(
                    beat_text=beat_text,
                    sp_role=sp_role,
                    cur_set=cur_set,
                    cast=cast,
                    prev_actors=prev_actors,
                    switched_set=switched_set,
                    is_modern=is_modern,
                    story_text=full_story_ctx,
                )
                # Show PiP ONLY while the narrator speaks (and never in narrator-less channels)
                show_narr_pip = (not hide_narrator) and (sp_role == "narrator")
                if "yetersiz bakiye" in beat_low or "kartını okut" in beat_low:
                    set_events["validator_alert_t"] = round(s_t + 0.1, 3)
                elif "kartını bas" in beat_low:
                    set_events["validator_ok_t"] = round(s_t + 0.1, 3)
                if len(actors_frame) >= 2:
                    cam_name = "medium_two_shot" if (idx % 2 == 0) else "wide_two_shot"
                    if sp_role != "narrator" and sp_role in actors_frame:
                        px = actors_frame[sp_role]["pos"][0]
                        cam_name = "closeup_right" if px >= 0 else "closeup_left"
                else:
                    if not is_widescreen and cur_set == "clockmaker_workshop" and "prop_macro" in CAM_PRESETS and any(k in beat_low for k in ("cep saati", "ibresi", "telsiz", "kapağında")):
                        cam_name = "prop_macro"
                    elif any(k in beat_low for k in ("ağla", "ekran", "whatsapp", "sırasına", "yetersiz bakiye", "telsiz", "saat", "kapı", "sakın")):
                        cam_name = "closeup_hero" if (idx % 2 == 0) else "tight_punch"
                    else:
                        cam_name = SINGLE_CAM_CYCLE[idx % len(SINGLE_CAM_CYCLE)]
                look_target = [CAM_PRESETS[cam_name]["look"][0], CAM_PRESETS[cam_name]["look"][1], CAM_PRESETS[cam_name]["look"][2]]
        else:
            if sp_role != "narrator":
                active_companion = sp_role
            elif switched_set:
                active_companion = None

            has_two_on_stage = bool(active_companion and active_companion != "narrator")
            if idx == 0:
                cam_name = "closeup_hero"
            elif idx == 1:
                cam_name = "wide_reveal"
            elif idx == 2 and not has_two_on_stage:
                cam_name = "tight_punch"
            elif has_two_on_stage:
                if b["is_turn_start"] or idx == n_beats - 1:
                    cam_name = "medium_two_shot" if (guest_sub_idx % 2 == 0) else "wide_two_shot"
                else:
                    cam_name = "closeup_right" if sp_role != "narrator" else "closeup_left"
                guest_sub_idx += 1
            elif idx == n_beats - 1:
                cam_name = "hero_finale"
            else:
                cam_name = SINGLE_CAM_CYCLE[idx % len(SINGLE_CAM_CYCLE)]

            if pres_mode == "corner_pip" and sp_role != "narrator":
                guest_only_spec: Dict[str, Any] = {
                    "pos": [0.0, 0.0, -0.45],
                    "expr": "smile" if active_expr == "neutral" else active_expr,
                    "look": -0.14,
                    "propR": "scroll" if not is_modern else "phone",
                }
                if not switched_set and sp_role not in prev_actors:
                    guest_only_spec["enter"] = "right"
                actors_frame[sp_role] = guest_only_spec
                show_narr_pip = True
                look_target = [0.0, CAM_PRESETS[cam_name]["look"][1], CAM_PRESETS[cam_name]["look"][2]]
            elif not has_two_on_stage:
                solo_spec_alt: Dict[str, Any] = {
                    "pos": [0.0, 0.0, -0.42],
                    "expr": active_expr,
                    "look": 0.10 if pres_mode != "in_scene_guide" else 0.06,
                    "lookY": -0.02,
                    "propR": host_prop,
                }
                if (cast.get("narrator") or {}).get("species") == "wise_uncle" and cur_set in ("fireplace_library", "cafe_okey", "kitchen_tea") and host_prop != "tea_glass":
                    solo_spec_alt["propL"] = "tea_glass"
                actors_frame["narrator"] = solo_spec_alt
                look_target = [0.0, CAM_PRESETS[cam_name]["look"][1], CAM_PRESETS[cam_name]["look"][2]]
            else:
                two_x = 0.68 if is_widescreen else 0.36
                is_narr_speaking = (sp_role == "narrator")
                narr_z = -0.34 if pres_mode == "in_scene_guide" else (-0.52 if not is_narr_speaking else -0.45)
                narr_spec: Dict[str, Any] = {
                    "pos": [-two_x, 0.0, narr_z],
                    "expr": active_expr if is_narr_speaking else "focused",
                    "look": 0.42,
                    "lookY": -0.02,
                    "propL": host_prop,
                }
                if not switched_set and "narrator" not in prev_actors:
                    narr_spec["enter"] = "left"
                actors_frame["narrator"] = narr_spec

                guest_role = active_companion
                guest_spec: Dict[str, Any] = {
                    "pos": [two_x, 0.0, -0.48 if pres_mode == "in_scene_guide" else (-0.45 if not is_narr_speaking else -0.52)],
                    "expr": ("smile" if active_expr == "neutral" else active_expr) if not is_narr_speaking else "smile",
                    "look": -0.38,
                    "propR": "scroll" if not is_modern else "phone",
                }
                if not switched_set and guest_role not in prev_actors:
                    guest_spec["enter"] = "right"
                actors_frame[guest_role] = guest_spec
                look_target = list(CAM_PRESETS[cam_name]["look"])

        # Apply Section 3 Neurocognition framing & pacing directives without breaking valid CAM_PRESETS
        _seq_list = blueprint_sequences or []
        _active_seq = next(
            (sq for sq in _seq_list if float(sq.get("start_sec", 0.0)) <= s_t <= float(sq.get("end_sec", dur)) + 0.05),
            _seq_list[-1] if _seq_list else {},
        )
        _is_seq_end = (idx + 1 == n_beats) or (
            bool(_active_seq) and abs(e_t - float(_active_seq.get("end_sec", dur))) <= 1.25 and bool(_active_seq.get("has_relief_beat"))
        )
        _neuro = derive_neurocognition_for_shot(
            progress_pct=(s_t / max(0.1, dur)) * 100.0,
            beat_text=beat_text,
            phase_name=str(phase_match.get("phase") or ""),
            is_sequence_end=_is_seq_end,
            is_cliffhanger=False,
            has_multiple_actors=(len(actors_frame) >= 2),
        )
        if not (is_opening_bookend or is_closing_bookend):
            if _neuro.camera_framing == CameraFraming.EXTREME_CLOSE_UP and "tight_punch" in CAM_PRESETS and len(actors_frame) <= 1:
                cam_name = "tight_punch"
                look_target = list(CAM_PRESETS[cam_name]["look"])
            elif _neuro.camera_framing == CameraFraming.WIDE_SHOT and _is_seq_end:
                cand_wide = "wide_two_shot" if len(actors_frame) >= 2 else "wide_reveal"
                if cand_wide in CAM_PRESETS:
                    cam_name = cand_wide
                    look_target = list(CAM_PRESETS[cam_name]["look"])

        preset = CAM_PRESETS[cam_name]
        move_type: Optional[str] = None
        move_dur = preset["dur"]
        if _neuro.temporal_stretching < 0.85:
            move_dur = round(min(1.4, preset["dur"] / max(0.5, _neuro.temporal_stretching)), 3)
        if idx > 0:
            if switched_set:
                move_type = "whip"
                move_dur = 0.18
            else:
                move_type = "glide"

        sfx_kind: Optional[str] = None
        if move_type == "whip":
            sfx_kind = "whoosh"
        elif idx == 1:
            sfx_kind = "pop"
        elif idx == 2:
            sfx_kind = "impact" if is_modern else "ping"
        elif idx == n_beats - 1:
            sfx_kind = "shimmer"
        elif b["is_turn_start"] and idx > 0:
            sfx_kind = "ping"

        if sfx_kind:
            cues.append({"t": s_t, "type": sfx_kind, "dur": 0.5})
        if (idx == 2 and is_modern and not has_drama) or (move_type == "whip"):
            kicks.append({"t": round(s_t + 0.04, 3), "amp": 0.85 if has_drama else (1.05 if is_modern else 0.65)})

        cam_entry: Dict[str, Any] = {
            "t": s_t,
            "set": cur_set,
            "pos": list(preset["pos"]),
            "look": look_target,
            "fov": preset["fov"],
        }
        if move_type:
            cam_entry["move"] = move_type
            cam_entry["dur"] = move_dur
        camera_keys.append(cam_entry)

        shots.append(
            {
                "shot_index": idx,
                "start": s_t,
                "end": e_t,
                "set": cur_set,
                "speaker": sp_role,
                "show_narrator_pip": show_narr_pip,
                "actors": actors_frame,
                "camera_preset": cam_name,
                "_neuro": _neuro,
                "_seq": _active_seq,
                "_phase": phase_match,
                "_beat_text": beat_text,
                "_sfx_kind": sfx_kind,
                "_is_seq_end": _is_seq_end,
            }
        )

    overlays = _extract_comic_overlays(
        title,
        narration_text,
        dur,
        phases,
        is_modern=is_modern,
        words_data=words_data,
        story_profile=story_profile,
        lang=lang,
    )
    # Apply safe storyboard_override extensions (cast hats/props, camera_keys, shots, flying_props, flash_at, cues)
    if isinstance(storyboard_override, dict):
        ov_cast = storyboard_override.get("cast")
        if isinstance(ov_cast, dict):
            for rk, rv in ov_cast.items():
                if isinstance(rv, dict):
                    base_look = dict(cast.get(rk) or {"species": "egghead", "height": 1.72})
                    base_look.update(rv)
                    cast[rk] = base_look
        ov_cam = storyboard_override.get("camera_keys")
        if isinstance(ov_cam, list) and ov_cam:
            clean_ck = []
            for ck in ov_cam:
                if isinstance(ck, dict) and isinstance(ck.get("pos"), list) and isinstance(ck.get("look"), list):
                    ck_copy = dict(ck)
                    if ck_copy.get("set") not in valid_set_pool:
                        ck_copy["set"] = sets[0]
                    clean_ck.append(ck_copy)
            if clean_ck:
                camera_keys = clean_ck
        ov_shots = storyboard_override.get("shots")
        if isinstance(ov_shots, list) and ov_shots:
            clean_sh = []
            for sh_idx, sh in enumerate(ov_shots):
                if isinstance(sh, dict):
                    sh_copy = dict(sh)
                    sh_copy.setdefault("shot_index", sh_idx)
                    if sh_copy.get("set") not in valid_set_pool:
                        sh_copy["set"] = sets[0]
                    clean_sh.append(sh_copy)
            if clean_sh:
                shots = clean_sh
        ov_cues = storyboard_override.get("cues")
        if isinstance(ov_cues, list):
            for oc in ov_cues:
                if isinstance(oc, dict) and oc.get("type"):
                    cues.append({
                        "t": max(0.0, min(dur - 0.05, float(oc.get("t", 0.0)))),
                        "type": str(oc.get("type")).lower().strip(),
                        "dur": float(oc.get("dur", 0.55)),
                        "gain": float(oc.get("gain", 0.92)),
                    })

    # Validate flying_props (`bullet` / `rocket` / `arrow` / `paper_plane` / `orb` / `durum_wrap` / `hat` / `parcel` / `ball`) with context guard!
    _ALLOWED_FLYING_KINDS = {"bullet", "rocket", "arrow", "paper_plane", "orb", "durum_wrap", "hat", "parcel", "ball"}
    ctx_low = full_story_ctx.lower()
    has_rocket_ctx = any(k in ctx_low for k in ("roket", "rocket", "uzay", "space", "füze", "missile", "ay'a", "aya gitmek"))
    has_bullet_ctx = any(k in ctx_low for k in ("mermi", "kurşun", "bullet", "tabanca", "silah", "revolver", "düello", "duel", "kovboy", "cowboy"))
    has_durum_ctx = any(k in ctx_low for k in ("dürüm", "kebap", "lahmacun", "döner", "adana", "sandviç", "wrap"))
    flying_props: List[Dict[str, Any]] = []
    raw_fp = storyboard_override.get("flying_props") if isinstance(storyboard_override, dict) else None
    if isinstance(raw_fp, list):
        for item in raw_fp[:8]:
            if not isinstance(item, dict):
                continue
            fk = str(item.get("kind") or "durum_wrap").lower().strip()
            if fk not in _ALLOWED_FLYING_KINDS:
                fk = "durum_wrap" if has_durum_ctx else "orb"
            if fk == "rocket" and not has_rocket_ctx:
                if has_durum_ctx:
                    fk = "durum_wrap"
                else:
                    continue
            if fk == "bullet" and not has_bullet_ctx:
                if has_durum_ctx:
                    fk = "durum_wrap"
                else:
                    continue
            t0_fp = max(0.0, float(item.get("t0", 0.0)))
            t1_fp = min(dur, max(t0_fp + 0.15, float(item.get("t1", t0_fp + 1.2))))
            fp_set = str(item.get("set") or (sets[0] if sets else "neighborhood_street"))
            if fp_set not in valid_set_pool:
                fp_set = sets[0] if sets else "neighborhood_street"
            flying_props.append({
                "kind": fk,
                "t0": round(t0_fp, 3),
                "t1": round(t1_fp, 3),
                "set": fp_set,
                "from": item.get("from") if isinstance(item.get("from"), list) else [-0.5, 1.15, 0.25],
                "to": item.get("to") if isinstance(item.get("to"), list) else [1.1, 0.35, 0.2],
                "arc_y": float(item.get("arc_y", 1.55 if fk == "durum_wrap" else (1.4 if fk == "rocket" else 0.12))),
                "scale": float(item.get("scale", 1.0)),
                "spin_flips": float(item.get("spin_flips", 3.0 if fk in ("durum_wrap", "hat", "parcel") else 0.0)),
                "follow_camera": bool(item.get("follow_camera", True)),
                "dof_coc": float(item.get("dof_coc", 9.5 if fk == "durum_wrap" else 11.5)),
                "dof_range": float(item.get("dof_range", 3.4)),
                "fov": float(item.get("fov", 42.0 if fk == "durum_wrap" else 36.0)),
                "side_offset": float(item.get("side_offset", 0.65)),
                "chase_dist": float(item.get("chase_dist", 1.45)),
            })

    # Normalize 3D vehicles & auto-choreograph street vehicle + collision + tumbling wrap/rider when story depicts one
    vehicles: List[Dict[str, Any]] = []
    raw_vh = storyboard_override.get("vehicles") if isinstance(storyboard_override, dict) else None
    if isinstance(raw_vh, list):
        for vh in raw_vh[:6]:
            if not isinstance(vh, dict):
                continue
            vk = str(vh.get("kind") or "ebike").lower().strip()
            if vk not in ("ebike", "bicycle", "scooter", "motorcycle", "car", "cart"):
                vk = "ebike"
            vh_set = str(vh.get("set") or (sets[0] if sets else "neighborhood_street"))
            if vh_set not in valid_set_pool:
                vh_set = sets[0] if sets else "neighborhood_street"
            t0_v = max(0.0, float(vh.get("t0", 0.5)))
            t1_v = min(dur, max(t0_v + 0.5, float(vh.get("t1", dur * 0.65))))
            vehicles.append({
                "kind": vk,
                "set": vh_set,
                "t0": round(t0_v, 3),
                "t1": round(t1_v, 3),
                "from": vh.get("from") if isinstance(vh.get("from"), list) else [-3.8, 0.0, 0.8],
                "to": vh.get("to") if isinstance(vh.get("to"), list) else [0.15, 0.0, 0.4],
                "rider_role": vh.get("rider_role"),
                "skid_at": round(float(vh["skid_at"]), 3) if vh.get("skid_at") is not None else None,
                "crash_at": round(float(vh["crash_at"]), 3) if vh.get("crash_at") is not None else None,
                "scale": float(vh.get("scale", 1.0)),
                "color": vh.get("color"),
            })

    has_vehicle_cue = any(k in ctx_low for k in ("bisiklet", "elektrikli bisiklet", "scooter", "motosiklet", "ebike", "bicycle", "motorcycle"))
    has_crash_cue = any(k in ctx_low for k in ("çarp", "fren", "kaydı", "kaza", "kapakland", "takla", "devril", "crash", "skid", "hit"))
    if not vehicles and has_vehicle_cue and has_crash_cue and dur >= 10.0:
        street_set = "neighborhood_street"
        if street_set not in sets:
            sets = [street_set] + [s for s in sets if s != street_set][:3]
        # Anchor collision to actual spoken impact/braking words so the action matches audio narration
        impact_hits = [
            _find_phrase_time(kw, words, dur, -1.0)
            for kw in ("çarpınca", "çarpıp", "çarptı", "devrildi", "havaya uçtu", "kapakland", "kaza", "crash", "hit")
            if kw in ctx_low
        ]
        impact_hits = [t for t in impact_hits if t > 1.5]
        if not impact_hits:
            brake_hits = [
                _find_phrase_time(kw, words, dur, -1.0) + 1.4
                for kw in ("frenleri", "fren sıktı", "fren", "skid")
                if kw in ctx_low
            ]
            impact_hits = [t for t in brake_hits if t > 1.5]
        raw_crash_t = min(impact_hits) if impact_hits else dur * 0.52
        crash_t = min(max(4.0, dur - 4.8), max(3.6, raw_crash_t))
        t_ride0 = max(1.2, round(crash_t - 5.2, 2))
        t_skid = max(t_ride0 + 0.9, round(crash_t - 0.95, 2))
        t_crash = round(crash_t, 2)
        t_fall_end = round(min(dur - 2.6, t_crash + 2.8), 2)
        t_apology_end = round(min(dur - 1.2, t_fall_end + max(2.6, (dur - t_fall_end) * 0.48)), 2)

        vk_auto = "scooter" if ("scooter" in ctx_low or "motosiklet" in ctx_low) else "ebike"
        rider_r = "male_1" if "male_1" in cast else "narrator"
        ped_r = "male_2" if "male_2" in cast else ("elder_mystery" if "elder_mystery" in cast else "male_1")
        if ped_r == rider_r:
            cast.setdefault("male_2", dict(cast[rider_r], cloth="#334155"))
            ped_r = "male_2"
        ped_prop = "durum_wrap" if has_durum_ctx else None

        vehicles.append({
            "kind": vk_auto,
            "set": street_set,
            "t0": t_ride0,
            "t1": round(dur, 2),
            "from": [-2.6, 0.0, 0.72],
            "to": [0.02, 0.0, 0.40],
            "rider_role": rider_r,
            "skid_at": t_skid,
            "crash_at": t_crash,
            "scale": 1.18,
        })
        fk_drop = "durum_wrap" if has_durum_ctx else "hat"
        flying_props = [{
            "kind": fk_drop,
            "t0": round(t_crash + 0.05, 3),
            "t1": round(min(dur - 0.8, t_crash + 2.2), 3),
            "set": street_set,
            "from": [0.40, 1.18, 0.25],
            "to": [0.32, 0.96, -0.22],
            "arc_y": 1.45,
            "scale": 1.28,
            "spin_flips": 3.0,
            "follow_camera": False,
        }]
        shots = [
            {
                "shot_index": 0, "start": 0.0, "end": t_crash, "set": street_set,
                "speaker": clean_timeline[0]["role"] if clean_timeline else "narrator",
                "actors": {
                    rider_r: {"pos": [-2.2, 0.0, 0.72], "expr": "worried", "look": 0.55},
                    ped_r: {"from_pos": [0.68, 0.0, -0.10], "to_pos": [0.40, 0.0, 0.25], "expr": "smile", "look": -0.35, "propR": ped_prop},
                },
            },
            {
                "shot_index": 1, "start": t_crash, "end": t_fall_end, "set": street_set,
                "speaker": "narrator",
                "actors": {
                    rider_r: {"pos": [-0.14, 0.0, 0.40], "action": "crash_fall", "fall_at": t_crash, "knockback_x": -0.32, "knockback_roll": -66, "expr": "surprised", "look": 0.3},
                    ped_r: {"pos": [0.42, 0.0, 0.25], "action": "crash_fall", "fall_at": t_crash, "knockback_x": 0.34, "knockback_roll": 70, "expr": "surprised", "look": -0.3},
                },
            },
            {
                "shot_index": 2, "start": t_fall_end, "end": t_apology_end, "set": street_set,
                "speaker": rider_r,
                "actors": {
                    rider_r: {"pos": [-0.36, 0.0, -0.28], "expr": "worried", "look": 0.42},
                    ped_r: {"pos": [0.36, 0.0, -0.28], "expr": "smile", "look": -0.42, "propR": ped_prop},
                },
            },
            {
                "shot_index": 3, "start": t_apology_end, "end": dur, "set": street_set,
                "speaker": "narrator",
                "actors": {
                    rider_r: {"pos": [-0.38, 0.0, -0.28], "expr": "laugh", "look": 0.35},
                    ped_r: {"pos": [0.38, 0.0, -0.28], "expr": "laugh", "look": -0.35, "propR": ped_prop},
                },
            },
        ]
        camera_keys = [
            {"t": 0.0, "set": street_set, "pos": [0.22, 1.48, 4.95], "look": [0.22, 1.05, 0.05], "fov": 54},
            {"t": t_ride0, "set": street_set, "pos": [-0.15, 1.46, 5.45], "look": [0.0, 0.96, 0.30], "fov": 56, "move": "glide", "dur": 0.75},
            {"t": max(t_ride0 + 0.2, t_skid - 0.15), "set": street_set, "pos": [0.08, 1.38, 5.15], "look": [0.10, 0.92, 0.25], "fov": 56, "move": "ease_out", "dur": 0.50},
            {"t": t_fall_end, "set": street_set, "pos": [0.0, 1.42, 4.45], "look": [0.0, 1.06, -0.25], "fov": 52, "move": "glide", "dur": 0.55},
            {"t": t_apology_end, "set": street_set, "pos": [0.0, 1.46, 4.55], "look": [0.0, 1.10, -0.25], "fov": 52, "move": "glide", "dur": 0.60},
        ]
        kicks.append({"t": t_crash, "amp": 1.35})
        cues.append({"t": t_skid, "type": "tire_skid", "dur": 0.65, "gain": 0.92})
        cues.append({"t": t_crash, "type": "crash_impact", "dur": 0.78, "gain": 0.98})
        cues.append({"t": round(t_crash + 0.12, 2), "type": "oof", "dur": 0.32, "gain": 0.90})
        auto_crash_flash: Optional[float] = round(t_crash, 3)
    # Auto-add signature flying_prop shot in wild_west_town or rooftop_moon_workshop when not overridden
    elif not flying_props and dur >= 10.0 and sets:
        auto_crash_flash = None
        lead_set = sets[0]
        if lead_set == "wild_west_town" and has_bullet_ctx:
            t_b0 = round(min(dur * 0.42, max(1.8, phases[1]["end_sec"] if len(phases) > 1 else dur * 0.25)), 2)
            t_b1 = round(min(dur - 1.5, t_b0 + 1.45), 2)
            if t_b1 - t_b0 >= 0.8:
                flying_props.append({
                    "kind": "bullet", "t0": t_b0, "t1": t_b1, "set": "wild_west_town",
                    "from": [-1.1, 1.22, -0.35], "to": [1.5, 1.22, -0.35], "arc_y": 0.05,
                    "scale": 1.05, "follow_camera": True, "dof_coc": 11.5, "dof_range": 3.0, "fov": 36.0,
                })
                cues.append({"t": max(0.05, t_b0 - 0.04), "type": "gunshot", "dur": 0.48, "gain": 0.95})
                cues.append({"t": t_b0 + 0.08, "type": "bullet_whiz", "dur": min(0.9, t_b1 - t_b0), "gain": 0.85})
        elif lead_set == "rooftop_moon_workshop" and has_rocket_ctx:
            t_r0 = round(min(dur * 0.68, max(3.0, phases[-2]["start_sec"] if len(phases) >= 2 else dur * 0.6)), 2)
            t_r1 = round(min(dur - 1.0, t_r0 + 2.2), 2)
            if t_r1 - t_r0 >= 0.9:
                flying_props.append({
                    "kind": "rocket", "t0": t_r0, "t1": t_r1, "set": "rooftop_moon_workshop",
                    "from": [1.6, 0.95, -2.0], "to": [-0.35, 4.6, -7.8], "arc_y": 0.85,
                    "scale": 0.95, "follow_camera": True, "dof_coc": 8.0, "dof_range": 4.2, "fov": 44.0,
                })
                cues.append({"t": max(0.05, t_r0 - 0.05), "type": "rocket_ignite", "dur": 1.3, "gain": 0.95})

    flash_at: List[float] = []
    if isinstance(storyboard_override, dict) and isinstance(storyboard_override.get("flash_at"), list):
        for tf in storyboard_override["flash_at"]:
            try:
                fval = float(tf)
                if 0.0 <= fval <= dur:
                    flash_at.append(round(fval, 3))
            except Exception:
                pass
    elif "auto_crash_flash" in locals() and auto_crash_flash is not None:
        flash_at.append(auto_crash_flash)
    elif len(phases) > 1 and dur >= 12.0 and (sets and sets[0] in ("wild_west_town", "historic_bridge", "rooftop_moon_workshop", "neighborhood_street")):
        # Style-Bible hook-exit crisp 4-frame flash punch
        flash_at.append(round(float(phases[0]["end_sec"]), 3))
    # Add synchronized audio SFX cues for narrative HUD/card beats
    for cs in overlays.get("chip_stacks") or []:
        for it in (cs.get("items") or [])[:4]:
            t_c = round(float(it.get("t", 0.0)), 3)
            if 0.05 < t_c < dur - 0.15:
                cues.append({"t": t_c, "type": "pop", "dur": 0.28})
    for mc in overlays.get("message_cards") or []:
        t_m = round(float(mc.get("start", 0.0)), 3)
        if 0.05 < t_m < dur - 0.2:
            cues.append({"t": t_m, "type": "shimmer", "dur": 0.45})
    for ec in overlays.get("ecg_pulses") or []:
        t_e = round(float(ec.get("start", 0.0)), 3)
        if 0.05 < t_e < dur - 0.2:
            cues.append({"t": t_e, "type": "boom", "dur": 0.55})
    for cc in overlays.get("choice_cards") or []:
        t_ab = round(float(cc.get("start", 0.0)), 3)
        if 0.05 < t_ab < dur - 0.2:
            cues.append({"t": t_ab, "type": "whoosh", "dur": 0.4})
    cues.sort(key=lambda c: float(c.get("t", 0.0)))

    used_sets = list(dict.fromkeys([sh["set"] for sh in shots] or sets))
    ardy_requests = _assign_ardy_clips(shots, cast, scene_beats, dur)
    _assign_locomotion_and_poses(shots, cast, scene_beats, clean_timeline, dur)
    pres_mode_final = (
        "no_narrator"
        if hide_narrator
        else ("dramatic_reenactment" if use_dramatic_reenactment else str((story_profile or {}).get("presentation_mode") or "in_scene_guide").strip())
    )
    ambience_prompt = SET_AMBIENCE_MAP.get(used_sets[0] if used_sets else "cloud_tower", "quiet room atmosphere")
    host_label = "" if hide_narrator else str(host_cfg.get("name") or "").strip()
    if (not hide_narrator) and host_species == "wise_uncle" and not host_label:
        host_label = "Niyaz Dayı"

    # Build ShotProductionSchema (`narrative_meta`) cleanly for every shot (including override shots)
    shot_schemas: List[ShotProductionSchema] = []
    for s_idx, sh in enumerate(shots):
        s_start = float(sh.get("start", 0.0))
        s_end = max(s_start + 0.1, float(sh.get("end", dur)))
        sp_r = str(sh.get("speaker") or "narrator")
        sh_set = str(sh.get("set") or (used_sets[0] if used_sets else "bedroom_desk"))
        cam_p = str(sh.pop("camera_preset", None) or sh.get("camera_preset") or "medium_two_shot")
        b_txt = str(sh.pop("_beat_text", "") or "")
        neuro_obj = sh.pop("_neuro", None)
        seq_obj = sh.pop("_seq", None)
        phase_obj = sh.pop("_phase", None)
        sfx_k = sh.pop("_sfx_kind", None)
        is_rel = bool(sh.pop("_is_seq_end", False))

        if not isinstance(seq_obj, dict) or not seq_obj:
            seq_obj = next(
                (sq for sq in blueprint_sequences if float(sq.get("start_sec", 0.0)) <= s_start <= float(sq.get("end_sec", dur)) + 0.05),
                blueprint_sequences[-1] if blueprint_sequences else {"sequence_number": 1, "dramatic_question": title or "Story tension", "tension_rating": 5},
            )
        if not isinstance(phase_obj, dict) or not phase_obj:
            phase_obj = next((p for p in phases if float(p["start_sec"]) <= s_start <= float(p["end_sec"]) + 0.05), phases[-1])
        if neuro_obj is None:
            neuro_obj = derive_neurocognition_for_shot(
                progress_pct=(s_start / max(0.1, dur)) * 100.0,
                beat_text=b_txt,
                phase_name=str(phase_obj.get("phase") or ""),
                is_sequence_end=is_rel,
                is_cliffhanger=False,
                has_multiple_actors=(len(sh.get("actors") or {}) >= 2),
            )
        if neuro_obj.flashback_interruption and 0.5 < s_start < dur - 0.5:
            t_fb = round(s_start, 3)
            if all(abs(t_fb - tf) > 0.25 for tf in flash_at):
                flash_at.append(t_fb)
        if neuro_obj.cliffhanger_hold and s_end < dur - 0.15:
            cues.append({"t": round(max(s_start, s_end - 0.25), 3), "type": "boom", "dur": 0.6, "gain": 0.72})

        actor_keys = list((sh.get("actors") or {}).keys())
        anchor_id = sp_r if sp_r in actor_keys else (actor_keys[0] if actor_keys else "narrator")
        sfx_list = [str(sfx_k)] if sfx_k else []
        schema_item = ShotProductionSchema(
            shot_id=f"SHOT_{s_idx:03d}",
            sequence_metadata=SequenceMetadataSpec(
                sequence_number=max(1, min(8, int(seq_obj.get("sequence_number") or 1))),
                dramatic_question=str(seq_obj.get("dramatic_question") or title or "Central dramatic premise"),
                dangling_cause=str(seq_obj.get("dangling_cause") or ""),
                target_duration_seconds=round(s_end - s_start, 3),
                tension_rating=max(1, min(10, int(seq_obj.get("tension_rating") or 5))),
                has_relief_beat=is_rel or bool(seq_obj.get("has_relief_beat")),
            ),
            narrative_beat=NarrativeBeatSpec(
                beat_type=str(phase_obj.get("title_en") or phase_obj.get("phase") or "Fun and Games"),
                character_internal_state=f"{phase_obj.get('hauge_stage', 'Identity')} ({phase_obj.get('truby_step', 'Desire')})",
                expectation_gap="",
                dramatic_irony=None,
                plant_payoff_ref=None,
            ),
            retention_and_neurocognition=neuro_obj,
            visual_generation_parameters=VisualGenerationSpec(
                pipeline_route=PipelineRoute.THREEJS_3D_BENDY,
                character_anchor_id=anchor_id,
                set_id=sh_set,
                camera_preset=cam_p,
            ),
            auditory_design=AuditoryDesignSpec(
                dialogue_line=b_txt[:220],
                speaker_role=sp_r,
                leitmotif_ref=None,
                sound_fx=sfx_list,
            ),
        )
        sh["narrative_meta"] = schema_item.to_storyboard_meta()
        shot_schemas.append(schema_item)

    flash_at.sort()
    cues.sort(key=lambda c: float(c.get("t", 0.0)))

    leitmotif_objs = plan_leitmotif_cues(
        shots,
        category=story_category,
        theme="modern" if is_modern else "historical_fantasy",
        duration_sec=dur,
    )
    leitmotif_cues = [c.model_dump(mode="json") | {"start_sec": c.start_sec} for c in leitmotif_objs]

    # Link nearest active leitmotif_ref onto matching shots cleanly
    for lc in leitmotif_cues:
        lc_t = float(lc["trigger_sec"])
        for sh, sc in zip(shots, shot_schemas):
            if float(sh.get("start", 0.0)) <= lc_t <= float(sh.get("end", dur)) + 0.05:
                sc.auditory_design.leitmotif_ref = str(lc["motif"])
                sh["narrative_meta"]["auditory_design"]["leitmotif_ref"] = str(lc["motif"])
                break

    drama_bp = DramaBlueprint(
        episode_id=re.sub(r"[^a-zA-Z0-9_-]", "_", (title or "episode").lower()).strip("_") or "episode",
        mode=str(blueprint_dict.get("mode") or ("long_8sequence" if dur >= 120.0 else "shorts_6phase")),
        duration_sec=round(dur, 3),
        language=lang or "tr",
        dramatic_motor=dramatic_motor_enum,
        sequences=blueprint_sequences,
        plants_payoffs=[],
        leitmotif_cues=leitmotif_objs,
        shots=shot_schemas,
    )

    storyboard_out: Dict[str, Any] = {
        "version": 3,
        "title": title,
        "fps": int(fps),
        "aspect_ratio": "16:9" if is_widescreen else "9:16",
        "duration_sec": round(dur, 3),
        "theme": "modern" if is_modern else "historical_fantasy",
        "presentation_mode": pres_mode_final,
        "hide_narrator": hide_narrator,
        "narrator_mode": "none" if hide_narrator else (narr_mode or "standard"),
        "host_label": host_label,
        "ambience": ambience_prompt,
        "sets": used_sets,
        "custom_sets": clean_custom_sets,
        "set_events": set_events,
        "cast": cast,
        "speaker_timeline": clean_timeline,
        "hollywood_phases": phases,
        "camera_keys": camera_keys,
        "shots": shots,
        "vehicles": vehicles,
        "flying_props": flying_props,
        "flash_at": flash_at,
        "kicks": kicks,
        "cues": cues,
        "overlays": overlays,
        "ardy_requests": ardy_requests,
    }

    diag_report = NarrativeDiagnosticValidator().validate(storyboard_out, blueprint=drama_bp, auto_heal=True)
    storyboard_out["drama_blueprint"] = drama_bp.model_dump(mode="json")
    storyboard_out["leitmotif_cues"] = leitmotif_cues
    storyboard_out["diagnostic_report"] = diag_report.model_dump(mode="json")
    return storyboard_out
