"""
src/rigging/biomech_human_rig.py
================================
"inasan iskeleti" NotebookLM kaynaklarındaki gerçek insan anatomisi ve
biyomekanik eklem kurallarına göre tasarlanmış Blender 5.0+ İnsan İskeleti
ve Hareket Motoru.

Anatomik Kurallar:
- C0-C1 (Art. atlantooccipitalis, Ellipsoid): "Evet" eğilme (±17°), lateral (±9°)
- C1-C2 (Art. atlantoaxialis, Trochoid Pivot): "Hayır" aksiyel dönüş (±45°)
- Omurga (24 Presakral Omur -> Lumbar / Thoracic / Chest): Kümülatif esneme
- Klavikula (Art. sternoclavicularis, Sellar): Kol kalkınca otomatik 0.35 oranında elevasyon
- Omuz (Art. humeri, Spheroidea): 3 eksenli top-yuva
- Dirsek (Art. humeroulnaris, Ginglymus): Tek eksen bükülme (0°–145°, geriye kırılmaz)
- Ön Kol (Art. radioulnaris, Trochoid): Pronasyon/Supinasyon (±85°) ayrı twist kemiğinde
- El Bileği (Art. radiocarpea, Ellipsoidea): 2 eksenli fleksiyon + deviasyon (şut kırılması)
- Kalça (Art. coxae, Spheroidea) + Diz (Art. genu, Modifiye Ginglymus, 0°–140° + Pole Target)
- Ayak Bileği (Art. talocruralis: 20° dorsal / 36° plantar + Subtalar ±20°) + Foot IK (sıfır ayak kayması)
"""

from __future__ import annotations

import math
from typing import Dict, Optional, Tuple

import bpy
from mathutils import Euler, Vector


def rad(deg: float) -> float:
    return math.radians(deg)


# Not defterinden çıkarılan anatomik eklem limitleri (Local Space, derece)
ANATOMICAL_LIMITS: Dict[str, Tuple[bool, float, float, bool, float, float, bool, float, float]] = {
    "Spine_Lumbar":   (True, -20, 35,  True, -12, 12,  True, -15, 15),
    "Spine_Thoracic": (True, -15, 25,  True, -25, 25,  True, -15, 15),
    "Chest":          (True, -12, 18,  True, -20, 20,  True, -12, 12),
    "Neck_C1C2":      (True, -10, 16,  True, -45, 45,  True, -15, 15),
    "Head_C0C1":      (True, -17, 17,  True, -10, 10,  True,  -9,  9),
    "Clavicle_L":     (True, -15, 30,  True, -30, 30,  True, -10, 45),
    "Clavicle_R":     (True, -15, 30,  True, -30, 30,  True, -45, 10),
    "UpperArm_L":     (True, -175, 175, True, -90, 90,  True, -90, 170),
    "UpperArm_R":     (True, -175, 175, True, -90, 90,  True, -170, 90),
    "Forearm_L":      (True,   0, 145, True,   0,  0,  True,   0,   0),
    "Forearm_R":      (True,   0, 145, True,   0,  0,  True,   0,   0),
    "ForearmTwist_L": (True,   0,   0, True, -85, 85,  True,   0,   0),
    "ForearmTwist_R": (True,   0,   0, True, -85, 85,  True,   0,   0),
    "Hand_L":         (True, -70, 80,  True,   0,  0,  True, -20, 35),
    "Hand_R":         (True, -70, 80,  True,   0,  0,  True, -35, 20),
    "Thigh_L":        (True, -120, 35, True, -45, 45,  True, -25, 45),
    "Thigh_R":        (True, -120, 35, True, -45, 45,  True, -45, 25),
    "Shin_L":         (True,   0, 140, True, -10, 10,  True,   0,   0),
    "Shin_R":         (True,   0, 140, True, -10, 10,  True,   0,   0),
    "Foot_L":         (True, -20, 36,  True, -20, 20,  True, -10, 10),
    "Foot_R":         (True, -20, 36,  True, -20, 20,  True, -10, 10),
}


def _add_bone(
    edit_bones,
    name: str,
    head: Tuple[float, float, float],
    tail: Tuple[float, float, float],
    parent: Optional[str] = None,
    use_connect: bool = False,
    deform: bool = True,
):
    b = edit_bones.new(name)
    b.head = Vector(head)
    b.tail = Vector(tail)
    b.use_deform = deform
    if parent and parent in edit_bones:
        b.parent = edit_bones[parent]
        b.use_connect = use_connect
    return b


def build_biomech_armature(
    name: str = "BiomechPlayer",
    height: float = 1.98,
    location: Tuple[float, float, float] = (0.0, 0.0, 0.0),
):
    """
    "inasan iskeleti" anatomik kurallarıyla tam IK/FK insan iskeleti oluşturur.
    Karakter varsayılan olarak -Y yönüne (kameraya) bakar; Z yukarıdır.
    """
    s = height / 1.80
    arm_data = bpy.data.armatures.new(f"{name}_ArmData")
    arm_obj = bpy.data.objects.new(name, arm_data)
    bpy.context.collection.objects.link(arm_obj)
    arm_obj.location = Vector(location)
    arm_obj.show_in_front = False

    bpy.context.view_layer.objects.active = arm_obj
    bpy.ops.object.mode_set(mode="EDIT")
    eb = arm_data.edit_bones

    # 1. Kök & Ağırlık Merkezi (Root -> Pelvis)
    _add_bone(eb, "Root", (0, 0, 0), (0, -0.25 * s, 0), deform=False)
    _add_bone(eb, "Pelvis", (0, 0, 0.96 * s), (0, 0, 1.08 * s), parent="Root")

    # 2. Omurga & Kraniyoservikal Bölge (C1-C2 Pivot + C0-C1 Ellipsoid)
    _add_bone(eb, "Spine_Lumbar",   (0, 0, 1.08 * s), (0, 0.01 * s, 1.24 * s), parent="Pelvis", use_connect=True)
    _add_bone(eb, "Spine_Thoracic", (0, 0.01 * s, 1.24 * s), (0, 0.02 * s, 1.40 * s), parent="Spine_Lumbar", use_connect=True)
    _add_bone(eb, "Chest",          (0, 0.02 * s, 1.40 * s), (0, 0.01 * s, 1.52 * s), parent="Spine_Thoracic", use_connect=True)
    _add_bone(eb, "Neck_C1C2",      (0, 0.01 * s, 1.52 * s), (0, 0.00, 1.61 * s), parent="Chest", use_connect=True)
    _add_bone(eb, "Head_C0C1",      (0, 0.00, 1.61 * s), (0, -0.01 * s, 1.80 * s), parent="Neck_C1C2", use_connect=True)

    # 3. Sol ve Sağ Üst Ekstremite (Klavikula -> Omuz -> Dirsek -> Ön Kol Twist -> El)
    for side, sign in (("L", 1.0), ("R", -1.0)):
        _add_bone(eb, f"Clavicle_{side}",     (0.03 * sign * s, 0.0, 1.48 * s), (0.19 * sign * s, 0.0, 1.48 * s), parent="Chest")
        _add_bone(eb, f"UpperArm_{side}",     (0.19 * sign * s, 0.0, 1.48 * s), (0.24 * sign * s, 0.02 * s, 1.18 * s), parent=f"Clavicle_{side}", use_connect=True)
        _add_bone(eb, f"Forearm_{side}",      (0.24 * sign * s, 0.02 * s, 1.18 * s), (0.26 * sign * s, -0.02 * s, 1.04 * s), parent=f"UpperArm_{side}", use_connect=True)
        _add_bone(eb, f"ForearmTwist_{side}", (0.26 * sign * s, -0.02 * s, 1.04 * s), (0.27 * sign * s, -0.04 * s, 0.90 * s), parent=f"Forearm_{side}", use_connect=True)
        _add_bone(eb, f"Hand_{side}",         (0.27 * sign * s, -0.04 * s, 0.90 * s), (0.28 * sign * s, -0.06 * s, 0.78 * s), parent=f"ForearmTwist_{side}", use_connect=True)

        # El IK Hedefi + Göğse Bağlı Dirsek Pole Hedefi (Sıçrayınca gövdeyle yükselir)
        _add_bone(eb, f"IK_Hand_{side}",   (0.27 * sign * s, -0.04 * s, 0.90 * s), (0.27 * sign * s, -0.16 * s, 0.90 * s), parent="Root", deform=False)
        _add_bone(eb, f"Pole_Elbow_{side}", (0.34 * sign * s, 0.48 * s, 1.24 * s), (0.34 * sign * s, 0.60 * s, 1.24 * s), parent="Chest", deform=False)

    # 4. Sol ve Sağ Alt Ekstremite (Kalça -> Diz -> Ayak Bileği + Foot IK + Knee Pole)
    for side, sign in (("L", 1.0), ("R", -1.0)):
        hip_x = 0.105 * sign * s
        _add_bone(eb, f"Thigh_{side}", (hip_x, 0.0, 0.94 * s), (hip_x, -0.02 * s, 0.51 * s), parent="Pelvis")
        _add_bone(eb, f"Shin_{side}",  (hip_x, -0.02 * s, 0.51 * s), (hip_x, 0.02 * s, 0.09 * s), parent=f"Thigh_{side}", use_connect=True)
        _add_bone(eb, f"Foot_{side}",  (hip_x, 0.02 * s, 0.09 * s), (hip_x, -0.15 * s, 0.02 * s), parent=f"Shin_{side}", use_connect=True)
        _add_bone(eb, f"Toe_{side}",   (hip_x, -0.15 * s, 0.02 * s), (hip_x, -0.23 * s, 0.02 * s), parent=f"Foot_{side}", use_connect=True)

        # Ayak IK Hedefi (zemine kilitli -> ayak kaymasını sıfırlar) + Diz Pole Hedefi
        _add_bone(eb, f"IK_Foot_{side}",   (hip_x, 0.02 * s, 0.09 * s), (hip_x, -0.15 * s, 0.09 * s), parent="Root", deform=False)
        _add_bone(eb, f"Pole_Knee_{side}", (hip_x, -0.52 * s, 0.51 * s), (hip_x, -0.64 * s, 0.51 * s), parent="Root", deform=False)

    # 5. POSE MODU: Anatomik Eklem Limitleri + IK + Klavikula Birleşik Hareket
    bpy.ops.object.mode_set(mode="POSE")
    pb = arm_obj.pose.bones

    for b in pb:
        b.rotation_mode = "XYZ"

    # A. Anatomik Limitler:
    # - FK kemiklerinde LIMIT_ROTATION constraint
    # - IK zinciri kemiklerinde (UpperArm/Forearm/Thigh/Shin) çözücüyle çakışmayan yerel IK limitleri
    ik_chain_bones = {"UpperArm_L", "UpperArm_R", "Forearm_L", "Forearm_R", "Thigh_L", "Thigh_R", "Shin_L", "Shin_R"}
    for bname, lim in ANATOMICAL_LIMITS.items():
        if bname not in pb:
            continue
        pbone = pb[bname]
        if bname in ik_chain_bones:
            pbone.use_ik_limit_x, pbone.ik_min_x, pbone.ik_max_x = lim[0], rad(lim[1]), rad(lim[2])
            pbone.use_ik_limit_y, pbone.ik_min_y, pbone.ik_max_y = lim[3], rad(lim[4]), rad(lim[5])
            pbone.use_ik_limit_z, pbone.ik_min_z, pbone.ik_max_z = lim[6], rad(lim[7]), rad(lim[8])
            # Dirsek ve diz menteşe eklemlerinde yan/dönüş eksenlerini kilitle (Ginglymus)
            if bname.startswith("Forearm_") or bname.startswith("Shin_"):
                pbone.lock_ik_y = True
                pbone.lock_ik_z = True
        else:
            con = pbone.constraints.new("LIMIT_ROTATION")
            con.owner_space = "LOCAL"
            con.use_transform_limit = True
            con.use_limit_x, con.min_x, con.max_x = lim[0], rad(lim[1]), rad(lim[2])
            con.use_limit_y, con.min_y, con.max_y = lim[3], rad(lim[4]), rad(lim[5])
            con.use_limit_z, con.min_z, con.max_z = lim[6], rad(lim[7]), rad(lim[8])

    # B. Bacak Foot IK + Diz Pole Target (Ayak kaymasını sıfırlar)
    for side in ("L", "R"):
        shin = pb[f"Shin_{side}"]
        ik = shin.constraints.new("IK")
        ik.name = f"Foot_IK_{side}"
        ik.target = arm_obj
        ik.subtarget = f"IK_Foot_{side}"
        ik.pole_target = arm_obj
        ik.pole_subtarget = f"Pole_Knee_{side}"
        ik.pole_angle = rad(-90.0)
        ik.chain_count = 2

        # Ayak tabanının IK hedefinin dönüşünü takip etmesi
        foot_rot = pb[f"Foot_{side}"].constraints.new("COPY_ROTATION")
        foot_rot.target = arm_obj
        foot_rot.subtarget = f"IK_Foot_{side}"
        foot_rot.target_space = "WORLD"
        foot_rot.owner_space = "WORLD"
        foot_rot.influence = 0.85

        # El IK (2 kemikli standart UpperArm->Forearm zinciri; çevrimsel bağımlılık yok)
        fa = pb[f"Forearm_{side}"]
        hand_ik = fa.constraints.new("IK")
        hand_ik.name = f"Hand_IK_{side}"
        hand_ik.target = arm_obj
        hand_ik.subtarget = f"IK_Hand_{side}"
        hand_ik.pole_target = arm_obj
        hand_ik.pole_subtarget = f"Pole_Elbow_{side}"
        hand_ik.pole_angle = rad(180.0 if side == "L" else 0.0)
        hand_ik.chain_count = 2
        hand_ik.influence = 1.0

        # Klavikula omuz yükselişini çevrimsel döngü olmadan IK_Hand hedefinden (kardeş kemik) alır
        clav_con = pb[f"Clavicle_{side}"].constraints.new("DAMPED_TRACK")
        clav_con.target = arm_obj
        clav_con.subtarget = f"IK_Hand_{side}"
        clav_con.track_axis = "TRACK_Y"
        clav_con.influence = 0.18

    bpy.ops.object.mode_set(mode="OBJECT")
    return arm_obj


def attach_athletic_basketball_body(
    arm_obj,
    jersey_hex: str = "#552583",
    trim_hex: str = "#FDB927",
    skin_hex: str = "#6B4226",
    shoe_hex: str = "#FFFFFF",
    height: float = 1.98,
):
    """
    Biyomekanik iskeletin kemiklerine birebir bağlı, temiz ve atletik
    basketbolcu vücut segmentleri (forma, şort, baş, kol/bacak kas formu, ayakkabı) ekler.
    """
    s = height / 1.80

    def _mat(mname, hex_col, rough=0.45, metal=0.0):
        if mname in bpy.data.materials:
            return bpy.data.materials[mname]
        m = bpy.data.materials.new(mname)
        m.use_nodes = True
        bsdf = m.node_tree.nodes.get("Principled BSDF")
        h = hex_col.lstrip("#")
        r, g, b = [int(h[i:i + 2], 16) / 255.0 for i in (0, 2, 4)]
        # sRGB -> Linear
        lin = lambda c: ((c + 0.055) / 1.055) ** 2.4 if c > 0.04045 else c / 12.92
        bsdf.inputs["Base Color"].default_value = (lin(r), lin(g), lin(b), 1.0)
        bsdf.inputs["Roughness"].default_value = rough
        bsdf.inputs["Metallic"].default_value = metal
        return m

    m_jersey = _mat(f"{arm_obj.name}_Jersey", jersey_hex, rough=0.55)
    m_trim   = _mat(f"{arm_obj.name}_Trim", trim_hex, rough=0.42)
    m_skin   = _mat(f"{arm_obj.name}_Skin", skin_hex, rough=0.48)
    m_shoe   = _mat(f"{arm_obj.name}_Shoe", shoe_hex, rough=0.35)
    m_hair   = _mat(f"{arm_obj.name}_Hair", "#181412", rough=0.72)

    def _bind_part(part_name, bone_name, prim, scale_xyz, offset_local=(0, 0, 0), mat=None):
        if prim == "sphere":
            bpy.ops.mesh.primitive_uv_sphere_add(segments=24, ring_count=16, radius=1.0, location=(0, 0, 0))
        elif prim == "cyl":
            bpy.ops.mesh.primitive_cylinder_add(vertices=20, radius=1.0, depth=1.0, location=(0, 0, 0))
        else:
            bpy.ops.mesh.primitive_cube_add(size=1.0, location=(0, 0, 0))
        obj = bpy.context.active_object
        obj.name = f"{arm_obj.name}_{part_name}"
        obj.scale = Vector(scale_xyz)
        bpy.ops.object.shade_smooth()
        if mat:
            obj.data.materials.append(mat)

        # Doğrudan kemiğe bağla (BONE parenting -> sıfır deformasyon yırtılması, kesin eklem hizası)
        obj.parent = arm_obj
        obj.parent_type = "BONE"
        obj.parent_bone = bone_name
        # Blender silindirleri Z ekseninde oluşur; kemik ekseni Y olduğundan silindiri +Y boyunca hizala
        if prim == "cyl":
            obj.rotation_euler = Euler((math.pi / 2.0, 0.0, 0.0), "XYZ")
        # Blender BONE parent orijini kemiğin tail noktasıdır; orta noktaya çekmek için -bone_len/2 kullan
        b_len = arm_obj.data.bones[bone_name].length
        obj.location = Vector((offset_local[0], offset_local[1] - b_len * 0.5, offset_local[2]))
        return obj

    # Gövde, Şort (Bel + Diz Kapağı Altına İnen Bol NBA Şortu), Boyun, Baş
    _bind_part("ShortsPelvis", "Pelvis", "cyl", (0.190 * s, 0.155 * s, 0.25 * s), (0, -0.02 * s, 0), m_jersey)
    _bind_part("ShortsWaistTrim", "Pelvis", "cyl", (0.194 * s, 0.158 * s, 0.036 * s), (0, 0.09 * s, 0), m_trim)
    _bind_part("Waist",  "Spine_Lumbar", "cyl", (0.158 * s, 0.124 * s, 0.22 * s), (0, 0, 0), m_jersey)
    _bind_part("Torso",  "Spine_Thoracic", "cyl", (0.182 * s, 0.132 * s, 0.24 * s), (0, 0, 0), m_jersey)
    _bind_part("ChestMesh", "Chest", "sphere", (0.195 * s, 0.16 * s, 0.135 * s), (0, 0, 0), m_jersey)
    _bind_part("JerseyStripe", "Chest", "cyl", (0.198 * s, 0.138 * s, 0.035 * s), (0, 0.02 * s, 0), m_trim)
    _bind_part("NeckMesh", "Neck_C1C2", "cyl", (0.058 * s, 0.058 * s, 0.11 * s), (0, 0, 0), m_skin)
    _bind_part("HeadMesh", "Head_C0C1", "sphere", (0.105 * s, 0.125 * s, 0.115 * s), (0, 0, 0), m_skin)
    _bind_part("Headband", "Head_C0C1", "cyl", (0.108 * s, 0.112 * s, 0.028 * s), (0, 0.035 * s, 0), m_trim)
    _bind_part("HairCap",  "Head_C0C1", "sphere", (0.106 * s, 0.080 * s, 0.112 * s), (0, 0.055 * s, 0.01 * s), m_hair)

    # Kollar & Bacaklar (Diz Kapağı Altına Kadar İnen Bol Basketbol Şortu Paçalarıyla)
    for side in ("L", "R"):
        _bind_part(f"Shoulder_{side}", f"UpperArm_{side}", "sphere", (0.068 * s, 0.072 * s, 0.068 * s), (0, 0.12 * s, 0), m_skin)
        _bind_part(f"UpperArmMesh_{side}", f"UpperArm_{side}", "cyl", (0.052 * s, 0.052 * s, 0.30 * s), (0, 0, 0), m_skin)
        _bind_part(f"ForearmMesh_{side}",  f"Forearm_{side}", "cyl", (0.044 * s, 0.044 * s, 0.16 * s), (0, 0, 0), m_skin)
        _bind_part(f"WristArmMesh_{side}", f"ForearmTwist_{side}", "cyl", (0.038 * s, 0.038 * s, 0.15 * s), (0, 0, 0), m_skin)
        _bind_part(f"HandMesh_{side}",     f"Hand_{side}", "sphere", (0.046 * s, 0.065 * s, 0.028 * s), (0, 0, 0), m_skin)

        # Bol NBA Şortu: Üst bacağı tamamen sarar ve diz kapağının ~7 cm altına kadar iner
        # (Shin kemiği aşağı baktığından -Y diz kapağına/yukarı, +Y ayak bileğine/aşağı gider)
        _bind_part(f"ShortsLeg_{side}",     f"Thigh_{side}", "cyl", (0.114 * s, 0.120 * s, 0.45 * s), (0,  0.01 * s, 0), m_jersey)
        _bind_part(f"ShortsKneeCap_{side}", f"Shin_{side}",  "cyl", (0.110 * s, 0.114 * s, 0.16 * s), (0, -0.150 * s, 0), m_jersey)
        _bind_part(f"ShortsHemTrim_{side}", f"Shin_{side}",  "cyl", (0.113 * s, 0.117 * s, 0.026 * s), (0, -0.072 * s, 0), m_trim)
        # Diz altı bacak (kaval kemiği) + NBA çorabı + ayakkabı
        _bind_part(f"ShinMesh_{side}",  f"Shin_{side}", "cyl", (0.054 * s, 0.054 * s, 0.34 * s), (0,  0.040 * s, 0), m_skin)
        _bind_part(f"SockMesh_{side}",  f"Shin_{side}", "cyl", (0.058 * s, 0.058 * s, 0.13 * s), (0,  0.145 * s, 0), m_shoe)
        _bind_part(f"ShoeMesh_{side}",  f"Foot_{side}", "cube", (0.095 * s, 0.24 * s, 0.085 * s), (0, -0.02 * s, 0), m_shoe)
        _bind_part(f"ShoeSole_{side}",  f"Foot_{side}", "cube", (0.100 * s, 0.25 * s, 0.024 * s), (0, -0.02 * s, -0.038 * s), m_trim)


def keyframe_pose(arm_obj, frame: int, pose_dict: Dict[str, Dict[str, Tuple[float, float, float]]]):
    """Verilen karede kemiklerin dünya-eksenli konum (loc) ve yerel rotasyon keyframe'lerini yazar."""
    pb = arm_obj.pose.bones
    for bname, props in pose_dict.items():
        if bname not in pb:
            continue
        b = pb[bname]
        if "loc" in props:
            # loc (dx, dy, dz) dünya/armature uzayında verilir; kemiğin rest matrisine çevrilir
            rest_rot_inv = arm_obj.data.bones[bname].matrix_local.to_3x3().inverted()
            b.location = rest_rot_inv @ Vector(props["loc"])
            b.keyframe_insert(data_path="location", frame=frame)
        if "rot_deg" in props:
            rx, ry, rz = props["rot_deg"]
            b.rotation_euler = Euler((rad(rx), rad(ry), rad(rz)), "XYZ")
            b.keyframe_insert(data_path="rotation_euler", frame=frame)


def animate_basketball_jumpshot(arm_obj, ball_obj, start_frame: int = 1, height: float = 1.98):
    """
    "Senaryo Yazımı ve Anlatı Yapıları Kılavuzu" animasyon ilkeleriyle
    (Squash & Stretch, Anticipation, Timing/Spacing, Temporal Stretching Hang-Time, Arcs)
    tam biyomekanik Top Sürme (Sekme) + Sıçrayarak Şut + Pota Sonrası Sekme sekansı (144 kare / 24fps = 6.0 sn):
    1. Kare 1-34   : İki ritmik sert top sürme (dribble) -> top parkeye çarpar, squash & stretch ile seker
    2. Kare 35-54  : Anticipation (Derin çökme & yüklenme, Foot IK zemine kilitli)
    3. Kare 55-90  : Patlayıcı sıçrayış + Zirvede zamansal genişleme (hang-time) + Kuğu boynu bilek şutu
    4. Kare 91-118 : Parabolik şut uçuşu & çemberden temiz geçiş (Swish!) + Yumuşak iniş
    5. Kare 119-144: Topun fileden çıkıp parkeye çarpması ve 2 kez doğal sekmesi (Squash & Stretch)
    """
    s = height / 1.80
    f0 = start_frame

    # Kare 1: Dribble #1 Başlangıcı (Sağ el topu yukarıda kontrol eder)
    keyframe_pose(arm_obj, f0, {
        "Pelvis":         {"loc": (0.0, 0.0, -0.10 * s), "rot_deg": (10, 0, 0)},
        "Spine_Lumbar":   {"rot_deg": (8, 0, 0)},
        "Spine_Thoracic": {"rot_deg": (6, 0, 0)},
        "Head_C0C1":      {"rot_deg": (-10, 0, 0)},
        "IK_Foot_L":      {"loc": (0.06 * s, -0.08 * s, 0.0), "rot_deg": (0, 0, 0)},
        "IK_Foot_R":      {"loc": (-0.06 * s, 0.06 * s, 0.0), "rot_deg": (0, 0, 0)},
        "IK_Hand_R":      {"loc": (-0.18 * s, -0.34 * s, 0.22 * s)},
        "IK_Hand_L":      {"loc": (0.14 * s, -0.22 * s, 0.20 * s)},
        "Hand_R":         {"rot_deg": (20, 0, 0)},
    })

    # Kare 9: Dribble #1 İtiş (Sağ el aşağı itti, gövde hafif çöktü)
    keyframe_pose(arm_obj, f0 + 8, {
        "Pelvis":         {"loc": (0.0, 0.01 * s, -0.16 * s), "rot_deg": (14, 0, 0)},
        "Spine_Lumbar":   {"rot_deg": (10, 0, 0)},
        "Spine_Thoracic": {"rot_deg": (8, 0, 0)},
        "Head_C0C1":      {"rot_deg": (-12, 0, 0)},
        "IK_Foot_L":      {"loc": (0.06 * s, -0.08 * s, 0.0), "rot_deg": (0, 0, 0)},
        "IK_Foot_R":      {"loc": (-0.06 * s, 0.06 * s, 0.0), "rot_deg": (0, 0, 0)},
        "IK_Hand_R":      {"loc": (-0.19 * s, -0.38 * s, -0.10 * s)},
        "IK_Hand_L":      {"loc": (0.14 * s, -0.24 * s, 0.16 * s)},
        "Hand_R":         {"rot_deg": (45, 0, 0)},
    })

    # Kare 17: Dribble #1 Dönüş (Top eline geri sekti)
    keyframe_pose(arm_obj, f0 + 16, {
        "Pelvis":         {"loc": (0.0, 0.0, -0.10 * s), "rot_deg": (10, 0, 0)},
        "Spine_Lumbar":   {"rot_deg": (8, 0, 0)},
        "Spine_Thoracic": {"rot_deg": (6, 0, 0)},
        "Head_C0C1":      {"rot_deg": (-10, 0, 0)},
        "IK_Foot_L":      {"loc": (0.06 * s, -0.08 * s, 0.0), "rot_deg": (0, 0, 0)},
        "IK_Foot_R":      {"loc": (-0.06 * s, 0.06 * s, 0.0), "rot_deg": (0, 0, 0)},
        "IK_Hand_R":      {"loc": (-0.17 * s, -0.34 * s, 0.24 * s)},
        "IK_Hand_L":      {"loc": (0.12 * s, -0.24 * s, 0.22 * s)},
        "Hand_R":         {"rot_deg": (12, 0, 0)},
    })

    # Kare 25: Dribble #2 Sert İtiş (Şut öncesi ritmik güç sekmesi)
    keyframe_pose(arm_obj, f0 + 24, {
        "Pelvis":         {"loc": (0.0, 0.02 * s, -0.18 * s), "rot_deg": (16, 0, 0)},
        "Spine_Lumbar":   {"rot_deg": (11, 0, 0)},
        "Spine_Thoracic": {"rot_deg": (8, 0, 0)},
        "Head_C0C1":      {"rot_deg": (-13, 0, 0)},
        "IK_Foot_L":      {"loc": (0.06 * s, -0.08 * s, 0.0), "rot_deg": (0, 0, 0)},
        "IK_Foot_R":      {"loc": (-0.06 * s, 0.06 * s, 0.0), "rot_deg": (0, 0, 0)},
        "IK_Hand_R":      {"loc": (-0.16 * s, -0.38 * s, -0.12 * s)},
        "IK_Hand_L":      {"loc": (0.10 * s, -0.28 * s, 0.16 * s)},
        "Hand_R":         {"rot_deg": (48, 0, 0)},
    })

    # Kare 35: İki Elle Topu Kavrama (Dribble'dan iki elli şut tutuşuna geçiş)
    keyframe_pose(arm_obj, f0 + 34, {
        "Pelvis":         {"loc": (0.0, 0.02 * s, -0.18 * s), "rot_deg": (14, 0, 0)},
        "Spine_Lumbar":   {"rot_deg": (9, 0, 0)},
        "Spine_Thoracic": {"rot_deg": (7, 0, 0)},
        "Head_C0C1":      {"rot_deg": (-13, 0, 0)},
        "IK_Foot_L":      {"loc": (0.06 * s, -0.08 * s, 0.0), "rot_deg": (0, 0, 0)},
        "IK_Foot_R":      {"loc": (-0.06 * s, 0.06 * s, 0.0), "rot_deg": (0, 0, 0)},
        "IK_Hand_L":      {"loc": (-0.17 * s, -0.32 * s, 0.20 * s)},
        "IK_Hand_R":      {"loc": (0.17 * s, -0.32 * s, 0.20 * s)},
        "Hand_L":         {"rot_deg": (-18, 0, 0)},
        "Hand_R":         {"rot_deg": (-18, 0, 0)},
    })

    # Kare 44: Anticipation — İki Elle Topu Sıkıca Tutarak Derin Yaylanma (Ayaklar parkeye çivili!)
    keyframe_pose(arm_obj, f0 + 43, {
        "Pelvis":         {"loc": (0.0, 0.04 * s, -0.28 * s), "rot_deg": (19, 0, 0)},
        "Spine_Lumbar":   {"rot_deg": (10, 0, 0)},
        "Spine_Thoracic": {"rot_deg": (8, 0, 0)},
        "Head_C0C1":      {"rot_deg": (-16, 0, 0)},
        "IK_Foot_L":      {"loc": (0.06 * s, -0.08 * s, 0.0), "rot_deg": (0, 0, 0)},
        "IK_Foot_R":      {"loc": (-0.06 * s, 0.06 * s, 0.0), "rot_deg": (0, 0, 0)},
        "IK_Hand_L":      {"loc": (-0.17 * s, -0.34 * s, 0.14 * s)},
        "IK_Hand_R":      {"loc": (0.17 * s, -0.34 * s, 0.14 * s)},
        "Hand_L":         {"rot_deg": (-28, 0, 0)},
        "Hand_R":         {"rot_deg": (-28, 0, 0)},
    })

    # Kare 70: Patlayıcı Yükseliş & İki Elli Set Point (İki el topun sağ ve sol yanında simetrik)
    keyframe_pose(arm_obj, f0 + 69, {
        "Pelvis":         {"loc": (0.0, -0.10 * s, 0.54 * s), "rot_deg": (-4, 0, 0)},
        "Spine_Lumbar":   {"rot_deg": (-4, 0, 0)},
        "Spine_Thoracic": {"rot_deg": (-4, 0, 0)},
        "Head_C0C1":      {"rot_deg": (-12, 0, 0)},
        "IK_Foot_L":      {"loc": (0.05 * s, -0.12 * s, 0.46 * s), "rot_deg": (24, 0, 0)},
        "IK_Foot_R":      {"loc": (-0.05 * s, 0.02 * s, 0.48 * s), "rot_deg": (26, 0, 0)},
        "IK_Hand_L":      {"loc": (-0.17 * s, -0.26 * s, 1.44 * s)},
        "IK_Hand_R":      {"loc": (0.17 * s, -0.26 * s, 1.44 * s)},
        "Hand_L":         {"rot_deg": (-48, 0, 0)},
        "Hand_R":         {"rot_deg": (-48, 0, 0)},
    })

    # Kare 84: Zirvede Zamansal Genişleme (Hang-Time) + İki Elli Şut Bırakma & Çift Bilek Follow-Through
    keyframe_pose(arm_obj, f0 + 83, {
        "Pelvis":         {"loc": (0.0, -0.16 * s, 0.64 * s), "rot_deg": (-6, 0, 0)},
        "Spine_Lumbar":   {"rot_deg": (-5, 0, 0)},
        "Spine_Thoracic": {"rot_deg": (-3, 0, 0)},
        "Head_C0C1":      {"rot_deg": (-14, 0, 0)},
        "IK_Foot_L":      {"loc": (0.06 * s, -0.18 * s, 0.56 * s), "rot_deg": (32, 0, 0)},
        "IK_Foot_R":      {"loc": (-0.06 * s, -0.02 * s, 0.58 * s), "rot_deg": (34, 0, 0)},
        "IK_Hand_L":      {"loc": (-0.17 * s, -0.38 * s, 1.72 * s)},
        "IK_Hand_R":      {"loc": (0.17 * s, -0.38 * s, 1.72 * s)},
        "Hand_L":         {"rot_deg": (58, 0, 0)},
        "Hand_R":         {"rot_deg": (58, 0, 0)},
    })

    # Kare 112: Parkeye Yumuşak İniş (İki el birlikte şut bitirişini korur)
    keyframe_pose(arm_obj, f0 + 111, {
        "Pelvis":         {"loc": (0.0, -0.22 * s, -0.20 * s), "rot_deg": (13, 0, 0)},
        "Spine_Lumbar":   {"rot_deg": (8, 0, 0)},
        "Spine_Thoracic": {"rot_deg": (5, 0, 0)},
        "Head_C0C1":      {"rot_deg": (-10, 0, 0)},
        "IK_Foot_L":      {"loc": (0.06 * s, -0.24 * s, 0.0), "rot_deg": (0, 0, 0)},
        "IK_Foot_R":      {"loc": (-0.06 * s, -0.14 * s, 0.0), "rot_deg": (0, 0, 0)},
        "IK_Hand_L":      {"loc": (-0.15 * s, -0.32 * s, 1.15 * s)},
        "IK_Hand_R":      {"loc": (0.15 * s, -0.32 * s, 1.15 * s)},
        "Hand_L":         {"rot_deg": (42, 0, 0)},
        "Hand_R":         {"rot_deg": (42, 0, 0)},
    })

    # Kare 144: Doğal Duruşa Dönüş (Topun sekmesini izler)
    keyframe_pose(arm_obj, f0 + 143, {
        "Pelvis":         {"loc": (0.0, -0.22 * s, -0.04 * s), "rot_deg": (4, 0, 0)},
        "Spine_Lumbar":   {"rot_deg": (2, 0, 0)},
        "Spine_Thoracic": {"rot_deg": (2, 0, 0)},
        "Head_C0C1":      {"rot_deg": (-6, 0, 0)},
        "IK_Foot_L":      {"loc": (0.06 * s, -0.24 * s, 0.0), "rot_deg": (0, 0, 0)},
        "IK_Foot_R":      {"loc": (-0.06 * s, -0.14 * s, 0.0), "rot_deg": (0, 0, 0)},
        "IK_Hand_L":      {"loc": (-0.06 * s, -0.18 * s, 0.45 * s)},
        "IK_Hand_R":      {"loc": (0.06 * s, -0.18 * s, 0.45 * s)},
        "Hand_L":         {"rot_deg": (0, 0, 0)},
        "Hand_R":         {"rot_deg": (0, 0, 0)},
    })

    # BASKETBOL TOPU: Dribble Sekmeleri + Squash & Stretch + Parabolik Şut + Pota Sonrası Parke Sekmeleri
    if ball_obj is not None:
        base = arm_obj.location
        # (frame, world_loc, scale_xyz_squash_stretch, spin_x_deg)
        ball_keys = [
            # Dribble #1 (Kare 1 -> 17)
            (f0,       Vector((base.x - 0.34 * s, base.y - 0.38 * s, 1.02 * s)), (1.00, 1.00, 1.00),    0.0),
            (f0 + 5,   Vector((base.x - 0.35 * s, base.y - 0.40 * s, 0.48)),     (0.93, 0.93, 1.14),   60.0),
            (f0 + 9,   Vector((base.x - 0.35 * s, base.y - 0.40 * s, 0.10)),     (1.16, 1.16, 0.74),  110.0),  # Parkeye çarpma (Squash!)
            (f0 + 12,  Vector((base.x - 0.34 * s, base.y - 0.39 * s, 0.62)),     (0.92, 0.92, 1.16),  165.0),  # Yukarı fırlama (Stretch!)
            (f0 + 16,  Vector((base.x - 0.32 * s, base.y - 0.38 * s, 1.04 * s)), (1.00, 1.00, 1.00),  220.0),
            # Dribble #2 (Kare 17 -> 34)
            (f0 + 21,  Vector((base.x - 0.31 * s, base.y - 0.40 * s, 0.48)),     (0.93, 0.93, 1.14),  290.0),
            (f0 + 25,  Vector((base.x - 0.30 * s, base.y - 0.40 * s, 0.10)),     (1.17, 1.17, 0.73),  350.0),  # 2. Parkeye çarpma (Squash!)
            (f0 + 29,  Vector((base.x - 0.18 * s, base.y - 0.38 * s, 0.68)),     (0.92, 0.92, 1.15),  415.0),  # Yukarı sekme (Stretch!)
            # İki Elle Topu Toplama & Şut Yükselişi (Kare 34 -> 84)
            (f0 + 34,  Vector((base.x - 0.04 * s, base.y - 0.36 * s, 1.10 * s)), (1.00, 1.00, 1.00),  460.0),
            (f0 + 43,  Vector((base.x,            base.y - 0.38 * s, 1.04 * s)), (1.00, 1.00, 1.00),  490.0),
            (f0 + 69,  Vector((base.x,            base.y - 0.28 * s, 2.34 * s)), (1.00, 1.00, 1.00),  560.0),
            (f0 + 83,  Vector((base.x,            base.y - 0.44 * s, 2.68 * s)), (0.96, 0.96, 1.08),  660.0),  # Şut bırakma anı
            # Parabolik Şut & Çemberden Geçiş (Swish!)
            (f0 + 98,  Vector((base.x,            base.y - 2.60,     4.52)),     (1.00, 1.00, 1.00), 1080.0),
            (f0 + 111, Vector((0.0,              -5.65,              3.22)),     (1.00, 1.00, 1.00), 1460.0),  # Çember girişi
            (f0 + 117, Vector((0.0,              -5.65,              2.35)),     (0.94, 0.94, 1.12), 1600.0),  # Fileden çıkış
            # Pota Altında Parkede 2 Kez Gerçekçi Sekme (Kare 125 -> 144)
            (f0 + 125, Vector((0.0,              -5.58,              0.10)),     (1.18, 1.18, 0.72), 1740.0),  # 1. Pota altı çarpma (Squash!)
            (f0 + 128, Vector((0.0,              -5.52,              0.82)),     (0.92, 0.92, 1.16), 1820.0),  # Yükseliş (Stretch!)
            (f0 + 133, Vector((0.0,              -5.44,              1.52)),     (1.00, 1.00, 1.00), 1920.0),  # 1. Sekme zirvesi
            (f0 + 140, Vector((0.0,              -5.34,              0.10)),     (1.11, 1.11, 0.81), 2040.0),  # 2. Parkeye çarpma (Squash!)
            (f0 + 143, Vector((0.0,              -5.28,              0.64)),     (0.95, 0.95, 1.10), 2110.0),  # 2. Sekme çıkışı
        ]
        for fr, loc, sc, spin_deg in ball_keys:
            ball_obj.location = loc
            ball_obj.keyframe_insert(data_path="location", frame=fr)
            ball_obj.scale = Vector(sc)
            ball_obj.keyframe_insert(data_path="scale", frame=fr)
            ball_obj.rotation_euler = Euler((rad(spin_deg), 0.0, 0.0), "XYZ")
            ball_obj.keyframe_insert(data_path="rotation_euler", frame=fr)
