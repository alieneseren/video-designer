#!/usr/bin/env python3
"""
forge_character_asset.py
========================
Blender Headless Procedural 3D Stylized Character Forge.
Runs inside Blender via:
  blender -b -P forge_character_asset.py -- \
    --archetype scientist \
    --style stylized_3d \
    --palette teal \
    --out_blend /path/to/character.blend \
    --out_preview /path/to/preview.png

Generates:
1. Stylized 3D geometry (Pixar/Chibi aesthetic with topic accessories)
2. SMPL-22 bone Armature matching NVIDIA ARDY joints
3. 22 Control Empties with Damped Track & Copy Location constraints
4. Studio 3-point lighting + Camera
5. Saved .blend file + 1080x1080 transparent preview render
"""

import sys
import os
import math
import argparse
import bpy
from mathutils import Vector, Euler, Color


# ==============================================================================
# 1. ARGUMENT PARSING
# ==============================================================================

def parse_args():
    argv = sys.argv
    if "--" in argv:
        argv = argv[argv.index("--") + 1:]
    else:
        argv = []

    parser = argparse.ArgumentParser(description="Forge a bespoke 3D character in Blender")
    parser.add_argument("--archetype", type=str, default="scientist",
                        choices=["scientist", "philosopher", "engineer", "pilot", "general", "astronaut", "analyst"])
    parser.add_argument("--style", type=str, default="stylized_3d")
    parser.add_argument("--name", type=str, default="Character")
    parser.add_argument("--palette", type=str, default="blue")
    parser.add_argument("--out_blend", type=str, required=True)
    parser.add_argument("--out_preview", type=str, default="")
    return parser.parse_args(argv)


# ==============================================================================
# 2. SMPL-22 JOINT REST POSE & HIERARCHY
# ==============================================================================

# Joint positions in meters (Blender coordinate space: X=lateral, Y=depth, Z=height)
REST_JOINTS = {
    0:  ("pelvis",         ( 0.00,  0.00, 0.95)),
    1:  ("left_hip",       (-0.11,  0.00, 0.88)),
    2:  ("right_hip",      ( 0.11,  0.00, 0.88)),
    3:  ("spine1",         ( 0.00,  0.00, 1.10)),
    4:  ("left_knee",      (-0.11,  0.01, 0.50)),
    5:  ("right_knee",     ( 0.11,  0.01, 0.50)),
    6:  ("spine2",         ( 0.00,  0.00, 1.25)),
    7:  ("left_ankle",     (-0.11, -0.01, 0.12)),
    8:  ("right_ankle",    ( 0.11, -0.01, 0.12)),
    9:  ("spine3",         ( 0.00,  0.00, 1.40)),
    10: ("left_foot",      (-0.11,  0.10, 0.03)),
    11: ("right_foot",     ( 0.11,  0.10, 0.03)),
    12: ("neck",           ( 0.00,  0.00, 1.55)),
    13: ("left_collar",    (-0.08,  0.00, 1.45)),
    14: ("right_collar",   ( 0.08,  0.00, 1.45)),
    15: ("head",           ( 0.00,  0.00, 1.70)),
    16: ("left_shoulder",  (-0.22,  0.00, 1.45)),
    17: ("right_shoulder", ( 0.22,  0.00, 1.45)),
    18: ("left_elbow",     (-0.30,  0.00, 1.18)),
    19: ("right_elbow",    ( 0.30,  0.00, 1.18)),
    20: ("left_wrist",     (-0.33,  0.00, 0.92)),
    21: ("right_wrist",    ( 0.33,  0.00, 0.92)),
}

BONE_DEFINITIONS = [
    # (Bone name, parent_bone, head_joint_idx, tail_joint_idx, extra_tail_offset)
    ("pelvis",         None,             0, 3,  None),
    ("spine1",         "pelvis",         3, 6,  None),
    ("spine2",         "spine1",         6, 9,  None),
    ("spine3",         "spine2",         9, 12, None),
    ("neck",           "spine3",         12, 15, None),
    ("head",           "neck",           15, None, (0.0, 0.0, 0.16)),

    ("left_collar",    "spine3",         9, 13, None),
    ("left_shoulder",  "left_collar",    16, 18, None),
    ("left_elbow",     "left_shoulder",  18, 20, None),
    ("left_wrist",     "left_elbow",     20, None, (-0.05, 0.0, -0.06)),

    ("right_collar",   "spine3",         9, 14, None),
    ("right_shoulder", "right_collar",   17, 19, None),
    ("right_elbow",    "right_shoulder", 19, 21, None),
    ("right_wrist",    "right_elbow",    21, None, ( 0.05, 0.0, -0.06)),

    ("left_hip",       "pelvis",         1, 4, None),
    ("left_knee",      "left_hip",       4, 7, None),
    ("left_ankle",     "left_knee",      7, 10, None),

    ("right_hip",      "pelvis",         2, 5, None),
    ("right_knee",     "right_hip",      5, 8, None),
    ("right_ankle",    "right_knee",     8, 11, None),
]


# ==============================================================================
# 3. MATERIAL BUILDER
# ==============================================================================

def create_pbr_material(name, base_color, roughness=0.4, metallic=0.0, subsurface=0.0, emission=None):
    mat = bpy.data.materials.new(name=name)
    mat.use_nodes = True
    tree = mat.node_tree
    bsdf = tree.nodes.get("Principled BSDF")

    if bsdf:
        if "Base Color" in bsdf.inputs:
            bsdf.inputs["Base Color"].default_value = base_color
        if "Roughness" in bsdf.inputs:
            bsdf.inputs["Roughness"].default_value = roughness
        if "Metallic" in bsdf.inputs:
            bsdf.inputs["Metallic"].default_value = metallic
        if "Subsurface Weight" in bsdf.inputs:
            bsdf.inputs["Subsurface Weight"].default_value = subsurface
        elif "Subsurface" in bsdf.inputs:
            bsdf.inputs["Subsurface"].default_value = subsurface
        if emission and "Emission Color" in bsdf.inputs:
            bsdf.inputs["Emission Color"].default_value = emission
            if "Emission Strength" in bsdf.inputs:
                bsdf.inputs["Emission Strength"].default_value = 1.5

    return mat


def setup_archetype_materials(archetype: str, palette: str):
    mats = {}

    # Skin (Natural Warm Matte Skin Tone)
    mats["skin"] = create_pbr_material("Mat_Skin", (0.82, 0.68, 0.58, 1.0), roughness=0.55, subsurface=0.08)
    # Eyes
    mats["sclera"] = create_pbr_material("Mat_Sclera", (0.96, 0.96, 0.96, 1.0), roughness=0.2)
    mats["pupil"] = create_pbr_material("Mat_Pupil", (0.04, 0.04, 0.06, 1.0), roughness=0.1)
    mats["iris"] = create_pbr_material("Mat_Iris", (0.15, 0.45, 0.85, 1.0), roughness=0.2)
    # Glasses & Metal
    mats["metal_gold"] = create_pbr_material("Mat_Gold", (0.90, 0.75, 0.30, 1.0), roughness=0.20, metallic=0.95)
    mats["metal_dark"] = create_pbr_material("Mat_MetalDark", (0.12, 0.13, 0.15, 1.0), roughness=0.35, metallic=0.85)
    mats["glass"] = create_pbr_material("Mat_Glass", (0.85, 0.95, 1.0, 0.4), roughness=0.05)

    # Archetype Outfits
    if archetype == "scientist":
        mats["hair"] = create_pbr_material("Mat_Hair", (0.88, 0.88, 0.90, 1.0), roughness=0.6) # Quirky silver/white
        mats["coat"] = create_pbr_material("Mat_Coat", (0.94, 0.96, 0.98, 1.0), roughness=0.5) # Lab coat
        mats["shirt"] = create_pbr_material("Mat_Shirt", (0.20, 0.50, 0.85, 1.0), roughness=0.6) # Cyan/Blue shirt
        mats["pants"] = create_pbr_material("Mat_Pants", (0.18, 0.22, 0.28, 1.0), roughness=0.55) # Dark slacks
        mats["shoes"] = create_pbr_material("Mat_Shoes", (0.10, 0.10, 0.12, 1.0), roughness=0.4)
        mats["accent"] = create_pbr_material("Mat_Accent", (0.00, 0.85, 0.95, 1.0), emission=(0.0, 0.85, 0.95, 1.0)) # Hologram badge

    elif archetype == "philosopher":
        mats["hair"] = create_pbr_material("Mat_Hair", (0.25, 0.20, 0.18, 1.0), roughness=0.7) # Brown/grey
        mats["beard"] = mats["hair"]
        mats["coat"] = create_pbr_material("Mat_Coat", (0.15, 0.18, 0.24, 1.0), roughness=0.6) # Dark turtleneck
        mats["shirt"] = mats["coat"]
        mats["pants"] = create_pbr_material("Mat_Pants", (0.28, 0.24, 0.20, 1.0), roughness=0.6) # Earth tone pants
        mats["shoes"] = create_pbr_material("Mat_Shoes", (0.25, 0.18, 0.12, 1.0), roughness=0.5)
        mats["accent"] = mats["metal_gold"]

    elif archetype == "engineer":
        mats["hair"] = create_pbr_material("Mat_Hair", (0.18, 0.14, 0.12, 1.0), roughness=0.6)
        mats["coat"] = create_pbr_material("Mat_Coat", (0.95, 0.55, 0.10, 1.0), roughness=0.5) # High-vis orange/safety
        mats["shirt"] = create_pbr_material("Mat_Shirt", (0.15, 0.15, 0.18, 1.0), roughness=0.6)
        mats["pants"] = create_pbr_material("Mat_Pants", (0.12, 0.20, 0.32, 1.0), roughness=0.6) # Denim blue
        mats["shoes"] = create_pbr_material("Mat_Shoes", (0.65, 0.45, 0.25, 1.0), roughness=0.5) # Work boots
        mats["accent"] = create_pbr_material("Mat_Accent", (1.00, 0.80, 0.00, 1.0), roughness=0.3)

    elif archetype == "pilot":
        mats["hair"] = create_pbr_material("Mat_Hair", (0.12, 0.12, 0.14, 1.0), roughness=0.5)
        mats["helmet"] = create_pbr_material("Mat_Helmet", (0.14, 0.16, 0.18, 1.0), roughness=0.32) # Stealth Matte Carbon Grey
        mats["helmet_accent"] = create_pbr_material("Mat_HelmetAccent", (0.20, 0.22, 0.25, 1.0), roughness=0.4)
        mats["visor"] = create_pbr_material("Mat_Visor", (0.88, 0.72, 0.28, 1.0), roughness=0.04, metallic=0.98) # Iridescent Gold Mirrored Visor
        mats["mask"] = create_pbr_material("Mat_Mask", (0.08, 0.09, 0.10, 1.0), roughness=0.60) # Tactical Oxygen Mask
        mats["coat"] = create_pbr_material("Mat_Coat", (0.18, 0.24, 0.18, 1.0), roughness=0.65) # USAF Sage Green Flight Suit
        mats["shirt"] = mats["coat"]
        mats["pants"] = mats["coat"]
        mats["shoes"] = create_pbr_material("Mat_Shoes", (0.08, 0.08, 0.09, 1.0), roughness=0.4)
        mats["accent"] = mats["metal_gold"] # Gold Wings Badge

    else: # general / presenter
        mats["hair"] = create_pbr_material("Mat_Hair", (0.20, 0.16, 0.14, 1.0), roughness=0.5)
        mats["coat"] = create_pbr_material("Mat_Coat", (0.12, 0.18, 0.32, 1.0), roughness=0.45) # Navy blazer / service dress
        mats["shirt"] = create_pbr_material("Mat_Shirt", (0.95, 0.95, 0.98, 1.0), roughness=0.5) # White shirt
        mats["tie"] = create_pbr_material("Mat_Tie", (0.80, 0.15, 0.20, 1.0), roughness=0.4) # Red tie
        mats["pants"] = create_pbr_material("Mat_Pants", (0.18, 0.18, 0.22, 1.0), roughness=0.5)
        mats["shoes"] = create_pbr_material("Mat_Shoes", (0.08, 0.08, 0.10, 1.0), roughness=0.3)
        mats["visor"] = create_pbr_material("Mat_Visor", (0.10, 0.12, 0.15, 1.0), roughness=0.05, metallic=0.95) # Aviator lenses
        mats["accent"] = mats["metal_gold"]

    return mats


# ==============================================================================
# 4. PROCEDURAL GEOMETRY BUILDER
# ==============================================================================

def create_primitive_mesh(name, mesh_type, location, scale, material=None, rotation=(0, 0, 0)):
    if mesh_type == "sphere":
        bpy.ops.mesh.primitive_uv_sphere_add(radius=1.0, location=location, rotation=rotation)
    elif mesh_type == "cylinder":
        bpy.ops.mesh.primitive_cylinder_add(radius=1.0, depth=1.0, location=location, rotation=rotation)
    elif mesh_type == "cube":
        bpy.ops.mesh.primitive_cube_add(size=1.0, location=location, rotation=rotation)
    elif mesh_type == "torus":
        bpy.ops.mesh.primitive_torus_add(major_radius=1.0, minor_radius=0.25, location=location, rotation=rotation)
    else:
        bpy.ops.mesh.primitive_uv_sphere_add(radius=1.0, location=location)

    obj = bpy.context.active_object
    obj.name = name
    obj.scale = scale

    # Apply scale for clean transforms
    bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)

    # Shade smooth
    for poly in obj.data.polygons:
        poly.use_smooth = True

    if material:
        obj.data.materials.append(material)

    return obj


def build_character_body(archetype: str, mats: dict):
    created_objects = []

    # 1. HEAD & FACE
    head_z = 1.70

    if archetype == "pilot":
        # Professional Tactical Test Pilot (Top Gun Flight Helmet + Gold Mirrored Visor + Oxygen Mask)
        head = create_primitive_mesh("Mesh_Head", "sphere", (0, 0, head_z - 0.02), (0.13, 0.12, 0.14), mats["skin"])
        created_objects.append(head)

        # Tactical Flight Helmet (Stealth Matte Carbon)
        helmet_shell = create_primitive_mesh("Mesh_Helmet_Shell", "sphere", (0, -0.015, head_z + 0.03), (0.175, 0.17, 0.175), mats["helmet"])
        helmet_crest = create_primitive_mesh("Mesh_Helmet_Crest", "cube", (0, -0.02, head_z + 0.15), (0.04, 0.14, 0.04), mats["helmet_accent"])
        created_objects.extend([helmet_shell, helmet_crest])

        # Deep Mirrored Aerodynamic Visor (Gold chrome reflection)
        visor = create_primitive_mesh("Mesh_Visor", "sphere", (0, 0.075, head_z + 0.025), (0.155, 0.12, 0.075), mats["visor"])
        visor_rim = create_primitive_mesh("Mesh_Visor_Rim", "torus", (0, 0.06, head_z + 0.025), (0.15, 0.11, 0.012), mats["metal_dark"], (math.pi/2, 0, 0))
        created_objects.extend([visor, visor_rim])

        # Tactical Oxygen Mask / Comm Unit
        mask = create_primitive_mesh("Mesh_OxyMask", "cube", (0, 0.12, head_z - 0.06), (0.07, 0.06, 0.055), mats["mask"])
        mask_hose = create_primitive_mesh("Mesh_OxyHose", "cylinder", (0.04, 0.09, head_z - 0.14), (0.018, 0.018, 0.12), mats["mask"], (math.pi/6, 0, 0))
        created_objects.extend([mask, mask_hose])

        # Tactical Boom Microphone
        mic_boom = create_primitive_mesh("Mesh_MicBoom", "cylinder", (-0.14, 0.06, head_z - 0.04), (0.007, 0.007, 0.12), mats["metal_dark"], (math.pi/3, 0, -math.pi/5))
        mic_tip = create_primitive_mesh("Mesh_MicTip", "sphere", (-0.06, 0.13, head_z - 0.06), (0.018, 0.018, 0.022), mats["metal_dark"])
        created_objects.extend([mic_boom, mic_tip])

    elif archetype in ["general", "analyst"]:
        # 4-Star General / Defense VIP (Officer Peaked Cap + Aviator Sunglasses)
        head = create_primitive_mesh("Mesh_Head", "sphere", (0, 0, head_z), (0.135, 0.125, 0.15), mats["skin"])
        nose = create_primitive_mesh("Mesh_Nose", "sphere", (0, 0.13, head_z - 0.01), (0.02, 0.022, 0.02), mats["skin"])
        created_objects.extend([head, nose])

        # Aviator Sunglasses
        aviator_l = create_primitive_mesh("Mesh_Aviator_L", "cube", (-0.05, 0.115, head_z + 0.02), (0.042, 0.006, 0.035), mats["visor"])
        aviator_r = create_primitive_mesh("Mesh_Aviator_R", "cube", ( 0.05, 0.115, head_z + 0.02), (0.042, 0.006, 0.035), mats["visor"])
        bridge = create_primitive_mesh("Mesh_Aviator_Bridge", "cube", (0, 0.12, head_z + 0.03), (0.025, 0.005, 0.004), mats["metal_gold"])
        created_objects.extend([aviator_l, aviator_r, bridge])

        # Officer Service Cap
        cap_crown = create_primitive_mesh("Mesh_CapCrown", "cylinder", (0, -0.01, head_z + 0.12), (0.16, 0.17, 0.07), mats["coat"])
        cap_visor = create_primitive_mesh("Mesh_CapVisor", "cube", (0, 0.11, head_z + 0.07), (0.13, 0.08, 0.012), mats["shoes"], (math.radians(-20), 0, 0))
        cap_badge = create_primitive_mesh("Mesh_CapBadge", "sphere", (0, 0.14, head_z + 0.11), (0.025, 0.01, 0.03), mats["metal_gold"])
        created_objects.extend([cap_crown, cap_visor, cap_badge])

    else:
        # Standard Stylized Character (Scientist, Philosopher, Engineer)
        head = create_primitive_mesh("Mesh_Head", "sphere", (0, 0, head_z), (0.135, 0.125, 0.15), mats["skin"])
        eye_l = create_primitive_mesh("Mesh_Eye_L", "sphere", (-0.05, 0.105, head_z + 0.02), (0.032, 0.02, 0.038), mats["sclera"])
        eye_r = create_primitive_mesh("Mesh_Eye_R", "sphere", ( 0.05, 0.105, head_z + 0.02), (0.032, 0.02, 0.038), mats["sclera"])
        pupil_l = create_primitive_mesh("Mesh_Pupil_L", "sphere", (-0.05, 0.12, head_z + 0.02), (0.018, 0.012, 0.022), mats["pupil"])
        pupil_r = create_primitive_mesh("Mesh_Pupil_R", "sphere", ( 0.05, 0.12, head_z + 0.02), (0.018, 0.012, 0.022), mats["pupil"])
        brow_l = create_primitive_mesh("Mesh_Brow_L", "cube", (-0.05, 0.11, head_z + 0.065), (0.035, 0.012, 0.01), mats["hair"], (0, -0.15, 0))
        brow_r = create_primitive_mesh("Mesh_Brow_R", "cube", ( 0.05, 0.11, head_z + 0.065), (0.035, 0.012, 0.01), mats["hair"], (0,  0.15, 0))
        nose = create_primitive_mesh("Mesh_Nose", "sphere", (0, 0.125, head_z - 0.01), (0.018, 0.02, 0.018), mats["skin"])
        created_objects.extend([head, eye_l, eye_r, pupil_l, pupil_r, brow_l, brow_r, nose])

        if archetype == "scientist":
            hair_top = create_primitive_mesh("Mesh_Hair_Top", "sphere", (0, -0.02, head_z + 0.12), (0.16, 0.15, 0.11), mats["hair"])
            hair_l = create_primitive_mesh("Mesh_Hair_L", "sphere", (-0.14, -0.03, head_z + 0.06), (0.08, 0.09, 0.12), mats["hair"])
            hair_r = create_primitive_mesh("Mesh_Hair_R", "sphere", ( 0.14, -0.03, head_z + 0.06), (0.08, 0.09, 0.12), mats["hair"])
            created_objects.extend([hair_top, hair_l, hair_r])
            glass_l = create_primitive_mesh("Mesh_Glass_L", "torus", (-0.05, 0.115, head_z + 0.02), (0.04, 0.04, 0.008), mats["metal_dark"], (math.pi/2, 0, 0))
            glass_r = create_primitive_mesh("Mesh_Glass_R", "torus", ( 0.05, 0.115, head_z + 0.02), (0.04, 0.04, 0.008), mats["metal_dark"], (math.pi/2, 0, 0))
            created_objects.extend([glass_l, glass_r])

        elif archetype == "philosopher":
            hair = create_primitive_mesh("Mesh_Hair", "sphere", (0, -0.04, head_z + 0.09), (0.15, 0.14, 0.12), mats["hair"])
            beard = create_primitive_mesh("Mesh_Beard", "sphere", (0, 0.08, head_z - 0.11), (0.09, 0.10, 0.12), mats["hair"])
            g_l = create_primitive_mesh("Mesh_Glass_L", "torus", (-0.05, 0.115, head_z + 0.02), (0.038, 0.038, 0.007), mats["metal_gold"], (math.pi/2, 0, 0))
            g_r = create_primitive_mesh("Mesh_Glass_R", "torus", ( 0.05, 0.115, head_z + 0.02), (0.038, 0.038, 0.007), mats["metal_gold"], (math.pi/2, 0, 0))
            created_objects.extend([hair, beard, g_l, g_r])

        elif archetype == "engineer":
            hair = create_primitive_mesh("Mesh_Hair", "sphere", (0, -0.02, head_z + 0.10), (0.15, 0.14, 0.09), mats["hair"])
            headset_band = create_primitive_mesh("Mesh_Headset_Band", "torus", (0, 0, head_z + 0.06), (0.16, 0.16, 0.012), mats["metal_dark"], (0, math.pi/2, 0))
            headset_mic = create_primitive_mesh("Mesh_Headset_Mic", "cylinder", (-0.15, 0.06, head_z - 0.03), (0.008, 0.008, 0.10), mats["accent"], (math.pi/3, 0, -math.pi/6))
            created_objects.extend([hair, headset_band, headset_mic])

        else:
            hair = create_primitive_mesh("Mesh_Hair", "sphere", (0, -0.02, head_z + 0.10), (0.15, 0.14, 0.10), mats["hair"])
            created_objects.append(hair)

    # 2. NECK
    neck = create_primitive_mesh("Mesh_Neck", "cylinder", (0, 0, 1.50), (0.055, 0.055, 0.10), mats["skin"])
    created_objects.append(neck)

    # 3. TORSO & OUTFIT
    torso = create_primitive_mesh("Mesh_Torso", "cylinder", (0, 0, 1.25), (0.18, 0.13, 0.32), mats["coat"])
    created_objects.append(torso)

    if archetype == "scientist":
        # Open Lab Coat tails down to upper legs
        coat_tails = create_primitive_mesh("Mesh_Coat_Tails", "cylinder", (0, 0, 0.95), (0.21, 0.15, 0.30), mats["coat"])
        badge = create_primitive_mesh("Mesh_Badge", "cube", (0.09, 0.135, 1.30), (0.03, 0.005, 0.04), mats["accent"])
        created_objects.extend([coat_tails, badge])

    elif archetype in ["general", "analyst"]:
        # Tie
        tie = create_primitive_mesh("Mesh_Tie", "cube", (0, 0.135, 1.28), (0.035, 0.008, 0.22), mats.get("tie", mats["coat"]))
        created_objects.append(tie)

    # Pelvis / Hips
    hips = create_primitive_mesh("Mesh_Hips", "sphere", (0, 0, 0.95), (0.17, 0.13, 0.12), mats["pants"])
    created_objects.append(hips)

    # 4. ARMS & HANDS
    for side, x_sign, s_name in [("left", -1, "L"), ("right", 1, "R")]:
        shoulder_pos = (x_sign * 0.22, 0, 1.45)
        elbow_pos = (x_sign * 0.28, 0, 1.18)
        wrist_pos = (x_sign * 0.32, 0, 0.92)

        # Upper arm
        mid_upper = ((shoulder_pos[0] + elbow_pos[0])/2, 0, (shoulder_pos[1] + elbow_pos[2])/2)
        upper_arm = create_primitive_mesh(f"Mesh_UpperArm_{s_name}", "cylinder",
                                          (x_sign * 0.25, 0, 1.31), (0.055, 0.055, 0.26), mats["coat"])

        # Forearm
        forearm = create_primitive_mesh(f"Mesh_ForeArm_{s_name}", "cylinder",
                                        (x_sign * 0.30, 0, 1.05), (0.048, 0.048, 0.24), mats["coat"])

        # Hand (Cute rounded cartoon mitten hand)
        hand = create_primitive_mesh(f"Mesh_Hand_{s_name}", "sphere",
                                     (x_sign * 0.33, 0, 0.88), (0.045, 0.035, 0.055), mats["skin"])
        thumb = create_primitive_mesh(f"Mesh_Thumb_{s_name}", "sphere",
                                      (x_sign * 0.31, 0.03, 0.90), (0.02, 0.02, 0.025), mats["skin"])

        created_objects.extend([upper_arm, forearm, hand, thumb])

    # 5. LEGS & SHOES
    for side, x_sign, s_name in [("left", -1, "L"), ("right", 1, "R")]:
        hip_x = x_sign * 0.11
        # Thigh
        thigh = create_primitive_mesh(f"Mesh_Thigh_{s_name}", "cylinder",
                                      (hip_x, 0, 0.70), (0.065, 0.065, 0.36), mats["pants"])
        # Shin / Calf
        shin = create_primitive_mesh(f"Mesh_Shin_{s_name}", "cylinder",
                                     (hip_x, 0, 0.31), (0.055, 0.055, 0.36), mats["pants"])
        # Shoe
        shoe = create_primitive_mesh(f"Mesh_Shoe_{s_name}", "cube",
                                     (hip_x, 0.05, 0.06), (0.07, 0.18, 0.08), mats["shoes"])

        created_objects.extend([thigh, shin, shoe])

    return created_objects


# ==============================================================================
# 5. SMPL-22 ARMATURE & CONTROL RIG
# ==============================================================================

def create_smpl22_armature(character_objects):
    # Deselect all
    bpy.ops.object.select_all(action='DESELECT')

    # Create Armature
    arm_data = bpy.data.armatures.new("SMPL22_ArmatureData")
    arm_obj = bpy.data.objects.new("SMPL22_Armature", arm_data)
    bpy.context.collection.objects.link(arm_obj)
    bpy.context.view_layer.objects.active = arm_obj
    arm_obj.select_set(True)

    # Edit mode to create bones
    bpy.ops.object.mode_set(mode='EDIT')
    edit_bones = arm_data.edit_bones

    created_bones = {}
    for bone_name, parent_name, head_idx, tail_idx, extra_offset in BONE_DEFINITIONS:
        b = edit_bones.new(bone_name)
        head_pos = Vector(REST_JOINTS[head_idx][1])
        b.head = head_pos

        if tail_idx is not None:
            tail_pos = Vector(REST_JOINTS[tail_idx][1])
        else:
            tail_pos = head_pos + Vector(extra_offset)

        # Minimum bone length guard
        if (tail_pos - head_pos).length < 0.01:
            tail_pos = head_pos + Vector((0, 0, 0.05))

        b.tail = tail_pos
        created_bones[bone_name] = b

    # Set parents
    for bone_name, parent_name, _, _, _ in BONE_DEFINITIONS:
        if parent_name and parent_name in created_bones:
            created_bones[bone_name].parent = created_bones[parent_name]

    bpy.ops.object.mode_set(mode='OBJECT')

    # Create 22 Tracking Empties for direct ARDY joint driving
    empties = {}
    empty_coll = bpy.data.collections.new("ARDY_Joint_Targets")
    bpy.context.scene.collection.children.link(empty_coll)

    for idx, (j_name, j_pos) in REST_JOINTS.items():
        emp = bpy.data.objects.new(f"Target_Joint_{idx:02d}_{j_name}", None)
        emp.empty_display_type = 'SPHERE'
        emp.empty_display_size = 0.03
        emp.location = Vector(j_pos)
        empty_coll.objects.link(emp)
        empties[idx] = emp

    # Set up Pose Mode Constraints (Damped Track & Copy Location)
    bpy.context.view_layer.objects.active = arm_obj
    bpy.ops.object.mode_set(mode='POSE')
    pose_bones = arm_obj.pose.bones

    # Pelvis root copies position of joint 0
    c_loc = pose_bones["pelvis"].constraints.new(type='COPY_LOCATION')
    c_loc.target = empties[0]
    c_loc.use_offset = False

    # Track constraints for bones to their child joint
    for bone_name, _, head_idx, tail_idx, _ in BONE_DEFINITIONS:
        if bone_name in pose_bones and tail_idx is not None and tail_idx in empties:
            c_track = pose_bones[bone_name].constraints.new(type='DAMPED_TRACK')
            c_track.target = empties[tail_idx]
            c_track.track_axis = 'TRACK_Y'

    bpy.ops.object.mode_set(mode='OBJECT')

    # Parent character meshes to armature
    # Join all body pieces into a unified single mesh for clean skinning
    bpy.ops.object.select_all(action='DESELECT')
    for obj in character_objects:
        obj.select_set(True)

    bpy.context.view_layer.objects.active = character_objects[0]
    bpy.ops.object.join()
    unified_mesh = bpy.context.active_object
    unified_mesh.name = "Character_Mesh"

    # Parent with Automatic Weights
    unified_mesh.select_set(True)
    arm_obj.select_set(True)
    bpy.context.view_layer.objects.active = arm_obj
    bpy.ops.object.parent_set(type='ARMATURE_AUTO')

    return arm_obj, unified_mesh, empties


# ==============================================================================
# 6. STUDIO LIGHTING & PREVIEW CAMERA
# ==============================================================================

def setup_studio_environment(preview_path: str):
    scene = bpy.context.scene
    scene.render.engine = 'BLENDER_EEVEE'
    scene.render.film_transparent = True
    scene.render.resolution_x = 1080
    scene.render.resolution_y = 1080

    # Camera (Cinematic Medium Close-Up)
    cam_data = bpy.data.cameras.new("StudioCamera")
    cam_data.lens = 65.0 # Flattering portrait focal length
    cam_obj = bpy.data.objects.new("StudioCamera", cam_data)
    cam_obj.location = (0.0, 2.2, 1.45)
    cam_obj.rotation_euler = (math.radians(93), math.radians(0), math.radians(180))
    bpy.context.collection.objects.link(cam_obj)
    scene.camera = cam_obj

    # 3-Point Studio Lighting
    # 1. Key Light (Soft Warm)
    key_light_data = bpy.data.lights.new("KeyLight", type='AREA')
    key_light_data.energy = 450.0
    key_light_data.size = 1.2
    key_light_data.color = (1.0, 0.95, 0.90)
    key_light = bpy.data.objects.new("KeyLight", key_light_data)
    key_light.location = (-1.2, 1.8, 2.2)
    key_light.rotation_euler = (math.radians(45), math.radians(-25), math.radians(-35))
    bpy.context.collection.objects.link(key_light)

    # 2. Fill Light (Soft Cool)
    fill_light_data = bpy.data.lights.new("FillLight", type='AREA')
    fill_light_data.energy = 180.0
    fill_light_data.size = 1.5
    fill_light_data.color = (0.85, 0.92, 1.0)
    fill_light = bpy.data.objects.new("FillLight", fill_light_data)
    fill_light.location = (1.4, 1.6, 1.7)
    fill_light.rotation_euler = (math.radians(35), math.radians(20), math.radians(40))
    bpy.context.collection.objects.link(fill_light)

    # 3. Rim / Hair Light (Crisp Accent)
    rim_light_data = bpy.data.lights.new("RimLight", type='POINT')
    rim_light_data.energy = 500.0
    rim_light_data.color = (1.0, 1.0, 1.0)
    rim_light = bpy.data.objects.new("RimLight", rim_light_data)
    rim_light.location = (0.0, -1.5, 2.3)
    bpy.context.collection.objects.link(rim_light)

    # Render Preview if requested
    if preview_path:
        os.makedirs(os.path.dirname(os.path.abspath(preview_path)), exist_ok=True)
        scene.render.filepath = preview_path
        bpy.ops.render.render(write_still=True)
        print(f"📸 [Studio] Preview rendered to: {preview_path}")


# ==============================================================================
# 7. MAIN EXECUTION
# ==============================================================================

def main():
    args = parse_args()
    print(f"⚡ [Forge] Starting 3D character generation: archetype={args.archetype}, palette={args.palette}")

    # Reset scene to clean slate
    bpy.ops.wm.read_factory_settings(use_empty=True)

    # 1. Materials
    mats = setup_archetype_materials(args.archetype, args.palette)

    # 2. Geometry
    body_parts = build_character_body(args.archetype, mats)

    # 3. SMPL-22 Armature & Auto-Rig
    arm_obj, mesh_obj, targets = create_smpl22_armature(body_parts)

    # 4. Studio Environment & Preview
    setup_studio_environment(args.out_preview)

    # 5. Save .blend file
    os.makedirs(os.path.dirname(os.path.abspath(args.out_blend)), exist_ok=True)
    bpy.ops.wm.save_as_mainfile(filepath=args.out_blend)
    print(f"✅ [Forge] Bespoke character successfully forged: {args.out_blend}")


if __name__ == "__main__":
    main()
