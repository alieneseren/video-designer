"""
routers/simulation_film.py
==========================
Yerel LLM (LM Studio Gemma-4-12B & Ollama) tabanlı Dijital İkiz Simülasyon
ve "Klon Aklın Uyanışı" 3D Dizi Stüdyosu REST API uçları.
"""

from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import uuid
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, BackgroundTasks, HTTPException
from pydantic import BaseModel, Field

try:
    from src.channel_manager import ChannelManager
    from src.series_cast_store import get_clean_voice_catalog
    from src.simulation_film import (
        ANOMALY_PRESETS,
        SERIES_DEFAULT_CAST,
        advance_day,
        advance_series_episode,
        build_simulation_remotion_project,
        create_series_from_template,
        create_simulation,
        delete_simulation,
        get_simulation,
        list_lmstudio_models,
        list_ollama_models,
        list_series_templates,
        list_simulations,
    )
    from src.stickman_engine.remotion_folder_studio import render_project
except ImportError:
    from channel_manager import ChannelManager
    from series_cast_store import get_clean_voice_catalog
    from simulation_film import (
        ANOMALY_PRESETS,
        SERIES_DEFAULT_CAST,
        advance_day,
        advance_series_episode,
        build_simulation_remotion_project,
        create_series_from_template,
        create_simulation,
        delete_simulation,
        get_simulation,
        list_lmstudio_models,
        list_ollama_models,
        list_series_templates,
        list_simulations,
    )
    from stickman_engine.remotion_folder_studio import render_project

router = APIRouter(prefix="/api/sim-film", tags=["simulation-film"])

_sim_executions: Dict[str, Dict[str, Any]] = {}


class SimulationCreatePayload(BaseModel):
    name: str = Field(min_length=1, max_length=100)
    persona_name: str = Field(min_length=1, max_length=60)
    persona_bio: str = Field(min_length=5, max_length=1500)
    town_name: str = Field(default="Antalya", max_length=80)
    language: str = "tr"
    llm_provider: str = "lmstudio"
    model_name: str = "google/gemma-4-12b"
    voice_clone_id: str = "vc_1796243800"
    channel_id: str = ""


class SeriesTemplateCreatePayload(BaseModel):
    template_id: str = "klon_aklin_uyanisi_tr"
    channel_id: str = ""
    llm_provider: str = "lmstudio"
    model_name: str = "google/gemma-4-12b"


class SimulationAdvancePayload(BaseModel):
    anomaly_id: str = "normal_day"
    custom_anomaly: str = ""
    turns_count: int = Field(default=3, ge=2, le=6)


class SeriesEpisodeAdvancePayload(BaseModel):
    episode_number: Optional[int] = None


class SimulationRenderPayload(BaseModel):
    channel_id: str
    day_numbers: List[int] = Field(default_factory=list)
    subject_voice_id: str = SERIES_DEFAULT_CAST["ali"]
    narrator_voice_id: str = SERIES_DEFAULT_CAST["narrator"]
    elena_voice_id: str = SERIES_DEFAULT_CAST["elena"]
    kaptan_voice_id: str = SERIES_DEFAULT_CAST["kaptan"]
    aspect_ratio: str = "16:9"
    render_target: str = "local"
    render_mode: str = "3d"
    include_intro: bool = True
    use_connectome_bgm: bool = True
    auto_shorts_count: int = Field(default=4, ge=0, le=8)
    max_scenes: int = Field(default=36, ge=4, le=60)
    title: str = ""
    description: str = ""
    tags: List[str] = Field(default_factory=list, max_length=30)


def _auto_slice_episode_to_shorts(
    video_path: Path,
    yuklenecek_root: Path,
    channel_id: str,
    channel_info: Dict[str, Any],
    base_title: str,
    language: str,
    count: int = 4,
    progress_cb=None,
) -> List[Dict[str, Any]]:
    """
    Üretilen 16:9 bölümden `semantic_shorts_slicer.py` ile tam cümle & hikâye
    bütünlüğünü bozmayan N adet 9:16 dikey Shorts üretip `yuklenecek/` altına yazar.
    """
    if count <= 0 or not video_path.is_file():
        return []

    try:
        from src.modules.semantic_shorts_slicer import (
            build_sentence_units,
            detect_scene_cuts,
            detect_silences,
            extract_word_transcript,
            select_semantic_shorts,
        )
    except ImportError:
        from modules.semantic_shorts_slicer import (
            build_sentence_units,
            detect_scene_cuts,
            detect_silences,
            extract_word_transcript,
            select_semantic_shorts,
        )

    ff = shutil.which("ffmpeg") or "ffmpeg"
    fp = shutil.which("ffprobe") or "ffprobe"
    if progress_cb:
        progress_cb(94, f"Bölümden {count} adet anlamlı Shorts (9:16) analiz ediliyor...")

    probe_res = subprocess.run(
        [fp, "-v", "error", "-show_entries", "format=duration", "-of", "default=noprint_wrappers=1:nokey=1", str(video_path)],
        capture_output=True,
        text=True,
        timeout=30,
        check=False,
    )
    try:
        total_dur = max(15.0, float((probe_res.stdout or "240").strip()))
    except Exception:
        total_dur = 240.0

    words, det_lang = extract_word_transcript(video_path, lang_hint=language or "tr", ffmpeg_bin=ff)
    silences = detect_silences(video_path, ffmpeg_bin=ff)
    cuts = detect_scene_cuts(video_path, ffmpeg_bin=ff)
    sentences = build_sentence_units(words, silences=silences)

    selected = select_semantic_shorts(
        sentences=sentences,
        total_dur=total_dur,
        count=count,
        lang=language or det_lang or "tr",
        video_title=base_title,
        min_dur=24.0,
        max_dur=56.0,
        silences=silences,
        scene_cuts=cuts,
    )

    slug_base = re.sub(r"[^a-z0-9]+", "-", base_title.lower()).strip("-")[:42] or "bolum"
    results: List[Dict[str, Any]] = []

    for clip in selected:
        idx = int(clip["index"])
        s0 = float(clip["start"])
        e0 = float(clip["end"])
        dur = max(8.0, e0 - s0)
        short_dir = yuklenecek_root / f"{slug_base}_short_{idx}"
        short_dir.mkdir(parents=True, exist_ok=True)
        out_mp4 = short_dir / "final.mp4"

        vf = (
            "[0:v]split=2[bg][fg];"
            "[bg]scale=1080:1920:force_original_aspect_ratio=increase,crop=1080:1920,boxblur=24:6,eq=brightness=-0.12[bgb];"
            "[fg]scale=1080:-2[fgs];"
            "[bgb][fgs]overlay=(W-w)/2:(H-h)/2,setsar=1,format=yuv420p[v]"
        )
        cmd = [
            ff, "-y",
            "-ss", f"{s0:.2f}",
            "-t", f"{dur:.2f}",
            "-i", str(video_path),
            "-filter_complex", vf,
            "-map", "[v]", "-map", "0:a?",
            "-c:v", "libx264", "-preset", "fast", "-crf", "20",
            "-c:a", "aac", "-b:a", "192k",
            str(out_mp4),
        ]
        res = subprocess.run(cmd, capture_output=True, text=True, timeout=300, check=False)
        if res.returncode != 0 or not out_mp4.is_file():
            continue

        subprocess.run(
            [ff, "-y", "-ss", "1.0", "-i", str(out_mp4), "-frames:v", "1", "-q:v", "2", str(short_dir / "thumbnail.jpg")],
            capture_output=True,
            timeout=20,
            check=False,
        )

        hook_title = str(clip.get("hook_title") or f"{base_title} · Kısa Kesit #{idx}")[:95]
        if "#shorts" not in hook_title.lower():
            hook_title = f"{hook_title[:86]} #Shorts"
        meta = {
            "title": hook_title,
            "description": f"{clip.get('summary') or clip.get('snippet') or base_title}\n\n#Shorts #KlonAklinUyanisi",
            "tags": ["Shorts", "Klon Aklın Uyanışı", "3D Animasyon", "Bilimkurgu", channel_info.get("name", "")],
            "language": language or "tr",
            "shorts_mode": True,
            "channel_id": channel_id,
            "video_path": str(out_mp4),
            "source_start_sec": s0,
            "source_end_sec": e0,
            "created_at": datetime.now().isoformat(),
        }
        (short_dir / "metadata.json").write_text(json.dumps(meta, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        (short_dir / "video_info.json").write_text(
            json.dumps({**meta, "uploaded_youtube": False, "uploaded_instagram": False, "uploaded_tiktok": False}, ensure_ascii=False, indent=2) + "\n",
            encoding="utf-8",
        )
        results.append({"index": idx, "title": hook_title, "video_path": str(out_mp4), "duration": round(dur, 2)})

    return results


@router.get("/status")
def get_sim_film_status():
    """Yerel LM Studio & Ollama durumunu, dizi şablonlarını ve temiz ses kataloğunu döner."""
    return {
        "success": True,
        "lmstudio": list_lmstudio_models(),
        "ollama": list_ollama_models(),
        "anomalies": ANOMALY_PRESETS,
        "series_templates": list_series_templates(),
        "default_cast": SERIES_DEFAULT_CAST,
        "voices": get_clean_voice_catalog(),
    }


@router.get("/simulations")
def api_list_simulations():
    return {"success": True, "simulations": list_simulations()}


@router.post("/simulations")
def api_create_simulation(payload: SimulationCreatePayload):
    sim = create_simulation(
        name=payload.name,
        persona_name=payload.persona_name,
        persona_bio=payload.persona_bio,
        town_name=payload.town_name,
        language=payload.language,
        llm_provider=payload.llm_provider,
        model_name=payload.model_name,
        voice_clone_id=payload.voice_clone_id,
        channel_id=payload.channel_id,
    )
    return {"success": True, "simulation": sim}


@router.post("/simulations/from-series-template")
def api_create_series_simulation(payload: SeriesTemplateCreatePayload):
    try:
        sim = create_series_from_template(
            template_id=payload.template_id,
            channel_id=payload.channel_id,
            llm_provider=payload.llm_provider,
            model_name=payload.model_name,
        )
        return {"success": True, "simulation": sim}
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@router.get("/simulations/{sim_id}")
def api_get_simulation(sim_id: str):
    sim = get_simulation(sim_id)
    if not sim:
        raise HTTPException(status_code=404, detail="Simülasyon bulunamadı.")
    return {"success": True, "simulation": sim}


@router.delete("/simulations/{sim_id}")
def api_delete_simulation(sim_id: str):
    ok = delete_simulation(sim_id)
    if not ok:
        raise HTTPException(status_code=404, detail="Simülasyon bulunamadı.")
    return {"success": True}


@router.post("/simulations/{sim_id}/advance-day")
def api_advance_simulation_day(sim_id: str, payload: SimulationAdvancePayload):
    try:
        day_record = advance_day(
            sim_id=sim_id,
            anomaly_id=payload.anomaly_id,
            custom_anomaly=payload.custom_anomaly,
            turns_count=payload.turns_count,
        )
        updated_sim = get_simulation(sim_id)
        return {"success": True, "day": day_record, "simulation": updated_sim}
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc))
    except RuntimeError as exc:
        raise HTTPException(status_code=503, detail=str(exc))


@router.post("/simulations/{sim_id}/advance-episode")
def api_advance_series_episode(sim_id: str, payload: SeriesEpisodeAdvancePayload):
    try:
        ep_record = advance_series_episode(
            sim_id=sim_id,
            episode_number=payload.episode_number,
        )
        updated_sim = get_simulation(sim_id)
        return {"success": True, "episode": ep_record, "day": ep_record, "simulation": updated_sim}
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc))
    except RuntimeError as exc:
        raise HTTPException(status_code=503, detail=str(exc))


@router.get("/render-status/{exec_id}")
def api_get_sim_render_status(exec_id: str):
    job = _sim_executions.get(exec_id)
    if not job:
        raise HTTPException(status_code=404, detail="Render görevi bulunamadı.")
    return job


@router.post("/simulations/{sim_id}/render-episode")
def api_render_simulation_episode(
    sim_id: str,
    payload: SimulationRenderPayload,
    background_tasks: BackgroundTasks,
):
    sim = get_simulation(sim_id)
    if not sim:
        raise HTTPException(status_code=404, detail="Simülasyon bulunamadı.")
    if (
        not payload.channel_id
        or payload.channel_id in (".", "..")
        or "/" in payload.channel_id
        or "\\" in payload.channel_id
        or not re.fullmatch(r"[\w-]+", payload.channel_id)
    ):
        raise HTTPException(status_code=400, detail="Geçerli bir hedef kanal seçilmelidir.")

    channel = ChannelManager().get_channel(payload.channel_id)
    if not channel:
        raise HTTPException(status_code=404, detail="Seçilen kanal bulunamadı.")

    eff_target = (payload.render_target or "local").strip().lower()
    if eff_target not in ("local", "vps"):
        raise HTTPException(status_code=400, detail="Üretim ortamı 'local' veya 'vps' olmalıdır.")

    all_days = sim.get("days") or []
    if not all_days:
        raise HTTPException(status_code=400, detail="Önce en az 1 bölüm/gün simüle edin.")

    if payload.day_numbers:
        wanted = set(payload.day_numbers)
        selected_days = [d for d in all_days if int(d.get("day_number") or 0) in wanted]
    else:
        selected_days = all_days
    if not selected_days:
        raise HTTPException(status_code=400, detail="Seçilen bölüm/gün numaraları bulunamadı.")

    proj_dir = build_simulation_remotion_project(
        sim=sim,
        days=selected_days,
        aspect_ratio=payload.aspect_ratio,
        max_scenes=payload.max_scenes,
        subject_voice_id=payload.subject_voice_id,
        narrator_voice_id=payload.narrator_voice_id,
        elena_voice_id=payload.elena_voice_id,
        kaptan_voice_id=payload.kaptan_voice_id,
        render_mode=payload.render_mode,
        include_intro=payload.include_intro,
        use_connectome_bgm=payload.use_connectome_bgm,
    )

    eff_title = (
        payload.title.strip()
        or f"{sim['name']} — {selected_days[-1].get('anomaly_title') or 'Bölüm ' + str(selected_days[-1]['day_number'])}"
    )[:100]

    exec_id = f"sim_film_{uuid.uuid4().hex[:10]}"
    _sim_executions[exec_id] = {
        "status": "pending",
        "progress": 0,
        "render_target": eff_target,
        "render_mode": payload.render_mode,
        "project_dir": str(proj_dir),
        "message": "3D Bölüm & Sinek Beyni müziği kuyruğa alındı...",
        "timestamp": datetime.now().isoformat(),
    }

    def _run():
        _sim_executions[exec_id]["status"] = "running"

        def on_progress(pct: int, msg: str):
            _sim_executions[exec_id]["progress"] = min(92 if payload.auto_shorts_count > 0 else 99, pct)
            _sim_executions[exec_id]["message"] = msg

        try:
            voice_map = {
                "subject": payload.subject_voice_id,
                "ali": payload.subject_voice_id,
                "narrator": payload.narrator_voice_id,
                "elena": payload.elena_voice_id,
                "kaptan": payload.kaptan_voice_id,
            }
            result = render_project(
                project_dir=str(proj_dir),
                voice_map=voice_map,
                language=sim.get("language", "tr"),
                channel_id=payload.channel_id,
                channel_info=channel,
                upload_metadata={
                    "title": eff_title,
                    "description": payload.description.strip()
                    or f"{sim['name']} · {sim['persona_name']} ({sim['town_name']}).",
                    "tags": payload.tags or ["yapay zeka", "3d animasyon", "klon aklın uyanışı"],
                },
                progress=on_progress,
                render_target=eff_target,
            )

            shorts_list: List[Dict[str, Any]] = []
            if payload.auto_shorts_count > 0 and payload.aspect_ratio != "9:16":
                out_mp4 = Path(result["video_path"])
                yuklenecek_root = Path(result["output_dir"]).parent
                shorts_list = _auto_slice_episode_to_shorts(
                    video_path=out_mp4,
                    yuklenecek_root=yuklenecek_root,
                    channel_id=payload.channel_id,
                    channel_info=channel,
                    base_title=eff_title,
                    language=sim.get("language", "tr"),
                    count=payload.auto_shorts_count,
                    progress_cb=lambda p, m: _sim_executions[exec_id].update({"progress": p, "message": m}),
                )

            _sim_executions[exec_id]["status"] = "success"
            _sim_executions[exec_id]["progress"] = 100
            _sim_executions[exec_id]["result"] = result
            _sim_executions[exec_id]["shorts"] = shorts_list
            _sim_executions[exec_id]["video_path"] = result["video_path"]
            _sim_executions[exec_id]["output_dir"] = result["output_dir"]
            shorts_note = f" + {len(shorts_list)} Shorts" if shorts_list else ""
            _sim_executions[exec_id]["message"] = (
                f"3D Bölüm hazır ({result['size_mb']} MB){shorts_note} → yüklenecek."
            )
        except Exception as exc:
            _sim_executions[exec_id]["status"] = "failed"
            _sim_executions[exec_id]["error"] = str(exc)
            _sim_executions[exec_id]["message"] = f"Film üretimi başarısız: {exc}"

    background_tasks.add_task(_run)
    return {"success": True, "exec_id": exec_id, "project_dir": str(proj_dir)}
