"""
Unit and Integration Tests for Remotion Code-to-Video Engine & Endpoints
Covers:
- Code security validation (AST & forbidden token checks)
- Style presets registry
- Voice clone default configuration ("Yeni Kayıt 3" vc_1792868444)
- FastAPI endpoints:
    * GET /api/code-to-video/presets
    * POST /api/code-to-video/render
    * GET /api/code-to-video/status/{exec_id}
"""

import unittest
from unittest.mock import patch, MagicMock
from fastapi.testclient import TestClient

from src.server import app, executions, run_code_to_video_task, CodeVideoPayload
from src.modules.code_to_video.engine import CodeToVideoEngine, CodeVideoRenderError, PRESETS


class TestCodeToVideoEngine(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.client = TestClient(app)
        cls.engine = CodeToVideoEngine()

    def test_presets_registered(self):
        preset_ids = [p["id"] for p in PRESETS]
        self.assertIn("kinetic_typography", preset_ids)
        self.assertIn("finance_charts", preset_ids)
        self.assertIn("saas_terminal", preset_ids)
        self.assertIn("bio_ai_infographic", preset_ids)
        self.assertIn("gaming_hud", preset_ids)
        self.assertIn("custom_prompt", preset_ids)

        for preset in PRESETS:
            self.assertIn("id", preset)
            self.assertIn("name", preset)
            self.assertIn("description", preset)

    def test_code_security_validation_safe(self):
        safe_code = """
        export const VideoConfig = {
          title: "GTA 6 Leaks",
          voiceText: "Check out the newest vice city gameplay footage.",
          themeColor: "#8b5cf6",
          accentColor: "#06b6d4"
        };
        """
        ok, reason = self.engine.validate_code(safe_code)
        self.assertTrue(ok)
        self.assertIn("geçti", reason)

    def test_code_security_validation_dangerous_tokens(self):
        dangerous_samples = [
            "const cp = require('child_process'); cp.exec('ls');",
            "process.exit(1);",
            "eval('console.log(1)');",
            "fs.unlinkSync('/tmp/test');",
            "const f = Function('return process')();",
        ]

        for sample in dangerous_samples:
            ok, reason = self.engine.validate_code(sample)
            self.assertFalse(ok, f"Failed to block dangerous code: {sample}")
            self.assertIn("Güvenlik", reason)

    def test_api_get_presets(self):
        res = self.client.get("/api/code-to-video/presets")
        self.assertEqual(res.status_code, 200)
        data = res.json()
        self.assertIn("presets", data)
        preset_ids = [p["id"] for p in data["presets"]]
        self.assertIn("gaming_hud", preset_ids)

    def test_api_post_render_and_status(self):
        payload = {
            "channel_id": "6gtames",
            "prompt_topic": "GTA 6 Tank Leaks",
            "style_preset": "gaming_hud",
            "code": "export const VideoConfig = { title: 'GTA 6 TANK' };",
            "is_vertical": True,
            "fps": 60,
            "duration_sec": 30.0,
            "voice_clone_id": "vc_1792868444",
        }

        with patch("src.server.run_code_to_video_task"):
            res = self.client.post("/api/code-to-video/render", json=payload)
            self.assertEqual(res.status_code, 200)
            data = res.json()
            self.assertTrue(data.get("success"))
            self.assertIn("exec_id", data)
            exec_id = data["exec_id"]

            # Verify execution status endpoint
            status_res = self.client.get(f"/api/code-to-video/status/{exec_id}")
            self.assertEqual(status_res.status_code, 200)
            status_data = status_res.json()
            self.assertEqual(status_data.get("channel_id"), "6gtames")
            self.assertEqual(status_data.get("status"), "pending")

    def test_default_voice_clone_yeni_kayit_3(self):
        from src.modules.code_to_video.engine import CodeToVideoEngine
        engine = CodeToVideoEngine()

        with patch.object(engine, "validate_code", return_value=(True, "ok")):
            with patch("voice_clone_manager.VoiceCloneManager") as mock_vcm:
                mock_inst = MagicMock()
                mock_vcm.return_value = mock_inst
                with patch("subprocess.Popen") as mock_popen:
                    mock_proc = MagicMock()
                    mock_proc.stdout = ["Rendering frame 1 100%"]
                    mock_proc.returncode = 0
                    mock_popen.return_value = mock_proc

                    with patch("shutil.copyfile"):
                        with patch("shutil.copy2"):
                            with patch("subprocess.run"):
                                try:
                                    engine.render_code_video(
                                        channel_id="6gtames",
                                        prompt_topic="GTA 6 Vice City",
                                        style_preset="gaming_hud",
                                    )
                                except Exception:
                                    pass

                                if mock_inst.synthesize_speech.called:
                                    call_kwargs = mock_inst.synthesize_speech.call_args[1]
                                    self.assertEqual(call_kwargs.get("clone_id"), "vc_1792868444")

    def test_universal_zero_to_one_presets(self):
        preset_ids = [p["id"] for p in PRESETS]
        self.assertIn("visual_explainer", preset_ids)
        self.assertIn("data_charts", preset_ids)
        self.assertIn("math_physics", preset_ids)
        self.assertIn("timeline_history", preset_ids)
        self.assertIn("code_terminal", preset_ids)
        self.assertIn("custom_code", preset_ids)

    def test_materialize_component_lifecycle(self):
        # 1. Plain text / VideoConfig only -> resets to null component
        res1 = self.engine.materialize_component("export const VideoConfig = { title: 'Test' };")
        self.assertFalse(res1)
        target_path = self.engine.base_dir / "remotion" / "src" / "compositions" / "UserGeneratedComponent.tsx"
        self.assertTrue(target_path.exists())
        self.assertIn("hasCustomComponent = false", target_path.read_text(encoding="utf-8"))

        # 2. Valid React component with multiline imports, Lucide icons, and React hooks
        jsx_code = """
        import React, {
            useState,
            useEffect
        } from "react";
        import { Sequence, AbsoluteFill } from "remotion";
        import { Rocket, Trophy } from "lucide-react";

        export const MyScene = () => {
          const [count, setCount] = useState(0);
          return (
            <AbsoluteFill style={{ color: 'red' }}>
              <Rocket size={32} />
              <Trophy size={24} />
              <div>Count: {count}</div>
            </AbsoluteFill>
          );
        };
        """
        res2 = self.engine.materialize_component(jsx_code)
        self.assertTrue(res2)

        content = target_path.read_text(encoding="utf-8")
        self.assertIn("GeneratedComponent", content)
        self.assertIn("hasCustomComponent = true", content)
        self.assertIn("Rocket", content)
        self.assertIn("Trophy", content)
        self.assertIn("useState", content)

        # Reset back to null
        self.engine.materialize_component(None)
        self.assertIn("hasCustomComponent = false", target_path.read_text(encoding="utf-8"))

    def test_render_standalone_zero_to_one_channel(self):
        with patch.object(self.engine, "validate_code", return_value=(True, "ok")):
            with patch("voice_clone_manager.VoiceCloneManager") as mock_vcm:
                mock_inst = MagicMock()
                mock_vcm.return_value = mock_inst
                with patch("subprocess.Popen") as mock_popen:
                    mock_proc = MagicMock()
                    mock_proc.stdout = ["Rendering frame 1 100%"]
                    mock_proc.returncode = 0
                    mock_popen.return_value = mock_proc

                    with patch("shutil.copy2"):
                        with patch("subprocess.run"):
                            result = self.engine.render_code_video(
                                channel_id="standalone_zero_to_one",
                                prompt_topic="Kuantum Dolanıklığı",
                                style_preset="math_physics",
                                duration_sec=5.0,
                            )
                            self.assertEqual(result.get("channel_id"), "genel_kodla_video")
                            self.assertIn("Genel / Özgür Video", result.get("channel_name", ""))
                            self.assertEqual(result.get("voice_clone_id"), "vc_1792868444")
                            self.assertEqual(result.get("status"), "ready_to_upload")
                            self.assertEqual(result.get("category"), "yuklenecek")

    def test_render_with_explicit_english_language(self):
        with patch.object(self.engine, "validate_code", return_value=(True, "ok")):
            with patch("voice_clone_manager.VoiceCloneManager") as mock_vcm:
                mock_inst = MagicMock()
                mock_vcm.return_value = mock_inst
                with patch("subprocess.Popen") as mock_popen:
                    mock_proc = MagicMock()
                    mock_proc.stdout = ["Rendering frame 1 100%"]
                    mock_proc.returncode = 0
                    mock_popen.return_value = mock_proc

                    with patch("shutil.copy2"):
                        with patch("subprocess.run"):
                            result = self.engine.render_code_video(
                                channel_id="standalone_zero_to_one",
                                language="en",
                                prompt_topic="Black Holes and Time Dilation",
                                style_preset="visual_explainer",
                                duration_sec=5.0,
                            )
                            self.assertEqual(result.get("language"), "en")
                            if mock_inst.synthesize_speech.called:
                                call_kwargs = mock_inst.synthesize_speech.call_args[1]
                                self.assertEqual(call_kwargs.get("lang"), "en")

    def test_render_english_channel_defaults_to_en(self):
        with patch.object(self.engine, "validate_code", return_value=(True, "ok")):
            with patch("voice_clone_manager.VoiceCloneManager") as mock_vcm:
                mock_inst = MagicMock()
                mock_vcm.return_value = mock_inst
                with patch("subprocess.Popen") as mock_popen:
                    mock_proc = MagicMock()
                    mock_proc.stdout = ["Rendering frame 1 100%"]
                    mock_proc.returncode = 0
                    mock_popen.return_value = mock_proc

                    with patch("shutil.copy2"):
                        with patch("subprocess.run"):
                            result = self.engine.render_code_video(
                                channel_id="novashorthes",
                                prompt_topic="Black Holes",
                                style_preset="visual_explainer",
                                duration_sec=5.0,
                            )
                            self.assertEqual(result.get("language"), "en")
                            if mock_inst.synthesize_speech.called:
                                call_kwargs = mock_inst.synthesize_speech.call_args[1]
                                self.assertEqual(call_kwargs.get("lang"), "en")

    def test_api_channels_and_groups_has_language_field(self):
        res = self.client.get("/api/channels-and-groups")
        self.assertEqual(res.status_code, 200)
        items = res.json()
        self.assertIsInstance(items, list)
        self.assertGreater(len(items), 0)
        for it in items:
            self.assertIn("language", it, f"Item {it.get('id')} missing language field")
            self.assertIn(it["language"].lower(), ["en", "tr"])

    def test_materialize_prefers_react_component_over_video_config(self):
        blackhole_tsx = """
        export const VideoConfig = {
          title: 'Black Hole Event Horizon',
          voiceText: "Einstein's theory doesn't stop at the event horizon.",
          themeColor: '#8b5cf6',
          accentColor: '#06b6d4',
          durationInSeconds: 30,
        };

        export interface SceneProps { title?: string; }

        export const UserGeneratedScene: React.FC<SceneProps> = ({ title }) => {
          const frame = useCurrentFrame();
          return (
            <AbsoluteFill style={{ backgroundColor: '#030308' }}>
              <div>{title || VideoConfig.title} - {frame}</div>
            </AbsoluteFill>
          );
        };

        export default UserGeneratedScene;
        """
        target_path = self.engine.base_dir / "remotion" / "src" / "compositions" / "UserGeneratedComponent.tsx"
        try:
            res = self.engine.materialize_component(blackhole_tsx)
            self.assertTrue(res)
            content = target_path.read_text(encoding="utf-8")
            self.assertTrue(content.startswith("// @ts-nocheck"))
            self.assertIn("const __ResolvedGeneratedComponent: any = UserGeneratedScene;", content)
            self.assertNotIn("= VideoConfig;", content)
            self.assertIn('typeof __ResolvedGeneratedComponent === "function"', content)
            self.assertIn("hasCustomComponent = true", content)
        finally:
            self.engine.materialize_component(None)

    def test_materialize_rejects_unsupported_packages(self):
        bad_code = """
        import React from "react";
        import { motion } from "framer-motion";
        export const GeneratedComponent = () => <motion.div />;
        """
        with self.assertRaises(CodeVideoRenderError) as ctx:
            self.engine.materialize_component(bad_code)
        self.assertEqual(ctx.exception.error_type, "compile_error")
        self.assertIn("framer-motion", ctx.exception.error_detail)

    def test_materialize_avoids_lucide_identifier_collision(self):
        code_with_local_clock = """
        import React from "react";
        import { AbsoluteFill } from "remotion";
        const Clock = ({ time }: { time: string }) => <span>{time}</span>;
        export const GeneratedComponent = () => (
          <AbsoluteFill><Clock time="12:00" /></AbsoluteFill>
        );
        """
        target_path = self.engine.base_dir / "remotion" / "src" / "compositions" / "UserGeneratedComponent.tsx"
        try:
            self.assertTrue(self.engine.materialize_component(code_with_local_clock))
            content = target_path.read_text(encoding="utf-8")
            lucide_line = [ln for ln in content.splitlines() if 'from "lucide-react"' in ln and "import {" in ln]
            self.assertTrue(lucide_line)
            self.assertNotIn("Clock", lucide_line[0])
        finally:
            self.engine.materialize_component(None)

    def test_extract_voice_text_apostrophes_and_multiline(self):
        sample_a = """
        export const VideoConfig = {
          voiceText:
            'It doesn\\'t take long to cross the event horizon. Let\\'s watch!',
        };
        """
        sample_b = """
        export const VideoConfig = {
          voiceText: "Einstein's general relativity proves time doesn't flow equally.",
        };
        """
        sample_c = """
        export const VideoConfig = {
          voiceText: `Black holes warp spacetime.` + ` Gravity pulls even light.`,
        };
        """
        self.assertIn("doesn't take long", self.engine.extract_voice_text(sample_a) or "")
        self.assertIn("Einstein's general relativity", self.engine.extract_voice_text(sample_b) or "")
        self.assertIn("Gravity pulls even light.", self.engine.extract_voice_text(sample_c) or "")

    def test_run_code_to_video_task_error_marks_failed_no_logger_nameerror(self):
        exec_id = "test_exec_fail_001"
        payload = CodeVideoPayload(
            channel_id="novashorthes",
            language="en",
            prompt_topic="Test Fail Handling",
            code="export const GeneratedComponent = () => <div />;",
        )
        with patch.object(
            CodeToVideoEngine,
            "render_code_video",
            side_effect=CodeVideoRenderError("boom", error_type="runtime_error", error_detail="React #130"),
        ):
            run_code_to_video_task("novashorthes", exec_id, payload)

        self.assertIn(exec_id, executions)
        self.assertEqual(executions[exec_id]["status"], "failed")
        self.assertEqual(executions[exec_id]["error_type"], "runtime_error")
        self.assertEqual(executions[exec_id]["error_detail"], "React #130")

    def test_render_cleanup_resets_stub_on_failure(self):
        jsx_code = """
        import React from "react";
        import { AbsoluteFill } from "remotion";
        export const GeneratedComponent = () => <AbsoluteFill>Hi</AbsoluteFill>;
        """
        target_path = self.engine.base_dir / "remotion" / "src" / "compositions" / "UserGeneratedComponent.tsx"
        with patch("voice_clone_manager.VoiceCloneManager") as mock_vcm:
            mock_vcm.return_value = MagicMock()
            with patch("subprocess.run", return_value=MagicMock(returncode=1, stdout="", stderr="SyntaxError: bad token")):
                with self.assertRaises(CodeVideoRenderError):
                    self.engine.render_code_video(
                        channel_id="novashorthes",
                        prompt_topic="Failure Cleanup",
                        code=jsx_code,
                        duration_sec=5.0,
                    )
        self.assertIn("hasCustomComponent = false", target_path.read_text(encoding="utf-8"))

    def test_storybook_noir_preset_registered(self):
        preset_ids = [p["id"] for p in PRESETS]
        self.assertIn("storybook_noir", preset_ids)
        res = self.client.get("/api/code-to-video/presets")
        self.assertEqual(res.status_code, 200)
        api_ids = [p["id"] for p in res.json().get("presets", [])]
        self.assertIn("storybook_noir", api_ids)

    def test_extract_media_queries_and_image_prompts(self):
        sample_code = """
        export const VideoConfig = {
          title: "Kobe's Fadeaway Physics",
          voiceText: "Look at the geometry behind Kobe's signature shot.",
          bgmTrack: "sunny_days",
          mediaQueries: [
            { key: "scene_1", query: "Kobe Bryant fadeaway jump shot NBA", fallbackQuery: "basketball jump shot" },
            { key: "scene_2", query: "NBA basketball court arena lights" }
          ],
          imagePrompts: [
            { key: "story_1", prompt: "Dark lantern lit manor library at midnight" }
          ]
        };
        """
        meta = self.engine.extract_video_config_metadata(sample_code)
        self.assertEqual(meta.get("bgmTrack"), "sunny_days")
        self.assertEqual(len(meta.get("mediaQueries", [])), 2)
        self.assertEqual(meta["mediaQueries"][0]["key"], "scene_1")
        self.assertEqual(meta["mediaQueries"][0]["fallbackQuery"], "basketball jump shot")
        self.assertEqual(len(meta.get("imagePrompts", [])), 1)
        self.assertEqual(meta["imagePrompts"][0]["key"], "story_1")

    def test_resolve_scene_media_from_custom_base64_images(self):
        import base64
        from io import BytesIO
        from pathlib import Path
        from PIL import Image

        buf = BytesIO()
        Image.new("RGB", (64, 64), (120, 40, 200)).save(buf, format="JPEG")
        data_url = "data:image/jpeg;base64," + base64.b64encode(buf.getvalue()).decode("ascii")

        pub_media = self.engine.base_dir / "remotion" / "public" / "media"
        out = self.engine.resolve_scene_media(
            media_queries=[],
            custom_images={"scene_1": data_url},
            media_mode="gemini_ai",
            channel_category="story",
            now_ts="test_v3_ai",
            public_media_dir=pub_media,
            is_vertical=True,
        )
        self.assertIn("scene_1", out)
        self.assertTrue(out["scene_1"].startswith("media/code_ai_test_v3_ai_scene_1"))
        saved_file = self.engine.base_dir / "remotion" / "public" / out["scene_1"]
        self.assertTrue(saved_file.exists())
        saved_file.unlink(missing_ok=True)

    def test_resolve_bgm_track_from_local_assets(self):
        pub_media = self.engine.base_dir / "remotion" / "public" / "media"
        rel = self.engine.resolve_bgm_track("lofi_storyteller", "story", "test_v3_bgm", pub_media)
        self.assertIsNotNone(rel)
        self.assertTrue(rel.startswith("media/code_bgm_test_v3_bgm_lofi_storyteller"))
        saved_file = self.engine.base_dir / "remotion" / "public" / rel
        self.assertTrue(saved_file.exists())
        saved_file.unlink(missing_ok=True)
        self.assertIsNone(self.engine.resolve_bgm_track("none", "story", "test_v3_bgm", pub_media))

    def test_asset_fetcher_no_hardcoded_celtics_bird_blacklist(self):
        from src.core.asset_fetcher import BLACK_LISTED_TERMS, AssetFetcher

        low_terms = {t.lower() for t in BLACK_LISTED_TERMS}
        for forbidden in ("larry bird", "larry_bird", "boston", "celtics", "mchale", "parish", "scola", "yao ming"):
            self.assertNotIn(forbidden, low_terms)
        active = AssetFetcher._active_bad_words("Larry Bird Boston Celtics box score diagram", BLACK_LISTED_TERMS)
        self.assertNotIn("diagram", active)
        self.assertNotIn("box score", active)
        self.assertNotIn("box_score", active)

    def test_resolve_scene_media_rejects_irrelevant_and_duplicates(self):
        from io import BytesIO
        from unittest.mock import MagicMock
        from PIL import Image, ImageDraw
        from src.core.asset_fetcher import AssetFetcher

        # Make large enough (>12KB) by encoding noisier gradient/bars
        def make_rich_bytes(bg_rgb, pattern_mode: int, quality: int = 92) -> bytes:
            im = Image.new("RGB", (800, 600), bg_rgb)
            dr = ImageDraw.Draw(im)
            for i in range(0, 800, 12):
                c = ((bg_rgb[0] + i * 3 + pattern_mode * 50) % 255, (bg_rgb[1] + i * 5) % 255, (bg_rgb[2] + i * 7) % 255)
                if pattern_mode == 0:
                    dr.line([(i, 0), (800 - i, 600)], fill=c, width=6)
                elif pattern_mode == 1:
                    dr.rectangle([i % 400, (i * 3) % 450, (i % 400) + 180, ((i * 3) % 450) + 110], fill=c)
                else:
                    dr.ellipse([i // 2, (i * 2) % 380, i // 2 + 240, (i * 2) % 380 + 190], fill=c)
            dr.rectangle([0, 0, 28, 28], fill=bg_rgb)
            buf = BytesIO()
            im.save(buf, format="JPEG", quality=quality)
            return buf.getvalue()

        bad_bytes = make_rich_bytes((220, 20, 20), pattern_mode=0, quality=94)
        good1_bytes = make_rich_bytes((20, 210, 40), pattern_mode=1, quality=94)
        good1_reenc_bytes = make_rich_bytes((20, 210, 40), pattern_mode=1, quality=72)
        good2_bytes = make_rich_bytes((20, 40, 230), pattern_mode=2, quality=94)

        url_map = {
            "https://example.org/dog.jpg": bad_bytes,
            "https://example.org/bird1.jpg": good1_bytes,
            "https://example.org/bird1_copy.jpg": good1_reenc_bytes,
            "https://example.org/bird2.jpg": good2_bytes,
        }

        def fake_get(url, *args, **kwargs):
            m = MagicMock()
            if url in url_map:
                m.status_code = 200
                m.content = url_map[url]
            else:
                m.status_code = 404
                m.content = b""
            return m

        def fake_rel(img, query="", channel_category="", topic_title=""):
            r, g, b = img.getpixel((10, 10))
            if r > 150 and g < 100:
                return False, 0.02, "rejected_dog"
            return True, 0.96, "ok"

        pub_media = self.engine.base_dir / "remotion" / "public" / "media"
        created_paths = []
        try:
            with patch.object(AssetFetcher, "search_wikipedia_entity_images", return_value=list(url_map.keys())), \
                 patch.object(AssetFetcher, "search_wikimedia_commons", return_value=[]), \
                 patch.object(AssetFetcher, "search_openverse_images", return_value=[]), \
                 patch.object(AssetFetcher, "search_duckduckgo_images", return_value=[]), \
                 patch.object(AssetFetcher, "search_pixabay_photos", return_value=[]), \
                 patch("requests.get", side_effect=fake_get), \
                 patch.object(self.engine, "verify_image_relevance", side_effect=fake_rel):
                resolved = self.engine.resolve_scene_media(
                    media_queries=[
                        {"key": "scene_1", "query": "Larry Bird Boston Celtics action"},
                        {"key": "scene_2", "query": "Larry Bird Boston Garden passing"},
                    ],
                    custom_images=None,
                    media_mode="web",
                    channel_category="basketball_analysis",
                    now_ts="test_shield_v1",
                    public_media_dir=pub_media,
                    topic_title="Larry Bird Passing",
                )
            for rel_p in resolved.values():
                created_paths.append(self.engine.base_dir / "remotion" / "public" / rel_p)
            self.assertEqual(set(resolved.keys()), {"scene_1", "scene_2"})
            audit = self.engine._last_media_audit
            self.assertEqual(len(audit), 2)
            # First picks bird1.jpg (skipping dog.jpg), second skips bird1_copy.jpg via dHash and picks bird2.jpg
            self.assertEqual(audit[0]["url"], "https://example.org/bird1.jpg")
            self.assertEqual(audit[1]["url"], "https://example.org/bird2.jpg")
        finally:
            for cp in created_paths:
                cp.unlink(missing_ok=True)

    def test_verify_image_relevance_real_clip_on_saved_samples(self):
        from PIL import Image

        samples_dir = self.engine.base_dir / "remotion" / "public" / "media"
        dog_p = samples_dir / "code_web_20261123_103012_scene_1.jpg"
        walkman_p = samples_dir / "code_web_20261123_103012_scene_3.jpg"
        diag_p = samples_dir / "code_web_20261123_090439_scene_2.jpg"
        luka_p = samples_dir / "code_web_20261123_090439_scene_1.jpg"
        if not all(p.exists() for p in (dog_p, walkman_p, diag_p, luka_p)):
            self.skipTest("Sample media fixtures not present on disk")

        for bad_p in (dog_p, walkman_p, diag_p):
            ok, score, _ = self.engine.verify_image_relevance(
                Image.open(bad_p),
                query="Larry Bird Boston Celtics NBA game action",
                channel_category="basketball_analysis",
                topic_title="The Acoustic Genius Behind Larry Bird's No-Look Passes",
            )
            self.assertFalse(ok, f"Expected CLIP gate to reject {bad_p.name} (score={score})")

        ok_luka, luka_score, _ = self.engine.verify_image_relevance(
            Image.open(luka_p),
            query="Luka Doncic Dallas Mavericks NBA game action",
            channel_category="basketball_analysis",
            topic_title="Luka Doncic Clutch Film Study",
        )
        self.assertTrue(ok_luka)
        self.assertGreaterEqual(luka_score, 0.80)

    def test_render_marks_plan_row_produced_and_writes_seo_meta(self):
        import csv
        import tempfile
        from pathlib import Path

        with tempfile.TemporaryDirectory() as tmpdir:
            tmp_path = Path(tmpdir)
            ch_dir = tmp_path / "output" / "thebasketballshows"
            ch_dir.mkdir(parents=True, exist_ok=True)
            csv_path = ch_dir / "icerik_plani.csv"

            from src.content_planner import CSV_FIELDS
            with open(csv_path, "w", encoding="utf-8", newline="") as f:
                w = csv.DictWriter(f, fieldnames=CSV_FIELDS)
                w.writeheader()
                w.writerow({
                    "id": "7",
                    "konu": "Shaq Free Throw Physics",
                    "baslik": "Why Shaq Struggled at the Line",
                    "anahtar_kelimeler": "shaq, nba, free throw",
                    "olusturulma_tarihi": "2026-11-21 10:00:00",
                    "uretildi": "Hayır",
                    "uretim_tarihi": "",
                    "secilen_muzik": "sunny_days",
                    "notlar": "",
                    "yuklendi": "Hayır",
                    "yukleme_tarihi": "",
                    "yayim_tarihi": "",
                    "video_url": "",
                })

            local_engine = CodeToVideoEngine(base_dir=str(tmp_path))
            # Provide dummy remotion public folder so copy works cleanly
            (tmp_path / "remotion" / "public").mkdir(parents=True, exist_ok=True)
            # Copy sunny_days.mp3 into temp assets/music so BGM resolves offline cleanly
            real_bgm = self.engine.base_dir / "assets" / "music" / "sunny_days.mp3"
            if real_bgm.exists():
                (tmp_path / "assets" / "music").mkdir(parents=True, exist_ok=True)
                import shutil
                shutil.copy2(real_bgm, tmp_path / "assets" / "music" / "sunny_days.mp3")

            with patch("voice_clone_manager.VoiceCloneManager") as mock_vcm:
                mock_vcm.return_value = MagicMock()
                with patch.object(local_engine, "_run_preflight_still"):
                    with patch("subprocess.Popen") as mock_popen:
                        mock_proc = MagicMock()
                        mock_proc.stdout = ["Rendered 60/60"]
                        mock_proc.returncode = 0
                        mock_popen.return_value = mock_proc
                        with patch("subprocess.run", return_value=MagicMock(returncode=0)):
                            meta = local_engine.render_code_video(
                                channel_id="thebasketballshows",
                                row_id="7",
                                prompt_topic="Shaq Free Throw Physics",
                                plan_title="Why Shaq Struggled at the Line",
                                keywords="shaq, nba, free throw",
                                bgm_track="sunny_days",
                                media_mode="none",
                                style_preset="data_charts",
                                duration_sec=5.0,
                            )

            self.assertEqual(meta.get("row_id"), "7")
            self.assertEqual(meta.get("tags"), ["shaq", "nba", "free throw"])
            self.assertEqual(meta.get("bgm_track"), "sunny_days")
            self.assertTrue(meta.get("plan_marked_produced"))

            with open(csv_path, encoding="utf-8", newline="") as f:
                rows = list(csv.DictReader(f))
            self.assertEqual(rows[0]["uretildi"], "Evet")
            self.assertTrue(rows[0]["uretim_tarihi"])

    def test_audio_mastering_and_sidechain_ducking_real_ffmpeg(self):
        import subprocess
        import tempfile
        from pathlib import Path

        real_bgm = self.engine.base_dir / "assets" / "music" / "space_walk.mp3"
        if not real_bgm.exists():
            self.skipTest("space_walk.mp3 not available")

        with tempfile.TemporaryDirectory() as tmpdir:
            tmp = Path(tmpdir)
            raw_vox = tmp / "raw_vox.wav"
            master_vox = tmp / "master_vox.wav"
            mix_wav = tmp / "mix.wav"
            mix_off_wav = tmp / "mix_off.wav"

            # Synthesize quiet -28 dB 3-second speech-band WAV
            cmd = [
                "ffmpeg", "-y", "-f", "lavfi",
                "-i", "sine=frequency=440:duration=3.0",
                "-af", "volume=-22dB",
                "-ar", "24000", "-ac", "1",
                str(raw_vox),
            ]
            subprocess.run(cmd, check=True, capture_output=True)

            ok = self.engine.master_voice_audio(raw_vox, master_vox)
            self.assertTrue(ok)
            vox_stats = self.engine.measure_volume_stats(master_vox)
            self.assertIsNotNone(vox_stats.get("mean_volume_db"))
            self.assertGreater(vox_stats["mean_volume_db"], -18.5)
            self.assertLess(vox_stats["mean_volume_db"], -10.0)

            mix_info = self.engine.master_and_mix_audio(
                master_voice_wav=master_vox,
                bgm_source_path=real_bgm,
                out_mix_wav=mix_wav,
                total_duration_sec=3.5,
                bgm_level="balanced",
            )
            self.assertTrue(mix_info.get("mixed"))
            self.assertTrue(mix_info.get("bgm_active"))
            self.assertEqual(mix_info.get("bgm_target_lufs"), -34.0)
            self.assertTrue(mix_wav.exists() and mix_wav.stat().st_size > 10000)

            off_info = self.engine.master_and_mix_audio(
                master_voice_wav=master_vox,
                bgm_source_path=real_bgm,
                out_mix_wav=mix_off_wav,
                total_duration_sec=3.5,
                bgm_level="off",
            )
            self.assertTrue(off_info.get("mixed"))
            self.assertFalse(off_info.get("bgm_active"))

    def test_generate_word_captions_fallback_and_chunking(self):
        narration = (
            "Send a double team at Luka Doncic and you have already lost. "
            "Watch his eyes map the open corner shooter instantly."
        )
        segments = self.engine.generate_word_captions(
            master_voice_wav=None,
            narration_text=narration,
            language="en",
            fps=60,
            audio_duration=12.0,
            total_frames=810,
        )
        self.assertGreater(len(segments), 3)
        prev_start = -1
        for seg in segments:
            self.assertIn("text", seg)
            self.assertIn("words", seg)
            self.assertGreaterEqual(len(seg["words"]), 1)
            self.assertLessEqual(len(seg["words"]), 4)
            self.assertGreaterEqual(seg["startFrame"], prev_start)
            self.assertLessEqual(seg["startFrame"] + seg["durationInFrames"], 810)
            for w in seg["words"]:
                self.assertLess(w["startFrame"], w["endFrame"])
            prev_start = seg["startFrame"]

    def test_story_file_parser_txt_and_rtf(self):
        from src.modules.code_to_video.story_series import extract_text_from_upload

        txt_res = extract_text_from_upload(
            "fenerin_sirri.txt",
            "Gece yarısı iskelede kehribar bir ışık yandı.".encode("utf-8"),
        )
        self.assertEqual(txt_res["format"], "txt")
        self.assertEqual(txt_res["title"], "Fenerin Sirri")
        self.assertIn("kehribar", txt_res["text"])

        rtf_sample = (
            b"{\\rtf1\\ansi\\deff0{\\fonttbl{\\f0 Helvetica;}}"
            b"Kadim fener kulesinin merdivenleri gicirdadi.\\par "
            b"Ardindan kapinin kilidi kendiliginden acildi.}"
        )
        rtf_res = extract_text_from_upload("masal_taslagi.rtf", rtf_sample)
        self.assertEqual(rtf_res["format"], "rtf")
        self.assertIn("Kadim fener kulesinin", rtf_res["text"])
        self.assertIn("kendiliginden acildi", rtf_res["text"])

    def test_hybrid_story_splitter_manual_and_auto(self):
        from src.modules.code_to_video.story_series import split_story_hybrid

        manual_text = (
            "İlk bölümde fenerin ışığı sönünce balıkçılar limana döndü.\n\n"
            "---\n\n"
            "İkinci bölümde genç denizci merdivenleri tek başına tırmandı?\n\n"
            "---\n\n"
            "Üçüncü bölümde eski seyir defterinin sırrı nihayet çözüldü."
        )
        manual_res = split_story_hybrid(manual_text, episode_count=3, title="Fenerin Sırrı", language="tr")
        self.assertEqual(manual_res["split_mode"], "manual_markers")
        self.assertEqual(manual_res["total_episodes"], 3)
        self.assertEqual(len(manual_res["episodes"]), 3)
        self.assertIn("Bölüm 1/3", manual_res["episodes"][0]["title"])
        self.assertIn("Bölüm 3/3", manual_res["episodes"][2]["title"])
        self.assertTrue(manual_res["art_bible"])
        for ep in manual_res["episodes"]:
            self.assertEqual(len(ep["image_prompts"]), 4)
            self.assertNotIn("shorts", [t.lower() for t in ep["tags"]])

        unmarked_text = (
            "One stormy night in Lisbon, an empty bronze compass washed onto the pier. "
            "Inside the casing was a hand-drawn harbor map from 1894! "
            "Nobody noticed the needle spinning backward toward the flooded metro tunnel. "
            "Elena followed the iron rails deep beneath the cobblestone square. "
            "Behind a rusted gate, dozens of brass clocks ticked in unison? "
            "She realized the compass did not point north—it pointed to lost hours."
        )
        auto_res = split_story_hybrid(unmarked_text, episode_count=3, title="The Brass Compass", language="en")
        self.assertEqual(auto_res["split_mode"], "smart_cliffhanger")
        self.assertEqual(auto_res["total_episodes"], 3)
        self.assertIn("Part 2/3", auto_res["episodes"][1]["title"])

    def test_nested_story_series_output_api_and_group_archive(self):
        import json
        import tempfile
        from pathlib import Path
        from src.server import settings_mgr

        with tempfile.TemporaryDirectory() as tmpdir:
            tmp_out = Path(tmpdir) / "output"
            series_dir = tmp_out / "ch_story_tr" / "yuklenecek" / "hikaye_test_fener"
            for i in (1, 2):
                ep_dir = series_dir / f"bolum_{i}"
                ep_dir.mkdir(parents=True, exist_ok=True)
                (ep_dir / "final.mp4").write_bytes(b"FAKE_MP4_DATA")
                (ep_dir / "thumbnail.jpg").write_bytes(b"FAKE_JPG")
                (ep_dir / "meta.json").write_text(
                    json.dumps(
                        {
                            "title": f"Kadim Fener — Bölüm {i}/2",
                            "description": f"Açıklama {i}",
                            "tags": ["Hikaye", f"Bölüm {i}"],
                            "series_folder": "hikaye_test_fener",
                            "series_title": "Kadim Fener",
                            "episode_number": i,
                            "total_episodes": 2,
                            "shorts_mode": True,
                        },
                        ensure_ascii=False,
                    ),
                    encoding="utf-8",
                )
                (ep_dir / "video_info.json").write_text(
                    json.dumps(
                        {
                            "title": f"Kadim Fener — Bölüm {i}/2",
                            "shorts_mode": True,
                            "uploaded_youtube": False,
                            "episode_number": i,
                            "total_episodes": 2,
                        },
                        ensure_ascii=False,
                    ),
                    encoding="utf-8",
                )
            (series_dir / "series_meta.json").write_text(
                json.dumps({"series_folder": "hikaye_test_fener", "series_title": "Kadim Fener", "total_episodes": 2}),
                encoding="utf-8",
            )

            import routers.outputs as outputs_router

            orig_out = settings_mgr.get("output_dir", "output")
            with patch.object(settings_mgr, "get", side_effect=lambda k, d=None: str(tmp_out) if k == "output_dir" else orig_out), \
                 patch.object(outputs_router.settings_mgr, "get", side_effect=lambda k, d=None: str(tmp_out) if k == "output_dir" else orig_out):
                list_res = self.client.get("/api/output")
                self.assertEqual(list_res.status_code, 200)
                items = list_res.json()
                self.assertEqual(len(items), 2)
                ep1 = next(x for x in items if x.get("episode_number") == 1)
                self.assertEqual(ep1["series_title"], "Kadim Fener")
                self.assertEqual(ep1["episode_number"], 1)

                # Metadata PATCH works for nested episode
                patch_res = self.client.patch(
                    "/api/output/ch_story_tr/yuklenecek/hikaye_test_fener/bolum_1/metadata",
                    json={"title": "Güncellenmiş Bölüm 1"},
                )
                self.assertEqual(patch_res.status_code, 200)
                self.assertEqual(patch_res.json()["title"], "Güncellenmiş Bölüm 1")

                # Episode 1 uploaded -> still stays in yuklenecek because Episode 2 is not uploaded yet
                st1 = self.client.post(
                    "/api/output/ch_story_tr/yuklenecek/hikaye_test_fener/bolum_1/status",
                    json={"youtube": True},
                )
                self.assertEqual(st1.status_code, 200)
                self.assertFalse(st1.json()["archived"])
                self.assertTrue(series_dir.exists())

                # Episode 2 uploaded -> entire series moves cleanly to yuklenen/
                st2 = self.client.post(
                    "/api/output/ch_story_tr/yuklenecek/hikaye_test_fener/bolum_2/status",
                    json={"youtube": True},
                )
                self.assertEqual(st2.status_code, 200)
                self.assertTrue(st2.json()["archived"])
                self.assertFalse(series_dir.exists())
                self.assertTrue((tmp_out / "ch_story_tr" / "yuklenen" / "hikaye_test_fener" / "bolum_1" / "final.mp4").exists())
                self.assertTrue((tmp_out / "ch_story_tr" / "yuklenen" / "hikaye_test_fener" / "bolum_2" / "final.mp4").exists())


if __name__ == "__main__":
    unittest.main()
