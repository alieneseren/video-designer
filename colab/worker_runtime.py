"""Google Colab Pro L4/A100 Pull Worker for Blender 5.0 GPU + optional VoxCPM2 CUDA."""

from __future__ import annotations

import gc
import json
import os
import re
import shutil
import socket
import subprocess
import sys
import tempfile
import threading
import time
import uuid
import zipfile
from pathlib import Path, PurePosixPath
from typing import Any, Callable, Dict, List, Optional

BLENDER_SCRIPT_PRIORITY = (
    "build_and_render.py",
    "build_scene.py",
    "setup_scene.py",
    "setup.py",
    "scene.py",
    "animate.py",
    "animation.py",
    "render_blender.py",
    "blender_render.py",
    "render.py",
    "main.py",
)

FRAME_FALLBACK_DIRS = ("out/frames", "frames", "kareler", "render")


def detect_gpu_info() -> Dict[str, Any]:
    """Probe NVIDIA GPU model and VRAM via nvidia-smi."""
    try:
        res = subprocess.run(
            ["nvidia-smi", "--query-gpu=name,memory.total", "--format=csv,noheader,nounits"],
            capture_output=True,
            text=True,
            timeout=5,
            check=False,
        )
        if res.returncode == 0 and res.stdout.strip():
            first_line = res.stdout.strip().splitlines()[0]
            parts = [p.strip() for p in first_line.split(",")]
            name = parts[0] if parts else "NVIDIA GPU"
            mem_mb = float(parts[1]) if len(parts) > 1 else 0.0
            vram_gb = round(mem_mb / 1024.0, 1)
            upper = name.upper()
            backend = "OPTIX" if any(k in upper for k in ("L4", "A100", "T4", "RTX", "V100", "A10")) else "CUDA"
            return {"gpu_name": name, "vram_gb": vram_gb, "cycles_backend": backend}
    except Exception:
        pass
    return {"gpu_name": "CPU (No GPU detected)", "vram_gb": 0.0, "cycles_backend": "NONE"}


def build_colab_blender_compat_bootstrap(
    cycles_backend: str = "OPTIX",
    max_samples: int = 28,
    engine_override: str = "auto",
) -> str:
    """Return a Blender 5.0 compatibility + persistent render_init/render_post hook script."""
    backend_literal = json.dumps(cycles_backend or "OPTIX")
    max_samples_int = max(8, int(max_samples or 28))
    engine_override_literal = json.dumps((engine_override or "auto").strip())
    return f"""import json
import os
import sys
from pathlib import Path

_REQUESTED_BACKEND = {backend_literal}
_MAX_CYCLES_SAMPLES = {max_samples_int}
_ENGINE_OVERRIDE = {engine_override_literal}


def _enable_cycles_gpu(scene):
    if _REQUESTED_BACKEND in ("NONE", "CPU", ""):
        return
    optix_ok = False
    try:
        import bpy
        prefs = bpy.context.preferences.addons.get("cycles")
        if prefs and getattr(prefs, "preferences", None):
            cprefs = prefs.preferences
            for backend in (_REQUESTED_BACKEND, "OPTIX", "CUDA"):
                if not backend or backend == "NONE":
                    continue
                try:
                    cprefs.compute_device_type = backend
                    cprefs.get_devices()
                    devs = list(getattr(cprefs, "devices", []))
                    activated = False
                    for dev in devs:
                        if getattr(dev, "type", "CPU") != "CPU":
                            dev.use = True
                            activated = True
                    if activated:
                        if backend == "OPTIX":
                            optix_ok = True
                        break
                except Exception:
                    continue
        if scene is not None:
            try:
                scene.render.use_persistent_data = True
            except Exception:
                pass
            if getattr(scene, "cycles", None):
                scene.cycles.device = "GPU"
                try:
                    scene.cycles.use_denoising = True
                except Exception:
                    pass
                if optix_ok:
                    try:
                        scene.cycles.denoiser = "OPTIX"
                    except Exception:
                        pass
                else:
                    try:
                        scene.cycles.denoiser = "OPENIMAGEDENOISE"
                    except Exception:
                        pass
                try:
                    if hasattr(scene.cycles, "denoising_use_gpu"):
                        scene.cycles.denoising_use_gpu = True
                except Exception:
                    pass
                if _MAX_CYCLES_SAMPLES > 0:
                    try:
                        cur_samples = int(getattr(scene.cycles, "samples", _MAX_CYCLES_SAMPLES) or _MAX_CYCLES_SAMPLES)
                        if cur_samples > _MAX_CYCLES_SAMPLES:
                            scene.cycles.samples = _MAX_CYCLES_SAMPLES
                    except Exception:
                        pass
                try:
                    scene.cycles.use_adaptive_sampling = True
                    cur_th = float(getattr(scene.cycles, "adaptive_threshold", 0.02) or 0.02)
                    if cur_th < 0.05:
                        scene.cycles.adaptive_threshold = 0.05
                except Exception:
                    pass
                try:
                    cur_tb = int(getattr(scene.cycles, "transparent_max_bounces", 8) or 8)
                    if cur_tb > 6:
                        scene.cycles.transparent_max_bounces = 6
                except Exception:
                    pass
    except Exception:
        pass


def _install_blender5_compat_shims():
    try:
        import bpy
        from bpy.app.handlers import persistent
    except Exception:
        return

    SceneType = getattr(bpy.types, "Scene", None)
    ImgSettingsType = getattr(bpy.types, "ImageFormatSettings", None)

    if SceneType is not None and not hasattr(SceneType, "node_tree"):
        def _get_node_tree(self):
            cng = getattr(self, "compositing_node_group", None)
            if cng is None and hasattr(bpy.data, "node_groups"):
                name = f"Compositing_{{self.name}}"
                cng = bpy.data.node_groups.get(name) or bpy.data.node_groups.new(name, "CompositorNodeTree")
                try:
                    self.compositing_node_group = cng
                except Exception:
                    pass
            return cng
        try:
            SceneType.node_tree = property(_get_node_tree)
        except Exception:
            pass

    if ImgSettingsType is not None:
        orig_prop = ImgSettingsType.bl_rna.properties.get("file_format")
        enum_ids = {{item.identifier for item in orig_prop.enum_items}} if orig_prop else set()
        if "FFMPEG" not in enum_ids:
            os.environ["STUDIO_BLENDER_SHIM_FFMPEG"] = "1"

    @persistent
    def _on_render_init(scene, depsgraph=None):
        if scene is None:
            return
        eng = str(getattr(scene.render, "engine", ""))
        if eng == "BLENDER_EEVEE_NEXT":
            try:
                scene.render.engine = "BLENDER_EEVEE"
            except Exception:
                pass
        if _ENGINE_OVERRIDE == "BLENDER_EEVEE":
            try:
                scene.render.engine = "BLENDER_EEVEE"
                if hasattr(scene, "eevee") and hasattr(scene.eevee, "taa_render_samples"):
                    scene.eevee.taa_render_samples = 16
            except Exception:
                pass
        final_eng = str(getattr(scene.render, "engine", ""))
        if "CYCLES" in final_eng:
            _enable_cycles_gpu(scene)
        dev = getattr(getattr(scene, "cycles", None), "device", "N/A") if "CYCLES" in final_eng else "GPU"
        den = getattr(getattr(scene, "cycles", None), "denoiser", "N/A") if "CYCLES" in final_eng else "N/A"
        smp = getattr(getattr(scene, "cycles", None), "samples", "N/A") if "CYCLES" in final_eng else getattr(getattr(scene, "eevee", None), "taa_render_samples", "N/A")
        pers = bool(getattr(scene.render, "use_persistent_data", False))
        print(
            f"[COLAB_GPU_ACTIVE] engine={{final_eng}} device={{dev}} denoiser={{den}} samples={{smp}} persistent={{pers}} frames={{scene.frame_start}}..{{scene.frame_end}}",
            flush=True,
        )

    @persistent
    def _on_render_post(scene, depsgraph=None):
        if scene is None:
            return
        print(f"STUDIO_FRAME_DONE:{{scene.frame_current}}/{{scene.frame_end}}", flush=True)

    if _on_render_init not in bpy.app.handlers.render_init:
        bpy.app.handlers.render_init.append(_on_render_init)
    if _on_render_post not in bpy.app.handlers.render_post:
        bpy.app.handlers.render_post.append(_on_render_post)


def main():
    if "--" not in sys.argv:
        raise SystemExit("Script path missing after --")
    idx = sys.argv.index("--")
    args = sys.argv[idx + 1 :]
    if not args:
        raise SystemExit("Target Blender script missing")
    target = Path(args[0]).resolve()
    sys.argv = [str(target)] + args[1:]
    if str(target.parent) not in sys.path:
        sys.path.insert(0, str(target.parent))
    _install_blender5_compat_shims()
    ns = {{"__file__": str(target), "__name__": "__main__"}}
    source = target.read_text(encoding="utf-8")
    try:
        exec(compile(source, str(target), "exec"), ns)
    except TypeError as exc:
        if "FFMPEG" in str(exc):
            patched = source.replace("'FFMPEG'", "'PNG'").replace('"FFMPEG"', '"PNG"')
            ns2 = {{"__file__": str(target), "__name__": "__main__"}}
            exec(compile(patched, str(target), "exec"), ns2)
        else:
            raise


if __name__ == "__main__":
    main()
"""


def _natural_key(name: str) -> List[Any]:
    return [int(p) if p.isdigit() else p.casefold() for p in re.split(r"(\d+)", name)]


def _safe_extract_zip(zip_path: Path, dest_dir: Path) -> Path:
    dest_resolved = dest_dir.resolve()
    with zipfile.ZipFile(zip_path, "r") as zf:
        for info in zf.infolist():
            mode = (info.external_attr >> 16) & 0o170000
            if mode == 0o120000:
                raise ValueError(f"ZIP içinde sembolik bağlantı yasak: {info.filename}")
            rel = PurePosixPath(info.filename.replace("\\", "/"))
            if rel.is_absolute() or ".." in rel.parts:
                raise ValueError(f"Güvensiz ZIP yolu reddedildi: {info.filename}")
        zf.extractall(dest_resolved)

    if (dest_resolved / "blender_manifest.json").is_file() or (dest_resolved / "blender").is_dir() or list(dest_resolved.glob("*.blend")):
        return dest_resolved
    subdirs = [d for d in dest_resolved.iterdir() if d.is_dir() and not d.name.startswith(("__", "."))]
    if len(subdirs) == 1:
        return subdirs[0]
    return dest_resolved


def _discover_blender_inputs(work: Path) -> Dict[str, Any]:
    manifest_path = work / "blender_manifest.json"
    manifest = {}
    if manifest_path.is_file():
        try:
            parsed = json.loads(manifest_path.read_text(encoding="utf-8"))
            if isinstance(parsed, dict):
                manifest = parsed
        except Exception:
            manifest = {}

    scripts: List[str] = []
    if isinstance(manifest.get("scripts"), list) and manifest["scripts"]:
        scripts = [str(s) for s in manifest["scripts"]]
    elif isinstance(manifest.get("script"), str) and manifest["script"].strip():
        scripts = [manifest["script"].strip()]
    else:
        blender_dir = work / "blender"
        py_files = sorted(blender_dir.glob("*.py"), key=lambda p: (
            BLENDER_SCRIPT_PRIORITY.index(p.name.lower()) if p.name.lower() in BLENDER_SCRIPT_PRIORITY else 50,
            _natural_key(p.name),
        )) if blender_dir.is_dir() else []
        scripts = [p.relative_to(work).as_posix() for p in py_files if not p.name.startswith("_")]

    blend_file = manifest.get("blend_file")
    if not blend_file:
        cands = list((work / "blender").glob("*.blend")) if (work / "blender").is_dir() else []
        cands += list(work.glob("*.blend"))
        if cands:
            blend_file = sorted(cands, key=lambda p: _natural_key(p.name))[0].relative_to(work).as_posix()

    tl_path = work / "src" / "timeline.json"
    if not tl_path.is_file():
        tl_path = work / "timeline.json"
    timeline = {}
    if tl_path.is_file():
        try:
            timeline = json.loads(tl_path.read_text(encoding="utf-8")) or {}
        except Exception:
            timeline = {}

    fps = int(manifest.get("fps") or timeline.get("fps") or 30)
    width = int(manifest.get("width") or timeline.get("width") or 1080)
    height = int(manifest.get("height") or timeline.get("height") or 1920)
    return {
        "scripts": scripts,
        "blend_file": blend_file,
        "timeline_path": tl_path if tl_path.is_file() else None,
        "timeline": timeline,
        "fps": fps,
        "width": width,
        "height": height,
    }


def run_voxcpm2_cuda_stage(
    work_dir: Path,
    job: Dict[str, Any],
    session: Any,
    broker_url: str,
    headers: Dict[str, str],
    report_progress: Callable[[int, str], None],
) -> None:
    """Optionally synthesize VoxCPM2 voice lines on Colab CUDA and free VRAM afterward."""
    meta = job.get("meta") or {}
    if meta.get("tts_mode") != "colab_voxcpm2":
        return

    tl_path = work_dir / "src" / "timeline.json"
    if not tl_path.is_file():
        tl_path = work_dir / "timeline.json"
    if not tl_path.is_file():
        return

    timeline = json.loads(tl_path.read_text(encoding="utf-8"))
    scenes = timeline.get("scenes") or []
    voice_map = meta.get("voice_map") or {}
    if not scenes or not voice_map:
        return

    report_progress(15, "Colab GPU üzerinde VoxCPM2 duygulu seslendirme hazırlanıyor...")
    refs_dir = work_dir / "_voice_refs"
    refs_dir.mkdir(parents=True, exist_ok=True)

    for clone_id in set(voice_map.values()):
        resp = session.get(
            f"{broker_url}/api/gpu-broker/worker/voices/{clone_id}",
            headers=headers,
            timeout=60,
        )
        if resp.status_code == 200:
            (refs_dir / f"{clone_id}.wav").write_bytes(resp.content)

    try:
        import soundfile as sf
        import torch
        from voxcpm import VoxCPM
    except ImportError as exc:
        raise RuntimeError(f"Colab VoxCPM2 CUDA kütüphanesi eksik: {exc}") from exc

    model = VoxCPM.from_pretrained("openbmb/VoxCPM2")
    audio_dir = work_dir / "public" / "audio"
    audio_dir.mkdir(parents=True, exist_ok=True)
    try:
        for idx, sc in enumerate(scenes, start=1):
            text = str(sc.get("text") or "").strip()
            if not text:
                continue
            speaker = str(sc.get("speaker") or "narrator")
            clone_id = voice_map.get(speaker)
            ref_wav = refs_dir / f"{clone_id}.wav" if clone_id else None
            out_wav = audio_dir / f"scene_{idx:03d}.wav"
            emo = str(sc.get("emotion") or sc.get("voiceEmotion") or "").strip()
            instruct = str(sc.get("instruct") or "").strip()
            prompt_text = f"({instruct or emo}) {text}" if (instruct or emo) else text
            wav = model.generate(
                text=prompt_text,
                reference_wav_path=str(ref_wav) if (ref_wav and ref_wav.is_file()) else None,
            )
            sf.write(str(out_wav), wav, getattr(model.tts_model, "sample_rate", 48000))
            sc["audioFile"] = f"audio/{out_wav.name}"
            info = sf.info(str(out_wav))
            sc["durationInSeconds"] = round(float(info.duration) + 0.25, 2)
            sc["durationSec"] = sc["durationInSeconds"]
        tl_path.write_text(json.dumps(timeline, ensure_ascii=False, indent=2), encoding="utf-8")
    finally:
        del model
        gc.collect()
        if "torch" in sys.modules and sys.modules["torch"].cuda.is_available():
            sys.modules["torch"].cuda.empty_cache()


def _parse_blender_frame_info(line: str) -> tuple[Optional[int], Optional[int]]:
    """Extract (current_frame, total_frames_or_none) from Blender 4.x & 5.0 stdout lines."""
    txt = str(line or "")
    m_done = re.search(r"\bSTUDIO_FRAME_DONE:(\d+)/(\d+)\b", txt)
    if m_done:
        return int(m_done.group(1)), int(m_done.group(2))
    m_saved = re.search(r"Saved:\s*['\"].*?(\d+)\.(?:png|jpg|jpeg|exr|webp)['\"]", txt, re.IGNORECASE)
    if m_saved:
        return int(m_saved.group(1)), None
    m_fra = re.match(r"^\s*Fra:(\d+)\b", txt)
    if m_fra:
        return int(m_fra.group(1)), None
    return None, None


def _parse_blender_frame_line(line: str) -> Optional[int]:
    """Extract current frame number from Blender 4.x/5.0 stdout lines."""
    frame_num, _ = _parse_blender_frame_info(line)
    return frame_num


def _run_blender_streaming(
    cmd: List[str],
    cwd: Path,
    env: Dict[str, str],
    total_frames_hint: int,
    report_progress: Callable[[int, str], None],
    label: str = "Blender GPU",
    timeout: int = 3600,
) -> None:
    """Run Blender with live frame progress streaming and ETA reporting."""
    proc = subprocess.Popen(
        cmd,
        cwd=cwd,
        env=env,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
        bufsize=1,
    )
    tail_lines: List[str] = []
    start_t = time.monotonic()
    last_push_t = 0.0
    total_frames = max(1, int(total_frames_hint or 1))
    last_frame = 0
    first_frame_t: Optional[float] = None
    first_frame_num = 1

    try:
        assert proc.stdout is not None
        for raw_line in proc.stdout:
            line = raw_line.rstrip("\r\n")
            if line:
                tail_lines.append(line)
                if len(tail_lines) > 40:
                    tail_lines.pop(0)

            if "[COLAB_GPU_ACTIVE]" in line:
                print(line, flush=True)
                report_progress(31, line.strip()[:180])

            if "frames=" in line:
                m_tot = re.search(r"frames=(\d+)", line)
                if m_tot:
                    total_frames = max(1, int(m_tot.group(1)))
                    print(f"[{label}] Toplam {total_frames} kare render başlıyor...", flush=True)

            frame_num, parsed_total = _parse_blender_frame_info(line)
            if parsed_total is not None and parsed_total > 0:
                total_frames = max(1, parsed_total)
            now = time.monotonic()
            if (now - start_t) > timeout:
                proc.kill()
                raise RuntimeError(f"Blender render {timeout} sn zaman aşımını aştı.")

            if frame_num is not None and frame_num != last_frame:
                last_frame = frame_num
                if first_frame_t is None:
                    first_frame_t = now
                    first_frame_num = frame_num
                frac = min(1.0, max(0.0, frame_num / float(total_frames)))
                pct = 30 + int(frac * 56)
                eta_str = ""
                done_since_first = frame_num - first_frame_num
                if first_frame_t is not None and done_since_first >= 3:
                    rate = done_since_first / max(0.1, now - first_frame_t)
                    rem_sec = max(0.0, (total_frames - frame_num) / max(0.01, rate))
                    eta_str = f" · Kalan ~{rem_sec / 60.0:.1f} dk"
                msg = f"{label}: Kare {frame_num}/{total_frames} (%{int(frac * 100)}){eta_str}"
                if (now - last_push_t) >= 4.0 or frame_num == total_frames:
                    last_push_t = now
                    print(msg, flush=True)
                    report_progress(pct, msg)

        rc = proc.wait(timeout=30)
        if rc != 0:
            raise RuntimeError("\n".join(tail_lines[-25:]) or f"Blender exit code {rc}")
    except BaseException:
        if proc.poll() is None:
            proc.terminate()
            try:
                proc.wait(timeout=5)
            except Exception:
                proc.kill()
        raise


def execute_blender_job(
    work_dir: Path,
    job: Dict[str, Any],
    blender_bin: str,
    cycles_backend: str,
    report_progress: Callable[[int, str], None],
    max_cycles_samples: int = 28,
    engine_override: str = "auto",
) -> Path:
    """Execute Blender 5.0 project on Colab Pro GPU and produce a muxed final.mp4."""
    spec = _discover_blender_inputs(work_dir)
    out_dir = work_dir / "out"
    frames_dir = out_dir / "frames"
    out_dir.mkdir(parents=True, exist_ok=True)
    frames_dir.mkdir(parents=True, exist_ok=True)
    mp4_target = out_dir / "final.mp4"
    tl_str = str(spec["timeline_path"]) if spec["timeline_path"] else ""
    scenes = (spec.get("timeline") or {}).get("scenes") or []
    est_frames = sum(
        max(15, int(round(float(s.get("durationSec") or s.get("durationInSeconds") or 6.0) * spec["fps"])))
        for s in scenes
        if isinstance(s, dict)
    ) or (30 * spec["fps"])

    env = os.environ.copy()
    env.update(
        {
            "STUDIO_WORKDIR": str(work_dir),
            "STUDIO_TIMELINE_JSON": tl_str,
            "STUDIO_OUTPUT_MP4": str(mp4_target),
            "STUDIO_FRAMES_DIR": str(frames_dir),
            "STUDIO_AUDIO_DIR": str((work_dir / "public" / "audio").resolve()),
            "STUDIO_PUBLIC_DIR": str((work_dir / "public").resolve()),
            "STUDIO_FPS": str(spec["fps"]),
            "STUDIO_WIDTH": str(spec["width"]),
            "STUDIO_HEIGHT": str(spec["height"]),
            "BLENDER_BIN": blender_bin,
        }
    )

    wrapper_dir = Path(tempfile.mkdtemp(prefix="colab_blender_wrap_"))
    try:
        wrapper = wrapper_dir / "_colab_blender_exec.py"
        wrapper.write_text(
            build_colab_blender_compat_bootstrap(
                cycles_backend,
                max_samples=max_cycles_samples,
                engine_override=engine_override,
            ),
            encoding="utf-8",
        )

        scripts = spec["scripts"]
        blend_file = spec["blend_file"]
        blend_abs = str((work_dir / blend_file).resolve()) if blend_file else None

        if not scripts and blend_abs:
            report_progress(35, f"Colab GPU Blender sahnesi render ediliyor ({blend_file})...")
            cmd = [
                blender_bin, "--background", blend_abs,
                "--render-output", str(frames_dir / "frame_####"),
                "--render-format", "PNG", "--render-anim",
            ]
            _run_blender_streaming(
                cmd,
                cwd=work_dir,
                env=env,
                total_frames_hint=est_frames,
                report_progress=report_progress,
                label=f"Colab GPU ({cycles_backend})",
            )
        else:
            if not scripts:
                raise RuntimeError("Projede çalıştırılacak Blender betiği veya .blend dosyası bulunamadı.")
            for idx, rel in enumerate(scripts, start=1):
                script_abs = (work_dir / rel).resolve()
                report_progress(
                    30 + int((idx - 1) * 55 / max(1, len(scripts))),
                    f"Colab GPU ({cycles_backend}, ≤{max_cycles_samples} sample) Blender çalıştırılıyor ({idx}/{len(scripts)}): {Path(rel).name}",
                )
                cmd = [blender_bin, "--background"]
                if blend_abs:
                    cmd.append(blend_abs)
                cmd.extend([
                    "--python-exit-code", "1",
                    "--python", str(wrapper), "--",
                    str(script_abs),
                    "--workdir", str(work_dir),
                    "--output", str(mp4_target),
                    "--frames-dir", str(frames_dir),
                    "--timeline", tl_str,
                    "--fps", str(spec["fps"]),
                    "--width", str(spec["width"]),
                    "--height", str(spec["height"]),
                ])
                _run_blender_streaming(
                    cmd,
                    cwd=work_dir,
                    env=env,
                    total_frames_hint=est_frames,
                    report_progress=report_progress,
                    label=f"Colab GPU ({cycles_backend})",
                )
    finally:
        shutil.rmtree(wrapper_dir, ignore_errors=True)

    # Encode PNG sequence if no MP4 was written directly by the script
    if not mp4_target.is_file() or mp4_target.stat().st_size < 2048:
        cand_dir = None
        for rel in FRAME_FALLBACK_DIRS:
            d = work_dir / rel
            if d.is_dir() and list(d.glob("*.png")):
                cand_dir = d
                break
        if not cand_dir:
            raise RuntimeError("Blender render çıktısı (MP4 veya PNG kareler) bulunamadı.")
        frames = sorted(cand_dir.glob("*.png"), key=lambda p: _natural_key(p.name))
        concat_txt = out_dir / "frames_concat.txt"
        dur = 1.0 / max(1, spec["fps"])
        concat_txt.write_text(
            "".join(f"file '{f.as_posix()}'\nduration {dur:.6f}\n" for f in frames)
            + f"file '{frames[-1].as_posix()}'\n",
            encoding="utf-8",
        )
        report_progress(88, f"FFmpeg ile {len(frames)} kare MP4'e birleştiriliyor...")
        enc = subprocess.run(
            [
                "ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", str(concat_txt),
                "-vsync", "vfr", "-r", str(spec["fps"]),
                "-c:v", "libx264", "-pix_fmt", "yuv420p", "-crf", "18", str(mp4_target),
            ],
            capture_output=True,
            text=True,
            timeout=600,
            check=False,
        )
        if enc.returncode != 0 or not mp4_target.is_file():
            raise RuntimeError(f"FFmpeg encode hatası: {(enc.stderr or enc.stdout)[-1500:]}")

    # Mux audio track if scene audio files exist and final.mp4 has no audio stream
    audio_dir = work_dir / "public" / "audio"
    audio_files = sorted(audio_dir.glob("*.wav"), key=lambda p: _natural_key(p.name)) if audio_dir.is_dir() else []
    if audio_files:
        probe = subprocess.run(
            ["ffprobe", "-v", "error", "-select_streams", "a", "-show_entries", "stream=index", "-of", "csv=p=0", str(mp4_target)],
            capture_output=True, text=True, check=False,
        )
        if not probe.stdout.strip():
            merged_wav = out_dir / "merged_audio.wav"
            a_list = out_dir / "audio_concat.txt"
            a_list.write_text("".join(f"file '{a.as_posix()}'\n" for a in audio_files), encoding="utf-8")
            subprocess.run(["ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", str(a_list), "-c", "copy", str(merged_wav)], check=False, capture_output=True)
            if merged_wav.is_file() and merged_wav.stat().st_size > 1000:
                muxed = out_dir / "final_muxed.mp4"
                mux_res = subprocess.run(
                    ["ffmpeg", "-y", "-i", str(mp4_target), "-i", str(merged_wav), "-c:v", "copy", "-c:a", "aac", "-shortest", str(muxed)],
                    capture_output=True, text=True, check=False,
                )
                if mux_res.returncode == 0 and muxed.is_file():
                    muxed.replace(mp4_target)

    return mp4_target


def default_colab_shutdown() -> None:
    """Terminate current Google Colab runtime cleanly to stop Compute Unit usage."""
    try:
        from google.colab import runtime  # type: ignore
        runtime.unassign()
    except Exception:
        pass


def run_worker_loop(
    broker_url: str,
    token: str,
    blender_bin: str = "blender",
    grace_seconds: Optional[int] = None,
    poll_interval_sec: float = 5.0,
    enable_voxcpm2: bool = False,
    auto_shutdown: bool = True,
    max_cycles_samples: int = 28,
    engine_override: str = "auto",
    max_cycles: Optional[int] = None,
    shutdown_fn: Optional[Callable[[], None]] = None,
    job_executor_fn: Optional[Callable[[Path, Dict[str, Any], Callable[[int, str], None]], Path]] = None,
    session: Any = None,
) -> Dict[str, Any]:
    """Pull jobs from Oracle GPU Broker and auto-shutdown immediately when queue stays empty."""
    import requests

    sess = session or requests.Session()
    base = broker_url.rstrip("/")
    headers = {"Authorization": f"Bearer {token}"}
    gpu = detect_gpu_info()
    worker_id = f"colab-{socket.gethostname()}-{uuid.uuid4().hex[:6]}"
    caps = ["blender_3d", "blender_remotion", "script_command"]

    stop_event = threading.Event()
    active_job_holder: Dict[str, Optional[str]] = {"job_id": None}

    def _send_heartbeat(status: str = "idle") -> None:
        try:
            sess.post(
                f"{base}/api/gpu-broker/worker/heartbeat",
                headers=headers,
                json={
                    "worker_id": worker_id,
                    "gpu_name": gpu["gpu_name"],
                    "vram_gb": gpu["vram_gb"],
                    "capabilities": caps,
                    "active_job_id": active_job_holder["job_id"],
                    "status": status,
                },
                timeout=15,
            )
        except Exception:
            pass

    def _hb_loop() -> None:
        while not stop_event.wait(20.0):
            _send_heartbeat("busy" if active_job_holder["job_id"] else "idle")

    hb_thread = threading.Thread(target=_hb_loop, daemon=True)
    hb_thread.start()
    _send_heartbeat("idle")

    processed_jobs = 0
    empty_since: Optional[float] = None
    cycles = 0
    shutdown_triggered = False

    try:
        while max_cycles is None or cycles < max_cycles:
            cycles += 1
            claim_resp = sess.post(
                f"{base}/api/gpu-broker/worker/claim",
                headers=headers,
                json={"worker_id": worker_id, "capabilities": caps},
                timeout=25,
            )

            if claim_resp.status_code == 200:
                empty_since = None
                job = claim_resp.json()["job"]
                job_id = job["job_id"]
                active_job_holder["job_id"] = job_id

                def report_progress(pct: int, msg: str, tail: str = "") -> None:
                    try:
                        sess.post(
                            f"{base}/api/gpu-broker/worker/jobs/{job_id}/progress",
                            headers=headers,
                            json={"worker_id": worker_id, "progress": pct, "message": msg, "log_tail": tail},
                            timeout=15,
                        )
                    except Exception:
                        pass

                tmp_job_dir = Path(tempfile.mkdtemp(prefix=f"colab_job_{job_id}_"))
                try:
                    report_progress(10, "Oracle Broker'dan proje paketi indiriliyor...")
                    dl = sess.get(f"{base}/api/gpu-broker/worker/jobs/{job_id}/bundle", headers=headers, timeout=180)
                    dl.raise_for_status()
                    bundle_zip = tmp_job_dir / "bundle.zip"
                    bundle_zip.write_bytes(dl.content)
                    extracted_root = _safe_extract_zip(bundle_zip, tmp_job_dir / "proj")

                    if job_executor_fn is not None:
                        result_mp4 = job_executor_fn(extracted_root, job, report_progress)
                    else:
                        if enable_voxcpm2:
                            run_voxcpm2_cuda_stage(extracted_root, job, sess, base, headers, report_progress)
                        result_mp4 = execute_blender_job(
                            extracted_root,
                            job,
                            blender_bin=blender_bin,
                            cycles_backend=gpu["cycles_backend"],
                            report_progress=report_progress,
                            max_cycles_samples=max_cycles_samples,
                            engine_override=engine_override,
                        )

                    report_progress(96, "final.mp4 Oracle Broker'a yükleniyor...")
                    with open(result_mp4, "rb") as fp:
                        up = sess.post(
                            f"{base}/api/gpu-broker/worker/jobs/{job_id}/upload-result",
                            headers=headers,
                            data={"worker_id": worker_id, "report": json.dumps({"gpu": gpu["gpu_name"]})},
                            files={"file": ("final.mp4", fp, "video/mp4")},
                            timeout=300,
                        )
                        up.raise_for_status()
                    processed_jobs += 1
                except Exception as exc:
                    try:
                        sess.post(
                            f"{base}/api/gpu-broker/worker/jobs/{job_id}/fail",
                            headers=headers,
                            json={"worker_id": worker_id, "error": str(exc)[-3500:], "retryable": True},
                            timeout=20,
                        )
                    except Exception:
                        pass
                finally:
                    active_job_holder["job_id"] = None
                    shutil.rmtree(tmp_job_dir, ignore_errors=True)
                continue

            # No job claimed -> check Oracle queue state immediately
            qs_resp = sess.get(f"{base}/api/gpu-broker/worker/queue-state", headers=headers, timeout=15)
            q_state = qs_resp.json() if qs_resp.status_code == 200 else {"queued_count": 0, "grace_seconds": 45}
            queued_now = int(q_state.get("queued_count") or 0)
            running_now = int(q_state.get("running_count") or 0)
            eff_grace = int(grace_seconds if grace_seconds is not None else q_state.get("grace_seconds", 45))

            if queued_now > 0 or running_now > 0:
                empty_since = None
                time.sleep(min(poll_interval_sec, 2.0))
                continue

            now = time.monotonic()
            if empty_since is None:
                empty_since = now
            if (now - empty_since) >= eff_grace:
                _send_heartbeat("stopping")
                shutdown_triggered = True
                if auto_shutdown:
                    (shutdown_fn or default_colab_shutdown)()
                break

            time.sleep(poll_interval_sec)
    finally:
        stop_event.set()
        hb_thread.join(timeout=2.0)

    return {
        "worker_id": worker_id,
        "processed_jobs": processed_jobs,
        "shutdown_triggered": shutdown_triggered,
    }
