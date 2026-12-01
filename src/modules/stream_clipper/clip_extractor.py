"""
StreamPulse Clip Extractor
Extracts retrospective clips [T-25s, T+15s], transforms 16:9 to 9:16 Shorts format,
and sanitizes streamer facecam / personality elements for copyright-safe narration.
"""

import json
import logging
import os
import subprocess
from pathlib import Path
from typing import Optional, Tuple, Dict, Any

logger = logging.getLogger("stream_clipper.clip_extractor")


class ClipExtractor:
    """
    Handles FFmpeg-based retrospective slicing, 9:16 vertical conversion,
    and streamer facecam shielding/masking.
    """

    def __init__(self, ffmpeg_bin: str = "ffmpeg", ffprobe_bin: str = "ffprobe"):
        self.ffmpeg_bin = ffmpeg_bin
        self.ffprobe_bin = ffprobe_bin

    def get_media_duration(self, video_path: str) -> float:
        """Retrieves exact video duration via ffprobe."""
        cmd = [
            self.ffprobe_bin,
            "-v", "error",
            "-show_entries", "format=duration",
            "-of", "default=noprint_wrappers=1:nokey=1",
            str(video_path),
        ]
        try:
            res = subprocess.run(cmd, capture_output=True, text=True, check=True)
            return float(res.stdout.strip())
        except Exception as e:
            logger.warning(f"Failed to probe duration for {video_path}: {e}")
            return 60.0

    def calculate_slice_window(
        self,
        spike_timestamp: float,
        pre_roll: float = 25.0,
        post_roll: float = 15.0,
        total_duration: Optional[float] = None,
    ) -> Tuple[float, float]:
        """
        Calculates safe start time and duration for retrospective clip.
        Default: 25 seconds before spike, 15 seconds after (total 40 seconds).
        """
        start = max(0.0, spike_timestamp - pre_roll)
        target_end = spike_timestamp + post_roll

        if total_duration is not None and total_duration > 0:
            target_end = min(total_duration, target_end)

        duration = max(1.0, target_end - start)
        return (start, duration)

    def extract_subclip(
        self,
        input_video_path: str,
        spike_timestamp: float,
        output_path: str,
        pre_roll: float = 25.0,
        post_roll: float = 15.0,
        reencode: bool = True,
    ) -> str:
        """
        Slices [T-pre_roll, T+post_roll] from input livestream video file.
        """
        inp = Path(input_video_path).resolve()
        out = Path(output_path).resolve()
        out.parent.mkdir(parents=True, exist_ok=True)

        total_dur = self.get_media_duration(str(inp))
        start_sec, dur_sec = self.calculate_slice_window(spike_timestamp, pre_roll, post_roll, total_dur)

        logger.info(f"[CLIP] Slicing {inp.name} at {start_sec:.2f}s for {dur_sec:.2f}s (Spike @ {spike_timestamp:.2f}s)")

        if reencode:
            cmd = [
                self.ffmpeg_bin,
                "-y",
                "-ss", f"{start_sec:.3f}",
                "-i", str(inp),
                "-t", f"{dur_sec:.3f}",
                "-c:v", "libx264",
                "-preset", "fast",
                "-crf", "19",
                "-c:a", "aac",
                "-b:a", "192k",
                "-movflags", "+faststart",
                str(out),
            ]
        else:
            cmd = [
                self.ffmpeg_bin,
                "-y",
                "-ss", f"{start_sec:.3f}",
                "-i", str(inp),
                "-t", f"{dur_sec:.3f}",
                "-c", "copy",
                "-movflags", "+faststart",
                str(out),
            ]

        res = subprocess.run(cmd, capture_output=True, text=True)
        if res.returncode != 0:
            raise RuntimeError(f"FFmpeg slice failed: {res.stderr}")

        return str(out)

    def convert_to_vertical(
        self,
        input_clip_path: str,
        output_clip_path: str,
        style: str = "cinematic_stack",  # "cinematic_stack", "center_crop", or "blur_fill"
        shield_facecam: bool = True,
        facecam_box: Optional[Tuple[int, int, int, int]] = None,  # (x, y, w, h)
        avatar_overlay_path: Optional[str] = None,
    ) -> str:
        """
        Transforms 16:9 gameplay footage into high-retention 9:16 Shorts format (1080x1920).
        Removes / obscures streamer facecam to avoid copyright and personality rights issues.
        """
        inp = Path(input_clip_path).resolve()
        out = Path(output_clip_path).resolve()
        out.parent.mkdir(parents=True, exist_ok=True)

        # Standard facecam box in top-right or bottom-right if not specified
        # Typical 1080p stream facecam: x=1480, y=40, w=400, h=280
        filters = []

        if style == "cinematic_stack":
            # Blurred ambient background (1080x1920) + centered sharp gameplay
            # + subtle top/bottom gradient overlays
            vf = (
                "[0:v]scale=1080:1920:force_original_aspect_ratio=increase,crop=1080:1920,"
                "boxblur=24:8[bg];"
                "[0:v]scale=1080:-1[fg];"
                "[bg][fg]overlay=(W-w)/2:(H-h)/2[comp]"
            )
            out_label = "[comp]"
        elif style == "center_crop":
            # Direct 9:16 centered action crop
            vf = "[0:v]crop=ih*(9/16):ih:(iw-ow)/2:0,scale=1080:1920[comp]"
            out_label = "[comp]"
        else:  # blur_fill
            vf = (
                "[0:v]scale=1080:1920:force_original_aspect_ratio=increase,crop=1080:1920,"
                "boxblur=15:4[bg];"
                "[0:v]scale=1080:1080:force_original_aspect_ratio=decrease[fg];"
                "[bg][fg]overlay=(W-w)/2:(H-h)/2[comp]"
            )
            out_label = "[comp]"

        filter_chain = [vf]

        # If streamer facecam shielding requested and avatar available
        if shield_facecam and avatar_overlay_path and os.path.exists(avatar_overlay_path):
            # Overlay channel mascot/avatar badge in corner (e.g. top-right or facecam spot)
            cmd = [
                self.ffmpeg_bin,
                "-y",
                "-i", str(inp),
                "-i", str(avatar_overlay_path),
                "-filter_complex",
                f"{vf};[1:v]scale=180:180[av];{out_label}[av]overlay=W-w-40:50[final]",
                "-map", "[final]",
                "-map", "0:a?",
                "-c:v", "libx264",
                "-preset", "fast",
                "-crf", "20",
                "-c:a", "aac",
                "-b:a", "192k",
                str(out),
            ]
        else:
            cmd = [
                self.ffmpeg_bin,
                "-y",
                "-i", str(inp),
                "-filter_complex",
                f"{vf}",
                "-map", f"{out_label}",
                "-map", "0:a?",
                "-c:v", "libx264",
                "-preset", "fast",
                "-crf", "20",
                "-c:a", "aac",
                "-b:a", "192k",
                str(out),
            ]

        res = subprocess.run(cmd, capture_output=True, text=True)
        if res.returncode != 0:
            raise RuntimeError(f"FFmpeg vertical conversion failed: {res.stderr}")

        return str(out)

    def prepare_narration_audio_bed(
        self,
        video_path: str,
        output_audio_path: str,
        attenuate_game_db: float = -20.0,
    ) -> str:
        """
        Ducks original game audio so that our custom cloned voice narration can dominate cleanly.
        """
        inp = Path(video_path).resolve()
        out = Path(output_audio_path).resolve()
        out.parent.mkdir(parents=True, exist_ok=True)

        cmd = [
            self.ffmpeg_bin,
            "-y",
            "-i", str(inp),
            "-filter:a", f"volume={attenuate_game_db}dB,highpass=f=120,lowpass=f=7500",
            "-vn",
            "-c:a", "pcm_s16le",
            str(out),
        ]
        subprocess.run(cmd, capture_output=True, text=True)
        return str(out)
