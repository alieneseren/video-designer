"""Self-contained Blender 5.0 Voxel / Block Cinema Story Kit.

Zero third-party dependencies (Python stdlib + ``bpy`` + ``mathutils`` only).
Auto-bundled as ``blender/_studio_voxel_kit.py`` so local Mac Blender 5.0 and
Google Colab Pro GPU ZIP workers render identically.

Features:
  A) Crisp 16x16 pixel-art PBR block materials (Closest interpolation + micro-bump
     + beveled blocks catching cinematic rim/hearth light).
  B) Articulated expressive Voxel Humanoid Rigs with 3D movable eyebrows, pupils,
     and speaking mouth driven by real PCM WAV amplitude lip-sync (stdlib wave).
  C) Pre-built theatrical Voxel sets (Warm Hearth Cabin, Sunlit Lakeside Meadow,
     Torchlit Blue-Crystal Cavern + Stone Guardian Golem, Ancient Map Close-Up).
  D) Blender 5.0 native Bloom compositor & AgX cinema lighting helpers.
"""

from __future__ import annotations

import math
import random
import struct
import wave
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple


# ---------------------------------------------------------------------------
# Internal Blender 5.0 helpers
# ---------------------------------------------------------------------------
def _ensure_rgba(c: Sequence[float], alpha: float = 1.0) -> Tuple[float, float, float, float]:
    vals = [float(x) for x in c]
    if len(vals) == 3:
        return (vals[0], vals[1], vals[2], float(alpha))
    return (vals[0], vals[1], vals[2], vals[3])


def _ensure_node_tree(db: Any) -> Any:
    tree = getattr(db, "node_tree", None)
    if tree is None:
        try:
            db.use_nodes = True
        except Exception:
            pass
        tree = getattr(db, "node_tree", None)
    return tree


def _set_bsdf(bsdf: Any, names: str | Tuple[str, ...], value: Any) -> None:
    cands = (names,) if isinstance(names, str) else names
    for n in cands:
        s = bsdf.inputs.get(n)
        if s is not None:
            s.default_value = value
            return


def _clamp01(x: float) -> float:
    return 0.0 if x < 0.0 else (1.0 if x > 1.0 else x)


def _generate_pixel_pattern(kind: str, size: int = 16, seed: int = 7) -> List[float]:
    """Generate crisp 16x16 pixel-art RGBA flat array for Blender Image."""
    rng = random.Random(seed)
    px: List[float] = [0.0] * (size * size * 4)

    def put(x: int, y: int, r: float, g: float, b: float, a: float = 1.0) -> None:
        if 0 <= x < size and 0 <= y < size:
            i = (y * size + x) * 4
            px[i] = _clamp01(r)
            px[i + 1] = _clamp01(g)
            px[i + 2] = _clamp01(b)
            px[i + 3] = _clamp01(a)

    k = (kind or "oak_planks").strip().lower()
    for y in range(size):
        for x in range(size):
            n = rng.uniform(-0.06, 0.06)
            if k == "oak_planks":
                band = (y // 4) % 2
                seam = (y % 4 == 0) or ((x + band * 7) % 12 == 0)
                base = (0.42, 0.25, 0.11) if not seam else (0.20, 0.11, 0.04)
                grain = 0.04 * math.sin((x + y * 2) * 0.8) + n
                put(x, y, base[0] + grain, base[1] + grain * 0.7, base[2] + grain * 0.4)
            elif k == "spruce_log":
                ridge = 0.06 if (x % 3 == 0) else (-0.04 if (x % 3 == 2) else 0.0)
                put(x, y, 0.20 + ridge + n, 0.12 + ridge * 0.6 + n * 0.7, 0.06 + ridge * 0.3 + n * 0.4)
            elif k in ("cobblestone", "stone_golem"):
                cx, cy = (x // 4) * 4, (y // 4) * 4
                edge = (x % 4 == 0) or (y % 4 == 0)
                tone = (0.24 if k == "cobblestone" else 0.34) + (((cx * 7 + cy * 13) % 5) - 2) * 0.035 + n
                if edge:
                    tone *= 0.62
                put(x, y, tone, tone * 1.02, tone * (1.06 if k == "stone_golem" else 1.0))
            elif k == "stone_brick":
                row = y // 4
                off = 4 if (row % 2 == 1) else 0
                mortar = (y % 4 == 0) or ((x + off) % 8 == 0)
                tone = 0.34 + n * 1.2 if not mortar else 0.14
                put(x, y, tone, tone * 1.01, tone * 1.05)
            elif k == "mossy_stone":
                edge = (x % 4 == 0) or (y % 4 == 0)
                moss = ((x * 5 + y * 9) % 11 == 0) or ((x + y * 3) % 13 == 0)
                if moss:
                    put(x, y, 0.16 + n, 0.36 + n, 0.14 + n * 0.5)
                else:
                    tone = (0.28 if not edge else 0.16) + n
                    put(x, y, tone, tone * 1.03, tone)
            elif k == "grass":
                blade = rng.uniform(-0.08, 0.09)
                put(x, y, 0.18 + blade * 0.6, 0.46 + blade, 0.12 + blade * 0.4)
            elif k == "dirt":
                peb = 0.07 if rng.random() < 0.12 else 0.0
                put(x, y, 0.28 + n + peb, 0.17 + n * 0.7 + peb * 0.6, 0.09 + n * 0.5)
            elif k == "leaves":
                leaf = rng.uniform(-0.10, 0.10)
                put(x, y, 0.09 + leaf * 0.4, 0.30 + leaf, 0.09 + leaf * 0.35)
            elif k == "water":
                wave = 0.08 * math.sin(x * 0.7 + y * 0.4) + n * 0.5
                put(x, y, 0.08 + wave * 0.3, 0.34 + wave * 0.7, 0.72 + wave)
            elif k == "hearth_fire":
                hot = max(0.0, 1.0 - (y / size) * 0.85) + rng.uniform(-0.12, 0.12)
                put(x, y, 1.0, _clamp01(0.25 + hot * 0.65), _clamp01(hot * 0.22))
            elif k == "gold_lantern":
                border = x in (0, size - 1) or y in (0, size - 1)
                if border:
                    put(x, y, 0.16, 0.12, 0.09)
                else:
                    glow = 0.78 + rng.uniform(-0.08, 0.15)
                    put(x, y, 1.0 * glow, 0.74 * glow, 0.26 * glow)
            elif k == "cave_crystal_blue":
                facet = 0.12 if ((x + y) % 5 == 0) else (-0.06 if ((x - y) % 4 == 0) else 0.0)
                put(x, y, 0.18 + facet, 0.68 + facet, 1.0)
            elif k == "teal_tunic":
                put(x, y, 0.08 + n * 0.6, 0.52 + n, 0.58 + n)
            elif k == "olive_vest":
                put(x, y, 0.26 + n * 0.8, 0.30 + n * 0.8, 0.16 + n * 0.6)
            elif k == "wool_red":
                weave = 0.05 if ((x + y) % 2 == 0) else -0.05
                put(x, y, 0.52 + weave + n * 0.5, 0.11 + weave * 0.4, 0.10 + weave * 0.4)
            elif k == "brown_leather":
                put(x, y, 0.30 + n, 0.18 + n * 0.7, 0.10 + n * 0.5)
            elif k == "skin_warm":
                put(x, y, 0.74 + n * 0.35, 0.52 + n * 0.3, 0.38 + n * 0.25)
            elif k == "hair_brown":
                strand = 0.04 if (x % 2 == 0) else -0.03
                put(x, y, 0.20 + strand + n * 0.4, 0.12 + strand * 0.7, 0.07 + strand * 0.5)
            elif k == "hair_grey":
                strand = 0.05 if (x % 2 == 0) else -0.05
                put(x, y, 0.52 + strand + n * 0.5, 0.52 + strand + n * 0.5, 0.55 + strand + n * 0.5)
            elif k == "parchment_map":
                # Hand-drawn style pixel map: parchment base, blue river, green pines, dotted trail, red X
                border = x == 0 or y == 0 or x == size - 1 or y == size - 1
                river = abs((x - 4) - math.sin(y * 0.45) * 2.0) < 0.9
                trail = abs((x - y * 0.75 - 2)) < 0.7 and ((x + y) % 2 == 0)
                pine = (x, y) in ((10, 4), (11, 5), (12, 3), (3, 11), (4, 12), (9, 11))
                mark_x = (x, y) in ((12, 12), (13, 13), (12, 13), (13, 12))
                if border:
                    put(x, y, 0.40, 0.26, 0.12)
                elif mark_x:
                    put(x, y, 0.85, 0.14, 0.10)
                elif trail:
                    put(x, y, 0.26, 0.14, 0.06)
                elif river:
                    put(x, y, 0.22, 0.48, 0.76)
                elif pine:
                    put(x, y, 0.18, 0.42, 0.16)
                else:
                    put(x, y, 0.80 + n * 0.6, 0.68 + n * 0.5, 0.46 + n * 0.4)
            else:
                put(x, y, 0.55 + n, 0.55 + n, 0.58 + n)
    return px


def make_voxel_material(
    kind: str,
    name: str | None = None,
    *,
    tint: Sequence[float] | None = None,
    roughness: float | None = None,
    bump_strength: float = 0.20,
    emission_strength: float = 0.0,
    scale: float = 1.0,
) -> Any:
    """Create a crisp 16x16 pixel-art PBR Blender material (Closest filter + bump + optional emission)."""
    import bpy

    mat_name = name or f"Voxel_{kind}"
    existing = bpy.data.materials.get(mat_name)
    if existing is not None:
        return existing

    is_emissive = emission_strength > 0.0 or kind in ("hearth_fire", "gold_lantern", "cave_crystal_blue")
    eff_em = emission_strength if emission_strength > 0.0 else (
        6.5 if kind == "hearth_fire" else (8.0 if kind == "gold_lantern" else (5.0 if kind == "cave_crystal_blue" else 0.0))
    )

    img_name = f"VoxelTex_{kind}_16"
    img = bpy.data.images.get(img_name)
    if img is None:
        img = bpy.data.images.new(img_name, width=16, height=16, alpha=True)
        img.pixels[:] = _generate_pixel_pattern(kind, size=16, seed=abs(hash(kind)) % 10000)
        try:
            img.pack()
        except Exception:
            pass

    mat = bpy.data.materials.new(name=mat_name)
    tree = _ensure_node_tree(mat)
    nodes = tree.nodes
    links = tree.links
    nodes.clear()

    out = nodes.new("ShaderNodeOutputMaterial")
    out.location = (560, 0)
    bsdf = nodes.new("ShaderNodeBsdfPrincipled")
    bsdf.location = (220, 0)

    tc = nodes.new("ShaderNodeTexCoord")
    tc.location = (-780, 0)
    mp = nodes.new("ShaderNodeMapping")
    mp.location = (-580, 0)
    mp.inputs["Scale"].default_value = (float(scale), float(scale), float(scale))

    tex = nodes.new("ShaderNodeTexImage")
    tex.location = (-340, 120)
    tex.image = img
    tex.interpolation = "Closest"
    if kind == "parchment_map":
        tex.projection = "FLAT"
        tex.extension = "EXTEND"
        links.new(tc.outputs["Generated"], mp.inputs["Vector"])
    else:
        tex.projection = "BOX"
        tex.projection_blend = 0.0
        links.new(tc.outputs["Object"], mp.inputs["Vector"])
    links.new(mp.outputs["Vector"], tex.inputs["Vector"])

    col_out = tex.outputs["Color"]
    if tint is not None:
        mix_t = nodes.new("ShaderNodeMix")
        mix_t.data_type = "RGBA"
        mix_t.blend_type = "MULTIPLY"
        mix_t.location = (-60, 160)
        mix_t.inputs[0].default_value = 1.0
        a_in = mix_t.inputs[6] if len(mix_t.inputs) > 6 else mix_t.inputs["A"]
        b_in = mix_t.inputs[7] if len(mix_t.inputs) > 7 else mix_t.inputs["B"]
        col_out = mix_t.outputs[2] if len(mix_t.outputs) > 2 else mix_t.outputs["Result"]
        links.new(tex.outputs["Color"], a_in)
        b_in.default_value = _ensure_rgba(tint)

    links.new(col_out, bsdf.inputs["Base Color"])

    if bump_strength > 0.0 and not is_emissive:
        bump = nodes.new("ShaderNodeBump")
        bump.location = (-40, -180)
        bump.inputs["Strength"].default_value = float(bump_strength)
        bump.inputs["Distance"].default_value = 0.025
        links.new(tex.outputs["Color"], bump.inputs["Height"])
        links.new(bump.outputs["Normal"], bsdf.inputs["Normal"])

    def_rough = 0.16 if kind == "water" else (0.38 if kind == "oak_planks" else 0.72)
    _set_bsdf(bsdf, "Roughness", float(def_rough if roughness is None else roughness))
    if kind == "water":
        _set_bsdf(bsdf, ("Coat Weight", "Clearcoat"), 0.85)
    elif kind == "oak_planks":
        _set_bsdf(bsdf, ("Coat Weight", "Clearcoat"), 0.22)
    if eff_em > 0.0:
        em_sock = bsdf.inputs.get("Emission Color") or bsdf.inputs.get("Emission")
        if em_sock is not None:
            links.new(col_out, em_sock)
        _set_bsdf(bsdf, "Emission Strength", float(eff_em))

    links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])
    return mat


def _make_flat_mat(name: str, color: Sequence[float], *, roughness: float = 0.55, emission: float = 0.0) -> Any:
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
    bsdf = nodes.new("ShaderNodeBsdfPrincipled")
    _set_bsdf(bsdf, "Base Color", _ensure_rgba(color))
    _set_bsdf(bsdf, "Roughness", float(roughness))
    if emission > 0.0:
        _set_bsdf(bsdf, ("Emission Color", "Emission"), _ensure_rgba(color))
        _set_bsdf(bsdf, "Emission Strength", float(emission))
    links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])
    return mat


def spawn_voxel_block(
    name: str,
    location: Sequence[float],
    scale: Sequence[float] = (1.0, 1.0, 1.0),
    mat: Any = None,
    *,
    bevel: float = 0.025,
    parent: Any = None,
) -> Any:
    """Spawn a slightly beveled voxel cube so rim/hearth light catches crisp block edges."""
    import bpy

    bpy.ops.mesh.primitive_cube_add(size=1.0, location=tuple(float(x) for x in location))
    obj = bpy.context.active_object
    obj.name = name
    obj.scale = tuple(float(s) for s in scale)
    if bevel > 0.0:
        mod = obj.modifiers.new("VoxelBevel", type="BEVEL")
        mod.width = float(bevel)
        mod.segments = 2
        mod.limit_method = "ANGLE"
    if mat is not None:
        if len(obj.data.materials) == 0:
            obj.data.materials.append(mat)
        else:
            obj.data.materials[0] = mat
    if parent is not None:
        obj.parent = parent
    return obj


# ---------------------------------------------------------------------------
# B) Expressive Voxel Humanoid Rig + Expressions + Lip-Sync + Props
# ---------------------------------------------------------------------------
def _parent_to_bone(child: Any, arm_obj: Any, bone_name: str, offset: Sequence[float] = (0, 0, 0), rot_deg: Sequence[float] = (0, 0, 0)) -> None:
    child.parent = arm_obj
    child.parent_type = "BONE"
    child.parent_bone = bone_name
    child.matrix_parent_inverse.identity()
    bone = arm_obj.data.bones.get(bone_name)
    tail_shift = -bone.length if bone is not None else 0.0
    child.location = (float(offset[0]), float(offset[1]) + tail_shift, float(offset[2]))
    child.rotation_euler = (
        math.radians(float(rot_deg[0])),
        math.radians(float(rot_deg[1])),
        math.radians(float(rot_deg[2])),
    )


def create_voxel_character(
    name: str,
    *,
    location: Sequence[float] = (0.0, 0.0, 0.0),
    rotation_z_deg: float = 0.0,
    height: float = 1.80,
    tunic_kind: str = "teal_tunic",
    pants_color: Sequence[float] = (0.16, 0.14, 0.34),
    hair_kind: str = "hair_brown",
    iris_color: Sequence[float] = (0.14, 0.36, 0.78),
    beard: bool = False,
) -> Dict[str, Any]:
    """Create a theatrical beveled Voxel character rig with movable brows, pupils, and lip-sync mouth."""
    import bpy

    s = float(height) / 1.80
    # Armature facing +Y (so front face sits at local +Y before bone rotation)
    bone_specs = [
        ("pelvis",    None,        (0.00, 0.00, 0.72 * s), (0.00, 0.00, 0.88 * s)),
        ("torso",     "pelvis",    (0.00, 0.00, 0.88 * s), (0.00, 0.00, 1.38 * s)),
        ("head",      "torso",     (0.00, 0.00, 1.38 * s), (0.00, 0.00, 1.86 * s)),
        ("arm_l",     "torso",     (-0.36 * s, 0.00, 1.34 * s), (-0.36 * s, 0.00, 1.04 * s)),
        ("forearm_l", "arm_l",     (-0.36 * s, 0.00, 1.04 * s), (-0.36 * s, 0.00, 0.76 * s)),
        ("arm_r",     "torso",     (0.36 * s, 0.00, 1.34 * s),  (0.36 * s, 0.00, 1.04 * s)),
        ("forearm_r", "arm_r",     (0.36 * s, 0.00, 1.04 * s),  (0.36 * s, 0.00, 0.76 * s)),
        ("leg_l",     "pelvis",    (-0.13 * s, 0.00, 0.72 * s), (-0.13 * s, 0.00, 0.36 * s)),
        ("shin_l",    "leg_l",     (-0.13 * s, 0.00, 0.36 * s), (-0.13 * s, 0.00, 0.04 * s)),
        ("leg_r",     "pelvis",    (0.13 * s, 0.00, 0.72 * s),  (0.13 * s, 0.00, 0.36 * s)),
        ("shin_r",    "leg_r",     (0.13 * s, 0.00, 0.36 * s),  (0.13 * s, 0.00, 0.04 * s)),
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

    mat_tunic = make_voxel_material(tunic_kind, f"{name}_Tunic")
    mat_skin = make_voxel_material("skin_warm", f"{name}_Skin", bump_strength=0.05, roughness=0.62)
    mat_hair = make_voxel_material(hair_kind, f"{name}_Hair", bump_strength=0.14)
    mat_pants = _make_flat_mat(f"{name}_Pants", pants_color, roughness=0.72)
    mat_boot = _make_flat_mat(f"{name}_Boot", (0.14, 0.11, 0.09), roughness=0.60)
    mat_eye_w = _make_flat_mat(f"{name}_EyeWhite", (0.96, 0.96, 0.98), roughness=0.22)
    mat_iris = _make_flat_mat(f"{name}_Iris", iris_color, roughness=0.18)
    mat_mouth = _make_flat_mat(f"{name}_MouthDark", (0.12, 0.04, 0.04), roughness=0.75)
    mat_teeth = _make_flat_mat(f"{name}_Teeth", (0.95, 0.95, 0.92), roughness=0.35)

    # Body blocks
    torso = spawn_voxel_block(f"{name}_Torso", (0, 0, 0), (0.50 * s, 0.28 * s, 0.64 * s), mat_tunic, bevel=0.022 * s)
    _parent_to_bone(torso, arm_obj, "torso", offset=(0, 0.24 * s, 0), rot_deg=(-90, 0, 0))

    belt = spawn_voxel_block(f"{name}_Belt", (0, 0, 0), (0.52 * s, 0.30 * s, 0.09 * s), mat_boot, bevel=0.012 * s)
    _parent_to_bone(belt, arm_obj, "pelvis", offset=(0, 0.08 * s, 0), rot_deg=(-90, 0, 0))

    head = spawn_voxel_block(f"{name}_Head", (0, 0, 0), (0.48 * s, 0.48 * s, 0.48 * s), mat_skin, bevel=0.024 * s)
    _parent_to_bone(head, arm_obj, "head", offset=(0, 0.24 * s, 0), rot_deg=(-90, 0, 0))

    # Hair crown & side bangs
    hair_top = spawn_voxel_block(f"{name}_HairTop", (0, 0, 0), (0.52 * s, 0.52 * s, 0.14 * s), mat_hair, bevel=0.018 * s)
    _parent_to_bone(hair_top, arm_obj, "head", offset=(0, 0.44 * s, 0), rot_deg=(-90, 0, 0))
    hair_back = spawn_voxel_block(f"{name}_HairBack", (0, 0, 0), (0.52 * s, 0.14 * s, 0.36 * s), mat_hair, bevel=0.016 * s)
    _parent_to_bone(hair_back, arm_obj, "head", offset=(0, 0.24 * s, -0.20 * s), rot_deg=(-90, 0, 0))

    # Front face sits at local +Z in head bone space (since world +Y maps to bone local -Z or +Z depending on roll; place front controls on +Z facing outward)
    face_z = 0.246 * s
    if beard:
        beard_b = spawn_voxel_block(f"{name}_Beard", (0, 0, 0), (0.44 * s, 0.12 * s, 0.18 * s), mat_hair, bevel=0.015 * s)
        _parent_to_bone(beard_b, arm_obj, "head", offset=(0, 0.08 * s, face_z - 0.01 * s), rot_deg=(-90, 0, 0))

    # Expressive Eyes + Pupils + Brows + Mouth (mounted to head bone, stored for keyframes/lip-sync!)
    face_parts: Dict[str, Any] = {"brows": [], "pupils": [], "base_brow_y": 0.33 * s, "base_pupil_x": 0.115 * s, "base_pupil_y": 0.255 * s, "face_z": face_z, "scale": s}
    for tag, sx in (("L", -1.0), ("R", 1.0)):
        ew = spawn_voxel_block(f"{name}_EyeW_{tag}", (0, 0, 0), (0.125 * s, 0.025 * s, 0.082 * s), mat_eye_w, bevel=0.005 * s)
        _parent_to_bone(ew, arm_obj, "head", offset=(sx * 0.115 * s, 0.255 * s, face_z), rot_deg=(-90, 0, 0))
        pup = spawn_voxel_block(f"{name}_Pupil_{tag}", (0, 0, 0), (0.062 * s, 0.030 * s, 0.072 * s), mat_iris, bevel=0.004 * s)
        _parent_to_bone(pup, arm_obj, "head", offset=(sx * 0.115 * s, 0.255 * s, face_z + 0.006 * s), rot_deg=(-90, 0, 0))
        brow = spawn_voxel_block(f"{name}_Brow_{tag}", (0, 0, 0), (0.145 * s, 0.036 * s, 0.042 * s), mat_hair, bevel=0.006 * s)
        _parent_to_bone(brow, arm_obj, "head", offset=(sx * 0.118 * s, 0.33 * s, face_z + 0.012 * s), rot_deg=(-90, 0, 0))
        face_parts["pupils"].append((pup, sx))
        face_parts["brows"].append((brow, sx))

    mouth = spawn_voxel_block(f"{name}_Mouth", (0, 0, 0), (0.16 * s, 0.030 * s, 0.035 * s), mat_mouth, bevel=0.004 * s)
    _parent_to_bone(mouth, arm_obj, "head", offset=(0, 0.135 * s, face_z + 0.014 * s), rot_deg=(-90, 0, 0))
    teeth = spawn_voxel_block(f"{name}_Teeth", (0, 0, 0), (0.13 * s, 0.032 * s, 0.016 * s), mat_teeth, bevel=0.002 * s)
    _parent_to_bone(teeth, arm_obj, "head", offset=(0, 0.150 * s, face_z + 0.016 * s), rot_deg=(-90, 0, 0))
    face_parts["mouth"] = mouth
    face_parts["teeth"] = teeth

    # Arms & Legs
    for side in ("l", "r"):
        ua = spawn_voxel_block(f"{name}_UpperArm_{side}", (0, 0, 0), (0.22 * s, 0.22 * s, 0.30 * s), mat_tunic, bevel=0.018 * s)
        _parent_to_bone(ua, arm_obj, f"arm_{side}", offset=(0, 0.15 * s, 0), rot_deg=(-90, 0, 0))
        fa = spawn_voxel_block(f"{name}_Forearm_{side}", (0, 0, 0), (0.21 * s, 0.21 * s, 0.29 * s), mat_skin, bevel=0.018 * s)
        _parent_to_bone(fa, arm_obj, f"forearm_{side}", offset=(0, 0.14 * s, 0), rot_deg=(-90, 0, 0))

        ul = spawn_voxel_block(f"{name}_Thigh_{side}", (0, 0, 0), (0.23 * s, 0.23 * s, 0.37 * s), mat_pants, bevel=0.018 * s)
        _parent_to_bone(ul, arm_obj, f"leg_{side}", offset=(0, 0.18 * s, 0), rot_deg=(-90, 0, 0))
        sh = spawn_voxel_block(f"{name}_Shin_{side}", (0, 0, 0), (0.23 * s, 0.23 * s, 0.34 * s), mat_boot, bevel=0.018 * s)
        _parent_to_bone(sh, arm_obj, f"shin_{side}", offset=(0, 0.16 * s, 0), rot_deg=(-90, 0, 0))

    arm_obj.location = (float(location[0]), float(location[1]), float(location[2]))
    arm_obj.rotation_euler = (0.0, 0.0, math.radians(float(rotation_z_deg)))
    return {"name": name, "armature": arm_obj, "face": face_parts, "scale": s}


def set_expression(char: Dict[str, Any], expression: str, frame: int, *, look: Tuple[float, float] = (0.0, 0.0)) -> None:
    """Keyframe expressive voxel eyebrows, pupil gaze, and mouth shape."""
    fp = char["face"]
    s = fp["scale"]
    bone = char["armature"].data.bones.get("head")
    tail_shift = -bone.length if bone else 0.0
    fr = max(1, int(frame))
    exp = str(expression or "neutral").strip().lower()

    # (brow_dy, brow_tilt_deg_inward, mouth_w, mouth_h)
    presets = {
        "neutral":    (0.00,   0.0, 0.14, 0.032),
        "happy":      (0.02, -10.0, 0.19, 0.055),
        "worried":    (0.03,  18.0, 0.15, 0.048),
        "sad":        (0.02,  22.0, 0.14, 0.040),
        "shocked":    (0.06, -16.0, 0.18, 0.125),
        "angry":      (-0.03, -22.0, 0.17, 0.052),
        "determined": (-0.015, -14.0, 0.15, 0.038),
    }
    b_dy, b_tilt, m_w, m_h = presets.get(exp, presets["neutral"])

    for brow, sx in fp["brows"]:
        brow.location.y = fp["base_brow_y"] + b_dy * s + tail_shift
        brow.rotation_euler = (math.radians(-90), math.radians(sx * b_tilt), 0.0)
        brow.keyframe_insert("location", frame=fr)
        brow.keyframe_insert("rotation_euler", frame=fr)

    for pup, sx in fp["pupils"]:
        pup.location.x = sx * fp["base_pupil_x"] + look[0] * 0.022 * s
        pup.location.y = fp["base_pupil_y"] + look[1] * 0.016 * s + tail_shift
        pup.keyframe_insert("location", frame=fr)

    mouth = fp["mouth"]
    mouth.scale = (m_w * s, 0.030 * s, m_h * s)
    mouth.keyframe_insert("scale", frame=fr)


def animate_voxel_lipsync(char: Dict[str, Any], wav_path: str | Path, start_frame: int, fps: int = 24) -> int:
    """Drive 3D voxel mouth opening from a real PCM WAV voice file (stdlib wave only)."""
    wp = Path(wav_path)
    if not wp.is_file():
        return 0
    try:
        with wave.open(str(wp), "rb") as wf:
            ch = wf.getnchannels()
            sw = wf.getsampwidth()
            sr = wf.getframerate()
            nf = wf.getnframes()
            raw = wf.readframes(nf)
    except Exception:
        return 0
    if sw != 2 or sr <= 0 or not raw:
        return 0

    total_samples = len(raw) // (2 * ch)
    samples_per_frame = max(1, int(sr / max(1, fps)))
    mouth = char["face"]["mouth"]
    s = char["face"]["scale"]

    # Compute RMS envelope per frame
    env: List[float] = []
    for f0 in range(0, total_samples, samples_per_frame):
        f1 = min(total_samples, f0 + samples_per_frame)
        step = max(1, (f1 - f0) // 64)
        acc = 0.0
        cnt = 0
        for idx in range(f0, f1, step):
            byte_i = idx * 2 * ch
            val = struct.unpack_from("<h", raw, byte_i)[0] / 32768.0
            acc += val * val
            cnt += 1
        env.append(math.sqrt(acc / max(1, cnt)))

    peak = max(env) if env else 1.0
    if peak < 1e-4:
        return 0

    keys = 0
    for i in range(0, len(env), 2):
        lvl = _clamp01((env[i] / peak - 0.08) * 1.45)
        fr = max(1, int(start_frame) + i)
        mouth.scale = ((0.14 + lvl * 0.04) * s, 0.030 * s, (0.028 + lvl * 0.095) * s)
        mouth.keyframe_insert("scale", frame=fr)
        keys += 1
    # Close mouth cleanly at end
    end_fr = max(1, int(start_frame) + len(env))
    mouth.scale = (0.14 * s, 0.030 * s, 0.028 * s)
    mouth.keyframe_insert("scale", frame=end_fr)
    return keys


_VOXEL_POSES: Dict[str, List[Tuple[float, Dict[str, Tuple[float, float, float]], float]]] = {
    "stand_talk": [
        (0.0, {"torso": (4, 0, 0), "head": (0, 0, 0), "arm_l": (-18, 0, 8), "forearm_l": (-32, 0, 0), "arm_r": (-28, 0, -10), "forearm_r": (-44, 0, 0)}, 0.0),
        (0.5, {"torso": (6, 0, 4), "head": (4, 0, -6), "arm_l": (-32, 0, 14), "forearm_l": (-52, 0, 0), "arm_r": (-46, 0, -16), "forearm_r": (-60, 0, 0)}, 0.0),
        (1.0, {"torso": (4, 0, 0), "head": (0, 0, 0), "arm_l": (-18, 0, 8), "forearm_l": (-32, 0, 0), "arm_r": (-28, 0, -10), "forearm_r": (-44, 0, 0)}, 0.0),
    ],
    "sit_table": [
        (0.0, {"torso": (8, 0, 0), "head": (-4, 0, 0), "arm_l": (-58, 0, 12), "forearm_l": (-46, 0, 0), "arm_r": (-58, 0, -12), "forearm_r": (-46, 0, 0), "leg_l": (-88, 0, 0), "shin_l": (88, 0, 0), "leg_r": (-88, 0, 0), "shin_r": (88, 0, 0)}, -0.32),
        (0.5, {"torso": (12, 0, 4), "head": (-6, 0, 5), "arm_l": (-66, 0, 14), "forearm_l": (-52, 0, 0), "arm_r": (-62, 0, -10), "forearm_r": (-40, 0, 0), "leg_l": (-88, 0, 0), "shin_l": (88, 0, 0), "leg_r": (-88, 0, 0), "shin_r": (88, 0, 0)}, -0.32),
        (1.0, {"torso": (8, 0, 0), "head": (-4, 0, 0), "arm_l": (-58, 0, 12), "forearm_l": (-46, 0, 0), "arm_r": (-58, 0, -12), "forearm_r": (-46, 0, 0), "leg_l": (-88, 0, 0), "shin_l": (88, 0, 0), "leg_r": (-88, 0, 0), "shin_r": (88, 0, 0)}, -0.32),
    ],
    "sword_spar": [
        (0.0, {"torso": (12, 0, -18), "head": (-8, 0, 18), "arm_r": (-110, 0, -16), "forearm_r": (-28, 0, 0), "arm_l": (-42, 0, 18), "forearm_l": (-48, 0, 0), "leg_l": (-22, 0, 6), "shin_l": (26, 0, 0), "leg_r": (20, 0, -6), "shin_r": (16, 0, 0)}, 0.0),
        (0.5, {"torso": (18, 0, 26), "head": (-12, 0, -24), "arm_r": (-38, 0, 22), "forearm_r": (-14, 0, 0), "arm_l": (24, 0, -12), "forearm_l": (-42, 0, 0), "leg_l": (22, 0, 6), "shin_l": (16, 0, 0), "leg_r": (-24, 0, -6), "shin_r": (28, 0, 0)}, -0.04),
        (1.0, {"torso": (12, 0, -18), "head": (-8, 0, 18), "arm_r": (-110, 0, -16), "forearm_r": (-28, 0, 0), "arm_l": (-42, 0, 18), "forearm_l": (-48, 0, 0), "leg_l": (-22, 0, 6), "shin_l": (26, 0, 0), "leg_r": (20, 0, -6), "shin_r": (16, 0, 0)}, 0.0),
    ],
    "pickaxe_swing": [
        (0.0, {"torso": (-12, 0, -10), "head": (-6, 0, 8), "arm_r": (-145, 0, -10), "forearm_r": (-24, 0, 0), "arm_l": (-125, 0, 14), "forearm_l": (-28, 0, 0), "leg_l": (-16, 0, 6), "leg_r": (18, 0, -6)}, 0.0),
        (0.45, {"torso": (28, 0, 12), "head": (-16, 0, -8), "arm_r": (-42, 0, 8), "forearm_r": (-12, 0, 0), "arm_l": (-48, 0, -10), "forearm_l": (-18, 0, 0), "leg_l": (-24, 0, 6), "shin_l": (28, 0, 0), "leg_r": (22, 0, -6)}, -0.06),
        (1.0, {"torso": (-10, 0, -8), "head": (6, 0, 6), "arm_r": (-52, 0, -28), "forearm_r": (-76, 0, 0), "arm_l": (-56, 0, 26), "forearm_l": (-78, 0, 0), "leg_l": (-20, 0, 8), "leg_r": (20, 0, -8)}, 0.0),
    ],
    "recoil_shock": [
        (0.0, {"torso": (-14, 0, 0), "head": (-8, 0, 0), "arm_l": (-72, 0, 24), "forearm_l": (-68, 0, 0), "arm_r": (-72, 0, -24), "forearm_r": (-68, 0, 0), "leg_l": (-22, 0, 8), "leg_r": (22, 0, -8)}, 0.0),
        (1.0, {"torso": (-18, 0, 4), "head": (-10, 0, -4), "arm_l": (-86, 0, 28), "forearm_l": (-58, 0, 0), "arm_r": (-86, 0, -28), "forearm_r": (-58, 0, 0), "leg_l": (-26, 0, 10), "leg_r": (26, 0, -10)}, -0.04),
    ],
}


def animate_voxel_pose(
    char: Dict[str, Any],
    pose_name: str,
    start_frame: int,
    end_frame: int,
    *,
    root_start: Sequence[float] | None = None,
    root_end: Sequence[float] | None = None,
    facing_deg: float | None = None,
) -> None:
    from mathutils import Vector

    arm_obj = char["armature"]
    poses = _VOXEL_POSES.get(str(pose_name).strip().lower(), _VOXEL_POSES["stand_talk"])
    f0, f1 = max(1, int(start_frame)), max(int(start_frame) + 1, int(end_frame))
    p0 = Vector(root_start) if root_start is not None else arm_obj.location.copy()
    p1 = Vector(root_end) if root_end is not None else p0.copy()
    if facing_deg is not None:
        arm_obj.rotation_euler.z = math.radians(float(facing_deg))
        arm_obj.keyframe_insert("rotation_euler", frame=f0)
        arm_obj.keyframe_insert("rotation_euler", frame=f1)
    for pb in arm_obj.pose.bones:
        pb.rotation_mode = "XYZ"
    for frac, bmap, dz in poses:
        fr = max(f0, min(f1, int(round(f0 + frac * (f1 - f0)))))
        loc = p0.lerp(p1, frac)
        loc.z += dz
        arm_obj.location = loc
        arm_obj.keyframe_insert("location", frame=fr)
        for bname, rot_deg in bmap.items():
            pb = arm_obj.pose.bones.get(bname)
            if pb is None:
                continue
            pb.rotation_euler = tuple(math.radians(a) for a in rot_deg)
            pb.keyframe_insert("rotation_euler", frame=fr)


def create_voxel_prop(kind: str, name: str | None = None) -> Any:
    """Create a multi-voxel sword, pickaxe, lantern (with point light!), or map scroll."""
    import bpy

    k = str(kind or "sword").strip().lower()
    root = bpy.data.objects.new(name or f"VoxelProp_{k}", None)
    bpy.context.collection.objects.link(root)

    if k == "sword":
        mat_wood = make_voxel_material("oak_planks", "PropWood")
        mat_dark = _make_flat_mat("PropGrip", (0.18, 0.10, 0.05))
        spawn_voxel_block(f"{root.name}_Grip", (0, 0, 0.0), (0.06, 0.06, 0.24), mat_dark, bevel=0.008, parent=root)
        spawn_voxel_block(f"{root.name}_Guard", (0, 0, 0.13), (0.28, 0.07, 0.06), mat_dark, bevel=0.008, parent=root)
        spawn_voxel_block(f"{root.name}_Blade", (0, 0, 0.50), (0.09, 0.04, 0.72), mat_wood, bevel=0.008, parent=root)
    elif k == "pickaxe":
        mat_stick = make_voxel_material("oak_planks", "PropWood")
        mat_iron = _make_flat_mat("PropIron", (0.68, 0.72, 0.78), roughness=0.28)
        spawn_voxel_block(f"{root.name}_Handle", (0, 0, 0.26), (0.055, 0.055, 0.76), mat_stick, bevel=0.008, parent=root)
        spawn_voxel_block(f"{root.name}_Head", (0, 0, 0.62), (0.56, 0.07, 0.10), mat_iron, bevel=0.01, parent=root)
        spawn_voxel_block(f"{root.name}_TipL", (-0.28, 0, 0.55), (0.10, 0.065, 0.14), mat_iron, bevel=0.008, parent=root)
        spawn_voxel_block(f"{root.name}_TipR", (0.28, 0, 0.55), (0.10, 0.065, 0.14), mat_iron, bevel=0.008, parent=root)
    elif k == "lantern":
        mat_glow = make_voxel_material("gold_lantern", "PropLanternGlow")
        mat_iron = _make_flat_mat("PropIronDark", (0.14, 0.14, 0.16), roughness=0.45)
        spawn_voxel_block(f"{root.name}_Core", (0, 0, 0.0), (0.24, 0.24, 0.30), mat_glow, bevel=0.015, parent=root)
        spawn_voxel_block(f"{root.name}_Cap", (0, 0, 0.18), (0.30, 0.30, 0.06), mat_iron, bevel=0.01, parent=root)
        spawn_voxel_block(f"{root.name}_Base", (0, 0, -0.18), (0.30, 0.30, 0.06), mat_iron, bevel=0.01, parent=root)
        ld = bpy.data.lights.new(f"{root.name}_Light", type="POINT")
        ld.energy = 110.0
        ld.color = (1.0, 0.66, 0.26)
        ld.shadow_soft_size = 0.22
        lobj = bpy.data.objects.new(f"{root.name}_Light", ld)
        lobj.location = (0, 0, 0)
        bpy.context.collection.objects.link(lobj)
        lobj.parent = root
    return root


def mount_voxel_prop(prop: Any, char: Dict[str, Any], *, side: str = "R", offset: Sequence[float] = (0, 0, 0), rot_deg: Sequence[float] = (0, 0, 0)) -> None:
    bone = "forearm_r" if str(side).upper() == "R" else "forearm_l"
    _parent_to_bone(prop, char["armature"], bone, offset=offset, rot_deg=rot_deg)


# ---------------------------------------------------------------------------
# C) Pre-Built Cinema Voxel Sets (placed at distinct X offsets)
# ---------------------------------------------------------------------------
def _add_light(name: str, ltype: str, loc: Sequence[float], target: Sequence[float] | None, energy: float, color: Sequence[float], size: float = 1.5) -> Any:
    import bpy
    from mathutils import Vector

    ld = bpy.data.lights.new(name, type=ltype)
    ld.energy = float(energy)
    ld.color = tuple(float(c) for c in color[:3])
    if ltype == "AREA":
        ld.size = float(size)
    elif ltype == "POINT":
        ld.shadow_soft_size = float(size)
    elif ltype == "SUN":
        ld.angle = math.radians(1.6)
    obj = bpy.data.objects.new(name, ld)
    obj.location = tuple(float(x) for x in loc)
    if target is not None:
        obj.rotation_euler = (Vector(target) - Vector(loc)).to_track_quat("-Z", "Y").to_euler()
    bpy.context.collection.objects.link(obj)
    return obj


def build_cabin_set(origin: Sequence[float] = (0.0, 0.0, 0.0)) -> Dict[str, Any]:
    """Warm oak cabin interior with stone hearth fire, window view, table & glowing lantern."""
    ox, oy, oz = origin
    oak = make_voxel_material("oak_planks")
    log = make_voxel_material("spruce_log")
    cobble = make_voxel_material("cobblestone")
    fire = make_voxel_material("hearth_fire")
    red = make_voxel_material("wool_red")
    soup = _make_flat_mat("SoupOrange", (0.86, 0.38, 0.12), roughness=0.22)
    bowl = _make_flat_mat("BowlWood", (0.30, 0.17, 0.08), roughness=0.58)

    spawn_voxel_block("Cabin_Floor", (ox, oy, oz - 0.1), (9.0, 8.0, 0.2), oak, bevel=0.02)
    spawn_voxel_block("Cabin_BackWallL", (ox - 2.6, oy + 3.2, oz + 2.1), (3.8, 0.4, 4.4), oak, bevel=0.02)
    spawn_voxel_block("Cabin_BackWallR", (ox + 2.8, oy + 3.2, oz + 2.1), (3.4, 0.4, 4.4), oak, bevel=0.02)
    spawn_voxel_block("Cabin_BackWallBot", (ox + 0.15, oy + 3.2, oz + 0.65), (2.2, 0.4, 1.3), oak, bevel=0.02)
    spawn_voxel_block("Cabin_BackWallTop", (ox + 0.15, oy + 3.2, oz + 3.65), (2.2, 0.4, 1.3), oak, bevel=0.02)
    spawn_voxel_block("Cabin_SideL", (ox - 4.3, oy, oz + 2.1), (0.4, 8.0, 4.4), log, bevel=0.02)
    spawn_voxel_block("Cabin_SideR", (ox + 4.3, oy, oz + 2.1), (0.4, 8.0, 4.4), log, bevel=0.02)
    spawn_voxel_block("Cabin_Ceil", (ox, oy, oz + 4.3), (9.0, 8.0, 0.3), log, bevel=0.02)

    # Cozy stone hearth fireplace on left wall
    spawn_voxel_block("Cabin_HearthBack", (ox - 3.6, oy + 1.5, oz + 1.3), (1.0, 2.2, 2.6), cobble, bevel=0.03)
    spawn_voxel_block("Cabin_HearthFire", (ox - 3.2, oy + 1.5, oz + 0.42), (0.55, 1.15, 0.72), fire, bevel=0.02)
    hearth_lt = _add_light("Cabin_HearthLight", "POINT", (ox - 2.6, oy + 1.5, oz + 0.9), None, 420.0, (1.0, 0.50, 0.16), size=0.45)

    # Table + benches + soup bowl + glowing lantern
    spawn_voxel_block("Cabin_TableTop", (ox + 0.1, oy + 0.6, oz + 0.78), (2.4, 1.2, 0.14), oak, bevel=0.02)
    for lx in (-0.95, 0.95):
        for ly in (-0.42, 0.42):
            spawn_voxel_block(f"Cabin_Leg_{lx}_{ly}", (ox + 0.1 + lx, oy + 0.6 + ly, oz + 0.36), (0.16, 0.16, 0.72), log, bevel=0.015)
    spawn_voxel_block("Cabin_Runner", (ox + 0.1, oy + 0.6, oz + 0.86), (0.72, 1.24, 0.03), red, bevel=0.008)
    spawn_voxel_block("Cabin_Bowl", (ox - 0.15, oy + 0.5, oz + 0.92), (0.34, 0.34, 0.12), bowl, bevel=0.015)
    spawn_voxel_block("Cabin_Soup", (ox - 0.15, oy + 0.5, oz + 0.96), (0.28, 0.28, 0.06), soup, bevel=0.01)

    lantern = create_voxel_prop("lantern", "Cabin_TableLantern")
    lantern.location = (ox + 0.85, oy + 0.55, oz + 1.07)

    # Cool blue night/dusk window bounce + warm golden key sun shaft
    _add_light("Cabin_WindowCool", "AREA", (ox + 0.15, oy + 5.2, oz + 2.4), (ox + 0.1, oy + 0.4, oz + 1.0), 480.0, (0.48, 0.74, 1.0), size=2.2)
    _add_light("Cabin_SunShaft", "AREA", (ox - 1.5, oy - 2.6, oz + 3.4), (ox + 0.1, oy + 0.7, oz + 1.2), 260.0, (1.0, 0.82, 0.58), size=2.0)

    # Distant blue pine silhouettes visible outside window
    leaves = make_voxel_material("leaves")
    for px in (-1.4, 0.2, 1.8):
        spawn_voxel_block(f"Cabin_OutPine_{px}", (ox + px, oy + 8.5, oz + 2.2), (1.3, 1.3, 4.4), leaves, bevel=0.04)

    return {"origin": origin, "hearth_light": hearth_lt, "lantern": lantern}


def build_lakeside_set(origin: Sequence[float] = (40.0, 0.0, 0.0)) -> Dict[str, Any]:
    """Sunlit voxel meadow, sparkling lake, pine trees, and cabin backdrop."""
    ox, oy, oz = origin
    grass = make_voxel_material("grass")
    water = make_voxel_material("water")
    oak = make_voxel_material("oak_planks")
    log = make_voxel_material("spruce_log")
    leaves = make_voxel_material("leaves")

    spawn_voxel_block("Lake_Grass", (ox, oy - 1.0, oz - 0.15), (18.0, 10.0, 0.3), grass, bevel=0.02)
    spawn_voxel_block("Lake_Water", (ox, oy + 8.5, oz - 0.22), (24.0, 12.0, 0.2), water, bevel=0.01)
    spawn_voxel_block("Lake_Pier", (ox - 2.6, oy + 4.8, oz + 0.08), (1.8, 4.8, 0.16), oak, bevel=0.02)
    spawn_voxel_block("Lake_CabinBack", (ox + 5.6, oy + 3.2, oz + 2.0), (5.0, 4.2, 4.0), oak, bevel=0.03)
    spawn_voxel_block("Lake_CabinRoof", (ox + 5.6, oy + 3.2, oz + 4.3), (5.8, 4.8, 0.7), log, bevel=0.03)

    # Voxel pine trees framing the shoreline
    for idx, (tx, ty, th) in enumerate(((-5.8, 3.5, 4.8), (-3.8, 5.0, 5.6), (2.4, 4.6, 5.2), (8.2, 5.5, 6.2))):
        spawn_voxel_block(f"Lake_Trunk_{idx}", (ox + tx, oy + ty, oz + 1.1), (0.6, 0.6, 2.2), log, bevel=0.02)
        spawn_voxel_block(f"Lake_LeafA_{idx}", (ox + tx, oy + ty, oz + 2.8), (2.2, 2.2, 1.5), leaves, bevel=0.03)
        spawn_voxel_block(f"Lake_LeafB_{idx}", (ox + tx, oy + ty, oz + 4.1), (1.5, 1.5, 1.4), leaves, bevel=0.03)

    # Warm golden afternoon sun
    _add_light("Lake_Sun", "SUN", (ox - 6.0, oy - 8.0, oz + 10.0), (ox, oy, oz + 1.0), 4.2, (1.0, 0.90, 0.72))
    _add_light("Lake_SkyFill", "AREA", (ox, oy - 5.0, oz + 5.0), (ox, oy, oz + 1.2), 380.0, (0.64, 0.84, 1.0), size=4.0)
    return {"origin": origin}


def create_voxel_golem(name: str, location: Sequence[float], rotation_z_deg: float = 0.0) -> Dict[str, Any]:
    """Build a towering Stone Guardian Golem with glowing electric-blue eyes."""
    import bpy

    root = bpy.data.objects.new(name, None)
    root.location = tuple(float(x) for x in location)
    root.rotation_euler.z = math.radians(float(rotation_z_deg))
    bpy.context.collection.objects.link(root)

    mat_stone = make_voxel_material("stone_golem", f"{name}_Stone")
    mat_eye = make_voxel_material("cave_crystal_blue", f"{name}_Eye", emission_strength=9.5)

    spawn_voxel_block(f"{name}_LegL", (-0.36, 0, 0.65), (0.48, 0.50, 1.30), mat_stone, bevel=0.03, parent=root)
    spawn_voxel_block(f"{name}_LegR", (0.36, 0, 0.65), (0.48, 0.50, 1.30), mat_stone, bevel=0.03, parent=root)
    spawn_voxel_block(f"{name}_Torso", (0, 0, 1.85), (1.36, 0.72, 1.25), mat_stone, bevel=0.04, parent=root)
    spawn_voxel_block(f"{name}_ArmL", (-0.98, 0, 1.65), (0.50, 0.50, 1.65), mat_stone, bevel=0.03, parent=root)
    spawn_voxel_block(f"{name}_ArmR", (0.98, 0, 1.65), (0.50, 0.50, 1.65), mat_stone, bevel=0.03, parent=root)
    spawn_voxel_block(f"{name}_Head", (0, 0.12, 2.72), (0.64, 0.58, 0.62), mat_stone, bevel=0.03, parent=root)
    spawn_voxel_block(f"{name}_EyeL", (-0.15, 0.42, 2.78), (0.14, 0.05, 0.09), mat_eye, bevel=0.01, parent=root)
    spawn_voxel_block(f"{name}_EyeR", (0.15, 0.42, 2.78), (0.14, 0.05, 0.09), mat_eye, bevel=0.01, parent=root)
    return {"name": name, "root": root}


def build_cave_set(origin: Sequence[float] = (80.0, 0.0, 0.0)) -> Dict[str, Any]:
    """Dramatic stone-brick & mossy cavern with glowing blue crystal vein + Stone Golem."""
    ox, oy, oz = origin
    cobble = make_voxel_material("cobblestone")
    mossy = make_voxel_material("mossy_stone")
    brick = make_voxel_material("stone_brick")
    crystal = make_voxel_material("cave_crystal_blue")

    spawn_voxel_block("Cave_Floor", (ox, oy, oz - 0.15), (14.0, 14.0, 0.3), cobble, bevel=0.025)
    spawn_voxel_block("Cave_BackWall", (ox, oy + 5.2, oz + 3.0), (14.0, 0.8, 6.4), brick, bevel=0.03)
    spawn_voxel_block("Cave_SideL", (ox - 5.6, oy, oz + 3.0), (0.8, 14.0, 6.4), mossy, bevel=0.03)
    spawn_voxel_block("Cave_SideR", (ox + 5.6, oy, oz + 3.0), (0.8, 14.0, 6.4), mossy, bevel=0.03)
    spawn_voxel_block("Cave_Ceil", (ox, oy, oz + 5.8), (14.0, 14.0, 0.6), cobble, bevel=0.03)

    # Glowing electric-blue crystal pillars on left/back
    for i, (cx, cy, cz, cs) in enumerate(((-2.4, 3.8, 1.4, (0.55, 0.55, 2.6)), (-1.6, 4.2, 0.9, (0.42, 0.42, 1.8)), (2.6, 4.0, 1.2, (0.48, 0.48, 2.2)))):
        spawn_voxel_block(f"Cave_Crystal_{i}", (ox + cx, oy + cy, oz + cz), cs, crystal, bevel=0.02)

    _add_light("Cave_BlueGlow", "POINT", (ox - 1.8, oy + 3.2, oz + 1.8), None, 650.0, (0.20, 0.68, 1.0), size=0.6)
    _add_light("Cave_WarmTorch", "POINT", (ox + 2.2, oy - 1.4, oz + 2.0), None, 540.0, (1.0, 0.56, 0.20), size=0.45)

    golem = create_voxel_golem("Cave_Guardian", (ox + 1.55, oy + 2.4, oz), rotation_z_deg=155.0)
    return {"origin": origin, "golem": golem}


def build_map_table_closeup_set(origin: Sequence[float] = (120.0, 0.0, 0.0)) -> Dict[str, Any]:
    """Lantern-lit oak table draped in red woven cloth with crisp ancient pixel-art treasure map."""
    ox, oy, oz = origin
    oak = make_voxel_material("oak_planks")
    red = make_voxel_material("wool_red")
    map_mat = make_voxel_material("parchment_map", bump_strength=0.08, roughness=0.78)

    spawn_voxel_block("MapSet_Table", (ox, oy, oz - 0.10), (5.2, 4.0, 0.20), oak, bevel=0.02)
    spawn_voxel_block("MapSet_Cloth", (ox, oy, oz + 0.02), (3.8, 2.8, 0.04), red, bevel=0.01)
    spawn_voxel_block("MapSet_Scroll", (ox, oy, oz + 0.055), (2.25, 1.85, 0.025), map_mat, bevel=0.008)

    lantern = create_voxel_prop("lantern", "MapSet_Lantern")
    lantern.location = (ox + 1.45, oy + 0.85, oz + 0.26)
    _add_light("MapSet_WarmKey", "AREA", (ox + 1.2, oy + 0.6, oz + 2.2), (ox, oy, oz + 0.05), 320.0, (1.0, 0.72, 0.36), size=1.4)
    _add_light("MapSet_CoolRim", "AREA", (ox - 2.0, oy - 1.5, oz + 2.0), (ox, oy, oz + 0.05), 140.0, (0.50, 0.72, 1.0), size=1.6)
    return {"origin": origin, "lantern": lantern}


# ---------------------------------------------------------------------------
# D) Blender 5.0 Native Bloom Compositor & AgX Film Setup
# ---------------------------------------------------------------------------
def setup_voxel_cinema_look(scene: Any, *, bloom_strength: float = 0.42, exposure: float = 0.12) -> None:
    import bpy

    vs = getattr(scene, "view_settings", None)
    if vs is not None:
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
        vs.exposure = float(exposure)

    ng = bpy.data.node_groups.new(f"VoxelComp_{scene.name}", "CompositorNodeTree")
    ng.interface.new_socket(name="Image", in_out="OUTPUT", socket_type="NodeSocketColor")
    scene.compositing_node_group = ng
    nodes = ng.nodes
    links = ng.links
    rl = nodes.new("CompositorNodeRLayers")
    gl = nodes.new("CompositorNodeGlare")
    out = nodes.new("NodeGroupOutput")
    t_sock = gl.inputs.get("Type")
    if t_sock is not None:
        for opt in ("Bloom", "Fog Glow"):
            try:
                t_sock.default_value = opt
                break
            except Exception:
                continue
    for sname, val in (("Threshold", 1.25), ("Strength", bloom_strength), ("Size", 0.62)):
        s = gl.inputs.get(sname)
        if s is not None:
            try:
                s.default_value = float(val)
            except Exception:
                pass
    links.new(rl.outputs["Image"], gl.inputs["Image"])
    links.new(gl.outputs["Image"], out.inputs["Image"])
