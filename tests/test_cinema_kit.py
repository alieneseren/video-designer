"""Offline-safe unit tests for CC0 Poly Haven 3D glTF model fetcher & Blender Cinema Core."""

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
    fetch_pbr_model,
    list_presets,
    prepare_project_pbr_assets,
    resolve_model_slug,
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


class TestCinemaCore(unittest.TestCase):
    def test_model_alias_resolution_and_validation(self):
        presets = list_presets()
        self.assertIn("models", presets)
        self.assertEqual(resolve_model_slug("katana"), "antique_katana_01")
        self.assertEqual(resolve_model_slug("boulder"), "boulder_01")
        self.assertEqual(resolve_model_slug("custom_prop_01"), "custom_prop_01")
        for bad in ("", "../evil", "a/b", "bad slug"):
            with self.assertRaises(ValueError):
                resolve_model_slug(bad)

    def test_fetch_pbr_model_downloads_gltf_includes_and_caches(self):
        with tempfile.TemporaryDirectory() as td:
            cache = Path(td)
            gltf_bytes = b'{"asset":{"version":"2.0"}}'
            bin_bytes = b"BINARY_MESH_DATA"
            tex_bytes = b"JPG_TEX_DATA"

            sess = _FakeSession(
                {
                    "https://api.polyhaven.com/files/antique_katana_01": _FakeResponse(
                        json_data={
                            "gltf": {
                                "1k": {
                                    "gltf": {
                                        "url": "https://cdn/katana.gltf",
                                        "md5": _md5(gltf_bytes),
                                        "include": {
                                            "antique_katana_01.bin": {"url": "https://cdn/katana.bin", "md5": _md5(bin_bytes)},
                                            "textures/diff.jpg": {"url": "https://cdn/diff.jpg", "md5": _md5(tex_bytes)},
                                        },
                                    }
                                }
                            }
                        }
                    ),
                    "https://cdn/katana.gltf": _FakeResponse(content=gltf_bytes),
                    "https://cdn/katana.bin": _FakeResponse(content=bin_bytes),
                    "https://cdn/diff.jpg": _FakeResponse(content=tex_bytes),
                }
            )

            m1 = fetch_pbr_model("katana", resolution="1k", cache_dir=cache, session=sess)
            self.assertFalse(m1["cached"])
            self.assertTrue(m1["gltf_path"].is_file())
            self.assertTrue((m1["dir"] / "antique_katana_01.bin").is_file())
            self.assertTrue((m1["dir"] / "textures" / "diff.jpg").is_file())

            calls_before = len(sess.calls)
            m2 = fetch_pbr_model("katana", resolution="1k", cache_dir=cache, session=sess)
            self.assertTrue(m2["cached"])
            self.assertEqual(len(sess.calls), calls_before)

    def test_fetch_pbr_model_rejects_path_traversal_include(self):
        with tempfile.TemporaryDirectory() as td:
            cache = Path(td)
            gltf_bytes = b"{}"
            sess = _FakeSession(
                {
                    "https://api.polyhaven.com/files/boulder_01": _FakeResponse(
                        json_data={
                            "gltf": {
                                "1k": {
                                    "gltf": {
                                        "url": "https://cdn/b.gltf",
                                        "md5": _md5(gltf_bytes),
                                        "include": {
                                            "../../escape.bin": {"url": "https://cdn/evil.bin"},
                                        },
                                    }
                                }
                            }
                        }
                    ),
                    "https://cdn/b.gltf": _FakeResponse(content=gltf_bytes),
                }
            )
            with self.assertRaises(ValueError):
                fetch_pbr_model("boulder", resolution="1k", cache_dir=cache, session=sess)

    def test_prepare_project_bundles_both_kits_and_discovery_ignores_them(self):
        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            cache = tmp / "cache"
            proj = tmp / "cinema_proj"
            (proj / "blender").mkdir(parents=True)
            (proj / "blender" / "build_and_render.py").write_text("import bpy\n", encoding="utf-8")
            (proj / "blender_manifest.json").write_text(
                json.dumps({"mode": "standalone", "pbr_models": ["katana"], "pbr_resolution": "1k"}),
                encoding="utf-8",
            )
            gltf_bytes = b'{"asset":{"version":"2.0"}}'
            bin_bytes = b"BIN"
            sess = _FakeSession(
                {
                    "https://api.polyhaven.com/files/antique_katana_01": _FakeResponse(
                        json_data={
                            "gltf": {
                                "1k": {
                                    "gltf": {
                                        "url": "https://cdn/k.gltf",
                                        "md5": _md5(gltf_bytes),
                                        "include": {"k.bin": {"url": "https://cdn/k.bin", "md5": _md5(bin_bytes)}},
                                    }
                                }
                            }
                        }
                    ),
                    "https://cdn/k.gltf": _FakeResponse(content=gltf_bytes),
                    "https://cdn/k.bin": _FakeResponse(content=bin_bytes),
                }
            )
            res = prepare_project_pbr_assets(proj, cache_dir=cache, session=sess)
            self.assertEqual(res["warnings"], [])
            self.assertTrue((proj / "blender" / "_studio_pbr_kit.py").is_file())
            self.assertTrue((proj / "blender" / "_studio_cinema_kit.py").is_file())
            self.assertTrue((proj / "blender" / "_studio_voxel_kit.py").is_file())
            idx = json.loads((proj / "blender" / "textures" / "pbr_index.json").read_text(encoding="utf-8"))
            self.assertIn("katana", idx["models"])
            self.assertTrue((proj / idx["models"]["katana"]["gltf"]).is_file())

            # Both local and Colab script discovery must ignore _studio_*.py helpers
            self.assertEqual(detect_blender_spec(proj)["scripts"], ["blender/build_and_render.py"])
            self.assertEqual(_discover_blender_inputs(proj)["scripts"], ["blender/build_and_render.py"])

    def test_ensure_blender_binary_returns_existing_path_without_download(self):
        from colab.worker_runtime import _ensure_blender_binary

        with tempfile.TemporaryDirectory() as td:
            fake_bin = Path(td) / "blender"
            fake_bin.write_text("#!/bin/sh\n", encoding="utf-8")
            events = []
            got = _ensure_blender_binary(str(fake_bin), lambda pct, msg: events.append((pct, msg)))
            self.assertEqual(got, str(fake_bin))
            self.assertEqual(events, [])


if __name__ == "__main__":
    unittest.main()
