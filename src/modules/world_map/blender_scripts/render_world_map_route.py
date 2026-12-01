#!/usr/bin/env python3
"""
render_world_map_route.py
=========================
Blender Headless 3D Global Map Route Simulator.
Synthesizes a broadcast-grade 3D curved Earth map, animates an illuminated
neon flight path between global waypoints, moving 3D vehicle token, location pins,
and dynamic tracking camera.
"""

import sys
import os
import math
import json
import argparse
import bpy
from mathutils import Vector, Euler, Matrix


# ==============================================================================
# 1. ARGUMENT PARSING
# ==============================================================================

def parse_args():
    argv = sys.argv
    if "--" in argv:
        argv = argv[argv.index("--") + 1:]
    else:
        argv = []

    parser = argparse.ArgumentParser(description="Render 3D World Map Route")
    parser.add_argument("--waypoints_json", type=str, required=True,
                        help="JSON list of [{'name': 'Paris', 'lat': 48.85, 'lon': 2.35}, ...]")
    parser.add_argument("--vehicle", type=str, default="plane", choices=["plane", "missile", "car", "pin"])
    parser.add_argument("--style", type=str, default="travel", choices=["travel", "tactical", "neon_dark"])
    parser.add_argument("--duration", type=float, default=4.0)
    parser.add_argument("--fps", type=int, default=30)
    parser.add_argument("--res_x", type=int, default=1080)
    parser.add_argument("--res_y", type=int, default=1920)
    parser.add_argument("--out_dir", type=str, required=True)
    return parser.parse_args(argv)


# ==============================================================================
# 2. GEODETIC TO 3D SPHERE CONVERSION
# ==============================================================================

def lat_lon_to_cartesian(lat: float, lon: float, radius: float = 2.5) -> Vector:
    """Converts Latitude & Longitude (degrees) to 3D Cartesian coordinates on sphere."""
    phi = math.radians(lat)
    lam = math.radians(lon)
    x = radius * math.cos(phi) * math.sin(lam)
    y = -radius * math.cos(phi) * math.cos(lam)
    z = radius * math.sin(phi)
    return Vector((x, y, z))


# ==============================================================================
# 3. PBR MATERIALS
# ==============================================================================

def create_mat(name, color, roughness=0.4, metallic=0.0, emission=None, emission_strength=1.5):
    mat = bpy.data.materials.new(name=name)
    mat.use_nodes = True
    bsdf = mat.node_tree.nodes.get("Principled BSDF")
    if bsdf:
        if "Base Color" in bsdf.inputs:
            bsdf.inputs["Base Color"].default_value = color
        if "Roughness" in bsdf.inputs:
            bsdf.inputs["Roughness"].default_value = roughness
        if "Metallic" in bsdf.inputs:
            bsdf.inputs["Metallic"].default_value = metallic
        if emission and "Emission Color" in bsdf.inputs:
            bsdf.inputs["Emission Color"].default_value = emission
            if "Emission Strength" in bsdf.inputs:
                bsdf.inputs["Emission Strength"].default_value = emission_strength
    return mat


# ==============================================================================
# 4. SCENE CONSTRUCTION
# ==============================================================================

def build_3d_globe(style: str, globe_radius: float = 2.5):
    """Constructs the 3D Earth Globe with stylized continents and atmosphere."""
    # Earth Sphere
    bpy.ops.mesh.primitive_uv_sphere_add(radius=globe_radius, segments=64, ring_count=32, location=(0, 0, 0))
    earth = bpy.context.active_object
    earth.name = "Earth_Globe"

    for poly in earth.data.polygons:
        poly.use_smooth = True

    if style == "tactical":
        ocean_col = (0.05, 0.08, 0.12, 1.0)
    elif style == "neon_dark":
        ocean_col = (0.02, 0.03, 0.06, 1.0)
    else: # travel
        ocean_col = (0.08, 0.16, 0.28, 1.0)

    earth_mat = create_mat("Mat_EarthOcean", ocean_col, roughness=0.25, metallic=0.1)
    earth.data.materials.append(earth_mat)

    # Atmosphere Outer Glow Shell
    bpy.ops.mesh.primitive_uv_sphere_add(radius=globe_radius * 1.025, segments=48, ring_count=24, location=(0, 0, 0))
    atmo = bpy.context.active_object
    atmo.name = "Atmosphere_Glow"
    for poly in atmo.data.polygons:
        poly.use_smooth = True

    atmo_glow_col = (0.0, 0.7, 1.0, 0.3) if style != "tactical" else (0.1, 0.9, 0.4, 0.3)
    atmo_mat = create_mat("Mat_AtmoGlow", atmo_glow_col, roughness=0.1, emission=(0.0, 0.6, 1.0, 1.0), emission_strength=0.8)
    atmo.data.materials.append(atmo_mat)

    return earth


def build_route_curve(waypoints, globe_radius: float, total_frames: int, style: str):
    """Creates an illuminated 3D Bezier curve spanning the waypoints."""
    curve_data = bpy.data.curves.new(name="RouteCurveData", type='CURVE')
    curve_data.dimensions = '3D'
    curve_data.fill_mode = 'FULL'
    curve_data.bevel_depth = 0.016
    curve_data.bevel_resolution = 4

    spline = curve_data.splines.new(type='BEZIER')
    num_pts = len(waypoints)
    spline.bezier_points.add(num_pts - 1)

    coords_3d = []
    for i, wp in enumerate(waypoints):
        # Slightly raised above globe surface
        elev = globe_radius * 1.03
        pos = lat_lon_to_cartesian(wp["lat"], wp["lon"], radius=elev)
        coords_3d.append(pos)
        bp = spline.bezier_points[i]
        bp.co = pos
        bp.handle_left_type = 'AUTO'
        bp.handle_right_type = 'AUTO'

    curve_obj = bpy.data.objects.new("Route_Curve", curve_data)
    bpy.context.collection.objects.link(curve_obj)

    # Glowing Neon Material
    neon_col = (0.0, 0.9, 1.0, 1.0) if style != "tactical" else (1.0, 0.3, 0.1, 1.0)
    route_mat = create_mat("Mat_RouteNeon", (1.0, 1.0, 1.0, 1.0), roughness=0.1, emission=neon_col, emission_strength=4.0)
    curve_data.materials.append(route_mat)

    # Animate Bevel Factor End (Line draws forward over time)
    curve_data.bevel_factor_end = 0.0
    curve_data.keyframe_insert(data_path="bevel_factor_end", frame=1)

    curve_data.bevel_factor_end = 1.0
    curve_data.keyframe_insert(data_path="bevel_factor_end", frame=total_frames)

    return curve_obj, coords_3d


def build_vehicle_token(vehicle_type: str, curve_obj, total_frames: int):
    """Creates a stylized 3D Jet Plane token that travels along the curve."""
    # Build sleek delta-wing jet
    fuselage_len = 0.14
    bpy.ops.mesh.primitive_cylinder_add(radius=0.018, depth=fuselage_len, location=(0, 0, 0))
    plane = bpy.context.active_object
    plane.name = "Vehicle_Token"

    # Cockpit / Nose cone
    bpy.ops.mesh.primitive_cone_add(radius1=0.018, depth=0.05, location=(0, 0, fuselage_len/2 + 0.025))
    cone = bpy.context.active_object

    # Swept Delta Wings
    bpy.ops.mesh.primitive_cube_add(size=1.0, location=(0, 0, 0.01))
    wings = bpy.context.active_object
    wings.scale = Vector((0.18, 0.005, 0.06))

    # Join plane geometry
    bpy.ops.object.select_all(action='DESELECT')
    for o in [plane, cone, wings]:
        o.select_set(True)
    bpy.context.view_layer.objects.active = plane
    bpy.ops.object.join()
    bpy.ops.object.transform_apply(scale=True)

    # Jet Material (Sleek white / chrome + glowing afterburner)
    plane_mat = create_mat("Mat_PlaneBody", (0.95, 0.95, 0.98, 1.0), roughness=0.2, metallic=0.6)
    plane.data.materials.append(plane_mat)

    # Follow Path Constraint
    c_path = plane.constraints.new(type='FOLLOW_PATH')
    c_path.target = curve_obj
    c_path.use_curve_follow = True
    c_path.forward_axis = 'FORWARD_Z'
    c_path.up_axis = 'UP_Y'

    # Animate Path Offset
    c_path.offset_factor = 0.0
    c_path.keyframe_insert(data_path="offset_factor", frame=1)

    c_path.offset_factor = 1.0
    c_path.keyframe_insert(data_path="offset_factor", frame=total_frames)

    return plane


def build_location_pins(waypoints, coords_3d, total_frames: int):
    """Drops 3D neon location pins and labels at each city."""
    pins = []
    num_wp = len(waypoints)
    frames_per_segment = total_frames / max(1, num_wp - 1)

    for i, (wp, pos) in enumerate(zip(waypoints, coords_3d)):
        # Pin head sphere
        bpy.ops.mesh.primitive_uv_sphere_add(radius=0.045, location=pos)
        pin_sphere = bpy.context.active_object
        pin_sphere.name = f"Pin_{i}_{wp['name']}"

        # Pin stick pointing to earth
        bpy.ops.mesh.primitive_cylinder_add(radius=0.008, depth=0.08, location=pos * 0.98)
        stick = bpy.context.active_object

        bpy.ops.object.select_all(action='DESELECT')
        pin_sphere.select_set(True)
        stick.select_set(True)
        bpy.context.view_layer.objects.active = pin_sphere
        bpy.ops.object.join()

        pin_mat = create_mat(f"Mat_Pin_{i}", (1.0, 0.2, 0.2, 1.0), roughness=0.2,
                             emission=(1.0, 0.3, 0.2, 1.0), emission_strength=3.0)
        pin_sphere.data.materials.append(pin_mat)

        # Animate Pin Appearance (Pop scale on arrival)
        arrival_frame = max(1, int(round(i * frames_per_segment)))
        pin_sphere.scale = Vector((0.001, 0.001, 0.001))
        pin_sphere.keyframe_insert(data_path="scale", frame=max(1, arrival_frame - 5))

        pin_sphere.scale = Vector((1.3, 1.3, 1.3))
        pin_sphere.keyframe_insert(data_path="scale", frame=arrival_frame)

        pin_sphere.scale = Vector((1.0, 1.0, 1.0))
        pin_sphere.keyframe_insert(data_path="scale", frame=arrival_frame + 4)

        pins.append(pin_sphere)

    return pins


def setup_cinematic_camera_and_lighting(coords_3d, total_frames: int):
    """Sets up a dynamic orbital camera tracking the route."""
    scene = bpy.context.scene

    # Lighting
    # 1. Sun / Key Light
    sun_data = bpy.data.lights.new("SunKey", type='SUN')
    sun_data.energy = 5.0
    sun_data.color = (1.0, 0.98, 0.92)
    sun_obj = bpy.data.objects.new("SunKey", sun_data)
    sun_obj.location = (4.0, -5.0, 6.0)
    sun_obj.rotation_euler = (math.radians(45), math.radians(20), math.radians(35))
    bpy.context.collection.objects.link(sun_obj)

    # 2. Cyan Rim Accent Light
    rim_data = bpy.data.lights.new("RimAccent", type='POINT')
    rim_data.energy = 800.0
    rim_data.color = (0.2, 0.7, 1.0)
    rim_obj = bpy.data.objects.new("RimAccent", rim_data)
    rim_obj.location = (-4.0, 3.0, 4.0)
    bpy.context.collection.objects.link(rim_obj)

    # Dynamic Tracking Camera
    cam_data = bpy.data.cameras.new("MapCamera")
    cam_data.lens = 55.0
    cam_obj = bpy.data.objects.new("MapCamera", cam_data)
    bpy.context.collection.objects.link(cam_obj)
    scene.camera = cam_obj

    # Center of route for camera focal focus
    mid_pos = sum(coords_3d, Vector((0, 0, 0))) / len(coords_3d)
    cam_dist = 5.8
    cam_start = (mid_pos.normalized() * cam_dist) + Vector((0.4, -0.6, 1.2))
    cam_end = (mid_pos.normalized() * (cam_dist * 0.88)) + Vector((-0.3, -0.3, 0.9))

    cam_obj.location = cam_start
    cam_obj.keyframe_insert(data_path="location", frame=1)

    cam_obj.location = cam_end
    cam_obj.keyframe_insert(data_path="location", frame=total_frames)

    # Track to Center constraint
    target_empty = bpy.data.objects.new("Cam_Target", None)
    target_empty.location = mid_pos
    bpy.context.collection.objects.link(target_empty)

    c_track = cam_obj.constraints.new(type='TRACK_TO')
    c_track.target = target_empty
    c_track.track_axis = 'TRACK_NEGATIVE_Z'
    c_track.up_axis = 'UP_Y'


# ==============================================================================
# 5. MAIN EXECUTION
# ==============================================================================

def main():
    args = parse_args()
    waypoints = json.loads(args.waypoints_json)
    if len(waypoints) < 2:
        raise ValueError("At least 2 waypoints required for route simulation!")

    print(f"🌍 [MapRoute] Initializing 3D World Map Simulation with {len(waypoints)} waypoints...")
    bpy.ops.wm.read_factory_settings(use_empty=True)

    scene = bpy.context.scene
    total_frames = max(15, int(round(args.duration * args.fps)))
    scene.frame_start = 1
    scene.frame_end = total_frames
    scene.render.fps = args.fps

    # 1. 3D Globe
    globe = build_3d_globe(args.style)

    # 2. Route Curve
    curve_obj, coords_3d = build_route_curve(waypoints, globe_radius=2.5, total_frames=total_frames, style=args.style)

    # 3. Vehicle Token
    build_vehicle_token(args.vehicle, curve_obj, total_frames=total_frames)

    # 4. Location Pins
    build_location_pins(waypoints, coords_3d, total_frames=total_frames)

    # 5. Camera & Lighting
    setup_cinematic_camera_and_lighting(coords_3d, total_frames=total_frames)

    # 6. Render Settings (PNG Frames)
    scene.render.engine = 'BLENDER_EEVEE'
    scene.render.resolution_x = args.res_x
    scene.render.resolution_y = args.res_y

    if hasattr(scene, "eevee") and hasattr(scene.eevee, "taa_render_samples"):
        scene.eevee.taa_render_samples = 16

    scene.render.image_settings.file_format = 'PNG'
    scene.render.image_settings.color_mode = 'RGB'
    scene.render.image_settings.compression = 15

    os.makedirs(args.out_dir, exist_ok=True)
    scene.render.filepath = os.path.join(args.out_dir, "frame_")

    print(f"🎬 [MapRoute] Rendering {total_frames} frames to {args.out_dir} ({args.res_x}x{args.res_y} @ {args.fps} FPS)...")
    bpy.ops.render.render(animation=True)
    print(f"✅ [MapRoute] Route simulation frames successfully rendered: {args.out_dir}")


if __name__ == "__main__":
    main()
