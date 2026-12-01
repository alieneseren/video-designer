"""
voice_pipeline.py — Synthesizes multi-character Turkish comedy dialogue strictly via
the existing local VoiceCloneManager (Apple Silicon MPS) with per-line disk caching,
silence-beat stitching, 30fps lip-sync RMS envelope, and word-level caption timings.
"""

from __future__ import annotations

import hashlib
import logging
import shutil
import subprocess
import tempfile
from pathlib import Path
from typing import Any, Dict, List, Optional

import soundfile as sf

from src.modules.puppet_comedy import BASE_DIR
from src.modules.puppet_comedy.cast import resolve_cast

logger = logging.getLogger("puppet_comedy.voice_pipeline")

VOICE_CACHE_DIR = BASE_DIR / "scratch" / "puppet_comedy_voice_cache"


def _make_silence_wav(out_wav: Path, duration_sec: float) -> None:
    dur = max(0.05, float(duration_sec))
    subprocess.run(
        [
            "ffmpeg",
            "-v",
            "error",
            "-y",
            "-f",
            "lavfi",
            "-i",
            "anullsrc=channel_layout=stereo:sample_rate=48000",
            "-t",
            f"{dur:.3f}",
            "-c:a",
            "pcm_s16le",
            str(out_wav),
        ],
        check=True,
        capture_output=True,
    )


def _cache_key(clone_id: str, text: str, lang: str, tempo: float, trim_pauses: bool) -> str:
    payload = f"v1|{clone_id}|{lang}|{tempo:.3f}|{int(trim_pauses)}|{text.strip()}"
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()[:24]


def _synthesize_or_load_line(
    vcm: Any,
    text: str,
    clone_id: str,
    fallback_clone_id: str,
    voice_role: str,
    lang: str,
    tempo: float,
    trim_pauses: bool,
    out_norm_wav: Path,
    use_cache: bool = True,
) -> float:
    """Synthesizes one dialogue turn locally via VoiceCloneManager (or loads from cache)."""
    from src.modules.code_to_video.story_voice_cast import trim_speech_pauses_and_pace

    VOICE_CACHE_DIR.mkdir(parents=True, exist_ok=True)
    ck = _cache_key(clone_id, text, lang, tempo, trim_pauses)
    cached_wav = VOICE_CACHE_DIR / f"{ck}.wav"

    if use_cache and cached_wav.exists() and cached_wav.stat().st_size > 2000:
        shutil.copy2(cached_wav, out_norm_wav)
        return float(sf.info(str(out_norm_wav)).duration)

    with tempfile.TemporaryDirectory(prefix="pc_line_") as td:
        td_p = Path(td)
        raw_wav = td_p / "raw.wav"
        paced_wav = td_p / "paced.wav"

        ok = vcm.synthesize_speech(
            text=text,
            output_path=str(raw_wav),
            lang=lang,
            clone_id=clone_id,
            style="storytelling",
            role=voice_role,
        )
        if (not ok or not raw_wav.exists() or raw_wav.stat().st_size < 500) and fallback_clone_id:
            logger.warning(f"[PUPPET-VOICE] Fallback clone {fallback_clone_id} for {clone_id}")
            ok = vcm.synthesize_speech(
                text=text,
                output_path=str(raw_wav),
                lang=lang,
                clone_id=fallback_clone_id,
                style="storytelling",
                role=voice_role,
            )
        if not ok or not raw_wav.exists() or raw_wav.stat().st_size < 500:
            raise RuntimeError(f"Yerel klon seslendirme başarısız: clone={clone_id}, text='{text[:40]}'")

        src_for_norm = raw_wav
        if trim_pauses or abs(tempo - 1.0) > 0.01:
            try:
                trim_speech_pauses_and_pace(
                    raw_wav,
                    paced_wav,
                    text=text,
                    tempo=tempo,
                    pacing_profile="staccato_viral",
                )
                if paced_wav.exists() and paced_wav.stat().st_size > 500:
                    src_for_norm = paced_wav
            except Exception as exc:
                logger.warning(f"[PUPPET-VOICE] Pause/tempo trim skipped: {exc}")

        subprocess.run(
            [
                "ffmpeg",
                "-v",
                "error",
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
                str(out_norm_wav),
            ],
            check=True,
            capture_output=True,
            timeout=60,
        )

    if use_cache:
        shutil.copy2(out_norm_wav, cached_wav)
    return float(sf.info(str(out_norm_wav)).duration)


def build_episode_audio(
    episode: Dict[str, Any],
    job_dir: Path,
    fps: int = 30,
    use_cache: bool = True,
    dry_run_silence: bool = False,
) -> Dict[str, Any]:
    """
    Builds unified voice.wav + resolved beat timeline + 30fps lip_env + word captions.
    When dry_run_silence=True (unit tests / layout check), skips TTS and uses estimated durations.
    """
    from src.modules.code_to_video.story_voice_cast import (
        build_speaker_timeline_captions,
        build_word_timeline_json,
        extract_lip_envelope,
    )

    job_dir = Path(job_dir).resolve()
    job_dir.mkdir(parents=True, exist_ok=True)
    voice_wav = job_dir / "voice.wav"

    cast = resolve_cast(episode)
    lang = str(episode.get("lang", "tr"))
    default_pause = float(episode.get("beat_pause_sec", 0.14))
    default_tempo = float(episode.get("viral_tempo", 1.06))
    beats = episode.get("beats") or []

    vcm = None
    if not dry_run_silence:
        try:
            from src.voice_clone_manager import VoiceCloneManager
        except ImportError:
            from voice_clone_manager import VoiceCloneManager
        vcm = VoiceCloneManager()

    resolved_beats: List[Dict[str, Any]] = []
    speaker_timeline: List[Dict[str, Any]] = []
    sfx_cues: List[Dict[str, Any]] = []

    cur_sec = 0.0
    concat_files: List[Path] = []

    with tempfile.TemporaryDirectory(prefix="pc_assemble_") as td:
        td_p = Path(td)

        for idx, beat in enumerate(beats):
            bid = beat.get("id", f"B{idx+1:02d}")
            speech = beat.get("speech")
            pre_pad = float(beat.get("pre_pad", 0.0))
            post_pad = float(beat.get("post_pad", default_pause))

            beat_start = cur_sec

            if pre_pad > 0.02:
                pre_wav = td_p / f"{idx:03d}_pre.wav"
                _make_silence_wav(pre_wav, pre_pad)
                concat_files.append(pre_wav)
                cur_sec = round(cur_sec + pre_pad, 3)

            speech_start = cur_sec
            speech_end = cur_sec

            if speech and (speech.get("text") or "").strip():
                speaker_id = speech["speaker"]
                char_cfg = cast[speaker_id]
                text = speech["text"].strip()
                tempo = float(speech.get("tempo", default_tempo))
                line_wav = td_p / f"{idx:03d}_line.wav"

                if dry_run_silence:
                    est_dur = max(0.8, len(text.split()) * 0.36)
                    _make_silence_wav(line_wav, est_dur)
                    line_dur = est_dur
                else:
                    print(f"[Voice] {bid} ({char_cfg['name']} / {char_cfg['voice_clone_id']}): {text}")
                    line_dur = _synthesize_or_load_line(
                        vcm=vcm,
                        text=text,
                        clone_id=char_cfg["voice_clone_id"],
                        fallback_clone_id=char_cfg.get("fallback_clone_id", "vc_1792868444"),
                        voice_role=char_cfg.get("voice_role", "male_1"),
                        lang=lang,
                        tempo=tempo,
                        trim_pauses=True,
                        out_norm_wav=line_wav,
                        use_cache=use_cache,
                    )

                concat_files.append(line_wav)
                speech_end = round(cur_sec + line_dur, 3)
                cur_sec = speech_end

                speaker_timeline.append(
                    {
                        "beat_id": bid,
                        "speaker": speaker_id,
                        "role": char_cfg.get("voice_role", "male_1"),
                        "label": char_cfg["label"],
                        "color": char_cfg["accent_color"],
                        "clone_id": char_cfg["voice_clone_id"],
                        "start_sec": speech_start,
                        "end_sec": speech_end,
                        "text": text,
                    }
                )
            else:
                sil_dur = max(0.25, float(beat.get("duration", 1.2)))
                sil_wav = td_p / f"{idx:03d}_silent.wav"
                _make_silence_wav(sil_wav, sil_dur)
                concat_files.append(sil_wav)
                cur_sec = round(cur_sec + sil_dur, 3)

            # Only add post_pad after speech beats (or when explicitly requested)
            if speech is not None and post_pad > 0.02:
                post_wav = td_p / f"{idx:03d}_post.wav"
                _make_silence_wav(post_wav, post_pad)
                concat_files.append(post_wav)
                cur_sec = round(cur_sec + post_pad, 3)

            beat_end = cur_sec
            beat_dur = max(0.05, round(beat_end - beat_start, 3))

            # Resolve beat SFX cues onto absolute timeline
            for cue in beat.get("sfx") or []:
                at_spec = cue.get("at", "start")
                if at_spec == "start":
                    t_cue = beat_start + 0.03
                elif at_spec == "mid":
                    t_cue = beat_start + beat_dur * 0.45
                elif at_spec == "end":
                    t_cue = max(beat_start, beat_end - 0.18)
                else:
                    t_cue = beat_start + float(at_spec)
                sfx_cues.append(
                    {
                        "t": round(max(0.0, t_cue), 3),
                        "type": str(cue.get("type", "pop")),
                        "gain": float(cue.get("gain", 0.9)),
                        "dur": float(cue.get("dur", 0.6)),
                    }
                )

            resolved_beats.append(
                {
                    **beat,
                    "id": bid,
                    "start_sec": beat_start,
                    "end_sec": beat_end,
                    "speech_start_sec": speech_start if speech else None,
                    "speech_end_sec": speech_end if speech else None,
                    "active_speaker": speech["speaker"] if speech else None,
                }
            )

        # Small tail hold so the punchline lands cleanly
        tail_sec = float(episode.get("tail_hold_sec", 0.55))
        if tail_sec > 0.05:
            tail_wav = td_p / "tail.wav"
            _make_silence_wav(tail_wav, tail_sec)
            concat_files.append(tail_wav)
            cur_sec = round(cur_sec + tail_sec, 3)
            if resolved_beats:
                resolved_beats[-1]["end_sec"] = cur_sec

        list_file = td_p / "concat.txt"
        list_file.write_text(
            "\n".join(f"file '{p.as_posix()}'" for p in concat_files),
            encoding="utf-8",
        )
        subprocess.run(
            [
                "ffmpeg",
                "-v",
                "error",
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
                str(voice_wav),
            ],
            check=True,
            capture_output=True,
            timeout=90,
        )

    total_dur = round(float(sf.info(str(voice_wav)).duration), 3)
    lip_env = extract_lip_envelope(voice_wav, fps=fps)

    # Word-level captions (Faster-Whisper aligned when real audio, proportional fallback otherwise)
    words_data = build_word_timeline_json(
        speaker_timeline=speaker_timeline,
        total_duration_sec=total_dur,
        audio_wav_path=None if dry_run_silence else voice_wav,
        lang=lang,
    )
    total_frames = max(1, int(round(total_dur * fps)))
    captions = build_speaker_timeline_captions(
        speaker_timeline=speaker_timeline,
        fps=fps,
        total_frames=total_frames,
        max_words=4,
    )

    return {
        "voice_wav": str(voice_wav),
        "duration_sec": total_dur,
        "fps": fps,
        "beats": resolved_beats,
        "speaker_timeline": speaker_timeline,
        "lip_env": lip_env,
        "words": words_data,
        "captions": captions,
        "sfx_cues": sfx_cues,
    }
