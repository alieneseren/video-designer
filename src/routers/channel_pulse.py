"""
Channel Pulse ("Kanal Nabzı") router: channel health summary, cadence settings,
quick video triage (approve/quarantine), broken folder cleanup, and selective
approved batch upload.
"""

from __future__ import annotations

from pathlib import Path
from typing import List, Optional

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

try:
    from src.channel_manager import ChannelManager
    from src.settings_manager import SettingsManager
    from src.channel_pulse import (
        cleanup_broken_folders,
        get_channel_videos,
        get_pulse_summary,
        get_upload_job_status,
        set_video_triage,
        start_approved_upload_batch,
    )
except ImportError:
    from channel_manager import ChannelManager
    from settings_manager import SettingsManager
    from channel_pulse import (
        cleanup_broken_folders,
        get_channel_videos,
        get_pulse_summary,
        get_upload_job_status,
        set_video_triage,
        start_approved_upload_batch,
    )

router = APIRouter(tags=["Channel Pulse"])
BASE_DIR = Path(__file__).resolve().parent.parent.parent
settings_mgr = SettingsManager()


def _get_output_root() -> Path:
    cfg = settings_mgr.get("output_dir", "output")
    p = Path(cfg)
    if p.is_absolute() and p.exists():
        return p.resolve()
    if (BASE_DIR / cfg).exists():
        return (BASE_DIR / cfg).resolve()
    return (BASE_DIR / "output").resolve()


def _get_credentials_dir() -> Path:
    return (BASE_DIR / "credentials").resolve()


class PulseSettingsPayload(BaseModel):
    cadence: Optional[str] = None
    preferred_studio: Optional[str] = None
    pulse_notes: Optional[str] = None
    active: Optional[bool] = None


class TriagePayload(BaseModel):
    folder_name: str
    status: str


class CleanupBrokenPayload(BaseModel):
    channel_id: Optional[str] = None


class UploadApprovedPayload(BaseModel):
    folder_names: List[str]


def _handle_pulse_error(exc: Exception) -> None:
    if isinstance(exc, LookupError):
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    if isinstance(exc, PermissionError):
        raise HTTPException(status_code=403, detail=str(exc)) from exc
    if isinstance(exc, ValueError):
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    raise exc


@router.get("/api/channel-pulse/summary")
def pulse_summary():
    return get_pulse_summary(
        output_root=_get_output_root(),
        credentials_dir=_get_credentials_dir(),
    )


@router.put("/api/channel-pulse/channels/{channel_id}/settings")
def update_pulse_settings(channel_id: str, payload: PulseSettingsPayload):
    mgr = ChannelManager()
    try:
        updated = mgr.update_channel_pulse_settings(
            channel_id=channel_id,
            cadence=payload.cadence,
            preferred_studio=payload.preferred_studio,
            pulse_notes=payload.pulse_notes,
            active=payload.active,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    if not updated:
        raise HTTPException(status_code=404, detail=f"Kanal bulunamadı: {channel_id}")

    return {"success": True, "channel": updated}


@router.get("/api/channel-pulse/channels/{channel_id}/videos")
def list_channel_pulse_videos(channel_id: str):
    try:
        return get_channel_videos(
            channel_id=channel_id,
            output_root=_get_output_root(),
            credentials_dir=_get_credentials_dir(),
        )
    except (LookupError, PermissionError, ValueError) as exc:
        _handle_pulse_error(exc)


@router.post("/api/channel-pulse/channels/{channel_id}/triage")
def triage_channel_video(channel_id: str, payload: TriagePayload):
    try:
        return set_video_triage(
            channel_id=channel_id,
            folder_name=payload.folder_name,
            status=payload.status,
            output_root=_get_output_root(),
        )
    except (LookupError, PermissionError, ValueError) as exc:
        _handle_pulse_error(exc)


@router.post("/api/channel-pulse/cleanup-broken")
def cleanup_broken(payload: CleanupBrokenPayload | None = None):
    cid = payload.channel_id if payload else None
    try:
        return cleanup_broken_folders(
            output_root=_get_output_root(),
            channel_id=cid,
        )
    except (LookupError, PermissionError, ValueError) as exc:
        _handle_pulse_error(exc)


@router.post("/api/channel-pulse/channels/{channel_id}/upload-approved")
def upload_approved(channel_id: str, payload: UploadApprovedPayload):
    try:
        return start_approved_upload_batch(
            channel_id=channel_id,
            folder_names=payload.folder_names,
            output_root=_get_output_root(),
            credentials_dir=_get_credentials_dir(),
        )
    except (LookupError, PermissionError, ValueError) as exc:
        _handle_pulse_error(exc)


@router.get("/api/channel-pulse/upload-status/{job_id}")
def upload_status(job_id: str):
    try:
        return get_upload_job_status(job_id)
    except (LookupError, PermissionError, ValueError) as exc:
        _handle_pulse_error(exc)
