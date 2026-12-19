"""Self-contained Blender 5.0 Unified 3D Cinema & Anime-Toon Core Kit.

Zero third-party dependencies (Python stdlib + ``bpy`` + ``mathutils`` only).
Auto-bundled as ``blender/_studio_cinema_kit.py`` so local Mac Blender 5.0 and
Google Colab Pro GPU ZIP workers behave identically.

Provides:
  A) CC0 glTF 3D model loader with automatic ground alignment.
  B) Articulated Hero 3D Humanoid Rig + bone-attached prop mounting + action motion library.
  C) Dual-style look switch (``photoreal`` | ``anime_toon``): 3-band Cel Shading,
     backfacing-culled Solidify ink outlines, Motion Blur, and Blender 5.0 Bloom compositor.
  D) Multi-shot Cinema Camera Director with DOF + deterministic impact shake + 3D VFX helpers.
"""

from __future__ import annotations

import json
import math
import os
import random
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple


# ---------------------------------------------------------------------------
# Internal helpers
# ---------------------------------------------------------------------------
def _candidate_workdirs(workdir: str | Path | None = None) -> list[Path]:
    cands: list[Path] = []
    if workdir:
        cands.append(Path(workdir))
    env_wd = os.environ.get("STUDIO_WORKDIR")
    if env_wd:
        cands.append(Path(env_wd))
    here = Path(__file__).resolve().parent
    cands.extend([here.parent, here, Path.cwd()])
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


def _resolve_model_path(model_ref: str | Path, workdir: str | Path | None = None) -> Path | None:
    ref_str = str(model_ref).strip()
    if not ref_str:
        return None
    direct = Path(ref_str)
    if direct.is_file():
        return direct.resolve()
    for base in _candidate_workdirs(workdir):
        idx_path = base / "blender" / "textures" / "pbr_index.json"
        if idx_path.is_file():
            try:
                data = json.loads(idx_path.read_text(encoding="utf-8"))
                models = data.get("models") if isinstance(data, dict) else None
                if isinstance(models, dict) and ref_str in models:
                    entry = models[ref_str]
                    rel = entry.get("gltf") if isinstance(entry, dict) else str(entry)
                    cand = (base / str(rel)).resolve()
                    if cand.is_file():
                        return cand
            except Exception:
                pass
        for rel in (ref_str, f"blender/models/{ref_str}"):
            cand = base / rel
            if cand.is_file():
                return cand.resolve()
            if cand.is_dir():
                gltfs = sorted(list(cand.glob("*.gltf")) + list(cand.glob("*.glb")))
                if gltfs:
                    return gltfs[0].resolve()
    return None


def _ensure_rgba(color: Sequence[float], alpha: float = 1.0) -> Tuple[float, float, float, float]:
    vals = [float(c) for c in color]
    if len(vals) == 3:
        return (vals[0], vals[1], vals[2], float(alpha))
    if len(vals) >= 4:
        return (vals[0], vals[1], vals[2], vals[3])
    return (0.8, 0.8, 0.8, float(alpha))


def _ensure_node_tree(datablock: Any) -> Any:
    tree = getattr(datablock, "node_tree", None)
    if tree is None:
        try:
            datablock.use_nodes = True
        except Exception:
            pass
        tree = getattr(datablock, "node_tree", None)
    return tree


def _set_bsdf_input(bsdf: Any, names: str | tuple[str, ...], value: Any) -> bool:
    cands = (names,) if isinstance(names, str) else names
    for name in cands:
        sock = bsdf.inputs.get(name)
        if sock is not None:
            sock.default_value = value
            return True
    return False


def _smooth_shade(obj: Any) -> None:
    if obj and obj.type == "MESH" and obj.data:
        for poly in obj.data.polygons:
            poly.use_smooth = True


def _make_principled_mat(
    name: str,
    color: Sequence[float],
    *,
    roughness: float = 0.48,
    metallic: float = 0.0,
    coat_weight: float = 0.0,
    emission_color: Sequence[float] | None = None,
    emission_strength: float = 0.0,
) -> Any:
    import bpy

    existing = bpy.data.materials.get(name)
    if existing is not None:
        return existing
    mat = bpy.data.materials.new(name=name)
    tree = _ensure_node_tree(mat)
    nodes = tree.nodes
    links = tree.links
    nodes.clear()
    out = nodes.new("ShaderNodeOutputMaterial")
    out.location = (420, 0)
    bsdf = nodes.new("ShaderNodeBsdfPrincipled")
    bsdf.location = (120, 0)
    _set_bsdf_input(bsdf, "Base Color", _ensure_rgba(color))
    _set_bsdf_input(bsdf, "Roughness", float(roughness))
    _set_bsdf_input(bsdf, "Metallic", float(metallic))
    if coat_weight > 0.0:
        _set_bsdf_input(bsdf, ("Coat Weight", "Clearcoat"), float(coat_weight))
    if emission_color is not None and emission_strength > 0.0:
        _set_bsdf_input(bsdf, ("Emission Color", "Emission"), _ensure_rgba(emission_color))
        _set_bsdf_input(bsdf, "Emission Strength", float(emission_strength))
    links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])
    return mat


def _make_emissive_mat(name: str, color: Sequence[float], strength: float = 4.0) -> Any:
    import bpy

    existing = bpy.data.materials.get(name)
    if existing is not None:
        return existing
    mat = bpy.data.materials.new(name=name)
    tree = _ensure_node_tree(mat)
    nodes = tree.nodes
    links = tree.links
    nodes.clear()
    out = nodes.new("ShaderNodeOutputMaterial")
    em = nodes.new("ShaderNodeEmission")
    em.inputs["Color"].default_value = _ensure_rgba(color)
    em.inputs["Strength"].default_value = float(strength)
    links.new(em.outputs["Emission"], out.inputs["Surface"])
    return mat


def _assign_mat(obj: Any, mat: Any) -> Any:
    if obj is None or getattr(obj, "data", None) is None:
        return obj
    mats = obj.data.materials
    if len(mats) == 0:
        mats.append(mat)
    else:
        mats[0] = mat
    return obj


# ---------------------------------------------------------------------------
# A) CC0 Poly Haven glTF 3D Model Loader
# ---------------------------------------------------------------------------
def import_pbr_model(
    model_ref: str | Path,
    name: str | None = None,
    *,
    location: Sequence[float] = (0.0, 0.0, 0.0),
    rotation_deg: Sequence[float] = (0.0, 0.0, 0.0),
    scale: float | Sequence[float] = 1.0,
    ground_align: bool = True,
    workdir: str | Path | None = None,
) -> Any:
    """Import a CC0 glTF/GLB 3D model, wrap it in a clean Empty, and align its base to Z."""
    import bpy
    from mathutils import Vector

    gltf_path = _resolve_model_path(model_ref, workdir=workdir)
    if gltf_path is None:
        raise FileNotFoundError(f"3D glTF model bulunamadı: {model_ref}")

    before_objs = set(bpy.data.objects)
    bpy.ops.import_scene.gltf(filepath=str(gltf_path))
    new_objs = [o for o in bpy.data.objects if o not in before_objs]
    if not new_objs:
        raise RuntimeError(f"glTF içe aktarma boş döndü: {gltf_path}")

    root_objs = [o for o in new_objs if o.parent not in new_objs]
    wrapper_name = name or Path(gltf_path).stem
    wrapper = bpy.data.objects.new(wrapper_name, None)
    bpy.context.collection.objects.link(wrapper)

    for ro in root_objs:
        ro.parent = wrapper

    if isinstance(scale, (int, float)):
        wrapper.scale = (float(scale), float(scale), float(scale))
    else:
        wrapper.scale = (float(scale[0]), float(scale[1]), float(scale[2]))

    wrapper.rotation_euler = (
        math.radians(float(rotation_deg[0])),
        math.radians(float(rotation_deg[1])),
        math.radians(float(rotation_deg[2])),
    )
    wrapper.location = (float(location[0]), float(location[1]), float(location[2]))

    if ground_align:
        bpy.context.view_layer.update()
        min_z = None
        for o in new_objs:
            if o.type != "MESH" or not o.bound_box:
                continue
            for corner in o.bound_box:
                world_pt = o.matrix_world @ Vector(corner)
                if min_z is None or world_pt.z < min_z:
                    min_z = world_pt.z
        if min_z is not None:
            wrapper.location.z += float(location[2]) - min_z

    return wrapper


# ---------------------------------------------------------------------------
# B) Articulated Hero 3D Humanoid Rig + Prop Mounting + Action Motion Library
# ---------------------------------------------------------------------------
def _make_capsule_mesh(
    name: str,
    radius_bottom: float,
    radius_top: float,
    height: float,
    mat: Any,
    *,
    bevel_width: float = 0.015,
    flatten_y: float = 1.0,
) -> Any:
    import bpy

    bpy.ops.mesh.primitive_cone_add(
        vertices=18,
        radius1=radius_bottom,
        radius2=radius_top,
        depth=height,
        location=(0.0, 0.0, 0.0),
    )
    obj = bpy.context.active_object
    obj.name = name
    if abs(flatten_y - 1.0) > 1e-4:
        obj.scale.y = flatten_y
        bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)
    if bevel_width > 0.0:
        bev = obj.modifiers.new(name="Bevel", type="BEVEL")
        bev.width = bevel_width
        bev.segments = 2
        bev.limit_method = "ANGLE"
    _smooth_shade(obj)
    _assign_mat(obj, mat)
    return obj


def _parent_to_bone(child: Any, arm_obj: Any, bone_name: str, local_offset: Sequence[float] = (0.0, 0.0, 0.0), local_rot_deg: Sequence[float] = (0.0, 0.0, 0.0)) -> None:
    """Attach an object rigidly to an armature bone cleanly in Blender 5.0."""
    child.parent = arm_obj
    child.parent_type = "BONE"
    child.parent_bone = bone_name
    child.matrix_parent_inverse.identity()
    # Bone-space origin sits at the bone TAIL in Blender; shift -length along Y to center at bone
    bone = arm_obj.data.bones.get(bone_name)
    tail_shift = -bone.length if bone is not None else 0.0
    child.location = (float(local_offset[0]), float(local_offset[1]) + tail_shift, float(local_offset[2]))
    child.rotation_euler = (
        math.radians(float(local_rot_deg[0])),
        math.radians(float(local_rot_deg[1])),
        math.radians(float(local_rot_deg[2])),
    )


def create_hero_character(
    name: str,
    *,
    height: float = 1.80,
    location: Sequence[float] = (0.0, 0.0, 0.0),
    rotation_z_deg: float = 0.0,
    primary_color: Sequence[float] = (0.07, 0.08, 0.11),
    accent_color: Sequence[float] = (0.42, 0.18, 0.96),
    skin_color: Sequence[float] = (0.82, 0.64, 0.52),
    hair_color: Sequence[float] = (0.04, 0.04, 0.06),
    eye_glow: Sequence[float] = (0.24, 0.90, 1.0),
    coat: bool = True,
    hair_spiky: bool = False,
) -> Dict[str, Any]:
    """Build an articulated stylized-hero 3D humanoid rig with sculpted beveled armor/coat & glowing eyes."""
    import bpy

    s = float(height) / 1.80

    # Bone layout: (name, parent, head, tail) — character faces +Y
    bone_specs = [
        ("pelvis",    None,        (0.00, 0.00, 0.94 * s), (0.00, 0.00, 1.08 * s)),
        ("spine",     "pelvis",    (0.00, 0.00, 1.08 * s), (0.00, 0.00, 1.26 * s)),
        ("chest",     "spine",     (0.00, 0.00, 1.26 * s), (0.00, 0.00, 1.48 * s)),
        ("neck",      "chest",     (0.00, 0.00, 1.48 * s), (0.00, 0.00, 1.56 * s)),
        ("head",      "neck",      (0.00, 0.00, 1.56 * s), (0.00, 0.00, 1.80 * s)),
        ("arm_l",     "chest",     (-0.22 * s, 0.00, 1.44 * s), (-0.30 * s, 0.02 * s, 1.15 * s)),
        ("forearm_l", "arm_l",     (-0.30 * s, 0.02 * s, 1.15 * s), (-0.34 * s, 0.06 * s, 0.90 * s)),
        ("hand_l",    "forearm_l", (-0.34 * s, 0.06 * s, 0.90 * s), (-0.35 * s, 0.08 * s, 0.80 * s)),
        ("arm_r",     "chest",     (0.22 * s, 0.00, 1.44 * s), (0.30 * s, 0.02 * s, 1.15 * s)),
        ("forearm_r", "arm_r",     (0.30 * s, 0.02 * s, 1.15 * s), (0.34 * s, 0.06 * s, 0.90 * s)),
        ("hand_r",    "forearm_r", (0.34 * s, 0.06 * s, 0.90 * s), (0.35 * s, 0.08 * s, 0.80 * s)),
        ("thigh_l",   "pelvis",    (-0.11 * s, 0.00, 0.92 * s), (-0.12 * s, 0.02 * s, 0.50 * s)),
        ("shin_l",    "thigh_l",   (-0.12 * s, 0.02 * s, 0.50 * s), (-0.12 * s, -0.02 * s, 0.11 * s)),
        ("foot_l",    "shin_l",    (-0.12 * s, -0.02 * s, 0.11 * s), (-0.12 * s, 0.16 * s, 0.04 * s)),
        ("thigh_r",   "pelvis",    (0.11 * s, 0.00, 0.92 * s), (0.12 * s, 0.02 * s, 0.50 * s)),
        ("shin_r",    "thigh_r",   (0.12 * s, 0.02 * s, 0.50 * s), (0.12 * s, -0.02 * s, 0.11 * s)),
        ("foot_r",    "shin_r",    (0.12 * s, -0.02 * s, 0.11 * s), (0.12 * s, 0.16 * s, 0.04 * s)),
        ("cape_l",    "pelvis",    (-0.08 * s, -0.10 * s, 0.96 * s), (-0.14 * s, -0.22 * s, 0.34 * s)),
        ("cape_r",    "pelvis",    (0.08 * s, -0.10 * s, 0.96 * s), (0.14 * s, -0.22 * s, 0.34 * s)),
    ]

    arm_data = bpy.data.armatures.new(f"{name}_ArmData")
    arm_obj = bpy.data.objects.new(f"{name}_Rig", arm_data)
    bpy.context.collection.objects.link(arm_obj)
    bpy.context.view_layer.objects.active = arm_obj
    bpy.ops.object.mode_set(mode="EDIT")
    ebones = arm_data.edit_bones
    created: Dict[str, Any] = {}
    for bname, parent, head, tail in bone_specs:
        eb = ebones.new(bname)
        eb.head = head
        eb.tail = tail
        if parent and parent in created:
            eb.parent = created[parent]
        created[bname] = eb
    bpy.ops.object.mode_set(mode="OBJECT")

    # Materials
    mat_primary = _make_principled_mat(f"{name}_Primary", primary_color, roughness=0.46, coat_weight=0.14)
    mat_accent = _make_principled_mat(
        f"{name}_Accent", accent_color, roughness=0.30, metallic=0.25,
        emission_color=accent_color, emission_strength=0.45,
    )
    mat_skin = _make_principled_mat(f"{name}_Skin", skin_color, roughness=0.58)
    mat_hair = _make_principled_mat(f"{name}_Hair", hair_color, roughness=0.42)
    mat_boot = _make_principled_mat(f"{name}_Boot", (0.04, 0.045, 0.055), roughness=0.35, coat_weight=0.22)
    mat_eye = _make_emissive_mat(f"{name}_EyeGlow", eye_glow, strength=5.5)

    meshes: List[Any] = []

    def _attach_part(obj: Any, bone: str, offset=(0.0, 0.0, 0.0), rot_deg=(0.0, 0.0, 0.0)) -> None:
        _parent_to_bone(obj, arm_obj, bone, local_offset=offset, local_rot_deg=rot_deg)
        meshes.append(obj)

    # Torso segments (bone +Y points along head->tail)
    pelvis_m = _make_capsule_mesh(f"{name}_Pelvis", 0.145 * s, 0.155 * s, 0.18 * s, mat_primary, flatten_y=0.72)
    _attach_part(pelvis_m, "pelvis", offset=(0, 0.07 * s, 0), rot_deg=(-90, 0, 0))

    waist_m = _make_capsule_mesh(f"{name}_Belt", 0.152 * s, 0.145 * s, 0.07 * s, mat_accent, bevel_width=0.008, flatten_y=0.74)
    _attach_part(waist_m, "pelvis", offset=(0, 0.12 * s, 0), rot_deg=(-90, 0, 0))

    spine_m = _make_capsule_mesh(f"{name}_Spine", 0.140 * s, 0.165 * s, 0.21 * s, mat_primary, flatten_y=0.68)
    _attach_part(spine_m, "spine", offset=(0, 0.09 * s, 0), rot_deg=(-90, 0, 0))

    chest_m = _make_capsule_mesh(f"{name}_Chest", 0.168 * s, 0.205 * s, 0.25 * s, mat_primary, flatten_y=0.66)
    _attach_part(chest_m, "chest", offset=(0, 0.11 * s, 0), rot_deg=(-90, 0, 0))

    # High collar / shoulder pauldrons
    collar_m = _make_capsule_mesh(f"{name}_Collar", 0.135 * s, 0.152 * s, 0.10 * s, mat_accent, bevel_width=0.01)
    _attach_part(collar_m, "chest", offset=(0, 0.24 * s, 0), rot_deg=(-90, 0, 0))

    for side_tag, sx in (("L", -1.0), ("R", 1.0)):
        bpy.ops.mesh.primitive_uv_sphere_add(segments=16, ring_count=10, radius=0.088 * s)
        pauld = bpy.context.active_object
        pauld.name = f"{name}_Shoulder_{side_tag}"
        pauld.scale = (1.15, 0.95, 0.80)
        _smooth_shade(pauld)
        _assign_mat(pauld, mat_accent if not coat else mat_primary)
        _attach_part(pauld, "chest", offset=(sx * 0.20 * s, 0.18 * s, 0), rot_deg=(-90, 0, 0))

    # Neck & Head
    neck_m = _make_capsule_mesh(f"{name}_Neck", 0.056 * s, 0.050 * s, 0.11 * s, mat_skin, bevel_width=0.0)
    _attach_part(neck_m, "neck", offset=(0, 0.04 * s, 0), rot_deg=(-90, 0, 0))

    bpy.ops.mesh.primitive_uv_sphere_add(segments=24, ring_count=16, radius=0.118 * s)
    head_m = bpy.context.active_object
    head_m.name = f"{name}_Head"
    head_m.scale = (0.92, 1.02, 1.12)
    _smooth_shade(head_m)
    _assign_mat(head_m, mat_skin)
    _attach_part(head_m, "head", offset=(0, 0.12 * s, 0.0), rot_deg=(0, 0, 0))

    # Glowing anime eyes (facing +Y -> local Z in bone space points backward/forward depending on roll; place on +Z/-Z check below)
    for tag, ex in (("L", -0.042 * s), ("R", 0.042 * s)):
        bpy.ops.mesh.primitive_uv_sphere_add(segments=12, ring_count=8, radius=0.020 * s)
        eye = bpy.context.active_object
        eye.name = f"{name}_Eye_{tag}"
        eye.scale = (1.15, 0.55, 0.65)
        _assign_mat(eye, mat_eye)
        _attach_part(eye, "head", offset=(ex, 0.13 * s, 0.105 * s), rot_deg=(0, 0, 0))

    # Hair crown + optional anime spikes
    bpy.ops.mesh.primitive_uv_sphere_add(segments=20, ring_count=12, radius=0.132 * s)
    hair_m = bpy.context.active_object
    hair_m.name = f"{name}_HairCrown"
    hair_m.scale = (0.98, 1.06, 0.96)
    _smooth_shade(hair_m)
    _assign_mat(hair_m, mat_hair)
    _attach_part(hair_m, "head", offset=(0, 0.19 * s, -0.025 * s), rot_deg=(0, 0, 0))

    spike_count = 9 if hair_spiky else 6
    for i in range(spike_count):
        ang = (i / spike_count) * math.tau
        bpy.ops.mesh.primitive_cone_add(
            vertices=6,
            radius1=(0.042 if hair_spiky else 0.036) * s,
            radius2=0.004 * s,
            depth=(0.18 if hair_spiky else 0.11) * s,
        )
        sp = bpy.context.active_object
        sp.name = f"{name}_HairSpike_{i}"
        _smooth_shade(sp)
        _assign_mat(sp, mat_hair)
        off_x = math.sin(ang) * 0.075 * s
        off_z = -math.cos(ang) * 0.075 * s
        pitch = -45.0 if hair_spiky else -125.0
        _attach_part(sp, "head", offset=(off_x, 0.21 * s, off_z), rot_deg=(pitch, 0, math.degrees(ang) * 0.5))

    # Arms / Forearms / Gloved Hands
    for side in ("l", "r"):
        arm_m = _make_capsule_mesh(f"{name}_Arm_{side}", 0.058 * s, 0.048 * s, 0.29 * s, mat_primary, bevel_width=0.008)
        _attach_part(arm_m, f"arm_{side}", offset=(0, 0.145 * s, 0), rot_deg=(-90, 0, 0))
        fa_m = _make_capsule_mesh(f"{name}_Forearm_{side}", 0.047 * s, 0.038 * s, 0.25 * s, mat_accent if side == "r" and not coat else mat_primary, bevel_width=0.006)
        _attach_part(fa_m, f"forearm_{side}", offset=(0, 0.125 * s, 0), rot_deg=(-90, 0, 0))
        bpy.ops.mesh.primitive_uv_sphere_add(segments=12, ring_count=8, radius=0.046 * s)
        hd_m = bpy.context.active_object
        hd_m.name = f"{name}_Hand_{side}"
        _smooth_shade(hd_m)
        _assign_mat(hd_m, mat_boot if coat else mat_skin)
        _attach_part(hd_m, f"hand_{side}", offset=(0, 0.045 * s, 0), rot_deg=(0, 0, 0))

    # Legs / Shins / Boots
    for side in ("l", "r"):
        th_m = _make_capsule_mesh(f"{name}_Thigh_{side}", 0.095 * s, 0.072 * s, 0.44 * s, mat_primary, bevel_width=0.012)
        _attach_part(th_m, f"thigh_{side}", offset=(0, 0.21 * s, 0), rot_deg=(-90, 0, 0))
        sh_m = _make_capsule_mesh(f"{name}_Shin_{side}", 0.072 * s, 0.052 * s, 0.40 * s, mat_boot, bevel_width=0.010)
        _attach_part(sh_m, f"shin_{side}", offset=(0, 0.195 * s, 0), rot_deg=(-90, 0, 0))
        ft_m = _make_capsule_mesh(f"{name}_Foot_{side}", 0.062 * s, 0.048 * s, 0.20 * s, mat_boot, bevel_width=0.010, flatten_y=0.52)
        _attach_part(ft_m, f"foot_{side}", offset=(0, 0.075 * s, 0), rot_deg=(-90, 0, 0))

    # Split Trench Coat / Martial Haori Tails
    if coat:
        for side in ("l", "r"):
            ct_m = _make_capsule_mesh(f"{name}_CoatTail_{side}", 0.11 * s, 0.16 * s, 0.64 * s, mat_primary, bevel_width=0.008, flatten_y=0.18)
            _attach_part(ct_m, f"cape_{side}", offset=(0, 0.32 * s, 0), rot_deg=(-90, 0, 0))

    arm_obj.location = (float(location[0]), float(location[1]), float(location[2]))
    arm_obj.rotation_euler = (0.0, 0.0, math.radians(float(rotation_z_deg)))

    return {
        "name": name,
        "armature": arm_obj,
        "meshes": meshes,
        "height": height,
        "primary_color": primary_color,
        "accent_color": accent_color,
    }


def attach_prop_to_hand(
    prop_obj: Any,
    char: Dict[str, Any],
    *,
    side: str = "R",
    offset: Sequence[float] = (0.0, 0.0, 0.0),
    rotation_deg: Sequence[float] = (0.0, 0.0, 0.0),
) -> Any:
    """Mount a 3D weapon/prop (e.g., CC0 katana) onto a character's hand bone."""
    arm_obj = char["armature"]
    bone_name = "hand_r" if str(side).upper() == "R" else "hand_l"
    _parent_to_bone(prop_obj, arm_obj, bone_name, local_offset=offset, local_rot_deg=rotation_deg)
    return prop_obj


# Action pose dictionary: {bone_name: (rx_deg, ry_deg, rz_deg)}
_ACTION_POSES: Dict[str, List[Tuple[float, Dict[str, Tuple[float, float, float]], float]]] = {
    "idle_combat": [
        (0.0, {"spine": (8, 0, -10), "chest": (6, 0, -12), "head": (-8, 0, 18), "arm_l": (-35, 12, 20), "forearm_l": (-55, 0, 10), "arm_r": (-20, -18, -22), "forearm_r": (-45, 0, -12), "thigh_l": (-18, 0, 8), "shin_l": (22, 0, 0), "thigh_r": (16, 0, -8), "shin_r": (12, 0, 0), "cape_l": (16, -8, 0), "cape_r": (20, 10, 0)}, 0.0),
        (0.5, {"spine": (11, 0, -12), "chest": (8, 0, -15), "head": (-10, 0, 20), "arm_l": (-40, 14, 24), "forearm_l": (-62, 0, 12), "arm_r": (-24, -22, -26), "forearm_r": (-52, 0, -12), "thigh_l": (-22, 0, 8), "shin_l": (26, 0, 0), "thigh_r": (18, 0, -8), "shin_r": (16, 0, 0), "cape_l": (26, -14, 0), "cape_r": (30, 14, 0)}, -0.04),
        (1.0, {"spine": (8, 0, -10), "chest": (6, 0, -12), "head": (-8, 0, 18), "arm_l": (-35, 12, 20), "forearm_l": (-55, 0, 10), "arm_r": (-20, -18, -22), "forearm_r": (-45, 0, -12), "thigh_l": (-18, 0, 8), "shin_l": (22, 0, 0), "thigh_r": (16, 0, -8), "shin_r": (12, 0, 0), "cape_l": (16, -8, 0), "cape_r": (20, 10, 0)}, 0.0),
    ],
    "run_sprint": [
        (0.0, {"spine": (26, 0, 14), "chest": (14, 0, 16), "head": (-24, 0, -12), "arm_l": (-60, 0, 0), "forearm_l": (-75, 0, 0), "arm_r": (50, 0, 0), "forearm_r": (-55, 0, 0), "thigh_l": (52, 0, 0), "shin_l": (48, 0, 0), "thigh_r": (-48, 0, 0), "shin_r": (16, 0, 0), "cape_l": (42, -10, 0), "cape_r": (46, 12, 0)}, 0.05),
        (0.25, {"spine": (28, 0, 0), "chest": (15, 0, 0), "head": (-25, 0, 0), "arm_l": (0, 0, 0), "forearm_l": (-65, 0, 0), "arm_r": (0, 0, 0), "forearm_r": (-65, 0, 0), "thigh_l": (8, 0, 0), "shin_l": (22, 0, 0), "thigh_r": (8, 0, 0), "shin_r": (22, 0, 0), "cape_l": (50, -14, 0), "cape_r": (52, 16, 0)}, -0.04),
        (0.5, {"spine": (26, 0, -14), "chest": (14, 0, -16), "head": (-24, 0, 12), "arm_l": (50, 0, 0), "forearm_l": (-55, 0, 0), "arm_r": (-60, 0, 0), "forearm_r": (-75, 0, 0), "thigh_l": (-48, 0, 0), "shin_l": (16, 0, 0), "thigh_r": (52, 0, 0), "shin_r": (48, 0, 0), "cape_l": (45, -12, 0), "cape_r": (42, 10, 0)}, 0.05),
        (1.0, {"spine": (26, 0, 14), "chest": (14, 0, 16), "head": (-24, 0, -12), "arm_l": (-60, 0, 0), "forearm_l": (-75, 0, 0), "arm_r": (50, 0, 0), "forearm_r": (-55, 0, 0), "thigh_l": (52, 0, 0), "shin_l": (48, 0, 0), "thigh_r": (-48, 0, 0), "shin_r": (16, 0, 0), "cape_l": (42, -10, 0), "cape_r": (46, 12, 0)}, 0.05),
    ],
    "jump_slash": [
        (0.0, {"spine": (20, 0, -28), "chest": (12, 0, -32), "head": (-14, 0, 34), "arm_r": (-135, -24, -20), "forearm_r": (-32, 0, 0), "arm_l": (-40, 28, 30), "forearm_l": (-48, 0, 0), "thigh_l": (-42, 0, 10), "shin_l": (58, 0, 0), "thigh_r": (24, 0, -10), "shin_r": (36, 0, 0), "cape_l": (32, -16, 0), "cape_r": (36, 18, 0)}, 0.0),
        (0.45, {"spine": (-8, 0, -36), "chest": (-10, 0, -40), "head": (10, 0, 42), "arm_r": (-155, -28, -32), "forearm_r": (-20, 0, 0), "arm_l": (-30, 34, 42), "forearm_l": (-40, 0, 0), "thigh_l": (-64, 0, 12), "shin_l": (82, 0, 0), "thigh_r": (34, 0, -12), "shin_r": (52, 0, 0), "cape_l": (55, -24, 0), "cape_r": (60, 26, 0)}, 0.72),
        (0.75, {"spine": (34, 0, 38), "chest": (22, 0, 42), "head": (-26, 0, -46), "arm_r": (-46, 32, 46), "forearm_r": (-16, 0, 0), "arm_l": (48, -16, -24), "forearm_l": (-42, 0, 0), "thigh_l": (-26, 0, 8), "shin_l": (38, 0, 0), "thigh_r": (38, 0, -12), "shin_r": (28, 0, 0), "cape_l": (64, 22, 0), "cape_r": (56, -20, 0)}, 0.25),
        (1.0, {"spine": (24, 0, 32), "chest": (16, 0, 28), "head": (-20, 0, -34), "arm_r": (-35, 22, 34), "forearm_r": (-28, 0, 0), "arm_l": (28, -12, -16), "forearm_l": (-38, 0, 0), "thigh_l": (-28, 0, 8), "shin_l": (36, 0, 0), "thigh_r": (28, 0, -8), "shin_r": (22, 0, 0), "cape_l": (36, 12, 0), "cape_r": (32, -10, 0)}, 0.0),
    ],
    "power_charge": [
        (0.0, {"spine": (14, 0, 0), "chest": (8, 0, 0), "head": (-12, 0, 0), "arm_l": (-52, 24, 34), "forearm_l": (-78, 0, -28), "arm_r": (-52, -24, -34), "forearm_r": (-78, 0, 28), "thigh_l": (-28, 0, 14), "shin_l": (34, 0, 0), "thigh_r": (-28, 0, -14), "shin_r": (34, 0, 0), "cape_l": (28, -16, 0), "cape_r": (28, 16, 0)}, -0.06),
        (0.5, {"spine": (-12, 0, 0), "chest": (-10, 0, 0), "head": (-6, 0, 0), "arm_l": (-88, 36, 22), "forearm_l": (-46, 0, -34), "arm_r": (-88, -36, -22), "forearm_r": (-46, 0, 34), "thigh_l": (-34, 0, 18), "shin_l": (44, 0, 0), "thigh_r": (-34, 0, -18), "shin_r": (44, 0, 0), "cape_l": (56, -28, 0), "cape_r": (56, 28, 0)}, -0.10),
        (1.0, {"spine": (10, 0, 0), "chest": (6, 0, 0), "head": (-10, 0, 0), "arm_l": (-58, 26, 30), "forearm_l": (-72, 0, -26), "arm_r": (-58, -26, -30), "forearm_r": (-72, 0, 26), "thigh_l": (-30, 0, 16), "shin_l": (38, 0, 0), "thigh_r": (-30, 0, -16), "shin_r": (38, 0, 0), "cape_l": (42, -22, 0), "cape_r": (42, 22, 0)}, -0.06),
    ],
    "punch_combo": [
        (0.0, {"spine": (12, 0, -26), "chest": (8, 0, -28), "head": (-10, 0, 32), "arm_r": (-88, -10, 12), "forearm_r": (-12, 0, 0), "arm_l": (-38, 20, 24), "forearm_l": (-88, 0, 0), "thigh_l": (-26, 0, 8), "shin_l": (28, 0, 0), "thigh_r": (22, 0, -8), "shin_r": (14, 0, 0), "cape_l": (34, -18, 0), "cape_r": (30, 16, 0)}, 0.0),
        (0.5, {"spine": (14, 0, 32), "chest": (10, 0, 36), "head": (-12, 0, -38), "arm_l": (-92, 12, -14), "forearm_l": (-8, 0, 0), "arm_r": (-38, -20, -24), "forearm_r": (-88, 0, 0), "thigh_l": (22, 0, 8), "shin_l": (14, 0, 0), "thigh_r": (-26, 0, -8), "shin_r": (28, 0, 0), "cape_l": (32, 18, 0), "cape_r": (38, -18, 0)}, 0.02),
        (1.0, {"spine": (12, 0, -26), "chest": (8, 0, -28), "head": (-10, 0, 32), "arm_r": (-88, -10, 12), "forearm_r": (-12, 0, 0), "arm_l": (-38, 20, 24), "forearm_l": (-88, 0, 0), "thigh_l": (-26, 0, 8), "shin_l": (28, 0, 0), "thigh_r": (22, 0, -8), "shin_r": (14, 0, 0), "cape_l": (34, -18, 0), "cape_r": (30, 16, 0)}, 0.0),
    ],
    "jump_shot": [
        (0.0, {"spine": (18, 0, 0), "chest": (10, 0, 0), "head": (-18, 0, 0), "arm_r": (-58, 0, 0), "forearm_r": (-64, 0, 0), "arm_l": (-56, 0, 0), "forearm_l": (-62, 0, 0), "thigh_l": (-36, 0, 0), "shin_l": (56, 0, 0), "thigh_r": (-36, 0, 0), "shin_r": (56, 0, 0)}, -0.14),
        (0.55, {"spine": (-6, 0, 0), "chest": (-6, 0, 0), "head": (-16, 0, 0), "arm_r": (-150, 0, 0), "forearm_r": (-18, 0, 0), "arm_l": (-135, 10, 0), "forearm_l": (-26, 0, 0), "thigh_l": (8, 0, 0), "shin_l": (14, 0, 0), "thigh_r": (6, 0, 0), "shin_r": (10, 0, 0)}, 0.56),
        (1.0, {"spine": (6, 0, 0), "chest": (4, 0, 0), "head": (-10, 0, 0), "arm_r": (-128, 0, 0), "forearm_r": (-6, 0, 0), "arm_l": (-92, 12, 0), "forearm_l": (-22, 0, 0), "thigh_l": (-10, 0, 0), "shin_l": (18, 0, 0), "thigh_r": (-10, 0, 0), "shin_r": (18, 0, 0)}, 0.0),
    ],
    "walk_dramatic": [
        (0.0, {"spine": (6, 0, 6), "chest": (4, 0, 8), "head": (-6, 0, -6), "arm_l": (-22, 0, 6), "forearm_l": (-18, 0, 0), "arm_r": (20, 0, -6), "forearm_r": (-16, 0, 0), "thigh_l": (26, 0, 0), "shin_l": (18, 0, 0), "thigh_r": (-24, 0, 0), "shin_r": (10, 0, 0), "cape_l": (20, -6, 0), "cape_r": (24, 6, 0)}, 0.02),
        (0.5, {"spine": (6, 0, -6), "chest": (4, 0, -8), "head": (-6, 0, 6), "arm_l": (20, 0, 6), "forearm_l": (-16, 0, 0), "arm_r": (-22, 0, -6), "forearm_r": (-18, 0, 0), "thigh_l": (-24, 0, 0), "shin_l": (10, 0, 0), "thigh_r": (26, 0, 0), "shin_r": (18, 0, 0), "cape_l": (24, -6, 0), "cape_r": (20, 6, 0)}, 0.02),
        (1.0, {"spine": (6, 0, 6), "chest": (4, 0, 8), "head": (-6, 0, -6), "arm_l": (-22, 0, 6), "forearm_l": (-18, 0, 0), "arm_r": (20, 0, -6), "forearm_r": (-16, 0, 0), "thigh_l": (26, 0, 0), "shin_l": (18, 0, 0), "thigh_r": (-24, 0, 0), "shin_r": (10, 0, 0), "cape_l": (20, -6, 0), "cape_r": (24, 6, 0)}, 0.02),
    ],
}


def animate_character_action(
    char: Dict[str, Any],
    action: str,
    start_frame: int,
    end_frame: int,
    *,
    root_start: Sequence[float] | None = None,
    root_end: Sequence[float] | None = None,
    facing_deg: float | None = None,
    intensity: float = 1.0,
) -> None:
    """Keyframe a full-body action pose sequence onto a hero character armature."""
    from mathutils import Vector

    arm_obj = char["armature"]
    pose_list = _ACTION_POSES.get(str(action or "idle_combat").strip().lower(), _ACTION_POSES["idle_combat"])
    f0 = max(1, int(start_frame))
    f1 = max(f0 + 1, int(end_frame))
    base_loc = Vector(root_start) if root_start is not None else arm_obj.location.copy()
    end_loc = Vector(root_end) if root_end is not None else base_loc.copy()

    if facing_deg is not None:
        arm_obj.rotation_euler.z = math.radians(float(facing_deg))
        arm_obj.keyframe_insert(data_path="rotation_euler", frame=f0)
        arm_obj.keyframe_insert(data_path="rotation_euler", frame=f1)

    for pb in arm_obj.pose.bones:
        pb.rotation_mode = "XYZ"

    for frac, bone_map, dz in pose_list:
        fr = max(f0, min(f1, int(round(f0 + frac * (f1 - f0)))))
        loc = base_loc.lerp(end_loc, frac)
        loc.z += float(dz) * float(intensity)
        arm_obj.location = loc
        arm_obj.keyframe_insert(data_path="location", frame=fr)
        for bname, rot_deg in bone_map.items():
            pb = arm_obj.pose.bones.get(bname)
            if pb is None:
                continue
            pb.rotation_euler = (
                math.radians(rot_deg[0] * intensity),
                math.radians(rot_deg[1] * intensity),
                math.radians(rot_deg[2] * intensity),
            )
            pb.keyframe_insert(data_path="rotation_euler", frame=fr)


# ---------------------------------------------------------------------------
# C) Dual-Style Look System (photoreal | anime_toon) & Blender 5.0 Compositor
# ---------------------------------------------------------------------------
def setup_bloom_compositor(
    scene: Any,
    *,
    threshold: float = 1.15,
    strength: float = 0.55,
    size: float = 0.65,
) -> Any:
    """Attach a Blender 5.0 native CompositorNodeGlare bloom graph (no deprecated Composite node)."""
    import bpy

    if hasattr(scene, "use_nodes") and getattr(scene, "compositing_node_group", None) is None:
        pass
    ng = bpy.data.node_groups.new(f"CinemaComp_{scene.name}", "CompositorNodeTree")
    ng.interface.new_socket(name="Image", in_out="OUTPUT", socket_type="NodeSocketColor")
    scene.compositing_node_group = ng

    nodes = ng.nodes
    links = ng.links
    rl = nodes.new("CompositorNodeRLayers")
    rl.location = (-360, 0)
    glare = nodes.new("CompositorNodeGlare")
    glare.location = (0, 0)
    out = nodes.new("NodeGroupOutput")
    out.location = (340, 0)

    type_sock = glare.inputs.get("Type")
    if type_sock is not None:
        for choice in ("Bloom", "Fog Glow"):
            try:
                type_sock.default_value = choice
                break
            except Exception:
                continue
    for sname, val in (("Threshold", threshold), ("Strength", strength), ("Size", size)):
        sock = glare.inputs.get(sname)
        if sock is not None:
            try:
                sock.default_value = float(val)
            except Exception:
                pass

    links.new(rl.outputs["Image"], glare.inputs["Image"])
    links.new(glare.outputs["Image"], out.inputs["Image"])
    return ng


def convert_material_to_anime_toon(
    mat: Any,
    *,
    sun_dir: Sequence[float] = (0.45, -0.55, 0.70),
    rim_color: Sequence[float] = (0.78, 0.92, 1.0),
    rim_strength: float = 0.42,
) -> Any:
    """Convert any Principled BSDF material to crisp 3-band Cel-Shading (Cycles & EEVEE)."""
    from mathutils import Vector

    if mat is None or getattr(mat, "name", "").startswith(("__InkOutline", "VFX_")):
        return mat
    tree = getattr(mat, "node_tree", None)
    if tree is None:
        return mat

    nodes = tree.nodes
    links = tree.links
    out = next((n for n in nodes if n.type == "OUTPUT_MATERIAL"), None)
    bsdf = next((n for n in nodes if n.type == "BSDF_PRINCIPLED"), None)
    if out is None or bsdf is None:
        return mat

    # Skip emissive-only glow materials (eyes, energy arcs)
    em_str = bsdf.inputs.get("Emission Strength")
    if em_str is not None and not em_str.is_linked and float(em_str.default_value) >= 1.5:
        return mat

    base_sock = bsdf.inputs.get("Base Color")
    src_link = base_sock.links[0].from_socket if (base_sock and base_sock.is_linked) else None
    base_val = tuple(base_sock.default_value) if base_sock else (0.7, 0.7, 0.7, 1.0)

    # 3-band stepped shadow factor from surface normal vs sun direction
    svec = Vector((float(sun_dir[0]), float(sun_dir[1]), float(sun_dir[2]))).normalized()
    geom = nodes.new("ShaderNodeNewGeometry")
    geom.location = (-820, -240)
    dot = nodes.new("ShaderNodeVectorMath")
    dot.operation = "DOT_PRODUCT"
    dot.location = (-620, -240)
    dot.inputs[1].default_value = (svec.x, svec.y, svec.z)
    links.new(geom.outputs["Normal"], dot.inputs[0])

    ramp = nodes.new("ShaderNodeValToRGB")
    ramp.location = (-400, -240)
    ramp.color_ramp.interpolation = "CONSTANT"
    elts = ramp.color_ramp.elements
    elts[0].position = 0.0
    elts[0].color = (0.28, 0.30, 0.42, 1.0)  # deep cool anime shadow
    elts[1].position = 0.22
    elts[1].color = (0.76, 0.76, 0.80, 1.0)  # midtone
    e_hi = elts.new(0.62)
    e_hi.color = (1.10, 1.08, 1.04, 1.0)     # bright sunlit cel band
    links.new(dot.outputs["Value"], ramp.inputs["Fac"])

    mix_cel = nodes.new("ShaderNodeMix")
    mix_cel.data_type = "RGBA"
    mix_cel.blend_type = "MULTIPLY"
    mix_cel.location = (-160, 80)
    mix_cel.inputs[0].default_value = 1.0
    a_in = mix_cel.inputs[6] if len(mix_cel.inputs) > 6 else mix_cel.inputs["A"]
    b_in = mix_cel.inputs[7] if len(mix_cel.inputs) > 7 else mix_cel.inputs["B"]
    out_cel = mix_cel.outputs[2] if len(mix_cel.outputs) > 2 else mix_cel.outputs["Result"]
    if src_link is not None:
        links.new(src_link, a_in)
    else:
        a_in.default_value = base_val
    links.new(ramp.outputs["Color"], b_in)

    # Crisp anime Fresnel rim highlight
    lw = nodes.new("ShaderNodeLayerWeight")
    lw.location = (-620, 260)
    lw.inputs["Blend"].default_value = 0.32
    rr = nodes.new("ShaderNodeValToRGB")
    rr.location = (-400, 260)
    rr.color_ramp.interpolation = "CONSTANT"
    rr.color_ramp.elements[0].position = 0.0
    rr.color_ramp.elements[0].color = (0.0, 0.0, 0.0, 1.0)
    rr.color_ramp.elements[1].position = 0.68
    rr.color_ramp.elements[1].color = _ensure_rgba(rim_color)
    links.new(lw.outputs["Facing"], rr.inputs["Fac"])

    mix_rim = nodes.new("ShaderNodeMix")
    mix_rim.data_type = "RGBA"
    mix_rim.blend_type = "ADD"
    mix_rim.location = (20, 80)
    mix_rim.inputs[0].default_value = float(rim_strength)
    ra_in = mix_rim.inputs[6] if len(mix_rim.inputs) > 6 else mix_rim.inputs["A"]
    rb_in = mix_rim.inputs[7] if len(mix_rim.inputs) > 7 else mix_rim.inputs["B"]
    rout = mix_rim.outputs[2] if len(mix_rim.outputs) > 2 else mix_rim.outputs["Result"]
    links.new(out_cel, ra_in)
    links.new(rr.outputs["Color"], rb_in)

    # Route cel-shaded color into Emission (for crisp unmuddied cel contrast) + matte BSDF
    if base_sock is not None:
        links.new(rout, base_sock)
    _set_bsdf_input(bsdf, "Roughness", 0.94)
    _set_bsdf_input(bsdf, ("Specular IOR Level", "Specular"), 0.04)
    em_col = bsdf.inputs.get("Emission Color") or bsdf.inputs.get("Emission")
    if em_col is not None:
        links.new(rout, em_col)
    if em_str is not None:
        em_str.default_value = 0.42
    return mat


def _get_ink_outline_material(ink_color: Sequence[float] = (0.012, 0.014, 0.022, 1.0)) -> Any:
    import bpy

    name = "__InkOutline_Mat"
    existing = bpy.data.materials.get(name)
    if existing is not None:
        return existing
    mat = bpy.data.materials.new(name=name)
    tree = _ensure_node_tree(mat)
    nodes = tree.nodes
    links = tree.links
    nodes.clear()
    out = nodes.new("ShaderNodeOutputMaterial")
    geom = nodes.new("ShaderNodeNewGeometry")
    transp = nodes.new("ShaderNodeBsdfTransparent")
    em = nodes.new("ShaderNodeEmission")
    em.inputs["Color"].default_value = _ensure_rgba(ink_color)
    em.inputs["Strength"].default_value = 1.0
    mix_sh = nodes.new("ShaderNodeMixShader")
    links.new(geom.outputs["Backfacing"], mix_sh.inputs["Fac"])
    links.new(em.outputs["Emission"], mix_sh.inputs[1])
    links.new(transp.outputs["BSDF"], mix_sh.inputs[2])
    links.new(mix_sh.outputs["Shader"], out.inputs["Surface"])
    return mat


def add_ink_outline(obj: Any, *, thickness: float = 0.010, ink_color: Sequence[float] = (0.012, 0.014, 0.022, 1.0)) -> Any:
    """Add crisp backfacing-culled anime ink contour lines (works in Cycles & EEVEE)."""
    if obj is None or obj.type != "MESH" or not obj.data:
        return obj
    if any(m.name == "AnimeInkOutline" for m in obj.modifiers):
        return obj
    ink_mat = _get_ink_outline_material(ink_color)
    mats = obj.data.materials
    if len(mats) == 0:
        mats.append(ink_mat)
        mat_offset = 0
    else:
        mats.append(ink_mat)
        mat_offset = len(mats) - 1
    # Note: In Blender Solidify with flipped normals, the shell's outer face is back-facing;
    # keep material_offset pointing to the appended ink material with Backfacing culling.
    mod = obj.modifiers.new(name="AnimeInkOutline", type="SOLIDIFY")
    mod.thickness = -abs(float(thickness))
    mod.offset = 1.0
    mod.use_flip_normals = True
    mod.material_offset = mat_offset
    return obj


def apply_style_look(
    scene: Any,
    style: str = "photoreal",
    *,
    motion_blur: bool = True,
    bloom_strength: float | None = None,
    sun_dir: Sequence[float] = (0.45, -0.55, 0.70),
    outline_objects: Sequence[Any] | None = None,
    outline_thickness: float = 0.010,
) -> str:
    """Switch the entire 3D scene between ``photoreal`` and ``anime_toon`` looks."""
    import bpy

    mode = str(style or "photoreal").strip().lower()
    if mode not in ("photoreal", "anime_toon"):
        mode = "photoreal"

    scene.render.use_motion_blur = bool(motion_blur)
    if motion_blur and hasattr(scene.render, "motion_blur_shutter"):
        scene.render.motion_blur_shutter = 0.45

    vs = getattr(scene, "view_settings", None)
    if vs is not None:
        if mode == "anime_toon":
            for vt in ("Standard", "AgX"):
                try:
                    vs.view_transform = vt
                    break
                except Exception:
                    continue
            for lk in ("None", "Medium High Contrast"):
                try:
                    vs.look = lk
                    break
                except Exception:
                    continue
            vs.exposure = 0.0
        else:
            for vt in ("AgX", "Filmic"):
                try:
                    vs.view_transform = vt
                    break
                except Exception:
                    continue
            for lk in ("AgX - Medium High Contrast", "Medium High Contrast", "None"):
                try:
                    vs.look = lk
                    break
                except Exception:
                    continue
            vs.exposure = 0.05

    setup_bloom_compositor(
        scene,
        threshold=1.35 if mode == "anime_toon" else 1.30,
        strength=bloom_strength if bloom_strength is not None else (0.50 if mode == "anime_toon" else 0.35),
        size=0.62 if mode == "anime_toon" else 0.56,
    )

    if mode == "anime_toon":
        seen_mats: set[int] = set()
        for obj in bpy.data.objects:
            if obj.type != "MESH" or not obj.data:
                continue
            if obj.name.startswith(("Ground", "CourtFloor")):
                continue
            for m in obj.data.materials:
                if m is not None and id(m) not in seen_mats:
                    seen_mats.add(id(m))
                    convert_material_to_anime_toon(m, sun_dir=sun_dir, rim_strength=0.22)
        targets = outline_objects if outline_objects is not None else [o for o in bpy.data.objects if o.type == "MESH"]
        for obj in targets:
            if obj.type == "MESH" and not obj.name.startswith(("Ground", "CourtFloor", "VFX_", "Debris_")):
                add_ink_outline(obj, thickness=outline_thickness)

    return mode


# ---------------------------------------------------------------------------
# D) Multi-Shot Cinema Camera Director & 3D VFX
# ---------------------------------------------------------------------------
class CameraDirector:
    """Multi-shot cinema camera with smooth motion, DOF tracking, and deterministic impact shake."""

    def __init__(self, scene: Any, lens_mm: float = 38.0):
        self.scene = scene
        self.default_lens_mm = float(lens_mm)
        self.shots: List[Dict[str, Any]] = []

    def add_shot(
        self,
        start_frame: int,
        end_frame: int,
        cam_start: Sequence[float],
        cam_end: Sequence[float],
        target_start: Sequence[float],
        target_end: Sequence[float],
        *,
        lens_mm: float | None = None,
        dof_fstop: float | None = 2.8,
        shake_strength: float = 0.0,
        shake_start: int | None = None,
        shake_end: int | None = None,
    ) -> "CameraDirector":
        self.shots.append(
            {
                "f0": max(1, int(start_frame)),
                "f1": max(int(start_frame) + 1, int(end_frame)),
                "c0": tuple(float(x) for x in cam_start),
                "c1": tuple(float(x) for x in cam_end),
                "t0": tuple(float(x) for x in target_start),
                "t1": tuple(float(x) for x in target_end),
                "lens": float(lens_mm if lens_mm is not None else self.default_lens_mm),
                "fstop": dof_fstop,
                "shake": float(shake_strength),
                "sh0": shake_start,
                "sh1": shake_end,
            }
        )
        return self

    def build(self) -> Tuple[Any, Any]:
        import bpy
        from mathutils import Vector

        cam_data = bpy.data.cameras.new(name="CinemaCamera")
        cam_data.lens = self.default_lens_mm
        cam_data.sensor_width = 36.0
        cam_data.clip_start = 0.05
        cam_data.clip_end = 250.0
        cam = bpy.data.objects.new("CinemaCamera", cam_data)
        bpy.context.collection.objects.link(cam)
        self.scene.camera = cam

        target = bpy.data.objects.new("CinemaCamTarget", None)
        bpy.context.collection.objects.link(target)
        con = cam.constraints.new("TRACK_TO")
        con.target = target
        con.track_axis = "TRACK_NEGATIVE_Z"
        con.up_axis = "UP_Y"

        cam_data.dof.use_dof = True
        cam_data.dof.focus_object = target
        cam_data.dof.aperture_fstop = 2.8

        for shot in self.shots:
            f0, f1 = shot["f0"], shot["f1"]
            c0, c1 = Vector(shot["c0"]), Vector(shot["c1"])
            t0, t1 = Vector(shot["t0"]), Vector(shot["t1"])
            sh0 = shot["sh0"] if shot["sh0"] is not None else f0
            sh1 = shot["sh1"] if shot["sh1"] is not None else f1
            step = 1 if shot["shake"] > 0 else max(1, (f1 - f0) // 16)
            frames = sorted(set(list(range(f0, f1 + 1, step)) + [f1]))
            for fr in frames:
                u = (fr - f0) / max(1, f1 - f0)
                loc = c0.lerp(c1, u)
                tgt = t0.lerp(t1, u)
                if shot["shake"] > 0 and sh0 <= fr <= sh1:
                    env = 1.0 - (fr - sh0) / max(1, sh1 - sh0)
                    amp = shot["shake"] * max(0.0, env)
                    loc.x += math.sin(fr * 1.91) * amp
                    loc.z += math.cos(fr * 2.73) * amp * 0.75
                cam.location = loc
                target.location = tgt
                cam_data.lens = shot["lens"]
                if shot["fstop"] is not None:
                    cam_data.dof.aperture_fstop = float(shot["fstop"])
                    cam_data.dof.keyframe_insert(data_path="aperture_fstop", frame=fr)
                cam.keyframe_insert(data_path="location", frame=fr)
                target.keyframe_insert(data_path="location", frame=fr)
                cam_data.keyframe_insert(data_path="lens", frame=fr)

        return cam, target


def spawn_shockwave_ring(
    name: str,
    location: Sequence[float],
    start_frame: int,
    end_frame: int,
    *,
    color: Sequence[float] = (0.30, 0.85, 1.0),
    strength: float = 8.0,
    start_radius: float = 0.2,
    end_radius: float = 3.2,
    rotation_deg: Sequence[float] = (0.0, 0.0, 0.0),
) -> Any:
    """Create an expanding emissive shockwave ring VFX mesh."""
    import bpy

    bpy.ops.mesh.primitive_torus_add(
        major_radius=1.0,
        minor_radius=0.045,
        major_segments=48,
        minor_segments=12,
        location=tuple(float(x) for x in location),
        rotation=(
            math.radians(float(rotation_deg[0])),
            math.radians(float(rotation_deg[1])),
            math.radians(float(rotation_deg[2])),
        ),
    )
    ring = bpy.context.active_object
    ring.name = f"VFX_{name}"
    _smooth_shade(ring)
    _assign_mat(ring, _make_emissive_mat(f"VFX_{name}_Mat", color, strength))

    f0, f1 = max(1, int(start_frame)), max(int(start_frame) + 1, int(end_frame))
    ring.scale = (0.001, 0.001, 0.001)
    if f0 > 1:
        ring.keyframe_insert(data_path="scale", frame=f0 - 1)
    ring.scale = (start_radius, start_radius, start_radius)
    ring.keyframe_insert(data_path="scale", frame=f0)
    ring.scale = (end_radius, end_radius, end_radius * 0.45)
    ring.keyframe_insert(data_path="scale", frame=f1)
    ring.scale = (0.001, 0.001, 0.001)
    ring.keyframe_insert(data_path="scale", frame=f1 + 1)
    return ring


def spawn_slash_arc(
    name: str,
    location: Sequence[float],
    *,
    color: Sequence[float] = (0.58, 0.22, 1.0),
    strength: float = 11.0,
    radius: float = 1.65,
    arc_deg: float = 165.0,
    rotation_deg: Sequence[float] = (20.0, -35.0, 10.0),
    thickness: float = 0.09,
) -> Any:
    """Create a dynamic curved anime/action blade slash energy arc."""
    import bpy

    cdata = bpy.data.curves.new(name=f"VFX_{name}_Curve", type="CURVE")
    cdata.dimensions = "3D"
    cdata.bevel_depth = float(thickness)
    cdata.bevel_resolution = 6
    spl = cdata.splines.new("POLY")
    steps = 28
    spl.points.add(steps)
    span = math.radians(float(arc_deg))
    for i in range(steps + 1):
        u = i / steps
        ang = -span * 0.5 + u * span
        spl.points[i].co = (math.cos(ang) * radius, math.sin(ang) * radius, 0.0, 1.0)
        # Taper cleanly at ends for razor-sharp anime slash feel
        spl.points[i].radius = max(0.08, math.sin(u * math.pi) * 1.4)
    obj = bpy.data.objects.new(f"VFX_{name}", cdata)
    obj.location = tuple(float(x) for x in location)
    obj.rotation_euler = (
        math.radians(float(rotation_deg[0])),
        math.radians(float(rotation_deg[1])),
        math.radians(float(rotation_deg[2])),
    )
    bpy.context.collection.objects.link(obj)
    _assign_mat(obj, _make_emissive_mat(f"VFX_{name}_Mat", color, strength))
    return obj


def spawn_debris_burst(
    name: str,
    origin: Sequence[float],
    start_frame: int,
    end_frame: int,
    *,
    count: int = 16,
    radius: float = 2.8,
    color: Sequence[float] = (0.28, 0.28, 0.30),
    seed: int = 42,
) -> List[Any]:
    """Spawn flying rotating angular rock/concrete debris chunks with ballistic rise/fall."""
    import bpy
    from mathutils import Vector

    rng = random.Random(seed)
    mat = _make_principled_mat(f"Debris_{name}_Mat", color, roughness=0.82)
    orig = Vector(origin)
    objs: List[Any] = []
    f0, f1 = max(1, int(start_frame)), max(int(start_frame) + 1, int(end_frame))

    for i in range(int(count)):
        sz = rng.uniform(0.07, 0.22)
        bpy.ops.mesh.primitive_ico_sphere_add(subdivisions=1, radius=sz, location=orig)
        chunk = bpy.context.active_object
        chunk.name = f"Debris_{name}_{i}"
        chunk.scale = (rng.uniform(0.6, 1.5), rng.uniform(0.6, 1.4), rng.uniform(0.45, 1.1))
        _assign_mat(chunk, mat)

        ang = rng.uniform(0.0, math.tau)
        dist = rng.uniform(radius * 0.35, radius * 1.15)
        peak_z = rng.uniform(0.8, 3.0)
        end_pos = Vector((orig.x + math.cos(ang) * dist, orig.y + math.sin(ang) * dist, max(sz * 0.5, orig.z + rng.uniform(-0.2, 1.4))))
        mid_pos = orig.lerp(end_pos, 0.5) + Vector((0.0, 0.0, peak_z))

        for frac, pos, spin in ((0.0, orig, 0.0), (0.5, mid_pos, 4.0), (1.0, end_pos, 9.0)):
            fr = max(f0, min(f1, int(round(f0 + frac * (f1 - f0)))))
            chunk.location = pos
            chunk.rotation_euler = (spin * rng.uniform(0.5, 1.2), spin * rng.uniform(0.4, 1.1), spin * 0.6)
            chunk.keyframe_insert(data_path="location", frame=fr)
            chunk.keyframe_insert(data_path="rotation_euler", frame=fr)
        objs.append(chunk)
    return objs


def spawn_energy_particles(
    name: str,
    origin: Sequence[float],
    start_frame: int,
    end_frame: int,
    *,
    count: int = 24,
    spread: float = 2.0,
    rise: float = 2.8,
    color: Sequence[float] = (1.0, 0.45, 0.12),
    strength: float = 10.0,
    seed: int = 99,
) -> List[Any]:
    """Spawn glowing floating sparks/embers rising around a character or clash point."""
    import bpy
    from mathutils import Vector

    rng = random.Random(seed)
    mat = _make_emissive_mat(f"VFX_{name}_SparkMat", color, strength)
    orig = Vector(origin)
    objs: List[Any] = []
    f0, f1 = max(1, int(start_frame)), max(int(start_frame) + 1, int(end_frame))

    for i in range(int(count)):
        rad = rng.uniform(0.016, 0.042)
        bpy.ops.mesh.primitive_ico_sphere_add(subdivisions=1, radius=rad, location=orig)
        sp = bpy.context.active_object
        sp.name = f"VFX_{name}_Spark_{i}"
        _assign_mat(sp, mat)
        p0 = orig + Vector((rng.uniform(-spread, spread), rng.uniform(-spread, spread), rng.uniform(0.0, 1.2)))
        p1 = p0 + Vector((rng.uniform(-0.6, 0.6), rng.uniform(-0.6, 0.6), rng.uniform(rise * 0.5, rise)))
        sp.location = p0
        sp.keyframe_insert(data_path="location", frame=f0)
        sp.location = p1
        sp.keyframe_insert(data_path="location", frame=f1)
        objs.append(sp)
    return objs
