"""
satire_scenes.py
================
Broadcast-grade production engine for:
1. Technology & Silicon Valley Finance Documentaries (Crayon Capital style):
   - AI Datacenter & Startup Crash background with glowing cyan server racks & neural networks.
   - Silicon Valley Tech Founder sweating with burning cash.
   - Wall Street Trader screaming at plummeting red stock crash line on phone.
   - Animated stock crash ticker, valuation metrics, VC runway alerts.
2. Military Vehicles & Defense Satire (Crayon Combat style):
   - Pentagon Briefing War Room with tactical radar screens, missile trajectories & blueprints.
   - 4-Star Pentagon General screaming in sheer panic over budget overruns.
   - Defense Contractor CEO smugly grinning with dollar signs in eyes and giant cash sack.
   - Tactical radar sweep, blueprint HUD telemetry, Classified stamps.
"""

import os
import math
import subprocess
from pathlib import Path
from typing import Optional, Tuple, Dict, Any, List
from PIL import Image, ImageDraw, ImageFont, ImageOps

try:
    from .bubble import ComicBubble, InfoBadge, get_engine_font, wrap_text
    from .animator import StickmanTimeline
    from .overlay import get_ffmpeg_binary
    from .satire_motion_catalog import resolve_satire_motion, SATIRE_MOTIONS
    from .ardy_controller import ArdyMotionController
    from .camera_projection import CameraDirector, CameraConfig
    from .crayon_mesh_renderer import CrayonMeshRenderer
    from .blender_motion_renderer import BlenderMotionRenderer
except (ImportError, ValueError):
    from bubble import ComicBubble, InfoBadge, get_engine_font, wrap_text
    from animator import StickmanTimeline
    from overlay import get_ffmpeg_binary
    from satire_motion_catalog import resolve_satire_motion, SATIRE_MOTIONS
    from ardy_controller import ArdyMotionController
    from camera_projection import CameraDirector, CameraConfig
    from crayon_mesh_renderer import CrayonMeshRenderer
    from blender_motion_renderer import BlenderMotionRenderer

W = 1920
H = 1080

BASE_DIR = Path(__file__).resolve().parent.parent.parent
if not (BASE_DIR / "assets").exists():
    BASE_DIR = Path(__file__).resolve().parent.parent
if not (BASE_DIR / "assets").exists():
    for cand in [Path("/home/ubuntu/yt-remote-worker"), Path("/Users/alienes/yt-oto-video/files")]:
        if (cand / "assets").exists():
            BASE_DIR = cand
            break


class SatireSceneProducer:
    """Produces broadcast-quality animated satire and documentary scenes."""

    def __init__(self, width: int = 1920, height: int = 1080, fps: int = 25, channel_id: str = "tacticallcrayon", use_blender_3d: bool = True):
        self.w = width
        self.h = height
        self.fps = fps
        self.channel_id = channel_id
        self.use_blender_3d = use_blender_3d
        self.ffmpeg_bin = get_ffmpeg_binary()
        self.blender_renderer = BlenderMotionRenderer()

    def render_tech_finance_scene(
        self,
        output_path: str,
        headline: str = "SILICON VALLEY VC DISASTER // CASH BURN REPORT",
        company_name: str = "NEURALSCALE AI (SERIES B)",
        valuation_drop: str = "$2.4 BILLION -> $80 MILLION (-97% COLLAPSE)",
        founder_dialogue: str = "We bought 24,000 H100 GPUs... and built a chatbot that writes haikus!",
        trader_dialogue: str = "The market cap just vaporized! Liquidate the margin calls!",
        duration_sec: float = 6.0,
        audio_path: Optional[str] = None,
    ) -> Path:
        """
        Renders a Crayon Capital style Tech & Finance Documentary scene.
        """
        out_p = Path(output_path)
        out_p.parent.mkdir(parents=True, exist_ok=True)
        total_frames = int(round(duration_sec * self.fps))

        # 1. Load Background & Characters
        bg_path = BASE_DIR / "assets/crayon_tech_bg.jpg"
        if not bg_path.exists():
            bg_path = BASE_DIR / "assets/crayon_military_bg.jpg"
        bg_raw = Image.open(bg_path).convert("RGBA").resize((self.w, self.h), Image.Resampling.LANCZOS)

        founder_raw = Image.open(BASE_DIR / "assets/characters/defense_finance/crayon_tech_founder.png").convert("RGBA")
        trader_raw = Image.open(BASE_DIR / "assets/characters/defense_finance/crayon_wall_street_trader.png").convert("RGBA")

        # Scale characters
        f_target_h = 580
        f_scale = f_target_h / founder_raw.height
        founder_img = founder_raw.resize((int(founder_raw.width * f_scale), f_target_h), Image.Resampling.LANCZOS)

        tr_target_h = 580
        tr_scale = tr_target_h / trader_raw.height
        trader_img = trader_raw.resize((int(trader_raw.width * tr_scale), tr_target_h), Image.Resampling.LANCZOS)

        ffmpeg_cmd = [
            self.ffmpeg_bin,
            "-y",
            "-f", "rawvideo",
            "-vcodec", "rawvideo",
            "-s", f"{self.w}x{self.h}",
            "-pix_fmt", "rgba",
            "-r", str(self.fps),
            "-i", "-",
        ]

        if audio_path and Path(audio_path).exists():
            ffmpeg_cmd.extend(["-i", str(audio_path)])

        ffmpeg_cmd.extend([
            "-c:v", "libx264",
            "-preset", "veryfast",
            "-crf", "18",
            "-pix_fmt", "yuv420p",
        ])

        if audio_path and Path(audio_path).exists():
            ffmpeg_cmd.extend(["-c:a", "aac", "-b:a", "192k", "-shortest"])

        ffmpeg_cmd.append(str(out_p))

        proc = subprocess.Popen(ffmpeg_cmd, stdin=subprocess.PIPE, stderr=subprocess.PIPE)

        for f_idx in range(total_frames):
            t = f_idx / float(self.fps)

            frame = bg_raw.copy()
            draw = ImageDraw.Draw(frame)

            # Micro-movements
            # Tech founder nervous shudder & burning cash flame flicker
            f_tremble_x = math.sin(t * 22.0) * 2.0
            f_tremble_y = math.cos(t * 16.0) * 1.5
            f_x = 240 + int(f_tremble_x)
            f_y = self.h - founder_img.height - 40 + int(f_tremble_y)

            # Trader panic shake holding smartphone
            tr_tremble_x = math.cos(t * 25.0) * 2.5
            tr_tremble_y = math.sin(t * 20.0) * 2.0
            tr_x = self.w - trader_img.width - 240 + int(tr_tremble_x)
            tr_y = self.h - trader_img.height - 40 + int(tr_tremble_y)

            # Floating burning cash ember particles
            for i_p in range(7):
                p_phase = (t * 1.8 + i_p * 0.45) % 1.0
                p_px = f_x + 130 + int(math.sin(t * 6.0 + i_p) * 25)
                p_py = f_y + 360 - int(p_phase * 160)
                p_r = int((1.0 - p_phase) * 5) + 2
                draw.ellipse([(p_px - p_r, p_py - p_r), (p_px + p_r, p_py + p_r)], fill=(255, 120, 30, int((1.0 - p_phase) * 220)))

            # Composite characters
            frame.alpha_composite(founder_img, (f_x, f_y))
            frame.alpha_composite(trader_img, (tr_x, tr_y))

            # Dynamic Stock Crash Glow on Wall Display
            pulse = (math.sin(t * 8.0) + 1.0) * 0.5
            chart_glow = int(180 + pulse * 75)
            # Red warning circle at crash nadir
            draw.ellipse([(1180, 520), (1210, 550)], fill=(chart_glow, 20, 20, 220), outline=(255, 255, 255), width=2)
            draw.text((1220, 522), "-97% DIP", font=get_engine_font(15, bold=True), fill=(255, 50, 50))

            # 1. Top Silicon Valley / Wall Street Ticker Header
            draw.rounded_rectangle(
                [(self.w // 2 - 460, 20), (self.w // 2 + 460, 85)],
                radius=14,
                fill=(10, 15, 30, 235),
                outline=(59, 130, 246),
                width=2
            )
            draw.text((self.w // 2 - 430, 28), f">> {headline}", font=get_engine_font(16, bold=True), fill=(255, 255, 255))
            draw.text((self.w // 2 - 430, 55), f"ENTITY: {company_name}  |  COLLAPSE: {valuation_drop}", font=get_engine_font(13, bold=False), fill=(239, 68, 68))

            # 2. Bottom Financial Telemetry HUD
            draw.rounded_rectangle(
                [(self.w // 2 - 380, self.h - 75), (self.w // 2 + 380, self.h - 20)],
                radius=10,
                fill=(15, 23, 42, 230),
                outline=(239, 68, 68),
                width=2
            )
            draw.text(
                (self.w // 2 - 350, self.h - 62),
                f"$ GPU DEBT: $1.2B  •  RUNWAY: 18 DAYS  •  NET CASH FLOW: -$45M/MO",
                font=get_engine_font(14, bold=True),
                fill=(254, 202, 202)
            )

            # 3. Founder Dialogue Bubble (Left, bouncing in at t=0.3s)
            f_scale = StickmanTimeline.bubble_spring_scale(t, t_start=0.3, pop_duration=0.45)
            if f_scale > 0.05:
                ComicBubble.draw(
                    draw=draw,
                    x=140,
                    y=110,
                    w=540,
                    h=165,
                    tail_target=(f_x + founder_img.width - 60, f_y + 110),
                    badge_text="AI FOUNDER [SERIES B]",
                    badge_color=(234, 88, 12),
                    quote_text=founder_dialogue,
                    scale=f_scale,
                    max_chars=27,
                    highlight_keywords=["H100", "GPUs", "chatbot", "haikus", "$100M", "burnt"],
                )

            # 4. Wall Street Trader Dialogue Bubble (Right, bouncing in at t=2.5s)
            tr_scale = StickmanTimeline.bubble_spring_scale(t, t_start=2.5, pop_duration=0.45)
            if tr_scale > 0.05:
                ComicBubble.draw(
                    draw=draw,
                    x=self.w - 710,
                    y=110,
                    w=550,
                    h=165,
                    tail_target=(tr_x + 60, tr_y + 110),
                    badge_text="WALL STREET ANALYST [SHORT SELLER]",
                    badge_color=(225, 29, 72),
                    quote_text=trader_dialogue,
                    scale=tr_scale,
                    max_chars=28,
                    highlight_keywords=["vaporized", "margin", "liquidate", "moat", "crash"],
                )

            try:
                proc.stdin.write(frame.tobytes())
            except (BrokenPipeError, OSError):
                break

        try:
            proc.stdin.close()
        except (BrokenPipeError, OSError):
            pass
        proc.wait()

        if proc.returncode != 0:
            err = proc.stderr.read().decode("utf-8", errors="ignore")
            raise RuntimeError(f"Crayon Tech Finance render failed: {err}")

        return out_p

    def render_military_satire_scene(
        self,
        output_path: str,
        program_title: str = "PROJECT OVERLORD // F-35 STEALTH FIGHTER PROGRAM",
        budget_summary: str = "ORIGINAL: $233 BILLION -> CURRENT: $1.7 TRILLION (+630%)",
        general_dialogue: str = "We gave you 1.7 TRILLION dollars! Why does it crash when it gets wet?!",
        ceo_dialogue: str = "Relax General, for another $500 Billion, we might install windshield wipers.",
        duration_sec: float = 6.0,
        audio_path: Optional[str] = None,
    ) -> Path:
        """
        Renders an authentic Crayon Combat style Pentagon War Room & Military Satire scene.
        """
        out_p = Path(output_path)
        out_p.parent.mkdir(parents=True, exist_ok=True)
        total_frames = int(round(duration_sec * self.fps))

        # 1. Load Background & Characters
        bg_path = BASE_DIR / "assets/crayon_military_bg.jpg"
        bg_raw = Image.open(bg_path).convert("RGBA").resize((self.w, self.h), Image.Resampling.LANCZOS)

        general_raw = Image.open(BASE_DIR / "assets/characters/defense_finance/crayon_pentagon_general.png").convert("RGBA")
        ceo_raw = Image.open(BASE_DIR / "assets/characters/defense_finance/crayon_defense_ceo.png").convert("RGBA")

        # Scale characters
        gen_target_h = 600
        gen_scale = gen_target_h / general_raw.height
        general_img = general_raw.resize((int(general_raw.width * gen_scale), gen_target_h), Image.Resampling.LANCZOS)

        ceo_target_h = 580
        ceo_scale = ceo_target_h / ceo_raw.height
        ceo_img = ceo_raw.resize((int(ceo_raw.width * ceo_scale), ceo_target_h), Image.Resampling.LANCZOS)

        ffmpeg_cmd = [
            self.ffmpeg_bin,
            "-y",
            "-f", "rawvideo",
            "-vcodec", "rawvideo",
            "-s", f"{self.w}x{self.h}",
            "-pix_fmt", "rgba",
            "-r", str(self.fps),
            "-i", "-",
        ]

        if audio_path and Path(audio_path).exists():
            ffmpeg_cmd.extend(["-i", str(audio_path)])

        ffmpeg_cmd.extend([
            "-c:v", "libx264",
            "-preset", "veryfast",
            "-crf", "18",
            "-pix_fmt", "yuv420p",
        ])

        if audio_path and Path(audio_path).exists():
            ffmpeg_cmd.extend(["-c:a", "aac", "-b:a", "192k", "-shortest"])

        ffmpeg_cmd.append(str(out_p))

        proc = subprocess.Popen(ffmpeg_cmd, stdin=subprocess.PIPE, stderr=subprocess.PIPE)

        for f_idx in range(total_frames):
            t = f_idx / float(self.fps)

            frame = bg_raw.copy()
            draw = ImageDraw.Draw(frame)

            # Animated Tactical Radar Sweep on War Room Map (Center-Left)
            radar_cx, radar_cy = 960, 240
            sweep_angle = (t * 2.5) % (2 * math.pi)
            radar_len = 140
            rx_end = radar_cx + int(math.cos(sweep_angle) * radar_len)
            ry_end = radar_cy + int(math.sin(sweep_angle) * radar_len)
            draw.line([(radar_cx, radar_cy), (rx_end, ry_end)], fill=(34, 197, 94, 180), width=3)
            # Radar Blips
            draw.ellipse([(radar_cx + 40, radar_cy - 30), (radar_cx + 48, radar_cy - 22)], fill=(239, 68, 68, 220))
            draw.ellipse([(radar_cx - 60, radar_cy + 50), (radar_cx - 52, radar_cy + 58)], fill=(59, 130, 246, 220))

            # Micro-movements:
            # 1. Pentagon General screaming panic shake (both hands gripping head)
            gen_shake_x = math.sin(t * 32.0) * 3.5
            gen_shake_y = math.cos(t * 26.0) * 2.0
            gen_x = 220 + int(gen_shake_x)
            gen_y = self.h - general_img.height - 40 + int(gen_shake_y)

            # 2. Defense Contractor CEO triumphant slow cash-bag breathing bob
            ceo_bob_y = math.sin(t * 5.0) * 6.0
            ceo_x = self.w - ceo_img.width - 220
            ceo_y = self.h - ceo_img.height - 40 + int(ceo_bob_y)

            # Composite characters
            frame.alpha_composite(general_img, (gen_x, gen_y))
            frame.alpha_composite(ceo_img, (ceo_x, ceo_y))

            # 1. Top War Room Strategic Banner
            draw.rounded_rectangle(
                [(self.w // 2 - 470, 20), (self.w // 2 + 470, 85)],
                radius=14,
                fill=(15, 23, 42, 240),
                outline=(245, 158, 11),
                width=2
            )
            draw.text((self.w // 2 - 440, 28), f">> {program_title}", font=get_engine_font(16, bold=True), fill=(255, 255, 255))
            draw.text((self.w // 2 - 440, 55), f"BUDGET OVERRUN: {budget_summary}", font=get_engine_font(13, bold=False), fill=(245, 158, 11))

            # 2. Flashing TOP SECRET / CLASSIFIED Stamp (Bottom Center)
            stamp_flash = (math.sin(t * 10.0) > -0.2)
            if stamp_flash:
                draw.rectangle([(self.w // 2 - 200, self.h - 90), (self.w // 2 + 200, self.h - 35)], fill=(185, 28, 28, 220), outline=(254, 202, 202), width=2)
                draw.text((self.w // 2 - 170, self.h - 78), "TOP SECRET // CLASSIFIED SPEND", font=get_engine_font(15, bold=True), fill=(255, 255, 255))

            # 3. General Dialogue Bubble (Left, screaming in rage at t=0.3s)
            gen_scale = StickmanTimeline.bubble_spring_scale(t, t_start=0.3, pop_duration=0.45)
            if gen_scale > 0.05:
                ComicBubble.draw(
                    draw=draw,
                    x=130,
                    y=110,
                    w=550,
                    h=165,
                    tail_target=(gen_x + general_img.width - 50, gen_y + 110),
                    badge_text="GENERAL VANCE [PENTAGON]",
                    badge_color=(220, 38, 38),
                    quote_text=general_dialogue,
                    scale=gen_scale,
                    max_chars=27,
                    highlight_keywords=["1.7 TRILLION", "TRILLION", "crash", "wet", "dollars"],
                )

            # 4. Defense CEO Dialogue Bubble (Right, smug grin with cash bag at t=2.5s)
            ceo_scale = StickmanTimeline.bubble_spring_scale(t, t_start=2.5, pop_duration=0.45)
            if ceo_scale > 0.05:
                ComicBubble.draw(
                    draw=draw,
                    x=self.w - 720,
                    y=110,
                    w=560,
                    h=165,
                    tail_target=(ceo_x + 70, ceo_y + 110),
                    badge_text="DEFENSE CONTRACTOR CEO [LOCKHEED / BOEING]",
                    badge_color=(16, 185, 129),
                    quote_text=ceo_dialogue,
                    scale=ceo_scale,
                    max_chars=28,
                    highlight_keywords=["$500 Billion", "Billion", "windshield wipers", "Relax"],
                )

            try:
                proc.stdin.write(frame.tobytes())
            except (BrokenPipeError, OSError):
                break

        try:
            proc.stdin.close()
        except (BrokenPipeError, OSError):
            pass
        proc.wait()

        if proc.returncode != 0:
            err = proc.stderr.read().decode("utf-8", errors="ignore")
            raise RuntimeError(f"Crayon Military Satire render failed: {err}")

        return out_p

    def render_cockpit_satire_scene(
        self,
        output_path: str,
        program_title: str = "EXTREME FLIGHT TEST // COCKPIT THERMAL RUN",
        status_sub: str = "ALTITUDE: 32,000 FT • CANOPY TEMP: 54°C • SENSOR FAULT",
        pilot_dialogue: str = "The wax just melted across my kneeboard MFD screen!",
        duration_sec: float = 6.0,
        audio_path: Optional[str] = None,
    ) -> Path:
        """
        Renders an authentic Crayon Combat style Cockpit Flight Test satire scene.
        """
        out_p = Path(output_path)
        out_p.parent.mkdir(parents=True, exist_ok=True)
        total_frames = int(round(duration_sec * self.fps))

        bg_path = BASE_DIR / "assets/crayon_cockpit_bg.jpg"
        if not bg_path.exists():
            bg_path = BASE_DIR / "assets/crayon_military_bg.jpg"
        bg_raw = Image.open(bg_path).convert("RGBA").resize((self.w, self.h), Image.Resampling.LANCZOS)

        pilot_raw = Image.open(BASE_DIR / "assets/characters/defense_finance/crayon_test_pilot.png").convert("RGBA")
        p_target_h = 580
        p_scale = p_target_h / pilot_raw.height
        pilot_img = pilot_raw.resize((int(pilot_raw.width * p_scale), p_target_h), Image.Resampling.LANCZOS)

        ffmpeg_cmd = [
            self.ffmpeg_bin, "-y",
            "-f", "rawvideo", "-vcodec", "rawvideo",
            "-s", f"{self.w}x{self.h}", "-pix_fmt", "rgba",
            "-r", str(self.fps), "-i", "-",
        ]
        if audio_path and Path(audio_path).exists():
            ffmpeg_cmd.extend(["-i", str(audio_path)])
        ffmpeg_cmd.extend([
            "-c:v", "libx264", "-preset", "veryfast", "-crf", "18", "-pix_fmt", "yuv420p"
        ])
        if audio_path and Path(audio_path).exists():
            ffmpeg_cmd.extend(["-c:a", "aac", "-b:a", "192k", "-shortest"])
        ffmpeg_cmd.append(str(out_p))

        proc = subprocess.Popen(ffmpeg_cmd, stdin=subprocess.PIPE, stderr=subprocess.PIPE)

        for f_idx in range(total_frames):
            t = f_idx / float(self.fps)
            frame = bg_raw.copy()
            draw = ImageDraw.Draw(frame)

            # HUD Reticle & Horizon Ladder (Center)
            hud_cx, hud_cy = self.w // 2, self.h // 2 - 40
            draw.line([(hud_cx - 120, hud_cy), (hud_cx - 30, hud_cy)], fill=(34, 197, 94, 210), width=3)
            draw.line([(hud_cx + 30, hud_cy), (hud_cx + 120, hud_cy)], fill=(34, 197, 94, 210), width=3)
            draw.ellipse([(hud_cx - 8, hud_cy - 8), (hud_cx + 8, hud_cy + 8)], outline=(34, 197, 94, 210), width=2)
            ladder_offset = int(math.sin(t * 1.5) * 20)
            draw.line([(hud_cx - 60, hud_cy - 50 + ladder_offset), (hud_cx + 60, hud_cy - 50 + ladder_offset)], fill=(34, 197, 94, 160), width=2)
            draw.line([(hud_cx - 60, hud_cy + 50 + ladder_offset), (hud_cx + 60, hud_cy + 50 + ladder_offset)], fill=(34, 197, 94, 160), width=2)

            # Pilot high-G turbulence vibration
            vib_x = math.sin(t * 28.0) * 3.0
            vib_y = math.cos(t * 22.0) * 2.0
            pilot_x = 220 + int(vib_x)
            pilot_y = self.h - pilot_img.height - 30 + int(vib_y)
            frame.alpha_composite(pilot_img, (pilot_x, pilot_y))

            # Master Caution Warning (Center Right)
            alarm_flash = (math.sin(t * 12.0) > 0.0)
            if alarm_flash:
                draw.rectangle([(self.w - 480, 140), (self.w - 80, 210)], fill=(220, 38, 38, 230), outline=(254, 202, 202), width=3)
                draw.text((self.w - 460, 155), "⚠️ MASTER CAUTION // WAX HAZARD", font=get_engine_font(18, bold=True), fill=(255, 255, 255))

            # Top Strategic Banner
            draw.rounded_rectangle(
                [(self.w // 2 - 470, 20), (self.w // 2 + 470, 85)],
                radius=14, fill=(15, 23, 42, 240), outline=(245, 158, 11), width=2
            )
            draw.text((self.w // 2 - 440, 28), f">> {program_title.upper()}", font=get_engine_font(16, bold=True), fill=(255, 255, 255))
            draw.text((self.w // 2 - 440, 55), status_sub, font=get_engine_font(13, bold=False), fill=(245, 158, 11))

            # Pilot Dialogue Bubble
            p_scale = StickmanTimeline.bubble_spring_scale(t, t_start=0.3, pop_duration=0.45)
            if p_scale > 0.05:
                ComicBubble.draw(
                    draw=draw,
                    x=130, y=110, w=560, h=165,
                    tail_target=(pilot_x + pilot_img.width - 60, pilot_y + 120),
                    badge_text="CAPT. 'MAVERICK' [USAF FLIGHT TEST]",
                    badge_color=(37, 99, 235),
                    quote_text=pilot_dialogue,
                    scale=p_scale,
                    max_chars=28,
                    highlight_keywords=["melted", "wax", "kneeboard", "MFD", "screen", "shattered", "failed"]
                )

            try:
                proc.stdin.write(frame.tobytes())
            except (BrokenPipeError, OSError):
                break

        try:
            proc.stdin.close()
        except (BrokenPipeError, OSError):
            pass
        proc.wait()
        if proc.returncode != 0:
            err = proc.stderr.read().decode("utf-8", errors="ignore")
            raise RuntimeError(f"Cockpit Satire render failed: {err}")
        return out_p

    def render_foreign_spy_satire_scene(
        self,
        output_path: str,
        program_title: str = "FOREIGN SIGNALS INTELLIGENCE // COVERT DOSSIER",
        status_sub: str = "INTERCEPT LOCATION: EMBASSY MONITORING CORRIDOR",
        spy_dialogue: str = "They charged the taxpayers $4,800 for ordinary wax?!",
        duration_sec: float = 6.0,
        audio_path: Optional[str] = None,
    ) -> Path:
        """
        Renders an authentic Foreign Spy & Classified Dossier surveillance scene.
        """
        out_p = Path(output_path)
        out_p.parent.mkdir(parents=True, exist_ok=True)
        total_frames = int(round(duration_sec * self.fps))

        bg_path = BASE_DIR / "assets/crayon_street_bg.jpg"
        if not bg_path.exists():
            bg_path = BASE_DIR / "assets/crayon_military_bg.jpg"
        bg_raw = Image.open(bg_path).convert("RGBA").resize((self.w, self.h), Image.Resampling.LANCZOS)

        spy_raw = Image.open(BASE_DIR / "assets/characters/defense_finance/foreign_spy.png").convert("RGBA")
        s_target_h = 580
        s_scale = s_target_h / spy_raw.height
        spy_img = spy_raw.resize((int(spy_raw.width * s_scale), s_target_h), Image.Resampling.LANCZOS)

        ffmpeg_cmd = [
            self.ffmpeg_bin, "-y",
            "-f", "rawvideo", "-vcodec", "rawvideo",
            "-s", f"{self.w}x{self.h}", "-pix_fmt", "rgba",
            "-r", str(self.fps), "-i", "-",
        ]
        if audio_path and Path(audio_path).exists():
            ffmpeg_cmd.extend(["-i", str(audio_path)])
        ffmpeg_cmd.extend([
            "-c:v", "libx264", "-preset", "veryfast", "-crf", "18", "-pix_fmt", "yuv420p"
        ])
        if audio_path and Path(audio_path).exists():
            ffmpeg_cmd.extend(["-c:a", "aac", "-b:a", "192k", "-shortest"])
        ffmpeg_cmd.append(str(out_p))

        proc = subprocess.Popen(ffmpeg_cmd, stdin=subprocess.PIPE, stderr=subprocess.PIPE)

        for f_idx in range(total_frames):
            t = f_idx / float(self.fps)
            frame = bg_raw.copy()
            draw = ImageDraw.Draw(frame)

            # Classified Schematic Dossier (Right Side)
            card_x, card_y, card_w, card_h = self.w - 820, 160, 720, 520
            draw.rounded_rectangle([(card_x, card_y), (card_x + card_w, card_y + card_h)], radius=16, fill=(15, 23, 42, 240), outline=(56, 189, 248), width=3)
            draw.rounded_rectangle([(card_x, card_y), (card_x + card_w, card_y + 55)], radius=16, fill=(14, 116, 144, 255))
            draw.text((card_x + 25, card_y + 12), "TOP SECRET // STOLEN DEFENSE BLUEPRINT", font=get_engine_font(18, bold=True), fill=(255, 255, 255))

            draw.text((card_x + 30, card_y + 80), "PROGRAM: MIL-SPEC TACTICAL STYLUS MARK IV", font=get_engine_font(16, bold=True), fill=(234, 179, 8))
            draw.text((card_x + 30, card_y + 120), "SPECIFICATION: PARAFFIN HYDROCARBON WAX", font=get_engine_font(15, bold=False), fill=(203, 213, 225))
            draw.text((card_x + 30, card_y + 160), "RETAIL VALUE: $0.15 PER CRATE", font=get_engine_font(16, bold=True), fill=(34, 197, 94))
            draw.text((card_x + 30, card_y + 200), "INVOICED TO PENTAGON: $4,800.00 / UNIT", font=get_engine_font(20, bold=True), fill=(239, 68, 68))

            # Red Intercept Stamp
            draw.rectangle([(card_x + 220, card_y + 280), (card_x + 580, card_y + 350)], fill=(185, 28, 28, 220), outline=(254, 202, 202), width=3)
            draw.text((card_x + 245, card_y + 300), "INTEL CONFIRMED // SCAM", font=get_engine_font(20, bold=True), fill=(255, 255, 255))

            # Spy subtle peek motion
            spy_bob_y = math.sin(t * 4.0) * 4.0
            spy_x = 180
            spy_y = self.h - spy_img.height - 30 + int(spy_bob_y)
            frame.alpha_composite(spy_img, (spy_x, spy_y))

            # Top Strategic Banner
            draw.rounded_rectangle(
                [(self.w // 2 - 470, 20), (self.w // 2 + 470, 85)],
                radius=14, fill=(15, 23, 42, 240), outline=(245, 158, 11), width=2
            )
            draw.text((self.w // 2 - 440, 28), f">> {program_title.upper()}", font=get_engine_font(16, bold=True), fill=(255, 255, 255))
            draw.text((self.w // 2 - 440, 55), status_sub, font=get_engine_font(13, bold=False), fill=(245, 158, 11))

            # Spy Dialogue Bubble
            s_scale = StickmanTimeline.bubble_spring_scale(t, t_start=0.3, pop_duration=0.45)
            if s_scale > 0.05:
                ComicBubble.draw(
                    draw=draw,
                    x=90, y=110, w=560, h=165,
                    tail_target=(spy_x + spy_img.width - 40, spy_y + 110),
                    badge_text="FOREIGN AGENT [INTERCEPT TEAM]",
                    badge_color=(147, 51, 234),
                    quote_text=spy_dialogue,
                    scale=s_scale,
                    max_chars=28,
                    highlight_keywords=["$4,800", "$68 Billion", "ordinary wax", "taxpayers", "scam"]
                )

            try:
                proc.stdin.write(frame.tobytes())
            except (BrokenPipeError, OSError):
                break

        try:
            proc.stdin.close()
        except (BrokenPipeError, OSError):
            pass
        proc.wait()
        if proc.returncode != 0:
            err = proc.stderr.read().decode("utf-8", errors="ignore")
            raise RuntimeError(f"Spy Satire render failed: {err}")
        return out_p

    def render_smart_satire_scene(
        self,
        output_path: str,
        scene_data: dict,
        idx: int,
        vehicle_name: str,
        duration_sec: float,
        audio_path: Optional[str] = None
    ) -> Path:
        """
        Dynamically analyzes scene narration, topic category, and dialogue to produce
        broadcast satire scenes with guaranteed visual diversity and ARDY 3D motion.
        """
        narr = str(scene_data.get("narration") or scene_data.get("text") or "").strip()
        chap = str(scene_data.get("chapter") or vehicle_name or "").strip()
        diag = str(scene_data.get("dialogue") or scene_data.get("character_dialogue") or "").strip()
        cat_val = str(scene_data.get("topic_category") or "").strip().lower()

        # CRITICAL FIX: Keyword analysis must use SCENE NARRATION ONLY
        # Never mix vehicle_name/chap into keyword search to prevent category bleeding!
        narr_clean = narr.lower()
        title_banner = chap.upper() if (len(chap) > 4 and chap.lower() != vehicle_name.lower()) else f"TACTICAL CRAYON // {vehicle_name.upper()}"

        # 1. Evaluate context affinity
        is_flight = any(w in narr_clean for w in ("cockpit", "mach", "canopy", "pilot", "kneeboard", "flir", "altitude", "g-force", "stall", "eject", "thermal testing", "wind tunnel"))
        is_spy = any(w in narr_clean for w in ("spy", "intel", "foreign", "intercept", "embassy", "surveillance", "dossier", "leak", "classified", "adversary", "satellite"))
        is_tech = any(w in narr_clean for w in ("silicon", "founder", "startup", "vc", "datacenter", "algorithm", "software", "gpu", "valuation", "series b", "patent", "burn rate"))
        is_science = any(w in narr_clean for w in ("simulation", "quantum", "physics", "universe", "atom", "einstein", "supercomputer", "dyson", "formula", "theory"))
        is_procurement_rage = any(w in narr_clean for w in ("audit", "panic", "waste", "taxpayer", "overrun", "failed", "scandal", "billions", "trillion", "monopoly", "subpoena"))

        # 2. Rotation Matrix: 5 distinct visual styles to guarantee no monotony
        # 0: ARDY 3D Stickman Kinetic Satire (General, Scientist, Auditor, Engineer, Pilot)
        # 1: Cockpit Extreme Flight Test (HUD Reticle, Horizon Ladder, Flashing Alarm)
        # 2: Silicon Valley VC Datacenter (Glowing Server Racks, Founder vs Wall St Trader)
        # 3: Foreign Intel Dossier (Stolen Blueprint Schematic, Spy Intercept)
        # 4: Pentagon Briefing War Room (Tactical Radar Sweep, General vs Smug Contractor)
        rotation_cycle = ["ardy", "cockpit", "tech", "spy", "military"]
        base_style = rotation_cycle[idx % len(rotation_cycle)]

        # Contextual steering without consecutive repetition
        if is_science:
            chosen_style = "ardy"
        elif is_flight and (idx % 2 == 1 or base_style == "cockpit"):
            chosen_style = "cockpit"
        elif is_spy and (idx % 2 == 0 or base_style == "spy"):
            chosen_style = "spy"
        elif is_tech and (idx % 2 == 1 or base_style == "tech"):
            chosen_style = "tech"
        elif is_procurement_rage and idx % 2 == 0:
            chosen_style = "ardy"
        else:
            chosen_style = base_style

        # Helper for dynamic dialogue
        def dynamic_quote(default_q: str, max_chars: int = 72) -> str:
            if diag:
                return diag
            if not narr:
                return default_q
            clean = " ".join(narr.split())
            import re
            quotes = re.findall(r'["\']([^"\']{8,80})["\']', clean)
            if quotes:
                return quotes[0].strip()
            sentences = [s.strip() for s in re.split(r'[.!?]+', clean) if len(s.strip()) > 8]
            if sentences:
                candidate = sentences[0]
                if len(candidate) > max_chars:
                    candidate = candidate[:max_chars].rsplit(" ", 1)[0] + "..."
                return candidate
            if len(clean) > max_chars:
                return clean[:max_chars].rsplit(" ", 1)[0] + "..."
            return clean

        # Dispatch to selected visual engine:
        if chosen_style == "ardy":
            # Resolve dynamic ARDY 3D kinetic motion beat
            satire_motion = resolve_satire_motion(script_text=narr, scene_type=chosen_style)
            quote = dynamic_quote(f"Scene #{idx+1:02d}: Mission parameters critical!")
            badge = f"{satire_motion.archetype.upper()} [{satire_motion.emotion.upper()}]"
            badge_col = (220, 38, 38) if satire_motion.emotion in ("angry", "panic") else (37, 99, 235)
            return self.render_ardy_satire_scene(
                output_path=output_path,
                motion_key_or_prompt=satire_motion.motion_id,
                archetype=satire_motion.archetype,
                emotion=satire_motion.emotion,
                program_title=title_banner,
                dialogue_text=quote,
                badge_text=badge,
                badge_color=badge_col,
                duration_sec=duration_sec,
                audio_path=audio_path
            )

        elif chosen_style == "cockpit":
            pilot_quote = dynamic_quote("Extreme environmental stress detected on canopy!")
            return self.render_cockpit_satire_scene(
                output_path=output_path,
                program_title=title_banner,
                status_sub=f"SCENE #{idx+1:02d} • FLIGHT TEST TELEMETRY • SENSOR AUDIT",
                pilot_dialogue=pilot_quote,
                duration_sec=duration_sec,
                audio_path=audio_path
            )

        elif chosen_style == "tech":
            founder_quote = dynamic_quote("The burn rate exceeded our Series B valuation!")
            trader_quote = f"Scene #{idx+1:02d}: Subpoena incoming on financial runway!"
            return self.render_tech_finance_scene(
                output_path=output_path,
                headline=title_banner,
                company_name=f"OMNICORP DEFENSE TECH // SCENE #{idx+1:02d}",
                valuation_drop="$68 BILLION CONTRACT // REAL VALUE: $1,200",
                founder_dialogue=founder_quote,
                trader_dialogue=trader_quote,
                duration_sec=duration_sec,
                audio_path=audio_path
            )

        elif chosen_style == "spy":
            spy_quote = dynamic_quote("Dossier confirms procurement anomaly in sector 7!")
            return self.render_foreign_spy_satire_scene(
                output_path=output_path,
                program_title=title_banner,
                status_sub=f"SCENE #{idx+1:02d} • FOREIGN INTEL INTERCEPT • DOSSIER",
                spy_dialogue=spy_quote,
                duration_sec=duration_sec,
                audio_path=audio_path
            )

        else: # military
            gen_quote = dynamic_quote("Explain why this procurement cost 40 times retail!")
            ceo_quote = "Relax General, for another $500 Million we'll make it waterproof." if idx % 2 == 0 else "The carrying case is mil-spec titanium, General."
            return self.render_military_satire_scene(
                output_path=output_path,
                program_title=title_banner,
                budget_summary=f"SCENE #{idx+1:02d} • CONTRACTOR REALITY CHECK",
                general_dialogue=gen_quote,
                ceo_dialogue=ceo_quote,
                duration_sec=duration_sec,
                audio_path=audio_path
            )

    def render_ardy_satire_scene(
        self,
        output_path: str,
        motion_key_or_prompt: str = "war_room_slam",
        archetype: str = "general",
        emotion: str = "angry",
        program_title: str = "DEFENSE CONTRACTOR SPEND AUDIT",
        dialogue_text: str = "We gave you 1.7 TRILLION dollars!",
        badge_text: str = "GENERAL VANCE [PENTAGON]",
        badge_color: Tuple[int, int, int] = (220, 38, 38),
        highlight_keywords: Optional[List[str]] = None,
        duration_sec: float = 3.5,
        dutch_tilt_deg: float = 0.0,
        punch_in_zoom: float = 1.0,
        camera_shake_px: float = 0.0,
        audio_path: Optional[str] = None,
        bg_image_path: Optional[str] = None
    ) -> Path:
        """
        Renders a cinematic, 3D ARDY-driven stickman satire scene with 12 FPS
        crayon boiling line shader and expressive puppet kinematics.
        """
        out_p = Path(output_path)
        out_p.parent.mkdir(parents=True, exist_ok=True)
        total_frames = int(round(duration_sec * self.fps))

        # 1. ARDY 3D Motion Synthesis
        ardy = ArdyMotionController()
        joints_3d = ardy.get_motion(motion_key_or_prompt, duration_sec=duration_sec, fps=self.fps)

        # 2. 3D-to-2D Perspective Camera Projection
        # Ground level relative to aspect ratio (9:16 Shorts vs 16:9 Landscape)
        is_landscape = self.w > self.h
        ground_y = int(self.h * 0.85) if is_landscape else int(self.h * 0.88)
        cam = CameraDirector(screen_w=self.w, screen_h=self.h, ground_y=ground_y)

        # Center puppet with proportional aspect ratio scaling
        char_scale = 0.48 if is_landscape else 1.20
        joints_2d, _ = cam.project_motion(
            joints_3d,
            character_center_x=self.w // 2,
            character_scale=char_scale,
            dutch_tilt_deg=dutch_tilt_deg,
            punch_in_zoom=punch_in_zoom,
            camera_shake_px=camera_shake_px
        )

        # 3. Background Setup
        bg_img = None
        if bg_image_path and Path(bg_image_path).exists():
            bg_img = Image.open(bg_image_path).convert("RGBA").resize((self.w, self.h), Image.Resampling.LANCZOS)
        else:
            cand_bgs = [
                BASE_DIR / "assets/crayon_military_bg.jpg",
                BASE_DIR / "assets/crayon_paper_bg.jpg",
                BASE_DIR / "assets/crayon_bg.jpg"
            ]
            for cb in cand_bgs:
                if cb.exists():
                    bg_img = Image.open(cb).convert("RGBA").resize((self.w, self.h), Image.Resampling.LANCZOS)
                    break
            if bg_img is None:
                # Authentic off-white sketchbook paper background
                bg_img = Image.new("RGBA", (self.w, self.h), (244, 241, 234, 255))

        renderer = CrayonMeshRenderer()

        # 3D Blender character motion render (with graceful 2D fallback)
        blender_frames = None
        if getattr(self, "use_blender_3d", False) and self.blender_renderer.is_available():
            try:
                blender_frames = self.blender_renderer.render_motion_pil(
                    channel_id=getattr(self, "channel_id", "tacticallcrayon"),
                    archetype=archetype,
                    joints_3d=joints_3d,
                    motion_key=motion_key_or_prompt,
                    shot_type="medium",
                    fps=self.fps
                )
            except Exception as b_err:
                blender_frames = None

        # 4. FFmpeg Video Encoding Stream
        ffmpeg_cmd = [
            self.ffmpeg_bin,
            "-y",
            "-f", "rawvideo",
            "-vcodec", "rawvideo",
            "-s", f"{self.w}x{self.h}",
            "-pix_fmt", "rgba",
            "-r", str(self.fps),
            "-i", "-",
        ]

        if audio_path and Path(audio_path).exists():
            ffmpeg_cmd.extend(["-i", str(audio_path)])

        ffmpeg_cmd.extend([
            "-c:v", "libx264",
            "-preset", "veryfast",
            "-crf", "18",
            "-pix_fmt", "yuv420p",
        ])

        if audio_path and Path(audio_path).exists():
            ffmpeg_cmd.extend(["-c:a", "aac", "-b:a", "192k", "-shortest"])

        ffmpeg_cmd.append(str(out_p))

        proc = subprocess.Popen(ffmpeg_cmd, stdin=subprocess.PIPE, stderr=subprocess.PIPE)

        for f_idx in range(total_frames):
            t = f_idx / float(self.fps)
            frame = bg_img.copy()
            draw = ImageDraw.Draw(frame)

            # Render 3D CGI Character or 2D Crayon Puppet Fallback
            if blender_frames and f_idx < len(blender_frames):
                char_img = blender_frames[f_idx]
                target_h = int(self.h * (0.80 if is_landscape else 0.72))
                aspect = char_img.width / float(char_img.height)
                target_w = int(target_h * aspect)
                char_scaled = char_img.resize((target_w, target_h), Image.Resampling.BILINEAR)

                paste_x = (self.w // 2) - (target_w // 2)
                paste_y = ground_y - int(target_h * 0.90)

                shadow_w = int(target_w * 0.45)
                shadow_h = int(shadow_w * 0.20)
                draw.ellipse(
                    [(self.w // 2) - shadow_w//2, ground_y - shadow_h//2, (self.w // 2) + shadow_w//2, ground_y + shadow_h//2],
                    fill=(160, 155, 145, 140)
                )
                frame.paste(char_scaled, (paste_x, paste_y), char_scaled)
            else:
                # Ground shadow / table guideline
                table_y = ground_y - int(38 * char_scale)
                draw.line([(self.w // 2 - 320, table_y), (self.w // 2 + 320, table_y)], fill=(180, 175, 165), width=4)

                # Draw ARDY 3D-projected puppet with 12 FPS boiling line shader
                renderer.render_puppet(
                    draw=draw,
                    joints_2d=joints_2d[f_idx],
                    frame_idx=f_idx,
                    archetype=archetype,
                    emotion=emotion,
                    scale=char_scale
                )

            # Header Banner
            if program_title:
                banner_w = min(self.w - 80, 940)
                draw.rounded_rectangle(
                    [(self.w // 2 - banner_w // 2, 30), (self.w // 2 + banner_w // 2, 95)],
                    radius=12,
                    fill=(15, 23, 42, 235),
                    outline=(245, 158, 11),
                    width=2
                )
                draw.text(
                    (self.w // 2 - banner_w // 2 + 25, 42),
                    f">> {program_title.upper()}",
                    font=get_engine_font(20 if self.w > self.h else 28, bold=True),
                    fill=(255, 255, 255)
                )

            # Dialogue Comic Bubble
            if dialogue_text:
                bubble_scale = StickmanTimeline.bubble_spring_scale(t, t_start=0.25, pop_duration=0.40)
                if bubble_scale > 0.05:
                    head_x = float(joints_2d[f_idx, 15, 0])
                    head_y = float(joints_2d[f_idx, 15, 1])
                    bubble_w = min(self.w - 100, 580)
                    bubble_h = 175
                    bubble_x = max(40, min(self.w - bubble_w - 40, int(head_x - bubble_w // 2)))
                    bubble_y = max(110, int(head_y - bubble_h - 40))

                    ComicBubble.draw(
                        draw=draw,
                        x=bubble_x,
                        y=bubble_y,
                        w=bubble_w,
                        h=bubble_h,
                        tail_target=(head_x, head_y - 20),
                        badge_text=badge_text,
                        badge_color=badge_color,
                        quote_text=dialogue_text,
                        scale=bubble_scale,
                        max_chars=26,
                        highlight_keywords=highlight_keywords or ["TRILLION", "BILLION", "CRASH", "FAIL", "AUDIT", "SPEND"]
                    )

            try:
                proc.stdin.write(frame.tobytes())
            except (BrokenPipeError, OSError):
                break

        try:
            proc.stdin.close()
        except (BrokenPipeError, OSError):
            pass
        proc.wait()

        if proc.returncode != 0:
            err = proc.stderr.read().decode("utf-8", errors="ignore")
            raise RuntimeError(f"Crayon ARDY Satire render failed: {err}")

        return out_p
