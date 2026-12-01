import math
from typing import Dict, Any, List

class ArdyRigEngine:
    """
    Bridges NVIDIA ARDY 3D kinematic retargeting to 2.5D puppet joint parameters.
    Maps SMPL-22 bone angles to 2.5D head tilts, limb swings, and procedural comedic dynamics.
    """

    POSE_PRESETS = {
        "keynote_preach": {
            "head_tilt_range": (-6.0, 6.0),
            "arm_left_angle": -45.0,
            "arm_right_angle": 55.0,
            "bounce_freq": 2.5,
            "mouth_flap_intensity": 1.2
        },
        "boardroom_sweat": {
            "head_tilt_range": (-12.0, 12.0),
            "arm_left_angle": -60.0,
            "arm_right_angle": -50.0,
            "bounce_freq": 5.0,
            "mouth_flap_intensity": 1.5,
            "sweat_drops": True
        },
        "chess_collapse": {
            "fall_angle": 75.0,
            "fall_y": 140.0,
            "mouth_flap_intensity": 0.4
        },
        "accusing": {
            "arm_right_angle": 80.0,
            "head_tilt_range": (-4.0, 4.0),
            "bounce_freq": 1.5
        },
        "talking": {
            "head_tilt_range": (-5.0, 5.0),
            "arm_left_angle": -25.0,
            "arm_right_angle": 30.0,
            "bounce_freq": 2.0
        }
    }

    def __init__(self):
        pass

    def get_pose_parameters(self, pose_name: str) -> Dict[str, Any]:
        """Returns the bone transform config for the given pose."""
        return self.POSE_PRESETS.get(pose_name, self.POSE_PRESETS["talking"])

    def generate_kinematic_frame(self, pose_name: str, frame_num: int, fps: int = 30) -> Dict[str, float]:
        """Computes frame-level kinematic transforms (rotation, position offset, mouth state)."""
        preset = self.get_pose_parameters(pose_name)
        time_sec = frame_num / fps
        freq = preset.get("bounce_freq", 2.0)

        bounce_y = math.sin(time_sec * math.pi * freq) * 8.0
        tilt_min, tilt_max = preset.get("head_tilt_range", (-5.0, 5.0))
        head_tilt = math.sin(time_sec * math.pi * (freq * 0.7)) * ((tilt_max - tilt_min) / 2.0)

        mouth_open = abs(math.sin(time_sec * math.pi * 6.0)) > 0.45

        return {
            "bounce_y": round(bounce_y, 2),
            "head_tilt": round(head_tilt, 2),
            "mouth_open": mouth_open
        }
