"""
Wikimedia Commons API Client
============================
Tier 2 Open Media fetcher utilizing MediaWiki API and Wikimedia Global CDN.
Complies with MediaWiki User-Agent guidelines and extracts licensing metadata.
"""

import logging
from typing import List, Optional, Dict, Any

from core.media_candidate import MediaCandidate
from core.resilient_http import ResilientHttpClient

logger = logging.getLogger("WikimediaClient")

WIKIMEDIA_USER_AGENT = "VideoDesignerResilienceBot/3.2 (https://github.com/alienes/yt-oto-video; contact: bot@yt-oto-video.internal) Python-requests"


class WikimediaClient:
    API_URL = "https://commons.wikimedia.org/w/api.php"

    def __init__(self, user_agent: Optional[str] = None):
        self.user_agent = user_agent or WIKIMEDIA_USER_AGENT
        self.http = ResilientHttpClient(max_retries=2, base_backoff=1.2)

    def is_available(self) -> bool:
        """Wikimedia Commons is publicly accessible with compliant User-Agent."""
        return True

    def search_media(
        self,
        query: str,
        media_type: str = "image",
        limit: int = 5
    ) -> List[MediaCandidate]:
        """
        Searches Wikimedia Commons using MediaWiki generator search and returns MediaCandidate list.
        """
        clean_q = " ".join(query.split()[:5])
        headers = {"User-Agent": self.user_agent}

        params = {
            "action": "query",
            "generator": "search",
            "gsrsearch": clean_q,
            "gsrnamespace": "6",  # File: namespace
            "gsrlimit": min(max(limit * 2, 5), 20),
            "prop": "imageinfo",
            "iiprop": "url|size|mime|extmetadata",
            "iiurlwidth": "1920",
            "format": "json"
        }

        data = self.http.request_json(self.API_URL, headers=headers, params=params)
        if not data or not data.get("query", {}).get("pages"):
            return []

        pages = data["query"]["pages"]
        candidates: List[MediaCandidate] = []

        for _, page in pages.items():
            imageinfo = page.get("imageinfo")
            if not imageinfo:
                continue

            info = imageinfo[0]
            mime = info.get("mime", "").lower()
            url = info.get("thumburl") or info.get("url")
            if not url:
                continue

            # Filter out SVG or audio files
            if "svg" in mime or "audio" in mime or "ogg" in mime:
                continue

            # Determine actual media kind
            is_video = "video" in mime or url.endswith((".webm", ".mp4", ".ogv"))
            actual_type = "video" if is_video else "image"

            if media_type == "video" and not is_video:
                # If specifically requested video, skip non-videos
                continue

            meta = info.get("extmetadata", {})
            license_short = meta.get("LicenseShortName", {}).get("value", "CC-BY-SA")
            author = meta.get("Artist", {}).get("value", "Wikimedia Contributor")
            title = page.get("title", f"Wikimedia File {page.get('pageid')}")

            candidates.append(MediaCandidate(
                id=str(page.get("pageid", len(candidates))),
                source="wikimedia",
                media_type=actual_type,
                url=url,
                width=int(info.get("thumbwidth", info.get("width", 1920))),
                height=int(info.get("thumbheight", info.get("height", 1080))),
                duration=float(info.get("duration", 0.0 if not is_video else 5.0)),
                title=title,
                tags=clean_q,
                license=str(license_short),
                author=str(author)[:100],
                metadata={"canonical_title": page.get("title"), "description_url": info.get("descriptionurl")}
            ))

            if len(candidates) >= limit:
                break

        return candidates

    def search_photos(self, query: str, limit: int = 5) -> List[MediaCandidate]:
        """Searches for high-resolution images/photos on Wikimedia Commons."""
        return self.search_media(query=query, media_type="image", limit=limit)

    def search_videos(self, query: str, limit: int = 5) -> List[MediaCandidate]:
        """Searches for videos on Wikimedia Commons."""
        return self.search_media(query=query, media_type="video", limit=limit)


# Class alias for cascade / test compatibility
WikimediaCommonsClient = WikimediaClient
