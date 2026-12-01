"""
StreamPulse CLI Runner
Test, simulate, and execute the automated livestream clipping engine.
"""

import argparse
import json
import logging
import random
import subprocess
import sys
import tempfile
from pathlib import Path

from .spike_detector import ChatMessage, ChatSpikeDetector
from .narrative_engine import NarrativeEngine, NarrativeMode
from .clip_extractor import ClipExtractor
from .pipeline_bridge import PipelineBridge

logging.basicConfig(level=logging.INFO, format="[%(levelname)s] %(message)s")
logger = logging.getLogger("stream_clipper.cli")


def generate_synthetic_livestream_asset(output_path: str, duration_sec: int = 70) -> str:
    """Creates a synthetic 16:9 60fps gameplay video asset with audio for testing."""
    cmd = [
        "ffmpeg", "-y",
        "-f", "lavfi",
        f"-i", f"testsrc=duration={duration_sec}:size=1920x1080:rate=30",
        "-f", "lavfi",
        f"-i", f"sine=frequency=220:duration={duration_sec}",
        "-c:v", "libx264",
        "-preset", "ultrafast",
        "-pix_fmt", "yuv420p",
        "-c:a", "aac",
        "-shortest",
        str(output_path),
    ]
    subprocess.run(cmd, capture_output=True, check=True)
    return output_path


def generate_mock_chat_stream(duration_sec: int = 70, spike_at_sec: float = 42.0) -> list:
    """Generates a realistic stream of chat messages with a massive spike at `spike_at_sec`."""
    messages = []
    # Baseline chatter (1-2 msgs every 2-3 seconds)
    for t in range(0, duration_sec, 2):
        if abs(t - spike_at_sec) > 6:
            messages.append(
                ChatMessage(
                    timestamp=float(t),
                    author=f"user_{random.randint(100, 999)}",
                    text=random.choice(["nice", "what game is this", "go left", "play safe", "hello chat"]),
                )
            )

    # Massive spike cluster at spike_at_sec
    for i in range(45):
        offset = random.uniform(-1.5, 2.5)
        messages.append(
            ChatMessage(
                timestamp=round(spike_at_sec + offset, 2),
                author=f"hype_fan_{i}",
                text=random.choice([
                    "KEKW WTF", "OMG NO WAY", "CLUTCH GOD!!!", "POGGERS",
                    "CLIP IT NOWWW", "HE HIT THAT?!?", "Aimbot?? KEKW", "WWWWWW",
                    "INSANE 360 FLICK", "WTF DID HE JUST DO?!"
                ]),
            )
        )

    messages.sort(key=lambda m: m.timestamp)
    return messages


def run_simulation(mode: str = "epic_sports"):
    print("=" * 60)
    print("  🚀 STREAMPULSE CLIPPER SIMULATION (Channel: 6GTAmes)")
    print(f"  Mode: {mode}")
    print("=" * 60)

    bridge = PipelineBridge(channel_id="6gtames")

    with tempfile.TemporaryDirectory() as tmp_dir:
        tmp_video = Path(tmp_dir) / "simulated_stream.mp4"
        print("  1. Generating simulated 70s gameplay stream...")
        generate_synthetic_livestream_asset(str(tmp_video), duration_sec=70)

        print("  2. Simulating chat stream with spike at T=42.0s...")
        chat_msgs = generate_mock_chat_stream(duration_sec=70, spike_at_sec=42.0)

        print("  3. Running Spike Detector (Z-Score + Hype Keywords)...")
        spikes = bridge.detect_spikes(chat_msgs)
        if not spikes:
            print("  ❌ No spikes detected!")
            return 1

        top_spike = max(spikes, key=lambda s: s.confidence)
        print(f"  ✓ Spike Detected at T={top_spike.timestamp:.1f}s (Z-Score: {top_spike.z_score}, Conf: {top_spike.confidence})")
        print(f"  ✓ Retrospective Slice Target: [{max(0, top_spike.timestamp - 25.0):.1f}s to {top_spike.timestamp + 15.0:.1f}s] (40s)")

        narrative_mode = NarrativeMode.ABSURD_PARODY if mode == "absurd_parody" else NarrativeMode.EPIC_SPORTS
        print(f"  4. Processing clip to full material package...")
        res = bridge.process_clip_to_material(
            stream_video_path=str(tmp_video),
            spike_event=top_spike,
            mode=narrative_mode,
            topic_hint="Insane 1v4 Clutch Live Stream Burst",
        )

        print(f"  ✓ Material Created: {res['id']}")
        print(f"  ✓ Title: {res['title']}")
        print(f"  ✓ Video Path: {res.get('video_path')}")
        print(f"  ✓ Folder: {res['folder_path']}")
        print("=" * 60)
        print("  🎉 Simulation completed successfully!")
        return 0


def main():
    parser = argparse.ArgumentParser(description="StreamPulse Livestream Clipper CLI")
    parser.add_argument("command", choices=["simulate", "process"], help="Command to run")
    parser.add_argument("--mode", choices=["epic_sports", "absurd_parody"], default="epic_sports", help="Narration tone")
    parser.add_argument("--video", help="Input video file path")
    parser.add_argument("--chat", help="Input chat json file path")

    args = parser.parse_args()
    if args.command == "simulate":
        sys.exit(run_simulation(args.mode))
    else:
        print("Processing custom video/chat...")


if __name__ == "__main__":
    main()
