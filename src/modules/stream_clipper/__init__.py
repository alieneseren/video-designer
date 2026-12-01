"""
StreamPulse Clipper Suite for 6GTAmes
Autonomous Livestream Ingestion, Spike Detection, Retrospective Slicing & Dual Narrative Engine.
"""

from .spike_detector import (
    ChatMessage,
    SpikeEvent,
    ChatSpikeDetector,
    AudioSpikeDetector,
    HybridTrigger,
    cluster_spikes,
)
from .clip_extractor import ClipExtractor
from .narrative_engine import NarrativeEngine, NarrativeMode
from .pipeline_bridge import PipelineBridge
from .video_ingest import VideoIngestEngine, sec_to_hms

__all__ = [
    "ChatMessage",
    "SpikeEvent",
    "ChatSpikeDetector",
    "AudioSpikeDetector",
    "HybridTrigger",
    "ClipExtractor",
    "NarrativeEngine",
    "NarrativeMode",
    "PipelineBridge",
    "VideoIngestEngine",
    "cluster_spikes",
    "sec_to_hms",
]
