"""
Pexels API Client
=================
Direct Tier 1 stock video and photo acquisition with portrait (1080x1920)
and landscape (1920x1080) orientation support.
"""

import logging
import os
from pathlib import Path
from typing import List, Optional

from core.media_candidate import MediaCandidate
from core.resilient_http import ResilientHttpClient

logger = logging.getLogger("PexelsClient")


class PexelsClient:
    VIDEO_SEARCH_URL = "https://api.pexels.com/v1/videos/search"
    PHOTO_SEARCH_URL = "https://api.pexels.com/v1/search"

    def __init__(self, api_key: Optional[str] = None):
        key = api_key or os.environ.get("PEXELS_API_KEY", "").strip()
        if not key:
            try:
                from settings_manager import SettingsManager
                key = str(SettingsManager.get("pexels_api_key", "")).strip()
            except Exception:
                pass
        self.api_key = key
        self.http = ResilientHttpClient(max_retries=3, base_backoff=1.0)

    def is_available(self) -> bool:
        """Returns True if a valid Pexels API key is present."""
        return bool(self.api_key and len(self.api_key) > 10)

    def search_videos(
        self,
        query: str,
        orientation: str = "portrait",  # "portrait" (9:16) or "landscape" (16:9)
        limit: int = 5,
        min_duration: float = 3.0
    ) -> List[MediaCandidate]:
        """
        Searches Pexels for videos matching query with specific orientation and duration.
        Returns list of MediaCandidate instances.
        """
        if not self.is_available():
            logger.debug("[Pexels] API key not configured; skipping Pexels video search.")
            return []

        clean_q = " ".join(query.split()[:5])
        headers = {"Authorization": self.api_key}
        params = {
            "query": clean_q,
            "orientation": orientation if orientation in ("portrait", "landscape") else "portrait",
            "per_page": min(max(limit * 3, 10), 30),
            "size": "medium"
        }

        data = self.http.request_json(self.VIDEO_SEARCH_URL, headers=headers, params=params)
        if not data or not data.get("videos"):
            return []

        candidates = []
        is_portrait = (orientation == "portrait")

        for v in data["videos"]:
            dur = float(v.get("duration", 0.0))
            if dur < min_duration:
                continue

            video_files = v.get("video_files", [])
            mp4s = [f for f in video_files if f.get("file_type") == "video/mp4" and f.get("link")]
            if not mp4s:
                continue

            if is_portrait:
                matched = [f for f in mp4s if f.get("height", 0) >= f.get("width", 0)]
                chosen = sorted(matched, key=lambda f: abs(f.get("height", 0) - 1920))[0] if matched else mp4s[0]
            else:
                matched = [f for f in mp4s if f.get("width", 0) >= f.get("height", 0)]
                chosen = sorted(matched, key=lambda f: abs(f.get("width", 0) - 1920))[0] if matched else mp4s[0]

            stream_url = chosen.get("link")
            if not stream_url:
                continue

            candidates.append(MediaCandidate(
                id=str(v.get("id")),
                source="pexels",
                media_type="video",
                url=stream_url,
                width=chosen.get("width", 1080 if is_portrait else 1920),
                height=chosen.get("height", 1920 if is_portrait else 1080),
                duration=dur,
                title=f"Pexels video {v.get('id')}",
                tags=clean_q,
                license="pexels",
                author=v.get("user", {}).get("name", "Pexels Creator"),
                metadata={"video_url": v.get("url")}
            ))
            if len(candidates) >= limit:
                break

        return candidates

    def search_photos(
        self,
        query: str,
        orientation: str = "portrait",
        limit: int = 5
    ) -> List[MediaCandidate]:
        """
        Searches Pexels for high-resolution photos matching query.
        """
        if not self.is_available():
            return []

        clean_q = " ".join(query.split()[:5])
        headers = {"Authorization": self.api_key}
        params = {
            "query": clean_q,
            "orientation": orientation if orientation in ("portrait", "landscape") else "portrait",
            "per_page": min(max(limit * 2, 5), 20)
        }

        data = self.http.request_json(self.PHOTO_SEARCH_URL, headers=headers, params=params)
        if not data or not data.get("photos"):
            return []

        candidates = []
        for p in data["photos"]:
            srcs = p.get("src", {})
            img_url = srcs.get("large2x") or srcs.get("large") or srcs.get("original")
            if not img_url:
                continue

            candidates.append(MediaCandidate(
                id=str(p.get("id")),
                source="pexels",
                media_type="image",
                url=img_url,
                width=p.get("width", 1080),
                height=p.get("height", 1920),
                duration=0.0,
                title=p.get("alt", f"Pexels photo {p.get('id')}"),
                tags=clean_q,
                license="pexels",
                author=p.get("photographer", "Pexels Photographer"),
                metadata={"photo_url": p.get("url")}
            ))
            if len(candidates) >= limit:
                break

        return candidates
