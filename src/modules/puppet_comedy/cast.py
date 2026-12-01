"""
cast.py — Original 3-character cast definitions, visual traits, and local voice clone bindings.
Zero overlap with reference channel designs; colors and voices are fully data-driven.
"""

from __future__ import annotations

from typing import Any, Dict, Set

VALID_EXPRESSIONS: Set[str] = {
    "normal",
    "happy",
    "smug",
    "suspicious",
    "shock",
    "panic",
    "angry",
    "deadpan",
    "cry",
    "puppy",
    "closed_laugh",
    "stuffed",  # cheeks puffed full of food!
    "drool",    # staring hungrily with shiny eyes & drool drop
}

VALID_POSES: Set[str] = {
    "idle",
    "idle_stand",
    "sitting",
    "sit_chair",
    "sit_slumped",
    "hips",
    "point",
    "shrug",
    "hold_tea",
    "hold_drink",
    "hold_plate",
    "hold_phone_ear",
    "hand_over",
    "facepalm",
    "hands_up",
    "wave",
    "eating_frenzy",
    "lean_in",
    "walk",
    "walk_normal",
    "walk_tired",
    "walk_sneak",
    "walk_happy",
    "jog",
    "run",
    "walk_out",
    "walk_in",
    "clutch_stomach",
    "shock_jump",
    "cry_kneel",
}

VALID_GAITS: Set[str] = {
    "walk_normal",
    "walk_tired",
    "walk_sneak",
    "walk_happy",
    "jog",
    "run",
}

VALID_FX: Set[str] = {
    "sweat",
    "anger",
    "blush",
    "shock_lines",
    "tears",
    "hearts",
    "drool",
    "rumble",
    "sparkles",
    "question",
    "exclaim",
    "speed_lines",
    "crumbs",
}

VALID_CAMERAS: Set[str] = {
    "wide",
    "two_shot",
    "cu_mert",
    "cu_defne",
    "cu_kaan",
    "extreme_mert",
    "extreme_defne",
    "extreme_kaan",
    "table_insert",
    "over_table",
}

VALID_SETS: Set[str] = {"cafe"}

DEFAULT_CAST: Dict[str, Dict[str, Any]] = {
    "mert": {
        "id": "mert",
        "name": "Mert",
        "label": "MERT",
        "voice_clone_id": "vc_alienes_kayit3_hybrid",
        "fallback_clone_id": "vc_1792868444",
        "voice_role": "male_1",
        "accent_color": "#FACC15",  # bright warm yellow for captions
        "visual": {
            "skin": "#F7D3B8",
            "skin_shadow": "#E2B291",
            "outline": "#2C221E",
            "hair_style": "tuft_messy",
            "hair_color": "#382820",
            "hair_highlight": "#564035",
            "outfit": "hoodie",
            "shirt_color": "#E5A93B",      # mustard yellow hoodie
            "shirt_shadow": "#C78B22",
            "accent_color": "#FFF6DF",     # hoodie strings
            "gender": "male",
            "height_scale": 1.0,
            "head_radius": 78,
            "stubble": False,
            "brows_thick": True,
        },
    },
    "defne": {
        "id": "defne",
        "name": "Defne",
        "label": "DEFNE",
        "voice_clone_id": "vc_story_cast_female_young",
        "fallback_clone_id": "vc_story_cast_female_warm",
        "voice_role": "female_1",
        "accent_color": "#F472B6",  # vibrant pink-rose for captions
        "visual": {
            "skin": "#FCE0CA",
            "skin_shadow": "#E8BEA0",
            "outline": "#2C221E",
            "hair_style": "wavy_shoulder",
            "hair_color": "#8E4A32",       # warm chestnut auburn
            "hair_highlight": "#B3684B",
            "clip_color": "#5EEAD4",       # mint hair clip signature
            "outfit": "sweater_necklace",
            "shirt_color": "#A78BFA",      # pastel lavender sweater
            "shirt_shadow": "#8B6CE0",
            "accent_color": "#FFFDF7",     # small pearl collar beads
            "gender": "female",
            "height_scale": 0.96,
            "head_radius": 74,
            "lashes": True,
            "brows_thick": False,
        },
    },
    "kaan": {
        "id": "kaan",
        "name": "Kaan",
        "label": "KAAN",
        "voice_clone_id": "vc_story_cast_male_deep",
        "fallback_clone_id": "vc_story_cast_male_warm",
        "voice_role": "male_2",
        "accent_color": "#38BDF8",  # crisp sky blue for captions
        "visual": {
            "skin": "#F0C7A8",
            "skin_shadow": "#D8A682",
            "outline": "#2C221E",
            "hair_style": "side_sweep",
            "hair_color": "#4A3A30",
            "hair_highlight": "#6A5648",
            "outfit": "bomber_jacket",
            "shirt_color": "#9F2B3F",      # burgundy bomber jacket
            "shirt_shadow": "#7D1E2F",
            "accent_color": "#F8FAFC",     # inner white tee
            "gender": "male",
            "height_scale": 1.04,
            "head_radius": 78,
            "stubble": True,
            "brows_thick": True,
        },
    },
}


def resolve_cast(episode: Dict[str, Any]) -> Dict[str, Dict[str, Any]]:
    """Merges DEFAULT_CAST with any episode-level overrides (e.g., custom voice_clone_id)."""
    cast: Dict[str, Dict[str, Any]] = {}
    for cid, base in DEFAULT_CAST.items():
        cast[cid] = {
            **base,
            "visual": dict(base["visual"]),
        }
    for cid, override in (episode.get("cast_overrides") or {}).items():
        if cid in cast and isinstance(override, dict):
            vis_ov = override.get("visual")
            for k, v in override.items():
                if k != "visual":
                    cast[cid][k] = v
            if isinstance(vis_ov, dict):
                cast[cid]["visual"].update(vis_ov)
    return cast


def validate_episode(episode: Dict[str, Any]) -> list[str]:
    """Validates an episode JSON dict and returns a list of error strings (empty = valid)."""
    errors: list[str] = []
    if not isinstance(episode, dict):
        return ["Episode must be a JSON object."]

    for req in ("id", "title", "hook_lines", "set", "beats"):
        if req not in episode:
            errors.append(f"Missing required field: '{req}'")

    if episode.get("set") not in VALID_SETS:
        errors.append(f"Unknown set: {episode.get('set')}")

    cast = resolve_cast(episode)
    beats = episode.get("beats") or []
    if not isinstance(beats, list) or len(beats) == 0:
        errors.append("Episode must contain at least one beat.")
        return errors

    for i, beat in enumerate(beats):
        bid = beat.get("id", f"beat_{i}")
        cam = beat.get("camera", "wide")
        if cam not in VALID_CAMERAS:
            errors.append(f"[{bid}] Invalid camera: '{cam}'")

        speech = beat.get("speech")
        if speech is not None:
            sp = speech.get("speaker")
            if sp not in cast:
                errors.append(f"[{bid}] Unknown speaker: '{sp}'")
            if not (speech.get("text") or "").strip():
                errors.append(f"[{bid}] Speech has empty text.")
        else:
            dur = float(beat.get("duration") or 0.0)
            if dur <= 0.1:
                errors.append(f"[{bid}] Silent beat must have duration > 0.1s.")

        for cid, state in (beat.get("characters") or {}).items():
            if cid not in cast:
                errors.append(f"[{bid}] Unknown character in beat: '{cid}'")
                continue
            expr = state.get("expr", "normal")
            if expr not in VALID_EXPRESSIONS:
                errors.append(f"[{bid}] Invalid expression '{expr}' for {cid}")
            pose = state.get("pose", "idle")
            if pose not in VALID_POSES:
                errors.append(f"[{bid}] Invalid pose '{pose}' for {cid}")
            gait = state.get("gait")
            if gait is not None and gait not in VALID_GAITS:
                errors.append(f"[{bid}] Invalid gait '{gait}' for {cid}")
            for fx_name in state.get("fx") or []:
                if fx_name not in VALID_FX:
                    errors.append(f"[{bid}] Invalid fx '{fx_name}' for {cid}")

    return errors
