"""
Unit and Integration Tests for StreamPulse Video Ingest & FastAPI Endpoints
Covers:
- VideoIngestEngine platform identification (YouTube, Twitch, Kick, generic)
- Chat JSON message parsing
- FastAPI endpoints:
    * GET /api/stream-clipper/pending-scripts
    * POST /api/stream-clipper/submit-script
    * POST /api/channels/6gtames/stream-clip
    * GET /api/run/status/{exec_id}
"""

import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from fastapi.testclient import TestClient

from src.server import app, _pending_stream_scripts, executions
from src.modules.stream_clipper.video_ingest import VideoIngestEngine


class TestStreamIngestAndAPI(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.client = TestClient(app)

    def test_platform_identification(self):
        engine = VideoIngestEngine()

        # YouTube variations
        self.assertEqual(engine.identify_platform("https://www.youtube.com/watch?v=dQw4w9WgXcQ"), "youtube")
        self.assertEqual(engine.identify_platform("https://youtu.be/dQw4w9WgXcQ"), "youtube")
        self.assertEqual(engine.identify_platform("https://m.youtube.com/live/xyz123"), "youtube")

        # Twitch variations
        self.assertEqual(engine.identify_platform("https://www.twitch.tv/shroud"), "twitch")
        self.assertEqual(engine.identify_platform("https://twitch.tv/videos/123456789"), "twitch")

        # Kick variations
        self.assertEqual(engine.identify_platform("https://kick.com/xqc"), "kick")
        self.assertEqual(engine.identify_platform("https://kick.com/video/abc-def-123"), "kick")

        # Generic / Fallback
        self.assertEqual(engine.identify_platform("https://example.com/stream.m3u8"), "generic")
        self.assertEqual(engine.identify_platform(""), "generic")

    def test_chat_message_parsing_from_json(self):
        engine = VideoIngestEngine()

        with tempfile.NamedTemporaryFile("w", suffix=".json", delete=False) as f:
            chat_line = {
                "replayChatItemAction": {
                    "videoOffsetTimeMsec": "15000",
                    "actions": [
                        {
                            "addChatItemAction": {
                                "item": {
                                    "liveChatTextMessageRenderer": {
                                        "timestampUsec": "15000000",
                                        "authorName": {"simpleText": "ProGamer"},
                                        "message": {"runs": [{"text": "POG KEKW CLUTCH"}]}
                                    }
                                }
                            }
                        }
                    ]
                }
            }
            f.write(json.dumps(chat_line) + "\n")
            temp_path = f.name

        try:
            messages = engine.parse_chat_messages(temp_path)
            self.assertEqual(len(messages), 1)
            msg = messages[0]
            self.assertEqual(msg.author, "ProGamer")
            self.assertIn("POG", msg.text)
            self.assertAlmostEqual(msg.timestamp, 15.0, delta=0.1)
        finally:
            Path(temp_path).unlink(missing_ok=True)

    def test_get_pending_stream_scripts_empty(self):
        _pending_stream_scripts.clear()
        res = self.client.get("/api/stream-clipper/pending-scripts")
        self.assertEqual(res.status_code, 200)
        data = res.json()
        self.assertIn("pending", data)
        self.assertIsInstance(data["pending"], list)

    def test_pending_and_submit_stream_script_lifecycle(self):
        req_id = "test_req_stream_123"
        _pending_stream_scripts[req_id] = {
            "request_id": req_id,
            "channel_id": "6gtames",
            "mode": "epic_sports",
            "status": "pending",
            "prompt": "Test script prompt",
        }

        # Verify listed in GET
        res = self.client.get("/api/stream-clipper/pending-scripts")
        self.assertEqual(res.status_code, 200)
        pending_list = res.json().get("pending", [])
        self.assertTrue(any(p["request_id"] == req_id for p in pending_list))

        # Submit completed script
        submit_payload = {
            "request_id": req_id,
            "script": {
                "title": "INSANE GTA 6 CLUTCH 😱🔥 #Shorts",
                "hook": "You won't believe what just happened!",
                "narration": "He was down to 1 HP against three enemies. But watch this impossible flick!",
                "outro": "Could you hit this shot? Comment below!",
                "tags": ["gta6", "gaming", "clutch", "shorts"]
            }
        }
        sub_res = self.client.post("/api/stream-clipper/submit-script", json=submit_payload)
        self.assertEqual(sub_res.status_code, 200)
        self.assertTrue(sub_res.json().get("success"))
        self.assertEqual(_pending_stream_scripts[req_id]["status"], "completed")

        # Submit invalid request_id
        invalid_res = self.client.post("/api/stream-clipper/submit-script", json={"request_id": "non_existent"})
        self.assertEqual(invalid_res.status_code, 200)
        self.assertFalse(invalid_res.json().get("success"))

    def test_trigger_stream_clip_non_existent_channel(self):
        payload = {
            "video_url": "https://www.youtube.com/watch?v=dQw4w9WgXcQ",
            "mode": "epic_sports"
        }
        res = self.client.post("/api/channels/non_existent_channel_xyz/stream-clip", json=payload)
        self.assertEqual(res.status_code, 404)

    def test_trigger_stream_clip_6gtames_channel(self):
        payload = {
            "video_url": "https://www.youtube.com/watch?v=dQw4w9WgXcQ",
            "mode": "epic_sports",
            "topic_hint": "Test Stream Clip",
            "pre_roll": 25.0,
            "post_roll": 15.0,
            "mask_facecam": True
        }

        with patch("src.server.run_stream_clip_production_task") as mock_task:
            res = self.client.post("/api/channels/6gtames/stream-clip", json=payload)
            self.assertEqual(res.status_code, 200)
            data = res.json()
            self.assertTrue(data.get("success"))
            exec_id = data.get("exec_id")
            self.assertTrue(exec_id.startswith("exec_stream_clip_6gtames_"))

            # Verify registered in executions
            self.assertIn(exec_id, executions)
            self.assertEqual(executions[exec_id]["channel_id"], "6gtames")
            self.assertEqual(executions[exec_id]["status"], "pending")

            # Verify status retrieval via GET /api/run/status/{exec_id}
            status_res = self.client.get(f"/api/run/status/{exec_id}")
            self.assertEqual(status_res.status_code, 200)
            status_data = status_res.json()
            self.assertEqual(status_data["channel_id"], "6gtames")
            self.assertEqual(status_data["status"], "pending")


if __name__ == "__main__":
    unittest.main()
