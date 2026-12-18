import io
import json
import shutil
import subprocess
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest import mock

from src.stickman_engine import blender_folder_runner as bfr
from src.stickman_engine import remotion_folder_studio as rfs


def _make_zip_bytes(files: dict[str, str]) -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        for rel, content in files.items():
            zf.writestr(rel, content)
    return buf.getvalue()


def _create_min_remotion(root: Path) -> None:
    (root / "src").mkdir(parents=True, exist_ok=True)
    (root / "public" / "audio").mkdir(parents=True, exist_ok=True)
    (root / "package.json").write_text('{"name": "demo", "dependencies": {"remotion": "4.0.529"}}', encoding="utf-8")
    (root / "src" / "Root.tsx").write_text('<Composition id="MainVideo" />', encoding="utf-8")
    (root / "src" / "index.ts").write_text("export {};\n", encoding="utf-8")
    (root / "src" / "timeline.json").write_text(
        json.dumps(
            {
                "fps": 30,
                "width": 1080,
                "height": 1920,
                "scenes": [
                    {"id": "s1", "speaker": "narrator", "text": "Merhaba dünya", "audioFile": "audio/s1.wav"}
                ],
            }
        ),
        encoding="utf-8",
    )


class BlenderFolderRunnerUnitTests(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.root = Path(self._tmp.name)

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def test_detect_manifest_standalone_and_hybrid_and_timeline_and_convention(self):
        # 1. Non-Blender Remotion returns None
        rem = self.root / "plain_remotion"
        _create_min_remotion(rem)
        self.assertIsNone(bfr.detect_blender_spec(rem))

        # 2. Manifest standalone
        sa = self.root / "sa_manifest"
        (sa / "blender").mkdir(parents=True, exist_ok=True)
        (sa / "blender" / "make.py").write_text("import bpy\n", encoding="utf-8")
        (sa / "blender_manifest.json").write_text(
            json.dumps({"mode": "standalone", "scripts": ["blender/make.py"], "fps": 24, "width": 1280, "height": 720}),
            encoding="utf-8",
        )
        spec_sa = bfr.detect_blender_spec(sa)
        self.assertIsNotNone(spec_sa)
        self.assertEqual(spec_sa["mode"], "standalone")
        self.assertEqual(spec_sa["render_engine"], "blender")
        self.assertEqual(spec_sa["scripts"], ["blender/make.py"])
        self.assertEqual((spec_sa["fps"], spec_sa["width"], spec_sa["height"]), (24, 1280, 720))

        # 3. Manifest / auto hybrid when Remotion files also exist
        hyb = self.root / "hybrid_proj"
        _create_min_remotion(hyb)
        (hyb / "blender").mkdir(parents=True, exist_ok=True)
        (hyb / "blender" / "bg3d.py").write_text("import bpy\n", encoding="utf-8")
        spec_hyb = bfr.detect_blender_spec(hyb)
        self.assertIsNotNone(spec_hyb)
        self.assertEqual(spec_hyb["mode"], "hybrid")
        self.assertEqual(spec_hyb["render_engine"], "blender_remotion")
        self.assertEqual(spec_hyb["scripts"], ["blender/bg3d.py"])

        # 4. Timeline renderMode: "blender"
        tl_only = self.root / "tl_proj"
        (tl_only / "scripts").mkdir(parents=True, exist_ok=True)
        (tl_only / "scripts" / "scene.py").write_text("import bpy\n", encoding="utf-8")
        (tl_only / "timeline.json").write_text(
            json.dumps({"renderMode": "blender", "blenderScript": "scripts/scene.py", "scenes": []}),
            encoding="utf-8",
        )
        spec_tl = bfr.detect_blender_spec(tl_only)
        self.assertIsNotNone(spec_tl)
        self.assertEqual(spec_tl["source"], "timeline")
        self.assertEqual(spec_tl["scripts"], ["scripts/scene.py"])

    def test_path_traversal_rejected(self):
        proj = self.root / "bad_manifest"
        proj.mkdir(parents=True, exist_ok=True)
        (proj / "blender_manifest.json").write_text(
            json.dumps({"mode": "standalone", "scripts": ["../evil.py"]}),
            encoding="utf-8",
        )
        with self.assertRaises(ValueError):
            bfr.detect_blender_spec(proj)

    def test_zip_contains_blender_and_inspect_modes(self):
        z_bytes = _make_zip_bytes(
            {
                "blox_demo/blender_manifest.json": json.dumps({"mode": "standalone", "scripts": ["blender/run.py"]}),
                "blox_demo/blender/run.py": "import bpy\n",
                "blox_demo/metadata.json": json.dumps({"title": "Blox Demo", "language": "en"}),
            }
        )
        z_path = self.root / "blox.zip"
        z_path.write_bytes(z_bytes)
        self.assertTrue(rfs._zip_contains_remotion_project(z_path))

        extracted = rfs.extract_zip_to_workspace(z_bytes, target_base_dir=self.root / "ws", label="blox")
        inspected = rfs.inspect_project(str(extracted), clones=[])
        self.assertEqual(inspected["render_engine"], "blender")
        self.assertEqual(inspected["speakers"], [])
        self.assertIsNotNone(inspected["blender_info"])
        self.assertEqual(inspected["blender_info"]["mode"], "standalone")

        # Hybrid inspection
        hyb = self.root / "hyb_inspect"
        _create_min_remotion(hyb)
        (hyb / "blender").mkdir(parents=True, exist_ok=True)
        (hyb / "blender" / "scene.py").write_text("import bpy\n", encoding="utf-8")
        hyb_insp = rfs.inspect_project(str(hyb), clones=[])
        self.assertEqual(hyb_insp["render_engine"], "blender_remotion")
        self.assertEqual(len(hyb_insp["speakers"]), 1)

    def test_vps_rejected_for_blender_project(self):
        proj = self.root / "vps_deny"
        (proj / "blender").mkdir(parents=True, exist_ok=True)
        (proj / "blender" / "run.py").write_text("import bpy\n", encoding="utf-8")
        (proj / "blender_manifest.json").write_text(
            json.dumps({"mode": "standalone", "scripts": ["blender/run.py"]}),
            encoding="utf-8",
        )
        with self.assertRaises(ValueError):
            rfs.render_project(
                project_dir=str(proj),
                voice_map={},
                language="tr",
                channel_id="ch_a",
                upload_metadata={"title": "Test"},
                channel_info={"channel_id": "ch_a", "name": "Ch A"},
                render_target="vps",
                delete_source=False,
            )

    def test_http_render_endpoint_silent_blender_and_vps_guard(self):
        import sys
        from fastapi.testclient import TestClient

        src_dir = str((Path(__file__).resolve().parents[1] / "src"))
        if src_dir not in sys.path:
            sys.path.insert(0, src_dir)
        from server import app
        import server as srv_mod

        proj = self.root / "silent_http_blender"
        (proj / "blender").mkdir(parents=True, exist_ok=True)
        (proj / "blender" / "run.py").write_text("import bpy\n", encoding="utf-8")
        (proj / "blender_manifest.json").write_text(
            json.dumps({"mode": "standalone", "scripts": ["blender/run.py"]}),
            encoding="utf-8",
        )

        client = TestClient(app)
        with mock.patch.object(srv_mod.ChannelManager, "get_channel", return_value={"channel_id": "ch_test", "name": "Test"}):
            bad_vps = client.post(
                "/api/stickman-folder/render",
                json={
                    "project_dir": str(proj),
                    "voice_map": {},
                    "channel_id": "ch_test",
                    "title": "Blender VPS Test",
                    "render_target": "vps",
                },
            )
            self.assertEqual(bad_vps.status_code, 400)

            with mock.patch("stickman_engine.remotion_folder_studio.render_project", return_value={
                "mode": "single",
                "render_target": "local",
                "video_path": str(self.root / "final.mp4"),
                "output_dir": str(self.root),
                "size_mb": 1.2,
            }), mock.patch("src.stickman_engine.remotion_folder_studio.render_project", return_value={
                "mode": "single",
                "render_target": "local",
                "video_path": str(self.root / "final.mp4"),
                "output_dir": str(self.root),
                "size_mb": 1.2,
            }):
                ok_local = client.post(
                    "/api/stickman-folder/render",
                    json={
                        "project_dir": str(proj),
                        "voice_map": {},
                        "channel_id": "ch_test",
                        "title": "Silent Blender Test",
                        "render_target": "local",
                    },
                )
                self.assertEqual(ok_local.status_code, 200)

        too_long = client.post(
            "/api/stickman-folder/render",
            json={
                "project_dir": str(proj),
                "voice_map": {},
                "channel_id": "ch_test",
                "title": "X" * 110,
                "render_target": "local",
            },
        )
        self.assertEqual(too_long.status_code, 422)
        long_detail = too_long.json().get("detail", "")
        self.assertIn("100", long_detail)
        self.assertIn("video başlığı", long_detail)


class BlenderRealExecutionTests(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.root = Path(self._tmp.name)

    def tearDown(self) -> None:
        self._tmp.cleanup()

    @unittest.skipUnless(bfr.detect_blender_binary() is not None, "Local Blender binary not installed")
    def test_real_blender_zip_end_to_end_and_error_propagation(self):
        # 1. Verify a crashing Blender Python script is caught (--python-exit-code 1)
        bad_proj = self.root / "bad_blender"
        (bad_proj / "blender").mkdir(parents=True, exist_ok=True)
        (bad_proj / "blender" / "boom.py").write_text("import bpy\nraise RuntimeError('Intentional test crash')\n", encoding="utf-8")
        (bad_proj / "blender_manifest.json").write_text(
            json.dumps({"mode": "standalone", "scripts": ["blender/boom.py"], "fps": 24, "width": 320, "height": 180}),
            encoding="utf-8",
        )
        with self.assertRaises(RuntimeError) as ctx:
            bfr.run_blender_scripts(bad_proj, bfr.detect_blender_spec(bad_proj))
        self.assertIn("Intentional test crash", str(ctx.exception))

        # 2. Full ZIP -> extract -> render_project with Blender 5.0.1 & BLENDER_EEVEE_NEXT compat shim
        bpy_script = """import math
import os
from pathlib import Path
import bpy

bpy.ops.wm.read_factory_settings(use_empty=True)
scene = bpy.context.scene
scene.render.engine = 'BLENDER_EEVEE_NEXT'
scene.render.resolution_x = 320
scene.render.resolution_y = 180
scene.render.resolution_percentage = 100
scene.render.image_settings.file_format = 'PNG'
scene.frame_start = 1
scene.frame_end = 10

bpy.ops.mesh.primitive_cube_add(size=1.6, location=(0, 0, 0))
cube = bpy.context.active_object
mat = bpy.data.materials.new('Orange')
mat.use_nodes = True
bsdf = mat.node_tree.nodes.get('Principled BSDF')
if bsdf:
    bsdf.inputs['Base Color'].default_value = (0.95, 0.45, 0.1, 1.0)
cube.data.materials.append(mat)

for f, ang in [(1, 0.0), (10, math.pi / 2)]:
    scene.frame_set(f)
    cube.rotation_euler = (0.3, ang, 0.2)
    cube.keyframe_insert(data_path='rotation_euler', frame=f)

bpy.ops.object.light_add(type='SUN', location=(4, -4, 6))
bpy.context.active_object.data.energy = 3.0

bpy.ops.object.camera_add(location=(0, -4.5, 1.6), rotation=(math.radians(74), 0, 0))
scene.camera = bpy.context.active_object

frames_dir = Path(os.environ['STUDIO_FRAMES_DIR'])
frames_dir.mkdir(parents=True, exist_ok=True)
scene.render.filepath = str(frames_dir / 'frame_')
bpy.ops.render.render(animation=True)
"""
        z_bytes = _make_zip_bytes(
            {
                "cube3d/blender_manifest.json": json.dumps(
                    {
                        "mode": "standalone",
                        "scripts": ["blender/spin_cube.py"],
                        "fps": 24,
                        "width": 320,
                        "height": 180,
                    }
                ),
                "cube3d/metadata.json": json.dumps(
                    {"title": "Rotating Blender Cube", "description": "Test render", "language": "en"}
                ),
                "cube3d/blender/spin_cube.py": bpy_script,
            }
        )

        extracted = rfs.extract_zip_to_workspace(z_bytes, target_base_dir=self.root / "ws", label="cube3d")
        fake_proj_root = self.root / "studio_root"
        (fake_proj_root / "output" / "ch_test" / "yuklenecek").mkdir(parents=True, exist_ok=True)

        with mock.patch.object(rfs, "PROJECT_ROOT", fake_proj_root):
            res = rfs.render_project(
                project_dir=str(extracted),
                voice_map={},
                language="en",
                channel_id="ch_test",
                upload_metadata={"title": "Rotating Blender Cube", "description": "Desc", "tags": ["3d", "blender"]},
                channel_info={"channel_id": "ch_test", "name": "Test Channel", "shorts_mode": False},
                delete_source=False,
                render_target="local",
            )

        out_video = Path(res["video_path"])
        out_dir = Path(res["output_dir"])
        self.assertTrue(out_video.is_file())
        self.assertGreater(out_video.stat().st_size, 2_000)
        self.assertTrue((out_dir / "thumbnail.jpg").is_file())
        manifest = json.loads((out_dir / "render_manifest.json").read_text(encoding="utf-8"))
        self.assertEqual(manifest["render_engine"], "blender")

        probe = subprocess.run(
            ["ffprobe", "-v", "error", "-show_entries", "stream=codec_type,nb_frames", "-of", "json", str(out_video)],
            capture_output=True,
            text=True,
            check=True,
        )
        streams = json.loads(probe.stdout).get("streams", [])
        self.assertTrue(any(s.get("codec_type") == "video" for s in streams))
        self.assertTrue(any((shutil.which("ffmpeg") or "") != "" for _ in [1]))

    @unittest.skipUnless(bfr.detect_blender_binary() is not None, "Local Blender binary not installed")
    def test_real_blender_ffmpeg_file_format_compat(self):
        proj = self.root / "ffmpeg_compat"
        (proj / "blender").mkdir(parents=True, exist_ok=True)
        (proj / "out").mkdir(parents=True, exist_ok=True)
        mp4_script = """import math
import os
import bpy

bpy.ops.wm.read_factory_settings(use_empty=True)
scene = bpy.context.scene
scene.render.engine = 'BLENDER_EEVEE'
scene.render.resolution_x = 320
scene.render.resolution_y = 180
scene.render.fps = 24
scene.frame_start = 1
scene.frame_end = 10
scene.render.image_settings.file_format = 'FFMPEG'
scene.render.ffmpeg.format = 'MPEG4'
scene.render.ffmpeg.codec = 'H264'
scene.render.filepath = os.environ['STUDIO_OUTPUT_MP4']

bpy.ops.mesh.primitive_cube_add(size=1.8, location=(0, 0, 0))
cube = bpy.context.active_object
for f, a in [(1, 0.0), (10, math.pi)]:
    scene.frame_set(f)
    cube.rotation_euler = (0.4, a, 0.2)
    cube.keyframe_insert(data_path='rotation_euler', frame=f)
bpy.ops.object.light_add(type='SUN', location=(3, -3, 4))
bpy.ops.object.camera_add(location=(0, -4, 0.8), rotation=(math.radians(78), 0, 0))
scene.camera = bpy.context.active_object
bpy.ops.render.render(animation=True)
"""
        (proj / "blender" / "direct_mp4.py").write_text(mp4_script, encoding="utf-8")
        spec = {
            "mode": "standalone",
            "scripts": ["blender/direct_mp4.py"],
            "fps": 24,
            "width": 320,
            "height": 180,
            "timeout_seconds": 300,
        }
        out_mp4 = self.root / "direct_out.mp4"
        bfr.render_standalone_blender(proj, spec, output_mp4=out_mp4)
        self.assertTrue(out_mp4.is_file())
        self.assertGreater(out_mp4.stat().st_size, 1_000)
        probe = subprocess.run(
            ["ffprobe", "-v", "error", "-show_entries", "stream=codec_type", "-of", "json", str(out_mp4)],
            capture_output=True,
            text=True,
            check=True,
        )
        streams = json.loads(probe.stdout).get("streams", [])
        self.assertTrue(any(s.get("codec_type") == "video" for s in streams))

    @unittest.skipUnless(bfr.detect_blender_binary() is not None, "Local Blender binary not installed")
    def test_real_blender_v5_compositor_and_fcurves_compat(self):
        proj = self.root / "v5_compositor_fcurve"
        (proj / "blender").mkdir(parents=True, exist_ok=True)
        (proj / "out").mkdir(parents=True, exist_ok=True)
        script = """import math
import os
import bpy

bpy.ops.wm.read_factory_settings(use_empty=True)
scene = bpy.context.scene
scene.render.engine = 'BLENDER_EEVEE'
scene.render.resolution_x = 320
scene.render.resolution_y = 180
scene.render.fps = 24
scene.frame_start = 1
scene.frame_end = 10
scene.render.image_settings.file_format = 'FFMPEG'
scene.render.ffmpeg.format = 'MPEG4'
scene.render.ffmpeg.codec = 'H264'
scene.render.filepath = os.environ['STUDIO_OUTPUT_MP4']

# Legacy Blender 4.x compositor API removed in Blender 5.0
scene.use_nodes = True
tree = scene.node_tree
nodes = tree.nodes
links = tree.links
nodes.clear()
rl = nodes.new("CompositorNodeRLayers")
glare = nodes.new("CompositorNodeGlare")
glare.glare_type = 'FOG_GLOW'
glare.quality = 'MEDIUM'
glare.threshold = 0.85
glare.size = 7
glare.mix = 0.0
comp = nodes.new("CompositorNodeComposite")
links.new(rl.outputs["Image"], glare.inputs["Image"])
links.new(glare.outputs["Image"], comp.inputs["Image"])

bpy.ops.mesh.primitive_cube_add(size=1.8, location=(0, 0, 0))
cube = bpy.context.active_object
cube.keyframe_insert(data_path="rotation_euler", frame=1)
cube.rotation_euler = (0.4, math.pi, 0.2)
cube.keyframe_insert(data_path="rotation_euler", frame=10)
# Legacy Action.fcurves API removed in Blender 5.0
assert len(cube.animation_data.action.fcurves) >= 1
for fcurve in cube.animation_data.action.fcurves:
    for kp in fcurve.keyframe_points:
        kp.interpolation = 'LINEAR'

bpy.ops.object.light_add(type='SUN', location=(3, -3, 4))
bpy.ops.object.camera_add(location=(0, -4, 0.8), rotation=(math.radians(78), 0, 0))
scene.camera = bpy.context.active_object
bpy.ops.render.render(animation=True)
"""
        (proj / "blender" / "compositor_v5.py").write_text(script, encoding="utf-8")
        spec = {
            "mode": "standalone",
            "scripts": ["blender/compositor_v5.py"],
            "fps": 24,
            "width": 320,
            "height": 180,
            "timeout_seconds": 300,
        }
        out_mp4 = self.root / "v5_out.mp4"
        bfr.render_standalone_blender(proj, spec, output_mp4=out_mp4)
        self.assertTrue(out_mp4.is_file())
        self.assertGreater(out_mp4.stat().st_size, 1_000)
        probe = subprocess.run(
            ["ffprobe", "-v", "error", "-show_entries", "stream=codec_type", "-of", "json", str(out_mp4)],
            capture_output=True,
            text=True,
            check=True,
        )
        streams = json.loads(probe.stdout).get("streams", [])
        self.assertTrue(any(s.get("codec_type") == "video" for s in streams))
