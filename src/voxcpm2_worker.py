"""Persistent local MLX worker for VoxCPM2-8bit speech synthesis.

Runs inside `.venv-fish` (Python 3.12 + mlx-audio) and communicates over
line-delimited JSON on stdin/stdout. All model/framework output is redirected
to stderr so stdout remains strictly machine-readable JSON.
"""

from __future__ import annotations

import contextlib
import json
import sys
import traceback
from pathlib import Path

MODEL_ID = "mlx-community/VoxCPM2-8bit"
_MODEL = None


def _get_model():
    global _MODEL
    if _MODEL is None:
        from mlx_audio.tts.utils import load_model

        with contextlib.redirect_stdout(sys.stderr):
            _MODEL = load_model(MODEL_ID)
    return _MODEL


def _handle_synth(req: dict) -> dict:
    import mlx.core as mx
    import numpy as np
    import soundfile as sf

    text = str(req.get("text") or "").strip()
    if not text:
        return {"ok": False, "error": "Metin boş olamaz."}

    ref_audio = req.get("ref_audio")
    if ref_audio:
        ref_path = Path(str(ref_audio))
        if not ref_path.is_file():
            return {"ok": False, "error": f"Referans ses bulunamadı: {ref_path}"}
        ref_audio = str(ref_path)
    else:
        ref_audio = None

    output_path = Path(str(req.get("output_path") or "")).resolve()
    if not str(output_path):
        return {"ok": False, "error": "Çıktı yolu belirtilmedi."}
    output_path.parent.mkdir(parents=True, exist_ok=True)

    instruct = req.get("instruct")
    instruct = str(instruct).strip() if instruct else None
    cfg_value = float(req.get("cfg_value") or 2.0)
    inference_timesteps = int(req.get("inference_timesteps") or 15)
    seed = req.get("seed")

    model = _get_model()

    with contextlib.redirect_stdout(sys.stderr):
        if seed is not None:
            mx.random.seed(int(seed))
        results = list(
            model.generate(
                text=text,
                ref_audio=ref_audio,
                instruct=instruct,
                cfg_value=cfg_value,
                inference_timesteps=inference_timesteps,
                warmup_patches=0,
                max_tokens=1500,
            )
        )

    if not results:
        return {"ok": False, "error": "VoxCPM2 ses çıktısı üretmedi."}

    res = results[0]
    audio_np = np.array(res.audio, dtype=np.float32).flatten()
    if audio_np.size == 0:
        return {"ok": False, "error": "VoxCPM2 boş ses dizisi döndürdü."}

    sr = int(getattr(res, "sample_rate", getattr(model, "sample_rate", 48000)))
    sf.write(str(output_path), audio_np, sr, subtype="PCM_16")
    dur = float(len(audio_np)) / float(max(1, sr))
    return {
        "ok": True,
        "output_path": str(output_path),
        "sample_rate": sr,
        "duration": round(dur, 4),
    }


def main() -> int:
    real_stdout = sys.stdout
    for raw_line in sys.stdin:
        line = raw_line.strip()
        if not line:
            continue
        try:
            req = json.loads(line)
        except Exception as exc:
            resp = {"ok": False, "error": f"Geçersiz JSON isteği: {exc}"}
            real_stdout.write(json.dumps(resp, ensure_ascii=False) + "\n")
            real_stdout.flush()
            continue

        cmd = str(req.get("cmd") or "").strip().lower()
        try:
            if cmd == "ping":
                resp = {"ok": True, "loaded": _MODEL is not None}
            elif cmd == "shutdown":
                resp = {"ok": True}
                real_stdout.write(json.dumps(resp, ensure_ascii=False) + "\n")
                real_stdout.flush()
                return 0
            elif cmd == "synth":
                resp = _handle_synth(req)
            else:
                resp = {"ok": False, "error": f"Bilinmeyen komut: {cmd}"}
        except Exception as exc:
            traceback.print_exc(file=sys.stderr)
            resp = {"ok": False, "error": str(exc)}

        real_stdout.write(json.dumps(resp, ensure_ascii=False) + "\n")
        real_stdout.flush()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
