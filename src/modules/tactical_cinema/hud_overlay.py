#!/usr/bin/env python3
"""
hud_overlay.py
==============
Next-Gen Military Aerospace 60 FPS HUD Engine for Tactical Crayon.
Generates broadcast-grade 9:16 (1080x1920) tactical fighter jet HUD elements:
- Rotating Compass Tape (top)
- Aerospace Pitch Ladder & Flight Path Vector
- Dynamic Target Lock-on Reticle (tracking pilot)
- Live Avionics Telemetry (Mach, Altitude, G-Load, RWR)
- Spring-Physics Cyber-Tactical Dialogue/Mission Cards (Reel 2 inspired)
- Audio Spectrum Visualizer
"""

import math
import numpy as np
from PIL import Image, ImageDraw, ImageFont, ImageFilter
from pathlib import Path
from typing import Optional, Tuple, Dict, Any


def get_font(size: int, bold: bool = False):
    """Loads system monospace or clean sans-serif font."""
    font_candidates = [
        "/System/Library/Fonts/SFNSMono.ttf",
        "/System/Library/Fonts/Supplemental/Arial.ttf",
        "/System/Library/Fonts/Supplemental/Courier New Bold.ttf" if bold else "/System/Library/Fonts/Supplemental/Courier New.ttf",
        "/Library/Fonts/Arial Bold.ttf" if bold else "/Library/Fonts/Arial.ttf"
    ]
    for p in font_candidates:
        if Path(p).exists():
            try:
                return ImageFont.truetype(p, size)
            except Exception:
                pass
    return ImageFont.load_default()


def spring_val(frame: int, start_frame: int, duration_frames: int = 24, damping: float = 0.75) -> float:
    """Calculates smooth spring-physics scale/translation (0.0 to 1.0)."""
    if frame < start_frame:
        return 0.0
    progress = (frame - start_frame) / float(duration_frames)
    if progress >= 1.0:
        return 1.0
    # Damped spring oscillation
    omega = 2.0 * math.pi * 1.5
    decay = math.exp(-progress * 6.0 * damping)
    return 1.0 - decay * math.cos(omega * progress)


class TacticalHUDOverlay:
    def __init__(self, width: int = 1080, height: int = 1920, fps: int = 60):
        self.w = width
        self.h = height
        self.fps = fps

        # Palette
        self.CYAN = (10, 225, 255)
        self.CYAN_ALPHA = (10, 225, 255, 180)
        self.AMBER = (255, 165, 20)
        self.AMBER_ALPHA = (255, 165, 20, 220)
        self.GREEN = (30, 255, 120)
        self.DARK_CARD = (8, 14, 24, 225)
        self.WHITE = (255, 255, 255)
        self.DIM_WHITE = (200, 215, 230, 160)

        # Fonts
        self.f_hero = get_font(38, bold=True)
        self.f_title = get_font(28, bold=True)
        self.f_body = get_font(24, bold=False)
        self.f_telemetry = get_font(20, bold=True)
        self.f_badge = get_font(18, bold=True)

    def draw_hud_frame(
        self,
        frame_idx: int,
        total_frames: int,
        callsign: str = "VIPER 1-1",
        mission_title: str = "AIR COMBAT AUDIT // BVR ENGAGEMENT",
        dialogue: str = "Radar kilitlendi! Rota 045, hedef 28 mil mesafede tespit edildi.",
        mach: float = 1.48,
        alt_ft: int = 34200,
        g_force: float = 3.8
    ) -> Image.Image:
        """Draws a single 60 FPS transparent RGBA tactical HUD frame."""
        overlay = Image.new("RGBA", (self.w, self.h), (0, 0, 0, 0))
        draw = ImageDraw.Draw(overlay)
        t = frame_idx / float(self.fps)

        # ---------------------------------------------------------------------
        # 1. TOP HEADER: Rotating Compass Tape & Mission Header
        # ---------------------------------------------------------------------
        top_y = 60
        # Header banner bar
        draw.line([(60, top_y), (self.w - 60, top_y)], fill=(10, 225, 255, 100), width=2)
        draw.text((70, top_y - 32), f">> {mission_title.upper()}", font=self.f_badge, fill=self.AMBER)
        draw.text((self.w - 280, top_y - 32), "CLASSIFIED // USAF", font=self.f_badge, fill=(255, 80, 80))

        # Compass tape (heading 045 with slight dynamic yaw oscillation)
        center_heading = 45 + int(math.sin(t * 1.5) * 4)
        tape_y = top_y + 35
        tape_cx = self.w // 2

        # Draw compass bracket
        draw.polygon([
            (tape_cx - 8, tape_y - 12),
            (tape_cx + 8, tape_y - 12),
            (tape_cx, tape_y - 4)
        ], fill=self.CYAN)

        for offset in range(-60, 65, 15):
            h_val = (center_heading + offset) % 360
            x_pos = tape_cx + int(offset * 5.2)
            if 120 < x_pos < self.w - 120:
                draw.line([(x_pos, tape_y), (x_pos, tape_y + 14)], fill=(10, 225, 255, 160), width=2)
                h_str = f"{h_val:03d}"
                draw.text((x_pos - 15, tape_y + 18), h_str, font=self.f_badge, fill=self.DIM_WHITE)

        # ---------------------------------------------------------------------
        # 2. LEFT TELEMETRY COLUMN (Airspeed, Mach, G-Load)
        # ---------------------------------------------------------------------
        left_x = 70
        tele_y = 380
        draw.line([(left_x, tele_y), (left_x + 180, tele_y)], fill=self.CYAN_ALPHA, width=2)
        draw.text((left_x, tele_y + 10), "AIRSPEED (IAS)", font=self.f_badge, fill=self.DIM_WHITE)
        cur_ias = 460 + int(math.sin(t * 2.0) * 12)
        draw.text((left_x, tele_y + 32), f"{cur_ias} KTS", font=self.f_hero, fill=self.WHITE)

        draw.text((left_x, tele_y + 90), f"MACH: {mach:.2f}", font=self.f_telemetry, fill=self.CYAN)
        cur_g = g_force + math.sin(t * 4.0) * 0.3
        draw.text((left_x, tele_y + 120), f"G-LOAD: +{cur_g:.1f}G", font=self.f_telemetry, fill=self.AMBER if cur_g > 4.0 else self.GREEN)
        draw.text((left_x, tele_y + 150), "AOA: +6.4°", font=self.f_telemetry, fill=self.DIM_WHITE)
        draw.line([(left_x, tele_y + 185), (left_x + 180, tele_y + 185)], fill=self.CYAN_ALPHA, width=1)

        # ---------------------------------------------------------------------
        # 3. RIGHT TELEMETRY COLUMN (Altitude, RWR, Weapon State)
        # ---------------------------------------------------------------------
        right_x = self.w - 240
        draw.line([(right_x, tele_y), (right_x + 170, tele_y)], fill=self.CYAN_ALPHA, width=2)
        draw.text((right_x, tele_y + 10), "ALTITUDE (MSL)", font=self.f_badge, fill=self.DIM_WHITE)
        cur_alt = alt_ft + int(math.sin(t * 1.8) * 45)
        draw.text((right_x, tele_y + 32), f"{cur_alt:,}", font=self.f_hero, fill=self.WHITE)

        draw.text((right_x, tele_y + 90), "RWR: RADAR ACTIVE", font=self.f_telemetry, fill=self.GREEN)
        draw.text((right_x, tele_y + 120), "WP: AIM-120D [ARMED]", font=self.f_telemetry, fill=self.CYAN)
        draw.text((right_x, tele_y + 150), f"ID: {callsign}", font=self.f_telemetry, fill=self.AMBER)
        draw.line([(right_x, tele_y + 185), (right_x + 170, tele_y + 185)], fill=self.CYAN_ALPHA, width=1)

        # ---------------------------------------------------------------------
        # 4. CENTER TARGET RETICLE & PITCH LADDER
        # ---------------------------------------------------------------------
        cx, cy = self.w // 2, 720
        # Subtle flight path pitch ladder
        pitch_offset = int(math.sin(t * 2.5) * 8)
        draw.line([(cx - 140, cy + pitch_offset), (cx - 40, cy + pitch_offset)], fill=(10, 225, 255, 120), width=2)
        draw.line([(cx - 140, cy + pitch_offset), (cx - 140, cy + pitch_offset + 15)], fill=(10, 225, 255, 120), width=2)
        draw.line([(cx + 40, cy + pitch_offset), (cx + 140, cy + pitch_offset)], fill=(10, 225, 255, 120), width=2)
        draw.line([(cx + 140, cy + pitch_offset), (cx + 140, cy + pitch_offset + 15)], fill=(10, 225, 255, 120), width=2)

        # Dynamic Lock-on Box around pilot helmet
        ret_size = 190
        ret_rot = math.sin(t * 2.0) * 3
        # Animated corner brackets
        bracket_len = 32
        rx0, ry0 = cx - ret_size // 2, cy - ret_size // 2 - 20
        rx1, ry1 = cx + ret_size // 2, cy + ret_size // 2 - 20

        # Top-left
        draw.line([(rx0, ry0), (rx0 + bracket_len, ry0)], fill=self.CYAN, width=3)
        draw.line([(rx0, ry0), (rx0, ry0 + bracket_len)], fill=self.CYAN, width=3)
        # Top-right
        draw.line([(rx1, ry0), (rx1 - bracket_len, ry0)], fill=self.CYAN, width=3)
        draw.line([(rx1, ry0), (rx1, ry0 + bracket_len)], fill=self.CYAN, width=3)
        # Bottom-left
        draw.line([(rx0, ry1), (rx0 + bracket_len, ry1)], fill=self.CYAN, width=3)
        draw.line([(rx0, ry1), (rx0, ry1 - bracket_len)], fill=self.CYAN, width=3)
        # Bottom-right
        draw.line([(rx1, ry1), (rx1 - bracket_len, ry1)], fill=self.CYAN, width=3)
        draw.line([(rx1, ry1), (rx1, ry1 - bracket_len)], fill=self.CYAN, width=3)

        # Reticle Target Lock Tag
        if (frame_idx // 15) % 2 == 0:
            draw.text((rx0 + 10, ry0 - 24), "LOCK [TARGET ACQUIRED]", font=self.f_badge, fill=self.GREEN)
        draw.text((rx0 + 10, ry1 + 8), "RANGE: 28.4 NM // TRK", font=self.f_badge, fill=self.DIM_WHITE)

        # ---------------------------------------------------------------------
        # 5. REEL 2 STYLE SPRING HUD CARD (Lower Third)
        # ---------------------------------------------------------------------
        s_factor = spring_val(frame_idx, start_frame=12, duration_frames=28, damping=0.82)
        if s_factor > 0.05:
            card_w = min(self.w - 100, 960)
            card_h = 240
            card_x = (self.w - card_w) // 2
            # Slide up with spring physics
            target_y = self.h - card_h - 140
            start_y = self.h + 50
            card_y = int(start_y + (target_y - start_y) * s_factor)

            # Translucent dark backing
            card_box = [(card_x, card_y), (card_x + card_w, card_y + card_h)]
            draw.rounded_rectangle(card_box, radius=18, fill=self.DARK_CARD, outline=self.CYAN, width=2)

            # Accent corner glow / cyber notch
            draw.line([(card_x + 10, card_y + 10), (card_x + 40, card_y + 10)], fill=self.AMBER, width=4)
            draw.line([(card_x + 10, card_y + 10), (card_x + 10, card_y + 40)], fill=self.AMBER, width=4)

            # Pilot Callsign Badge
            draw.rounded_rectangle(
                [(card_x + 30, card_y + 24), (card_x + 320, card_y + 64)],
                radius=8,
                fill=(20, 35, 55, 255),
                outline=self.CYAN,
                width=1
            )
            draw.text((card_x + 45, card_y + 32), f"⚡ PILOT: {callsign}", font=self.f_title, fill=self.CYAN)

            # Live voice spectrum bars (animated on card header)
            spec_x = card_x + card_w - 240
            for b in range(12):
                bar_h = int(math.sin(t * 12.0 + b * 0.8) * 12 + 16)
                draw.line([(spec_x + b * 16, card_y + 55), (spec_x + b * 16, card_y + 55 - bar_h)], fill=self.GREEN, width=4)

            # Dialogue Line (Word-wrap)
            words = dialogue.split()
            lines = []
            cur_line = []
            for w in words:
                cur_line.append(w)
                if len(" ".join(cur_line)) > 42:
                    lines.append(" ".join(cur_line[:-1]))
                    cur_line = [w]
            if cur_line:
                lines.append(" ".join(cur_line))

            for l_idx, line_str in enumerate(lines[:3]):
                draw.text(
                    (card_x + 35, card_y + 90 + l_idx * 42),
                    line_str,
                    font=self.f_hero if l_idx == 0 else self.f_title,
                    fill=self.WHITE if l_idx == 0 else self.DIM_WHITE
                )

        return overlay
