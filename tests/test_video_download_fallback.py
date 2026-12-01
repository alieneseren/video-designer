"""
files/tests/test_video_download_fallback.py
============================================
Milestone M2: Video Download Resilience and 3-Tier Fallback Cascade Test Suite.
Validates:
1. Tier 1 HTTP 403 Forbidden triggers Tier 2 progression cleanly.
2. Tier 1 HTTP 429 Rate Limit after backoff triggers Tier 2 progression cleanly.
3. Tier 2 empty results / network errors trigger Tier 3 local procedural generation (aviation routing).
4. Tier 2 empty results / network errors trigger Tier 3 local procedural generation (general/history routing).
5. yt-dlp parameter injection:
   - Dynamic binary resolution (multi-platform)
   - Extractor args: youtube:player_client=android,web
   - Desktop User-Agent pool rotation
   - Cookies.txt injection
6. Channel-based routing classification matrix (aviation vs general).
7. Strict Invariant Guarantee: Output is a valid MP4 file (>1000 bytes) under full offline disconnection.
8. yt-dlp auto-update routine via `[sys.executable, "-m", "pip", "install", "-U", "yt-dlp"]`.
9. Pexels and Pixabay orientation filtering (portrait 1080x1920 vs landscape 1920x1080).
10. Tier 2 DVIDS client graceful degradation when API key is missing.
"""

import os
import shutil
import subprocess
import sys
import tempfile
import unittest
import urllib.error
from pathlib import Path
from unittest.mock import patch, MagicMock

PROJECT_ROOT = Path(__file__).resolve().parent.parent
SRC_DIR = PROJECT_ROOT / "src"
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

from core.media_resilience_cascade import (
    MediaResilienceCascade,
    CascadeTier,
    FallbackResult,
    YtDlpHardenedRunner,
    PexelsClient,
    PixabayClient,
    NASAOpenMediaClient,
    NASAClient,
    WikimediaCommonsClient,
    WikimediaClient,
    DvidsClient,
)
from core.yt_dlp_runner import (
    YtDlpRunner,
    resolve_yt_dlp_command,
    find_cookies_file,
    check_and_update_yt_dlp,
    update_yt_dlp,
    DESKTOP_UA_POOL,
)
from core.media_candidate import MediaCandidate


class TestVideoDownloadFallback(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temp_dir = Path(tempfile.mkdtemp(prefix="test_cascade_"))

    @classmethod
    def tearDownClass(cls):
        if cls.temp_dir.exists():
            shutil.rmtree(cls.temp_dir, ignore_errors=True)

    def _create_dummy_mp4(self, path: Path, duration: float = 1.0):
        """Generates a fast, minimal valid MP4 file (>1000 bytes) using FallbackEngine."""
        from core.fallback_engine import FallbackEngine
        from PIL import Image

        img_p = path.with_suffix(".temp_setup.jpg")
        img = Image.new("RGB", (540, 960), (20, 30, 45))
        img.save(img_p)
        try:
            FallbackEngine.convert_image_to_clip(
                image_path=img_p,
                output_clip_path=path,
                duration=duration,
                width=540,
                height=960,
                fps=15
            )
        finally:
            img_p.unlink(missing_ok=True)

    # ─────────────────────────────────────────────────────────
    # 1. TIER 1 -> TIER 2 PROGRESSION ON 403 FORBIDDEN
    # ─────────────────────────────────────────────────────────
    @patch("core.media_resilience_cascade.PexelsClient.search_videos")
    @patch("core.media_resilience_cascade.PixabayClient.search_videos")
    @patch("core.media_resilience_cascade.WikimediaCommonsClient.search_media")
    def test_01_tier1_403_triggers_tier2_wikimedia(self, mock_wiki, mock_pixabay, mock_pexels):
        """Tier 1 HTTP 403 encountering must cleanly switch to Tier 2 without unhandled exceptions."""
        mock_pexels.side_effect = urllib.error.HTTPError(
            url="https://api.pexels.com/v1/videos/search",
            code=403,
            msg="Forbidden",
            hdrs={},
            fp=None
        )
        mock_pixabay.side_effect = urllib.error.HTTPError(
            url="https://pixabay.com/api/videos/",
            code=403,
            msg="Forbidden",
            hdrs={},
            fp=None
        )

        dummy_clip = self.temp_dir / "wiki_media_download.mp4"
        self._create_dummy_mp4(dummy_clip, duration=2.0)
        mock_wiki.return_value = [{"url": "https://upload.wikimedia.org/test.mp4", "local_path": dummy_clip}]

        cascade = MediaResilienceCascade()
        out_path = self.temp_dir / "test_01_out.mp4"
        result: FallbackResult = cascade.fetch_clip(
            query="boeing 747 takeoff",
            category="general",
            duration_sec=2.0,
            output_path=out_path
        )

        self.assertEqual(result.tier_used, CascadeTier.TIER_2_OPEN_GOV)
        self.assertEqual(result.source_name, "wikimedia")
        self.assertTrue(result.clip_path.exists())
        self.assertGreater(result.clip_path.stat().st_size, 1000)
        # Verify log records 403 transition
        self.assertTrue(any(log.get("tier") == 1 and log.get("error_code") == 403 for log in result.execution_log))

    # ─────────────────────────────────────────────────────────
    # 2. TIER 1 429 RATE LIMIT TRIGGERING TIER 2
    # ─────────────────────────────────────────────────────────
    @patch("core.media_resilience_cascade.PexelsClient.search_videos")
    @patch("core.media_resilience_cascade.PixabayClient.search_videos")
    @patch("core.media_resilience_cascade.NASAOpenMediaClient.search_media")
    def test_02_tier1_429_rate_limit_triggers_tier2_nasa(self, mock_nasa, mock_pixabay, mock_pexels):
        """Tier 1 429 Rate Limit after backoff must seamlessly progress to Tier 2 NASA."""
        mock_pexels.side_effect = urllib.error.HTTPError(
            url="https://api.pexels.com", code=429, msg="Too Many Requests", hdrs={}, fp=None
        )
        mock_pixabay.side_effect = urllib.error.HTTPError(
            url="https://pixabay.com/api/videos/", code=429, msg="Too Many Requests", hdrs={}, fp=None
        )

        dummy_nasa_clip = self.temp_dir / "nasa_clip.mp4"
        self._create_dummy_mp4(dummy_nasa_clip, duration=2.0)
        mock_nasa.return_value = [{"url": "https://images-assets.nasa.gov/test.mp4", "local_path": dummy_nasa_clip}]

        cascade = MediaResilienceCascade()
        out_path = self.temp_dir / "test_02_out.mp4"
        result = cascade.fetch_clip(
            query="saturn v launch",
            category="science",
            duration_sec=2.0,
            output_path=out_path
        )
        self.assertEqual(result.tier_used, CascadeTier.TIER_2_OPEN_GOV)
        self.assertEqual(result.source_name, "nasa")
        self.assertTrue(result.clip_path.exists())
        self.assertGreater(result.clip_path.stat().st_size, 1000)

    # ─────────────────────────────────────────────────────────
    # 3. TIER 2 EMPTY/ERROR TRIGGERS TIER 3 PROCEDURAL (AVIATION ROUTING)
    # ─────────────────────────────────────────────────────────
    @patch("core.media_resilience_cascade.PexelsClient.search_videos", return_value=[])
    @patch("core.media_resilience_cascade.PixabayClient.search_videos", return_value=[])
    @patch("core.media_resilience_cascade.WikimediaCommonsClient.search_media", return_value=[])
    @patch("core.media_resilience_cascade.NASAOpenMediaClient.search_media", return_value=[])
    @patch("core.media_resilience_cascade.DvidsClient.search_media", return_value=[])
    def test_03_tier2_empty_triggers_tier3_aviation_procedural(self, *mocks):
        """When Tiers 1 and 2 return empty results for aviation category, Tier 3 IFE flight path runs."""
        cascade = MediaResilienceCascade()
        out_path = self.temp_dir / "test_03_aviation.mp4"
        result = cascade.fetch_clip(
            query="emergency flight 101 loss of control",
            category="aviation",
            duration_sec=1.0,
            output_path=out_path,
            metadata={
                "flight_name": "AIRLINE 101",
                "aircraft_type": "BOEING 737",
                "departure_airport": "IST",
                "destination": "LHR"
            }
        )
        self.assertEqual(result.tier_used, CascadeTier.TIER_3_PROCEDURAL)
        self.assertIn("aviation", result.source_name)
        self.assertTrue(result.clip_path.exists())
        self.assertGreater(result.clip_path.stat().st_size, 1000)

    # ─────────────────────────────────────────────────────────
    # 4. TIER 2 EMPTY/ERROR TRIGGERS TIER 3 PROCEDURAL (HISTORY/GENERAL ROUTING)
    # ─────────────────────────────────────────────────────────
    @patch("core.media_resilience_cascade.PexelsClient.search_videos", return_value=[])
    @patch("core.media_resilience_cascade.PixabayClient.search_videos", return_value=[])
    @patch("core.media_resilience_cascade.WikimediaCommonsClient.search_media", return_value=[])
    @patch("core.media_resilience_cascade.NASAOpenMediaClient.search_media", return_value=[])
    def test_04_tier2_empty_triggers_tier3_general_fallback_engine(self, *mocks):
        """When Tiers 1 and 2 fail for general/history/sports, Tier 3 FallbackEngine generates valid MP4."""
        cascade = MediaResilienceCascade()
        out_path = self.temp_dir / "test_04_general.mp4"
        result = cascade.fetch_clip(
            query="ancient roman architecture",
            category="history",
            duration_sec=1.5,
            output_path=out_path,
            primary_entity="Julius Caesar",
            scene_text="CROSSING THE RUBICON WITH UNFLINCHING RESOLVE"
        )
        self.assertEqual(result.tier_used, CascadeTier.TIER_3_PROCEDURAL)
        self.assertIn("procedural", result.source_name)
        self.assertTrue(result.clip_path.exists())
        self.assertGreater(result.clip_path.stat().st_size, 1000)

    # ─────────────────────────────────────────────────────────
    # 5. YT-DLP HARDENED ARGUMENT INJECTION & RESOLUTION
    # ─────────────────────────────────────────────────────────
    def test_05_yt_dlp_command_hardening(self):
        """Asserts yt-dlp arguments include extractor args, UA rotation, and cookies."""
        dummy_cookies = self.temp_dir / "test_cookies.txt"
        dummy_cookies.write_text("# Netscape HTTP Cookie File\n")

        cmd = YtDlpHardenedRunner.build_cmd(
            url_or_query="https://youtube.com/watch?v=dQw4w9WgXcQ",
            output_template=str(self.temp_dir / "rick.%(ext)s"),
            cookies_path=dummy_cookies,
            extra_args=["--format", "bestvideo"]
        )

        # 1. Extractor args check
        self.assertIn("--extractor-args", cmd)
        idx_ext = cmd.index("--extractor-args")
        self.assertEqual(cmd[idx_ext + 1], "youtube:player_client=android,web")

        # 2. User-Agent rotation check
        self.assertIn("--user-agent", cmd)
        idx_ua = cmd.index("--user-agent")
        self.assertIn(cmd[idx_ua + 1], YtDlpHardenedRunner.DESKTOP_UA_POOL)

        # 3. Cookies file check
        self.assertIn("--cookies", cmd)
        idx_c = cmd.index("--cookies")
        self.assertEqual(cmd[idx_c + 1], str(dummy_cookies))

        # 4. Binary resolution
        resolved = resolve_yt_dlp_command()
        self.assertIsInstance(resolved, list)
        self.assertGreaterEqual(len(resolved), 1)

    # ─────────────────────────────────────────────────────────
    # 6. CHANNEL-BASED ROUTING MATRIX
    # ─────────────────────────────────────────────────────────
    def test_06_channel_based_routing_classification(self):
        """Asserts category keywords route to correct procedural engine."""
        cascade = MediaResilienceCascade()
        self.assertEqual(cascade.resolve_tier3_engine_type("aviation"), "aviation")
        self.assertEqual(cascade.resolve_tier3_engine_type("defense"), "aviation")
        self.assertEqual(cascade.resolve_tier3_engine_type("crayon"), "aviation")
        self.assertEqual(cascade.resolve_tier3_engine_type("plane_crash"), "aviation")

        self.assertEqual(cascade.resolve_tier3_engine_type("history"), "general")
        self.assertEqual(cascade.resolve_tier3_engine_type("science"), "general")
        self.assertEqual(cascade.resolve_tier3_engine_type("basketball"), "general")
        self.assertEqual(cascade.resolve_tier3_engine_type("documentary"), "general")

    # ─────────────────────────────────────────────────────────
    # 7. STRICT INVARIANT: ZERO BLACK SCREEN & VALID MP4
    # ─────────────────────────────────────────────────────────
    def test_07_strict_invariant_guarantee_offline(self):
        """Under complete network disconnection, fetch_clip MUST return a valid MP4 >1000 bytes."""
        with patch("requests.request", side_effect=Exception("Network Unreachable")), \
             patch("requests.get", side_effect=Exception("Network Unreachable")), \
             patch("urllib.request.urlopen", side_effect=Exception("Network Unreachable")):
            cascade = MediaResilienceCascade()
            out_path = self.temp_dir / "test_07_invariant.mp4"
            result = cascade.fetch_clip(
                query="unreachable query",
                category="aviation",
                duration_sec=1.0,
                output_path=out_path
            )
            self.assertTrue(result.clip_path.exists())
            self.assertGreater(result.clip_path.stat().st_size, 1000)
            self.assertGreater(result.duration, 0.0)

    # ─────────────────────────────────────────────────────────
    # 8. YT-DLP AUTO-UPDATE ROUTINE VERIFICATION
    # ─────────────────────────────────────────────────────────
    @patch("subprocess.run")
    def test_08_yt_dlp_update_routine(self, mock_subproc):
        """Verifies pip install -U yt-dlp execution contract."""
        mock_subproc.return_value = MagicMock(returncode=0, stdout="Successfully installed yt-dlp-2026.10.26", stderr="")
        ok, msg = update_yt_dlp(timeout=30)
        self.assertTrue(ok)
        self.assertIn("Successfully installed", msg)

        # Verify command executed exactly [sys.executable, "-m", "pip", "install", "-U", "yt-dlp"]
        called_cmd = mock_subproc.call_args[0][0]
        self.assertEqual(called_cmd, [sys.executable, "-m", "pip", "install", "-U", "yt-dlp"])

    # ─────────────────────────────────────────────────────────
    # 9. PEXELS & PIXABAY ORIENTATION CONTRACTS
    # ─────────────────────────────────────────────────────────
    def test_09_pexels_pixabay_orientation_contracts(self):
        """Verifies orientation filtering logic in Pexels and Pixabay clients."""
        pexels = PexelsClient(api_key="test_dummy_key_12345678")
        fake_pexels_resp = {
            "videos": [
                {
                    "id": 101,
                    "duration": 5.0,
                    "video_files": [
                        {"file_type": "video/mp4", "width": 1920, "height": 1080, "link": "https://pexels.com/landscape.mp4"},
                        {"file_type": "video/mp4", "width": 1080, "height": 1920, "link": "https://pexels.com/portrait.mp4"},
                    ],
                    "user": {"name": "Test Pexels User"}
                }
            ]
        }
        with patch.object(pexels.http, "request_json", return_value=fake_pexels_resp):
            cands_portrait = pexels.search_videos("nature", orientation="portrait", limit=1)
            self.assertEqual(len(cands_portrait), 1)
            self.assertEqual(cands_portrait[0].height, 1920)
            self.assertEqual(cands_portrait[0].width, 1080)
            self.assertIn("portrait.mp4", cands_portrait[0].url)

            cands_landscape = pexels.search_videos("nature", orientation="landscape", limit=1)
            self.assertEqual(len(cands_landscape), 1)
            self.assertEqual(cands_landscape[0].height, 1080)
            self.assertEqual(cands_landscape[0].width, 1920)
            self.assertIn("landscape.mp4", cands_landscape[0].url)

        # Pixabay orientation check
        pixabay = PixabayClient(api_key="test_dummy_key_12345678")
        fake_pixabay_resp = {
            "hits": [
                {
                    "id": 201,
                    "duration": 4.0,
                    "videos": {
                        "large": {"width": 1080, "height": 1920, "url": "https://pixabay.com/vert.mp4"}
                    },
                    "tags": "test, tag",
                    "user": "Test Pixabay User"
                }
            ]
        }
        with patch.object(pixabay.http, "request_json", return_value=fake_pixabay_resp):
            cands_vert = pixabay.search_videos("ocean", orientation="vertical", limit=1)
            self.assertEqual(len(cands_vert), 1)
            self.assertEqual(cands_vert[0].source, "pixabay")
            self.assertEqual(cands_vert[0].url, "https://pixabay.com/vert.mp4")

    # ─────────────────────────────────────────────────────────
    # 10. DVIDS CLIENT GRACEFUL DEGRADATION
    # ─────────────────────────────────────────────────────────
    def test_10_tier2_dvids_graceful_skip(self):
        """Verifies DVIDS client gracefully returns [] when API key is not configured."""
        dvids = DvidsClient(api_key="")
        self.assertFalse(dvids.is_available())
        results = dvids.search_media("fighter jet", media_type="video", max_results=5)
        self.assertEqual(results, [])


if __name__ == "__main__":
    unittest.main()
