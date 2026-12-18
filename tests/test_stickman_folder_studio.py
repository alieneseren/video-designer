import asyncio
import json
import shutil
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from fastapi.exceptions import RequestValidationError
from starlette.requests import Request

from src.server import request_validation_exception_handler
from src.stickman_engine.remotion_folder_studio import (
    PROJECT_ROOT,
    _copy_render_inputs,
    _missing_declared_dependencies,
    _prepare_render_timeline,
    _project_uses_webgl,
    _write_upload_sidecars,
    inspect_project,
    render_project,
)


class StickmanFolderStudioTests(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory(prefix="stickman-folder-test-", dir=PROJECT_ROOT)
        self.project = Path(self.temp_dir.name) / "sample"
        (self.project / "src").mkdir(parents=True)
        (self.project / "public" / "audio").mkdir(parents=True)
        (self.project / "package.json").write_text("{}", encoding="utf-8")
        (self.project / "node_modules" / "example-package").mkdir(parents=True)
        (self.project / "node_modules" / ".cache").mkdir()
        (self.project / "node_modules" / "example-package" / "index.js").write_text("module.exports = true;", encoding="utf-8")
        (self.project / "src" / "index.ts").write_text("registerRoot(RemotionsRoot);", encoding="utf-8")
        (self.project / "src" / "Root.tsx").write_text(
            '<Composition id="StickmanComposition" />',
            encoding="utf-8",
        )
        self.timeline_path = self.project / "src" / "timeline.json"
        self.timeline = {
            "fps": 30,
            "scenes": [
                {"id": "scene1", "speaker": "narrator", "text": "Anlatım", "audioFile": "audio/scene1.mp3"},
                {"id": "scene2", "speaker": "oguzhan", "text": "Merhaba", "audioFile": "audio/scene2.mp3"},
                {"id": "scene3", "speaker": "durumcu", "text": "Hoş geldin", "audioFile": "audio/scene3.mp3"},
            ],
        }
        self._write_timeline()

    def tearDown(self):
        self.temp_dir.cleanup()

    def _write_timeline(self):
        self.timeline_path.write_text(json.dumps(self.timeline), encoding="utf-8")

    def test_inspection_suggests_voice_roles_and_lists_speakers(self):
        clones = [
            {"id": "vc_active", "name": "Kanal sesi", "voice_prompt_available": True},
            {"id": "vc_story_cast_male_warm", "name": "Genç erkek", "voice_prompt_available": True},
            {"id": "vc_story_cast_male_deep", "name": "Tok erkek", "voice_prompt_available": True},
        ]

        result = inspect_project(str(self.project), clones, active_clone_id="vc_active")

        self.assertEqual(result["composition_id"], "StickmanComposition")
        self.assertEqual([speaker["name"] for speaker in result["speakers"]], ["narrator", "oguzhan", "durumcu"])
        self.assertEqual(
            [speaker["suggested_clone_id"] for speaker in result["speakers"]],
            ["vc_active", "vc_story_cast_male_warm", "vc_story_cast_male_deep"],
        )

    def test_accepts_valid_project_outside_repository(self):
        with tempfile.TemporaryDirectory(prefix="external-stickman-") as external:
            ext_proj = Path(external) / "custom_proj"
            (ext_proj / "src").mkdir(parents=True)
            (ext_proj / "public" / "audio").mkdir(parents=True)
            (ext_proj / "package.json").write_text("{}", encoding="utf-8")
            (ext_proj / "src" / "index.ts").write_text("registerRoot(RemotionsRoot);", encoding="utf-8")
            (ext_proj / "src" / "Root.tsx").write_text(
                '<Composition id="StickmanComposition" />',
                encoding="utf-8",
            )
            (ext_proj / "src" / "timeline.json").write_text(json.dumps(self.timeline), encoding="utf-8")

            result = inspect_project(f'"{ext_proj}"', [])
            self.assertEqual(result["composition_id"], "StickmanComposition")
            self.assertEqual(Path(result["project_dir"]), ext_proj.resolve())

            dest = Path(external) / "isolated-work"
            _copy_render_inputs(ext_proj, dest)
            self.assertTrue((dest / "src" / "timeline.json").is_file())
            self.assertTrue((dest / "node_modules").is_dir())

    def test_rejects_system_root_directories(self):
        for forbidden in ("/", "/etc"):
            with self.assertRaisesRegex(ValueError, "Sistem dizinleri"):
                inspect_project(forbidden, [])

    def test_rejects_audio_paths_escaping_public_directory(self):
        self.timeline["scenes"][0]["audioFile"] = "../../outside.wav"
        self._write_timeline()

        with self.assertRaisesRegex(ValueError, "public/ dışına"):
            inspect_project(str(self.project), [])

    def test_rejects_sound_effect_paths_escaping_public_directory(self):
        self.timeline["scenes"][0]["sfxFile"] = "../../outside.mp3"
        self._write_timeline()

        with self.assertRaisesRegex(ValueError, "sfxFile yolu public/ dışına"):
            inspect_project(str(self.project), [])

    def test_inspection_warns_when_optional_sound_effect_is_missing(self):
        self.timeline["scenes"][0]["sfxFile"] = "sfx/canteen_ambience.mp3"
        self._write_timeline()

        result = inspect_project(str(self.project), [])

        self.assertEqual(
            result["asset_warnings"],
            [{"scene_id": "scene1", "path": "sfx/canteen_ambience.mp3"}],
        )

    def test_missing_optional_sound_effect_is_removed_only_from_render_timeline(self):
        self.timeline["scenes"][0]["sfxFile"] = "sfx/canteen_ambience.mp3"

        prepared, warnings = _prepare_render_timeline(self.project, self.timeline)

        self.assertNotIn("sfxFile", prepared["scenes"][0])
        self.assertEqual(self.timeline["scenes"][0]["sfxFile"], "sfx/canteen_ambience.mp3")
        self.assertEqual(warnings[0]["path"], "sfx/canteen_ambience.mp3")

    def test_inspection_loads_upload_metadata_for_editing(self):
        (self.project / "metadata.json").write_text(
            json.dumps({
                "title": "Kantin anısı",
                "description": "Kısa açıklama",
                "tags": ["askerlik", "komedi"],
                "language": "tr",
            }),
            encoding="utf-8",
        )

        result = inspect_project(str(self.project), [])

        self.assertEqual(result["metadata"]["title"], "Kantin anısı")
        self.assertEqual(result["metadata"]["tags"], ["askerlik", "komedi"])

    def test_upload_sidecars_match_dashboard_metadata_contract(self):
        output_dir = Path(self.temp_dir.name) / "upload"
        output_dir.mkdir()
        video_path = output_dir / "final.mp4"
        channel = {
            "channel_id": "ch_test_tr",
            "name": "Test Kanalı",
            "shorts_mode": True,
            "youtube_handle": "@test",
            "topic_category": "comedy",
        }

        _write_upload_sidecars(
            output_dir=output_dir,
            channel_id="ch_test_tr",
            channel_info=channel,
            title="Kantin anısı",
            description="Açıklama",
            tags=["askerlik", "komedi"],
            language="tr",
            composition_id="StickmanComposition",
            fps=30,
            video_path=video_path,
            missing_sfx=[],
        )
        metadata = json.loads((output_dir / "metadata.json").read_text(encoding="utf-8"))

        self.assertEqual(metadata["channel_id"], "ch_test_tr")
        self.assertEqual(metadata["title"], "Kantin anısı")
        self.assertEqual(metadata["tags"], ["askerlik", "komedi"])
        self.assertTrue(metadata["shorts_mode"])
        video_info = json.loads((output_dir / "video_info.json").read_text(encoding="utf-8"))
        self.assertFalse(video_info["uploaded_youtube"])
        self.assertEqual(video_info["channel_id"], "ch_test_tr")
        self.assertIn("AÇIKLAMA:", (output_dir / "youtube_metadata.txt").read_text(encoding="utf-8"))

    def test_stale_render_request_returns_readable_missing_field_error(self):
        errors = [
            {"type": "missing", "loc": ("body", "channel_id"), "msg": "Field required", "input": {}},
            {"type": "missing", "loc": ("body", "title"), "msg": "Field required", "input": {}},
        ]
        request = Request({
            "type": "http",
            "method": "POST",
            "path": "/api/stickman-folder/render",
            "headers": [],
        })

        response = asyncio.run(
            request_validation_exception_handler(request, RequestValidationError(errors))
        )
        body = json.loads(response.body)

        self.assertIn("kanal seçimi", body["detail"])
        self.assertIn("video başlığı", body["detail"])
        self.assertEqual(len(body["errors"]), 2)

    def test_rejects_symlinked_project_sources(self):
        external = Path(self.temp_dir.name) / "external-timeline.json"
        external.write_text(json.dumps(self.timeline), encoding="utf-8")
        self.timeline_path.unlink()
        self.timeline_path.symlink_to(external)

        with self.assertRaisesRegex(ValueError, "sembolik bağlantı"):
            inspect_project(str(self.project), [])

    def test_rejects_unsupported_language_before_rendering(self):
        with self.assertRaisesRegex(ValueError, "Desteklenmeyen seslendirme dili"):
            render_project(str(self.project), {}, "xx")

    def test_render_dependencies_are_linked_in_isolated_temp_tree(self):
        destination = Path(self.temp_dir.name) / "render-work"
        _copy_render_inputs(self.project, destination)

        self.assertTrue((destination / "node_modules" / "example-package").is_symlink())
        self.assertFalse((destination / "node_modules" / ".cache").exists())
        self.assertTrue((self.project / "node_modules" / "example-package" / "index.js").is_file())

    def test_render_deletes_source_folder_after_successful_render(self):
        channel_id = "test_stickman_cleanup_tmp"
        channel_root = PROJECT_ROOT / "output" / channel_id
        try:
            with tempfile.TemporaryDirectory(prefix="ext-render-clean-") as external:
                ext_proj = Path(external) / "proj_to_delete"
                (ext_proj / "src").mkdir(parents=True)
                (ext_proj / "public" / "audio").mkdir(parents=True)
                (ext_proj / "node_modules" / ".bin").mkdir(parents=True)
                (ext_proj / "node_modules" / ".bin" / "remotion").write_text("#!/bin/sh\n", encoding="utf-8")
                (ext_proj / "package.json").write_text("{}", encoding="utf-8")
                (ext_proj / "src" / "index.ts").write_text("registerRoot(RemotionsRoot);", encoding="utf-8")
                (ext_proj / "src" / "Root.tsx").write_text('<Composition id="StickmanComposition" />', encoding="utf-8")
                (ext_proj / "src" / "timeline.json").write_text(json.dumps(self.timeline), encoding="utf-8")

                clone_pt = Path(external) / "clone.pt"
                clone_pt.write_bytes(b"pt")

                class _FakeVoiceMgr:
                    def list_clones(self):
                        return [{"id": "vc_fake", "name": "Fake", "voice_pt_path": str(clone_pt)}]

                    def synthesize_speech(self, text, output_path, lang="tr", clone_id=""):
                        Path(output_path).parent.mkdir(parents=True, exist_ok=True)
                        Path(output_path).write_bytes(b"RIFF" + b"\x00" * 2048)
                        return True

                def _fake_subprocess(cmd, **kwargs):
                    Path(cmd[5]).write_bytes(b"\x00" * 120_000)
                    return SimpleNamespace(returncode=0, stdout="", stderr="")

                voice_map = {s: "vc_fake" for s in ("narrator", "oguzhan", "durumcu")}
                ch_info = {"channel_id": channel_id, "name": "Test Cleanup", "shorts_mode": True}

                with patch("src.voice_clone_manager.VoiceCloneManager", return_value=_FakeVoiceMgr()), \
                     patch("src.stickman_engine.remotion_folder_studio._probe_duration", return_value=1.5), \
                     patch("src.stickman_engine.remotion_folder_studio.subprocess.run", side_effect=_fake_subprocess):
                    res = render_project(
                        project_dir=str(ext_proj),
                        voice_map=voice_map,
                        language="tr",
                        channel_id=channel_id,
                        channel_info=ch_info,
                        upload_metadata={"title": "Temiz Test", "description": "Aciklama", "tags": ["test"]},
                    )

                self.assertTrue(res["source_deleted"])
                self.assertFalse(ext_proj.exists())
                out_dir = Path(res["output_dir"])
                self.assertEqual(Path(res["video_path"]).name, "final.mp4")
                self.assertTrue(Path(res["video_path"]).is_file())
                self.assertTrue((out_dir / "metadata.json").is_file())
                self.assertTrue((out_dir / "video_info.json").is_file())
                self.assertTrue((out_dir / "youtube_metadata.txt").is_file())
                self.assertTrue((out_dir / "render_manifest.json").is_file())
        finally:
            shutil.rmtree(channel_root, ignore_errors=True)

    def test_render_preserves_source_folder_when_render_fails(self):
        channel_id = "test_stickman_preserve_tmp"
        channel_root = PROJECT_ROOT / "output" / channel_id
        try:
            with tempfile.TemporaryDirectory(prefix="ext-render-fail-") as external:
                ext_proj = Path(external) / "proj_keep"
                (ext_proj / "src").mkdir(parents=True)
                (ext_proj / "public" / "audio").mkdir(parents=True)
                (ext_proj / "node_modules" / ".bin").mkdir(parents=True)
                (ext_proj / "node_modules" / ".bin" / "remotion").write_text("#!/bin/sh\n", encoding="utf-8")
                (ext_proj / "package.json").write_text("{}", encoding="utf-8")
                (ext_proj / "src" / "index.ts").write_text("registerRoot(RemotionsRoot);", encoding="utf-8")
                (ext_proj / "src" / "Root.tsx").write_text('<Composition id="StickmanComposition" />', encoding="utf-8")
                (ext_proj / "src" / "timeline.json").write_text(json.dumps(self.timeline), encoding="utf-8")

                clone_pt = Path(external) / "clone.pt"
                clone_pt.write_bytes(b"pt")

                class _FakeVoiceMgr:
                    def list_clones(self):
                        return [{"id": "vc_fake", "name": "Fake", "voice_pt_path": str(clone_pt)}]

                    def synthesize_speech(self, text, output_path, lang="tr", clone_id=""):
                        Path(output_path).parent.mkdir(parents=True, exist_ok=True)
                        Path(output_path).write_bytes(b"RIFF" + b"\x00" * 2048)
                        return True

                def _fail_subprocess(cmd, **kwargs):
                    return SimpleNamespace(returncode=1, stdout="", stderr="Render error")

                voice_map = {s: "vc_fake" for s in ("narrator", "oguzhan", "durumcu")}
                ch_info = {"channel_id": channel_id, "name": "Test Fail", "shorts_mode": True}

                with patch("src.voice_clone_manager.VoiceCloneManager", return_value=_FakeVoiceMgr()), \
                     patch("src.stickman_engine.remotion_folder_studio._probe_duration", return_value=1.5), \
                     patch("src.stickman_engine.remotion_folder_studio.subprocess.run", side_effect=_fail_subprocess):
                    with self.assertRaises(RuntimeError):
                        render_project(
                            project_dir=str(ext_proj),
                            voice_map=voice_map,
                            language="tr",
                            channel_id=channel_id,
                            channel_info=ch_info,
                            upload_metadata={"title": "Basarisiz Test"},
                        )

                self.assertTrue(ext_proj.exists())
        finally:
            shutil.rmtree(channel_root, ignore_errors=True)

    def test_voice_clone_registry_deduplicates_duplicate_entries(self):
        import src.voice_clone_manager as vcm_mod

        with tempfile.TemporaryDirectory(prefix="vc-dedup-") as td:
            clones_dir = Path(td)
            reg_file = clones_dir / "registry.json"
            c1_dir = clones_dir / "vc_dup"
            c2_dir = clones_dir / "vc_folder_only"
            c1_dir.mkdir()
            c2_dir.mkdir()
            c2_meta = {"id": "vc_folder_only", "name": "Klasor Klon", "created_at": "2026-12-01 23:00:00"}
            (c2_dir / "meta.json").write_text(json.dumps(c2_meta), encoding="utf-8")

            reg_payload = {
                "active_id": "vc_dup",
                "clones": [
                    {"id": "vc_dup", "name": "Kopya 1", "created_at": "2026-12-01 22:00:00"},
                    {"id": "vc_dup", "name": "Kopya 1", "created_at": "2026-12-01 22:00:00"},
                ],
            }
            reg_file.write_text(json.dumps(reg_payload), encoding="utf-8")

            with patch.object(vcm_mod, "CLONES_DIR", clones_dir), \
                 patch.object(vcm_mod, "REGISTRY_FILE", reg_file):
                mgr = vcm_mod.VoiceCloneManager()
                clones = mgr.list_clones()

            ids = [c["id"] for c in clones]
            self.assertEqual(len(ids), 2)
            self.assertEqual(set(ids), {"vc_dup", "vc_folder_only"})

            persisted = json.loads(reg_file.read_text(encoding="utf-8"))
            self.assertEqual([c["id"] for c in persisted["clones"]], ["vc_dup", "vc_folder_only"])

    def _make_episode(self, parent: Path, name: str, speakers: list[str], title: str) -> Path:
        ep = parent / name
        (ep / "src").mkdir(parents=True)
        (ep / "public" / "audio").mkdir(parents=True)
        (ep / "node_modules" / ".bin").mkdir(parents=True)
        (ep / "node_modules" / ".bin" / "remotion").write_text("#!/bin/sh\n", encoding="utf-8")
        (ep / "package.json").write_text("{}", encoding="utf-8")
        (ep / "src" / "index.ts").write_text("registerRoot(RemotionsRoot);", encoding="utf-8")
        (ep / "src" / "Root.tsx").write_text('<Composition id="MainVideo" />', encoding="utf-8")
        scenes = [
            {"id": f"s{i+1}", "speaker": sp, "text": f"Metin {i+1}", "audioFile": f"audio/s{i+1}.wav"}
            for i, sp in enumerate(speakers)
        ]
        (ep / "src" / "timeline.json").write_text(json.dumps({"fps": 30, "scenes": scenes}), encoding="utf-8")
        (ep / "metadata.json").write_text(
            json.dumps({"title": title, "description": f"{title} aciklama", "tags": ["sezon", name], "language": "tr"}),
            encoding="utf-8",
        )
        return ep

    def test_inspect_season_folder_discovers_episodes_in_natural_order_and_unifies_speakers(self):
        with tempfile.TemporaryDirectory(prefix="season-inspect-") as external:
            season = Path(external) / "sezon_1"
            season.mkdir()
            (season / ".DS_Store").write_bytes(b"")
            (season / "not_an_episode").mkdir()
            self._make_episode(season, "bolum_10", ["mert", "yabanci"], "10. Bölüm")
            self._make_episode(season, "bolum_2", ["mert", "kadir"], "2. Bölüm")
            self._make_episode(season, "bolum_1", ["mert", "hasan"], "1. Bölüm")

            clones = [
                {"id": "vc_m1", "name": "Erkek 1", "gender": "male", "voice_prompt_available": True},
                {"id": "vc_m2", "name": "Erkek 2", "gender": "male", "voice_prompt_available": True},
                {"id": "vc_f1", "name": "Kadin 1", "gender": "female", "voice_prompt_available": True},
            ]
            info = inspect_project(str(season), clones)

            self.assertEqual(info["mode"], "season")
            self.assertEqual(info["episode_count"], 3)
            self.assertEqual([e["name"] for e in info["episodes"]], ["bolum_1", "bolum_2", "bolum_10"])
            self.assertEqual([s["folder"] for s in info["skipped_folders"]], ["not_an_episode"])
            speaker_names = {s["name"] for s in info["speakers"]}
            self.assertEqual(speaker_names, {"mert", "hasan", "kadir", "yabanci"})
            # Default male/unknown speaker suggestions avoid picking female-only clone when male clones exist
            for sp in info["speakers"]:
                self.assertIn(sp["suggested_clone_id"], {"vc_m1", "vc_m2"})

    def test_render_season_renders_all_episodes_sequentially_and_cleans_up(self):
        channel_id = "test_stickman_season_ok"
        channel_root = PROJECT_ROOT / "output" / channel_id
        try:
            with tempfile.TemporaryDirectory(prefix="season-render-") as external:
                season = Path(external) / "sezon_1"
                season.mkdir()
                (season / ".DS_Store").write_bytes(b"")
                self._make_episode(season, "bolum_1", ["mert"], "Bölüm 1 Başlık")
                self._make_episode(season, "bolum_2", ["kadir", "hasan"], "Bölüm 2 Başlık")

                clone_pt = Path(external) / "clone.pt"
                clone_pt.write_bytes(b"pt")

                class _FakeVoiceMgr:
                    def list_clones(self):
                        return [{"id": "vc_fake", "name": "Fake", "voice_pt_path": str(clone_pt)}]

                    def synthesize_speech(self, text, output_path, lang="tr", clone_id=""):
                        Path(output_path).parent.mkdir(parents=True, exist_ok=True)
                        Path(output_path).write_bytes(b"RIFF" + b"\x00" * 2048)
                        return True

                render_order: list[str] = []

                def _fake_subproc(cmd, **kwargs):
                    render_order.append(Path(kwargs["cwd"]).name)
                    Path(cmd[5]).write_bytes(b"\x00" * 120_000)
                    return SimpleNamespace(returncode=0, stdout="", stderr="")

                ch_info = {"channel_id": channel_id, "name": "Sezon Test", "shorts_mode": True}
                with patch("src.voice_clone_manager.VoiceCloneManager", return_value=_FakeVoiceMgr()), \
                     patch("src.stickman_engine.remotion_folder_studio._probe_duration", return_value=1.2), \
                     patch("src.stickman_engine.remotion_folder_studio.subprocess.run", side_effect=_fake_subproc):
                    res = render_project(
                        project_dir=str(season),
                        voice_map={"mert": "vc_fake", "kadir": "vc_fake", "hasan": "vc_fake"},
                        language="tr",
                        channel_id=channel_id,
                        channel_info=ch_info,
                        upload_metadata={"title": "sezon_1"},
                    )

                self.assertEqual(res["mode"], "season")
                self.assertEqual(render_order, ["bolum_1", "bolum_2"])
                self.assertEqual(res["episodes_completed"], 2)
                self.assertEqual(res["episodes_failed"], 0)
                self.assertTrue(res["season_dir_deleted"])
                self.assertFalse(season.exists())
                for ep_res in res["episodes"]:
                    self.assertEqual(ep_res["status"], "success")
                    self.assertTrue(Path(ep_res["video_path"]).is_file())
                    meta = json.loads((Path(ep_res["output_dir"]) / "metadata.json").read_text(encoding="utf-8"))
                    self.assertEqual(meta["title"], ep_res["title"])
        finally:
            shutil.rmtree(channel_root, ignore_errors=True)

    def test_render_season_partial_failure_preserves_failed_episode_and_season_dir(self):
        channel_id = "test_stickman_season_partial"
        channel_root = PROJECT_ROOT / "output" / channel_id
        try:
            with tempfile.TemporaryDirectory(prefix="season-partial-") as external:
                season = Path(external) / "sezon_partial"
                season.mkdir()
                ep1 = self._make_episode(season, "bolum_1", ["mert"], "Bölüm 1")
                ep2 = self._make_episode(season, "bolum_2", ["kadir"], "Bölüm 2")

                clone_pt = Path(external) / "clone.pt"
                clone_pt.write_bytes(b"pt")

                class _FakeVoiceMgr:
                    def list_clones(self):
                        return [{"id": "vc_fake", "name": "Fake", "voice_pt_path": str(clone_pt)}]

                    def synthesize_speech(self, text, output_path, lang="tr", clone_id=""):
                        Path(output_path).parent.mkdir(parents=True, exist_ok=True)
                        Path(output_path).write_bytes(b"RIFF" + b"\x00" * 2048)
                        return True

                def _partial_subproc(cmd, **kwargs):
                    ep_name = Path(kwargs["cwd"]).name
                    if ep_name == "bolum_2":
                        return SimpleNamespace(returncode=1, stdout="", stderr="ep2 failed")
                    Path(cmd[5]).write_bytes(b"\x00" * 120_000)
                    return SimpleNamespace(returncode=0, stdout="", stderr="")

                ch_info = {"channel_id": channel_id, "name": "Partial Test", "shorts_mode": True}
                with patch("src.voice_clone_manager.VoiceCloneManager", return_value=_FakeVoiceMgr()), \
                     patch("src.stickman_engine.remotion_folder_studio._probe_duration", return_value=1.2), \
                     patch("src.stickman_engine.remotion_folder_studio.subprocess.run", side_effect=_partial_subproc):
                    res = render_project(
                        project_dir=str(season),
                        voice_map={"mert": "vc_fake", "kadir": "vc_fake"},
                        language="tr",
                        channel_id=channel_id,
                        channel_info=ch_info,
                        upload_metadata={"title": "sezon_partial"},
                    )

                self.assertEqual(res["episodes_completed"], 1)
                self.assertEqual(res["episodes_failed"], 1)
                self.assertFalse(res["season_dir_deleted"])
                self.assertFalse(ep1.exists())
                self.assertTrue(ep2.exists())
                self.assertTrue(season.exists())
        finally:
            shutil.rmtree(channel_root, ignore_errors=True)

    def test_accepts_turkish_unicode_channel_id_and_rejects_path_traversal(self):
        from fastapi.testclient import TestClient
        from src.server import app
        from src.stickman_engine.remotion_folder_studio import _is_valid_channel_id

        self.assertTrue(_is_valid_channel_id("kısasezon"))
        self.assertTrue(_is_valid_channel_id("niyaz_bağrıyanık"))
        for bad in ("", ".", "..", "../etc", "a/b", "a\\b", "bad channel!"):
            self.assertFalse(_is_valid_channel_id(bad), f"Expected invalid: {bad!r}")
            with self.assertRaisesRegex(ValueError, "geçerli bir kanal seçilmelidir"):
                render_project(
                    project_dir=str(self.project),
                    voice_map={},
                    language="tr",
                    channel_id=bad,
                    channel_info={"channel_id": bad},
                    upload_metadata={"title": "Test"},
                )

        # HTTP endpoint accepts Turkish channel_id ("kısasezon") without 400 regex failure
        with patch("src.server.ChannelManager") as mock_cm, \
             patch("src.stickman_engine.remotion_folder_studio.render_project", return_value={"video_path": "v.mp4", "output_dir": "o", "size_mb": 1.0}):
            mock_cm.return_value.get_channel.return_value = {"channel_id": "kısasezon", "name": "Kısa Sezon", "topic_category": "story"}
            client = TestClient(app)
            resp = client.post(
                "/api/stickman-folder/render",
                json={
                    "project_dir": str(self.project),
                    "channel_id": "kısasezon",
                    "voice_map": {"narrator": "vc_1"},
                    "title": "Kısa Sezon Bölüm 1",
                },
            )
            self.assertEqual(resp.status_code, 200)
            self.assertTrue(resp.json()["success"])

    def test_render_project_vps_target_uploads_renders_downloads_and_cleans_remote(self):
        import tarfile

        channel_id = "test_stickman_vps_tmp"
        channel_root = PROJECT_ROOT / "output" / channel_id
        try:
            with tempfile.TemporaryDirectory(prefix="vps-render-") as external:
                ext_proj = Path(external) / "proj_vps"
                self._make_episode(Path(external), "proj_vps", ["mert"], "VPS Bölüm 1")
                # Remove local remotion CLI to confirm VPS mode does not require local Remotion binary
                (ext_proj / "node_modules" / ".bin" / "remotion").unlink()

                ssh_key = Path(external) / "id_test"
                ssh_key.write_text("KEY", encoding="utf-8")
                clone_pt = Path(external) / "clone.pt"
                clone_pt.write_bytes(b"pt")

                class _FakeVoiceMgr:
                    def list_clones(self):
                        return [{"id": "vc_fake", "name": "Fake", "voice_pt_path": str(clone_pt)}]

                    def synthesize_speech(self, text, output_path, lang="tr", clone_id=""):
                        Path(output_path).parent.mkdir(parents=True, exist_ok=True)
                        Path(output_path).write_bytes(b"RIFF" + b"\x00" * 2048)
                        return True

                ssh_cmds: list[str] = []
                scp_calls: list[list[str]] = []
                tar_members: list[str] = []

                class _FakeRunner:
                    host = "1.2.3.4"
                    user = "ubuntu"
                    key_path = str(ssh_key)
                    remote_dir = "/home/ubuntu/yt-remote-worker"
                    strict_host_key_checking = "accept-new"

                    def _run_ssh_cmd(self, cmd_str: str, timeout: int = 25):
                        ssh_cmds.append(cmd_str)
                        return 0, "", ""

                def _fake_subproc(cmd, **kwargs):
                    exe = Path(cmd[0]).name
                    if exe == "scp":
                        scp_calls.append(list(cmd))
                        # Upload bundle or download final.mp4
                        if cmd[-1].endswith("bundle.tar.gz"):
                            with tarfile.open(cmd[-2], "r:gz") as tf:
                                tar_members.extend(tf.getnames())
                        elif cmd[-2].endswith("final.mp4"):
                            Path(cmd[-1]).write_bytes(b"\x00" * 120_000)
                        return SimpleNamespace(returncode=0, stdout="", stderr="")
                    if exe == "ssh":
                        ssh_cmds.append(cmd[-1])
                        return SimpleNamespace(returncode=0, stdout="", stderr="")
                    return SimpleNamespace(returncode=0, stdout="", stderr="")

                ch_info = {"channel_id": channel_id, "name": "VPS Test", "shorts_mode": True}
                with patch("src.remote_runner.RemoteRunner", return_value=_FakeRunner()), \
                     patch("src.voice_clone_manager.VoiceCloneManager", return_value=_FakeVoiceMgr()), \
                     patch("src.stickman_engine.remotion_folder_studio._probe_duration", return_value=1.2), \
                     patch("src.stickman_engine.remotion_folder_studio.subprocess.run", side_effect=_fake_subproc):
                    res = render_project(
                        project_dir=str(ext_proj),
                        voice_map={"mert": "vc_fake"},
                        language="tr",
                        channel_id=channel_id,
                        channel_info=ch_info,
                        upload_metadata={"title": "VPS Test Video"},
                        render_target="vps",
                    )

                self.assertEqual(res["render_target"], "vps")
                self.assertEqual(len(scp_calls), 2)
                self.assertIn("src/timeline.json", tar_members)
                self.assertFalse(any("node_modules" in m for m in tar_members))
                self.assertTrue(any("nice -n 19" in c and "remotion" in c for c in ssh_cmds))
                self.assertTrue(any(c.startswith("rm -rf ") for c in ssh_cmds))
                manifest = json.loads((Path(res["output_dir"]) / "render_manifest.json").read_text(encoding="utf-8"))
                self.assertEqual(manifest["render_target"], "vps")
        finally:
            shutil.rmtree(channel_root, ignore_errors=True)

    def test_render_endpoint_accepts_vps_render_target(self):
        from fastapi.testclient import TestClient
        from src.server import app

        with patch("src.server.ChannelManager") as mock_cm, \
             patch("src.stickman_engine.remotion_folder_studio.render_project", return_value={"video_path": "v.mp4", "output_dir": "o", "size_mb": 1.0, "render_target": "vps"}) as mock_render:
            mock_cm.return_value.get_channel.return_value = {"channel_id": "kısasezon", "name": "Kısa Sezon", "topic_category": "story"}
            client = TestClient(app)

            bad_resp = client.post(
                "/api/stickman-folder/render",
                json={
                    "project_dir": str(self.project),
                    "channel_id": "kısasezon",
                    "voice_map": {"narrator": "vc_1"},
                    "title": "Bad Target",
                    "render_target": "quantum_cloud",
                },
            )
            self.assertEqual(bad_resp.status_code, 400)

            ok_resp = client.post(
                "/api/stickman-folder/render",
                json={
                    "project_dir": str(self.project),
                    "channel_id": "kısasezon",
                    "voice_map": {"narrator": "vc_1"},
                    "title": "VPS Test",
                    "render_target": "vps",
                },
            )
            self.assertEqual(ok_resp.status_code, 200)
            self.assertTrue(ok_resp.json()["success"])
            self.assertEqual(mock_render.call_args.kwargs["render_target"], "vps")

    def test_missing_declared_dependencies_detects_unscoped_and_scoped(self):
        pkg_json = self.project / "package.json"
        pkg_json.write_text(
            json.dumps(
                {
                    "dependencies": {
                        "example-package": "^1.0.0",
                        "three": "^0.160.0",
                        "@react-three/fiber": "^8.15.19",
                    }
                }
            ),
            encoding="utf-8",
        )
        missing = _missing_declared_dependencies(pkg_json, self.project / "node_modules")
        self.assertEqual(missing, ["@react-three/fiber", "three"])

        (self.project / "node_modules" / "three").mkdir()
        (self.project / "node_modules" / "@react-three" / "fiber").mkdir(parents=True)
        self.assertEqual(_missing_declared_dependencies(pkg_json, self.project / "node_modules"), [])

    def test_project_uses_webgl_detection(self):
        pkg_3d = self.project / "package.json"
        pkg_3d.write_text(json.dumps({"dependencies": {"three": "^0.160.0"}}), encoding="utf-8")
        self.assertTrue(_project_uses_webgl(pkg_3d))

        pkg_2d = Path(self.temp_dir.name) / "pkg_2d.json"
        pkg_2d.write_text(json.dumps({"dependencies": {"remotion": "^4.0.0"}}), encoding="utf-8")
        self.assertFalse(_project_uses_webgl(pkg_2d))

    def test_copy_render_inputs_runs_npm_install_when_deps_missing(self):
        with tempfile.TemporaryDirectory(prefix="ext-npm-fallback-") as external:
            ext_proj = Path(external) / "proj_custom_dep"
            (ext_proj / "src").mkdir(parents=True)
            (ext_proj / "public" / "audio").mkdir(parents=True)
            (ext_proj / "package.json").write_text(
                json.dumps({"dependencies": {"some-custom-uninstalled-pkg": "^1.0.0"}}),
                encoding="utf-8",
            )
            (ext_proj / "src" / "index.ts").write_text("registerRoot(RemotionsRoot);", encoding="utf-8")
            (ext_proj / "src" / "Root.tsx").write_text('<Composition id="MainVideo" />', encoding="utf-8")
            (ext_proj / "src" / "timeline.json").write_text(json.dumps(self.timeline), encoding="utf-8")

            dest = Path(external) / "work"
            calls = []

            def _fake_npm(cmd, cwd=None, **kwargs):
                calls.append((cmd, cwd))
                (Path(cwd) / "node_modules" / "some-custom-uninstalled-pkg").mkdir(parents=True, exist_ok=True)
                return SimpleNamespace(returncode=0, stdout="", stderr="")

            with patch("src.stickman_engine.remotion_folder_studio.subprocess.run", side_effect=_fake_npm):
                _copy_render_inputs(ext_proj, dest)

            self.assertEqual(len(calls), 1)
            self.assertEqual(calls[0][0][:2], ["npm", "install"])
            self.assertEqual(calls[0][1], dest)
            self.assertTrue((dest / "node_modules" / "some-custom-uninstalled-pkg").is_dir())

    def test_local_3d_render_passes_gl_flag_keeping_output_arg_index(self):
        channel_id = "test_stickman_3d_gl_tmp"
        channel_root = PROJECT_ROOT / "output" / channel_id
        try:
            with tempfile.TemporaryDirectory(prefix="ext-3d-gl-") as external:
                ext_proj = Path(external) / "proj_3d_gl"
                (ext_proj / "src").mkdir(parents=True)
                (ext_proj / "public" / "audio").mkdir(parents=True)
                (ext_proj / "node_modules" / ".bin").mkdir(parents=True)
                (ext_proj / "node_modules" / ".bin" / "remotion").write_text("#!/bin/sh\n", encoding="utf-8")
                (ext_proj / "node_modules" / "three").mkdir()
                (ext_proj / "package.json").write_text(
                    json.dumps({"dependencies": {"three": "^0.160.0"}}),
                    encoding="utf-8",
                )
                (ext_proj / "src" / "index.ts").write_text("registerRoot(RemotionsRoot);", encoding="utf-8")
                (ext_proj / "src" / "Root.tsx").write_text('<Composition id="MainVideo" />', encoding="utf-8")
                (ext_proj / "src" / "timeline.json").write_text(json.dumps(self.timeline), encoding="utf-8")

                clone_pt = Path(external) / "clone.pt"
                clone_pt.write_bytes(b"pt")

                class _FakeVoiceMgr:
                    def list_clones(self):
                        return [{"id": "vc_fake", "name": "Fake", "voice_pt_path": str(clone_pt)}]

                    def synthesize_speech(self, text, output_path, lang="tr", clone_id=""):
                        Path(output_path).parent.mkdir(parents=True, exist_ok=True)
                        Path(output_path).write_bytes(b"RIFF" + b"\x00" * 2048)
                        return True

                seen_cmds = []

                def _fake_sub(cmd, **kwargs):
                    seen_cmds.append(cmd)
                    Path(cmd[5]).write_bytes(b"\x00" * 120_000)
                    return SimpleNamespace(returncode=0, stdout="", stderr="")

                with patch("src.voice_clone_manager.VoiceCloneManager", return_value=_FakeVoiceMgr()), \
                     patch("src.stickman_engine.remotion_folder_studio._probe_duration", return_value=2.0), \
                     patch("src.stickman_engine.remotion_folder_studio.subprocess.run", side_effect=_fake_sub):
                    res = render_project(
                        project_dir=str(ext_proj),
                        voice_map={"narrator": "vc_fake", "oguzhan": "vc_fake", "durumcu": "vc_fake"},
                        language="tr",
                        channel_id=channel_id,
                        upload_metadata={"title": "3D GL Flag Test", "description": "desc", "tags": ["3d"]},
                        channel_info={"channel_id": channel_id, "name": "Test 3D"},
                        delete_source=False,
                    )

                self.assertTrue(Path(res["video_path"]).is_file())
                remotion_cmd = seen_cmds[0]
                self.assertIn("--gl", remotion_cmd)
                self.assertEqual(remotion_cmd[5], res["video_path"])
        finally:
            shutil.rmtree(channel_root, ignore_errors=True)


if __name__ == "__main__":
    unittest.main()


class FolderStudioMediaAndVoiceTests(unittest.TestCase):
    def test_yeni_kayit_3_only_in_folder_catalog(self):
        from src.series_cast_store import get_clean_voice_catalog, FOLDER_STUDIO_EXTRA_CLONE_IDS
        clones = [{"id": "vc_1792868444", "name": "Yeni Kayıt 3", "gender": "male", "voice_prompt_available": True},
                  {"id": "vc_1796243800", "name": "Yapildi 1", "gender": "male", "voice_prompt_available": True}]
        plain = [c["id"] for c in get_clean_voice_catalog(clones)["all"]]
        folder = [c["id"] for c in get_clean_voice_catalog(clones, include_ids=FOLDER_STUDIO_EXTRA_CLONE_IDS)["all"]]
        self.assertNotIn("vc_1792868444", plain)
        self.assertEqual(folder[0], "vc_1792868444")

    def test_credits_block(self):
        from src.stickman_engine.remotion_folder_studio import _credits_description_block
        out = _credits_description_block([{"file": "a", "title": "File:X.jpg", "license": "CC BY-SA 2.0", "url": "https://u/x.jpg?utm=1"}], "en")
        self.assertIn("Image credits:", out)
        self.assertIn("https://u/x.jpg", out)
        self.assertNotIn("utm", out)
