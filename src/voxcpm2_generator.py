"""VoxCPM2 (mlx-community/VoxCPM2-8bit, Apache-2.0) emotional local TTS engine."""

from __future__ import annotations

import atexit
import hashlib
import json
import logging
import os
import platform
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import time
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import soundfile as sf

logger = logging.getLogger("VoxCPM2Generator")

BASE_DIR = Path(__file__).resolve().parent.parent
WORKER_SCRIPT = Path(__file__).resolve().parent / "voxcpm2_worker.py"
IDLE_UNLOAD_SECONDS = 600.0
SAMPLE_RATE = 48000
MAX_REF_DURATION_SEC = 18.0
TRIMMED_REF_DURATION_SEC = 14.0

VOXCPM2_EMOTION_PRESETS: Dict[str, Dict[str, Any]] = {
    "neutral": {
        "label": "Otomatik / Normal",
        "instruct": None,
        "cfg_value": 2.0,
        "aliases": ("normal", "nötr", "notr", "auto", "default"),
    },
    "whisper": {
        "label": "Fısıltı",
        "instruct": "whispering very softly in a hushed breathy voice, quiet secretive tone, slow tense pace",
        "cfg_value": 2.5,
        "aliases": ("fısıltı", "fisilti", "fısılda", "fisilda", "whispering"),
    },
    "angry": {
        "label": "Öfke",
        "instruct": "shouting angrily with intense fury, harsh aggressive loud voice, fast sharp confrontational tone",
        "cfg_value": 2.5,
        "aliases": ("öfke", "ofke", "öfkeli", "ofkeli", "kızgın", "kizgin", "sinirli", "furious"),
    },
    "scared": {
        "label": "Korku",
        "instruct": "terrified trembling panicked voice, breathless anxious fear, urgent shaky tone",
        "cfg_value": 2.4,
        "aliases": ("fear", "korku", "korkmuş", "korkmus", "panik", "fearful", "terrified"),
    },
    "happy": {
        "label": "Mutluluk",
        "instruct": "overjoyed excited happy voice, bright enthusiastic warm smiling tone, energetic upbeat pace",
        "cfg_value": 2.4,
        "aliases": ("mutlu", "mutluluk", "sevinç", "sevinc", "neşeli", "neseli", "joyful"),
    },
    "excited": {
        "label": "Heyecanlı",
        "instruct": "very excited energetic enthusiastic voice, dynamic lively fast upbeat tone",
        "cfg_value": 2.4,
        "aliases": ("heyecan", "heyecanlı", "heyecanli", "coşkulu", "coskulu"),
    },
    "sad": {
        "label": "Hüzün / Üzgün",
        "instruct": "deeply sad heartbroken sorrowful voice, slow quiet melancholic emotional tone",
        "cfg_value": 2.4,
        "aliases": ("üzgün", "uzgun", "hüzün", "huzun", "hüzünlü", "huzunlu", "kederli"),
    },
    "dramatic": {
        "label": "Dramatik / Gizemli",
        "instruct": "deep dramatic mysterious suspenseful documentary voice, tense serious slow gravitas",
        "cfg_value": 2.3,
        "aliases": ("gizemli", "mysterious", "gerilim", "ciddi", "dramatik"),
    },
    "laughing": {
        "label": "Kahkaha / Neşeli",
        "instruct": "warm laughing cheerful amused voice, lighthearted joyful chuckle",
        "cfg_value": 2.4,
        "aliases": ("kahkaha", "gülerek", "gulerek", "eğlenceli", "eglenceli", "laugh"),
    },
}


def _tr_lower(text: str) -> str:
    return text.replace("İ", "i").replace("I", "ı").lower().strip()


def _ascii_fold(text: str) -> str:
    table = str.maketrans("çğıöşüÇĞİÖŞÜ", "cgiosuCGIOSU")
    return _tr_lower(text).translate(table)


_ALIAS_TO_EMOTION: Dict[str, str] = {}
for _key, _spec in VOXCPM2_EMOTION_PRESETS.items():
    for _cand in (_key, *(_spec.get("aliases") or ())):
        _ALIAS_TO_EMOTION[_tr_lower(_cand)] = _key
        _ALIAS_TO_EMOTION[_ascii_fold(_cand)] = _key


def get_emotion_presets_for_ui() -> List[Dict[str, Any]]:
    """Return emotion preset metadata formatted for dashboard UI dropdowns."""
    return [
        {
            "id": key,
            "label": spec["label"],
            "aliases": list(spec.get("aliases") or []),
        }
        for key, spec in VOXCPM2_EMOTION_PRESETS.items()
    ]


def resolve_emotion_key(emotion: Optional[str]) -> Optional[str]:
    """Map any Turkish/English emotion alias to a canonical VOXCPM2_EMOTION_PRESETS key."""
    if not emotion:
        return None
    low = _tr_lower(str(emotion))
    if low in _ALIAS_TO_EMOTION:
        return _ALIAS_TO_EMOTION[low]
    folded = _ascii_fold(str(emotion))
    return _ALIAS_TO_EMOTION.get(folded)


def _preset_for_emotion(emotion: Optional[str], custom_instruct: Optional[str] = None) -> Tuple[str, Optional[str], float]:
    if custom_instruct and str(custom_instruct).strip():
        return (resolve_emotion_key(emotion) or "custom", str(custom_instruct).strip(), 2.4)
    key = resolve_emotion_key(emotion) or "neutral"
    spec = VOXCPM2_EMOTION_PRESETS.get(key, VOXCPM2_EMOTION_PRESETS["neutral"])
    return key, spec["instruct"], float(spec["cfg_value"])


def analyze_text_emotion(text: str, style: str = "default") -> str:
    """Lightweight keyword-based Turkish/English emotion detector for untagged text."""
    t_low = _tr_lower(text or "")
    if not t_low:
        return "neutral"

    def _has_any(words: List[str]) -> bool:
        for kw in words:
            if re.search(rf"(?<!\w){re.escape(kw)}(?!\w)", t_low):
                return True
        return False

    if _has_any(["şşş", "şşt", "psst", "fısır", "fısılda", "fısıldadı", "sessizce", "gizlice", "çaktırma"]):
        return "whisper"
    if _has_any(["haha", "ahah", "hehe", "kahkaha"]):
        return "laughing"
    if _has_any(["yeter artık", "defol", "saçmalama", "ne yaptığını sanıyorsun", "hain", "bıktım", "sus artık", "angry", "furious"]):
        return "angry"
    if _has_any(["imdat", "olamaz", "korku", "dehşet", "kaçın", "merdivenlerden", "terrified", "scared", "panic"]):
        return "scared"
    if _has_any(["başardık", "harika bir haber", "inanamıyorum", "çok mutluyum", "yaşasın", "happy", "overjoyed"]):
        return "happy"
    if _has_any(["üzgünüm", "hüzün", "kayıp", "yalnız", "veda", "hoşça kal", "gözyaşı", "sad", "heartbroken"]):
        return "sad"
    if _has_any(["inanılmaz", "şok", "mükemmel", "süper", "heyecan", "excited", "amazing"]):
        return "excited"
    if style == "storytelling" and _has_any(["karanlık", "sır", "gizem", "tehlike", "geri sayım", "yasak", "imkansız"]):
        return "dramatic"
    return "neutral"


_BRACKET_TAG_RE = re.compile(r"\[([^\[\]]{1,120})\]")


def _parse_bracket_tag(raw_tag: str) -> Optional[Tuple[str, Optional[str], float]]:
    """Return (emotion_key, instruct, cfg_value) if raw_tag is a recognized emotion/instruct tag."""
    inner = raw_tag.strip()
    if not inner:
        return None
    if ":" in inner:
        prefix, val = inner.split(":", 1)
        if _ascii_fold(prefix) in ("instruct", "stil", "style", "ton", "tone") and val.strip():
            return ("custom", val.strip(), 2.4)
    key = resolve_emotion_key(inner)
    if key is not None:
        return _preset_for_emotion(key)
    return None


def strip_emotion_tags(text: str) -> str:
    """Remove recognized inline emotion tags like [fısıltı], [angry], [instruct: ...] cleanly."""
    if not text:
        return ""

    def _repl(match: re.Match) -> str:
        if _parse_bracket_tag(match.group(1)) is not None:
            return " "
        return match.group(0)

    cleaned = _BRACKET_TAG_RE.sub(_repl, text)
    return re.sub(r"\s+", " ", cleaned).strip()


def parse_emotion_segments(
    text: str,
    default_emotion: Optional[str] = None,
    default_instruct: Optional[str] = None,
    style: str = "default",
) -> List[Dict[str, Any]]:
    """Split text on inline [emotion] / [instruct: ...] tags into ordered synthesis segments."""
    raw = str(text or "").strip()
    if not raw:
        return []

    has_explicit_default = bool(
        (default_instruct and str(default_instruct).strip())
        or (default_emotion and _tr_lower(str(default_emotion)) not in ("", "auto"))
    )

    cur_key, cur_instruct, cur_cfg = _preset_for_emotion(default_emotion, default_instruct)
    segments: List[Dict[str, Any]] = []
    pos = 0
    found_any_tag = False

    for m in _BRACKET_TAG_RE.finditer(raw):
        parsed = _parse_bracket_tag(m.group(1))
        if parsed is None:
            continue
        found_any_tag = True
        before = raw[pos:m.start()].strip()
        if before:
            segments.append(
                {
                    "emotion": cur_key,
                    "instruct": cur_instruct,
                    "cfg_value": cur_cfg,
                    "text": before,
                }
            )
        cur_key, cur_instruct, cur_cfg = parsed
        pos = m.end()

    tail = raw[pos:].strip()
    if tail:
        if not found_any_tag and not has_explicit_default:
            detected = analyze_text_emotion(tail, style=style)
            cur_key, cur_instruct, cur_cfg = _preset_for_emotion(detected)
        segments.append(
            {
                "emotion": cur_key,
                "instruct": cur_instruct,
                "cfg_value": cur_cfg,
                "text": tail,
            }
        )

    return segments


def _split_sentence_chunks(text: str, max_words: int = 22, max_chars: int = 180) -> List[str]:
    """Split segment text into sentence-aligned chunks suited for VoxCPM2."""
    cleaned = re.sub(r"\s+", " ", (text or "").strip())
    if not cleaned:
        return []

    sentences = re.split(r"(?<=[.!?])\s+", cleaned)
    chunks: List[str] = []
    cur = ""

    def _flush_long_sentence(sent: str) -> List[str]:
        parts = re.split(r"(?<=[,;:])\s+", sent)
        out: List[str] = []
        buf = ""
        for part in parts:
            cand = f"{buf} {part}".strip() if buf else part
            if len(cand.split()) <= max_words and len(cand) <= max_chars:
                buf = cand
            else:
                if buf:
                    out.append(buf)
                words = part.split()
                if len(words) <= max_words and len(part) <= max_chars:
                    buf = part
                else:
                    for i in range(0, len(words), max_words):
                        sub = " ".join(words[i:i + max_words])
                        out.append(sub)
                    buf = ""
        if buf:
            out.append(buf)
        return out

    for sent in sentences:
        sent = sent.strip()
        if not sent:
            continue
        if len(sent.split()) > max_words or len(sent) > max_chars:
            if cur:
                chunks.append(cur)
                cur = ""
            chunks.extend(_flush_long_sentence(sent))
            continue

        cand = f"{cur} {sent}".strip() if cur else sent
        if len(cand.split()) <= max_words and len(cand) <= max_chars:
            cur = cand
        else:
            if cur:
                chunks.append(cur)
            cur = sent

    if cur:
        chunks.append(cur)
    return chunks


def prepare_reference_wav(audio_prompt_path: Optional[str]) -> Optional[str]:
    """Resolve `.pt` or long `.wav` reference into a clean <=18s WAV for VoxCPM2 cloning."""
    if not audio_prompt_path:
        return None

    cand = Path(str(audio_prompt_path))
    if cand.suffix.lower() == ".pt" or not cand.is_file():
        sibling_wav = cand.parent / "voice.wav"
        if sibling_wav.is_file():
            cand = sibling_wav
        elif not cand.is_file():
            return None

    if cand.suffix.lower() == ".pt":
        return None

    try:
        info = sf.info(str(cand))
        dur = float(info.duration or 0.0)
    except Exception:
        dur = 0.0

    if 0.2 <= dur <= MAX_REF_DURATION_SEC:
        return str(cand)

    # Slice long reference WAV into a clean 14s mono 16kHz PCM clip and cache alongside clone
    target = cand.parent / "voxcpm_ref.wav"
    try:
        if target.is_file() and target.stat().st_size > 1000:
            return str(target)
        test_write_ok = os.access(str(cand.parent), os.W_OK)
    except Exception:
        test_write_ok = False

    if not test_write_ok:
        digest = hashlib.sha1(str(cand.resolve()).encode("utf-8")).hexdigest()[:10]
        target = Path(tempfile.gettempdir()) / f"voxcpm_ref_{digest}.wav"
        if target.is_file() and target.stat().st_size > 1000:
            return str(target)

    tmp_out = target.with_suffix(".tmp.wav")
    try:
        subprocess.run(
            [
                "ffmpeg", "-y",
                "-i", str(cand),
                "-ss", "0",
                "-t", f"{TRIMMED_REF_DURATION_SEC:.1f}",
                "-ac", "1",
                "-ar", "16000",
                "-c:a", "pcm_s16le",
                str(tmp_out),
            ],
            capture_output=True,
            check=True,
            timeout=30,
        )
        if tmp_out.is_file() and tmp_out.stat().st_size > 1000:
            shutil.move(str(tmp_out), str(target))
            return str(target)
    except Exception as exc:
        logger.warning(f"[VoxCPM2] Referans ses kırpılamadı ({cand}): {exc}")
        try:
            tmp_out.unlink(missing_ok=True)
        except Exception:
            pass

    return str(cand)


def _concat_wavs_with_silence(wav_paths: List[Path], output_path: Path, gap_sec: float = 0.22, sr: int = SAMPLE_RATE) -> float:
    """Concatenate WAV chunks with silence gaps into a single 48kHz mono PCM_16 WAV."""
    output_path.parent.mkdir(parents=True, exist_ok=True)
    if not wav_paths:
        raise ValueError("Birleştirilecek ses parçası yok.")

    cmd = ["ffmpeg", "-y"]
    for p in wav_paths:
        cmd.extend(["-i", str(p)])

    filter_parts: List[str] = []
    concat_inputs: List[str] = []
    n = len(wav_paths)
    has_gap = gap_sec > 0.005 and n > 1
    for i in range(n):
        filter_parts.append(f"[{i}:a]aformat=sample_rates={sr}:channel_layouts=mono[a{i}]")
        concat_inputs.append(f"[a{i}]")
        if has_gap and i < n - 1:
            filter_parts.append(f"aevalsrc=0:d={gap_sec:.3f}:s={sr}:c=mono[s{i}]")
            concat_inputs.append(f"[s{i}]")

    total_segments = (2 * n - 1) if has_gap else n
    filter_complex = ";".join(filter_parts) + ";" + "".join(concat_inputs) + f"concat=n={total_segments}:v=0:a=1[out]"
    cmd.extend(["-filter_complex", filter_complex, "-map", "[out]", "-c:a", "pcm_s16le", str(output_path)])
    subprocess.run(cmd, capture_output=True, check=True, timeout=120)
    return float(sf.info(str(output_path)).duration or 0.0)


class VoxCPM2AudioGenerator:
    """Local 48kHz emotional voice-cloning engine backed by a persistent MLX worker."""

    _worker_proc: Optional[subprocess.Popen] = None
    _worker_lock = threading.Lock()
    _idle_timer: Optional[threading.Timer] = None
    _log_fh: Optional[Any] = None

    @staticmethod
    def resolve_worker_python() -> Optional[Path]:
        """Locate the Python 3.12 MLX environment executable."""
        candidates = []
        env_py = os.environ.get("VOXCPM2_PYTHON")
        if env_py:
            candidates.append(Path(env_py))
        candidates.extend(
            [
                BASE_DIR / ".venv-voxcpm" / "bin" / "python",
                BASE_DIR / ".venv-fish" / "bin" / "python",
            ]
        )
        for cand in candidates:
            if cand.is_file():
                return cand
        return None

    @classmethod
    def is_available(cls) -> bool:
        """Return True on Apple Silicon macOS when the isolated MLX environment exists."""
        if sys.platform != "darwin" or platform.machine().lower() != "arm64":
            return False
        if not WORKER_SCRIPT.is_file():
            return False
        return cls.resolve_worker_python() is not None

    @classmethod
    def _reset_idle_timer_locked(cls) -> None:
        if cls._idle_timer is not None:
            try:
                cls._idle_timer.cancel()
            except Exception:
                pass
            cls._idle_timer = None
        timer = threading.Timer(IDLE_UNLOAD_SECONDS, cls.unload)
        timer.daemon = True
        timer.start()
        cls._idle_timer = timer

    @classmethod
    def _ensure_worker_locked(cls) -> subprocess.Popen:
        if cls._worker_proc is not None and cls._worker_proc.poll() is None:
            return cls._worker_proc

        py_exe = cls.resolve_worker_python()
        if not py_exe:
            raise RuntimeError("VoxCPM2 MLX Python ortamı (.venv-fish / .venv-voxcpm) bulunamadı.")
        if not WORKER_SCRIPT.is_file():
            raise FileNotFoundError(f"VoxCPM2 worker betiği bulunamadı: {WORKER_SCRIPT}")

        log_path = Path(tempfile.gettempdir()) / "voxcpm2_worker.log"
        if cls._log_fh is not None:
            try:
                cls._log_fh.close()
            except Exception:
                pass
        cls._log_fh = open(log_path, "a", encoding="utf-8")

        cls._worker_proc = subprocess.Popen(
            [str(py_exe), "-u", str(WORKER_SCRIPT)],
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=cls._log_fh,
            text=True,
            encoding="utf-8",
            bufsize=1,
        )
        logger.info(f"[VoxCPM2] MLX worker başlatıldı (pid={cls._worker_proc.pid})")
        return cls._worker_proc

    @classmethod
    def unload(cls) -> None:
        """Gracefully terminate the persistent MLX worker to release unified memory."""
        with cls._worker_lock:
            if cls._idle_timer is not None:
                try:
                    cls._idle_timer.cancel()
                except Exception:
                    pass
                cls._idle_timer = None

            proc = cls._worker_proc
            cls._worker_proc = None
            if proc is not None and proc.poll() is None:
                try:
                    if proc.stdin:
                        proc.stdin.write(json.dumps({"cmd": "shutdown"}) + "\n")
                        proc.stdin.flush()
                    proc.wait(timeout=4)
                except Exception:
                    try:
                        proc.terminate()
                        proc.wait(timeout=3)
                    except Exception:
                        proc.kill()
                logger.info("[VoxCPM2] MLX worker kapatıldı.")

            if cls._log_fh is not None:
                try:
                    cls._log_fh.close()
                except Exception:
                    pass
                cls._log_fh = None

    @classmethod
    def _call_worker(cls, payload: Dict[str, Any]) -> Dict[str, Any]:
        with cls._worker_lock:
            last_err: Optional[Exception] = None
            for attempt in range(2):
                proc = cls._ensure_worker_locked()
                try:
                    assert proc.stdin is not None and proc.stdout is not None
                    proc.stdin.write(json.dumps(payload, ensure_ascii=False) + "\n")
                    proc.stdin.flush()
                    raw_resp = proc.stdout.readline()
                    if not raw_resp:
                        raise EOFError("VoxCPM2 worker beklenmedik şekilde kapandı.")
                    cls._reset_idle_timer_locked()
                    return json.loads(raw_resp)
                except Exception as exc:
                    last_err = exc
                    logger.warning(f"[VoxCPM2] Worker iletişim denemesi {attempt + 1} başarısız: {exc}")
                    dead = cls._worker_proc
                    cls._worker_proc = None
                    if dead is not None:
                        try:
                            dead.kill()
                        except Exception:
                            pass
            raise RuntimeError(f"VoxCPM2 worker yanıt vermedi: {last_err}")

    def generate(
        self,
        text: str,
        lang: str,
        output_path: str,
        audio_prompt_path: Optional[str] = None,
        scenes: Optional[List[Dict[str, Any]]] = None,
        style: str = "default",
        role: Optional[str] = None,
        emotion: Optional[str] = None,
        instruct: Optional[str] = None,
        seed: Optional[int] = None,
    ) -> Tuple[bool, List[Dict[str, Any]]]:
        """Synthesize text or scene list via VoxCPM2 controllable cloning. Returns (ok, boundaries)."""
        del role
        if not self.is_available():
            logger.warning("[VoxCPM2] Bu platformda kullanılamıyor (Apple Silicon + .venv-fish gerekli).")
            return False, []

        lang_id = (lang or "tr").lower().strip()
        ref_wav = prepare_reference_wav(audio_prompt_path)
        out_p = Path(output_path).resolve()
        out_p.parent.mkdir(parents=True, exist_ok=True)

        def _normalize_chunk(txt: str) -> str:
            if lang_id == "tr":
                try:
                    from text_normalizer import normalize_turkish_tts_text
                except ImportError:
                    from src.text_normalizer import normalize_turkish_tts_text
                txt = normalize_turkish_tts_text(txt)
            txt = re.sub(r"[\*#_~`]", "", txt)
            txt = re.sub(r"\s+", " ", txt).strip()
            return txt

        try:
            with tempfile.TemporaryDirectory(prefix="voxcpm2_gen_") as td:
                td_path = Path(td)
                chunk_idx = 0

                def _synth_text_block(
                    block_text: str,
                    block_emotion: Optional[str],
                    block_instruct: Optional[str],
                    block_out: Path,
                ) -> float:
                    nonlocal chunk_idx
                    segs = parse_emotion_segments(
                        block_text,
                        default_emotion=block_emotion,
                        default_instruct=block_instruct,
                        style=style,
                    )
                    if not segs:
                        return 0.0

                    piece_paths: List[Path] = []
                    for seg in segs:
                        norm_seg = _normalize_chunk(seg["text"])
                        if not norm_seg:
                            continue
                        sub_chunks = _split_sentence_chunks(norm_seg)
                        for sub in sub_chunks:
                            c_path = td_path / f"chunk_{chunk_idx:04d}.wav"
                            chunk_idx += 1
                            resp = self._call_worker(
                                {
                                    "cmd": "synth",
                                    "text": sub,
                                    "ref_audio": ref_wav,
                                    "output_path": str(c_path),
                                    "instruct": seg["instruct"],
                                    "cfg_value": float(seg["cfg_value"]),
                                    "inference_timesteps": 15,
                                    "seed": seed,
                                }
                            )
                            if not resp.get("ok") or not c_path.is_file() or c_path.stat().st_size < 500:
                                raise RuntimeError(resp.get("error") or "VoxCPM2 parça ses üretemedi")
                            piece_paths.append(c_path)

                    if not piece_paths:
                        return 0.0
                    return _concat_wavs_with_silence(piece_paths, block_out, gap_sec=0.22, sr=SAMPLE_RATE)

                boundaries: List[Dict[str, Any]] = []
                if scenes:
                    scene_wavs: List[Path] = []
                    cursor_sec = 0.0
                    scene_gap = 0.30
                    for idx, sc in enumerate(scenes):
                        if not isinstance(sc, dict):
                            continue
                        sc_text = str(sc.get("narration") or sc.get("text") or "").strip()
                        if not sc_text:
                            continue
                        sc_emo = sc.get("emotion") or sc.get("voiceEmotion") or emotion
                        sc_inst = sc.get("instruct") or instruct
                        sc_wav = td_path / f"scene_{idx:03d}.wav"
                        dur = _synth_text_block(sc_text, sc_emo, sc_inst, sc_wav)
                        if dur > 0.0 and sc_wav.is_file():
                            if scene_wavs:
                                cursor_sec += scene_gap
                            start_t = round(cursor_sec, 3)
                            end_t = round(cursor_sec + dur, 3)
                            boundaries.append({
                                "text": strip_emotion_tags(sc_text),
                                "offset": start_t,
                                "duration": round(dur + scene_gap, 3),
                                "scene_idx": idx,
                                "scene_index": idx,
                                "start": start_t,
                                "end": end_t,
                                "pause_duration": scene_gap,
                            })
                            cursor_sec = end_t
                            scene_wavs.append(sc_wav)
                    if scene_wavs:
                        _concat_wavs_with_silence(scene_wavs, out_p, gap_sec=scene_gap, sr=SAMPLE_RATE)
                        return out_p.is_file() and out_p.stat().st_size > 500, boundaries

                dur = _synth_text_block(text, emotion, instruct, out_p)
                ok = dur > 0.0 and out_p.is_file() and out_p.stat().st_size > 500
                return ok, boundaries
        except Exception as exc:
            logger.error(f"[VoxCPM2] Sentez hatası: {exc}", exc_info=True)
            return False, []


atexit.register(VoxCPM2AudioGenerator.unload)
