"""YouTube'dan MP4/MP3 indirme (tek video veya playlist) - mevcut yt-dlp koşucusunu kullanır."""
from __future__ import annotations

import json
import re
import subprocess
import urllib.parse
from pathlib import Path
from typing import Any, Callable

try:
    from src.core.yt_dlp_runner import YtDlpRunner
except ImportError:  # pragma: no cover
    from core.yt_dlp_runner import YtDlpRunner

DOWNLOAD_ROOT = Path.home() / "Downloads"
ALLOWED_HOSTS = {"youtube.com", "www.youtube.com", "m.youtube.com", "music.youtube.com", "youtu.be"}
QUALITIES = {"360": 360, "480": 480, "720": 720, "1080": 1080, "best": 4320}
_PROGRESS_RE = re.compile(r"^\[dl\]\s+([\d.]+)%")
_ITEM_RE = re.compile(r"Downloading item (\d+) of (\d+)")


def validate_youtube_url(url: str) -> str:
    url = (url or "").strip()
    parsed = urllib.parse.urlparse(url)
    if parsed.scheme not in ("http", "https") or (parsed.hostname or "").lower() not in ALLOWED_HOSTS:
        raise ValueError("Geçerli bir YouTube linki girin (youtube.com / youtu.be).")
    return url


def is_playlist_url(url: str) -> bool:
    parsed = urllib.parse.urlparse(url)
    return "list" in urllib.parse.parse_qs(parsed.query) or parsed.path.rstrip("/") == "/playlist"


def has_video_in_playlist_url(url: str) -> bool:
    parsed = urllib.parse.urlparse(url)
    return "v" in urllib.parse.parse_qs(parsed.query) or (parsed.hostname or "") == "youtu.be"


def _runner() -> YtDlpRunner:
    return YtDlpRunner()


def fetch_info(url: str, timeout: int = 60) -> dict[str, Any]:
    url = validate_youtube_url(url)
    playlist = is_playlist_url(url)
    args = ["--dump-single-json", "--flat-playlist", "--skip-download", "--no-warnings", "--", url]
    cmd = _runner().build_hardened_cmd(args, no_playlist=not playlist)
    res = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)
    if res.returncode != 0 or not res.stdout.strip():
        raise RuntimeError((res.stderr or "Video bilgisi alınamadı.").strip()[-400:])
    data = json.loads(res.stdout)
    entries = data.get("entries") or []
    return {
        "title": data.get("title") or "",
        "channel": data.get("channel") or data.get("uploader") or "",
        "duration": data.get("duration"),
        "thumbnail": data.get("thumbnail") or (data.get("thumbnails") or [{}])[-1].get("url", ""),
        "is_playlist": data.get("_type") == "playlist",
        "playlist_count": len(entries) if entries else 0,
        "can_choose_single": has_video_in_playlist_url(url) and is_playlist_url(url),
        "url": url,
    }


def build_download_cmd(url: str, mode: str, quality: str, whole_playlist: bool = False, out_root: Path = DOWNLOAD_ROOT, player_client: str = "android,web") -> list[str]:
    url = validate_youtube_url(url)
    if mode not in ("video", "audio"):
        raise ValueError("Format 'video' (MP4) veya 'audio' (MP3) olmalı.")
    height = QUALITIES.get(quality or "1080", 1080)
    if whole_playlist:
        template = str(out_root / "%(playlist_title|Playlist)s" / "%(playlist_index)02d - %(title).120B.%(ext)s")
    else:
        template = str(out_root / "%(title).120B [%(id)s].%(ext)s")
    args = [
        "-o", template, "--newline", "--progress", "--no-quiet", "--ignore-errors", "--no-overwrites",
        "--progress-template", "[dl] %(progress._percent_str)s",
        "--print", "after_move:[done] %(filepath)s",
    ]
    if mode == "audio":
        args += ["-x", "--audio-format", "mp3", "--audio-quality", "0"]
    else:
        args += ["-f", f"bestvideo[height<={height}]+bestaudio/best[height<={height}]/best",
                 "--merge-output-format", "mp4"]
    args += ["--", url]
    cmd = _runner().build_hardened_cmd(args, no_playlist=not whole_playlist)
    if player_client != "android,web" and "--extractor-args" in cmd:
        i = cmd.index("--extractor-args")
        if player_client:
            cmd[i + 1] = f"youtube:player_client={player_client}"
        else:
            del cmd[i:i + 2]
    return cmd


def _run_once(cmd: list[str], progress) -> tuple[list[str], list[str]]:
    proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, bufsize=1)
    files: list[str] = []
    item, total, tail = 1, 1, []
    try:
        for line in proc.stdout:  # type: ignore[union-attr]
            line = line.rstrip()
            tail = (tail + [line])[-8:]
            m = _ITEM_RE.search(line)
            if m:
                item, total = int(m.group(1)), int(m.group(2))
            m = _PROGRESS_RE.match(line)
            if m and progress:
                pct = float(m.group(1))
                overall = ((item - 1) + pct / 100) / max(total, 1) * 100
                label = f"{item}/{total}. video indiriliyor (%{pct:.0f})" if total > 1 else f"İndiriliyor (%{pct:.0f})"
                progress(min(99, int(overall)), label)
            if line.startswith("[done] "):
                files.append(line[7:].strip())
        proc.wait()
    finally:
        if proc.poll() is None:
            proc.kill()
    return [f for f in files if Path(f).is_file()], tail


def download(
    url: str,
    mode: str = "video",
    quality: str = "1080",
    whole_playlist: bool = False,
    progress: Callable[[int, str], None] | None = None,
    out_root: Path = DOWNLOAD_ROOT,
) -> dict[str, Any]:
    out_root.mkdir(parents=True, exist_ok=True)
    files: list[str] = []
    tail: list[str] = []
    # Farklı player client'larla sırayla dene (YouTube bazen belirli client'larda format vermiyor).
    for client in ("android,web", "", "ios,web", "tv,web_safari"):
        cmd = build_download_cmd(url, mode, quality, whole_playlist, out_root, player_client=client)
        files, tail = _run_once(cmd, progress)
        if files:
            break
    return {
        "files": files,
        "count": len(files),
        "folder": str(Path(files[0]).parent),
        "size_mb": round(sum(Path(f).stat().st_size for f in files) / 1048576, 2),
    }


def path_inside_downloads(path: str, root: Path = DOWNLOAD_ROOT) -> Path:
    p = Path(path).expanduser().resolve()
    if not p.is_relative_to(root.resolve()) or not p.exists():
        raise ValueError("Yol İndirilenler klasörü içinde değil.")
    return p
