"""Unit tests for the isolated 2D Puppet Comedy Shorts Studio (unittest compatible)."""

from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from src.modules.puppet_comedy import BASE_DIR, EPISODES_DIR, RENDERER_DIR
from src.modules.puppet_comedy.audio_mixer import _synth_munch_fast, _synth_stomach_growl
from src.modules.puppet_comedy.cast import resolve_cast, validate_episode
from src.modules.code_to_video.engine import CodeToVideoEngine
from src.modules.puppet_comedy.produce import load_episode, sanitize_episode_dict
from src.modules.puppet_comedy.voice_pipeline import build_episode_audio


class TestPuppetComedy(unittest.TestCase):
    def test_episode_ep01_schema_and_clones(self):
        ep = load_episode("ep01_diyetteyim")
        self.assertEqual(validate_episode(ep), [])

        cast = resolve_cast(ep)
        self.assertEqual(cast["mert"]["voice_clone_id"], "vc_alienes_kayit3_hybrid")
        self.assertEqual(cast["defne"]["voice_clone_id"], "vc_story_cast_female_young")
        self.assertEqual(cast["kaan"]["voice_clone_id"], "vc_story_cast_male_deep")

        registry_path = BASE_DIR / "data" / "voice_clones" / "registry.json"
        registry = json.loads(registry_path.read_text(encoding="utf-8"))
        available_ids = {c["id"] for c in registry.get("clones", [])}
        for cid, cfg in cast.items():
            self.assertIn(cfg["voice_clone_id"], available_ids, f"Missing clone for {cid}")

    def test_dry_run_timeline_and_captions(self):
        ep = load_episode(str(EPISODES_DIR / "ep01_diyetteyim.json"))
        with tempfile.TemporaryDirectory() as td:
            info = build_episode_audio(ep, Path(td), fps=30, dry_run_silence=True)
            self.assertTrue(Path(info["voice_wav"]).exists())
            self.assertGreater(info["duration_sec"], 15.0)
            self.assertEqual(len(info["beats"]), len(ep["beats"]))
            self.assertGreaterEqual(len(info["captions"]), 8)
            self.assertGreaterEqual(len(info["lip_env"]), int(info["duration_sec"] * 25))

            prev_end = 0.0
            for b in info["beats"]:
                self.assertGreaterEqual(b["start_sec"], prev_end - 1e-3)
                self.assertGreater(b["end_sec"], b["start_sec"])
                prev_end = b["end_sec"]

    def test_renderer_assets_and_custom_foley(self):
        for fname in ("index.html", "main.js", "puppet.js", "rig2d_kinematics.js", "sets.js", "camera.js", "overlay.js", "render.mjs"):
            self.assertTrue((RENDERER_DIR / fname).exists(), f"Missing renderer file: {fname}")

        growl = _synth_stomach_growl(1.0)
        munch = _synth_munch_fast(1.0)
        self.assertEqual(len(growl), 48000)
        self.assertEqual(len(munch), 48000)
        self.assertGreater(float(abs(growl).max()), 0.2)
        self.assertGreater(float(abs(munch).max()), 0.2)

    def test_locomotion_gaits_and_ik_poses_validate(self):
        ep = load_episode("ep01_diyetteyim")
        demo = {
            **ep,
            "id": "locomotion_check",
            "beats": [
                {
                    "id": "W1",
                    "camera": "wide",
                    "hide_furniture": True,
                    "duration": 1.5,
                    "characters": {
                        "mert": {"visible": True, "expr": "normal", "pose": "walk_tired", "gait": "walk_tired", "from_x": 180, "to_x": 820, "facing": "right"}
                    },
                    "speech": None,
                },
                {
                    "id": "W2",
                    "camera": "wide",
                    "duration": 1.2,
                    "characters": {
                        "mert": {"visible": True, "expr": "shock", "pose": "shock_jump", "facing": "right"},
                        "defne": {"visible": True, "expr": "happy", "pose": "hold_phone_ear", "facing": "left"},
                    },
                    "speech": None,
                },
            ],
        }
        self.assertEqual(validate_episode(demo), [])

    def test_sanitize_episode_dict_handles_dirty_llm_json(self):
        dirty = {
            "title": "",
            "set": "unknown_room",
            "beats": [
                {
                    "id": "B1",
                    "camera": "drone_360",
                    "fx": "laser_beams",
                    "characters": {
                        "mert": {
                            "visible": True,
                            "expr": "enraged_super",
                            "pose": "backflip",
                            "gait": "teleport",
                            "from_x": 180,
                            "to_x": 760,
                        },
                        "ghost_char": {"visible": True},
                    },
                    "speech": {"speaker": "robot", "text": "Merhaba!", "tone": "weird"},
                }
            ],
        }
        clean = sanitize_episode_dict(
            dirty,
            fallback_title="Temiz Test",
            language="tr",
            show_subtitles=False,
            bgm_level="subtle",
        )
        self.assertEqual(validate_episode(clean), [])
        self.assertEqual(clean["title"], "Temiz Test")
        self.assertFalse(clean["show_subtitles"])
        self.assertEqual(clean["bgm_level"], "subtle")
        b0 = clean["beats"][0]
        self.assertNotIn("ghost_char", b0["characters"])
        self.assertEqual(b0["camera"], "wide")
        self.assertEqual(b0["characters"]["mert"]["expr"], "normal")
        self.assertEqual(b0["characters"]["mert"]["pose"], "idle")
        self.assertEqual(b0["characters"]["mert"]["gait"], "walk_normal")
        self.assertEqual(b0["speech"]["speaker"], "mert")

        empty_clean = sanitize_episode_dict(
            {},
            fallback_title="Yedek Hikaye",
            fallback_text="Bugün diyet günü. Ama buzdolabı beni çağırıyor.",
            language="tr",
        )
        self.assertEqual(validate_episode(empty_clean), [])
        self.assertGreaterEqual(len(empty_clean["beats"]), 2)

    def test_code_to_video_engine_routes_puppet_comedy_end_to_end(self):
        payload = {
            "title": "Diyet Yürüyüşü Testi",
            "set": "kitchen_living",
            "bgm_level": "subtle",
            "show_subtitles": True,
            "beats": [
                {
                    "id": "B1",
                    "camera": "wide",
                    "duration": 0.6,
                    "characters": {
                        "mert": {
                            "visible": True,
                            "expr": "tired",
                            "pose": "walk_tired",
                            "gait": "walk_tired",
                            "from_x": 200,
                            "to_x": 540,
                            "facing": "right",
                        }
                    },
                    "speech": None,
                },
                {
                    "id": "B2",
                    "camera": "wide",
                    "duration": 0.6,
                    "characters": {
                        "mert": {"visible": True, "expr": "shock", "pose": "shock_jump", "facing": "right"},
                        "defne": {"visible": True, "expr": "happy", "pose": "hold_phone_ear", "facing": "left"},
                    },
                    "speech": None,
                },
            ],
            "_dry_run_silence": True,
        }
        with tempfile.TemporaryDirectory() as td:
            eng = CodeToVideoEngine(base_dir=td)
            meta = eng.render_code_video(
                channel_id="standalone_zero_to_one",
                prompt_topic="Diyet testi",
                visual_engine="puppet_comedy",
                storyboard_override=payload,
                language="tr",
                is_vertical=True,
                fps=30,
            )
            self.assertEqual(meta["visual_engine"], "puppet_comedy")
            self.assertTrue(meta["shorts_mode"])
            final_mp4 = Path(meta["final_video_path"])
            self.assertTrue(final_mp4.exists())
            self.assertGreater(final_mp4.stat().st_size, 1024)
            out_dir = final_mp4.parent
            for fname in ("episode.json", "meta.json", "metadata.json", "video_info.json"):
                self.assertTrue((out_dir / fname).exists(), f"Missing {fname}")


if __name__ == "__main__":
    unittest.main()
