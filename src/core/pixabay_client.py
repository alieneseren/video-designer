"""
Pixabay API Client
==================
Direct Tier 1 stock video and photo acquisition with rate-limit exponential backoff,
User-Agent rotation, and orientation filtering.
"""

import logging
import os
from pathlib import Path
from typing import List, Optional

from core.media_candidate import MediaCandidate
from core.resilient_http import ResilientHttpClient

logger = logging.getLogger("PixabayClient")


class PixabayClient:
    VIDEO_URL = "https://pixabay.com/api/videos/"
    PHOTO_URL = "https://pixabay.com/api/"

    def __init__(self, api_key: Optional[str] = None):
        key = api_key or os.environ.get("PIXABAY_API_KEY", "").strip()
        if not key:
            try:
                from settings_manager import SettingsManager
                key = str(SettingsManager.get("pixabay_api_key", "")).strip()
            except Exception:
                pass
        self.api_key = key
        self.http = ResilientHttpClient(max_retries=3, base_backoff=1.2)

    def is_available(self) -> bool:
        """Returns True if a valid Pixabay API key is present."""
        return bool(self.api_key and len(self.api_key) > 5)

    def search_videos(
        self,
        query: str,
        orientation: str = "vertical",  # "vertical", "portrait", "horizontal", "landscape", "all"
        limit: int = 5,
        min_duration: float = 3.0
    ) -> List[MediaCandidate]:
        """
        Searches Pixabay for stock videos matching query.
        """
        if not self.is_available():
            logger.debug("[Pixabay] API key not configured; skipping Pixabay video search.")
            return []

        clean_q = " ".join(query.split()[:5])
        # Map orientation aliases
        pix_orient = "all"
        if orientation in ("vertical", "portrait"):
            pix_orient = "vertical"
        elif orientation in ("horizontal", "landscape"):
            pix_orient = "horizontal"

        params = {
            "key": self.api_key,
            "q": clean_q,
            "video_type": "film",
            "orientation": pix_orient,
            "safesearch": "true",
            "per_page": min(max(limit * 3, 10), 30)
        }

        data = self.http.request_json(self.VIDEO_URL, params=params)
        if not data or not data.get("hits"):
            return []

        candidates = []
        is_vertical = (pix_orient == "vertical")
        is_horizontal = (pix_orient == "horizontal")

        for h in data["hits"]:
            dur = float(h.get("duration", 0.0))
            if dur < min_duration:
                continue

            videos = h.get("videos", {})
            v_obj = videos.get("large") or videos.get("medium") or videos.get("small")
            if not v_obj or not v_obj.get("url"):
                continue

            w = int(v_obj.get("width", 1920))
            height = int(v_obj.get("height", 1080))

            if is_vertical and w > height:
                continue
            if is_horizontal and height > w:
                continue

            candidates.append(MediaCandidate(
                id=str(h.get("id")),
                source="pixabay",
                media_type="video",
                url=v_obj.get("url"),
                width=w,
                height=height,
                duration=dur,
                title=f"Pixabay video {h.get('id')}",
                tags=h.get("tags", clean_q),
                license="pixabay",
                author=h.get("user", "Pixabay Contributor"),
                metadata={"page_url": h.get("pageURL")}
            ))
            if len(candidates) >= limit:
                break

        return candidates

    def search_photos(
        self,
        query: str,
        orientation: str = "vertical",
        limit: int = 5
    ) -> List[MediaCandidate]:
        """
        Searches Pixabay for stock photos matching query.
        """
        if not self.is_available():
            return []

        clean_q = " ".join(query.split()[:5])
        pix_orient = "all"
        if orientation in ("vertical", "portrait"):
            pix_orient = "vertical"
        elif orientation in ("horizontal", "landscape"):
            pix_orient = "horizontal"

        params = {
            "key": self.api_key,
            "q": clean_q,
            "image_type": "photo",
            "orientation": pix_orient,
            "safesearch": "true",
            "per_page": min(max(limit * 2, 5), 25)
        }

        data = self.http.request_json(self.PHOTO_URL, params=params)
        if not data or not data.get("hits"):
            return []

        candidates = []
        for h in data["hits"]:
            img_url = h.get("largeImageURL") or h.get("webformatURL")
            if not img_url:
                continue

            candidates.append(MediaCandidate(
                id=str(h.get("id")),
                source="pixabay",
                media_type="image",
                url=img_url,
                width=int(h.get("imageWidth", 1080)),
                height=int(h.get("imageHeight", 1920)),
                duration=0.0,
                title=f"Pixabay photo {h.get('id')}",
                tags=h.get("tags", clean_q),
                license="pixabay",
                author=h.get("user", "Pixabay Contributor"),
                metadata={"page_url": h.get("pageURL")}
            ))
            if len(candidates) >= limit:
                break

        return candidates
