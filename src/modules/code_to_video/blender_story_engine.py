"""
Blender 3D & Local Hybrid 2.5D Story Engine
Supports:
  1. Sandboxed AST-validated Blender Python (bpy + story_studio_lib) 3D scene rendering
  2. Local Apple M4 MPS AI illustration (DreamShaper-8 / SDXL-Turbo) + MiDaS depth -> Blender 2.5D relief parallax
  3. Headless PNG sequence rendering + H.264 MP4 encoding
"""

from __future__ import annotations

import ast
import json
import logging
import os
import re
import select
import shutil
import subprocess
import tempfile
import textwrap
import time
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Set, Tuple

logger = logging.getLogger("code_to_video.blender_story_engine")

ENGINE_DIR = Path(__file__).resolve().parent
BASE_DIR = ENGINE_DIR.parent.parent.parent
BLENDER_SCRIPTS_DIR = ENGINE_DIR / "blender_scripts"

ALLOWED_BLENDER_IMPORTS: Set[str] = {
    "bpy",
    "bmesh",
    "math",
    "mathutils",
    "random",
    "colorsys",
    "numpy",
    "json",
    "story_studio_lib",
    "city_studio_lib",
}

FORBIDDEN_BLENDER_CALLS: Set[str] = {
    "eval",
    "exec",
    "compile",
    "__import__",
    "open",
    "input",
    "breakpoint",
    "globals",
    "locals",
    "vars",
    "getattr",
    "setattr",
    "delattr",
}


def detect_blender_binary() -> Optional[str]:
    """Finds the Blender executable on macOS, Linux, or BLENDER_PATH."""
    env_blender = os.environ.get("BLENDER_PATH")
    if env_blender and os.path.isfile(env_blender) and os.access(env_blender, os.X_OK):
        return env_blender

    path_blender = shutil.which("blender")
    if path_blender:
        return path_blender

    mac_app = "/Applications/Blender.app/Contents/MacOS/Blender"
    if os.path.isfile(mac_app) and os.access(mac_app, os.X_OK):
        return mac_app

    for lp in ("/usr/bin/blender", "/usr/local/bin/blender", "/snap/bin/blender"):
        if os.path.isfile(lp) and os.access(lp, os.X_OK):
            return lp
    return None


def compute_adaptive_blender_profile(
    duration_sec: float,
    fps: int = 24,
    samples_override: Optional[int] = None,
    resolution_percentage_override: Optional[int] = None,
    use_raytracing_override: Optional[bool] = None,
    file_format: str = "JPEG",
) -> Dict[str, Any]:
    """
    Computes an empirically tuned M4 Metal render profile so Blender 5.0.1 renders 5x-7x faster
    without hitting fixed timeouts:
    - <=15s: 16 samples, Raytracing ON, 100% res, JPEG q95, Motion Blur OFF (~0.99s/f)
    - 16-45s: 12 samples, Raytracing ON, 75% res -> Lanczos 1080p, JPEG q95 (~0.46s/f)
    - >45s: 12 samples, Raytracing OFF (3-pt soft shadows + AgX), 75% -> Lanczos 1080p (~0.40s/f)
    """
    dur = max(1.0, float(duration_sec or 15.0))
    eff_fps = max(12, int(fps or 24))
    if dur <= 15.0:
        def_samples, def_rt, def_res = 16, True, 100
    elif dur <= 45.0:
        def_samples, def_rt, def_res = 12, True, 75
    else:
        def_samples, def_rt, def_res = 12, False, 75

    eff_samples = int(samples_override) if (samples_override is not None and int(samples_override) > 0) else def_samples
    eff_rt = bool(use_raytracing_override) if use_raytracing_override is not None else def_rt
    eff_res = int(resolution_percentage_override) if (resolution_percentage_override is not None and int(resolution_percentage_override) > 0) else def_res
    eff_res = max(25, min(100, eff_res))
    fmt_up = str(file_format or "JPEG").upper().strip()
    eff_fmt = "JPEG" if fmt_up in ("JPEG", "JPG") else "PNG"
    expected_frames = max(2, int(round(dur * eff_fps)))
    timeout_sec = max(1800, int(round(expected_frames * 4.0)) + 240)
    return {
        "samples": eff_samples,
        "use_raytracing": eff_rt,
        "resolution_percentage": eff_res,
        "file_format": eff_fmt,
        "use_motion_blur": False,
        "shadow_resolution_scale": 0.6,
        "timeout_sec": timeout_sec,
        "stall_timeout_sec": 180,
    }


def validate_blender_code(code: str) -> Tuple[bool, str]:
    """
    Static AST security sandbox for Gemini-generated Blender Python scripts.
    Permits only bpy/bmesh/math/mathutils/random/colorsys/numpy/story_studio_lib.
    """
    if not code or not code.strip():
        return False, "Blender kodu boş olamaz."
    if len(code) > 120000:
        return False, "Blender kodu 120KB boyut sınırını aşıyor."

    try:
        tree = ast.parse(code)
    except SyntaxError as exc:
        return False, f"Blender Python sözdizimi hatası (satır {exc.lineno}): {exc.msg}"

    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                root_mod = alias.name.split(".")[0]
                if root_mod not in ALLOWED_BLENDER_IMPORTS:
                    return False, f"Güvenlik ihlali: '{alias.name}' modülü Blender sandbox'ında yasaklı."
        elif isinstance(node, ast.ImportFrom):
            root_mod = (node.module or "").split(".")[0]
            if root_mod not in ALLOWED_BLENDER_IMPORTS:
                return False, f"Güvenlik ihlali: '{node.module}' modülünden import yasaklı."
        elif isinstance(node, ast.Call):
            fn = node.func
            if isinstance(fn, ast.Name) and fn.id in FORBIDDEN_BLENDER_CALLS:
                return False, f"Güvenlik ihlali: '{fn.id}()' çağrısı Blender sandbox'ında yasaklı."
        elif isinstance(node, ast.Attribute):
            if node.attr.startswith("__") and node.attr.endswith("__"):
                return False, f"Güvenlik ihlali: dunder öznitelik '{node.attr}' erişimi yasaklı."

    return True, "OK"


def _encode_frames_to_mp4(frames_dir: Path, out_mp4: Path, fps: int) -> None:
    out_mp4.parent.mkdir(parents=True, exist_ok=True)
    cmd = [
        "ffmpeg",
        "-y",
        "-framerate",
        str(int(fps)),
        "-i",
        str(frames_dir / "frame_%04d.png"),
        "-c:v",
        "libx264",
        "-pix_fmt",
        "yuv420p",
        "-crf",
        "18",
        "-preset",
        "medium",
        "-movflags",
        "+faststart",
        str(out_mp4),
    ]
    res = subprocess.run(cmd, capture_output=True, text=True, timeout=180)
    if res.returncode != 0 or not out_mp4.exists() or out_mp4.stat().st_size < 10000:
        raise RuntimeError(f"FFmpeg MP4 kodlama hatası: {res.stderr[-500:]}")


class BlenderStoryEngine:
    """Orchestrates Blender 3D Code and Hybrid Local-AI + MiDaS 2.5D scene rendering."""

    _sd_pipe = None
    _sd_model_id = None
    _midas_proc = None
    _midas_model = None

    def __init__(self, blender_bin: Optional[str] = None, base_dir: Optional[Path] = None):
        self.blender_bin = blender_bin or detect_blender_binary()
        self.base_dir = Path(base_dir).resolve() if base_dir else BASE_DIR
        self.master_city_blend = self.base_dir / "assets" / "blender_city" / "master_city.blend"

    def is_available(self) -> bool:
        return self.blender_bin is not None

    def ensure_master_city_blend(self, force_rebuild: bool = False, time_of_day: str = "day") -> Dict[str, Any]:
        """Builds & packs the persistent 8-zone `assets/blender_city/master_city.blend` if absent or forced."""
        if not self.blender_bin:
            raise RuntimeError("Blender çalıştırılabilir dosyası bulunamadı.")
        self.master_city_blend.parent.mkdir(parents=True, exist_ok=True)
        if self.master_city_blend.exists() and self.master_city_blend.stat().st_size > 100000 and not force_rebuild:
            return {
                "ok": True,
                "cached": True,
                "blend_path": str(self.master_city_blend),
                "size_bytes": self.master_city_blend.stat().st_size,
            }

        t0 = time.time()
        with tempfile.TemporaryDirectory(prefix="blender_city_build_") as tmp:
            script_p = Path(tmp) / "build_city.py"
            meta_json_p = Path(tmp) / "city_meta.json"
            script_src = textwrap.dedent(
                f"""\
                import json, os, sys
                sys.path.insert(0, {json_repr(str(BLENDER_SCRIPTS_DIR))})
                import city_studio_lib as city

                info = city.build_master_city(
                    out_blend_path={json_repr(str(self.master_city_blend))},
                    time_of_day={json_repr(str(time_of_day or "day"))},
                )
                with open({json_repr(str(meta_json_p))}, "w", encoding="utf-8") as fh:
                    json.dump(info, fh, ensure_ascii=False)
                """
            )
            script_p.write_text(script_src, encoding="utf-8")
            cmd = [self.blender_bin, "--background", "--factory-startup", "--python-exit-code", "1", "--python", str(script_p)]
            res = subprocess.run(cmd, capture_output=True, text=True, timeout=180)
            if res.returncode != 0 or not self.master_city_blend.exists():
                raise RuntimeError(f"Master 3B Şehir inşası başarısız: {(res.stderr or res.stdout)[-800:]}")
            info = json.loads(meta_json_p.read_text(encoding="utf-8")) if meta_json_p.exists() else {}
        return {
            **info,
            "ok": True,
            "cached": False,
            "blend_path": str(self.master_city_blend),
            "size_bytes": self.master_city_blend.stat().st_size,
            "build_sec": round(time.time() - t0, 2),
        }

    def resolve_scene_script(self, raw_code: str) -> str:
        """
        Compiles `# CITY_DIRECTOR_JSON` screenplays into AST-safe Blender Python
        backed by `master_city.blend`, or passes raw `# BLENDER_SCENE_CODE` through cleanly.
        """
        s = (raw_code or "").strip()
        if not s:
            return s
        from src.modules.code_to_video.city_director import (
            compile_city_director_to_bpy,
            extract_city_director_json,
            is_city_director_payload,
        )
        if is_city_director_payload(s):
            spec = extract_city_director_json(s)
            if not spec:
                raise ValueError("# CITY_DIRECTOR_JSON bloğu geçerli JSON biçiminde değil.")
            blend_ref = self.master_city_blend if self.master_city_blend.exists() else None
            return compile_city_director_to_bpy(spec, master_city_blend=blend_ref)
        return s

    def render_blender_3d_code(
        self,
        bpy_code: str,
        out_mp4: Path,
        width: int = 1080,
        height: int = 1920,
        fps: int = 30,
        duration_sec: float = 5.0,
        samples: Optional[int] = None,
        timeout_sec: Optional[int] = None,
        audio_wav: Optional[Path] = None,
        synthesize_sfx_if_no_audio: bool = False,
        crf: int = 16,
        save_blend_path: Optional[Path] = None,
        frame_start: Optional[int] = None,
        frame_end: Optional[int] = None,
        sfx_events: Optional[List[Dict[str, Any]]] = None,
        progress_cb: Optional[Callable[[str, int], None]] = None,
        resolution_percentage: Optional[int] = None,
        use_raytracing: Optional[bool] = None,
        file_format: str = "JPEG",
        stall_timeout_sec: int = 180,
        bgm_path: Optional[Path] = None,
        bgm_volume: float = 0.14,
        overlay_captions: Optional[List[Dict[str, Any]]] = None,
        impact_flash_frames: Optional[List[int]] = None,
        use_real_sfx_library: bool = True,
        watermark_text: Optional[str] = None,
    ) -> Dict[str, Any]:
        """Executes AST-validated Blender Python script headless with adaptive speed profile, live frame progress & stall watchdog."""
        if not self.blender_bin:
            raise RuntimeError("Blender çalıştırılabilir dosyası bulunamadı.")

        bpy_code = self.resolve_scene_script(bpy_code)
        ok, reason = validate_blender_code(bpy_code)
        if not ok:
            raise ValueError(reason)

        prof = compute_adaptive_blender_profile(
            duration_sec=duration_sec,
            fps=fps,
            samples_override=samples,
            resolution_percentage_override=resolution_percentage,
            use_raytracing_override=use_raytracing,
            file_format=file_format,
        )
        eff_samples = int(prof["samples"])
        eff_rt = bool(prof["use_raytracing"])
        eff_res_pct = int(prof["resolution_percentage"])
        eff_fmt = str(prof["file_format"])
        eff_ext = "jpg" if eff_fmt == "JPEG" else "png"
        eff_timeout_sec = int(timeout_sec) if (timeout_sec is not None and int(timeout_sec) > 0) else int(prof["timeout_sec"])
        eff_stall_sec = max(60, int(stall_timeout_sec or prof["stall_timeout_sec"]))

        total_frames = max(2, int(round(float(duration_sec) * int(fps))))
        f_start = max(1, int(frame_start)) if frame_start is not None else 1
        f_end = min(total_frames, max(f_start, int(frame_end))) if frame_end is not None else total_frames
        expected_count = max(1, f_end - f_start + 1)
        t0 = time.time()
        ardy_cache_dir = self.base_dir / "assets" / "ardy_motion_cache"

        with tempfile.TemporaryDirectory(prefix="blender_3d_") as tmp:
            tmp_dir = Path(tmp)
            frames_dir = tmp_dir / "frames"
            frames_dir.mkdir(parents=True, exist_ok=True)
            script_path = tmp_dir / "run_scene.py"
            sfx_wav_path = tmp_dir / "roblox_sfx.wav"
            sfx_events_json = tmp_dir / "sfx_events.json"

            pre_script = textwrap.dedent(
                f"""\
                import json as _json
                import os
                import sys
                sys.path.insert(0, {json_repr(str(BLENDER_SCRIPTS_DIR))})
                os.environ["ARDY_CACHE_DIR"] = {json_repr(str(ardy_cache_dir))}
                import bpy
                import bmesh
                import math
                import random
                import story_studio_lib as studio

                OUT_FRAMES_DIR = {json_repr(str(frames_dir))}
                ARDY_CACHE_DIR = {json_repr(str(ardy_cache_dir))}
                WIDTH = {int(width)}
                HEIGHT = {int(height)}
                FPS = {int(fps)}
                TOTAL_FRAMES = {int(total_frames)}
                SAMPLES = {int(eff_samples)}
                SFX_EVENTS = []

                studio.clear_scene()
                studio.setup_render(
                    OUT_FRAMES_DIR,
                    width=WIDTH,
                    height=HEIGHT,
                    fps=FPS,
                    frames=TOTAL_FRAMES,
                    samples=SAMPLES,
                    file_format={json_repr(eff_fmt)},
                    jpeg_quality=95,
                    resolution_percentage={int(eff_res_pct)},
                    use_raytracing={eff_rt!r},
                    use_motion_blur=False,
                    shadow_resolution_scale=0.6,
                )
                """
            )
            post_lines = [
                "_scene = bpy.context.scene",
                "_scene.render.engine = studio.pick_render_engine(_scene)",
                "_scene.render.filepath = os.path.join(OUT_FRAMES_DIR, 'frame_')",
                "_scene.render.use_file_extension = True",
                f"_scene.render.resolution_x = {int(width)}",
                f"_scene.render.resolution_y = {int(height)}",
                f"_scene.render.fps = {int(fps)}",
                f"_scene.frame_start = {int(f_start)}",
                f"_scene.frame_end = {int(f_end)}",
                f"_scene.render.resolution_percentage = {int(eff_res_pct)}",
                "_scene.render.use_motion_blur = False",
                f"_scene.render.image_settings.file_format = {json_repr(eff_fmt)}",
                "_scene.render.image_settings.color_mode = 'RGB'",
                "_scene.render.image_settings.quality = 95" if eff_fmt == "JPEG" else "pass",
                "if _scene.camera is None:",
                "    _cams = [o for o in _scene.objects if o.type == 'CAMERA']",
                "    if _cams: _scene.camera = _cams[0]",
                "    else: studio.setup_studio_camera()",
                "try:",
                "    _scene.view_settings.view_transform = 'AgX'",
                "    _scene.view_settings.look = 'AgX - Medium High Contrast'",
                "except Exception:",
                "    pass",
                "if hasattr(_scene, 'eevee'):",
                f"    for _a in ('taa_render_samples', 'samples'):",
                f"        if hasattr(_scene.eevee, _a): setattr(_scene.eevee, _a, {int(eff_samples)})",
                f"    if hasattr(_scene.eevee, 'use_raytracing'): _scene.eevee.use_raytracing = {eff_rt!r}",
                "    if hasattr(_scene.eevee, 'shadow_resolution_scale'): _scene.eevee.shadow_resolution_scale = 0.6",
                f"with open({json_repr(str(sfx_events_json))}, 'w', encoding='utf-8') as _sf:",
                "    _json.dump(SFX_EVENTS, _sf)",
            ]
            if save_blend_path is not None:
                sb_p = Path(save_blend_path)
                sb_p.parent.mkdir(parents=True, exist_ok=True)
                post_lines.append(f"bpy.ops.wm.save_as_mainfile(filepath={json_repr(str(sb_p))})")
            post_lines.append("bpy.ops.render.render(animation=True)")
            wrapper = pre_script + "\n" + bpy_code + "\n\n" + "\n".join(post_lines) + "\n"

            script_path.write_text(wrapper, encoding="utf-8")

            cmd = [self.blender_bin, "--background", "--factory-startup", "--python-exit-code", "1", "--python", str(script_path)]
            proc = subprocess.Popen(
                cmd,
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                text=True,
                bufsize=1,
            )
            log_tail: List[str] = []
            last_progress_ts = time.time()
            last_reported_count = -1
            render_start_ts = last_progress_ts

            try:
                while True:
                    if proc.stdout is not None:
                        ready, _, _ = select.select([proc.stdout], [], [], 1.0)
                        while ready:
                            line = proc.stdout.readline()
                            if not line:
                                break
                            s_line = line.rstrip()
                            if s_line:
                                log_tail.append(s_line)
                                if len(log_tail) > 80:
                                    log_tail.pop(0)
                                if "Saved:" in s_line or "Fra:" in s_line:
                                    last_progress_ts = time.time()
                            ready, _, _ = select.select([proc.stdout], [], [], 0.0)
                    else:
                        time.sleep(1.0)

                    done_count = len(list(frames_dir.glob(f"frame_*.{eff_ext}")))
                    if done_count > last_reported_count:
                        last_reported_count = done_count
                        last_progress_ts = time.time()
                        if progress_cb and done_count > 0:
                            frac = min(1.0, done_count / float(expected_count))
                            ui_pct = min(86, 38 + int(round(frac * 48)))
                            try:
                                progress_cb(
                                    f"🧱 Blender 3B Kare {done_count}/{expected_count} (%{int(round(frac * 100))})...",
                                    ui_pct,
                                )
                            except Exception:
                                pass

                    rc = proc.poll()
                    if rc is not None:
                        if proc.stdout is not None:
                            rem = proc.stdout.read() or ""
                            for ln in rem.splitlines():
                                if ln.strip():
                                    log_tail.append(ln.strip())
                        break

                    now_ts = time.time()
                    if (now_ts - last_progress_ts) > eff_stall_sec:
                        proc.kill()
                        proc.wait(timeout=10)
                        raise RuntimeError(
                            f"Blender kare üretimi durdu ({eff_stall_sec}s boyunca yeni kare gelmedi, "
                            f"üretilen: {last_reported_count}/{expected_count}). Son çıktı: {' | '.join(log_tail[-8:])}"
                        )
                    if (now_ts - render_start_ts) > eff_timeout_sec:
                        proc.kill()
                        proc.wait(timeout=10)
                        raise RuntimeError(
                            f"Blender toplam süre sınırı aşıldı ({eff_timeout_sec}s, "
                            f"üretilen: {last_reported_count}/{expected_count})."
                        )
            finally:
                if proc.poll() is None:
                    proc.kill()
                    proc.wait(timeout=5)

            if proc.returncode != 0:
                raise RuntimeError(f"Blender render başarısız (kod {proc.returncode}): {' | '.join(log_tail[-12:])}")

            ardy_clips_used: List[str] = []
            for ln in log_tail:
                if ln.startswith("[ARDY-USED]"):
                    try:
                        parsed_ardy = json.loads(ln[len("[ARDY-USED]"):].strip())
                        if isinstance(parsed_ardy, list):
                            ardy_clips_used = [str(x) for x in parsed_ardy if str(x).strip()]
                    except Exception:
                        pass

            rendered = sorted(frames_dir.glob(f"frame_*.{eff_ext}"))
            if len(rendered) < 2 and (f_end - f_start) >= 1:
                raise RuntimeError(f"Blender kare çıktısı üretilemedi: {' | '.join(log_tail[-10:])}")

            blender_sec = round(time.time() - t0, 2)
            out_p = Path(out_mp4)
            out_p.parent.mkdir(parents=True, exist_ok=True)
            raw_vid = tmp_dir / "raw_video.mp4" if (audio_wav or synthesize_sfx_if_no_audio) else out_p

            cmd_enc = [
                "ffmpeg", "-y", "-start_number", str(f_start), "-framerate", str(int(fps)),
                "-i", str(frames_dir / f"frame_%04d.{eff_ext}"),
            ]
            caption_specs: List[Tuple[Path, float, float]] = []
            if overlay_captions or (watermark_text and str(watermark_text).strip()):
                from PIL import Image, ImageDraw, ImageFont  # type: ignore

                def _load_pil_font(sz: int):
                    for fp in (
                        "/System/Library/Fonts/Supplemental/Arial Bold.ttf",
                        "/System/Library/Fonts/Supplemental/Impact.ttf",
                        "/System/Library/Fonts/Helvetica.ttc",
                    ):
                        if Path(fp).exists():
                            try:
                                return ImageFont.truetype(fp, sz)
                            except Exception:
                                pass
                    return ImageFont.load_default()

                cap_font_default = _load_pil_font(56)
                for ci, cap in enumerate(overlay_captions or []):
                    txt = str(cap.get("text") or "").strip()
                    if not txt:
                        continue
                    t0_c = max(0.0, float(cap.get("t_start", 0.0)))
                    t1_c = max(t0_c + 0.15, float(cap.get("t_end", duration_sec)))
                    y_ratio = float(cap.get("y_ratio", 0.13))
                    use_box = bool(cap.get("box", True))
                    font_sz = int(cap.get("font_size") or (60 if not use_box else 56))
                    cur_font = cap_font_default if font_sz == 56 else _load_pil_font(font_sz)
                    stroke_w = int(cap.get("stroke_width") or (7 if not use_box else 5))
                    img = Image.new("RGBA", (int(width), int(height)), (0, 0, 0, 0))
                    draw = ImageDraw.Draw(img)
                    # Wrap cleanly around ~22 chars per line for bold readability
                    words = txt.split()
                    lines_w: List[str] = []
                    cur_ln = ""
                    max_chars = 21 if not use_box else 24
                    for w_tok in words:
                        cand = (cur_ln + " " + w_tok).strip()
                        if len(cand) <= max_chars or not cur_ln:
                            cur_ln = cand
                        else:
                            lines_w.append(cur_ln)
                            cur_ln = w_tok
                    if cur_ln:
                        lines_w.append(cur_ln)
                    wrapped = "\n".join(lines_w)
                    bbox = draw.multiline_textbbox((0, 0), wrapped, font=cur_font, align="center", spacing=10)
                    tw = max(40, bbox[2] - bbox[0])
                    th = max(40, bbox[3] - bbox[1])
                    cx = int(width // 2)
                    cy_top = int(height * y_ratio)
                    if use_box:
                        pad_x, pad_y = 32, 18
                        draw.rounded_rectangle(
                            [cx - tw // 2 - pad_x, cy_top - pad_y, cx + tw // 2 + pad_x, cy_top + th + pad_y],
                            radius=22,
                            fill=(10, 15, 28, 175),
                            outline=(255, 255, 255, 90),
                            width=3,
                        )
                    draw.multiline_text(
                        (cx, cy_top + th // 2),
                        wrapped,
                        font=cur_font,
                        fill=(255, 255, 255, 255),
                        anchor="mm",
                        align="center",
                        spacing=10,
                        stroke_width=stroke_w,
                        stroke_fill=(0, 0, 0, 255),
                    )
                    cap_png = tmp_dir / f"caption_{ci:02d}.png"
                    img.save(str(cap_png))
                    caption_specs.append((cap_png, t0_c, t1_c))

                wm_txt = str(watermark_text or "").strip()
                if wm_txt:
                    wm_font = _load_pil_font(42)
                    wm_img = Image.new("RGBA", (int(width), int(height)), (0, 0, 0, 0))
                    wm_draw = ImageDraw.Draw(wm_img)
                    wm_draw.text(
                        (int(width // 2), int(height * 0.73)),
                        wm_txt,
                        font=wm_font,
                        fill=(255, 255, 255, 118),
                        anchor="mm",
                        stroke_width=2,
                        stroke_fill=(0, 0, 0, 95),
                    )
                    wm_png = tmp_dir / "watermark_overlay.png"
                    wm_img.save(str(wm_png))
                    caption_specs.append((wm_png, 0.0, max(0.5, float(duration_sec))))

            for cap_png, _, _ in caption_specs:
                cmd_enc.extend(["-i", str(cap_png)])

            vf_filters: List[str] = []
            if eff_res_pct < 100:
                vf_filters.append(f"scale={int(width)}:{int(height)}:flags=lanczos")
            if impact_flash_frames:
                f_conds = "+".join(f"between(n\\,{int(fr)}\\,{int(fr) + 1})" for fr in impact_flash_frames if int(fr) >= 0)
                if f_conds:
                    vf_filters.append(f"eq=brightness=0.45:contrast=1.55:enable='{f_conds}'")

            if caption_specs:
                fc_parts: List[str] = []
                cur_lbl = "[0:v]"
                if vf_filters:
                    fc_parts.append(f"[0:v]{','.join(vf_filters)}[vbase]")
                    cur_lbl = "[vbase]"
                for ci, (_, t0_c, t1_c) in enumerate(caption_specs):
                    nxt_lbl = "[vout]" if ci == len(caption_specs) - 1 else f"[vc{ci}]"
                    fc_parts.append(f"{cur_lbl}[{ci + 1}:v]overlay=0:0:enable='between(t\\,{t0_c:.3f}\\,{t1_c:.3f})'{nxt_lbl}")
                    cur_lbl = nxt_lbl
                cmd_enc.extend(["-filter_complex", ";".join(fc_parts), "-map", "[vout]"])
            elif vf_filters:
                cmd_enc.extend(["-vf", ",".join(vf_filters)])

            cmd_enc.extend([
                "-c:v", "libx264", "-pix_fmt", "yuv420p", "-crf", str(int(crf)), "-preset", "medium",
                "-movflags", "+faststart", str(raw_vid),
            ])
            enc = subprocess.run(cmd_enc, capture_output=True, text=True, timeout=180)
            if enc.returncode != 0 or not raw_vid.exists() or raw_vid.stat().st_size < 5000:
                raise RuntimeError(f"FFmpeg MP4 kodlama hatası: {enc.stderr[-500:]}")

            eff_audio = Path(audio_wav) if (audio_wav and Path(audio_wav).exists()) else None
            merged_events: List[Dict[str, Any]] = list(sfx_events or [])
            if sfx_events_json.exists():
                try:
                    loaded_evs = json.loads(sfx_events_json.read_text(encoding="utf-8"))
                    if isinstance(loaded_evs, list):
                        merged_events.extend(loaded_evs)
                except Exception:
                    pass
            vid_dur_sec = len(rendered) / float(fps)
            real_sfx_layers: List[Tuple[Path, int, float]] = []
            if eff_audio is None and synthesize_sfx_if_no_audio:
                sfx_root = self.base_dir / "assets" / "sfx"
                real_sfx_map = {
                    "vine_boom": (sfx_root / "earshot_cache" / "sfx_boom_low_resonant_sub_boom_c816d9b9.wav", 1.15),
                    "sub_boom": (sfx_root / "earshot_cache" / "sfx_boom_low_resonant_sub_boom_c816d9b9.wav", 1.15),
                    "boom_impact": (sfx_root / "crayon" / "impact.mp3", 1.20),
                    "explosion": (sfx_root / "earshot_cache" / "sfx_boom_low_resonant_sub_boom_c816d9b9.wav", 1.25),
                    "super_whoosh": (sfx_root / "crayon" / "whoosh_cinematic.mp3", 0.95),
                    "whoosh": (sfx_root / "crayon" / "whoosh.mp3", 0.85),
                    "boing": (sfx_root / "crayon" / "cartoon_boing.wav", 0.95),
                    "jump": (sfx_root / "crayon" / "cartoon_boing.wav", 0.90),
                    "pop": (sfx_root / "crayon" / "pop.mp3", 0.85),
                    "teleport_pop": (sfx_root / "crayon" / "pop.mp3", 0.95),
                    "ding": (sfx_root / "crayon" / "ping.mp3", 0.85),
                    "idea": (sfx_root / "crayon" / "ping.mp3", 0.85),
                    "cash_chime": (sfx_root / "crayon" / "cash_register.wav", 0.90),
                    "glitch": (sfx_root / "crayon" / "glitch.mp3", 0.85),
                    "shiver": (sfx_root / "crayon" / "glitch.mp3", 0.75),
                    "error": (sfx_root / "crayon" / "error.mp3", 0.85),
                }
                synth_events: List[Dict[str, Any]] = []
                for ev in merged_events:
                    ek = str(ev.get("type", "pop")).lower().strip()
                    et = max(0.0, float(ev.get("t", 0.0)))
                    if et > vid_dur_sec + 0.05:
                        continue
                    if use_real_sfx_library and ek in real_sfx_map:
                        cand_p, cand_vol = real_sfx_map[ek]
                        if cand_p.exists():
                            real_sfx_layers.append((cand_p, int(round(et * 1000.0)), cand_vol))
                            if ek == "boom_impact":
                                sub_p = sfx_root / "earshot_cache" / "sfx_boom_low_resonant_sub_boom_c816d9b9.wav"
                                if sub_p.exists():
                                    real_sfx_layers.append((sub_p, int(round(et * 1000.0)), 1.05))
                            continue
                    synth_events.append(ev)

                import sys as _sys
                _sys.path.insert(0, str(BLENDER_SCRIPTS_DIR))
                from story_studio_lib import synthesize_roblox_sfx_track
                synthesize_roblox_sfx_track(
                    str(sfx_wav_path),
                    duration_sec=vid_dur_sec,
                    events=synth_events if synth_events else [{"t": 0.01, "type": "step"}],
                    include_music_bed=False,
                )
                if not synth_events:
                    # Keep clean silent base WAV (>=0.5s to match synthesize_roblox_sfx_track)
                    import wave
                    sr_z = 48000
                    n_sil = int(round(max(0.5, vid_dur_sec) * sr_z))
                    with wave.open(str(sfx_wav_path), "wb") as wf_z:
                        wf_z.setnchannels(2)
                        wf_z.setsampwidth(2)
                        wf_z.setframerate(sr_z)
                        wf_z.writeframes(b"\x00" * (n_sil * 4))
                eff_audio = sfx_wav_path

            eff_bgm = Path(bgm_path) if (bgm_path and Path(bgm_path).exists()) else None
            if eff_audio is not None and raw_vid != out_p:
                post_norm = "loudnorm=I=-14:TP=-1.5:LRA=11" if vid_dur_sec >= 1.2 else "alimiter=limit=0.95"
                if eff_bgm is not None or real_sfx_layers:
                    mux_cmd = ["ffmpeg", "-y", "-i", str(raw_vid), "-i", str(eff_audio)]
                    fc_audio: List[str] = ["[1:a]aresample=48000,aformat=sample_fmts=fltp:channel_layouts=stereo[base_sfx]"]
                    mix_inputs: List[str] = ["[base_sfx]"]
                    in_idx = 2
                    if eff_bgm is not None:
                        drop_windows: List[Tuple[float, float]] = []
                        vine_times = [float(ev.get("t", 0.0)) for ev in merged_events if str(ev.get("type", "")).lower() in ("vine_boom", "sub_boom")]
                        scratch_times = [float(ev.get("t", 0.0)) for ev in merged_events if str(ev.get("type", "")).lower() in ("record_scratch", "boom_impact", "explosion")]
                        for st_t in scratch_times:
                            drop_windows.append((max(0.0, st_t - 0.03), min(vid_dur_sec, st_t + 0.90)))
                        if vine_times:
                            vt = max(vine_times)
                            drop_windows.append((max(0.0, vt - 0.03), min(vid_dur_sec, vt + 0.90)))
                        bgm_v = max(0.02, min(0.5, float(bgm_volume or 0.14)))
                        if drop_windows:
                            cond = "+".join(f"between(t\\,{a:.3f}\\,{b:.3f})" for a, b in drop_windows[:5])
                            vol_expr = f"if({cond},0,{bgm_v:.3f})"
                        else:
                            vol_expr = f"{bgm_v:.3f}"
                        mux_cmd.extend(["-stream_loop", "-1", "-i", str(eff_bgm)])
                        fc_audio.append(
                            f"[{in_idx}:a]aresample=48000,aformat=sample_fmts=fltp:channel_layouts=stereo,"
                            f"atrim=0:{max(0.2, vid_dur_sec):.3f},asetpts=PTS-STARTPTS,volume='{vol_expr}':eval=frame[bgm]"
                        )
                        mix_inputs.append("[bgm]")
                        in_idx += 1
                    for r_idx, (r_path, r_ms, r_vol) in enumerate(real_sfx_layers[:18]):
                        mux_cmd.extend(["-i", str(r_path)])
                        lbl = f"[rsfx{r_idx}]"
                        fc_audio.append(
                            f"[{in_idx}:a]aresample=48000,aformat=sample_fmts=fltp:channel_layouts=stereo,"
                            f"adelay={r_ms}|{r_ms},volume={r_vol:.2f}{lbl}"
                        )
                        mix_inputs.append(lbl)
                        in_idx += 1
                    fc_audio.append(
                        f"{''.join(mix_inputs)}amix=inputs={len(mix_inputs)}:duration=first:dropout_transition=0:normalize=0,"
                        f"{post_norm}[aout]"
                    )
                    mux_cmd.extend([
                        "-filter_complex", ";".join(fc_audio),
                        "-map", "0:v:0", "-map", "[aout]",
                        "-c:v", "copy", "-c:a", "aac", "-b:a", "192k",
                        "-t", f"{vid_dur_sec:.3f}", "-movflags", "+faststart", str(out_p),
                    ])
                else:
                    mux_cmd = [
                        "ffmpeg", "-y", "-i", str(raw_vid), "-i", str(eff_audio),
                        "-c:v", "copy", "-c:a", "aac", "-b:a", "192k",
                        "-af", post_norm,
                        "-shortest", "-movflags", "+faststart", str(out_p),
                    ]
                mux = subprocess.run(
                    mux_cmd,
                    capture_output=True,
                    text=True,
                    timeout=180,
                )
                if mux.returncode != 0 or not out_p.exists():
                    raise RuntimeError(f"Blender ses miksleme hatası: {mux.stderr[-400:]}")

        qa_report: Dict[str, Any] = {}
        try:
            from src.modules.code_to_video.video_qa import run_video_qa

            qa_report = run_video_qa(out_mp4, fps_override=float(fps))
        except Exception as qa_err:
            logger.debug(f"[BLENDER] Video QA skipped cleanly: {qa_err}")

        return {
            "mode": "blender_3d_code",
            "video_path": str(out_mp4),
            "blend_path": str(save_blend_path) if save_blend_path else None,
            "frames": len(rendered),
            "qa_report": qa_report,
            "width": width,
            "height": height,
            "fps": fps,
            "duration_sec": round(len(rendered) / float(fps), 2),
            "blender_sec": blender_sec,
            "total_sec": round(time.time() - t0, 2),
            "ardy_enabled": bool(ardy_clips_used),
            "ardy_clips_used": ardy_clips_used,
            "profile": {
                "samples": eff_samples,
                "use_raytracing": eff_rt,
                "resolution_percentage": eff_res_pct,
                "file_format": eff_fmt,
            },
        }

    def render_preview_frames(
        self,
        bpy_code: str,
        out_dir: Optional[Path] = None,
        frames: Tuple[int, ...] = (15, 95, 175),
        width: int = 540,
        height: int = 960,
        fps: int = 30,
        duration_sec: float = 7.5,
        samples: int = 16,
        timeout_sec: int = 180,
    ) -> Dict[str, Any]:
        """
        Renders fast 50% resolution control stills at specific keyframes (ilgili.md Section 1)
        supporting multi-shot timeline markers, returning file paths and base64 PNG data URLs.
        """
        if not self.blender_bin:
            raise RuntimeError("Blender çalıştırılabilir dosyası bulunamadı.")

        bpy_code = self.resolve_scene_script(bpy_code)
        ok, reason = validate_blender_code(bpy_code)
        if not ok:
            raise ValueError(reason)

        import base64

        total_frames = max(2, int(round(float(duration_sec) * int(fps))))
        clean_frames = sorted({max(1, min(total_frames, int(f))) for f in (frames or (15,))})
        t0 = time.time()
        ardy_cache_dir = self.base_dir / "assets" / "ardy_motion_cache"

        keep_dir = Path(out_dir) if out_dir else None
        tmp_ctx = tempfile.TemporaryDirectory(prefix="blender_preview_")
        try:
            work_dir = keep_dir if keep_dir else Path(tmp_ctx.name)
            work_dir.mkdir(parents=True, exist_ok=True)
            script_path = Path(tmp_ctx.name) / "preview_scene.py"

            wrapper = textwrap.dedent(
                f"""\
                import os
                import sys
                sys.path.insert(0, {json_repr(str(BLENDER_SCRIPTS_DIR))})
                os.environ["ARDY_CACHE_DIR"] = {json_repr(str(ardy_cache_dir))}
                import bpy
                import bmesh
                import math
                import random
                import story_studio_lib as studio

                OUT_FRAMES_DIR = {json_repr(str(work_dir))}
                ARDY_CACHE_DIR = {json_repr(str(ardy_cache_dir))}
                WIDTH = {int(width)}
                HEIGHT = {int(height)}
                FPS = {int(fps)}
                TOTAL_FRAMES = {int(total_frames)}
                SAMPLES = {int(samples)}
                SFX_EVENTS = []

                studio.clear_scene()
                studio.setup_render(OUT_FRAMES_DIR, width=WIDTH, height=HEIGHT, fps=FPS, frames=TOTAL_FRAMES, samples=SAMPLES)
                """
            ) + "\n" + bpy_code + "\n" + textwrap.dedent(
                f"""\
                _scene = bpy.context.scene
                _scene.render.engine = studio.pick_render_engine(_scene)
                _scene.render.resolution_x = WIDTH
                _scene.render.resolution_y = HEIGHT
                _scene.render.fps = FPS
                _scene.frame_start = 1
                _scene.frame_end = TOTAL_FRAMES
                _scene.render.resolution_percentage = 100
                _scene.render.use_file_extension = True
                _scene.render.image_settings.file_format = "PNG"
                if hasattr(_scene, "eevee"):
                    for _a in ("taa_render_samples", "samples"):
                        if hasattr(_scene.eevee, _a):
                            setattr(_scene.eevee, _a, SAMPLES)
                    if hasattr(_scene.eevee, "shadow_resolution_scale"):
                        _scene.eevee.shadow_resolution_scale = 0.6
                if _scene.camera is None:
                    _cams = [o for o in _scene.objects if o.type == "CAMERA"]
                    _scene.camera = _cams[0] if _cams else studio.setup_studio_camera()
                _markers = sorted(list(_scene.timeline_markers), key=lambda m: m.frame)
                for _fr in {list(clean_frames)!r}:
                    _scene.frame_set(_fr)
                    for _mk in _markers:
                        if _mk.frame <= _fr and _mk.camera is not None:
                            _scene.camera = _mk.camera
                    _scene.render.filepath = os.path.join(OUT_FRAMES_DIR, f"preview_{{int(_fr):04d}}.png")
                    bpy.ops.render.render(write_still=True)
                """
            )

            script_path.write_text(wrapper, encoding="utf-8")
            cmd = [self.blender_bin, "--background", "--factory-startup", "--python-exit-code", "1", "--python", str(script_path)]
            res = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout_sec)
            if res.returncode != 0:
                raise RuntimeError(f"Blender kontrol karesi başarısız: {(res.stderr or res.stdout)[-800:]}")

            out_frames: List[Dict[str, Any]] = []
            for f in clean_frames:
                p = work_dir / f"preview_{int(f):04d}.png"
                if p.exists():
                    b64 = base64.b64encode(p.read_bytes()).decode("ascii")
                    out_frames.append({
                        "frame": f,
                        "path": str(p),
                        "data_url": f"data:image/png;base64,{b64}",
                    })
            return {
                "ok": len(out_frames) > 0,
                "frames": out_frames,
                "width": width,
                "height": height,
                "blender_sec": round(time.time() - t0, 2),
            }
        finally:
            tmp_ctx.cleanup()

    def generate_local_illustration_and_depth(
        self,
        prompt: str,
        out_color_png: Path,
        out_depth_png: Path,
        negative_prompt: str = "blurry, deformed, watermark, text, logo, bright cartoon, low quality, signature",
        seed: int = 42,
        steps: Optional[int] = None,
        model_choice: str = "stabilityai/sdxl-turbo",
    ) -> Dict[str, Any]:
        """Generates a 1080x1920 illustration + MiDaS depth PNG locally on Apple Silicon MPS (default: fast 4-step sdxl-turbo)."""
        import huggingface_hub
        import numpy as np
        import torch
        import transformers
        import transformers.utils as tu
        from PIL import Image, ImageFilter, ImageStat

        # Compat shims for diffusers 0.29.x running alongside transformers 5.2+ / huggingface_hub 1.x
        for attr, val in (("FLAX_WEIGHTS_NAME", "flax_model.msgpack"), ("ONNX_WEIGHTS_NAME", "model.onnx"), ("WEIGHTS_NAME", "pytorch_model.bin")):
            if not hasattr(tu, attr):
                setattr(tu, attr, val)
        if not hasattr(huggingface_hub, "cached_download"):
            huggingface_hub.cached_download = huggingface_hub.hf_hub_download
        if not hasattr(transformers, "CLIPFeatureExtractor") and hasattr(transformers, "CLIPImageProcessor"):
            transformers.CLIPFeatureExtractor = transformers.CLIPImageProcessor

        from diffusers import DPMSolverMultistepScheduler, StableDiffusionPipeline, StableDiffusionXLPipeline
        from transformers import AutoImageProcessor, DPTForDepthEstimation

        out_color_png.parent.mkdir(parents=True, exist_ok=True)
        out_depth_png.parent.mkdir(parents=True, exist_ok=True)

        device = "mps" if torch.backends.mps.is_available() else ("cuda" if torch.cuda.is_available() else "cpu")
        t_ai_0 = time.time()
        is_turbo = "turbo" in (model_choice or "").lower() or "sdxl" in (model_choice or "").lower()
        eff_steps = int(steps) if steps is not None else (4 if is_turbo else 20)

        if type(self)._sd_pipe is None or type(self)._sd_model_id != model_choice:
            if is_turbo:
                dtype = torch.float16 if device in ("mps", "cuda") else torch.float32
                pipe = StableDiffusionXLPipeline.from_pretrained(
                    model_choice,
                    torch_dtype=dtype,
                    variant="fp16" if dtype == torch.float16 else None,
                    local_files_only=True,
                )
                pipe = pipe.to(device)
                if device == "mps" and hasattr(pipe, "upcast_vae"):
                    pipe.upcast_vae()
            else:
                dtype = torch.float16 if device == "cuda" else torch.float32
                pipe = StableDiffusionPipeline.from_pretrained(
                    model_choice,
                    torch_dtype=dtype,
                    safety_checker=None,
                    feature_extractor=None,
                    requires_safety_checker=False,
                    local_files_only=True,
                )
                try:
                    pipe.scheduler = DPMSolverMultistepScheduler.from_config(
                        pipe.scheduler.config,
                        algorithm_type="dpmsolver++",
                        use_karras_sigmas=True,
                        final_sigmas_type="sigma_min",
                    )
                except Exception:
                    pass
                pipe = pipe.to(device)
            if hasattr(pipe, "enable_attention_slicing"):
                pipe.enable_attention_slicing()
            type(self)._sd_pipe = pipe
            type(self)._sd_model_id = model_choice

        pipe = type(self)._sd_pipe
        gen = torch.Generator(device="cpu").manual_seed(int(seed))
        gen_w, gen_h = (512, 896) if is_turbo else (576, 1024)

        img_out = pipe(
            prompt=prompt,
            negative_prompt=None if is_turbo else negative_prompt,
            width=gen_w,
            height=gen_h,
            num_inference_steps=eff_steps,
            guidance_scale=0.0 if is_turbo else 7.5,
            generator=gen,
        ).images[0]

        stat = ImageStat.Stat(img_out.convert("RGB"))
        avg_std = sum(v ** 0.5 for v in stat.var) / 3.0
        if avg_std < 3.0:
            logger.warning("[BLENDER-2.5D] Float16 produced near-blank image, retrying float32...")
            pipe = pipe.to(device=device, dtype=torch.float32)
            type(self)._sd_pipe = pipe
            gen2 = torch.Generator(device="cpu").manual_seed(int(seed))
            img_out = pipe(
                prompt=prompt,
                negative_prompt=None if is_turbo else negative_prompt,
                width=gen_w,
                height=gen_h,
                num_inference_steps=eff_steps,
                guidance_scale=0.0 if is_turbo else 7.5,
                generator=gen2,
            ).images[0]

        final_color = img_out.convert("RGB").resize((1080, 1920), Image.Resampling.LANCZOS)
        final_color.save(out_color_png, format="PNG")
        ai_sec = round(time.time() - t_ai_0, 2)

        # Depth map estimation via cached Intel/dpt-hybrid-midas
        t_dep_0 = time.time()
        if type(self)._midas_proc is None or type(self)._midas_model is None:
            midas_id = "Intel/dpt-hybrid-midas"
            type(self)._midas_proc = AutoImageProcessor.from_pretrained(midas_id, local_files_only=True)
            m_model = DPTForDepthEstimation.from_pretrained(midas_id, local_files_only=True).to(device)
            m_model.eval()
            type(self)._midas_model = m_model

        inputs = type(self)._midas_proc(images=final_color, return_tensors="pt").to(device)
        with torch.no_grad():
            pred = type(self)._midas_model(**inputs).predicted_depth
        pred_interp = torch.nn.functional.interpolate(
            pred.unsqueeze(1),
            size=(1920, 1080),
            mode="bicubic",
            align_corners=False,
        ).squeeze().cpu().numpy()

        d_min, d_max = float(pred_interp.min()), float(pred_interp.max())
        norm = (pred_interp - d_min) / max(1e-5, d_max - d_min)
        depth_u8 = (norm * 255.0).clip(0, 255).astype(np.uint8)
        depth_img = Image.fromarray(depth_u8, mode="L").filter(ImageFilter.GaussianBlur(radius=4))
        depth_img.save(out_depth_png, format="PNG")
        depth_sec = round(time.time() - t_dep_0, 2)

        return {
            "color_png": str(out_color_png),
            "depth_png": str(out_depth_png),
            "ai_sec": ai_sec,
            "depth_sec": depth_sec,
            "device": device,
        }

    def render_hybrid_25d_scene(
        self,
        prompt: str,
        out_mp4: Path,
        width: int = 1080,
        height: int = 1920,
        fps: int = 30,
        duration_sec: float = 5.0,
        seed: int = 42,
        samples: int = 20,
        displace_strength: float = 1.15,
        timeout_sec: int = 360,
    ) -> Dict[str, Any]:
        """Generates a local AI illustration + MiDaS depth map and animates true 3D camera parallax in Blender."""
        if not self.blender_bin:
            raise RuntimeError("Blender çalıştırılabilir dosyası bulunamadı.")

        total_frames = max(2, int(round(float(duration_sec) * int(fps))))
        t_start = time.time()
        out_mp4 = Path(out_mp4)
        out_mp4.parent.mkdir(parents=True, exist_ok=True)

        color_png = out_mp4.parent / f"{out_mp4.stem}_color.png"
        depth_png = out_mp4.parent / f"{out_mp4.stem}_depth.png"
        gen_info = self.generate_local_illustration_and_depth(
            prompt=prompt,
            out_color_png=color_png,
            out_depth_png=depth_png,
            seed=seed,
        )

        t_blend_0 = time.time()
        with tempfile.TemporaryDirectory(prefix="blender_25d_") as tmp:
            tmp_dir = Path(tmp)
            frames_dir = tmp_dir / "frames"
            frames_dir.mkdir(parents=True, exist_ok=True)
            script_path = tmp_dir / "run_25d.py"

            wrapper = textwrap.dedent(
                f"""\
                import sys
                sys.path.insert(0, {json_repr(str(BLENDER_SCRIPTS_DIR))})
                import bpy
                import story_studio_lib as studio

                studio.build_hybrid_25d_scene(
                    color_img_path={json_repr(str(color_png))},
                    depth_img_path={json_repr(str(depth_png))},
                    out_dir={json_repr(str(frames_dir))},
                    width={int(width)},
                    height={int(height)},
                    fps={int(fps)},
                    frames={int(total_frames)},
                    samples={int(samples)},
                    displace_strength={float(displace_strength)},
                )
                bpy.ops.render.render(animation=True)
                """
            )
            script_path.write_text(wrapper, encoding="utf-8")

            cmd = [self.blender_bin, "--background", "--factory-startup", "--python-exit-code", "1", "--python", str(script_path)]
            res = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout_sec)
            if res.returncode != 0:
                raise RuntimeError(f"Blender 2.5D render başarısız (kod {res.returncode}): {(res.stderr or res.stdout)[-800:]}")

            rendered = sorted(frames_dir.glob("frame_*.png"))
            if len(rendered) < 2:
                raise RuntimeError(f"Blender 2.5D kare çıktısı üretilemedi: {(res.stdout or '')[-500:]}")

            blender_sec = round(time.time() - t_blend_0, 2)
            _encode_frames_to_mp4(frames_dir, out_mp4, fps=fps)

        return {
            "mode": "hybrid_25d_blender",
            "video_path": str(out_mp4),
            "color_png": str(color_png),
            "depth_png": str(depth_png),
            "frames": len(rendered),
            "width": width,
            "height": height,
            "fps": fps,
            "duration_sec": round(len(rendered) / float(fps), 2),
            "ai_sec": gen_info["ai_sec"],
            "depth_sec": gen_info["depth_sec"],
            "blender_sec": blender_sec,
            "total_sec": round(time.time() - t_start, 2),
        }

    def forge_channel_host(
        self,
        channel_id: str,
        host_cfg: Dict[str, Any],
        timeout_sec: int = 180,
    ) -> Dict[str, Any]:
        """Forges persistent 3D host .blend + 900x900 studio preview PNG under assets/story_hosts/{channel_id}/."""
        if not self.blender_bin:
            raise RuntimeError("Blender çalıştırılabilir dosyası bulunamadı.")

        safe_cid = re.sub(r"[^a-zA-Z0-9_-]", "_", (channel_id or "default").strip()) or "default"
        host_dir = BASE_DIR / "assets" / "story_hosts" / safe_cid
        host_dir.mkdir(parents=True, exist_ok=True)
        out_blend = host_dir / "host.blend"
        out_preview = host_dir / "preview.png"
        meta_path = host_dir / "host_meta.json"

        cfg = dict(host_cfg or {})
        src_type = str(cfg.get("source_type") or "archetype").strip().lower()
        custom_bpy = (cfg.get("custom_bpy_code") or "").strip()
        if src_type == "gemini_bpy" and custom_bpy:
            ok, reason = validate_blender_code(custom_bpy)
            if not ok:
                raise ValueError(reason)

        t0 = time.time()
        with tempfile.TemporaryDirectory(prefix="blender_forge_") as tmp:
            script_path = Path(tmp) / "forge_host.py"
            cfg_json = json.dumps(cfg, ensure_ascii=False)

            if src_type == "gemini_bpy" and custom_bpy:
                script_src = textwrap.dedent(
                    f"""\
                    import json, sys, math
                    sys.path.insert(0, {json_repr(str(BLENDER_SCRIPTS_DIR))})
                    import bpy
                    from mathutils import Euler
                    import story_studio_lib as studio

                    host_cfg = json.loads({json_repr(cfg_json)})
                    OUT_BLEND = {json_repr(str(out_blend))}
                    OUT_PREVIEW = {json_repr(str(out_preview))}

                    studio.clear_scene()
                    scene = bpy.context.scene
                    scene.render.engine = studio.pick_render_engine(scene)
                    scene.render.resolution_x = 900
                    scene.render.resolution_y = 900
                    scene.render.resolution_percentage = 100
                    scene.render.filepath = OUT_PREVIEW
                    scene.render.image_settings.file_format = "PNG"
                    studio.create_story_environment(host_cfg.get("studio_env") or "fireplace_library", frames=10)
                    """
                ) + "\n" + custom_bpy + "\n" + textwrap.dedent(
                    """\
                    if bpy.context.scene.camera is None:
                        studio.setup_cinematic_camera(
                            start_pos=(0.35, -3.1, 1.42),
                            end_pos=(0.35, -3.1, 1.42),
                            target_start=(0.0, 0.4, 1.24),
                            focal_length=42.0,
                            fstop=2.4,
                            frames=10,
                        )
                    bpy.context.scene.frame_set(1)
                    bpy.ops.wm.save_as_mainfile(filepath=OUT_BLEND)
                    bpy.ops.render.render(write_still=True)
                    """
                )
            else:
                script_src = textwrap.dedent(
                    f"""\
                    import json, sys
                    sys.path.insert(0, {json_repr(str(BLENDER_SCRIPTS_DIR))})
                    import story_studio_lib as studio

                    host_cfg = json.loads({json_repr(cfg_json)})
                    studio.build_host_forge_preview(
                        host_cfg=host_cfg,
                        out_blend={json_repr(str(out_blend))},
                        out_preview_png={json_repr(str(out_preview))},
                    )
                    """
                )

            script_path.write_text(script_src, encoding="utf-8")
            cmd = [self.blender_bin, "--background", "--factory-startup", "--python-exit-code", "1", "--python", str(script_path)]
            res = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout_sec)
            if res.returncode != 0:
                raise RuntimeError(f"Blender 3D sunucu oluşturma başarısız (kod {res.returncode}): {(res.stderr or res.stdout)[-800:]}")

        if not out_preview.exists() or out_preview.stat().st_size < 1000:
            raise RuntimeError("Blender 3D sunucu önizleme PNG oluşturulamadı.")

        forged_meta = {
            "channel_id": safe_cid,
            "blend_path": str(out_blend),
            "preview_path": str(out_preview),
            "host": cfg,
            "forge_sec": round(time.time() - t0, 2),
        }
        meta_path.write_text(json.dumps(forged_meta, ensure_ascii=False, indent=2), encoding="utf-8")
        return {
            **forged_meta,
            "preview_url": f"/api/channels/{safe_cid}/story-host/preview?t={int(time.time())}",
        }

    def _render_presentation_pass(
        self,
        host_cfg: Dict[str, Any],
        story_env: str,
        presentation_mode: str,
        out_mp4: Path,
        width: int,
        height: int,
        fps: int,
        frames: int,
        samples: int,
        amplitude_curve: Optional[List[float]],
        phase: str,
        is_pip: bool,
        timeout_sec: int,
        camera_variant: int = 0,
    ) -> int:
        with tempfile.TemporaryDirectory(prefix=f"blender_{phase}_") as tmp:
            tmp_dir = Path(tmp)
            frames_dir = tmp_dir / "frames"
            frames_dir.mkdir(parents=True, exist_ok=True)
            script_path = tmp_dir / "render_pass.py"
            amp_slice = list((amplitude_curve or [])[:frames])

            script_src = textwrap.dedent(
                f"""\
                import json, sys
                sys.path.insert(0, {json_repr(str(BLENDER_SCRIPTS_DIR))})
                import bpy
                import story_studio_lib as studio

                studio.build_story_presentation_scene(
                    host_cfg=json.loads({json_repr(json.dumps(host_cfg, ensure_ascii=False))}),
                    story_env={json_repr(str(story_env))},
                    presentation_mode={json_repr(str(presentation_mode))},
                    out_dir={json_repr(str(frames_dir))},
                    width={int(width)},
                    height={int(height)},
                    fps={int(fps)},
                    frames={int(frames)},
                    samples={int(samples)},
                    amplitude_curve=json.loads({json_repr(json.dumps(amp_slice))}),
                    phase={json_repr(str(phase))},
                    is_pip={repr(bool(is_pip))},
                    camera_variant={int(camera_variant)},
                )
                bpy.ops.render.render(animation=True)
                """
            )
            script_path.write_text(script_src, encoding="utf-8")
            cmd = [self.blender_bin, "--background", "--factory-startup", "--python-exit-code", "1", "--python", str(script_path)]
            res = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout_sec)
            if res.returncode != 0:
                raise RuntimeError(f"Blender sunucu sahne render ({phase}) başarısız: {(res.stderr or res.stdout)[-800:]}")

            rendered = sorted(frames_dir.glob("frame_*.png"))
            if len(rendered) < 2:
                raise RuntimeError(f"Blender ({phase}) kare çıktısı yetersiz: {len(rendered)}")
            _encode_frames_to_mp4(frames_dir, out_mp4, fps=fps)
            return len(rendered)

    def render_story_episode_blender(
        self,
        channel_id: str,
        story_profile: Dict[str, Any],
        duration_sec: float,
        out_dir: Path,
        amplitude_curve: Optional[List[float]] = None,
        blender_code: Optional[str] = None,
        story_env: Optional[str] = None,
        width: int = 1080,
        height: int = 1920,
        timeout_sec: int = 420,
    ) -> Dict[str, Any]:
        """Renders channel 3D host + story episode MP4s according to the channel story_profile."""
        if not self.blender_bin:
            raise RuntimeError("Blender çalıştırılabilir dosyası bulunamadı.")

        t0 = time.time()
        out_path = Path(out_dir)
        out_path.mkdir(parents=True, exist_ok=True)

        profile = dict(story_profile or {})
        host_cfg = dict(profile.get("host") or {})
        pres_mode = str(profile.get("presentation_mode") or "host_bookends").strip().lower()
        if pres_mode not in ("host_bookends", "corner_pip", "in_scene_guide"):
            pres_mode = "host_bookends"

        env_name = str(story_env or host_cfg.get("studio_env") or "cobblestone_alley").strip()
        fps = max(12, min(60, int(profile.get("render_fps") or 24)))
        samples = max(4, min(64, int(profile.get("render_samples") or 12)))
        audio_reactive = bool(profile.get("audio_reactive_host", True))
        amp = list(amplitude_curve or []) if audio_reactive else []
        dur = max(3.0, float(duration_sec or 10.0))

        custom_code_ok = False
        if blender_code and blender_code.strip():
            custom_code_ok, _ = validate_blender_code(blender_code)

        scene_videos: List[str] = []
        scene_durations: List[float] = []
        host_pip_video: Optional[str] = None

        if pres_mode == "host_bookends":
            if dur >= 14.0:
                opener_sec = 3.0
                closer_sec = 2.6
                opener_frames = max(24, int(round(opener_sec * fps)))
                rem_sec = max(4.0, dur - opener_sec - closer_sec + 0.4)
                opener_mp4 = out_path / "story_host_opener.mp4"

                self._render_presentation_pass(
                    host_cfg=host_cfg,
                    story_env=env_name,
                    presentation_mode=pres_mode,
                    out_mp4=opener_mp4,
                    width=width,
                    height=height,
                    fps=fps,
                    frames=opener_frames,
                    samples=samples,
                    amplitude_curve=amp,
                    phase="opener",
                    is_pip=False,
                    timeout_sec=timeout_sec,
                )

                if custom_code_ok and blender_code:
                    story_mp4 = out_path / "story_world_main.mp4"
                    self.render_blender_3d_code(
                        bpy_code=blender_code,
                        out_mp4=story_mp4,
                        width=width,
                        height=height,
                        fps=fps,
                        duration_sec=round(rem_sec, 2),
                        samples=samples,
                        timeout_sec=timeout_sec,
                    )
                    scene_videos = [str(opener_mp4), str(story_mp4), str(opener_mp4)]
                    scene_durations = [opener_sec, round(rem_sec, 2), closer_sec]
                else:
                    part1_sec = round(rem_sec * 0.52, 2)
                    part2_sec = round(rem_sec - part1_sec + 0.25, 2)
                    part1_frames = max(24, int(round(part1_sec * fps)))
                    part2_frames = max(24, int(round(part2_sec * fps)))
                    part1_mp4 = out_path / "story_world_part1.mp4"
                    part2_mp4 = out_path / "story_world_part2.mp4"

                    self._render_presentation_pass(
                        host_cfg=host_cfg,
                        story_env=env_name,
                        presentation_mode=pres_mode,
                        out_mp4=part1_mp4,
                        width=width,
                        height=height,
                        fps=fps,
                        frames=part1_frames,
                        samples=samples,
                        amplitude_curve=amp[opener_frames:],
                        phase="story",
                        is_pip=False,
                        timeout_sec=timeout_sec,
                        camera_variant=0,
                    )
                    self._render_presentation_pass(
                        host_cfg=host_cfg,
                        story_env=env_name,
                        presentation_mode=pres_mode,
                        out_mp4=part2_mp4,
                        width=width,
                        height=height,
                        fps=fps,
                        frames=part2_frames,
                        samples=samples,
                        amplitude_curve=amp[opener_frames + part1_frames:],
                        phase="story",
                        is_pip=False,
                        timeout_sec=timeout_sec,
                        camera_variant=1,
                    )
                    scene_videos = [str(opener_mp4), str(part1_mp4), str(part2_mp4), str(opener_mp4)]
                    scene_durations = [opener_sec, part1_sec, part2_sec, closer_sec]
            else:
                opener_sec = round(min(3.2, max(1.8, dur * 0.28)), 2)
                opener_frames = max(24, int(round(opener_sec * fps)))
                story_sec = round(max(3.0, dur - opener_sec + 0.4), 2)
                story_frames = max(24, int(round(story_sec * fps)))

                opener_mp4 = out_path / "story_host_opener.mp4"
                story_mp4 = out_path / "story_world_main.mp4"

                self._render_presentation_pass(
                    host_cfg=host_cfg,
                    story_env=env_name,
                    presentation_mode=pres_mode,
                    out_mp4=opener_mp4,
                    width=width,
                    height=height,
                    fps=fps,
                    frames=opener_frames,
                    samples=samples,
                    amplitude_curve=amp,
                    phase="opener",
                    is_pip=False,
                    timeout_sec=timeout_sec,
                )

                if custom_code_ok and blender_code:
                    self.render_blender_3d_code(
                        bpy_code=blender_code,
                        out_mp4=story_mp4,
                        width=width,
                        height=height,
                        fps=fps,
                        duration_sec=story_sec,
                        samples=samples,
                        timeout_sec=timeout_sec,
                    )
                else:
                    self._render_presentation_pass(
                        host_cfg=host_cfg,
                        story_env=env_name,
                        presentation_mode=pres_mode,
                        out_mp4=story_mp4,
                        width=width,
                        height=height,
                        fps=fps,
                        frames=story_frames,
                        samples=samples,
                        amplitude_curve=amp[opener_frames:],
                        phase="story",
                        is_pip=False,
                        timeout_sec=timeout_sec,
                    )
                scene_videos = [str(opener_mp4), str(story_mp4)]
                scene_durations = [opener_sec, story_sec]

        elif pres_mode == "corner_pip":
            story_sec = round(dur + 0.35, 2)
            story_frames = max(24, int(round(story_sec * fps)))
            pip_sec = round(min(4.0, dur), 2)
            pip_frames = max(24, int(round(pip_sec * fps)))

            story_mp4 = out_path / "story_world_main.mp4"
            pip_mp4 = out_path / "story_host_pip.mp4"

            if custom_code_ok and blender_code:
                self.render_blender_3d_code(
                    bpy_code=blender_code,
                    out_mp4=story_mp4,
                    width=width,
                    height=height,
                    fps=fps,
                    duration_sec=story_sec,
                    samples=samples,
                    timeout_sec=timeout_sec,
                )
            else:
                self._render_presentation_pass(
                    host_cfg=host_cfg,
                    story_env=env_name,
                    presentation_mode=pres_mode,
                    out_mp4=story_mp4,
                    width=width,
                    height=height,
                    fps=fps,
                    frames=story_frames,
                    samples=samples,
                    amplitude_curve=amp,
                    phase="story",
                    is_pip=False,
                    timeout_sec=timeout_sec,
                )

            self._render_presentation_pass(
                host_cfg=host_cfg,
                story_env=env_name,
                presentation_mode=pres_mode,
                out_mp4=pip_mp4,
                width=540,
                height=540,
                fps=fps,
                frames=pip_frames,
                samples=samples,
                amplitude_curve=amp[:pip_frames],
                phase="pip",
                is_pip=True,
                timeout_sec=timeout_sec,
            )
            scene_videos = [str(story_mp4)]
            scene_durations = [story_sec]
            host_pip_video = str(pip_mp4)

        else:  # in_scene_guide
            story_sec = round(dur + 0.35, 2)
            total_frames = max(24, int(round(story_sec * fps)))
            guided_mp4 = out_path / "story_in_scene_guide.mp4"
            self._render_presentation_pass(
                host_cfg=host_cfg,
                story_env=env_name,
                presentation_mode="in_scene_guide",
                out_mp4=guided_mp4,
                width=width,
                height=height,
                fps=fps,
                frames=total_frames,
                samples=samples,
                amplitude_curve=amp,
                phase="story",
                is_pip=False,
                timeout_sec=timeout_sec,
            )
            scene_videos = [str(guided_mp4)]
            scene_durations = [story_sec]

        return {
            "channel_id": channel_id,
            "presentation_mode": pres_mode,
            "scene_videos": scene_videos,
            "scene_durations": scene_durations,
            "host_pip_video": host_pip_video,
            "render_fps": fps,
            "total_sec": round(time.time() - t0, 2),
        }


def json_repr(val: str) -> str:
    return repr(str(val))
