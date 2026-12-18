"""
Hollywood Egg-Head 3D Toon Story Engine Bridge
- Orchestrates storyboard creation (SaveTheCat 6-Phase + CharacterArcTruby + @merakettiler overlays)
- Generates word.json + env.json lip-sync envelope + studio audio mix (-14 LUFS)
- Launches egghead_engine/render.mjs (Three.js 3D + Canvas 2D + Puppeteer Metal GPU -> FFmpeg MP4)
"""

from __future__ import annotations

import json
import logging
import os
import platform
import re
import shutil
import subprocess
import tempfile
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional

logger = logging.getLogger("code_to_video.egghead_story_engine")

BASE_DIR = Path(__file__).resolve().parents[3]
EGGHEAD_ENGINE_DIR = Path(__file__).resolve().parent / "egghead_engine"


class EggheadStoryEngine:
    """High-retention 3D World + 2D Egg-Head Character rendering engine."""

    def __init__(self, base_dir: Optional[Path] = None):
        self.base_dir = Path(base_dir).resolve() if base_dir else BASE_DIR
        self.engine_dir = EGGHEAD_ENGINE_DIR

    @staticmethod
    def _find_node() -> Optional[str]:
        return shutil.which("node")

    @staticmethod
    def _find_chrome() -> Optional[str]:
        env_p = os.environ.get("CHROME_PATH")
        if env_p and Path(env_p).exists():
            return env_p
        candidates = []
        if platform.system() == "Linux":
            pw_root = Path.home() / ".cache" / "ms-playwright"
            if pw_root.exists():
                for d in sorted(pw_root.glob("chromium-*"), reverse=True):
                    for rel in ("chrome-linux-arm64/chrome", "chrome-linux/chrome"):
                        candidates.append(str(d / rel))
        candidates.extend([
            "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
            "/Applications/Chromium.app/Contents/MacOS/Chromium",
            "/usr/bin/google-chrome",
            "/usr/bin/google-chrome-stable",
            "/usr/bin/chromium",
            "/usr/bin/chromium-browser",
            "/snap/bin/chromium",
        ])
        for c in candidates:
            if Path(c).exists():
                return c
        return None

    def is_available(self) -> bool:
        """Returns True if node, puppeteer-core, three, render.mjs, and Chrome are ready."""
        if not self._find_node():
            return False
        if not self._find_chrome():
            return False
        if not (self.engine_dir / "render.mjs").exists():
            return False
        if not (self.engine_dir / "node_modules" / "three").exists():
            return False
        if not (self.engine_dir / "node_modules" / "puppeteer-core").exists():
            return False
        return True

    def render_story_episode(
        self,
        title: str,
        narration_text: str,
        speaker_timeline: List[Dict[str, Any]],
        voice_wav_path: Path,
        out_mp4: Path,
        duration_sec: float,
        lang: str = "tr",
        bgm_source_path: Optional[Path] = None,
        bgm_level: str = "balanced",
        story_profile: Optional[Dict[str, Any]] = None,
        storyboard_override: Optional[Dict[str, Any]] = None,
        width: int = 1080,
        height: int = 1920,
        fps: int = 30,
        show_subtitles: bool = True,
        crf: int = 18,
        scale: float = 1.0,
        stills_out: Optional[Path] = None,
        progress_cb: Optional[Callable[[str, int], None]] = None,
        timeout_sec: int = 480,
        capture_format: Optional[str] = None,
        scene_beats: Optional[List[Dict[str, Any]]] = None,
        custom_sets: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        """Renders a complete Egg-Head 3D Toon Short to out_mp4."""
        if not self.is_available():
            raise RuntimeError("EggheadStoryEngine gereksinimleri (Node/Chrome/Three/Puppeteer) hazır değil.")

        voice_wav_path = Path(voice_wav_path).resolve()
        if not voice_wav_path.exists():
            raise FileNotFoundError(f"Ses dosyası bulunamadı: {voice_wav_path}")

        out_mp4 = Path(out_mp4).resolve()
        out_mp4.parent.mkdir(parents=True, exist_ok=True)

        def _prog(msg: str, pct: int) -> None:
            if progress_cb:
                try:
                    progress_cb(msg, pct)
                except Exception:
                    pass

        from src.modules.code_to_video.story_audio_mixer import mix_story_audio
        from src.modules.code_to_video.story_shot_director import build_hollywood_storyboard
        from src.modules.code_to_video.story_voice_cast import (
            build_word_timeline_json,
            extract_lip_envelope,
        )

        scratch_root = self.base_dir / "scratch" / "egghead_jobs"
        scratch_root.mkdir(parents=True, exist_ok=True)

        with tempfile.TemporaryDirectory(prefix="job_", dir=str(scratch_root)) as td:
            job_dir = Path(td).resolve()
            _prog("🧠 Hollywood 6-Fazlı çekim planı ve kelime zamanlaması hazırlanıyor...", 34)

            words_data = build_word_timeline_json(
                speaker_timeline=speaker_timeline,
                total_duration_sec=float(duration_sec),
                audio_wav_path=voice_wav_path,
                lang=lang,
            )
            env_curve = extract_lip_envelope(voice_wav_path, fps=int(fps))
            storyboard = build_hollywood_storyboard(
                title=title,
                narration_text=narration_text,
                speaker_timeline=speaker_timeline,
                words_data=words_data,
                duration_sec=float(duration_sec),
                lang=lang,
                story_profile=story_profile,
                storyboard_override=storyboard_override,
                fps=int(fps),
                scene_beats=scene_beats,
                custom_sets=custom_sets,
                aspect_ratio="16:9" if int(width) > int(height) else "9:16",
            )

            # Resolve optional local NVIDIA ARDY 27-joint motions cleanly (graceful no-op when absent)
            if (story_profile or {}).get("ardy_motion", True):
                try:
                    from src.modules.code_to_video.ardy_motion_engine import ArdyMotionEngine

                    ardy_eng = ArdyMotionEngine(self.base_dir)
                    clips_map = ardy_eng.resolve_storyboard_clips(storyboard, job_dir)
                    if clips_map:
                        storyboard["ardy_clips"] = clips_map
                        _prog(f"🏃 NVIDIA ARDY ({len(clips_map)} hareket klibi) sahneye bağlandı...", 37)
                except Exception as ardy_err:
                    logger.debug(f"[EGGHEAD] ARDY motion skipped cleanly: {ardy_err}")

            # Custom sprite host support (copies PNG/WEBP into confined /job/ dir)
            host_cfg = (story_profile or {}).get("host") or {}
            custom_sprite = host_cfg.get("custom_sprite_path")
            if custom_sprite and Path(custom_sprite).exists() and "narrator" in (storyboard.get("cast") or {}):
                src_sp = Path(custom_sprite).resolve()
                ext_sp = src_sp.suffix.lower() if src_sp.suffix.lower() in (".png", ".jpg", ".jpeg", ".webp") else ".png"
                dst_sp = job_dir / f"host_sprite{ext_sp}"
                shutil.copy2(str(src_sp), str(dst_sp))
                storyboard["cast"]["narrator"]["spriteUrl"] = f"/job/{dst_sp.name}"
                storyboard["cast"]["narrator"]["species"] = "custom_sprite"

            (job_dir / "words.json").write_text(
                json.dumps(words_data, ensure_ascii=False, indent=1),
                encoding="utf-8",
            )
            (job_dir / "env.json").write_text(
                json.dumps(env_curve),
                encoding="utf-8",
            )
            (job_dir / "storyboard.json").write_text(
                json.dumps(storyboard, ensure_ascii=False, indent=1),
                encoding="utf-8",
            )

            _prog("🎧 Çoklu yerel ses + stüdyo SFX, ortam sesi ve dinamik müzik miksleniyor...", 40)
            mix_wav = job_dir / "mix.wav"
            music_style = "historical" if storyboard.get("theme") == "historical_fantasy" else "modern"
            ambience_path: Optional[Path] = None
            try:
                from src.earshot_sfx_bridge import synthesize_ambience_bed
                amb_prompt = storyboard.get("ambience") or "quiet room atmosphere"
                ambience_path = synthesize_ambience_bed(
                    amb_prompt,
                    duration_sec=float(storyboard["duration_sec"]),
                    cache_dir=self.base_dir / "assets" / "sfx" / "earshot_cache",
                )
            except Exception as amb_err:
                logger.debug(f"[EGGHEAD] Earshot ambience skipped: {amb_err}")

            mix_res = mix_story_audio(
                voice_wav=voice_wav_path,
                cues=storyboard.get("cues") or [],
                duration_sec=float(storyboard["duration_sec"]),
                out_mix_wav=mix_wav,
                bgm_source_path=Path(bgm_source_path) if bgm_source_path else None,
                bgm_level=bgm_level,
                music_style=music_style,
                ambience_source_path=ambience_path,
                words=words_data.get("words") or [],
                leitmotif_cues=storyboard.get("leitmotif_cues") or [],
            )

            _prog("🎬 Three.js 3D & Storybook karakterler render ediliyor...", 46)
            node_bin = self._find_node() or "node"
            is_linux = platform.system() == "Linux"
            env_scale = os.environ.get("EGGHEAD_RENDER_SCALE", "").strip()
            eff_scale = float(env_scale) if env_scale else (0.75 if is_linux and abs(float(scale) - 1.0) < 0.01 else float(scale))
            env_cap = os.environ.get("EGGHEAD_CAPTURE_FORMAT", "").strip().lower()
            default_cap = env_cap or ("jpeg" if (is_linux or float(storyboard["duration_sec"]) > 55.0) else "png")
            cap_fmt = (capture_format or default_cap).lower()
            per_sec_budget = 28 if is_linux else 10
            eff_timeout = max(int(timeout_sec), int(float(storyboard["duration_sec"]) * per_sec_budget) + (300 if is_linux else 180))
            cmd = [
                node_bin,
                str(self.engine_dir / "render.mjs"),
                f"--job-dir={job_dir}",
                f"--audio={mix_wav}",
                f"--out={out_mp4}",
                f"--width={int(width)}",
                f"--height={int(height)}",
                f"--scale={eff_scale:.2f}",
                f"--crf={int(crf)}",
                f"--capture-format={cap_fmt}",
            ]
            if not show_subtitles:
                cmd.append("--nocap=1")

            proc = subprocess.Popen(
                cmd,
                cwd=str(self.engine_dir),
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                text=True,
                encoding="utf-8",
                errors="replace",
            )
            log_tail: List[str] = []
            frame_re = re.compile(r"frame\s+(\d+)/(\d+)")
            if proc.stdout:
                for line in proc.stdout:
                    s = line.strip()
                    if s:
                        log_tail.append(s)
                        if len(log_tail) > 40:
                            log_tail.pop(0)
                    m = frame_re.search(s)
                    if m:
                        cur_f = int(m.group(1))
                        tot_f = max(1, int(m.group(2)))
                        pct = min(94, 46 + int(round((cur_f / tot_f) * 48)))
                        _prog(f"🎬 3D Toon kare yakalanıyor: {cur_f}/{tot_f}", pct)

            rc = proc.wait(timeout=eff_timeout)
            if rc != 0 or not out_mp4.exists() or out_mp4.stat().st_size < 5000:
                tail = "\n".join(log_tail[-12:])
                raise RuntimeError(f"Egghead render başarısız (kod {rc}):\n{tail}")

            if stills_out:
                dur = float(storyboard["duration_sec"])
                times = ",".join(f"{min(dur - 0.1, max(0.2, x)):.2f}" for x in [0.4, 2.2, dur * 0.35, dur * 0.62, dur * 0.88])
                subprocess.run(
                    [
                        node_bin,
                        str(self.engine_dir / "render.mjs"),
                        f"--job-dir={job_dir}",
                        "--scale=0.5",
                        f"--stills={times}",
                        f"--stills-out={Path(stills_out).resolve()}",
                    ],
                    cwd=str(self.engine_dir),
                    capture_output=True,
                    check=False,
                    timeout=120,
                )

        qa_report: Dict[str, Any] = {}
        try:
            from src.modules.code_to_video.video_qa import run_video_qa

            qa_report = run_video_qa(
                out_mp4,
                shots=storyboard.get("shots") or [],
                planned_flashes=storyboard.get("flash_at") or [],
                fps_override=float(fps),
            )
            _prog(f"🛡️ QA Kalite Skoru: {qa_report.get('score', 0)}/100", 95)
        except Exception as qa_err:
            logger.debug(f"[EGGHEAD] Video QA skipped cleanly: {qa_err}")

        return {
            "mode": "egghead_toon_story",
            "video_path": str(out_mp4),
            "duration_sec": float(storyboard["duration_sec"]),
            "sets_used": list(storyboard.get("sets") or []),
            "shots_count": len(storyboard.get("shots") or []),
            "words_count": len(words_data.get("words") or []),
            "hollywood_phases": len(storyboard.get("hollywood_phases") or []),
            "ardy_enabled": bool(storyboard.get("ardy_clips")),
            "ardy_clips_used": sorted(list((storyboard.get("ardy_clips") or {}).keys())),
            "audio_mix": mix_res,
            "qa_report": qa_report,
        }

    def render_mascot_preview(
        self,
        channel_id: str,
        host_cfg: Dict[str, Any],
        out_png: Optional[Path] = None,
    ) -> Dict[str, Any]:
        """Renders a fast 512x512 studio portrait PNG of the channel's mascot host via egghead_engine."""
        if not self.is_available():
            raise RuntimeError("EggheadStoryEngine gereksinimleri (Node/Chrome/Three/Puppeteer) hazır değil.")

        from src.modules.code_to_video.story_shot_director import ALL_SETS, build_hollywood_storyboard

        safe_cid = re.sub(r"[^a-zA-Z0-9_-]", "_", channel_id or "channel")
        target_png = Path(out_png).resolve() if out_png else (
            self.base_dir / "assets" / "story_hosts" / safe_cid / "preview.png"
        )
        target_png.parent.mkdir(parents=True, exist_ok=True)

        profile = {"presentation_mode": "in_scene_guide", "host": dict(host_cfg or {})}
        env_id = str((host_cfg or {}).get("studio_env") or "fireplace_library").strip()
        sb = build_hollywood_storyboard(
            title="Kanal Maskotu",
            narration_text="Merhaba sevgili izleyiciler!",
            speaker_timeline=[{"role": "narrator", "start_sec": 0.0, "end_sec": 2.0, "color": "#fbbf24", "text": "Merhaba!"}],
            words_data={"words": [{"word": "Merhaba!", "start": 0.05, "end": 0.65}], "duration": 2.0},
            duration_sec=2.0,
            story_profile=profile,
        )
        sb["sets"] = [env_id] if env_id in ALL_SETS else ["cloud_tower"]
        for k in sb.get("camera_keys") or []:
            k["set"] = sb["sets"][0]
            k["pos"] = [0.0, 1.38, 2.35]
            k["look"] = [0.0, 1.24, -0.42]
        for s in sb.get("shots") or []:
            s["set"] = sb["sets"][0]

        scratch_root = self.base_dir / "scratch" / "egghead_jobs"
        scratch_root.mkdir(parents=True, exist_ok=True)
        node_bin = self._find_node() or "node"

        with tempfile.TemporaryDirectory(prefix="mascot_prev_", dir=str(scratch_root)) as td:
            job_dir = Path(td).resolve()
            custom_sprite = (host_cfg or {}).get("custom_sprite_path")
            if custom_sprite and Path(custom_sprite).exists() and "narrator" in (sb.get("cast") or {}):
                src_sp = Path(custom_sprite).resolve()
                ext_sp = src_sp.suffix.lower() if src_sp.suffix.lower() in (".png", ".jpg", ".jpeg", ".webp") else ".png"
                dst_sp = job_dir / f"host_sprite{ext_sp}"
                shutil.copy2(str(src_sp), str(dst_sp))
                sb["cast"]["narrator"]["spriteUrl"] = f"/job/{dst_sp.name}"
                sb["cast"]["narrator"]["species"] = "custom_sprite"

            (job_dir / "words.json").write_text(json.dumps({"words": [{"word": "Merhaba!", "start": 0.05, "end": 0.65}], "duration": 2.0}), encoding="utf-8")
            (job_dir / "env.json").write_text(json.dumps([0.65] * 60), encoding="utf-8")
            (job_dir / "storyboard.json").write_text(json.dumps(sb, ensure_ascii=False, indent=1), encoding="utf-8")

            proc = subprocess.run(
                [
                    node_bin,
                    str(self.engine_dir / "render.mjs"),
                    f"--job-dir={job_dir}",
                    "--width=512",
                    "--height=512",
                    "--nocap=1",
                    "--from=0.25",
                    f"--frame-out={target_png}",
                ],
                cwd=str(self.engine_dir),
                capture_output=True,
                text=True,
                timeout=90,
            )
            if proc.returncode != 0 or not target_png.exists() or target_png.stat().st_size < 1000:
                raise RuntimeError(f"Maskot önizleme üretilemedi: {proc.stderr or proc.stdout}")

        return {
            "preview_path": str(target_png),
            "preview_url": f"/api/channels/{safe_cid}/story-host/preview",
            "species": (sb.get("cast") or {}).get("narrator", {}).get("species", "lantern_cat"),
        }
