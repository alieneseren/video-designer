"""FastAPI application for the Oracle Cloud VPS GPU Job Broker."""

from __future__ import annotations

import hmac
import io
import json
import os
import zipfile
from pathlib import Path, PurePosixPath
from typing import Dict, Optional

from fastapi import Depends, FastAPI, File, Form, Header, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, Response

from .models import (
    BrokerHealthResponse,
    CommandJobPayload,
    JobCreateMeta,
    JobStatusResponse,
    WorkerClaimPayload,
    WorkerFailPayload,
    WorkerHeartbeatPayload,
    WorkerProgressPayload,
)
from .store import BrokerStore, InsufficientStorageError

MAX_BUNDLE_BYTES = 150 * 1024 * 1024
MAX_RESULT_BYTES = 500 * 1024 * 1024


def _build_safe_zip_from_files(files_map: Dict[str, str]) -> bytes:
    if not files_map:
        raise ValueError("Paket içinde dosya bulunamadı.")
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        for rel_raw, content in files_map.items():
            cleaned = str(rel_raw or "").strip().replace("\\", "/").lstrip("/")
            pure = PurePosixPath(cleaned)
            if not cleaned or pure.is_absolute() or ".." in pure.parts or any(p in ("", ".", "..") for p in pure.parts):
                raise ValueError(f"Güvensiz dosya yolu reddedildi: {rel_raw}")
            zf.writestr(cleaned, str(content or "").encode("utf-8"))
    return buf.getvalue()


def _build_zip_from_command(payload: CommandJobPayload) -> bytes:
    if payload.files:
        files_map = dict(payload.files)
    else:
        cmd_text = payload.command.strip()
        if not cmd_text:
            raise ValueError("files haritası veya command alanı doldurulmalıdır.")
        files_map = {
            "command_job.json": json.dumps(
                {
                    "command": cmd_text,
                    "meta": payload.meta.model_dump(),
                },
                ensure_ascii=False,
                indent=2,
            )
        }
    return _build_safe_zip_from_files(files_map)


def create_app(
    store: Optional[BrokerStore] = None,
    token: Optional[str] = None,
) -> FastAPI:
    """Create a configured GPU Job Broker FastAPI instance."""
    resolved_token = token if token is not None else os.environ.get("GPU_BROKER_TOKEN", "").strip()
    if store is None:
        broker_dir = Path(os.environ.get("GPU_BROKER_DIR", "/home/ubuntu/yt-remote-worker/gpu_broker_data"))
        min_free_mb = int(os.environ.get("GPU_BROKER_MIN_FREE_MB", "1500"))
        grace_sec = int(os.environ.get("GPU_BROKER_GRACE_SECONDS", "45"))
        store = BrokerStore(
            root_dir=broker_dir,
            min_free_disk_mb=min_free_mb,
            grace_seconds=grace_sec,
        )

    application = FastAPI(title="YT Studio GPU Broker", version="1.0.0")
    application.state.store = store

    application.add_middleware(
        CORSMiddleware,
        allow_origin_regex=(
            r"^(chrome-extension://.*|https://gemini\.google\.com|"
            r"https://colab\.research\.google\.com|"
            r"http://localhost(:\d+)?|http://127\.0\.0\.1(:\d+)?)$"
        ),
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    def require_auth(authorization: str = Header(default="")) -> None:
        active_token = resolved_token or os.environ.get("GPU_BROKER_TOKEN", "").strip()
        if not active_token:
            raise HTTPException(status_code=503, detail="Sunucu GPU_BROKER_TOKEN yapılandırılmamış.")
        scheme, _, provided = authorization.partition(" ")
        if scheme.lower() != "bearer" or not provided or not hmac.compare_digest(provided.strip(), active_token):
            raise HTTPException(status_code=401, detail="Geçersiz veya eksik Bearer token.")

    @application.get("/healthz")
    def healthz() -> Dict[str, bool]:
        return {"ok": True}

    @application.get("/api/gpu-broker/health", response_model=BrokerHealthResponse, dependencies=[Depends(require_auth)])
    def broker_health() -> Dict[str, object]:
        store.purge_expired()
        return {"ok": True, **store.get_queue_state()}

    @application.post("/api/gpu-broker/jobs", dependencies=[Depends(require_auth)])
    async def submit_job(
        file: UploadFile = File(...),
        meta: str = Form(...),
    ) -> Dict[str, object]:
        try:
            meta_obj = JobCreateMeta.model_validate_json(meta)
        except Exception as exc:
            raise HTTPException(status_code=400, detail=f"Geçersiz meta JSON: {exc}") from exc

        raw = await file.read()
        if len(raw) > MAX_BUNDLE_BYTES:
            raise HTTPException(status_code=413, detail="İş paketi 150 MB sınırını aşıyor.")
        try:
            created = store.create_job(meta_obj.model_dump(), raw)
        except InsufficientStorageError as exc:
            raise HTTPException(status_code=507, detail=str(exc)) from exc
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        return {"success": True, **created}

    @application.post("/api/gpu-broker/jobs/from-command", dependencies=[Depends(require_auth)])
    def submit_command_job(payload: CommandJobPayload) -> Dict[str, object]:
        try:
            zip_bytes = _build_zip_from_command(payload)
            created = store.create_job(payload.meta.model_dump(), zip_bytes)
        except InsufficientStorageError as exc:
            raise HTTPException(status_code=507, detail=str(exc)) from exc
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        return {"success": True, **created}

    @application.get("/api/gpu-broker/jobs", dependencies=[Depends(require_auth)])
    def list_jobs(status: Optional[str] = None, limit: int = 50) -> Dict[str, object]:
        jobs = store.list_jobs(status=status, limit=limit)
        return {"jobs": jobs, "queue_state": store.get_queue_state()}

    @application.get("/api/gpu-broker/jobs/{job_id}", response_model=JobStatusResponse, dependencies=[Depends(require_auth)])
    def get_job(job_id: str) -> Dict[str, object]:
        store.recover_stale_jobs()
        job = store.get_job(job_id)
        if not job:
            raise HTTPException(status_code=404, detail="İş bulunamadı.")
        return job

    @application.get("/api/gpu-broker/jobs/{job_id}/result", dependencies=[Depends(require_auth)])
    def download_result(job_id: str) -> FileResponse:
        try:
            path = store.get_result_path(job_id)
        except KeyError as exc:
            raise HTTPException(status_code=404, detail="İş bulunamadı.") from exc
        except FileNotFoundError as exc:
            raise HTTPException(status_code=409, detail=str(exc)) from exc
        return FileResponse(path=str(path), media_type="video/mp4", filename=f"{job_id}.mp4")

    @application.post("/api/gpu-broker/jobs/{job_id}/ack-synced", dependencies=[Depends(require_auth)])
    def ack_synced(job_id: str) -> Dict[str, object]:
        try:
            job = store.ack_synced(job_id)
        except KeyError as exc:
            raise HTTPException(status_code=404, detail="İş bulunamadı.") from exc
        return {"success": True, **job}

    @application.post("/api/gpu-broker/jobs/{job_id}/cancel", dependencies=[Depends(require_auth)])
    def cancel_job(job_id: str) -> Dict[str, object]:
        try:
            job = store.cancel_job(job_id)
        except KeyError as exc:
            raise HTTPException(status_code=404, detail="İş bulunamadı.") from exc
        return {"success": True, **job}

    @application.get("/api/gpu-broker/voices", dependencies=[Depends(require_auth)])
    def list_voices() -> Dict[str, object]:
        return {"voices": store.list_voice_refs()}

    @application.put("/api/gpu-broker/voices/{clone_id}", dependencies=[Depends(require_auth)])
    async def upload_voice_ref(
        clone_id: str,
        file: UploadFile = File(...),
        name: str = Form(""),
    ) -> Dict[str, object]:
        wav_bytes = await file.read()
        try:
            saved = store.save_voice_ref(clone_id, wav_bytes, name=name)
        except InsufficientStorageError as exc:
            raise HTTPException(status_code=507, detail=str(exc)) from exc
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        return {"success": True, **saved}

    @application.get("/api/gpu-broker/worker/voices/{clone_id}", dependencies=[Depends(require_auth)])
    def download_voice_ref(clone_id: str) -> FileResponse:
        try:
            path = store.get_voice_ref_path(clone_id)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        except FileNotFoundError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        return FileResponse(path=str(path), media_type="audio/wav", filename=f"{clone_id}.wav")

    @application.post("/api/gpu-broker/worker/heartbeat", dependencies=[Depends(require_auth)])
    def worker_heartbeat(payload: WorkerHeartbeatPayload) -> Dict[str, object]:
        store.record_heartbeat(
            worker_id=payload.worker_id,
            gpu_name=payload.gpu_name,
            vram_gb=payload.vram_gb,
            capabilities=payload.capabilities,
            active_job_id=payload.active_job_id,
            status=payload.status,
        )
        return {"ok": True, "queue_state": store.get_queue_state()}

    @application.post("/api/gpu-broker/worker/claim", dependencies=[Depends(require_auth)])
    def worker_claim(payload: WorkerClaimPayload) -> Response:
        store.record_heartbeat(
            worker_id=payload.worker_id,
            capabilities=payload.capabilities,
            status="idle",
        )
        job = store.claim_next_job(payload.worker_id, payload.capabilities)
        if not job:
            return Response(status_code=204)
        return Response(
            content=json.dumps({"job": job}, ensure_ascii=False),
            media_type="application/json",
            status_code=200,
        )

    @application.get("/api/gpu-broker/worker/queue-state", dependencies=[Depends(require_auth)])
    def worker_queue_state() -> Dict[str, object]:
        return store.get_queue_state()

    @application.get("/api/gpu-broker/worker/jobs/{job_id}/bundle", dependencies=[Depends(require_auth)])
    def worker_download_bundle(job_id: str) -> FileResponse:
        try:
            path = store.get_bundle_path(job_id)
        except KeyError as exc:
            raise HTTPException(status_code=404, detail="İş bulunamadı.") from exc
        except FileNotFoundError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        return FileResponse(path=str(path), media_type="application/zip", filename=f"{job_id}_bundle.zip")

    @application.post("/api/gpu-broker/worker/jobs/{job_id}/progress", dependencies=[Depends(require_auth)])
    def worker_progress(job_id: str, payload: WorkerProgressPayload) -> Dict[str, object]:
        try:
            job = store.update_progress(
                job_id=job_id,
                worker_id=payload.worker_id,
                progress=payload.progress,
                message=payload.message,
                log_tail=payload.log_tail,
            )
        except KeyError as exc:
            raise HTTPException(status_code=404, detail="İş bulunamadı.") from exc
        except ValueError as exc:
            raise HTTPException(status_code=409, detail=str(exc)) from exc
        return {"ok": True, "status": job["status"], "progress": job["progress"]}

    @application.post("/api/gpu-broker/worker/jobs/{job_id}/upload-result", dependencies=[Depends(require_auth)])
    async def worker_upload_result(
        job_id: str,
        worker_id: str = Form(...),
        report: str = Form("{}"),
        file: UploadFile = File(...),
    ) -> Dict[str, object]:
        raw_mp4 = await file.read()
        if len(raw_mp4) > MAX_RESULT_BYTES:
            raise HTTPException(status_code=413, detail="Çıktı video 500 MB sınırını aşıyor.")
        try:
            parsed_report = json.loads(report) if report.strip() else {}
            if not isinstance(parsed_report, dict):
                parsed_report = {}
        except Exception:
            parsed_report = {}
        try:
            job = store.complete_job(job_id, worker_id=worker_id, mp4_bytes=raw_mp4, report_dict=parsed_report)
        except KeyError as exc:
            raise HTTPException(status_code=404, detail="İş bulunamadı.") from exc
        except InsufficientStorageError as exc:
            raise HTTPException(status_code=507, detail=str(exc)) from exc
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        return {"ok": True, "job": job, "queue_state": store.get_queue_state()}

    @application.post("/api/gpu-broker/worker/jobs/{job_id}/fail", dependencies=[Depends(require_auth)])
    def worker_fail(job_id: str, payload: WorkerFailPayload) -> Dict[str, object]:
        try:
            job = store.fail_job(
                job_id=job_id,
                worker_id=payload.worker_id,
                error=payload.error,
                retryable=payload.retryable,
            )
        except KeyError as exc:
            raise HTTPException(status_code=404, detail="İş bulunamadı.") from exc
        return {"ok": True, "job": job, "queue_state": store.get_queue_state()}

    return application


app = create_app() if os.environ.get("GPU_BROKER_AUTO_INIT", "0") == "1" else None
