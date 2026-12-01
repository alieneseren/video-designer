"""
StreamPulse Pipeline Bridge for 6GTAmes
Orchestrates end-to-end processing:
URL ingestion (YouTube, Twitch, Kick) -> spike detection -> retrospective slicing ->
vertical 9:16 conversion & facecam masking -> cloned voice narration -> final video & MaterialsManager package.
"""

import json
import logging
import os
import shutil
import subprocess
import tempfile
from datetime import datetime
from pathlib import Path
from typing import Dict, Any, Optional, List, Tuple, Callable

from .spike_detector import (
    ChatMessage,
    SpikeEvent,
    ChatSpikeDetector,
    AudioSpikeDetector,
    HybridTrigger,
    cluster_spikes,
)
from .clip_extractor import ClipExtractor
from .narrative_engine import NarrativeEngine, NarrativeMode, NarrativeScript
from .video_ingest import VideoIngestEngine

logger = logging.getLogger("stream_clipper.pipeline_bridge")


class PipelineBridge:
    """
    Coordinates autonomous multi-burst stream clipping, multilingual narrative generation,
    and direct delivery to completed videos (yuklenecek) for all channels.
    """

    def __init__(
        self,
        channel_id: str = "6gtames",
        base_dir: Optional[str] = None,
        voice_clone_id: Optional[str] = None,
    ):
        self.channel_id = channel_id
        self.base_dir = Path(base_dir).resolve() if base_dir else Path.cwd()

        # Load channel metadata to support all channels, topics and languages
        from src.channel_manager import ChannelManager
        ch_mgr = ChannelManager()
        ch_cfg = ch_mgr.get_channel(channel_id) or {}
        self.channel_name = ch_cfg.get("name", channel_id)
        self.channel_language = ch_cfg.get("language", "en")
        self.channel_category = ch_cfg.get("topic_category", "gaming")
        self.voice_clone_id = voice_clone_id or ch_cfg.get("voice_clone_id") or "vc_1792868444"

        self.chat_detector = ChatSpikeDetector(window_size_sec=30.0, z_score_threshold=2.5)
        self.audio_detector = AudioSpikeDetector(rms_multiplier_threshold=2.8)
        self.hybrid_trigger = HybridTrigger(time_tolerance_sec=4.0)

        self.clip_extractor = ClipExtractor()
        self.narrative_engine = NarrativeEngine(
            voice_clone_id=self.voice_clone_id,
            language=self.channel_language,
            category=self.channel_category,
        )
        self.ingest_engine = VideoIngestEngine()

    def _get_avatar_path(self) -> Optional[str]:
        avatar_p = self.base_dir / "assets" / "characters" / self.channel_id / "avatar.png"
        return str(avatar_p) if avatar_p.exists() else None

    def detect_spikes(
        self,
        chat_messages: List[ChatMessage],
        audio_samples: Optional[List[Tuple[float, float]]] = None,
    ) -> List[SpikeEvent]:
        """Runs multi-modal spike detection on chat stream and optional audio stream."""
        c_spikes = self.chat_detector.process_batch(chat_messages)
        a_spikes = self.audio_detector.detect_peaks_from_samples(audio_samples) if audio_samples else []
        return self.hybrid_trigger.correlate(c_spikes, a_spikes)

    def process_url_to_multi_clips(
        self,
        video_url: str,
        mode: NarrativeMode = NarrativeMode.EPIC_SPORTS,
        topic_hint: Optional[str] = None,
        max_clips: int = 0,
        pre_roll: float = 25.0,
        post_roll: float = 15.0,
        mask_facecam: bool = True,
        progress_cb: Optional[Callable[[str, int], None]] = None,
    ) -> List[Dict[str, Any]]:
        """
        Fast-slice multi-burst engine:
        1. Fast chat pre-scan (2s) to detect all hype bursts without downloading multi-GB video.
        2. Clusters distinct non-overlapping burst moments.
        3. Directly downloads and renders each 40s slice into 9:16 vertical Shorts.
        4. Delivers completed videos directly to output/{channel_id}/yuklenecek/!
        """
        def update_progress(msg: str, pct: int):
            if progress_cb:
                try:
                    progress_cb(msg, pct)
                except Exception:
                    pass

        platform = VideoIngestEngine.identify_platform(video_url)
        update_progress(f"{platform.upper()} sohbet ve ses dalgaları taranıyor...", 10)

        with tempfile.TemporaryDirectory(prefix="streampulse_ingest_") as tmp_dir:
            tmp_path = Path(tmp_dir)

            # 1. Fast chat scan first
            chat_file = self.ingest_engine.download_chat_only(video_url, tmp_path)
            chat_messages: List[ChatMessage] = []
            if chat_file and os.path.exists(chat_file):
                chat_messages = self.ingest_engine.parse_chat_messages(chat_file)

            raw_spikes = self.chat_detector.process_batch(chat_messages) if chat_messages else []
            bursts = cluster_spikes(raw_spikes, min_gap_sec=50.0, max_spikes=max_clips)

            downloaded_video_file = None

            # If no chat spikes found (e.g. video without chat), fallback to audio waveform scan
            if not bursts:
                update_progress("Sohbet bulunamadı; ses RMS dalga boyu taranıyor...", 25)
                download_res = self.ingest_engine.download_stream_asset(video_url, tmp_path)
                downloaded_video_file = download_res["video_path"]
                audio_samples = self.ingest_engine.extract_audio_rms_samples(downloaded_video_file)
                a_spikes = self.audio_detector.detect_peaks_from_samples(audio_samples) if audio_samples else []
                bursts = cluster_spikes(a_spikes, min_gap_sec=50.0, max_spikes=max_clips)

            if not bursts:
                # Ultimate fallback: 1 slice at midpoint or 25s
                fallback_ts = 25.0
                if downloaded_video_file:
                    dur = self.clip_extractor.get_media_duration(downloaded_video_file)
                    fallback_ts = max(25.0, dur / 2.0)
                bursts = [
                    SpikeEvent(
                        timestamp=fallback_ts,
                        z_score=2.0,
                        keyword_score=1.0,
                        confidence=0.75,
                        trigger_type="fallback",
                    )
                ]

            total_bursts = len(bursts)
            logger.info(f"[PIPELINE] Detected {total_bursts} distinct burst moments in {video_url}")
            update_progress(f"🎯 {total_bursts} adet patlama anı tespit edildi! Shorts üretimi başlıyor...", 30)

            produced_materials: List[Dict[str, Any]] = []

            for idx, spike in enumerate(bursts, 1):
                pct_start = 30 + int((idx - 1) * (65.0 / total_bursts))
                pct_end = 30 + int(idx * (65.0 / total_bursts))
                update_progress(f"Klip {idx}/{total_bursts} üretiliyor (Patlama @ {spike.timestamp:.1f}s)...", pct_start)

                # Prepare slice
                start_sec, dur_sec = self.clip_extractor.calculate_slice_window(
                    spike_timestamp=spike.timestamp,
                    pre_roll=pre_roll,
                    post_roll=post_roll,
                    total_duration=999999.0,
                )

                slice_work_dir = tmp_path / f"clip_slice_{idx}"
                slice_work_dir.mkdir(parents=True, exist_ok=True)
                raw_slice_path = slice_work_dir / "raw_slice.mp4"

                if downloaded_video_file and os.path.exists(downloaded_video_file):
                    # Slice from already downloaded local file
                    self.clip_extractor.extract_subclip(
                        input_video_path=downloaded_video_file,
                        spike_timestamp=spike.timestamp,
                        output_path=str(raw_slice_path),
                        pre_roll=pre_roll,
                        post_roll=post_roll,
                    )
                else:
                    # Direct 40s fast-slice download (3 seconds)
                    self.ingest_engine.download_clip_section(
                        url=video_url,
                        start_sec=start_sec,
                        duration_sec=dur_sec,
                        output_path=raw_slice_path,
                    )

                if not raw_slice_path.exists() or raw_slice_path.stat().st_size < 1000:
                    logger.warning(f"Slice failed for spike {idx} @ {spike.timestamp}s, skipping...")
                    continue

                clip_topic = topic_hint or f"Patlama Klip #{idx} @ {int(spike.timestamp)}s"

                mat_res = self.process_clip_to_material(
                    stream_video_path=str(raw_slice_path),
                    spike_event=spike,
                    mode=mode,
                    topic_hint=clip_topic,
                    mask_facecam=mask_facecam,
                    pre_roll=0.0,
                    post_roll=dur_sec,
                )
                produced_materials.append(mat_res)

            update_progress(f"✅ Toplam {len(produced_materials)} adet Shorts başarıyla üretildi ve 'Yüklenecek'e aktarıldı!", 100)
            return produced_materials

    def process_url_to_material(
        self,
        video_url: str,
        mode: NarrativeMode = NarrativeMode.EPIC_SPORTS,
        topic_hint: Optional[str] = None,
        ai_source: str = "auto",
        pre_roll: float = 25.0,
        post_roll: float = 15.0,
        mask_facecam: bool = True,
        progress_cb: Optional[Callable[[str, int], None]] = None,
    ) -> Dict[str, Any]:
        """Backwards compatibility wrapper: produces top clip or first available."""
        results = self.process_url_to_multi_clips(
            video_url=video_url,
            mode=mode,
            topic_hint=topic_hint,
            max_clips=1,
            pre_roll=pre_roll,
            post_roll=post_roll,
            mask_facecam=mask_facecam,
            progress_cb=progress_cb,
        )
        return results[0] if results else {}

    def process_clip_to_material(
        self,
        stream_video_path: str,
        spike_event: SpikeEvent,
        mode: NarrativeMode = NarrativeMode.EPIC_SPORTS,
        topic_hint: Optional[str] = None,
        output_dir: Optional[str] = None,
        mask_facecam: bool = True,
        pre_roll: float = 25.0,
        post_roll: float = 15.0,
    ) -> Dict[str, Any]:
        """
        Executes complete autonomous pipeline for a detected spike event:
        1. Slices [T-25s, T+15s] retrospective clip.
        2. Shields streamer facecam & converts to 9:16 vertical video.
        3. Generates narrative script in selected mode.
        4. Synthesizes cloned voice narration.
        5. Combines into final video.
        6. Packages into MaterialsManager ready for dashboard and publishing.
        """
        now_ts = datetime.now().strftime("%Y%m%d_%H%M%S")
        slug_mode = "parody" if mode == NarrativeMode.ABSURD_PARODY else "epic"
        folder_name = f"mat_{now_ts}_{self.channel_id}_{slug_mode}_clip"

        if output_dir:
            item_dir = Path(output_dir) / folder_name
        else:
            item_dir = self.base_dir / "output" / self.channel_id / "Üretim Metaryalleri" / folder_name

        item_dir.mkdir(parents=True, exist_ok=True)
        work_dir = item_dir / "temp_workspace"
        work_dir.mkdir(parents=True, exist_ok=True)

        # 1. Slice retrospective clip
        raw_clip_path = str(work_dir / "raw_slice.mp4")
        self.clip_extractor.extract_subclip(
            input_video_path=stream_video_path,
            spike_timestamp=spike_event.timestamp,
            output_path=raw_clip_path,
            pre_roll=pre_roll,
            post_roll=post_roll,
        )

        # 2. Shield streamer facecam & convert to 9:16 vertical
        vertical_clip_path = str(work_dir / "vertical_gameplay.mp4")
        avatar_path = self._get_avatar_path() if mask_facecam else None
        self.clip_extractor.convert_to_vertical(
            input_clip_path=raw_clip_path,
            output_clip_path=vertical_clip_path,
            style="cinematic_stack",
            shield_facecam=mask_facecam,
            avatar_overlay_path=avatar_path,
        )

        # 3. Generate narrative script
        script = self.narrative_engine.generate_script(
            mode=mode,
            topic_hint=topic_hint,
            spike_info={
                "spike_timestamp": spike_event.timestamp,
                "z_score": spike_event.z_score,
                "confidence": spike_event.confidence,
                "trigger_type": spike_event.trigger_type,
            },
        )

        # 4. Synthesize voice clone narration
        voice_audio_path = str(item_dir / "voiceover.wav")
        self.narrative_engine.synthesize_speech(script, voice_audio_path)

        # 5. Extract thumbnail / scene snapshots for dashboard presentation
        scene_frames = {}
        for idx, offset_sec in enumerate([3.0, 15.0, 25.0, 35.0], start=1):
            frame_path = item_dir / f"scene_{idx}.jpg"
            snap_cmd = [
                "ffmpeg", "-y",
                "-ss", str(offset_sec),
                "-i", vertical_clip_path,
                "-vframes", "1",
                "-q:v", "2",
                str(frame_path),
            ]
            subprocess.run(snap_cmd, capture_output=True)
            if frame_path.exists():
                scene_frames[str(idx)] = str(frame_path)

        # Thumbnail fallback if offset snapshot failed
        main_thumb = item_dir / "thumbnail.jpg"
        if not main_thumb.exists() and "1" in scene_frames:
            shutil.copyfile(scene_frames["1"], str(main_thumb))

        # 6. Compose final muxed video
        final_video_path = item_dir / "final_short.mp4"
        self._compose_final_video(
            video_input=vertical_clip_path,
            voice_audio=voice_audio_path,
            output_path=str(final_video_path),
            watermark_text=f"@{self.channel_name}",
        )

        # Clean up temporary work directory
        shutil.rmtree(work_dir, ignore_errors=True)

        # 7. Construct standard MaterialsManager payload
        scenes_data = [
            {
                "scene_num": 1,
                "visual_prompt": "Retrospective buildup leading into clutch / fail",
                "narration": script.hook,
                "subtitle": script.hook,
                "duration": round(script.duration_est_sec * 0.2, 1),
                "image_path": scene_frames.get("1", ""),
            },
            {
                "scene_num": 2,
                "visual_prompt": "Peak spike moment in gameplay",
                "narration": script.narration_text,
                "subtitle": script.narration_text,
                "duration": round(script.duration_est_sec * 0.6, 1),
                "image_path": scene_frames.get("2", ""),
            },
            {
                "scene_num": 3,
                "visual_prompt": "Aftermath, victory / ridiculous resolution, call to action",
                "narration": script.outro_question,
                "subtitle": script.outro_question,
                "duration": round(script.duration_est_sec * 0.2, 1),
                "image_path": scene_frames.get("3", ""),
            },
        ]

        material_payload = {
            "id": folder_name,
            "material_id": folder_name,
            "channel_id": self.channel_id,
            "group_id": None,
            "is_group": False,
            "row_id": "",
            "title": script.title,
            "topic": topic_hint or f"Spike Clip [{slug_mode.upper()}] @ {spike_event.timestamp:.1f}s",
            "created_at": datetime.now().isoformat(),
            "status": "ready",
            "target_env": "local",
            "notes": (
                f"Generated by StreamPulse Clipper. Mode: {mode.value}. "
                f"Spike Z-Score: {spike_event.z_score}, Confidence: {spike_event.confidence}. "
                f"Streamer facecam masked with channel avatar."
            ),
            "bgm_timeline": None,
            "script": {
                "title": script.title,
                "hook": script.hook,
                "narration": script.narration_text,
                "outro": script.outro_question,
                "tags": script.tags,
                "scenes": scenes_data,
                "mode": mode.value,
                "voice_clone_id": self.voice_clone_id,
            },
            "scenes": scenes_data,
            "images": scene_frames,
            "scene_count": len(scenes_data),
            "folder_path": str(item_dir),
            "video_path": str(final_video_path) if final_video_path.exists() else None,
            "voice_audio_path": voice_audio_path if os.path.exists(voice_audio_path) else None,
        }

        # 8. Deliver directly to output/{channel_id}/yuklenecek/{folder_name}/final.mp4
        upload_video_dir = self.base_dir / "output" / self.channel_id / "yuklenecek" / folder_name
        upload_video_dir.mkdir(parents=True, exist_ok=True)
        final_delivery_path = upload_video_dir / "final.mp4"

        if final_video_path.exists():
            try:
                shutil.copy2(str(final_video_path), str(final_delivery_path))
            except Exception as e:
                logger.warning(f"Could not copy final video to yuklenecek: {e}")

        # Copy thumbnail to yuklenecek
        upload_thumb_path = upload_video_dir / "thumbnail.jpg"
        if main_thumb.exists():
            try:
                shutil.copy2(str(main_thumb), str(upload_thumb_path))
            except Exception:
                pass

        delivery_meta = {
            "id": folder_name,
            "title": script.title,
            "description": f"{script.hook}\n\n{script.narration_text}\n\n{script.outro_question}",
            "topic": topic_hint or f"Spike Clip [{slug_mode.upper()}] @ {spike_event.timestamp:.1f}s",
            "channel_id": self.channel_id,
            "channel_name": self.channel_name,
            "language": self.channel_language,
            "category": self.channel_category,
            "video_path": str(final_delivery_path) if final_delivery_path.exists() else str(final_video_path),
            "thumbnail_path": str(upload_thumb_path) if upload_thumb_path.exists() else None,
            "voice_clone_id": self.voice_clone_id,
            "tags": script.tags,
            "duration": script.duration_est_sec,
            "created_at": datetime.now().isoformat(),
            "status": "ready_to_upload",
            "mode": mode.value,
        }
        meta_upload_file = upload_video_dir / "meta.json"
        meta_upload_file.write_text(json.dumps(delivery_meta, ensure_ascii=False, indent=2), encoding="utf-8")

        material_payload["delivered_video_path"] = str(final_delivery_path) if final_delivery_path.exists() else None
        material_payload["status"] = "produced"

        # Write material.json
        meta_file = item_dir / "material.json"
        meta_file.write_text(json.dumps(material_payload, ensure_ascii=False, indent=2), encoding="utf-8")

        logger.info(f"[PIPELINE] Material produced & delivered to yuklenecek: {upload_video_dir.name}")
        return material_payload

    def _compose_final_video(
        self,
        video_input: str,
        voice_audio: str,
        output_path: str,
        watermark_text: str = "@6GTAmes",
    ):
        """
        Muxes 9:16 vertical video with cloned voice narration and ducked game audio.
        """
        # Mix audio: game audio ducked to volume=0.08 + voiceover normalized
        filter_complex = (
            "[0:a]volume=0.08[game_bed];"
            "[1:a]volume=1.2[vox];"
            "[game_bed][vox]amix=inputs=2:duration=longest:dropout_transition=2[aout]"
        )

        cmd = [
            "ffmpeg", "-y",
            "-i", str(video_input),
            "-i", str(voice_audio),
            "-filter_complex", filter_complex,
            "-map", "0:v:0",
            "-map", "[aout]",
            "-c:v", "copy",
            "-c:a", "aac",
            "-b:a", "192k",
            "-shortest",
            str(output_path),
        ]

        res = subprocess.run(cmd, capture_output=True, text=True)
        if res.returncode != 0:
            logger.warning(f"Audio mix compose failed ({res.stderr}), falling back to direct video+voice mux...")
            fallback_cmd = [
                "ffmpeg", "-y",
                "-i", str(video_input),
                "-i", str(voice_audio),
                "-c:v", "copy",
                "-c:a", "aac",
                "-map", "0:v:0",
                "-map", "1:a:0",
                "-shortest",
                str(output_path),
            ]
            subprocess.run(fallback_cmd, capture_output=True, check=True)
