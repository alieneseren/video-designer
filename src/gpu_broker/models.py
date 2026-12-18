"""Pydantic v2 schemas for the Oracle GPU Job Broker."""

from __future__ import annotations

from typing import Any, Dict, List, Literal, Optional

from pydantic import BaseModel, Field

JobType = Literal["blender_3d", "blender_remotion", "remotion_cpu", "script_command"]
TtsMode = Literal["pre_synthesized", "colab_voxcpm2", "silent"]
BlenderEngine = Literal["auto", "CYCLES_OPTIX", "CYCLES_CUDA", "EEVEE"]
JobSource = Literal["mac_dashboard", "gemini_extension", "api"]


class JobCreateMeta(BaseModel):
    """Metadata attached to a submitted GPU or CPU render job."""

    job_type: JobType = "blender_3d"
    channel_id: str = Field(..., min_length=1, max_length=120)
    title: str = Field(default="Untitled Render", min_length=1, max_length=200)
    description: str = ""
    tags: List[str] = Field(default_factory=list)
    language: str = "tr"
    voice_map: Dict[str, str] = Field(default_factory=dict)
    tts_mode: TtsMode = "pre_synthesized"
    blender_engine: BlenderEngine = "auto"
    samples: int = Field(default=64, ge=8, le=2048)
    priority: int = Field(default=5, ge=1, le=10)
    source: JobSource = "api"


class CommandJobPayload(BaseModel):
    """Direct JSON code bundle or command payload from Gemini extension / API."""

    files: Optional[Dict[str, str]] = None
    command: str = ""
    meta: JobCreateMeta


class WorkerHeartbeatPayload(BaseModel):
    """Periodic worker health signal with GPU capability metadata."""

    worker_id: str = Field(..., min_length=1, max_length=128)
    gpu_name: str = ""
    vram_gb: float = Field(default=0.0, ge=0.0)
    capabilities: List[str] = Field(default_factory=lambda: ["blender_3d", "blender_remotion"])
    active_job_id: Optional[str] = None
    status: str = "idle"


class WorkerClaimPayload(BaseModel):
    """Request body when a GPU worker asks for the next queued job."""

    worker_id: str = Field(..., min_length=1, max_length=128)
    capabilities: List[str] = Field(default_factory=lambda: ["blender_3d", "blender_remotion"])


class WorkerProgressPayload(BaseModel):
    """Progress update sent while rendering on the Colab Pro GPU worker."""

    worker_id: str = Field(..., min_length=1, max_length=128)
    progress: int = Field(default=0, ge=0, le=100)
    message: str = ""
    log_tail: str = ""


class WorkerFailPayload(BaseModel):
    """Failure report sent when a render fails on the worker."""

    worker_id: str = Field(..., min_length=1, max_length=128)
    error: str = Field(..., min_length=1, max_length=4000)
    retryable: bool = True


class JobStatusResponse(BaseModel):
    """Normalized job representation returned by API endpoints."""

    job_id: str
    job_type: str
    status: str
    progress: int
    message: str
    channel_id: str
    title: str
    source: str
    tts_mode: str
    blender_engine: str
    worker_id: Optional[str] = None
    attempts: int = 0
    max_attempts: int = 2
    last_error: str = ""
    log_tail: str = ""
    created_at: float
    started_at: Optional[float] = None
    completed_at: Optional[float] = None
    updated_at: float
    meta: Dict[str, Any] = Field(default_factory=dict)
    report: Optional[Dict[str, Any]] = None
    has_result: bool = False


class BrokerHealthResponse(BaseModel):
    """Health & queue telemetry returned for dashboards and Chrome extension."""

    ok: bool = True
    free_disk_mb: int
    min_free_disk_mb: int
    queued_count: int
    running_count: int
    completed_unsynced_count: int
    failed_count: int
    worker_online: bool
    online_workers: List[Dict[str, Any]] = Field(default_factory=list)
    grace_seconds: int
    has_pending_work: bool
