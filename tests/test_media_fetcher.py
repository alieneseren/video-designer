import json, tempfile, unittest
from pathlib import Path
from unittest import mock
from src.stickman_engine import media_fetcher as mf


class FakeClient:
    def __init__(self, results):
        self.results = results  # query -> list of candidates or exception
        self.calls = []
    def search(self, q):
        self.calls.append(q)
        r = self.results.get(q, [])
        if isinstance(r, Exception):
            raise r
        return r
    def get(self, url, timeout=0):
        if "bad" in url:
            raise mf._HttpError("403 erişim reddedildi")
        return b"x" * 10


def project(tmp, scenes):
    root = Path(tmp) / "p"
    (root / "src").mkdir(parents=True); (root / "public" / "images").mkdir(parents=True)
    (root / "src" / "timeline.json").write_text(json.dumps({"scenes": scenes}), encoding="utf-8")
    return root


class MediaFetcherTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.convert = mock.patch.object(mf, "_convert", lambda raw, dest: dest.write_bytes(b"IMG" * 3000) or True)
        self.convert.start()
        self.cache = mock.patch.object(mf, "CACHE_DIR", Path(self.tmp) / "cache"); self.cache.start()

    def tearDown(self):
        self.convert.stop(); self.cache.stop()

    def test_all_missing_listed_together(self):
        root = project(self.tmp, [
            {"id": "s1", "mediaQuery": "alpha", "imageFile": "images/a.png"},
            {"id": "s2", "mediaQuery": "beta", "imageFile": "images/b.png"},
            {"id": "s3", "mediaQuery": "gamma", "imageFile": "images/c.png"},
        ])
        good = [{"title": "File:G.jpg", "thumb": "https://x/g1280px", "orig": None, "size": 0, "license": "PD"}]
        client = FakeClient({"gamma": good, "beta": mf._HttpError("429 hız sınırı")})
        with self.assertRaises(mf.MediaFetchError) as ctx:
            mf.fetch_media(root, client=client)
        msg = str(ctx.exception)
        self.assertEqual(len(ctx.exception.missing), 2)
        self.assertIn("images/a.png", msg); self.assertIn("images/b.png", msg)
        self.assertIn("429", msg); self.assertNotIn("images/c.png (sahne", msg)

    def test_next_candidate_after_403_and_credits(self):
        root = project(self.tmp, [{"id": "s1", "mediaQuery": "q", "imageFile": "images/a.png"}])
        cands = [{"title": "File:Bad.jpg", "thumb": "https://x/bad", "orig": None, "size": 0, "license": "x"},
                 {"title": "File:Ok.jpg", "thumb": "https://x/ok?utm=1", "orig": None, "size": 0, "license": "CC BY"}]
        res = mf.fetch_media(root, client=FakeClient({"q": cands}))
        self.assertEqual(res["credits"][0]["title"], "File:Ok.jpg")
        self.assertTrue((root / "public/images/a.png").is_file())
        self.assertTrue((root / "credits.txt").is_file())

    def test_cache_avoids_network(self):
        scenes = [{"id": "s1", "mediaQuery": "q", "imageFile": "images/a.png"}]
        cands = [{"title": "File:Ok.jpg", "thumb": "https://x/ok", "orig": None, "size": 0, "license": "PD"}]
        mf.fetch_media(project(self.tmp, scenes), client=FakeClient({"q": cands}))
        root2 = Path(self.tmp) / "p2"; (root2 / "src").mkdir(parents=True); (root2 / "public/images").mkdir(parents=True)
        (root2 / "src/timeline.json").write_text(json.dumps({"scenes": scenes}))
        c2 = FakeClient({})
        mf.fetch_media(root2, client=c2)
        self.assertEqual(c2.calls, [])

    def test_ua_has_contact(self):
        self.assertIn("contact:", mf.user_agent())

    def test_no_media_scenes_is_noop(self):
        root = project(self.tmp, [{"id": "s1"}])
        self.assertFalse(mf.fetch_media(root)["ran"])


if __name__ == "__main__":
    unittest.main()
