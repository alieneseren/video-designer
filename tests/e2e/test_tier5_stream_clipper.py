"""
Tier 5 E2E Suite: StreamPulse Livestream Clipper & Parody Engine (6GTAmes)
Validates chat velocity z-score algorithms, audio peak triggers, retrospective slicing,
streamer facecam shielding, narrative mode generation, and material packaging.
"""

import json
import unittest
from pathlib import Path

from src.modules.stream_clipper.spike_detector import (
    ChatMessage,
    SpikeEvent,
    ChatSpikeDetector,
    AudioSpikeDetector,
    HybridTrigger,
)
from src.modules.stream_clipper.clip_extractor import ClipExtractor
from src.modules.stream_clipper.narrative_engine import NarrativeEngine, NarrativeMode
from src.preflight_guard import check_channel_avatar


class TestTier5StreamClipper(unittest.TestCase):
    """Tier 5 validation suite for 6GTAmes autonomous clipper."""

    def test_spike_detector_quiet_stream_no_false_positives(self):
        detector = ChatSpikeDetector(window_size_sec=30.0, z_score_threshold=2.5)
        messages = [
            ChatMessage(timestamp=float(t), author=f"viewer_{t}", text="just watching")
            for t in range(0, 80, 4)
        ]
        spikes = detector.process_batch(messages)
        self.assertEqual(len(spikes), 0)

    def test_spike_detector_detects_sudden_burst(self):
        detector = ChatSpikeDetector(window_size_sec=30.0, z_score_threshold=2.5)
        messages = [
            ChatMessage(timestamp=float(t), author=f"viewer_{t}", text="regular play")
            for t in range(0, 40, 4)
        ]
        for i in range(30):
            messages.append(
                ChatMessage(
                    timestamp=42.0 + (i * 0.05),
                    author=f"hype_{i}",
                    text="KEKW OMG NO WAY CLUTCH GOD CLIP IT",
                )
            )
        spikes = detector.process_batch(messages)
        self.assertGreaterEqual(len(spikes), 1)
        self.assertTrue(40.0 <= spikes[0].timestamp <= 45.0)

    def test_audio_rms_spike_detector(self):
        detector = AudioSpikeDetector(rms_multiplier_threshold=2.8, min_peak_db=-18.0)
        samples = [(float(t), 0.015) for t in range(25)]
        samples.append((26.0, 0.22))  # Loud scream / explosion
        spikes = detector.detect_peaks_from_samples(samples)
        self.assertEqual(len(spikes), 1)
        self.assertEqual(spikes[0].timestamp, 26.0)

    def test_hybrid_multi_modal_correlation(self):
        hybrid = HybridTrigger(time_tolerance_sec=3.5)
        c_spike = SpikeEvent(timestamp=30.0, z_score=3.0, keyword_score=2.0, confidence=0.8, trigger_type="chat")
        a_spike = SpikeEvent(timestamp=31.5, z_score=3.2, keyword_score=0.0, confidence=0.82, trigger_type="audio")
        fused = hybrid.correlate([c_spike], [a_spike])
        self.assertEqual(len(fused), 1)
        self.assertEqual(fused[0].trigger_type, "hybrid")
        self.assertAlmostEqual(fused[0].timestamp, 30.75, delta=0.1)

    def test_slice_window_math(self):
        extractor = ClipExtractor()
        # Normal middle clip
        start, dur = extractor.calculate_slice_window(60.0, pre_roll=25.0, post_roll=15.0, total_duration=200.0)
        self.assertEqual(start, 35.0)
        self.assertEqual(dur, 40.0)

        # Start boundary clamp
        start, dur = extractor.calculate_slice_window(15.0, pre_roll=25.0, post_roll=15.0, total_duration=200.0)
        self.assertEqual(start, 0.0)
        self.assertEqual(dur, 30.0)

    def test_epic_sports_narrative_generation(self):
        engine = NarrativeEngine(voice_clone_id="vc_1792868444", language="en")
        script = engine.generate_script(mode=NarrativeMode.EPIC_SPORTS)
        self.assertEqual(script.mode, NarrativeMode.EPIC_SPORTS)
        self.assertGreater(len(script.hook), 15)
        self.assertGreater(len(script.narration_text), 80)
        self.assertIn("6gtames", [t.lower() for t in script.tags])

    def test_absurd_parody_narrative_generation(self):
        engine = NarrativeEngine(voice_clone_id="vc_1792868444", language="en")
        script = engine.generate_script(mode=NarrativeMode.ABSURD_PARODY)
        self.assertEqual(script.mode, NarrativeMode.ABSURD_PARODY)
        self.assertGreater(len(script.hook), 15)
        self.assertGreater(len(script.narration_text), 80)

    def test_6gtames_channel_configuration_and_preflight(self):
        with open("config/channels.json") as f:
            cfg = json.load(f)
        channels = {c.get("channel_id"): c for c in cfg.get("channels", [])}
        self.assertIn("6gtames", channels)
        c = channels["6gtames"]
        self.assertEqual(c["name"], "6GTAmes")
        self.assertEqual(c["language"], "en")
        self.assertEqual(c["topic_category"], "gaming")
        self.assertEqual(c["voice_clone_id"], "vc_1792868444")
        self.assertTrue(check_channel_avatar("6gtames"))


if __name__ == "__main__":
    unittest.main()
