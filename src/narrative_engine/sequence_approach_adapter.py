"""
sequence_approach_adapter.py
============================
Frank Daniel & Paul Joseph Gulino USC 8-Sequence Model Narrative Adapter.
Authoritative implementation for 8-15 minute (480.0s - 900.0s) long-form YouTube essays.

Architecture:
- Divides long-form videos into 8 autonomous mini-films across 4 Acts:
    - Act I    (0.0% - 25.0%):  Sequence 1 (A) & Sequence 2 (B)
    - Act II-A (25.0% - 50.0%): Sequence 3 (C) & Sequence 4 (D)
    - Act II-B (50.0% - 75.0%): Sequence 5 (E) & Sequence 6 (F)
    - Act III  (75.0% - 100.0%): Sequence 7 (G) & Sequence 8 (H)
- Canonical Tension Progression (1-10 Scale):
    Seq 1 = 4 -> Seq 2 = 6 -> Seq 3 = 5 -> Seq 4 = 7 ->
    Seq 5 = 7 -> Seq 6 = 9 -> Seq 7 = 10 -> Seq 8 = 3
- Enforces strict boundary clamping [480.0s, 900.0s].
- Generates structured LLM prompts across aviation, military, history, and science.
- Validates script output schemas, tension progression, and sequence invariants.
"""

from __future__ import annotations
from enum import Enum
import math
from typing import Any, Dict, List, Optional, Tuple, Union
from pydantic import BaseModel, Field


class SequenceId(str, Enum):
    """Canonical sequence identifier enum representing the 8 USC sequences."""
    SEQ_1_A = "seq_1_a"
    SEQ_2_B = "seq_2_b"
    SEQ_3_C = "seq_3_c"
    SEQ_4_D = "seq_4_d"
    SEQ_5_E = "seq_5_e"
    SEQ_6_F = "seq_6_f"
    SEQ_7_G = "seq_7_g"
    SEQ_8_H = "seq_8_h"


class ActId(str, Enum):
    """Canonical 4-act structure enum for feature-length and long-form narratives."""
    ACT_I = "Act I"
    ACT_II_A = "Act II-A"
    ACT_II_B = "Act II-B"
    ACT_III = "Act III"


class SequenceSpec(BaseModel):
    """Specification model for an individual narrative sequence."""
    sequence_number: int = Field(..., ge=1, le=8, description="Sequential sequence index from 1 to 8")
    sequence_id: SequenceId = Field(..., description="Canonical sequence identifier enum")
    letter_code: str = Field(..., description="Gulino letter code A through H")
    act: ActId = Field(..., description="Act classification (Act I, Act II-A, Act II-B, Act III)")
    title_en: str = Field(..., description="Descriptive title of sequence in English")
    title_tr: str = Field(..., description="Descriptive title of sequence in Turkish")
    start_pct: float = Field(..., ge=0.0, le=100.0, description="Start percentage of total video duration")
    end_pct: float = Field(..., ge=0.0, le=100.0, description="End percentage of total video duration")
    start_sec: float = Field(..., ge=0.0, description="Start time in seconds")
    end_sec: float = Field(..., ge=0.0, description="End time in seconds")
    duration_sec: float = Field(..., gt=0.0, description="Sequence duration in seconds")
    target_word_count: int = Field(..., ge=1, description="Calculated word count budget")
    target_scenes_count: int = Field(default=4, ge=1, description="Target visual scene count")
    tension_rating: int = Field(..., ge=1, le=10, description="Dramatic tension rating on 1-10 scale")
    dramatic_motor: str = Field(..., description="Core dramatic motor driving this sequence")
    audience_psychological_state: str = Field(..., description="Target viewer psychological/emotional state")
    has_sequence_cliffhanger: bool = Field(..., description="Whether sequence ends with a major hook / threshold turning point")
    narrative_objective: str = Field(..., description="Narrative objective and key milestones")
    key_turning_point: Optional[str] = Field(default=None, description="Turning point event ending the sequence")


class SequenceApproachAdapter:
    """
    Adapter implementing Frank Daniel & Paul Joseph Gulino USC 8-Sequence Model.
    Provides mathematical timeline breakdowns, tension dynamics, prompt construction,
    and validation routines for long-form video automation (480.0s - 900.0s).
    """

    MIN_LONG_DURATION_SEC: float = 480.0   # 8 minutes
    MAX_LONG_DURATION_SEC: float = 900.0   # 15 minutes

    WORDS_PER_SEC: Dict[str, float] = {
        "tr": 2.8,
        "en": 3.2,
        "ja": 3.0,
        "ko": 3.0,
        "zh": 3.0,
        "default": 3.0
    }

    CANONICAL_TENSION_MAP: Dict[int, int] = {
        1: 4,
        2: 6,
        3: 5,
        4: 7,
        5: 7,
        6: 9,
        7: 10,
        8: 3
    }

    SEQUENCE_BLUEPRINTS: Dict[int, Dict[str, Any]] = {
        1: {
            "sequence_id": SequenceId.SEQ_1_A,
            "letter_code": "A",
            "act": ActId.ACT_I,
            "title_en": "Status Quo & Inciting Incident",
            "title_tr": "Statüko ve Katalizör",
            "tension_rating": 4,
            "has_sequence_cliffhanger": False,
            "dramatic_motor": "Ordinary world baseline, protagonist want/flaw, narrative world boundaries, and the Inciting Incident / Catalyst.",
            "audience_psychological_state": "Curiosity hooked; bonds with subject; grasps central dramatic premise question.",
            "narrative_objective": "Establish the initial status quo, reveal vulnerabilities, and deliver the disruptive catalyst that shatters normal life.",
            "key_turning_point": "Inciting Incident / Catalyst disrupts the initial equilibrium."
        },
        2: {
            "sequence_id": SequenceId.SEQ_2_B,
            "letter_code": "B",
            "act": ActId.ACT_I,
            "title_en": "Predicament & Lock-In",
            "title_tr": "Kriz ve 1. Perde Kilitlenmesi",
            "tension_rating": 6,
            "has_sequence_cliffhanger": True,
            "dramatic_motor": "Catalyst aftermath, rising debate, active resistance, and the Act I Lock-In / Crossing the Threshold.",
            "audience_psychological_state": "Narrative motor firmly engaged; stakes clarified; anticipation of new world challenges.",
            "narrative_objective": "Force protagonist to make an active, irrevocable decision committing to the journey; cross the point of no return.",
            "key_turning_point": "Act I Climax / Threshold Crossing: protagonist is locked into the struggle."
        },
        3: {
            "sequence_id": SequenceId.SEQ_3_C,
            "letter_code": "C",
            "act": ActId.ACT_II_A,
            "title_en": "First Obstacle & Special World",
            "title_tr": "İlk Engeller ve Yeni Dünya",
            "tension_rating": 5,
            "has_sequence_cliffhanger": False,
            "dramatic_motor": "Adaptation to new environment rules, testing skills, tackling first minor obstacles, introducing subplots / B-Story.",
            "audience_psychological_state": "Exploratory curiosity; enjoying the premise promise and exploring new mechanics and lore.",
            "narrative_objective": "Provide narrative breathing room after Act I lock-in; establish the mechanics of the new arena.",
            "key_turning_point": "First hurdle cleared; deeper structural problem revealed."
        },
        4: {
            "sequence_id": SequenceId.SEQ_4_D,
            "letter_code": "D",
            "act": ActId.ACT_II_A,
            "title_en": "Midpoint Shock & Reversal",
            "title_tr": "Orta Nokta Şoku ve Ters Köşe",
            "tension_rating": 7,
            "has_sequence_cliffhanger": True,
            "dramatic_motor": "Direct assault on initial objective, mounting friction, leading to the Midpoint Reversal (false victory or false defeat).",
            "audience_psychological_state": "Adrenaline surge; high engagement; stunned by fundamental plot axis inversion.",
            "narrative_objective": "Double the stakes; expose the true threat; invert character trajectory from proactive pursuit to desperate defense.",
            "key_turning_point": "Midpoint Reversal: the underlying premise shifts completely."
        },
        5: {
            "sequence_id": SequenceId.SEQ_5_E,
            "letter_code": "E",
            "act": ActId.ACT_II_B,
            "title_en": "Rising Stakes & Complications",
            "title_tr": "Tırmanan Riskler ve Komplikasyonlar",
            "tension_rating": 7,
            "has_sequence_cliffhanger": False,
            "dramatic_motor": "Antagonist counter-offensive, subplots converge, personal cost escalates, room to maneuver shrinks.",
            "audience_psychological_state": "Mounting dread and anxiety; protagonist pushed toward physical and emotional breaking point.",
            "narrative_objective": "Increase external and internal pressure; strip away backup plans; push the protagonist into an inescapable corner.",
            "key_turning_point": "Antagonist gains decisive upper hand; trap snaps shut."
        },
        6: {
            "sequence_id": SequenceId.SEQ_6_F,
            "letter_code": "F",
            "act": ActId.ACT_II_B,
            "title_en": "The Major Setback & Dark Night",
            "title_tr": "Büyük Yenilgi ve Dip Nokta",
            "tension_rating": 9,
            "has_sequence_cliffhanger": True,
            "dramatic_motor": "Act II Climax, total plan collapse, Major Setback, All Is Lost moment, confrontation with deepest flaw.",
            "audience_psychological_state": "Peak empathy, despair, and grief; breathless uncertainty over whether recovery is possible.",
            "narrative_objective": "Completely shatter the protagonist's protective ego mask; hit rock bottom; extract the crucial thematic realization.",
            "key_turning_point": "Act II Climax / All Is Lost: total devastation forces emergence of true resolve."
        },
        7: {
            "sequence_id": SequenceId.SEQ_7_G,
            "letter_code": "G",
            "act": ActId.ACT_III,
            "title_en": "The Ultimate Showdown & Climax",
            "title_tr": "Nihai Hesaplaşma ve Klimaks",
            "tension_rating": 10,
            "has_sequence_cliffhanger": False,
            "dramatic_motor": "Reassembly of will, execution of desperate all-or-nothing plan, decisive confrontation, Ultimate Climax.",
            "audience_psychological_state": "Maximum adrenaline, breathlessness, peak visceral catharsis through decisive conflict.",
            "narrative_objective": "Deliver the ultimate payoff; test transformed essence against antagonist in peak battle; resolve primary conflict.",
            "key_turning_point": "Main Climax showdown: the central dramatic question is answered definitively."
        },
        8: {
            "sequence_id": SequenceId.SEQ_8_H,
            "letter_code": "H",
            "act": ActId.ACT_III,
            "title_en": "Resolution & New Equilibrium",
            "title_tr": "Çözülüş ve Yeni Denge",
            "tension_rating": 3,
            "has_sequence_cliffhanger": False,
            "dramatic_motor": "Climax aftermath, release of tension (catharsis), philosophical/moral closure, and revelation of the new equilibrium.",
            "audience_psychological_state": "Cathartic relief, deep emotional resonance, contemplative closure and satisfaction.",
            "narrative_objective": "Tie up loose ends, contrast transformed world with Sequence 1 status quo, deliver enduring philosophical resonance.",
            "key_turning_point": "New Equilibrium established; final thematic message delivered."
        }
    }

    @classmethod
    def get_speech_rate(cls, language: Optional[str]) -> float:
        """Resolves words per second speech delivery rate for a given language code."""
        if not language:
            return cls.WORDS_PER_SEC["default"]
        lang_clean = str(language).lower().strip()
        return cls.WORDS_PER_SEC.get(lang_clean, cls.WORDS_PER_SEC["default"])

    def get_tension_rating(self, sequence_id: Union[int, SequenceId, str]) -> int:
        """
        Returns the canonical tension rating (1-10) for a sequence.
        Accepts sequence number (1-8), SequenceId enum, or string identifier.
        """
        if isinstance(sequence_id, int):
            if 1 <= sequence_id <= 8:
                return self.CANONICAL_TENSION_MAP[sequence_id]
            raise ValueError(f"Sequence number {sequence_id} out of bounds (1..8)")

        seq_str = str(sequence_id).lower().replace("sequenceid.", "").strip()
        id_map = {
            "seq_1_a": 4, "seq_1": 4, "1": 4, "a": 4,
            "seq_2_b": 6, "seq_2": 6, "2": 6, "b": 6,
            "seq_3_c": 5, "seq_3": 5, "3": 5, "c": 5,
            "seq_4_d": 7, "seq_4": 7, "4": 7, "d": 7,
            "seq_5_e": 7, "seq_5": 7, "5": 7, "e": 7,
            "seq_6_f": 9, "seq_6": 9, "6": 9, "f": 9,
            "seq_7_g": 10, "seq_7": 10, "7": 10, "g": 10,
            "seq_8_h": 3, "seq_8": 3, "8": 3, "h": 3,
        }
        if seq_str in id_map:
            return id_map[seq_str]
        raise KeyError(f"Invalid sequence identifier: {sequence_id}")

    def calculate_sequence_breakdown(
        self,
        total_duration_sec: float,
        language: str = "en",
        scenes_per_sequence: int = 4
    ) -> List[SequenceSpec]:
        """
        Calculates 8 sequence boundaries, word budgets, and tension ratings.
        
        Args:
            total_duration_sec: Target duration in seconds. Must be in [480.0, 900.0].
            language: Language code for speech rate calculation ('tr', 'en', etc.).
            scenes_per_sequence: Target number of visual scenes per sequence (default: 4).
            
        Returns:
            List of exactly 8 SequenceSpec objects across the 4 Acts.
            
        Raises:
            ValueError: If total_duration_sec is < 480.0 or > 900.0 or non-finite.
        """
        if math.isnan(total_duration_sec) or math.isinf(total_duration_sec):
            raise ValueError(f"total_duration_sec must be a finite number (got {total_duration_sec})")
        if total_duration_sec < self.MIN_LONG_DURATION_SEC:
            raise ValueError(
                f"Total duration {total_duration_sec}s is below minimum "
                f"{self.MIN_LONG_DURATION_SEC}s (8 minutes) for Sequence Approach"
            )
        if total_duration_sec > self.MAX_LONG_DURATION_SEC:
            raise ValueError(
                f"Total duration {total_duration_sec}s exceeds maximum "
                f"{self.MAX_LONG_DURATION_SEC}s (15 minutes) for Sequence Approach"
            )

        rate = self.get_speech_rate(language)
        sequences: List[SequenceSpec] = []
        prev_cum_words = 0

        for i in range(1, 9):
            blueprint = self.SEQUENCE_BLUEPRINTS[i]
            start_pct = round((i - 1) * 12.5, 2)
            end_pct = round(i * 12.5, 2)

            start_sec = round((i - 1) * total_duration_sec / 8.0, 2)
            if i == 8:
                end_sec = round(total_duration_sec, 2)
            else:
                end_sec = round(i * total_duration_sec / 8.0, 2)

            dur = round(end_sec - start_sec, 2)
            cum_words = int(round(end_sec * rate))
            target_words = max(1, cum_words - prev_cum_words)
            prev_cum_words = cum_words

            spec = SequenceSpec(
                sequence_number=i,
                sequence_id=blueprint["sequence_id"],
                letter_code=blueprint["letter_code"],
                act=blueprint["act"],
                title_en=blueprint["title_en"],
                title_tr=blueprint["title_tr"],
                start_pct=start_pct,
                end_pct=end_pct,
                start_sec=start_sec,
                end_sec=end_sec,
                duration_sec=dur,
                target_word_count=target_words,
                target_scenes_count=scenes_per_sequence,
                tension_rating=blueprint["tension_rating"],
                dramatic_motor=blueprint["dramatic_motor"],
                audience_psychological_state=blueprint["audience_psychological_state"],
                has_sequence_cliffhanger=blueprint["has_sequence_cliffhanger"],
                narrative_objective=blueprint["narrative_objective"],
                key_turning_point=blueprint["key_turning_point"]
            )
            sequences.append(spec)

        return sequences

    def build_sequence_prompt(
        self,
        topic: str,
        total_duration_sec: float = 720.0,
        language: str = "en",
        category: str = "aviation"
    ) -> str:
        """
        Constructs a structured LLM prompt enforcing the USC 8-Sequence model
        tailored for long-form essays (aviation, tactical military, history, science).
        """
        specs = self.calculate_sequence_breakdown(
            total_duration_sec=total_duration_sec,
            language=language
        )
        total_words = sum(s.target_word_count for s in specs)
        total_scenes = sum(s.target_scenes_count for s in specs)

        # Domain-specific narrative framing and persona
        domain_guidelines = self._get_domain_guidelines(category)

        # Build sequence-by-sequence blueprint text
        blueprint_lines = []
        for s in specs:
            cliff_text = " [CLIFFHANGER / TURNING POINT REQUIRED]" if s.has_sequence_cliffhanger else ""
            blueprint_lines.append(
                f"### Sequence {s.sequence_number} ({s.letter_code}) — {s.act.value}: {s.title_en} / {s.title_tr}\n"
                f"- Window: [{s.start_sec:.1f}s - {s.end_sec:.1f}s] ({s.duration_sec:.1f}s) | Target Words: ~{s.target_word_count} | Scenes: {s.target_scenes_count}\n"
                f"- Tension Level: {s.tension_rating}/10{cliff_text}\n"
                f"- Dramatic Motor: {s.dramatic_motor}\n"
                f"- Audience Psychological State: {s.audience_psychological_state}\n"
                f"- Objective: {s.narrative_objective}\n"
                f"- Key Milestone: {s.key_turning_point}\n"
            )

        sequence_blueprint_text = "\n".join(blueprint_lines)

        prompt = f"""You are an elite documentary screenwriter and dramatic narrative architect.
Write a masterclass, high-retention long-form essay script based on the topic: "{topic}".

CATEGORY: {category.upper()}
TOTAL DURATION: {total_duration_sec:.1f} seconds ({total_duration_sec/60:.1f} minutes)
TOTAL WORD BUDGET: ~{total_words} words (Speech delivery calibrated for '{language}')
TOTAL SCENES: {total_scenes} scenes across 8 autonomous sequences
LANGUAGE: {language}

{domain_guidelines}

USC 8-Sequence Narrative Architecture (Frank Daniel & Paul Gulino Model):
The script MUST adhere to the following 8 autonomous sequences across 4 Acts.
Each sequence operates as a self-contained 10-15% mini-film with its own internal tension arc.

{sequence_blueprint_text}

MANDATORY STRUCTURAL RULES:
1. Exact Sequence Division: The script MUST be structured into exactly 8 sequences (numbered 1 to 8).
2. Tension Curve Adherence: Follow the canonical retention curve:
   Seq 1 (4/10) -> Seq 2 (6/10) -> Seq 3 (5/10) -> Seq 4 (7/10) -> Seq 5 (7/10) -> Seq 6 (9/10) -> Seq 7 (10/10) -> Seq 8 (3/10).
   Notice the tension drop at Seq 3 (breathing room) and the peak climax at Seq 7 before catharsis in Seq 8.
3. Cliffhangers & Threshold Hooks:
   - Sequence 2 MUST end with the Act I Point of No Return lock-in.
   - Sequence 4 MUST end with the Midpoint Reversal axis inversion.
   - Sequence 6 MUST end with the Major Setback / All Is Lost crisis cliffhanger.
4. Physical Reality Visual Queries (Gate 5 Compliance):
   Every scene's "visual_query" MUST describe concrete physical reality:
   - Camera framing (e.g. 'macro close-up', 'wide cinematic tracking shot', 'low-angle telephoto')
   - Physical subject (e.g. 'pilot gripping throttle quadrant', 'F-16 leading edge flap flexing')
   - Physical environment (e.g. 'in dark stormy cloud layer', 'illuminated by green night-vision glow')
   NO abstract concepts (e.g. 'the feeling of pressure', 'concept of fear').
5. Language & Tone: All narration MUST be written in '{language}'.

OUTPUT FORMAT:
Respond with a valid JSON object matching the following structure:
{{
  "title": "Compelling Title",
  "hook_title": "Curiosity Hook Title",
  "category": "{category}",
  "total_duration_sec": {total_duration_sec:.1f},
  "language": "{language}",
  "sequences": [
    {{
      "sequence_number": 1,
      "sequence_id": "seq_1_a",
      "act": "Act I",
      "title": "{specs[0].title_en}",
      "tension_rating": 4,
      "summary": "Sequence narrative summary",
      "scenes": [
        {{
          "scene_number": 1,
          "narration": "Spoken script narration in {language}...",
          "visual_query": "Concrete physical camera framing, subject, and environment",
          "image_prompt": "Detailed Stable Diffusion / Imagen prompt in English",
          "tension_rating": 4,
          "emotion": "mysterious / analytical / dramatic"
        }}
      ]
    }}
  ]
}}
"""
        return prompt

    def build_long_form_prompt(
        self,
        topic: str,
        total_duration_sec: float = 720.0,
        category: str = "aviation",
        language: str = "en"
    ) -> str:
        """Alias for build_sequence_prompt providing parameter compatibility with PROJECT.md."""
        return self.build_sequence_prompt(
            topic=topic,
            total_duration_sec=total_duration_sec,
            language=language,
            category=category
        )

    def _get_domain_guidelines(self, category: str) -> str:
        """Returns specialized domain guidance and terminology for the specified category."""
        cat_clean = str(category).lower().strip()

        if cat_clean in ("aviation", "blackbox", "havacilik", "flight"):
            return """DOMAIN GUIDELINES — AVIATION & FLIGHT SAFETY:
- Tone: Cold, analytical, forensic NTSB/FAA investigative rigor combined with visceral human drama.
- Vocabulary: Use precise aerodynamic and avionics terminology: CRM (Crew Resource Management),
  angle of attack (AoA), stall buffet, pitot-static anomalies, TCAS resolution advisories, spatial disorientation,
  cross-check, rudder authority, thrust asymmetry.
- Progression: Start with nominal cruise, escalate through contradictory instrumentation, explore pilot cognitive overload,
  climax with the critical aerodynamic crisis or flight crew struggle, and conclude with the enduring aviation safety legacy."""

        elif cat_clean in ("tactical_military", "crayon_combat", "military", "military_tech"):
            return """DOMAIN GUIDELINES — TACTICAL MILITARY & DOCTRINAL ESSAYS:
- Tone: High-level operational strategist, doctrinal clarity, zero political propaganda, objective geometric breakdown.
- Vocabulary: Combined arms maneuver, Kill Web, anti-access/area denial (A2/AD), logistics sustainment lines,
  defensive in-depth belts, flanking vectors, electronic warfare spectrum denial, artillery counter-battery.
- Progression: Theater strategic overview -> line of departure commitment -> tactical probing -> midpoint ambush/breakthrough ->
  operational encirclement -> deepest combat crisis -> decisive counter-stroke -> strategic aftermath and doctrinal shift."""

        elif cat_clean in ("history", "history_documentary", "tarih"):
            return """DOMAIN GUIDELINES — HISTORICAL ESSAYS & ARCHIVAL DOCUMENTARY:
- Tone: Immersive archival historian, literary depth, vivid situational immersion, focus on fateful human decisions.
- Vocabulary: Archival correspondence, diplomatic telegrams, ideological schisms, socioeconomic friction,
  unintended structural consequences, historical contingency, pivotal crossroads.
- Progression: Baseline era order -> fateful catalyst -> ideological/political mobilization -> midpoint crisis/upheaval ->
  escalating confrontation -> total collapse of previous order -> decisive historical turning point -> enduring civilizational legacy."""

        elif cat_clean in ("science", "absurd_science", "what_if", "whatif", "engineering"):
            return """DOMAIN GUIDELINES — SCIENCE ESSAYS & PHYSICS THOUGHT EXPERIMENTS:
- Tone: Visionary scientific rigor, awe-inspiring clarity, escalating physical stakes, mathematical elegance.
- Vocabulary: Laws of thermodynamics, kinetic dissipation, gravitational gradients, relativistic effects,
  atmospheric friction, planetary scale vectors, mathematical exponential cascades.
- Progression: Known physical law baseline -> provocative hypothesis catalyst -> first-order physical reactions ->
  midpoint mathematical shock -> cascading planetary/cosmic consequences -> existential thermodynamic limit ->
  fundamental equilibrium resolution -> philosophical cosmic perspective."""

        else:
            return """DOMAIN GUIDELINES — GENERAL DOCUMENTARY ESSAY:
- Tone: Engaging, intellectual, deeply immersive storytelling with cinematic narrative pacing.
- Progression: Baseline setup -> inciting catalyst -> new arena exploration -> midpoint turning point ->
  deepening complications -> dark night crisis -> decisive resolution -> reflective philosophical conclusion."""

    def validate_sequence_script(
        self,
        script_data: dict,
        total_duration_sec: Optional[float] = None
    ) -> Tuple[bool, List[str]]:
        """
        Validates script output against the USC 8-Sequence model invariants.

        Verifies:
        1. Script data is a valid dictionary.
        2. Total duration (if provided) is within [480.0, 900.0] range.
        3. Exactly 8 sequences are present with sequential indices (1 to 8).
        4. Canonical tension progression is respected (Seq 7 is global max, Seq 6 >= 5, Seq 4 > 3, Seq 8 <= 5).
        5. Proper Act assignments across the sequences.
        6. Non-empty narrations and concrete visual queries.

        Returns:
            (is_valid: bool, errors: List[str])
        """
        errors: List[str] = []

        if not isinstance(script_data, dict):
            return False, ["script_data must be a valid dictionary"]

        # Validate duration if provided
        if total_duration_sec is not None:
            if math.isnan(total_duration_sec) or math.isinf(total_duration_sec):
                return False, [f"Invalid duration: {total_duration_sec}"]
            if total_duration_sec < self.MIN_LONG_DURATION_SEC or total_duration_sec > self.MAX_LONG_DURATION_SEC:
                errors.append(
                    f"total_duration_sec {total_duration_sec}s outside allowed range "
                    f"[{self.MIN_LONG_DURATION_SEC}, {self.MAX_LONG_DURATION_SEC}]"
                )

        # Retrieve sequences
        sequences = script_data.get("sequences")
        if not sequences or not isinstance(sequences, list):
            # Check if scenes exist and can be grouped
            scenes = script_data.get("scenes")
            if isinstance(scenes, list):
                seq_numbers = {s.get("sequence_number") for s in scenes if isinstance(s, dict)}
                if seq_numbers != set(range(1, 9)):
                    errors.append(
                        f"Scenes missing required sequence coverage: found sequences {sorted(list(seq_numbers))}, "
                        f"expected exactly 1..8"
                    )
            else:
                errors.append("Missing 'sequences' or 'scenes' list in script data")
            return len(errors) == 0, errors

        # Validate exactly 8 sequences
        if len(sequences) != 8:
            errors.append(f"Expected exactly 8 sequences, found {len(sequences)}")

        # Validate sequence numbering, acts, and tension ratings
        expected_acts = {
            1: ActId.ACT_I.value,
            2: ActId.ACT_I.value,
            3: ActId.ACT_II_A.value,
            4: ActId.ACT_II_A.value,
            5: ActId.ACT_II_B.value,
            6: ActId.ACT_II_B.value,
            7: ActId.ACT_III.value,
            8: ActId.ACT_III.value
        }

        tension_ratings: Dict[int, int] = {}

        for idx, seq in enumerate(sequences, start=1):
            if not isinstance(seq, dict):
                errors.append(f"Sequence at index {idx} is not a dictionary")
                continue

            seq_num = seq.get("sequence_number")
            if seq_num != idx:
                errors.append(f"Sequence at position {idx} has invalid sequence_number: {seq_num}")

            # Act verification
            act_val = seq.get("act")
            if act_val and act_val != expected_acts.get(idx):
                errors.append(f"Sequence {idx} has act '{act_val}', expected '{expected_acts.get(idx)}'")

            # Tension rating collection
            t_rating = seq.get("tension_rating")
            if t_rating is None:
                errors.append(f"Sequence {idx} is missing 'tension_rating'")
            elif not isinstance(t_rating, int) or t_rating < 1 or t_rating > 10:
                errors.append(f"Sequence {idx} tension_rating {t_rating} is outside 1..10 scale")
            else:
                tension_ratings[idx] = t_rating

            # Validate internal scenes if present
            seq_scenes = seq.get("scenes", [])
            if isinstance(seq_scenes, list):
                for s_idx, scene in enumerate(seq_scenes, start=1):
                    if isinstance(scene, dict):
                        narration = scene.get("narration", "")
                        if not narration or not str(narration).strip():
                            errors.append(f"Sequence {idx} Scene {s_idx} has empty narration")
                        v_query = scene.get("visual_query") or scene.get("image_prompt")
                        if not v_query or not str(v_query).strip():
                            errors.append(f"Sequence {idx} Scene {s_idx} missing visual query/image prompt")

        # Validate Tension Progression Invariants
        if len(tension_ratings) == 8:
            # 1. Climax (Seq 7) must be peak tension
            if tension_ratings[7] != max(tension_ratings.values()):
                errors.append(
                    f"Sequence 7 (Climax) tension ({tension_ratings[7]}) must be the maximum "
                    f"tension rating in the script (found max: {max(tension_ratings.values())})"
                )
            # 2. Major Setback (Seq 6) must be higher than or equal to Seq 5
            if tension_ratings[6] < tension_ratings[5]:
                errors.append(
                    f"Sequence 6 tension ({tension_ratings[6]}) should be >= Sequence 5 tension ({tension_ratings[5]})"
                )
            # 3. Midpoint (Seq 4) must be higher than Seq 3 breathing room
            if tension_ratings[4] <= tension_ratings[3]:
                errors.append(
                    f"Sequence 4 (Midpoint) tension ({tension_ratings[4]}) must exceed "
                    f"Sequence 3 (Breathing Room) tension ({tension_ratings[3]})"
                )
            # 4. Catharsis (Seq 8) must drop significantly below climax
            if tension_ratings[8] > 5 or tension_ratings[8] >= tension_ratings[7]:
                errors.append(
                    f"Sequence 8 (Catharsis) tension ({tension_ratings[8]}) must drop "
                    f"below Climax tension ({tension_ratings[7]}) and be <= 5"
                )

        is_valid = len(errors) == 0
        return is_valid, errors
