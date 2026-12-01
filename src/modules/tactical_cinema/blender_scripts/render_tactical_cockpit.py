#!/usr/bin/env python3
"""
render_tactical_cockpit.py
==========================
Blender 5.0 Headless Cinematic Renderer for Tactical Crayon.
- 9:16 Vertical (1080x1920)
- 60 FPS ultra-smooth playback
- Dynamic Push-in Camera with Cockpit Micro-Vibration
- Shallow Depth of Field (f/2.0 Bokeh)
- Atmospheric Military Aerospace Hangar/Cockpit Environment with Bokeh Neon Accents
- High-Contrast Aerospace 4-Point Lighting (Electric Cyan Rim + Emerald MFD Bounce)
"""

import sys
import os
import math
import argparse
import numpy as np
import bpy
from mathutils import Vector, Euler


def parse_args():
    argv = sys.argv
    if "--" in argv:
        argv = argv[argv.index("--") + 1:]
    else:
        argv = []

    parser = argparse.ArgumentParser(description="Render Tactical Cockpit Scene in Blender")
    parser.add_argument("--blend", type=str, required=True, help="Path to pilot.blend")
    parser.add_argument("--motion", type=str, required=True, help="Path to motion .npz")
    parser.add_argument("--out_dir", type=str, required=True, help="Output folder for PNG frames")
    parser.add_argument("--frames", type=int, default=180, help="Total frames to render (default 180 for 3s @ 60fps)")
    parser.add_argument("--fps", type=int, default=60)
    parser.add_argument("--samples", type=int, default=16)
    parser.add_argument("--single_frame", type=int, default=-1, help="If set, only render this specific frame for audit")
    return parser.parse_args(argv)


def setup_cockpit_environment():
    """Builds a high-end dark aerospace hangar backdrop with cinematic bokeh light pillars."""
    # 1. Dark Carbon Studio Wall (Behind Pilot)
    bpy.ops.mesh.primitive_plane_add(size=8.0, location=(0.0, -1.8, 1.6))
    wall = bpy.context.active_object
    wall.name = "Hangar_Wall"
    wall.rotation_euler = (math.radians(90), 0, 0)
    
    mat_wall = bpy.data.materials.new(name="Mat_Hangar_Carbon")
    mat_wall.use_nodes = True
    bsdf_w = mat_wall.node_tree.nodes.get("Principled BSDF")
    if bsdf_w:
        if "Base Color" in bsdf_w.inputs:
            bsdf_w.inputs["Base Color"].default_value = (0.02, 0.03, 0.04, 1.0)
        if "Metallic" in bsdf_w.inputs:
            bsdf_w.inputs["Metallic"].default_value = 0.90
        if "Roughness" in bsdf_w.inputs:
            bsdf_w.inputs["Roughness"].default_value = 0.45
    wall.data.materials.append(mat_wall)

    # 2. Glowing Neon Light Bars for Background Bokeh (Cyan & Amber)
    neon_configs = [
        # (x, y, z, color, strength)
        (-1.4, -1.4, 1.7, (0.05, 0.75, 1.0, 1.0), 20.0), # Cyan Left Outer
        (-0.8, -1.6, 1.5, (0.05, 0.85, 1.0, 1.0), 15.0), # Cyan Left Inner
        (0.8, -1.6, 1.5, (1.0, 0.50, 0.05, 1.0), 18.0),  # Amber Right Inner
        (1.4, -1.4, 1.7, (1.0, 0.45, 0.05, 1.0), 22.0),  # Amber Right Outer
    ]

    for i, (nx, ny, nz, ncolor, nstrength) in enumerate(neon_configs):
        bpy.ops.mesh.primitive_cylinder_add(
            vertices=16,
            radius=0.035,
            depth=2.4,
            location=(nx, ny, nz)
        )
        bar = bpy.context.active_object
        bar.name = f"Bokeh_LightBar_{i}"
        
        mat_bar = bpy.data.materials.new(name=f"Mat_BokehBar_{i}")
        mat_bar.use_nodes = True
        nodes_b = mat_bar.node_tree.nodes
        nodes_b.clear()
        emit = nodes_b.new(type="ShaderNodeEmission")
        emit.inputs["Color"].default_value = ncolor
        emit.inputs["Strength"].default_value = nstrength
        out_n = nodes_b.new(type="ShaderNodeOutputMaterial")
        mat_bar.node_tree.links.new(emit.outputs["Emission"], out_n.inputs["Surface"])
        bar.data.materials.append(mat_bar)


def setup_cinematic_lighting():
    """Sets up dramatic aerospace 4-point lighting."""
    for l_name in ["KeyLight", "FillLight", "RimLight", "Key_Warm_Soft", "Rim_Cyan_Sharp", "Rim_Amber_Accent", "MFD_Screen_Bounce"]:
        if l_name in bpy.data.objects:
            bpy.data.objects.remove(bpy.data.objects[l_name], do_unlink=True)

    # 1. Warm Key Light (Soft Studio Area)
    key_data = bpy.data.lights.new(name="Key_Warm_Soft", type='AREA')
    key_data.energy = 520
    key_data.color = (1.0, 0.94, 0.88)
    key_data.size = 1.4
    key_obj = bpy.data.objects.new("Key_Warm_Soft", key_data)
    bpy.context.collection.objects.link(key_obj)
    key_obj.location = (-1.1, 1.8, 2.1)

    # 2. Electric Cyan High-Tech Rim Light (Edge Highlight on Helmet & Shoulders)
    rim_cyan_data = bpy.data.lights.new(name="Rim_Cyan_Sharp", type='AREA')
    rim_cyan_data.energy = 750
    rim_cyan_data.color = (0.05, 0.80, 1.0)
    rim_cyan_data.size = 1.0
    rim_cyan_obj = bpy.data.objects.new("Rim_Cyan_Sharp", rim_cyan_data)
    bpy.context.collection.objects.link(rim_cyan_obj)
    rim_cyan_obj.location = (1.2, -1.2, 2.2)

    # 3. Amber Counter-Rim Light (Warm silhouette punch)
    rim_amber_data = bpy.data.lights.new(name="Rim_Amber_Accent", type='POINT')
    rim_amber_data.energy = 380
    rim_amber_data.color = (1.0, 0.45, 0.08)
    rim_amber_obj = bpy.data.objects.new("Rim_Amber_Accent", rim_amber_data)
    bpy.context.collection.objects.link(rim_amber_obj)
    rim_amber_obj.location = (-1.3, -1.0, 1.8)

    # 4. MFD Green Cockpit Screen Bounce (Visor & Chest Glow)
    mfd_data = bpy.data.lights.new(name="MFD_Screen_Bounce", type='AREA')
    mfd_data.energy = 160
    mfd_data.color = (0.05, 0.95, 0.4)
    mfd_data.size = 0.8
    mfd_obj = bpy.data.objects.new("MFD_Screen_Bounce", mfd_data)
    bpy.context.collection.objects.link(mfd_obj)
    mfd_obj.location = (0.0, 0.9, 0.7)


def main():
    args = parse_args()

    # 1. Open Pilot Blend
    if not os.path.isfile(args.blend):
        raise FileNotFoundError(f"Blend file not found: {args.blend}")
    bpy.ops.wm.open_mainfile(filepath=args.blend)
    scene = bpy.context.scene

    # 2. Build Cockpit Hangar & Lighting
    setup_cockpit_environment()
    setup_cinematic_lighting()

    # 3. Load Motion Array & Interpolate to Target Frames
    data = np.load(args.motion)
    raw_joints = data["joints"] # (90, 22, 3)
    raw_len = raw_joints.shape[0]

    target_len = args.frames
    interpolated_joints = np.zeros((target_len, 22, 3), dtype=np.float32)
    for j in range(22):
        for c in range(3):
            orig_t = np.linspace(0, 1, raw_len)
            new_t = np.linspace(0, 1, target_len)
            interpolated_joints[:, j, c] = np.interp(new_t, orig_t, raw_joints[:, j, c])

    # 4. Locate Target Empties and Keyframe Motion
    target_empties = {}
    for obj in bpy.data.objects:
        if obj.name.startswith("Target_Joint_"):
            try:
                idx = int(obj.name.split("_")[2])
                target_empties[idx] = obj
            except Exception:
                pass

    for t in range(target_len):
        frame_num = t + 1
        for idx, emp in target_empties.items():
            ax, ay, az = interpolated_joints[t, idx]
            emp.location = Vector((float(ax), float(az), float(ay)))
            emp.keyframe_insert(data_path="location", frame=frame_num)

    # 5. Camera Rig (9:16 Vertical, Push-In, Depth of Field Bokeh)
    cam_obj = bpy.data.objects.get("StudioCamera")
    if not cam_obj:
        cam_data = bpy.data.cameras.new("CockpitCamera")
        cam_obj = bpy.data.objects.new("CockpitCamera", cam_data)
        bpy.context.collection.objects.link(cam_obj)
    scene.camera = cam_obj

    cam_data = cam_obj.data
    cam_data.lens = 55.0 # Cinematic portrait focal length
    cam_data.sensor_fit = 'VERTICAL'

    # Depth of Field (f/2.0 shallow bokeh)
    cam_data.dof.use_dof = True
    head_joint = bpy.data.objects.get("Target_Joint_15_head")
    if head_joint:
        cam_data.dof.focus_object = head_joint
    else:
        cam_data.dof.focus_distance = 2.1
    cam_data.dof.aperture_fstop = 2.0

    # Keyframe Dynamic Push-in Camera Movement with Cockpit Micro-Vibration
    start_loc = Vector((0.0, 2.35, 1.48))
    end_loc = Vector((0.0, 1.82, 1.54))

    for t in range(target_len):
        frame_num = t + 1
        alpha = t / float(target_len - 1)
        # Smooth ease-in ease-out interpolation
        smooth_alpha = alpha * alpha * (3.0 - 2.0 * alpha)

        base_pos = start_loc.lerp(end_loc, smooth_alpha)
        # Cockpit high-frequency subtle vibration drift
        vib_x = 0.0035 * math.sin(t * 0.28)
        vib_z = 0.0025 * math.cos(t * 0.35)
        cam_obj.location = Vector((base_pos.x + vib_x, base_pos.y, base_pos.z + vib_z))
        cam_obj.rotation_euler = Euler((math.radians(91.5), 0, math.radians(180)))
        cam_obj.keyframe_insert(data_path="location", frame=frame_num)
        cam_obj.keyframe_insert(data_path="rotation_euler", frame=frame_num)

    # 6. Render Settings: 1080x1920 (9:16), 60 FPS, EEVEE
    scene.frame_start = 1
    scene.frame_end = target_len
    scene.render.fps = args.fps

    scene.render.resolution_x = 1080
    scene.render.resolution_y = 1920
    scene.render.resolution_percentage = 100

    scene.render.engine = 'BLENDER_EEVEE'
    scene.render.film_transparent = False

    if hasattr(scene, "eevee"):
        if hasattr(scene.eevee, "taa_render_samples"):
            scene.eevee.taa_render_samples = args.samples
        if hasattr(scene.eevee, "use_bloom"):
            scene.eevee.use_bloom = True
        if hasattr(scene.eevee, "use_motion_blur"):
            scene.eevee.use_motion_blur = True

    os.makedirs(args.out_dir, exist_ok=True)
    scene.render.image_settings.file_format = 'PNG'
    scene.render.image_settings.color_mode = 'RGB'
    scene.render.image_settings.color_depth = '8'
    scene.render.image_settings.compression = 15

    # 7. Render Execution
    if args.single_frame > 0:
        scene.frame_set(args.single_frame)
        out_single = os.path.join(args.out_dir, f"audit_cockpit_frame_{args.single_frame:04d}.png")
        scene.render.filepath = out_single
        print(f"🎬 [TacticalCockpit] Rendering single test frame {args.single_frame}...")
        bpy.ops.render.render(write_still=True)
        print(f"✅ [TacticalCockpit] Test frame written to {out_single}")
    else:
        scene.render.filepath = os.path.join(args.out_dir, "frame_")
        print(f"🚀 [TacticalCockpit] Rendering {target_len} frames @ 60 FPS to {args.out_dir}...")
        bpy.ops.render.render(animation=True)
        print(f"✅ [TacticalCockpit] Animation render complete.")


if __name__ == "__main__":
    main()
