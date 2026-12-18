"""
Unit & Integration Tests for:
1. Channel config registration for Ali Enes (@alieneseren)
2. Sinek Beyni Harmonic Adaptive Film Scorer (voice-leading, moods, WAV output)
3. LM Studio (google/gemma-4-12b) discovery & Series Director Zero-Leak isolation
4. Full 3D Three.js + 25s Chip Zoom Intro + Adaptive BGM Remotion project inspection
"""

from __future__ import annotations

import json
import sys
import tempfile
import unittest
import wave
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parents[1]
SRC_DIR = ROOT_DIR / "src"
for p in (str(ROOT_DIR), str(SRC_DIR)):
    if p not in sys.path:
        sys.path.insert(0, p)

from connectome.adaptive_film_scorer import render_adaptive_film_bgm  # noqa: E402
from series_cast_store import get_clean_voice_catalog  # noqa: E402
from simulation_film.series_director import (  # noqa: E402
    advance_series_episode,
    create_series_from_template,
    list_series_templates,
)
from simulation_film.sim_engine import get_simulation, list_lmstudio_models  # noqa: E402
from simulation_film.sim_to_remotion import build_simulation_remotion_project  # noqa: E402
from stickman_engine.remotion_folder_studio import inspect_project  # noqa: E402


class TestKlonAkil3DAndBgm(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.tmp_dir = Path(self._tmp.name)

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def test_1_ali_enes_channel_registered(self):
        ch_file = ROOT_DIR / "config" / "channels.json"
        data = json.loads(ch_file.read_text(encoding="utf-8"))
        channels = {c["channel_id"]: c for c in data.get("channels", [])}
        self.assertIn("ali_enes", channels)
        ch = channels["ali_enes"]
        self.assertEqual(ch["name"], "Ali Enes")
        self.assertEqual(ch["youtube_handle"], "@alieneseren")
        self.assertEqual(ch["language"], "tr")
        self.assertFalse(ch["shorts_mode"])
        self.assertTrue((ROOT_DIR / "output" / "ali_enes" / "yuklenecek").is_dir())

        self.assertIn("the_simulated_mind", channels)
        en_ch = channels["the_simulated_mind"]
        self.assertEqual(en_ch["name"], "The Simulated Mind")
        self.assertEqual(en_ch["youtube_handle"], "@TheSimulatedMindd")
        self.assertEqual(en_ch["language"], "en")
        self.assertFalse(en_ch["shorts_mode"])
        self.assertTrue((ROOT_DIR / "output" / "the_simulated_mind" / "yuklenecek").is_dir())

    def test_2_adaptive_connectome_music_voice_leading(self):
        scenes = [
            {"id": "i1", "isIntro": True, "environment": "intro_cosmos", "text": "Ben Ali.", "durationInSeconds": 4.0},
            {"id": "s1", "environment": "antalya_coast", "emotion": "calm", "text": "Dalgalar vuruyor.", "durationInSeconds": 4.0},
            {"id": "s2", "environment": "ali_workshop", "emotion": "curious", "text": "Kod desenini inceledim.", "durationInSeconds": 4.0},
            {"id": "s3", "environment": "blackhole_horizon", "beatKind": "world_anomaly", "suspicion": 72, "text": "Yıldızlar dondu!", "durationInSeconds": 4.0},
        ]
        wav_out = self.tmp_dir / "bgm_connectome.wav"
        telemetry = render_adaptive_film_bgm(scenes, wav_out, seed=101)
        self.assertTrue(wav_out.is_file())
        self.assertGreater(wav_out.stat().st_size, 500_000)
        with wave.open(str(wav_out), "rb") as wf:
            self.assertEqual(wf.getnchannels(), 2)
            self.assertEqual(wf.getframerate(), 44100)
        # Voice leading kuralı ortalama aralığı <= 4.5 yarım ton bandında tutmalıdır
        self.assertLessEqual(telemetry["avg_interval_semitones"], 4.5)
        self.assertGreaterEqual(len(telemetry["moods_used"]), 3)
        self.assertEqual(len(telemetry["motif_freqs"]), 4)

    def test_3_lmstudio_discovery_and_zero_leak_series_director(self):
        lm_info = list_lmstudio_models()
        if lm_info.get("running"):
            ids = [m["name"] for m in lm_info.get("models", [])]
            self.assertTrue(any("gemma-4-12b" in m.lower() for m in ids), f"Expected gemma-4-12b in {ids}")

        tpls = {t["template_id"]: t for t in list_series_templates()}
        self.assertGreaterEqual(len(tpls), 2)
        self.assertEqual(tpls["klon_aklin_uyanisi_en"]["default_channel_id"], "the_simulated_mind")
        db_path = self.tmp_dir / "series_test.db"
        sim = create_series_from_template(
            template_id="klon_aklin_uyanisi_tr",
            channel_id="ali_enes",
            llm_provider="lmstudio",
            model_name="google/gemma-4-12b",
            db_path=db_path,
        )
        self.assertEqual(sim["llm_provider"], "lmstudio")
        self.assertEqual(sim["model_name"], "google/gemma-4-12b")
        self.assertIn("intro_config", sim)
        self.assertEqual(len(sim["intro_config"]["lines"]), 4)

        captured_ali_prompts = []

        def fake_llm(model, messages, temperature=0.85, timeout=240):
            sys_msg = messages[0]["content"]
            last_msg = messages[-1]["content"]
            if "Özgeçmişin" in sys_msg:
                captured_ali_prompts.append(sys_msg + "\n" + last_msg)
                return "[İÇ SES: Çekilişi kazandığıma inanamıyorum, cebimdeki kırmızı araba şans getirdi.] [KONUŞMA: Dr. Elena, bu sinyalin başlangıcı benim optimizasyon koduma benziyor!]"
            if "JSON nesnesi" in last_msg:
                return '{"suspicion_delta": 6, "memory_summary": "Ali çekilişi kazandı ve NASA gezisinde garip bir sinyal gördü."}'
            return "[ANLATICI: Antalya kıyısında güneş doğarken dalga tam aynı şekilde iki kez kıvrıldı.] [ELENA: Bay Enes, bu ekrandaki veriyi incelemelisiniz.]"

        ep1 = advance_series_episode(sim["id"], episode_number=1, db_path=db_path, chat_fn=fake_llm)
        self.assertEqual(ep1["episode_number"], 1)
        self.assertEqual(ep1["suspicion_after"], 6)
        self.assertGreaterEqual(len(ep1["transcript"]), 8)

        # ZERO-LEAK DOĞRULAMASI: Bölüm 1'de Ali'ye giden prompt'ta intro / gerçek değilim sızıntısı olmamalı
        joined_prompts = "\n".join(captured_ali_prompts).lower()
        self.assertNotIn("gerçek olmamışım", joined_prompts)
        self.assertNotIn("macbook", joined_prompts)
        self.assertNotIn("silikon çip", joined_prompts)

        # Çoklu konuşmacı (elena, narrator, ali) ayrıştırılmış olmalı
        speakers = {t["speaker"] for t in ep1["transcript"]}
        self.assertIn("ali", speakers)
        self.assertIn("elena", speakers)
        self.assertIn("narrator", speakers)

        # 3D Remotion + 25 sn Çip İntro + Sinek Beyni BGM çıktısı
        full_sim = get_simulation(sim["id"], db_path=db_path)
        proj_dir = build_simulation_remotion_project(
            sim=full_sim,
            days=full_sim["days"],
            aspect_ratio="16:9",
            render_mode="3d",
            include_intro=True,
            use_connectome_bgm=True,
            output_base_dir=self.tmp_dir / "remotion_3d_out",
        )
        self.assertTrue((proj_dir / "src" / "ChipZoomIntro.tsx").is_file())
        self.assertTrue((proj_dir / "src" / "SimFilmVideo3D.tsx").is_file())
        self.assertTrue((proj_dir / "public" / "audio" / "bgm_connectome.wav").is_file())

        inspected = inspect_project(str(proj_dir), get_clean_voice_catalog()["all"])
        self.assertEqual(inspected["render_engine"], "3d")
        self.assertEqual(inspected["composition_id"], "SimFilmVideo3D")
        self.assertEqual(inspected["asset_warnings"], [])
        self.assertGreaterEqual(inspected["scene_count"], 12)  # 4 intro + 8+ episode scenes


if __name__ == "__main__":
    unittest.main()
