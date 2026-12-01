"""
yt-dlp Bot-Hardened Platform-Independent Runner & Resolver
==========================================================
Core resilience engine for YouTube media harvesting and audio extraction:
1. Dynamic binary resolution across macOS, Linux VPS, Windows, and virtual environments.
2. Fallback to `[sys.executable, "-m", "yt_dlp"]` if no standalone binary is on PATH.
3. Automated cookies.txt discovery across standardized project locations.
4. Android + Web player client extraction arguments (`youtube:player_client=android,web`).
5. Realistic desktop User-Agent pool rotation.
6. Auto-update checker & routine via PyPI API and `[sys.executable, "-m", "pip", "install", "-U", "yt-dlp"]`.
7. High-level methods for video clipping, audio extraction, and video search.
"""

import json
import logging
import os
import random
import shutil
import subprocess
import sys
import urllib.request
from pathlib import Path
from typing import List, Optional, Tuple, Union, Dict, Any

logger = logging.getLogger("YtDlpRunner")

# Curated modern Desktop User-Agent pool
DESKTOP_UA_POOL = [
    # Chrome on macOS
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/125.0.0.0 Safari/537.36",
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36",
    # Chrome on Windows
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/125.0.0.0 Safari/537.36",
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36",
    # Firefox on Windows & macOS
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64; rv:126.0) Gecko/20100101 Firefox/126.0",
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10.15; rv:126.0) Gecko/20100101 Firefox/126.0",
    # Safari on macOS
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/17.4.1 Safari/605.1.15",
    # Chrome on Linux
    "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/125.0.0.0 Safari/537.36",
]

USER_AGENTS = DESKTOP_UA_POOL


def get_random_user_agent() -> str:
    """Returns a randomly selected realistic Desktop User-Agent string."""
    return random.choice(DESKTOP_UA_POOL)


def resolve_yt_dlp_command(custom_bin: Optional[str] = None) -> List[str]:
    """
    Dynamically resolves the yt-dlp execution command across environments:
    1. Custom binary override if specified and exists.
    2. Environment variable `YT_DLP_BIN`.
    3. Virtualenv binary matching the current Python interpreter (`sys.executable.parent / yt-dlp`).
    4. Project-relative virtual environments (`.venv/bin/yt-dlp`).
    5. Standard VPS venv paths (`/home/ubuntu/defense_news_shorts/.venv/bin/yt-dlp`, `/home/ubuntu/yt-remote-worker/.venv/bin/yt-dlp`).
    6. System PATH via `shutil.which("yt-dlp")`.
    7. Platform fallback paths (`/opt/homebrew/bin/yt-dlp`, `/usr/local/bin/yt-dlp`, `/usr/bin/yt-dlp`, `~/.local/bin/yt-dlp`).
    8. Python module execution fallback `[sys.executable, "-m", "yt_dlp"]`.
    """
    if custom_bin and Path(custom_bin).exists():
        return [str(custom_bin)]

    env_bin = os.environ.get("YT_DLP_BIN")
    if env_bin and Path(env_bin).exists():
        return [env_bin]

    # 1. Active python venv directory
    bin_name = "yt-dlp.exe" if sys.platform == "win32" else "yt-dlp"
    venv_bin = Path(sys.executable).parent / bin_name
    if venv_bin.exists():
        return [str(venv_bin)]

    # 2. Project root candidate lookups
    curr_dir = Path(__file__).resolve().parent
    repo_root = curr_dir.parent.parent  # e.g. files/
    candidates = [
        repo_root / ".venv" / "bin" / "yt-dlp",
        repo_root.parent / ".venv" / "bin" / "yt-dlp",
        Path("/home/ubuntu/defense_news_shorts/.venv/bin/yt-dlp"),
        Path("/home/ubuntu/yt-remote-worker/.venv/bin/yt-dlp"),
    ]
    for cand in candidates:
        if cand.exists():
            return [str(cand)]

    # 3. PATH resolution
    which_bin = shutil.which("yt-dlp")
    if which_bin:
        return [which_bin]

    # 4. Standard platform locations
    platform_paths = [
        Path("/opt/homebrew/bin/yt-dlp"),
        Path("/usr/local/bin/yt-dlp"),
        Path("/usr/bin/yt-dlp"),
        Path("~/.local/bin/yt-dlp").expanduser(),
    ]
    for p in platform_paths:
        if p.exists():
            return [str(p)]

    # 5. Python module execution fallback: if yt_dlp is installed in python
    try:
        import yt_dlp
        return [sys.executable, "-m", "yt_dlp"]
    except ImportError:
        pass

    # Final fallback string
    return ["yt-dlp"]


def find_cookies_file(custom_path: Optional[Union[str, Path]] = None) -> Optional[Path]:
    """
    Locates a valid Netscape cookies.txt file across standard candidate directories:
    1. Custom explicit path.
    2. Environment variables: `YT_DLP_COOKIES_PATH`, `YOUTUBE_COOKIES_PATH`, `COOKIES_FILE`.
    3. `files/cookies.txt`, `files/credentials/cookies.txt`, `config/cookies.txt`, `cookies.txt`.
    4. VPS paths `/home/ubuntu/yt-remote-worker/cookies.txt`, `/home/ubuntu/cookies.txt`.
    """
    if custom_path:
        p = Path(custom_path)
        if p.is_file() and p.stat().st_size > 0:
            return p

    for env_var in ["YT_DLP_COOKIES_PATH", "YOUTUBE_COOKIES_PATH", "COOKIES_FILE"]:
        val = os.environ.get(env_var)
        if val:
            p = Path(val)
            if p.is_file() and p.stat().st_size > 0:
                return p

    curr_dir = Path(__file__).resolve().parent
    repo_root = curr_dir.parent.parent  # e.g. files/

    candidates = [
        repo_root / "cookies.txt",
        repo_root / "credentials" / "cookies.txt",
        repo_root / "config" / "cookies.txt",
        repo_root.parent / "cookies.txt",
        repo_root.parent / "credentials" / "cookies.txt",
        Path("/home/ubuntu/yt-remote-worker/cookies.txt"),
        Path("/home/ubuntu/cookies.txt"),
    ]

    for cand in candidates:
        if cand.is_file() and cand.stat().st_size > 0:
            return cand

    return None


def update_yt_dlp(timeout: int = 60) -> Tuple[bool, str]:
    """
    Executes pip install -U yt-dlp using the current python executable.
    Returns: (success: bool, message: str)
    """
    logger.info("🔄 Running yt-dlp update routine via pip...")
    cmd = [sys.executable, "-m", "pip", "install", "-U", "yt-dlp"]
    try:
        res = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)
        if res.returncode == 0:
            logger.info("✅ yt-dlp successfully updated.")
            return True, res.stdout.strip()
        else:
            logger.warning(f"⚠️ Failed to update yt-dlp: {res.stderr[:200]}")
            return False, res.stderr.strip()
    except Exception as e:
        logger.warning(f"⚠️ Exception during yt-dlp update: {e}")
        return False, str(e)


def check_and_update_yt_dlp(auto_update: bool = False, timeout: int = 60) -> Tuple[bool, str, str]:
    """
    Checks the installed yt-dlp version against the latest PyPI release and optionally updates.
    Returns: (is_up_to_date_or_updated, current_version, latest_version)
    """
    current_ver = "unknown"
    try:
        import yt_dlp
        current_ver = getattr(getattr(yt_dlp, "version", None), "__version__", "unknown")
    except ImportError:
        pass

    if current_ver == "unknown":
        cmd = resolve_yt_dlp_command() + ["--version"]
        try:
            res = subprocess.run(cmd, capture_output=True, text=True, timeout=10)
            if res.returncode == 0:
                current_ver = res.stdout.strip()
        except Exception:
            pass

    latest_ver = current_ver
    try:
        req = urllib.request.Request("https://pypi.org/pypi/yt-dlp/json", headers={"User-Agent": get_random_user_agent()})
        with urllib.request.urlopen(req, timeout=5) as resp:
            data = json.loads(resp.read().decode())
            latest_ver = data.get("info", {}).get("version", current_ver)
    except Exception as e:
        logger.debug(f"Could not fetch latest yt-dlp version from PyPI: {e}")

    if auto_update and current_ver != latest_ver and latest_ver != "unknown":
        logger.info(f"🔄 Updating yt-dlp: {current_ver} -> {latest_ver}...")
        ok, _ = update_yt_dlp(timeout=timeout)
        if ok:
            return True, latest_ver, latest_ver
        else:
            return False, current_ver, latest_ver

    is_ok = (current_ver == latest_ver) or (current_ver != "unknown")
    return is_ok, current_ver, latest_ver


class YtDlpRunner:
    """
    Centralized, hardened runner for all yt-dlp operations.
    """

    def __init__(self, cookies_path: Optional[Union[str, Path]] = None, custom_bin: Optional[str] = None):
        self.custom_bin = custom_bin
        self.cookies_path = find_cookies_file(cookies_path)

    def build_hardened_cmd(
        self,
        extra_args: Optional[List[str]] = None,
        custom_ua: Optional[str] = None,
        no_playlist: bool = True,
        cookies_path: Optional[Union[str, Path]] = None
    ) -> List[str]:
        """
        Assembles the hardened command array with bot-mitigation flags:
        - `--extractor-args "youtube:player_client=android,web"`
        - `--user-agent <random_desktop_ua>`
        - `--cookies <cookies_path>` (if found)
        - network resilience flags
        """
        cmd = list(resolve_yt_dlp_command(self.custom_bin))

        # 1. Anti-bot player client selection
        cmd.extend(["--extractor-args", "youtube:player_client=android,web"])

        # 2. Rotated Desktop User-Agent
        ua = custom_ua or get_random_user_agent()
        cmd.extend(["--user-agent", ua])

        # 3. Netscape cookies if discovered
        active_cookies = find_cookies_file(cookies_path) if cookies_path else self.cookies_path
        if active_cookies and active_cookies.exists():
            cmd.extend(["--cookies", str(active_cookies)])

        # 4. Resilience flags
        cmd.extend([
            "--no-check-certificates",
            "--retries", "3",
            "--fragment-retries", "5",
            "--socket-timeout", "30",
        ])

        if no_playlist:
            cmd.append("--no-playlist")

        if extra_args:
            cmd.extend(extra_args)

        return cmd

    def get_yt_dlp_cmd(
        self,
        url: str,
        output_path: Union[str, Path],
        extra_args: Optional[List[str]] = None,
        cookies_path: Optional[Union[str, Path]] = None
    ) -> List[str]:
        """
        Constructs a complete CLI command list for downloading `url` to `output_path`.
        Adheres to interface contract in SCOPE.md.
        """
        args = [url, "-o", str(output_path)]
        if extra_args:
            args.extend(extra_args)
        return self.build_hardened_cmd(extra_args=args, cookies_path=cookies_path)

    def download_video_section(
        self,
        url: str,
        output_path: Union[str, Path],
        section: Optional[str] = None,
        format_spec: Optional[str] = None,
        timeout: int = 120,
        min_bytes: int = 100000
    ) -> bool:
        """
        Downloads a video (or designated section) with automatic retry and validation.
        """
        out_file = Path(output_path)
        out_file.parent.mkdir(parents=True, exist_ok=True)

        args = [
            url,
            "-o", str(out_file),
            "--force-overwrites",
            "--quiet",
        ]
        if section:
            args.extend(["--download-sections", section])
        if format_spec:
            args.extend(["-f", format_spec])
        else:
            args.extend(["-f", "bestvideo[height<=720][ext=mp4]/bestvideo[height<=720]/best"])

        cmd = self.build_hardened_cmd(args)
        try:
            res = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)
            if out_file.exists() and out_file.stat().st_size >= min_bytes:
                return True
            logger.warning(f"⚠️ Video download incomplete: {res.stderr[:200]}")
            return False
        except Exception as e:
            logger.warning(f"⚠️ Video download error: {e}")
            return False

    def download_audio(
        self,
        url_or_query: str,
        output_path: Union[str, Path],
        audio_format: str = "mp3",
        audio_quality: str = "5",
        timeout: int = 120,
        min_bytes: int = 10240
    ) -> bool:
        """
        Downloads audio or extracts audio from a query/URL.
        """
        out_file = Path(output_path)
        out_file.parent.mkdir(parents=True, exist_ok=True)

        template = str(out_file.parent / f"{out_file.stem}.%(ext)s")
        args = [
            url_or_query,
            "-x",
            "--audio-format", audio_format,
            "--audio-quality", audio_quality,
            "-o", template,
            "--force-overwrites",
            "--quiet",
        ]
        cmd = self.build_hardened_cmd(args)
        try:
            res = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)
            if out_file.exists() and out_file.stat().st_size >= min_bytes:
                return True
            logger.warning(f"⚠️ Audio download incomplete: {res.stderr[:200]}")
            return False
        except Exception as e:
            logger.warning(f"⚠️ Audio download error: {e}")
            return False

    def search_video_ids(self, query: str, max_results: int = 5, timeout: int = 30) -> List[str]:
        """
        Performs a ytsearch query and returns matching 11-char video IDs.
        """
        q = f"ytsearch{max_results}:{query}" if not query.startswith("ytsearch") else query
        args = ["--get-id", q, "--quiet"]
        cmd = self.build_hardened_cmd(args)
        try:
            res = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)
            if res.returncode == 0:
                lines = [l.strip() for l in res.stdout.splitlines() if l.strip() and len(l.strip()) == 11]
                return lines
            return []
        except Exception as e:
            logger.warning(f"⚠️ Search error ({query}): {e}")
            return []


class YtDlpHardenedRunner:
    """
    Class-level interface for command building and binary resolution.
    Compatible with test suite specifications.
    """
    DESKTOP_UA_POOL = DESKTOP_UA_POOL

    @classmethod
    def resolve_binary(cls) -> str:
        cmd = resolve_yt_dlp_command()
        return cmd[0] if cmd else "yt-dlp"

    @classmethod
    def build_cmd(
        cls,
        url_or_query: str,
        output_template: str,
        cookies_path: Optional[Union[str, Path]] = None,
        extra_args: Optional[List[str]] = None,
    ) -> List[str]:
        runner = YtDlpRunner(cookies_path=cookies_path)
        args = [url_or_query, "-o", output_template]
        if extra_args:
            args.extend(extra_args)
        return runner.build_hardened_cmd(extra_args=args, cookies_path=cookies_path)
