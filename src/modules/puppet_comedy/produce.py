"""
produce.py — Single CLI entry point for producing 2D Vector Puppet Comedy Shorts.

Examples:
    .venv/bin/python -m src.modules.puppet_comedy.produce --episode ep01_diyetteyim --preview
    .venv/bin/python -m src.modules.puppet_comedy.produce --episode ep01_diyetteyim
"""

from __future__ import annotations

import argparse
import json
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Any, Dict, List, Optional, Union

from src.modules.puppet_comedy import BASE_DIR, EPISODES_DIR, OUTPUT_DIR, RENDERER_DIR
from src.modules.puppet_comedy.audio_mixer import mix_episode_audio
from src.modules.puppet_comedy.cast import (
    DEFAULT_CAST,
    VALID_CAMERAS,
    VALID_EXPRESSIONS,
    VALID_FX,
    VALID_GAITS,
    VALID_POSES,
    VALID_SETS,
    resolve_cast,
    validate_episode,
)
from src.modules.puppet_comedy.voice_pipeline import build_episode_audio


def sanitize_episode_dict(
    raw: Optional[Dict[str, Any]],
    fallback_title: str = "",
    fallback_text: str = "",
    language: str = "tr",
    show_subtitles: Optional[bool] = None,
    bgm_level: Optional[str] = None,
) -> Dict[str, Any]:
    """
    Coerces flexible LLM-generated episode JSON into a strictly valid puppet_comedy episode dict.
    Clamps unknown expressions/poses/cameras/speakers so minor LLM typos never abort rendering.
    """
    import re as _re

    src = dict(raw) if isinstance(raw, dict) else {}
    title = str(src.get("title") or fallback_title or "2D Kukla Komedi").strip() or "2D Kukla Komedi"
    raw_id = str(src.get("id") or _re.sub(r"[^a-zA-Z0-9_-]+", "_", title.lower()).strip("_") or "ep_custom")[:48]

    hook_lines = src.get("hook_lines")
    if not isinstance(hook_lines, list) or not hook_lines:
        words = title.upper().split()
        mid = max(1, len(words) // 2)
        hook_lines = [
            {"text": " ".join(words[:mid])[:28], "highlight": False},
            {"text": (" ".join(words[mid:]) or title.upper())[:28], "highlight": True},
        ]
    else:
        clean_hooks: List[Dict[str, Any]] = []
        for idx, h in enumerate(hook_lines[:3]):
            if isinstance(h, dict) and str(h.get("text") or "").strip():
                clean_hooks.append({"text": str(h["text"]).strip(), "highlight": bool(h.get("highlight", idx == 1))})
            elif isinstance(h, str) and h.strip():
                clean_hooks.append({"text": h.strip(), "highlight": idx == 1})
        hook_lines = clean_hooks or [{"text": title.upper()[:28], "highlight": True}]

    valid_speakers = list(DEFAULT_CAST.keys())
    raw_beats = src.get("beats") if isinstance(src.get("beats"), list) else []
    if not raw_beats:
        text_src = str(fallback_text or fallback_title or "Selam millet, bugün harika bir gün!").strip()
        sents = [s.strip() for s in _re.split(r"(?<=[.!?])\s+", text_src) if s.strip()][:6]
        if not sents:
            sents = [text_src]
        poses_cycle = ["hold_tea", "point", "shrug", "shock_jump", "hands_up", "idle"]
        exprs_cycle = ["happy", "smug", "suspicious", "shock", "closed_laugh", "happy"]
        raw_beats = []
        for idx, sent in enumerate(sents):
            spk = valid_speakers[idx % 2]
            other = valid_speakers[(idx + 1) % 2]
            raw_beats.append({
                "id": f"B{idx + 1:02d}",
                "camera": "two_shot" if idx == 0 else (f"cu_{spk}" if f"cu_{spk}" in VALID_CAMERAS else "wide"),
                "characters": {
                    spk: {"visible": True, "expr": exprs_cycle[idx % len(exprs_cycle)], "pose": poses_cycle[idx % len(poses_cycle)], "facing": "right" if spk == "mert" else "left"},
                    other: {"visible": True, "expr": "normal", "pose": "idle", "facing": "left" if other == "defne" else "right"},
                },
                "speech": {"speaker": spk, "text": sent},
            })

    clean_beats: List[Dict[str, Any]] = []
    for idx, b in enumerate(raw_beats):
        if not isinstance(b, dict):
            continue
        nb = dict(b)
        nb["id"] = str(nb.get("id") or f"B{idx + 1:02d}")
        cam = str(nb.get("camera") or "wide").strip()
        nb["camera"] = cam if cam in VALID_CAMERAS else "wide"

        sp = nb.get("speech")
        if isinstance(sp, dict):
            txt = str(sp.get("text") or "").strip()
            if txt:
                spk = str(sp.get("speaker") or "mert").strip().lower()
                nb["speech"] = {"speaker": spk if spk in DEFAULT_CAST else "mert", "text": txt}
            else:
                nb["speech"] = None
                nb["duration"] = max(0.6, float(nb.get("duration") or 1.0))
        else:
            nb["speech"] = None
            nb["duration"] = max(0.6, float(nb.get("duration") or 1.0))

        clean_chars: Dict[str, Any] = {}
        for cid, st in (nb.get("characters") or {}).items():
            c_key = str(cid).strip().lower()
            if c_key not in DEFAULT_CAST or not isinstance(st, dict):
                continue
            nst = dict(st)
            expr = str(nst.get("expr") or "normal").strip().lower()
            nst["expr"] = expr if expr in VALID_EXPRESSIONS else "normal"
            pose = str(nst.get("pose") or "idle").strip().lower()
            nst["pose"] = pose if pose in VALID_POSES else "idle"
            if "gait" in nst and str(nst["gait"]).strip().lower() not in VALID_GAITS:
                nst["gait"] = "walk_normal"
            if isinstance(nst.get("fx"), list):
                nst["fx"] = [str(f).strip().lower() for f in nst["fx"] if str(f).strip().lower() in VALID_FX]
            clean_chars[c_key] = nst
        nb["characters"] = clean_chars
        clean_beats.append(nb)

    if not clean_beats:
        clean_beats = [{
            "id": "B01",
            "camera": "two_shot",
            "characters": {"mert": {"visible": True, "expr": "happy", "pose": "wave", "facing": "right"}},
            "speech": {"speaker": "mert", "text": title},
        }]

    set_name = str(src.get("set") or "cafe").strip().lower()
    out: Dict[str, Any] = {
        **src,
        "id": raw_id,
        "title": title,
        "lang": str(src.get("lang") or language or "tr")[:2],
        "fps": 30,
        "set": set_name if set_name in VALID_SETS else "cafe",
        "show_subtitles": bool(src.get("show_subtitles", True) if show_subtitles is None else show_subtitles),
        "bgm": str(src.get("bgm") or "sneaky_snitch.mp3"),
        "bgm_level": str(bgm_level or src.get("bgm_level") or "subtle"),
        "hook_duration_sec": float(src.get("hook_duration_sec") or 4.5),
        "hook_lines": hook_lines,
        "beats": clean_beats,
    }
    return out


def load_episode(episode_arg: Union[str, Path, Dict[str, Any]]) -> Dict[str, Any]:
    if isinstance(episode_arg, dict):
        data = sanitize_episode_dict(episode_arg)
        errs = validate_episode(data)
        if errs:
            raise ValueError("Episode doğrulama hataları:\n- " + "\n- ".join(errs))
        return data
    p = Path(episode_arg)
    if not p.exists():
        cand = EPISODES_DIR / (str(episode_arg) if str(episode_arg).endswith(".json") else f"{episode_arg}.json")
        if cand.exists():
            p = cand
    if not p.exists():
        raise FileNotFoundError(f"Episode JSON bulunamadı: {episode_arg}")
    data = json.loads(p.read_text(encoding="utf-8"))
    errs = validate_episode(data)
    if errs:
        raise ValueError("Episode doğrulama hataları:\n- " + "\n- ".join(errs))
    return data


def produce_episode(
    episode_arg: Union[str, Path, Dict[str, Any]],
    preview: bool = False,
    dry_run_silence: bool = False,
    no_cache: bool = False,
    crf: int = 18,
    out_override: Optional[str] = None,
) -> Path:
    episode = load_episode(episode_arg)
    ep_id = str(episode["id"])
    fps = int(episode.get("fps", 30))
    cast = resolve_cast(episode)

    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    scratch_root = BASE_DIR / "scratch" / "puppet_comedy_jobs"
    scratch_root.mkdir(parents=True, exist_ok=True)

    node_bin = shutil.which("node")
    if not node_bin:
        raise RuntimeError("node bulunamadı.")

    with tempfile.TemporaryDirectory(prefix=f"{ep_id}_", dir=str(scratch_root)) as td:
        job_dir = Path(td).resolve()

        print(f"🎙️ [1/3] Yerel klon sesler hazırlanıyor ({ep_id})...")
        audio_info = build_episode_audio(
            episode=episode,
            job_dir=job_dir,
            fps=fps,
            use_cache=not no_cache,
            dry_run_silence=dry_run_silence,
        )

        # Write deterministic scene plan + lip-sync + captions for browser renderer
        scene_plan = {
            "id": ep_id,
            "title": episode["title"],
            "fps": fps,
            "duration_sec": audio_info["duration_sec"],
            "set": episode.get("set", "cafe"),
            "show_subtitles": episode.get("show_subtitles", True),
            "hook_lines": episode.get("hook_lines", []),
            "hook_duration_sec": episode.get("hook_duration_sec", 4.6),
            "cast": cast,
            "beats": audio_info["beats"],
        }
        (job_dir / "scene_plan.json").write_text(
            json.dumps(scene_plan, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
        (job_dir / "lip_env.json").write_text(
            json.dumps(audio_info["lip_env"]),
            encoding="utf-8",
        )
        (job_dir / "captions.json").write_text(
            json.dumps(audio_info["captions"], ensure_ascii=False, indent=2),
            encoding="utf-8",
        )

        render_mjs = RENDERER_DIR / "render.mjs"

        if preview:
            preview_out = Path(out_override).resolve() if out_override else (OUTPUT_DIR / f"{ep_id}_preview.jpg")
            print(f"🎨 [2/2] 12 karelik görsel önizleme üretiliyor -> {preview_out.name}...")
            subprocess.run(
                [
                    node_bin,
                    str(render_mjs),
                    f"--job-dir={job_dir}",
                    f"--preview-out={preview_out}",
                    "--count=12",
                    "--cols=6",
                ],
                check=True,
            )
            print(f"✅ Önizleme hazır: {preview_out}")
            return preview_out

        print("🎧 [2/3] Komedi SFX + fon müziği miksleniyor (-14 LUFS)...")
        mix_wav = job_dir / "mix.wav"
        mix_episode_audio(
            voice_wav=Path(audio_info["voice_wav"]),
            sfx_cues=audio_info["sfx_cues"],
            duration_sec=audio_info["duration_sec"],
            out_mix_wav=mix_wav,
            bgm_name=str(episode.get("bgm", "sneaky_snitch.mp3")),
            bgm_level=str(episode.get("bgm_level", "subtle")),
            words=(audio_info.get("words") or {}).get("words"),
        )

        out_mp4 = Path(out_override).resolve() if out_override else (OUTPUT_DIR / f"{ep_id}.mp4")
        print(f"🎬 [3/3] 1080x1920 @ {fps}fps render başlatılıyor ({audio_info['duration_sec']:.1f}s)...")
        subprocess.run(
            [
                node_bin,
                str(render_mjs),
                f"--job-dir={job_dir}",
                f"--out={out_mp4}",
                f"--audio={mix_wav}",
                f"--crf={crf}",
            ],
            check=True,
        )
        print(f"✅ Video hazır: {out_mp4}")
        return out_mp4


def main(argv: Optional[list[str]] = None) -> int:
    parser = argparse.ArgumentParser(description="2D Puppet Comedy Shorts Producer")
    parser.add_argument("--episode", required=True, help="Episode id or JSON path (e.g. ep01_diyetteyim)")
    parser.add_argument("--preview", action="store_true", help="Render 12-frame contact sheet JPEG instead of MP4")
    parser.add_argument("--dry-run-silence", action="store_true", help="Skip TTS and use silence placeholders (fast layout check)")
    parser.add_argument("--no-cache", action="store_true", help="Bypass per-line voice synthesis cache")
    parser.add_argument("--crf", type=int, default=18, help="H.264 CRF quality (default 18)")
    parser.add_argument("--out", default=None, help="Optional custom output path")
    args = parser.parse_args(argv)

    produce_episode(
        episode_arg=args.episode,
        preview=args.preview,
        dry_run_silence=args.dry_run_silence,
        no_cache=args.no_cache,
        crf=args.crf,
        out_override=args.out,
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
