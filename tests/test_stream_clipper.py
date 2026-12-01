"""
Comprehensive Test Suite for StreamPulse Clipper (6GTAmes)
Validates spike detection algorithms, retrospective slicing mathematics,
dual narrative generation (epic & parody), and MaterialsManager packaging.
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


class TestStreamPulseClipper(unittest.TestCase):
    def test_baseline_flat_chat_no_spikes(self):
        detector = ChatSpikeDetector(window_size_sec=30.0, z_score_threshold=2.5)
        # 30 messages uniformly distributed over 60 seconds without hype words
        messages = [
            ChatMessage(timestamp=float(t), author=f"u{t}", text="hello how are you")
            for t in range(0, 60, 2)
        ]
        spikes = detector.process_batch(messages)
        self.assertEqual(len(spikes), 0, "Flat baseline chat should not trigger spikes")

    def test_sudden_burst_with_hype_keywords_triggers_spike(self):
        detector = ChatSpikeDetector(window_size_sec=30.0, z_score_threshold=2.5)
        messages = []
        # Baseline: 1 msg every 5 sec
        for t in range(0, 50, 5):
            messages.append(ChatMessage(timestamp=float(t), author=f"u{t}", text="gg normal gameplay"))

        # Burst at T=52s: 35 messages in 1.5 seconds packed with KEKW and CLUTCH
        for i in range(35):
            messages.append(
                ChatMessage(
                    timestamp=52.0 + (i * 0.04),
                    author=f"hype_{i}",
                    text="KEKW WTF OMG CLUTCH GOD CLIP IT NOWWW",
                )
            )

        spikes = detector.process_batch(messages)
        self.assertGreaterEqual(len(spikes), 1, "Burst should trigger at least one spike event")
        spike = spikes[0]
        self.assertGreaterEqual(spike.z_score, 1.8)
        self.assertGreater(spike.keyword_score, 1.0)
        self.assertTrue(50.0 <= spike.timestamp <= 55.0)

    def test_audio_spike_detector_rms_burst(self):
        detector = AudioSpikeDetector(rms_multiplier_threshold=2.8)
        # 30 baseline readings with low RMS (0.02)
        samples = [(float(t), 0.02) for t in range(30)]
        # Sudden shout / explosion at T=31 with high RMS (0.25)
        samples.append((31.0, 0.25))

        spikes = detector.detect_peaks_from_samples(samples)
        self.assertEqual(len(spikes), 1)
        self.assertEqual(spikes[0].timestamp, 31.0)
        self.assertEqual(spikes[0].trigger_type, "audio")

    def test_hybrid_trigger_correlation(self):
        hybrid = HybridTrigger(time_tolerance_sec=3.0)
        c_spike = SpikeEvent(timestamp=45.0, z_score=3.2, keyword_score=2.0, confidence=0.8, trigger_type="chat")
        a_spike = SpikeEvent(timestamp=46.0, z_score=3.5, keyword_score=0.0, confidence=0.85, trigger_type="audio")

        fused = hybrid.correlate([c_spike], [a_spike])
        self.assertEqual(len(fused), 1)
        self.assertEqual(fused[0].trigger_type, "hybrid")
        self.assertTrue(45.0 <= fused[0].timestamp <= 46.0)
        self.assertGreaterEqual(fused[0].confidence, 0.85)

    def test_retrospective_window_calculation_standard(self):
        extractor = ClipExtractor()
        # Spike at T=50.0s -> Window should be [T-25, T+15] = [25.0s, 65.0s] -> duration 40.0s
        start, dur = extractor.calculate_slice_window(50.0, pre_roll=25.0, post_roll=15.0, total_duration=120.0)
        self.assertEqual(start, 25.0)
        self.assertEqual(dur, 40.0)

    def test_retrospective_window_clamping_at_start(self):
        extractor = ClipExtractor()
        # Spike at T=10.0s (less than 25s into stream) -> start clamped to 0.0, duration 25.0s
        start, dur = extractor.calculate_slice_window(10.0, pre_roll=25.0, post_roll=15.0, total_duration=120.0)
        self.assertEqual(start, 0.0)
        self.assertEqual(dur, 25.0)

    def test_retrospective_window_clamping_at_end(self):
        extractor = ClipExtractor()
        # Stream total duration is 50.0s, spike at 45.0s
        start, dur = extractor.calculate_slice_window(45.0, pre_roll=25.0, post_roll=15.0, total_duration=50.0)
        self.assertEqual(start, 20.0)
        self.assertEqual(dur, 30.0)

    def test_epic_sports_mode_script_structure(self):
        engine = NarrativeEngine(voice_clone_id="vc_1792868444", language="en")
        script = engine.generate_script(mode=NarrativeMode.EPIC_SPORTS)
        self.assertEqual(script.mode, NarrativeMode.EPIC_SPORTS)
        self.assertGreater(len(script.title), 10)
        self.assertGreater(len(script.hook), 10)
        self.assertGreater(len(script.narration_text), 50)
        self.assertGreater(len(script.outro_question), 5)
        self.assertGreaterEqual(script.duration_est_sec, 20.0)
        self.assertGreaterEqual(len(script.tags), 5)

    def test_absurd_parody_mode_script_structure(self):
        engine = NarrativeEngine(voice_clone_id="vc_1792868444", language="en")
        script = engine.generate_script(mode=NarrativeMode.ABSURD_PARODY)
        self.assertEqual(script.mode, NarrativeMode.ABSURD_PARODY)
        self.assertGreater(len(script.narration_text), 50)
        self.assertIn("6gtames", [t.lower() for t in script.tags])

    def test_6gtames_channel_config_and_avatar(self):
        with open("config/channels.json") as f:
            cfg = json.load(f)
        channels = {c.get("channel_id"): c for c in cfg.get("channels", [])}
        self.assertIn("6gtames", channels, "6gtames must be registered in channels.json")

        c = channels["6gtames"]
        self.assertEqual(c["name"], "6GTAmes")
        self.assertEqual(c["language"], "en")
        self.assertEqual(c["topic_category"], "gaming")
        self.assertEqual(c["voice_clone_id"], "vc_1792868444")
        self.assertTrue(c["shorts_mode"])

        # Preflight guard avatar verification
        self.assertTrue(check_channel_avatar("6gtames"), "6gtames avatar must exist and pass preflight check")


if __name__ == "__main__":
    unittest.main()
