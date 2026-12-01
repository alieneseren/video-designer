"""
NASA Image & Video Library API Client
=====================================
Tier 2 Open Government Media fetcher targeting images-api.nasa.gov.
Completely unblocked on datacenter/VPS IPs with no API key requirement.
Includes NASA ownership filters and web-optimized stream prioritization.
"""

import logging
from pathlib import Path
from typing import List, Optional, Dict, Any, Union

import requests
from core.media_candidate import MediaCandidate
from core.resilient_http import ResilientHttpClient

logger = logging.getLogger("NASAClient")


class NASAClient:
    BASE_URL = "https://images-api.nasa.gov"
    APOD_URL = "https://api.nasa.gov/planetary/apod"

    def __init__(self, api_key: str = "DEMO_KEY"):
        self.api_key = api_key
        self.http = ResilientHttpClient(max_retries=2, base_backoff=1.0)

    def is_available(self) -> bool:
        """NASA API requires no authorization key and is publicly accessible."""
        return True

    def is_nasa_owned(self, item: dict) -> bool:
        """
        Filters non-NASA agencies (ESA, JAXA, SpaceX) and corporate/office photos.
        Preserves authentic space, aeronautics, and astronomical media.
        """
        data_list = item.get("data", [])
        if not data_list:
            return False
        data = data_list[0]

        center = data.get("center", "").upper()
        secondary_creator = data.get("secondary_creator", "").upper()
        photographer = data.get("photographer", "").upper()
        description = data.get("description", "").upper()
        title = data.get("title", "").upper()

        exclude_identifiers = {
            "ESA", "EUROPEAN SPACE AGENCY", "JAXA", "JAPAN AEROSPACE", "SPACEX", "JAPANESE AEROSPACE"
        }
        for ex_ident in exclude_identifiers:
            if (
                ex_ident in center or
                ex_ident in secondary_creator or
                ex_ident in photographer or
                ex_ident in description or
                ex_ident in title
            ):
                return False

        office_keywords = {
            "BUILDING", "OFFICE", "HEADQUARTERS", "HQ", "CONFERENCE",
            "CLASSROOM", "FACILITY", "EXTERIOR", "AUDITORIUM",
            "MUSEUM", "EXHIBIT", "PRESS BRIEFING", "BRIEFING",
            "RIBBON CUTTING", "CEREMONY", "ADMINISTRATION", "ADMINISTRATIVE",
            "HALLWAY", "LOBBY", "PORTRAIT", "EMPLOYEE", "STAFF",
            "SHAKING HANDS", "GROUP PHOTO", "AWARDS", "AWARD", "PRESS CONFERENCE",
            "LOGO", "BUMPER", "IDENT", "MEATBALL", "WORM LOGO", "TITLE CARD", "CREDITS", "NASA LOGO"
        }
        for off_key in office_keywords:
            if (
                off_key in title or
                off_key in description or
                any(off_key in str(kw).upper() for kw in data.get("keywords", []))
            ):
                return False

        return True

    def search_media(
        self,
        query: str,
        media_type: str = "video",
        limit: int = 5
    ) -> List[MediaCandidate]:
        """
        Queries NASA Image and Video Library and returns MediaCandidate list.
        """
        clean_q = " ".join(query.split()[:5])
        candidates: List[MediaCandidate] = []
        try:
            params = {"q": clean_q, "media_type": media_type}
            r = requests.get(f"{self.BASE_URL}/search", params=params, timeout=10)
            if r.status_code != 200:
                return []
            items = r.json().get("collection", {}).get("items", [])

            for item in items:
                if not self.is_nasa_owned(item):
                    continue

                data_list = item.get("data", [{}])
                data = data_list[0] if data_list else {}
                title = data.get("title", "")
                nasa_id = data.get("nasa_id", "")
                keywords = data.get("keywords", [])

                if media_type == "video":
                    href = item.get("href")
                    if not href:
                        continue
                    try:
                        res_files = requests.get(href, timeout=5).json()
                    except Exception:
                        continue

                    mp4s = [f for f in res_files if isinstance(f, str) and (
                        f.endswith("orig.mp4") or f.endswith("~large.mp4") or f.endswith("~medium.mp4") or f.endswith(".mp4")
                    )]
                    if not mp4s:
                        continue

                    chosen = None
                    for suffix in ["~medium.mp4", "~large.mp4", "~mobile.mp4"]:
                        match = [link for link in mp4s if link.endswith(suffix)]
                        if match:
                            chosen = match[0]
                            break
                    if not chosen:
                        chosen = mp4s[0]

                    candidates.append(MediaCandidate(
                        id=str(nasa_id or len(candidates)),
                        source="nasa",
                        media_type="video",
                        url=chosen,
                        width=1920,
                        height=1080,
                        duration=10.0,
                        title=title,
                        tags=", ".join(keywords),
                        license="public_domain",
                        author=data.get("center", "NASA"),
                        metadata={"href": href, "nasa_id": nasa_id}
                    ))

                else:  # image
                    links = item.get("links", [])
                    if not links:
                        continue
                    img_url = links[0].get("href")
                    if not img_url:
                        continue

                    candidates.append(MediaCandidate(
                        id=str(nasa_id or len(candidates)),
                        source="nasa",
                        media_type="image",
                        url=img_url,
                        width=1920,
                        height=1080,
                        duration=0.0,
                        title=title,
                        tags=", ".join(keywords),
                        license="public_domain",
                        author=data.get("center", "NASA"),
                        metadata={"nasa_id": nasa_id}
                    ))

                if len(candidates) >= limit:
                    break

        except Exception as e:
            logger.warning(f"[NASA] Search error ('{query}'): {e}")

        return candidates

    def search_videos(
        self,
        query: str,
        limit: int = 3,
        count: Optional[int] = None
    ) -> Union[List[MediaCandidate], List[str]]:
        """
        Backwards-compatible video search method.
        If `count` is specified, returns List[str] of direct MP4 URLs.
        If `count` is None, returns List[MediaCandidate].
        """
        eff_limit = count if count is not None else limit
        candidates = self.search_media(query=query, media_type="video", limit=eff_limit)
        if count is not None:
            return [c.url for c in candidates]
        return candidates

    def search_images(self, query: str, count: int = 5) -> List[str]:
        """Backwards-compatible image search returning List[str] image URLs."""
        candidates = self.search_media(query=query, media_type="image", limit=count)
        return [c.url for c in candidates]

    def get_apod(self) -> dict:
        """Queries NASA APOD."""
        try:
            r = requests.get(
                self.APOD_URL,
                params={"api_key": self.api_key},
                timeout=10,
            )
            data = r.json()
            explanation = data.get("explanation", "").upper()
            copyright_info = data.get("copyright", "").upper()
            title = data.get("title", "").upper()

            exclude_identifiers = {
                "ESA", "EUROPEAN SPACE AGENCY", "JAXA", "JAPAN AEROSPACE", "SPACEX", "JAPANESE AEROSPACE"
            }
            for ex_ident in exclude_identifiers:
                if ex_ident in explanation or ex_ident in copyright_info or ex_ident in title:
                    return {}
            return data
        except Exception as e:
            logger.warning(f"[NASA APOD] Hata: {e}")
            return {}

    def download_image(self, url: str, dest: str) -> bool:
        """Streams asset to disk."""
        try:
            r = requests.get(url, timeout=15, stream=True)
            if r.status_code == 200:
                with open(dest, "wb") as f:
                    for chunk in r.iter_content(8192):
                        f.write(chunk)
                return True
            return False
        except Exception as e:
            logger.warning(f"[NASA Download] Error: {e}")
            return False


# Aliases for cross-module compatibility
NASAImageFetcher = NASAClient
NASAOpenMediaClient = NASAClient
