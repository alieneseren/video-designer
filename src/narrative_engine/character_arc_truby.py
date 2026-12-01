"""
character_arc_truby.py
======================
Michael Hauge 6-Stage & John Truby 7-Step Character Transformation Engine.
Models the psychological inner journey from protective Identity armor to authentic Essence,
integrated with structural story action milestones, dialogue directives, and arc evaluation.
"""

from __future__ import annotations
from enum import Enum
import math
import re
from typing import Any, Dict, List, Optional, Tuple, Union
from pydantic import BaseModel, Field, field_validator


# ============================================================================
# 1. ENUMS
# ============================================================================

class HaugeStage(str, Enum):
    """Michael Hauge's 6 psychological stages of internal transformation."""
    STAGE_1_LIVING_IN_IDENTITY = "stage_1_living_in_identity"        # 0.0% - 10.0%
    STAGE_2_GLIMPSE_AND_RETREAT = "stage_2_glimpse_and_retreat"      # 10.0% - 25.0%
    STAGE_3_OSCILLATION = "stage_3_oscillation"                      # 25.0% - 50.0%
    STAGE_4_FEAR_AND_RELAPSE = "stage_4_fear_and_relapse"            # 50.0% - 75.0%
    STAGE_5_ABANDONING_ARMOR = "stage_5_abandoning_armor"            # 75.0% - 90.0%
    STAGE_6_TRANSFORMED_EQUILIBRIUM = "stage_6_transformed_equilibrium"  # 90.0% - 100.0%


class TrubyStep(str, Enum):
    """John Truby's 7 key structural steps from The Anatomy of Story."""
    WEAKNESS_AND_NEED = "weakness_and_need"  # Step 1
    DESIRE = "desire"                        # Step 2
    OPPONENT = "opponent"                    # Step 3
    PLAN = "plan"                            # Step 4
    BATTLE = "battle"                        # Step 5
    SELF_REVELATION = "self_revelation"      # Step 6
    NEW_EQUILIBRIUM = "new_equilibrium"      # Step 7


# ============================================================================
# 2. PYDANTIC MODELS
# ============================================================================

class StageBoundarySpec(BaseModel):
    """Specification of an internal transformation stage and its narrative mapping."""
    stage: HaugeStage
    truby_step: TrubyStep
    start_pct: float = Field(..., ge=0.0, le=100.0)
    end_pct: float = Field(..., ge=0.0, le=100.0)
    identity_weight: float = Field(..., ge=0.0, le=1.0)
    essence_weight: float = Field(..., ge=0.0, le=1.0)
    stage_name_en: str
    stage_name_tr: str
    description: str

    @field_validator("essence_weight")
    @classmethod
    def validate_weight_sum(cls, v: float, info) -> float:
        id_w = info.data.get("identity_weight", 0.0)
        if abs((id_w + v) - 1.0) > 1e-5:
            raise ValueError(f"Weights must sum to 1.0 (got {id_w} + {v} = {id_w + v})")
        return v


class CharacterProfile(BaseModel):
    """Rich character psychological profile defining armor, wound, and essence."""
    character_id: str = Field(..., min_length=1)
    name: str = Field(..., min_length=1)
    archetype: str = Field(..., min_length=1)
    psychological_weakness: str = Field(..., min_length=1)
    moral_weakness: str = Field(..., min_length=1)
    true_need: str = Field(..., min_length=1)
    desire: str = Field(..., min_length=1)
    identity_mask: str = Field(..., min_length=1)
    essence: str = Field(..., min_length=1)
    voice_tone: str = Field(..., min_length=1)
    catchphrase: Optional[str] = None
    backstory: Optional[str] = None
    core_fear: Optional[str] = None


class DialogueDirective(BaseModel):
    """Concrete directives for generating or evaluating character dialogue at a specific progress point."""
    stage: HaugeStage
    truby_step: TrubyStep
    progress_pct: float
    identity_weight: float = Field(..., ge=0.0, le=1.0)
    essence_weight: float = Field(..., ge=0.0, le=1.0)
    dialogue_style_rules: List[str]
    subtext_guidance: str
    sample_phrase_archetypes: List[str]
    prompt_instruction: str


# ============================================================================
# 3. CHARACTER ARC TRUBY ENGINE CLASS
# ============================================================================

class CharacterArcTruby:
    """
    Synthesizes Michael Hauge's 6-Stage Identity -> Essence Inner Journey
    with John Truby's 7 Key Story Steps to provide programmatic character arc modeling,
    dialogue directives, and transformation validation for video script generation.
    """

    STAGE_DEFINITIONS: List[StageBoundarySpec] = [
        StageBoundarySpec(
            stage=HaugeStage.STAGE_1_LIVING_IN_IDENTITY,
            truby_step=TrubyStep.WEAKNESS_AND_NEED,
            start_pct=0.0,
            end_pct=10.0,
            identity_weight=1.0,
            essence_weight=0.0,
            stage_name_en="Living in Identity",
            stage_name_tr="Kimlik İçinde Yaşamak (Kurulum)",
            description="Character is completely trapped behind defensive ego armor; psychological weakness dominates."
        ),
        StageBoundarySpec(
            stage=HaugeStage.STAGE_2_GLIMPSE_AND_RETREAT,
            truby_step=TrubyStep.DESIRE,
            start_pct=10.0,
            end_pct=25.0,
            identity_weight=0.8,
            essence_weight=0.2,
            stage_name_en="Glimpse and Retreat",
            stage_name_tr="Öz'ü Tatma ve Geri Çekilme (Yeni Durum)",
            description="First glimpse of authentic desire or vulnerability, immediately followed by defensive retrenchment."
        ),
        StageBoundarySpec(
            stage=HaugeStage.STAGE_3_OSCILLATION,
            truby_step=TrubyStep.PLAN,
            start_pct=25.0,
            end_pct=50.0,
            identity_weight=0.5,
            essence_weight=0.5,
            stage_name_en="Oscillation",
            stage_name_tr="Salınım (İlerleme & Plan)",
            description="Character vacillates between courage/authenticity and protective cynicism under fluctuating stakes."
        ),
        StageBoundarySpec(
            stage=HaugeStage.STAGE_4_FEAR_AND_RELAPSE,
            truby_step=TrubyStep.BATTLE,
            start_pct=50.0,
            end_pct=75.0,
            identity_weight=0.7,
            essence_weight=0.3,
            stage_name_en="Fear and Relapse",
            stage_name_tr="Korku ve Nüks (Komplikasyonlar & Savaş)",
            description="Mounting crisis triggers deep terror; character relapses into old protective armor, pushing allies away."
        ),
        StageBoundarySpec(
            stage=HaugeStage.STAGE_5_ABANDONING_ARMOR,
            truby_step=TrubyStep.SELF_REVELATION,
            start_pct=75.0,
            end_pct=90.0,
            identity_weight=0.1,
            essence_weight=0.9,
            stage_name_en="Abandoning Armor",
            stage_name_tr="Zırhı Terk Etme (Öz-Aydınlanma & Son İtiş)",
            description="Major Setback shatters the identity mask; hero embraces true need and acts from pure essence."
        ),
        StageBoundarySpec(
            stage=HaugeStage.STAGE_6_TRANSFORMED_EQUILIBRIUM,
            truby_step=TrubyStep.NEW_EQUILIBRIUM,
            start_pct=90.0,
            end_pct=100.0,
            identity_weight=0.0,
            essence_weight=1.0,
            stage_name_en="Transformed Equilibrium",
            stage_name_tr="Dönüşmüş Denge (Sonrası & Yeni Yaşam)",
            description="Fear conquered; character acts with selfless courage; lives permanently in essence at a higher moral equilibrium."
        )
    ]

    GENERIC_IDENTITY_MARKERS: List[str] = [
        "benim işim", "kimseye ihtiyacım yok", "saçmalık", "umurumda değil",
        "güvenmem", "asla", "yalnız", "kendim", "çekil git", "hata yaptın",
        "boş ver", "savunma", "ben bilirim", "my way", "don't need anyone",
        "leave me alone", "nonsense", "don't care", "trust no one", "never",
        "alone", "myself", "your fault", "shut up", "useless", "whatever"
    ]

    GENERIC_ESSENCE_MARKERS: List[str] = [
        "korkuyorum", "özür dilerim", "haklıydın", "birlikte", "ihtiyacım var",
        "hata yaptım", "affet", "minnettarım", "sevgi", "gerçek", "yanındayım",
        "vazgeçmeyeceğim", "fark ettim", "i'm afraid", "i was wrong", "i'm sorry",
        "together", "i need you", "forgive me", "grateful", "truth", "with you",
        "won't give up", "i understand now", "we need each other"
    ]

    @classmethod
    def clamp_progress(cls, progress_pct: float) -> float:
        """Clamps narrative progress percentage strictly to [0.0, 100.0]; rejects NaN/Inf."""
        if math.isnan(progress_pct) or math.isinf(progress_pct):
            raise ValueError("progress_pct must be a finite real number")
        return max(0.0, min(100.0, float(progress_pct)))

    def get_stage_for_progress(
        self,
        progress_pct: float
    ) -> Tuple[HaugeStage, TrubyStep, float, float]:
        """
        Determines Hauge stage, Truby step, and identity/essence weights for a timeline position.
        Progress intervals:
            [0, 10)   -> Stage 1 (Living in Identity, Weakness & Need, id=1.0, es=0.0)
            [10, 25)  -> Stage 2 (Glimpse and Retreat, Desire, id=0.8, es=0.2)
            [25, 50)  -> Stage 3 (Oscillation, Opponent if <37.5 else Plan, id=0.5, es=0.5)
            [50, 75)  -> Stage 4 (Fear and Relapse, Battle, id=0.7, es=0.3)
            [75, 90)  -> Stage 5 (Abandoning Armor, Self-Revelation, id=0.1, es=0.9)
            [90, 100] -> Stage 6 (Transformed Equilibrium, New Equilibrium, id=0.0, es=1.0)
        """
        clamped = self.clamp_progress(progress_pct)
        if clamped < 10.0:
            return (HaugeStage.STAGE_1_LIVING_IN_IDENTITY, TrubyStep.WEAKNESS_AND_NEED, 1.0, 0.0)
        elif clamped < 25.0:
            return (HaugeStage.STAGE_2_GLIMPSE_AND_RETREAT, TrubyStep.DESIRE, 0.8, 0.2)
        elif clamped < 50.0:
            truby = TrubyStep.OPPONENT if clamped < 37.5 else TrubyStep.PLAN
            return (HaugeStage.STAGE_3_OSCILLATION, truby, 0.5, 0.5)
        elif clamped < 75.0:
            return (HaugeStage.STAGE_4_FEAR_AND_RELAPSE, TrubyStep.BATTLE, 0.7, 0.3)
        elif clamped < 90.0:
            return (HaugeStage.STAGE_5_ABANDONING_ARMOR, TrubyStep.SELF_REVELATION, 0.1, 0.9)
        else:
            return (HaugeStage.STAGE_6_TRANSFORMED_EQUILIBRIUM, TrubyStep.NEW_EQUILIBRIUM, 0.0, 1.0)

    def get_hauge_stage(self, progress_pct: float) -> HaugeStage:
        """Returns the active Hauge stage for the given progress percentage."""
        return self.get_stage_for_progress(progress_pct)[0]

    def get_truby_step(self, hauge_stage: HaugeStage) -> TrubyStep:
        """Returns the canonical Truby step associated with a Hauge stage."""
        for spec in self.STAGE_DEFINITIONS:
            if spec.stage == hauge_stage:
                return spec.truby_step
        return TrubyStep.WEAKNESS_AND_NEED

    def get_dialogue_directive(
        self,
        character: CharacterProfile,
        progress_pct: float
    ) -> DialogueDirective:
        """
        Produces detailed dialogue directives for a character based on timeline progress.
        """
        stage, truby_step, id_w, es_w = self.get_stage_for_progress(progress_pct)
        clamped = self.clamp_progress(progress_pct)

        rules: List[str] = []
        subtext = ""
        phrases: List[str] = []

        if stage == HaugeStage.STAGE_1_LIVING_IN_IDENTITY:
            rules = [
                f"Speak exclusively through protective mask: '{character.identity_mask}'.",
                f"Conceal core weakness ('{character.psychological_weakness}') behind cold certainty or dismissive humor.",
                f"Explicitly reject that you need '{character.true_need}'.",
                f"Vocal tone must be guarded, terse: {character.voice_tone}."
            ]
            subtext = "Subtext: 'If I let you see who I really am, I will be hurt or destroyed.'"
            phrases = [
                "I don't need help from anyone.",
                "Leave me out of your drama; that's not my problem.",
                "Kimseye güvenmem, herkes kendi başının çaresine baksın."
            ]

        elif stage == HaugeStage.STAGE_2_GLIMPSE_AND_RETREAT:
            rules = [
                f"Pursue outer desire '{character.desire}' aggressively.",
                f"Show a brief unintentional hint of '{character.essence}', then immediately pull back with sarcasm or self-correction.",
                "Maintain emotional boundaries when anyone tries to connect."
            ]
            subtext = "Subtext: 'I want this goal, but getting close to anyone is dangerous.'"
            phrases = [
                "I'm only doing this for the objective, nothing more.",
                "Don't read into it; we just have a mutual target.",
                "Bir an düşündüm ama saçmalık. Sadece işimize bakalım."
            ]

        elif stage == HaugeStage.STAGE_3_OSCILLATION:
            rules = [
                f"Vacillate between protective mask ('{character.identity_mask}') and authentic self ('{character.essence}').",
                "During strategic alignment, show genuine passion for the mission.",
                "Under sudden friction or suspicion, snap back into defensive cynic mode."
            ]
            subtext = "Subtext: 'Maybe I can change... but what if this trust is my downfall?'"
            phrases = [
                "We can make this work together... but watch your step.",
                "I believe in the plan, but I don't believe in fairy tales.",
                "Belki de haklısın, ama ters bir hareket görürsem giderim."
            ]

        elif stage == HaugeStage.STAGE_4_FEAR_AND_RELAPSE:
            rules = [
                f"Under extreme pressure, experience a sharp relapse back into '{character.identity_mask}'.",
                f"Project fear outward through blame, exposing moral weakness: '{character.moral_weakness}'.",
                "Push allies away to shield vulnerable ego from impending disaster."
            ]
            subtext = "Subtext: 'Everything is falling apart! My armor is the only thing that kept me safe!'"
            phrases = [
                "I knew this was a mistake from the beginning!",
                "You brought this disaster on us; I have to handle it alone!",
                "Biliyordum! Kimseye güvenmemem gerekirdi, hepiniz dağıldınız!"
            ]

        elif stage == HaugeStage.STAGE_5_ABANDONING_ARMOR:
            rules = [
                f"Armor is shattered. Speak with absolute vulnerability from '{character.essence}'.",
                f"Openly confess psychological weakness ('{character.psychological_weakness}') and embrace '{character.true_need}'.",
                "Offer genuine apologies without excuses or transactional defense."
            ]
            subtext = "Subtext: 'My mask was a lie. I am ready to lose everything for what truly matters.'"
            phrases = [
                "I was wrong. I spent years hiding behind my pride.",
                "I can't do this without you. We stand together.",
                "Korkuyordum... Zırhımın beni koruduğunu sandım ama sadece yalnızlaştırmış. Özür dilerim."
            ]

        else:  # STAGE_6_TRANSFORMED_EQUILIBRIUM
            rules = [
                f"Live permanently in '{character.essence}'.",
                "Dialogue radiates quiet authority, compassion, and profound wisdom.",
                "Vocalize the new equilibrium and inspire others to drop their masks."
            ]
            subtext = "Subtext: 'Fear has no power over me anymore. I know who I truly am.'"
            phrases = [
                "We walked through the fire and found who we really are.",
                "Whatever happens next, we face it with open hearts.",
                "Korku artık bize emir veremez. Yeni yolumuz açık."
            ]

        stage_tr_title = next((s.stage_name_tr for s in self.STAGE_DEFINITIONS if s.stage == stage), stage.value)
        prompt_instruction = (
            f"### CHARACTER DIALOGUE DIRECTIVE ({character.name} @ {clamped:.1f}%)\n"
            f"- Stage: {stage.value} ({stage_tr_title}) | Truby Step: {truby_step.value}\n"
            f"- Weights: Identity (Mask)={id_w*100:.0f}% | Essence (True Self)={es_w*100:.0f}%\n"
            f"- Style Rules:\n" + "\n".join(f"  * {r}" for r in rules) + "\n"
            f"- {subtext}\n"
        )

        return DialogueDirective(
            stage=stage,
            truby_step=truby_step,
            progress_pct=clamped,
            identity_weight=id_w,
            essence_weight=es_w,
            dialogue_style_rules=rules,
            subtext_guidance=subtext,
            sample_phrase_archetypes=phrases,
            prompt_instruction=prompt_instruction
        )

    def generate_dialogue_directive(
        self,
        character: CharacterProfile,
        progress_pct: float
    ) -> DialogueDirective:
        """Alias for get_dialogue_directive to satisfy interface contract."""
        return self.get_dialogue_directive(character, progress_pct)

    def format_character_system_prompt(self, character: CharacterProfile) -> str:
        """Formats a comprehensive system prompt describing character profile and transformation constraints."""
        return (
            f"### SYSTEM CHARACTER PROFILE: {character.name}\n"
            f"- ID: {character.character_id}\n"
            f"- Archetype: {character.archetype}\n"
            f"- Protective Identity Mask (Armor): {character.identity_mask}\n"
            f"- True Essence (Authentic Self): {character.essence}\n"
            f"- Psychological Weakness: {character.psychological_weakness}\n"
            f"- Moral Weakness: {character.moral_weakness}\n"
            f"- Conscious Desire: {character.desire}\n"
            f"- Unconscious True Need: {character.true_need}\n"
            f"- Voice Tone: {character.voice_tone}\n\n"
            f"### TRANSFORMATION INVARIANT (Hauge/Truby Arc)\n"
            f"Throughout this story, {character.name}'s dialogue MUST evolve from complete dominance "
            f"of their protective mask ({character.identity_mask}) toward their authentic essence ({character.essence}). "
            f"Never write enlightened, vulnerable dialogue in early scenes (0-25%), and never write "
            f"defensive, arrogant armor dialogue in late scenes (75-100%). Respect the assigned stage percentage."
        )

    def evaluate_dialogue_sample(
        self,
        text: str,
        expected_stage: HaugeStage,
        character: CharacterProfile
    ) -> Dict[str, Any]:
        """
        Evaluates a dialogue snippet for Identity vs Essence markers and verifies stage alignment.
        """
        spec = next((s for s in self.STAGE_DEFINITIONS if s.stage == expected_stage), self.STAGE_DEFINITIONS[0])
        exp_id_w = spec.identity_weight
        exp_es_w = spec.essence_weight

        if not text or not str(text).strip():
            return {
                "stage": expected_stage,
                "identity_score": 0.0,
                "essence_score": 0.0,
                "expected_identity_weight": exp_id_w,
                "expected_essence_weight": exp_es_w,
                "alignment_score": 0.0,
                "passes_assertion": False,
                "detected_markers": {"identity_markers": [], "essence_markers": []},
                "reasoning": "Empty dialogue sample provided"
            }

        text_lower = str(text).lower()

        # Build marker lists
        id_markers = list(self.GENERIC_IDENTITY_MARKERS)
        es_markers = list(self.GENERIC_ESSENCE_MARKERS)

        # Dynamic character keywords
        for w in re.findall(r'\b\w{4,}\b', character.identity_mask.lower()):
            id_markers.append(w)
        for w in re.findall(r'\b\w{4,}\b', character.essence.lower()):
            es_markers.append(w)

        found_id = [m for m in set(id_markers) if m in text_lower]
        found_es = [m for m in set(es_markers) if m in text_lower]

        count_id = len(found_id)
        count_es = len(found_es)
        total = count_id + count_es

        if total > 0:
            id_score = round(count_id / total, 3)
            es_score = round(count_es / total, 3)
        else:
            # Fallback to stage baseline if dialogue uses neutral vocabulary
            id_score = exp_id_w
            es_score = exp_es_w

        # Alignment score: 1.0 - mean absolute deviation
        dev = (abs(id_score - exp_id_w) + abs(es_score - exp_es_w)) / 2.0
        alignment_score = max(0.0, round(1.0 - dev, 3))

        # Check assertion passing condition per stage
        passes = False
        reason = ""

        if expected_stage == HaugeStage.STAGE_1_LIVING_IN_IDENTITY:
            passes = (id_score >= es_score) and (es_score <= 0.4)
            reason = "Stage 1 requires identity dominance and low/zero essence." if not passes else "Valid Stage 1 posture."
        elif expected_stage == HaugeStage.STAGE_2_GLIMPSE_AND_RETREAT:
            passes = (id_score >= 0.5)
            reason = "Stage 2 requires identity dominance with minor essence glimpse." if not passes else "Valid Stage 2 posture."
        elif expected_stage == HaugeStage.STAGE_3_OSCILLATION:
            passes = True
            reason = "Stage 3 oscillation permits balanced or mixed posture."
        elif expected_stage == HaugeStage.STAGE_4_FEAR_AND_RELAPSE:
            passes = (id_score >= 0.4)
            reason = "Stage 4 requires relapse into identity armor under stress." if not passes else "Valid Stage 4 posture."
        elif expected_stage == HaugeStage.STAGE_5_ABANDONING_ARMOR:
            passes = (es_score >= id_score) and (es_score >= 0.6)
            reason = "Stage 5 requires clear essence dominance after armor breakdown." if not passes else "Valid Stage 5 posture."
        elif expected_stage == HaugeStage.STAGE_6_TRANSFORMED_EQUILIBRIUM:
            passes = (es_score >= id_score) and (id_score <= 0.2)
            reason = "Stage 6 requires near-total essence dominance in new equilibrium." if not passes else "Valid Stage 6 posture."

        return {
            "stage": expected_stage,
            "identity_score": id_score,
            "essence_score": es_score,
            "expected_identity_weight": exp_id_w,
            "expected_essence_weight": exp_es_w,
            "alignment_score": alignment_score,
            "passes_assertion": passes,
            "detected_markers": {
                "identity_markers": found_id,
                "essence_markers": found_es
            },
            "reasoning": reason
        }

    def validate_dialogue_arc(
        self,
        dialogue_timeline: Any,
        character: CharacterProfile
    ) -> Tuple[bool, List[str]]:
        """
        Validates that a character's dialogue across multiple scenes demonstrates
        genuine progression from Identity mask to Essence, without premature exposure
        or unresolved final armor.
        """
        if not isinstance(dialogue_timeline, (list, tuple)):
            return (False, ["Dialogue timeline must be a list of dictionaries."])

        if not dialogue_timeline:
            return (False, ["Dialogue timeline cannot be empty."])

        errors: List[str] = []
        parsed_entries: List[Tuple[float, HaugeStage, Dict[str, Any], str]] = []

        for idx, entry in enumerate(dialogue_timeline):
            if not isinstance(entry, dict):
                errors.append(f"Entry {idx} is not a dictionary.")
                continue
            if "progress_pct" not in entry:
                errors.append(f"Entry {idx} missing required 'progress_pct' field.")
                continue
            text = entry.get("text") or entry.get("dialogue") or ""
            try:
                p = float(entry["progress_pct"])
                if math.isnan(p) or math.isinf(p):
                    raise ValueError(f"Non-finite progress_pct: {p}")
                stage = self.get_hauge_stage(p)
            except (ValueError, TypeError):
                errors.append(f"Entry {idx} has invalid non-numeric or non-finite 'progress_pct': {entry.get('progress_pct')}")
                continue

            eval_res = self.evaluate_dialogue_sample(text, stage, character)
            parsed_entries.append((p, stage, eval_res, text))

        if errors:
            return (False, errors)

        # Invariant 0: Ensure timeline has sufficient scenes to establish an arc
        if len(parsed_entries) < 2:
            return (False, ["Dialogue timeline must contain at least 2 scenes to establish an arc."])

        # Invariant 1: Check early scenes (progress <= 20%) for premature essence
        early_entries = [e for e in parsed_entries if e[0] <= 20.0]
        for p, st, res, txt in early_entries:
            if res["essence_score"] > res["identity_score"] + 0.3:
                errors.append(
                    f"Premature Essence Exposure: At {p:.1f}% ({st.value}), essence score "
                    f"({res['essence_score']:.2f}) exceeded identity score ({res['identity_score']:.2f})."
                )

        # Invariant 2: Check late scenes (progress >= 85%) for persistent armor
        late_entries = [e for e in parsed_entries if e[0] >= 85.0]
        for p, st, res, txt in late_entries:
            if res["identity_score"] > res["essence_score"] + 0.3:
                errors.append(
                    f"Unresolved Identity Armor: At {p:.1f}% ({st.value}), identity score "
                    f"({res['identity_score']:.2f}) exceeded essence score ({res['essence_score']:.2f})."
                )

        # Invariant 3: Overall upward trend in essence
        if early_entries and late_entries:
            avg_early_es = sum(e[2]["essence_score"] for e in early_entries) / len(early_entries)
            avg_late_es = sum(e[2]["essence_score"] for e in late_entries) / len(late_entries)
            if avg_late_es <= avg_early_es:
                errors.append(
                    f"Non-transformative arc: Average late essence ({avg_late_es:.2f}) did not "
                    f"surpass average early essence ({avg_early_es:.2f})."
                )

        return (len(errors) == 0, errors)
