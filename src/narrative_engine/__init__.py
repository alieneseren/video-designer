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

__all__ = [
    # Blake Snyder Save the Cat (Shorts 15-60s)
    "SaveTheCatAdapter",
    "SaveTheCatBeatType",
    "ShortMicroPhase",
    "BeatTimingSpec",
    "MicroPhaseCluster",
    # USC 8-Sequence Approach (Long Videos 8-15m)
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
]
