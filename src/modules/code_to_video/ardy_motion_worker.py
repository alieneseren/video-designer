#!/usr/bin/env python3
"""
Standalone Local NVIDIA ARDY-Core Motion Worker (runs inside isolated `.venv_ardy`).
Generates stabilized 30 FPS 27-joint `CoreSkeleton27` motion JSON without Llama-3-8B or HF_TOKEN.
"""

from __future__ import annotations

import argparse
import json
import math
import time
from pathlib import Path
from typing import Any, Dict, List, Optional

import numpy as np
import torch
from scipy.interpolate import PchipInterpolator
from scipy.signal import savgol_filter

from ardy.constraints import Root2DConstraintSet
from ardy.model import load_model
from ardy.motion_rep.tools import length_to_mask
from ardy.tools import seed_everything, to_numpy

try:
    from motion_correction import motion_postprocess as _cpp_mc  # noqa: F401
    from ardy.postprocess import post_process_motion

    HAS_CPP_MOTION_CORRECTION = True
except Exception:
    post_process_motion = None
    HAS_CPP_MOTION_CORRECTION = False

PROJECT_ROOT = Path(__file__).resolve().parents[3]
DEFAULT_WEIGHTS_ROOT = PROJECT_ROOT / "vendor" / "ardy_weights"
MODEL_DIR_NAME = "ARDY-Core-RP-20FPS-Horizon40"
GROUND_Y = 0.045


def ensure_weights(weights_root: Path) -> Path:
    model_dir = weights_root / MODEL_DIR_NAME
    if (model_dir / "config.yaml").exists() and (model_dir / "denoiser.safetensors").exists():
        return weights_root
    from huggingface_hub import snapshot_download

    weights_root.mkdir(parents=True, exist_ok=True)
    snapshot_download(repo_id=f"nvidia/{MODEL_DIR_NAME}", local_dir=str(model_dir))
    return weights_root


def build_preset_choreography(
    skeleton,
    preset: str,
    num_frames: int,
    fps: float,
    device: torch.device,
    waypoints: Optional[List[Dict[str, Any]]] = None,
):
    """Constructs sparse, natural-rhythm Root2D constraints (+ 1.0s warm-up prefix)."""
    key_indices: List[int] = []
    key_xz: List[List[float]] = []
    key_headings: List[float] = []

    def add_seg(f_start: int, f_end: int, step: int, x0: float, z0: float, x1: float, z1: float, h0: float, h1: float, ease_mix: float = 0.2):
        for f in range(f_start, f_end + 1, step):
            u = (f - f_start) / float(max(1, f_end - f_start))
            s = u * u * (3.0 - 2.0 * u)
            p_u = u * (1.0 - ease_mix) + s * ease_mix
            key_indices.append(f)
            key_xz.append([x0 + (x1 - x0) * p_u, z0 + (z1 - z0) * p_u])
            key_headings.append(h0 + (h1 - h0) * s)

    first_heading = 0.0
    if waypoints:
        pts = sorted(waypoints, key=lambda w: float(w.get("t", 0.0)))
        wp0 = pts[0]
        h0 = float(wp0["heading_rad"]) if "heading_rad" in wp0 else math.radians(float(wp0.get("heading_deg", 0.0)))
        first_heading = h0
        key_indices.append(0)
        key_xz.append([float(wp0.get("x", 0.0)), float(wp0.get("z", 0.0))])
        key_headings.append(h0)
        for wp in pts:
            fi = min(num_frames - 1, max(0, int(round((float(wp.get("t", 0.0)) + 1.0) * fps))))
            hi = float(wp["heading_rad"]) if "heading_rad" in wp else math.radians(float(wp.get("heading_deg", 0.0)))
            key_indices.append(fi)
            key_xz.append([float(wp.get("x", 0.0)), float(wp.get("z", 0.0))])
            key_headings.append(hi)
    elif preset == "walk_stop_turn":
        first_heading = math.pi * 0.48
        add_seg(0, 98, 14, -2.20, -0.04, -0.05, 0.02, math.pi * 0.48, math.pi * 0.18, ease_mix=0.15)
        add_seg(112, 168, 14, -0.02, 0.04, 0.04, 0.06, 0.05, -0.05, ease_mix=0.5)
        add_seg(182, max(196, num_frames - 2), 14, 0.08, 0.04, 1.75, -0.02, math.pi * 0.36, math.pi * 0.48, ease_mix=0.2)
    elif preset == "walk_right":
        first_heading = math.pi * 0.5
        add_seg(0, num_frames - 2, 14, -1.80, 0.0, 1.80, 0.0, math.pi * 0.5, math.pi * 0.5, ease_mix=0.05)
    elif preset == "walk_left":
        first_heading = -math.pi * 0.5
        add_seg(0, num_frames - 2, 14, 1.80, 0.0, -1.80, 0.0, -math.pi * 0.5, -math.pi * 0.5, ease_mix=0.05)
    elif preset == "jog_park":
        first_heading = math.pi * 0.5
        add_seg(0, num_frames - 2, 12, -2.40, 0.0, 2.40, 0.0, math.pi * 0.5, math.pi * 0.5, ease_mix=0.05)
    else:  # idle_talk
        first_heading = 0.0
        mid = num_frames // 2
        add_seg(0, mid, 14, -0.04, 0.0, 0.04, 0.03, 0.0, 0.04, ease_mix=0.5)
        add_seg(mid + 14, num_frames - 2, 14, 0.04, 0.03, -0.02, 0.0, 0.04, -0.03, ease_mix=0.5)

    seen = set()
    filt_idx, filt_xz, filt_h = [], [], []
    for fi, xz, hd in zip(key_indices, key_xz, key_headings):
        if fi not in seen and 0 <= fi < num_frames:
            seen.add(fi)
            filt_idx.append(fi)
            filt_xz.append(xz)
            filt_h.append(hd)

    cstr = Root2DConstraintSet(
        skeleton=skeleton,
        frame_indices=torch.tensor(filt_idx, dtype=torch.long),
        root_2d=torch.tensor(filt_xz, dtype=torch.float32, device=device),
        global_root_heading=torch.tensor(filt_h, dtype=torch.float32, device=device),
    )
    return [cstr], first_heading


def _lock_grounded_feet(
    posed: np.ndarray,
    foot_contacts: Optional[np.ndarray],
    joint_names: List[str],
) -> np.ndarray:
    posed = posed.copy()
    t_len = posed.shape[0]
    legs = [
        ("LeftFoot", "LeftToeBase", "LeftLeg", (0, 1)),
        ("RightFoot", "RightToeBase", "RightLeg", (2, 3)),
    ]

    for foot_name, toe_name, knee_name, (c0, c1) in legs:
        f_idx = joint_names.index(foot_name)
        t_idx = joint_names.index(toe_name)
        k_idx = joint_names.index(knee_name)

        foot_y = posed[:, f_idx, 1]
        y_p15 = float(np.percentile(foot_y, 15))
        min_y = float(np.min(foot_y))
        foot_xz = posed[:, f_idx, :][:, [0, 2]]
        horiz_vel = np.linalg.norm(np.diff(foot_xz, prepend=foot_xz[:1], axis=0), axis=1) * 20.0

        low_mask = foot_y < (y_p15 + 0.045)
        still_low = (horiz_vel < 0.12) & (foot_y < 0.14)
        min_band = foot_y < (min_y + 0.025)
        if foot_contacts is not None and foot_contacts.shape[0] == t_len:
            contact_mask = (foot_contacts[:, c0] > 0.5) | (foot_contacts[:, c1] > 0.5)
            grounded = (contact_mask & low_mask) | min_band | still_low
        else:
            grounded = min_band | still_low

        i = 0
        while i < t_len:
            if not grounded[i]:
                i += 1
                continue
            j = i
            while j + 1 < t_len and grounded[j + 1]:
                j += 1
            span_len = j - i + 1
            if span_len >= 2:
                anchor_xz = np.median(posed[i : j + 1, f_idx, :][:, [0, 2]], axis=0)
                for k in range(i, j + 1):
                    w = 0.65 if (span_len >= 4 and (k == i or k == j)) else 1.0
                    cur_xz = posed[k, f_idx, :][[0, 2]]
                    dx, dz = (anchor_xz[0] - cur_xz[0]) * w, (anchor_xz[1] - cur_xz[1]) * w
                    posed[k, f_idx, 0] += dx
                    posed[k, f_idx, 2] += dz
                    posed[k, t_idx, 0] += dx
                    posed[k, t_idx, 2] += dz
                    posed[k, k_idx, 0] += dx * 0.45
                    posed[k, k_idx, 2] += dz * 0.45

                    cur_y = float(posed[k, f_idx, 1])
                    if cur_y > GROUND_Y - 0.015:
                        dy_floor = (GROUND_Y - cur_y) * w
                        posed[k, f_idx, 1] += dy_floor
                        posed[k, t_idx, 1] += dy_floor
                        posed[k, k_idx, 1] += dy_floor * 0.5
            i = j + 1

    return posed


def _stabilize_motion(out: dict, model, constraints: list, trim_warmup: int, num_frames: int, joint_names: List[str]):
    used_cpp_mc = False
    if (
        HAS_CPP_MOTION_CORRECTION
        and post_process_motion is not None
        and "local_rot_mats" in out
        and "root_positions" in out
        and "foot_contacts" in out
    ):
        try:
            pp = post_process_motion(
                out["local_rot_mats"],
                out["root_positions"],
                out["foot_contacts"].float(),
                model.skeleton,
                constraints,
            )
            posed_joints = to_numpy(pp["posed_joints"])[0]
            root_positions = to_numpy(pp["root_positions"])[0]
            used_cpp_mc = True
        except Exception:
            posed_joints = to_numpy(out["posed_joints"])[0]
            root_positions = to_numpy(out["root_positions"])[0]
    else:
        posed_joints = to_numpy(out["posed_joints"])[0]
        root_positions = to_numpy(out["root_positions"])[0]

    if np.isnan(posed_joints).any() or np.isinf(posed_joints).any():
        return None, None, used_cpp_mc

    foot_contacts = to_numpy(out["foot_contacts"])[0] if "foot_contacts" in out else None
    posed_trim = posed_joints[trim_warmup:num_frames].copy()
    root_trim = root_positions[trim_warmup:num_frames].copy()
    fc_trim = foot_contacts[trim_warmup:num_frames].copy() if foot_contacts is not None else None

    if posed_trim.shape[0] >= 7:
        posed_trim = savgol_filter(posed_trim, window_length=7, polyorder=3, axis=0)
        root_trim = savgol_filter(root_trim, window_length=7, polyorder=3, axis=0)

    hips_idx = joint_names.index("Hips")
    head_idx = joint_names.index("Head")
    l_foot_idx = joint_names.index("LeftFoot")
    r_foot_idx = joint_names.index("RightFoot")

    hips_y = posed_trim[:, hips_idx, 1]
    med_hy = float(np.median(hips_y))
    floor_est = float(np.percentile(np.minimum(posed_trim[:, l_foot_idx, 1], posed_trim[:, r_foot_idx, 1]), 10))
    if np.ptp(hips_y) > 0.075:
        target_hy = med_hy + (hips_y - med_hy) * 0.45
        dy_hip = target_hy - hips_y
        denom_y = max(0.3, med_hy - floor_est)
        for j in range(len(joint_names)):
            w_y = np.clip((posed_trim[:, j, 1] - floor_est) / denom_y, 0.0, 1.0)
            posed_trim[:, j, 1] += dy_hip * w_y
        root_trim[:, 1] += dy_hip

    upper_names = [
        "Spine", "Spine1", "Spine2", "Spine3", "Neck", "Head",
        "RightShoulder", "RightArm", "RightForeArm", "RightHand", "RightHandEnd", "RightHandThumb1",
        "LeftShoulder", "LeftArm", "LeftForeArm", "LeftHand", "LeftHandEnd", "LeftHandThumb1",
    ]
    upper_indices = [joint_names.index(n) for n in upper_names if n in joint_names]
    max_lean_soft = math.radians(6.0)

    for i in range(posed_trim.shape[0]):
        dx = posed_trim[i, head_idx, 0] - posed_trim[i, hips_idx, 0]
        dz = posed_trim[i, head_idx, 2] - posed_trim[i, hips_idx, 2]
        dy = max(0.3, float(posed_trim[i, head_idx, 1] - posed_trim[i, hips_idx, 1]))
        dist_xz = math.hypot(dx, dz)
        lean_rad = math.atan2(dist_xz, dy)
        if lean_rad > max_lean_soft and dist_xz > 1e-6:
            target_rad = max_lean_soft + 0.25 * (lean_rad - max_lean_soft)
            target_dist = math.tan(target_rad) * dy
            scale_corr = (target_dist - dist_xz) / dist_xz
            corr_x, corr_z = dx * scale_corr, dz * scale_corr
            hy_i = posed_trim[i, hips_idx, 1]
            for j in upper_indices:
                w_j = max(0.0, min(1.15, float(posed_trim[i, j, 1] - hy_i) / dy))
                posed_trim[i, j, 0] += corr_x * w_j
                posed_trim[i, j, 2] += corr_z * w_j

    floor_ref = float(np.percentile(np.minimum(posed_trim[:, l_foot_idx, 1], posed_trim[:, r_foot_idx, 1]), 10))
    y_shift = GROUND_Y - floor_ref
    posed_trim[:, :, 1] += y_shift
    root_trim[:, 1] += y_shift

    posed_trim = _lock_grounded_feet(posed_trim, fc_trim, joint_names)
    return posed_trim, root_trim, used_cpp_mc


def _score_rollout_30fps(joints_30: np.ndarray, joint_names: List[str], preset: str) -> dict:
    head_idx = joint_names.index("Head")
    hips_idx = joint_names.index("Hips")
    l_hand_idx = joint_names.index("LeftHand")
    r_hand_idx = joint_names.index("RightHand")
    l_foot_idx = joint_names.index("LeftFoot")
    r_foot_idx = joint_names.index("RightFoot")

    hips = joints_30[:, hips_idx]
    head = joints_30[:, head_idx]
    lf = joints_30[:, l_foot_idx]
    rf = joints_30[:, r_foot_idx]

    min_head_y = float(np.min(head[:, 1]))
    min_hips_y = float(np.min(hips[:, 1]))
    hips_y_ptp = float(np.ptp(hips[:, 1]))
    med_hand_y = max(
        float(np.median(joints_30[:, l_hand_idx, 1])),
        float(np.median(joints_30[:, r_hand_idx, 1])),
    )
    foot_lift = float(max(np.ptp(lf[:, 1]), np.ptp(rf[:, 1])))
    foot_asym_m = abs(float(np.percentile(lf[:, 1], 10)) - float(np.percentile(rf[:, 1], 10)))
    arm_swing = float(
        np.ptp(joints_30[:, l_hand_idx, 0] - hips[:, 0])
        + np.ptp(joints_30[:, r_hand_idx, 0] - hips[:, 0])
    )

    lean_deg = np.degrees(
        np.arctan2(np.hypot(head[:, 0] - hips[:, 0], head[:, 2] - hips[:, 2]), np.maximum(0.3, head[:, 1] - hips[:, 1]))
    )
    max_torso_lean_deg = float(np.max(lean_deg))

    lf_vel = np.linalg.norm(np.diff(lf[:, [0, 2]], axis=0), axis=1) * 30.0
    rf_vel = np.linalg.norm(np.diff(rf[:, [0, 2]], axis=0), axis=1) * 30.0
    lf_ground = lf[:-1, 1] < (float(np.min(lf[:, 1])) + 0.025)
    rf_ground = rf[:-1, 1] < (float(np.min(rf[:, 1])) + 0.025)
    p90_vals = []
    if lf_ground.any():
        p90_vals.append(float(np.percentile(lf_vel[lf_ground], 90)))
    if rf_ground.any():
        p90_vals.append(float(np.percentile(rf_vel[rf_ground], 90)))
    foot_slide_p90 = max(p90_vals) if p90_vals else 0.0

    j_acc = np.linalg.norm(np.diff(joints_30, n=2, axis=0), axis=2).mean(axis=1) * 900.0
    max_joint_accel = float(np.max(j_acc)) if len(j_acc) else 0.0

    min_lift_req = 0.01 if preset == "idle_talk" else 0.12
    hard_pass = (
        min_head_y >= 1.46
        and min_hips_y >= 0.80
        and med_hand_y <= 1.15
        and max_torso_lean_deg <= 12.5
        and hips_y_ptp <= 0.11
        and foot_asym_m <= 0.030
        and foot_slide_p90 <= 0.18
        and max_joint_accel <= 11.0
        and foot_lift >= min_lift_req
    )

    score = (
        foot_lift * 2.0
        + arm_swing * 0.8
        + min(min_head_y, 1.65)
        - max_torso_lean_deg * 0.08
        - hips_y_ptp * 8.0
        - foot_slide_p90 * 4.0
        - foot_asym_m * 15.0
        - max(0.0, max_joint_accel - 6.0) * 0.4
    )
    if min_head_y < 1.46:
        score -= (1.46 - min_head_y) * 20.0
    if min_hips_y < 0.80:
        score -= (0.80 - min_hips_y) * 15.0
    if med_hand_y > 1.15:
        score -= (med_hand_y - 1.15) * 20.0
    if max_torso_lean_deg > 12.5:
        score -= (max_torso_lean_deg - 12.5) * 2.0
    if hips_y_ptp > 0.11:
        score -= (hips_y_ptp - 0.11) * 30.0
    if foot_asym_m > 0.030:
        score -= (foot_asym_m - 0.030) * 40.0
    if foot_slide_p90 > 0.18:
        score -= (foot_slide_p90 - 0.18) * 25.0
    if max_joint_accel > 11.0:
        score -= (max_joint_accel - 11.0) * 1.5
    if foot_lift < min_lift_req:
        score -= (min_lift_req - foot_lift) * 15.0

    return {
        "hard_pass": hard_pass,
        "score": round(score, 4),
        "min_head_y": round(min_head_y, 3),
        "min_hips_y": round(min_hips_y, 3),
        "hips_y_ptp": round(hips_y_ptp, 3),
        "med_hand_y": round(med_hand_y, 3),
        "max_torso_lean_deg": round(max_torso_lean_deg, 2),
        "foot_lift": round(foot_lift, 3),
        "foot_asym_m": round(foot_asym_m, 3),
        "foot_slide_p90": round(foot_slide_p90, 3),
        "max_joint_accel": round(max_joint_accel, 2),
        "arm_swing": round(arm_swing, 3),
    }


def resample_to_30fps(posed_20: np.ndarray, root_20: np.ndarray, fps_in: float, fps_out: float = 30.0):
    t_len = posed_20.shape[0]
    dur = (t_len - 1) / fps_in
    t_in = np.linspace(0.0, dur, t_len)
    n_out = int(round(dur * fps_out)) + 1
    t_out = np.linspace(0.0, dur, n_out)

    root_30 = PchipInterpolator(t_in, root_20, axis=0)(t_out)
    joints_30 = PchipInterpolator(t_in, posed_20, axis=0)(t_out)

    win = min(45, len(t_out) if len(t_out) % 2 == 1 else len(t_out) - 1)
    cam_x = savgol_filter(joints_30[:, 0, 0], window_length=win, polyorder=3) if win >= 7 else joints_30[:, 0, 0].copy()
    return t_out, joints_30, root_30, cam_x, dur


def generate_clip(
    preset: str,
    out_path: Path,
    duration_sec: float,
    weights_root: Path,
    waypoints: Optional[List[Dict[str, Any]]] = None,
) -> dict:
    ckpts_root = ensure_weights(weights_root)
    device_str = "cpu"
    device = torch.device(device_str)
    t_load0 = time.time()
    model = load_model("core", device=device_str, text_encoder=False, checkpoints_dir=str(ckpts_root))

    fps = float(model.motion_rep.fps)  # 20.0
    trim_warmup = 20  # 1.0s warm-up
    total_dur = max(3.0, float(duration_sec)) + 1.0
    num_frames = int(round(total_dur * fps))
    joint_names = list(model.skeleton.bone_order_names)

    llm_dim = int(getattr(model.denoiser.model, "llm_shape", (1, 4096))[-1])
    text_feat = torch.zeros((1, 1, llm_dim), dtype=torch.float32, device=device)
    text_pad_mask = torch.zeros((1, 1), dtype=torch.bool, device=device)

    constraints, first_h = build_preset_choreography(model.skeleton, preset, num_frames, fps, device, waypoints=waypoints)
    lengths = torch.tensor([num_frames], dtype=torch.long, device=device)
    pad_mask = length_to_mask(lengths)
    first_heading_angle = torch.tensor([first_h], dtype=torch.float32, device=device)

    observed_motion, motion_mask = model.motion_rep.create_conditions_from_constraints_batched(
        constraints, lengths, to_normalize=True, device=device
    )

    patch = model.num_frames_per_token
    max_window_len = (int(10 * fps) // patch) * patch
    history_frames = ((max_window_len - model.gen_horizon_len) // patch) * patch
    diffusion_steps = int(model.diffusion.num_base_steps)

    seeds = [89, 77, 13, 21, 51, 7, 29, 37, 64]
    best = None

    for seed in seeds:
        seed_everything(seed)
        with torch.no_grad():
            motion = model(
                texts=[""],
                num_frames=num_frames,
                num_denoising_steps=diffusion_steps,
                pad_mask=pad_mask,
                first_heading_angle=first_heading_angle,
                motion_mask=motion_mask,
                observed_motion=observed_motion,
                cfg_weight=(0.0, 2.0),
                text_feat=text_feat,
                text_pad_mask=text_pad_mask,
                crop_history_length=history_frames,
            )
            out = model.motion_rep.inverse(motion, is_normalized=True)

        posed_trim, root_trim, used_cpp_mc = _stabilize_motion(
            out, model, constraints, trim_warmup, num_frames, joint_names
        )
        if posed_trim is None:
            continue

        t_out, joints_30, root_30, cam_x, dur = resample_to_30fps(posed_trim, root_trim, fps, fps_out=30.0)
        metrics = _score_rollout_30fps(joints_30, joint_names, preset)
        cand = {
            "seed": seed,
            "metrics": metrics,
            "t_out": t_out,
            "joints_30": joints_30,
            "root_30": root_30,
            "cam_x": cam_x,
            "dur": dur,
            "used_cpp_mc": used_cpp_mc,
        }
        if best is None or metrics["score"] > best["metrics"]["score"]:
            best = cand
        if metrics["hard_pass"]:
            best = cand
            break

    if best is None:
        raise RuntimeError(f"All ARDY seeds produced NaN/Inf for preset={preset}")

    frames_payload = []
    for i, t in enumerate(best["t_out"]):
        frames_payload.append({
            "t": round(float(t), 4),
            "cam_x": round(float(best["cam_x"][i]), 5),
            "root": [round(float(v), 5) for v in best["root_30"][i]],
            "joints": [[round(float(v), 5) for v in jp] for jp in best["joints_30"][i]],
        })

    m = best["metrics"]
    payload = {
        "source": f"nvidia/{MODEL_DIR_NAME}",
        "preset": preset,
        "device": device_str,
        "elapsed_sec": round(time.time() - t_load0, 2),
        "llama3_loaded": False,
        "motion_correction_cpp": bool(best["used_cpp_mc"]),
        "ground_y": GROUND_Y,
        "fps": 30,
        "duration_sec": round(float(best["dur"]), 3),
        "joint_names": joint_names,
        "parent_indices": [int(x) for x in model.skeleton.joint_parents.tolist()],
        "stats": {
            "selected_seed": best["seed"],
            **m,
            "frame_count_30fps": len(frames_payload),
        },
        "frames": frames_payload,
    }
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")
    print(f"[ARDY-WORKER] preset={preset} seed={best['seed']} pass={m['hard_pass']} frames={len(frames_payload)} -> {out_path}")
    return payload


def main() -> None:
    parser = argparse.ArgumentParser(description="Local NVIDIA ARDY-Core 30 FPS motion generator")
    parser.add_argument("--preset", default="idle_talk", choices=["walk_stop_turn", "walk_right", "walk_left", "jog_park", "idle_talk"])
    parser.add_argument("--waypoints-json", default=None)
    parser.add_argument("--duration", type=float, default=None)
    parser.add_argument("--weights-root", default=str(DEFAULT_WEIGHTS_ROOT))
    parser.add_argument("--out", required=True)
    args = parser.parse_args()

    waypoints = None
    if args.waypoints_json and Path(args.waypoints_json).exists():
        waypoints = json.loads(Path(args.waypoints_json).read_text(encoding="utf-8"))

    dur = float(args.duration) if args.duration is not None else (12.0 if args.preset == "walk_stop_turn" else 6.0)
    generate_clip(
        preset=args.preset,
        out_path=Path(args.out).resolve(),
        duration_sec=dur,
        weights_root=Path(args.weights_root).resolve(),
        waypoints=waypoints,
    )


if __name__ == "__main__":
    main()
