"""Unit & Integration tests for Oracle GPU Broker, Colab Pro Worker runtime, and Mac integration."""

from __future__ import annotations

import io
import json
import sys
import tempfile
import unittest
import zipfile
from collections import namedtuple
from pathlib import Path
from unittest import mock

from fastapi.testclient import TestClient

ROOT_DIR = Path(__file__).resolve().parents[1]
SRC_DIR = ROOT_DIR / "src"
COLAB_DIR = ROOT_DIR / "colab"
for p in (str(SRC_DIR), str(COLAB_DIR), str(ROOT_DIR)):
    if p not in sys.path:
        sys.path.insert(0, p)

from gpu_broker.app import create_app  # noqa: E402
from gpu_broker.store import BrokerStore, InsufficientStorageError  # noqa: E402
import worker_runtime  # noqa: E402
from stickman_engine import remotion_folder_studio as rfs  # noqa: E402
import server  # noqa: E402

_DiskUsage = namedtuple("_DiskUsage", ["total", "used", "free"])


def _make_sample_zip(extra_files: dict[str, str] | None = None) -> bytes:
    buf = io.BytesIO()
    files = {
        "blender_manifest.json": json.dumps({"mode": "standalone", "fps": 30, "scripts": ["blender/build.py"]}),
        "blender/build.py": "import bpy\nprint('ok')\n",
        "src/timeline.json": json.dumps({"fps": 30, "scenes": [{"id": "s1", "speaker": "narrator", "text": "Merhaba"}]}),
    }
    if extra_files:
        files.update(extra_files)
    with zipfile.ZipFile(buf, "w") as zf:
        for k, v in files.items():
            zf.writestr(k, v)
    return buf.getvalue()


class _RespProxy:
    def __init__(self, resp):
        self._r = resp
        self.status_code = resp.status_code
        self.content = resp.content
        self.text = resp.text
        self.ok = resp.status_code < 400

    def json(self):
        return self._r.json()

    def raise_for_status(self):
        if self.status_code >= 400:
            raise RuntimeError(self.text)

    def iter_content(self, chunk_size=65536):
        return [self.content]

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False


class _TestClientRequestsAdapter:
    """Wraps FastAPI TestClient to behave like requests.Session for worker_runtime tests."""

    def __init__(self, tc: TestClient) -> None:
        self._tc = tc

    @staticmethod
    def _path(url: str) -> str:
        return "/" + url.split("://", 1)[1].split("/", 1)[1] if "://" in url else url

    def post(self, url: str, headers=None, json=None, data=None, files=None, timeout=None):
        return _RespProxy(self._tc.post(self._path(url), headers=headers, json=json, data=data, files=files))

    def get(self, url: str, headers=None, params=None, timeout=None, stream=False):
        return _RespProxy(self._tc.get(self._path(url), headers=headers, params=params))

    def put(self, url: str, headers=None, data=None, files=None, timeout=None):
        return _RespProxy(self._tc.put(self._path(url), headers=headers, data=data, files=files))


class TestGpuBrokerAndColabWorker(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.root = Path(self._tmp.name)
        self.fake_now = [1000.0]
        self.fake_free_bytes = [20 * 1024 * 1024 * 1024]  # 20 GB
        self.store = BrokerStore(
            root_dir=self.root / "broker",
            min_free_disk_mb=1500,
            lease_timeout_sec=180,
            grace_seconds=0,
            disk_usage_fn=lambda _p: _DiskUsage(45 * 1024**3, 25 * 1024**3, self.fake_free_bytes[0]),
            clock_fn=lambda: self.fake_now[0],
        )
        self.token = "test-secret-token-123"
        self.app = create_app(store=self.store, token=self.token)
        self.tc = TestClient(self.app)
        self.auth = {"Authorization": f"Bearer {self.token}"}

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def test_auth_required_and_health(self):
        self.assertEqual(self.tc.get("/healthz").status_code, 200)
        self.assertEqual(self.tc.get("/api/gpu-broker/health").status_code, 401)
        self.assertEqual(self.tc.get("/api/gpu-broker/health", headers={"Authorization": "Bearer wrong"}).status_code, 401)
        res = self.tc.get("/api/gpu-broker/health", headers=self.auth)
        self.assertEqual(res.status_code, 200)
        body = res.json()
        self.assertTrue(body["ok"])
        self.assertFalse(body["worker_online"])

    def test_disk_guard_rejects_with_507(self):
        self.fake_free_bytes[0] = 500 * 1024 * 1024  # 500 MB < 1500 MB
        meta = json.dumps({"channel_id": "ch1", "title": "Disk Full Test"})
        res = self.tc.post(
            "/api/gpu-broker/jobs",
            headers=self.auth,
            data={"meta": meta},
            files={"file": ("proj.zip", _make_sample_zip(), "application/zip")},
        )
        self.assertEqual(res.status_code, 507)

    def test_full_lifecycle_claim_upload_result_and_cleanup(self):
        meta = json.dumps({"channel_id": "ch_3d", "title": "Test 3D", "job_type": "blender_3d"})
        up = self.tc.post(
            "/api/gpu-broker/jobs",
            headers=self.auth,
            data={"meta": meta},
            files={"file": ("proj.zip", _make_sample_zip(), "application/zip")},
        )
        self.assertEqual(up.status_code, 200)
        job_id = up.json()["job_id"]
        job_dir = self.store.jobs_dir / job_id
        self.assertTrue((job_dir / "bundle.zip").is_file())

        # Worker 1 claims atomically; Worker 2 gets 204
        c1 = self.tc.post("/api/gpu-broker/worker/claim", headers=self.auth, json={"worker_id": "w1", "capabilities": ["blender_3d"]})
        self.assertEqual(c1.status_code, 200)
        self.assertEqual(c1.json()["job"]["job_id"], job_id)
        c2 = self.tc.post("/api/gpu-broker/worker/claim", headers=self.auth, json={"worker_id": "w2", "capabilities": ["blender_3d"]})
        self.assertEqual(c2.status_code, 204)

        # Progress update
        pr = self.tc.post(
            f"/api/gpu-broker/worker/jobs/{job_id}/progress",
            headers=self.auth,
            json={"worker_id": "w1", "progress": 65, "message": "Rendering Cycles GPU"},
        )
        self.assertEqual(pr.status_code, 200)

        # Upload result -> bundle.zip is deleted immediately, final.mp4 saved
        ur = self.tc.post(
            f"/api/gpu-broker/worker/jobs/{job_id}/upload-result",
            headers=self.auth,
            data={"worker_id": "w1", "report": json.dumps({"gpu": "NVIDIA L4"})},
            files={"file": ("final.mp4", b"FAKE_MP4_" * 500, "video/mp4")},
        )
        self.assertEqual(ur.status_code, 200)
        self.assertFalse((job_dir / "bundle.zip").exists())
        self.assertTrue((job_dir / "final.mp4").is_file())

        # Download result & ack-synced -> entire job dir purged from Oracle
        dl = self.tc.get(f"/api/gpu-broker/jobs/{job_id}/result", headers=self.auth)
        self.assertEqual(dl.status_code, 200)
        self.assertIn(b"FAKE_MP4_", dl.content)

        ack = self.tc.post(f"/api/gpu-broker/jobs/{job_id}/ack-synced", headers=self.auth)
        self.assertEqual(ack.status_code, 200)
        self.assertEqual(ack.json()["status"], "synced")
        self.assertFalse(job_dir.exists())

    def test_stale_lease_recovery_requeues_then_fails(self):
        created = self.store.create_job({"channel_id": "c1", "title": "Lease"}, _make_sample_zip())
        job_id = created["job_id"]

        # Claim 1 (attempts -> 1)
        j1 = self.store.claim_next_job("w_dead", ["blender_3d"])
        self.assertIsNotNone(j1)
        self.assertEqual(j1["attempts"], 1)

        # Advance clock past 180s lease timeout -> recovers back to queued
        self.fake_now[0] += 200.0
        j2 = self.store.claim_next_job("w_live", ["blender_3d"])
        self.assertIsNotNone(j2)
        self.assertEqual(j2["job_id"], job_id)
        self.assertEqual(j2["attempts"], 2)

        # Advance clock again -> attempts == max_attempts (2) -> marked failed
        self.fake_now[0] += 200.0
        self.assertIsNone(self.store.claim_next_job("w_live2", ["blender_3d"]))
        final_job = self.store.get_job(job_id)
        self.assertEqual(final_job["status"], "failed")

    def test_from_command_endpoint_and_path_traversal_block(self):
        bad = self.tc.post(
            "/api/gpu-broker/jobs/from-command",
            headers=self.auth,
            json={
                "files": {"../evil.py": "print(1)"},
                "meta": {"channel_id": "ch1", "title": "Evil"},
            },
        )
        self.assertEqual(bad.status_code, 400)

        ok = self.tc.post(
            "/api/gpu-broker/jobs/from-command",
            headers=self.auth,
            json={
                "files": {
                    "blender_manifest.json": json.dumps({"mode": "standalone", "scripts": ["blender/main.py"]}),
                    "blender/main.py": "import bpy\n",
                },
                "meta": {"channel_id": "ch1", "title": "Gemini Direct", "tts_mode": "colab_voxcpm2", "source": "gemini_extension"},
            },
        )
        self.assertEqual(ok.status_code, 200)
        self.assertEqual(ok.json()["source"], "gemini_extension")

    def test_voice_ref_upload_and_download(self):
        up = self.tc.put(
            "/api/gpu-broker/voices/vc_hybrid_tr_m1",
            headers=self.auth,
            data={"name": "Melez Erkek 1"},
            files={"file": ("voxcpm_ref.wav", b"RIFF0000WAVEfmt ", "audio/wav")},
        )
        self.assertEqual(up.status_code, 200)
        dl = self.tc.get("/api/gpu-broker/worker/voices/vc_hybrid_tr_m1", headers=self.auth)
        self.assertEqual(dl.status_code, 200)
        self.assertTrue(dl.content.startswith(b"RIFF"))

    def test_colab_compat_bootstrap_injects_cycles_optix_and_blender5_shims(self):
        code = worker_runtime.build_colab_blender_compat_bootstrap("OPTIX", max_samples=28, engine_override="BLENDER_EEVEE")
        self.assertIn("render_init", code)
        self.assertIn("render_post", code)
        self.assertIn("STUDIO_FRAME_DONE:", code)
        self.assertIn("[COLAB_GPU_ACTIVE]", code)
        self.assertIn('denoiser = "OPENIMAGEDENOISE"', code)
        self.assertIn("denoising_use_gpu = True", code)
        self.assertIn("use_persistent_data = True", code)
        self.assertIn("_MAX_CYCLES_SAMPLES = 28", code)
        self.assertIn('scene.cycles.device = "GPU"', code)
        self.assertIn("compositing_node_group", code)
        self.assertIn("BLENDER_EEVEE", code)
        self.assertEqual(worker_runtime._parse_blender_frame_info("STUDIO_FRAME_DONE:42/1260"), (42, 1260))
        self.assertEqual(worker_runtime._parse_blender_frame_info("00:01.20 render | Saved: '/tmp/frame_0007.png'"), (7, None))
        self.assertEqual(worker_runtime._parse_blender_frame_line("Fra:145 Mem:512.00M (Peak 600M)"), 145)
        self.assertIsNone(worker_runtime._parse_blender_frame_line("Saved metadata"))

    def test_colab_worker_loop_executes_job_and_shuts_down_when_queue_empty(self):
        # Enqueue 1 job first
        up = self.tc.post(
            "/api/gpu-broker/jobs",
            headers=self.auth,
            data={"meta": json.dumps({"channel_id": "ch_colab", "title": "Auto Shutdown Test"})},
            files={"file": ("proj.zip", _make_sample_zip(), "application/zip")},
        )
        job_id = up.json()["job_id"]

        shutdown_calls = []

        def fake_executor(extracted_root: Path, job: dict, progress_cb):
            progress_cb(50, "Mock GPU Render")
            out_mp4 = extracted_root / "final.mp4"
            out_mp4.write_bytes(b"MP4_MOCK_OUTPUT_" * 300)
            return out_mp4

        adapter = _TestClientRequestsAdapter(self.tc)
        summary = worker_runtime.run_worker_loop(
            broker_url="http://mock-broker",
            token=self.token,
            grace_seconds=0,
            poll_interval_sec=0.05,
            auto_shutdown=True,
            max_cycles=5,
            shutdown_fn=lambda: shutdown_calls.append(True),
            job_executor_fn=fake_executor,
            session=adapter,
        )
        self.assertEqual(summary["processed_jobs"], 1)
        self.assertTrue(summary["shutdown_triggered"])
        self.assertEqual(len(shutdown_calls), 1)
        self.assertEqual(self.store.get_job(job_id)["status"], "completed")

    def test_mac_render_studio_and_server_validation_for_colab_gpu(self):
        # Server validation: colab_gpu disallowed for pure Remotion project, allowed for Blender project
        server_client = TestClient(server.app)
        proj = self.root / "pure_remotion"
        (proj / "src").mkdir(parents=True)
        (proj / "public").mkdir(parents=True)
        (proj / "package.json").write_text('{"name":"demo"}', encoding="utf-8")
        (proj / "src" / "Root.tsx").write_text('<Composition id="Demo" />', encoding="utf-8")
        (proj / "src" / "index.ts").write_text("export {};\n", encoding="utf-8")
        (proj / "src" / "timeline.json").write_text('{"fps":30,"scenes":[{"text":"Selam","speaker":"n"}]}', encoding="utf-8")

        bad_resp = server_client.post(
            "/api/stickman-folder/render",
            json={
                "project_dir": str(proj),
                "channel_id": "test_ch",
                "voice_map": {"n": "vc_1796243800"},
                "title": "Demo",
                "render_target": "colab_gpu",
            },
        )
        self.assertEqual(bad_resp.status_code, 400)

        # Now test _render_blender_on_colab_gpu directly against our TestClient-backed GpuBrokerClient
        from gpu_broker_client import GpuBrokerClient

        adapter = _TestClientRequestsAdapter(self.tc)
        client = GpuBrokerClient(base_url="http://mock-broker", token=self.token, session=adapter)

        # Simulate background worker completing the job on first poll
        orig_get = client.get_job
        def poll_and_complete(jid: str):
            j = orig_get(jid)
            if j["status"] == "queued":
                self.store.claim_next_job("w_e2e", ["blender_3d"])
                self.store.complete_job(jid, "w_e2e", b"COLAB_MP4_DATA_" * 300, {"gpu": "L4"})
                return orig_get(jid)
            return j

        client.get_job = poll_and_complete
        bproj = self.root / "blender_proj"
        (bproj / "blender").mkdir(parents=True)
        (bproj / "blender_manifest.json").write_text('{"mode":"standalone","scripts":["blender/build.py"]}', encoding="utf-8")
        (bproj / "blender" / "build.py").write_text("import bpy\n", encoding="utf-8")
        out_mp4 = self.root / "final_mac.mp4"

        rfs._render_blender_on_colab_gpu(
            working_dir=bproj,
            blender_spec={"mode": "standalone"},
            output_mp4=out_mp4,
            timeline={"fps": 30, "scenes": []},
            channel_id="ch_demo",
            title="E2E Colab Blender",
            broker_client=client,
        )
        self.assertTrue(out_mp4.is_file())
        self.assertGreater(out_mp4.stat().st_size, 2000)
        # Confirmed ack-synced purged Oracle job files
        jobs = self.store.list_jobs()
        self.assertEqual(jobs[0]["status"], "synced")
        self.assertFalse((self.store.jobs_dir / jobs[0]["job_id"]).exists())


if __name__ == "__main__":
    unittest.main()
