import asyncio
import json
import tempfile
import unittest
from pathlib import Path

from fastapi.exceptions import RequestValidationError
from starlette.requests import Request

from src.server import request_validation_exception_handler
from src.stickman_engine.remotion_folder_studio import (
    PROJECT_ROOT,
    _copy_render_inputs,
    _prepare_render_timeline,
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

    def test_rejects_projects_outside_repository(self):
        with tempfile.TemporaryDirectory() as external:
            with self.assertRaisesRegex(ValueError, "yalnızca bu uygulamanın"):
                inspect_project(external, [])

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


if __name__ == "__main__":
    unittest.main()
