"""
Resilient HTTP Client with User-Agent Rotation & Exponential Backoff
=====================================================================
Handles 429 Too Many Requests, 503 Service Unavailable, and network timeouts
with exponential backoff, jitter, and User-Agent rotation.
"""

import logging
import random
import time
from pathlib import Path
from typing import Optional, Dict, Any, Union

import requests

logger = logging.getLogger("ResilientHttpClient")

USER_AGENT_POOL = [
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/125.0.0.0 Safari/537.36",
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/125.0.0.0 Safari/537.36",
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36",
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36",
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64; rv:126.0) Gecko/20100101 Firefox/126.0",
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10.15; rv:126.0) Gecko/20100101 Firefox/126.0",
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/17.4.1 Safari/605.1.15",
    "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/125.0.0.0 Safari/537.36",
]


def get_random_desktop_user_agent() -> str:
    """Returns a random desktop browser User-Agent."""
    return random.choice(USER_AGENT_POOL)


class ResilientHttpClient:
    """
    HTTP client providing automatic retry, exponential backoff, rate-limit awareness,
    and User-Agent rotation across requests.
    """

    def __init__(self, max_retries: int = 3, base_backoff: float = 1.0):
        self.max_retries = max_retries
        self.base_backoff = base_backoff

    def request_json(
        self,
        url: str,
        method: str = "GET",
        headers: Optional[Dict[str, str]] = None,
        params: Optional[Dict[str, Any]] = None,
        timeout: float = 12.0
    ) -> Optional[Dict[str, Any]]:
        """
        Executes HTTP request expecting JSON response.
        Retries on 429, 502, 503, 504 and connection errors with backoff.
        Raises or returns None on terminal client errors (403, 404).
        """
        req_headers = {"User-Agent": get_random_desktop_user_agent()}
        if headers:
            req_headers.update(headers)

        for attempt in range(self.max_retries):
            try:
                resp = requests.request(method, url, headers=req_headers, params=params, timeout=timeout)
                if resp.status_code == 200:
                    try:
                        return resp.json()
                    except Exception as json_err:
                        logger.warning(f"[HTTP] Failed to parse JSON from {url[:60]}: {json_err}")
                        return None

                elif resp.status_code in (429, 502, 503, 504):
                    retry_after = resp.headers.get("Retry-After") or resp.headers.get("X-RateLimit-Reset")
                    if retry_after and retry_after.isdigit():
                        wait_time = float(retry_after)
                    else:
                        wait_time = (self.base_backoff * (2 ** attempt)) + random.uniform(0.1, 0.5)

                    logger.warning(
                        f"[HTTP] Status {resp.status_code} on {url[:60]}. Backing off {wait_time:.2f}s "
                        f"(attempt {attempt+1}/{self.max_retries})"
                    )
                    time.sleep(min(wait_time, 10.0))
                    req_headers["User-Agent"] = get_random_desktop_user_agent()
                    continue

                else:
                    logger.warning(f"[HTTP] Status {resp.status_code} on {url[:60]}")
                    return None

            except requests.exceptions.RequestException as e:
                wait_time = (self.base_backoff * (2 ** attempt)) + random.uniform(0.1, 0.5)
                logger.warning(f"[HTTP] Request error ({e}) on {url[:60]}. Retrying in {wait_time:.2f}s...")
                time.sleep(min(wait_time, 10.0))
                req_headers["User-Agent"] = get_random_desktop_user_agent()

        logger.warning(f"[HTTP] Max retries ({self.max_retries}) exhausted for {url[:60]}")
        return None

    def download_file(
        self,
        url: str,
        dest_path: Union[str, Path],
        headers: Optional[Dict[str, str]] = None,
        timeout: float = 30.0,
        min_bytes: int = 1000
    ) -> bool:
        """
        Streams file download to destination path with retry support and size validation.
        """
        out_file = Path(dest_path)
        out_file.parent.mkdir(parents=True, exist_ok=True)

        req_headers = {"User-Agent": get_random_desktop_user_agent()}
        if headers:
            req_headers.update(headers)

        for attempt in range(self.max_retries):
            try:
                with requests.get(url, headers=req_headers, stream=True, timeout=timeout) as resp:
                    if resp.status_code == 200:
                        with open(out_file, "wb") as f:
                            for chunk in resp.iter_content(chunk_size=65536):
                                if chunk:
                                    f.write(chunk)

                        if out_file.exists() and out_file.stat().st_size >= min_bytes:
                            return True
                        else:
                            logger.warning(f"[HTTP] Downloaded file too small: {out_file}")
                            return False

                    elif resp.status_code in (429, 502, 503, 504):
                        time.sleep(self.base_backoff * (2 ** attempt))
                        req_headers["User-Agent"] = get_random_desktop_user_agent()
                        continue
                    else:
                        logger.warning(f"[HTTP] Download status {resp.status_code} on {url[:60]}")
                        return False

            except requests.exceptions.RequestException as e:
                logger.warning(f"[HTTP] Download stream error ({e}) on {url[:60]}")
                time.sleep(self.base_backoff * (2 ** attempt))
                req_headers["User-Agent"] = get_random_desktop_user_agent()

        return False
