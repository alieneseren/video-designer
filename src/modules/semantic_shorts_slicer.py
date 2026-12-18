"""
semantic_shorts_slicer.py
=========================
Meaningful Long-to-Shorts narrative segmentation engine.

Replaces naive arithmetic time-slicing with:
  1. Word-level speech transcription (Faster-Whisper with VAD + word timestamps)
  2. Acoustic silence intervals (`ffmpeg silencedetect`) & visual scene cuts (`scdet`)
  3. Complete grammatical sentence grouping (never cuts mid-sentence or mid-word)
  4. LLM Semantic Viral Arc Selection (Gemini 2.5 Flash / 2.0 Flash) with hook/payoff
     scoring, dangling-conjunction rejection, non-overlap guarantees, and dynamic hook titles
  5. Deterministic semantic fallback scorer so clean sentence-bounded Shorts still succeed
     even without external API access.
"""

from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple


_WHISPER_CACHE: Dict[str, Any] = {}

_DANGLING_STARTS_TR = {
    "ve", "ama", "fakat", "lakin", "ancak", "çünkü", "zira", "yani",
    "ayrıca", "üstelik", "buna", "bunu", "onun", "veya", "ya", "ki",
    "o", "bu", "şu",
}
_DANGLING_STARTS_EN = {
    "and", "but", "so", "because", "however", "then", "also", "plus",
    "moreover", "therefore", "though", "or", "yet",
}
_HOOK_CUES_TR = (
    "neden", "nasıl", "aslında", "sakın", "dikkat", "gerçek", "kim",
    "öl", "saat", "sıfır", "altmış", "unutma", "olamaz", "kırmızı", "yoksa",
)
_HOOK_CUES_EN = (
    "why", "how", "never", "secret", "truth", "wait", "impossible",
    "remember", "stop", "don't", "warning", "alert", "sixty", "because",
)


def _load_gemini_api_key(explicit_key: Optional[str] = None) -> str:
    if explicit_key and str(explicit_key).strip():
        return str(explicit_key).strip()
    env_k = os.environ.get("GEMINI_API_KEY", "").strip()
    if env_k:
        return env_k
    root = Path(__file__).resolve().parent.parent.parent
    settings_p = root / "config" / "settings.json"
    if settings_p.exists():
        try:
            sdata = json.loads(settings_p.read_text(encoding="utf-8"))
            k = str(sdata.get("gemini_api_key") or "").strip()
            if k:
                return k
        except Exception:
            pass
    env_p = root / ".env"
    if env_p.exists():
        try:
            for line in env_p.read_text(encoding="utf-8").splitlines():
                if line.strip().startswith("GEMINI_API_KEY="):
                    val = line.split("=", 1)[1].strip().strip('"').strip("'")
                    if val:
                        return val
        except Exception:
            pass
    return ""


def _get_whisper_model(model_size: str = "small"):
    if model_size not in _WHISPER_CACHE:
        from faster_whisper import WhisperModel
        _WHISPER_CACHE[model_size] = WhisperModel(model_size, device="cpu", compute_type="int8")
    return _WHISPER_CACHE[model_size]


def extract_word_transcript(
    video_path: str | Path,
    lang_hint: str = "auto",
    ffmpeg_bin: Optional[str] = None,
) -> Tuple[List[Dict[str, Any]], str]:
    """Extract word-level timestamps from video/audio via Faster-Whisper."""
    v_path = Path(video_path)
    if not v_path.exists():
        return [], ("tr" if lang_hint == "auto" else lang_hint)

    ff = ffmpeg_bin or shutil.which("ffmpeg") or "ffmpeg"
    tmp_wav = v_path.parent / f"_shorts_whisper_{os.getpid()}.wav"
    words: List[Dict[str, Any]] = []
    detected_lang = lang_hint if lang_hint in ("tr", "en") else "tr"

    try:
        subprocess.run(
            [ff, "-y", "-i", str(v_path), "-vn", "-ar", "16000", "-ac", "1", str(tmp_wav)],
            capture_output=True,
            timeout=120,
            check=True,
        )
        if not tmp_wav.exists() or tmp_wav.stat().st_size < 1000:
            return [], detected_lang

        lang_arg = lang_hint if lang_hint in ("tr", "en", "de", "fr", "es") else None
        model = _get_whisper_model("small")
        segs_iter, info = model.transcribe(
            str(tmp_wav),
            word_timestamps=True,
            vad_filter=True,
            vad_parameters={"min_silence_duration_ms": 220},
            language=lang_arg,
        )
        if getattr(info, "language", None):
            detected_lang = str(info.language)

        for seg in segs_iter:
            if getattr(seg, "words", None):
                for w in seg.words:
                    wt = str(w.word or "").strip()
                    if wt:
                        words.append({
                            "word": wt,
                            "start": round(float(w.start), 3),
                            "end": round(float(w.end), 3),
                        })
            elif getattr(seg, "text", "").strip():
                # Interpolate words cleanly if segment lacks word array
                parts = seg.text.strip().split()
                n = max(1, len(parts))
                s0, s1 = float(seg.start), float(seg.end)
                dt = max(0.05, s1 - s0) / n
                for idx, pw in enumerate(parts):
                    words.append({
                        "word": pw,
                        "start": round(s0 + idx * dt, 3),
                        "end": round(s0 + (idx + 1) * dt, 3),
                    })
    except Exception as exc:
        print(f"[SEMANTIC-SHORTS] Whisper deşifre uyarısı: {exc}")
    finally:
        try:
            tmp_wav.unlink(missing_ok=True)
        except Exception:
            pass

    return words, detected_lang


def words_from_transcription_segments(raw_segments: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """Convert cached transcription.json segment list into flat word-timestamp list."""
    words: List[Dict[str, Any]] = []
    for seg in raw_segments or []:
        seg_words = seg.get("words") or []
        if seg_words:
            for w in seg_words:
                wt = str(w.get("word") or "").strip()
                if wt:
                    words.append({
                        "word": wt,
                        "start": round(float(w.get("start", 0.0)), 3),
                        "end": round(float(w.get("end", 0.0)), 3),
                    })
        else:
            txt = str(seg.get("text") or "").strip()
            parts = txt.split()
            if not parts:
                continue
            s0 = float(seg.get("start", 0.0))
            s1 = float(seg.get("end", s0 + 0.5))
            dt = max(0.05, s1 - s0) / len(parts)
            for idx, pw in enumerate(parts):
                words.append({
                    "word": pw,
                    "start": round(s0 + idx * dt, 3),
                    "end": round(s0 + (idx + 1) * dt, 3),
                })
    return words


def detect_silences(
    video_path: str | Path,
    ffmpeg_bin: Optional[str] = None,
    noise_db: float = -32.0,
    min_dur: float = 0.22,
) -> List[Tuple[float, float]]:
    """Run ffmpeg silencedetect and return sorted `(start, end)` silence intervals."""
    ff = ffmpeg_bin or shutil.which("ffmpeg") or "ffmpeg"
    silences: List[Tuple[float, float]] = []
    try:
        res = subprocess.run(
            [
                ff, "-hide_banner", "-nostats", "-i", str(video_path),
                "-af", f"silencedetect=noise={noise_db}dB:d={min_dur}",
                "-f", "null", "-",
            ],
            capture_output=True,
            text=True,
            timeout=90,
        )
        cur_start: Optional[float] = None
        for line in res.stderr.splitlines():
            m_s = re.search(r"silence_start:\s*([0-9.]+)", line)
            if m_s:
                cur_start = float(m_s.group(1))
                continue
            m_e = re.search(r"silence_end:\s*([0-9.]+)", line)
            if m_e and cur_start is not None:
                s_end = float(m_e.group(1))
                if s_end > cur_start:
                    silences.append((round(cur_start, 3), round(s_end, 3)))
                cur_start = None
    except Exception as exc:
        print(f"[SEMANTIC-SHORTS] Sessizlik tarama uyarısı: {exc}")
    return silences


def detect_scene_cuts(
    video_path: str | Path,
    ffmpeg_bin: Optional[str] = None,
    threshold: float = 0.35,
) -> List[float]:
    """Detect visual shot boundaries quickly using downscaled scene-difference probing."""
    ff = ffmpeg_bin or shutil.which("ffmpeg") or "ffmpeg"
    cuts: List[float] = []
    try:
        res = subprocess.run(
            [
                ff, "-hide_banner", "-i", str(video_path),
                "-an", "-vf", f"scale=320:-2,select='gt(scene,{threshold})',showinfo",
                "-f", "null", "-",
            ],
            capture_output=True,
            text=True,
            timeout=60,
        )
        for line in res.stderr.splitlines():
            m = re.search(r"pts_time:([0-9.]+)", line)
            if m:
                t = round(float(m.group(1)), 3)
                if not cuts or (t - cuts[-1]) >= 0.4:
                    cuts.append(t)
    except Exception as exc:
        print(f"[SEMANTIC-SHORTS] Sahne geçişi tarama uyarısı: {exc}")
    return cuts


def _silence_overlap_at_gap(t0: float, t1: float, silences: List[Tuple[float, float]]) -> float:
    best = 0.0
    for s0, s1 in silences:
        ov = min(t1, s1) - max(t0, s0)
        if ov > best:
            best = ov
    return max(best, t1 - t0)


def build_sentence_units(
    words: List[Dict[str, Any]],
    silences: Optional[List[Tuple[float, float]]] = None,
    pause_split_sec: float = 0.75,
) -> List[Dict[str, Any]]:
    """Group word timestamps into clean grammatical sentences with exact boundary pauses."""
    if not words:
        return []

    sil_list = silences or []
    raw_groups: List[List[Dict[str, Any]]] = []
    cur_buf: List[Dict[str, Any]] = []

    for idx, w in enumerate(words):
        txt = str(w.get("word") or "").strip()
        if not txt:
            continue
        cur_buf.append({"word": txt, "start": float(w["start"]), "end": float(w["end"])})

        next_gap = 0.0
        if idx + 1 < len(words):
            next_gap = max(0.0, float(words[idx + 1]["start"]) - float(w["end"]))
            next_gap = _silence_overlap_at_gap(float(w["end"]), float(words[idx + 1]["start"]), sil_list)

        ends_sentence = bool(re.search(r"[.!?…][\"'”’\)]*$", txt))
        # Avoid breaking at abbreviations or decimals if gap is tiny
        is_decimal = bool(re.match(r"^\d+\.$", txt)) and next_gap < 0.30
        strong_pause = next_gap >= pause_split_sec and len(cur_buf) >= 3

        if (ends_sentence and not is_decimal) or strong_pause:
            raw_groups.append(cur_buf)
            cur_buf = []

    if cur_buf:
        raw_groups.append(cur_buf)

    # Merge stray 1-word micro-fragments (without strong pause separation) into adjacent sentence
    merged_groups: List[List[Dict[str, Any]]] = []
    for grp in raw_groups:
        if len(grp) == 1 and merged_groups:
            prev_end = merged_groups[-1][-1]["end"]
            gap = max(0.0, grp[0]["start"] - prev_end)
            prev_ends_punct = bool(re.search(r"[.!?…]$", merged_groups[-1][-1]["word"]))
            if not prev_ends_punct or gap < 0.45:
                merged_groups[-1].extend(grp)
                continue
        merged_groups.append(grp)

    sentences: List[Dict[str, Any]] = []
    for i, grp in enumerate(merged_groups):
        s_start = grp[0]["start"]
        s_end = grp[-1]["end"]
        if i == 0:
            pause_before = max(0.0, s_start)
        else:
            prev_end = merged_groups[i - 1][-1]["end"]
            pause_before = _silence_overlap_at_gap(prev_end, s_start, sil_list)

        if i == len(merged_groups) - 1:
            pause_after = 0.60
        else:
            nxt_start = merged_groups[i + 1][0]["start"]
            pause_after = _silence_overlap_at_gap(s_end, nxt_start, sil_list)

        text = " ".join(w["word"] for w in grp).strip()
        text = re.sub(r"\s+([,.!?;:])", r"\1", text)
        sentences.append({
            "id": i,
            "start": round(s_start, 3),
            "end": round(s_end, 3),
            "text": text,
            "word_count": len(grp),
            "pause_before": round(pause_before, 3),
            "pause_after": round(pause_after, 3),
            "words": grp,
        })
    return sentences


def _starts_with_dangling_conjunction(text: str, lang: str) -> bool:
    first = re.sub(r"^[^\wçğıöşüÇĞİÖŞÜ]+|[^\wçğıöşüÇĞİÖŞÜ]+$", "", text.split()[0].lower()) if text.split() else ""
    dangling = _DANGLING_STARTS_TR if lang == "tr" else _DANGLING_STARTS_EN
    return first in dangling


def _clean_hook_title(raw_title: str, fallback_text: str, lang: str) -> str:
    t = re.sub(r"\s+", " ", (raw_title or "").strip()).strip('"\'')
    if t and not re.match(r"^part\s*\d+", t, re.IGNORECASE):
        return t[:48].rstrip(" ,;:-")
    # Derive sharp hook from first 6 words of opening sentence
    words = [re.sub(r"^[^\wçğıöşüÇĞİÖŞÜ]+|[^\wçğıöşüÇĞİÖŞÜ]+$", "", w) for w in fallback_text.split()]
    words = [w for w in words if w]
    if not words:
        return "Kritik An" if lang == "tr" else "Key Moment"
    title = " ".join(words[:6])
    return title[:44] + ("…" if len(title) > 44 else "")


def _call_gemini_selector(
    sentences: List[Dict[str, Any]],
    total_dur: float,
    count: int,
    lang: str,
    video_title: str,
    min_dur: float,
    max_dur: float,
    api_key: str,
) -> List[Dict[str, Any]]:
    """Ask Gemini LLM to select `count` non-overlapping, self-contained semantic clips."""
    if not api_key or not sentences:
        return []

    lang_label = "Türkçe" if lang == "tr" else "English"
    timeline_lines = []
    for s in sentences:
        timeline_lines.append(
            f"[S{s['id']} {s['start']:.1f}-{s['end']:.1f}s] {s['text']}"
        )
    timeline_block = "\n".join(timeline_lines[:220])

    prompt = f"""You are an elite viral short-form video editor (TikTok / YouTube Shorts / Reels).
Video title: "{video_title or 'Long Video'}"
Total video duration: {total_dur:.1f}s | Language: {lang_label}

Below is the numbered sentence timeline with exact timestamps. Select EXACTLY {count} NON-OVERLAPPING, SEMANTICALLY COMPLETE clips (each ideally {min_dur:.0f}-{max_dur:.0f} seconds long).

CRITICAL EDITING RULES:
1. NEVER start in the middle of an idea or on a weak continuation word ("Ve...", "Ama...", "Çünkü...", "So...", "And...", "But..."). Always start on a strong HOOK sentence.
2. NEVER end mid-sentence or abruptly. Every clip MUST feel like a self-contained mini-story (Hook -> Escalation/Insight -> Punchline/Resolution/Cliffhanger).
3. Clips MUST NOT overlap each other. Spread selections across meaningful highlights of the video.
4. Return a catchy, curiosity-inducing `hook_title` in {lang_label} (max 42 characters, NO generic "Part 1" labels!).
5. Keep each clip duration strictly between {max(10.0, min_dur - 4.0):.0f}s and {max_dur + 3.0:.0f}s.

SENTENCE TIMELINE:
{timeline_block}

Return ONLY valid JSON array of {count} objects (no markdown fences):
[
  {{
    "start_sentence_id": 0,
    "end_sentence_id": 4,
    "hook_title": "Short punchy hook title",
    "summary": "1-sentence summary of what happens in this clip",
    "viral_score": 88,
    "reason": "Why this moment hooks viewers"
  }}
]"""

    payload = json.dumps({
        "contents": [{"parts": [{"text": prompt}]}],
        "generationConfig": {"temperature": 0.25, "responseMimeType": "application/json"},
    }).encode("utf-8")

    for model_name in ("gemini-2.5-flash", "gemini-2.0-flash"):
        url = f"https://generativelanguage.googleapis.com/v1beta/models/{model_name}:generateContent?key={api_key}"
        req = urllib.request.Request(
            url, data=payload,
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        try:
            with urllib.request.urlopen(req, timeout=28) as resp:
                body = json.loads(resp.read().decode("utf-8"))
            txt = body["candidates"][0]["content"]["parts"][0]["text"]
            txt = re.sub(r"^```(?:json)?\s*|\s*```$", "", txt.strip())
            parsed = json.loads(txt)
            if isinstance(parsed, dict) and isinstance(parsed.get("clips"), list):
                parsed = parsed["clips"]
            if isinstance(parsed, list) and parsed:
                return parsed
        except Exception as exc:
            print(f"[SEMANTIC-SHORTS] Gemini ({model_name}) seçim uyarısı: {exc}")
    return []


def _score_sentence_window(
    sentences: List[Dict[str, Any]],
    i: int,
    j: int,
    target_mid: float,
    lang: str,
    scene_cuts: List[float],
) -> float:
    """Deterministic semantic & prosodic narrative arc scorer when LLM fails or needs top-up."""
    s_first = sentences[i]
    s_last = sentences[j]
    dur = s_last["end"] - s_first["start"]

    score = 50.0
    # 1. Strong opening (never start on a dangling conjunction; reward pauses & hooks)
    if _starts_with_dangling_conjunction(s_first["text"], lang):
        score -= 18.0
    else:
        score += 10.0

    score += min(12.0, s_first["pause_before"] * 12.0)

    first_low = s_first["text"].lower()
    cues = _HOOK_CUES_TR if lang == "tr" else _HOOK_CUES_EN
    if any(k in first_low for k in cues):
        score += 9.0
    if "?" in s_first["text"] or "!" in s_first["text"]:
        score += 8.0

    # 2. Clean closure / payoff at end
    if re.search(r"[!?…][\"'”’\)]*$", s_last["text"].strip()):
        score += 12.0
    elif re.search(r"\.[\"'”’\)]*$", s_last["text"].strip()):
        score += 8.0
    else:
        score -= 15.0

    score += min(12.0, s_last["pause_after"] * 11.0)

    # 3. Align with visual scene cuts if available
    if scene_cuts:
        near_start = min((abs(c - s_first["start"]) for c in scene_cuts), default=99.0)
        near_end = min((abs(c - s_last["end"]) for c in scene_cuts), default=99.0)
        if near_start <= 0.8:
            score += 6.0
        if near_end <= 0.8:
            score += 6.0

    # 4. Optimal sweet-spot duration & speech density
    dist = abs(dur - target_mid)
    score -= min(18.0, dist * 0.65)
    total_words = sum(s["word_count"] for s in sentences[i:j + 1])
    wpm = total_words / max(1.0, dur / 60.0)
    if 90 <= wpm <= 190:
        score += 6.0

    return round(score, 2)


def _snap_window_to_speech_and_silence(
    sentences: List[Dict[str, Any]],
    i: int,
    j: int,
    total_dur: float,
    lang: str,
) -> Tuple[int, int, float, float]:
    """Refine `[i..j]` bounds avoiding dangling conjunction starts and preserving clean breath pads."""
    n = len(sentences)
    orig_i = i
    # Try nudging start by +1 sentence if starting on a weak conjunction and duration still fits
    if i < j and _starts_with_dangling_conjunction(sentences[i]["text"], lang):
        alt_dur = sentences[j]["end"] - sentences[i + 1]["start"]
        if alt_dur >= 14.0:
            i += 1
        elif i > 0 and not _starts_with_dangling_conjunction(sentences[i - 1]["text"], lang):
            # Or include preceding hook sentence if brief
            if (sentences[j]["end"] - sentences[i - 1]["start"]) <= 58.0:
                i = i - 1

    # Ensure closing sentence ends cleanly with punctuation when adjacent sentence completes it
    if j + 1 < n and not re.search(r"[.!?…][\"'”’\)]*$", sentences[j]["text"]):
        if (sentences[j + 1]["end"] - sentences[i]["start"]) <= 59.0:
            j += 1

    s0 = sentences[i]
    s1 = sentences[j]
    pad_in = min(0.14, max(0.04, s0["pause_before"] * 0.45))
    pad_out = min(0.20, max(0.06, s1["pause_after"] * 0.45))

    clip_start = round(max(0.0, s0["start"] - pad_in), 2)
    clip_end = round(min(total_dur, s1["end"] + pad_out), 2)
    return i, j, clip_start, clip_end


def select_semantic_shorts(
    sentences: List[Dict[str, Any]],
    total_dur: float,
    count: int,
    *,
    lang: str = "tr",
    video_title: str = "",
    min_dur: float = 26.0,
    max_dur: float = 58.0,
    silences: Optional[List[Tuple[float, float]]] = None,
    scene_cuts: Optional[List[float]] = None,
    llm_api_key: Optional[str] = None,
    use_llm: bool = True,
) -> List[Dict[str, Any]]:
    """Select `count` non-overlapping, semantically meaningful Short windows."""
    count = max(1, int(count))
    total_dur = max(5.0, float(total_dur))
    sil_list = silences or []
    cuts = scene_cuts or []

    # Adapt duration bounds cleanly if video is relatively short for `count` clips
    if total_dur < count * 30.0:
        per_slot = total_dur / count
        eff_min = max(10.0, min(min_dur, per_slot * 0.68))
        eff_max = max(eff_min + 6.0, min(max_dur, per_slot * 1.15))
    else:
        eff_min = min(min_dur, max(12.0, total_dur * 0.4))
        eff_max = min(max_dur, total_dur)
    target_mid = (eff_min + eff_max) * 0.5

    # Fallback when video has no speech at all: snap to scene cuts / silences instead of blind arithmetic
    if not sentences:
        anchors = sorted(set([0.0] + [c for c in cuts if 1.0 < c < total_dur - 1.0] + [round((a + b) * 0.5, 2) for a, b in sil_list] + [total_dur]))
        selected_bare: List[Dict[str, Any]] = []
        slot_dur = min(eff_max, max(eff_min, target_mid))
        step = max(0.0, (total_dur - slot_dur) / max(1, count - 1)) if count > 1 else 0.0
        prev_end = 0.0
        for idx in range(count):
            raw_s = max(prev_end, idx * step)
            snapped_s = min(anchors, key=lambda a: abs(a - raw_s))
            if snapped_s < prev_end or (total_dur - snapped_s) < 10.0:
                snapped_s = raw_s
            raw_e = min(total_dur, snapped_s + slot_dur)
            snapped_e = min(anchors, key=lambda a: abs(a - raw_e))
            if snapped_e - snapped_s < 10.0:
                snapped_e = min(total_dur, snapped_s + slot_dur)
            prev_end = snapped_e
            selected_bare.append({
                "index": idx + 1,
                "start": round(snapped_s, 2),
                "end": round(snapped_e, 2),
                "duration": round(snapped_e - snapped_s, 2),
                "hook_title": f"{video_title or ('Öne Çıkan An' if lang == 'tr' else 'Highlight')} #{idx + 1}",
                "summary": "",
                "viral_score": 72,
                "reason": "Sahne geçişi ve akustik sessizlik sınırlarına hizalı seçim" if lang == "tr" else "Snapped to scene & silence boundaries",
                "snippet": "",
                "selector_mode": "scene_silence_snap",
            })
        return selected_bare

    chosen: List[Dict[str, Any]] = []

    def _overlaps_existing(s0: float, e0: float, sid_i: int, sid_j: int) -> bool:
        dur0 = max(0.1, e0 - s0)
        for ex in chosen:
            if sid_i <= ex["_sid_end"] and sid_j >= ex["_sid_start"]:
                return True
            ov = min(e0, ex["end"]) - max(s0, ex["start"])
            if ov > 0.08 * min(dur0, ex["duration"]):
                return True
        return False

    # 1. Primary LLM Semantic Selection
    api_key = _load_gemini_api_key(llm_api_key) if use_llm else ""
    if api_key and len(sentences) >= 2:
        raw_llm = _call_gemini_selector(
            sentences, total_dur, count, lang, video_title, eff_min, eff_max, api_key
        )
        for item in raw_llm:
            if len(chosen) >= count:
                break
            try:
                si = int(item.get("start_sentence_id", -1))
                sj = int(item.get("end_sentence_id", -1))
            except Exception:
                continue
            if si < 0 or sj >= len(sentences) or si > sj:
                continue
            si, sj, c_start, c_end = _snap_window_to_speech_and_silence(sentences, si, sj, total_dur, lang)
            c_dur = c_end - c_start
            if c_dur < max(8.0, eff_min * 0.72) or c_dur > max_dur + 4.0:
                continue
            if _overlaps_existing(c_start, c_end, si, sj):
                continue

            snippet = " ".join(s["text"] for s in sentences[si:sj + 1]).strip()
            hook_title = _clean_hook_title(str(item.get("hook_title") or ""), sentences[si]["text"], lang)
            chosen.append({
                "_sid_start": si,
                "_sid_end": sj,
                "start": c_start,
                "end": c_end,
                "duration": round(c_end - c_start, 2),
                "hook_title": hook_title,
                "summary": str(item.get("summary") or snippet[:140]).strip(),
                "viral_score": int(max(50, min(99, int(item.get("viral_score") or 85)))),
                "reason": str(item.get("reason") or ("Tam cümle ve hikaye arkı seçimi" if lang == "tr" else "Complete narrative arc selection")).strip(),
                "snippet": snippet,
                "selector_mode": "llm_semantic",
            })

    # 2. Deterministic Semantic Scorer Fallback / Top-up
    if len(chosen) < count:
        n_sent = len(sentences)
        candidates: List[Tuple[float, int, int]] = []
        lo_dur = max(8.0, eff_min * 0.72)
        hi_dur = max(eff_max + 2.0, lo_dur + 8.0)

        for i in range(n_sent):
            for j in range(i, n_sent):
                raw_d = sentences[j]["end"] - sentences[i]["start"]
                if raw_d < lo_dur:
                    continue
                if raw_d > hi_dur:
                    break
                sc = _score_sentence_window(sentences, i, j, target_mid, lang, cuts)
                candidates.append((sc, i, j))

        # Relax bounds slightly if video sentences are few/long and still need slots
        if not candidates or len(candidates) < count:
            for i in range(n_sent):
                for j in range(i, n_sent):
                    raw_d = sentences[j]["end"] - sentences[i]["start"]
                    if raw_d >= 6.0 and raw_d <= max(max_dur + 8.0, total_dur):
                        sc = _score_sentence_window(sentences, i, j, target_mid, lang, cuts) - 10.0
                        candidates.append((sc, i, j))

        candidates.sort(key=lambda x: x[0], reverse=True)
        for sc, i, j in candidates:
            if len(chosen) >= count:
                break
            si, sj, c_start, c_end = _snap_window_to_speech_and_silence(sentences, i, j, total_dur, lang)
            if _overlaps_existing(c_start, c_end, si, sj):
                continue
            snippet = " ".join(s["text"] for s in sentences[si:sj + 1]).strip()
            hook_title = _clean_hook_title("", sentences[si]["text"], lang)
            v_score = int(max(62, min(96, round(sc))))
            reason = (
                "Anlam bütünlüğü, cümle sonu kapanışı ve vurucu kanca skoru ile seçildi"
                if lang == "tr"
                else "Selected by semantic sentence completeness, pause closure & hook score"
            )
            chosen.append({
                "_sid_start": si,
                "_sid_end": sj,
                "start": c_start,
                "end": c_end,
                "duration": round(c_end - c_start, 2),
                "hook_title": hook_title,
                "summary": snippet[:140],
                "viral_score": v_score,
                "reason": reason,
                "snippet": snippet,
                "selector_mode": "deterministic_semantic",
            })

    # 3. Partitioned Non-Overlapping Backfill (guarantees exact `count` complete-sentence clips when greedy leaves stranded gaps)
    if len(chosen) < count and len(sentences) >= count:
        part_chosen: List[Dict[str, Any]] = []
        n_sent = len(sentences)
        # Try partitioned best-window selection across `count` contiguous sentence partitions
        bounds = [int(round(k * n_sent / count)) for k in range(count + 1)]
        for k in range(count):
            lo_s = max(0, bounds[k])
            hi_s = min(n_sent - 1, max(lo_s, bounds[k + 1] - 1))
            if k > 0 and part_chosen:
                lo_s = max(lo_s, part_chosen[-1]["_sid_end"] + 1)
            if lo_s > hi_s:
                continue
            best_win = None
            best_sc = -1e9
            for i in range(lo_s, hi_s + 1):
                for j in range(i, hi_s + 1):
                    d_w = sentences[j]["end"] - sentences[i]["start"]
                    if d_w > max_dur + 4.0:
                        break
                    sc = _score_sentence_window(sentences, i, j, target_mid, lang, cuts)
                    # Prefer fuller semantic arcs inside the partition
                    sc += min(16.0, d_w * 0.45)
                    if sc > best_sc:
                        best_sc = sc
                        best_win = (i, j)
            if best_win is None:
                best_win = (lo_s, hi_s)
            si, sj, c_start, c_end = _snap_window_to_speech_and_silence(
                sentences, best_win[0], best_win[1], total_dur, lang
            )
            if part_chosen and c_start < part_chosen[-1]["end"]:
                c_start = round(max(part_chosen[-1]["end"] + 0.05, sentences[si]["start"]), 2)
                c_end = round(max(c_start + 1.0, c_end), 2)
            snippet = " ".join(s["text"] for s in sentences[si:sj + 1]).strip()
            part_chosen.append({
                "_sid_start": si,
                "_sid_end": sj,
                "start": c_start,
                "end": c_end,
                "duration": round(c_end - c_start, 2),
                "hook_title": _clean_hook_title("", sentences[si]["text"], lang),
                "summary": snippet[:140],
                "viral_score": int(max(65, min(94, round(best_sc)))),
                "reason": (
                    "Bölüm arkı, cümle sınırı ve sessizlik tamponu korunarak seçildi"
                    if lang == "tr"
                    else "Partitioned semantic arc preserving full sentence boundaries"
                ),
                "snippet": snippet,
                "selector_mode": "deterministic_partitioned",
            })
        if len(part_chosen) > len(chosen):
            chosen = part_chosen

    # Sort chronologically and assign clean 1-based index
    chosen.sort(key=lambda c: c["start"])
    out: List[Dict[str, Any]] = []
    for idx, c in enumerate(chosen[:count], start=1):
        c.pop("_sid_start", None)
        c.pop("_sid_end", None)
        c["index"] = idx
        out.append(c)
    return out
