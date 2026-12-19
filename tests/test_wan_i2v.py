"""Unit & local FFmpeg smoke tests for Apache-2.0 Wan 2.2 I2V anime worker integration."""

from __future__ import annotations

import json
import subprocess
import sys
import tempfile
import unittest
import wave
from pathlib import Path
from unittest import mock

import numpy as np
from PIL import Image

ROOT_DIR = Path(__file__).resolve().parents[1]
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))
if str(ROOT_DIR / "src") not in sys.path:
    sys.path.insert(0, str(ROOT_DIR / "src"))

from colab import worker_runtime  # noqa: E402
from src.stickman_engine.blender_folder_runner import detect_blender_spec  # noqa: E402
from src.stickman_engine import remotion_folder_studio as rfs  # noqa: E402


def _make_dummy_wav(path: Path, seconds: float = 2.0, sr: int = 48000) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    t = np.linspace(0, seconds, int(sr * seconds), endpoint=False)
    sig = (np.sin(2 * np.pi * 220 * t) * 0.25 * 32767).astype(np.int16)
    stereo = np.stack([sig, sig], axis=1)
    with wave.open(str(path), "wb") as wf:
        wf.setnchannels(2)
        wf.setsampwidth(2)
        wf.setframerate(sr)
        wf.writeframes(stereo.tobytes())


class TestWanI2vPipeline(unittest.TestCase):
    def test_detect_wan_manifest_and_colab_only_guard(self):
        with tempfile.TemporaryDirectory() as td:
            proj = Path(td)
            (proj / "wan_manifest.json").write_text(
                json.dumps(
                    {
                        "mode": "wan_i2v",
                        "fps": 24,
                        "output_width": 1080,
                        "output_height": 1920,
                        "shots": [{"image": "public/keyframes/shot_01.png", "prompt": "anime standoff"}],
                    }
                ),
                encoding="utf-8",
            )
            spec = detect_blender_spec(proj)
            self.assertIsNotNone(spec)
            self.assertTrue(spec["is_wan_i2v"])
            self.assertEqual(spec["render_engine"], "wan_i2v")
            self.assertEqual(spec["mode"], "standalone")
            self.assertEqual(spec["width"], 1080)
            self.assertEqual(spec["height"], 1920)
            self.assertEqual(spec["fps"], 24)

            with mock.patch.object(rfs, "_resolve_project_dir", return_value=proj.resolve()):
                with self.assertRaisesRegex(ValueError, "colab_gpu"):
                    rfs._render_single_project(
                        project_dir=str(proj),
                        voice_map={},
                        language="en",
                        channel_id="whatifcodexs",
                        channel_info={"channel_id": "whatifcodexs"},
                        upload_metadata={"title": "Test Wan Anime"},
                        render_target="local",
                    )

    def test_frame_clamp_and_multiple_rounding(self):
        self.assertEqual(worker_runtime._clamp_wan_frames(61), 61)
        self.assertEqual(worker_runtime._clamp_wan_frames(60), 61)
        self.assertEqual(worker_runtime._clamp_wan_frames(62), 65)
        self.assertEqual(worker_runtime._round_multiple(832, 32, 256), 832)
        self.assertEqual(worker_runtime._round_multiple(485, 32, 256), 480)

    def test_execute_wan_i2v_job_assembles_valid_9_16_mp4_with_audio(self):
        with tempfile.TemporaryDirectory() as td:
            work = Path(td)
            kf_dir = work / "public" / "keyframes"
            kf_dir.mkdir(parents=True)
            for idx, col in enumerate(((80, 30, 140), (200, 90, 20)), start=1):
                Image.new("RGB", (832, 480), col).save(kf_dir / f"shot_{idx:02d}.png")

            audio_path = work / "public" / "audio" / "battle_mix.wav"
            _make_dummy_wav(audio_path, seconds=2.5)

            (work / "wan_manifest.json").write_text(
                json.dumps(
                    {
                        "model_id": "Wan-AI/Wan2.2-TI2V-5B-Diffusers",
                        "width": 832,
                        "height": 480,
                        "output_width": 1080,
                        "output_height": 1920,
                        "fps": 24,
                        "num_frames": 25,
                        "header_lines": ["KAGE", "VS", "KAEN"],
                        "impact_flash": True,
                        "audio_file": "public/audio/battle_mix.wav",
                        "shots": [
                            {"image": "public/keyframes/shot_01.png", "prompt": "shadow standoff"},
                            {"image": "public/keyframes/shot_02.png", "prompt": "fire explosion"},
                        ],
                    }
                ),
                encoding="utf-8",
            )

            def _mock_runner(shot, img_path, w, h, nframes, steps, guidance, clip_out):
                frames = np.zeros((16, h, w, 3), dtype=np.uint8)
                base_col = (120, 40, 210) if "shadow" in shot["prompt"] else (240, 120, 30)
                frames[:] = base_col
                return worker_runtime._write_rgb_frames_to_mp4(frames, clip_out, fps=24)

            progress_events = []
            out_mp4 = worker_runtime.execute_wan_i2v_job(
                work,
                {"job_id": "test_wan_1"},
                lambda pct, msg: progress_events.append((pct, msg)),
                pipeline_runner_fn=_mock_runner,
            )

            self.assertTrue(out_mp4.is_file())
            self.assertGreater(out_mp4.stat().st_size, 10_000)
            self.assertTrue(any("9:16" in m for _, m in progress_events))

            probe = subprocess.run(
                [
                    "ffprobe", "-v", "error",
                    "-show_entries", "stream=codec_type,codec_name,width,height,r_frame_rate",
                    "-of", "json", str(out_mp4),
                ],
                capture_output=True, text=True, check=True,
            )
            streams = json.loads(probe.stdout)["streams"]
            vstream = next(s for s in streams if s["codec_type"] == "video")
            astream = next(s for s in streams if s["codec_type"] == "audio")
            self.assertEqual(vstream["codec_name"], "h264")
            self.assertEqual(vstream["width"], 1080)
            self.assertEqual(vstream["height"], 1920)
            self.assertEqual(vstream["r_frame_rate"], "24/1")
            self.assertEqual(astream["codec_name"], "aac")

    def test_render_single_project_wan_writes_manifest_and_preserves_final_mp4_on_sidecar_error(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            proj = root / "proj"
            proj.mkdir()
            (proj / "wan_manifest.json").write_text(
                json.dumps(
                    {
                        "mode": "wan_i2v",
                        "fps": 24,
                        "output_width": 1080,
                        "output_height": 1920,
                        "shots": [{"image": "public/keyframes/shot_01.png", "prompt": "anime"}],
                    }
                ),
                encoding="utf-8",
            )
            fake_out_root = root / "output"

            def _fake_colab_render(*, output_mp4, **kwargs):
                output_mp4.parent.mkdir(parents=True, exist_ok=True)
                output_mp4.write_bytes(b"MP4DATA" * 3000)

            with (
                mock.patch.object(rfs, "PROJECT_ROOT", root),
                mock.patch.object(rfs, "_resolve_project_dir", return_value=proj.resolve()),
                mock.patch.object(rfs, "_render_blender_on_colab_gpu", side_effect=_fake_colab_render),
            ):
                res = rfs._render_single_project(
                    project_dir=str(proj),
                    voice_map={},
                    language="en",
                    channel_id="whatifcodexs",
                    channel_info={"channel_id": "whatifcodexs", "name": "WhatIf Codex"},
                    upload_metadata={"title": "Kage vs Kaen", "description": "desc", "tags": ["anime"]},
                    render_target="colab_gpu",
                    delete_source=False,
                )
                out_dir = Path(res["output_dir"])
                self.assertTrue((out_dir / "final.mp4").is_file())
                manifest = json.loads((out_dir / "render_manifest.json").read_text(encoding="utf-8"))
                self.assertEqual(manifest["render_engine"], "wan_i2v")
                self.assertTrue((out_dir / "metadata.json").is_file())
                self.assertTrue((out_dir / "youtube_metadata.txt").is_file())

                # Post-render sidecar failure must NEVER delete an already downloaded valid final.mp4
                with (
                    mock.patch.object(rfs, "_write_upload_sidecars", side_effect=RuntimeError("boom sidecar")),
                    self.assertRaisesRegex(RuntimeError, "boom sidecar"),
                ):
                    rfs._render_single_project(
                        project_dir=str(proj),
                        voice_map={},
                        language="en",
                        channel_id="whatifcodexs",
                        channel_info={"channel_id": "whatifcodexs", "name": "WhatIf Codex"},
                        upload_metadata={"title": "Kage vs Kaen 2", "description": "desc", "tags": ["anime"]},
                        render_target="colab_gpu",
                        delete_source=False,
                    )
                preserved = list((fake_out_root / "whatifcodexs" / "yuklenecek").glob("*/final.mp4"))
                self.assertEqual(len(preserved), 2)


if __name__ == "__main__":
    unittest.main()
