"""
Story Studio 3D & 2.5D Blender Helper Library (Blender 4.x / 5.x + Metal Compatible)
Provides high-level atmospheric dark-storybook scene builders and 2.5D depth-parallax
relief generators for Gemini-authored bpy scripts and local AI + MiDaS workflows.
"""

import json
import math
import os
import random
import wave
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple

try:
    import bmesh  # type: ignore
    import bpy  # type: ignore
    from mathutils import Euler, Vector  # type: ignore
except ImportError:
    bmesh = None  # type: ignore
    bpy = None  # type: ignore
    Euler = None  # type: ignore
    Vector = None  # type: ignore
import numpy as np


def _set_bsdf_input(bsdf: Any, candidates: Sequence[str], value: Any) -> bool:
    if not bsdf:
        return False
    for name in candidates:
        sock = bsdf.inputs.get(name)
        if sock is not None:
            sock.default_value = value
            return True
    return False


def pick_render_engine(scene: Any) -> str:
    enum_ids = [item.identifier for item in scene.render.bl_rna.properties["engine"].enum_items]
    for pref in ("BLENDER_EEVEE_NEXT", "BLENDER_EEVEE", "CYCLES"):
        if pref in enum_ids:
            return pref
    return enum_ids[0] if enum_ids else "BLENDER_EEVEE"


def clear_scene() -> None:
    bpy.ops.wm.read_factory_settings(use_empty=True)
    for col_data in (bpy.data.objects, bpy.data.meshes, bpy.data.lights, bpy.data.cameras, bpy.data.materials, bpy.data.images, bpy.data.textures):
        for item in list(col_data):
            try:
                col_data.remove(item, do_unlink=True)
            except Exception:
                pass


def _make_principled_mat(
    name: str,
    base_color: Tuple[float, float, float, float] = (0.2, 0.2, 0.25, 1.0),
    roughness: float = 0.5,
    metallic: float = 0.0,
    specular: float = 0.45,
    emission_color: Optional[Tuple[float, float, float, float]] = None,
    emission_strength: float = 0.0,
) -> Any:
    mat = bpy.data.materials.new(name=name)
    mat.use_nodes = True
    nt = mat.node_tree
    bsdf = nt.nodes.get("Principled BSDF")
    if bsdf is None:
        bsdf = nt.nodes.new(type="ShaderNodeBsdfPrincipled")
    _set_bsdf_input(bsdf, ("Base Color",), base_color)
    _set_bsdf_input(bsdf, ("Metallic",), metallic)
    _set_bsdf_input(bsdf, ("Roughness",), roughness)
    _set_bsdf_input(bsdf, ("Specular IOR Level", "Specular"), specular)
    if emission_color is not None and emission_strength > 0.0:
        _set_bsdf_input(bsdf, ("Emission Color", "Emission"), emission_color)
        _set_bsdf_input(bsdf, ("Emission Strength",), emission_strength)
    return mat


def _ensure_collection(name: str) -> Any:
    col = bpy.data.collections.get(name)
    if col is None:
        col = bpy.data.collections.new(name)
        bpy.context.scene.collection.children.link(col)
    return col


def _link_to_collection(obj: Any, col: Any) -> None:
    for existing in list(obj.users_collection):
        existing.objects.unlink(obj)
    col.objects.link(obj)


def setup_render(
    out_dir: str,
    width: int = 1080,
    height: int = 1920,
    fps: int = 30,
    frames: int = 150,
    samples: int = 24,
    file_format: str = "PNG",
    jpeg_quality: int = 95,
    resolution_percentage: int = 100,
    use_raytracing: Optional[bool] = None,
    use_motion_blur: bool = False,
    shadow_resolution_scale: float = 0.6,
) -> Any:
    scene = bpy.context.scene
    scene.render.engine = pick_render_engine(scene)
    scene.render.resolution_x = int(width)
    scene.render.resolution_y = int(height)
    scene.render.resolution_percentage = max(25, min(100, int(resolution_percentage)))
    scene.render.fps = int(fps)
    scene.frame_start = 1
    scene.frame_end = int(frames)
    scene.frame_set(1)
    scene.render.use_motion_blur = bool(use_motion_blur)

    out_prefix = out_dir.rstrip("/") + "/frame_"
    scene.render.filepath = out_prefix
    fmt_up = str(file_format or "PNG").upper().strip()
    if fmt_up in ("JPEG", "JPG"):
        scene.render.image_settings.file_format = "JPEG"
        scene.render.image_settings.quality = max(70, min(100, int(jpeg_quality)))
        scene.render.image_settings.color_mode = "RGB"
    else:
        scene.render.image_settings.file_format = "PNG"
        scene.render.image_settings.color_mode = "RGB"

    if hasattr(scene, "eevee"):
        ee = scene.eevee
        for attr in ("taa_render_samples", "samples"):
            if hasattr(ee, attr):
                setattr(ee, attr, int(samples))
        if hasattr(ee, "use_taa_reprojection"):
            ee.use_taa_reprojection = True
        if hasattr(ee, "use_raytracing"):
            ee.use_raytracing = bool(use_raytracing) if use_raytracing is not None else (int(samples) >= 20)
        if hasattr(ee, "shadow_resolution_scale"):
            ee.shadow_resolution_scale = float(max(0.25, min(1.0, shadow_resolution_scale)))
        if hasattr(ee, "volumetric_start"):
            ee.volumetric_start = 0.5
        if hasattr(ee, "volumetric_end"):
            ee.volumetric_end = 45.0
        if hasattr(ee, "volumetric_samples"):
            ee.volumetric_samples = 32
        if hasattr(ee, "use_volumetric_shadows"):
            ee.use_volumetric_shadows = True

    try:
        valid_vt = [e.identifier for e in scene.view_settings.bl_rna.properties["view_transform"].enum_items]
        for preferred in ("AgX", "Filmic"):
            if preferred in valid_vt:
                scene.view_settings.view_transform = preferred
                break
        scene.view_settings.exposure = 0.15
    except Exception:
        pass

    return scene


def setup_noir_world(
    fog_density: float = 0.022,
    horizon_rgb: Tuple[float, float, float] = (0.014, 0.024, 0.058),
    moon_rgb: Tuple[float, float, float] = (0.58, 0.74, 1.0),
    moon_energy: float = 3.8,
) -> Any:
    scene = bpy.context.scene
    world = bpy.data.worlds.new("StoryNoirWorld")
    scene.world = world
    world.use_nodes = True
    nt = world.node_tree
    nt.nodes.clear()

    out = nt.nodes.new(type="ShaderNodeOutputWorld")
    bg = nt.nodes.new(type="ShaderNodeBackground")
    tex_coord = nt.nodes.new(type="ShaderNodeTexCoord")
    sep_xyz = nt.nodes.new(type="ShaderNodeSeparateXYZ")
    ramp = nt.nodes.new(type="ShaderNodeValToRGB")
    ramp.color_ramp.elements[0].position = 0.0
    ramp.color_ramp.elements[0].color = (horizon_rgb[0] * 1.4, horizon_rgb[1] * 1.4, horizon_rgb[2] * 1.5, 1.0)
    ramp.color_ramp.elements[1].position = 0.45
    ramp.color_ramp.elements[1].color = (0.004, 0.008, 0.022, 1.0)

    nt.links.new(tex_coord.outputs["Generated"], sep_xyz.inputs["Vector"])
    nt.links.new(sep_xyz.outputs["Z"], ramp.inputs["Fac"])
    nt.links.new(ramp.outputs["Color"], bg.inputs["Color"])
    bg.inputs["Strength"].default_value = 1.25
    nt.links.new(bg.outputs["Background"], out.inputs["Surface"])

    # Cool moonlight directional key
    moon_data = bpy.data.lights.new(name="MoonLight", type="SUN")
    moon_data.color = moon_rgb
    moon_data.energy = moon_energy
    moon_data.angle = math.radians(2.8)
    moon_obj = bpy.data.objects.new(name="MoonLight", object_data=moon_data)
    scene.collection.objects.link(moon_obj)
    moon_obj.location = (6.0, 20.0, 14.0)
    moon_obj.rotation_euler = Euler((math.radians(62.0), math.radians(-18.0), math.radians(-155.0)), "XYZ")

    # Subtle cyan/indigo overhead rim fill so dark stone silhouettes stay sculpted
    rim_data = bpy.data.lights.new(name="NoirRimArea", type="AREA")
    rim_data.color = (0.36, 0.56, 0.96)
    rim_data.energy = 260.0
    rim_data.size = 9.0
    rim_obj = bpy.data.objects.new(name="NoirRimArea", object_data=rim_data)
    scene.collection.objects.link(rim_obj)
    rim_obj.location = (0.0, 9.5, 8.2)
    rim_obj.rotation_euler = Euler((math.radians(122.0), 0.0, 0.0), "XYZ")

    # Visible glowing full moon in upper alley vista
    bpy.ops.mesh.primitive_uv_sphere_add(segments=32, ring_count=16, radius=1.65, location=(-0.9, 25.5, 8.4))
    moon_mesh = bpy.context.active_object
    moon_mesh.name = "FullMoonDisc"
    moon_mat = _make_principled_mat(
        "MoonGlowMat",
        base_color=(0.88, 0.94, 1.0, 1.0),
        emission_color=(0.76, 0.88, 1.0, 1.0),
        emission_strength=4.5,
        roughness=0.9,
    )
    moon_mesh.data.materials.append(moon_mat)

    # Bounded volumetric mist domain around the street so light beams glow naturally
    if fog_density > 0.0:
        bpy.ops.mesh.primitive_cube_add(size=1.0, location=(0.0, 8.0, 4.5))
        fog_box = bpy.context.active_object
        fog_box.name = "NoirFogVolume"
        fog_box.scale = (18.0, 32.0, 11.0)
        fog_mat = bpy.data.materials.new("NoirFogMat")
        fog_mat.use_nodes = True
        fnt = fog_mat.node_tree
        fnt.nodes.clear()
        fout = fnt.nodes.new(type="ShaderNodeOutputMaterial")
        pvol = fnt.nodes.new(type="ShaderNodeVolumePrincipled")
        pvol.inputs["Color"].default_value = (0.28, 0.36, 0.52, 1.0)
        pvol.inputs["Density"].default_value = float(fog_density)
        pvol.inputs["Anisotropy"].default_value = 0.55
        fnt.links.new(pvol.outputs["Volume"], fout.inputs["Volume"])
        fog_box.data.materials.append(fog_mat)

    return world


def create_lantern(
    name: str,
    loc: Tuple[float, float, float] = (0.0, 0.0, 1.2),
    color: Tuple[float, float, float] = (1.0, 0.54, 0.14),
    energy: float = 210.0,
    flicker: bool = True,
    frames: int = 150,
    scale: float = 1.0,
) -> Any:
    root = bpy.data.objects.new(name, None)
    bpy.context.scene.collection.objects.link(root)
    root.location = loc
    root.scale = (scale, scale, scale)

    iron_mat = _make_principled_mat(f"{name}_IronMat", base_color=(0.03, 0.035, 0.04, 1.0), metallic=0.85, roughness=0.42)
    glass_mat = _make_principled_mat(
        f"{name}_GlassMat",
        base_color=(color[0], color[1], color[2], 1.0),
        emission_color=(color[0], color[1], color[2], 1.0),
        emission_strength=16.0,
        roughness=0.2,
    )

    # Top & bottom caps
    for z_off, rad, h in ((0.14, 0.095, 0.045), (-0.14, 0.085, 0.035)):
        bpy.ops.mesh.primitive_cylinder_add(vertices=6, radius=rad, depth=h, location=(0, 0, z_off))
        cap = bpy.context.active_object
        cap.parent = root
        cap.data.materials.append(iron_mat)

    # Top handle ring
    bpy.ops.mesh.primitive_torus_add(major_radius=0.045, minor_radius=0.008, location=(0, 0, 0.19), rotation=(math.radians(90), 0, 0))
    ring = bpy.context.active_object
    ring.parent = root
    ring.data.materials.append(iron_mat)

    # Glowing amber lantern core
    bpy.ops.mesh.primitive_cylinder_add(vertices=8, radius=0.062, depth=0.23, location=(0, 0, 0.0))
    core = bpy.context.active_object
    core.parent = root
    core.data.materials.append(glass_mat)

    # 4 vertical brass/iron cage struts
    for ang_deg in (45, 135, 225, 315):
        ang = math.radians(ang_deg)
        sx = math.cos(ang) * 0.072
        sy = math.sin(ang) * 0.072
        bpy.ops.mesh.primitive_cylinder_add(vertices=6, radius=0.006, depth=0.26, location=(sx, sy, 0))
        strut = bpy.context.active_object
        strut.parent = root
        strut.data.materials.append(iron_mat)

    # Warm flickering point light
    lt_data = bpy.data.lights.new(name=f"{name}_Light", type="POINT")
    lt_data.color = color
    lt_data.energy = energy
    if hasattr(lt_data, "shadow_soft_size"):
        lt_data.shadow_soft_size = 0.14
    lt_obj = bpy.data.objects.new(name=f"{name}_Light", object_data=lt_data)
    bpy.context.scene.collection.objects.link(lt_obj)
    lt_obj.parent = root
    lt_obj.location = (0, 0, 0)

    if flicker and frames >= 12:
        step = max(2, frames // 25)
        for f in range(1, frames + 1, step):
            wave = 1.0 + 0.16 * math.sin(f * 0.42) + 0.09 * math.cos(f * 0.91)
            lt_data.energy = max(20.0, energy * wave)
            lt_data.keyframe_insert(data_path="energy", frame=f)
        lt_data.energy = energy
        lt_data.keyframe_insert(data_path="energy", frame=frames)

    return root


def create_stylized_character(
    name: str = "Traveler",
    loc: Tuple[float, float, float] = (0.0, 2.2, 0.0),
    rot_z: float = 0.0,
    cloak_color: Tuple[float, float, float] = (0.035, 0.045, 0.075),
    height: float = 1.78,
    has_lantern: bool = True,
    frames: int = 150,
    walk_dist: float = 1.15,
) -> Any:
    root = bpy.data.objects.new(name, None)
    bpy.context.scene.collection.objects.link(root)
    root.location = loc
    root.rotation_euler = Euler((0.0, 0.0, rot_z), "XYZ")

    s = height / 1.78
    cloak_mat = _make_principled_mat(f"{name}_Cloak", base_color=(*cloak_color, 1.0), roughness=0.84, specular=0.28)
    trim_mat = _make_principled_mat(f"{name}_Trim", base_color=(0.11, 0.075, 0.045, 1.0), roughness=0.76)
    boot_mat = _make_principled_mat(f"{name}_Boots", base_color=(0.025, 0.022, 0.02, 1.0), roughness=0.55)
    face_mat = _make_principled_mat(f"{name}_Face", base_color=(0.008, 0.008, 0.012, 1.0), roughness=0.98, specular=0.05)
    eye_mat = _make_principled_mat(
        f"{name}_Eyes",
        base_color=(1.0, 0.78, 0.35, 1.0),
        emission_color=(1.0, 0.72, 0.28, 1.0),
        emission_strength=9.0,
    )

    # Dark boots anchored firmly on floor (z = 0)
    for bx, by in ((-0.10 * s, -0.02 * s), (0.10 * s, 0.04 * s)):
        bpy.ops.mesh.primitive_cube_add(size=1.0, location=(bx, by, 0.09 * s))
        boot = bpy.context.active_object
        boot.parent = root
        boot.scale = (0.11 * s, 0.22 * s, 0.18 * s)
        boot.data.materials.append(boot_mat)

    # Grounded flowing coat/cloak mesh (flat hem above boots, clean silhouette, zero egg rounding)
    bpy.ops.mesh.primitive_cone_add(vertices=28, radius1=0.38 * s, radius2=0.17 * s, depth=1.18 * s, location=(0, 0, 0.74 * s))
    cloak = bpy.context.active_object
    cloak.parent = root
    cloak.scale = (1.12, 0.86, 1.0)
    cloak.data.materials.append(cloak_mat)
    for p in cloak.data.polygons:
        p.use_smooth = True

    # Draped shoulder capelet/shawl blending torso into hood seamlessly
    bpy.ops.mesh.primitive_cone_add(vertices=24, radius1=0.33 * s, radius2=0.15 * s, depth=0.36 * s, location=(0, 0.01 * s, 1.28 * s))
    shawl = bpy.context.active_object
    shawl.parent = root
    shawl.scale = (1.18, 0.92, 1.0)
    shawl.data.materials.append(trim_mat)
    for p in shawl.data.polygons:
        p.use_smooth = True

    # Shadowed face core tucked inside hood opening
    bpy.ops.mesh.primitive_uv_sphere_add(segments=16, ring_count=12, radius=0.125 * s, location=(0, -0.02 * s, 1.54 * s))
    head = bpy.context.active_object
    head.parent = root
    head.data.materials.append(face_mat)

    # Peaked storybook hood wrapping back/top/sides while leaving front shadow recess open
    bpy.ops.mesh.primitive_cone_add(vertices=20, radius1=0.22 * s, radius2=0.05 * s, depth=0.36 * s, location=(0, 0.065 * s, 1.58 * s))
    hood_back = bpy.context.active_object
    hood_back.parent = root
    hood_back.scale = (1.02, 1.24, 1.0)
    hood_back.rotation_euler = Euler((math.radians(-68), 0, 0), "XYZ")
    hood_back.data.materials.append(cloak_mat)
    for p in hood_back.data.polygons:
        p.use_smooth = True

    # Warm glowing eyes visible inside recessed front shadow (-Y side)
    for x_eye in (-0.044 * s, 0.044 * s):
        bpy.ops.mesh.primitive_uv_sphere_add(segments=8, ring_count=6, radius=0.016 * s, location=(x_eye, -0.132 * s, 1.545 * s))
        eye = bpy.context.active_object
        eye.parent = root
        eye.data.materials.append(eye_mat)

    # Shoulder-anchored right arm extending naturally forward to carry the lantern
    arm_pivot = bpy.data.objects.new(f"{name}_ArmPivot", None)
    bpy.context.scene.collection.objects.link(arm_pivot)
    arm_pivot.parent = root
    arm_pivot.location = (0.21 * s, 0.0 * s, 1.29 * s)

    bpy.ops.mesh.primitive_cylinder_add(vertices=12, radius=0.072 * s, depth=0.48 * s, location=(0.06 * s, -0.18 * s, -0.14 * s))
    arm_mesh = bpy.context.active_object
    arm_mesh.parent = arm_pivot
    arm_mesh.rotation_euler = Euler((math.radians(52), math.radians(-12), 0), "XYZ")
    arm_mesh.data.materials.append(cloak_mat)
    for p in arm_mesh.data.polygons:
        p.use_smooth = True

    if has_lantern:
        lantern = create_lantern(
            name=f"{name}_HandLantern",
            loc=(0.12 * s, -0.38 * s, -0.39 * s),
            color=(1.0, 0.56, 0.14),
            energy=240.0,
            flicker=True,
            frames=frames,
            scale=0.95 * s,
        )
        lantern.parent = arm_pivot

    # Keyframed deliberate nocturnal walk toward viewer (-Y) + subtle cloak sway
    if frames >= 10:
        x0, y0, z0 = loc
        for f in range(1, frames + 1, max(3, frames // 20)):
            t = (f - 1) / float(max(1, frames - 1))
            step_cycle = t * 4.5 * math.pi
            bob = abs(math.sin(step_cycle)) * 0.045 * s
            sway_y = math.sin(step_cycle) * math.radians(2.8)
            root.location = (x0, y0 - walk_dist * t, z0 + bob)
            root.rotation_euler = Euler((math.radians(2.0), sway_y, rot_z), "XYZ")
            root.keyframe_insert(data_path="location", frame=f)
            root.keyframe_insert(data_path="rotation_euler", frame=f)
            arm_pivot.rotation_euler = Euler((math.radians(math.sin(step_cycle) * 4.5), 0, 0), "XYZ")
            arm_pivot.keyframe_insert(data_path="rotation_euler", frame=f)
        root.location = (x0, y0 - walk_dist, z0)
        root.keyframe_insert(data_path="location", frame=frames)

    return root


def create_cobblestone_alley(length: float = 30.0, width: float = 5.4) -> None:
    col = _ensure_collection("AlleyEnvironment")

    # 1. Procedural wet cobblestone ground material (Voronoi cobble + puddle roughness)
    road_mat = bpy.data.materials.new("WetCobblestoneMat")
    road_mat.use_nodes = True
    nt = road_mat.node_tree
    bsdf = nt.nodes.get("Principled BSDF")
    _set_bsdf_input(bsdf, ("Base Color",), (0.045, 0.052, 0.068, 1.0))
    _set_bsdf_input(bsdf, ("Specular IOR Level", "Specular"), 0.85)

    tc = nt.nodes.new("ShaderNodeTexCoord")
    mp = nt.nodes.new("ShaderNodeMapping")
    mp.inputs["Scale"].default_value = (14.0, 28.0, 1.0)
    nt.links.new(tc.outputs["UV"], mp.inputs["Vector"])

    vor = nt.nodes.new("ShaderNodeTexVoronoi")
    vor.feature = "SMOOTH_F1"
    vor.inputs["Scale"].default_value = 3.6
    vor.inputs["Smoothness"].default_value = 0.35
    nt.links.new(mp.outputs["Vector"], vor.inputs["Vector"])

    cobble_ramp = nt.nodes.new("ShaderNodeValToRGB")
    cobble_ramp.color_ramp.elements[0].position = 0.15
    cobble_ramp.color_ramp.elements[0].color = (1.0, 1.0, 1.0, 1.0)
    cobble_ramp.color_ramp.elements[1].position = 0.65
    cobble_ramp.color_ramp.elements[1].color = (0.0, 0.0, 0.0, 1.0)
    nt.links.new(vor.outputs["Distance"], cobble_ramp.inputs["Fac"])

    bump = nt.nodes.new("ShaderNodeBump")
    bump.inputs["Strength"].default_value = 0.32
    bump.inputs["Distance"].default_value = 0.025
    nt.links.new(cobble_ramp.outputs["Color"], bump.inputs["Height"])
    nt.links.new(bump.outputs["Normal"], bsdf.inputs["Normal"])

    noise = nt.nodes.new("ShaderNodeTexNoise")
    noise.inputs["Scale"].default_value = 2.6
    noise.inputs["Detail"].default_value = 4.0
    nt.links.new(mp.outputs["Vector"], noise.inputs["Vector"])
    r_ramp = nt.nodes.new("ShaderNodeValToRGB")
    r_ramp.color_ramp.elements[0].position = 0.36
    r_ramp.color_ramp.elements[0].color = (0.07, 0.07, 0.07, 1.0)  # Wet mirror puddles
    r_ramp.color_ramp.elements[1].position = 0.64
    r_ramp.color_ramp.elements[1].color = (0.48, 0.48, 0.48, 1.0)  # Damp stone tops
    nt.links.new(noise.outputs["Fac"], r_ramp.inputs["Fac"])
    nt.links.new(r_ramp.outputs["Color"], bsdf.inputs["Roughness"])

    bpy.ops.mesh.primitive_plane_add(size=1.0, location=(0.0, length * 0.35 - 4.0, 0.0))
    road = bpy.context.active_object
    road.name = "WetCobbleRoad"
    road.scale = (width + 1.5, length, 1.0)
    road.data.materials.append(road_mat)
    _link_to_collection(road, col)

    # Materials for gothic stone buildings, slate roofs, lit windows
    wall_mat = _make_principled_mat("OldStoneWall", base_color=(0.055, 0.06, 0.078, 1.0), roughness=0.88, specular=0.25)
    trim_mat = _make_principled_mat("DarkTimberTrim", base_color=(0.03, 0.025, 0.02, 1.0), roughness=0.78)
    win_lit_mat = _make_principled_mat(
        "WarmLitWindow",
        base_color=(1.0, 0.62, 0.22, 1.0),
        emission_color=(1.0, 0.58, 0.18, 1.0),
        emission_strength=4.5,
    )
    win_dark_mat = _make_principled_mat("DarkWindow", base_color=(0.018, 0.025, 0.04, 1.0), roughness=0.12, specular=0.9)

    rng = random.Random(1337)
    half_w = width * 0.5

    for side in (-1, 1):
        # Sidewalk curb
        bpy.ops.mesh.primitive_cube_add(size=1.0, location=(side * (half_w + 0.35), length * 0.35 - 4.0, 0.09))
        curb = bpy.context.active_object
        curb.scale = (0.85, length, 0.18)
        curb.data.materials.append(wall_mat)
        _link_to_collection(curb, col)

        y_cursor = -3.0
        idx = 0
        while y_cursor < length - 5.0:
            b_len = rng.uniform(3.6, 5.2)
            b_h = rng.uniform(6.2, 9.2)
            b_depth = 3.4
            x_center = side * (half_w + 0.75 + b_depth * 0.5 + rng.uniform(-0.18, 0.22))
            y_center = y_cursor + b_len * 0.5

            bpy.ops.mesh.primitive_cube_add(size=1.0, location=(x_center, y_center, b_h * 0.5))
            bldg = bpy.context.active_object
            bldg.name = f"House_{side}_{idx}"
            bldg.scale = (b_depth, b_len - 0.08, b_h)
            bldg.data.materials.append(wall_mat)
            _link_to_collection(bldg, col)

            # Pitched roof cap
            bpy.ops.mesh.primitive_cylinder_add(vertices=3, radius=b_depth * 0.62, depth=b_len - 0.04, location=(x_center, y_center, b_h + 0.65), rotation=(math.radians(90), 0, 0))
            roof = bpy.context.active_object
            roof.data.materials.append(trim_mat)
            _link_to_collection(roof, col)

            # Facade windows facing alley
            face_x = x_center - side * (b_depth * 0.5 + 0.03)
            for floor_z in (2.3, 4.6, 6.8):
                if floor_z > b_h - 0.9:
                    continue
                for wy in (y_center - b_len * 0.22, y_center + b_len * 0.22):
                    bpy.ops.mesh.primitive_cube_add(size=1.0, location=(face_x, wy, floor_z))
                    win = bpy.context.active_object
                    win.scale = (0.08, 0.75, 1.15)
                    is_lit = rng.random() < 0.36
                    win.data.materials.append(win_lit_mat if is_lit else win_dark_mat)
                    _link_to_collection(win, col)
                    if is_lit and floor_z < 5.0:
                        w_lt = bpy.data.lights.new(name=f"WinLt_{side}_{idx}_{floor_z}", type="POINT")
                        w_lt.color = (1.0, 0.58, 0.22)
                        w_lt.energy = 28.0
                        w_obj = bpy.data.objects.new(name=f"WinLtObj_{side}_{idx}_{floor_z}", object_data=w_lt)
                        _link_to_collection(w_obj, col)
                        w_obj.location = (face_x - side * 0.35, wy, floor_z)

            y_cursor += b_len
            idx += 1

    # Tall gothic stone archway framing the distant moonlit horizon
    arch_y = 8.4
    for side in (-1, 1):
        bpy.ops.mesh.primitive_cube_add(size=1.0, location=(side * (half_w + 0.15), arch_y, 3.1))
        pil = bpy.context.active_object
        pil.scale = (0.95, 1.15, 6.2)
        pil.data.materials.append(wall_mat)
        _link_to_collection(pil, col)
    bpy.ops.mesh.primitive_cube_add(size=1.0, location=(0.0, arch_y, 6.65))
    lintel = bpy.context.active_object
    lintel.scale = (width + 1.8, 1.15, 1.0)
    lintel.data.materials.append(wall_mat)
    _link_to_collection(lintel, col)

    # Two wrought-iron wall streetlamps casting warm pools deeper down the alley
    for s_side, ly in ((-1, 5.4), (1, 11.4)):
        px = s_side * (half_w + 0.1)
        bpy.ops.mesh.primitive_cylinder_add(vertices=8, radius=0.055, depth=3.1, location=(px, ly, 1.55))
        pole = bpy.context.active_object
        pole.data.materials.append(trim_mat)
        _link_to_collection(pole, col)
        create_lantern(
            name=f"StreetLantern_{ly}",
            loc=(px - s_side * 0.26, ly, 3.02),
            color=(1.0, 0.52, 0.16),
            energy=165.0,
            flicker=False,
            scale=1.15,
        )


def create_ancient_trees(positions: Sequence[Tuple[float, float, float]] = ((-1.9, 15.5, 0.0), (2.0, 17.0, 0.0))) -> None:
    col = _ensure_collection("AlleyEnvironment")
    bark_mat = _make_principled_mat("AncientBark", base_color=(0.022, 0.02, 0.018, 1.0), roughness=0.95)
    rng = random.Random(77)

    for idx, (tx, ty, tz) in enumerate(positions):
        bpy.ops.mesh.primitive_cone_add(vertices=10, radius1=0.34, radius2=0.11, depth=6.2, location=(tx, ty, tz + 3.0))
        trunk = bpy.context.active_object
        trunk.name = f"AncientTree_{idx}"
        trunk.rotation_euler = Euler((rng.uniform(-0.08, 0.08), math.radians(-10 if tx > 0 else 10), 0), "XYZ")
        trunk.data.materials.append(bark_mat)
        _link_to_collection(trunk, col)

        for b in range(5):
            ang_z = rng.uniform(-1.1, 1.1)
            lean = math.radians(rng.uniform(32, 62)) * (-1 if tx > 0 else 1)
            bz = tz + rng.uniform(3.4, 5.6)
            bpy.ops.mesh.primitive_cone_add(vertices=8, radius1=0.11, radius2=0.02, depth=3.1, location=(tx + (-0.8 if tx > 0 else 0.8), ty, bz))
            br = bpy.context.active_object
            br.rotation_euler = Euler((rng.uniform(-0.35, 0.35), lean, ang_z), "XYZ")
            br.data.materials.append(bark_mat)
            _link_to_collection(br, col)


def create_embers_or_rain(
    mode: str = "embers",
    count: int = 65,
    bounds: Tuple[Tuple[float, float], Tuple[float, float], Tuple[float, float]] = ((-2.6, 2.6), (-3.5, 11.0), (0.3, 5.8)),
    frames: int = 150,
) -> None:
    col = _ensure_collection("StoryParticles")
    rng = random.Random(404)
    (xmin, xmax), (ymin, ymax), (zmin, zmax) = bounds

    if mode == "rain":
        mat = _make_principled_mat(
            "RainStreakMat",
            base_color=(0.68, 0.80, 1.0, 1.0),
            emission_color=(0.55, 0.72, 0.96, 1.0),
            emission_strength=1.2,
            roughness=0.1,
        )
    else:
        mat = _make_principled_mat(
            "AmberEmberMat",
            base_color=(1.0, 0.65, 0.16, 1.0),
            emission_color=(1.0, 0.56, 0.12, 1.0),
            emission_strength=18.0,
        )

    for i in range(int(count)):
        x0 = rng.uniform(xmin, xmax)
        y0 = rng.uniform(ymin, ymax)
        z0 = rng.uniform(zmin, zmax)
        if mode == "rain":
            bpy.ops.mesh.primitive_cylinder_add(vertices=5, radius=0.005, depth=0.35, location=(x0, y0, z0))
            p = bpy.context.active_object
            p.rotation_euler = Euler((0.0, math.radians(6.0), 0.0), "XYZ")
        else:
            r_sz = rng.uniform(0.012, 0.032)
            bpy.ops.mesh.primitive_uv_sphere_add(segments=6, ring_count=4, radius=r_sz, location=(x0, y0, z0))
            p = bpy.context.active_object

        p.name = f"StoryParticle_{mode}_{i}"
        p.data.materials.append(mat)
        _link_to_collection(p, col)

        span_z = max(1.0, zmax - zmin)
        speed = rng.uniform(0.55, 1.4)
        phase = rng.uniform(0.0, math.tau)
        for f in range(1, frames + 1, max(4, frames // 15)):
            t = (f - 1) / float(max(1, frames - 1))
            if mode == "rain":
                nz = zmax - ((zmax - z0 + t * speed * 14.0) % span_z)
                nx = x0 + math.sin(phase) * 0.08
            else:
                nz = zmin + ((z0 - zmin + t * speed * 2.2) % span_z)
                nx = x0 + math.sin(phase + t * 5.0) * 0.18
            p.location = (nx, y0, nz)
            p.keyframe_insert(data_path="location", frame=f)


def setup_cinematic_camera(
    start_pos: Tuple[float, float, float] = (0.45, -4.6, 1.55),
    end_pos: Tuple[float, float, float] = (-0.18, -2.5, 1.48),
    target_start: Tuple[float, float, float] = (0.0, 2.2, 1.42),
    target_end: Optional[Tuple[float, float, float]] = None,
    focal_length: float = 34.0,
    fstop: float = 2.4,
    frames: int = 150,
) -> Any:
    scene = bpy.context.scene
    tgt_end = target_end or target_start

    target = bpy.data.objects.new("CameraFocusTarget", None)
    scene.collection.objects.link(target)
    target.location = target_start

    cam_data = bpy.data.cameras.new("StoryCinematicCamera")
    cam_data.lens = float(focal_length)
    cam_data.sensor_fit = "HORIZONTAL"
    cam_data.clip_start = 0.1
    cam_data.clip_end = 150.0
    cam_data.dof.use_dof = True
    cam_data.dof.focus_object = target
    cam_data.dof.aperture_fstop = float(fstop)

    cam = bpy.data.objects.new("StoryCinematicCamera", object_data=cam_data)
    scene.collection.objects.link(cam)
    cam.location = start_pos
    scene.camera = cam

    trk = cam.constraints.new(type="TRACK_TO")
    trk.target = target
    trk.track_axis = "TRACK_NEGATIVE_Z"
    trk.up_axis = "UP_Y"

    cam.location = start_pos
    cam.keyframe_insert(data_path="location", frame=1)
    cam.location = end_pos
    cam.keyframe_insert(data_path="location", frame=max(2, frames))

    target.location = target_start
    target.keyframe_insert(data_path="location", frame=1)
    target.location = tgt_end
    target.keyframe_insert(data_path="location", frame=max(2, frames))

    return cam


def build_hybrid_25d_scene(
    color_img_path: str,
    depth_img_path: str,
    out_dir: str,
    width: int = 1080,
    height: int = 1920,
    fps: int = 30,
    frames: int = 150,
    samples: int = 20,
    displace_strength: float = 1.15,
) -> None:
    """
    Constructs a dense 3D displaced relief plane from an AI storybook illustration + MiDaS depth map,
    lights it with a sweeping 3D warm lantern + floating amber embers, and renders true 3D camera parallax.
    """
    clear_scene()
    setup_render(out_dir=out_dir, width=width, height=height, fps=fps, frames=frames, samples=samples)
    scene = bpy.context.scene

    # Clean dark ambient world so only our artwork + 3D lantern light drive look
    world = bpy.data.worlds.new("HybridWorld")
    scene.world = world
    world.use_nodes = True
    w_bg = world.node_tree.nodes.get("Background")
    if w_bg:
        w_bg.inputs["Color"].default_value = (0.012, 0.015, 0.025, 1.0)
        w_bg.inputs["Strength"].default_value = 0.6

    # Build 9:16 high-resolution quad grid (9.0 x 16.0 world units) with exact UVs
    plane_w = 9.0
    plane_h = 16.0
    cols = 144
    rows = 256

    mesh = bpy.data.meshes.new("Hybrid25DReliefMesh")
    bm = bmesh.new()
    uv_layer = bm.loops.layers.uv.new("UVMap")

    verts_grid = []
    for r in range(rows + 1):
        v_coord = r / float(rows)
        z_val = (v_coord - 0.5) * plane_h
        row_verts = []
        for c in range(cols + 1):
            u_coord = c / float(cols)
            x_val = (u_coord - 0.5) * plane_w
            v = bm.verts.new((x_val, 0.0, z_val))
            row_verts.append((v, u_coord, v_coord))
        verts_grid.append(row_verts)

    for r in range(rows):
        for c in range(cols):
            v00, u00, w00 = verts_grid[r][c]
            v10, u10, w10 = verts_grid[r][c + 1]
            v11, u11, w11 = verts_grid[r + 1][c + 1]
            v01, u01, w01 = verts_grid[r + 1][c]
            face = bm.faces.new((v00, v10, v11, v01))
            face.smooth = True
            uvs = ((u00, w00), (u10, w10), (u11, w11), (u01, w01))
            for loop, uv_val in zip(face.loops, uvs):
                loop[uv_layer].uv = uv_val

    bm.to_mesh(mesh)
    bm.free()

    relief_obj = bpy.data.objects.new("Hybrid25DRelief", mesh)
    scene.collection.objects.link(relief_obj)

    # Load color illustration into hybrid shader (preserves illustration detail + reacts to 3D lantern light)
    color_img = bpy.data.images.load(color_img_path, check_existing=True)
    mat = bpy.data.materials.new("Hybrid25DMat")
    mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()
    out_n = nt.nodes.new("ShaderNodeOutputMaterial")
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    _set_bsdf_input(bsdf, ("Roughness",), 0.72)
    _set_bsdf_input(bsdf, ("Specular IOR Level", "Specular"), 0.25)

    tex_node = nt.nodes.new("ShaderNodeTexImage")
    tex_node.image = color_img
    tex_node.extension = "EXTEND"

    nt.links.new(tex_node.outputs["Color"], bsdf.inputs["Base Color"])
    if "Emission Color" in bsdf.inputs:
        nt.links.new(tex_node.outputs["Color"], bsdf.inputs["Emission Color"])
        _set_bsdf_input(bsdf, ("Emission Strength",), 0.88)
    nt.links.new(bsdf.outputs["BSDF"], out_n.inputs["Surface"])
    relief_obj.data.materials.append(mat)

    # Apply MiDaS depth map displacement (+Y = push foreground closer toward -Y camera when Displace normal is +Z/-Y)
    depth_img = bpy.data.images.load(depth_img_path, check_existing=True)
    try:
        depth_img.colorspace_settings.name = "Non-Color"
    except Exception:
        pass
    disp_tex = bpy.data.textures.new("MiDaSDepthTex", type="IMAGE")
    disp_tex.image = depth_img
    disp_tex.extension = "EXTEND"

    disp = relief_obj.modifiers.new("DepthDisplace", type="DISPLACE")
    disp.texture = disp_tex
    disp.texture_coords = "UV"
    disp.direction = "Y"
    disp.mid_level = 0.5
    disp.strength = -abs(float(displace_strength))

    smooth_mod = relief_obj.modifiers.new("ReliefSmooth", type="SMOOTH")
    smooth_mod.factor = 0.45
    smooth_mod.iterations = 3

    # Subtle 3D lantern light orbiting softly in front of relief
    lt_data = bpy.data.lights.new("SweepingLantern", type="POINT")
    lt_data.color = (1.0, 0.62, 0.24)
    lt_data.energy = 140.0
    lt_obj = bpy.data.objects.new("SweepingLantern", lt_data)
    scene.collection.objects.link(lt_obj)
    for f in range(1, frames + 1, max(3, frames // 18)):
        t = (f - 1) / float(max(1, frames - 1))
        lt_obj.location = (-1.6 + 3.2 * t, -3.8, -0.4 + math.sin(t * math.pi) * 1.4)
        lt_obj.keyframe_insert(data_path="location", frame=f)

    # Foreground glowing amber embers floating physically between relief and camera
    create_embers_or_rain(
        mode="embers",
        count=38,
        bounds=((-3.2, 3.2), (-3.8, -1.3), (-5.5, 5.5)),
        frames=frames,
    )

    # True 3D camera dolly-in + lateral parallax arc calibrated to keep edges cleanly overscanned
    setup_cinematic_camera(
        start_pos=(-0.22, -8.5, -0.15),
        end_pos=(0.24, -7.1, 0.25),
        target_start=(0.0, -0.2, 0.0),
        target_end=(0.04, -0.35, 0.12),
        focal_length=42.0,
        fstop=2.8,
        frames=frames,
    )


# ═══════════════════════════════════════════════════════════════
# STORY HOST FORGE, 5 ARCHETYPES, 5 ENVIRONMENTS & AUDIO-REACTIVE
# ═══════════════════════════════════════════════════════════════


def hex_to_rgb(hex_str: Optional[str], fallback: Tuple[float, float, float] = (0.08, 0.12, 0.22)) -> Tuple[float, float, float]:
    s = (hex_str or "").strip().lstrip("#")
    if len(s) != 6:
        return fallback
    try:
        r = int(s[0:2], 16) / 255.0
        g = int(s[2:4], 16) / 255.0
        b = int(s[4:6], 16) / 255.0
        # Convert perceptual sRGB hex into Blender linear color space roughly via gamma 2.2
        return (pow(r, 2.2), pow(g, 2.2), pow(b, 2.2))
    except Exception:
        return fallback


def apply_audio_reactive_motion(
    host_root: Any,
    amplitude_curve: Optional[List[float]] = None,
    frames: int = 120,
) -> None:
    """Drives subtle natural head nods, gesture swings, and light pulse synced to RMS voice loudness."""
    if not host_root or frames < 6:
        return

    head_pivot = None
    arm_pivot = None
    host_lights: List[Tuple[Any, float]] = []

    def _walk(obj: Any):
        nonlocal head_pivot, arm_pivot
        if "HeadPivot" in obj.name:
            head_pivot = obj
        if "ArmPivot" in obj.name:
            arm_pivot = obj
        if getattr(obj, "type", "") == "LIGHT" and obj.data is not None:
            host_lights.append((obj.data, float(obj.data.energy or 120.0)))
        for ch in getattr(obj, "children", []):
            _walk(ch)

    _walk(host_root)

    curve = amplitude_curve or []
    step = 2 if curve else max(4, frames // 24)
    for f in range(1, frames + 1, step):
        t = (f - 1) / float(max(1, frames - 1))
        if curve:
            c_idx = min(len(curve) - 1, int(round(t * (len(curve) - 1))))
            amp = float(curve[c_idx])
        else:
            amp = 0.25 + 0.15 * math.sin(f * 0.22)

        if head_pivot is not None:
            nod_x = math.radians(-2.0 + 7.5 * amp * math.sin(f * 0.34))
            turn_z = math.radians(4.5 * math.sin(f * 0.08))
            tilt_y = math.radians(2.2 * amp * math.cos(f * 0.21))
            head_pivot.rotation_euler = Euler((nod_x, tilt_y, turn_z), "XYZ")
            head_pivot.keyframe_insert(data_path="rotation_euler", frame=f)

        if arm_pivot is not None:
            gest_x = math.radians(math.sin(f * 0.19) * (3.5 + 10.5 * amp))
            gest_z = math.radians(math.cos(f * 0.13) * (2.0 + 4.0 * amp))
            arm_pivot.rotation_euler = Euler((gest_x, 0.0, gest_z), "XYZ")
            arm_pivot.keyframe_insert(data_path="rotation_euler", frame=f)

        for lt_data, base_e in host_lights:
            lt_data.energy = max(20.0, base_e * (0.88 + 0.48 * amp))
            lt_data.keyframe_insert(data_path="energy", frame=f)


def import_custom_host_model(
    asset_path: str,
    name: str = "ChannelHost",
    loc: Tuple[float, float, float] = (0.0, 0.0, 0.0),
    rot_z: float = 0.0,
    target_height: float = 1.78,
    accent_rgb: Tuple[float, float, float] = (0.96, 0.56, 0.12),
    frames: int = 120,
) -> Any:
    """Loads an external .glb/.gltf/.blend host character, normalizes height to z=0, and attaches gesture rig."""
    scene = bpy.context.scene
    root = bpy.data.objects.new(name, None)
    scene.collection.objects.link(root)
    root.location = loc
    root.rotation_euler = Euler((0.0, 0.0, rot_z), "XYZ")

    before = set(bpy.data.objects)
    low = (asset_path or "").lower()
    if low.endswith((".glb", ".gltf")):
        bpy.ops.import_scene.gltf(filepath=asset_path)
    elif low.endswith(".blend"):
        with bpy.data.libraries.load(asset_path, link=False) as (data_from, data_to):
            data_to.objects = [o for o in data_from.objects if o not in ("StoryCinematicCamera", "MoonLight")]
        for obj in data_to.objects:
            if obj is not None:
                scene.collection.objects.link(obj)
    else:
        raise ValueError(f"Desteklenmeyen 3D karakter dosya biçimi: {asset_path}")

    new_objs = [o for o in bpy.data.objects if o not in before]
    meshes = [o for o in new_objs if o.type in ("MESH", "ARMATURE")]
    for o in new_objs:
        if o.type not in ("MESH", "ARMATURE", "EMPTY"):
            continue
        if o.parent is None:
            o.parent = root

    # Compute world-space Z height of imported meshes cleanly
    min_z, max_z = 1e9, -1e9
    for mo in meshes:
        if hasattr(mo, "bound_box") and mo.bound_box:
            for corner in mo.bound_box:
                wc = mo.matrix_world @ Vector(corner)
                min_z = min(min_z, wc.z)
                max_z = max(max_z, wc.z)
    if max_z > min_z and (max_z - min_z) > 1e-3:
        cur_h = max_z - min_z
        scale_f = float(target_height) / cur_h
        for mo in meshes:
            if mo.parent == root:
                mo.scale = (mo.scale.x * scale_f, mo.scale.y * scale_f, mo.scale.z * scale_f)
                mo.location = (mo.location.x * scale_f, mo.location.y * scale_f, (mo.location.z - min_z) * scale_f)

    # Create helper pivots for subtle audio-reactive sway + rim light
    head_piv = bpy.data.objects.new(f"{name}_HeadPivot", None)
    scene.collection.objects.link(head_piv)
    head_piv.parent = root
    head_piv.location = (0, 0, target_height * 0.82)

    lt = bpy.data.lights.new(f"{name}_HostRimLight", type="POINT")
    lt.color = accent_rgb
    lt.energy = 110.0
    lt_obj = bpy.data.objects.new(f"{name}_HostRimLight", lt)
    scene.collection.objects.link(lt_obj)
    lt_obj.parent = root
    lt_obj.location = (0.45, -0.55, target_height * 0.72)

    return root


def create_host_character(
    archetype: str = "lantern_traveler",
    name: str = "ChannelHost",
    loc: Tuple[float, float, float] = (0.0, 0.0, 0.0),
    rot_z: float = 0.0,
    cloak_rgb: Tuple[float, float, float] = (0.04, 0.06, 0.11),
    accent_rgb: Tuple[float, float, float] = (0.96, 0.56, 0.12),
    eye_rgb: Tuple[float, float, float] = (1.0, 0.72, 0.22),
    height: float = 1.78,
    frames: int = 120,
    stationary: bool = True,
    walk_dist: float = 0.9,
) -> Any:
    """
    Creates one of 5 stylized 3D host storyteller archetypes with named HeadPivot / ArmPivot
    ready for audio-reactive animation and custom color palette.
    """
    scene = bpy.context.scene
    root = bpy.data.objects.new(name, None)
    scene.collection.objects.link(root)
    root.location = loc
    root.rotation_euler = Euler((0.0, 0.0, rot_z), "XYZ")

    arch = (archetype or "lantern_traveler").strip().lower()
    s = height / 1.78

    cloak_mat = _make_principled_mat(f"{name}_Cloak", base_color=(*cloak_rgb, 1.0), roughness=0.82, specular=0.28)
    trim_mat = _make_principled_mat(f"{name}_Trim", base_color=(*accent_rgb, 1.0), roughness=0.58, metallic=0.25)
    boot_mat = _make_principled_mat(f"{name}_Boots", base_color=(0.02, 0.02, 0.024, 1.0), roughness=0.52)
    face_mat = _make_principled_mat(
        f"{name}_Face",
        base_color=(0.14, 0.10, 0.08, 1.0) if arch in ("modern_narrator", "wise_storyteller") else (0.01, 0.01, 0.015, 1.0),
        roughness=0.88,
    )
    eye_mat = _make_principled_mat(
        f"{name}_Eyes",
        base_color=(*eye_rgb, 1.0),
        emission_color=(*eye_rgb, 1.0),
        emission_strength=9.5,
    )

    # Boots anchored cleanly at z=0
    for bx, by in ((-0.10 * s, -0.02 * s), (0.10 * s, 0.03 * s)):
        bpy.ops.mesh.primitive_cube_add(size=1.0, location=(bx, by, 0.09 * s))
        boot = bpy.context.active_object
        boot.parent = root
        boot.scale = (0.11 * s, 0.22 * s, 0.18 * s)
        boot.data.materials.append(boot_mat)

    # Torso silhouette tailored by archetype
    if arch == "modern_narrator":
        bpy.ops.mesh.primitive_cylinder_add(vertices=20, radius=0.23 * s, depth=0.92 * s, location=(0, 0, 0.88 * s))
        torso = bpy.context.active_object
        torso.scale = (1.18, 0.78, 1.0)
    else:
        bpy.ops.mesh.primitive_cone_add(vertices=28, radius1=0.39 * s, radius2=0.17 * s, depth=1.18 * s, location=(0, 0, 0.74 * s))
        torso = bpy.context.active_object
        torso.scale = (1.12, 0.86, 1.0)
    torso.parent = root
    torso.data.materials.append(cloak_mat)
    for p in torso.data.polygons:
        p.use_smooth = True

    # Accent shawl / collar / stole
    bpy.ops.mesh.primitive_cone_add(vertices=24, radius1=0.32 * s, radius2=0.16 * s, depth=0.34 * s, location=(0, 0.01 * s, 1.29 * s))
    shawl = bpy.context.active_object
    shawl.parent = root
    shawl.scale = (1.16, 0.90, 1.0)
    shawl.data.materials.append(trim_mat)
    for p in shawl.data.polygons:
        p.use_smooth = True

    # Audio-reactive Head Pivot
    head_pivot = bpy.data.objects.new(f"{name}_HeadPivot", None)
    scene.collection.objects.link(head_pivot)
    head_pivot.parent = root
    head_pivot.location = (0, 0, 1.46 * s)

    bpy.ops.mesh.primitive_uv_sphere_add(segments=18, ring_count=12, radius=0.13 * s, location=(0, -0.02 * s, 0.08 * s))
    head = bpy.context.active_object
    head.parent = head_pivot
    head.data.materials.append(face_mat)
    for p in head.data.polygons:
        p.use_smooth = True

    # Glowing stylized eyes facing -Y
    for x_eye in (-0.045 * s, 0.045 * s):
        bpy.ops.mesh.primitive_uv_sphere_add(segments=8, ring_count=6, radius=0.017 * s, location=(x_eye, -0.135 * s, 0.095 * s))
        eye = bpy.context.active_object
        eye.parent = head_pivot
        eye.data.materials.append(eye_mat)

    if arch in ("lantern_traveler", "arcane_librarian"):
        bpy.ops.mesh.primitive_cone_add(vertices=22, radius1=0.22 * s, radius2=0.05 * s, depth=0.38 * s, location=(0, 0.065 * s, 0.13 * s))
        hood = bpy.context.active_object
        hood.parent = head_pivot
        hood.scale = (1.04, 1.26, 1.0)
        hood.rotation_euler = Euler((math.radians(-68), 0, 0), "XYZ")
        hood.data.materials.append(cloak_mat)
        for p in hood.data.polygons:
            p.use_smooth = True
    elif arch in ("wise_storyteller", "gothic_chronicler"):
        # Tall conical or brimmed narrator hat + silver beard for wise_storyteller
        bpy.ops.mesh.primitive_cylinder_add(vertices=24, radius=0.28 * s, depth=0.025 * s, location=(0, 0.0, 0.18 * s))
        brim = bpy.context.active_object
        brim.parent = head_pivot
        brim.data.materials.append(cloak_mat)
        h_crown = 0.36 * s if arch == "wise_storyteller" else 0.24 * s
        r2_crown = 0.02 * s if arch == "wise_storyteller" else 0.13 * s
        bpy.ops.mesh.primitive_cone_add(vertices=20, radius1=0.16 * s, radius2=r2_crown, depth=h_crown, location=(0, 0.01 * s, 0.18 * s + h_crown * 0.45))
        crown = bpy.context.active_object
        crown.parent = head_pivot
        crown.data.materials.append(cloak_mat)
        if arch == "wise_storyteller":
            beard_mat = _make_principled_mat(f"{name}_Beard", base_color=(0.76, 0.78, 0.82, 1.0), roughness=0.9)
            bpy.ops.mesh.primitive_cone_add(vertices=12, radius1=0.02 * s, radius2=0.09 * s, depth=0.24 * s, location=(0, -0.11 * s, -0.05 * s))
            beard = bpy.context.active_object
            beard.parent = head_pivot
            beard.data.materials.append(beard_mat)

    # Audio-reactive Arm Pivot + Signature Prop
    arm_pivot = bpy.data.objects.new(f"{name}_ArmPivot", None)
    scene.collection.objects.link(arm_pivot)
    arm_pivot.parent = root
    arm_pivot.location = (0.22 * s, 0.0, 1.28 * s)

    bpy.ops.mesh.primitive_cylinder_add(vertices=12, radius=0.068 * s, depth=0.45 * s, location=(0.06 * s, -0.18 * s, -0.14 * s))
    arm_mesh = bpy.context.active_object
    arm_mesh.parent = arm_pivot
    arm_mesh.rotation_euler = Euler((math.radians(52), math.radians(-12), 0), "XYZ")
    arm_mesh.data.materials.append(cloak_mat)
    for p in arm_mesh.data.polygons:
        p.use_smooth = True

    if arch == "arcane_librarian":
        # Glowing spellbound manuscript book held out in right hand
        bpy.ops.mesh.primitive_cube_add(size=1.0, location=(0.14 * s, -0.40 * s, -0.26 * s))
        tome = bpy.context.active_object
        tome.parent = arm_pivot
        tome.scale = (0.28 * s, 0.36 * s, 0.06 * s)
        tome.rotation_euler = Euler((math.radians(24), 0, math.radians(-18)), "XYZ")
        tome.data.materials.append(trim_mat)
        page_lt = bpy.data.lights.new(f"{name}_TomeGlow_Light", type="POINT")
        page_lt.color = accent_rgb
        page_lt.energy = 190.0
        pl_obj = bpy.data.objects.new(f"{name}_TomeGlow_Light", page_lt)
        scene.collection.objects.link(pl_obj)
        pl_obj.parent = arm_pivot
        pl_obj.location = (0.14 * s, -0.40 * s, -0.12 * s)
    elif arch == "modern_narrator":
        # Warm brass studio podcast/storytelling microphone in front
        bpy.ops.mesh.primitive_cylinder_add(vertices=10, radius=0.02 * s, depth=0.95 * s, location=(0.0, -0.48 * s, 0.48 * s))
        stand = bpy.context.active_object
        stand.parent = root
        stand.data.materials.append(boot_mat)
        bpy.ops.mesh.primitive_uv_sphere_add(segments=12, ring_count=8, radius=0.06 * s, location=(0.0, -0.48 * s, 1.02 * s))
        mic = bpy.context.active_object
        mic.parent = root
        mic.data.materials.append(trim_mat)
        face_lt = bpy.data.lights.new(f"{name}_StudioKey_Light", type="POINT")
        face_lt.color = accent_rgb
        face_lt.energy = 180.0
        fl_obj = bpy.data.objects.new(f"{name}_StudioKey_Light", face_lt)
        scene.collection.objects.link(fl_obj)
        fl_obj.parent = root
        fl_obj.location = (0.35 * s, -0.75 * s, 1.5 * s)
    else:
        lantern = create_lantern(
            name=f"{name}_HandLantern",
            loc=(0.12 * s, -0.38 * s, -0.38 * s),
            color=accent_rgb,
            energy=220.0,
            flicker=False,
            frames=frames,
            scale=0.92 * s,
        )
        lantern.parent = arm_pivot

    # Walking motion ONLY when not stationary
    if not stationary and frames >= 10:
        x0, y0, z0 = loc
        for f in range(1, frames + 1, max(3, frames // 20)):
            t = (f - 1) / float(max(1, frames - 1))
            step_cycle = t * 4.5 * math.pi
            bob = abs(math.sin(step_cycle)) * 0.04 * s
            root.location = (x0, y0 - walk_dist * t, z0 + bob)
            root.keyframe_insert(data_path="location", frame=f)

    return root


def create_story_environment(env_type: str = "fireplace_library", frames: int = 120) -> None:
    """Builds 1 of 5 signature 3D storytelling environments for Channel Host or Story Scenes."""
    env = (env_type or "fireplace_library").strip().lower()
    if env == "cobblestone_alley":
        setup_noir_world(fog_density=0.022, horizon_rgb=(0.015, 0.028, 0.068), moon_rgb=(0.56, 0.74, 1.0), moon_energy=4.0)
        create_cobblestone_alley(length=26.0, width=5.4)
        create_ancient_trees(positions=((-1.8, 15.5, 0.0), (1.9, 17.0, 0.0)))
        create_embers_or_rain(mode="embers", count=55, frames=frames)
        return

    scene = bpy.context.scene
    col = _ensure_collection("StoryStudioEnv")

    if env == "fireplace_library":
        # Cozy dark wood-paneled library with hearth fire behind storyteller
        world = bpy.data.worlds.new("LibraryWorld")
        scene.world = world
        world.use_nodes = True
        wbg = world.node_tree.nodes.get("Background")
        if wbg:
            wbg.inputs["Color"].default_value = (0.012, 0.010, 0.018, 1.0)
            wbg.inputs["Strength"].default_value = 0.8

        floor_mat = _make_principled_mat("WoodFloor", base_color=(0.055, 0.032, 0.018, 1.0), roughness=0.35, specular=0.7)
        shelf_mat = _make_principled_mat("ShelfWood", base_color=(0.04, 0.024, 0.014, 1.0), roughness=0.65)
        stone_mat = _make_principled_mat("HearthStone", base_color=(0.06, 0.058, 0.065, 1.0), roughness=0.88)
        book_mats = [
            _make_principled_mat("BookRed", base_color=(0.24, 0.04, 0.04, 1.0), roughness=0.7),
            _make_principled_mat("BookTeal", base_color=(0.04, 0.14, 0.18, 1.0), roughness=0.7),
            _make_principled_mat("BookOchre", base_color=(0.26, 0.16, 0.04, 1.0), roughness=0.65),
            _make_principled_mat("BookNavy", base_color=(0.05, 0.07, 0.18, 1.0), roughness=0.7),
        ]

        bpy.ops.mesh.primitive_plane_add(size=1.0, location=(0, 1.5, 0))
        fl = bpy.context.active_object
        fl.scale = (14.0, 14.0, 1.0)
        fl.data.materials.append(floor_mat)
        _link_to_collection(fl, col)

        # Back stone hearth fireplace at y=3.6
        bpy.ops.mesh.primitive_cube_add(size=1.0, location=(0, 3.8, 2.2))
        back_wall = bpy.context.active_object
        back_wall.scale = (14.0, 0.6, 7.5)
        back_wall.data.materials.append(shelf_mat)
        _link_to_collection(back_wall, col)

        for px in (-0.95, 0.95):
            bpy.ops.mesh.primitive_cube_add(size=1.0, location=(px, 3.3, 1.1))
            pil = bpy.context.active_object
            pil.scale = (0.55, 0.65, 2.2)
            pil.data.materials.append(stone_mat)
            _link_to_collection(pil, col)
        bpy.ops.mesh.primitive_cube_add(size=1.0, location=(0, 3.3, 2.1))
        mantel = bpy.context.active_object
        mantel.scale = (2.7, 0.8, 0.45)
        mantel.data.materials.append(stone_mat)
        _link_to_collection(mantel, col)

        # Glowing hearth embers & flickering fire light inside hearth
        fire_mat = _make_principled_mat("HearthFire", base_color=(1.0, 0.42, 0.08, 1.0), emission_color=(1.0, 0.44, 0.08, 1.0), emission_strength=16.0)
        for ix, rx in ((-0.28, 0.20), (0.0, 0.24), (0.28, 0.18)):
            bpy.ops.mesh.primitive_uv_sphere_add(segments=10, ring_count=8, radius=rx, location=(ix, 3.35, 0.26))
            ember_log = bpy.context.active_object
            ember_log.data.materials.append(fire_mat)
            _link_to_collection(ember_log, col)

        hearth_lt = bpy.data.lights.new("HearthFireLight", type="POINT")
        hearth_lt.color = (1.0, 0.50, 0.16)
        hearth_lt.energy = 380.0
        hearth_obj = bpy.data.objects.new("HearthFireLight", hearth_lt)
        _link_to_collection(hearth_obj, col)
        hearth_obj.location = (0.0, 2.85, 0.65)
        for f in range(1, max(2, frames + 1), max(3, frames // 18)):
            hearth_lt.energy = 360.0 + 95.0 * math.sin(f * 0.45)
            hearth_lt.keyframe_insert(data_path="energy", frame=f)

        # Side tall bookcases framing host cleanly
        rng = random.Random(2026)
        for sx in (-2.4, 2.4):
            bpy.ops.mesh.primitive_cube_add(size=1.0, location=(sx, 2.5, 2.0))
            case = bpy.context.active_object
            case.scale = (1.4, 2.4, 4.0)
            case.data.materials.append(shelf_mat)
            _link_to_collection(case, col)
            face_x = sx + (0.72 if sx < 0 else -0.72)
            for row_z in (0.65, 1.25, 1.85, 2.45):
                for b_i in range(6):
                    by = 1.6 + b_i * 0.30
                    bh = rng.uniform(0.28, 0.42)
                    bpy.ops.mesh.primitive_cube_add(size=1.0, location=(face_x, by, row_z + bh * 0.5))
                    bk = bpy.context.active_object
                    bk.scale = (0.24, 0.14, bh)
                    bk.data.materials.append(book_mats[(row_z.__hash__() + b_i) % len(book_mats)])
                    _link_to_collection(bk, col)

        # Cool moonlight rim fill from left for cinematic warm-vs-cool contrast
        cool_rim = bpy.data.lights.new("LibraryMoonRim", type="AREA")
        cool_rim.color = (0.38, 0.60, 1.0)
        cool_rim.energy = 240.0
        cool_rim.size = 4.0
        cr_obj = bpy.data.objects.new("LibraryMoonRim", cool_rim)
        _link_to_collection(cr_obj, col)
        cr_obj.location = (-3.2, -1.8, 3.4)
        cr_obj.rotation_euler = Euler((math.radians(65), 0, math.radians(-52)), "XYZ")

        create_embers_or_rain(mode="embers", count=28, bounds=((-1.8, 1.8), (-1.2, 3.2), (0.3, 3.5)), frames=frames)

    elif env == "dark_forest":
        setup_noir_world(fog_density=0.028, horizon_rgb=(0.012, 0.032, 0.045), moon_rgb=(0.48, 0.72, 1.0), moon_energy=4.2)
        ground_mat = _make_principled_mat("ForestMoss", base_color=(0.025, 0.04, 0.028, 1.0), roughness=0.92)
        bpy.ops.mesh.primitive_plane_add(size=1.0, location=(0, 8.0, 0))
        g = bpy.context.active_object
        g.scale = (26.0, 32.0, 1.0)
        g.data.materials.append(ground_mat)
        _link_to_collection(g, col)
        tree_pos = []
        rng = random.Random(515)
        for i in range(18):
            side = -1 if i % 2 == 0 else 1
            tx = side * rng.uniform(2.0, 6.2)
            ty = rng.uniform(-1.0, 19.0)
            tree_pos.append((tx, ty, 0.0))
        create_ancient_trees(positions=tree_pos)
        create_embers_or_rain(mode="embers", count=85, bounds=((-4.0, 4.0), (-2.0, 14.0), (0.3, 6.0)), frames=frames)

    elif env == "ancient_vault":
        setup_noir_world(fog_density=0.024, horizon_rgb=(0.014, 0.02, 0.035), moon_rgb=(0.35, 0.55, 0.85), moon_energy=1.6)
        stone_mat = _make_principled_mat("VaultStone", base_color=(0.05, 0.055, 0.068, 1.0), roughness=0.86)
        rune_mat = _make_principled_mat("RuneGlow", base_color=(0.2, 0.95, 0.75, 1.0), emission_color=(0.2, 0.95, 0.72, 1.0), emission_strength=9.0)
        bpy.ops.mesh.primitive_plane_add(size=1.0, location=(0, 8.0, 0))
        fl = bpy.context.active_object
        fl.scale = (14.0, 28.0, 1.0)
        fl.data.materials.append(stone_mat)
        _link_to_collection(fl, col)
        for py in range(0, 20, 4):
            for sx in (-2.6, 2.6):
                bpy.ops.mesh.primitive_cylinder_add(vertices=10, radius=0.45, depth=6.5, location=(sx, py, 3.25))
                col_m = bpy.context.active_object
                col_m.data.materials.append(stone_mat)
                _link_to_collection(col_m, col)
            bpy.ops.mesh.primitive_cube_add(size=1.0, location=(0, py, 6.6))
            beam = bpy.context.active_object
            beam.scale = (6.4, 0.85, 0.85)
            beam.data.materials.append(stone_mat)
            _link_to_collection(beam, col)
            create_lantern(name=f"VaultCandle_{py}", loc=(-2.0 if (py % 8 == 0) else 2.0, py, 1.8), color=(1.0, 0.60, 0.18), energy=150.0, flicker=False)
        bpy.ops.mesh.primitive_cylinder_add(vertices=6, radius=0.85, depth=0.95, location=(0, 8.5, 0.48))
        altar = bpy.context.active_object
        altar.data.materials.append(stone_mat)
        _link_to_collection(altar, col)
        bpy.ops.mesh.primitive_torus_add(major_radius=0.55, minor_radius=0.04, location=(0, 8.5, 0.98))
        ring = bpy.context.active_object
        ring.data.materials.append(rune_mat)
        _link_to_collection(ring, col)
        create_embers_or_rain(mode="embers", count=50, bounds=((-2.4, 2.4), (-1.5, 13.0), (0.3, 5.5)), frames=frames)

    else:  # stormy_lighthouse
        setup_noir_world(fog_density=0.025, horizon_rgb=(0.015, 0.032, 0.062), moon_rgb=(0.45, 0.68, 0.95), moon_energy=3.0)
        ocean_mat = _make_principled_mat("StormSea", base_color=(0.02, 0.04, 0.07, 1.0), roughness=0.14, specular=0.92)
        tower_mat = _make_principled_mat("TowerStone", base_color=(0.12, 0.13, 0.15, 1.0), roughness=0.85)
        bpy.ops.mesh.primitive_plane_add(size=1.0, location=(0, 12.0, 0.0))
        sea = bpy.context.active_object
        sea.scale = (45.0, 45.0, 1.0)
        sea.data.materials.append(ocean_mat)
        _link_to_collection(sea, col)
        bpy.ops.mesh.primitive_cone_add(vertices=16, radius1=1.4, radius2=0.9, depth=9.5, location=(2.2, 13.5, 4.75))
        tower = bpy.context.active_object
        tower.data.materials.append(tower_mat)
        _link_to_collection(tower, col)
        create_lantern(name="LighthouseBeacon", loc=(2.2, 13.5, 9.8), color=(1.0, 0.80, 0.40), energy=1200.0, flicker=True, frames=frames, scale=2.2)
        create_embers_or_rain(mode="rain", count=95, bounds=((-3.5, 3.5), (-3.0, 12.0), (0.2, 7.0)), frames=frames)


def build_host_forge_preview(
    host_cfg: Dict[str, Any],
    out_blend: str,
    out_preview_png: str,
) -> None:
    """Forges channel 3D storyteller .blend + crisp 900x900 portrait preview PNG."""
    clear_scene()
    scene = bpy.context.scene
    scene.render.engine = pick_render_engine(scene)
    scene.render.resolution_x = 900
    scene.render.resolution_y = 900
    scene.render.resolution_percentage = 100
    scene.render.filepath = out_preview_png
    scene.render.image_settings.file_format = "PNG"
    if hasattr(scene, "eevee"):
        for attr in ("taa_render_samples", "samples"):
            if hasattr(scene.eevee, attr):
                setattr(scene.eevee, attr, 16)
        if hasattr(scene.eevee, "use_raytracing"):
            scene.eevee.use_raytracing = False
    try:
        valid_vt = [e.identifier for e in scene.view_settings.bl_rna.properties["view_transform"].enum_items]
        for preferred in ("AgX", "Filmic"):
            if preferred in valid_vt:
                scene.view_settings.view_transform = preferred
                break
    except Exception:
        pass

    studio_env = host_cfg.get("studio_env") or "fireplace_library"
    create_story_environment(studio_env, frames=10)

    cloak_rgb = hex_to_rgb(host_cfg.get("cloak_hex"), (0.04, 0.06, 0.12))
    accent_rgb = hex_to_rgb(host_cfg.get("accent_hex"), (0.96, 0.56, 0.12))
    eye_rgb = hex_to_rgb(host_cfg.get("eye_glow_hex"), (1.0, 0.72, 0.22))
    src_type = (host_cfg.get("source_type") or "archetype").lower()
    asset_p = host_cfg.get("custom_asset_path") or ""

    if src_type == "upload" and asset_p:
        host_obj = import_custom_host_model(asset_p, name="ChannelHost", loc=(0.0, 0.4, 0.0), accent_rgb=accent_rgb, frames=10)
    else:
        host_obj = create_host_character(
            archetype=host_cfg.get("archetype") or "lantern_traveler",
            name="ChannelHost",
            loc=(0.0, 0.4, 0.0),
            cloak_rgb=cloak_rgb,
            accent_rgb=accent_rgb,
            eye_rgb=eye_rgb,
            frames=10,
            stationary=True,
        )

    # Studio key light illuminating face/cloak cleanly for portrait card
    key_lt = bpy.data.lights.new("HostPreviewKey", type="AREA")
    key_lt.color = (1.0, 0.85, 0.68)
    key_lt.energy = 160.0
    key_lt.size = 2.2
    key_obj = bpy.data.objects.new("HostPreviewKey", key_lt)
    scene.collection.objects.link(key_obj)
    key_obj.location = (1.8, -2.4, 2.3)
    key_obj.rotation_euler = Euler((math.radians(65), 0, math.radians(38)), "XYZ")

    setup_cinematic_camera(
        start_pos=(0.35, -3.1, 1.42),
        end_pos=(0.35, -3.1, 1.42),
        target_start=(0.0, 0.4, 1.24),
        focal_length=42.0,
        fstop=2.4,
        frames=10,
    )
    scene.frame_set(1)
    bpy.ops.wm.save_as_mainfile(filepath=out_blend)
    bpy.ops.render.render(write_still=True)


def build_story_presentation_scene(
    host_cfg: Dict[str, Any],
    story_env: str,
    presentation_mode: str,
    out_dir: str,
    width: int = 1080,
    height: int = 1920,
    fps: int = 24,
    frames: int = 120,
    samples: int = 12,
    amplitude_curve: Optional[List[float]] = None,
    phase: str = "story",
    is_pip: bool = False,
    camera_variant: int = 0,
) -> None:
    """
    Renders story episode Blender 3D scenes across all 3 presentation modes:
      - phase='opener' or is_pip=True: Studio Host talking with audio-reactive gestures
      - presentation_mode='in_scene_guide': Host animated inside story_env
      - story world pass: Pure animated atmospheric story environment + camera dolly
    """
    clear_scene()
    setup_render(out_dir=out_dir, width=width, height=height, fps=fps, frames=frames, samples=samples)

    cloak_rgb = hex_to_rgb(host_cfg.get("cloak_hex"), (0.04, 0.06, 0.12))
    accent_rgb = hex_to_rgb(host_cfg.get("accent_hex"), (0.96, 0.56, 0.12))
    eye_rgb = hex_to_rgb(host_cfg.get("eye_glow_hex"), (1.0, 0.72, 0.22))
    src_type = (host_cfg.get("source_type") or "archetype").lower()
    asset_p = host_cfg.get("custom_asset_path") or ""
    studio_env = host_cfg.get("studio_env") or "fireplace_library"

    def _spawn_host(loc_pt, stationary=True, walk_d=0.9):
        if src_type == "upload" and asset_p:
            h_obj = import_custom_host_model(asset_p, name="ChannelHost", loc=loc_pt, accent_rgb=accent_rgb, frames=frames)
        else:
            h_obj = create_host_character(
                archetype=host_cfg.get("archetype") or "lantern_traveler",
                name="ChannelHost",
                loc=loc_pt,
                cloak_rgb=cloak_rgb,
                accent_rgb=accent_rgb,
                eye_rgb=eye_rgb,
                frames=frames,
                stationary=stationary,
                walk_dist=walk_d,
            )
        apply_audio_reactive_motion(h_obj, amplitude_curve=amplitude_curve, frames=frames)
        return h_obj

    if is_pip:
        create_story_environment(studio_env, frames=frames)
        _spawn_host((0.0, 0.5, 0.0), stationary=True)
        setup_cinematic_camera(
            start_pos=(0.24, -2.55, 1.46),
            end_pos=(-0.18, -2.35, 1.48),
            target_start=(0.0, 0.4, 1.32),
            target_end=(0.0, 0.4, 1.34),
            focal_length=44.0,
            fstop=2.4,
            frames=frames,
        )
    elif phase == "opener":
        create_story_environment(studio_env, frames=frames)
        _spawn_host((0.0, 0.5, 0.0), stationary=True)
        setup_cinematic_camera(
            start_pos=(0.35, -3.55, 1.48),
            end_pos=(-0.12, -2.45, 1.45),
            target_start=(0.0, 0.4, 1.28),
            target_end=(0.0, 0.4, 1.34),
            focal_length=38.0,
            fstop=2.4,
            frames=frames,
        )
    elif presentation_mode == "in_scene_guide":
        create_story_environment(story_env, frames=frames)
        _spawn_host((0.12, 2.8, 0.0), stationary=False, walk_d=1.2)
        setup_cinematic_camera(
            start_pos=(0.45, -4.4, 1.52),
            end_pos=(-0.18, -2.2, 1.46),
            target_start=(0.05, 2.5, 1.38),
            target_end=(0.05, 1.35, 1.42),
            focal_length=34.0,
            fstop=2.4,
            frames=frames,
        )
    else:
        create_story_environment(story_env, frames=frames)
        if int(camera_variant or 0) == 1:
            setup_cinematic_camera(
                start_pos=(1.05, -2.1, 1.15),
                end_pos=(-0.45, 2.6, 1.35),
                target_start=(0.0, 5.5, 1.55),
                target_end=(0.0, 9.0, 1.85),
                focal_length=38.0,
                fstop=2.4,
                frames=frames,
            )
        else:
            setup_cinematic_camera(
                start_pos=(-0.35, -3.8, 1.65),
                end_pos=(0.25, 1.2, 1.55),
                target_start=(0.0, 7.5, 1.85),
                target_end=(0.0, 10.5, 2.0),
                focal_length=32.0,
                fstop=2.8,
                frames=frames,
            )


# ==============================================================================
# Roblox / Blocky 3D Cartoon Quality Guide Builders (ilgili.md Standard + ARDY)
# ==============================================================================

def make_textured_material(
    name: str,
    hex_color: str,
    roughness: float = 0.58,
    bump_strength: float = 0.08,
    metallic: float = 0.0,
    emission: float = 0.0,
) -> Any:
    """Creates a PBR material with Noise->Bump relief and +/-5% color variation (never flat solid plastic)."""
    base_rgb = hex_to_rgb(hex_color, (0.4, 0.4, 0.45))
    jitter = random.uniform(0.95, 1.05)
    c = (
        max(0.0, min(1.0, base_rgb[0] * jitter)),
        max(0.0, min(1.0, base_rgb[1] * jitter)),
        max(0.0, min(1.0, base_rgb[2] * jitter)),
        1.0,
    )
    mat = bpy.data.materials.new(name=name)
    mat.use_nodes = True
    nt = mat.node_tree
    bsdf = nt.nodes.get("Principled BSDF") or nt.nodes.new(type="ShaderNodeBsdfPrincipled")
    _set_bsdf_input(bsdf, ("Base Color",), c)
    _set_bsdf_input(bsdf, ("Roughness",), float(max(0.05, min(0.95, roughness))))
    _set_bsdf_input(bsdf, ("Metallic",), float(metallic))
    if emission > 0.0:
        _set_bsdf_input(bsdf, ("Emission Color", "Emission"), c)
        _set_bsdf_input(bsdf, ("Emission Strength",), float(emission))
    if bump_strength > 0.0:
        tc = nt.nodes.new(type="ShaderNodeTexCoord")
        noise = nt.nodes.new(type="ShaderNodeTexNoise")
        noise.inputs["Scale"].default_value = 14.0
        noise.inputs["Detail"].default_value = 4.0
        bump = nt.nodes.new(type="ShaderNodeBump")
        bump.inputs["Strength"].default_value = float(max(0.02, min(0.25, bump_strength)))
        bump.inputs["Distance"].default_value = 0.02
        nt.links.new(tc.outputs["Object"], noise.inputs["Vector"])
        nt.links.new(noise.outputs["Fac"], bump.inputs["Height"])
        nt.links.new(bump.outputs["Normal"], bsdf.inputs["Normal"])
    return mat


def make_parquet_material(
    name: str = "ParquetFloorMat",
    color_a: str = "#7c4e2a",
    color_b: str = "#59361b",
) -> Any:
    """Long, thin wooden parquet strips via Brick Texture (Brick Width ~2.4, Row Height ~0.3)."""
    ca = (*hex_to_rgb(color_a, (0.42, 0.25, 0.13)), 1.0)
    cb = (*hex_to_rgb(color_b, (0.31, 0.18, 0.09)), 1.0)
    mat = bpy.data.materials.new(name=name)
    mat.use_nodes = True
    nt = mat.node_tree
    bsdf = nt.nodes.get("Principled BSDF") or nt.nodes.new(type="ShaderNodeBsdfPrincipled")
    _set_bsdf_input(bsdf, ("Roughness",), 0.56)

    tc = nt.nodes.new(type="ShaderNodeTexCoord")
    brick = nt.nodes.new(type="ShaderNodeTexBrick")
    brick.inputs["Color1"].default_value = ca
    brick.inputs["Color2"].default_value = cb
    brick.inputs["Mortar"].default_value = (0.08, 0.05, 0.03, 1.0)
    brick.inputs["Scale"].default_value = 2.6
    brick.inputs["Mortar Size"].default_value = 0.014
    brick.inputs["Brick Width"].default_value = 2.4
    brick.inputs["Row Height"].default_value = 0.3

    noise = nt.nodes.new(type="ShaderNodeTexNoise")
    noise.inputs["Scale"].default_value = 18.0
    bump = nt.nodes.new(type="ShaderNodeBump")
    bump.inputs["Strength"].default_value = 0.07
    bump.inputs["Distance"].default_value = 0.015

    nt.links.new(tc.outputs["Object"], brick.inputs["Vector"])
    nt.links.new(tc.outputs["Object"], noise.inputs["Vector"])
    nt.links.new(brick.outputs["Color"], bsdf.inputs["Base Color"])
    nt.links.new(noise.outputs["Fac"], bump.inputs["Height"])
    nt.links.new(bump.outputs["Normal"], bsdf.inputs["Normal"])
    return mat


def add_beveled_box(
    name: str,
    size: Tuple[float, float, float] = (1.0, 1.0, 1.0),
    location: Tuple[float, float, float] = (0.0, 0.0, 0.0),
    mat: Any = None,
    bevel_width: float = 0.025,
    segments: int = 3,
    rotation: Tuple[float, float, float] = (0.0, 0.0, 0.0),
    parent: Any = None,
    collection: Any = None,
    pivot_offset: Optional[Tuple[float, float, float]] = None,
) -> Any:
    """Creates a beveled box cleanly (no sharp CG corners; calls view_layer.update() before parenting)."""
    mesh = bpy.data.meshes.new(name + "_Mesh")
    bm = bmesh.new()
    bmesh.ops.create_cube(bm, size=1.0)
    bmesh.ops.scale(bm, vec=Vector((float(size[0]), float(size[1]), float(size[2]))), verts=bm.verts)
    if pivot_offset is not None:
        bmesh.ops.translate(bm, vec=Vector(pivot_offset), verts=bm.verts)
    bm.to_mesh(mesh)
    bm.free()

    for poly in mesh.polygons:
        poly.use_smooth = True

    obj = bpy.data.objects.new(name, mesh)
    obj.location = Vector(location)
    obj.rotation_euler = Euler(rotation, "XYZ")
    if mat is not None:
        obj.data.materials.append(mat)

    bpy.context.scene.collection.objects.link(obj)
    if collection is not None:
        _link_to_collection(obj, collection)

    if bevel_width > 0.0:
        mod = obj.modifiers.new(name="Bevel", type="BEVEL")
        mod.width = float(bevel_width)
        mod.segments = int(segments)
        mod.limit_method = "ANGLE"
        try:
            mod.harden_normals = False
        except Exception:
            pass

    if parent is not None:
        bpy.context.view_layer.update()
        obj.parent = parent

    return obj


def add_beveled_cylinder(
    name: str,
    radius1: float = 0.10,
    radius2: float = 0.095,
    depth: float = 0.16,
    segments: int = 16,
    location: Tuple[float, float, float] = (0.0, 0.0, 0.0),
    mat: Any = None,
    rotation: Tuple[float, float, float] = (0.0, 0.0, 0.0),
    parent: Any = None,
    collection: Any = None,
    bevel_width: float = 0.008,
) -> Any:
    """Creates a smooth beveled cylindrical/conical mesh (neck, lamp shade, mug, cans)."""
    mesh = bpy.data.meshes.new(name + "_Mesh")
    bm = bmesh.new()
    bmesh.ops.create_cone(
        bm,
        cap_ends=True,
        cap_tris=False,
        segments=int(segments),
        radius1=float(radius1),
        radius2=float(radius2),
        depth=float(depth),
    )
    bm.to_mesh(mesh)
    bm.free()

    for poly in mesh.polygons:
        poly.use_smooth = True

    obj = bpy.data.objects.new(name, mesh)
    obj.location = Vector(location)
    obj.rotation_euler = Euler(rotation, "XYZ")
    if mat is not None:
        obj.data.materials.append(mat)
    bpy.context.scene.collection.objects.link(obj)
    if collection is not None:
        _link_to_collection(obj, collection)

    if bevel_width > 0.0:
        mod = obj.modifiers.new(name="Bevel", type="BEVEL")
        mod.width = float(bevel_width)
        mod.segments = 2
        mod.limit_method = "ANGLE"

    if parent is not None:
        bpy.context.view_layer.update()
        obj.parent = parent
    return obj


def _blend_pixel_mask(buf: np.ndarray, cov: np.ndarray, rgba: Tuple[float, float, float, float]) -> None:
    """Alpha-over composites a solid color modulated by [0..1] anti-aliased coverage mask onto RGBA float32 buffer."""
    a_src = np.clip(cov, 0.0, 1.0) * float(rgba[3])
    mask = a_src > 1e-4
    if not np.any(mask):
        return
    dst_rgb = buf[mask, :3]
    dst_a = buf[mask, 3:4]
    sa = a_src[mask, None]
    out_a = sa + dst_a * (1.0 - sa)
    safe_a = np.maximum(out_a, 1e-5)
    src_rgb = np.array(rgba[:3], dtype=np.float32)
    out_rgb = (src_rgb * sa + dst_rgb * dst_a * (1.0 - sa)) / safe_a
    buf[mask, :3] = out_rgb
    buf[mask, 3:4] = out_a


def _draw_aa_circle_np(buf: np.ndarray, cx: float, cy: float, r: float, rgba: Tuple[float, float, float, float], aa: float = 2.0) -> None:
    h, w, _ = buf.shape
    x0 = max(0, int(cx - r - aa - 2))
    x1 = min(w, int(cx + r + aa + 3))
    y0 = max(0, int(cy - r - aa - 2))
    y1 = min(h, int(cy + r + aa + 3))
    if x1 <= x0 or y1 <= y0:
        return
    yy, xx = np.ogrid[y0:y1, x0:x1]
    dist = np.sqrt((xx - cx) ** 2 + (yy - cy) ** 2) - float(r)
    cov = np.clip(0.5 - dist / float(max(0.5, aa)), 0.0, 1.0)
    _blend_pixel_mask(buf[y0:y1, x0:x1], cov, rgba)


def _draw_aa_capsule_np(
    buf: np.ndarray,
    ax: float,
    ay: float,
    bx: float,
    by: float,
    radius: float,
    rgba: Tuple[float, float, float, float],
    aa: float = 2.0,
) -> None:
    h, w, _ = buf.shape
    pad = int(radius + aa + 3)
    x0 = max(0, int(min(ax, bx) - pad))
    x1 = min(w, int(max(ax, bx) + pad + 1))
    y0 = max(0, int(min(ay, by) - pad))
    y1 = min(h, int(max(ay, by) + pad + 1))
    if x1 <= x0 or y1 <= y0:
        return
    yy, xx = np.mgrid[y0:y1, x0:x1]
    vx, vy = bx - ax, by - ay
    vv = vx * vx + vy * vy
    if vv < 1e-6:
        _draw_aa_circle_np(buf, ax, ay, radius, rgba, aa=aa)
        return
    t = np.clip(((xx - ax) * vx + (yy - ay) * vy) / vv, 0.0, 1.0)
    px = ax + t * vx
    py = ay + t * vy
    dist = np.sqrt((xx - px) ** 2 + (yy - py) ** 2) - float(radius)
    cov = np.clip(0.5 - dist / float(max(0.5, aa)), 0.0, 1.0)
    _blend_pixel_mask(buf[y0:y1, x0:x1], cov, rgba)


def _draw_aa_curve_np(
    buf: np.ndarray,
    pts: Sequence[Tuple[float, float]],
    thick: float,
    rgba: Tuple[float, float, float, float],
) -> None:
    r = float(thick) * 0.5
    for i in range(len(pts) - 1):
        _draw_aa_capsule_np(buf, pts[i][0], pts[i][1], pts[i + 1][0], pts[i + 1][1], r, rgba)


def _pack_numpy_rgba_image(name: str, buf: np.ndarray) -> Any:
    h, w, _ = buf.shape
    img = bpy.data.images.new(name=name, width=w, height=h, alpha=True)
    img.pixels.foreach_set(np.clip(buf, 0.0, 1.0).ravel().tolist())
    img.pack()
    return img


def create_blocky_face_texture(
    name: str = "FaceTex",
    expr: str = "normal",
    has_glasses: bool = False,
    eye_color: str = "#1f2937",
) -> Any:
    """
    Pure-NumPy 512x512 anti-aliased RGBA cartoon face expression texture (zero PIL needed).
    Supports 10 expressions, warm cheek blush, dual eye catchlights, and curved closed-eye blinks
    placed cleanly below high expressive eyebrows (never colliding with 3D glasses frames).
    """
    W, H = 512, 512
    buf = np.zeros((H, W, 4), dtype=np.float32)
    ink = (0.07, 0.05, 0.09, 1.0)
    ec = (*hex_to_rgb(eye_color, (0.12, 0.16, 0.22)), 1.0)
    white = (1.0, 1.0, 1.0, 1.0)
    mouth_bg = (0.48, 0.14, 0.19, 1.0)
    tongue = (0.86, 0.36, 0.42, 1.0)
    blush = (0.95, 0.46, 0.42, 0.24)
    nose_c = (0.68, 0.44, 0.34, 0.55)

    # Note: Blender UV Y=0 is bottom, Y=511 is top
    eye_y = 268
    brow_y = 374
    mouth_y = 144
    cheek_y = 198
    eye_dx = 94

    # Soft cheek warmth & gentle curved nose hint
    _draw_aa_circle_np(buf, 256 - 134, cheek_y, 32, blush, aa=14.0)
    _draw_aa_circle_np(buf, 256 + 134, cheek_y, 32, blush, aa=14.0)
    _draw_aa_curve_np(buf, [(248, 206), (256, 201), (264, 206)], 5.5, nose_c)

    # Eyes & Brows
    for side in (-1, 1):
        ex = 256 + side * eye_dx
        if expr == "blink":
            pts = [(ex - 38 + k * 7.6, eye_y - 10 * math.sin((k / 10.0) * math.pi)) for k in range(11)]
            _draw_aa_curve_np(buf, pts, 11.0, ink)
        elif expr == "deadpan":
            # Classic @capybluh flat half-lidded horizontal stare + flat brows
            _draw_aa_circle_np(buf, ex, eye_y - 4, 24, white)
            _draw_aa_circle_np(buf, ex, eye_y - 4, 13, ec)
            _draw_aa_circle_np(buf, ex, eye_y - 4, 7.5, ink)
            _draw_aa_circle_np(buf, ex - 4, eye_y + 1, 3.5, white)
            _draw_aa_curve_np(buf, [(ex - 38, eye_y + 16), (ex + 38, eye_y + 16)], 16.0, ink)
        elif expr in ("sus_squint", "smug"):
            _draw_aa_circle_np(buf, ex, eye_y - 4, 23, white)
            _draw_aa_circle_np(buf, ex + (5 if expr == "sus_squint" else 0), eye_y - 4, 12.5, ec)
            _draw_aa_circle_np(buf, ex + (5 if expr == "sus_squint" else 0), eye_y - 4, 7.0, ink)
            _draw_aa_circle_np(buf, ex - 4, eye_y + 1, 3.2, white)
            _draw_aa_curve_np(buf, [(ex - 38, eye_y + 14), (ex + 38, eye_y + 14)], 15.0, ink)
            _draw_aa_curve_np(buf, [(ex - 34, eye_y - 19), (ex + 34, eye_y - 19)], 8.0, ink)
        elif expr == "sleepy":
            pts = [(ex - 36 + k * 7.2, eye_y - 4 - 8 * math.sin((k / 10.0) * math.pi)) for k in range(11)]
            _draw_aa_curve_np(buf, pts, 10.0, ink)
            _draw_aa_curve_np(buf, [(ex - 36, eye_y + 8), (ex + 36, eye_y + 8)], 7.0, ink)
        elif expr in ("surprised", "panic", "excited"):
            _draw_aa_circle_np(buf, ex, eye_y, 44, ink)
            _draw_aa_circle_np(buf, ex, eye_y, 36, white)
            _draw_aa_circle_np(buf, ex, eye_y, 17, ec)
            _draw_aa_circle_np(buf, ex, eye_y, 9, ink)
            _draw_aa_circle_np(buf, ex - 8, eye_y + 9, 6.5, white)
            _draw_aa_circle_np(buf, ex + 7, eye_y - 7, 3.2, white)
        elif expr == "happy":
            pts = [(ex - 38 + k * 7.6, eye_y - 4 + 18 * math.sin((k / 10.0) * math.pi)) for k in range(11)]
            _draw_aa_curve_np(buf, pts, 12.0, ink)
        else:
            _draw_aa_circle_np(buf, ex, eye_y, 36, ink)
            _draw_aa_circle_np(buf, ex, eye_y, 29, white)
            ox = -4 * side if expr == "sneaky" else 0
            oy = -3 if expr == "sad" else 0
            _draw_aa_circle_np(buf, ex + ox, eye_y + oy, 16.5, ec)
            _draw_aa_circle_np(buf, ex + ox, eye_y + oy, 9.0, ink)
            _draw_aa_circle_np(buf, ex + ox - 7, eye_y + oy + 8, 6.0, white)
            _draw_aa_circle_np(buf, ex + ox + 6, eye_y + oy - 6, 3.0, white)

        # Eyebrows always high above optional 3D glasses
        if expr == "angry":
            _draw_aa_curve_np(buf, [(ex - side * 42, brow_y + 18), (ex + side * 38, brow_y - 16)], 14.0, ink)
        elif expr == "deadpan":
            _draw_aa_curve_np(buf, [(ex - 40, brow_y), (ex + 40, brow_y)], 13.0, ink)
        elif expr == "sus_squint":
            _draw_aa_curve_np(buf, [(ex - 40, brow_y + (-8 if side < 0 else 12)), (ex + 40, brow_y + (-10 if side < 0 else 4))], 13.5, ink)
        elif expr == "smug":
            _draw_aa_curve_np(buf, [(ex - 38, brow_y + (2 if side < 0 else 16)), (ex + 38, brow_y + (-2 if side < 0 else 18))], 12.5, ink)
        elif expr in ("surprised", "panic", "excited"):
            pts = [(ex - 42 + k * 8.4, brow_y + 14 + 12 * math.sin((k / 10.0) * math.pi)) for k in range(11)]
            _draw_aa_curve_np(buf, pts, 13.0, ink)
        elif expr == "sad":
            _draw_aa_curve_np(buf, [(ex - side * 40, brow_y - 14), (ex + side * 38, brow_y + 12)], 12.0, ink)
        elif expr == "sneaky":
            _draw_aa_curve_np(buf, [(ex - 40, brow_y + (6 if side < 0 else -8)), (ex + 40, brow_y + (-8 if side < 0 else 10))], 12.5, ink)
        else:
            pts = [(ex - 40 + k * 8.0, brow_y + 6 * math.sin((k / 10.0) * math.pi)) for k in range(11)]
            _draw_aa_curve_np(buf, pts, 12.5, ink)

    # Mouth expressions
    if expr in ("surprised", "panic"):
        _draw_aa_circle_np(buf, 256, mouth_y - 2, 28, ink)
        _draw_aa_circle_np(buf, 256, mouth_y - 2, 20, mouth_bg)
        _draw_aa_circle_np(buf, 256, mouth_y - 11, 11, tongue)
    elif expr == "deadpan":
        _draw_aa_curve_np(buf, [(216, mouth_y - 4), (296, mouth_y - 4)], 11.0, ink)
    elif expr == "sus_squint":
        _draw_aa_curve_np(buf, [(224, mouth_y - 6), (268, mouth_y - 4), (298, mouth_y + 4)], 10.5, ink)
    elif expr == "smug":
        _draw_aa_curve_np(buf, [(216, mouth_y - 4), (258, mouth_y - 6), (304, mouth_y + 14)], 11.5, ink)
    elif expr in ("happy", "excited"):
        pts_u = [(202 + k * 10.8, mouth_y + 10) for k in range(11)]
        pts_b = [(204 + k * 10.4, mouth_y + 10 - 36 * math.sin((k / 10.0) * math.pi)) for k in range(11)]
        _draw_aa_curve_np(buf, pts_u, 11.0, ink)
        _draw_aa_curve_np(buf, pts_b, 12.0, ink)
        _draw_aa_circle_np(buf, 256, mouth_y - 8, 13, tongue)
    elif expr in ("angry", "sad"):
        pts = [(210 + k * 9.2, mouth_y - 14 + 20 * math.sin((k / 10.0) * math.pi)) for k in range(11)]
        _draw_aa_curve_np(buf, pts, 11.0, ink)
    elif expr == "sneaky":
        _draw_aa_curve_np(buf, [(212, mouth_y), (256, mouth_y - 4), (302, mouth_y + 10)], 10.5, ink)
    else:
        pts = [(212 + k * 8.8, mouth_y - 6 * math.sin((k / 10.0) * math.pi)) for k in range(11)]
        _draw_aa_curve_np(buf, pts, 10.5, ink)

    img = _pack_numpy_rgba_image(name, buf)
    mat = bpy.data.materials.new(name=name + "_Mat")
    mat.use_nodes = True
    nt = mat.node_tree
    bsdf = nt.nodes.get("Principled BSDF") or nt.nodes.new(type="ShaderNodeBsdfPrincipled")
    _set_bsdf_input(bsdf, ("Roughness",), 0.58)
    _set_bsdf_input(bsdf, ("Specular IOR Level", "Specular"), 0.12)
    tex_node = nt.nodes.new(type="ShaderNodeTexImage")
    tex_node.image = img
    tex_node.extension = "CLIP"
    nt.links.new(tex_node.outputs["Color"], bsdf.inputs["Base Color"])
    nt.links.new(tex_node.outputs["Alpha"], bsdf.inputs["Alpha"])
    if hasattr(mat, "blend_method"):
        mat.blend_method = "BLEND"
    return mat


def create_blocky_cartoon_character(
    name: str = "Benny",
    location: Tuple[float, float, float] = (0.0, 0.0, 0.0),
    shirt_hex: str = "#2563eb",
    pants_hex: str = "#1e293b",
    skin_hex: str = "#f3c6a0",
    hair_hex: str = "#1e1b2e",
    shoe_hex: str = "#f8fafc",
    tie_hex: Optional[str] = None,
    glasses: bool = False,
    expr: str = "normal",
    collection: Any = None,
    hair_style: str = "short_bangs",
    outfit_style: str = "shirt_tie",
    height_scale: float = 1.0,
) -> Dict[str, Any]:
    """
    Creates an articulated 50+ piece toy-grade Roblox/Pixar blocky character:
    - Smooth skin neck cylinder eliminating any floating-head gap
    - Multi-piece sculpted hair (`short_bangs`, `long`, `bob`, `ponytail`, `cap`, `bald`) strictly outside head bevel
    - Outfit styles (`shirt_tie`, `hoodie`, `coat`, `tshirt`) + height_scale [0.65..1.35]
    - Real 3D beveled glasses frames + bridge + temples below high eyebrows (when glasses=True)
    - 10 pre-built 512x512 anti-aliased expression planes switched via CONSTANT keyframes
    """
    col = collection or _ensure_collection(f"Karakter_{name}")

    root = bpy.data.objects.new(name, None)
    root.empty_display_type = "PLAIN_AXES"
    root.location = Vector(location)
    sc = max(0.65, min(1.35, float(height_scale or 1.0)))
    if abs(sc - 1.0) > 1e-4:
        root.scale = Vector((sc, sc, sc))
    bpy.context.scene.collection.objects.link(root)
    _link_to_collection(root, col)

    mat_skin = make_textured_material(f"{name}_Skin", skin_hex, roughness=0.56, bump_strength=0.03)
    mat_shirt = make_textured_material(f"{name}_Shirt", shirt_hex, roughness=0.72, bump_strength=0.11)
    mat_cuff = make_textured_material(f"{name}_Cuff", shirt_hex, roughness=0.66, bump_strength=0.12)
    mat_pants = make_textured_material(f"{name}_Pants", pants_hex, roughness=0.75, bump_strength=0.12)
    mat_hair = make_textured_material(f"{name}_Hair", hair_hex, roughness=0.58, bump_strength=0.08)
    mat_shoe = make_textured_material(f"{name}_Shoe", shoe_hex, roughness=0.45, bump_strength=0.05)
    mat_sole = make_textured_material(f"{name}_Sole", "#e2e8f0", roughness=0.52, bump_strength=0.06)
    mat_collar = make_textured_material(f"{name}_Collar", "#f8fafc", roughness=0.55, bump_strength=0.04)
    mat_belt = make_textured_material(f"{name}_Belt", "#111827", roughness=0.42, bump_strength=0.04)
    mat_buckle = make_textured_material(f"{name}_Buckle", "#fbbf24", roughness=0.28, bump_strength=0.02, metallic=0.82)
    mat_glasses = make_textured_material(f"{name}_Glasses", "#18181b", roughness=0.25, bump_strength=0.01, metallic=0.55)
    mat_tie = make_textured_material(f"{name}_Tie", tie_hex or "#dc2626", roughness=0.62, bump_strength=0.08)

    torso_w, torso_d, torso_h = 0.62, 0.34, 0.72
    leg_w, leg_d, leg_h = 0.27, 0.29, 0.70
    arm_w, arm_d, arm_h = 0.21, 0.23, 0.66
    head_w, head_d, head_h = 0.50, 0.48, 0.50  # ~80% of torso_w

    # Torso pivoted cleanly at pelvis base (z = leg_h)
    torso = add_beveled_box(
        f"{name}_Govde", (torso_w, torso_d, torso_h), (0.0, 0.0, leg_h), mat_shirt,
        bevel_width=0.032, segments=3, parent=root, collection=col,
        pivot_offset=(0.0, 0.0, torso_h * 0.5),
    )

    out_kind = (outfit_style or "shirt_tie").strip().lower()
    if out_kind == "hoodie":
        # Kangaroo pocket, waist ribbing, cozy hood drape behind neck & 2 drawstring cords
        add_beveled_box(
            f"{name}_KanguruCep", (0.36, 0.045, 0.22), (0.0, -torso_d * 0.5 - 0.012, 0.23), mat_cuff,
            bevel_width=0.014, segments=2, parent=torso, collection=col,
        )
        add_beveled_box(
            f"{name}_BelLastik", (torso_w + 0.02, torso_d + 0.02, 0.09), (0.0, 0.0, 0.048), mat_cuff,
            bevel_width=0.012, segments=2, parent=torso, collection=col,
        )
        add_beveled_box(
            f"{name}_KapusonYaka", (0.38, 0.16, 0.12), (0.0, 0.08, torso_h - 0.01), mat_cuff,
            bevel_width=0.024, segments=2, parent=torso, collection=col,
        )
        add_beveled_box(
            f"{name}_KapusonArka", (0.36, 0.15, 0.24), (0.0, torso_d * 0.5 + 0.045, torso_h - 0.08), mat_shirt,
            bevel_width=0.028, segments=2, rotation=(-0.18, 0.0, 0.0), parent=torso, collection=col,
        )
        for dx_c in (-0.065, 0.065):
            add_beveled_box(
                f"{name}_Ip_{dx_c}", (0.024, 0.022, 0.20), (dx_c, -torso_d * 0.5 - 0.015, torso_h - 0.14), mat_collar,
                bevel_width=0.006, segments=1, parent=torso, collection=col,
            )
    elif out_kind == "coat":
        # Open coat lapels, waist belt/buckle & flanking hip coat tails
        add_beveled_box(
            f"{name}_KabanYakaSol", (0.13, 0.04, 0.46), (-0.12, -torso_d * 0.5 - 0.014, torso_h * 0.62), mat_cuff,
            bevel_width=0.010, segments=2, rotation=(0.0, 0.0, 0.08), parent=torso, collection=col,
        )
        add_beveled_box(
            f"{name}_KabanYakaSag", (0.13, 0.04, 0.46), (0.12, -torso_d * 0.5 - 0.014, torso_h * 0.62), mat_cuff,
            bevel_width=0.010, segments=2, rotation=(0.0, 0.0, -0.08), parent=torso, collection=col,
        )
        add_beveled_box(
            f"{name}_IcKazak", (0.16, 0.03, 0.56), (0.0, -torso_d * 0.5 - 0.008, torso_h * 0.50), mat_collar,
            bevel_width=0.008, segments=2, parent=torso, collection=col,
        )
        for side_c, sx_c in (("Sol", -0.22), ("Sag", 0.22)):
            add_beveled_box(
                f"{name}_KabanEtek{side_c}", (0.24, torso_d + 0.03, 0.28), (sx_c, 0.0, -0.10), mat_shirt,
                bevel_width=0.020, segments=2, parent=torso, collection=col,
            )
        add_beveled_box(
            f"{name}_KabanEtekArka", (torso_w + 0.03, 0.07, 0.28), (0.0, torso_d * 0.5 + 0.01, -0.10), mat_shirt,
            bevel_width=0.018, segments=2, parent=torso, collection=col,
        )
        add_beveled_box(
            f"{name}_Kemer", (torso_w + 0.032, torso_d + 0.032, 0.075), (0.0, 0.0, 0.07), mat_belt,
            bevel_width=0.01, segments=2, parent=torso, collection=col,
        )
        add_beveled_box(
            f"{name}_KemerToka", (0.10, 0.036, 0.085), (0.0, -torso_d * 0.5 - 0.016, 0.07), mat_buckle,
            bevel_width=0.01, segments=2, parent=torso, collection=col,
        )
    elif out_kind == "tshirt":
        # Clean crew neck + chest hem without collar/buttons/tie
        add_beveled_cylinder(
            f"{name}_TshirtYaka", radius1=0.155, radius2=0.145, depth=0.045, segments=18,
            location=(0.0, 0.0, torso_h + 0.005), mat=mat_collar, parent=torso, collection=col, bevel_width=0.006,
        )
        add_beveled_box(
            f"{name}_Kemer", (torso_w + 0.022, torso_d + 0.022, 0.068), (0.0, 0.0, 0.045), mat_belt,
            bevel_width=0.01, segments=2, parent=torso, collection=col,
        )
    else:  # "shirt_tie"
        add_beveled_box(
            f"{name}_YakaSol", (0.14, torso_d + 0.025, 0.085), (-0.08, 0.0, torso_h - 0.025), mat_collar,
            bevel_width=0.012, segments=2, rotation=(0.0, 0.14, 0.0), parent=torso, collection=col,
        )
        add_beveled_box(
            f"{name}_YakaSag", (0.14, torso_d + 0.025, 0.085), (0.08, 0.0, torso_h - 0.025), mat_collar,
            bevel_width=0.012, segments=2, rotation=(0.0, -0.14, 0.0), parent=torso, collection=col,
        )
        add_beveled_box(
            f"{name}_Cep", (0.13, 0.03, 0.14), (0.15, -torso_d * 0.5 - 0.008, torso_h * 0.64), mat_cuff,
            bevel_width=0.008, segments=2, parent=torso, collection=col,
        )
        add_beveled_box(
            f"{name}_CepSerit", (0.135, 0.034, 0.024), (0.15, -torso_d * 0.5 - 0.010, torso_h * 0.72), mat_collar,
            bevel_width=0.005, segments=1, parent=torso, collection=col,
        )
        for bi, bz in enumerate((0.52, 0.39, 0.26)):
            add_beveled_box(
                f"{name}_Dugme_{bi}", (0.036, 0.024, 0.036), (0.0, -torso_d * 0.5 - 0.008, bz), mat_collar,
                bevel_width=0.007, segments=2, parent=torso, collection=col,
            )
        if tie_hex:
            add_beveled_box(
                f"{name}_KravatDugum", (0.075, 0.04, 0.075), (0.0, -torso_d * 0.5 - 0.014, torso_h - 0.07), mat_tie,
                bevel_width=0.01, segments=2, parent=torso, collection=col,
            )
            add_beveled_box(
                f"{name}_KravatGovde", (0.068, 0.032, 0.36), (0.0, -torso_d * 0.5 - 0.012, torso_h - 0.28), mat_tie,
                bevel_width=0.008, segments=2, parent=torso, collection=col,
            )
        add_beveled_box(
            f"{name}_Kemer", (torso_w + 0.028, torso_d + 0.028, 0.082), (0.0, 0.0, 0.05), mat_belt,
            bevel_width=0.01, segments=2, parent=torso, collection=col,
        )
        add_beveled_box(
            f"{name}_KemerToka", (0.11, 0.036, 0.095), (0.0, -torso_d * 0.5 - 0.014, 0.05), mat_buckle,
            bevel_width=0.01, segments=2, parent=torso, collection=col,
        )

    # Legs pivoted at hip top (z = leg_h) + two-tone sneakers
    for side_tag, sx in (("Sol", -0.165), ("Sag", 0.165)):
        leg_obj = add_beveled_box(
            f"{name}_Bacak{side_tag}", (leg_w, leg_d, leg_h - 0.09), (sx, 0.0, leg_h), mat_pants,
            bevel_width=0.026, segments=3, parent=root, collection=col,
            pivot_offset=(0.0, 0.0, -(leg_h - 0.09) * 0.5),
        )
        add_beveled_box(
            f"{name}_AyakkabiUst{side_tag}", (leg_w + 0.028, leg_d + 0.10, 0.095), (0.0, -0.035, -(leg_h - 0.09)), mat_shoe,
            bevel_width=0.022, segments=2, parent=leg_obj, collection=col,
        )
        add_beveled_box(
            f"{name}_AyakkabiTaban{side_tag}", (leg_w + 0.038, leg_d + 0.12, 0.048), (0.0, -0.035, -(leg_h - 0.025)), mat_sole,
            bevel_width=0.012, segments=2, parent=leg_obj, collection=col,
        )
        add_beveled_box(
            f"{name}_AyakkabiBurun{side_tag}", (leg_w + 0.015, 0.09, 0.058), (0.0, -leg_d * 0.5 - 0.065, -(leg_h - 0.058)), mat_sole,
            bevel_width=0.014, segments=2, parent=leg_obj, collection=col,
        )
        if side_tag == "Sol":
            leg_l = leg_obj
        else:
            leg_r = leg_obj

    # Arms pivoted at shoulder joint with rolled sleeve cuff + skin hand + thumb
    sh_z = torso_h - 0.09
    sh_x = torso_w * 0.5 + arm_w * 0.5 + 0.02
    for side_tag, s_sign in (("Sol", -1.0), ("Sag", 1.0)):
        arm_obj = add_beveled_box(
            f"{name}_Kol{side_tag}", (arm_w, arm_d, arm_h * 0.64), (s_sign * sh_x, 0.0, sh_z), mat_shirt,
            bevel_width=0.025, segments=3, parent=torso, collection=col,
            pivot_offset=(0.0, 0.0, -arm_h * 0.32),
        )
        add_beveled_box(
            f"{name}_Kolluk{side_tag}", (arm_w + 0.024, arm_d + 0.024, 0.06), (0.0, 0.0, -arm_h * 0.63), mat_cuff,
            bevel_width=0.012, segments=2, parent=arm_obj, collection=col,
        )
        add_beveled_box(
            f"{name}_El{side_tag}", (arm_w * 0.90, arm_d * 0.90, arm_h * 0.28), (0.0, 0.0, -arm_h * 0.78), mat_skin,
            bevel_width=0.022, segments=3, parent=arm_obj, collection=col,
        )
        add_beveled_box(
            f"{name}_Basparmak{side_tag}", (0.052, 0.065, 0.088), (-s_sign * (arm_w * 0.42), -arm_d * 0.24, -arm_h * 0.76), mat_skin,
            bevel_width=0.012, segments=2, rotation=(0.15, 0.0, 0.0), parent=arm_obj, collection=col,
        )
        if side_tag == "Sol":
            arm_l = arm_obj
        else:
            arm_r = arm_obj

    # Smooth skin neck connecting collar to head base (no floating-head gap)
    add_beveled_cylinder(
        f"{name}_Boyun", radius1=0.112, radius2=0.102, depth=0.16, segments=18,
        location=(0.0, 0.0, torso_h + 0.03), mat=mat_skin, parent=torso, collection=col, bevel_width=0.01,
    )

    # Head pivoted at neck base
    head = add_beveled_box(
        f"{name}_Kafa", (head_w, head_d, head_h), (0.0, 0.0, torso_h + 0.055), mat_skin,
        bevel_width=0.042, segments=3, parent=torso, collection=col,
        pivot_offset=(0.0, 0.0, head_h * 0.5),
    )

    # Visible ears flanking head side cheeks
    add_beveled_box(
        f"{name}_KulakSol", (0.065, 0.105, 0.135), (-head_w * 0.5 - 0.012, 0.01, head_h * 0.45), mat_skin,
        bevel_width=0.018, segments=2, parent=head, collection=col,
    )
    add_beveled_box(
        f"{name}_KulakSag", (0.065, 0.105, 0.135), (head_w * 0.5 + 0.012, 0.01, head_h * 0.45), mat_skin,
        bevel_width=0.018, segments=2, parent=head, collection=col,
    )

    # Sculpted hair styles strictly outside head bevel (0 Z-fighting)
    h_kind = (hair_style or "short_bangs").strip().lower()
    if h_kind == "bald":
        pass
    elif h_kind == "cap":
        mat_visor = make_textured_material(f"{name}_Visor", hair_hex, roughness=0.44, bump_strength=0.05)
        add_beveled_box(
            f"{name}_SapkaTac", (head_w + 0.055, head_d + 0.055, 0.16), (0.0, 0.01, head_h + 0.048), mat_hair,
            bevel_width=0.036, segments=3, parent=head, collection=col,
        )
        add_beveled_box(
            f"{name}_SapkaSiperlik", (head_w + 0.04, 0.24, 0.042), (0.0, -head_d * 0.5 - 0.10, head_h - 0.01), mat_visor,
            bevel_width=0.012, segments=2, rotation=(0.12, 0.0, 0.0), parent=head, collection=col,
        )
        add_beveled_cylinder(
            f"{name}_SapkaDugme", radius1=0.035, radius2=0.035, depth=0.03, segments=12,
            location=(0.0, 0.01, head_h + 0.13), mat=mat_collar, parent=head, collection=col, bevel_width=0.005,
        )
    elif h_kind == "long":
        add_beveled_box(
            f"{name}_SacUst", (head_w + 0.08, head_d + 0.08, 0.14), (0.0, 0.02, head_h + 0.045), mat_hair,
            bevel_width=0.030, segments=3, parent=head, collection=col,
        )
        add_beveled_box(
            f"{name}_SacArkaUzun", (head_w + 0.10, 0.16, head_h * 1.35), (0.0, head_d * 0.5 + 0.03, head_h * 0.30), mat_hair,
            bevel_width=0.028, segments=3, parent=head, collection=col,
        )
        for side_h, sx_h in (("Sol", -head_w * 0.5 - 0.03), ("Sag", head_w * 0.5 + 0.03)):
            add_beveled_box(
                f"{name}_SacPerde{side_h}", (0.10, head_d * 0.62, head_h * 1.15), (sx_h, 0.06, head_h * 0.38), mat_hair,
                bevel_width=0.022, segments=2, parent=head, collection=col,
            )
        for bi, (bx, bw, bh, brot) in enumerate(((-0.14, 0.20, 0.10, -0.18), (0.14, 0.20, 0.10, 0.18))):
            add_beveled_box(
                f"{name}_Kakul_{bi}", (bw, 0.068, bh), (bx, -head_d * 0.5 - 0.018, head_h - 0.01), mat_hair,
                bevel_width=0.016, segments=2, rotation=(0.14, brot, 0.0), parent=head, collection=col,
            )
    elif h_kind == "bob":
        add_beveled_box(
            f"{name}_SacUst", (head_w + 0.075, head_d + 0.075, 0.14), (0.0, 0.018, head_h + 0.042), mat_hair,
            bevel_width=0.028, segments=3, parent=head, collection=col,
        )
        add_beveled_box(
            f"{name}_SacArkaKut", (head_w + 0.09, 0.14, head_h * 0.96), (0.0, head_d * 0.5 + 0.02, head_h * 0.48), mat_hair,
            bevel_width=0.025, segments=3, parent=head, collection=col,
        )
        for side_h, sx_h in (("Sol", -head_w * 0.5 - 0.025), ("Sag", head_w * 0.5 + 0.025)):
            add_beveled_box(
                f"{name}_SacYanKut{side_h}", (0.09, head_d * 0.60, head_h * 0.85), (sx_h, 0.05, head_h * 0.52), mat_hair,
                bevel_width=0.020, segments=2, parent=head, collection=col,
            )
        add_beveled_box(
            f"{name}_KakulDuz", (head_w + 0.02, 0.07, 0.095), (0.0, -head_d * 0.5 - 0.018, head_h - 0.012), mat_hair,
            bevel_width=0.016, segments=2, rotation=(0.10, 0.0, 0.0), parent=head, collection=col,
        )
    elif h_kind == "ponytail":
        add_beveled_box(
            f"{name}_SacUst", (head_w + 0.06, head_d + 0.065, 0.13), (0.0, 0.015, head_h + 0.042), mat_hair,
            bevel_width=0.028, segments=3, parent=head, collection=col,
        )
        add_beveled_box(
            f"{name}_SacArka", (head_w + 0.06, 0.12, head_h * 0.72), (0.0, head_d * 0.5 + 0.012, head_h * 0.62), mat_hair,
            bevel_width=0.024, segments=3, parent=head, collection=col,
        )
        add_beveled_cylinder(
            f"{name}_AtKuyruguToka", radius1=0.075, radius2=0.075, depth=0.06, segments=14,
            location=(0.0, head_d * 0.5 + 0.095, head_h * 0.78), mat=mat_tie,
            rotation=(math.radians(72.0), 0.0, 0.0), parent=head, collection=col, bevel_width=0.008,
        )
        add_beveled_box(
            f"{name}_AtKuyrugu", (0.16, 0.14, 0.36), (0.0, head_d * 0.5 + 0.15, head_h * 0.44), mat_hair,
            bevel_width=0.032, segments=3, rotation=(0.24, 0.0, 0.0), parent=head, collection=col,
        )
    else:  # "short_bangs"
        add_beveled_box(
            f"{name}_SacUst", (head_w + 0.06, head_d + 0.07, 0.135), (0.0, 0.015, head_h + 0.042), mat_hair,
            bevel_width=0.028, segments=3, parent=head, collection=col,
        )
        add_beveled_box(
            f"{name}_SacArka", (head_w + 0.06, 0.13, head_h * 0.74), (0.0, head_d * 0.5 + 0.012, head_h * 0.62), mat_hair,
            bevel_width=0.024, segments=3, parent=head, collection=col,
        )
        add_beveled_box(
            f"{name}_SacYanSol", (0.065, head_d * 0.54, head_h * 0.48), (-head_w * 0.5 - 0.002, 0.11, head_h * 0.77), mat_hair,
            bevel_width=0.018, segments=2, parent=head, collection=col,
        )
        add_beveled_box(
            f"{name}_SacYanSag", (0.065, head_d * 0.54, head_h * 0.48), (head_w * 0.5 + 0.002, 0.11, head_h * 0.77), mat_hair,
            bevel_width=0.018, segments=2, parent=head, collection=col,
        )
        for bi, (bx, bw, bh, brot) in enumerate(((-0.15, 0.18, 0.09, -0.14), (0.02, 0.21, 0.105, 0.08), (0.17, 0.16, 0.085, 0.16))):
            add_beveled_box(
                f"{name}_Kakul_{bi}", (bw, 0.065, bh), (bx, -head_d * 0.5 - 0.016, head_h - 0.015), mat_hair,
                bevel_width=0.016, segments=2, rotation=(0.12, brot, 0.0), parent=head, collection=col,
            )

    # Real 3D beveled glasses frame below brows when enabled
    if glasses:
        eye_z = head_h * 0.44 + (268.0 / 512.0 - 0.5) * 0.45 * 0.90
        gy = -head_d * 0.5 - 0.022
        dx_eye = (94.0 / 512.0) * 0.45 * 1.02
        lens_w, lens_h, rim_t = 0.135, 0.105, 0.014
        for side_tag, gx in (("Sol", -dx_eye), ("Sag", dx_eye)):
            add_beveled_box(f"{name}_GozlukUst{side_tag}", (lens_w, 0.022, rim_t), (gx, gy, eye_z + lens_h * 0.46), mat_glasses, bevel_width=0.003, segments=1, parent=head, collection=col)
            add_beveled_box(f"{name}_GozlukAlt{side_tag}", (lens_w, 0.022, rim_t), (gx, gy, eye_z - lens_h * 0.46), mat_glasses, bevel_width=0.003, segments=1, parent=head, collection=col)
            add_beveled_box(f"{name}_GozlukDis{side_tag}", (rim_t, 0.022, lens_h), (gx + (-lens_w * 0.46 if gx < 0 else lens_w * 0.46), gy, eye_z), mat_glasses, bevel_width=0.003, segments=1, parent=head, collection=col)
            add_beveled_box(f"{name}_GozlukIc{side_tag}", (rim_t, 0.022, lens_h), (gx + (lens_w * 0.46 if gx < 0 else -lens_w * 0.46), gy, eye_z), mat_glasses, bevel_width=0.003, segments=1, parent=head, collection=col)
            temple_x = (-head_w * 0.505 if gx < 0 else head_w * 0.505)
            bar_x = gx + (-lens_w * 0.46 if gx < 0 else lens_w * 0.46)
            add_beveled_box(f"{name}_GozlukMentes{side_tag}", (abs(temple_x - bar_x) + 0.012, 0.016, 0.014), ((temple_x + bar_x) * 0.5, gy + 0.008, eye_z), mat_glasses, bevel_width=0.002, segments=1, parent=head, collection=col)
            add_beveled_box(f"{name}_GozlukSap{side_tag}", (0.012, 0.25, 0.014), (temple_x, gy + 0.13, eye_z), mat_glasses, bevel_width=0.002, segments=1, parent=head, collection=col)
        add_beveled_box(f"{name}_GozlukKopru", (0.048, 0.022, rim_t), (0.0, gy, eye_z + 0.01), mat_glasses, bevel_width=0.003, segments=1, parent=head, collection=col)

    # 13 Anti-Aliased Face Expression Planes (facing -Y toward default camera, incl. Capybluh expressions)
    face_exprs = (
        "normal", "blink", "happy", "surprised", "panic", "angry",
        "sleepy", "sneaky", "sad", "excited", "deadpan", "sus_squint", "smug",
    )
    if expr not in face_exprs:
        expr = "normal"
    face_planes: Dict[str, Any] = {}
    for expr_key in face_exprs:
        bpy.ops.mesh.primitive_plane_add(
            size=0.45,
            location=(0.0, -head_d * 0.5 - 0.007, head_h * 0.44),
            rotation=(math.pi * 0.5, 0.0, 0.0),
        )
        fp = bpy.context.active_object
        fp.name = f"{name}_Yuz_{expr_key}"
        fp.scale = Vector((1.02, 0.90, 1.0))
        _link_to_collection(fp, col)
        fp.data.materials.append(create_blocky_face_texture(f"{name}_FT_{expr_key}", expr=expr_key, has_glasses=glasses))
        bpy.context.view_layer.update()
        fp.parent = head
        is_def = (expr_key == expr)
        fp.hide_render = not is_def
        fp.hide_viewport = not is_def
        fp.keyframe_insert(data_path="hide_render", frame=1)
        fp.keyframe_insert(data_path="hide_viewport", frame=1)
        face_planes[expr_key] = fp

    return {
        "name": name,
        "root": root,
        "torso": torso,
        "head": head,
        "arm_l": arm_l,
        "arm_r": arm_r,
        "leg_l": leg_l,
        "leg_r": leg_r,
        "face_planes": face_planes,
        "default_expr": expr,
        "height_scale": sc,
        "_expr_timeline": [(1, expr)],
    }


def _iter_action_fcurves(action: Any) -> List[Any]:
    if action is None:
        return []
    direct = getattr(action, "fcurves", None)
    if direct is not None:
        return list(direct)
    curves: List[Any] = []
    for layer in getattr(action, "layers", []) or []:
        for strip in getattr(layer, "strips", []) or []:
            for cbag in getattr(strip, "channelbags", []) or []:
                curves.extend(getattr(cbag, "fcurves", []) or [])
    return curves


def _set_constant_keyframes(obj: Any) -> None:
    if obj.animation_data and obj.animation_data.action:
        for fc in _iter_action_fcurves(obj.animation_data.action):
            for kp in fc.keyframe_points:
                kp.interpolation = "CONSTANT"


def _resolve_expr_at(char_dict: Dict[str, Any], frame: int) -> str:
    tl = sorted(char_dict.get("_expr_timeline") or [(1, char_dict.get("default_expr") or "normal")], key=lambda x: x[0])
    cur = tl[0][1]
    for f, ex in tl:
        if f <= frame:
            cur = ex
        else:
            break
    return cur


def set_character_expression(char_dict: Dict[str, Any], expr: str, frame: int) -> None:
    """Switches character face expression cleanly with CONSTANT interpolation at frame."""
    faces = char_dict.get("face_planes") or {}
    if expr not in faces:
        return
    tl = list(char_dict.get("_expr_timeline") or [])
    tl = [(f, ex) for f, ex in tl if f != int(frame)]
    tl.append((int(frame), str(expr)))
    tl.sort(key=lambda x: x[0])
    char_dict["_expr_timeline"] = tl

    for key, fp in faces.items():
        hidden = (key != expr)
        fp.hide_render = hidden
        fp.hide_viewport = hidden
        fp.keyframe_insert(data_path="hide_render", frame=int(frame))
        fp.keyframe_insert(data_path="hide_viewport", frame=int(frame))
        _set_constant_keyframes(fp)


def add_character_blink_and_breath(
    char_dict: Dict[str, Any],
    start_frame: int = 1,
    end_frame: int = 150,
    fps: int = 30,
) -> None:
    """Adds 3-frame curved-eyelid blinks every ~2.6s (preserving active expression) and subtle 2s chest breath."""
    torso = char_dict.get("torso")
    faces = char_dict.get("face_planes") or {}
    fp_blink = faces.get("blink")

    if torso is not None:
        step = max(12, int(round(fps * 0.5)))
        for f in range(start_frame, end_frame + 1, step):
            u = ((f - start_frame) / float(fps * 2.0)) * 2.0 * math.pi
            sc_z = 1.0 + 0.011 * math.sin(u)
            torso.scale = Vector((1.0, 1.0, sc_z))
            torso.keyframe_insert(data_path="scale", frame=f)

    if fp_blink is not None:
        blink_period = max(45, int(round(fps * 2.6)))
        b_start = start_frame + int(fps * 1.1)
        while b_start < end_frame - 6:
            active_expr = _resolve_expr_at(char_dict, b_start - 1)
            fp_active = faces.get(active_expr)
            if active_expr != "blink" and fp_active is not None:
                for f, closed in ((b_start - 1, False), (b_start, True), (b_start + 3, False)):
                    fp_active.hide_render = closed
                    fp_active.hide_viewport = closed
                    fp_blink.hide_render = not closed
                    fp_blink.hide_viewport = not closed
                    for obj in (fp_active, fp_blink):
                        obj.keyframe_insert(data_path="hide_render", frame=f)
                        obj.keyframe_insert(data_path="hide_viewport", frame=f)
                        _set_constant_keyframes(obj)
            b_start += blink_period


def _load_ardy_clip_frames(clip_name: str, ardy_cache_dir: Optional[str] = None) -> Tuple[Optional[List[Dict[str, Any]]], Dict[str, int]]:
    cache_root = ardy_cache_dir or os.environ.get("ARDY_CACHE_DIR", "")
    if not cache_root:
        cand_root = Path(__file__).resolve().parents[4] / "assets" / "ardy_motion_cache"
        if cand_root.exists():
            cache_root = str(cand_root)
    clip_path = Path(cache_root) / f"{clip_name}.json" if cache_root else None
    if not clip_path or not clip_path.exists():
        return None, {}
    try:
        payload = json.loads(clip_path.read_text(encoding="utf-8"))
        frames_data = payload.get("frames") or []
        joint_names = payload.get("joint_names") or []
        if frames_data and joint_names:
            return frames_data, {n: i for i, n in enumerate(joint_names)}
    except Exception:
        pass
    return None, {}


def walk_character_path(
    char_dict: Dict[str, Any],
    start_xy: Tuple[float, float] = (-0.75, 0.85),
    end_xy: Tuple[float, float] = (0.0, 0.0),
    start_frame: int = 1,
    end_frame: int = 75,
    fps: int = 30,
    turn_to_target: Optional[Tuple[float, float]] = (0.0, -3.5),
    sfx_events: Optional[List[Dict[str, Any]]] = None,
    use_ardy: bool = True,
    ardy_clip: Optional[str] = None,
) -> None:
    """
    Moves character from start_xy to end_xy while rotating root yaw to face travel heading
    (never crab-walks sideways!), then settles cleanly and turns toward turn_to_target.
    Uses local NVIDIA ARDY 27-joint cache (`walk_stop_turn` / `jog_park` / `walk_right`) when
    available for organic physics weight-shift, falling back cleanly to 20-frame walk cycle.
    """
    root = char_dict["root"]
    torso = char_dict["torso"]
    head = char_dict["head"]
    leg_l = char_dict["leg_l"]
    leg_r = char_dict["leg_r"]
    arm_l = char_dict["arm_l"]
    arm_r = char_dict["arm_r"]

    sx, sy = float(start_xy[0]), float(start_xy[1])
    ex, ey = float(end_xy[0]), float(end_xy[1])
    base_z = float(char_dict.get("ground_z", root.location.z))
    dx, dy = ex - sx, ey - sy
    dist = math.hypot(dx, dy)
    # Note: character local front is -Y at rot_z = 0
    walk_yaw = (math.atan2(dy, dx) + math.pi * 0.5) if dist > 0.03 else float(root.rotation_euler.z)
    if turn_to_target is not None:
        tx, ty = float(turn_to_target[0]) - ex, float(turn_to_target[1]) - ey
        final_yaw = math.atan2(ty, tx) + math.pi * 0.5
    else:
        final_yaw = walk_yaw

    # Try loading local ARDY 27-joint trajectory for natural limb swing & hip bob
    chosen_clip = ardy_clip or ("jog_park" if dist > 2.2 and (end_frame - start_frame) / float(max(1, fps)) < 2.4 else "walk_stop_turn")
    ardy_frames, ardy_idx = _load_ardy_clip_frames(chosen_clip) if use_ardy else (None, {})
    has_ardy = bool(
        ardy_frames
        and all(k in ardy_idx for k in ("Hips", "LeftUpLeg", "LeftFoot", "RightUpLeg", "RightFoot", "LeftArm", "LeftHand", "RightArm", "RightHand"))
    )
    if has_ardy:
        used_list = char_dict.setdefault("_ardy_clips_used", [])
        if chosen_clip not in used_list:
            used_list.append(chosen_clip)
        base_hy = float(np.median([fr["joints"][ardy_idx["Hips"]][1] for fr in ardy_frames]))
    else:
        base_hy = 0.9

    # Wrap shortest angle delta
    diff_yaw = (final_yaw - walk_yaw + math.pi) % (2.0 * math.pi) - math.pi
    turn_frames = max(8, int(round(fps * 0.35)))
    walk_end_f = max(start_frame + 6, end_frame - turn_frames)
    cycle_frames = max(16.0, float(fps) * (20.0 / 30.0))

    last_step_half = -1
    step = 2
    for fr_num in range(start_frame, end_frame + 1, step):
        if fr_num <= walk_end_f:
            u = (fr_num - start_frame) / float(max(1, walk_end_f - start_frame))
            ease_u = u * u * (3.0 - 2.0 * u)
            cx = sx + dx * ease_u
            cy = sy + dy * ease_u
            stride_env = math.sin(min(1.0, u * 5.0) * math.pi * 0.5) * math.sin(min(1.0, (1.0 - u) * 5.0) * math.pi * 0.5)
            ph = ((fr_num - start_frame) / cycle_frames) * 2.0 * math.pi
            yaw = walk_yaw

            if has_ardy:
                tot_a = len(ardy_frames)
                ai = int(round((fr_num - start_frame) * (30.0 / float(max(1, fps))))) % max(1, tot_a)
                ai_next = (ai + 2) % max(1, tot_a)
                j = ardy_frames[ai]["joints"]
                hips = j[ardy_idx["Hips"]]
                hips_n = ardy_frames[ai_next]["joints"][ardy_idx["Hips"]]
                vx = hips_n[0] - hips[0]
                vz = hips_n[2] - hips[2]
                vspd = math.hypot(vx, vz)
                fx, fz = ((vx / vspd, vz / vspd) if vspd > 0.006 else (0.0, 1.0))

                def _ardy_sag(a_k: str, b_k: str, mult: float) -> float:
                    pa, pb = j[ardy_idx[a_k]], j[ardy_idx[b_k]]
                    fwd_p = (pb[0] - pa[0]) * fx + (pb[2] - pa[2]) * fz
                    dy_l = max(0.08, pa[1] - pb[1])
                    return max(-0.62, min(0.62, math.atan2(fwd_p, dy_l) * mult)) * stride_env

                ang_ll = _ardy_sag("LeftUpLeg", "LeftFoot", 1.05)
                ang_rl = _ardy_sag("RightUpLeg", "RightFoot", 1.05)
                ang_la = _ardy_sag("LeftArm", "LeftHand", 0.85)
                ang_ra = _ardy_sag("RightArm", "RightHand", 0.85)
                bob = max(0.0, (hips[1] - base_hy) * 0.65 + 0.025) * stride_env
                sw = max(-1.0, min(1.0, ang_ll * 1.8))
            else:
                sw = math.sin(ph) * stride_env
                ang_ll = math.radians(28.0) * sw
                ang_rl = -math.radians(28.0) * sw
                ang_la = -math.radians(21.0) * sw
                ang_ra = math.radians(21.0) * sw
                bob = abs(math.sin(ph)) * 0.035 * stride_env

            if sfx_events is not None and stride_env > 0.45:
                half_idx = int(ph / math.pi)
                if half_idx != last_step_half:
                    last_step_half = half_idx
                    sfx_events.append({"t": round(fr_num / float(fps), 3), "type": "footstep_wood"})
        else:
            tu = (fr_num - walk_end_f) / float(max(1, end_frame - walk_end_f))
            ease_t = tu * tu * (3.0 - 2.0 * tu)
            cx, cy = ex, ey
            sw = 0.0
            ang_ll = ang_rl = ang_la = ang_ra = 0.0
            bob = 0.0
            yaw = walk_yaw + diff_yaw * ease_t

        root.location = Vector((cx, cy, base_z + bob))
        root.rotation_euler = Euler((0.0, 0.0, yaw), "XYZ")
        root.keyframe_insert(data_path="location", frame=fr_num)
        root.keyframe_insert(data_path="rotation_euler", frame=fr_num)

        leg_l.rotation_euler = Euler((ang_ll, 0.0, 0.0), "XYZ")
        leg_r.rotation_euler = Euler((ang_rl, 0.0, 0.0), "XYZ")
        arm_l.rotation_euler = Euler((ang_la, 0.05, 0.0), "XYZ")
        arm_r.rotation_euler = Euler((ang_ra, -0.05, 0.0), "XYZ")
        torso.rotation_euler = Euler((0.055 * abs(sw), 0.0, 0.04 * sw), "XYZ")
        head.rotation_euler = Euler((-0.03 * abs(sw), 0.0, -0.04 * sw), "XYZ")
        for obj in (leg_l, leg_r, arm_l, arm_r, torso, head):
            obj.keyframe_insert(data_path="rotation_euler", frame=fr_num)

    # Exact final settle keyframe
    root.location = Vector((ex, ey, base_z))
    root.rotation_euler = Euler((0.0, 0.0, walk_yaw + diff_yaw), "XYZ")
    root.keyframe_insert(data_path="location", frame=end_frame)
    root.keyframe_insert(data_path="rotation_euler", frame=end_frame)
    for obj in (leg_l, leg_r, arm_l, arm_r, torso, head):
        obj.rotation_euler = Euler((0.0, 0.0, 0.0), "XYZ")
        obj.keyframe_insert(data_path="rotation_euler", frame=end_frame)


def idle_character_ardy(
    char_dict: Dict[str, Any],
    start_frame: int = 1,
    end_frame: int = 75,
    fps: int = 24,
    clip_name: str = "idle_talk",
) -> bool:
    """Drives subtle weight-shift & conversational torso/arm gestures from local NVIDIA ARDY `idle_talk.json`."""
    torso = char_dict["torso"]
    head = char_dict["head"]
    arm_l = char_dict["arm_l"]
    arm_r = char_dict["arm_r"]

    frames_data, idx = _load_ardy_clip_frames(clip_name)
    has_ardy = bool(frames_data and "Spine1" in idx and "Head" in idx and "LeftHand" in idx and "RightHand" in idx)
    if has_ardy:
        used_list = char_dict.setdefault("_ardy_clips_used", [])
        if clip_name not in used_list:
            used_list.append(clip_name)

    step = 4
    for fr in range(int(start_frame), int(end_frame) + 1, step):
        u = (fr - start_frame) / float(max(1, end_frame - start_frame))
        env = math.sin(min(1.0, u * 4.0) * math.pi * 0.5) * math.sin(min(1.0, (1.0 - u) * 4.0) * math.pi * 0.5)
        if has_ardy:
            ai = int(round((fr - start_frame) * (30.0 / float(max(1, fps))))) % len(frames_data)
            j = frames_data[ai]["joints"]
            sp, hips = j[idx["Spine1"]], j[idx["Hips"]]
            hd = j[idx["Head"]]
            lh, ls = j[idx["LeftHand"]], j[idx["LeftArm"]]
            rh, rs = j[idx["RightHand"]], j[idx["RightArm"]]
            torso.rotation_euler = Euler((max(-0.12, min(0.12, (sp[2] - hips[2]) * 0.65)) * env, max(-0.08, min(0.08, (sp[0] - hips[0]) * 0.55)) * env, 0.0), "XYZ")
            head.rotation_euler = Euler((max(-0.10, min(0.10, (hd[2] - sp[2]) * 0.45)) * env, 0.0, max(-0.18, min(0.18, (hd[0] - sp[0]) * 0.8)) * env), "XYZ")
            arm_l.rotation_euler = Euler((-max(0.0, min(0.45, (lh[1] - ls[1] + 0.35) * 0.6)) * env, 0.08, 0.0), "XYZ")
            arm_r.rotation_euler = Euler((-max(0.0, min(0.48, (rh[1] - rs[1] + 0.35) * 0.65)) * env, -0.08, 0.0), "XYZ")
        else:
            ph = (fr - start_frame) / float(max(1, fps)) * 2.2
            torso.rotation_euler = Euler((0.03 * math.sin(ph) * env, 0.0, 0.03 * math.cos(ph * 0.7) * env), "XYZ")
            head.rotation_euler = Euler((0.04 * math.sin(ph * 1.1) * env, 0.0, 0.06 * math.sin(ph * 0.6) * env), "XYZ")
            arm_l.rotation_euler = Euler((-0.22 * (0.5 + 0.5 * math.sin(ph)) * env, 0.08, 0.0), "XYZ")
            arm_r.rotation_euler = Euler((-0.26 * (0.5 + 0.5 * math.cos(ph)) * env, -0.08, 0.0), "XYZ")
        for o in (torso, head, arm_l, arm_r):
            o.keyframe_insert(data_path="rotation_euler", frame=fr)
    return has_ardy


def animate_character_reaction(
    char_dict: Dict[str, Any],
    kind: str = "surprise_jump",
    start_frame: int = 90,
    fps: int = 30,
    look_yaw: Optional[float] = None,
    sfx_events: Optional[List[Dict[str, Any]]] = None,
) -> None:
    """
    Pose-to-pose cartoon reaction with anticipation crouch, 3-frame squash on land, and follow-through:
    kind: 'surprise_jump' | 'wave_happy' | 'look_desk_shock' | 'facepalm'
    """
    root = char_dict["root"]
    torso = char_dict["torso"]
    head = char_dict["head"]
    arm_l = char_dict["arm_l"]
    arm_r = char_dict["arm_r"]
    leg_l = char_dict["leg_l"]
    leg_r = char_dict["leg_r"]

    f0 = int(start_frame)
    base_loc = Vector((root.location.x, root.location.y, float(root.location.z)))
    base_yaw = float(look_yaw) if look_yaw is not None else float(root.rotation_euler.z)
    base_sc = float(char_dict.get("height_scale", 1.0))

    def _kf(fr: int) -> None:
        root.keyframe_insert(data_path="location", frame=fr)
        root.keyframe_insert(data_path="scale", frame=fr)
        root.keyframe_insert(data_path="rotation_euler", frame=fr)
        for o in (torso, head, arm_l, arm_r, leg_l, leg_r):
            o.keyframe_insert(data_path="rotation_euler", frame=fr)

    # Neutral hold before beat
    root.location = base_loc
    root.scale = Vector((base_sc, base_sc, base_sc))
    root.rotation_euler = Euler((0.0, 0.0, base_yaw), "XYZ")
    _kf(f0)

    if kind == "wave_happy":
        set_character_expression(char_dict, "happy", f0 + 2)
        if sfx_events is not None:
            sfx_events.append({"t": round((f0 + 4) / float(fps), 3), "type": "sparkle"})
        # Slight crouch anticipation then exuberant raised waving arm + head tilt
        root.scale = Vector((1.03 * base_sc, 1.03 * base_sc, 0.94 * base_sc))
        _kf(f0 + 4)
        root.scale = Vector((base_sc, base_sc, base_sc))
        torso.rotation_euler = Euler((-0.05, 0.0, -0.06), "XYZ")
        head.rotation_euler = Euler((0.06, -0.10, 0.05), "XYZ")
        arm_l.rotation_euler = Euler((0.18, 0.14, 0.0), "XYZ")
        for wi in range(4):
            wf = f0 + 10 + wi * 9
            z_sw = 0.22 if wi % 2 == 0 else -0.16
            arm_r.rotation_euler = Euler((math.radians(142.0), 0.28, -0.18 + z_sw), "XYZ")
            _kf(wf)
        arm_r.rotation_euler = Euler((0.10, -0.06, 0.0), "XYZ")
        arm_l.rotation_euler = Euler((0.08, 0.06, 0.0), "XYZ")
        torso.rotation_euler = Euler((0.0, 0.0, 0.0), "XYZ")
        head.rotation_euler = Euler((0.0, 0.0, 0.0), "XYZ")
        _kf(f0 + 50)
    elif kind == "facepalm":
        set_character_expression(char_dict, "sleepy", f0 + 3)
        if sfx_events is not None:
            sfx_events.append({"t": round((f0 + 5) / float(fps), 3), "type": "pop"})
        head.rotation_euler = Euler((-0.26, 0.0, 0.0), "XYZ")
        torso.rotation_euler = Euler((0.10, 0.0, 0.0), "XYZ")
        arm_r.rotation_euler = Euler((math.radians(125.0), -0.32, 0.22), "XYZ")
        _kf(f0 + 10)
        _kf(f0 + 36)
        head.rotation_euler = Euler((0.0, 0.0, 0.0), "XYZ")
        torso.rotation_euler = Euler((0.0, 0.0, 0.0), "XYZ")
        arm_r.rotation_euler = Euler((0.0, 0.0, 0.0), "XYZ")
        _kf(f0 + 48)
    else:  # surprise_jump / look_desk_shock
        if sfx_events is not None:
            sfx_events.append({"t": round(f0 / float(fps), 3), "type": "ding"})
            sfx_events.append({"t": round((f0 + 8) / float(fps), 3), "type": "boing"})
        set_character_expression(char_dict, "surprised", f0 + 4)
        # Head snap toward desk/action, anticipation crouch (5f)
        root.scale = Vector((1.06 * base_sc, 1.06 * base_sc, 0.88 * base_sc))
        torso.rotation_euler = Euler((0.12, 0.0, 0.0), "XYZ")
        arm_l.rotation_euler = Euler((-0.38, -0.18, 0.0), "XYZ")
        arm_r.rotation_euler = Euler((-0.38, 0.18, 0.0), "XYZ")
        _kf(f0 + 5)
        # Peak jump + wide arms flared outward visibly toward camera
        root.location = Vector((base_loc.x, base_loc.y, base_loc.z + 0.28 * base_sc))
        root.scale = Vector((0.95 * base_sc, 0.95 * base_sc, 1.07 * base_sc))
        torso.rotation_euler = Euler((-0.10, 0.0, 0.0), "XYZ")
        arm_l.rotation_euler = Euler((math.radians(92.0), -0.45, 0.0), "XYZ")
        arm_r.rotation_euler = Euler((math.radians(92.0), 0.45, 0.0), "XYZ")
        leg_l.rotation_euler = Euler((0.28, 0.0, 0.0), "XYZ")
        leg_r.rotation_euler = Euler((0.22, 0.0, 0.0), "XYZ")
        _kf(f0 + 12)
        # Landing squash (3 frames)
        root.location = base_loc
        root.scale = Vector((1.07 * base_sc, 1.07 * base_sc, 0.89 * base_sc))
        torso.rotation_euler = Euler((0.08, 0.0, 0.0), "XYZ")
        leg_l.rotation_euler = Euler((0.0, 0.0, 0.0), "XYZ")
        leg_r.rotation_euler = Euler((0.0, 0.0, 0.0), "XYZ")
        _kf(f0 + 18)
        # Settle upright looking intently
        root.scale = Vector((base_sc, base_sc, base_sc))
        torso.rotation_euler = Euler((0.0, 0.0, 0.0), "XYZ")
        arm_l.rotation_euler = Euler((0.18, 0.12, 0.0), "XYZ")
        arm_r.rotation_euler = Euler((0.18, -0.12, 0.0), "XYZ")
        _kf(f0 + 28)


def pose_character(
    char_dict: Dict[str, Any],
    frame: int,
    root_pos: Optional[Tuple[float, float, float]] = None,
    root_yaw: Optional[float] = None,
    root_scale: Optional[Tuple[float, float, float]] = None,
    torso_rot: Optional[Tuple[float, float, float]] = None,
    head_rot: Optional[Tuple[float, float, float]] = None,
    arm_l_rot: Optional[Tuple[float, float, float]] = None,
    arm_r_rot: Optional[Tuple[float, float, float]] = None,
    leg_l_rot: Optional[Tuple[float, float, float]] = None,
    leg_r_rot: Optional[Tuple[float, float, float]] = None,
    expr: Optional[str] = None,
) -> None:
    """
    Sets and keyframes an arbitrary custom body pose at `frame`.
    All rotation parameters (`root_yaw`, `torso_rot`, `head_rot`, `arm_l_rot`, `arm_r_rot`,
    `leg_l_rot`, `leg_r_rot`) are specified in DEGREES `(rx, ry, rz)` for intuitive authoring.
    """
    fr = int(frame)
    root = char_dict["root"]
    if root_pos is not None:
        root.location = Vector((float(root_pos[0]), float(root_pos[1]), float(root_pos[2])))
        root.keyframe_insert(data_path="location", frame=fr)
    if root_yaw is not None:
        root.rotation_euler = Euler((0.0, 0.0, math.radians(float(root_yaw))), "XYZ")
        root.keyframe_insert(data_path="rotation_euler", frame=fr)
    if root_scale is not None:
        base_sc = float(char_dict.get("height_scale", 1.0))
        root.scale = Vector((float(root_scale[0]) * base_sc, float(root_scale[1]) * base_sc, float(root_scale[2]) * base_sc))
        root.keyframe_insert(data_path="scale", frame=fr)

    joint_map = (
        ("torso", torso_rot),
        ("head", head_rot),
        ("arm_l", arm_l_rot),
        ("arm_r", arm_r_rot),
        ("leg_l", leg_l_rot),
        ("leg_r", leg_r_rot),
    )
    for jkey, rot_deg in joint_map:
        obj = char_dict.get(jkey)
        if obj is not None and rot_deg is not None:
            obj.rotation_euler = Euler((math.radians(float(rot_deg[0])), math.radians(float(rot_deg[1])), math.radians(float(rot_deg[2]))), "XYZ")
            obj.keyframe_insert(data_path="rotation_euler", frame=fr)

    if expr is not None:
        set_character_expression(char_dict, expr, fr)


_PIXEL_FONT_5X7: Dict[str, Tuple[str, ...]] = {
    "A": ("01110", "10001", "10001", "11111", "10001", "10001", "10001"),
    "B": ("11110", "10001", "10001", "11110", "10001", "10001", "11110"),
    "C": ("01111", "10000", "10000", "10000", "10000", "10000", "01111"),
    "D": ("11110", "10001", "10001", "10001", "10001", "10001", "11110"),
    "E": ("11111", "10000", "10000", "11110", "10000", "10000", "11111"),
    "F": ("11111", "10000", "10000", "11110", "10000", "10000", "10000"),
    "G": ("01111", "10000", "10000", "10111", "10001", "10001", "01110"),
    "H": ("10001", "10001", "10001", "11111", "10001", "10001", "10001"),
    "I": ("11111", "00100", "00100", "00100", "00100", "00100", "11111"),
    "J": ("00111", "00010", "00010", "00010", "10010", "10010", "01100"),
    "K": ("10001", "10010", "10100", "11000", "10100", "10010", "10001"),
    "L": ("10000", "10000", "10000", "10000", "10000", "10000", "11111"),
    "M": ("10001", "11011", "10101", "10101", "10001", "10001", "10001"),
    "N": ("10001", "11001", "10101", "10011", "10001", "10001", "10001"),
    "O": ("01110", "10001", "10001", "10001", "10001", "10001", "01110"),
    "P": ("11110", "10001", "10001", "11110", "10000", "10000", "10000"),
    "Q": ("01110", "10001", "10001", "10001", "10101", "10010", "01101"),
    "R": ("11110", "10001", "10001", "11110", "10100", "10010", "10001"),
    "S": ("01111", "10000", "10000", "01110", "00001", "00001", "11110"),
    "T": ("11111", "00100", "00100", "00100", "00100", "00100", "00100"),
    "U": ("10001", "10001", "10001", "10001", "10001", "10001", "01110"),
    "V": ("10001", "10001", "10001", "10001", "10001", "01010", "00100"),
    "W": ("10001", "10001", "10001", "10101", "10101", "11011", "10001"),
    "X": ("10001", "10001", "01010", "00100", "01010", "10001", "10001"),
    "Y": ("10001", "10001", "01010", "00100", "00100", "00100", "00100"),
    "Z": ("11111", "00001", "00010", "00100", "01000", "10000", "11111"),
    "0": ("01110", "10001", "10011", "10101", "11001", "10001", "01110"),
    "1": ("00100", "01100", "00100", "00100", "00100", "00100", "01110"),
    "2": ("01110", "10001", "00001", "00110", "01000", "10000", "11111"),
    "3": ("11110", "00001", "00001", "01110", "00001", "00001", "11110"),
    "4": ("00010", "00110", "01010", "10010", "11111", "00010", "00010"),
    "5": ("11111", "10000", "11110", "00001", "00001", "10001", "01110"),
    "6": ("01110", "10000", "10000", "11110", "10001", "10001", "01110"),
    "7": ("11111", "00001", "00010", "00100", "01000", "01000", "01000"),
    "8": ("01110", "10001", "10001", "01110", "10001", "10001", "01110"),
    "9": ("01110", "10001", "10001", "01111", "00001", "00001", "01110"),
    "!": ("00100", "00100", "00100", "00100", "00100", "00000", "00100"),
    "?": ("01110", "10001", "00001", "00110", "00100", "00000", "00100"),
    ":": ("00000", "00100", "00100", "00000", "00100", "00100", "00000"),
    ".": ("00000", "00000", "00000", "00000", "00000", "00100", "00100"),
    "-": ("00000", "00000", "00000", "11111", "00000", "00000", "00000"),
    "+": ("00000", "00100", "00100", "11111", "00100", "00100", "00000"),
    "/": ("00001", "00010", "00100", "00100", "01000", "10000", "00000"),
    ",": ("00000", "00000", "00000", "00000", "00100", "00100", "01000"),
    "'": ("00100", "00100", "01000", "00000", "00000", "00000", "00000"),
    " ": ("00000", "00000", "00000", "00000", "00000", "00000", "00000"),
}


def make_emissive_text_panel(
    name: str,
    text: str,
    width: float = 0.8,
    height: float = 0.35,
    bg_hex: str = "#0f172a",
    fg_hex: str = "#f8fafc",
    accent_hex: str = "#38bdf8",
    location: Tuple[float, float, float] = (0.0, 0.0, 1.5),
    rotation: Tuple[float, float, float] = (math.pi * 0.5, 0.0, 0.0),
    parent: Any = None,
    collection: Any = None,
    emission: float = 2.2,
) -> Any:
    """
    Creates a readable glowing 3D text panel / shop sign / message screen using a pure-NumPy 5x7
    bitmap font (zero PIL dependency). Wraps text cleanly across up to 3 centered lines.
    """
    W, H = 512, 256
    buf = np.zeros((H, W, 4), dtype=np.float32)
    bg = (*hex_to_rgb(bg_hex, (0.06, 0.09, 0.16)), 1.0)
    fg = (*hex_to_rgb(fg_hex, (0.97, 0.98, 0.99)), 1.0)
    ac = (*hex_to_rgb(accent_hex, (0.22, 0.74, 0.97)), 1.0)
    buf[:, :, :] = bg
    buf[6:14, 16:-16, :] = ac
    buf[-14:-6, 16:-16, :] = ac
    buf[14:-14, 12:18, :] = ac
    buf[14:-14, -18:-12, :] = ac

    fold_map = str.maketrans("ÇĞİÖŞÜçğıöşü", "CGIOSUCGIOSU")
    clean_txt = str(text or "").translate(fold_map).upper().strip() or "BLENDER 3D"
    words = clean_txt.split()
    lines: List[str] = []
    cur = ""
    for w in words:
        cand = f"{cur} {w}".strip() if cur else w
        if len(cand) <= 13:
            cur = cand
        else:
            if cur:
                lines.append(cur)
            cur = w[:13]
        if len(lines) >= 3:
            break
    if cur and len(lines) < 3:
        lines.append(cur)
    if not lines:
        lines = [clean_txt[:13]]

    max_len = max(len(ln) for ln in lines)
    scale_x = max(3, min(7, int(430 / max(1, max_len * 6))))
    scale_y = max(3, min(8, int(170 / max(1, len(lines) * 9))))
    sc = min(scale_x, scale_y)
    char_w = 5 * sc
    step_x = 6 * sc
    line_h = 7 * sc
    step_y = 10 * sc

    tot_h = len(lines) * line_h + max(0, len(lines) - 1) * (step_y - line_h)
    top_y = int((H + tot_h) * 0.5) - 1
    for li, ln in enumerate(lines):
        row_w = len(ln) * char_w + max(0, len(ln) - 1) * sc
        x0 = max(24, int((W - row_w) * 0.5))
        y_top_ln = top_y - li * step_y
        for ci, ch in enumerate(ln):
            glyph = _PIXEL_FONT_5X7.get(ch, _PIXEL_FONT_5X7[" "])
            gx = x0 + ci * step_x
            for gr_idx, row_bits in enumerate(glyph):
                py0 = y_top_ln - (gr_idx + 1) * sc + 1
                py1 = y_top_ln - gr_idx * sc + 1
                if py1 <= 0 or py0 >= H:
                    continue
                for gc_idx, bit in enumerate(row_bits):
                    if bit != "1":
                        continue
                    px0 = gx + gc_idx * sc
                    px1 = px0 + sc
                    if px1 <= 0 or px0 >= W:
                        continue
                    buf[max(0, py0):min(H, py1), max(0, px0):min(W, px1), :] = fg

    col = collection or _ensure_collection("Mekan_Ozel")
    mat = _make_emissive_image_mat(f"{name}_PanelMat", buf, emission=float(emission), roughness=0.25)
    panel = _add_textured_panel(name, width=float(width), height=float(height), location=location, mat=mat, rotation=rotation, collection=col)
    if parent is not None:
        bpy.context.view_layer.update()
        panel.parent = parent
    return panel


def attach_hand_prop(
    char_dict: Dict[str, Any],
    kind: str = "phone",
    hand: str = "right",
    color_hex: str = "#1e293b",
    screen_text: Optional[str] = None,
    accent_hex: str = "#38bdf8",
) -> Any:
    """
    Attaches a beveled 3D prop ('phone' | 'coffee' | 'lantern' | 'book' | 'bag' | 'flower')
    directly to the character's hand so it moves seamlessly with every arm pose.
    """
    arm_key = "arm_l" if str(hand).lower().startswith("l") else "arm_r"
    arm_obj = char_dict.get(arm_key)
    if arm_obj is None:
        return None
    cname = char_dict.get("name") or "Karakter"
    col = _ensure_collection(f"Karakter_{cname}")
    p_kind = (kind or "phone").strip().lower()
    mat_body = make_textured_material(f"{cname}_{p_kind}_Body", color_hex, roughness=0.40, bump_strength=0.04, metallic=0.25 if p_kind == "phone" else 0.0)
    hx, hy, hz = 0.0, -0.055, -0.54

    if p_kind == "coffee":
        cup = add_beveled_cylinder(
            f"{cname}_KahveBardak", radius1=0.068, radius2=0.088, depth=0.21, segments=16,
            location=(hx, hy - 0.03, hz), mat=make_textured_material(f"{cname}_Cup", "#f8fafc", roughness=0.58),
            parent=arm_obj, collection=col, bevel_width=0.008,
        )
        add_beveled_cylinder(
            f"{cname}_KahveKilif", radius1=0.078, radius2=0.085, depth=0.09, segments=16,
            location=(0.0, 0.0, 0.0), mat=make_textured_material(f"{cname}_Sleeve", "#b45309", roughness=0.78),
            parent=cup, collection=col, bevel_width=0.004,
        )
        add_beveled_cylinder(
            f"{cname}_KahveKapak", radius1=0.094, radius2=0.084, depth=0.032, segments=16,
            location=(0.0, 0.0, 0.112), mat=mat_body, parent=cup, collection=col, bevel_width=0.006,
        )
        return cup

    if p_kind == "lantern":
        handle = add_beveled_box(
            f"{cname}_FenerKulp", (0.14, 0.025, 0.04), (hx, hy - 0.04, hz), mat_body,
            bevel_width=0.006, segments=2, parent=arm_obj, collection=col,
        )
        add_beveled_box(
            f"{cname}_FenerGovde", (0.16, 0.16, 0.22), (0.0, 0.0, -0.14), mat_body,
            bevel_width=0.012, segments=2, parent=handle, collection=col,
        )
        add_beveled_box(
            f"{cname}_FenerCam", (0.12, 0.12, 0.15), (0.0, 0.0, -0.14),
            make_textured_material(f"{cname}_FenerGlow", "#fbbf24", roughness=0.2, emission=4.5),
            bevel_width=0.008, segments=1, parent=handle, collection=col,
        )
        lt = bpy.data.lights.new(f"{cname}_FenerLight", type="POINT")
        lt.color = (1.0, 0.70, 0.30)
        lt.energy = 18.0
        lobj = bpy.data.objects.new(f"{cname}_FenerLightObj", lt)
        lobj.location = Vector((0.0, 0.0, -0.14))
        bpy.context.scene.collection.objects.link(lobj)
        _link_to_collection(lobj, col)
        bpy.context.view_layer.update()
        lobj.parent = handle
        return handle

    if p_kind == "book":
        bk = add_beveled_box(
            f"{cname}_Kitap", (0.24, 0.30, 0.055), (hx, hy - 0.10, hz - 0.02), mat_body,
            bevel_width=0.008, segments=2, parent=arm_obj, collection=col,
        )
        add_beveled_box(
            f"{cname}_KitapSayfa", (0.21, 0.27, 0.042), (0.01, 0.0, 0.0),
            make_textured_material(f"{cname}_Sayfa", "#fef3c7", roughness=0.75),
            bevel_width=0.004, segments=1, parent=bk, collection=col,
        )
        return bk

    if p_kind == "bag":
        bag = add_beveled_box(
            f"{cname}_Canta", (0.12, 0.30, 0.26), (hx + (0.04 if arm_key == "arm_r" else -0.04), 0.0, hz - 0.16), mat_body,
            bevel_width=0.022, segments=2, parent=arm_obj, collection=col,
        )
        add_beveled_box(
            f"{cname}_CantaSap", (0.03, 0.14, 0.10), (0.0, 0.0, 0.15), mat_body,
            bevel_width=0.008, segments=2, parent=bag, collection=col,
        )
        return bag

    if p_kind == "flower":
        stem = add_beveled_cylinder(
            f"{cname}_CicekSap", radius1=0.016, radius2=0.014, depth=0.34, segments=10,
            location=(hx, hy - 0.08, hz + 0.05), mat=make_textured_material(f"{cname}_Stem", "#15803d", roughness=0.65),
            rotation=(math.radians(55.0), 0.0, 0.0), parent=arm_obj, collection=col, bevel_width=0.003,
        )
        mat_pet = make_textured_material(f"{cname}_Petal", accent_hex or "#fb7185", roughness=0.52)
        for pi in range(5):
            ang = (2.0 * math.pi * pi) / 5.0
            add_beveled_box(
                f"{cname}_Yaprak_{pi}", (0.07, 0.07, 0.025), (0.055 * math.cos(ang), 0.055 * math.sin(ang), 0.18), mat_pet,
                bevel_width=0.008, segments=2, parent=stem, collection=col,
            )
        add_beveled_cylinder(
            f"{cname}_CicekOrta", radius1=0.04, radius2=0.035, depth=0.03, segments=12,
            location=(0.0, 0.0, 0.19), mat=make_textured_material(f"{cname}_Pollen", "#facc15", roughness=0.45),
            parent=stem, collection=col, bevel_width=0.006,
        )
        return stem

    # Default: beveled smartphone + glowing screen (+ soft cyan face-glow light)
    phone = add_beveled_box(
        f"{cname}_Telefon", (0.15, 0.25, 0.026), (hx, hy - 0.07, hz - 0.02), mat_body,
        bevel_width=0.006, segments=2, parent=arm_obj, collection=col,
    )
    if screen_text:
        make_emissive_text_panel(
            f"{cname}_TelEkran",
            text=screen_text,
            width=0.13,
            height=0.22,
            bg_hex="#09152b",
            fg_hex="#f8fafc",
            accent_hex=accent_hex,
            location=(0.0, 0.0, 0.0145),
            rotation=(0.0, 0.0, math.pi),
            parent=phone,
            collection=col,
            emission=2.4,
        )
    else:
        add_beveled_box(
            f"{cname}_TelEkran", (0.125, 0.215, 0.006), (0.0, 0.0, 0.013),
            make_textured_material(f"{cname}_TelGlow", accent_hex or "#38bdf8", roughness=0.20, emission=2.6),
            bevel_width=0.002, segments=1, parent=phone, collection=col,
        )
    lt = bpy.data.lights.new(f"{cname}_TelLight", type="POINT")
    lt.color = hex_to_rgb(accent_hex, (0.45, 0.80, 1.0))
    lt.energy = 2.4
    lobj = bpy.data.objects.new(f"{cname}_TelLightObj", lt)
    lobj.location = Vector((0.0, 0.0, 0.08))
    bpy.context.scene.collection.objects.link(lobj)
    _link_to_collection(lobj, col)
    bpy.context.view_layer.update()
    lobj.parent = phone
    return phone


def build_custom_room_shell(
    name: str = "Mekan_Ozel",
    width: float = 6.0,
    depth: float = 6.0,
    height: float = 4.0,
    floor_kind: str = "parquet",
    wall_hex: str = "#2f416d",
    floor_hex: str = "#7c4e2a",
    trim_hex: str = "#e2cfa9",
    ceiling: bool = False,
    collection: Any = None,
) -> Dict[str, Any]:
    """
    Creates a closed custom 3D room/street architectural shell (floor, 3 walls, baseboards,
    top cornices, optional ceiling) so scenes NEVER render in a gray empty void.
    `floor_kind`: 'parquet' | 'tile' | 'asphalt' | 'carpet' | 'grass' | 'wood'.
    """
    col = collection or _ensure_collection(name)
    fk = (floor_kind or "parquet").strip().lower()
    if fk in ("parquet", "wood"):
        m_floor = make_parquet_material(f"{name}_Floor", color_a=floor_hex, color_b="#4a2c16")
    elif fk == "tile":
        m_floor = make_parquet_material(f"{name}_Tile", color_a=floor_hex, color_b=trim_hex)
    elif fk == "asphalt":
        m_floor = make_textured_material(f"{name}_Asphalt", floor_hex if floor_hex != "#7c4e2a" else "#1f2430", roughness=0.78, bump_strength=0.22)
    elif fk == "grass":
        m_floor = make_textured_material(f"{name}_Grass", floor_hex if floor_hex != "#7c4e2a" else "#2d5a36", roughness=0.88, bump_strength=0.24)
    else:  # carpet
        m_floor = make_textured_material(f"{name}_Carpet", floor_hex, roughness=0.92, bump_strength=0.16)

    m_wall = make_textured_material(f"{name}_Wall", wall_hex, roughness=0.76, bump_strength=0.06)
    m_trim = make_textured_material(f"{name}_Trim", trim_hex, roughness=0.48, bump_strength=0.04)

    w, d, h = float(width), float(depth), float(height)
    floor = add_beveled_box(f"{name}_Zemin", (w + 0.6, d + 0.6, 0.20), (0.0, 0.0, -0.10), m_floor, bevel_width=0.01, segments=1, collection=col)
    walls = [
        add_beveled_box(f"{name}_DuvarArka", (w + 0.4, 0.24, h), (0.0, d * 0.5, h * 0.5), m_wall, bevel_width=0.012, segments=1, collection=col),
        add_beveled_box(f"{name}_DuvarSol", (0.24, d + 0.6, h), (-w * 0.5, 0.0, h * 0.5), m_wall, bevel_width=0.012, segments=1, collection=col),
        add_beveled_box(f"{name}_DuvarSag", (0.24, d + 0.6, h), (w * 0.5, 0.0, h * 0.5), m_wall, bevel_width=0.012, segments=1, collection=col),
    ]
    # Baseboards & top cornice moldings
    add_beveled_box(f"{name}_SupArka", (w, 0.08, 0.15), (0.0, d * 0.5 - 0.13, 0.075), m_trim, bevel_width=0.012, segments=2, collection=col)
    add_beveled_box(f"{name}_SupSol", (0.08, d, 0.15), (-w * 0.5 + 0.13, 0.0, 0.075), m_trim, bevel_width=0.012, segments=2, collection=col)
    add_beveled_box(f"{name}_SupSag", (0.08, d, 0.15), (w * 0.5 - 0.13, 0.0, 0.075), m_trim, bevel_width=0.012, segments=2, collection=col)
    add_beveled_box(f"{name}_KornisArka", (w, 0.12, 0.12), (0.0, d * 0.5 - 0.14, h - 0.08), m_trim, bevel_width=0.015, segments=2, collection=col)
    add_beveled_box(f"{name}_KornisSol", (0.12, d, 0.12), (-w * 0.5 + 0.14, 0.0, h - 0.08), m_trim, bevel_width=0.015, segments=2, collection=col)
    add_beveled_box(f"{name}_KornisSag", (0.12, d, 0.12), (w * 0.5 - 0.14, 0.0, h - 0.08), m_trim, bevel_width=0.015, segments=2, collection=col)

    if ceiling:
        walls.append(add_beveled_box(f"{name}_Tavan", (w + 0.4, d + 0.4, 0.18), (0.0, 0.0, h + 0.09), m_trim, bevel_width=0.01, segments=1, collection=col))

    return {
        "collection": col,
        "floor": floor,
        "walls": walls,
        "width": w,
        "depth": d,
        "height": h,
    }


def apply_ardy_motion_to_blocky_character(
    char_dict: Dict[str, Any],
    clip_name: str = "walk_stop_turn",
    start_frame: int = 1,
    end_frame: int = 150,
    fps: int = 30,
    move_root: bool = True,
    ardy_cache_dir: Optional[str] = None,
    max_travel: float = 0.80,
) -> bool:
    """
    Applies real local 27-joint NVIDIA ARDY trajectories onto a Roblox/cartoon character with
    automatic heading-yaw alignment so the character ALWAYS walks forward in its facing direction
    (zero sideways crab-walk) and smoothly turns toward the camera at completion.
    """
    root = char_dict["root"]
    torso = char_dict["torso"]
    head = char_dict["head"]
    leg_l = char_dict["leg_l"]
    leg_r = char_dict["leg_r"]
    arm_l = char_dict["arm_l"]
    arm_r = char_dict["arm_r"]

    cache_root = ardy_cache_dir or os.environ.get("ARDY_CACHE_DIR", "")
    clip_path = Path(cache_root) / f"{clip_name}.json" if cache_root else None
    frames_data = None
    joint_names: List[str] = []
    if clip_path and clip_path.exists():
        try:
            payload = json.loads(clip_path.read_text(encoding="utf-8"))
            frames_data = payload.get("frames") or []
            joint_names = payload.get("joint_names") or []
        except Exception:
            frames_data = None

    if frames_data and joint_names:
        idx = {n: i for i, n in enumerate(joint_names)}
        base_loc = Vector(root.location)
        hip0_x = frames_data[0]["joints"][idx["Hips"]][0]
        hip0_z = frames_data[0]["joints"][idx["Hips"]][2]
        base_hy = float(np.median([fr["joints"][idx["Hips"]][1] for fr in frames_data]))
        sample_step = 3
        tot_ardy = len(frames_data)
        prev_yaw = float(root.rotation_euler.z)

        def _sagittal_angle(a: Sequence[float], b: Sequence[float], fwd_x: float, fwd_y: float, sign_flip: float = 1.0) -> float:
            dx = b[0] - a[0]
            dz = b[2] - a[2]
            dy = max(0.08, a[1] - b[1])
            fwd_proj = dx * fwd_x + dz * fwd_y
            return max(-0.62, min(0.62, math.atan2(fwd_proj, dy) * sign_flip))

        for fr_num in range(start_frame, end_frame + 1, sample_step):
            ai = min(tot_ardy - 1, int(round((fr_num - start_frame) * (30.0 / float(max(1, fps))))))
            j = frames_data[ai]["joints"]
            hips = j[idx["Hips"]]
            head_j = j[idx["Head"]]

            # Local motion velocity for heading alignment
            ai_next = min(tot_ardy - 1, ai + 3)
            hips_n = frames_data[ai_next]["joints"][idx["Hips"]]
            vx = hips_n[0] - hips[0]
            vz = hips_n[2] - hips[2]
            spd = math.hypot(vx, vz)
            if spd > 0.015:
                fx, fz = vx / spd, vz / spd
                # In Blender -Y is forward at yaw=0; turning smoothly toward walk direction
                target_yaw = math.atan2(-fz, vx) + math.pi * 0.5
                delta_y = (target_yaw - prev_yaw + math.pi) % (2.0 * math.pi) - math.pi
                yaw = prev_yaw + delta_y * 0.35
                prev_yaw = yaw
            else:
                fx, fz = 0.0, 1.0
                delta_y = (0.0 - prev_yaw + math.pi) % (2.0 * math.pi) - math.pi
                yaw = prev_yaw + delta_y * 0.25
                prev_yaw = yaw

            bob_z = max(-0.04, min(0.04, (hips[1] - base_hy) * 0.60))
            if move_root:
                dx_walk = max(-max_travel, min(max_travel, (hips[0] - hip0_x) * 0.28))
                dy_walk = max(-max_travel * 0.6, min(max_travel * 0.6, -(hips[2] - hip0_z) * 0.25))
                root.location = Vector((base_loc.x + dx_walk, base_loc.y + dy_walk, base_loc.z + bob_z))
            else:
                root.location = Vector((base_loc.x, base_loc.y, base_loc.z + bob_z))
            root.rotation_euler = Euler((0.0, 0.0, yaw), "XYZ")
            root.keyframe_insert(data_path="location", frame=fr_num)
            root.keyframe_insert(data_path="rotation_euler", frame=fr_num)

            ang_ll = _sagittal_angle(j[idx["LeftUpLeg"]], j[idx["LeftFoot"]], fx, fz, 0.95)
            ang_rl = _sagittal_angle(j[idx["RightUpLeg"]], j[idx["RightFoot"]], fx, fz, 0.95)
            ang_la = _sagittal_angle(j[idx["LeftArm"]], j[idx["LeftHand"]], fx, fz, 0.80)
            ang_ra = _sagittal_angle(j[idx["RightArm"]], j[idx["RightHand"]], fx, fz, 0.80)
            leg_l.rotation_euler = Euler((ang_ll, 0.0, 0.0), "XYZ")
            leg_r.rotation_euler = Euler((ang_rl, 0.0, 0.0), "XYZ")
            arm_l.rotation_euler = Euler((ang_la, 0.05, 0.0), "XYZ")
            arm_r.rotation_euler = Euler((ang_ra, -0.05, 0.0), "XYZ")
            torso.rotation_euler = Euler((0.04, 0.0, 0.0), "XYZ")
            head.rotation_euler = Euler((-0.02, 0.0, 0.0), "XYZ")

            for obj in (leg_l, leg_r, arm_l, arm_r, torso, head):
                obj.keyframe_insert(data_path="rotation_euler", frame=fr_num)
        return True

    # Procedural forward-facing walk fallback
    walk_character_path(char_dict, start_xy=(root.location.x, root.location.y), end_xy=(root.location.x, root.location.y), start_frame=start_frame, end_frame=end_frame, fps=fps)
    return False


def _add_textured_panel(
    name: str,
    width: float,
    height: float,
    location: Tuple[float, float, float],
    mat: Any,
    rotation: Tuple[float, float, float] = (math.pi * 0.5, 0.0, 0.0),
    collection: Any = None,
) -> Any:
    """Creates a UV-mapped flat display/sky/poster plane facing -Y so image textures map 1:1 edge-to-edge."""
    bpy.ops.mesh.primitive_plane_add(size=1.0, location=location, rotation=rotation)
    obj = bpy.context.active_object
    obj.name = name
    obj.scale = Vector((float(width), float(height), 1.0))
    if mat is not None:
        obj.data.materials.append(mat)
    if collection is not None:
        _link_to_collection(obj, collection)
    return obj


def _make_emissive_image_mat(name: str, buf: np.ndarray, emission: float = 2.2, roughness: float = 0.45) -> Any:
    img = _pack_numpy_rgba_image(name + "_Img", buf)
    mat = bpy.data.materials.new(name=name)
    mat.use_nodes = True
    nt = mat.node_tree
    bsdf = nt.nodes.get("Principled BSDF") or nt.nodes.new(type="ShaderNodeBsdfPrincipled")
    _set_bsdf_input(bsdf, ("Roughness",), roughness)
    tex = nt.nodes.new(type="ShaderNodeTexImage")
    tex.image = img
    nt.links.new(tex.outputs["Color"], bsdf.inputs["Base Color"])
    if emission > 0.0:
        _set_bsdf_input(bsdf, ("Emission Strength",), float(emission))
        if "Emission Color" in bsdf.inputs:
            nt.links.new(tex.outputs["Color"], bsdf.inputs["Emission Color"])
        elif "Emission" in bsdf.inputs:
            nt.links.new(tex.outputs["Color"], bsdf.inputs["Emission"])
    return mat


def _build_city_skyline_mat(name: str = "Oda_SehirPencere", night: bool = True) -> Any:
    """512x512 painted skyline sky + stars + layered distant buildings w/ lit warm windows (never a black bar chart)."""
    W, H = 512, 512
    buf = np.zeros((H, W, 4), dtype=np.float32)
    yy = np.linspace(0.0, 1.0, H, dtype=np.float32)[:, None]
    if night:
        # Horizon warm-indigo glow -> deep midnight blue at top
        r = 0.14 * (1.0 - yy) + 0.03 * yy
        g = 0.18 * (1.0 - yy) + 0.06 * yy
        b = 0.36 * (1.0 - yy) + 0.18 * yy
    else:
        r = 0.58 * (1.0 - yy) + 0.22 * yy
        g = 0.78 * (1.0 - yy) + 0.52 * yy
        b = 0.96 * (1.0 - yy) + 0.88 * yy
    buf[:, :, 0] = r
    buf[:, :, 1] = g
    buf[:, :, 2] = b
    buf[:, :, 3] = 1.0

    if night:
        rng = random.Random(42)
        for _ in range(95):
            sx, sy = rng.randint(8, W - 8), rng.randint(240, H - 10)
            _draw_aa_circle_np(buf, sx, sy, rng.uniform(0.9, 2.2), (0.95, 0.96, 1.0, rng.uniform(0.5, 0.95)), aa=1.0)
        # Soft glowing crescent/full moon
        _draw_aa_circle_np(buf, 405, 425, 34, (0.98, 0.94, 0.78, 0.25), aa=18.0)
        _draw_aa_circle_np(buf, 405, 425, 22, (1.0, 0.97, 0.86, 0.95), aa=2.5)

    # Back skyline silhouette + tiny lit windows
    b_far = [(0, 72, 195), (68, 132, 245), (128, 185, 170), (182, 260, 278), (255, 330, 210), (326, 405, 260), (400, 465, 185), (460, 512, 225)]
    for x0, x1, bh in b_far:
        buf[:bh, x0:x1, :3] = (0.06, 0.08, 0.16) if night else (0.28, 0.35, 0.48)
        for wy in range(18, bh - 18, 22):
            for wx in range(x0 + 9, x1 - 9, 14):
                lit = ((wx * 7 + wy * 13) % 5) != 0
                if lit:
                    buf[wy : wy + 8, wx : wx + 7, :3] = (0.98, 0.78, 0.32) if night else (0.85, 0.92, 0.98)

    # Closer darker rooftops
    b_near = [(10, 92, 135), (112, 210, 165), (240, 348, 148), (370, 488, 172)]
    for x0, x1, bh in b_near:
        buf[:bh, x0:x1, :3] = (0.03, 0.04, 0.09) if night else (0.18, 0.24, 0.36)
        for wy in range(14, bh - 14, 24):
            for wx in range(x0 + 12, x1 - 12, 18):
                if ((wx * 11 + wy * 3) % 3) != 0:
                    buf[wy : wy + 10, wx : wx + 9, :3] = (1.0, 0.84, 0.42) if night else (0.78, 0.88, 0.96)

    return _make_emissive_image_mat(name, buf, emission=2.1 if night else 2.6, roughness=0.35)


def _build_poster_art_mat(name: str, motif: str = "mountain") -> Any:
    W, H = 256, 256
    buf = np.zeros((H, W, 4), dtype=np.float32)
    yy = np.linspace(0.0, 1.0, H, dtype=np.float32)[:, None]
    if motif == "mountain":
        buf[:, :, 0] = 0.18 * (1.0 - yy) + 0.07 * yy
        buf[:, :, 1] = 0.24 * (1.0 - yy) + 0.12 * yy
        buf[:, :, 2] = 0.48 * (1.0 - yy) + 0.30 * yy
        buf[:, :, 3] = 1.0
        _draw_aa_circle_np(buf, 178, 182, 28, (0.98, 0.78, 0.35, 1.0), aa=3.0)
        # Mountain ridges
        for x in range(W):
            h1 = int(95 + 55 * math.sin(x * 0.022) + 22 * math.cos(x * 0.06))
            h2 = int(68 + 38 * math.cos(x * 0.028 + 1.0))
            buf[:h1, x, :3] = (0.12, 0.16, 0.32)
            buf[:h2, x, :3] = (0.07, 0.09, 0.18)
    else:
        buf[:, :, 0] = 0.12
        buf[:, :, 1] = 0.08 + 0.14 * (1.0 - yy)
        buf[:, :, 2] = 0.28 + 0.22 * yy
        buf[:, :, 3] = 1.0
        for _ in range(28):
            _draw_aa_circle_np(buf, random.randint(15, 240), random.randint(25, 240), 2.2, (1.0, 0.98, 0.85, 0.9))
        _draw_aa_circle_np(buf, 128, 148, 34, (0.92, 0.28, 0.24, 1.0))
        _draw_aa_circle_np(buf, 128, 152, 14, (0.55, 0.88, 1.0, 1.0))
        _draw_aa_circle_np(buf, 128, 92, 20, (0.98, 0.72, 0.22, 1.0))
    return _make_emissive_image_mat(name, buf, emission=0.25, roughness=0.42)


def _build_digital_display_mat(name: str, text_kind: str = "clock") -> Any:
    W, H = 256, 128
    buf = np.zeros((H, W, 4), dtype=np.float32)
    buf[:, :, :3] = (0.04, 0.06, 0.11)
    buf[:, :, 3] = 1.0
    if text_kind == "clock":
        cyan = (0.28, 0.92, 0.98, 1.0)
        # Draw glowing 07:00 bar-segments cleanly
        for dx in (32, 82, 146, 196):
            _draw_aa_curve_np(buf, [(dx, 32), (dx, 96)], 7, cyan)
            _draw_aa_curve_np(buf, [(dx + 28, 32), (dx + 28, 96)], 7, cyan)
            _draw_aa_curve_np(buf, [(dx, 96), (dx + 28, 96)], 7, cyan)
            if dx != 82:
                _draw_aa_curve_np(buf, [(dx, 32), (dx + 28, 32)], 7, cyan)
        _draw_aa_circle_np(buf, 128, 76, 5.5, cyan)
        _draw_aa_circle_np(buf, 128, 50, 5.5, cyan)
    else:
        # Glowing monitor window + alert badge + progress bars
        _draw_aa_curve_np(buf, [(22, 92), (185, 92)], 12, (0.22, 0.65, 0.98, 1.0))
        _draw_aa_curve_np(buf, [(22, 66), (138, 66)], 9, (0.65, 0.82, 0.98, 1.0))
        _draw_aa_curve_np(buf, [(22, 42), (112, 42)], 9, (0.32, 0.88, 0.65, 1.0))
        _draw_aa_circle_np(buf, 214, 72, 22, (0.98, 0.36, 0.24, 1.0))
    return _make_emissive_image_mat(name, buf, emission=2.6, roughness=0.22)


def create_3d_cartoon_room(
    style: str = "bedroom",
    width: float = 5.8,
    depth: float = 5.8,
    height: float = 4.0,
    wall_hex: str = "#2f416d",
    night: bool = True,
) -> Any:
    """
    Creates a closed, cozy, 60+ prop beveled 3D studio bedroom (zero gray void):
    - Long parquet planks, tall walls, baseboards + ceiling cornice
    - True starry night city window w/ sill, wooden cross mullions, glowing cityscape texture & draped curtains
    - Illustrated framed wall posters, tapered bedside cone lamp, digital clock, layered rug w/ border
    - Cozy bed w/ headboard, quilt, 2 pillows, slippers, desk w/ monitor UI, keyboard, mouse pad, coffee mug,
      backrest chair, wall shelf w/ 8 colorful tilted books, backpack & foreground blurred depth plant.
    """
    col = _ensure_collection("Mekan_Oda")
    m_floor = make_parquet_material("Oda_Parke")
    m_wall = make_textured_material("Oda_Duvar", wall_hex, roughness=0.75, bump_strength=0.05)
    m_trim = make_textured_material("Oda_Supurgelik", "#e2cfa9", roughness=0.50, bump_strength=0.04)
    m_wood = make_textured_material("Oda_Ahsap", "#7a4e2d", roughness=0.54, bump_strength=0.08)
    m_darkwood = make_textured_material("Oda_KoyuAhsap", "#472c18", roughness=0.52, bump_strength=0.07)
    m_bed = make_textured_material("Oda_Yorgan", "#275194", roughness=0.84, bump_strength=0.14)
    m_sheet = make_textured_material("Oda_Carsaf", "#dbeafe", roughness=0.82, bump_strength=0.10)
    m_pillow = make_textured_material("Oda_Yastik", "#f8fafc", roughness=0.85, bump_strength=0.11)
    m_rug = make_textured_material("Oda_Hali", "#9e3b48", roughness=0.90, bump_strength=0.16)
    m_rug_in = make_textured_material("Oda_HaliIc", "#d89c6a", roughness=0.88, bump_strength=0.14)
    m_curtain = make_textured_material("Oda_Perde", "#1e3a5f", roughness=0.86, bump_strength=0.15)
    m_plant = make_textured_material("Oda_Bitki", "#2f8549", roughness=0.60, bump_strength=0.10)
    m_pot = make_textured_material("Oda_Saksi", "#c2613a", roughness=0.68, bump_strength=0.09)
    m_lamp_shade = make_textured_material("Oda_Lamba", "#ffd68e", roughness=0.45, bump_strength=0.03, emission=3.6)
    m_metal = make_textured_material("Oda_Metal", "#1f2937", roughness=0.34, bump_strength=0.04, metallic=0.58)
    m_brass = make_textured_material("Oda_Pirinc", "#d9a441", roughness=0.28, bump_strength=0.02, metallic=0.78)
    m_sky = _build_city_skyline_mat("Oda_PencereSehir", night=night)
    m_mon_ui = _build_digital_display_mat("Oda_MonitorUI", text_kind="monitor")
    m_clock_ui = _build_digital_display_mat("Oda_SaatUI", text_kind="clock")
    m_poster1 = _build_poster_art_mat("Oda_PosterDag", motif="mountain")
    m_poster2 = _build_poster_art_mat("Oda_PosterRoket", motif="rocket")

    # Closed parquet floor + 3 tall walls + ceiling cornice + baseboards
    add_beveled_box("Oda_Zemin", (width, depth, 0.16), (0.0, 0.0, -0.08), m_floor, bevel_width=0.01, segments=2, collection=col)
    add_beveled_box("Oda_DuvarArka", (width, 0.18, height), (0.0, depth * 0.5, height * 0.5), m_wall, bevel_width=0.015, segments=2, collection=col)
    add_beveled_box("Oda_DuvarSol", (0.18, depth, height), (-width * 0.5, 0.0, height * 0.5), m_wall, bevel_width=0.015, segments=2, collection=col)
    add_beveled_box("Oda_DuvarSag", (0.18, depth, height), (width * 0.5, 0.0, height * 0.5), m_wall, bevel_width=0.015, segments=2, collection=col)
    add_beveled_box("Oda_SupurgelikArka", (width, 0.06, 0.14), (0.0, depth * 0.5 - 0.10, 0.07), m_trim, bevel_width=0.01, segments=2, collection=col)
    add_beveled_box("Oda_SupurgelikSol", (0.06, depth, 0.14), (-width * 0.5 + 0.10, 0.0, 0.07), m_trim, bevel_width=0.01, segments=2, collection=col)
    add_beveled_box("Oda_SupurgelikSag", (0.06, depth, 0.14), (width * 0.5 - 0.10, 0.0, 0.07), m_trim, bevel_width=0.01, segments=2, collection=col)
    add_beveled_box("Oda_TavanKornisArka", (width, 0.08, 0.12), (0.0, depth * 0.5 - 0.10, height - 0.08), m_trim, bevel_width=0.01, segments=2, collection=col)

    # Night city window with sill, recessed outer trim, wooden cross mullions & draped curtains
    win_x, win_y, win_z = -1.18, depth * 0.5 - 0.08, 2.02
    add_beveled_box("Oda_PencereCerceve", (1.72, 0.14, 1.42), (win_x, win_y, win_z), m_trim, bevel_width=0.022, segments=2, collection=col)
    _add_textured_panel("Oda_PencereCam", 1.52, 1.22, (win_x, win_y - 0.075, win_z), m_sky, collection=col)
    add_beveled_box("Oda_PencereDenizlik", (1.88, 0.24, 0.08), (win_x, win_y - 0.05, win_z - 0.72), m_trim, bevel_width=0.015, segments=2, collection=col)
    add_beveled_box("Oda_PencereBolemeDikey", (0.05, 0.06, 1.24), (win_x, win_y - 0.085, win_z), m_trim, bevel_width=0.008, segments=1, collection=col)
    add_beveled_box("Oda_PencereBolemeYatay", (1.54, 0.06, 0.05), (win_x, win_y - 0.085, win_z + 0.08), m_trim, bevel_width=0.008, segments=1, collection=col)
    add_beveled_box("Oda_Kornis", (2.25, 0.06, 0.06), (win_x, win_y - 0.12, win_z + 0.82), m_darkwood, bevel_width=0.012, segments=2, collection=col)
    add_beveled_box("Oda_PerdeSol", (0.34, 0.14, 1.95), (win_x - 0.92, win_y - 0.11, win_z - 0.14), m_curtain, bevel_width=0.032, segments=3, collection=col)
    add_beveled_box("Oda_PerdeSag", (0.34, 0.14, 1.95), (win_x + 0.92, win_y - 0.11, win_z - 0.14), m_curtain, bevel_width=0.032, segments=3, collection=col)

    # Bordered woven area rug
    add_beveled_box("Oda_Hali", (2.65, 2.05, 0.024), (0.05, 0.30, 0.012), m_rug, bevel_width=0.01, segments=2, collection=col)
    add_beveled_box("Oda_HaliIc", (2.25, 1.68, 0.018), (0.05, 0.30, 0.019), m_rug_in, bevel_width=0.008, segments=2, collection=col)

    # Cozy bed + headboard + folded sheet + quilt + 2 pillows + slippers
    add_beveled_box("Oda_YatakBasi", (1.32, 0.14, 0.92), (-1.85, 2.52, 0.46), m_darkwood, bevel_width=0.025, segments=3, collection=col)
    add_beveled_box("Oda_YatakGovde", (1.28, 2.05, 0.32), (-1.85, 1.52, 0.16), m_wood, bevel_width=0.025, segments=3, collection=col)
    add_beveled_box("Oda_YatakCarsaf", (1.24, 1.96, 0.22), (-1.85, 1.50, 0.38), m_sheet, bevel_width=0.028, segments=3, collection=col)
    add_beveled_box("Oda_Yorgan", (1.28, 1.38, 0.23), (-1.85, 1.18, 0.40), m_bed, bevel_width=0.035, segments=3, collection=col)
    add_beveled_box("Oda_Yastik1", (0.50, 0.34, 0.14), (-2.12, 2.26, 0.54), m_pillow, bevel_width=0.035, segments=3, collection=col)
    add_beveled_box("Oda_Yastik2", (0.50, 0.34, 0.14), (-1.58, 2.26, 0.54), m_pillow, bevel_width=0.035, segments=3, collection=col)
    add_beveled_box("Oda_TerlikSol", (0.14, 0.28, 0.06), (-1.10, 1.25, 0.03), m_bed, bevel_width=0.018, segments=2, rotation=(0.0, 0.0, 0.15), collection=col)
    add_beveled_box("Oda_TerlikSag", (0.14, 0.28, 0.06), (-0.90, 1.28, 0.03), m_bed, bevel_width=0.018, segments=2, rotation=(0.0, 0.0, -0.10), collection=col)

    # Nightstand + tapered cone lampshade + digital clock + bedside mug + cozy warm point light
    add_beveled_box("Oda_Komodin", (0.60, 0.54, 0.56), (-0.78, 2.35, 0.28), m_wood, bevel_width=0.022, segments=3, collection=col)
    add_beveled_box("Oda_KomodinCekmece", (0.50, 0.03, 0.18), (-0.78, 2.07, 0.38), m_darkwood, bevel_width=0.008, segments=2, collection=col)
    add_beveled_cylinder("Oda_LambaTaban", radius1=0.11, radius2=0.08, depth=0.05, segments=16, location=(-0.88, 2.38, 0.585), mat=m_metal, collection=col, bevel_width=0.006)
    add_beveled_cylinder("Oda_LambaGovde", radius1=0.024, radius2=0.022, depth=0.20, segments=12, location=(-0.88, 2.38, 0.69), mat=m_brass, collection=col, bevel_width=0.003)
    add_beveled_cylinder("Oda_LambaBaslik", radius1=0.19, radius2=0.11, depth=0.22, segments=16, location=(-0.88, 2.38, 0.85), mat=m_lamp_shade, collection=col, bevel_width=0.008)
    add_beveled_box("Oda_SaatKasa", (0.24, 0.11, 0.13), (-0.60, 2.22, 0.625), m_metal, bevel_width=0.014, segments=2, rotation=(0.0, 0.0, -0.25), collection=col)
    _add_textured_panel("Oda_SaatEkran", 0.20, 0.095, (-0.615, 2.162, 0.625), m_clock_ui, rotation=(math.pi * 0.5, 0.0, -0.25), collection=col)

    lamp_lt = bpy.data.lights.new(name="Oda_KomodinIsik", type="POINT")
    lamp_lt.energy = 68.0 if night else 28.0
    lamp_lt.color = (1.0, 0.68, 0.34)
    lamp_lt.shadow_soft_size = 0.25
    lamp_obj = bpy.data.objects.new(name="Oda_KomodinIsik", object_data=lamp_lt)
    lamp_obj.location = Vector((-0.88, 2.24, 0.88))
    bpy.context.scene.collection.objects.link(lamp_obj)
    _link_to_collection(lamp_obj, col)

    # Desk + glowing monitor + keyboard + mouse + coffee mug + chair w/ backrest + backpack
    add_beveled_box("Oda_MasaTabla", (1.58, 0.76, 0.08), (1.42, 2.22, 0.74), m_wood, bevel_width=0.02, segments=3, collection=col)
    for leg_i, (lx, ly) in enumerate(((-0.68, -0.30), (0.68, -0.30), (-0.68, 0.30), (0.68, 0.30))):
        add_beveled_box(f"Oda_MasaAyak_{leg_i}", (0.075, 0.075, 0.70), (1.42 + lx, 2.22 + ly, 0.35), m_metal, bevel_width=0.01, segments=2, collection=col)
    add_beveled_box("Oda_MonitorKasa", (0.76, 0.06, 0.46), (1.44, 2.40, 1.07), m_metal, bevel_width=0.016, segments=2, collection=col)
    _add_textured_panel("Oda_MonitorEkran", 0.69, 0.39, (1.44, 2.365, 1.07), m_mon_ui, collection=col)
    add_beveled_box("Oda_MonitorAyak", (0.12, 0.14, 0.18), (1.44, 2.40, 0.84), m_metal, bevel_width=0.01, segments=2, collection=col)
    add_beveled_box("Oda_MousePad", (0.62, 0.28, 0.012), (1.42, 2.04, 0.786), m_metal, bevel_width=0.004, segments=1, collection=col)
    add_beveled_box("Oda_Klavye", (0.40, 0.15, 0.028), (1.34, 2.05, 0.802), m_trim, bevel_width=0.006, segments=2, collection=col)
    add_beveled_box("Oda_Mouse", (0.07, 0.11, 0.032), (1.64, 2.04, 0.804), m_pillow, bevel_width=0.01, segments=2, collection=col)
    add_beveled_cylinder("Oda_Kupa", radius1=0.055, radius2=0.06, depth=0.11, segments=14, location=(0.88, 2.02, 0.835), mat=m_pillow, collection=col, bevel_width=0.006)
    # Ergonomic Chair (seat + backrest + stem + base)
    add_beveled_box("Oda_SandalyeOturak", (0.50, 0.48, 0.10), (1.35, 1.48, 0.44), m_bed, bevel_width=0.025, segments=3, rotation=(0.0, 0.0, 0.18), collection=col)
    add_beveled_box("Oda_SandalyeSirt", (0.48, 0.09, 0.48), (1.31, 1.26, 0.71), m_bed, bevel_width=0.025, segments=3, rotation=(0.08, 0.0, 0.18), collection=col)
    add_beveled_cylinder("Oda_SandalyeAyak", radius1=0.045, radius2=0.04, depth=0.38, segments=12, location=(1.35, 1.48, 0.22), mat=m_metal, collection=col, bevel_width=0.004)
    add_beveled_box("Oda_SandalyeTaban", (0.48, 0.48, 0.045), (1.35, 1.48, 0.03), m_metal, bevel_width=0.01, segments=2, collection=col)
    # Backpack leaning against desk side
    add_beveled_box("Oda_SirtCantasi", (0.36, 0.22, 0.46), (2.25, 1.85, 0.23), m_curtain, bevel_width=0.035, segments=3, rotation=(0.0, 0.12, -0.35), collection=col)

    # Framed Illustrated Posters + Floating Bookshelf w/ 8 colorful tilted books
    for px, pname, pmat in ((0.45, "Oda_Poster1", m_poster1), (1.28, "Oda_Poster2", m_poster2)):
        add_beveled_box(f"{pname}_Cerceve", (0.64, 0.05, 0.56), (px, depth * 0.5 - 0.11, 2.25), m_darkwood, bevel_width=0.014, segments=2, collection=col)
        _add_textured_panel(f"{pname}_Resim", 0.54, 0.46, (px, depth * 0.5 - 0.138, 2.25), pmat, collection=col)

    add_beveled_box("Oda_DuvarRafi", (1.15, 0.26, 0.06), (1.15, depth * 0.5 - 0.19, 1.65), m_wood, bevel_width=0.014, segments=2, collection=col)
    book_hexes = ("#dc2626", "#2563eb", "#eab308", "#16a34a", "#9333ea", "#ea580c", "#0284c7", "#e11d48")
    for bki, bcol in enumerate(book_hexes):
        tilt = 0.22 if bki == 7 else 0.0
        add_beveled_box(
            f"Oda_RafKitap_{bki}", (0.065, 0.19, 0.24 - (bki % 3) * 0.02),
            (0.72 + bki * 0.075, depth * 0.5 - 0.19, 1.79),
            make_textured_material(f"KitapM_{bki}", bcol, roughness=0.68, bump_strength=0.08),
            bevel_width=0.008, segments=2, rotation=(0.0, tilt, 0.0), collection=col,
        )

    # Side Potted Plant & Subtle Foreground Blurred Depth Plant (cinema parallax)
    add_beveled_box("Oda_Saksi", (0.36, 0.36, 0.36), (-2.18, -0.35, 0.18), m_pot, bevel_width=0.025, segments=2, collection=col)
    add_beveled_box("Oda_BitkiGovde", (0.11, 0.11, 0.46), (-2.18, -0.35, 0.56), m_wood, bevel_width=0.015, segments=2, collection=col)
    for li, (lx, ly, lz, lrot) in enumerate(((-0.14, 0.0, 0.88, 0.28), (0.14, -0.05, 0.92, -0.25), (0.0, 0.12, 0.98, 0.12))):
        add_beveled_box(f"Oda_Yaprak_{li}", (0.36, 0.34, 0.26), (-2.18 + lx, -0.35 + ly, lz), m_plant, bevel_width=0.04, segments=3, rotation=(0.0, lrot, 0.0), collection=col)

    # Subtle dark blurred foreground silhouette plant at bottom-left corner
    add_beveled_box("Oda_OnPlanSaksi", (0.34, 0.34, 0.50), (-1.28, -2.05, 0.25), m_darkwood, bevel_width=0.025, segments=2, collection=col)
    for fi, (fx, fz, frot) in enumerate(((-1.26, 0.58, 0.35), (-1.18, 0.62, -0.25), (-1.32, 0.64, 0.55))):
        add_beveled_box(f"Oda_OnPlanYaprak_{fi}", (0.14, 0.26, 0.05), (fx, -1.98, fz), m_plant, bevel_width=0.016, segments=2, rotation=(0.35, frot, 0.15), collection=col)
    return col


def create_3d_cartoon_office(night: bool = False) -> Any:
    """Creates a multi-desk Roblox/cartoon office set (desks, monitors, chairs, water cooler, cabinets, blinds window)."""
    col = _ensure_collection("Mekan_Ofis")
    m_floor = make_textured_material("Ofis_Zemin", "#475569", roughness=0.58, bump_strength=0.06)
    m_wall = make_textured_material("Ofis_Duvar", "#e2e8f0" if not night else "#334155", roughness=0.72, bump_strength=0.04)
    m_desk = make_textured_material("Ofis_Masa", "#9a6b42", roughness=0.52, bump_strength=0.07)
    m_metal = make_textured_material("Ofis_Metal", "#1e293b", roughness=0.35, bump_strength=0.04, metallic=0.55)
    m_chair = make_textured_material("Ofis_Koltuk", "#1d4ed8", roughness=0.78, bump_strength=0.12)
    m_mon = _build_digital_display_mat("Ofis_Monitor", text_kind="monitor")
    m_win = _build_city_skyline_mat("Ofis_Pencere", night=night)
    m_water = make_textured_material("Ofis_Su", "#60a5fa", roughness=0.18, bump_strength=0.02, emission=0.35)

    add_beveled_box("Ofis_Zemin", (7.2, 7.2, 0.16), (0.0, 0.0, -0.08), m_floor, bevel_width=0.01, segments=2, collection=col)
    add_beveled_box("Ofis_DuvarArka", (7.2, 0.18, 4.2), (0.0, 3.6, 2.1), m_wall, bevel_width=0.015, segments=2, collection=col)
    add_beveled_box("Ofis_DuvarSol", (0.18, 7.2, 4.2), (-3.6, 0.0, 2.1), m_wall, bevel_width=0.015, segments=2, collection=col)
    add_beveled_box("Ofis_DuvarSag", (0.18, 7.2, 4.2), (3.6, 0.0, 2.1), m_wall, bevel_width=0.015, segments=2, collection=col)
    add_beveled_box("Ofis_Pencere", (2.8, 0.06, 1.65), (0.0, 3.48, 2.15), m_win, bevel_width=0.01, segments=1, collection=col)

    for di, (dx, dy) in enumerate(((-1.55, 1.4), (0.0, 2.1), (1.55, 1.4))):
        add_beveled_box(f"Ofis_Masa_{di}", (1.35, 0.72, 0.07), (dx, dy, 0.74), m_desk, bevel_width=0.02, segments=2, collection=col)
        add_beveled_box(f"Ofis_MasaBacakL_{di}", (0.07, 0.60, 0.70), (dx - 0.58, dy, 0.35), m_metal, bevel_width=0.01, segments=2, collection=col)
        add_beveled_box(f"Ofis_MasaBacakR_{di}", (0.07, 0.60, 0.70), (dx + 0.58, dy, 0.35), m_metal, bevel_width=0.01, segments=2, collection=col)
        add_beveled_box(f"Ofis_Mon_{di}", (0.68, 0.05, 0.42), (dx, dy + 0.18, 1.04), m_metal, bevel_width=0.014, segments=2, collection=col)
        add_beveled_box(f"Ofis_MonEkr_{di}", (0.62, 0.02, 0.36), (dx, dy + 0.15, 1.04), m_mon, bevel_width=0.004, segments=1, collection=col)
        add_beveled_box(f"Ofis_Koltuk_{di}", (0.48, 0.46, 0.48), (dx, dy - 0.55, 0.38), m_chair, bevel_width=0.025, segments=2, collection=col)

    add_beveled_box("Ofis_SebilGovde", (0.44, 0.44, 1.05), (-2.6, 2.6, 0.525), m_wall, bevel_width=0.02, segments=2, collection=col)
    add_beveled_cylinder("Ofis_SebilDamacana", radius1=0.16, radius2=0.16, depth=0.45, segments=16, location=(-2.6, 2.6, 1.28), mat=m_water, collection=col, bevel_width=0.01)
    add_beveled_box("Ofis_Dolap", (0.85, 0.52, 1.65), (2.7, 2.7, 0.825), m_metal, bevel_width=0.02, segments=2, collection=col)
    return col


def create_3d_cartoon_street(night: bool = True) -> Any:
    """Creates a closed stylized Roblox/cartoon street with sidewalk, glowing skyline buildings, bench, and streetlights."""
    col = _ensure_collection("Mekan_Sokak")
    m_sidewalk = make_textured_material("Sokak_Kaldirim", "#64748b", roughness=0.78, bump_strength=0.10)
    m_road = make_textured_material("Sokak_Asfalt", "#1e293b", roughness=0.82, bump_strength=0.12)
    m_stripe = make_textured_material("Sokak_Serit", "#f8fafc", roughness=0.70, bump_strength=0.05)
    m_bldg_a = make_textured_material("Sokak_BinaA", "#334155", roughness=0.70, bump_strength=0.08)
    m_bldg_b = make_textured_material("Sokak_BinaB", "#475569", roughness=0.70, bump_strength=0.08)
    m_win = make_textured_material("Sokak_Pencere", "#fde047", roughness=0.2, bump_strength=0.0, emission=3.4 if night else 1.2)
    m_wood = make_textured_material("Sokak_Bank", "#854d27", roughness=0.58, bump_strength=0.08)
    m_pole = make_textured_material("Sokak_Direk", "#0f172a", roughness=0.45, bump_strength=0.05, metallic=0.5)

    add_beveled_box("Sokak_Kaldirim", (14.0, 5.5, 0.18), (0.0, 1.5, -0.09), m_sidewalk, bevel_width=0.02, segments=2, collection=col)
    add_beveled_box("Sokak_Asfalt", (14.0, 5.0, 0.14), (0.0, -3.5, -0.14), m_road, bevel_width=0.01, segments=1, collection=col)
    for si in range(-4, 5):
        add_beveled_box(f"Sokak_Serit_{si}", (0.85, 0.16, 0.02), (si * 1.6, -2.5, -0.065), m_stripe, bevel_width=0.004, segments=1, collection=col)
    for idx, (bx, bz_w, bh, mat) in enumerate(((-3.4, 2.6, 5.2, m_bldg_a), (0.0, 3.0, 6.4, m_bldg_b), (3.4, 2.6, 4.8, m_bldg_a))):
        add_beveled_box(f"Sokak_Bina_{idx}", (bz_w, 2.2, bh), (bx, 3.8, bh * 0.5), mat, bevel_width=0.03, segments=2, collection=col)
        for row in (1.6, 2.8, 4.0):
            if row < bh - 0.6:
                add_beveled_box(f"Sokak_BinaWin_{idx}_{int(row*10)}", (0.75, 0.05, 0.55), (bx - 0.55, 2.68, row), m_win, bevel_width=0.005, segments=1, collection=col)
                add_beveled_box(f"Sokak_BinaWinR_{idx}_{int(row*10)}", (0.75, 0.05, 0.55), (bx + 0.55, 2.68, row), m_win, bevel_width=0.005, segments=1, collection=col)
    add_beveled_box("Sokak_Bank", (1.65, 0.58, 0.45), (0.0, 1.35, 0.225), m_wood, bevel_width=0.02, segments=2, collection=col)
    add_beveled_box("Sokak_LambaDirek", (0.14, 0.14, 3.6), (-1.9, 1.6, 1.8), m_pole, bevel_width=0.015, segments=2, collection=col)
    add_beveled_box("Sokak_LambaKafa", (0.36, 0.36, 0.24), (-1.9, 1.45, 3.65), m_win, bevel_width=0.02, segments=2, collection=col)
    return col


def setup_studio_3point_lighting(
    target_pos: Tuple[float, float, float] = (0.0, 0.0, 1.1),
    night: bool = True,
    use_volume: bool = False,
    use_motion_blur: Optional[bool] = None,
) -> Any:
    """
    Applies ilgili.md Section 5 + 10 studio lighting:
    - Low World (0.15 night) so corners stay deep & atmospheric (not washed-out daytime!)
    - Warm Key Area + Cool Fill Area (~30%) + Cool Window Moon Beam + Strong Hair/Shoulder Rim Backlight
    - AgX Medium High Contrast (leaves raytracing/motion-blur speed flags to setup_render adaptive profile)
    """
    scene = bpy.context.scene
    col = _ensure_collection("Isik")

    world = scene.world or bpy.data.worlds.new("Studio3PtWorld")
    scene.world = world
    world.use_nodes = True
    nt = world.node_tree
    nt.nodes.clear()
    out = nt.nodes.new(type="ShaderNodeOutputWorld")
    bg = nt.nodes.new(type="ShaderNodeBackground")
    bg.inputs["Color"].default_value = (0.025, 0.045, 0.12, 1.0) if night else (0.30, 0.48, 0.85, 1.0)
    bg.inputs["Strength"].default_value = 0.15 if night else 0.38
    nt.links.new(bg.outputs["Background"], out.inputs["Surface"])

    if use_volume:
        vol = nt.nodes.new(type="ShaderNodeVolumeScatter")
        vol.inputs["Color"].default_value = (0.58, 0.74, 1.0, 1.0)
        vol.inputs["Density"].default_value = 0.003
        nt.links.new(vol.outputs["Volume"], out.inputs["Volume"])

    try:
        if use_motion_blur is not None:
            scene.render.use_motion_blur = bool(use_motion_blur)
            scene.render.motion_blur_shutter = 0.18
        scene.view_settings.view_transform = "AgX"
        scene.view_settings.look = "AgX - Medium High Contrast"
        scene.view_settings.exposure = 0.05 if night else 0.15
        if hasattr(scene, "eevee") and hasattr(scene.eevee, "use_shadows"):
            scene.eevee.use_shadows = True
    except Exception:
        pass

    def _add_area(l_name: str, energy: float, color: Tuple[float, float, float], size: float, loc: Tuple[float, float, float]) -> Any:
        lt = bpy.data.lights.new(name=l_name, type="AREA")
        lt.energy = float(energy)
        lt.color = color
        lt.size = float(size)
        obj = bpy.data.objects.new(name=l_name, object_data=lt)
        obj.location = Vector(loc)
        direction = Vector(target_pos) - obj.location
        obj.rotation_euler = direction.to_track_quat("-Z", "Y").to_euler()
        bpy.context.scene.collection.objects.link(obj)
        _link_to_collection(obj, col)
        return obj

    _add_area("Ana_Isik_Warm", 195.0 if night else 320.0, (1.0, 0.85, 0.66), 0.75, (-2.1, -2.5, 2.55))
    _add_area("Dolgu_Isik_Cool", 65.0 if night else 115.0, (0.50, 0.72, 1.0), 1.45, (2.3, -2.1, 2.05))
    _add_area("Kenar_Isik_Rim", 310.0, (1.0, 0.82, 0.50), 0.55, (0.85, 2.15, 2.55))
    if night:
        _add_area("Ay_Isigi_Pencere", 145.0, (0.48, 0.68, 1.0), 0.90, (-1.18, 2.45, 2.10))
    return col


def setup_studio_camera(
    name: str = "Kamera_Ana",
    location: Tuple[float, float, float] = (0.0, -3.5, 1.38),
    target: Tuple[float, float, float] = (0.0, 0.0, 1.15),
    lens: float = 40.0,
    fstop: float = 3.5,
    focus_obj: Any = None,
) -> Any:
    """Creates a DOF-enabled cinema camera aimed cleanly at target/character face."""
    scene = bpy.context.scene
    col = _ensure_collection("Kamera")
    cam_data = bpy.data.cameras.new(name=name)
    cam_data.lens = float(lens)
    cam_data.dof.use_dof = True
    cam_data.dof.aperture_fstop = float(fstop)
    if focus_obj is not None:
        cam_data.dof.focus_object = focus_obj
    else:
        cam_data.dof.focus_distance = max(1.2, (Vector(target) - Vector(location)).length)

    cam_obj = bpy.data.objects.new(name=name, object_data=cam_data)
    cam_obj.location = Vector(location)
    direction = Vector(target) - cam_obj.location
    cam_obj.rotation_euler = direction.to_track_quat("-Z", "Y").to_euler()
    bpy.context.scene.collection.objects.link(cam_obj)
    _link_to_collection(cam_obj, col)
    scene.camera = cam_obj
    return cam_obj


def setup_camera_cuts(
    shots: Sequence[Dict[str, Any]],
    fps: int = 30,
    sfx_events: Optional[List[Dict[str, Any]]] = None,
) -> List[Any]:
    """
    Creates multi-shot Blender camera cuts bound via timeline markers (ilgili.md Section 6):
    Each shot supports:
      start_frame, end_frame, loc_start, loc_end, target_start, target_end,
      lens_start, lens_end, fstop, focus_obj, shake_frame
    """
    scene = bpy.context.scene
    col = _ensure_collection("Kamera")
    created: List[Any] = []
    rng = random.Random(77)

    for idx, sh in enumerate(shots):
        f_s = int(sh.get("start_frame", 1))
        f_e = max(f_s + 2, int(sh.get("end_frame", f_s + 45)))
        loc0 = Vector(sh.get("loc_start", (0.0, -3.5, 1.42)))
        loc1 = Vector(sh.get("loc_end", tuple(loc0)))
        tgt0 = Vector(sh.get("target_start", (0.0, 0.0, 1.15)))
        tgt1 = Vector(sh.get("target_end", tuple(tgt0)))
        lens0 = float(sh.get("lens_start", sh.get("lens", 38.0)))
        lens1 = float(sh.get("lens_end", lens0))
        fstop = float(sh.get("fstop", 3.2))
        focus_obj = sh.get("focus_obj")
        shake_f = sh.get("shake_frame")

        cam_data = bpy.data.cameras.new(name=f"Kamera_Plan_{idx + 1}")
        cam_data.lens = lens0
        cam_data.dof.use_dof = True
        cam_data.dof.aperture_fstop = fstop
        if focus_obj is not None:
            cam_data.dof.focus_object = focus_obj
        else:
            cam_data.dof.focus_distance = max(1.2, (tgt0 - loc0).length)

        cam_obj = bpy.data.objects.new(name=f"Kamera_Plan_{idx + 1}", object_data=cam_data)
        bpy.context.scene.collection.objects.link(cam_obj)
        _link_to_collection(cam_obj, col)

        step = 2
        frames_list = list(range(f_s, f_e + 1, step))
        if frames_list[-1] != f_e:
            frames_list.append(f_e)
        for fr in frames_list:
            u = (fr - f_s) / float(max(1, f_e - f_s))
            eu = u * u * (3.0 - 2.0 * u)
            loc = loc0.lerp(loc1, eu)
            tgt = tgt0.lerp(tgt1, eu)
            if shake_f is not None and int(shake_f) <= fr <= int(shake_f) + 5:
                decay = 1.0 - (fr - int(shake_f)) / 6.0
                loc = loc + Vector((rng.uniform(-0.04, 0.04) * decay, 0.0, rng.uniform(-0.035, 0.035) * decay))
            cam_obj.location = loc
            cam_obj.rotation_euler = (tgt - loc).to_track_quat("-Z", "Y").to_euler()
            cam_data.lens = lens0 + (lens1 - lens0) * eu
            cam_obj.keyframe_insert(data_path="location", frame=fr)
            cam_obj.keyframe_insert(data_path="rotation_euler", frame=fr)
            cam_data.keyframe_insert(data_path="lens", frame=fr)

        marker = scene.timeline_markers.new(name=f"Cut_{idx + 1}_f{f_s}", frame=f_s)
        marker.camera = cam_obj
        if idx == 0:
            scene.camera = cam_obj
        elif sfx_events is not None:
            sfx_events.append({"t": round(f_s / float(fps), 3), "type": "whoosh"})
        created.append(cam_obj)

    return created


def synthesize_roblox_sfx_track(
    out_wav: str,
    duration_sec: float = 5.0,
    events: Optional[List[Dict[str, Any]]] = None,
    sr: int = 48000,
    include_music_bed: bool = False,
) -> str:
    """
    Pure-NumPy multi-layered varied SFX synthesizer (footstep_wood, whoosh, pop, boing,
    ding, alarm, door_slam, sparkle, vine_boom, cash_chime).
    Hardcoded marimba bed is OFF by default (`include_music_bed=False`) so Openverse / dynamic BGM leads.
    """
    dur = max(1.0, float(duration_sec))
    n = max(sr, int(round(dur * sr)))
    buf_l = np.zeros(n, dtype=np.float32)
    buf_r = np.zeros(n, dtype=np.float32)
    rng = random.Random(2026)

    if include_music_bed:
        # Optional legacy marimba + bass pluck bed
        melody = (523.25, 659.25, 783.99, 659.25, 587.33, 698.46, 880.00, 783.99, 523.25, 587.33, 659.25, 523.25)
        bass_notes = (130.81, 130.81, 146.83, 146.83, 164.81, 146.83)
        beat_dt = 0.34
        t_cur = 0.04
        idx_m = 0
        while t_cur < dur - 0.12:
            s0 = int(t_cur * sr)
            f0 = melody[idx_m % len(melody)]
            ln = min(int(0.32 * sr), n - s0)
            if ln > 32:
                lt = np.arange(ln, dtype=np.float32) / float(sr)
                env = np.exp(-lt * 13.5) * (1.0 - np.exp(-lt * 180.0))
                wood_hit = 0.085 * env * (
                    0.78 * np.sin(2 * math.pi * f0 * lt)
                    + 0.16 * np.sin(2 * math.pi * (f0 * 2.0) * lt)
                    + 0.06 * np.exp(-lt * 45.0) * np.sin(2 * math.pi * (f0 * 3.98) * lt)
                )
                pan = 0.45 if (idx_m % 2 == 0) else 0.55
                buf_l[s0 : s0 + ln] += wood_hit * (1.0 - pan * 0.25)
                buf_r[s0 : s0 + ln] += wood_hit * (0.75 + pan * 0.25)
            if idx_m % 2 == 0:
                fb = bass_notes[(idx_m // 2) % len(bass_notes)]
                lb = min(int(0.45 * sr), n - s0)
                if lb > 32:
                    lt_b = np.arange(lb, dtype=np.float32) / float(sr)
                    env_b = np.exp(-lt_b * 7.5) * (1.0 - np.exp(-lt_b * 90.0))
                    bass_w = 0.095 * env_b * (np.sin(2 * math.pi * fb * lt_b) + 0.35 * np.sin(4 * math.pi * fb * lt_b))
                    buf_l[s0 : s0 + lb] += bass_w
                    buf_r[s0 : s0 + lb] += bass_w
            t_cur += beat_dt
            idx_m += 1

    # Varied multi-layered SFX (randomized pitch/duration so no two hits sound identical)
    ev_list = list(events) if events is not None else [{"t": 0.4 + k * 0.55, "type": "footstep_wood"} for k in range(max(1, int(dur / 0.55)))]
    for idx_e, ev in enumerate(ev_list):
        et = float(ev.get("t", 0.5))
        kind = str(ev.get("type", "pop")).lower().strip()
        s0 = max(0, min(n - 200, int(et * sr)))
        pitch_jit = rng.uniform(0.91, 1.09)
        pan_pos = 0.46 + 0.08 * ((idx_e % 3) - 1)

        def _add_stereo(sig: np.ndarray) -> None:
            ln_s = len(sig)
            buf_l[s0 : s0 + ln_s] += sig * (1.15 - pan_pos * 0.3)
            buf_r[s0 : s0 + ln_s] += sig * (0.85 + pan_pos * 0.3)

        if kind in ("step", "footstep_wood"):
            ln = min(int(0.085 * sr), n - s0)
            lt = np.arange(ln, dtype=np.float32) / float(sr)
            f_thump = 108.0 * pitch_jit
            noise = np.random.default_rng(100 + idx_e).normal(0.0, 1.0, ln).astype(np.float32)
            env = np.exp(-lt * 46.0) * (1.0 - np.exp(-lt * 400.0))
            _add_stereo(env * (0.28 * np.sin(2 * math.pi * f_thump * np.exp(-lt * 8.0) * lt) + 0.07 * noise * np.exp(-lt * 85.0)))
        elif kind == "whoosh":
            ln = min(int(0.22 * sr), n - s0)
            lt = np.arange(ln, dtype=np.float32) / float(sr)
            u = lt / max(0.02, float(lt[-1]))
            env = np.maximum(0.0, np.sin(math.pi * u)) ** 1.4
            noise = np.random.default_rng(200 + idx_e).normal(0.0, 1.0, ln).astype(np.float32)
            f_sw = (190.0 + 520.0 * u) * pitch_jit
            _add_stereo(env * (0.16 * np.sin(2 * math.pi * f_sw * lt) + 0.12 * noise))
        elif kind == "boing":
            ln = min(int(0.26 * sr), n - s0)
            lt = np.arange(ln, dtype=np.float32) / float(sr)
            u = lt / max(0.02, float(lt[-1]))
            f_b = (240.0 + 360.0 * (u ** 0.7)) * pitch_jit * (1.0 + 0.06 * np.sin(2 * math.pi * 22.0 * lt))
            env = np.exp(-lt * 11.0) * (1.0 - np.exp(-lt * 220.0))
            _add_stereo(0.28 * env * np.sin(2 * math.pi * f_b * lt))
        elif kind in ("ding", "sparkle"):
            ln = min(int(0.38 * sr), n - s0)
            lt = np.arange(ln, dtype=np.float32) / float(sr)
            f_d = (1174.66 if kind == "ding" else 1396.91) * pitch_jit
            env = np.exp(-lt * 10.5) * (1.0 - np.exp(-lt * 320.0))
            _add_stereo(0.24 * env * (np.sin(2 * math.pi * f_d * lt) + 0.4 * np.sin(2 * math.pi * (f_d * 1.5) * lt)))
        elif kind == "alarm":
            ln = min(int(0.42 * sr), n - s0)
            lt = np.arange(ln, dtype=np.float32) / float(sr)
            gate = ((lt * 12.0).astype(np.int32) % 2 == 0).astype(np.float32)
            _add_stereo(0.22 * gate * np.exp(-lt * 3.0) * (np.sin(2 * math.pi * 880.0 * lt) + 0.5 * np.sin(2 * math.pi * 1760.0 * lt)))
        elif kind == "door_slam":
            ln = min(int(0.20 * sr), n - s0)
            lt = np.arange(ln, dtype=np.float32) / float(sr)
            noise = np.random.default_rng(300 + idx_e).normal(0.0, 1.0, ln).astype(np.float32)
            env = np.exp(-lt * 24.0)
            _add_stereo(env * (0.40 * np.sin(2 * math.pi * 72.0 * lt) + 0.22 * noise * np.exp(-lt * 38.0)))
        elif kind == "vine_boom":
            ln = min(int(0.55 * sr), n - s0)
            lt = np.arange(ln, dtype=np.float32) / float(sr)
            f_boom = 62.0 * np.exp(-lt * 2.2) + 28.0
            env = np.exp(-lt * 4.8) * (1.0 - np.exp(-lt * 350.0))
            boom = env * (0.58 * np.sin(2 * math.pi * f_boom * lt) + 0.18 * np.sin(2 * math.pi * (f_boom * 2.0) * lt))
            _add_stereo(boom)
        elif kind == "record_scratch":
            ln = min(int(0.24 * sr), n - s0)
            lt = np.arange(ln, dtype=np.float32) / float(sr)
            u = lt / max(0.02, float(lt[-1]))
            env = np.maximum(0.0, np.sin(math.pi * u)) ** 0.7
            fm = np.sin(2 * math.pi * (950.0 - 650.0 * u) * lt + 6.0 * np.sin(2 * math.pi * 36.0 * lt))
            noise = np.random.default_rng(400 + idx_e).normal(0.0, 0.25, ln).astype(np.float32)
            _add_stereo(env * (0.28 * fm + 0.14 * noise))
        elif kind == "car_horn":
            ln = min(int(0.32 * sr), n - s0)
            lt = np.arange(ln, dtype=np.float32) / float(sr)
            u = lt / max(0.02, float(lt[-1]))
            env = (1.0 - np.exp(-lt * 90.0)) * np.minimum(1.0, (1.0 - u) * 6.0)
            h1 = np.sin(2 * math.pi * 412.0 * pitch_jit * lt) + 0.25 * np.sin(2 * math.pi * 824.0 * pitch_jit * lt)
            h2 = np.sin(2 * math.pi * 518.0 * pitch_jit * lt) + 0.20 * np.sin(2 * math.pi * 1036.0 * pitch_jit * lt)
            _add_stereo(0.18 * env * (h1 + h2))
        elif kind == "police_siren":
            ln = min(int(0.68 * sr), n - s0)
            lt = np.arange(ln, dtype=np.float32) / float(sr)
            u = lt / max(0.02, float(lt[-1]))
            env = np.maximum(0.0, np.sin(math.pi * u)) ** 0.6
            f_s = 790.0 + 185.0 * np.sin(2 * math.pi * 2.8 * lt)
            phase = np.cumsum(2 * math.pi * f_s / float(sr))
            _add_stereo(0.22 * env * (np.sin(phase) + 0.22 * np.sin(2.0 * phase)))
        elif kind == "cash_chime":
            ln = min(int(0.45 * sr), n - s0)
            lt = np.arange(ln, dtype=np.float32) / float(sr)
            env = np.exp(-lt * 7.5) * (1.0 - np.exp(-lt * 400.0))
            _add_stereo(0.24 * env * (np.sin(2 * math.pi * 1567.98 * lt) + 0.55 * np.sin(2 * math.pi * 2093.0 * lt)))
        elif kind == "super_whoosh":
            ln = min(int(0.48 * sr), n - s0)
            lt = np.arange(ln, dtype=np.float32) / float(sr)
            u = lt / max(0.02, float(lt[-1]))
            env = np.maximum(0.0, np.sin(math.pi * u)) ** 1.15
            noise = np.random.default_rng(500 + idx_e).normal(0.0, 1.0, ln).astype(np.float32)
            f_jet = (140.0 + 1010.0 * (u ** 1.2)) * pitch_jit
            phase = np.cumsum(2.0 * math.pi * f_jet / float(sr))
            _add_stereo(env * (0.20 * np.sin(phase) + 0.16 * noise))
        elif kind == "laser_zap":
            ln = min(int(0.52 * sr), n - s0)
            lt = np.arange(ln, dtype=np.float32) / float(sr)
            u = lt / max(0.02, float(lt[-1]))
            env = (1.0 - np.exp(-lt * 120.0)) * np.minimum(1.0, (1.0 - u) * 5.0)
            chirp = np.sin(2.0 * math.pi * (1450.0 * np.exp(-lt * 14.0) + 320.0 * pitch_jit) * lt)
            hum = 0.55 * np.sin(2.0 * math.pi * 640.0 * pitch_jit * lt) + 0.30 * np.sin(2.0 * math.pi * 960.0 * pitch_jit * lt)
            trem = 0.72 + 0.28 * np.sin(2.0 * math.pi * 34.0 * lt)
            _add_stereo(0.24 * env * trem * (chirp + hum))
        elif kind == "teleport_pop":
            ln = min(int(0.20 * sr), n - s0)
            lt = np.arange(ln, dtype=np.float32) / float(sr)
            u = lt / max(0.01, float(lt[-1]))
            f_tp = (520.0 + 1330.0 * (u ** 0.85)) * pitch_jit
            env = np.exp(-lt * 16.0) * (1.0 - np.exp(-lt * 320.0))
            _add_stereo(0.28 * env * (np.sin(2.0 * math.pi * f_tp * lt) + 0.4 * np.sin(4.0 * math.pi * f_tp * lt)))
        elif kind == "boom_impact":
            ln = min(int(0.65 * sr), n - s0)
            lt = np.arange(ln, dtype=np.float32) / float(sr)
            f_imp = 58.0 * np.exp(-lt * 3.8) + 22.0
            phase = np.cumsum(2.0 * math.pi * f_imp / float(sr))
            noise = np.random.default_rng(600 + idx_e).normal(0.0, 1.0, ln).astype(np.float32)
            env = np.exp(-lt * 5.2) * (1.0 - np.exp(-lt * 420.0))
            _add_stereo(env * (0.58 * np.sin(phase) + 0.25 * noise * np.exp(-lt * 24.0)))
        else:
            handled_proc = False
            try:
                from src.modules.code_to_video.procedural_sfx import (
                    is_procedural_sfx_supported,
                    synthesize_sfx,
                )
                if is_procedural_sfx_supported(kind):
                    p_sig = synthesize_sfx(kind, seed=700 + idx_e, sr=sr)
                    if p_sig is not None and len(p_sig) > 0:
                        ln = min(len(p_sig), n - s0)
                        if ln > 16:
                            _add_stereo(p_sig[:ln] * 0.38)
                            handled_proc = True
            except Exception:
                handled_proc = False

            if not handled_proc:  # pop
                ln = min(int(0.11 * sr), n - s0)
                lt = np.arange(ln, dtype=np.float32) / float(sr)
                u = lt / max(0.01, float(lt[-1]))
                f_p = (360.0 + 460.0 * u) * pitch_jit
                env = np.exp(-lt * 28.0) * (1.0 - np.exp(-lt * 250.0))
                _add_stereo(0.28 * env * np.sin(2 * math.pi * f_p * lt))

    # Subtle room delay reflection (~22ms right tap)
    d_smp = int(0.022 * sr)
    if n > d_smp + 100:
        buf_r[d_smp:] += 0.14 * buf_l[:-d_smp]
        buf_l[d_smp:] += 0.14 * buf_r[:-d_smp]

    peak = float(max(np.max(np.abs(buf_l)), np.max(np.abs(buf_r)), 1e-4))
    if peak > 0.88:
        scale = 0.85 / peak
        buf_l = buf_l * scale
        buf_r = buf_r * scale

    pcm_l = np.clip(buf_l * 32767.0, -32767.0, 32767.0).astype(np.int16)
    pcm_r = np.clip(buf_r * 32767.0, -32767.0, 32767.0).astype(np.int16)
    stereo = np.column_stack((pcm_l, pcm_r)).ravel()

    out_p = Path(out_wav)
    out_p.parent.mkdir(parents=True, exist_ok=True)
    with wave.open(str(out_p), "wb") as wf:
        wf.setnchannels(2)
        wf.setsampwidth(2)
        wf.setframerate(sr)
        wf.writeframes(stereo.tobytes())
    return str(out_p)


