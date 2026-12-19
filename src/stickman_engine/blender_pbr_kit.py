"""Self-contained Blender 5.0 PBR Texture, HDRI & Procedural Material Kit.

Zero third-party dependencies (Python stdlib + ``bpy`` only). Safe to copy
directly into any project's ``blender/_studio_pbr_kit.py`` so local Mac Blender
and Google Colab Pro GPU ZIP workers behave identically.
"""

from __future__ import annotations

import json
import math
import os
from pathlib import Path
from typing import Any

_CHANNEL_MAP_FILENAMES: dict[str, tuple[str, ...]] = {
    "diffuse": ("diffuse", "diff", "albedo", "basecolor", "base_color", "color", "col"),
    "normal": ("nor_gl", "normal_gl", "normal", "norm"),
    "roughness": ("roughness", "rough"),
    "ao": ("ao", "ambientocclusion", "ambient_occlusion"),
    "metallic": ("metallic", "metalness", "metal"),
    "displacement": ("displacement", "disp", "height"),
}

_IMAGE_EXTS = (".jpg", ".jpeg", ".png", ".webp", ".exr", ".tif", ".tiff")
_HDRI_EXTS = (".hdr", ".exr")


def _set_bsdf_input(bsdf: Any, names: str | tuple[str, ...], value: Any) -> bool:
    """Set a Principled BSDF socket safely across Blender 4.x / 5.x naming."""
    candidates = (names,) if isinstance(names, str) else names
    for name in candidates:
        sock = bsdf.inputs.get(name)
        if sock is not None:
            sock.default_value = value
            return True
    return False


def _get_bsdf_input(bsdf: Any, names: str | tuple[str, ...]) -> Any | None:
    candidates = (names,) if isinstance(names, str) else names
    for name in candidates:
        sock = bsdf.inputs.get(name)
        if sock is not None:
            return sock
    return None


def _ensure_rgba(color: tuple[float, ...] | list[float], alpha: float = 1.0) -> tuple[float, float, float, float]:
    vals = [float(c) for c in color]
    if len(vals) == 3:
        return (vals[0], vals[1], vals[2], float(alpha))
    if len(vals) >= 4:
        return (vals[0], vals[1], vals[2], vals[3])
    return (0.8, 0.8, 0.8, float(alpha))


def _load_image(path: str | Path, colorspace: str = "sRGB") -> Any | None:
    """Load an image into ``bpy.data.images`` once with explicit colorspace."""
    import bpy

    img_path = Path(path).resolve()
    if not img_path.is_file():
        return None
    target_str = str(img_path)
    for existing in bpy.data.images:
        try:
            existing_abs = str(Path(bpy.path.abspath(existing.filepath)).resolve())
        except Exception:
            existing_abs = existing.filepath
        if existing_abs == target_str:
            _set_colorspace(existing, colorspace)
            return existing
    try:
        img = bpy.data.images.load(target_str, check_existing=True)
    except Exception:
        return None
    _set_colorspace(img, colorspace)
    return img


def _set_colorspace(img: Any, colorspace: str) -> None:
    try:
        cs = getattr(img, "colorspace_settings", None)
        if cs is not None and cs.name != colorspace:
            cs.name = colorspace
    except Exception:
        pass


def _make_mix_rgba(nodes: Any, *, blend_type: str = "MIX", factor: float = 1.0, location: tuple[float, float] = (0, 0)) -> Any:
    """Create a Blender 4/5 RGBA ``ShaderNodeMix`` (never deprecated MixRGB)."""
    mix = nodes.new("ShaderNodeMix")
    mix.data_type = "RGBA"
    mix.blend_type = blend_type
    mix.clamp_factor = True
    mix.location = location
    mix.inputs["Factor"].default_value = float(factor)
    return mix


def _mix_rgba_inputs(mix_node: Any) -> tuple[Any, Any, Any, Any]:
    """Return ``(factor, a, b, result)`` sockets for a RGBA ShaderNodeMix."""
    fac = mix_node.inputs[0]
    a_sock = mix_node.inputs[6] if len(mix_node.inputs) > 6 else mix_node.inputs["A"]
    b_sock = mix_node.inputs[7] if len(mix_node.inputs) > 7 else mix_node.inputs["B"]
    out_sock = mix_node.outputs[2] if len(mix_node.outputs) > 2 else mix_node.outputs["Result"]
    return fac, a_sock, b_sock, out_sock


def _ensure_node_tree(datablock: Any) -> Any:
    """Return a datablock's node_tree without triggering Blender 5.0 deprecation warnings."""
    tree = getattr(datablock, "node_tree", None)
    if tree is None:
        try:
            datablock.use_nodes = True
        except Exception:
            pass
        tree = getattr(datablock, "node_tree", None)
    return tree


def _candidate_workdirs(workdir: str | Path | None = None) -> list[Path]:
    cands: list[Path] = []
    if workdir:
        cands.append(Path(workdir))
    env_wd = os.environ.get("STUDIO_WORKDIR")
    if env_wd:
        cands.append(Path(env_wd))
    here = Path(__file__).resolve().parent
    # When copied to <project>/blender/_studio_pbr_kit.py, parent.parent is <project>.
    cands.append(here.parent)
    cands.append(here)
    cands.append(Path.cwd())
    out: list[Path] = []
    seen: set[str] = set()
    for c in cands:
        try:
            r = str(c.resolve())
        except Exception:
            continue
        if r not in seen:
            seen.add(r)
            out.append(Path(r))
    return out


def resolve_pbr_index(workdir: str | Path | None = None) -> dict[str, Any]:
    """Locate and load ``blender/textures/pbr_index.json`` along with its base dir."""
    for base in _candidate_workdirs(workdir):
        idx_path = base / "blender" / "textures" / "pbr_index.json"
        if idx_path.is_file():
            try:
                data = json.loads(idx_path.read_text(encoding="utf-8"))
                if isinstance(data, dict):
                    return {
                        "base_dir": base,
                        "index_path": idx_path,
                        "textures": data.get("textures") if isinstance(data.get("textures"), dict) else {},
                        "hdri": data.get("hdri"),
                        "hdris": data.get("hdris") if isinstance(data.get("hdris"), dict) else {},
                        "resolution": data.get("resolution"),
                    }
            except Exception:
                pass
    return {"base_dir": _candidate_workdirs(workdir)[0], "index_path": None, "textures": {}, "hdri": None, "hdris": {}}


def _scan_texture_dir(folder: Path) -> dict[str, Path]:
    maps: dict[str, Path] = {}
    if not folder.is_dir():
        return maps
    for p in sorted(folder.iterdir()):
        if not p.is_file() or p.suffix.lower() not in _IMAGE_EXTS:
            continue
        stem = p.stem.lower()
        for channel, tokens in _CHANNEL_MAP_FILENAMES.items():
            if channel in maps:
                continue
            if any(tok == stem or f"_{tok}" in stem or f"-{tok}" in stem for tok in tokens):
                maps[channel] = p
                break
    return maps


def _resolve_texture_maps(texture_ref: str | Path | dict[str, Any], workdir: str | Path | None = None) -> dict[str, Path]:
    if isinstance(texture_ref, dict):
        base = _candidate_workdirs(workdir)[0]
        resolved: dict[str, Path] = {}
        for ch, val in texture_ref.items():
            if not val or ch not in _CHANNEL_MAP_FILENAMES:
                continue
            p = Path(str(val))
            if not p.is_absolute():
                p = (base / p).resolve()
            if p.is_file():
                resolved[ch] = p
        return resolved

    ref_str = str(texture_ref).strip()
    if not ref_str:
        return {}

    index = resolve_pbr_index(workdir)
    base_dir: Path = index["base_dir"]
    tex_entries: dict[str, Any] = index["textures"]
    if ref_str in tex_entries:
        entry = tex_entries[ref_str]
        raw_maps = entry.get("maps") if isinstance(entry, dict) and isinstance(entry.get("maps"), dict) else entry
        if isinstance(raw_maps, dict):
            resolved = {}
            for ch, rel in raw_maps.items():
                if not rel or ch not in _CHANNEL_MAP_FILENAMES:
                    continue
                p = Path(str(rel))
                if not p.is_absolute():
                    p = (base_dir / p).resolve()
                if p.is_file():
                    resolved[ch] = p
            if resolved:
                return resolved

    # Direct folder path fallback
    direct = Path(ref_str)
    if direct.is_dir():
        return _scan_texture_dir(direct)
    for base in _candidate_workdirs(workdir):
        cand = base / ref_str
        if cand.is_dir():
            return _scan_texture_dir(cand)
        cand2 = base / "blender" / "textures" / ref_str
        if cand2.is_dir():
            return _scan_texture_dir(cand2)
    return {}


def _resolve_hdri_path(hdri_ref: str | Path | None, workdir: str | Path | None = None) -> Path | None:
    index = resolve_pbr_index(workdir)
    base_dir: Path = index["base_dir"]

    def _from_entry(entry: Any) -> Path | None:
        if isinstance(entry, str) and entry.strip():
            p = Path(entry.strip())
            if not p.is_absolute():
                p = (base_dir / p).resolve()
            return p if p.is_file() else None
        if isinstance(entry, dict) and entry.get("path"):
            p = Path(str(entry["path"]))
            if not p.is_absolute():
                p = (base_dir / p).resolve()
            return p if p.is_file() else None
        return None

    if hdri_ref is None:
        p = _from_entry(index.get("hdri"))
        if p:
            return p
        # Pick any HDRI in blender/hdri/
        for base in _candidate_workdirs(workdir):
            hdri_dir = base / "blender" / "hdri"
            if hdri_dir.is_dir():
                for f in sorted(hdri_dir.iterdir()):
                    if f.is_file() and f.suffix.lower() in _HDRI_EXTS:
                        return f.resolve()
        return None

    ref_str = str(hdri_ref).strip()
    if ref_str in index.get("hdris", {}):
        p = _from_entry(index["hdris"][ref_str])
        if p:
            return p
    if isinstance(index.get("hdri"), dict) and index["hdri"].get("name") == ref_str:
        p = _from_entry(index["hdri"])
        if p:
            return p

    direct = Path(ref_str)
    if direct.is_file():
        return direct.resolve()
    for base in _candidate_workdirs(workdir):
        for rel in (ref_str, f"blender/hdri/{ref_str}"):
            cand = base / rel
            if cand.is_file():
                return cand.resolve()
            for ext in _HDRI_EXTS:
                cand_ext = base / f"{rel}{ext}"
                if cand_ext.is_file():
                    return cand_ext.resolve()
    return None


def _create_empty_material(name: str) -> tuple[Any, Any, Any, Any]:
    import bpy

    mat = bpy.data.materials.get(name)
    if mat is None:
        mat = bpy.data.materials.new(name=name)
    tree = _ensure_node_tree(mat)
    nodes = tree.nodes
    links = tree.links
    nodes.clear()
    out = nodes.new("ShaderNodeOutputMaterial")
    out.location = (620, 0)
    bsdf = nodes.new("ShaderNodeBsdfPrincipled")
    bsdf.location = (280, 0)
    links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])
    return mat, tree, bsdf, out


def load_pbr_material(
    name: str,
    texture_ref: str | Path | dict[str, Any],
    *,
    scale: float | tuple[float, float, float] = (1.0, 1.0, 1.0),
    rotation_z_deg: float = 0.0,
    roughness_mult: float = 1.0,
    normal_strength: float = 1.0,
    coat_weight: float = 0.0,
    coat_roughness: float = 0.12,
    tint: tuple[float, ...] | list[float] | None = None,
    ao_strength: float = 0.35,
    metallic_override: float | None = None,
    use_box_projection: bool = True,
    box_blend: float = 0.25,
    fallback_preset: str | None = None,
    workdir: str | Path | None = None,
) -> Any:
    """Build a Blender 5.0 Principled BSDF material from CC0 PBR image maps.

    Falls back cleanly to ``make_procedural_material`` when maps are missing.
    """
    maps = _resolve_texture_maps(texture_ref, workdir=workdir)
    if not maps:
        fb = fallback_preset or (texture_ref if isinstance(texture_ref, str) else "concrete")
        return make_procedural_material(fb, name=name, tint=tint, coat_weight=coat_weight or None)

    mat, tree, bsdf, _out = _create_empty_material(name)
    nodes = tree.nodes
    links = tree.links

    tex_coord = nodes.new("ShaderNodeTexCoord")
    tex_coord.location = (-980, 0)
    mapping = nodes.new("ShaderNodeMapping")
    mapping.location = (-780, 0)
    scale_vec = (float(scale), float(scale), float(scale)) if isinstance(scale, (int, float)) else (
        float(scale[0]), float(scale[1]), float(scale[2]) if len(scale) > 2 else 1.0
    )
    mapping.inputs["Scale"].default_value = scale_vec
    mapping.inputs["Rotation"].default_value = (0.0, 0.0, math.radians(float(rotation_z_deg)))
    coord_out = tex_coord.outputs["Object"] if use_box_projection else tex_coord.outputs["UV"]
    links.new(coord_out, mapping.inputs["Vector"])

    def _add_tex(channel: str, colorspace: str, loc_y: float) -> Any | None:
        path = maps.get(channel)
        if not path:
            return None
        img = _load_image(path, colorspace=colorspace)
        if img is None:
            return None
        node = nodes.new("ShaderNodeTexImage")
        node.image = img
        node.location = (-480, loc_y)
        if use_box_projection:
            node.projection = "BOX"
            node.projection_blend = max(0.0, min(1.0, float(box_blend)))
        links.new(mapping.outputs["Vector"], node.inputs["Vector"])
        return node

    diff_node = _add_tex("diffuse", "sRGB", 300)
    ao_node = _add_tex("ao", "Non-Color", 60)
    rough_node = _add_tex("roughness", "Non-Color", -180)
    metal_node = _add_tex("metallic", "Non-Color", -400)
    norm_node = _add_tex("normal", "Non-Color", -640)

    color_out = diff_node.outputs["Color"] if diff_node is not None else None
    if color_out is not None and ao_node is not None and ao_strength > 0.0:
        ao_mix = _make_mix_rgba(nodes, blend_type="MULTIPLY", factor=max(0.0, min(1.0, float(ao_strength))), location=(-150, 260))
        _fac, a_in, b_in, res_out = _mix_rgba_inputs(ao_mix)
        links.new(color_out, a_in)
        links.new(ao_node.outputs["Color"], b_in)
        color_out = res_out

    if tint is not None:
        rgba = _ensure_rgba(tint)
        if color_out is not None:
            tint_mix = _make_mix_rgba(nodes, blend_type="MULTIPLY", factor=1.0, location=(40, 260))
            _fac, a_in, b_in, res_out = _mix_rgba_inputs(tint_mix)
            links.new(color_out, a_in)
            b_in.default_value = rgba
            color_out = res_out
        else:
            _set_bsdf_input(bsdf, "Base Color", rgba)

    if color_out is not None:
        links.new(color_out, bsdf.inputs["Base Color"])

    if rough_node is not None:
        math_node = nodes.new("ShaderNodeMath")
        math_node.operation = "MULTIPLY"
        math_node.use_clamp = True
        math_node.location = (-120, -180)
        math_node.inputs[1].default_value = float(roughness_mult)
        links.new(rough_node.outputs["Color"], math_node.inputs[0])
        links.new(math_node.outputs["Value"], bsdf.inputs["Roughness"])

    if metallic_override is not None:
        _set_bsdf_input(bsdf, "Metallic", float(metallic_override))
    elif metal_node is not None:
        links.new(metal_node.outputs["Color"], bsdf.inputs["Metallic"])

    if norm_node is not None:
        norm_map = nodes.new("ShaderNodeNormalMap")
        norm_map.space = "TANGENT"
        norm_map.location = (-120, -640)
        norm_map.inputs["Strength"].default_value = float(normal_strength)
        links.new(norm_node.outputs["Color"], norm_map.inputs["Color"])
        links.new(norm_map.outputs["Normal"], bsdf.inputs["Normal"])

    if coat_weight and coat_weight > 0.0:
        _set_bsdf_input(bsdf, ("Coat Weight", "Clearcoat"), float(coat_weight))
        _set_bsdf_input(bsdf, ("Coat Roughness", "Clearcoat Roughness"), float(coat_roughness))

    return mat


def apply_hdri_world(
    scene: Any,
    hdri_ref: str | Path | None = None,
    *,
    strength: float = 1.0,
    rotation_z_deg: float = 0.0,
    background_visible: bool = True,
    bg_strength: float | None = None,
    fallback_color: tuple[float, ...] | list[float] = (0.04, 0.05, 0.07, 1.0),
    workdir: str | Path | None = None,
) -> Any:
    """Attach an HDRI environment world (Blender 5.0 safe, no deprecation warning)."""
    import bpy

    world = scene.world
    if world is None:
        world = bpy.data.worlds.new("StudioHDRIWorld")
        scene.world = world
    tree = _ensure_node_tree(world)
    nodes = tree.nodes
    links = tree.links
    nodes.clear()

    out = nodes.new("ShaderNodeOutputWorld")
    out.location = (620, 0)
    bg_rgba = _ensure_rgba(fallback_color)

    hdri_path = _resolve_hdri_path(hdri_ref, workdir=workdir)
    hdri_img = _load_image(hdri_path, colorspace="Linear Rec.709") if hdri_path else None
    if hdri_img is None:
        bg = nodes.new("ShaderNodeBackground")
        bg.location = (280, 0)
        bg.inputs["Color"].default_value = bg_rgba
        bg.inputs["Strength"].default_value = float(strength)
        links.new(bg.outputs["Background"], out.inputs["Surface"])
        return world

    tc = nodes.new("ShaderNodeTexCoord")
    tc.location = (-680, 0)
    mapping = nodes.new("ShaderNodeMapping")
    mapping.location = (-480, 0)
    mapping.inputs["Rotation"].default_value = (0.0, 0.0, math.radians(float(rotation_z_deg)))
    links.new(tc.outputs["Generated"], mapping.inputs["Vector"])

    env = nodes.new("ShaderNodeTexEnvironment")
    env.location = (-220, 0)
    env.image = hdri_img
    links.new(mapping.outputs["Vector"], env.inputs["Vector"])

    bg_light = nodes.new("ShaderNodeBackground")
    bg_light.location = (100, 120)
    bg_light.inputs["Strength"].default_value = float(strength)
    links.new(env.outputs["Color"], bg_light.inputs["Color"])

    if background_visible and bg_strength is None:
        links.new(bg_light.outputs["Background"], out.inputs["Surface"])
        return world

    bg_cam = nodes.new("ShaderNodeBackground")
    bg_cam.location = (100, -120)
    if background_visible:
        links.new(env.outputs["Color"], bg_cam.inputs["Color"])
        bg_cam.inputs["Strength"].default_value = float(bg_strength)
    else:
        bg_cam.inputs["Color"].default_value = bg_rgba
        bg_cam.inputs["Strength"].default_value = float(1.0 if bg_strength is None else bg_strength)

    lp = nodes.new("ShaderNodeLightPath")
    lp.location = (100, 320)
    mix_sh = nodes.new("ShaderNodeMixShader")
    mix_sh.location = (380, 0)
    links.new(lp.outputs["Is Camera Ray"], mix_sh.inputs["Fac"])
    links.new(bg_light.outputs["Background"], mix_sh.inputs[1])
    links.new(bg_cam.outputs["Background"], mix_sh.inputs[2])
    links.new(mix_sh.outputs["Shader"], out.inputs["Surface"])
    return world


def _attach_snow_cap(
    nodes: Any,
    links: Any,
    base_color_sock: Any,
    base_rough_sock: Any,
    base_normal_sock: Any,
    snow_amount: float,
) -> tuple[Any, Any, Any]:
    """Blend upward-facing surfaces toward cool-white snow via Normal.Z."""
    amount = max(0.0, min(1.0, float(snow_amount)))
    geom = nodes.new("ShaderNodeNewGeometry")
    geom.location = (-360, -480)
    sep = nodes.new("ShaderNodeSeparateXYZ")
    sep.location = (-180, -480)
    links.new(geom.outputs["Normal"], sep.inputs["Vector"])

    noise = nodes.new("ShaderNodeTexNoise")
    noise.location = (-360, -680)
    noise.inputs["Scale"].default_value = 9.0
    noise.inputs["Detail"].default_value = 6.0
    links.new(geom.outputs["Position"], noise.inputs["Vector"])

    jitter = nodes.new("ShaderNodeMath")
    jitter.operation = "ADD"
    jitter.location = (0, -520)
    links.new(sep.outputs["Z"], jitter.inputs[0])
    jscale = nodes.new("ShaderNodeMath")
    jscale.operation = "MULTIPLY"
    jscale.location = (-180, -680)
    jscale.inputs[1].default_value = 0.25
    links.new(noise.outputs["Fac"], jscale.inputs[0])
    links.new(jscale.outputs["Value"], jitter.inputs[1])

    ramp = nodes.new("ShaderNodeValToRGB")
    ramp.location = (180, -520)
    thresh = 1.0 - amount * 0.72
    ramp.color_ramp.elements[0].position = max(0.05, thresh - 0.12)
    ramp.color_ramp.elements[0].color = (0.0, 0.0, 0.0, 1.0)
    ramp.color_ramp.elements[1].position = min(0.98, thresh + 0.08)
    ramp.color_ramp.elements[1].color = (1.0, 1.0, 1.0, 1.0)
    links.new(jitter.outputs["Value"], ramp.inputs["Fac"])

    mix_col = _make_mix_rgba(nodes, blend_type="MIX", factor=0.0, location=(140, 260))
    fac_in, a_in, b_in, out_col = _mix_rgba_inputs(mix_col)
    links.new(ramp.outputs["Color"], fac_in)
    if base_color_sock is not None:
        links.new(base_color_sock, a_in)
    b_in.default_value = (0.90, 0.94, 0.98, 1.0)

    mix_r = nodes.new("ShaderNodeMix")
    mix_r.data_type = "FLOAT"
    mix_r.location = (140, -140)
    links.new(ramp.outputs["Color"], mix_r.inputs["Factor"])
    if base_rough_sock is not None:
        links.new(base_rough_sock, mix_r.inputs[2])
    else:
        mix_r.inputs[2].default_value = 0.75
    mix_r.inputs[3].default_value = 0.38
    return out_col, mix_r.outputs[0], base_normal_sock


def make_procedural_material(
    preset: str,
    name: str | None = None,
    *,
    scale: float = 1.0,
    tint: tuple[float, ...] | list[float] | None = None,
    snow_amount: float = 0.0,
    roughness_offset: float = 0.0,
    coat_weight: float | None = None,
) -> Any:
    """Create a rich Blender 5.0 procedural PBR material from a named preset."""
    key = (preset or "concrete").strip().lower()
    mat_name = name or f"PBR_Proc_{key}"
    mat, tree, bsdf, _out = _create_empty_material(mat_name)
    nodes = tree.nodes
    links = tree.links

    tc = nodes.new("ShaderNodeTexCoord")
    tc.location = (-980, 0)
    mapping = nodes.new("ShaderNodeMapping")
    mapping.location = (-780, 0)
    mapping.inputs["Scale"].default_value = (float(scale), float(scale), float(scale))
    links.new(tc.outputs["Object"], mapping.inputs["Vector"])

    color_out: Any | None = None
    rough_out: Any | None = None
    normal_out: Any | None = None

    def _bump(height_sock: Any, strength: float, distance: float = 0.02, loc_y: float = -360) -> Any:
        b = nodes.new("ShaderNodeBump")
        b.location = (-40, loc_y)
        b.inputs["Strength"].default_value = float(strength)
        b.inputs["Distance"].default_value = float(distance)
        links.new(height_sock, b.inputs["Height"])
        return b.outputs["Normal"]

    def _ramp(fac_sock: Any, stops: list[tuple[float, tuple[float, float, float, float]]], loc_y: float = 200) -> Any:
        r = nodes.new("ShaderNodeValToRGB")
        r.location = (-260, loc_y)
        elts = r.color_ramp.elements
        elts[0].position, elts[0].color = stops[0]
        elts[1].position, elts[1].color = stops[-1]
        for pos, col in stops[1:-1]:
            e = elts.new(pos)
            e.color = col
        links.new(fac_sock, r.inputs["Fac"])
        return r.outputs["Color"]

    if key in ("court_parquet", "parquet", "maple_wood"):
        mapping.inputs["Scale"].default_value = (float(scale) * 2.2, float(scale) * 0.55, float(scale))
        brick = nodes.new("ShaderNodeTexBrick")
        brick.location = (-560, 260)
        brick.offset = 0.5
        brick.inputs["Scale"].default_value = 3.0
        brick.inputs["Mortar Size"].default_value = 0.012
        brick.inputs["Mortar Smooth"].default_value = 0.25
        brick.inputs["Color1"].default_value = (0.58, 0.37, 0.18, 1.0)
        brick.inputs["Color2"].default_value = (0.44, 0.27, 0.13, 1.0)
        brick.inputs["Mortar"].default_value = (0.14, 0.08, 0.04, 1.0)
        links.new(mapping.outputs["Vector"], brick.inputs["Vector"])

        grain = nodes.new("ShaderNodeTexNoise")
        grain.location = (-560, -40)
        grain.inputs["Scale"].default_value = 18.0
        grain.inputs["Detail"].default_value = 8.0
        grain.inputs["Roughness"].default_value = 0.6
        grain.inputs["Distortion"].default_value = 0.9
        links.new(mapping.outputs["Vector"], grain.inputs["Vector"])

        mix_g = _make_mix_rgba(nodes, blend_type="MULTIPLY", factor=0.28, location=(-240, 220))
        _, a_in, b_in, color_out = _mix_rgba_inputs(mix_g)
        links.new(brick.outputs["Color"], a_in)
        links.new(grain.outputs["Color"], b_in)

        rough_out = _ramp(grain.outputs["Fac"], [(0.2, (0.20, 0.20, 0.20, 1.0)), (0.85, (0.42, 0.42, 0.42, 1.0))], -120)
        normal_out = _bump(brick.outputs["Fac"], 0.18, 0.008)
        _set_bsdf_input(bsdf, ("Coat Weight", "Clearcoat"), 0.55 if coat_weight is None else float(coat_weight))
        _set_bsdf_input(bsdf, ("Coat Roughness", "Clearcoat Roughness"), 0.14)

    elif key in ("basketball_leather", "leather"):
        vor = nodes.new("ShaderNodeTexVoronoi")
        vor.location = (-560, -80)
        vor.feature = "F1"
        vor.inputs["Scale"].default_value = 95.0
        links.new(mapping.outputs["Vector"], vor.inputs["Vector"])

        noise = nodes.new("ShaderNodeTexNoise")
        noise.location = (-560, 200)
        noise.inputs["Scale"].default_value = 12.0
        noise.inputs["Detail"].default_value = 5.0
        links.new(mapping.outputs["Vector"], noise.inputs["Vector"])

        color_out = _ramp(
            noise.outputs["Fac"],
            [(0.2, (0.46, 0.14, 0.03, 1.0)), (0.75, (0.68, 0.24, 0.06, 1.0))],
            220,
        )
        rough_out = _ramp(vor.outputs["Distance"], [(0.05, (0.42, 0.42, 0.42, 1.0)), (0.85, (0.72, 0.72, 0.72, 1.0))], -120)
        normal_out = _bump(vor.outputs["Distance"], 0.42, 0.006)
        _set_bsdf_input(bsdf, ("Specular IOR Level", "Specular"), 0.52)

    elif key in ("brushed_metal", "metal", "steel"):
        mapping.inputs["Scale"].default_value = (float(scale) * 24.0, float(scale) * 1.4, float(scale) * 1.4)
        noise = nodes.new("ShaderNodeTexNoise")
        noise.location = (-560, 80)
        noise.inputs["Scale"].default_value = 26.0
        noise.inputs["Detail"].default_value = 10.0
        noise.inputs["Roughness"].default_value = 0.65
        links.new(mapping.outputs["Vector"], noise.inputs["Vector"])

        color_out = _ramp(noise.outputs["Fac"], [(0.2, (0.42, 0.45, 0.49, 1.0)), (0.85, (0.68, 0.72, 0.76, 1.0))], 220)
        rough_out = _ramp(noise.outputs["Fac"], [(0.2, (0.18, 0.18, 0.18, 1.0)), (0.8, (0.36, 0.36, 0.36, 1.0))], -120)
        normal_out = _bump(noise.outputs["Fac"], 0.14, 0.004)
        _set_bsdf_input(bsdf, "Metallic", 0.96)

    elif key in ("weathered_stone", "stone", "rock", "rock_cliff", "stone_wall", "mossy_stone"):
        vor = nodes.new("ShaderNodeTexVoronoi")
        vor.location = (-560, -140)
        vor.inputs["Scale"].default_value = 6.5
        links.new(mapping.outputs["Vector"], vor.inputs["Vector"])

        noise = nodes.new("ShaderNodeTexNoise")
        noise.location = (-560, 180)
        noise.inputs["Scale"].default_value = 8.0
        noise.inputs["Detail"].default_value = 12.0
        noise.inputs["Roughness"].default_value = 0.68
        links.new(mapping.outputs["Vector"], noise.inputs["Vector"])

        base_ramp = _ramp(
            noise.outputs["Fac"],
            [(0.18, (0.14, 0.15, 0.16, 1.0)), (0.55, (0.28, 0.28, 0.27, 1.0)), (0.88, (0.44, 0.43, 0.40, 1.0))],
            220,
        )
        ao = nodes.new("ShaderNodeAmbientOcclusion")
        ao.location = (-260, 420)
        ao.inputs["Distance"].default_value = 0.5
        mix_ao = _make_mix_rgba(nodes, blend_type="MULTIPLY", factor=0.45, location=(-40, 260))
        _, a_in, b_in, color_out = _mix_rgba_inputs(mix_ao)
        links.new(base_ramp, a_in)
        links.new(ao.outputs["Color"], b_in)

        rough_out = _ramp(noise.outputs["Fac"], [(0.2, (0.68, 0.68, 0.68, 1.0)), (0.85, (0.94, 0.94, 0.94, 1.0))], -120)
        normal_out = _bump(vor.outputs["Distance"], 0.48, 0.035)

    elif key in ("snow_surface", "snow"):
        noise = nodes.new("ShaderNodeTexNoise")
        noise.location = (-560, 160)
        noise.inputs["Scale"].default_value = 14.0
        noise.inputs["Detail"].default_value = 8.0
        links.new(mapping.outputs["Vector"], noise.inputs["Vector"])

        sparkle = nodes.new("ShaderNodeTexVoronoi")
        sparkle.location = (-560, -140)
        sparkle.inputs["Scale"].default_value = 180.0
        links.new(mapping.outputs["Vector"], sparkle.inputs["Vector"])

        color_out = _ramp(noise.outputs["Fac"], [(0.2, (0.80, 0.87, 0.95, 1.0)), (0.85, (0.95, 0.97, 1.0, 1.0))], 220)
        rough_out = _ramp(sparkle.outputs["Distance"], [(0.0, (0.08, 0.08, 0.08, 1.0)), (0.18, (0.48, 0.48, 0.48, 1.0))], -120)
        normal_out = _bump(noise.outputs["Fac"], 0.16, 0.015)
        _set_bsdf_input(bsdf, ("Subsurface Weight", "Subsurface"), 0.35)

    elif key in ("dark_wood", "oak_wood", "wood"):
        mapping.inputs["Scale"].default_value = (float(scale) * 1.4, float(scale) * 8.0, float(scale) * 1.4)
        noise = nodes.new("ShaderNodeTexNoise")
        noise.location = (-560, 140)
        noise.inputs["Scale"].default_value = 9.0
        noise.inputs["Detail"].default_value = 10.0
        noise.inputs["Distortion"].default_value = 1.4
        links.new(mapping.outputs["Vector"], noise.inputs["Vector"])

        color_out = _ramp(
            noise.outputs["Fac"],
            [(0.2, (0.11, 0.06, 0.03, 1.0)), (0.55, (0.22, 0.12, 0.06, 1.0)), (0.88, (0.34, 0.20, 0.10, 1.0))],
            220,
        )
        rough_out = _ramp(noise.outputs["Fac"], [(0.2, (0.32, 0.32, 0.32, 1.0)), (0.85, (0.62, 0.62, 0.62, 1.0))], -120)
        normal_out = _bump(noise.outputs["Fac"], 0.22, 0.012)
        _set_bsdf_input(bsdf, ("Coat Weight", "Clearcoat"), 0.22 if coat_weight is None else float(coat_weight))

    elif key in ("asphalt", "road"):
        vor = nodes.new("ShaderNodeTexVoronoi")
        vor.location = (-560, -140)
        vor.inputs["Scale"].default_value = 65.0
        links.new(mapping.outputs["Vector"], vor.inputs["Vector"])

        noise = nodes.new("ShaderNodeTexNoise")
        noise.location = (-560, 160)
        noise.inputs["Scale"].default_value = 6.0
        noise.inputs["Detail"].default_value = 10.0
        links.new(mapping.outputs["Vector"], noise.inputs["Vector"])

        color_out = _ramp(noise.outputs["Fac"], [(0.2, (0.04, 0.04, 0.05, 1.0)), (0.85, (0.13, 0.13, 0.14, 1.0))], 220)
        rough_out = _ramp(noise.outputs["Fac"], [(0.2, (0.52, 0.52, 0.52, 1.0)), (0.85, (0.90, 0.90, 0.90, 1.0))], -120)
        normal_out = _bump(vor.outputs["Distance"], 0.34, 0.012)

    elif key in ("studio_glass", "glass"):
        _set_bsdf_input(bsdf, "Base Color", (0.92, 0.96, 1.0, 1.0))
        _set_bsdf_input(bsdf, "Roughness", 0.04)
        _set_bsdf_input(bsdf, "IOR", 1.48)
        _set_bsdf_input(bsdf, ("Transmission Weight", "Transmission"), 0.92)

    else:  # concrete (default)
        noise = nodes.new("ShaderNodeTexNoise")
        noise.location = (-560, 160)
        noise.inputs["Scale"].default_value = 10.0
        noise.inputs["Detail"].default_value = 12.0
        noise.inputs["Roughness"].default_value = 0.65
        links.new(mapping.outputs["Vector"], noise.inputs["Vector"])

        color_out = _ramp(
            noise.outputs["Fac"],
            [(0.18, (0.20, 0.21, 0.22, 1.0)), (0.58, (0.36, 0.37, 0.38, 1.0)), (0.88, (0.50, 0.50, 0.49, 1.0))],
            220,
        )
        rough_out = _ramp(noise.outputs["Fac"], [(0.2, (0.58, 0.58, 0.58, 1.0)), (0.85, (0.90, 0.90, 0.90, 1.0))], -120)
        normal_out = _bump(noise.outputs["Fac"], 0.24, 0.016)

    if tint is not None and color_out is not None:
        prev_color = color_out
        mix_t = _make_mix_rgba(nodes, blend_type="MULTIPLY", factor=1.0, location=(20, 260))
        _, a_in, b_in, color_out = _mix_rgba_inputs(mix_t)
        links.new(prev_color, a_in)
        b_in.default_value = _ensure_rgba(tint)

    if tint is not None and key in ("studio_glass", "glass"):
        _set_bsdf_input(bsdf, "Base Color", _ensure_rgba(tint))

    if snow_amount and snow_amount > 0.0:
        color_out, rough_out, normal_out = _attach_snow_cap(
            nodes, links, color_out, rough_out, normal_out, snow_amount=snow_amount
        )

    if color_out is not None:
        links.new(color_out, bsdf.inputs["Base Color"])
    if rough_out is not None:
        if roughness_offset:
            add_r = nodes.new("ShaderNodeMath")
            add_r.operation = "ADD"
            add_r.use_clamp = True
            add_r.location = (120, -220)
            add_r.inputs[1].default_value = float(roughness_offset)
            links.new(rough_out, add_r.inputs[0])
            links.new(add_r.outputs["Value"], bsdf.inputs["Roughness"])
        else:
            links.new(rough_out, bsdf.inputs["Roughness"])
    if normal_out is not None:
        links.new(normal_out, bsdf.inputs["Normal"])
    if coat_weight is not None and key not in ("court_parquet", "parquet", "maple_wood", "dark_wood", "oak_wood", "wood"):
        _set_bsdf_input(bsdf, ("Coat Weight", "Clearcoat"), float(coat_weight))

    return mat


def apply_material(obj: Any, mat: Any) -> Any:
    """Assign a material cleanly to slot 0 of a Blender mesh/curve object."""
    if obj is None or getattr(obj, "data", None) is None:
        return obj
    mats = getattr(obj.data, "materials", None)
    if mats is None:
        return obj
    if len(mats) == 0:
        mats.append(mat)
    else:
        mats[0] = mat
    return obj
