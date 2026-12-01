"""
StreamPulse Multi-Platform Video Ingest Engine
Supports YouTube, Twitch, and Kick livestreams, VODs, and clips via hardened yt-dlp.
Extracts live chat logs or falls back to audio RMS waveform peak extraction.
"""

import json
import logging
import math
import os
import re
import subprocess
from pathlib import Path
from typing import Dict, Any, List, Optional, Tuple

from src.core.yt_dlp_runner import YtDlpRunner, resolve_yt_dlp_command
from .spike_detector import ChatMessage

logger = logging.getLogger("stream_clipper.video_ingest")


class VideoIngestEngine:
    """
    Handles universal multi-platform download and chat/audio asset extraction.
    """

    def __init__(self, cookies_path: Optional[str] = None):
        self.runner = YtDlpRunner(cookies_path=cookies_path)

    @staticmethod
    def identify_platform(url: str) -> str:
        """Determines the platform of the given URL."""
        raw = (url or "").strip().lower()
        if "youtube.com" in raw or "youtu.be" in raw:
            return "youtube"
        if "twitch.tv" in raw:
            return "twitch"
        if "kick.com" in raw:
            return "kick"
        return "generic"

    @staticmethod
    def sec_to_hms(seconds: float) -> str:
        s = max(0.0, float(seconds))
        h = int(s // 3600)
        m = int((s % 3600) // 60)
        sec = int(s % 60)
        return f"{h:02d}:{m:02d}:{sec:02d}"

    def download_chat_only(self, url: str, output_dir: Path) -> Optional[str]:
        """Downloads only the live chat replay JSON for fast spike pre-scan (2-3 seconds)."""
        output_dir = Path(output_dir).resolve()
        output_dir.mkdir(parents=True, exist_ok=True)
        platform = self.identify_platform(url)

        if platform not in ["youtube", "twitch"]:
            return None

        out_tmpl = str(output_dir / "stream_chat.%(ext)s")
        cmd = self.runner.build_hardened_cmd(extra_args=[
            "--skip-download",
            "--write-subs",
            "--sub-langs", "live_chat",
            "--write-info-json",
            "-o", out_tmpl,
        ])
        cmd.append(url)

        logger.info(f"[INGEST] Fast pre-scanning chat logs from {url}...")
        try:
            subprocess.run(cmd, capture_output=True, text=True, timeout=35)
        except Exception as e:
            logger.warning(f"[INGEST] Fast chat scan failed or timed out: {e}")
            return None

        for cand in output_dir.glob("*.live_chat.json"):
            return str(cand)
        return None

    def download_clip_section(
        self,
        url: str,
        start_sec: float,
        duration_sec: float,
        output_path: Path,
    ) -> Path:
        """
        Directly downloads only the designated 40-second slice from the video
        without pulling the entire stream. Fast 100x acceleration.
        """
        output_path = Path(output_path).resolve()
        output_path.parent.mkdir(parents=True, exist_ok=True)

        start_hms = self.sec_to_hms(start_sec)
        end_hms = self.sec_to_hms(start_sec + duration_sec)
        section_arg = f"*{start_hms}-{end_hms}"

        cmd = self.runner.build_hardened_cmd(extra_args=[
            "--no-playlist",
            "--download-sections", section_arg,
            "-f", "bestvideo[height<=1080][ext=mp4]+bestaudio[ext=m4a]/best[height<=1080]/best",
            "--merge-output-format", "mp4",
            "-o", str(output_path),
            "--force-overwrites",
        ])
        cmd.append(url)

        logger.info(f"[INGEST] Direct section download [{section_arg}] from {url}...")
        res = subprocess.run(cmd, capture_output=True, text=True)
        if res.returncode != 0 or not output_path.exists():
            fallback_cmd = [
                resolve_yt_dlp_command()[0],
                "--no-playlist",
                "--download-sections", section_arg,
                "-f", "best[height<=1080]/best",
                "-o", str(output_path),
                "--no-check-certificates",
                url
            ]
            subprocess.run(fallback_cmd, capture_output=True, check=True)

        return output_path

    def capture_live_stream_buffer(
        self,
        url: str,
        output_path: Path,
        duration_sec: int = 180,
    ) -> Path:
        """Captures recent live buffer without hanging indefinitely."""
        output_path = Path(output_path).resolve()
        output_path.parent.mkdir(parents=True, exist_ok=True)

        cmd = [
            resolve_yt_dlp_command()[0],
            "--downloader", "ffmpeg",
            "--downloader-args", f"ffmpeg_i:-t {duration_sec}",
            "-f", "best[height<=1080]/best",
            "-o", str(output_path),
            url
        ]
        logger.info(f"[INGEST] Capturing live buffer ({duration_sec}s max) from {url}...")
        subprocess.run(cmd, capture_output=True, timeout=duration_sec + 45)
        return output_path

    def download_stream_asset(
        self,
        url: str,
        output_dir: Path,
        max_duration_sec: int = 1800,  # 30 min max for ingestion
    ) -> Dict[str, Any]:
        """
        Downloads video and live chat (if available) into output_dir.
        Returns a dict with paths to video, chat_json (if found), and metadata.
        """
        output_dir = Path(output_dir).resolve()
        output_dir.mkdir(parents=True, exist_ok=True)

        platform = self.identify_platform(url)
        out_tmpl = str(output_dir / "stream_media.%(ext)s")

        # Base hardened command
        extra_args = [
            "--no-playlist",
            "-f", "bestvideo[height<=1080][ext=mp4]+bestaudio[ext=m4a]/best[height<=1080]/best",
            "--merge-output-format", "mp4",
            "-o", out_tmpl,
            "--write-info-json",
        ]

        if platform == "youtube":
            # Attempt to pull live chat replay JSON
            extra_args.extend([
                "--write-subs",
                "--sub-langs", "live_chat",
            ])
        elif platform == "twitch":
            extra_args.extend([
                "--twitch-disable-ads",
            ])
        elif platform == "kick":
            # Kick clips/vods
            pass

        cmd = self.runner.build_hardened_cmd(extra_args=extra_args)
        cmd.append(url)

        logger.info(f"[INGEST] Downloading from {platform.upper()}: {url}")
        res = subprocess.run(cmd, capture_output=True, text=True)

        if res.returncode != 0:
            logger.warning(f"[INGEST] Primary download returned non-zero code: {res.stderr[:300]}")
            # If fail, try simpler fallback format
            fallback_cmd = [
                resolve_yt_dlp_command()[0],
                "-f", "best[height<=1080]/best",
                "-o", out_tmpl,
                "--no-check-certificates",
                url
            ]
            subprocess.run(fallback_cmd, capture_output=True, check=True)

        # Locate downloaded media file
        video_file = None
        for cand in output_dir.glob("stream_media.*"):
            if cand.suffix.lower() in [".mp4", ".mkv", ".webm", ".ts"]:
                video_file = cand
                break

        if not video_file or not video_file.exists():
            raise FileNotFoundError(f"Failed to find downloaded video file in {output_dir}")

        # Locate info JSON
        info_json = None
        info_files = list(output_dir.glob("*.info.json"))
        metadata = {}
        if info_files:
            try:
                with open(info_files[0], "r", encoding="utf-8") as f:
                    metadata = json.load(f)
            except Exception as e:
                logger.warning(f"Could not parse info.json: {e}")

        # Locate chat file if downloaded
        chat_file = None
        for cand in output_dir.glob("*.live_chat.json"):
            chat_file = cand
            break

        return {
            "platform": platform,
            "video_path": str(video_file),
            "chat_file_path": str(chat_file) if chat_file else None,
            "title": metadata.get("title", ""),
            "uploader": metadata.get("uploader", ""),
            "duration": metadata.get("duration", 0),
            "metadata": metadata,
        }

    def parse_chat_messages(self, chat_file_path: str) -> List[ChatMessage]:
        """
        Parses live chat JSON lines into structured ChatMessage objects.
        """
        p = Path(chat_file_path)
        if not p.exists():
            return []

        messages: List[ChatMessage] = []
        with open(p, "r", encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if not line:
                    continue
                try:
                    obj = json.loads(line)
                    # Extract timestamp (offset in seconds)
                    item = None
                    action = obj.get("replayChatItemAction", {})
                    actions = action.get("actions", [])
                    if actions:
                        item = actions[0].get("addChatItemAction", {}).get("item", {})
                    
                    if not item:
                        continue

                    renderer = item.get("liveChatTextMessageRenderer") or item.get("liveChatPaidMessageRenderer")
                    if not renderer:
                        continue

                    ts_usec = int(renderer.get("timestampUsec", 0))
                    # Video offset timestamp in seconds
                    ts_offset_sec = float(action.get("videoOffsetTimeMsec", 0)) / 1000.0

                    author = renderer.get("authorName", {}).get("simpleText", "viewer")
                    text_parts = [r.get("text", "") for r in renderer.get("message", {}).get("runs", []) if "text" in r]
                    text = "".join(text_parts).strip()

                    if text:
                        messages.append(
                            ChatMessage(
                                timestamp=round(ts_offset_sec, 2),
                                author=author,
                                text=text,
                            )
                        )
                except Exception:
                    continue

        messages.sort(key=lambda m: m.timestamp)
        return messages

    def extract_audio_rms_samples(
        self,
        video_path: str,
        step_sec: float = 0.5,
    ) -> List[Tuple[float, float]]:
        """
        Calculates rolling RMS energy samples from video audio track
        to detect volume spikes (screams, laughter, explosions) when chat is absent.
        """
        import struct

        # Extract 16kHz mono raw PCM using ffmpeg
        cmd = [
            "ffmpeg", "-y",
            "-i", str(video_path),
            "-vn",
            "-ar", "16000",
            "-ac", "1",
            "-f", "s16le",
            "-",
        ]

        proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
        raw_bytes, _ = proc.communicate()

        if not raw_bytes or len(raw_bytes) < 32000:
            return []

        sample_rate = 16000
        bytes_per_sample = 2
        chunk_samples = int(step_sec * sample_rate)
        chunk_bytes = chunk_samples * bytes_per_sample

        samples = []
        total_chunks = len(raw_bytes) // chunk_bytes

        for i in range(total_chunks):
            chunk = raw_bytes[i * chunk_bytes : (i + 1) * chunk_bytes]
            # Unpack signed 16-bit integers
            shorts = struct.unpack(f"<{len(chunk)//2}h", chunk)
            if not shorts:
                continue
            # RMS calculation
            sum_squares = sum((s / 32768.0) ** 2 for s in shorts)
            rms = math.sqrt(sum_squares / len(shorts))
            ts = round(i * step_sec, 2)
            samples.append((ts, round(rms, 4)))

        return samples


def sec_to_hms(seconds: float) -> str:
    """Helper to convert seconds to HH:MM:SS string."""
    return VideoIngestEngine.sec_to_hms(seconds)

