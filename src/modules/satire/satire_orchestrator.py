import os
import sys
import json
import shutil
import logging
import subprocess
from pathlib import Path
from typing import Dict, Any, Optional, List

from .satire_script_engine import SatireScriptEngine
from .ardy_rig_engine import ArdyRigEngine

logger = logging.getLogger("SatireOrchestrator")
logging.basicConfig(level=logging.INFO, format="[%(asctime)s] [%(levelname)s] %(message)s")

PROJECT_ROOT = Path("/Users/alienes/yt-oto-video/files")
REMOTION_DIR = PROJECT_ROOT / "remotion"
PUBLIC_MEDIA_DIR = REMOTION_DIR / "public" / "media" / "satire"

class SatireOrchestrator:
    """
    End-to-end autonomous production orchestrator for Crayon Capital style
    ARDY 3D stickman satire explainer shorts.
    """

    def __init__(self, channel_id: str = "satire_capital"):
        self.channel_id = channel_id
        self.script_engine = SatireScriptEngine()
        self.rig_engine = ArdyRigEngine()
        PUBLIC_MEDIA_DIR.mkdir(parents=True, exist_ok=True)

    def produce_satire_short(
        self,
        job_id: str,
        topic: str = "The Nvidia GPU Monopoly",
        audio_file_path: Optional[str] = None,
        force_rebuild: bool = True
    ) -> Path:
        """
        Produces a complete 1080x1920 30fps Crayon-style satirical short video.
        """
        logger.info(f"🎭 [SATIRE ENGINE] Job başlatıldı: {job_id} | Konu: '{topic}'")

        work_dir = PROJECT_ROOT / "output" / self.channel_id / job_id
        work_dir.mkdir(parents=True, exist_ok=True)

        public_job_media = PUBLIC_MEDIA_DIR / job_id
        if force_rebuild and public_job_media.exists():
            shutil.rmtree(public_job_media)
        public_job_media.mkdir(parents=True, exist_ok=True)

        # 1. Script & Metaphorik Sahne Kurgusu
        script_data = self.script_engine.build_sample_satire_script(topic=topic)
        scenes = script_data["scenes"]
        fps = 30

        # 2. Ses ve Süre Senkronizasyonu
        current_frame = 0
        remotion_scenes = []
        remotion_subtitles = []

        for s_idx, scene in enumerate(scenes):
            dur_sec = scene.get("duration_sec", 6.0)
            dur_frames = int(round(dur_sec * fps))

            s_item: Dict[str, Any] = {
                "id": f"scene_{s_idx}",
                "setpiece": scene.get("setpiece", "chessboard"),
                "startFrame": current_frame,
                "durationInFrames": dur_frames,
                "headline": scene.get("headline", "")
            }

            if "puppet" in scene:
                s_item["puppet"] = scene["puppet"]
            if "secondary_puppet" in scene:
                s_item["secondaryPuppet"] = scene["secondary_puppet"]
            if "document" in scene:
                s_item["document"] = scene["document"]

            remotion_scenes.append(s_item)

            # Kelime ve alt yazı zamanlamaları
            raw_narration = scene.get("narration", "")
            words = raw_narration.split()
            word_items = []
            if words:
                w_step = dur_frames / len(words)
                for w_idx, w in enumerate(words):
                    w_start = current_frame + int(round(w_idx * w_step))
                    w_end = current_frame + int(round((w_idx + 1) * w_step))
                    word_items.append({
                        "word": w,
                        "startFrame": w_start,
                        "endFrame": w_end
                    })

            remotion_subtitles.append({
                "text": raw_narration,
                "startFrame": current_frame,
                "durationInFrames": dur_frames,
                "words": word_items
            })

            current_frame += dur_frames

        total_frames = current_frame
        logger.info(f"⏱️ Toplam Sahne: {len(remotion_scenes)} | Toplam Kare: {total_frames} ({total_frames / fps:.1f} saniye)")

        # 3. Ses Dosyası Entegrasyonu
        relative_audio_path = ""
        if audio_file_path and Path(audio_file_path).exists():
            dest_audio = public_job_media / "voiceover.mp3"
            shutil.copy2(audio_file_path, str(dest_audio))
            relative_audio_path = f"media/satire/{job_id}/voiceover.mp3"

        # 4. Remotion Render Props JSON Hazırla
        remotion_props = {
            "title": script_data.get("title", topic),
            "channelBadge": script_data.get("channel_badge", "CRAYON SATIRE"),
            "audioPath": relative_audio_path,
            "bgmPath": "",
            "bgmVolume": 0.15,
            "scenes": remotion_scenes,
            "subtitles": remotion_subtitles,
            "fps": fps,
            "durationInFrames": total_frames
        }

        props_json_path = work_dir / "remotion_satire_props.json"
        props_json_path.write_text(json.dumps(remotion_props, indent=2, ensure_ascii=False), encoding="utf-8")
        logger.info(f"📄 Remotion Satire Props yazıldı: {props_json_path.name}")

        # 5. Remotion Render Çağrısı
        rendered_mp4 = work_dir / "satire_master.mp4"
        if rendered_mp4.exists():
            rendered_mp4.unlink()

        logger.info(f"🎬 [Remotion CLI Render] SatireStickmanShorts ({total_frames} kare, 1080x1920 30fps)...")
        render_cmd = [
            "npx", "remotion", "render",
            "src/index.ts",
            "SatireStickmanShorts",
            str(rendered_mp4),
            f"--props={str(props_json_path)}",
            f"--public-dir={str((REMOTION_DIR / 'public').resolve())}",
            "--overwrite",
            "--gl=angle",
            "--concurrency=4",
            "--quiet"
        ]

        try:
            res = subprocess.run(render_cmd, cwd=str(REMOTION_DIR), capture_output=True, text=True, timeout=300)
            if res.returncode != 0:
                logger.error(f"❌ Remotion Render Hatası: {res.stderr}")
                raise RuntimeError(f"Remotion render başarısız: {res.stderr}")
        except Exception as e:
            logger.error(f"❌ Render çalıştırma hatası: {e}")
            raise e

        if not rendered_mp4.exists() or rendered_mp4.stat().st_size < 100000:
            raise FileNotFoundError(f"Rendered video bulunamadı veya çok küçük: {rendered_mp4}")

        logger.info(f"🎉 [BAŞARILI] ARDY Stickman Satire Master Video Üretildi: {rendered_mp4} ({rendered_mp4.stat().st_size / (1024*1024):.2f} MB)")
        return rendered_mp4
