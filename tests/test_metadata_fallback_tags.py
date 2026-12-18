"""
Regression tests ensuring valid metadata (including story descriptions mentioning WhatsApp)
is never wiped out and replaced with ["Belgesel", "İnceleme", "Eğitim", "Bilgi", "DetaylıAnaliz"],
and that future fallbacks respect channel topic_category and code_video_style.metadata_rules.
"""

import json
import sys
import tempfile
import unittest
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT_DIR))
sys.path.insert(0, str(ROOT_DIR / "src"))

from src.channel_manager import get_localized_metadata, is_bogus_fallback
from src.routers.outputs import _parse_video_folder as parse_router_video_folder
from src.server import _parse_metadata as parse_server_metadata


class TestMetadataFallbackAndTags(unittest.TestCase):
    def test_story_description_mentioning_whatsapp_not_flagged_bogus(self):
        desc = (
            "Yeğen, bu yaşanmış gerçek bir lise hikâyesidir. "
            "Yanlış anlaşılan teklif, acımasız WhatsApp şakası ve meslek lisesi kapısındaki final..."
        )
        tags = ["Niyaz Bağrıyanık", "18 Aylık Lise Aşkı", "Gerçek Hikaye", "Lise Aşkı"]
        self.assertFalse(is_bogus_fallback(desc, tags, language="tr", category="story"))

    def test_leaked_whatsapp_template_still_detected(self):
        leaked_desc = (
            "Başlık\n\nGülmekten kırıp geçiren özgün WhatsApp sohbetleri! "
            "#WhatsApp #Diyalog #Komedi"
        )
        self.assertTrue(is_bogus_fallback(leaked_desc, ["BiDublaj"], language="tr", category="story"))
        self.assertTrue(is_bogus_fallback("Temiz açıklama", ["WhatsApp"], language="tr", category="story"))

    def test_channel_metadata_rules_used_for_story_channel(self):
        niyaz_cfg = {
            "channel_id": "niyaz_bagriyanik",
            "name": "Niyaz Bağrıyanık",
            "youtube_handle": "@NiyazBağrıyanık",
            "language": "tr",
            "topic_category": "story",
            "code_video_style": {
                "metadata_rules": {
                    "default_tags": [
                        "Niyaz Bağrıyanık",
                        "Gerçek Hikaye",
                        "Sesli Hikaye",
                        "Hayat Hikayeleri",
                    ],
                    "default_hashtags": ["#NiyazBağrıyanık", "#GerçekHikaye"],
                    "forbidden_tags": ["Gerilim", "Korku"],
                }
            },
        }
        desc, tags = get_localized_metadata(
            "18 Aylık Lise Aşkı",
            language="tr",
            category="story",
            channel_config=niyaz_cfg,
        )
        self.assertIn("Niyaz Bağrıyanık", tags)
        self.assertIn("Gerçek Hikaye", tags)
        self.assertNotIn("Belgesel", tags)
        self.assertNotIn("DetaylıAnaliz", tags)
        self.assertIn("#NiyazBağrıyanık", desc)

    def test_active_and_unknown_categories_never_emit_belgesel_or_detaylianaliz(self):
        for cat, lang in [
            ("story", "tr"),
            ("story", "en"),
            ("comedy", "tr"),
            ("comedy", "en"),
            ("gaming", "en"),
            ("space", "tr"),
            ("space", "en"),
            ("custom_unknown_xyz", "tr"),
            ("yuklenecek", "tr"),
        ]:
            desc, tags = get_localized_metadata("Meslek Lisesi Kapısında Büyük Hesap", language=lang, category=cat)
            self.assertNotIn("Belgesel", tags, f"Unexpected 'Belgesel' tag for {cat}/{lang}: {tags}")
            self.assertNotIn("DetaylıAnaliz", tags, f"Unexpected 'DetaylıAnaliz' tag for {cat}/{lang}: {tags}")
            self.assertNotIn("#DetaylıAnaliz", desc)
            self.assertTrue(len(tags) >= 3, f"Expected non-empty tags for {cat}/{lang}")

    def test_outputs_router_preserves_valid_description_when_tags_empty(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            out_root = Path(tmpdir)
            vid_dir = out_root / "ch_story_tr" / "yuklenecek" / "ep_test_01"
            vid_dir.mkdir(parents=True, exist_ok=True)
            (vid_dir / "final.mp4").write_bytes(b"fake")
            (vid_dir / "metadata.json").write_text(
                json.dumps(
                    {
                        "title": "60 Milyon ve 30 Gün",
                        "description": "60 Milyon Dolar ve 30 Gün mücadelesi.",
                        "tags": [],
                        "language": "tr",
                    },
                    ensure_ascii=False,
                ),
                encoding="utf-8",
            )
            ch_cfg = {
                "channel_id": "ch_story_tr",
                "name": "Hikaye & Masal Diyarı",
                "language": "tr",
                "topic_category": "story",
            }
            parsed = parse_router_video_folder(
                folder=vid_dir,
                channel_id="ch_story_tr",
                category="yuklenecek",
                out_path=out_root,
                channel_map={"ch_story_tr": "Hikaye & Masal Diyarı"},
                channel_config=ch_cfg,
            )
            self.assertEqual(parsed["description"], "60 Milyon Dolar ve 30 Gün mücadelesi.")
            self.assertEqual(parsed["category"], "story")
            self.assertNotIn("Belgesel", parsed["tags"])
            self.assertNotIn("DetaylıAnaliz", parsed["tags"])
            self.assertIn("Gerçek Hikaye", parsed["tags"])

    def test_outputs_router_preserves_both_desc_and_tags_when_whatsapp_in_story(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            out_root = Path(tmpdir)
            vid_dir = out_root / "niyaz_bagriyanik" / "yuklenecek" / "lise_aski_test"
            vid_dir.mkdir(parents=True, exist_ok=True)
            (vid_dir / "final.mp4").write_bytes(b"fake")
            orig_desc = "00:00 GİRİŞ\nAcımasız WhatsApp şakası ve büyük final...\n#NiyazBağrıyanık"
            orig_tags = ["Niyaz Bağrıyanık", "18 Aylık Lise Aşkı", "Gerçek Hikaye"]
            (vid_dir / "metadata.json").write_text(
                json.dumps(
                    {"title": "18 Aylık Lise Aşkı", "description": orig_desc, "tags": orig_tags, "language": "tr"},
                    ensure_ascii=False,
                ),
                encoding="utf-8",
            )
            ch_cfg = {"channel_id": "niyaz_bagriyanik", "name": "Niyaz Bağrıyanık", "language": "tr", "topic_category": "story"}
            parsed = parse_router_video_folder(
                folder=vid_dir,
                channel_id="niyaz_bagriyanik",
                category="yuklenecek",
                out_path=out_root,
                channel_map={"niyaz_bagriyanik": "Niyaz Bağrıyanık"},
                channel_config=ch_cfg,
            )
            self.assertEqual(parsed["description"], orig_desc)
            self.assertEqual(parsed["tags"], orig_tags)
            self.assertEqual(parsed["category"], "story")

    def test_server_parse_metadata_ignores_folder_status_category(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            vid_dir = Path(tmpdir) / "niyaz_bagriyanik" / "yuklenecek" / "sample_ep"
            vid_dir.mkdir(parents=True, exist_ok=True)
            (vid_dir / "metadata.json").write_text(
                json.dumps({"title": "Kaderin Hesabı", "description": "", "tags": [], "language": "tr"}),
                encoding="utf-8",
            )
            meta = parse_server_metadata(vid_dir, channel_id="niyaz_bagriyanik", category="yuklenecek")
            self.assertNotIn("Belgesel", meta["tags"])
            self.assertNotIn("DetaylıAnaliz", meta["tags"])
            self.assertIn("Niyaz Bağrıyanık", meta["tags"])


if __name__ == "__main__":
    unittest.main()
