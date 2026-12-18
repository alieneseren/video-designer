"""
shot_production_schema.py
=========================
Pydantic v2 implementation of Guide Section 5's `AIDramaEngine_ShotProductionSchema`
adapted for our 3D (Three.js Bendy / Stylized Game 3D) and Remotion production engines.
"""

from __future__ import annotations

from enum import Enum
from typing import Any, Dict, List, Optional
from pydantic import BaseModel, Field

from .tension_and_retention import (
    DramaticIronySpec,
    DramaticMotorType,
    LeitmotifCue,
    NeurocognitionDirective,
    PlantPayoffItem,
)


class PipelineRoute(str, Enum):
    """Active visual rendering engine routes supported by yt-oto-video."""
    THREEJS_3D_BENDY = "ThreeJS_3D_Bendy"
    THREEJS_3D_STYLIZED = "ThreeJS_3D_Stylized"
    REMOTION_MOTION = "Remotion_Motion"
    HYBRID_2_5D = "Hybrid_2_5D_Illustration"


class SequenceMetadataSpec(BaseModel):
    """Per-shot USC 8-Sequence positional & tension metadata."""
    sequence_number: int = Field(..., ge=1, le=8)
    dramatic_question: str = Field(..., min_length=1)
    dangling_cause: str = Field(default="")
    target_duration_seconds: float = Field(..., gt=0.0)
    tension_rating: int = Field(default=5, ge=1, le=10)
    has_relief_beat: bool = Field(default=False)


class NarrativeBeatSpec(BaseModel):
    """Blake Snyder beat + Hauge internal state + McKee Gap + Hitchcock Irony."""
    beat_type: str = Field(..., min_length=1)
    character_internal_state: str = Field(..., min_length=1)
    expectation_gap: str = Field(default="")
    dramatic_irony: Optional[DramaticIronySpec] = Field(default=None)
    plant_payoff_ref: Optional[str] = Field(default=None)


class VisualGenerationSpec(BaseModel):
    """Deterministic 3D/Remotion asset anchor & camera preset spec (Station 2 lockable)."""
    pipeline_route: PipelineRoute = Field(default=PipelineRoute.THREEJS_3D_BENDY)
    character_anchor_id: str = Field(..., min_length=1)
    set_id: str = Field(..., min_length=1)
    camera_preset: str = Field(default="medium_two_shot")
    prompt_positive: str = Field(default="")
    prompt_negative: str = Field(default="")


class AuditoryDesignSpec(BaseModel):
    """Per-shot dialogue, leitmotif reference & SFX cue descriptors."""
    dialogue_line: str = Field(default="")
    speaker_role: str = Field(default="narrator")
    leitmotif_ref: Optional[str] = Field(default=None)
    sound_fx: List[str] = Field(default_factory=list)


class ShotProductionSchema(BaseModel):
    """Unified shot-level schema modeled after AIDramaEngine_ShotProductionSchema."""
    shot_id: str = Field(..., min_length=1)
    sequence_metadata: SequenceMetadataSpec
    narrative_beat: NarrativeBeatSpec
    retention_and_neurocognition: NeurocognitionDirective
    visual_generation_parameters: VisualGenerationSpec
    auditory_design: AuditoryDesignSpec

    def to_storyboard_meta(self) -> Dict[str, Any]:
        """Serializes the schema into a clean JSON dict embeddable inside `storyboard.json` shots."""
        return self.model_dump(mode="json")


class DramaBlueprint(BaseModel):
    """Top-level episode narrative & diagnostic blueprint."""
    episode_id: str = Field(..., min_length=1)
    mode: str = Field(..., description="'shorts_6phase' or 'long_8sequence'")
    duration_sec: float = Field(..., gt=0.0)
    language: str = Field(default="tr")
    dramatic_motor: DramaticMotorType = Field(default=DramaticMotorType.GOLDEN_FLEECE)
    sequences: List[Dict[str, Any]] = Field(default_factory=list)
    plants_payoffs: List[PlantPayoffItem] = Field(default_factory=list)
    leitmotif_cues: List[LeitmotifCue] = Field(default_factory=list)
    shots: List[ShotProductionSchema] = Field(default_factory=list)
