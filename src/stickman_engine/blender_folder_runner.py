"""Headless Blender 3D project detection and execution engine for Klasörden Stickman & 3D Video."""

from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import uuid
from pathlib import Path, PurePosixPath
from typing import Any, Callable

try:
    from src.stickman_engine.blender_character_forge import detect_blender_binary
except ImportError:
    from stickman_engine.blender_character_forge import detect_blender_binary

_VERSION_CACHE: dict[str, str | None] = {}

BLENDER_SCRIPT_PRIORITY = (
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


def _natural_key(name: str) -> list[Any]:
    return [int(p) if p.isdigit() else p.casefold() for p in re.split(r"(\d+)", name)]


def get_blender_version(blender_bin: str | None = None) -> str | None:
    """Yerel Blender ikilisinin sürüm dizesini döner (ör. 'Blender 5.0.1')."""
    bin_path = blender_bin or detect_blender_binary()
    if not bin_path:
        return None
    if bin_path in _VERSION_CACHE:
        return _VERSION_CACHE[bin_path]
    try:
        res = subprocess.run(
            [bin_path, "--version"],
            capture_output=True,
            text=True,
            timeout=8,
            check=False,
        )
        first = (res.stdout or res.stderr or "").strip().splitlines()
        ver = first[0].strip() if first else None
    except Exception:
        ver = None
    _VERSION_CACHE[bin_path] = ver
    return ver


def is_remotion_project_dir(root: Path) -> bool:
    """Klasörün geçerli bir Remotion projesi olup olmadığını denetler."""
    return (
        (root / "package.json").is_file()
        and (root / "src" / "Root.tsx").is_file()
        and (root / "src" / "index.ts").is_file()
    )


def resolve_safe_project_relpath(root: Path, rel_path: str) -> Path:
    """Proje içindeki göreli yolu path traversal ve symlink'lere karşı doğrular."""
    if not isinstance(rel_path, str):
        raise ValueError("Blender dosya yolu metin olmalıdır.")
    cleaned = rel_path.strip().replace("\\", "/").lstrip("/")
    if not cleaned:
        raise ValueError("Blender dosya yolu boş olamaz.")
    pure = PurePosixPath(cleaned)
    if pure.is_absolute() or ".." in pure.parts or any(p in ("", ".", "..") for p in pure.parts):
        raise ValueError(f"Güvensiz Blender dosya yolu reddedildi: {rel_path}")
    root_resolved = root.resolve()
    candidate = (root_resolved / Path(*pure.parts))
    if candidate.is_symlink():
        raise ValueError(f"Blender projesinde sembolik bağlantı kullanılamaz: {rel_path}")
    resolved = candidate.resolve()
    if not resolved.is_relative_to(root_resolved) or resolved == root_resolved:
        raise ValueError(f"Blender dosya yolu proje dışına çıkamaz: {rel_path}")
    # Ara dizinlerde de symlink olmamalı
    curr = candidate.parent
    while curr != root and curr != curr.parent:
        if curr.is_symlink():
            raise ValueError(f"Blender projesinde sembolik dizin kullanılamaz: {rel_path}")
        curr = curr.parent
    return resolved


def _read_json_if_dict(path: Path) -> dict[str, Any] | None:
    if not path.is_file():
        return None
    try:
        parsed = json.loads(path.read_text(encoding="utf-8"))
        return parsed if isinstance(parsed, dict) else None
    except Exception:
        return None


def _script_priority_key(path: Path, root: Path) -> tuple[int, list[Any]]:
    name = path.name.lower()
    if name in BLENDER_SCRIPT_PRIORITY:
        idx = BLENDER_SCRIPT_PRIORITY.index(name)
    elif name.startswith("setup"):
        idx = 2
    elif name.startswith("anim"):
        idx = 4
    elif name.startswith("render"):
        idx = 7
    else:
        idx = 50
    return (idx, _natural_key(path.relative_to(root).as_posix()))


def _looks_like_bpy_script(path: Path) -> bool:
    try:
        text = path.read_text(encoding="utf-8", errors="ignore")[:8192]
    except OSError:
        return False
    return bool(re.search(r"^\s*(import\s+bpy\b|from\s+bpy\b)", text, re.MULTILINE))


def _find_first_blend_file(project_dir: Path) -> str | None:
    candidates: list[Path] = []
    blender_dir = project_dir / "blender"
    if blender_dir.is_dir():
        candidates.extend(sorted(blender_dir.glob("*.blend"), key=lambda p: _natural_key(p.name)))
    candidates.extend(sorted(project_dir.glob("*.blend"), key=lambda p: _natural_key(p.name)))
    for c in candidates:
        if not c.is_symlink() and c.is_file():
            try:
                resolved = resolve_safe_project_relpath(project_dir, c.relative_to(project_dir).as_posix())
                return resolved.relative_to(project_dir.resolve()).as_posix()
            except ValueError:
                continue
    return None


def _int_or_default(val: Any, default: int, lo: int, hi: int) -> int:
    try:
        parsed = int(round(float(val)))
        return parsed if lo <= parsed <= hi else default
    except (TypeError, ValueError):
        return default


def detect_blender_spec(project_dir: Path) -> dict[str, Any] | None:
    """
    Klasörde Blender yönlendirmesi varsa yapılandırmayı döner; yoksa None.
    Desteklenen kaynaklar: blender_manifest.json > timeline.json direktifleri > blender/*.py konvansiyonu.
    """
    root = Path(project_dir)
    if not root.is_dir():
        return None

    has_remotion = is_remotion_project_dir(root)
    wan_manifest = _read_json_if_dict(root / "wan_manifest.json")
    if wan_manifest is not None:
        return {
            "mode": "standalone",
            "source": "wan_i2v",
            "render_engine": "wan_i2v",
            "is_wan_i2v": True,
            "scripts": [],
            "blend_file": None,
            "audio_script": None,
            "output_video": None,
            "frames_dir": "out/frames",
            "wan_manifest": "wan_manifest.json",
            "fps": _int_or_default(wan_manifest.get("fps"), 24, 1, 60),
            "width": _int_or_default(wan_manifest.get("output_width"), 1080, 64, 4320),
            "height": _int_or_default(wan_manifest.get("output_height"), 1920, 64, 4320),
            "timeout_seconds": _int_or_default(wan_manifest.get("timeout_seconds"), 3600, 60, 7200),
            "has_remotion": has_remotion,
        }

    timeline_data = (
        _read_json_if_dict(root / "src" / "timeline.json")
        or _read_json_if_dict(root / "timeline.json")
        or {}
    )
    manifest = _read_json_if_dict(root / "blender_manifest.json")

    scripts: list[str] = []
    blend_file: str | None = None
    audio_script: str | None = None
    output_video: str | None = None
    frames_dir: str | None = None
    explicit_mode: str | None = None
    source_kind = ""

    fps = _int_or_default(timeline_data.get("fps"), 30, 1, 120)
    width = _int_or_default(timeline_data.get("width"), 1080, 64, 7680)
    height = _int_or_default(timeline_data.get("height"), 1920, 64, 4320)
    timeout_seconds = 3600

    if manifest is not None:
        source_kind = "manifest"
        raw_scripts = manifest.get("scripts")
        if raw_scripts is None and manifest.get("script"):
            raw_scripts = [manifest.get("script")]
        if isinstance(raw_scripts, str):
            raw_scripts = [raw_scripts]
        if isinstance(raw_scripts, list):
            for rel in raw_scripts:
                if isinstance(rel, str) and rel.strip():
                    resolved = resolve_safe_project_relpath(root, rel)
                    scripts.append(resolved.relative_to(root.resolve()).as_posix())
        if manifest.get("blend_file"):
            resolved_b = resolve_safe_project_relpath(root, str(manifest["blend_file"]))
            blend_file = resolved_b.relative_to(root.resolve()).as_posix()
        if manifest.get("audio_script"):
            resolved_a = resolve_safe_project_relpath(root, str(manifest["audio_script"]))
            audio_script = resolved_a.relative_to(root.resolve()).as_posix()
        if manifest.get("output_video"):
            resolved_o = resolve_safe_project_relpath(root, str(manifest["output_video"]))
            output_video = resolved_o.relative_to(root.resolve()).as_posix()
        if manifest.get("frames_dir"):
            resolved_f = resolve_safe_project_relpath(root, str(manifest["frames_dir"]))
            frames_dir = resolved_f.relative_to(root.resolve()).as_posix()
        fps = _int_or_default(manifest.get("fps"), fps, 1, 120)
        width = _int_or_default(manifest.get("width"), width, 64, 7680)
        height = _int_or_default(manifest.get("height"), height, 64, 4320)
        timeout_seconds = _int_or_default(manifest.get("timeout_seconds"), 3600, 30, 7200)
        raw_m = str(manifest.get("mode") or "").strip().lower()
        if raw_m in ("standalone", "hybrid"):
            explicit_mode = raw_m

    render_mode_tl = str(
        timeline_data.get("renderMode") or timeline_data.get("render_mode") or ""
    ).strip().lower()
    tl_has_directive = (
        render_mode_tl in ("blender", "blender_hybrid", "blender_remotion")
        or bool(timeline_data.get("blenderScript"))
        or bool(timeline_data.get("blenderScripts"))
        or any(
            isinstance(sc, dict) and bool(sc.get("blenderScript"))
            for sc in (timeline_data.get("scenes") or [])
        )
    )
    if not scripts and tl_has_directive:
        source_kind = source_kind or "timeline"
        cand_list: list[str] = []
        if isinstance(timeline_data.get("blenderScripts"), list):
            cand_list.extend(str(x) for x in timeline_data["blenderScripts"] if x)
        if timeline_data.get("blenderScript"):
            cand_list.append(str(timeline_data["blenderScript"]))
        for sc in timeline_data.get("scenes") or []:
            if isinstance(sc, dict) and sc.get("blenderScript"):
                cand_list.append(str(sc["blenderScript"]))
        seen_tl: set[str] = set()
        for rel in cand_list:
            resolved = resolve_safe_project_relpath(root, rel)
            norm_rel = resolved.relative_to(root.resolve()).as_posix()
            if norm_rel not in seen_tl:
                seen_tl.add(norm_rel)
                scripts.append(norm_rel)
        if not blend_file and timeline_data.get("blendFile"):
            resolved_b = resolve_safe_project_relpath(root, str(timeline_data["blendFile"]))
            blend_file = resolved_b.relative_to(root.resolve()).as_posix()

    if not scripts:
        discovered: list[Path] = []
        blender_dir = root / "blender"
        if blender_dir.is_dir() and not blender_dir.is_symlink():
            for p in blender_dir.glob("*.py"):
                if not p.is_symlink() and not p.name.startswith("_"):
                    discovered.append(p)
        for fixed in ("scripts/render_blender.py", "scripts/blender_render.py", "render_blender.py"):
            cand = root / fixed
            if cand.is_file() and not cand.is_symlink() and cand not in discovered:
                discovered.append(cand)
        if not discovered:
            for p in root.glob("*.py"):
                if not p.is_symlink() and not p.name.startswith("_") and _looks_like_bpy_script(p):
                    discovered.append(p)
        if discovered:
            source_kind = source_kind or "convention"
            discovered.sort(key=lambda p: _script_priority_key(p, root))
            for p in discovered:
                resolved = resolve_safe_project_relpath(root, p.relative_to(root).as_posix())
                scripts.append(resolved.relative_to(root.resolve()).as_posix())

    if not blend_file:
        blend_file = _find_first_blend_file(root)
        if blend_file and not source_kind:
            source_kind = "convention"

    if not scripts and not blend_file and not (manifest or tl_has_directive):
        return None

    if explicit_mode:
        mode = explicit_mode
    elif has_remotion:
        mode = "hybrid"
    else:
        mode = "standalone"

    if mode == "hybrid" and not has_remotion:
        mode = "standalone"

    return {
        "mode": mode,
        "render_engine": "blender_remotion" if mode == "hybrid" else "blender",
        "scripts": scripts,
        "blend_file": blend_file,
        "audio_script": audio_script,
        "output_video": output_video,
        "frames_dir": frames_dir,
        "fps": fps,
        "width": width,
        "height": height,
        "timeout_seconds": timeout_seconds,
        "source": source_kind or "convention",
    }


def _write_compat_bootstrap(wrapper_dir: Path) -> Path:
    """Blender 5.0.1 motor, compositor, fcurve ve medya türü uyumluluğu ile çıkış kodu sağlayan runner betiği."""
    bootstrap = wrapper_dir / "_studio_blender_exec.py"
    code = r'''import re
import sys
import traceback
from pathlib import Path
import bpy

def _available_engines():
    try:
        return {e.identifier for e in bpy.types.RenderSettings.bl_rna.properties["engine"].enum_items}
    except Exception:
        return set()

def _needs_video_media_type():
    try:
        return "media_type" in bpy.types.ImageFormatSettings.bl_rna.properties
    except Exception:
        return False

def _install_blender5_compat():
    # 1. Scene.node_tree + CompositorNodeComposite shim for Blender 5.0+
    scene_props = bpy.types.Scene.bl_rna.properties
    if "node_tree" not in scene_props and "compositing_node_group" in scene_props:
        class _CompatNodesProxy:
            def __init__(self, group):
                self._group = group

            def new(self, node_type):
                if node_type == "CompositorNodeComposite" and not hasattr(bpy.types, "CompositorNodeComposite"):
                    iface = self._group.interface
                    has_image = any(
                        getattr(it, "item_type", "") == "SOCKET"
                        and getattr(it, "in_out", "") == "OUTPUT"
                        and getattr(it, "name", "") == "Image"
                        for it in iface.items_tree
                    )
                    if not has_image:
                        iface.new_socket(name="Image", in_out="OUTPUT", socket_type="NodeSocketColor")
                    return self._group.nodes.new("NodeGroupOutput")
                return self._group.nodes.new(node_type)

            def __getattr__(self, name):
                return getattr(self._group.nodes, name)

            def __iter__(self):
                return iter(self._group.nodes)

            def __len__(self):
                return len(self._group.nodes)

            def __getitem__(self, key):
                return self._group.nodes[key]

        class _CompatNodeTreeProxy:
            def __init__(self, scene):
                self._scene = scene
                group = scene.compositing_node_group
                if group is None:
                    group = bpy.data.node_groups.new("StudioCompositor", "CompositorNodeTree")
                    scene.compositing_node_group = group
                self._group = group

            @property
            def nodes(self):
                return _CompatNodesProxy(self._group)

            def __getattr__(self, name):
                return getattr(self._group, name)

        bpy.types.Scene.node_tree = property(lambda self: _CompatNodeTreeProxy(self))

    # 2. CompositorNodeGlare legacy attributes shim for Blender 5.0+
    glare_cls = getattr(bpy.types, "CompositorNodeGlare", None)
    if glare_cls is not None and "glare_type" not in glare_cls.bl_rna.properties:
        _GLARE_TYPES = {
            "FOG_GLOW": "Fog Glow",
            "BLOOM": "Bloom",
            "GHOSTS": "Ghosts",
            "STREAKS": "Streaks",
            "SIMPLE_STAR": "Simple Star",
            "SUN_BEAMS": "Sun Beams",
            "KERNEL": "Kernel",
        }
        _GLARE_QUALITIES = {"HIGH": "High", "MEDIUM": "Medium", "LOW": "Low"}

        def _set_glare_type(self, val):
            mapped = _GLARE_TYPES.get(str(val).upper(), str(val))
            self.inputs["Type"].default_value = mapped

        def _set_glare_quality(self, val):
            mapped = _GLARE_QUALITIES.get(str(val).upper(), str(val))
            self.inputs["Quality"].default_value = mapped

        def _set_glare_threshold(self, val):
            self.inputs["Threshold"].default_value = float(val)

        def _set_glare_size(self, val):
            fval = float(val)
            self.inputs["Size"].default_value = min(1.0, max(0.0, fval / 9.0)) if fval > 1.0 else max(0.0, fval)

        def _set_glare_mix(self, val):
            self.inputs["Strength"].default_value = max(0.0, min(1.0, (float(val) + 1.0) * 0.5))

        glare_cls.glare_type = property(lambda self: self.inputs["Type"].default_value, _set_glare_type)
        glare_cls.quality = property(lambda self: self.inputs["Quality"].default_value, _set_glare_quality)
        glare_cls.threshold = property(lambda self: self.inputs["Threshold"].default_value, _set_glare_threshold)
        glare_cls.size = property(lambda self: self.inputs["Size"].default_value, _set_glare_size)
        glare_cls.mix = property(lambda self: self.inputs["Strength"].default_value, _set_glare_mix)

    # 3. Action.fcurves shim for slotted Actions in Blender 5.0+
    action_cls = getattr(bpy.types, "Action", None)
    if action_cls is not None and "fcurves" not in action_cls.bl_rna.properties and "layers" in action_cls.bl_rna.properties:
        action_cls.fcurves = property(
            lambda self: [
                fc
                for layer in self.layers
                for strip in layer.strips
                for cb in strip.channelbags
                for fc in cb.fcurves
            ]
        )

def main():
    _install_blender5_compat()
    argv = list(sys.argv)
    if "--" not in argv:
        raise RuntimeError("Missing '--' delimiter before target script path.")
    sep_idx = argv.index("--")
    rest = argv[sep_idx + 1:]
    if not rest:
        raise RuntimeError("Target script path missing after '--'.")
    target = Path(rest[0]).resolve()
    extra_args = rest[1:]

    source = target.read_text(encoding="utf-8")
    engines = _available_engines()
    if engines:
        if "BLENDER_EEVEE_NEXT" not in engines and "BLENDER_EEVEE" in engines:
            source = source.replace("'BLENDER_EEVEE_NEXT'", "'BLENDER_EEVEE'").replace('"BLENDER_EEVEE_NEXT"', '"BLENDER_EEVEE"')
        elif "BLENDER_EEVEE" not in engines and "BLENDER_EEVEE_NEXT" in engines:
            source = source.replace("'BLENDER_EEVEE'", "'BLENDER_EEVEE_NEXT'").replace('"BLENDER_EEVEE"', '"BLENDER_EEVEE_NEXT"')

    if _needs_video_media_type():
        source = re.sub(
            r"^([ \t]*)([^\n#;]+?)\.file_format\s*=\s*(['\"])FFMPEG\3",
            r"\1\2.media_type = 'VIDEO'",
            source,
            flags=re.MULTILINE,
        )

    if str(target.parent) not in sys.path:
        sys.path.insert(0, str(target.parent))
    sys.argv = [str(target), "--", *extra_args]
    ns = {"__name__": "__main__", "__file__": str(target), "__package__": None}
    exec(compile(source, str(target), "exec"), ns)

if __name__ == "__main__":
    try:
        main()
    except SystemExit as exc:
        code = exc.code if isinstance(exc.code, int) else (1 if exc.code else 0)
        sys.exit(code)
    except Exception:
        traceback.print_exc()
        sys.exit(1)
'''
    bootstrap.write_text(code, encoding="utf-8")
    return bootstrap


def _snapshot_files(root: Path) -> dict[Path, float]:
    snap: dict[Path, float] = {}
    for p in root.rglob("*"):
        if p.is_file():
            try:
                snap[p.resolve()] = p.stat().st_mtime
            except OSError:
                pass
    return snap


def run_blender_scripts(
    working_dir: Path,
    spec: dict[str, Any],
    *,
    output_mp4_target: Path | None = None,
    timeline_path: Path | None = None,
    progress: Callable[[int, str], None] | None = None,
) -> dict[str, Any]:
    """Tanımlı Blender Python betiklerini (veya .blend animasyonunu) headless çalıştırır."""
    blender_bin = detect_blender_binary()
    if not blender_bin:
        raise RuntimeError(
            "Yerel Blender kurulu değil (/Applications/Blender.app/Contents/MacOS/Blender veya BLENDER_PATH bulunamadı)."
        )

    work = working_dir.resolve()
    frames_rel = spec.get("frames_dir") or "out/frames"
    frames_dir = (work / frames_rel).resolve()
    if not frames_dir.is_relative_to(work):
        raise ValueError("frames_dir çalışma klasörü dışına çıkamaz.")
    frames_dir.mkdir(parents=True, exist_ok=True)
    (work / "out").mkdir(parents=True, exist_ok=True)

    mp4_target = output_mp4_target or (work / "out" / "video.mp4")
    mp4_target.parent.mkdir(parents=True, exist_ok=True)

    if timeline_path is None:
        cand_tl = work / "src" / "timeline.json"
        if not cand_tl.is_file():
            cand_tl = work / "timeline.json"
        tl_str = str(cand_tl) if cand_tl.is_file() else ""
    else:
        tl_str = str(timeline_path)

    env = os.environ.copy()
    env.update(
        {
            "STUDIO_WORKDIR": str(work),
            "STUDIO_TIMELINE_JSON": tl_str,
            "STUDIO_OUTPUT_MP4": str(mp4_target),
            "STUDIO_FRAMES_DIR": str(frames_dir),
            "STUDIO_AUDIO_DIR": str((work / "public" / "audio").resolve()),
            "STUDIO_PUBLIC_DIR": str((work / "public").resolve()),
            "STUDIO_FPS": str(spec.get("fps", 30)),
            "STUDIO_WIDTH": str(spec.get("width", 1080)),
            "STUDIO_HEIGHT": str(spec.get("height", 1920)),
            "BLENDER_BIN": blender_bin,
        }
    )

    blend_rel = spec.get("blend_file")
    blend_path = (work / blend_rel).resolve() if blend_rel else None
    if blend_path and not blend_path.is_file():
        raise FileNotFoundError(f"Blender sahne dosyası bulunamadı: {blend_rel}")

    scripts = list(spec.get("scripts") or [])
    timeout = int(spec.get("timeout_seconds") or 3600)
    pre_snap = _snapshot_files(work)

    if not scripts:
        if not blend_path:
            raise ValueError("Çalıştırılacak Blender betiği veya .blend sahne dosyası bulunamadı.")
        if progress:
            progress(45, f"Blender sahnesi render ediliyor ({blend_path.name})...")
        cmd = [
            blender_bin,
            "--background",
            str(blend_path),
            "--render-output",
            str(frames_dir / "frame_####"),
            "--render-format",
            "PNG",
            "--render-anim",
        ]
        res = subprocess.run(cmd, cwd=work, env=env, capture_output=True, text=True, timeout=timeout, check=False)
        if res.returncode != 0:
            detail = (res.stderr or res.stdout or "Blender render başarısız oldu.")[-3000:]
            raise RuntimeError(f"Blender render hatası ({blend_path.name}): {detail}")
    else:
        with tempfile.TemporaryDirectory(prefix="blender_wrap_") as wtmp:
            wrapper = _write_compat_bootstrap(Path(wtmp))
            total = len(scripts)
            for idx, rel_script in enumerate(scripts, start=1):
                script_abs = (work / rel_script).resolve()
                if not script_abs.is_relative_to(work) or not script_abs.is_file():
                    raise FileNotFoundError(f"Blender betiği bulunamadı: {rel_script}")
                if progress:
                    pct = 35 + int((idx - 1) * 45 / max(1, total))
                    progress(pct, f"Blender betiği çalıştırılıyor ({idx}/{total}): {Path(rel_script).name}...")
                cmd = [blender_bin, "--background"]
                if blend_path is not None:
                    cmd.append(str(blend_path))
                cmd.extend(
                    [
                        "--python-exit-code",
                        "1",
                        "--python",
                        str(wrapper),
                        "--",
                        str(script_abs),
                        "--workdir",
                        str(work),
                        "--output",
                        str(mp4_target),
                        "--frames-dir",
                        str(frames_dir),
                        "--timeline",
                        tl_str,
                        "--fps",
                        str(spec.get("fps", 30)),
                        "--width",
                        str(spec.get("width", 1080)),
                        "--height",
                        str(spec.get("height", 1920)),
                    ]
                )
                res = subprocess.run(
                    cmd,
                    cwd=work,
                    env=env,
                    capture_output=True,
                    text=True,
                    timeout=timeout,
                    check=False,
                )
                if res.returncode != 0:
                    detail = (res.stderr or res.stdout or "Blender betiği başarısız oldu.")[-3000:]
                    raise RuntimeError(f"Blender betiği hatası ({rel_script}): {detail}")

    post_snap = _snapshot_files(work)
    new_or_updated_blends = [
        p
        for p, mt in post_snap.items()
        if p.suffix.lower() == ".blend" and (p not in pre_snap or mt > pre_snap[p] + 1e-6)
    ]
    new_or_updated_mp4s = [
        p
        for p, mt in post_snap.items()
        if p.suffix.lower() == ".mp4"
        and p.stat().st_size >= 2_000
        and (p not in pre_snap or mt > pre_snap[p] + 1e-6)
    ]
    return {
        "frames_dir": frames_dir,
        "mp4_target": mp4_target,
        "new_or_updated_blends": sorted(new_or_updated_blends, key=lambda p: p.stat().st_mtime, reverse=True),
        "new_or_updated_mp4s": sorted(new_or_updated_mp4s, key=lambda p: p.stat().st_mtime, reverse=True),
        "blender_bin": blender_bin,
    }


def _collect_frame_files(candidate_dirs: list[Path]) -> list[Path]:
    for d in candidate_dirs:
        if not d.is_dir():
            continue
        imgs = [
            p
            for p in d.iterdir()
            if p.is_file() and p.suffix.lower() in (".png", ".jpg", ".jpeg") and p.stat().st_size > 200
        ]
        if len(imgs) >= 2:
            return sorted(imgs, key=lambda p: _natural_key(p.name))
    return []


def _encode_frames_to_mp4(frames: list[Path], out_mp4: Path, fps: int) -> Path:
    out_mp4.parent.mkdir(parents=True, exist_ok=True)
    concat_file = out_mp4.parent / f".concat_{uuid.uuid4().hex[:6]}.txt"
    frame_dur = 1.0 / max(1, fps)
    lines = []
    for f in frames:
        escaped = str(f.resolve()).replace("'", "'\\''")
        lines.append(f"file '{escaped}'")
        lines.append(f"duration {frame_dur:.6f}")
    # Repeat last frame per FFmpeg concat demuxer rule
    last_escaped = str(frames[-1].resolve()).replace("'", "'\\''")
    lines.append(f"file '{last_escaped}'")
    concat_file.write_text("\n".join(lines) + "\n", encoding="utf-8")

    try:
        cmd = [
            "ffmpeg",
            "-y",
            "-f",
            "concat",
            "-safe",
            "0",
            "-i",
            str(concat_file),
            "-vf",
            "pad=ceil(iw/2)*2:ceil(ih/2)*2",
            "-c:v",
            "libx264",
            "-crf",
            "17",
            "-pix_fmt",
            "yuv420p",
            "-r",
            str(fps),
            str(out_mp4),
        ]
        res = subprocess.run(cmd, capture_output=True, text=True, timeout=600, check=False)
        if res.returncode != 0 or not out_mp4.is_file() or out_mp4.stat().st_size < 1_000:
            detail = (res.stderr or res.stdout or "FFmpeg kare kodlaması başarısız.")[-2000:]
            raise RuntimeError(detail)
        return out_mp4
    finally:
        concat_file.unlink(missing_ok=True)


def _has_audio_stream(video_path: Path) -> bool:
    try:
        res = subprocess.run(
            [
                "ffprobe",
                "-v",
                "error",
                "-select_streams",
                "a",
                "-show_entries",
                "stream=index",
                "-of",
                "csv=p=0",
                str(video_path),
            ],
            capture_output=True,
            text=True,
            timeout=15,
            check=False,
        )
        return bool((res.stdout or "").strip())
    except Exception:
        return False


def _build_master_audio(
    scene_audio_paths: list[Path],
    out_wav: Path,
) -> Path:
    concat_file = out_wav.parent / f".audio_concat_{uuid.uuid4().hex[:6]}.txt"
    lines = []
    for p in scene_audio_paths:
        escaped = str(p.resolve()).replace("'", "'\\''")
        lines.append(f"file '{escaped}'")
    concat_file.write_text("\n".join(lines) + "\n", encoding="utf-8")
    try:
        res = subprocess.run(
            [
                "ffmpeg",
                "-y",
                "-f",
                "concat",
                "-safe",
                "0",
                "-i",
                str(concat_file),
                "-c:a",
                "pcm_s16le",
                "-ar",
                "44100",
                "-ac",
                "2",
                str(out_wav),
            ],
            capture_output=True,
            text=True,
            timeout=120,
            check=False,
        )
        if res.returncode != 0 or not out_wav.is_file():
            raise RuntimeError(f"Ses parçaları birleştirilemedi: {(res.stderr or '')[-1000:]}")
        return out_wav
    finally:
        concat_file.unlink(missing_ok=True)


def _mux_audio_loudnorm(video_in: Path, audio_in: Path, video_out: Path) -> None:
    video_out.parent.mkdir(parents=True, exist_ok=True)
    res = subprocess.run(
        [
            "ffmpeg",
            "-y",
            "-i",
            str(video_in),
            "-i",
            str(audio_in),
            "-map",
            "0:v:0",
            "-map",
            "1:a:0",
            "-af",
            "loudnorm=I=-14:TP=-1.5:LRA=11",
            "-c:v",
            "copy",
            "-c:a",
            "aac",
            "-b:a",
            "192k",
            "-shortest",
            "-movflags",
            "+faststart",
            str(video_out),
        ],
        capture_output=True,
        text=True,
        timeout=300,
        check=False,
    )
    if res.returncode != 0 or not video_out.is_file() or video_out.stat().st_size < 1_000:
        raise RuntimeError(f"Video-ses miksajı başarısız: {(res.stderr or '')[-1500:]}")


def render_standalone_blender(
    working_dir: Path,
    spec: dict[str, Any],
    *,
    output_mp4: Path,
    timeline: dict[str, Any] | None = None,
    scene_audio_paths: list[Path] | None = None,
    progress: Callable[[int, str], None] | None = None,
) -> dict[str, Any]:
    """Saf Blender projesini çalıştırıp MP4/karelerden nihai H.264 videoyu üretir."""
    work = working_dir.resolve()
    tl_path = (work / "src" / "timeline.json") if (work / "src" / "timeline.json").is_file() else (work / "timeline.json")
    if timeline is not None and tl_path.is_file():
        tl_path.write_text(json.dumps(timeline, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    run_info = run_blender_scripts(
        work,
        spec,
        output_mp4_target=work / "out" / "video.mp4",
        timeline_path=tl_path if tl_path.is_file() else None,
        progress=progress,
    )

    if spec.get("audio_script"):
        audio_abs = resolve_safe_project_relpath(work, spec["audio_script"])
        if progress:
            progress(82, f"Blender ses sentezi çalıştırılıyor ({audio_abs.name})...")
        a_res = subprocess.run(
            [sys.executable, str(audio_abs)],
            cwd=work,
            capture_output=True,
            text=True,
            timeout=300,
            check=False,
        )
        if a_res.returncode != 0:
            raise RuntimeError(f"Ses betiği hatası ({spec['audio_script']}): {(a_res.stderr or a_res.stdout)[-1500:]}")

    fps = int(spec.get("fps") or (timeline or {}).get("fps") or 30)
    raw_video: Path | None = None

    # 1. Açık output_video veya yeni üretilmiş MP4 ara
    explicit_out = spec.get("output_video")
    if explicit_out:
        cand = (work / explicit_out).resolve()
        if cand.is_file() and cand.stat().st_size >= 2_000:
            raw_video = cand
    if raw_video is None and run_info["mp4_target"].is_file() and run_info["mp4_target"].stat().st_size >= 2_000:
        raw_video = run_info["mp4_target"]
    if raw_video is None and run_info["new_or_updated_mp4s"]:
        raw_video = run_info["new_or_updated_mp4s"][0]

    # 2. PNG/JPG kare dizisi ara
    frame_candidates = [
        run_info["frames_dir"],
        *(work / rel for rel in FRAME_FALLBACK_DIRS),
    ]
    if raw_video is None:
        frames = _collect_frame_files(frame_candidates)
        if frames:
            if progress:
                progress(86, f"{len(frames)} Blender karesi FFmpeg ile videoya dönüştürülüyor...")
            raw_video = _encode_frames_to_mp4(frames, work / "out" / "_assembled_video.mp4", fps)

    # 3. Betik sadece .blend kaydettiyse animasyonu kareye dök
    if raw_video is None and run_info["new_or_updated_blends"]:
        saved_blend = run_info["new_or_updated_blends"][0]
        if progress:
            progress(72, f"Kaydedilen sahne render ediliyor ({saved_blend.name})...")
        render_cmd = [
            run_info["blender_bin"],
            "--background",
            str(saved_blend),
            "--render-output",
            str(run_info["frames_dir"] / "frame_####"),
            "--render-format",
            "PNG",
            "--render-anim",
        ]
        res = subprocess.run(render_cmd, cwd=work, capture_output=True, text=True, timeout=int(spec.get("timeout_seconds") or 3600), check=False)
        if res.returncode != 0:
            raise RuntimeError(f"Blender sahne render hatası ({saved_blend.name}): {(res.stderr or res.stdout)[-2500:]}")
        frames = _collect_frame_files([run_info["frames_dir"]])
        if frames:
            raw_video = _encode_frames_to_mp4(frames, work / "out" / "_assembled_video.mp4", fps)

    if raw_video is None or not raw_video.is_file():
        raise RuntimeError(
            "Blender çalıştı ancak çıktı MP4 veya kare dizisi (PNG/JPG) üretmedi. "
            "Betik STUDIO_OUTPUT_MP4 veya STUDIO_FRAMES_DIR konumuna çıktı yazmalıdır."
        )

    output_mp4.parent.mkdir(parents=True, exist_ok=True)

    # 4. Ses miksajı
    audio_files = [Path(p) for p in (scene_audio_paths or []) if Path(p).is_file()]
    if audio_files:
        if progress:
            progress(92, "Klon sesler Blender videosuyla birleştiriliyor...")
        master_wav = _build_master_audio(audio_files, work / "out" / "_master_voice.wav")
        _mux_audio_loudnorm(raw_video, master_wav, output_mp4)
    else:
        extra_audio: Path | None = None
        for cand_rel in ("public/audio/mix.wav", "out/mix.wav", "out/audio.wav", "out/mix.mp3", "out/audio.mp3"):
            cand_p = work / cand_rel
            if cand_p.is_file() and cand_p.stat().st_size > 1_000:
                extra_audio = cand_p
                break
        if extra_audio is not None and not _has_audio_stream(raw_video):
            if progress:
                progress(92, f"Ses dosyası ({extra_audio.name}) videoya ekleniyor...")
            _mux_audio_loudnorm(raw_video, extra_audio, output_mp4)
        else:
            shutil.copy2(raw_video, output_mp4)

    return {
        "video_path": output_mp4,
        "blender_version": get_blender_version(run_info["blender_bin"]),
        "scripts_run": spec.get("scripts") or ([spec["blend_file"]] if spec.get("blend_file") else []),
    }
