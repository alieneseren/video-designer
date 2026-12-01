"""
blender_motion_renderer.py
==========================
Blender Headless Motion Retargeting Engine.
Renders ARDY 3D humanoid motion trajectories as high-performance transparent RGBA
character frame sequences with intelligent disk caching.
"""

import os
import sys
import glob
import shutil
import hashlib
import logging
import subprocess
from pathlib import Path
from typing import List, Optional, Tuple, Dict, Any
import numpy as np
from PIL import Image

from .blender_character_forge import BlenderCharacterForge, detect_blender_binary

logger = logging.getLogger("BlenderMotionRenderer")
logging.basicConfig(level=logging.INFO, format="[%(asctime)s] [%(levelname)s] %(message)s")

_ENGINE_DIR = Path(__file__).resolve().parent
_PROJ_ROOT = _ENGINE_DIR.parent.parent
_MOTION_CACHE_ROOT = _ENGINE_DIR / "motion_render_cache"
_RENDER_SCRIPT = _ENGINE_DIR / "blender_scripts" / "render_character_motion.py"


class BlenderMotionRenderer:
    """
    Renders transparent 3D character frame sequences using Blender headless.
    """

    def __init__(self, cache_dir: Optional[Path] = None):
        self.cache_dir = cache_dir or _MOTION_CACHE_ROOT
        self.cache_dir.mkdir(parents=True, exist_ok=True)
        self.forge = BlenderCharacterForge()
        self.blender_bin = detect_blender_binary()

    def is_available(self) -> bool:
        return self.blender_bin is not None

    def _compute_cache_key(
        self,
        channel_id: str,
        archetype: str,
        motion_key: str,
        joints_3d: np.ndarray,
        shot_type: str,
        fps: int
    ) -> str:
        # Create deterministic fingerprint of motion coordinates
        coord_sample = joints_3d[::max(1, len(joints_3d)//10)].tobytes()
        h = hashlib.md5(coord_sample).hexdigest()[:8]
        return f"{channel_id}_{archetype}_{motion_key}_{len(joints_3d)}f_{shot_type}_{h}"

    def render_motion(
        self,
        channel_id: str,
        archetype: str,
        joints_3d: np.ndarray,  # (T, 22, 3)
        motion_key: str = "motion",
        shot_type: str = "medium",
        fps: int = 30,
        res_x: int = 1080,
        res_y: int = 1080,
        force: bool = False
    ) -> Optional[List[Path]]:
        """
        Renders or retrieves cached transparent PNG frames for the character motion.
        Returns a sorted list of Path objects pointing to frame_0001.png ...
        """
        if not self.is_available():
            logger.warning("⚠️ [BlenderMotionRenderer] Blender binary unavailable.")
            return None

        total_frames = len(joints_3d)
        if total_frames == 0:
            return None

        # Ensure character exists
        char_paths = self.forge.get_character_paths(channel_id, archetype)
        if not char_paths["blend"].exists():
            logger.info(f"🔨 [BlenderMotionRenderer] Character '{archetype}' missing for '{channel_id}'. Forging now...")
            forge_res = self.forge.forge_character(channel_id, archetype)
            if not forge_res or not char_paths["blend"].exists():
                logger.error(f"❌ [BlenderMotionRenderer] Failed to forge character for '{channel_id}'.")
                return None

        # Cache check
        cache_key = self._compute_cache_key(channel_id, archetype, motion_key, joints_3d, shot_type, fps)
        out_frame_dir = self.cache_dir / cache_key

        if not force and out_frame_dir.exists():
            existing_frames = sorted(out_frame_dir.glob("frame_*.png"))
            if len(existing_frames) >= total_frames:
                logger.info(f"⚡ [BlenderMotionRenderer] Loaded {len(existing_frames)} frames from cache: {cache_key}")
                return existing_frames[:total_frames]

        out_frame_dir.mkdir(parents=True, exist_ok=True)

        # Save temporary motion npy
        temp_motion_path = out_frame_dir / "motion.npy"
        np.save(temp_motion_path, joints_3d)

        cmd = [
            self.blender_bin,
            "--background",
            "--python", str(_RENDER_SCRIPT),
            "--",
            "--blend", str(char_paths["blend"]),
            "--motion", str(temp_motion_path),
            "--out_dir", str(out_frame_dir),
            "--fps", str(fps),
            "--shot_type", shot_type,
            "--res_x", str(res_x),
            "--res_y", str(res_y),
            "--samples", "16"
        ]

        logger.info(f"🎬 [BlenderMotionRenderer] Executing headless render for {total_frames} frames ({archetype})...")
        try:
            res = subprocess.run(cmd, capture_output=True, text=True, check=True)
            frames = sorted(out_frame_dir.glob("frame_*.png"))
            if not frames:
                logger.error(f"❌ [BlenderMotionRenderer] Render finished but no frames found: {res.stdout}")
                return None
            logger.info(f"✅ [BlenderMotionRenderer] Successfully rendered {len(frames)} frames to {out_frame_dir}")
            return frames[:total_frames]
        except subprocess.CalledProcessError as e:
            logger.error(f"❌ [BlenderMotionRenderer] Blender motion render failed: {e.stderr or e.stdout}")
            return None

    def render_motion_pil(
        self,
        channel_id: str,
        archetype: str,
        joints_3d: np.ndarray,
        motion_key: str = "motion",
        shot_type: str = "medium",
        fps: int = 30
    ) -> Optional[List[Image.Image]]:
        """
        Renders motion and loads all frames as PIL RGBA Images into memory.
        """
        frame_paths = self.render_motion(
            channel_id=channel_id,
            archetype=archetype,
            joints_3d=joints_3d,
            motion_key=motion_key,
            shot_type=shot_type,
            fps=fps
        )
        if not frame_paths:
            return None

        pil_frames = []
        for p in frame_paths:
            try:
                img = Image.open(p).convert("RGBA")
                pil_frames.append(img)
            except Exception as e:
                logger.warning(f"Failed to open frame {p}: {e}")
        return pil_frames
