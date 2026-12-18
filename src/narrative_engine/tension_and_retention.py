"""
tension_and_retention.py
========================
Section 1 (5 Dramatic Motors), Section 2 (McKee Expectation Gap & Plant/Payoff,
Hitchcock Dramatic Irony & Relief), and Section 3 (Neurocognition Retention Curves,
Camera Framing, Temporal Stretching & Auditory Leitmotif Pre-Roll Planning).

Zero external API dependencies — runs 100% locally and deterministically.
"""

from __future__ import annotations

from enum import Enum
from typing import Any, Dict, List, Optional
from pydantic import BaseModel, Field


class DramaticMotorType(str, Enum):
    """Blake Snyder's 5 core narrative transformation engines (Guide Section 1)."""
    GOLDEN_FLEECE = "Golden Fleece"
    INSTITUTIONALIZED = "Institutionalized"
    OUT_OF_THE_BOTTLE = "Out of the Bottle"
    SUPERHERO = "Superhero"
    WHYDUNIT = "Whydunit"


class EmotionalCurveState(str, Enum):
    """Rise-Fall emotional retention curve state per shot (Guide Section 3 & 5)."""
    RISE = "Rise"
    FALL = "Fall"
    PLATEAU = "Plateau"
    SPIKE = "Spike"


class CameraFraming(str, Enum):
    """Neurocognitive empathy shot framing scale (Guide Section 3 & 5)."""
    EXTREME_CLOSE_UP = "Extreme Close-Up"
    CLOSE_UP = "Close-Up"
    MEDIUM_SHOT = "Medium Shot"
    WIDE_SHOT = "Wide Shot"


class PlantType(str, Enum):
    """Robert McKee Plant taxonomy (Guide Section 2)."""
    ESTABLISHING = "establishing"
    SOFT = "soft"


class LeitmotifTheme(str, Enum):
    """Operatic auditory leitmotif themes coded to dramatic conflict/emotion (Guide Section 3)."""
    TENSION_OSTINATO = "tension_ostinato"
    BETRAYAL_MINOR = "betrayal_minor"
    HERO_ESSENCE = "hero_essence"
    RELIEF_WARM = "relief_warm"
    COMIC_MISCHIEF = "comic_mischief"
    MILITARY_BRASS = "military_brass"
    MYSTERY_DRONE = "mystery_drone"


class ExpectationGapSpec(BaseModel):
    """McKee Expectation vs. Reality Gap model."""
    expected_outcome: str = Field(..., min_length=1, description="What the character expects from their action")
    reality_response: str = Field(..., min_length=1, description="Unexpected resistance or reversal from objective reality")
    gap_intensity: float = Field(default=0.7, ge=0.0, le=1.0, description="Normalized dramatic gap severity")


class DramaticIronySpec(BaseModel):
    """Hitchcockian information asymmetry (Bomb under the table) & Relief spec."""
    audience_knowledge: str = Field(..., min_length=1, description="Hidden threat/truth shown to the viewer early")
    character_knowledge: str = Field(..., min_length=1, description="What characters on screen mistakenly believe")
    bomb_revealed_at_pct: Optional[float] = Field(
        default=None, ge=0.0, le=100.0, description="Percentage point where threat/truth is revealed to viewer"
    )
    relief_beat_enabled: bool = Field(
        default=True, description="Whether catharsis/relief breather follows prolonged suspense"
    )


class PlantPayoffItem(BaseModel):
    """Chekhov/McKee plant & payoff ledger entry."""
    plant_id: str = Field(..., min_length=1)
    plant_type: PlantType = Field(default=PlantType.ESTABLISHING)
    prop_or_detail: str = Field(..., min_length=1)
    planted_shot_idx: int = Field(..., ge=0)
    payoff_shot_idx: Optional[int] = Field(default=None, ge=0)


class NeurocognitionDirective(BaseModel):
    """Per-shot mirror neuron, Rise-Fall curve, framing & temporal stretching directive."""
    emotional_curve_state: EmotionalCurveState
    camera_framing: CameraFraming
    temporal_stretching: float = Field(default=1.0, ge=0.25, le=2.0)
    mirror_neuron_trigger: str = Field(default="")
    flashback_interruption: bool = Field(default=False)
    cliffhanger_hold: bool = Field(default=False)


class LeitmotifCue(BaseModel):
    """Audio leitmotif cue triggered prior to character/event onset (conditioning rule)."""
    motif: LeitmotifTheme
    trigger_sec: float = Field(..., ge=0.0)
    preroll_sec: float = Field(default=1.5, ge=0.0, le=4.0)
    duration_sec: float = Field(default=3.2, gt=0.2, le=12.0)
    intensity: float = Field(default=0.65, ge=0.1, le=1.0)
    character_or_event: str = Field(default="")

    @property
    def start_sec(self) -> float:
        return round(max(0.0, self.trigger_sec - self.preroll_sec), 3)


_SHOCK_TRAUMA_CUES = (
    "şok", "ihanet", "ağla", "hıçkıra", "yıkıl", "patla", "facia", "çöktü",
    "yetersiz bakiye", "reddet", "rezil", "tuzak", "tehlike", "felaket", "eyvah",
    "disaster", "failed", "failure", "betray", "shock", "collapse", "crash",
    "exploded", "explosion", "melt", "catastroph", "abandoned", "cancelled", "billions",
)

_FLASHBACK_CUES = (
    "hatırla", "geçmiş", "yıllar önce", "o gün", "meğer", "eskiden", "çocukluğ",
    "remember", "flashback", "years ago", "back when", "months earlier", "originally",
)

_COMIC_CUES = (
    "kahkaha", "gül", "komik", "dürüm", "saçma", "absürt", "troll", "şaka",
    "laugh", "hilarious", "absurd", "ridiculous", "lemon", "joke", "funny",
)


def infer_dramatic_motor(text: str, category: str = "story") -> DramaticMotorType:
    """Infers the governing Blake Snyder dramatic motor from story text & channel category."""
    cat = (category or "story").lower().strip()
    low = (text or "").lower()

    if cat in ("crayon_combat", "military", "military_tech", "aviation", "blackbox", "havacilik", "flight"):
        return DramaticMotorType.INSTITUTIONALIZED

    if any(k in low for k in ("pentagon", "donanma", "ordusu", "ihale", "bürokrasi", "okul", "sınıf", "şirket", "patron", "navy", "contractor", "congress", "budget", "committee")):
        return DramaticMotorType.INSTITUTIONALIZED
    if any(k in low for k in ("gizem", "kim yaptı", "sır", "cinayet", "kayıp", "soruşturma", "ihanet", "secret", "mystery", "investigation", "whydunit", "conspiracy", "hidden")):
        return DramaticMotorType.WHYDUNIT
    if any(k in low for k in ("dilek", "büyü", "lanet", "iksir", "sihir", "portal", "evren", "what if", "ya olsaydı", "curse", "magic", "wish", "simülasyon")):
        return DramaticMotorType.OUT_OF_THE_BOTTLE
    if any(k in low for k in ("kahraman", "süper", "özel güç", "seçilmiş", "dahi", "hero", "superpower", "prodigy", "chosen")):
        return DramaticMotorType.SUPERHERO
    return DramaticMotorType.GOLDEN_FLEECE


def derive_neurocognition_for_shot(
    progress_pct: float,
    beat_text: str,
    phase_name: str = "",
    is_sequence_end: bool = False,
    is_cliffhanger: bool = False,
    has_multiple_actors: bool = False,
) -> NeurocognitionDirective:
    """Computes deterministic neurocognitive framing, Rise-Fall state, and pacing stretch for one shot."""
    pct = max(0.0, min(100.0, float(progress_pct)))
    low = (beat_text or "").lower()
    phase_low = (phase_name or "").lower()

    has_flashback = any(k in low for k in _FLASHBACK_CUES)
    has_shock = any(k in low for k in _SHOCK_TRAUMA_CUES)

    # Opening Hook Rule (Guide Section 7: Early drop-off prevention)
    if pct <= 5.0:
        return NeurocognitionDirective(
            emotional_curve_state=EmotionalCurveState.SPIKE,
            camera_framing=CameraFraming.CLOSE_UP if has_multiple_actors else CameraFraming.CLOSE_UP,
            temporal_stretching=1.0,
            mirror_neuron_trigger="hook_eye_contact",
            flashback_interruption=False,
            cliffhanger_hold=False,
        )

    # Sequence-end rhythmic relief (Frank Daniel contrast principle)
    if is_sequence_end and not is_cliffhanger and pct < 96.0:
        return NeurocognitionDirective(
            emotional_curve_state=EmotionalCurveState.PLATEAU,
            camera_framing=CameraFraming.WIDE_SHOT,
            temporal_stretching=1.0,
            mirror_neuron_trigger="exhale_relief",
            flashback_interruption=has_flashback,
            cliffhanger_hold=False,
        )

    # Peak shock / trauma / All-Is-Lost emotional drop
    if has_shock:
        curve = EmotionalCurveState.FALL if (65.0 <= pct <= 83.0 or "all_is_lost" in phase_low or "dark" in phase_low) else EmotionalCurveState.SPIKE
        framing = CameraFraming.CLOSE_UP if has_multiple_actors else CameraFraming.EXTREME_CLOSE_UP
        return NeurocognitionDirective(
            emotional_curve_state=curve,
            camera_framing=framing,
            temporal_stretching=0.68,
            mirror_neuron_trigger="wide_eyes_freeze",
            flashback_interruption=has_flashback,
            cliffhanger_hold=is_cliffhanger,
        )

    if is_cliffhanger:
        return NeurocognitionDirective(
            emotional_curve_state=EmotionalCurveState.SPIKE,
            camera_framing=CameraFraming.CLOSE_UP,
            temporal_stretching=0.75,
            mirror_neuron_trigger="held_breath_freeze",
            flashback_interruption=has_flashback,
            cliffhanger_hold=True,
        )

    # Default Rise-Fall emotional wave matched to Hollywood beat positions
    if 46.0 <= pct <= 56.0:
        curve = EmotionalCurveState.SPIKE
        framing = CameraFraming.CLOSE_UP
        trigger = "midpoint_realization"
    elif 70.0 <= pct <= 82.0:
        curve = EmotionalCurveState.FALL
        framing = CameraFraming.CLOSE_UP if not has_multiple_actors else CameraFraming.MEDIUM_SHOT
        trigger = "shoulders_drop"
    elif 82.0 < pct <= 94.0:
        curve = EmotionalCurveState.SPIKE
        framing = CameraFraming.CLOSE_UP if has_multiple_actors else CameraFraming.EXTREME_CLOSE_UP
        trigger = "climax_resolve"
    elif pct > 94.0:
        curve = EmotionalCurveState.PLATEAU
        framing = CameraFraming.WIDE_SHOT if has_multiple_actors else CameraFraming.MEDIUM_SHOT
        trigger = "aftermath_calm"
    else:
        curve = EmotionalCurveState.RISE
        framing = CameraFraming.MEDIUM_SHOT if has_multiple_actors else CameraFraming.CLOSE_UP
        trigger = "curious_lean_in"

    return NeurocognitionDirective(
        emotional_curve_state=curve,
        camera_framing=framing,
        temporal_stretching=0.85 if has_flashback else 1.0,
        mirror_neuron_trigger=trigger,
        flashback_interruption=has_flashback,
        cliffhanger_hold=False,
    )


def plan_leitmotif_cues(
    shots: List[Dict[str, Any]],
    category: str = "story",
    theme: str = "modern",
    duration_sec: float = 30.0,
) -> List[LeitmotifCue]:
    """
    Plans operatic auditory leitmotif cues 0.8-1.5s BEFORE dramatic shifts
    (Guide Section 3: Conditioning & Pre-notification rule).
    """
    dur = max(6.0, float(duration_sec or 30.0))
    cat = (category or "story").lower().strip()
    is_short = dur < 75.0
    preroll = 0.8 if is_short else 1.5
    min_gap = 4.2 if is_short else 7.0
    cue_dur = 2.4 if is_short else 3.4

    candidates: List[LeitmotifCue] = []
    n_shots = len(shots or [])
    if n_shots == 0:
        return candidates

    is_military = cat in ("crayon_combat", "military", "military_tech", "aviation", "blackbox", "havacilik")

    for idx, sh in enumerate(shots):
        s_t = float(sh.get("start", 0.0))
        if s_t >= dur - 1.2:
            continue
        meta = sh.get("narrative_meta") or {}
        neuro = meta.get("retention_and_neurocognition") or {}
        seq_meta = meta.get("sequence_metadata") or {}
        curve = str(neuro.get("emotional_curve_state") or "Rise")
        trigger_name = str(neuro.get("mirror_neuron_trigger") or "")
        is_relief = bool(seq_meta.get("has_relief_beat")) or curve == EmotionalCurveState.PLATEAU.value

        pct = (s_t / dur) * 100.0
        motif: Optional[LeitmotifTheme] = None
        intensity = 0.62

        if idx == 0:
            motif = LeitmotifTheme.MILITARY_BRASS if is_military else (
                LeitmotifTheme.MYSTERY_DRONE if theme == "historical_fantasy" else LeitmotifTheme.TENSION_OSTINATO
            )
            intensity = 0.68
        elif is_relief and idx > 1 and pct > 22.0:
            motif = LeitmotifTheme.RELIEF_WARM
            intensity = 0.52
        elif curve == EmotionalCurveState.FALL.value:
            motif = LeitmotifTheme.BETRAYAL_MINOR
            intensity = 0.72
        elif curve == EmotionalCurveState.SPIKE.value and idx > 0:
            if is_military:
                motif = LeitmotifTheme.MILITARY_BRASS
            elif "comic" in trigger_name:
                motif = LeitmotifTheme.COMIC_MISCHIEF
            else:
                motif = LeitmotifTheme.TENSION_OSTINATO
            intensity = 0.75
        elif pct >= 84.0 and idx == n_shots - 1:
            motif = LeitmotifTheme.HERO_ESSENCE
            intensity = 0.70

        if motif is None:
            continue

        # Ensure cue doesn't exceed track bounds
        max_len = max(0.5, dur - max(0.0, s_t - preroll) - 0.15)
        eff_dur = min(cue_dur, max_len)
        if eff_dur < 0.5:
            continue

        cand = LeitmotifCue(
            motif=motif,
            trigger_sec=round(s_t, 3),
            preroll_sec=preroll if idx > 0 else 0.0,
            duration_sec=round(eff_dur, 3),
            intensity=intensity,
            character_or_event=str(sh.get("speaker") or meta.get("narrative_beat", {}).get("beat_type") or ""),
        )
        if not candidates or (cand.start_sec - candidates[-1].start_sec) >= min_gap:
            candidates.append(cand)

    return candidates
