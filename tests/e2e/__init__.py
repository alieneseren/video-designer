"""
E2E Test Suite for Hollywood Narrative Engine, Download Resilience,
Gemini Extension Preflight Guard, and Video Pipeline.

Provides 4-tier opaque-box test infrastructure and shared test doubles.
"""

from tests.e2e.harness import (
    E2ETestCase,
    BeatTimingSpec,
    MicroPhaseCluster,
    SequenceSpec,
    HaugeStage,
    TrubyStep,
    CharacterProfile,
    DialogueDirective,
    PreflightValidationError,
    PreflightTestEnvironment,
    MockPixabayClient,
    MockPexelsClient,
    MockWikimediaClient,
    MockNASAClient,
    MockDVIDSClient,
    MockYtDlp,
    MockNetworkController,
    DynamicImporter,
)

__all__ = [
    "E2ETestCase",
    "BeatTimingSpec",
    "MicroPhaseCluster",
    "SequenceSpec",
    "HaugeStage",
    "TrubyStep",
    "CharacterProfile",
    "DialogueDirective",
    "PreflightValidationError",
    "PreflightTestEnvironment",
    "MockPixabayClient",
    "MockPexelsClient",
    "MockWikimediaClient",
    "MockNASAClient",
    "MockDVIDSClient",
    "MockYtDlp",
    "MockNetworkController",
    "DynamicImporter",
]
