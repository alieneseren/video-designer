"""Offline-safe unit tests for CC0 Poly Haven PBR fetcher & Blender kit integration."""

from __future__ import annotations

import hashlib
import json
import sys
import tempfile
import unittest
from pathlib import Path
from typing import Any

ROOT_DIR = Path(__file__).resolve().parents[1]
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from colab.worker_runtime import _discover_blender_inputs  # noqa: E402
from src.stickman_engine.blender_folder_runner import detect_blender_spec  # noqa: E402
from src.stickman_engine.pbr_asset_fetcher import (  # noqa: E402
    fetch_pbr_hdri,
    fetch_pbr_texture,
    list_presets,
    prepare_project_pbr_assets,
    resolve_hdri_slug,
    resolve_texture_slug,
)


def _md5(data: bytes) -> str:
    return hashlib.md5(data).hexdigest()


class _FakeResponse:
    def __init__(self, *, json_data: Any = None, content: bytes = b"", status_code: int = 200):
        self._json = json_data
        self._content = content
        self.status_code = status_code

    def raise_for_status(self) -> None:
        if self.status_code >= 400:
            raise RuntimeError(f"HTTP {self.status_code}")

    def json(self) -> Any:
        return self._json

    def iter_content(self, chunk_size: int = 65536):
        if self._content:
            yield self._content

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False


class _FakeSession:
    def __init__(self, routes: dict[str, _FakeResponse]):
        self.routes = routes
        self.calls: list[str] = []

    def get(self, url: str, **kwargs):
        self.calls.append(url)
        if url not in self.routes:
            return _FakeResponse(status_code=404)
        return self.routes[url]


class TestPbrAssets(unittest.TestCase):
    def test_preset_alias_resolution_and_validation(self):
        presets = list_presets()
        self.assertIn("CC0", presets["license"])
        self.assertEqual(resolve_texture_slug("court_parquet"), "rectangular_parquet")
        self.assertEqual(resolve_hdri_slug("arena_court"), "netball_court")
        self.assertEqual(resolve_texture_slug("custom_marble_09"), "custom_marble_09")

        for bad in ("", "../etc/passwd", "a/b", "foo\\bar", "bad slug", ".."):
            with self.assertRaises(ValueError):
                resolve_texture_slug(bad)
            with self.assertRaises(ValueError):
                resolve_hdri_slug(bad)

    def test_channel_extraction_prefers_nor_gl_and_coll1_fallback(self):
        with tempfile.TemporaryDirectory() as td:
            tmp_path = Path(td)
            diff_bytes = b"DIFF_DATA"
            coll1_bytes = b"COLL1_DATA"
            norgl_bytes = b"NORGL_DATA"
            nordx_bytes = b"NORDX_SHOULD_NEVER_BE_USED"
            rough_bytes = b"ROUGH_DATA"
            ao_bytes = b"AO_DATA"

            routes = {
                "https://api.polyhaven.com/files/rectangular_parquet": _FakeResponse(
                    json_data={
                        "Diffuse": {"1k": {"jpg": {"url": "https://cdn/p_diff.jpg", "md5": _md5(diff_bytes)}}},
                        "nor_dx": {"1k": {"jpg": {"url": "https://cdn/p_nordx.jpg", "md5": _md5(nordx_bytes)}}},
                        "nor_gl": {"1k": {"jpg": {"url": "https://cdn/p_norgl.jpg", "md5": _md5(norgl_bytes)}}},
                        "Rough": {"1k": {"jpg": {"url": "https://cdn/p_rough.jpg", "md5": _md5(rough_bytes)}}},
                        "AO": {"1k": {"jpg": {"url": "https://cdn/p_ao.jpg", "md5": _md5(ao_bytes)}}},
                    }
                ),
                "https://api.polyhaven.com/files/brown_leather": _FakeResponse(
                    json_data={
                        "coll1": {"1k": {"jpg": {"url": "https://cdn/l_coll1.jpg", "md5": _md5(coll1_bytes)}}},
                        "nor_gl": {"1k": {"jpg": {"url": "https://cdn/l_norgl.jpg", "md5": _md5(norgl_bytes)}}},
                        "Rough": {"1k": {"jpg": {"url": "https://cdn/l_rough.jpg", "md5": _md5(rough_bytes)}}},
                    }
                ),
                "https://cdn/p_diff.jpg": _FakeResponse(content=diff_bytes),
                "https://cdn/p_norgl.jpg": _FakeResponse(content=norgl_bytes),
                "https://cdn/p_rough.jpg": _FakeResponse(content=rough_bytes),
                "https://cdn/p_ao.jpg": _FakeResponse(content=ao_bytes),
                "https://cdn/l_coll1.jpg": _FakeResponse(content=coll1_bytes),
                "https://cdn/l_norgl.jpg": _FakeResponse(content=norgl_bytes),
                "https://cdn/l_rough.jpg": _FakeResponse(content=rough_bytes),
            }
            sess = _FakeSession(routes)

            r1 = fetch_pbr_texture("court_parquet", resolution="1k", cache_dir=tmp_path, session=sess)
            self.assertFalse(r1["cached"])
            self.assertEqual(set(r1["maps"].keys()), {"diffuse", "normal", "roughness", "ao"})
            self.assertIn("nor_gl", r1["maps"]["normal"].name)
            self.assertNotIn("https://cdn/p_nordx.jpg", sess.calls)

            calls_before = len(sess.calls)
            r1_cached = fetch_pbr_texture("court_parquet", resolution="1k", cache_dir=tmp_path, session=sess)
            self.assertTrue(r1_cached["cached"])
            self.assertEqual(len(sess.calls), calls_before)

            r2 = fetch_pbr_texture("basketball_leather", resolution="1k", cache_dir=tmp_path, session=sess)
            self.assertEqual(r2["maps"]["diffuse"].read_bytes(), coll1_bytes)
            self.assertEqual(r2["maps"]["normal"].read_bytes(), norgl_bytes)

    def test_hdri_fetch_and_cache_hit(self):
        with tempfile.TemporaryDirectory() as td:
            tmp_path = Path(td)
            hdr_bytes = b"#?RADIANCE\nHDR_FAKE"
            sess = _FakeSession(
                {
                    "https://api.polyhaven.com/files/netball_court": _FakeResponse(
                        json_data={
                            "hdri": {
                                "1k": {"hdr": {"url": "https://cdn/netball_1k.hdr", "md5": _md5(hdr_bytes)}},
                            }
                        }
                    ),
                    "https://cdn/netball_1k.hdr": _FakeResponse(content=hdr_bytes),
                }
            )
            h1 = fetch_pbr_hdri("arena_court", resolution="1k", cache_dir=tmp_path, session=sess)
            self.assertFalse(h1["cached"])
            self.assertEqual(h1["path"].read_bytes(), hdr_bytes)

            calls_before = len(sess.calls)
            h2 = fetch_pbr_hdri("arena_court", resolution="1k", cache_dir=tmp_path, session=sess)
            self.assertTrue(h2["cached"])
            self.assertEqual(len(sess.calls), calls_before)

    def test_md5_mismatch_cleans_up_corrupt_file(self):
        with tempfile.TemporaryDirectory() as td:
            tmp_path = Path(td)
            sess = _FakeSession(
                {
                    "https://api.polyhaven.com/files/snow_02": _FakeResponse(
                        json_data={
                            "Diffuse": {
                                "1k": {"jpg": {"url": "https://cdn/snow_diff.jpg", "md5": "0" * 32}},
                            }
                        }
                    ),
                    "https://cdn/snow_diff.jpg": _FakeResponse(content=b"CORRUPTED_BYTES"),
                }
            )
            with self.assertRaisesRegex(ValueError, "MD5"):
                fetch_pbr_texture("snow", resolution="1k", cache_dir=tmp_path, session=sess)

            tex_dir = tmp_path / "textures" / "snow_02" / "1k"
            self.assertEqual(list(tex_dir.glob("*.jpg")), [])
            self.assertEqual(list(tex_dir.glob("*.part")), [])

    def test_prepare_project_pbr_assets_and_script_discovery_ignores_kit(self):
        with tempfile.TemporaryDirectory() as td:
            tmp_path = Path(td)
            cache = tmp_path / "cache"
            proj = tmp_path / "demo_proj"
            (proj / "blender").mkdir(parents=True)
            (proj / "src").mkdir(parents=True)
            (proj / "blender" / "build_and_render.py").write_text("import bpy\n", encoding="utf-8")
            (proj / "blender_manifest.json").write_text(
                json.dumps(
                    {
                        "mode": "standalone",
                        "pbr_textures": ["court_parquet"],
                        "pbr_hdri": "arena_court",
                        "pbr_resolution": "1k",
                    }
                ),
                encoding="utf-8",
            )
            (proj / "src" / "timeline.json").write_text(
                json.dumps(
                    {
                        "fps": 24,
                        "width": 1080,
                        "height": 1920,
                        "pbrTextures": ["snow"],
                        "scenes": [],
                    }
                ),
                encoding="utf-8",
            )

            p_diff = b"PARQUET_DIFF"
            s_diff = b"SNOW_DIFF"
            h_data = b"HDR_DATA"
            sess = _FakeSession(
                {
                    "https://api.polyhaven.com/files/rectangular_parquet": _FakeResponse(
                        json_data={"Diffuse": {"1k": {"jpg": {"url": "https://cdn/p.jpg", "md5": _md5(p_diff)}}}}
                    ),
                    "https://api.polyhaven.com/files/snow_02": _FakeResponse(
                        json_data={"Diffuse": {"1k": {"jpg": {"url": "https://cdn/s.jpg", "md5": _md5(s_diff)}}}}
                    ),
                    "https://api.polyhaven.com/files/netball_court": _FakeResponse(
                        json_data={"hdri": {"1k": {"hdr": {"url": "https://cdn/h.hdr", "md5": _md5(h_data)}}}}
                    ),
                    "https://cdn/p.jpg": _FakeResponse(content=p_diff),
                    "https://cdn/s.jpg": _FakeResponse(content=s_diff),
                    "https://cdn/h.hdr": _FakeResponse(content=h_data),
                }
            )

            result = prepare_project_pbr_assets(proj, cache_dir=cache, session=sess)
            self.assertEqual(result["warnings"], [])
            self.assertTrue((proj / "blender" / "_studio_pbr_kit.py").is_file())
            self.assertTrue((proj / "blender" / "textures" / "pbr_index.json").is_file())

            idx = json.loads((proj / "blender" / "textures" / "pbr_index.json").read_text(encoding="utf-8"))
            self.assertIn("court_parquet", idx["textures"])
            self.assertIn("snow", idx["textures"])
            self.assertEqual(idx["hdri"]["name"], "arena_court")
            self.assertTrue((proj / idx["hdri"]["path"]).is_file())

            local_spec = detect_blender_spec(proj)
            self.assertIsNotNone(local_spec)
            self.assertEqual(local_spec["scripts"], ["blender/build_and_render.py"])

            colab_spec = _discover_blender_inputs(proj)
            self.assertEqual(colab_spec["scripts"], ["blender/build_and_render.py"])


if __name__ == "__main__":
    unittest.main()
