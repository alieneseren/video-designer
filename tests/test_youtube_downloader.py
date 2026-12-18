import unittest
from pathlib import Path
from src import youtube_downloader as ytd


class YoutubeDownloaderTests(unittest.TestCase):
    def test_url_validation(self):
        self.assertTrue(ytd.validate_youtube_url("https://youtu.be/abc"))
        for bad in ("", "ftp://youtube.com/x", "https://evil.com/watch?v=1", "https://youtube.com.evil.com/x", "--exec=rm"):
            with self.assertRaises(ValueError):
                ytd.validate_youtube_url(bad)

    def test_playlist_detection(self):
        self.assertTrue(ytd.is_playlist_url("https://www.youtube.com/watch?v=a&list=PL1"))
        self.assertTrue(ytd.has_video_in_playlist_url("https://www.youtube.com/watch?v=a&list=PL1"))
        self.assertFalse(ytd.is_playlist_url("https://youtu.be/a"))

    def test_cmd_modes(self):
        cmd = ytd.build_download_cmd("https://youtu.be/a", "audio", "1080", False, Path("/tmp/x"))
        self.assertIn("mp3", cmd); self.assertIn("--no-playlist", cmd); self.assertEqual(cmd[-2:], ["--", "https://youtu.be/a"])
        cmd = ytd.build_download_cmd("https://www.youtube.com/playlist?list=PL1", "video", "720", True, Path("/tmp/x"))
        self.assertNotIn("--no-playlist", cmd)
        self.assertTrue(any("height<=720" in c for c in cmd))
        self.assertTrue(any("playlist_title" in c for c in cmd))
        with self.assertRaises(ValueError):
            ytd.build_download_cmd("https://youtu.be/a", "exe", "1080")

    def test_reveal_path_guard(self):
        with self.assertRaises(ValueError):
            ytd.path_inside_downloads("/etc/hosts")


if __name__ == "__main__":
    unittest.main()
