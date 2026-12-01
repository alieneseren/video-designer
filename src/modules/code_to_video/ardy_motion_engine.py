"""
Isolated NVIDIA ARDY Motion Engine Bridge for Egg-Head Story Engine.
Executes `ardy_motion_worker.py` inside `.venv_ardy/bin/python` (keeping main `.venv` clean),
caches reusable 30 FPS 27-joint clips under `assets/ardy_motion_cache/`, and degrades gracefully
when `.venv_ardy` or local ARDY weights are absent (e.g. headless VPS).
"""

from __future__ import annotations

import hashlib
import json
import logging
import shutil
import subprocess
from pathlib import Path
from typing import Any, Dict, List, Optional

logger = logging.getLogger("code_to_video.ardy_motion_engine")

PROJECT_ROOT = Path(__file__).resolve().parents[3]
WORKER_SCRIPT = Path(__file__).resolve().parent / "ardy_motion_worker.py"
MODEL_DIR_NAME = "ARDY-Core-RP-20FPS-Horizon40"


class ArdyMotionEngine:
    """Manages cached & on-demand NVIDIA ARDY 27-joint motions for 2D/3D Egg-Head characters."""

    PRESET_CLIPS = ("walk_stop_turn", "walk_right", "walk_left", "jog_park", "idle_talk")

    def __init__(self, base_dir: Optional[Path] = None):
        self.base_dir = Path(base_dir).resolve() if base_dir else PROJECT_ROOT
        self.venv_python = self.base_dir / ".venv_ardy" / "bin" / "python"
        self.weights_root = self.base_dir / "vendor" / "ardy_weights"
        self.cache_dir = self.base_dir / "assets" / "ardy_motion_cache"
        self.worker_script = WORKER_SCRIPT

    def is_available(self) -> bool:
        """Returns True only when isolated .venv_ardy, cached weights, and worker script exist."""
        denoiser = self.weights_root / MODEL_DIR_NAME / "denoiser.safetensors"
        return (
            self.venv_python.exists()
            and self.worker_script.exists()
            and denoiser.exists()
        )

    @staticmethod
    def _is_valid_clip_json(path: Path) -> bool:
        if not path.exists() or path.stat().st_size < 2000:
            return False
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
            return bool(isinstance(data, dict) and data.get("frames") and len(data["frames"]) >= 30)
        except Exception:
            return False

    def get_or_generate_clip(
        self,
        clip_id: str,
        waypoints: Optional[List[Dict[str, Any]]] = None,
        duration_sec: float = 6.0,
        timeout_sec: int = 120,
    ) -> Optional[Path]:
        """Returns path to cached 30 FPS ARDY JSON clip, generating via .venv_ardy if needed."""
        self.cache_dir.mkdir(parents=True, exist_ok=True)
        safe_id = "".join(c if (c.isalnum() or c in ("_", "-")) else "_" for c in (clip_id or "idle_talk"))

        if waypoints:
            wp_blob = json.dumps({"waypoints": waypoints, "duration": round(float(duration_sec), 2)}, sort_keys=True)
            h12 = hashlib.sha256(wp_blob.encode("utf-8")).hexdigest()[:12]
            target = self.cache_dir / f"custom_{h12}.json"
        else:
            preset = safe_id if safe_id in self.PRESET_CLIPS else "idle_talk"
            target = self.cache_dir / f"{preset}.json"

        if self._is_valid_clip_json(target):
            return target

        if not self.is_available():
            return None

        wp_file: Optional[Path] = None
        try:
            cmd = [
                str(self.venv_python),
                str(self.worker_script),
                "--preset",
                safe_id if safe_id in self.PRESET_CLIPS else "idle_talk",
                "--weights-root",
                str(self.weights_root),
                "--out",
                str(target),
            ]
            if waypoints:
                wp_file = self.cache_dir / f"{target.stem}_waypoints.json"
                wp_file.write_text(json.dumps(waypoints), encoding="utf-8")
                cmd.extend(["--waypoints-json", str(wp_file), "--duration", str(float(duration_sec))])

            proc = subprocess.run(
                cmd,
                cwd=str(self.base_dir),
                capture_output=True,
                text=True,
                timeout=int(timeout_sec),
            )
            if proc.returncode != 0 or not self._is_valid_clip_json(target):
                logger.warning(f"[ARDY] Worker failed for {target.name} (rc={proc.returncode}): {proc.stderr[-300:]}")
                return None
            return target
        except Exception as err:
            logger.warning(f"[ARDY] Clip generation skipped for {target.name}: {err}")
            return None
        finally:
            if wp_file and wp_file.exists():
                try:
                    wp_file.unlink()
                except Exception:
                    pass

    def resolve_storyboard_clips(self, storyboard: Dict[str, Any], job_dir: Path) -> Dict[str, str]:
        """Resolves all ardy_clip / ardy_requests referenced in storyboard and copies them into /job/ardy_motions/."""
        requested_ids: List[str] = []
        for sh in storyboard.get("shots") or []:
            for act in (sh.get("actors") or {}).values():
                if isinstance(act, dict) and act.get("ardy_clip"):
                    cid = str(act["ardy_clip"]).strip()
                    if cid and cid not in requested_ids:
                        requested_ids.append(cid)

        requests_meta = dict(storyboard.get("ardy_requests") or {})
        for cid in requests_meta:
            if cid not in requested_ids:
                requested_ids.append(cid)

        if not requested_ids:
            return {}

        dest_dir = Path(job_dir).resolve() / "ardy_motions"
        dest_dir.mkdir(parents=True, exist_ok=True)
        resolved_urls: Dict[str, str] = {}

        for cid in requested_ids:
            req = requests_meta.get(cid) or {}
            src_json = self.get_or_generate_clip(
                cid,
                waypoints=req.get("waypoints"),
                duration_sec=float(req.get("duration_sec") or (12.0 if cid == "walk_stop_turn" else 6.0)),
            )
            if src_json and src_json.exists():
                dst_json = dest_dir / f"{cid}.json"
                shutil.copy2(str(src_json), str(dst_json))
                resolved_urls[cid] = f"/job/ardy_motions/{cid}.json"

        return resolved_urls
