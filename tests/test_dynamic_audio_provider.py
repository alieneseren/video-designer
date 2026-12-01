import json
import math
import tempfile
import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch

import numpy as np
import soundfile as sf

from src.dynamic_audio_provider import (
    append_attribution_to_description,
    format_bgm_credits_block,
    infer_mood_queries,
    is_license_allowed,
    load_bgm_history,
    record_bgm_usage,
    resolve_dynamic_bgm_package,
    search_openverse_audio,
)
from src.earshot_sfx_bridge import (
    is_earshot_available,
    synthesize_ambience_bed,
    synthesize_foley_sfx,
)


def _write_tone_mp3_or_wav(path: Path, freq: float = 220.0, dur: float = 4.0, sr: int = 24000) -> None:
    t = np.arange(int(round(dur * sr)), dtype=np.float32) / sr
    sig = (0.25 * np.sin(2 * math.pi * freq * t)).astype(np.float32)
    sf.write(str(path), sig, sr)


class TestDynamicAudioProviderAndEarshot(unittest.TestCase):
    def test_strict_commercial_license_shield(self):
        self.assertEqual(is_license_allowed("cc0"), (True, False))
        self.assertEqual(is_license_allowed("PDM"), (True, False))
        self.assertEqual(is_license_allowed("by", allow_cc_by=True), (True, True))
        self.assertEqual(is_license_allowed("by", allow_cc_by=False), (False, False))

        # Hard-blocked non-commercial / no-derivatives / share-alike licenses
        for bad in ("by-nc", "by-nd", "by-nc-nd", "by-nc-sa", "by-sa", "nc", "nd", "sampling+", ""):
            self.assertEqual(is_license_allowed(bad, allow_cc_by=True), (False, False), f"Should block {bad!r}")

    def test_auto_attribution_formatting_and_idempotency(self):
        credits = [
            {
                "track_id": "t_free",
                "title": "Public Wind",
                "creator": "Nature",
                "license": "cc0",
                "requires_attribution": False,
            },
            {
                "track_id": "t_attr_1",
                "title": "Moonlight Fable",
                "creator": "Clara Composer",
                "license": "by",
                "license_version": "4.0",
                "license_url": "https://creativecommons.org/licenses/by/4.0/",
                "foreign_landing_url": "https://freesound.org/s/12345",
                "requires_attribution": True,
            },
        ]
        # CC0-only does not clutter description
        self.assertEqual(format_bgm_credits_block([credits[0]]), "")
        self.assertEqual(append_attribution_to_description("Video özeti.", [credits[0]]), "Video özeti.")

        # CC-BY appends structured credits once and stays idempotent on repeated calls
        desc1 = append_attribution_to_description("Hikaye özeti.", credits)
        self.assertIn("🎵 Music Credits:", desc1)
        self.assertIn("Moonlight Fable", desc1)
        self.assertIn("Clara Composer", desc1)
        self.assertIn("CC BY 4.0", desc1)
        desc2 = append_attribution_to_description(desc1, credits)
        self.assertEqual(desc1, desc2)

    def test_search_openverse_filters_short_spoken_and_nc_tracks(self):
        fake_results = [
            {"id": "bad_nc", "title": "Banned NC Track", "url": "https://x.test/1.mp3", "license": "by-nc-nd", "duration": 90000, "tags": []},
            {"id": "bad_short", "title": "Short Beep", "url": "https://x.test/2.mp3", "license": "cc0", "duration": 4000, "tags": []},
            {"id": "bad_talk", "title": "Podcast Episode", "url": "https://x.test/3.mp3", "license": "cc0", "duration": 60000, "tags": [{"name": "speech"}]},
            {"id": "good_cc0", "title": "Starry Waltz", "creator": "Kai", "url": "https://x.test/4.mp3", "license": "cc0", "duration": 72000, "tags": [{"name": "orchestral"}]},
            {"id": "good_by", "title": "Sky Lanterns", "creator": "Lina", "url": "https://x.test/5.mp3", "license": "by", "license_version": "4.0", "duration": 88000, "tags": []},
        ]
        mock_resp = MagicMock(status_code=200)
        mock_resp.json.return_value = {"results": fake_results}

        with patch("src.dynamic_audio_provider.requests.get", return_value=mock_resp):
            out = search_openverse_audio("dreamy fantasy piano", allow_cc_by=True, min_duration_ms=25000)

        ids = [r["id"] for r in out]
        self.assertNotIn("bad_nc", ids)
        self.assertNotIn("bad_short", ids)
        self.assertNotIn("bad_talk", ids)
        self.assertIn("good_cc0", ids)
        self.assertIn("good_by", ids)
        by_map = {r["id"]: r for r in out}
        self.assertFalse(by_map["good_cc0"]["requires_attribution"])
        self.assertTrue(by_map["good_by"]["requires_attribution"])

    def test_channel_anti_repeat_and_multi_mood_package(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            cache_dir = root / "assets" / "music" / "dynamic_cache"
            cache_dir.mkdir(parents=True, exist_ok=True)
            t1 = root / "src1.wav"
            t2 = root / "src2.wav"
            _write_tone_mp3_or_wav(t1, freq=220.0, dur=4.0)
            _write_tone_mp3_or_wav(t2, freq=330.0, dur=4.0)

            items = [
                {
                    "id": "ov_trk_1",
                    "title": "Opening Mist",
                    "creator": "Artist A",
                    "license": "by",
                    "license_version": "4.0",
                    "license_url": "https://creativecommons.org/licenses/by/4.0/",
                    "foreign_landing_url": "https://freesound.org/s/1",
                    "url": "https://cdn.example/1.mp3",
                    "duration": 65000,
                    "requires_attribution": True,
                    "credit_record": {
                        "track_id": "ov_trk_1",
                        "title": "Opening Mist",
                        "creator": "Artist A",
                        "license": "by",
                        "license_version": "4.0",
                        "license_url": "https://creativecommons.org/licenses/by/4.0/",
                        "foreign_landing_url": "https://freesound.org/s/1",
                        "requires_attribution": True,
                    },
                },
                {
                    "id": "ov_trk_2",
                    "title": "Climax Thunder",
                    "creator": "Artist B",
                    "license": "cc0",
                    "url": "https://cdn.example/2.mp3",
                    "duration": 72000,
                    "requires_attribution": False,
                    "credit_record": {
                        "track_id": "ov_trk_2",
                        "title": "Climax Thunder",
                        "creator": "Artist B",
                        "license": "cc0",
                        "requires_attribution": False,
                    },
                },
            ]

            def _fake_dl(item, cache_dir=None, timeout=25):
                p = Path(cache_dir) / f"ov_{item['id']}.wav"
                _write_tone_mp3_or_wav(p, freq=240.0 if item["id"] == "ov_trk_1" else 360.0, dur=5.0)
                return p

            with patch("src.dynamic_audio_provider.search_openverse_audio", return_value=items), \
                 patch("src.dynamic_audio_provider.download_and_cache_track", side_effect=_fake_dl):
                # Short video #1 -> picks ov_trk_1 (requires CC-BY credit)
                pkg1 = resolve_dynamic_bgm_package(
                    topic="Bulut masalı",
                    title="Fener Kulesi",
                    category="story",
                    channel_id="ch_alpha",
                    duration_sec=30.0,
                    work_dir=root,
                    base_dir=root,
                )
                self.assertEqual(pkg1["track_id"], "ov_trk_1")
                self.assertIn("Opening Mist", pkg1["attribution_text"])

                # Short video #2 on SAME channel -> skips ov_trk_1 and picks ov_trk_2 (CC0!)
                pkg2 = resolve_dynamic_bgm_package(
                    topic="Yıldız masalı",
                    title="Gözlemevi",
                    category="story",
                    channel_id="ch_alpha",
                    duration_sec=30.0,
                    work_dir=root,
                    base_dir=root,
                )
                self.assertEqual(pkg2["track_id"], "ov_trk_2")
                self.assertEqual(pkg2["attribution_text"], "")

                # Long 120s video -> multi-mood crossfade mix combining multiple tracks
                pkg_long = resolve_dynamic_bgm_package(
                    topic="Destansı savaş",
                    title="Kale Kuşatması",
                    category="story",
                    channel_id="ch_beta",
                    duration_sec=120.0,
                    work_dir=root,
                    base_dir=root,
                )
                self.assertTrue(pkg_long["multi_mood"])
                self.assertTrue(Path(pkg_long["path"]).exists())
                self.assertGreaterEqual(len(pkg_long["credits"]), 2)

            hist = load_bgm_history(root / "data" / "bgm_usage_history.json")
            self.assertEqual(hist["ch_alpha"], ["ov_trk_1", "ov_trk_2"])

    def test_infer_mood_queries_scales_phases_with_duration(self):
        q_short = infer_mood_queries("Bulutların üstündeki fener", "Fener Kulesi", "story", 30.0)
        q_mid = infer_mood_queries("Bulutların üstündeki fener", "Fener Kulesi", "story", 85.0)
        q_long = infer_mood_queries("Fatih kuşatması savaş", "Kuşatma", "story", 150.0)
        self.assertEqual(len(q_short), 1)
        self.assertEqual(len(q_mid), 2)
        self.assertEqual(len(q_long), 3)

    def test_earshot_cpu_ambience_and_foley_synthesis(self):
        self.assertTrue(is_earshot_available())
        with tempfile.TemporaryDirectory() as td:
            cdir = Path(td)
            amb1 = synthesize_ambience_bed("gentle wind through trees", duration_sec=8.0, cache_dir=cdir)
            self.assertIsNotNone(amb1)
            self.assertTrue(amb1.exists())
            self.assertGreater(amb1.stat().st_size, 10000)
            # Second call reuses exact cached file
            amb2 = synthesize_ambience_bed("gentle wind through trees", duration_sec=8.0, cache_dir=cdir)
            self.assertEqual(amb1, amb2)

            sfx = synthesize_foley_sfx("footsteps", cache_dir=cdir)
            self.assertIsNotNone(sfx)
            self.assertTrue(sfx.exists())
            self.assertGreater(sfx.stat().st_size, 4096)


if __name__ == "__main__":
    unittest.main()
