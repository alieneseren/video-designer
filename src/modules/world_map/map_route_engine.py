"""
map_route_engine.py
===================
Autonomous 3D World Map & Route Simulation Engine.
Single-command parametric generator that produces broadcast-grade 3D global route
animation videos for Travel, Tactical/Defense, and Educational YouTube channels.
"""

import os
import sys
import json
import hashlib
import logging
import subprocess
from pathlib import Path
from typing import List, Dict, Any, Optional, Union

from .cities_db import lookup_city
from src.stickman_engine.blender_character_forge import detect_blender_binary

logger = logging.getLogger("WorldMapRouteEngine")
logging.basicConfig(level=logging.INFO, format="[%(asctime)s] [%(levelname)s] %(message)s")

_MODULE_DIR = Path(__file__).resolve().parent
_PROJ_ROOT = _MODULE_DIR.parent.parent
_OUTPUT_CACHE_DIR = _PROJ_ROOT / "output" / "world_map_cache"
_BLENDER_SCRIPT = _MODULE_DIR / "blender_scripts" / "render_world_map_route.py"


class WorldMapRouteEngine:
    """
    Subprogram that simulates global 3D route paths over a curved Earth globe.
    Instantiated once, called infinitely across all channel pipelines.
    """

    def __init__(self, cache_dir: Optional[Path] = None):
        self.cache_dir = cache_dir or _OUTPUT_CACHE_DIR
        self.cache_dir.mkdir(parents=True, exist_ok=True)
        self.blender_bin = detect_blender_binary()

        if self.blender_bin:
            logger.info(f"🌍 [WorldMapRouteEngine] Ready with Blender: {self.blender_bin}")
        else:
            logger.warning("⚠️ [WorldMapRouteEngine] Blender executable not detected.")

    def is_available(self) -> bool:
        return self.blender_bin is not None

    def _resolve_waypoints(self, cities: List[Union[str, Dict[str, Any]]]) -> List[Dict[str, Any]]:
        """Resolves city names to geodetic coordinates."""
        resolved = []
        for item in cities:
            if isinstance(item, dict):
                name = item.get("name", "Unknown")
                lat = item.get("lat")
                lon = item.get("lon")
                flag = item.get("flag", "📍")
                if lat is None or lon is None:
                    lookup = lookup_city(name)
                    if lookup:
                        lat, lon, _, flag = lookup
                    else:
                        continue
                resolved.append({"name": name.title(), "lat": float(lat), "lon": float(lon), "flag": flag})
            elif isinstance(item, str):
                lookup = lookup_city(item)
                if lookup:
                    lat, lon, cc, flag = lookup
                    resolved.append({"name": item.title(), "lat": lat, "lon": lon, "flag": flag})
                else:
                    logger.warning(f"Could not resolve city: {item}")
        return resolved

    def _compute_cache_hash(self, waypoints, vehicle, style, duration, res_x, res_y) -> str:
        s = json.dumps({"w": waypoints, "v": vehicle, "s": style, "d": duration, "x": res_x, "y": res_y}, sort_keys=True)
        return hashlib.md5(s.encode()).hexdigest()[:12]

    def render_route(
        self,
        cities: List[Union[str, Dict[str, Any]]],
        vehicle: str = "plane",
        style: str = "travel",
        duration_sec: float = 3.5,
        fps: int = 30,
        resolution: tuple = (1080, 1920),
        output_path: Optional[str] = None,
        force: bool = False
    ) -> Optional[Path]:
        """
        Renders a 3D animated route video traversing the specified cities.
        Returns Path to the resulting MP4 video.
        """
        if not self.is_available():
            logger.error("❌ Blender binary unavailable for 3D Map Route Engine.")
            return None

        waypoints = self._resolve_waypoints(cities)
        if len(waypoints) < 2:
            logger.error("❌ At least 2 valid cities required to render a route.")
            return None

        res_x, res_y = resolution
        cache_key = self._compute_cache_hash(waypoints, vehicle, style, duration_sec, res_x, res_y)

        if output_path:
            final_out = Path(output_path)
        else:
            final_out = self.cache_dir / f"route_{cache_key}.mp4"

        final_out.parent.mkdir(parents=True, exist_ok=True)

        if not force and final_out.exists() and final_out.stat().st_size > 1000:
            logger.info(f"⚡ [WorldMapRouteEngine] Route video loaded from cache: {final_out}")
            return final_out

        frames_dir = self.cache_dir / f"frames_{cache_key}"
        frames_dir.mkdir(parents=True, exist_ok=True)

        wp_json = json.dumps(waypoints)

        cmd = [
            self.blender_bin,
            "--background",
            "--python", str(_BLENDER_SCRIPT),
            "--",
            "--waypoints_json", wp_json,
            "--vehicle", vehicle,
            "--style", style,
            "--duration", str(duration_sec),
            "--fps", str(fps),
            "--res_x", str(res_x),
            "--res_y", str(res_y),
            "--out_dir", str(frames_dir)
        ]

        logger.info(f"🚀 [WorldMapRouteEngine] Rendering 3D Route: {' -> '.join(w['name'] for w in waypoints)} ({vehicle})...")
        try:
            res = subprocess.run(cmd, capture_output=True, text=True, check=True)
            frames = sorted(frames_dir.glob("frame_*.png"))
            if not frames:
                logger.error(f"❌ Blender render completed but no frames generated in {frames_dir}")
                return None

            # Encode frames into high-quality MP4 using FFmpeg
            ffmpeg_cmd = [
                "ffmpeg", "-y",
                "-framerate", str(fps),
                "-i", str(frames_dir / "frame_%04d.png"),
                "-c:v", "libx264",
                "-preset", "veryfast",
                "-crf", "18",
                "-pix_fmt", "yuv420p",
                str(final_out)
            ]
            subprocess.run(ffmpeg_cmd, capture_output=True, check=True)

            if not final_out.exists() or final_out.stat().st_size < 1000:
                logger.error("❌ FFmpeg failed to encode MP4 video from frames.")
                return None

            logger.info(f"✅ [WorldMapRouteEngine] Route animation rendered successfully: {final_out}")
            return final_out
        except subprocess.CalledProcessError as e:
            logger.error(f"❌ [WorldMapRouteEngine] Render failed: {e.stderr or e.stdout}")
            return None


if __name__ == "__main__":
    engine = WorldMapRouteEngine()
    test_cities = ["Amsterdam", "Brugge", "Paris", "Barcelona"]
    out = engine.render_route(test_cities, vehicle="plane", duration_sec=3.0)
    print("Test Route Result:", out)
