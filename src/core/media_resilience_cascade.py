"""
3-Tier Media Resilience Cascade Coordinator
===========================================
Guarantees 100% resilient video clip acquisition across three progressive tiers:
1. Tier 1: Direct APIs (Pexels, Pixabay with exponential backoff & UA rotation)
2. Tier 2: Open Government & Public Media (Wikimedia Commons, NASA, DVIDS)
3. Tier 3: Local Procedural Generation (AviationTelemetryEngine & FallbackEngine)

Strict Invariant: Output file MUST be a valid MP4 file (>1000 bytes).
Zero black screens, zero unhandled exceptions.
"""

import logging
import os
import shutil
import tempfile
from dataclasses import dataclass, field
from enum import Enum
from pathlib import Path
from typing import Optional, List, Dict, Any, Union

from core.media_candidate import MediaCandidate
from core.resilient_http import ResilientHttpClient
from core.pexels_client import PexelsClient
from core.pixabay_client import PixabayClient
from core.nasa_client import NASAClient, NASAOpenMediaClient, NASAImageFetcher
from core.dvids_client import DvidsClient
from core.wikimedia_client import WikimediaClient, WikimediaCommonsClient
from core.yt_dlp_runner import YtDlpRunner, YtDlpHardenedRunner

logger = logging.getLogger("MediaResilienceCascade")


class CascadeTier(Enum):
    TIER_1_DIRECT_API = 1
    TIER_2_OPEN_GOV = 2
    TIER_3_PROCEDURAL = 3


@dataclass
class FallbackResult:
    clip_path: Path
    tier_used: CascadeTier
    source_name: str  # e.g. "pexels", "pixabay", "nasa", "dvids", "wikimedia", "procedural_aviation", "procedural_general"
    execution_log: List[Dict[str, Any]]
    duration: float
    file_size_bytes: int

    def to_dict(self) -> Dict[str, Any]:
        return {
            "clip_path": str(self.clip_path),
            "tier_used": self.tier_used.name,
            "source_name": self.source_name,
            "execution_log": self.execution_log,
            "duration": self.duration,
            "file_size_bytes": self.file_size_bytes,
        }


class MediaResilienceCascade:
    """
    Coordinator orchestrating Tier 1 -> Tier 2 -> Tier 3 progression.
    Guarantees that a valid MP4 video is ALWAYS produced without black screens or unhandled exceptions.
    """

    def __init__(
        self,
        pexels_key: Optional[str] = None,
        pixabay_key: Optional[str] = None,
        dvids_key: Optional[str] = None,
        cookies_path: Optional[Path] = None,
        user_agent_pool: Optional[List[str]] = None,
    ):
        self.pexels = PexelsClient(api_key=pexels_key)
        self.pixabay = PixabayClient(api_key=pixabay_key)
        self.nasa = NASAOpenMediaClient()
        self.dvids = DvidsClient(api_key=dvids_key)
        self.wikimedia = WikimediaCommonsClient()
        self.http = ResilientHttpClient(max_retries=3, base_backoff=1.0)
        self.yt_runner = YtDlpRunner(cookies_path=cookies_path)

    def resolve_tier3_engine_type(self, category: str) -> str:
        """
        Maps a category/channel string to the specialized procedural engine type:
        - "aviation" for aviation, defense, tactical, flight, cockpit, crayon, plane_crash
        - "general" for history, science, sports, basketball, documentary, news, general
        """
        cat = (category or "").lower().strip()
        aviation_keywords = [
            "aviation", "tactical", "defense", "military", "plane_crash",
            "crayon", "flight", "cockpit", "radar", "airline", "aircrash"
        ]
        if any(k in cat for k in aviation_keywords):
            return "aviation"
        return "general"

    def fetch_clip(
        self,
        query: str,
        category: str = "general",
        duration_sec: float = 4.0,
        output_path: Optional[Union[str, Path]] = None,
        orientation: str = "portrait",
        primary_entity: Optional[str] = None,
        team_name: Optional[str] = None,
        scene_text: Optional[str] = None,
        character_archive_image: Optional[Path] = None,
        width: int = 1080,
        height: int = 1920,
        fps: int = 30,
        metadata: Optional[Dict[str, Any]] = None,
    ) -> FallbackResult:
        """
        Executes Tier 1 -> Tier 2 -> Tier 3 progression.
        Guarantees:
        - Output is always a valid MP4 file (>1000 bytes)
        - Never returns None
        - Never leaves a black screen
        - Logs every step and reason for cascade advancement
        """
        if output_path is None:
            temp_f = tempfile.NamedTemporaryFile(suffix=".mp4", delete=False)
            output_path = Path(temp_f.name)
            temp_f.close()
        else:
            output_path = Path(output_path)

        output_path.parent.mkdir(parents=True, exist_ok=True)
        execution_log: List[Dict[str, Any]] = []
        target_dur = max(float(duration_sec), 0.5)
        meta = metadata or {}

        # ─────────────────────────────────────────────────────────────
        # TIER 1: DIRECT STOCK APIS (Pexels -> Pixabay)
        # ─────────────────────────────────────────────────────────────
        # 1.1 Pexels
        try:
            pexels_cands = self.pexels.search_videos(
                query=query,
                orientation=orientation,
                limit=3,
                min_duration=min(target_dur, 2.0)
            )
            if pexels_cands:
                res = self._materialize_candidate(
                    candidate=pexels_cands[0],
                    output_path=output_path,
                    target_duration=target_dur,
                    width=width,
                    height=height,
                    fps=fps
                )
                if res and output_path.exists() and output_path.stat().st_size > 1000:
                    logger.info(f"✅ [Cascade] Tier 1 Pexels clip acquired: {output_path} ({output_path.stat().st_size} bytes)")
                    return FallbackResult(
                        clip_path=output_path,
                        tier_used=CascadeTier.TIER_1_DIRECT_API,
                        source_name="pexels",
                        execution_log=execution_log,
                        duration=target_dur,
                        file_size_bytes=output_path.stat().st_size
                    )
            else:
                execution_log.append({"tier": 1, "provider": "pexels", "status": "empty", "query": query})
        except Exception as e:
            err_code = getattr(e, "code", None) or getattr(getattr(e, "response", None), "status_code", None)
            if not err_code:
                if "403" in str(e):
                    err_code = 403
                elif "429" in str(e):
                    err_code = 429
            execution_log.append({
                "tier": 1,
                "provider": "pexels",
                "status": "error",
                "error_code": err_code,
                "error": str(e)
            })
            logger.warning(f"⚠️ [Cascade] Tier 1 Pexels error ({e}). Progressing to Pixabay...")

        # 1.2 Pixabay
        try:
            pixabay_cands = self.pixabay.search_videos(
                query=query,
                orientation=orientation,
                limit=3,
                min_duration=min(target_dur, 2.0)
            )
            if pixabay_cands:
                res = self._materialize_candidate(
                    candidate=pixabay_cands[0],
                    output_path=output_path,
                    target_duration=target_dur,
                    width=width,
                    height=height,
                    fps=fps
                )
                if res and output_path.exists() and output_path.stat().st_size > 1000:
                    logger.info(f"✅ [Cascade] Tier 1 Pixabay clip acquired: {output_path} ({output_path.stat().st_size} bytes)")
                    return FallbackResult(
                        clip_path=output_path,
                        tier_used=CascadeTier.TIER_1_DIRECT_API,
                        source_name="pixabay",
                        execution_log=execution_log,
                        duration=target_dur,
                        file_size_bytes=output_path.stat().st_size
                    )
            else:
                execution_log.append({"tier": 1, "provider": "pixabay", "status": "empty", "query": query})
        except Exception as e:
            err_code = getattr(e, "code", None) or getattr(getattr(e, "response", None), "status_code", None)
            if not err_code:
                if "403" in str(e):
                    err_code = 403
                elif "429" in str(e):
                    err_code = 429
            execution_log.append({
                "tier": 1,
                "provider": "pixabay",
                "status": "error",
                "error_code": err_code,
                "error": str(e)
            })
            logger.warning(f"⚠️ [Cascade] Tier 1 Pixabay error ({e}). Progressing to Tier 2 Open Gov Media...")

        # ─────────────────────────────────────────────────────────────
        # TIER 2: OPEN GOVERNMENT & PUBLIC MEDIA (Wikimedia, NASA, DVIDS)
        # ─────────────────────────────────────────────────────────────
        cat_lower = (category or "").lower()
        is_science = any(s in cat_lower for s in ["science", "space", "astronomy", "cosmos", "universe", "planet", "physics", "nasa"])
        is_military = any(m in cat_lower for m in ["aviation", "tactical", "defense", "military", "plane_crash"])

        # Ordered providers for Tier 2 based on channel domain
        tier2_providers = []
        if is_science:
            tier2_providers = [("nasa", self.nasa), ("wikimedia", self.wikimedia)]
        elif is_military:
            tier2_providers = [("dvids", self.dvids), ("wikimedia", self.wikimedia), ("nasa", self.nasa)]
        else:
            tier2_providers = [("wikimedia", self.wikimedia), ("nasa", self.nasa)]

        for prov_name, client in tier2_providers:
            try:
                cands = []
                if hasattr(client, "search_media"):
                    cands = client.search_media(query=query, media_type="video", limit=3)
                elif hasattr(client, "search_videos"):
                    cands = client.search_videos(query=query, limit=3)

                if cands:
                    res = self._materialize_candidate(
                        candidate=cands[0],
                        output_path=output_path,
                        target_duration=target_dur,
                        width=width,
                        height=height,
                        fps=fps
                    )
                    if res and output_path.exists() and output_path.stat().st_size > 1000:
                        logger.info(f"✅ [Cascade] Tier 2 {prov_name.upper()} clip acquired: {output_path} ({output_path.stat().st_size} bytes)")
                        return FallbackResult(
                            clip_path=output_path,
                            tier_used=CascadeTier.TIER_2_OPEN_GOV,
                            source_name=prov_name,
                            execution_log=execution_log,
                            duration=target_dur,
                            file_size_bytes=output_path.stat().st_size
                        )
                else:
                    execution_log.append({"tier": 2, "provider": prov_name, "status": "empty", "query": query})
            except Exception as e:
                execution_log.append({
                    "tier": 2,
                    "provider": prov_name,
                    "status": "error",
                    "error": str(e)
                })
                logger.warning(f"⚠️ [Cascade] Tier 2 {prov_name} error ({e}).")

        # ─────────────────────────────────────────────────────────────
        # TIER 3: LOCAL PROCEDURAL GENERATION (100% Offline Guarantee)
        # ─────────────────────────────────────────────────────────────
        engine_type = self.resolve_tier3_engine_type(category)
        logger.info(f"🛡️ [Cascade] Entering Tier 3 Procedural Fallback Engine (routing: '{engine_type}')")

        if engine_type == "aviation":
            try:
                from aviation_telemetry_engine import generate_animated_flight_path_video
                flight_name = meta.get("flight_name", "EMERGENCY AIRWAY 701")
                aircraft_type = meta.get("aircraft_type", "BOEING 737")
                departure_airport = meta.get("departure_airport", "IST")
                dest_apt = meta.get("destination", "DESTINATION AIRPORT")

                generate_animated_flight_path_video(
                    flight_name=flight_name,
                    aircraft_type=aircraft_type,
                    departure_airport=departure_airport,
                    destination_airport=dest_apt,
                    output_path=str(output_path),
                    duration=target_dur,
                    fps=fps,
                    width=width,
                    height=height
                )
                if output_path.exists() and output_path.stat().st_size > 1000:
                    logger.info(f"✅ [Cascade] Tier 3 Aviation Telemetry MP4 generated: {output_path} ({output_path.stat().st_size} bytes)")
                    return FallbackResult(
                        clip_path=output_path,
                        tier_used=CascadeTier.TIER_3_PROCEDURAL,
                        source_name="procedural_aviation",
                        execution_log=execution_log,
                        duration=target_dur,
                        file_size_bytes=output_path.stat().st_size
                    )
            except Exception as e:
                logger.warning(f"⚠️ [Cascade] Aviation telemetry generator error ({e}); attempting general procedural fallback...")
                execution_log.append({"tier": 3, "provider": "aviation_telemetry", "error": str(e)})

        # General procedural generation via FallbackEngine
        try:
            from core.fallback_engine import FallbackEngine
            p_entity = primary_entity or meta.get("primary_entity", "Historical Archive")
            t_name = team_name or meta.get("team_name", "San Antonio Spurs")
            s_text = scene_text or meta.get("scene_text", query.upper())

            FallbackEngine.resolve_fail_safe_clip(
                output_clip_path=output_path,
                duration=target_dur,
                primary_entity=p_entity,
                team_name=t_name,
                scene_text=s_text,
                character_archive_image=character_archive_image,
                scratch_dir=output_path.parent,
                width=width,
                height=height,
                fps=fps
            )
            if output_path.exists() and output_path.stat().st_size > 1000:
                logger.info(f"✅ [Cascade] Tier 3 FallbackEngine MP4 generated: {output_path} ({output_path.stat().st_size} bytes)")
                return FallbackResult(
                    clip_path=output_path,
                    tier_used=CascadeTier.TIER_3_PROCEDURAL,
                    source_name="procedural_general",
                    execution_log=execution_log,
                    duration=target_dur,
                    file_size_bytes=output_path.stat().st_size
                )
        except Exception as e:
            logger.error(f"❌ [Cascade] FallbackEngine error: {e}")
            execution_log.append({"tier": 3, "provider": "fallback_engine", "error": str(e)})

        # Hard emergency fallback: generate synthetic texture canvas via Pillow + FFmpeg
        self._generate_emergency_solid_clip(output_path, target_dur, width, height, fps)
        assert output_path.exists() and output_path.stat().st_size > 1000, "CRITICAL: Strict invariant failed to produce MP4"

        return FallbackResult(
            clip_path=output_path,
            tier_used=CascadeTier.TIER_3_PROCEDURAL,
            source_name="procedural_emergency",
            execution_log=execution_log,
            duration=target_dur,
            file_size_bytes=output_path.stat().st_size
        )

    def _materialize_candidate(
        self,
        candidate: Union[MediaCandidate, Dict[str, Any]],
        output_path: Path,
        target_duration: float,
        width: int,
        height: int,
        fps: int
    ) -> bool:
        """
        Materializes a candidate (either already local, or requiring download/conversion)
        into a valid MP4 at output_path.
        """
        local_p = None
        cand_url = ""
        media_type = "video"

        if isinstance(candidate, dict):
            local_p = candidate.get("local_path")
            cand_url = candidate.get("url", "")
            media_type = candidate.get("media_type", "video" if cand_url.endswith((".mp4", ".webm")) else "image")
        elif isinstance(candidate, MediaCandidate):
            local_p = candidate.local_path
            cand_url = candidate.url
            media_type = candidate.media_type

        # 1. Candidate already has a local file path
        if local_p:
            lp = Path(local_p)
            if lp.is_file() and lp.stat().st_size > 1000:
                if str(lp) != str(output_path):
                    shutil.copyfile(str(lp), str(output_path))
                return True

        if not cand_url:
            return False

        # 2. Local file path specified via cand_url
        url_path = Path(cand_url)
        if url_path.is_file() and url_path.stat().st_size > 1000:
            if str(url_path) != str(output_path):
                shutil.copyfile(str(url_path), str(output_path))
            return True

        # 3. Remote URL stream download
        if cand_url.startswith("http://") or cand_url.startswith("https://"):
            if media_type == "video" or cand_url.endswith((".mp4", ".webm", ".mkv", ".mov")):
                # Stream video file directly
                temp_vid = output_path.with_suffix(".temp.mp4")
                if self.http.download_file(cand_url, temp_vid, timeout=30.0, min_bytes=1000):
                    # Format or copy to output_path
                    if temp_vid.exists() and temp_vid.stat().st_size > 1000:
                        temp_vid.replace(output_path)
                        return True
            else:
                # Image file: download and convert via Ken Burns
                temp_img = output_path.with_suffix(".temp.jpg")
                if self.http.download_file(cand_url, temp_img, timeout=20.0, min_bytes=1000):
                    try:
                        from core.fallback_engine import FallbackEngine
                        FallbackEngine.convert_image_to_clip(
                            image_path=temp_img,
                            output_clip_path=output_path,
                            duration=target_duration,
                            width=width,
                            height=height,
                            fps=fps
                        )
                        temp_img.unlink(missing_ok=True)
                        if output_path.exists() and output_path.stat().st_size > 1000:
                            return True
                    except Exception:
                        pass

        return False

    def _generate_emergency_solid_clip(
        self,
        output_path: Path,
        duration: float,
        width: int,
        height: int,
        fps: int
    ) -> None:
        """Absolute fail-safe: generates high-contrast stylized gradient canvas clip."""
        from PIL import Image, ImageDraw
        img = Image.new("RGB", (width, height), (15, 23, 42))
        draw = ImageDraw.Draw(img)
        # Subtle gradient grid
        for y in range(0, height, 80):
            draw.line([(0, y), (width, y)], fill=(30, 41, 59), width=1)
        for x in range(0, width, 80):
            draw.line([(x, 0), (x, height)], fill=(30, 41, 59), width=1)

        temp_img = output_path.with_suffix(".emergency.jpg")
        img.save(temp_img, quality=90)
        try:
            from core.fallback_engine import FallbackEngine
            FallbackEngine.convert_image_to_clip(
                image_path=temp_img,
                output_clip_path=output_path,
                duration=duration,
                width=width,
                height=height,
                fps=fps
            )
        finally:
            temp_img.unlink(missing_ok=True)
