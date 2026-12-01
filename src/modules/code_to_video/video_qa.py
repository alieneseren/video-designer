"""
Automated Frame-by-Frame Video Quality Gate (`short_qa` adapted for yt-oto-video)
Checks:
- ffprobe stream specs (resolution, fps, duration, audio stream)
- ffmpeg ebur128 integrated loudness (LUFS), LRA, true peak (dBTP), long silences
- black frames, unplanned white frames, frozen spans (>= 12 frames), unplanned pops
- Optional multi-frame contact sheet JPG with frame numbers & timestamps
All subprocess calls strictly use `shell=False` and validated resolved paths.
"""

from __future__ import annotations

import json
import logging
import re
import subprocess
from pathlib import Path
from typing import Any, Dict, List, Optional, Union

import numpy as np

logger = logging.getLogger("code_to_video.video_qa")


def _parse_fps(rate_str: str) -> float:
    raw = str(rate_str or "30").strip()
    if "/" in raw:
        a, b = raw.split("/", 1)
        try:
            den = float(b)
            return float(a) / den if den > 0 else 30.0
        except Exception:
            return 30.0
    try:
        return float(raw)
    except Exception:
        return 30.0


def run_video_qa(
    video_path: Union[Path, str],
    shots: Optional[List[Dict[str, Any]]] = None,
    planned_flashes: Optional[List[float]] = None,
    contact_sheet_path: Optional[Union[Path, str]] = None,
    fps_override: Optional[float] = None,
) -> Dict[str, Any]:
    """
    Runs a fast offline quality inspection over a rendered MP4 using ffprobe/ffmpeg + NumPy.
    Returns structured metrics, `score` (0..100), `warnings`, and `passed`.
    """
    vpath = Path(video_path).resolve()
    if not vpath.exists() or not vpath.is_file():
        raise FileNotFoundError(f"Video bulunamadı: {vpath}")

    # 1. Technical stream probe
    pr_proc = subprocess.run(
        [
            "ffprobe",
            "-v",
            "error",
            "-show_entries",
            "stream=codec_type,codec_name,width,height,r_frame_rate,nb_frames,sample_rate,channels:format=duration",
            "-of",
            "json",
            str(vpath),
        ],
        capture_output=True,
        text=True,
        timeout=30,
        check=False,
    )
    if pr_proc.returncode != 0 or not pr_proc.stdout.strip():
        raise RuntimeError(f"ffprobe başarısız: {(pr_proc.stderr or '').strip()[:300]}")

    probe = json.loads(pr_proc.stdout)
    streams = probe.get("streams") or []
    v_stream = next((s for s in streams if s.get("codec_type") == "video"), None)
    if not v_stream:
        raise RuntimeError("Videoda video akışı bulunamadı.")
    a_streams = [s for s in streams if s.get("codec_type") == "audio"]

    width = int(v_stream.get("width") or 0)
    height = int(v_stream.get("height") or 0)
    fps = float(fps_override) if fps_override else _parse_fps(v_stream.get("r_frame_rate") or "30/1")
    duration_sec = float((probe.get("format") or {}).get("duration") or 0.0)

    # 2. Loudness + silence checks
    integrated_lufs: Optional[float] = None
    lra: Optional[float] = None
    true_peak_dbtp: Optional[float] = None
    silences: List[str] = []

    if a_streams:
        eb_proc = subprocess.run(
            ["ffmpeg", "-v", "info", "-i", str(vpath), "-map", "0:a:0", "-af", "ebur128=peak=true", "-f", "null", "-"],
            capture_output=True,
            text=True,
            timeout=45,
            check=False,
        )
        tail = eb_proc.stderr[max(0, eb_proc.stderr.rfind("Summary:")) :]
        m_i = re.search(r"I:\s*([+-]?\d+(?:\.\d+)?)\s*LUFS", tail)
        m_lra = re.search(r"LRA:\s*([+-]?\d+(?:\.\d+)?)\s*LU", tail)
        m_tp = re.search(r"Peak:\s*([+-]?\d+(?:\.\d+)?)\s*dBFS", tail)
        if m_i:
            integrated_lufs = float(m_i.group(1))
        if m_lra:
            lra = float(m_lra.group(1))
        if m_tp:
            true_peak_dbtp = float(m_tp.group(1))

        sil_proc = subprocess.run(
            ["ffmpeg", "-v", "info", "-i", str(vpath), "-map", "0:a:0", "-af", "silencedetect=n=-45dB:d=0.45", "-f", "null", "-"],
            capture_output=True,
            text=True,
            timeout=45,
            check=False,
        )
        for line in (sil_proc.stderr or "").splitlines():
            if "silence_end:" in line:
                silences.append(line.split("] ")[-1].strip())

    # 3. Downsampled RGB24 decode for pixel/motion checks
    is_landscape = width > height
    sw, sh = (320, 180) if is_landscape else (180, 320)
    raw = subprocess.run(
        [
            "ffmpeg",
            "-v",
            "error",
            "-i",
            str(vpath),
            "-vf",
            f"scale={sw}:{sh}:flags=area",
            "-f",
            "rawvideo",
            "-pix_fmt",
            "rgb24",
            "-",
        ],
        capture_output=True,
        timeout=90,
        check=False,
    ).stdout

    frame_bytes = sw * sh * 3
    n_frames = len(raw) // frame_bytes if frame_bytes > 0 else 0
    if n_frames <= 0:
        raise RuntimeError("Video kareleri okunamadı.")

    frames = np.frombuffer(raw[: n_frames * frame_bytes], dtype=np.uint8).reshape(n_frames, sh, sw, 3)
    f32 = frames.astype(np.float32) / 255.0
    luma = f32 @ np.array([0.2126, 0.7152, 0.0722], dtype=np.float32)
    luma_flat = luma.reshape(n_frames, -1)
    luma_means = luma_flat.mean(axis=1)
    luma_stds = luma_flat.std(axis=1)

    mx = f32.max(axis=-1)
    mn = f32.min(axis=-1)
    sat = np.where(mx > 0.06, (mx - mn) / np.maximum(mx, 1e-6), 0.0)
    sat_means = sat.reshape(n_frames, -1).mean(axis=1)

    # Planned transition / flash frame indices
    planned_frames: set[int] = set()
    for tf in planned_flashes or []:
        fc = int(round(float(tf) * fps))
        planned_frames.update(range(max(0, fc - int(round(0.25 * fps))), fc + int(round(0.35 * fps)) + 1))

    for sh_item in shots or []:
        if not isinstance(sh_item, dict):
            continue
        if "a" in sh_item:
            fa = int(sh_item["a"])
            planned_frames.update(range(max(0, fa - 2), fa + 4))
        elif "start" in sh_item:
            fa = int(round(float(sh_item["start"]) * fps))
            planned_frames.update(range(max(0, fa - 2), fa + 4))

    black_frames = [int(i) for i in range(n_frames) if float(luma_means[i]) < 0.04]
    unplanned_white_frames = [
        int(i) for i in range(n_frames) if float(luma_means[i]) > 0.93 and i not in planned_frames
    ]

    frozen_spans: List[List[int]] = []
    pops: List[int] = []
    mean_diff = 0.0
    held_pct = 0.0

    if n_frames > 1:
        diff = np.abs(np.diff(frames.astype(np.int16), axis=0)).mean(axis=(1, 2, 3))
        mean_diff = float(diff.mean())
        held_pct = float((diff < 0.3).mean() * 100.0)
        run_start: Optional[int] = None
        for i in range(len(diff)):
            if float(diff[i]) < 0.02:
                if run_start is None:
                    run_start = i
            else:
                if run_start is not None and (i - run_start) >= 12:
                    frozen_spans.append([int(run_start), int(i)])
                run_start = None
        if run_start is not None and (len(diff) - run_start) >= 12:
            frozen_spans.append([int(run_start), int(len(diff))])

        for i in range(len(diff)):
            lo = max(0, i - 8)
            hi = min(len(diff), i + 9)
            med = float(np.median(diff[lo:hi]))
            if float(diff[i]) > (3.0 * med + 1.0) and (i + 1) not in planned_frames and float(diff[i]) > 14.0:
                pops.append(int(i + 1))

    # 4. Score & warnings
    score = 100
    warnings: List[str] = []

    if not a_streams:
        score -= 25
        warnings.append("Videoda ses akışı yok")
    if black_frames:
        ded = min(35, 10 + 3 * len(black_frames))
        score -= ded
        warnings.append(f"{len(black_frames)} siyah kare tespit edildi (ör. {black_frames[:5]})")
    if unplanned_white_frames:
        ded = min(20, 6 + 2 * len(unplanned_white_frames))
        score -= ded
        warnings.append(f"{len(unplanned_white_frames)} plansız beyaz kare tespit edildi")
    if frozen_spans:
        ded = min(25, 10 * len(frozen_spans))
        score -= ded
        warnings.append(f"{len(frozen_spans)} donmuş sahne aralığı (>=12 kare): {frozen_spans[:3]}")
    if pops:
        ded = min(12, 3 * len(pops))
        score -= ded
        warnings.append(f"{len(pops)} plansız sert kare sıçraması (pops): {pops[:5]}")
    if true_peak_dbtp is not None and true_peak_dbtp > -0.4:
        score -= 8
        warnings.append(f"Ses true peak yüksek: {true_peak_dbtp:.2f} dBTP (önerilen <= -1.0 dBTP)")
    if integrated_lufs is not None and (integrated_lufs < -22.0 or integrated_lufs > -10.5):
        score -= 6
        warnings.append(f"Ses yüksekliği hedef dışı: {integrated_lufs:.1f} LUFS")

    med_luma = float(np.median(luma_means))
    med_sat = float(np.median(sat_means))
    if med_luma < 0.14:
        score -= 8
        warnings.append(f"Görüntü fazla karanlık (median luma {med_luma:.2f})")

    score = max(0, min(100, int(score)))
    passed = score >= 70 and len(black_frames) == 0

    # 5. Optional 10-frame visual audit sheet
    sheet_written: Optional[str] = None
    if contact_sheet_path:
        try:
            from PIL import Image, ImageDraw

            sp = Path(contact_sheet_path).resolve()
            sp.parent.mkdir(parents=True, exist_ok=True)
            pick_n = min(10, n_frames)
            idxs = [int(round(i * (n_frames - 1) / max(1, pick_n - 1))) for i in range(pick_n)]
            cols = 5
            rows = 2 if pick_n > 5 else 1
            cw, ch = (288, 162) if is_landscape else (216, 384)
            sheet = Image.new("RGB", (cw * cols, ch * rows), (12, 16, 28))
            draw = ImageDraw.Draw(sheet)
            for slot, f_idx in enumerate(idxs):
                r_i, c_i = divmod(slot, cols)
                x0, y0 = c_i * cw, r_i * ch
                tile = Image.fromarray(frames[f_idx]).resize((cw, ch), Image.Resampling.BILINEAR)
                sheet.paste(tile, (x0, y0))
                t_sec = f_idx / max(1.0, fps)
                draw.rectangle([x0, y0, x0 + 96, y0 + 18], fill=(0, 0, 0))
                draw.text((x0 + 4, y0 + 3), f"f{f_idx} {t_sec:.1f}s", fill=(250, 204, 21))
            sheet.save(str(sp), quality=90)
            sheet_written = str(sp)
        except Exception as sheet_err:
            logger.debug(f"[VIDEO-QA] Contact sheet skipped: {sheet_err}")

    return {
        "passed": passed,
        "score": score,
        "warnings": warnings,
        "width": width,
        "height": height,
        "fps": round(fps, 3),
        "duration_sec": round(duration_sec, 3),
        "frames": n_frames,
        "has_audio": bool(a_streams),
        "integrated_lufs": round(integrated_lufs, 2) if integrated_lufs is not None else None,
        "lra": round(lra, 2) if lra is not None else None,
        "true_peak_dbtp": round(true_peak_dbtp, 2) if true_peak_dbtp is not None else None,
        "silences_count": len(silences),
        "black_frames": black_frames[:20],
        "unplanned_white_frames": unplanned_white_frames[:20],
        "frozen_spans": frozen_spans[:10],
        "pops": pops[:20],
        "mean_frame_diff": round(mean_diff, 3),
        "held_frames_pct": round(held_pct, 1),
        "median_luma": round(med_luma, 3),
        "median_luma_std": round(float(np.median(luma_stds)), 3),
        "median_saturation": round(med_sat, 3),
        "contact_sheet_path": sheet_written,
    }
