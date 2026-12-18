"""
Unit & Integration Tests for:
1. Clean Voice Catalog & Banned Clone Exclusion
2. Series Cast Persistence Store
3. Remotion Folder Studio (2D/3D Engine Detection, Gender Voice Suggestions, Zip-Slip Protection, Series Cast Locking)
4. Digital Twin Simulation Engine (SQLite + Mocked Ollama + Remotion Project Generation)
5. FastAPI Endpoints Smoke Tests
"""

from __future__ import annotations

import io
import json
import sys
import tempfile
import unittest
import wave
import zipfile
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parents[1]
SRC_DIR = ROOT_DIR / "src"
for p in (str(ROOT_DIR), str(SRC_DIR)):
    if p not in sys.path:
        sys.path.insert(0, p)

from fastapi.testclient import TestClient  # noqa: E402

from series_cast_store import (  # noqa: E402
    ALL_EXCLUDED_CLONE_IDS,
    delete_series_cast,
    get_clean_voice_catalog,
    get_series_cast,
    save_series_cast,
)
from stickman_engine.remotion_folder_studio import (  # noqa: E402
    extract_zip_to_workspace,
    inspect_project,
)
from simulation_film.sim_engine import (  # noqa: E402
    advance_day,
    create_simulation,
    get_simulation,
)
from simulation_film.sim_to_remotion import build_simulation_remotion_project  # noqa: E402


def _make_dummy_wav(path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with wave.open(str(path), "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(44100)
        wf.writeframes(b"\x00\x00" * 4410)


class TestSkillStudioAndSimFilm(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.tmp_dir = Path(self._tmp.name)

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def test_1_clean_voice_catalog_excludes_banned_and_groups_gender(self):
        catalog = get_clean_voice_catalog()
        all_ids = {c["id"] for c in catalog["all"]}
        self.assertTrue(all_ids.isdisjoint(ALL_EXCLUDED_CLONE_IDS))
        self.assertIn("vc_1796243800", all_ids)
        self.assertIn("vc_1796157431", all_ids)
        self.assertTrue(all(c["gender"] == "male" for c in catalog["male"]))
        self.assertTrue(all(c["gender"] == "female" for c in catalog["female"]))
        foreign_ids = {c["id"] for c in catalog["foreign_female"]}
        self.assertIn("vc_1796157722", foreign_ids)

    def test_2_series_cast_store_save_merge_and_delete(self):
        store_file = self.tmp_dir / "series_casts.json"
        rec1 = save_series_cast(
            channel_id="ch_test",
            series_slug="",
            series_title="Karakol Dosyası",
            voice_map={"komiser": "vc_1796243800", "selin": "vc_1796157431", "banned": "vc_1792868444"},
            store_file=store_file,
        )
        self.assertEqual(rec1["series_slug"], "karakol-dosyasi")
        self.assertNotIn("banned", rec1["voice_map"])

        rec2 = save_series_cast(
            channel_id="ch_test",
            series_slug="karakol-dosyasi",
            series_title="Karakol Dosyası",
            voice_map={"ajan": "vc_1796243880"},
            store_file=store_file,
        )
        self.assertEqual(rec2["voice_map"]["komiser"], "vc_1796243800")
        self.assertEqual(rec2["voice_map"]["selin"], "vc_1796157431")
        self.assertEqual(rec2["voice_map"]["ajan"], "vc_1796243880")
        self.assertIsNotNone(get_series_cast("ch_test", "karakol-dosyasi", store_file=store_file))
        self.assertTrue(delete_series_cast("ch_test", "karakol-dosyasi", store_file=store_file))
        self.assertIsNone(get_series_cast("ch_test", "karakol-dosyasi", store_file=store_file))

    def test_3_zip_slip_blocked_and_3d_gender_inspection(self):
        # Zip-Slip rejection
        bad_buf = io.BytesIO()
        with zipfile.ZipFile(bad_buf, "w") as zf:
            zf.writestr("../evil.txt", "pwned")
        with self.assertRaises(ValueError):
            extract_zip_to_workspace(bad_buf.getvalue(), target_base_dir=self.tmp_dir)

        # Valid 3D Three.js Remotion ZIP
        good_buf = io.BytesIO()
        pkg = {
            "name": "space-3d-test",
            "dependencies": {
                "remotion": "^4.0.0",
                "three": "^0.169.0",
                "@remotion/three": "^4.0.0",
            },
        }
        timeline = {
            "compositionId": "Main3D",
            "fps": 30,
            "width": 1080,
            "height": 1920,
            "renderMode": "3d",
            "characters": [
                {"id": "pilot", "name": "Kaptan Mert", "gender": "male", "suggestedVoiceId": "vc_1796243800"},
                {"id": "control", "name": "Operatör Selin", "gender": "female", "suggestedVoiceId": "vc_1796157431"},
            ],
            "scenes": [
                {"id": "s1", "speaker": "pilot", "text": "Motorlar ateşlendi!", "audioFile": "audio/s1.wav", "sfx": "sfx/ping.wav"},
                {"id": "s2", "speaker": "control", "text": "Yörüngeye girdiniz.", "audioFile": "audio/s2.wav"},
            ],
        }
        wav_path = self.tmp_dir / "ping.wav"
        _make_dummy_wav(wav_path)
        with zipfile.ZipFile(good_buf, "w") as zf:
            zf.writestr("proj/package.json", json.dumps(pkg))
            zf.writestr("proj/src/index.ts", "import { registerRoot } from 'remotion';\n")
            zf.writestr("proj/src/Root.tsx", '<Composition id="Main3D" durationInFrames={90} fps={30} width={1080} height={1920} />')
            zf.writestr("proj/src/timeline.json", json.dumps(timeline))
            zf.writestr("proj/public/sfx/ping.wav", wav_path.read_bytes())

        extracted = extract_zip_to_workspace(good_buf.getvalue(), target_base_dir=self.tmp_dir)
        catalog = get_clean_voice_catalog()
        inspected = inspect_project(str(extracted), catalog["all"])
        self.assertEqual(inspected["render_engine"], "3d")
        speakers_by_name = {s["name"]: s for s in inspected["speakers"]}
        self.assertEqual(speakers_by_name["pilot"]["gender"], "male")
        self.assertEqual(speakers_by_name["control"]["gender"], "female")
        self.assertEqual(speakers_by_name["pilot"]["suggested_clone_id"], "vc_1796243800")
        self.assertEqual(speakers_by_name["control"]["suggested_clone_id"], "vc_1796157431")
        # sfx -> sfxFile normalized cleanly without warning
        self.assertEqual(inspected["asset_warnings"], [])

    def test_4_simulation_engine_and_remotion_compiler(self):
        db_path = self.tmp_dir / "sim_test.db"
        sim = create_simulation(
            name="Test Kasaba",
            persona_name="Emre",
            persona_bio="Fırıncı çırağı",
            town_name="Sisli Koy",
            language="tr",
            model_name="gpt-oss:20b",
            db_path=db_path,
        )

        call_counter = {"n": 0}

        def fake_ollama_chat(model, messages, temperature=0.85, timeout=180):
            call_counter["n"] += 1
            last_user = messages[-1]["content"]
            if "JSON nesnesi" in last_user:
                return '{"suspicion_delta": 18, "memory_summary": "Fırıncı aynı cümleyi tekrarladı."}'
            if "Sen '" in messages[0]["content"] or "Dış Dünya" in messages[0]["content"]:
                return "Kasiyer göz kırpmadan 'Günaydın, hava güzel' dedi ve aynı saniye cümleyi tekrar etti."
            return "[İÇ SES: Bu adam az önce cümleyi birebir aynı tonda tekrarladı, tüylerim diken diken oldu.] [KONUŞMA: İyi misin abi?]"

        day1 = advance_day(
            sim["id"],
            anomaly_id="npc_loop",
            turns_count=2,
            db_path=db_path,
            chat_fn=fake_ollama_chat,
        )
        self.assertEqual(day1["day_number"], 1)
        self.assertEqual(day1["suspicion_after"], 18)
        self.assertGreaterEqual(len(day1["transcript"]), 4)

        updated = get_simulation(sim["id"], db_path=db_path)
        self.assertEqual(updated["current_day"], 1)
        self.assertEqual(updated["suspicion_score"], 18)

        proj_dir = build_simulation_remotion_project(
            sim=updated,
            days=updated["days"],
            aspect_ratio="9:16",
            render_mode="2d",
            include_intro=False,
            use_connectome_bgm=False,
            output_base_dir=self.tmp_dir / "sim_out",
        )
        catalog = get_clean_voice_catalog()
        inspected = inspect_project(str(proj_dir), catalog["all"])
        self.assertEqual(inspected["mode"], "single")
        self.assertEqual(inspected["composition_id"], "SimFilmVideo")
        self.assertEqual(inspected["asset_warnings"], [])
        self.assertGreaterEqual(inspected["scene_count"], 4)

    def test_5_fastapi_endpoints_smoke(self):
        import server  # noqa: E402

        client = TestClient(server.app)

        r1 = client.get("/api/voice-clones/catalog")
        self.assertEqual(r1.status_code, 200)
        d1 = r1.json()
        self.assertTrue(d1["success"])
        self.assertGreater(len(d1["male"]), 0)
        self.assertGreater(len(d1["female"]), 0)
        all_ids = {c["id"] for c in d1["all"]}
        self.assertTrue(all_ids.isdisjoint(ALL_EXCLUDED_CLONE_IDS))

        r2 = client.get("/api/stickman-folder/skill-template")
        self.assertEqual(r2.status_code, 200)
        self.assertIn("Universal 2D & 3D Remotion Video Director", r2.json()["content"])

        r3 = client.get("/api/series-casts")
        self.assertEqual(r3.status_code, 200)
        self.assertIsInstance(r3.json()["series"], list)

        r4 = client.get("/api/sim-film/status")
        self.assertEqual(r4.status_code, 200)
        self.assertTrue(r4.json()["success"])
        self.assertGreater(len(r4.json()["anomalies"]), 3)


if __name__ == "__main__":
    unittest.main()
