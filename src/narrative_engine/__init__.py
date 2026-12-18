"""
narrative_engine
================
Authoritative Hollywood Narrative Architecture for Automated YouTube Video Generation.
Synthesizes Blake Snyder's Save the Cat! 15-Beat Micro-Structure for Shorts (15-60s),
Frank Daniel & Paul Gulino's USC 8-Sequence Tension Method for Long Videos (8-15m),
and Michael Hauge & John Truby's 6-Stage Identity -> Essence Character Transformation Engine.
"""

from .save_the_cat_adapter import (
    SaveTheCatAdapter,
    SaveTheCatBeatType,
    ShortMicroPhase,
    BeatTimingSpec,
    MicroPhaseCluster,
)
from .sequence_approach_adapter import (
    SequenceApproachAdapter,
    SequenceId,
    ActId,
    SequenceSpec,
)
from .character_arc_truby import (
    CharacterArcTruby,
    HaugeStage,
    TrubyStep,
    StageBoundarySpec,
    CharacterProfile,
    DialogueDirective,
)
from .tension_and_retention import (
    DramaticMotorType,
    EmotionalCurveState,
    CameraFraming,
    PlantType,
    LeitmotifTheme,
    ExpectationGapSpec,
    DramaticIronySpec,
    PlantPayoffItem,
    NeurocognitionDirective,
    LeitmotifCue,
    infer_dramatic_motor,
    derive_neurocognition_for_shot,
    plan_leitmotif_cues,
)
from .shot_production_schema import (
    PipelineRoute,
    SequenceMetadataSpec,
    NarrativeBeatSpec,
    VisualGenerationSpec,
    AuditoryDesignSpec,
    ShotProductionSchema,
    DramaBlueprint,
)
from .diagnostic_validator import (
    DiagnosticIssue,
    DiagnosticReport,
    NarrativeDiagnosticValidator,
)
from .narrative_blueprint import (
    compute_scaled_sequences,
    build_narrative_blueprint,
    build_narrative_prompt_block,
)

__all__ = [
    # Blake Snyder Save the Cat (Shorts 15-60s)
    "SaveTheCatAdapter",
    "SaveTheCatBeatType",
    "ShortMicroPhase",
    "BeatTimingSpec",
    "MicroPhaseCluster",
    # USC 8-Sequence Approach (Long Videos 8-15m & scaled 120s+)
    "SequenceApproachAdapter",
    "SequenceId",
    "ActId",
    "SequenceSpec",
    # Michael Hauge & John Truby Character Arc
    "CharacterArcTruby",
    "HaugeStage",
    "TrubyStep",
    "StageBoundarySpec",
    "CharacterProfile",
    "DialogueDirective",
    # Tension, McKee Expectation Gap, Hitchcock Irony & Neurocognition (Guide Sections 2-3)
    "DramaticMotorType",
    "EmotionalCurveState",
    "CameraFraming",
    "PlantType",
    "LeitmotifTheme",
    "ExpectationGapSpec",
    "DramaticIronySpec",
    "PlantPayoffItem",
    "NeurocognitionDirective",
    "LeitmotifCue",
    "infer_dramatic_motor",
    "derive_neurocognition_for_shot",
    "plan_leitmotif_cues",
    # Unified Shot Production Schema (Guide Section 5)
    "PipelineRoute",
    "SequenceMetadataSpec",
    "NarrativeBeatSpec",
    "VisualGenerationSpec",
    "AuditoryDesignSpec",
    "ShotProductionSchema",
    "DramaBlueprint",
    # Diagnostic Validator (Guide Section 7 & Asset Lock)
    "DiagnosticIssue",
    "DiagnosticReport",
    "NarrativeDiagnosticValidator",
    # Unified Narrative Blueprint Orchestrator
    "compute_scaled_sequences",
    "build_narrative_blueprint",
    "build_narrative_prompt_block",
]
