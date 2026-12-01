"""
Media router: File upload, video file streaming, and audio library.
"""
import shutil
from pathlib import Path
from fastapi import APIRouter, HTTPException, UploadFile, File, Form
from fastapi.responses import FileResponse
from audio_library import TRACKS

router = APIRouter(tags=["Media"])


@router.post("/api/upload")
def upload_file(
    file: UploadFile = File(...),
    category: str = Form("assets")  # bgm, watermark, intro, outro, etc.
):
    try:
        allowed_categories = {"bgm", "watermark", "intro", "outro", "assets"}
        if category not in allowed_categories:
            category = "assets"
            
        assets_dir = Path("config/assets") / category
        assets_dir.mkdir(parents=True, exist_ok=True)
        
        safe_filename = "".join(c for c in file.filename if c.isalnum() or c in "._-").strip()
        if not safe_filename:
            safe_filename = "uploaded_file"
            
        file_path = assets_dir / safe_filename
        with open(file_path, "wb") as buffer:
            shutil.copyfileobj(file.file, buffer)
            
        return {
            "success": True,
            "file_path": str(file_path),
            "filename": safe_filename,
        }
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.get("/api/video-file")
def stream_video_file(path: str):
    """Verilen video_path dosyasını doğrudan döner."""
    p = Path(path)
    if not p.exists() or not p.is_file():
        raise HTTPException(status_code=404, detail="Video dosyası bulunamadı.")
    return FileResponse(str(p), media_type="video/mp4")


@router.get("/api/audio-library")
def get_audio_library():
    """Ses kitaplığındaki tüm parçaları döndürür."""
    return {"success": True, "tracks": TRACKS}


@router.get("/api/audio-library/dynamic-search")
def search_dynamic_audio_library(
    q: str = "",
    category: str = "story",
    allow_cc_by: bool = True,
    min_duration_ms: int = 25000,
    limit: int = 10,
):
    """Openverse üzerinden ticari kullanıma uygun (CC0/PDM/CC-BY) dinamik müzik arar."""
    try:
        from src.dynamic_audio_provider import infer_mood_queries, search_openverse_audio
    except ImportError:
        from dynamic_audio_provider import infer_mood_queries, search_openverse_audio

    eff_q = (q or "").strip()
    if not eff_q:
        inferred = infer_mood_queries(topic="", title="", category=category, duration_sec=35.0)
        eff_q = inferred[0]["query"] if inferred else "cinematic instrumental music"

    items = search_openverse_audio(
        eff_q,
        allow_cc_by=allow_cc_by,
        min_duration_ms=min_duration_ms,
        max_results=max(1, min(25, int(limit))),
    )
    cleaned = [
        {
            "id": it.get("id"),
            "title": it.get("title"),
            "creator": it.get("creator"),
            "license": it.get("license"),
            "license_version": it.get("license_version"),
            "license_url": it.get("license_url"),
            "foreign_landing_url": it.get("foreign_landing_url"),
            "url": it.get("url"),
            "duration_ms": it.get("duration"),
            "source": it.get("source"),
            "requires_attribution": bool(it.get("requires_attribution")),
        }
        for it in items
    ]
    return {"success": True, "query": eff_q, "count": len(cleaned), "tracks": cleaned}


@router.get("/api/audio-library/history/{channel_id}")
def get_dynamic_audio_history(channel_id: str):
    """Kanal için son kullanılan müzik kimliklerini (tekrar önleme geçmişi) döndürür."""
    try:
        from src.dynamic_audio_provider import load_bgm_history
    except ImportError:
        from dynamic_audio_provider import load_bgm_history

    hist = load_bgm_history()
    return {"success": True, "channel_id": channel_id, "recent_track_ids": hist.get(channel_id, [])}
