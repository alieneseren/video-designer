#!/usr/bin/env python3
"""
render_character_motion.py
==========================
Blender Headless Motion Retargeting & Transparent RGBA Renderer.
Loads a forged character .blend and animates its SMPL-22 control targets
using an NVIDIA ARDY 3D motion trajectory array (T, 22, 3).

Renders transparent RGBA PNG frames (frame_0001.png ...) at high speed.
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

    parser = argparse.ArgumentParser(description="Render ARDY motion in Blender headless")
    parser.add_argument("--blend", type=str, required=True, help="Input character .blend file")
    parser.add_argument("--motion", type=str, required=True, help="Input motion .npy array (T, 22, 3)")
    parser.add_argument("--out_dir", type=str, required=True, help="Output folder for PNG frames")
    parser.add_argument("--fps", type=int, default=30)
    parser.add_argument("--shot_type", type=str, default="medium", choices=["full_body", "medium", "close_up"])
    parser.add_argument("--res_x", type=int, default=1080)
    parser.add_argument("--res_y", type=int, default=1080)
    parser.add_argument("--samples", type=int, default=16)
    return parser.parse_args(argv)


def main():
    args = parse_args()

    # 1. Open the forged .blend file
    if not os.path.isfile(args.blend):
        raise FileNotFoundError(f"Character .blend file not found: {args.blend}")

    bpy.ops.wm.open_mainfile(filepath=args.blend)
    scene = bpy.context.scene

    # 2. Load ARDY Motion Array (T, 22, 3)
    motion = np.load(args.motion)
    if motion.ndim != 3 or motion.shape[1] != 22 or motion.shape[2] != 3:
        raise ValueError(f"Expected motion array of shape (T, 22, 3), got {motion.shape}")

    total_frames = motion.shape[0]
    print(f"🎬 [BlenderMotion] Loaded motion with {total_frames} frames @ {args.fps} FPS")

    # 3. Locate ARDY Target Empties
    target_empties = {}
    for obj in bpy.data.objects:
        if obj.name.startswith("Target_Joint_"):
            try:
                # Target_Joint_00_pelvis
                idx = int(obj.name.split("_")[2])
                target_empties[idx] = obj
            except Exception:
                pass

    if len(target_empties) < 22:
        print(f"⚠️ [BlenderMotion] Found only {len(target_empties)}/22 target empties in blend file!")

    # 4. Keyframe Joint Empties frame-by-frame
    # ARDY coordinate convention: X=lateral, Y=vertical(height), Z=depth
    # Blender coordinate convention: X=lateral, Y=depth, Z=vertical(height)
    for t in range(total_frames):
        frame_num = t + 1
        for idx, emp in target_empties.items():
            ardy_x, ardy_y, ardy_z = motion[t, idx]
            # Convert to Blender space
            bx = float(ardy_x)
            by = float(ardy_z)
            bz = float(ardy_y)

            emp.location = Vector((bx, by, bz))
            emp.keyframe_insert(data_path="location", frame=frame_num)

    # 5. Scene Frame Range & FPS
    scene.frame_start = 1
    scene.frame_end = total_frames
    scene.render.fps = args.fps

    # 6. Render Engine & Performance Optimization
    scene.render.engine = 'BLENDER_EEVEE'
    scene.render.film_transparent = True
    scene.render.resolution_x = args.res_x
    scene.render.resolution_y = args.res_y

    if hasattr(scene, "eevee"):
        if hasattr(scene.eevee, "taa_render_samples"):
            scene.eevee.taa_render_samples = args.samples
        if hasattr(scene.eevee, "use_shadows"):
            scene.eevee.use_shadows = True

    # 7. Dynamic Camera Framing
    cam_obj = bpy.data.objects.get("StudioCamera")
    if not cam_obj:
        cam_data = bpy.data.cameras.new("MotionCamera")
        cam_obj = bpy.data.objects.new("MotionCamera", cam_data)
        bpy.context.collection.objects.link(cam_obj)
        scene.camera = cam_obj

    if args.shot_type == "full_body":
        cam_obj.location = Vector((0.0, 3.4, 1.05))
        cam_obj.rotation_euler = Euler((math.radians(91), 0, math.radians(180)))
        cam_obj.data.lens = 45.0
    elif args.shot_type == "close_up":
        cam_obj.location = Vector((0.0, 1.5, 1.62))
        cam_obj.rotation_euler = Euler((math.radians(92), 0, math.radians(180)))
        cam_obj.data.lens = 70.0
    else: # medium (waist-up)
        cam_obj.location = Vector((0.0, 2.4, 1.35))
        cam_obj.rotation_euler = Euler((math.radians(92), 0, math.radians(180)))
        cam_obj.data.lens = 55.0

    # 8. Render Frame Sequence
    os.makedirs(args.out_dir, exist_ok=True)
    scene.render.image_settings.file_format = 'PNG'
    scene.render.image_settings.color_mode = 'RGBA'
    scene.render.image_settings.color_depth = '8'
    scene.render.image_settings.compression = 15 # Fast compression
    scene.render.filepath = os.path.join(args.out_dir, "frame_")

    print(f"🚀 [BlenderMotion] Rendering {total_frames} frames to {args.out_dir}...")
    bpy.ops.render.render(animation=True)
    print(f"✅ [BlenderMotion] Finished animation render: {args.out_dir}")


if __name__ == "__main__":
    main()
