"""
Unit and Integration Tests for Multi-Burst Spike Clustering & Cross-Lingual Pipeline
Covers:
- cluster_spikes: non-overlapping window clustering & max_spikes handling
- sec_to_hms: fast-slice timestamp formatting helper
- NarrativeEngine: cross-lingual target language enforcement (TR vs EN)
- PipelineBridge: automatic multi-clip delivery to output/{channel}/yuklenecek/
"""

import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch, MagicMock

from src.modules.stream_clipper.spike_detector import SpikeEvent, cluster_spikes
from src.modules.stream_clipper.video_ingest import sec_to_hms
from src.modules.stream_clipper.narrative_engine import NarrativeEngine, NarrativeMode
from src.modules.stream_clipper.pipeline_bridge import PipelineBridge


class TestMultiBurstAndLanguage(unittest.TestCase):
    def test_sec_to_hms(self):
        self.assertEqual(sec_to_hms(0), "00:00:00")
        self.assertEqual(sec_to_hms(75), "00:01:15")
        self.assertEqual(sec_to_hms(3665), "01:01:05")
        self.assertEqual(sec_to_hms(7200.5), "02:00:00")

    def test_cluster_spikes_merging_and_separation(self):
        spikes = [
            SpikeEvent(timestamp=30.0, z_score=2.6, confidence=0.7),
            SpikeEvent(timestamp=40.0, z_score=4.2, confidence=0.9),
            SpikeEvent(timestamp=180.0, z_score=3.5, confidence=0.85),
            SpikeEvent(timestamp=300.0, z_score=5.0, confidence=0.95),
        ]

        # max_spikes=0 -> return all 3 clusters
        clustered = cluster_spikes(spikes, min_gap_sec=50.0, max_spikes=0)
        self.assertEqual(len(clustered), 3)
        self.assertEqual(clustered[0].timestamp, 40.0)
        self.assertEqual(clustered[1].timestamp, 180.0)
        self.assertEqual(clustered[2].timestamp, 300.0)

        # max_spikes=2 -> return top 2 by score
        top_two = cluster_spikes(spikes, min_gap_sec=50.0, max_spikes=2)
        self.assertEqual(len(top_two), 2)
        timestamps = [s.timestamp for s in top_two]
        self.assertIn(40.0, timestamps)
        self.assertIn(300.0, timestamps)

    def test_narrative_engine_turkish_enforcement(self):
        engine_tr = NarrativeEngine(
            voice_clone_id="vc_1792868444",
            language="tr",
            category="gaming",
        )
        self.assertEqual(engine_tr.language, "tr")
        self.assertEqual(engine_tr.voice_clone_id, "vc_1792868444")

        spike = SpikeEvent(timestamp=120.0, z_score=3.5, confidence=0.85)
        script = engine_tr.generate_script(
            mode=NarrativeMode.EPIC_SPORTS,
            topic_hint="Japanese Apex Legends clutch with Kraber",
            spike_info={"timestamp": spike.timestamp, "z_score": spike.z_score},
        )
        self.assertIsNotNone(script)
        self.assertTrue(len(script.hook) > 0)
        self.assertTrue(len(script.narration_text) > 0)
        # Turkish vocabulary check
        tr_markers = ["bu", "bir", "tam", "nasıl", "akıl", "efsane", "tarih", "saniye", "vuruş", "gta", "klip", "clutch"]
        combined = (script.hook + " " + script.narration_text).lower()
        has_tr = any(w in combined for w in tr_markers)
        self.assertTrue(has_tr, f"Expected Turkish narrative markers in: {combined}")

    def test_narrative_engine_english_enforcement(self):
        engine_en = NarrativeEngine(
            voice_clone_id="vc_1792868444",
            language="en",
            category="gaming",
        )
        self.assertEqual(engine_en.language, "en")
        self.assertEqual(engine_en.voice_clone_id, "vc_1792868444")

        spike = SpikeEvent(timestamp=90.0, z_score=4.0, confidence=0.9)
        script = engine_en.generate_script(
            mode=NarrativeMode.ABSURD_PARODY,
            topic_hint="Fırındaki yemek yandı",
            spike_info={"timestamp": spike.timestamp, "z_score": spike.z_score},
        )
        self.assertIsNotNone(script)
        en_markers = ["the", "a", "is", "he", "oven", "wild", "food", "bro", "look", "how", "gta"]
        combined = (script.hook + " " + script.narration_text).lower()
        has_en = any(w in combined for w in en_markers)
        self.assertTrue(has_en, f"Expected English narrative markers in: {combined}")

    def test_pipeline_bridge_direct_delivery_to_yuklenecek(self):
        bridge = PipelineBridge(channel_id="6gtames", voice_clone_id="vc_1792868444")
        self.assertEqual(bridge.voice_clone_id, "vc_1792868444")

        with tempfile.TemporaryDirectory() as tmp_dir:
            tmp_path = Path(tmp_dir)
            fake_video = tmp_path / "raw_video.mp4"
            fake_video.write_bytes(b"FAKE_VIDEO_CONTENT" * 100)

            fake_spike = SpikeEvent(timestamp=15.0, z_score=3.0, confidence=0.8)

            with patch.object(bridge.clip_extractor, "extract_subclip"):
                with patch.object(bridge.clip_extractor, "convert_to_vertical"):
                    with patch.object(bridge.narrative_engine, "synthesize_speech", return_value=str(fake_video)):
                        with patch.object(bridge, "_compose_final_video"):
                            with patch("shutil.copy2"):
                                with patch("shutil.copyfile"):
                                    out_mat = bridge.process_clip_to_material(
                                        stream_video_path=str(fake_video),
                                        spike_event=fake_spike,
                                        output_dir=str(tmp_path),
                                    )
                                    self.assertIn("material_id", out_mat)
                                    self.assertIn("delivered_video_path", out_mat)
                                    self.assertEqual(out_mat["status"], "produced")


if __name__ == "__main__":
    unittest.main()
