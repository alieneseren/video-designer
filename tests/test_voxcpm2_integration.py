"""Unit and API tests for VoxCPM2 multi-emotion integration across all voice clones."""

import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import numpy as np
import soundfile as sf

PROJECT_ROOT = Path(__file__).resolve().parent.parent
SRC_DIR = PROJECT_ROOT / "src"
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from voxcpm2_generator import (
    VoxCPM2AudioGenerator,
    get_emotion_presets_for_ui,
    parse_emotion_segments,
    prepare_reference_wav,
    resolve_emotion_key,
    strip_emotion_tags,
)
from voice_clone_manager import VoiceCloneManager


class TestVoxCPM2EmotionParsing(unittest.TestCase):
    def test_aliases_turkish_and_english(self):
        self.assertEqual(resolve_emotion_key("fısıltı"), "whisper")
        self.assertEqual(resolve_emotion_key("FISILTI"), "whisper")
        self.assertEqual(resolve_emotion_key("öfke"), "angry")
        self.assertEqual(resolve_emotion_key("korku"), "scared")
        self.assertEqual(resolve_emotion_key("mutlu"), "happy")
        self.assertEqual(resolve_emotion_key("heyecanlı"), "excited")
        self.assertEqual(resolve_emotion_key("üzgün"), "sad")
        self.assertEqual(resolve_emotion_key("dramatik"), "dramatic")
        self.assertEqual(resolve_emotion_key("kahkaha"), "laughing")

    def test_multi_emotion_split_and_custom_instruct(self):
        text = "[fısıltı] Sessiz ol, [2025] yılından bir sır. [öfke] Kim var orada?! [instruct: calm deep narrator] Hikaye başlıyor."
        segs = parse_emotion_segments(text)
        self.assertEqual(len(segs), 3)
        self.assertEqual(segs[0]["emotion"], "whisper")
        self.assertIn("[2025]", segs[0]["text"])
        self.assertEqual(segs[1]["emotion"], "angry")
        self.assertEqual(segs[1]["text"], "Kim var orada?!")
        self.assertEqual(segs[2]["emotion"], "custom")
        self.assertEqual(segs[2]["instruct"], "calm deep narrator")
        self.assertEqual(segs[2]["text"], "Hikaye başlıyor.")

    def test_strip_emotion_tags_preserves_non_emotion_brackets(self):
        raw = "[fısıltı] Merhaba [2025] dünyası [instruct: warm voice] nasılsın?"
        cleaned = strip_emotion_tags(raw)
        self.assertEqual(cleaned, "Merhaba [2025] dünyası nasılsın?")

    def test_ui_presets_complete(self):
        ui = get_emotion_presets_for_ui()
        ids = {item["id"] for item in ui}
        self.assertTrue({"neutral", "whisper", "angry", "scared", "happy"}.issubset(ids))


class TestReferenceWavResolution(unittest.TestCase):
    def test_pt_resolves_sibling_short_wav_and_long_wav_trims(self):
        with tempfile.TemporaryDirectory() as td:
            d = Path(td)
            short_wav = d / "voice.wav"
            short_pt = d / "voice.pt"
            sf.write(str(short_wav), np.zeros(24000 * 5, dtype=np.float32), 24000)
            short_pt.write_bytes(b"pt")

            resolved = prepare_reference_wav(str(short_pt))
            self.assertEqual(Path(resolved).resolve(), short_wav.resolve())

            long_dir = d / "long_clone"
            long_dir.mkdir()
            long_wav = long_dir / "voice.wav"
            sf.write(str(long_wav), np.zeros(16000 * 22, dtype=np.float32), 16000)
            trimmed = prepare_reference_wav(str(long_wav))
            self.assertEqual(Path(trimmed).name, "voxcpm_ref.wav")
            dur = float(sf.info(trimmed).duration)
            self.assertLessEqual(dur, 18.0)
            self.assertGreater(dur, 10.0)


class TestVoiceCloneManagerRouting(unittest.TestCase):
    def test_activate_clone_preserves_voxcpm2(self):
        mgr = VoiceCloneManager()
        fake_reg = {
            "active_id": "vc_1792868444",
            "clones": [
                {"id": "vc_hybrid_tr_m1", "name": "Melez Erkek 1", "voice_wav_path": "/tmp/v.wav"},
            ],
        }
        saved_settings = {}

        class _FakeSettingsMgr:
            def get(self, key, default=None):
                return "voxcpm2" if key == "tts_engine" else default

            def update(self, upd):
                saved_settings.update(upd)

        fake_settings = _FakeSettingsMgr()
        with mock.patch.object(mgr, "_read_registry", return_value=fake_reg), \
             mock.patch.object(mgr, "_write_registry"), \
             mock.patch("settings_manager.SettingsManager", return_value=fake_settings), \
             mock.patch("server.settings_mgr", fake_settings), \
             mock.patch.object(VoxCPM2AudioGenerator, "is_available", return_value=True):
            ok = mgr.activate_clone("vc_hybrid_tr_m1")

        self.assertTrue(ok)
        self.assertEqual(saved_settings.get("tts_engine"), "voxcpm2")
        self.assertEqual(saved_settings.get("active_voice_clone_id"), "vc_hybrid_tr_m1")

    def test_synthesize_routes_to_voxcpm2_and_bypasses_rvc(self):
        mgr = VoiceCloneManager()
        with tempfile.TemporaryDirectory() as td:
            out_wav = Path(td) / "out.wav"

            def _fake_vox_gen(self, text, lang, output_path, audio_prompt_path=None, **kwargs):
                sf.write(output_path, np.ones(4800, dtype=np.float32) * 0.1, 48000, subtype="PCM_16")
                return True, []

            with mock.patch.object(VoiceCloneManager, "_resolve_clone_tts_engine", return_value="voxcpm2"), \
                 mock.patch.object(VoxCPM2AudioGenerator, "generate", autospec=True, side_effect=_fake_vox_gen) as m_vox, \
                 mock.patch.object(VoiceCloneManager, "run_rvc_inference") as m_rvc:
                ok = mgr.synthesize_speech(
                    text="[fısıltı] Sessiz ol",
                    output_path=str(out_wav),
                    lang="tr",
                    clone_id="vc_1792868444",
                    emotion="whisper",
                )
            self.assertTrue(ok)
            self.assertTrue(out_wav.is_file())
            m_vox.assert_called_once()
            m_rvc.assert_not_called()

    def test_fallback_to_chatterbox_strips_tags_when_voxcpm2_unavailable(self):
        mgr = VoiceCloneManager()
        with tempfile.TemporaryDirectory() as td:
            out_wav = Path(td) / "cb_out.wav"
            captured = {}

            def _fake_cb_gen(self, text, lang, output_path, audio_prompt_path=None, **kwargs):
                captured["text"] = text
                sf.write(output_path, np.ones(4800, dtype=np.float32) * 0.1, 24000, subtype="PCM_16")
                return True, []

            with mock.patch.object(VoiceCloneManager, "_resolve_clone_tts_engine", return_value="chatterbox"), \
                 mock.patch("chatterbox_generator.ChatterboxAudioGenerator.generate", autospec=True, side_effect=_fake_cb_gen), \
                 mock.patch.object(VoiceCloneManager, "run_rvc_inference", return_value=False):
                ok = mgr.synthesize_speech(
                    text="[fısıltı] Gizli bir mesaj [öfke] hemen söyle!",
                    output_path=str(out_wav),
                    lang="tr",
                    clone_id="vc_hybrid_tr_m1",
                )
            self.assertTrue(ok)
            self.assertEqual(captured["text"], "Gizli bir mesaj hemen söyle!")


class TestVoiceClonesEndpoint(unittest.TestCase):
    def test_get_voice_clones_returns_voxcpm2_metadata(self):
        from fastapi.testclient import TestClient
        import server

        client = TestClient(server.app)
        res = client.get("/api/voice-clones")
        self.assertEqual(res.status_code, 200)
        body = res.json()
        self.assertIn("clones", body)
        self.assertIn("tts_engine", body)
        self.assertIn("voxcpm2_available", body)
        self.assertIn("emotions", body)
        self.assertTrue(any(e["id"] == "whisper" for e in body["emotions"]))


if __name__ == "__main__":
    unittest.main()
