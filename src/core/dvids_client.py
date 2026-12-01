"""
DVIDS Hub API Client (Defense Visual Information Distribution Service)
======================================================================
Tier 2 Open Government Media fetcher for public domain military, aviation,
naval, aerospace, and defense news footage under 17 U.S.C. § 105.
"""

import logging
import os
from pathlib import Path
from typing import List, Optional, Dict, Any

from core.media_candidate import MediaCandidate
from core.resilient_http import ResilientHttpClient

logger = logging.getLogger("DvidsClient")


class DvidsClient:
    BASE_URL = "https://api.dvidshub.net"

    def __init__(self, api_key: Optional[str] = None):
        key = api_key or os.environ.get("DVIDS_API_KEY", "").strip()
        if not key:
            try:
                from settings_manager import SettingsManager
                key = str(SettingsManager.get("dvids_api_key", "")).strip()
            except Exception:
                pass
        self.api_key = key
        self.http = ResilientHttpClient(max_retries=2, base_backoff=1.0)

    def is_available(self) -> bool:
        """Returns True if a DVIDS API key is configured."""
        return bool(self.api_key and len(self.api_key) > 5)

    def search_media(
        self,
        query: str,
        media_type: str = "video",
        max_results: int = 5,
        limit: Optional[int] = None,
        branch: Optional[str] = None
    ) -> List[MediaCandidate]:
        """
        Queries DVIDS Hub search endpoint for videos or images.
        Satisfies SCOPE.md interface contract: search_media(query, media_type, max_results).
        """
        if not self.is_available():
            logger.debug("[DVIDS] API key not configured; skipping DVIDS media search.")
            return []

        eff_limit = limit if limit is not None else max_results
        clean_q = " ".join(query.split()[:5])
        params: Dict[str, Any] = {
            "api_key": self.api_key,
            "q": clean_q,
            "type": media_type,
            "max_results": min(max(eff_limit * 2, 5), 25)
        }
        if branch:
            params["branch"] = branch

        data = self.http.request_json(f"{self.BASE_URL}/search", params=params)
        if not data or not data.get("results"):
            return []

        candidates: List[MediaCandidate] = []
        for r in data["results"]:
            vid_id = r.get("id")
            if not vid_id:
                continue

            # Fetch asset details to obtain direct MP4 stream or image file URL
            asset_data = self.http.request_json(
                f"{self.BASE_URL}/asset",
                params={"api_key": self.api_key, "id": vid_id}
            )
            files = asset_data.get("files", []) if asset_data else []

            if media_type == "video":
                mp4s = [
                    f for f in files
                    if isinstance(f, dict) and (f.get("type") == "mp4" or str(f.get("src", "")).endswith(".mp4"))
                ]
                if not mp4s:
                    continue

                chosen = sorted(mp4s, key=lambda f: f.get("width", 0), reverse=True)[0]
                stream_url = chosen.get("src") or chosen.get("url")
                if not stream_url:
                    continue

                candidates.append(MediaCandidate(
                    id=str(vid_id),
                    source="dvids",
                    media_type="video",
                    url=stream_url,
                    width=int(chosen.get("width", 1920)),
                    height=int(chosen.get("height", 1080)),
                    duration=float(r.get("duration", 10.0)),
                    title=r.get("title", f"DVIDS video {vid_id}"),
                    tags=r.get("category", clean_q),
                    license="public_domain",
                    author=f"{r.get('author', 'DoD')} ({r.get('branch', 'US Military')})",
                    metadata={"asset_id": vid_id}
                ))

            else:  # image
                imgs = [
                    f for f in files
                    if isinstance(f, dict) and (f.get("type") in ("jpg", "png") or str(f.get("src", "")).endswith((".jpg", ".png")))
                ]
                if not imgs:
                    continue
                chosen = sorted(imgs, key=lambda f: f.get("width", 0), reverse=True)[0]
                img_url = chosen.get("src") or chosen.get("url")
                if not img_url:
                    continue

                candidates.append(MediaCandidate(
                    id=str(vid_id),
                    source="dvids",
                    media_type="image",
                    url=img_url,
                    width=int(chosen.get("width", 1920)),
                    height=int(chosen.get("height", 1080)),
                    duration=0.0,
                    title=r.get("title", f"DVIDS image {vid_id}"),
                    tags=r.get("category", clean_q),
                    license="public_domain",
                    author=f"{r.get('author', 'DoD')} ({r.get('branch', 'US Military')})",
                    metadata={"asset_id": vid_id}
                ))

            if len(candidates) >= max_results:
                break

        return candidates

    def search_videos(self, query: str, branch: Optional[str] = None, limit: int = 5) -> List[MediaCandidate]:
        """Convenience method matching search_videos pattern."""
        return self.search_media(query=query, media_type="video", max_results=limit, branch=branch)
