import json
import os
import tempfile
import time
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

from src.channel_manager import ChannelManager
from src.channel_pulse import (
    cleanup_broken_folders,
    get_channel_videos,
    get_pulse_summary,
    get_upload_job_status,
    set_video_triage,
    start_approved_upload_batch,
)


def _write_config(config_path: Path, channels: list[dict]) -> None:
    config_path.parent.mkdir(parents=True, exist_ok=True)
    config_path.write_text(
        json.dumps({"channels": channels, "groups": []}, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )


def _make_video_folder(
    output_root: Path,
    channel_id: str,
    folder_name: str,
    *,
    with_valid_mp4: bool = True,
    tiny_mp4: bool = False,
    triage_status: str | None = None,
    days_ago: float = 0.0,
) -> Path:
    folder = output_root / channel_id / "yuklenecek" / folder_name
    folder.mkdir(parents=True, exist_ok=True)
    if with_valid_mp4:
        mp4 = folder / "final.mp4"
        mp4.write_bytes(b"\x00" * (512 if tiny_mp4 else 25_000))
        ts = time.time() - days_ago * 86400.0
        os.utime(mp4, (ts, ts))
    meta = {"title": f"Title {folder_name}", "description": "Desc", "tags": ["a", "b"]}
    if triage_status:
        meta["triage_status"] = triage_status
    (folder / "video_info.json").write_text(
        json.dumps(meta, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    return folder


class _DummyUploader:
    def __init__(self):
        self.calls: list[dict] = []

    def upload(self, **kwargs):
        self.calls.append(kwargs)
        idx = len(self.calls)
        return {
            "video_id": f"vid_{idx}",
            "url": f"https://youtube.com/watch?v=vid_{idx}",
            "status": "private",
        }


class ChannelPulseTests(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.root = Path(self._tmp.name)
        self.output_root = self.root / "output"
        self.cred_dir = self.root / "credentials"
        self.config_path = self.root / "config" / "channels.json"
        self.output_root.mkdir(parents=True, exist_ok=True)
        self.cred_dir.mkdir(parents=True, exist_ok=True)

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def test_valid_vs_broken_detection(self):
        _write_config(
            self.config_path,
            [
                {"channel_id": "ch_a", "name": "Channel A", "language": "tr", "topic_category": "story", "active": True},
            ],
        )
        _make_video_folder(self.output_root, "ch_a", "good_1", with_valid_mp4=True, triage_status="approved")
        _make_video_folder(self.output_root, "ch_a", "broken_empty", with_valid_mp4=False)
        _make_video_folder(self.output_root, "ch_a", "broken_tiny", with_valid_mp4=True, tiny_mp4=True)

        res = get_channel_videos("ch_a", self.output_root, self.cred_dir, config_path=self.config_path)
        self.assertEqual([v["folder_name"] for v in res["videos"]], ["good_1"])
        self.assertEqual(
            {b["folder_name"] for b in res["broken_folders"]},
            {"broken_empty", "broken_tiny"},
        )
        self.assertEqual(res["channel"]["approved_count"], 1)
        self.assertEqual(res["channel"]["broken_count"], 2)

    def test_urgency_sorting_and_turkish_channel_id(self):
        now = datetime(2026, 12, 11, 12, 0, tzinfo=timezone.utc)
        _write_config(
            self.config_path,
            [
                {"channel_id": "paused_ch", "name": "Paused", "language": "tr", "active": True, "cadence": "paused"},
                {"channel_id": "healthy_ch", "name": "Healthy", "language": "en", "active": True, "cadence": "daily"},
                {"channel_id": "warn_ch", "name": "Warning", "language": "en", "active": True, "cadence": "daily"},
                {"channel_id": "kısasezon", "name": "Kısa Sezon", "language": "tr", "active": True, "cadence": "daily"},
            ],
        )
        _make_video_folder(self.output_root, "healthy_ch", "h1", triage_status="approved")
        _make_video_folder(self.output_root, "healthy_ch", "h2", triage_status="approved")
        _make_video_folder(self.output_root, "warn_ch", "w1", triage_status=None)
        # kısasezon has 0 approved/unreviewed in yuklenecek, last uploaded video was 10 days ago
        old_dir = self.output_root / "kısasezon" / "yuklenen" / "old_ep"
        old_dir.mkdir(parents=True, exist_ok=True)
        old_mp4 = old_dir / "final.mp4"
        old_mp4.write_bytes(b"\x00" * 25_000)
        old_ts = (now - timedelta(days=10)).timestamp()
        os.utime(old_mp4, (old_ts, old_ts))

        summary = get_pulse_summary(
            self.output_root,
            self.cred_dir,
            config_path=self.config_path,
            now=now,
        )
        order = [c["channel_id"] for c in summary["channels"]]
        self.assertEqual(order, ["kısasezon", "warn_ch", "healthy_ch", "paused_ch"])
        self.assertEqual(summary["channels"][0]["urgency"], "critical")
        self.assertEqual(summary["channels"][1]["urgency"], "warning")
        self.assertEqual(summary["channels"][2]["urgency"], "healthy")
        self.assertEqual(summary["channels"][3]["urgency"], "paused")

    def test_triage_approve_unreview_reject_and_collision(self):
        _write_config(
            self.config_path,
            [{"channel_id": "ch_t", "name": "Triage", "language": "tr", "active": True}],
        )
        v_dir = _make_video_folder(self.output_root, "ch_t", "vid_1", with_valid_mp4=True)
        _make_video_folder(self.output_root, "ch_t", "broken_1", with_valid_mp4=False)

        # Cannot approve a broken folder
        with self.assertRaises(ValueError):
            set_video_triage("ch_t", "broken_1", "approved", self.output_root, config_path=self.config_path)

        # Approve & unreview
        set_video_triage("ch_t", "vid_1", "approved", self.output_root, config_path=self.config_path)
        info = json.loads((v_dir / "video_info.json").read_text(encoding="utf-8"))
        self.assertEqual(info["triage_status"], "approved")

        set_video_triage("ch_t", "vid_1", "unreviewed", self.output_root, config_path=self.config_path)
        info2 = json.loads((v_dir / "video_info.json").read_text(encoding="utf-8"))
        self.assertEqual(info2["triage_status"], "unreviewed")

        # Reject -> quarantine with collision handling
        existing_q = self.output_root / "quarantine" / "ch_t" / "vid_1"
        existing_q.mkdir(parents=True, exist_ok=True)
        res = set_video_triage("ch_t", "vid_1", "rejected", self.output_root, config_path=self.config_path)
        self.assertFalse(v_dir.exists())
        self.assertTrue(Path(res["quarantine_path"]).is_dir())
        self.assertNotEqual(Path(res["quarantine_path"]), existing_q)

    def test_cleanup_broken_folders_keeps_valid(self):
        _write_config(
            self.config_path,
            [{"channel_id": "ch_c", "name": "Clean", "language": "en", "active": True}],
        )
        valid_dir = _make_video_folder(self.output_root, "ch_c", "valid_1", with_valid_mp4=True)
        broken_dir = _make_video_folder(self.output_root, "ch_c", "half_1", with_valid_mp4=False)

        res = cleanup_broken_folders(self.output_root, config_path=self.config_path)
        self.assertEqual(res["moved_count"], 1)
        self.assertTrue(valid_dir.is_dir())
        self.assertFalse(broken_dir.exists())
        self.assertTrue((self.output_root / "quarantine" / "_broken" / "ch_c" / "half_1").is_dir())

    def test_path_traversal_rejected(self):
        _write_config(
            self.config_path,
            [{"channel_id": "ch_sec", "name": "Sec", "language": "tr", "active": True}],
        )
        for bad in ("../evil", "a/b", "..", ".hidden"):
            with self.assertRaises(ValueError):
                set_video_triage("ch_sec", bad, "rejected", self.output_root, config_path=self.config_path)

    def test_selective_upload_guards_and_batch_execution(self):
        _write_config(
            self.config_path,
            [{"channel_id": "ch_u", "name": "UploadCh", "language": "tr", "active": True, "cadence": "every_2_days"}],
        )
        _make_video_folder(self.output_root, "ch_u", "v_approved", with_valid_mp4=True, triage_status="approved")
        _make_video_folder(self.output_root, "ch_u", "v_unreviewed", with_valid_mp4=True, triage_status=None)

        # Missing token -> PermissionError
        with self.assertRaises(PermissionError):
            start_approved_upload_batch(
                "ch_u", ["v_approved"], self.output_root, self.cred_dir, config_path=self.config_path
            )

        # Create dummy token file
        (self.cred_dir / "ch_u_token.json").write_text("{}", encoding="utf-8")

        # Unreviewed video must be rejected with ValueError
        with self.assertRaises(ValueError):
            start_approved_upload_batch(
                "ch_u", ["v_unreviewed"], self.output_root, self.cred_dir, config_path=self.config_path
            )

        # Valid approved batch with dummy uploader
        dummy = _DummyUploader()
        started = start_approved_upload_batch(
            "ch_u",
            ["v_approved"],
            self.output_root,
            self.cred_dir,
            config_path=self.config_path,
            uploader_factory=lambda: dummy,
        )
        deadline = time.time() + 5.0
        status = get_upload_job_status(started["job_id"])
        while status["status"] == "running" and time.time() < deadline:
            time.sleep(0.05)
            status = get_upload_job_status(started["job_id"])

        self.assertEqual(status["status"], "completed")
        self.assertEqual(status["completed"], 1)
        self.assertEqual(len(dummy.calls), 1)
        moved = self.output_root / "ch_u" / "yuklenen" / "v_approved"
        self.assertTrue(moved.is_dir())
        vinfo = json.loads((moved / "video_info.json").read_text(encoding="utf-8"))
        self.assertTrue(vinfo["uploaded_youtube"])
        self.assertEqual(vinfo["youtube_video_id"], "vid_1")

    def test_channel_manager_preserves_pulse_settings(self):
        from unittest import mock

        _write_config(self.config_path, [])
        with mock.patch("stickman_engine.blender_character_forge.BlenderCharacterForge.is_available", return_value=False):
            mgr = ChannelManager(str(self.config_path))
            mgr.add_channel(channel_id="ch_p", name="PulseKeep", language="tr", topic_category="gaming")
            updated = mgr.update_channel_pulse_settings(
                "ch_p",
                cadence="weekly",
                preferred_studio="stickman_folder",
                pulse_notes="Cuma akşamı kontrol",
            )
            self.assertEqual(updated["cadence"], "weekly")
            # Editing channel via add_channel must preserve pulse settings
            re_saved = mgr.add_channel(channel_id="ch_p", name="PulseKeep v2", language="tr", topic_category="gaming")
            self.assertEqual(re_saved["cadence"], "weekly")
            self.assertEqual(re_saved["preferred_studio"], "stickman_folder")
            self.assertEqual(re_saved["pulse_notes"], "Cuma akşamı kontrol")

    def test_add_channel_creates_output_dirs(self):
        from unittest import mock

        _write_config(self.config_path, [])
        with mock.patch("stickman_engine.blender_character_forge.BlenderCharacterForge.is_available", return_value=False):
            mgr = ChannelManager(str(self.config_path))
            mgr.add_channel(channel_id="new_brand", name="New Brand", language="en", topic_category="gaming")

            expected_dir = self.output_root / "new_brand"
            self.assertTrue(expected_dir.is_dir())
            for sub in ("yuklenecek", "yuklenen", "kontrol"):
                self.assertTrue((expected_dir / sub).is_dir(), f"Missing subfolder: {sub}")

            with self.assertRaises(ValueError):
                mgr.add_channel(channel_id="../escape", name="Bad", language="tr")


class WhatIfCategoryTests(unittest.TestCase):
    def test_preset_normalization_and_metadata(self):
        from src.channel_manager import get_category_preset, get_localized_metadata, normalize_category_name

        self.assertEqual(normalize_category_name("what_if"), "what_if")
        self.assertEqual(normalize_category_name("ya_soyle_olsaydi"), "what_if")
        self.assertEqual(normalize_category_name("absurd_science"), "absurd_science")

        preset = get_category_preset("what_if", language="tr", channel_name="WhatIf Codex")
        self.assertEqual(preset["transition"], "parallax")
        self.assertEqual(preset["edit_options"]["youtube_category"], "education")
        self.assertFalse(preset["shorts_mode"])

        desc_tr, tags_tr = get_localized_metadata(
            "Fatih Sultan Mehmet 10 Yıl Daha Yaşasaydı",
            language="tr",
            category="what_if",
        )
        self.assertIn("Alternatif tarih", desc_tr)
        self.assertIn("YaŞöyleOlsaydı", tags_tr)

        desc_en, tags_en = get_localized_metadata(
            "What If Reality Were a Matrix?",
            language="en",
            category="what_if",
        )
        self.assertIn("counterfactual timelines", desc_en)
        self.assertIn("WhatIf", tags_en)

    def test_script_writer_prompt_and_topics(self):
        from src import script_writer as sw

        prompt = sw.get_system_prompt("what_if", "tr")
        self.assertIs(prompt, sw.WHAT_IF_SYSTEM_PROMPT)
        self.assertIn("ALTERNATE HISTORY", prompt)
        self.assertIn("SIMULATION", prompt)

        tr_topic = sw._pick_topic({"topic_category": "what_if", "language": "tr"})
        self.assertIn(tr_topic, sw.TOPIC_SUGGESTIONS["what_if_tr"])
        en_topic = sw._pick_topic({"topic_category": "what_if", "language": "en"})
        self.assertIn(en_topic, sw.TOPIC_SUGGESTIONS["what_if"])

        built_prompt, _, _ = sw._build_prompt(
            {"topic_category": "what_if", "language": "tr", "channel_id": "whatifcodexs"},
            planned_topic="Fatih Sultan Mehmet 10 Yıl Daha Yaşasaydı Ne Olurdu?",
        )
        self.assertIn("Alternate History", built_prompt)

    def test_audio_and_pulse_routing(self):
        from src.channel_pulse import infer_preferred_studio
        from src.dynamic_audio_provider import infer_mood_queries

        hist_q = infer_mood_queries("Fatih Sultan Mehmet 10 yıl daha yaşasaydı", "", category="what_if")
        self.assertIn("orchestral", hist_q[0]["query"])

        sim_q = infer_mood_queries("Tüm yaşam bir Matrix olsaydı işlem gücü", "", category="what_if")
        self.assertIn("sci fi", sim_q[0]["query"])

        self.assertEqual(
            infer_preferred_studio({"channel_id": "whatifcodexs", "topic_category": "what_if"}),
            "stickman_folder",
        )
