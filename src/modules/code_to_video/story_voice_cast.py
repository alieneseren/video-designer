"""
Multi-Voice Local Clone Story Dialogue & Audio-Reactive Envelope Engine
- Parses explicit speaker tags ([ANLATICI], [ERKEK_1], [KADIN_1], [GIZEMLI], etc.)
  or automatically detects quoted character dialogue from plain story prose
- Synthesizes every role strictly via local VoiceCloneManager clones (zero Edge-TTS)
- Normalizes & concatenates turns into a unified -14 LUFS master narration track
- Extracts per-frame RMS loudness curve for audio-reactive 3D Blender host animation
- Tags Whisper captions with speaker role, display label, and speaker accent color
"""

from __future__ import annotations

from difflib import SequenceMatcher
import logging
import re
import subprocess
import tempfile
import threading
import uuid
from pathlib import Path
from typing import Any, Dict, List, Optional

import numpy as np
import soundfile as sf

logger = logging.getLogger("code_to_video.story_voice_cast")

_LOCAL_WHISPER_LOCK = threading.Lock()
_LOCAL_WHISPER_MODEL = None


def _get_local_whisper_model():
    """Lazily loads CPU int8 Faster-Whisper base model for real speech word alignment."""
    global _LOCAL_WHISPER_MODEL
    if _LOCAL_WHISPER_MODEL is not None:
        return _LOCAL_WHISPER_MODEL
    with _LOCAL_WHISPER_LOCK:
        if _LOCAL_WHISPER_MODEL is not None:
            return _LOCAL_WHISPER_MODEL
        try:
            from faster_whisper import WhisperModel
            _LOCAL_WHISPER_MODEL = WhisperModel("base", device="cpu", compute_type="int8")
            return _LOCAL_WHISPER_MODEL
        except Exception as exc:
            logger.warning(f"[STORY-CAST] faster_whisper unavailable, falling back to proportional words: {exc}")
            return None

ROLE_LABELS_TR: Dict[str, str] = {
    "narrator": "ANLATICI",
    "male_1": "ERKEK 1",
    "male_2": "ERKEK 2",
    "female_1": "KADIN 1",
    "female_2": "KADIN 2",
    "elder_mystery": "BİLGE / GİZEMLİ",
}

ROLE_LABELS_EN: Dict[str, str] = {
    "narrator": "NARRATOR",
    "male_1": "MALE 1",
    "male_2": "MALE 2",
    "female_1": "FEMALE 1",
    "female_2": "FEMALE 2",
    "elder_mystery": "ELDER / MYSTERY",
}

DEFAULT_SPEAKER_COLORS: Dict[str, str] = {
    "narrator": "#fbbf24",
    "male_1": "#38bdf8",
    "male_2": "#34d399",
    "female_1": "#f472b6",
    "female_2": "#c084fc",
    "elder_mystery": "#fb7185",
}

TAG_TO_ROLE: Dict[str, str] = {
    "anlatici": "narrator",
    "anlatıcı": "narrator",
    "narrator": "narrator",
    "sunucu": "narrator",
    "host": "narrator",
    "erkek": "male_1",
    "erkek_1": "male_1",
    "erkek1": "male_1",
    "male": "male_1",
    "male_1": "male_1",
    "male1": "male_1",
    "erkek_2": "male_2",
    "erkek2": "male_2",
    "male_2": "male_2",
    "male2": "male_2",
    "kadin": "female_1",
    "kadın": "female_1",
    "kadin_1": "female_1",
    "kadın_1": "female_1",
    "kadin1": "female_1",
    "kadın1": "female_1",
    "female": "female_1",
    "female_1": "female_1",
    "female1": "female_1",
    "kadin_2": "female_2",
    "kadın_2": "female_2",
    "kadin2": "female_2",
    "kadın2": "female_2",
    "female_2": "female_2",
    "female2": "female_2",
    "gizemli": "elder_mystery",
    "bilge": "elder_mystery",
    "yasli": "elder_mystery",
    "yaşlı": "elder_mystery",
    "elder": "elder_mystery",
    "mystery": "elder_mystery",
    "elder_mystery": "elder_mystery",
    "arkadas": "male_2",
    "arkadaş": "male_2",
    "kanka": "male_2",
    "friend": "male_2",
    "dost": "male_2",
    "baskahraman": "male_1",
    "başkahraman": "male_1",
    "protagonist": "male_1",
}

_TAG_LINE_RE = re.compile(r"^\s*\[([A-Za-zÇĞİÖŞÜçğıöşü0-9_\-\s]+)\]\s*:?\s*(.*)$")
_INLINE_TAG_RE = re.compile(r"\[([A-Za-zÇĞİÖŞÜçğıöşü0-9_\-\s]+)\]\s*:?\s*")
_QUOTE_RE = re.compile(r'(?:"([^"\n]{2,500})"|“([^”\n]{2,500})”|«([^»\n]{2,500})»)')

_FEMALE_CLUES = (
    "kadın", "kız", "genç kız", "anne", "abla", "prenses", "cadı", "kraliçe", "teyze",
    "woman", "girl", "she ", "mother", "her voice", "princess", "queen", "lady", "sister",
)
_ELDER_CLUES = (
    "yaşlı", "dede", "ihtiyar", "bilge", "gölge", "fısıld", "fısıltı", "ruh", "karanlık ses",
    "bekçi", "old man", "elder", "whisper", "shadow", "ghost", "wizard", "keeper", "croak",
)


def _norm_role(raw_tag: str) -> Optional[str]:
    key = re.sub(r"[\s\-]+", "_", (raw_tag or "").strip().lower())
    return TAG_TO_ROLE.get(key)


def _guess_quote_role(context_text: str, male_toggle: int) -> tuple[str, int]:
    low = f" {(context_text or '').lower()} "
    if any(cue in low for cue in _FEMALE_CLUES):
        return "female_1", male_toggle
    if any(cue in low for cue in _ELDER_CLUES):
        return "elder_mystery", male_toggle
    role = "male_1" if (male_toggle % 2 == 0) else "male_2"
    return role, male_toggle + 1


def _disambiguate_male_speaker_role(role: str, prev_narr_text: str, spoken_text: str) -> str:
    """Re-maps mislabelled [ERKEK_1] friend lines to male_2 when context clearly introduces a friend."""
    if role != "male_1":
        return role
    prev_low = f" {(prev_narr_text or '')[-180:].lower()} "
    seg_low = f" {(spoken_text or '').lower()} "
    protag_cues = (
        "kartımda bakiye", "benim yerime", "ali dedi", "ali sordu",
        "ali fısılda", "ali'nin titreyen", "ali titreyen", "yardım iste", "kusura bakma",
    )
    if any(k in seg_low or k in prev_low for k in protag_cues):
        return "male_1"
    prev_friend_cues = (
        "arkadaş", "kankası", "dostu", "akıl verdi", "yanına yaklaştı",
        "tüyo", "sınıf arkadaşı", "friend", "buddy", "classmate",
    )
    seg_friend_cues = (
        "kanka", "dostum", "oğlum", "kardeşim", "moruk", "biz de sana",
        "git numarasını iste", "al bu numarası", "o da seninle görüşmek istiyor",
        "seninle görüşmek", "bro ", "dude ",
    )
    if any(k in prev_low for k in prev_friend_cues) or any(k in seg_low for k in seg_friend_cues):
        return "male_2"
    return role


def sanitize_story_title(title: str) -> str:
    """Strips markdown wrappers (`**`, `#`) and Gemini heading prefixes (`VİDEO BAŞLIĞI:`)."""
    t = re.sub(r"\[[A-Za-zÇĞİÖŞÜçğıöşü0-9_\-\s]+\]\s*:?", " ", str(title or ""))
    t = re.sub(r"\u0307", "", t)
    t = re.sub(r"(?i)^\s*(?:gemini\s+(?:şunu\s+)?dedi|gemini\s+said)\s*:?\s*", "", t)
    t = re.sub(r"[*`#_~]+", "", t)
    t = re.sub(r"(?i)^\s*(?:v[iİ]deo\s+ba[şs]l[ıi][ğg][ıi]|ba[şs]l[ıi]k|title|konu)\s*:?\s*", "", t)
    return re.sub(r"\s+", " ", t).strip()


def sanitize_story_narration(text: str) -> str:
    """
    Removes Gemini UI headers, markdown labels, fenced code blocks, DOM 'Kod snippet'i' dumps,
    and trailing JSON storyboard payloads so TTS NEVER speaks code or technical JSON keys.
    """
    if not text:
        return ""
    s = str(text)
    # 1. Remove Markdown fenced code blocks (including ```story-scenes-json / ```json / ```tsx)
    s = re.sub(r"```[\s\S]*?```", " ", s)
    # 2. Cut DOM-extracted 'Kod snippet'i' / 'Code snippet' blocks and everything inside them
    s = re.sub(
        r"(?im)^\s*(?:kod\s+snippet['’]?i|code\s+snippet|story-scenes-json)\b[\s\S]*$",
        " ",
        s,
    )
    # 3. Cut any unfenced storyboard JSON tail containing technical storyboard keys
    s = re.sub(
        r"\{[\s\S]*?(?:\"(?:sets|custom_sets|flying_props|scene_beats|cues|flash_at|vehicles|cast)\"\s*:|\b(?:custom_sets|flying_props|scene_beats)\s*:)[\s\S]*$",
        " ",
        s,
    )
    # 4. Drop leading UI prefixes & standalone markdown title/label lines
    cleaned_lines: List[str] = []
    for raw_ln in s.splitlines():
        ln = raw_ln.strip()
        if not ln:
            continue
        # Normalize Turkish 'İ' lowercasing (which yields 'i\u0307' in Python .lower())
        low_ln = re.sub(r"\u0307", "", re.sub(r"[*`#_:\s]+", " ", ln).strip().lower())
        if re.match(r"^(?:gemini\s+(?:şunu\s+)?dedi|gemini\s+said)\b", low_ln):
            continue
        if re.match(r"^(?:video\s+ba[şs]l[ıi][ğg][ıi]|ba[şs]l[ıi]k|senaryo|sahne\s+plan[ıi]|k[ıi]sa\s+senaryo)\b", low_ln):
            # If the line only introduces a heading or title label, drop it from TTS narration
            if ":" in ln or len(low_ln.split()) <= 14:
                continue
        if low_ln in ("json", "story-scenes-json", "kod snippeti", "kod snippet i", "code snippet"):
            continue
        ln = re.sub(r"[*`]+", "", ln)
        ln = re.sub(r"^#+\s*", "", ln).strip()
        if ln:
            cleaned_lines.append(ln)
    out = "\n".join(cleaned_lines)
    out = re.sub(r"\n{3,}", "\n\n", out)
    return out.strip()


def parse_story_dialogue(text: str, default_role: str = "narrator") -> List[Dict[str, str]]:
    """
    Splits a story script into [{role, text}] dialogue turns.
    1. Respects explicit tags like [ANLATICI]:, [ERKEK_1]:, [KADIN_1]:, [GIZEMLI]:
    2. For untagged prose, detects quoted speech ("..." / “...” / «...») and assigns
       likely character roles from surrounding narrator cues while keeping narration in default_role.
    """
    clean = sanitize_story_narration(text)
    if not clean:
        return []

    # Check if inline or line-leading speaker tags exist
    tag_matches = [m for m in _INLINE_TAG_RE.finditer(clean) if _norm_role(m.group(1))]
    if tag_matches:
        turns: List[Dict[str, str]] = []
        last_narr_text = ""
        # Any text before first tag belongs to default_role
        pre = clean[: tag_matches[0].start()].strip()
        if pre:
            pre_clean = re.sub(r"\s+", " ", pre)
            turns.append({"role": default_role, "text": pre_clean})
            if default_role == "narrator":
                last_narr_text = pre_clean
        for idx, m in enumerate(tag_matches):
            role = _norm_role(m.group(1)) or default_role
            start = m.end()
            end = tag_matches[idx + 1].start() if idx + 1 < len(tag_matches) else len(clean)
            seg = re.sub(r"\s+", " ", clean[start:end]).strip()
            if seg:
                role = _disambiguate_male_speaker_role(role, last_narr_text, seg)
                if turns and turns[-1]["role"] == role:
                    turns[-1]["text"] += " " + seg
                else:
                    turns.append({"role": role, "text": seg})
                if role == "narrator":
                    last_narr_text = (last_narr_text + " " + seg).strip()
        return turns

    # Auto-split quoted dialogue vs narration when tags are absent
    turns = []
    pos = 0
    male_toggle = 0
    matches = list(_QUOTE_RE.finditer(clean))
    if not matches:
        # Also check em-dash dialogue lines: "— Kim var orada?"
        for line in clean.splitlines():
            ln = line.strip()
            if not ln:
                continue
            if ln.startswith(("—", "–", "- ")):
                spoken = ln.lstrip("—–- ").strip()
                role, male_toggle = _guess_quote_role(ln, male_toggle)
                if spoken:
                    turns.append({"role": role, "text": spoken})
            else:
                if turns and turns[-1]["role"] == default_role:
                    turns[-1]["text"] += " " + ln
                else:
                    turns.append({"role": default_role, "text": ln})
        return turns or [{"role": default_role, "text": clean}]

    for idx, qm in enumerate(matches):
        narr_before = clean[pos : qm.start()].strip()
        if narr_before:
            narr_clean = re.sub(r"\s+", " ", narr_before)
            if turns and turns[-1]["role"] == default_role:
                turns[-1]["text"] += " " + narr_clean
            else:
                turns.append({"role": default_role, "text": narr_clean})

        quote_body = next((g for g in qm.groups() if g), "").strip()
        if quote_body:
            next_ctx_end = matches[idx + 1].start() if idx + 1 < len(matches) else len(clean)
            ctx_window = clean[max(0, qm.start() - 55) : min(next_ctx_end, qm.end() + 55)]
            q_role, male_toggle = _guess_quote_role(ctx_window, male_toggle)
            turns.append({"role": q_role, "text": re.sub(r"\s+", " ", quote_body)})
        pos = qm.end()

    tail = clean[pos:].strip()
    if tail:
        tail_clean = re.sub(r"\s+", " ", tail)
        if turns and turns[-1]["role"] == default_role:
            turns[-1]["text"] += " " + tail_clean
        else:
            turns.append({"role": default_role, "text": tail_clean})

    return [t for t in turns if t.get("text")]


def compute_rms_amplitude_curve(wav_path: Path, fps: int = 24) -> List[float]:
    """Computes normalized 0.0..1.0 per-frame RMS loudness curve for audio-reactive Blender animation."""
    if not wav_path or not Path(wav_path).exists():
        return []
    try:
        samples, sr = sf.read(str(wav_path), dtype="float32")
        if samples.ndim > 1:
            samples = np.mean(samples, axis=1)
        if len(samples) == 0 or sr <= 0:
            return []
        hop = max(1, int(round(sr / float(max(1, fps)))))
        rms_vals: List[float] = []
        for i in range(0, len(samples), hop):
            chunk = samples[i : i + hop]
            rms_vals.append(float(np.sqrt(np.mean(chunk * chunk))))
        if not rms_vals:
            return []
        p95 = float(np.percentile(rms_vals, 95)) or float(max(rms_vals)) or 1e-4
        scale = max(1e-4, p95)
        return [round(min(1.0, max(0.0, v / scale)), 3) for v in rms_vals]
    except Exception as exc:
        logger.warning(f"[STORY-CAST] RMS curve extraction skipped: {exc}")
        return []


def extract_lip_envelope(wav_path: Path, fps: int = 30) -> List[float]:
    """Extracts 3-tap FIR-smoothed per-frame 0..1 lip-flap loudness envelope (zarf.py algorithm)."""
    if not wav_path or not Path(wav_path).exists():
        return []
    try:
        sr_env = 24000
        raw = subprocess.run(
            ["ffmpeg", "-v", "error", "-i", str(wav_path), "-ac", "1", "-ar", str(sr_env), "-f", "f32le", "-"],
            capture_output=True,
            check=True,
        ).stdout
        x = np.frombuffer(raw, np.float32)
        if len(x) == 0:
            return []
        hop = max(1, sr_env // max(1, int(fps)))
        n = max(1, len(x) // hop)
        rms = np.array([float(np.sqrt(np.mean(x[i * hop : (i + 1) * hop] ** 2))) for i in range(n)], dtype=np.float32)
        active = rms[rms > 1e-4]
        ref = float(np.percentile(active, 95)) if len(active) > 0 else 1.0
        env = np.clip(rms / max(1e-4, ref), 0.0, 1.0)
        if len(env) >= 3:
            env = np.convolve(env, np.array([0.25, 0.5, 0.25], dtype=np.float32), mode="same")
        env = np.where(env < 0.06, 0.0, env)
        return [round(float(v), 3) for v in env]
    except Exception as exc:
        logger.warning(f"[STORY-CAST] Lip envelope extraction skipped: {exc}")
        return []


def trim_speech_pauses_and_pace(
    in_wav: Path,
    out_wav: Path,
    text: str = "",
    tempo: float = 1.04,
    sr: int = 24000,
    pacing_profile: str = "staccato_viral",
) -> Dict[str, Any]:
    """
    Trims dead-air gaps and shapes dramatic pauses to ~125 WPM viral storytelling cadence:
    - `staccato_viral`: lead <= 0.03s, end 0.34s, dramatic (? / ! / <=4w punch / A./B.) 0.46s, comma 0.18s, mid 0.10s, tail 0.26s
    - `classic`: tighter 0.22s caps
    """
    in_wav = Path(in_wav).resolve()
    out_wav = Path(out_wav).resolve()
    out_wav.parent.mkdir(parents=True, exist_ok=True)
    eff_tempo = max(0.85, min(1.40, float(tempo or 1.0)))

    raw = subprocess.run(
        ["ffmpeg", "-v", "error", "-i", str(in_wav), "-ac", "1", "-ar", str(sr), "-f", "f32le", "-"],
        capture_output=True,
        check=True,
    ).stdout
    y = np.frombuffer(raw, np.float32).copy()
    if len(y) == 0:
        raise ValueError(f"Empty audio file: {in_wav}")

    hop = sr // 100  # 10 ms frames
    n_frames = len(y) // hop
    if n_frames > 0:
        fr = np.sqrt(np.mean(y[: n_frames * hop].reshape(-1, hop) ** 2, axis=1) + 1e-12)
        db = 20.0 * np.log10(fr)
        quiet = db < (float(np.percentile(db, 95)) - 40.0)
    else:
        quiet = np.zeros(0, dtype=bool)

    runs: List[tuple[int, int]] = []
    i = 0
    while i < len(quiet):
        if quiet[i]:
            j = i
            while j < len(quiet) and quiet[j]:
                j += 1
            runs.append((i * hop, min(len(y), j * hop)))
            i = j
        else:
            i += 1

    # Infer punctuation & punchy staccato sentence breaks proportionally from text
    tokens = [w for w in (text or "").split() if w]
    punc_times: List[tuple[float, str]] = []
    if tokens:
        tot_dur = len(y) / float(sr)
        sent_words = 0
        for idx_t, tok in enumerate(tokens):
            frac = (idx_t + 1) / float(len(tokens))
            stripped = tok.rstrip("\"'”»")
            sent_words += 1
            last_ch = stripped[-1:]
            if last_ch in "?!…" or (last_ch == "." and sent_words <= 4) or stripped in ("A.", "B."):
                kind = "dramatic"
                sent_words = 0
            elif last_ch == ".":
                kind = "end"
                sent_words = 0
            elif last_ch in ",;:":
                kind = "comma"
            else:
                kind = "mid"
            punc_times.append((frac * tot_dur, kind))

    def _pause_kind(t_mid: float) -> str:
        if not punc_times:
            return "comma"
        nearest = min(punc_times, key=lambda item: abs(item[0] - t_mid))
        return nearest[1]

    if pacing_profile == "classic":
        targets = {"lead": 0.03, "end": 0.22, "dramatic": 0.26, "comma": 0.14, "mid": 0.09, "tail": 0.22}
    else:
        targets = {"lead": 0.03, "end": 0.34, "dramatic": 0.46, "comma": 0.18, "mid": 0.10, "tail": 0.26}
    keep: List[tuple[int, int]] = []
    cur = 0
    trimmed_runs = 0
    for a, b in runs:
        dur = (b - a) / float(sr)
        if a == 0:
            k = "lead"
        elif b >= len(y) - hop:
            k = "tail"
        else:
            k = _pause_kind(((a + b) * 0.5) / float(sr))
        tgt = targets[k]
        if dur <= tgt + 0.02:
            continue
        tgt_samps = int(round(tgt * sr))
        half = tgt_samps // 2
        if k == "lead":
            cut_a, cut_b = cur, max(cur, b - tgt_samps)
        elif k == "tail":
            cut_a, cut_b = min(len(y), a + tgt_samps), b
        else:
            cut_a, cut_b = max(cur, a + half), min(len(y), b - half)
        if cut_b > cut_a:
            keep.append((cur, cut_a))
            cur = cut_b
            trimmed_runs += 1
    keep.append((cur, len(y)))

    xf = int(0.008 * sr)
    segments = [y[a:b].copy() for a, b in keep if b > a]
    if not segments:
        trimmed = y
    else:
        out_arr = segments[0]
        for seg in segments[1:]:
            if len(out_arr) > xf and len(seg) > xf:
                ramp = np.linspace(0.0, 1.0, xf, dtype=np.float32)
                out_arr[-xf:] = out_arr[-xf:] * (1.0 - ramp) + seg[:xf] * ramp
                seg = seg[xf:]
            out_arr = np.concatenate([out_arr, seg])
        trimmed = out_arr

    af_chain = []
    if abs(eff_tempo - 1.0) > 0.01:
        af_chain.append(f"atempo={eff_tempo:.3f}")
    af_chain.append("aformat=sample_rates=48000:channel_layouts=stereo")
    subprocess.run(
        [
            "ffmpeg",
            "-v",
            "error",
            "-y",
            "-f",
            "f32le",
            "-ar",
            str(sr),
            "-ac",
            "1",
            "-i",
            "-",
            "-af",
            ",".join(af_chain),
            "-ar",
            "48000",
            "-ac",
            "2",
            "-c:a",
            "pcm_s16le",
            str(out_wav),
        ],
        input=trimmed.astype(np.float32).tobytes(),
        check=True,
    )
    out_dur = float(sf.info(str(out_wav)).duration)
    return {
        "in_dur": round(len(y) / float(sr), 3),
        "trimmed_dur": round(len(trimmed) / float(sr), 3),
        "out_dur": round(out_dur, 3),
        "tempo": eff_tempo,
        "trimmed_runs": trimmed_runs,
    }


def _norm_tok(s: str) -> str:
    tr_map = str.maketrans("ÇĞİÖŞÜçğıöşü", "cgiosucgiosu")
    return re.sub(r"[^\w]", "", (s or "").translate(tr_map).lower())


def _align_words_with_whisper(
    audio_wav_path: Path,
    speaker_timeline: List[Dict[str, Any]],
    lang: str = "tr",
) -> Optional[Dict[int, tuple[float, float]]]:
    """
    Runs local Faster-Whisper word timestamps on audio_wav_path and aligns them back
    onto exact script tokens via SequenceMatcher (preserving exact spelling & turn bounds).
    Returns {flat_token_idx: (start_sec, end_sec)} or None if alignment quality is low.
    """
    if not audio_wav_path or not Path(audio_wav_path).exists():
        return None
    model = _get_local_whisper_model()
    if model is None:
        return None

    # Flatten script tokens with turn bounds
    script_items: List[Dict[str, Any]] = []
    for t_idx, turn in enumerate(speaker_timeline or []):
        s_sec = float(turn.get("start_sec", 0.0))
        e_sec = float(turn.get("end_sec", s_sec + 1.0))
        for tok in (turn.get("text") or "").split():
            if tok.strip():
                script_items.append(
                    {
                        "norm": _norm_tok(tok),
                        "turn_idx": t_idx,
                        "t_start": s_sec,
                        "t_end": e_sec,
                    }
                )
    if not script_items:
        return None

    try:
        lang_code = "en" if (lang or "tr").lower().startswith("en") else "tr"
        segs, _ = model.transcribe(
            str(audio_wav_path),
            language=lang_code,
            word_timestamps=True,
            vad_filter=False,
        )
        wh_words: List[tuple[str, float, float]] = []
        for seg in segs:
            for w in (getattr(seg, "words", None) or []):
                wn = _norm_tok(getattr(w, "word", ""))
                ws = float(getattr(w, "start", 0.0) or 0.0)
                we = float(getattr(w, "end", ws + 0.12) or (ws + 0.12))
                if wn:
                    wh_words.append((wn, ws, max(ws + 0.06, we)))
        if len(wh_words) < max(2, int(len(script_items) * 0.35)):
            return None
    except Exception as exc:
        logger.warning(f"[STORY-CAST] Whisper alignment skipped: {exc}")
        return None

    s_norms = [x["norm"] for x in script_items]
    w_norms = [w[0] for w in wh_words]
    sm = SequenceMatcher(None, s_norms, w_norms, autojunk=False)
    aligned: Dict[int, tuple[float, float]] = {}
    for tag, i1, i2, j1, j2 in sm.get_opcodes():
        if tag == "equal":
            for k in range(i2 - i1):
                _, ws, we = wh_words[j1 + k]
                aligned[i1 + k] = (ws, we)
        elif tag == "replace" and (i2 - i1) == (j2 - j1):
            for k in range(i2 - i1):
                # Accept tight fuzzy root matches (common in Turkish agglutination)
                if SequenceMatcher(None, s_norms[i1 + k], w_norms[j1 + k]).ratio() >= 0.45:
                    _, ws, we = wh_words[j1 + k]
                    aligned[i1 + k] = (ws, we)

    if len(aligned) < max(2, int(len(script_items) * 0.35)):
        return None

    # Clamp each matched word strictly inside its own speaker turn bounds
    out: Dict[int, tuple[float, float]] = {}
    for idx, (ws, we) in aligned.items():
        meta = script_items[idx]
        lo = max(0.0, meta["t_start"] - 0.04)
        hi = max(lo + 0.15, meta["t_end"] + 0.08)
        cw_s = min(hi - 0.08, max(lo, ws))
        cw_e = min(hi, max(cw_s + 0.08, we))
        out[idx] = (cw_s, cw_e)
    return out


def build_word_timeline_json(
    speaker_timeline: List[Dict[str, Any]],
    total_duration_sec: Optional[float] = None,
    audio_wav_path: Optional[Path] = None,
    lang: str = "tr",
) -> Dict[str, Any]:
    """
    Produces Whisper-compatible words.json ({words: [{word, start, end, role, label, color, emphasis}], duration})
    using real Faster-Whisper word timestamps aligned to exact script spelling when audio_wav_path is provided,
    with proportional fallback inside each speaker turn.
    """
    aligned_map = _align_words_with_whisper(audio_wav_path, speaker_timeline, lang=lang) if audio_wav_path else None
    words_out: List[Dict[str, Any]] = []
    max_end = 0.0
    flat_idx = 0

    for t_idx, turn in enumerate(speaker_timeline or []):
        raw_text = (turn.get("text") or "").strip()
        if not raw_text:
            continue
        tokens = [tok.strip() for tok in raw_text.split() if tok.strip()]
        if not tokens:
            continue
        s_sec = float(turn.get("start_sec", 0.0))
        e_sec = float(turn.get("end_sec", s_sec + 1.0))
        win_start = (0.02 if t_idx == 0 else s_sec + 0.02)
        win_end = max(win_start + 0.20, e_sec - 0.04)
        usable = max(0.18, win_end - win_start)

        weights: List[float] = []
        for tok in tokens:
            alnum = sum(1 for ch in tok if ch.isalnum())
            w = float(max(2, alnum))
            if tok.endswith((".", "?", "!", "…")):
                w += 1.6
            elif tok.endswith((",", ";", ":")):
                w += 0.9
            weights.append(w)
        tot_w = max(1.0, sum(weights))
        cur = win_start
        role = turn.get("role", "narrator")
        label = turn.get("label", "ANLATICI")
        color = turn.get("color", "#fbbf24")
        display_name = turn.get("display_name") or ""

        # Collect proportional baseline + refine from aligned Whisper anchors
        turn_entries: List[Dict[str, Any]] = []
        for local_i, (tok, wt) in enumerate(zip(tokens, weights)):
            sl = (wt / tot_w) * usable
            w_end = min(win_end, cur + sl)
            global_i = flat_idx + local_i
            if aligned_map and global_i in aligned_map:
                a_s, a_e = aligned_map[global_i]
                ws, we = a_s, a_e
                has_anchor = True
            else:
                ws, we = cur, max(cur + 0.08, w_end)
                has_anchor = False
            is_emph = bool(
                any(ch.isdigit() for ch in tok)
                or tok.rstrip(".,!?:;").lower() in (
                    "bakın", "işte", "ama", "aslında", "sakın", "bir", "tek", "hemen",
                    "milyon", "milyar", "bin", "gün", "kalan", "uyarı", "onaylandı",
                    "kural", "seçtiniz", "yapsın", "yasak", "imkansız", "donup", "yok", "değil",
                )
                or (tok.rstrip(".,!?:;").isupper() and len(tok) > 2)
            )
            entry = {
                "word": tok,
                "start": ws,
                "end": we,
                "role": role,
                "label": label,
                "color": color,
                "emphasis": is_emph,
                "_anchor": has_anchor,
            }
            if display_name:
                entry["display_name"] = display_name
            turn_entries.append(entry)
            cur = w_end

        # Interpolate unmatched tokens smoothly between nearest matched anchors in same turn
        if aligned_map and any(e["_anchor"] for e in turn_entries):
            anchor_idxs = [i for i, e in enumerate(turn_entries) if e["_anchor"]]
            for i in range(len(turn_entries)):
                if turn_entries[i]["_anchor"]:
                    continue
                prev_a = max([a for a in anchor_idxs if a < i], default=None)
                next_a = min([a for a in anchor_idxs if a > i], default=None)
                span_lo = turn_entries[prev_a]["end"] if prev_a is not None else win_start
                span_hi = turn_entries[next_a]["start"] if next_a is not None else win_end
                if span_hi <= span_lo + 0.06:
                    span_hi = span_lo + 0.12
                k_start = (prev_a + 1) if prev_a is not None else 0
                k_end = next_a if next_a is not None else len(turn_entries)
                slot_cnt = max(1, k_end - k_start)
                pos_in_slot = i - k_start
                slot_dur = (span_hi - span_lo) / slot_cnt
                turn_entries[i]["start"] = span_lo + pos_in_slot * slot_dur
                turn_entries[i]["end"] = span_lo + (pos_in_slot + 1) * slot_dur

        # Enforce strictly monotonic non-overlapping times within turn
        prev_end = max(0.0, s_sec)
        for e in turn_entries:
            e.pop("_anchor", None)
            st = max(prev_end, float(e["start"]))
            en = max(st + 0.07, float(e["end"]))
            e["start"] = round(st, 3)
            e["end"] = round(en, 3)
            prev_end = en
            max_end = max(max_end, en)
            words_out.append(e)

        flat_idx += len(tokens)

    dur = round(float(total_duration_sec or max(max_end + 0.3, 1.0)), 3)
    return {"words": words_out, "duration": dur}


def synthesize_multi_voice_track(
    turns: List[Dict[str, str]],
    voice_cast: Dict[str, str],
    lang: str,
    out_wav: Path,
    speaker_colors: Optional[Dict[str, str]] = None,
    pause_sec: float = 0.28,
    fps: int = 24,
    trim_pauses: bool = False,
    viral_tempo: float = 1.0,
    pacing_profile: str = "staccato_viral",
) -> Dict[str, Any]:
    """
    Synthesizes each dialogue turn using ONLY local VoiceCloneManager clones,
    optionally caps dead air + applies viral tempo (bosluk_kes),
    normalizes each segment to 48kHz stereo -16 LUFS, concatenates with crisp pauses,
    and returns timeline + per-frame RMS amplitude_curve.
    """
    try:
        from src.voice_clone_manager import VoiceCloneManager
    except ImportError:
        from voice_clone_manager import VoiceCloneManager

    vcm = VoiceCloneManager()
    colors = {**DEFAULT_SPEAKER_COLORS, **(speaker_colors or {})}
    is_tr = (lang or "tr").lower().startswith("tr")
    labels_map = ROLE_LABELS_TR if is_tr else ROLE_LABELS_EN

    fallback_clone = (voice_cast or {}).get("narrator") or "vc_1792868444"
    valid_turns = [t for t in turns if (t.get("text") or "").strip()]
    if not valid_turns:
        raise ValueError("Sentezlenecek metin bulunamadı.")

    out_wav = Path(out_wav)
    out_wav.parent.mkdir(parents=True, exist_ok=True)
    eff_pause = max(0.05, float(pause_sec))

    speaker_timeline: List[Dict[str, Any]] = []
    roles_used: List[str] = []
    cur_sec = 0.0

    with tempfile.TemporaryDirectory(prefix="story_cast_") as td:
        td_path = Path(td)
        pause_wav = td_path / "pause.wav"
        subprocess.run(
            [
                "ffmpeg",
                "-y",
                "-f",
                "lavfi",
                "-i",
                "anullsrc=channel_layout=stereo:sample_rate=48000",
                "-t",
                f"{eff_pause:.3f}",
                "-c:a",
                "pcm_s16le",
                str(pause_wav),
            ],
            capture_output=True,
            check=True,
        )

        concat_entries: List[Path] = []
        for idx, turn in enumerate(valid_turns):
            role = turn.get("role") or "narrator"
            if role not in colors:
                role = "narrator"
            text_piece = turn["text"].strip()
            clone_id = (voice_cast or {}).get(role) or fallback_clone
            raw_turn = td_path / f"turn_{idx:03d}_raw.wav"
            paced_turn = td_path / f"turn_{idx:03d}_paced.wav"
            norm_turn = td_path / f"turn_{idx:03d}_norm.wav"

            ok = vcm.synthesize_speech(
                text=text_piece,
                output_path=str(raw_turn),
                lang=lang or "tr",
                clone_id=clone_id,
                style="storytelling",
                role=role,
            )
            if not ok or not raw_turn.exists() or raw_turn.stat().st_size < 500:
                if clone_id != fallback_clone:
                    ok = vcm.synthesize_speech(
                        text=text_piece,
                        output_path=str(raw_turn),
                        lang=lang or "tr",
                        clone_id=fallback_clone,
                        style="storytelling",
                        role=role,
                    )
            if not ok or not raw_turn.exists() or raw_turn.stat().st_size < 500:
                raise RuntimeError(f"Yerel klon seslendirme başarısız (rol={role}, clone={clone_id})")

            src_for_norm = raw_turn
            if trim_pauses or abs(float(viral_tempo or 1.0) - 1.0) > 0.01:
                try:
                    trim_speech_pauses_and_pace(
                        raw_turn,
                        paced_turn,
                        text=text_piece,
                        tempo=float(viral_tempo or 1.0),
                        pacing_profile=pacing_profile or "staccato_viral",
                    )
                    if paced_turn.exists() and paced_turn.stat().st_size > 500:
                        src_for_norm = paced_turn
                except Exception as trim_exc:
                    logger.warning(f"[STORY-CAST] Pause/tempo trim fallback for turn {idx}: {trim_exc}")

            subprocess.run(
                [
                    "ffmpeg",
                    "-y",
                    "-i",
                    str(src_for_norm),
                    "-af",
                    "aformat=sample_rates=48000:channel_layouts=stereo,highpass=f=65,loudnorm=I=-16:TP=-2.0:LRA=11",
                    "-ar",
                    "48000",
                    "-ac",
                    "2",
                    "-c:a",
                    "pcm_s16le",
                    str(norm_turn),
                ],
                capture_output=True,
                check=True,
                timeout=60,
            )

            info = sf.info(str(norm_turn))
            turn_dur = float(info.duration)
            start_s = round(cur_sec, 3)
            end_s = round(cur_sec + turn_dur, 3)
            speaker_timeline.append(
                {
                    "role": role,
                    "label": labels_map.get(role, role.upper()),
                    "color": colors.get(role, "#fbbf24"),
                    "clone_id": clone_id,
                    "start_sec": start_s,
                    "end_sec": end_s,
                    "text": text_piece,
                }
            )
            if role not in roles_used:
                roles_used.append(role)

            concat_entries.append(norm_turn)
            cur_sec = end_s
            if idx + 1 < len(valid_turns):
                concat_entries.append(pause_wav)
                cur_sec = round(cur_sec + eff_pause, 3)

        list_file = td_path / "concat_list.txt"
        list_file.write_text(
            "\n".join(f"file '{p.as_posix()}'" for p in concat_entries),
            encoding="utf-8",
        )
        subprocess.run(
            [
                "ffmpeg",
                "-y",
                "-f",
                "concat",
                "-safe",
                "0",
                "-i",
                str(list_file),
                "-ar",
                "48000",
                "-ac",
                "2",
                "-c:a",
                "pcm_s16le",
                str(out_wav),
            ],
            capture_output=True,
            check=True,
            timeout=90,
        )

    total_dur = round(sf.info(str(out_wav)).duration, 3) if out_wav.exists() else round(cur_sec, 3)
    amp_curve = extract_lip_envelope(out_wav, fps=fps)

    return {
        "wav_path": str(out_wav),
        "duration_sec": total_dur,
        "speaker_timeline": speaker_timeline,
        "amplitude_curve": amp_curve,
        "roles_used": roles_used,
    }


def tag_captions_with_speakers(
    captions: List[Dict[str, Any]],
    speaker_timeline: List[Dict[str, Any]],
    fps: int,
) -> List[Dict[str, Any]]:
    """Annotates each Whisper CaptionSegment with speakerRole, speakerLabel, and speakerColor."""
    if not captions or not speaker_timeline:
        return captions
    safe_fps = float(max(1, fps))
    tagged: List[Dict[str, Any]] = []
    for seg in captions:
        sf_f = int(seg.get("startFrame") or 0)
        df_f = int(seg.get("durationInFrames") or 2)
        mid_sec = (sf_f + df_f * 0.5) / safe_fps

        matched = speaker_timeline[0]
        best_dist = 1e9
        for turn in speaker_timeline:
            s_t = float(turn.get("start_sec", 0.0))
            e_t = float(turn.get("end_sec", 0.0))
            if s_t <= mid_sec <= e_t:
                matched = turn
                break
            dist = min(abs(mid_sec - s_t), abs(mid_sec - e_t))
            if dist < best_dist:
                best_dist = dist
                matched = turn

        copy_seg = dict(seg)
        copy_seg["speakerRole"] = matched.get("role", "narrator")
        copy_seg["speakerLabel"] = matched.get("label", "ANLATICI")
        copy_seg["speakerColor"] = matched.get("color", "#fbbf24")
        tagged.append(copy_seg)
    return tagged


def build_speaker_timeline_captions(
    speaker_timeline: List[Dict[str, Any]],
    fps: int,
    total_frames: int,
    max_words: int = 3,
) -> List[Dict[str, Any]]:
    """
    Builds frame-accurate, multi-speaker CaptionSegments directly from the measured
    turn timeline (`speaker_timeline`) so later voices are never dropped by Whisper VAD.
    """
    if not speaker_timeline:
        return []

    safe_fps = float(max(1, fps))
    max_frame = max(2, int(total_frames))
    max_w = max(1, int(max_words))
    captions: List[Dict[str, Any]] = []

    for turn in speaker_timeline:
        raw_text = (turn.get("text") or "").strip()
        if not raw_text:
            continue
        tokens = [t.strip() for t in raw_text.split() if t.strip()]
        if not tokens:
            continue

        s_sec = float(turn.get("start_sec", 0.0))
        e_sec = float(turn.get("end_sec", s_sec + 1.0))
        win_start = s_sec + 0.04
        win_end = max(win_start + 0.30, e_sec - 0.08)
        usable_s = max(0.25, win_end - win_start)

        weights: List[float] = []
        for tok in tokens:
            alnum_cnt = sum(1 for c in tok if c.isalnum())
            w = float(max(2, alnum_cnt))
            if tok.endswith((".", "?", "!", "…")):
                w += 2.5
            elif tok.endswith((",", ";", ":")):
                w += 1.2
            weights.append(w)

        total_wt = max(1.0, sum(weights))
        turn_words: List[Dict[str, Any]] = []
        cur_s = win_start
        prev_ef = 0
        for tok, wt in zip(tokens, weights):
            slice_s = (wt / total_wt) * usable_s
            sf = max(0, min(max_frame - 2, int(round(cur_s * safe_fps))))
            if prev_ef > sf and prev_ef < max_frame - 1:
                sf = prev_ef
            ef = max(sf + 1, min(max_frame, int(round((cur_s + slice_s) * safe_fps))))
            turn_words.append({"word": tok, "startFrame": sf, "endFrame": ef})
            prev_ef = ef
            cur_s += slice_s

        role = turn.get("role", "narrator")
        label = turn.get("label", "ANLATICI")
        color = turn.get("color", "#fbbf24")

        chunk: List[Dict[str, Any]] = []
        for w_item in turn_words:
            chunk.append(w_item)
            hit_sentence_end = w_item["word"].endswith((".", "?", "!", "…"))
            if len(chunk) >= max_w or (hit_sentence_end and len(chunk) >= 1):
                c_sf = chunk[0]["startFrame"]
                c_ef = max(c_sf + 2, min(max_frame, chunk[-1]["endFrame"]))
                captions.append(
                    {
                        "text": " ".join(x["word"] for x in chunk),
                        "startFrame": c_sf,
                        "durationInFrames": max(2, c_ef - c_sf),
                        "words": chunk,
                        "speakerRole": role,
                        "speakerLabel": label,
                        "speakerColor": color,
                    }
                )
                chunk = []
        if chunk:
            c_sf = chunk[0]["startFrame"]
            c_ef = max(c_sf + 2, min(max_frame, chunk[-1]["endFrame"]))
            captions.append(
                {
                    "text": " ".join(x["word"] for x in chunk),
                    "startFrame": c_sf,
                    "durationInFrames": max(2, c_ef - c_sf),
                    "words": chunk,
                    "speakerRole": role,
                    "speakerLabel": label,
                    "speakerColor": color,
                }
            )

    return captions
