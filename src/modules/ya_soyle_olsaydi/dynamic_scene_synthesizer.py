"""
dynamic_scene_synthesizer.py
============================
Bespoke Topic-Aware Visual Synthesizer for "Ya Şöyle Olsaydı?".
Generates context-rich dynamic backgrounds (chalkboards, datacenters,
matrix grids, BSOD error screens, infographics) + expressive ARDY 3D puppets.
"""

import os
import math
import random
import subprocess
from pathlib import Path
from typing import Optional, Tuple, Dict, Any, List
from PIL import Image, ImageDraw, ImageFont

try:
    from stickman_engine.bubble import ComicBubble, get_engine_font
    from stickman_engine.animator import StickmanTimeline
    from stickman_engine.overlay import get_ffmpeg_binary
    from stickman_engine.ardy_controller import ArdyMotionController
    from stickman_engine.camera_projection import CameraDirector
    from stickman_engine.crayon_mesh_renderer import CrayonMeshRenderer
    from stickman_engine.satire_motion_catalog import resolve_satire_motion
    from stickman_engine.blender_motion_renderer import BlenderMotionRenderer
except (ImportError, ValueError):
    from src.stickman_engine.bubble import ComicBubble, get_engine_font
    from src.stickman_engine.animator import StickmanTimeline
    from src.stickman_engine.overlay import get_ffmpeg_binary
    from src.stickman_engine.ardy_controller import ArdyMotionController
    from src.stickman_engine.camera_projection import CameraDirector
    from src.stickman_engine.crayon_mesh_renderer import CrayonMeshRenderer
    from src.stickman_engine.satire_motion_catalog import resolve_satire_motion
    from src.stickman_engine.blender_motion_renderer import BlenderMotionRenderer


class DynamicSceneSynthesizer:
    """
    Synthesizes broadcast-quality, topic-adaptive visual scenes
    where backgrounds, infographics, and ARDY characters change dynamically
    for every single scene and topic.
    """

    def __init__(self, width: int = 1920, height: int = 1080, fps: int = 30, channel_id: str = "ya_soyle_olsaydi", use_blender_3d: bool = True):
        self.w = width
        self.h = height
        self.fps = fps
        self.channel_id = channel_id
        self.use_blender_3d = use_blender_3d
        self.ffmpeg_bin = get_ffmpeg_binary()
        self.ardy = ArdyMotionController()
        self.renderer = CrayonMeshRenderer()
        self.blender_renderer = BlenderMotionRenderer()

    def generate_thematic_background(
        self,
        theme: str,
        frame_idx: int,
        topic_title: str = "",
        infographic: Optional[Dict[str, Any]] = None
    ) -> Image.Image:
        """
        Procedurally generates an authentic, high-retention thematic environment.
        """
        img = Image.new("RGBA", (self.w, self.h), (15, 23, 42, 255))
        draw = ImageDraw.Draw(img)
        t = frame_idx / float(self.fps)

        if theme == "quantum_blackboard":
            # Realistic slate-green chalkboard with wood frame
            img = Image.new("RGBA", (self.w, self.h), (26, 46, 36, 255))
            draw = ImageDraw.Draw(img)
            # Wood border frame
            draw.rectangle([(0, 0), (self.w, self.h)], outline=(120, 72, 36), width=18)
            # Chalk dust noise lines
            rng = random.Random(42)
            for _ in range(80):
                cx = rng.randint(40, self.w - 40)
                cy = rng.randint(40, self.h - 40)
                draw.line([(cx, cy), (cx + rng.randint(15, 60), cy + rng.randint(-5, 5))], fill=(255, 255, 255, 25), width=2)
            # Mathematical Chalk Formulas on Background
            draw.text((70, 70), ">> KUANTUM FİZİĞİ & SİMÜLASYON HESAPLAMASI", font=get_engine_font(26, bold=True), fill=(250, 204, 21))
            draw.text((70, 130), "E = mc² = (10^80 atom) x (10^43 Planck/sn)", font=get_engine_font(22, bold=True), fill=(240, 240, 240))
            draw.text((70, 180), "Gerekli GPU: ~10^123 YottaFLOPs // FPS Limit = c (Işık Hızı)", font=get_engine_font(20, bold=False), fill=(180, 220, 200))
            # Chalk coordinate axis
            draw.line([(80, 480), (450, 480)], fill=(255, 255, 255, 180), width=3)
            draw.line([(80, 480), (80, 280)], fill=(255, 255, 255, 180), width=3)
            draw.text((460, 470), "Zaman", font=get_engine_font(16, bold=True), fill=(255, 255, 255, 180))
            draw.text((70, 250), "İşlem Gücü", font=get_engine_font(16, bold=True), fill=(255, 255, 255, 180))
            # Exponential curve
            curve_pts = [(80 + i * 7, int(480 - math.exp(i * 0.08) * 4)) for i in range(50)]
            draw.line(curve_pts, fill=(239, 68, 68), width=4)

        elif theme == "supercomputer_datacenter":
            # Dark datacenter with glowing server racks
            img = Image.new("RGBA", (self.w, self.h), (10, 15, 28, 255))
            draw = ImageDraw.Draw(img)
            # Server rack bays
            for rx in range(60, self.w, 240):
                draw.rectangle([(rx, 60), (rx + 180, self.h - 40)], fill=(18, 24, 38), outline=(30, 41, 59), width=3)
                # Server units & glowing LEDs
                for sy in range(90, self.h - 60, 32):
                    draw.rectangle([(rx + 10, sy), (rx + 170, sy + 22)], fill=(12, 17, 29), outline=(45, 55, 72), width=1)
                    # Blinking LEDs
                    led_state = ((frame_idx + rx + sy) % 12 > 4)
                    led_col = (34, 197, 94) if led_state else (239, 68, 68)
                    draw.ellipse([(rx + 20, sy + 6), (rx + 30, sy + 16)], fill=led_col)
                    draw.line([(rx + 40, sy + 11), (rx + 155, sy + 11)], fill=(56, 189, 248, 80), width=2)
            # Glowing coolant floor pipeline
            draw.rectangle([(0, self.h - 40), (self.w, self.h)], fill=(14, 116, 144, 255))
            draw.text((self.w // 2 - 280, self.h - 32), "SIVI AZOT SOĞUTMA HATTI // SICAKLIK: -270°C", font=get_engine_font(18, bold=True), fill=(255, 255, 255))

        elif theme == "blue_screen_crash":
            # Nostalgic Windows / Matrix Blue Screen of Death (BSOD)
            img = Image.new("RGBA", (self.w, self.h), (0, 102, 204, 255))
            draw = ImageDraw.Draw(img)
            draw.text((100, 100), ":(", font=get_engine_font(120, bold=True), fill=(255, 255, 255))
            draw.text((100, 260), "Evreniniz bir sorunla karşılaştı ve yeniden başlatılması gerekiyor.", font=get_engine_font(32, bold=True), fill=(255, 255, 255))
            draw.text((100, 320), "Şu anda sadece kuantum çöpleri toplanıyor... (%99 tamamlandı)", font=get_engine_font(24, bold=False), fill=(220, 235, 255))
            draw.rectangle([(100, 400), (900, 560)], fill=(0, 75, 160), outline=(255, 255, 255), width=2)
            draw.text((120, 420), "DURDURMA KODU: 0xEVREN_RAM_OVERFLOW", font=get_engine_font(22, bold=True), fill=(254, 240, 138))
            draw.text((120, 460), "BAŞARISIZ MODÜL: yercekimi_render_motoru.sys", font=get_engine_font(20, bold=False), fill=(255, 255, 255))
            draw.text((120, 500), "HATA: 8 milyar bilinç eşzamanlı render edilemiyor!", font=get_engine_font(20, bold=False), fill=(255, 200, 200))

        elif theme == "simulation_matrix":
            # Matrix green digital waterfall code
            img = Image.new("RGBA", (self.w, self.h), (5, 15, 10, 255))
            draw = ImageDraw.Draw(img)
            rng = random.Random(101)
            for col in range(20, self.w, 40):
                flow_y = (int(t * 120 + rng.randint(0, 1000))) % (self.h + 200) - 100
                for char_idx in range(12):
                    cy = flow_y - char_idx * 25
                    if 0 <= cy < self.h:
                        alpha = max(30, 255 - char_idx * 20)
                        glyph = rng.choice(["0", "1", "Ψ", "Δ", "Ω", "Σ", "λ", "π", "∞"])
                        draw.text((col, cy), glyph, font=get_engine_font(20, bold=True), fill=(34, 197, 94, alpha))
            # Grid horizon
            for gy in range(self.h - 250, self.h, 30):
                draw.line([(0, gy), (self.w, gy)], fill=(16, 185, 129, 60), width=1)

        elif theme == "news_room":
            # Broadcast Breaking News Studio
            img = Image.new("RGBA", (self.w, self.h), (20, 25, 45, 255))
            draw = ImageDraw.Draw(img)
            # Studio Backdrop screen
            draw.rectangle([(80, 80), (self.w - 80, self.h - 180)], fill=(15, 20, 35), outline=(56, 189, 248), width=3)
            # Animated World globe grid
            for gx in range(120, self.w - 120, 120):
                draw.line([(gx, 100), (gx, self.h - 200)], fill=(30, 58, 138, 80), width=2)
            # Live Chyron Ticker at Bottom
            draw.rectangle([(0, self.h - 130), (self.w, self.h)], fill=(185, 28, 28), outline=(254, 202, 202), width=3)
            draw.rectangle([(0, self.h - 130), (320, self.h)], fill=(220, 38, 38))
            draw.text((35, self.h - 95), "SON DAKİKA", font=get_engine_font(36, bold=True), fill=(255, 255, 255))
            ticker_text = f">> BİLİM DÜNYASI ŞOKTA: TÜM YAŞAM 10^123 FLOPLUK BİR SİMÜLASYON MU? • {topic_title.upper()}"
            draw.text((345, self.h - 85), ticker_text, font=get_engine_font(24, bold=True), fill=(255, 255, 255))

        elif theme == "courtroom":
            # Legal courtroom
            img = Image.new("RGBA", (self.w, self.h), (40, 25, 18, 255))
            draw = ImageDraw.Draw(img)
            # Wood paneling
            for px in range(0, self.w, 180):
                draw.line([(px, 0), (px, self.h)], fill=(60, 38, 25), width=4)
            # Judge Bench
            draw.rectangle([(0, self.h - 180), (self.w, self.h)], fill=(75, 45, 28), outline=(120, 75, 45), width=6)
            draw.text((self.w // 2 - 280, 80), "EVRENSEL SİMÜLASYON YÜKSEK MAHKEMESİ", font=get_engine_font(30, bold=True), fill=(245, 158, 11))
            draw.text((self.w // 2 - 220, 130), "DAVACI: 8 MİLYAR İNSAN // DAVALI: SİSTEM YÖNETİCİSİ", font=get_engine_font(18, bold=False), fill=(220, 220, 220))

        else: # cosmic_void / default
            # Deep Cosmic space
            img = Image.new("RGBA", (self.w, self.h), (8, 10, 24, 255))
            draw = ImageDraw.Draw(img)
            rng = random.Random(77)
            for _ in range(140):
                sx = rng.randint(0, self.w)
                sy = rng.randint(0, self.h)
                s_size = rng.randint(1, 4)
                draw.ellipse([(sx, sy), (sx + s_size, sy + s_size)], fill=(255, 255, 255, rng.randint(120, 255)))

        # Dynamic Infographic Card (Right Side)
        if infographic:
            card_x, card_y, card_w, card_h = self.w - 680, 130, 600, 360
            draw.rounded_rectangle([(card_x, card_y), (card_x + card_w, card_y + card_h)], radius=18, fill=(15, 23, 42, 235), outline=(56, 189, 248), width=3)
            # Header
            draw.rounded_rectangle([(card_x, card_y), (card_x + card_w, card_y + 55)], radius=18, fill=(14, 116, 144, 255))
            draw.text((card_x + 25, card_y + 14), infographic.get("title", "SİMÜLASYON METRİKLERİ").upper(), font=get_engine_font(20, bold=True), fill=(255, 255, 255))
            # Primary & Secondary
            prim = infographic.get("primary_metric", "10^123 YottaFLOPs")
            sec = infographic.get("secondary_metric", "Güç: 4.8 Trilyon Güneş Enerjisi")
            draw.text((card_x + 30, card_y + 90), "HESAPLANAN DEĞER:", font=get_engine_font(16, bold=True), fill=(234, 179, 8))
            draw.text((card_x + 30, card_y + 125), prim, font=get_engine_font(26, bold=True), fill=(34, 197, 94))
            draw.text((card_x + 30, card_y + 185), "SİSTEM GEREKSİNİMİ:", font=get_engine_font(16, bold=True), fill=(203, 213, 225))
            draw.text((card_x + 30, card_y + 220), sec, font=get_engine_font(20, bold=False), fill=(248, 113, 113))

        return img

    def render_scene(
        self,
        output_path: str,
        scene_data: Dict[str, Any],
        duration_sec: float = 6.0,
        audio_path: Optional[str] = None
    ) -> Path:
        """
        Renders an authentic, dynamic 'Ya Şöyle Olsaydı' scene with 3D ARDY animation.
        """
        out_p = Path(output_path)
        out_p.parent.mkdir(parents=True, exist_ok=True)

        theme = scene_data.get("visual_theme", "quantum_blackboard")
        narr = scene_data.get("narration", "")
        diag = scene_data.get("character_dialogue", "")
        char_key = scene_data.get("character", "dr_copman")
        motion_key = scene_data.get("motion", "scientist_eureka")
        emotion = scene_data.get("emotion", "excited")
        info = scene_data.get("infographic")

        # Map character to archetype
        char_map = {
            "dr_copman": ("scientist", "DR. ÇÖPMAN [TEORİK FİZİK]", (37, 99, 235)),
            "muhendis_hasan": ("engineer", "MÜHENDİS HASAN [SİSTEM MİMARI]", (245, 158, 11)),
            "filozof_ahmet": ("philosopher", "FİLOZOF AHMET [VAROLUŞSAL SORGULAMA]", (147, 51, 234)),
        }
        archetype, badge_text, badge_color = char_map.get(char_key, ("scientist", "BİLİM KURULU", (56, 189, 248)))

        # 1. 3D ARDY Kinematics
        joints_3d = self.ardy.get_motion(motion_key, duration_sec=duration_sec, fps=self.fps)
        total_frames = len(joints_3d)

        # 2. Camera Projection (Position character on left/center-left)
        is_landscape = self.w > self.h
        char_scale = 0.48 if is_landscape else 1.15
        ground_y = int(self.h * 0.85) if is_landscape else int(self.h * 0.88)
        cam = CameraDirector(screen_w=self.w, screen_h=self.h, ground_y=ground_y)
        char_x = int(self.w * 0.28) if is_landscape else (self.w // 2)
        joints_2d, _ = cam.project_motion(
            joints_3d,
            character_center_x=char_x,
            character_scale=char_scale
        )

        # 3. Blender 3D Character Motion Render (with graceful 2D fallback)
        blender_frames = None
        if self.use_blender_3d and self.blender_renderer.is_available():
            try:
                blender_frames = self.blender_renderer.render_motion_pil(
                    channel_id=self.channel_id,
                    archetype=archetype,
                    joints_3d=joints_3d,
                    motion_key=motion_key,
                    shot_type="medium" if is_landscape else "full_body",
                    fps=self.fps
                )
            except Exception as b_err:
                blender_frames = None

        # 4. FFmpeg stream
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
            frame = self.generate_thematic_background(
                theme=theme,
                frame_idx=f_idx,
                topic_title=scene_data.get("chapter_title", ""),
                infographic=info
            )
            draw = ImageDraw.Draw(frame)

            # Render 3D CGI Character or 2D Crayon Puppet Fallback
            if blender_frames and f_idx < len(blender_frames):
                char_img = blender_frames[f_idx]
                target_h = int(self.h * (0.82 if is_landscape else 0.74))
                aspect = char_img.width / float(char_img.height)
                target_w = int(target_h * aspect)
                char_scaled = char_img.resize((target_w, target_h), Image.Resampling.BILINEAR)

                paste_x = char_x - (target_w // 2)
                paste_y = ground_y - int(target_h * 0.90)

                # Ambient contact shadow beneath 3D character feet
                shadow_w = int(target_w * 0.45)
                shadow_h = int(shadow_w * 0.20)
                draw.ellipse(
                    [char_x - shadow_w//2, ground_y - shadow_h//2, char_x + shadow_w//2, ground_y + shadow_h//2],
                    fill=(5, 10, 20, 110)
                )

                # Composite 3D character with alpha channel
                frame.paste(char_scaled, (paste_x, paste_y), char_scaled)
            else:
                self.renderer.render_puppet(
                    draw=draw,
                    joints_2d=joints_2d[f_idx],
                    frame_idx=f_idx,
                    archetype=archetype,
                    emotion=emotion,
                    scale=char_scale
                )

            # Comic Dialogue Bubble
            if diag:
                bubble_scale = StickmanTimeline.bubble_spring_scale(t, t_start=0.25, pop_duration=0.40)
                if bubble_scale > 0.05:
                    head_x = float(joints_2d[f_idx, 15, 0])
                    head_y = float(joints_2d[f_idx, 15, 1])
                    bubble_w = min(self.w - 100, 560)
                    bubble_h = 165
                    # Position bubble comfortably between puppet and right card
                    bubble_x = max(40, min(self.w - bubble_w - 620, int(head_x - 60)))
                    bubble_y = max(95, int(head_y - bubble_h - 20))

                    ComicBubble.draw(
                        draw=draw,
                        x=bubble_x,
                        y=bubble_y,
                        w=bubble_w,
                        h=bubble_h,
                        tail_target=(head_x + 10, head_y - 15),
                        badge_text=badge_text,
                        badge_color=badge_color,
                        quote_text=diag,
                        scale=bubble_scale,
                        max_chars=28,
                        highlight_keywords=["FLOP", "RTX", "RAM", "simülasyon", "çöktü", "kuantum", "Dyson", "10^123"]
                    )

            try:
                proc.stdin.write(frame.tobytes())
            except (BrokenPipeError, OSError):
                # FFmpeg closed stdin early because -shortest reached audio EOF
                break

        try:
            proc.stdin.close()
        except (BrokenPipeError, OSError):
            pass
        proc.wait()

        if proc.returncode != 0:
            err = proc.stderr.read().decode("utf-8", errors="ignore")
            raise RuntimeError(f"DynamicSceneSynthesizer render failed: {err}")

        return out_p
