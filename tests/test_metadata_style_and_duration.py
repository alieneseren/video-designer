"""
Tests for:
1. Channel-aware & topic-grounded story/video metadata (no hardcoded Hikaye & Masal Diyari / off-topic horror tags)
2. Per-channel custom code_video_style CRUD + normalization + FastAPI endpoints
3. 600s non-story duration support vs 185s story duration cap + VideoConfig metadata parsing
"""

import json
import shutil
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT_DIR))
sys.path.insert(0, str(ROOT_DIR / "src"))

from src.channel_manager import ChannelManager, normalize_code_video_style
from src.modules.code_to_video.story_series import split_story_hybrid
from src.modules.code_to_video.engine import CodeToVideoEngine


class TestMetadataStyleAndDuration(unittest.TestCase):
    def test_split_story_romance_niyaz_bagriyanik_no_mystery_defaults(self):
        story = (
            "[ANLATICI]: Lise ikide otobüste gördüğü kız için Ali aylar boyu bekledi. "
            "Kalbi ilk kez bu kadar hızlı çarptı.\n---\n"
            "[ANLATICI]: Sınıf arkadaşları numarasını iste dedi ama kız yanlış anlayıp reddetti.\n---\n"
            "[ANLATICI]: Yaşanmış gerçek bir lise aşkı hikayesi burada kapandı."
        )
        res = split_story_hybrid(
            raw_text=story,
            episode_count=3,
            title="18 Aylık Lise Aşkı",
            language="tr",
            channel_name="Niyaz Bağrıyanık",
            channel_handle="@NiyazBağrıyanık",
            channel_style={
                "metadata_rules": {
                    "default_tags": ["Niyaz Bağrıyanık", "Gerçek Hikaye"],
                    "default_hashtags": ["#NiyazBağrıyanık", "#GerçekHikaye"],
                    "forbidden_tags": ["Karanlık Masal", "Gizemli Hikayeler", "Gerilim"],
                }
            },
            interactive_choice_ending=False,
        )

        self.assertEqual(len(res["episodes"]), 3)
        for idx, ep in enumerate(res["episodes"], start=1):
            desc = ep["description"]
            tags = ep["tags"]
            self.assertNotIn("Hikaye & Masal Diyarı", desc)
            self.assertIn("Niyaz Bağrıyanık", desc)
            self.assertIn("@NiyazBağrıyanık", desc)
            self.assertNotIn("A ya da B", desc)
            self.assertNotIn("#Gerilim", desc)
            self.assertNotIn("#Masal", desc)
            for bad in ("Karanlık Masal", "Gizemli Hikayeler", "Gerilim"):
                self.assertNotIn(bad, tags, f"Unexpected off-topic tag {bad} in episode {idx}: {tags}")
            self.assertIn("Gerçek Hikaye", tags)

    def test_split_story_mystery_keeps_mystery_tags(self):
        story = (
            "Sisli deniz fenerinin altındaki karanlık mahzende kayıp bir ceset ve ürpertici bir lanet bulundu.\n---\n"
            "Hayaletlerin fısıltısı gecenin içinde yankılandı."
        )
        res = split_story_hybrid(
            raw_text=story,
            episode_count=2,
            title="Sisli Fenerin Laneti",
            language="tr",
            channel_name="Fenerli Kedi",
            interactive_choice_ending=True,
        )
        ep1 = res["episodes"][0]
        ep2 = res["episodes"][1]
        self.assertIn("Fenerli Kedi", ep1["description"])
        self.assertNotIn("Hikaye & Masal Diyarı", ep1["description"])
        self.assertIn("A ya da B", ep1["description"])
        self.assertNotIn("A ya da B", ep2["description"])
        self.assertTrue(any("Gizem" in t or "Gerilim" in t for t in ep1["tags"]))

    def test_extract_video_config_metadata_parses_description_tags_hashtags(self):
        code = '''
        export const VideoConfig = {
          title: "Nvidia GPU Mimarisi",
          description: "GPU çekirdeklerinin paralel hesaplama gücü.\\nKanal: Tech Deep Dive",
          tags: ["Nvidia", "GPU", "Yapay Zeka"],
          hashtags: ["#Nvidia", "#Tech"],
          durationInSeconds: 420,
          themeColor: "#10b981",
          accentColor: "#38bdf8",
          voiceText: "Bugün GPU mimarisini inceliyoruz."
        };
        '''
        meta = CodeToVideoEngine.extract_video_config_metadata(code)
        self.assertEqual(meta["title"], "Nvidia GPU Mimarisi")
        self.assertIn("GPU çekirdeklerinin", meta["description"] or "")
        self.assertEqual(meta["tags"], ["Nvidia", "GPU", "Yapay Zeka"])
        self.assertEqual(meta["hashtags"], ["#Nvidia", "#Tech"])
        self.assertEqual(meta["durationInSeconds"], 420.0)

    def test_engine_duration_limit_non_story_600_vs_story_185(self):
        src_text = (ROOT_DIR / "src" / "modules" / "code_to_video" / "engine.py").read_text(encoding="utf-8")
        self.assertIn("max_allowed_dur = 185.0 if (is_story_channel and is_vertical) else 610.0", src_text)
        self.assertIn("effective_duration_sec > 180.0 and (not is_story_channel or not is_vertical) and fps > 30", src_text)
        self.assertIn("remotion_timeout = max(900, int(effective_duration_sec * 5))", src_text)

    def test_channel_manager_code_style_crud_and_persistence(self):
        with tempfile.TemporaryDirectory() as tmp:
            cfg_tmp = Path(tmp) / "channels.json"
            shutil.copy2(ROOT_DIR / "config" / "channels.json", cfg_tmp)

            mgr = ChannelManager(config_path=str(cfg_tmp))
            seeded = mgr.get_code_video_style("niyaz_bagriyanik")
            self.assertIsNotNone(seeded)
            self.assertIn("Niyaz Bağrıyanık", seeded["style_name"])

            new_style = normalize_code_video_style({
                "style_name": "Kozmik Belgesel Shorts",
                "summary": "Derin uzay görselleri ve hızlı sayısal veri kartları.",
                "visual_direction": {
                    "theme_color": "#0ea5e9",
                    "accent_color": "#a855f7",
                    "background_mood": "Deep obsidian space nebula",
                },
                "narration_style": {
                    "tone": "Crisp documentary awe",
                    "pacing_wpm": 135,
                },
                "metadata_rules": {
                    "default_hashtags": ["#Space", "#Cosmos"],
                    "default_tags": ["Astronomy", "Space Facts"],
                    "forbidden_tags": ["Gerilim", "Horror"],
                },
                "gemini_prompt_directives": "Always include real space telescope scale comparisons.",
            })
            saved = mgr.update_code_video_style("novashorthes", new_style)
            self.assertEqual(saved["style_name"], "Kozmik Belgesel Shorts")
            self.assertEqual(saved["narration_style"]["pacing_wpm"], 135)

            mgr2 = ChannelManager(config_path=str(cfg_tmp))
            self.assertEqual(mgr2.get_code_video_style("novashorthes")["style_name"], "Kozmik Belgesel Shorts")

            ch = mgr2.get_channel("novashorthes")
            with patch("src.stickman_engine.blender_character_forge.BlenderCharacterForge.is_available", return_value=False), \
                 patch("stickman_engine.blender_character_forge.BlenderCharacterForge.is_available", return_value=False):
                mgr2.add_channel(
                    channel_id=ch["channel_id"],
                    name=ch["name"],
                    language=ch["language"],
                    topic_category=ch["topic_category"],
                    shorts_mode=ch["shorts_mode"],
                )
            self.assertEqual(mgr2.get_code_video_style("novashorthes")["style_name"], "Kozmik Belgesel Shorts")

            self.assertTrue(mgr2.delete_code_video_style("novashorthes"))
            self.assertIsNone(mgr2.get_code_video_style("novashorthes"))

    def test_fastapi_code_style_routes(self):
        from fastapi.testclient import TestClient
        import src.routers.channels as ch_router
        import src.server as server_mod

        with tempfile.TemporaryDirectory() as tmp:
            cfg_tmp = Path(tmp) / "channels.json"
            shutil.copy2(ROOT_DIR / "config" / "channels.json", cfg_tmp)

            with patch.object(ch_router, "ChannelManager", lambda: ChannelManager(config_path=str(cfg_tmp))):
                client = TestClient(server_mod.app)

                r_get = client.get("/api/channels/niyaz_bagriyanik/code-style")
                self.assertEqual(r_get.status_code, 200)
                self.assertTrue(r_get.json()["has_custom_style"])

                r_put = client.put(
                    "/api/channels/novashorthes/code-style",
                    json={"code_video_style": {"style_name": "Route Style Test", "summary": "Smoke test"}},
                )
                self.assertEqual(r_put.status_code, 200)
                self.assertEqual(r_put.json()["code_video_style"]["style_name"], "Route Style Test")

                r_list = client.get("/api/channels-and-groups")
                self.assertEqual(r_list.status_code, 200)
                items = {it["id"]: it for it in r_list.json()}
                self.assertTrue(items["novashorthes"]["has_custom_style"])
                self.assertEqual(items["novashorthes"]["code_video_style"]["style_name"], "Route Style Test")

                r_del = client.delete("/api/channels/novashorthes/code-style")
                self.assertEqual(r_del.status_code, 200)
                self.assertTrue(r_del.json()["deleted"])

    def test_existing_niyaz_series_metadata_clean(self):
        series_dir = ROOT_DIR / "output" / "niyaz_bagriyanik" / "yuklenecek" / "18_aylik_lise_aski_v3"
        if not series_dir.exists():
            self.skipTest("18_aylik_lise_aski_v3 output directory not present")

        for ep in range(1, 5):
            ep_dir = series_dir / f"bolum_{ep}"
            for fname in ("metadata.json", "meta.json", "video_info.json"):
                data = json.loads((ep_dir / fname).read_text(encoding="utf-8"))
                self.assertIn(f"Bölüm {ep}/4", data["title"])
                self.assertEqual(data["total_episodes"], 4)
                self.assertNotIn("Hikaye & Masal Diyarı", data["description"])
                self.assertIn("Niyaz Bağrıyanık", data["description"])
                self.assertNotIn("A ya da B", data["description"])
                for bad in ("Gizemli Hikayeler", "Karanlık Masal", "Gerilim"):
                    self.assertNotIn(bad, data["tags"])

    def test_blender_quality_guide_endpoint_and_payload_fields(self):
        from fastapi.testclient import TestClient
        from src.server import app, CodeVideoPayload

        client = TestClient(app)
        resp = client.get("/api/code-to-video/blender-quality-guide")
        self.assertEqual(resp.status_code, 200)
        body = resp.json()
        self.assertTrue(body.get("ok"))
        self.assertIn("Roblox tarzı Shorts", body.get("guide_markdown", ""))
        self.assertIn("AgX", body.get("guide_markdown", ""))

        payload = CodeVideoPayload(
            channel_id="standalone_zero_to_one",
            prompt_topic="Test",
            visual_engine="blender_3d_cartoon",
            custom_sets={"cafe": {"label": "KAFE", "props": []}},
            scene_beats=[{"set": "cafe", "ardy_motion": "walk_stop_turn"}],
        )
        self.assertEqual(payload.visual_engine, "blender_3d_cartoon")
        self.assertIn("cafe", payload.custom_sets)


if __name__ == "__main__":
    unittest.main()
