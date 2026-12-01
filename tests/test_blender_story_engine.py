import shutil
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from fastapi.testclient import TestClient

from src.channel_manager import DEFAULT_STORY_PROFILE, ChannelManager
from src.modules.code_to_video.blender_story_engine import (
    detect_blender_binary,
    validate_blender_code,
)
from src.modules.code_to_video.engine import CodeToVideoEngine
from src.modules.code_to_video.story_voice_cast import (
    build_speaker_timeline_captions,
    parse_story_dialogue,
    tag_captions_with_speakers,
)
from src.server import app


class TestBlenderStoryEngine(unittest.TestCase):
    def test_detect_blender_binary_found(self):
        bpath = detect_blender_binary()
        self.assertIsNotNone(bpath)

    def test_validate_blender_code_blocks_unsafe_imports_and_calls(self):
        unsafe_samples = [
            "import os\nos.system('rm -rf /')",
            "import subprocess\nsubprocess.run(['ls'])",
            "from pathlib import Path\nPath('/etc/passwd').read_text()",
            "eval('1+1')",
            "open('/tmp/test', 'w').write('x')",
            "x = ().__class__.__base__.__subclasses__()",
        ]
        for code in unsafe_samples:
            ok, reason = validate_blender_code(code)
            self.assertFalse(ok, f"Expected sandbox to reject: {code!r}")
            self.assertTrue(reason)

    def test_validate_blender_code_accepts_safe_story_studio_script(self):
        safe_code = """
import math
import bpy
import bmesh
import story_studio_lib as studio

studio.setup_noir_world(fog_density=0.02)
studio.create_cobblestone_alley()
studio.create_stylized_character(name="Gezgin", loc=(0, 2.0, 0), has_lantern=True, frames=TOTAL_FRAMES)
studio.create_embers_or_rain(mode="embers", count=40, frames=TOTAL_FRAMES)
studio.setup_cinematic_camera(frames=TOTAL_FRAMES)
"""
        ok, reason = validate_blender_code(safe_code)
        self.assertTrue(ok, f"Expected valid code to pass, got: {reason}")

    def test_parse_story_dialogue_explicit_tags_and_quotes(self):
        script = (
            "[ANLATICI]: Fırtınalı gecede fenerin kapısı gıcırdadı. "
            "[ERKEK_1]: Bu anahtarı nereden buldun? "
            "[KADIN_1]: Dedemin eski sandığından çıktı. "
            "[GIZEMLI]: Fener sönmeden gitmelisiniz."
        )
        turns = parse_story_dialogue(script)
        self.assertEqual(
            [t["role"] for t in turns],
            ["narrator", "male_1", "female_1", "elder_mystery"],
        )
        self.assertIn("anahtarı", turns[1]["text"])

        prose = 'Kerem kapıyı açtı. Kadın fısıldadı: "Bu defter yarın geceye ait." Sonra karanlık çöktü.'
        prose_turns = parse_story_dialogue(prose)
        self.assertGreaterEqual(len(prose_turns), 2)
        self.assertEqual(prose_turns[0]["role"], "narrator")
        self.assertEqual(prose_turns[1]["role"], "female_1")

    def test_tag_captions_with_speakers(self):
        captions = [
            {"text": "Fenerin kapısı", "startFrame": 0, "durationInFrames": 60, "words": []},
            {"text": "Bu anahtarı ver", "startFrame": 65, "durationInFrames": 55, "words": []},
        ]
        timeline = [
            {"role": "narrator", "label": "Anlatıcı", "color": "#fbbf24", "start_sec": 0.0, "end_sec": 2.4},
            {"role": "male_1", "label": "Karakter 1 (Erkek)", "color": "#38bdf8", "start_sec": 2.5, "end_sec": 5.0},
        ]
        tagged = tag_captions_with_speakers(captions, timeline, fps=24)
        self.assertEqual(tagged[0]["speakerRole"], "narrator")
        self.assertEqual(tagged[0]["speakerColor"], "#fbbf24")
        self.assertEqual(tagged[1]["speakerRole"], "male_1")
        self.assertEqual(tagged[1]["speakerColor"], "#38bdf8")

    def test_no_edge_tts_in_story_voice_cast(self):
        svc_src = Path("src/modules/code_to_video/story_voice_cast.py").read_text(encoding="utf-8").lower()
        self.assertNotIn("import edge_tts", svc_src)
        self.assertNotIn("edge_tts.", svc_src)

    def test_channel_story_profile_deep_merge_in_temp_store(self):
        try:
            with tempfile.TemporaryDirectory() as tmp:
                cfg_file = Path(tmp) / "channels.json"
                mgr = ChannelManager(config_path=cfg_file)
                mgr.add_channel(
                    channel_id="test_story_ch",
                    name="Test Masal",
                    language="tr",
                    topic_category="story",
                )
                prof = mgr.get_story_profile("test_story_ch")
                self.assertEqual(prof["visual_engine"], "egghead_toon_story")
                self.assertEqual(prof["presentation_mode"], "host_bookends")
                self.assertEqual(prof["host"]["archetype"], "lantern_traveler")

                updated = mgr.update_story_profile(
                    "test_story_ch",
                    {"presentation_mode": "corner_pip", "host": {"cloak_hex": "#112233"}},
                )
                self.assertEqual(updated["presentation_mode"], "corner_pip")
                self.assertEqual(updated["host"]["cloak_hex"], "#112233")
                self.assertEqual(updated["host"]["archetype"], "lantern_traveler")
        finally:
            shutil.rmtree(Path("assets/characters/test_story_ch"), ignore_errors=True)

    def test_fastapi_blender_status_and_story_profile_endpoints(self):
        client = TestClient(app)
        st = client.get("/api/code-to-video/blender/status")
        self.assertEqual(st.status_code, 200)
        st_data = st.json()
        self.assertTrue(st_data["success"])
        self.assertEqual(len(st_data["archetypes"]), 5)
        self.assertEqual(len(st_data["environments"]), 5)
        self.assertEqual(len(st_data["presentation_modes"]), 4)
        self.assertIn("dramatic_reenactment", [m["id"] for m in st_data["presentation_modes"]])

        prof = client.get("/api/channels/ch_story_tr/story-profile")
        self.assertEqual(prof.status_code, 200)
        prof_data = prof.json()
        self.assertTrue(prof_data["success"])
        self.assertIn("voice_cast", prof_data["story_profile"])
        self.assertEqual(len(prof_data["story_profile"]["voice_cast"]), 6)

    def test_build_speaker_timeline_captions_covers_all_speakers(self):
        timeline = [
            {
                "role": "narrator",
                "label": "ANLATICI",
                "color": "#fbbf24",
                "start_sec": 0.0,
                "end_sec": 4.8,
                "text": "Gece yarısı eski fenerin ağır meşe kapısı kendiliğinden açıldı.",
            },
            {
                "role": "male_1",
                "label": "KARAKTER 1 (ERKEK)",
                "color": "#38bdf8",
                "start_sec": 5.05,
                "end_sec": 8.3,
                "text": "Bu demir anahtar neden hala sıcak?",
            },
            {
                "role": "female_1",
                "label": "KARAKTER 1 (KADIN)",
                "color": "#f472b6",
                "start_sec": 8.52,
                "end_sec": 11.5,
                "text": "Çünkü bizi uzun zamandır bekliyorlardı.",
            },
        ]
        caps = build_speaker_timeline_captions(timeline, fps=30, total_frames=390, max_words=3)
        roles = {c["speakerRole"]: c["speakerColor"] for c in caps}
        self.assertEqual(
            roles,
            {"narrator": "#fbbf24", "male_1": "#38bdf8", "female_1": "#f472b6"},
        )

        # Verify frames cover t=1.2s (f=36), t=6.2s (f=186), and t=9.8s (f=294) cleanly without overlaps
        for idx in range(len(caps) - 1):
            self.assertLessEqual(
                caps[idx]["startFrame"] + caps[idx]["durationInFrames"],
                caps[idx + 1]["startFrame"] + 1,
            )

        def role_at(frame: int) -> str:
            for c in caps:
                if c["startFrame"] <= frame < c["startFrame"] + c["durationInFrames"]:
                    return c["speakerRole"]
            return ""

        self.assertEqual(role_at(36), "narrator")
        self.assertEqual(role_at(186), "male_1")
        self.assertEqual(role_at(294), "female_1")

    def test_story_narrator_default_is_safe_clone_and_safezone_present(self):
        self.assertEqual(DEFAULT_STORY_PROFILE["voice_cast"]["narrator"], "vc_1792868444")
        tsx = Path("remotion/src/compositions/UserGeneratedScene.tsx").read_text(encoding="utf-8")
        self.assertIn("bottom: isVertical ? 480 : 76", tsx)
        self.assertIn("hasAuthoritativeBlenderStage", tsx)

    def test_analyze_emotion_uses_word_boundaries_for_turkish(self):
        import re
        gen_src = Path("src/chatterbox_generator.py").read_text(encoding="utf-8")
        self.assertIn("(?<!\\w)", gen_src)
        sigh_words = ["uff", "pff", "oof", "aman", "of", "ah", "eyvah", "vah", "yuh", "çüş", "yeter"]
        sample = "zamanın donduğu ormanda anahtar ve bahar geldi"
        self.assertFalse(any(re.search(rf"(?<!\w){re.escape(w)}(?!\w)", sample) for w in sigh_words))

    def test_authoritative_blender_skips_custom_tsx_even_when_code_supplied(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp_root = Path(tmp)
            remotion_pub = tmp_root / "remotion" / "public" / "media"
            remotion_pub.mkdir(parents=True, exist_ok=True)
            (tmp_root / "remotion" / "src" / "compositions").mkdir(parents=True, exist_ok=True)
            (tmp_root / "output").mkdir(parents=True, exist_ok=True)

            eng = CodeToVideoEngine(base_dir=tmp_root)
            fake_vid = tmp_root / "fake_scene.mp4"
            fake_vid.write_bytes(b"\x00" * 4096)

            def _fake_blender(*args, **kwargs):
                return {
                    "channel_id": "ch_story_tr",
                    "presentation_mode": "host_bookends",
                    "scene_videos": [str(fake_vid), str(fake_vid)],
                    "scene_durations": [2.5, 4.0],
                    "host_pip_video": None,
                    "render_fps": 24,
                    "total_sec": 0.1,
                }

            class _FakePopen:
                def __init__(self, *a, **kw):
                    self._cmd = a[0]
                    self.stdout = iter([])
                    self.returncode = 0

                def wait(self, timeout=None):
                    out_p = Path(self._cmd[4])
                    out_p.parent.mkdir(parents=True, exist_ok=True)
                    out_p.write_bytes(b"MP4DATA" * 400)
                    return 0

            opaque_tsx = """
export const VideoConfig = { title: "X", voiceText: "[ANLATICI]: Merhaba orman." };
export const GeneratedComponent = () => null;
"""
            def _fake_synth(self_vcm, text, output_path, **kw):
                Path(output_path).write_bytes(b"RIFF" + b"\x00" * 2048)
                return True

            with patch.object(eng, "materialize_component", wraps=eng.materialize_component) as mat_spy, \
                 patch.object(eng, "_run_preflight_still", return_value=None), \
                 patch("src.voice_clone_manager.VoiceCloneManager.synthesize_speech", _fake_synth), \
                 patch("src.modules.code_to_video.blender_story_engine.BlenderStoryEngine.is_available", return_value=True), \
                 patch("src.modules.code_to_video.blender_story_engine.BlenderStoryEngine.render_story_episode_blender", side_effect=_fake_blender), \
                 patch("src.modules.code_to_video.engine.subprocess.Popen", side_effect=_FakePopen), \
                 patch("src.modules.code_to_video.engine.subprocess.run"):
                res = eng.render_code_video(
                    channel_id="ch_story_tr",
                    prompt_topic="Test Orman",
                    style_preset="storybook_noir",
                    code=opaque_tsx,
                    is_vertical=True,
                    fps=30,
                    duration_sec=8.0,
                    visual_engine="blender_3d_code",
                    show_subtitles=False,
                    bgm_level="off",
                    use_story_voice_cast=False,
                )
            self.assertFalse(res["has_custom_component"])
            self.assertGreater(res["scene_videos_count"], 0)
            mat_spy.assert_any_call(None)

    def test_blender_3d_cartoon_routing_sfx_and_validation(self):
        from src.modules.code_to_video.blender_story_engine import validate_blender_code
        from src.modules.code_to_video.blender_scripts import story_studio_lib

        valid_code = "# BLENDER_SCENE_CODE\nimport story_studio_lib as studio\nstudio.create_3d_cartoon_room()"
        ok, reason = validate_blender_code(valid_code)
        self.assertTrue(ok, reason)

        bad_ok, _ = validate_blender_code("import subprocess\nsubprocess.run(['ls'])")
        self.assertFalse(bad_ok)

        with tempfile.TemporaryDirectory() as tmp:
            tmp_root = Path(tmp)
            wav_p = tmp_root / "roblox_sfx.wav"
            story_studio_lib.synthesize_roblox_sfx_track(wav_p, duration_sec=2.0)
            self.assertTrue(wav_p.exists())
            self.assertGreater(wav_p.stat().st_size, 10000)

            (tmp_root / "remotion" / "public" / "media").mkdir(parents=True, exist_ok=True)
            (tmp_root / "remotion" / "src" / "compositions").mkdir(parents=True, exist_ok=True)
            (tmp_root / "output").mkdir(parents=True, exist_ok=True)
            eng = CodeToVideoEngine(base_dir=tmp_root)

            render_calls = []

            def _fake_cartoon_render(self_b, **kw):
                render_calls.append(kw)
                out_p = Path(kw["out_mp4"])
                out_p.parent.mkdir(parents=True, exist_ok=True)
                out_p.write_bytes(b"MP43D" * 300)
                return {"out_mp4": str(out_p), "duration_sec": kw["duration_sec"]}

            with patch("src.voice_clone_manager.VoiceCloneManager.synthesize_speech", return_value=True), \
                 patch.object(eng, "materialize_component") as mat_mock, \
                 patch("src.modules.code_to_video.blender_story_engine.BlenderStoryEngine.is_available", return_value=True), \
                 patch("src.modules.code_to_video.blender_story_engine.BlenderStoryEngine.render_blender_3d_code", _fake_cartoon_render), \
                 patch("src.modules.code_to_video.engine.subprocess.run"):
                res = eng.render_code_video(
                    channel_id="standalone_zero_to_one",
                    prompt_topic="Roblox Kafede Komik Olay",
                    style_preset="visual_explainer",
                    is_vertical=True,
                    fps=60,
                    duration_sec=5.0,
                    visual_engine="blender_3d_cartoon",
                    blender_code=valid_code,
                    show_subtitles=False,
                    bgm_level="off",
                )

            self.assertEqual(res["visual_engine"], "blender_3d_cartoon")
            self.assertEqual(res["fps"], 30)
            self.assertEqual(len(render_calls), 1)
            self.assertTrue(render_calls[0]["synthesize_sfx_if_no_audio"])
            self.assertIsNotNone(render_calls[0]["save_blend_path"])
            mat_mock.assert_not_called()

    def test_blender_preview_endpoint_and_multievent_sfx_synthesis(self):
        from fastapi.testclient import TestClient
        from src.server import app
        from src.modules.code_to_video.blender_scripts import story_studio_lib

        # 1. Verify multi-layered varied SFX events render valid audio WAV
        with tempfile.TemporaryDirectory() as tmp:
            wav_p = Path(tmp) / "multi_sfx.wav"
            events = [
                {"t": 0.2, "type": "footstep_wood"},
                {"t": 0.6, "type": "footstep_wood"},
                {"t": 1.2, "type": "whoosh"},
                {"t": 1.5, "type": "ding"},
                {"t": 1.8, "type": "boing"},
                {"t": 2.2, "type": "pop"},
                {"t": 2.6, "type": "sparkle"},
                {"t": 3.0, "type": "alarm"},
                {"t": 3.4, "type": "door_slam"},
            ]
            story_studio_lib.synthesize_roblox_sfx_track(str(wav_p), duration_sec=4.0, events=events)
            self.assertTrue(wav_p.exists())
            self.assertGreater(wav_p.stat().st_size, 300000)

        # 2. Verify POST /api/code-to-video/blender/preview endpoint wiring
        client = TestClient(app)
        fake_prev = {
            "ok": True,
            "frames": [{"frame": 15, "path": "/tmp/p15.png", "data_url": "data:image/png;base64,AAAA"}],
            "width": 540,
            "height": 960,
            "blender_sec": 1.2,
        }
        with patch("src.modules.code_to_video.blender_story_engine.BlenderStoryEngine.is_available", return_value=True), \
             patch("src.modules.code_to_video.blender_story_engine.BlenderStoryEngine.render_preview_frames", return_value=fake_prev) as prev_mock:
            r = client.post("/api/code-to-video/blender/preview", json={
                "bpy_code": "# BLENDER_SCENE_CODE\nimport story_studio_lib as studio\nstudio.create_3d_cartoon_room()",
                "is_vertical": True,
                "duration_sec": 7.5,
                "preview_frames": [15, 105, 195],
            })
        self.assertEqual(r.status_code, 200)
        self.assertTrue(r.json()["ok"])
        self.assertEqual(len(r.json()["frames"]), 1)
        prev_mock.assert_called_once()

    def test_adaptive_blender_profile_tiers_and_timeout(self):
        from src.modules.code_to_video.blender_story_engine import compute_adaptive_blender_profile

        p15 = compute_adaptive_blender_profile(15.0, fps=24)
        self.assertEqual(p15["samples"], 16)
        self.assertTrue(p15["use_raytracing"])
        self.assertEqual(p15["resolution_percentage"], 100)
        self.assertEqual(p15["file_format"], "JPEG")
        self.assertFalse(p15["use_motion_blur"])
        self.assertGreaterEqual(p15["timeout_sec"], 1800)

        p30 = compute_adaptive_blender_profile(30.0, fps=24)
        self.assertEqual(p30["samples"], 12)
        self.assertTrue(p30["use_raytracing"])
        self.assertEqual(p30["resolution_percentage"], 75)

        p60 = compute_adaptive_blender_profile(60.0, fps=24)
        self.assertEqual(p60["samples"], 12)
        self.assertFalse(p60["use_raytracing"])
        self.assertEqual(p60["resolution_percentage"], 75)
        self.assertGreaterEqual(p60["timeout_sec"], 1800)

        p_ovr = compute_adaptive_blender_profile(15.0, fps=24, samples_override=20)
        self.assertEqual(p_ovr["samples"], 20)

        engine_src = Path("src/modules/code_to_video/engine.py").read_text(encoding="utf-8")
        self.assertNotIn("timeout_sec=max(420", engine_src)
        self.assertIn("progress_cb=update_progress", engine_src)

    def test_blender_code_clear_scene_and_tmp_filepath_override_still_renders(self):
        from src.modules.code_to_video.blender_story_engine import BlenderStoryEngine

        b_eng = BlenderStoryEngine()
        if not b_eng.is_available():
            self.skipTest("Blender executable not present")

        rogue_script = """# BLENDER_SCENE_CODE
import bpy
import story_studio_lib as studio

studio.clear_scene()
bpy.context.scene.render.filepath = "/tmp/"
bpy.context.scene.render.resolution_x = 1280
bpy.context.scene.render.resolution_y = 720
bpy.ops.mesh.primitive_cube_add(size=1.2, location=(0.0, 0.0, 0.6))
studio.setup_studio_3point_lighting(target_pos=(0.0, 0.0, 0.6), night=True)
studio.setup_studio_camera(location=(0.0, -3.0, 1.2), target=(0.0, 0.0, 0.6))
"""
        with tempfile.TemporaryDirectory() as tmp:
            out_mp4 = Path(tmp) / "override_test.mp4"
            res = b_eng.render_blender_3d_code(
                bpy_code=rogue_script,
                out_mp4=out_mp4,
                width=360,
                height=640,
                fps=24,
                duration_sec=0.15,
                samples=4,
                synthesize_sfx_if_no_audio=True,
            )
            self.assertTrue(out_mp4.exists())
            self.assertGreater(out_mp4.stat().st_size, 5000)
            self.assertGreaterEqual(res["frames"], 3)

    def test_blender_3d_cartoon_rejects_empty_code_instead_of_demo_fallback(self):
        from src.modules.code_to_video.engine import CodeVideoRenderError

        with tempfile.TemporaryDirectory() as tmp:
            tmp_root = Path(tmp)
            (tmp_root / "remotion" / "public" / "media").mkdir(parents=True, exist_ok=True)
            (tmp_root / "remotion" / "src" / "compositions").mkdir(parents=True, exist_ok=True)
            (tmp_root / "output").mkdir(parents=True, exist_ok=True)
            eng = CodeToVideoEngine(base_dir=tmp_root)

            with patch("src.voice_clone_manager.VoiceCloneManager.synthesize_speech", return_value=True), \
                 patch("src.modules.code_to_video.blender_story_engine.BlenderStoryEngine.is_available", return_value=True):
                with self.assertRaises(CodeVideoRenderError) as ctx:
                    eng.render_code_video(
                        channel_id="standalone_zero_to_one",
                        prompt_topic="Yanlis Numaraya Atilan Mesaj",
                        style_preset="storybook_noir",
                        is_vertical=True,
                        fps=24,
                        duration_sec=15.0,
                        visual_engine="blender_3d_cartoon",
                        blender_code="",
                        show_subtitles=False,
                        bgm_level="off",
                    )
                self.assertEqual(ctx.exception.error_type, "validation_error")

    def test_blender_meta_json_extraction_and_120kb_limit(self):
        sample_py = (
            "# BLENDER_SCENE_CODE\n"
            '# BLENDER_META_JSON {"voiceText": "Gece yarisi telefona garip bir mesaj geldi.", "description": "Ozel hikaye", "tags": ["hikaye", "gizem"]}\n'
            "import story_studio_lib as studio\n"
        )
        ok_80k, reason_80k = validate_blender_code(sample_py + ("# pad\n" * 12000))
        self.assertTrue(ok_80k, reason_80k)
        ok_130k, _ = validate_blender_code(sample_py + ("x" * 130000))
        self.assertFalse(ok_130k)

        meta = CodeToVideoEngine._extract_blender_meta_json(sample_py)
        self.assertEqual(meta["voiceText"], "Gece yarisi telefona garip bir mesaj geldi.")
        self.assertEqual(meta["description"], "Ozel hikaye")
        self.assertEqual(meta["tags"], ["hikaye", "gizem"])

    def test_blender_from_scratch_custom_2char_scene_renders(self):
        from src.modules.code_to_video.blender_story_engine import BlenderStoryEngine

        b_eng = BlenderStoryEngine()
        if not b_eng.is_available():
            self.skipTest("Blender executable not present")

        custom_script = """# BLENDER_SCENE_CODE
# BLENDER_META_JSON {"voiceText": "Saat gece ikide gelen yanlis mesaj Selin ile Kerem'i bulusturdu.", "tags": ["kafe", "mesaj"]}
import math
import story_studio_lib as studio

room = studio.build_custom_room_shell(
    name="GeceKafesi",
    width=6.2,
    depth=6.2,
    height=4.0,
    floor_kind="tile",
    wall_hex="#1f2937",
    floor_hex="#334155",
    trim_hex="#d97706",
)
col = room["collection"]

m_wood = studio.make_textured_material("KafeMasaWood", "#78350f", roughness=0.45)
m_metal = studio.make_textured_material("KafeMetal", "#111827", roughness=0.32, metallic=0.7)
m_chair = studio.make_textured_material("KafeKoltuk", "#991b1b", roughness=0.75)

# Bespoke beveled cafe table & 2 stools + warm neon table lamp + wall sign
studio.add_beveled_cylinder("KafeMasaTabla", radius1=0.62, radius2=0.62, depth=0.07, location=(0.0, 0.25, 0.80), mat=m_wood, collection=col)
studio.add_beveled_cylinder("KafeMasaAyak", radius1=0.06, radius2=0.08, depth=0.78, location=(0.0, 0.25, 0.39), mat=m_metal, collection=col)
studio.add_beveled_box("KafeSandalyeSol", (0.52, 0.52, 0.50), (-1.05, 0.25, 0.25), m_chair, bevel_width=0.03, collection=col)
studio.add_beveled_box("KafeSandalyeSag", (0.52, 0.52, 0.50), (1.05, 0.25, 0.25), m_chair, bevel_width=0.03, collection=col)
studio.make_emissive_text_panel("KafeTabela", "GECE KAFESI", width=1.65, height=0.52, bg_hex="#090d16", fg_hex="#fde68a", accent_hex="#f97316", location=(0.0, 2.95, 2.55), collection=col, emission=2.6)

selin = studio.create_blocky_cartoon_character(
    name="Selin",
    location=(-0.82, 0.05, 0.0),
    shirt_hex="#be123c",
    pants_hex="#1e293b",
    hair_hex="#451a03",
    hair_style="long",
    outfit_style="coat",
    height_scale=0.94,
    glasses=False,
    expr="surprised",
)
studio.attach_hand_prop(selin, kind="phone", hand="right", screen_text="YANLIS NO?", accent_hex="#38bdf8")

kerem = studio.create_blocky_cartoon_character(
    name="Kerem",
    location=(0.82, 0.10, 0.0),
    shirt_hex="#0f766e",
    pants_hex="#0f172a",
    hair_hex="#18181b",
    hair_style="short_bangs",
    outfit_style="hoodie",
    height_scale=1.04,
    glasses=True,
    expr="excited",
)
studio.attach_hand_prop(kerem, kind="coffee", hand="left")

studio.pose_character(selin, frame=1, root_yaw=-32, torso_rot=(6, 0, -6), arm_r_rot=(-68, 12, 0), expr="surprised")
studio.pose_character(selin, frame=TOTAL_FRAMES, root_yaw=-25, torso_rot=(2, 0, -4), arm_r_rot=(-72, 8, 0), expr="happy")
studio.pose_character(kerem, frame=1, root_yaw=34, torso_rot=(4, 0, 6), arm_l_rot=(-42, -10, 0), arm_r_rot=(-28, 12, 0), expr="excited")
studio.pose_character(kerem, frame=TOTAL_FRAMES, root_yaw=28, torso_rot=(0, 0, 4), arm_l_rot=(-48, -8, 0), arm_r_rot=(-55, 16, 0), expr="happy")

studio.add_character_blink_and_breath(selin, start_frame=1, end_frame=TOTAL_FRAMES, fps=FPS)
studio.add_character_blink_and_breath(kerem, start_frame=1, end_frame=TOTAL_FRAMES, fps=FPS)
studio.setup_studio_3point_lighting(target_pos=(0.0, 0.15, 1.25), night=True, use_volume=False)
studio.setup_camera_cuts([
    {"start_frame": 1, "end_frame": TOTAL_FRAMES, "loc_start": (0.0, -3.55, 1.52), "loc_end": (0.0, -3.20, 1.56), "target_start": (0.0, 0.25, 1.32), "target_end": (0.0, 0.25, 1.35), "lens_start": 32.0, "lens_end": 36.0, "fstop": 3.4, "focus_obj": selin["head"]},
], fps=FPS, sfx_events=SFX_EVENTS)
"""
        with tempfile.TemporaryDirectory() as tmp:
            out_mp4 = Path(tmp) / "bespoke_2char.mp4"
            out_blend = Path(tmp) / "bespoke_2char.blend"
            res = b_eng.render_blender_3d_code(
                bpy_code=custom_script,
                out_mp4=out_mp4,
                width=540,
                height=960,
                fps=24,
                duration_sec=0.25,
                samples=8,
                save_blend_path=out_blend,
                synthesize_sfx_if_no_audio=True,
            )
            self.assertTrue(out_mp4.exists())
            self.assertGreater(out_mp4.stat().st_size, 5000)
            self.assertTrue(out_blend.exists())
            self.assertNotIn("Benny", out_blend.read_bytes().decode("latin-1", errors="ignore"))
            self.assertGreaterEqual(res["frames"], 6)

    def test_blender_3d_cartoon_fails_fast_before_tts_on_empty_or_invalid_code(self):
        from src.modules.code_to_video.engine import CodeVideoRenderError

        with tempfile.TemporaryDirectory() as tmp:
            tmp_root = Path(tmp)
            (tmp_root / "remotion" / "public" / "media").mkdir(parents=True, exist_ok=True)
            (tmp_root / "remotion" / "src" / "compositions").mkdir(parents=True, exist_ok=True)
            (tmp_root / "output").mkdir(parents=True, exist_ok=True)
            eng = CodeToVideoEngine(base_dir=tmp_root)

            for bad_code in ("", "import subprocess\nsubprocess.run(['id'])", "# CITY_DIRECTOR_JSON\n{broken json"):
                with patch("src.voice_clone_manager.VoiceCloneManager.synthesize_speech") as tts_spy, \
                     patch("src.modules.code_to_video.blender_story_engine.BlenderStoryEngine.is_available", return_value=True):
                    with self.assertRaises(CodeVideoRenderError) as ctx:
                        eng.render_code_video(
                            channel_id="standalone_zero_to_one",
                            prompt_topic="Fail Fast Check",
                            style_preset="storybook_noir",
                            is_vertical=True,
                            fps=24,
                            duration_sec=15.0,
                            visual_engine="blender_3d_cartoon",
                            blender_code=bad_code,
                            show_subtitles=False,
                            bgm_level="balanced",
                        )
                    self.assertEqual(ctx.exception.error_type, "validation_error")
                    tts_spy.assert_not_called()

    def test_blender_3d_cartoon_skips_unused_tts_when_no_explicit_voice(self):
        import json as _json
        city_json = (
            '# CITY_DIRECTOR_JSON\n'
            + _json.dumps({
                "zone": "cafe_corner",
                "time_of_day": "day",
                "title": "Kafe Kontrol",
                "voiceText": "",
                "cast": [
                    {"id": "hero", "name": "Can", "role": "hero", "archetype": "adult_man"},
                    {"id": "bar", "name": "Selin", "role": "citizen", "archetype": "adult_woman", "profession": "barista", "gender": "female"},
                ],
                "vehicles": [{"kind": "taxi", "lane": "east", "t_start": 0.0, "t_end": 0.8, "honk_at": 0.4}],
                "beats": [
                    {"t_start": 0.0, "t_end": 0.4, "actor": "hero", "action": "walk", "shot": "wide_establishing"},
                    {"t_start": 0.4, "t_end": 1.0, "actor": "bar", "action": "face_check", "shot": "whip_zoom_face", "sfx": "vine_boom"},
                ],
            })
        )
        with tempfile.TemporaryDirectory() as tmp:
            tmp_root = Path(tmp)
            (tmp_root / "remotion" / "public" / "media").mkdir(parents=True, exist_ok=True)
            (tmp_root / "remotion" / "src" / "compositions").mkdir(parents=True, exist_ok=True)
            (tmp_root / "output").mkdir(parents=True, exist_ok=True)
            eng = CodeToVideoEngine(base_dir=tmp_root)

            def _fake_cartoon_render(self_b, **kw):
                out_p = Path(kw["out_mp4"])
                out_p.parent.mkdir(parents=True, exist_ok=True)
                out_p.write_bytes(b"MP4CITY" * 300)
                return {
                    "out_mp4": str(out_p),
                    "duration_sec": kw["duration_sec"],
                    "ardy_enabled": True,
                    "ardy_clips_used": ["walk_stop_turn", "walk_right"],
                }

            with patch("src.voice_clone_manager.VoiceCloneManager.synthesize_speech") as tts_spy, \
                 patch("src.modules.code_to_video.blender_story_engine.BlenderStoryEngine.is_available", return_value=True), \
                 patch("src.modules.code_to_video.blender_story_engine.BlenderStoryEngine.render_blender_3d_code", _fake_cartoon_render), \
                 patch("src.modules.code_to_video.engine.subprocess.run"):
                res = eng.render_code_video(
                    channel_id="standalone_zero_to_one",
                    prompt_topic="Capybluh Kafe Test",
                    style_preset="visual_explainer",
                    is_vertical=True,
                    fps=24,
                    duration_sec=12.0,
                    visual_engine="blender_3d_cartoon",
                    blender_code=city_json,
                    show_subtitles=False,
                    bgm_level="balanced",
                )
            tts_spy.assert_not_called()
            self.assertTrue(res["ardy_enabled"])
            self.assertIn("walk_stop_turn", res["ardy_clips_used"])
            out_dir = Path(res["final_video_path"]).parent
            self.assertTrue((out_dir / "city_director.json").exists())
            self.assertTrue((out_dir / "blender_scene.py").exists())

    def test_city_director_json_compilation_and_city_status_endpoint(self):
        from src.modules.code_to_video.city_director import compile_city_director_to_bpy, extract_city_director_json
        raw = """# CITY_DIRECTOR_JSON
        {
          "zone": "main_street",
          "time_of_day": "day",
          "cast": [
            {"id": "hero", "name": "Can", "role": "hero", "archetype": "adult_man"},
            {"id": "kid_m", "name": "Efe", "role": "citizen", "archetype": "child_boy"},
            {"id": "kid_f", "name": "Ada", "role": "citizen", "archetype": "child_girl"},
            {"id": "cop_f", "name": "Zeynep", "role": "citizen", "archetype": "adult_woman", "profession": "police", "gender": "female"},
            {"id": "doc_e", "name": "Hasan", "role": "citizen", "archetype": "elder_man", "profession": "doctor", "gender": "male"},
            {"id": "elder_f", "name": "Ayse", "role": "citizen", "archetype": "elder_woman"}
          ],
          "vehicles": [
            {"kind": "police_car", "lane": "east", "t_start": 0.0, "t_end": 0.9, "siren": true},
            {"kind": "taxi", "lane": "west", "t_start": 0.1, "t_end": 0.95, "honk_at": 0.5}
          ],
          "beats": [
            {"t_start": 0.0, "t_end": 0.35, "actor": "hero", "action": "walk", "shot": "wide_establishing"},
            {"t_start": 0.35, "t_end": 0.70, "actor": "cop_f", "action": "face_check", "shot": "whip_zoom_face", "sfx": "vine_boom"},
            {"t_start": 0.70, "t_end": 1.0, "actor": "hero", "action": "stare_deadpan", "expr": "deadpan", "shot": "reaction_closeup"}
          ]
        }"""
        spec = extract_city_director_json(raw)
        self.assertIsNotNone(spec)
        py_src = compile_city_director_to_bpy(spec)
        ok, reason = validate_blender_code(py_src)
        self.assertTrue(ok, reason)
        self.assertIn("city_studio_lib", py_src)
        self.assertIn("CitizenFactory", py_src)

        client = TestClient(app)
        st = client.get("/api/code-to-video/blender/city-status")
        self.assertEqual(st.status_code, 200)
        data = st.json()
        self.assertTrue(data["ok"])
        self.assertGreaterEqual(len(data["zones"]), 8)
        self.assertGreaterEqual(len(data["professions"]), 10)
        self.assertGreaterEqual(len(data["vehicles"]), 8)

    def test_capebluh_superhero_director_sfx_and_channel_registration(self):
        """Superhero rig/powers/shots compile cleanly, superhero SFX synthesize, and CapeBluh channel is configured."""
        import tempfile
        from pathlib import Path
        from src.channel_manager import ChannelManager
        from src.modules.code_to_video.city_director import compile_city_director_to_bpy, extract_city_director_json
        from src.modules.code_to_video.blender_story_engine import validate_blender_code
        from src.modules.code_to_video.blender_scripts.story_studio_lib import synthesize_roblox_sfx_track

        raw = """# CITY_DIRECTOR_JSON
        {
          "zone": "cafe_corner",
          "time_of_day": "day",
          "ambient_crowd": 1,
          "cast": [
            {"id": "hero", "name": "CaptainBluh", "role": "superhero", "archetype": "adult_man"},
            {"id": "barista", "name": "Mia", "profession": "barista", "gender": "female"}
          ],
          "beats": [
            {"t_start": 0.0, "t_end": 0.25, "actor": "hero", "action": "fly_hover", "shot": "wide_establishing"},
            {"t_start": 0.25, "t_end": 0.50, "actor": "hero", "action": "laser_eyes", "shot": "whip_zoom_face"},
            {"t_start": 0.50, "t_end": 0.75, "actor": "hero", "action": "hero_landing", "shot": "hero_drop_cam"},
            {"t_start": 0.75, "t_end": 1.0, "actor": "hero", "action": "fly_takeoff", "shot": "sky_follow"}
          ]
        }"""
        spec = extract_city_director_json(raw)
        self.assertIsNotNone(spec)
        py_src = compile_city_director_to_bpy(spec)
        ok, reason = validate_blender_code(py_src)
        self.assertTrue(ok, reason)
        self.assertIn("sky_follow", py_src)
        self.assertIn("hero_drop_cam", py_src)

        with tempfile.TemporaryDirectory() as td:
            out_wav = Path(td) / "hero_sfx.wav"
            synthesize_roblox_sfx_track(
                str(out_wav),
                duration_sec=3.0,
                events=[
                    {"t": 0.2, "type": "super_whoosh"},
                    {"t": 0.8, "type": "laser_zap"},
                    {"t": 1.5, "type": "teleport_pop"},
                    {"t": 2.1, "type": "boom_impact"},
                ],
            )
            self.assertTrue(out_wav.exists())
            self.assertGreater(out_wav.stat().st_size, 50000)

        ch = ChannelManager().get_channel("capebluh")
        self.assertIsNotNone(ch)
        self.assertEqual(ch.get("language"), "en")
        self.assertEqual((ch.get("story_profile") or {}).get("visual_engine"), "blender_3d_cartoon")
        self.assertEqual((ch.get("story_profile") or {}).get("render_resolution_percentage"), 75)

        import inspect
        import city_studio_lib
        from src.modules.code_to_video.blender_story_engine import BlenderStoryEngine
        self.assertTrue(hasattr(city_studio_lib, "spawn_coffee_cup_prop"))
        self.assertTrue(hasattr(city_studio_lib, "aim_laser_beams_to_target"))
        self.assertTrue(hasattr(city_studio_lib, "spawn_cartoon_explosion"))
        sig = inspect.signature(BlenderStoryEngine.render_blender_3d_code)
        self.assertIn("overlay_captions", sig.parameters)
        self.assertIn("impact_flash_frames", sig.parameters)
        self.assertIn("use_real_sfx_library", sig.parameters)

        from src.modules.code_to_video.engine import CodeToVideoEngine
        parsed_meta = CodeToVideoEngine._extract_blender_meta_json(
            '# BLENDER_SCENE_CODE\n# BLENDER_META_JSON {"title":"X","overlayCaptions":[{"text":"Hi","t_start":0,"t_end":1}],"impactFlashFrames":[126]}\nimport bpy'
        )
        self.assertEqual(len(parsed_meta.get("overlayCaptions") or []), 1)
        self.assertEqual(parsed_meta.get("impactFlashFrames"), [126])

    def test_bluhbox_v3_tv_mascot_gaming_sets_and_live_trends(self):
        """BluhBox v3 TV mascot, gaming_room/corner_store sets, watermark_text, live trend API, and channel config work."""
        import inspect
        from unittest.mock import patch
        from fastapi.testclient import TestClient
        from src.modules.code_to_video.blender_scripts import city_studio_lib
        from src.channel_manager import ChannelManager
        from src.modules.code_to_video.city_director import compile_city_director_to_bpy, extract_city_director_json
        from src.modules.code_to_video.blender_story_engine import BlenderStoryEngine, validate_blender_code
        from src.modules.code_to_video.trend_topic_engine import get_live_trends
        from src.server import app

        self.assertIn("gaming_room", city_studio_lib.CITY_ZONES)
        self.assertIn("corner_store", city_studio_lib.CITY_ZONES)
        for fn in (
            "make_brick_material", "set_tv_mascot_face", "sit_on_couch_gaming",
            "animate_door_hinge", "hands_up_surrender", "spawn_bottle_prop",
            "drop_gold_coins", "set_gaming_tv_label",
        ):
            self.assertTrue(hasattr(city_studio_lib, fn), f"Missing {fn} in city_studio_lib")

        sig = inspect.signature(BlenderStoryEngine.render_blender_3d_code)
        self.assertIn("watermark_text", sig.parameters)

        raw = """# CITY_DIRECTOR_JSON
        {
          "zone": "gaming_room",
          "time_of_day": "day",
          "watermarkText": "bluhbox",
          "overlayCaptions": [{"text": "GTA 6 Logic", "t_start": 0.0, "t_end": 2.5, "box": false}],
          "cast": [
            {"id": "tv", "name": "Bluh", "role": "tv_mascot", "shades": true, "slot": 0},
            {"id": "gf", "name": "Mia", "role": "citizen", "archetype": "adult_woman", "slot": 1}
          ],
          "beats": [
            {"t_start": 0.0, "t_end": 0.4, "actor": "tv", "action": "sit_couch", "expr": "cool", "shot": "wide_establishing"},
            {"t_start": 0.4, "t_end": 0.8, "actor": "gf", "action": "open_door", "target": "tv", "shot": "two_shot", "sfx": "door_slam"},
            {"t_start": 0.8, "t_end": 1.0, "actor": "tv", "action": "hands_up", "expr": "shocked", "shot": "reaction_closeup"}
          ]
        }"""
        spec = extract_city_director_json(raw)
        self.assertIsNotNone(spec)
        py_src = compile_city_director_to_bpy(spec)
        ok, reason = validate_blender_code(py_src)
        self.assertTrue(ok, reason)
        self.assertIn("tv_mascot", py_src)
        self.assertIn("shades", py_src)

        with patch("src.modules.code_to_video.trend_topic_engine._fetch_reddit_hot", return_value=[]), \
             patch("src.modules.code_to_video.trend_topic_engine._fetch_gaming_rss", return_value=[]), \
             patch("src.modules.code_to_video.trend_topic_engine._fetch_google_trends_rss", return_value=[]):
            tr = get_live_trends(limit=4, force_refresh=True)
            self.assertTrue(tr["ok"])
            self.assertEqual(len(tr["trends"]), 4)
            self.assertIn("suggested_hook", tr["trends"][0])
            client = TestClient(app)
            resp = client.get("/api/code-to-video/trends/live?limit=4")
            self.assertEqual(resp.status_code, 200)
            self.assertEqual(len(resp.json().get("trends") or []), 4)

        bluh = ChannelManager().get_channel("bluhbox")
        self.assertIsNotNone(bluh)
        self.assertEqual(bluh.get("youtube_handle"), "@BluhBox")
        self.assertEqual((bluh.get("story_profile") or {}).get("mascot_role"), "tv_mascot")

    def test_v4_sfx_no_marimba_topic_aware_bgm_and_plan_import_list_fields(self):
        """v4 removes hardcoded marimba bed, distinguishes topic moods for comedy/gaming, and accepts list fields in plan/import."""
        import shutil
        import tempfile
        import wave
        import numpy as np
        from pathlib import Path
        from fastapi.testclient import TestClient
        from src.dynamic_audio_provider import infer_mood_queries
        from src.modules.code_to_video.blender_scripts.story_studio_lib import synthesize_roblox_sfx_track
        from src.modules.code_to_video.blender_scripts import city_studio_lib
        from src.server import app

        for fn in ("drink_bottle_closeup_action", "cheers_bottle_clink", "spawn_coin_stack", "animate_car_door"):
            self.assertTrue(hasattr(city_studio_lib, fn), f"Missing v4 helper: {fn}")
        self.assertIn("armored_van", city_studio_lib.VEHICLE_KINDS)
        self.assertIn("convertible", city_studio_lib.VEHICLE_KINDS)

        # 1. Empty events with include_music_bed=False must be completely silent (no forced marimba loop!)
        with tempfile.TemporaryDirectory() as td:
            silent_wav = Path(td) / "no_marimba.wav"
            synthesize_roblox_sfx_track(str(silent_wav), duration_sec=2.0, events=[], include_music_bed=False)
            with wave.open(str(silent_wav), "rb") as wf:
                raw = wf.readframes(wf.getnframes())
            pcm = np.frombuffer(raw, dtype=np.int16).astype(np.float32) / 32768.0
            rms = float(np.sqrt(np.mean(pcm * pcm)))
            self.assertLess(rms, 1e-4, f"Expected silence without marimba bed, got RMS={rms}")

        # 2. Topic-aware BGM mood inference
        q_gta = infer_mood_queries(topic="Me playing GTA 6 :", category="comedy", duration_sec=24.0)
        q_silk = infer_mood_queries(topic="Silksong Boss Fight", category="comedy", duration_sec=24.0)
        q_mc = infer_mood_queries(topic="Minecraft Couch Logic", category="gaming", duration_sec=24.0)
        self.assertIn("funk", q_gta[0]["query"])
        self.assertIn("orchestral", q_silk[0]["query"])
        self.assertIn("lofi", q_mc[0]["query"])

        # 3. /api/channels/{channel_id}/plan/import accepts list-typed anahtar_kelimeler & yonergeler and returns updated plan
        tmp_out = Path(tempfile.mkdtemp(prefix="v4_plan_test_"))
        try:
            with patch("src.server.settings_mgr.get", side_effect=lambda k, d=None: str(tmp_out) if k == "output_dir" else d):
                client = TestClient(app)
                resp = client.post(
                    "/api/channels/bluhbox/plan/import",
                    json={
                        "topics": [
                            {
                                "baslik": "Me playing GTA 6 : Test Episode",
                                "konu": "Car arrives, cashier panics, bottle clink.",
                                "anahtar_kelimeler": ["gta 6", "shorts", "bluhbox"],
                                "yonergeler": ["Use brick city", "Use funk beat"],
                            }
                        ]
                    },
                )
                self.assertEqual(resp.status_code, 200)
                body = resp.json()
                self.assertTrue(body.get("success"))
                self.assertEqual(body.get("added_count"), 1)
                self.assertIsInstance(body.get("plan"), list)
                self.assertEqual(len(body["plan"]), 1)
                self.assertIn("gta 6", body["plan"][0].get("anahtar_kelimeler", ""))
        finally:
            shutil.rmtree(tmp_out, ignore_errors=True)


if __name__ == "__main__":
    unittest.main()
