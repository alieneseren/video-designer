"""
src/connectome/adaptive_film_scorer.py
======================================
"fon music" NotebookLM Sinema Müziği Üretim Mantığı + Sahneye Göre Otomatik Enstrüman Seçimi
(1024 Nöronlu Sinek Beyni / Drosophila Connectome Adaptif Film Müziği Motoru).

Temel Özellikler:
1. Sahneye Göre Enstrüman Kadrosu (select_scene_instrumentation):
   Her sahnenin mekân, aksiyon ve duygusuna göre doğru müzik aletlerini otomatik seçer:
   - Akdeniz / Sahil / Kaleiçi / Gün Batımı -> Akustik Gitar + Ney/Flüt + Pizzicato/Çello + Arp
   - Duygusal / Dram / Gece / Sohbet        -> Konser Piyanosu + Çello + Yaylı Tremolo + Flüt
   - Gerilim / Gizem / Anomali              -> Yaylı Tremolo + Spiccato + Saat Tik-Tak + Timpani
   - Uzay / Bilim Kurgu / Teknoloji         -> Katedral Orgu + Analog Ped + Synth Pluck + Yaylılar
   - Kahraman Uçuşu / Şelale / Dağlar       -> Korno (French Horn) + Spiccato & Legato Yaylılar + Timpani
   - Güneşe Fırlama / Zafer Doruğu (Climax) -> Kahraman Trompeti + Korno + Tutti Kemanlar + Koyu Bakır + Timpani & Arp
2. Destination-First Leitmotif Arc (1024 Nöronlu Sinek Beyni)
3. Frame-Locked Tempo Matematiği (24 fps, B = M * T / 60) + Negative Track Delay + Agogik İfade
4. 5-Stem Otobüs Mimarisi (STR, BR, WW, PERC, SYNTH) + Stem EQ + Scoring Stage Salon Yankısı
"""

from __future__ import annotations

import math
import random
import wave
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import numpy as np
from scipy import signal

try:
    from src.connectome.synth import (
        HARMONIC_AFFINITY,
        SAMPLE_RATE,
        SOS_AIR_LP,
        ConnectomeSimulator,
        VoiceTrack,
        apply_scoring_stage_hall,
        apply_stem_eq,
        render_cello_note,
        render_cinematic_pad,
        render_clock_tick,
        render_cymbal_swell,
        render_french_horn,
        render_guitar_note,
        render_harp_note,
        render_heroic_trumpet,
        render_low_brass,
        render_mediterranean_guitar,
        render_ney_flute,
        render_piano_note,
        render_pipe_organ_note,
        render_strings_legato,
        render_strings_pizzicato,
        render_strings_spiccato,
        render_strings_tremolo,
        render_synth_pluck,
        render_timpani_boom,
        render_woodwind_flute,
    )
except ImportError:
    from connectome.synth import (
        HARMONIC_AFFINITY,
        SAMPLE_RATE,
        SOS_AIR_LP,
        ConnectomeSimulator,
        VoiceTrack,
        apply_scoring_stage_hall,
        apply_stem_eq,
        render_cello_note,
        render_cinematic_pad,
        render_clock_tick,
        render_cymbal_swell,
        render_french_horn,
        render_guitar_note,
        render_harp_note,
        render_heroic_trumpet,
        render_low_brass,
        render_mediterranean_guitar,
        render_ney_flute,
        render_piano_note,
        render_pipe_organ_note,
        render_strings_legato,
        render_strings_pizzicato,
        render_strings_spiccato,
        render_strings_tremolo,
        render_synth_pluck,
        render_timpani_boom,
        render_woodwind_flute,
    )


MOOD_PALETTES: Dict[str, Dict[str, Any]] = {
    "slow_emotional": {
        "name": "Sakin & Duygusal Açılış",
        "pacing_mode": "slow",
        "tension": 0.14,
        "energy": 0.42,
        "scale_freqs": [
            196.00, 220.00, 246.94, 261.63, 293.66, 329.63, 349.23, 392.00, 440.00, 493.88, 523.25,
        ],
        "chords": [
            {"root": 65.41, "tones": [130.81, 164.81, 196.00, 261.63, 329.63]},
            {"root": 55.00, "tones": [110.00, 164.81, 196.00, 261.63, 329.63]},
            {"root": 87.31, "tones": [174.61, 220.00, 261.63, 329.63, 440.00]},
            {"root": 98.00, "tones": [196.00, 246.94, 293.66, 392.00, 493.88]},
        ],
    },
    "calm": {
        "name": "Huzurlu Sahil & Gün Batımı",
        "pacing_mode": "slow",
        "tension": 0.16,
        "energy": 0.46,
        "scale_freqs": [
            196.00, 220.00, 246.94, 261.63, 293.66, 329.63, 349.23, 392.00, 440.00, 493.88, 523.25,
        ],
        "chords": [
            {"root": 65.41, "tones": [130.81, 164.81, 196.00, 261.63, 329.63]},
            {"root": 87.31, "tones": [174.61, 220.00, 261.63, 329.63, 392.00]},
            {"root": 55.00, "tones": [110.00, 130.81, 164.81, 261.63, 329.63]},
            {"root": 98.00, "tones": [196.00, 246.94, 293.66, 392.00, 440.00]},
        ],
    },
    "curious": {
        "name": "Merak & Keşif",
        "pacing_mode": "build",
        "tension": 0.34,
        "energy": 0.62,
        "scale_freqs": [
            196.00, 220.00, 246.94, 261.63, 293.66, 329.63, 369.99, 392.00, 440.00, 493.88, 523.25,
        ],
        "chords": [
            {"root": 73.42, "tones": [146.83, 174.61, 220.00, 261.63, 329.63]},
            {"root": 98.00, "tones": [196.00, 246.94, 293.66, 392.00, 493.88]},
            {"root": 65.41, "tones": [130.81, 164.81, 196.00, 261.63, 329.63]},
            {"root": 55.00, "tones": [110.00, 164.81, 196.00, 261.63, 329.63]},
        ],
    },
    "tense": {
        "name": "Gerilim & Şüphe",
        "pacing_mode": "build",
        "tension": 0.68,
        "energy": 0.72,
        "scale_freqs": [
            196.00, 207.65, 233.08, 261.63, 293.66, 311.13, 349.23, 392.00, 415.30, 466.16, 523.25,
        ],
        "chords": [
            {"root": 65.41, "tones": [130.81, 155.56, 196.00, 261.63, 311.13]},
            {"root": 103.83, "tones": [207.65, 261.63, 311.13, 415.30]},
            {"root": 87.31, "tones": [174.61, 207.65, 261.63, 349.23]},
            {"root": 98.00, "tones": [196.00, 246.94, 293.66, 392.00]},
        ],
    },
    "world_anomaly": {
        "name": "Anomali & Çatlak",
        "pacing_mode": "build",
        "tension": 0.82,
        "energy": 0.82,
        "scale_freqs": [
            164.81, 174.61, 196.00, 220.00, 246.94, 261.63, 293.66, 329.63, 349.23, 392.00, 440.00,
        ],
        "chords": [
            {"root": 82.41, "tones": [164.81, 196.00, 246.94, 329.63]},
            {"root": 87.31, "tones": [174.61, 220.00, 261.63, 349.23]},
            {"root": 73.42, "tones": [146.83, 174.61, 220.00, 293.66]},
            {"root": 82.41, "tones": [164.81, 196.00, 246.94, 329.63]},
        ],
    },
    "intro_cosmic": {
        "name": "Kozmik Açılış",
        "pacing_mode": "build",
        "tension": 0.45,
        "energy": 0.72,
        "scale_freqs": [
            196.00, 220.00, 246.94, 261.63, 293.66, 329.63, 369.99, 392.00, 440.00, 493.88, 523.25,
        ],
        "chords": [
            {"root": 73.42, "tones": [146.83, 174.61, 220.00, 293.66, 329.63]},
            {"root": 58.27, "tones": [116.54, 146.83, 174.61, 220.00, 293.66]},
            {"root": 98.00, "tones": [196.00, 233.08, 293.66, 392.00, 440.00]},
            {"root": 110.00, "tones": [220.00, 293.66, 329.63, 440.00]},
        ],
    },
    "cosmic_epic": {
        "name": "Kozmik Epik Yükseliş",
        "pacing_mode": "epic",
        "tension": 0.52,
        "energy": 0.88,
        "scale_freqs": [
            196.00, 220.00, 246.94, 261.63, 293.66, 329.63, 369.99, 392.00, 440.00, 493.88, 523.25, 587.33,
        ],
        "chords": [
            {"root": 65.41, "tones": [130.81, 164.81, 196.00, 261.63, 329.63, 392.00]},
            {"root": 98.00, "tones": [196.00, 246.94, 293.66, 392.00, 493.88]},
            {"root": 55.00, "tones": [110.00, 164.81, 220.00, 261.63, 329.63]},
            {"root": 87.31, "tones": [174.61, 220.00, 261.63, 349.23, 440.00]},
        ],
    },
    "heroic_flight": {
        "name": "Kahraman Uçuşu & Yükseliş",
        "pacing_mode": "epic",
        "tension": 0.44,
        "energy": 0.88,
        "scale_freqs": [
            196.00, 220.00, 246.94, 261.63, 293.66, 329.63, 369.99, 392.00, 440.00, 493.88, 523.25, 587.33, 659.25,
        ],
        "chords": [
            {"root": 65.41, "tones": [130.81, 164.81, 196.00, 261.63, 329.63, 392.00]},
            {"root": 98.00, "tones": [196.00, 246.94, 293.66, 392.00, 493.88, 587.33]},
            {"root": 55.00, "tones": [110.00, 164.81, 220.00, 261.63, 329.63, 440.00]},
            {"root": 87.31, "tones": [174.61, 220.00, 261.63, 349.23, 440.00, 523.25]},
        ],
    },
    "epic_climax": {
        "name": "Epik Doruk & Güneşe Fırlama",
        "pacing_mode": "climax",
        "tension": 0.56,
        "energy": 1.00,
        "scale_freqs": [
            261.63, 293.66, 329.63, 369.99, 392.00, 440.00, 493.88, 523.25, 587.33, 659.25, 783.99,
        ],
        "chords": [
            {"root": 87.31, "tones": [174.61, 220.00, 261.63, 349.23, 440.00, 523.25]},
            {"root": 98.00, "tones": [196.00, 246.94, 293.66, 392.00, 493.88, 587.33]},
            {"root": 65.41, "tones": [130.81, 164.81, 196.00, 261.63, 329.63, 523.25]},
            {"root": 65.41, "tones": [130.81, 164.81, 196.00, 261.63, 392.00, 523.25]},
        ],
    },
    "revelation_final": {
        "name": "Duygusal Çözülme & Final",
        "pacing_mode": "slow",
        "tension": 0.28,
        "energy": 0.55,
        "scale_freqs": [
            196.00, 220.00, 246.94, 261.63, 293.66, 329.63, 349.23, 392.00, 440.00, 523.25,
        ],
        "chords": [
            {"root": 55.00, "tones": [110.00, 164.81, 220.00, 261.63, 329.63]},
            {"root": 87.31, "tones": [174.61, 220.00, 261.63, 349.23, 440.00]},
            {"root": 98.00, "tones": [196.00, 246.94, 293.66, 392.00, 493.88]},
            {"root": 65.41, "tones": [130.81, 164.81, 196.00, 261.63, 329.63]},
        ],
    },
}


# ── SAHNEYE GÖRE OTOMATİK ENSTRÜMAN KADROSU SEÇİCİ ─────────────────────────
_COASTAL_KWS = ("antalya", "kaleiçi", "yat limanı", "konyaaltı", "sahil", "deniz", "gün batımı", "sunset", "plaj", "akdeniz", "liman", "falez")
_SCIFI_KWS = ("uzay", "evren", "çip", "kara delik", "simülasyon", "nasa", "bilim", "teknoloji", "roket", "yörünge", "laboratuvar", "silicon")
_SUSPENSE_KWS = ("gerilim", "şüphe", "karanlık", "gizem", "tehlike", "takip", "anomali", "şok", "korku", "tense", "mystery")
_NATURE_EPIC_KWS = ("şelale", "düden", "dağ", "toros", "vadi", "gökyüzü", "bulut", "rüzgar", "uçuş", "flight", "yükseliş", "hızlanma")
_SOLAR_CLIMAX_KWS = ("güneş", "sun", "fırlama", "zafer", "climax", "doruk", "zirve", "final", "süpermen", "superman")


def select_scene_instrumentation(scene: Dict[str, Any], mood_id: str, pacing: str) -> Dict[str, Any]:
    """
    Sahnenin metin, mekân, aksiyon ve duygusuna göre o sahneye en uygun
    müzik aletlerini otomatik olarak atar ("Less Is More" kuralıyla 2-4 enstrüman).
    """
    text = " ".join([
        str(scene.get("environment") or ""),
        str(scene.get("action") or ""),
        str(scene.get("visual_prompt") or ""),
        str(scene.get("text") or ""),
        str(scene.get("dialogue") or ""),
        str(scene.get("emotion") or ""),
        str(scene.get("instruments") or ""),
    ]).lower()

    # 1. Doruk / Güneşe Fırlama / Zafer (Climax)
    if pacing == "climax" or mood_id == "epic_climax":
        return {
            "profile": "superhero_solar_climax",
            "lead": "heroic_trumpet",
            "secondary_lead": "french_horn",
            "bed": ["low_brass", "strings_legato"],
            "rhythm": ["spiccato", "timpani"],
            "accent": "harp",
            "instruments_tr": ["Kahraman Trompeti", "Korno", "Tutti Kemanlar", "Koyu Bakır", "Orkestral Timpani & Arp"],
        }

    # 2. Bilim Kurgu / Kozmik / Teknoloji
    if mood_id in ("intro_cosmic", "cosmic_epic") or any(k in text for k in _SCIFI_KWS):
        return {
            "profile": "scifi_cosmic",
            "lead": "organ" if pacing != "slow" else "piano",
            "secondary_lead": "strings_legato",
            "bed": ["pad", "organ"],
            "rhythm": ["pluck", "tick"] if pacing != "slow" else [],
            "accent": "timpani" if pacing in ("epic", "build") else None,
            "instruments_tr": ["Katedral Orgu", "Analog Ped", "Synth Pluck", "Yaylılar"],
        }

    # 3. Gerilim / Gizem / Anomali
    if mood_id in ("tense", "world_anomaly") or any(k in text for k in _SUSPENSE_KWS):
        return {
            "profile": "suspense_mystery",
            "lead": "piano",
            "secondary_lead": None,
            "bed": ["tremolo", "pad"],
            "rhythm": ["spiccato", "tick", "timpani"],
            "accent": "pizzicato",
            "instruments_tr": ["Yaylı Tremolo", "Spiccato Yaylılar", "Saat Tik-Tak", "Pizzicato & Timpani"],
        }

    # 4. Epik Kahraman Uçuşu / Şelale / Toros Dağları
    if pacing == "epic" or mood_id == "heroic_flight":
        return {
            "profile": "heroic_nature_flight",
            "lead": "french_horn",
            "secondary_lead": "strings_legato",
            "bed": ["low_brass", "cello"],
            "rhythm": ["spiccato", "timpani"],
            "accent": "harp",
            "instruments_tr": ["Korno (French Horn)", "Spiccato & Legato Yaylılar", "Koyu Bakır", "Orkestral Timpani"],
        }

    # 5. Akdeniz / Antalya / Kaleiçi / Konyaaltı Sahil / Gün Batımı (Sakin & Sıcak)
    if any(k in text for k in _COASTAL_KWS):
        use_ney = ("gün batımı" in text or "konyaaltı" in text or "sahil" in text or mood_id == "calm")
        return {
            "profile": "mediterranean_coastal",
            "lead": "mediterranean_guitar",
            "secondary_lead": "ney_flute" if use_ney else None,
            "bed": ["pizzicato", "cello"],
            "rhythm": [],
            "accent": "harp",
            "instruments_tr": ["Akdeniz Akustik Gitarı", "Ney/Flüt" if use_ney else "Sıcak Çello", "Pizzicato Bas", "Konser Arpı"],
        }

    # 6. Varsayılan Duygusal / İntim Dram / Ev / Kafe / Gece
    return {
        "profile": "intimate_drama",
        "lead": "piano",
        "secondary_lead": "flute",
        "bed": ["cello", "tremolo"],
        "rhythm": [],
        "accent": "harp",
        "instruments_tr": ["Konser Piyanosu", "Çello", "Yaylı Tremolo", "Flüt"],
    }


def _semitone_diff(f_a: float, f_b: float) -> float:
    if f_a <= 0 or f_b <= 0:
        return 0.0
    return 12.0 * math.log2(f_b / f_a)


def _is_pitch_class_in(freq: float, reference_freqs: List[float], tol_cents: float = 40.0) -> bool:
    for rf in reference_freqs:
        st = abs(_semitone_diff(rf, freq))
        mod = st % 12.0
        if mod < tol_cents / 100.0 or (12.0 - mod) < tol_cents / 100.0:
            return True
    return False


def _sec_to_smpte(sec: float, fps: int = 24) -> str:
    total_frames = int(round(max(0.0, sec) * fps))
    ff = total_frames % fps
    total_s = total_frames // fps
    ss = total_s % 60
    mm = (total_s // 60) % 60
    hh = total_s // 3600
    return f"{hh:02d}:{mm:02d}:{ss:02d}:{ff:02d}"


def choose_perceptual_next_note(
    prev_freq: Optional[float],
    prev_step_semitones: float,
    candidate_freqs: List[float],
    chord_freqs: List[float],
    tonic_freq: float,
    step_in_bar: int,
    bar_in_phrase: int,
    neuron_voltage: float = 0.8,
    synaptic_weight: float = 0.5,
    tension: float = 0.35,
    repeat_streak: int = 0,
    pitch_class_bias: Optional[Dict[int, float]] = None,
    prefer_heroic_leap: bool = False,
    rng: Optional[random.Random] = None,
) -> float:
    if not candidate_freqs:
        return 261.63
    if prev_freq is None or prev_freq <= 0:
        for cf in candidate_freqs:
            if _is_pitch_class_in(cf, [tonic_freq]) and 240.0 <= cf <= 420.0:
                return float(cf)
        return float(candidate_freqs[len(candidate_freqs) // 2])

    is_strong_beat = (step_in_bar in (0, 2))
    is_cadence_end = (bar_in_phrase == 3 and step_in_bar >= 2)

    scored: List[Tuple[float, float]] = []
    for cand in candidate_freqs:
        diff = _semitone_diff(prev_freq, cand)
        dist = abs(diff)

        if 1.8 <= dist <= 4.3:
            vl_score = 1.12
        elif 4.5 <= dist <= 7.4:
            vl_score = 1.40 if (prefer_heroic_leap and diff > 0) else 0.78
        elif 0.8 <= dist < 1.8:
            vl_score = 0.55 if is_cadence_end else 0.32
        elif dist < 0.8:
            vl_score = -1.05 if repeat_streak >= 1 else 0.10
        elif dist <= 9.5:
            vl_score = 0.15
        else:
            vl_score = -0.90

        gap_score = 0.0
        if abs(prev_step_semitones) >= 5.0 and diff != 0:
            if (prev_step_semitones > 0 and -4.2 <= diff <= -1.0) or (prev_step_semitones < 0 and 1.0 <= diff <= 4.2):
                gap_score = 0.78

        in_chord = _is_pitch_class_in(cand, chord_freqs)
        chord_score = 0.82 if (is_strong_beat and in_chord) else (0.30 if in_chord else 0.0)
        cadence_score = 1.10 if (is_cadence_end and _is_pitch_class_in(cand, [tonic_freq])) else 0.0

        semitone_mod = int(round(dist)) % 12
        affinity_bonus = HARMONIC_AFFINITY.get(semitone_mod, 0.25) * 0.42

        neural_bonus = 0.0
        if pitch_class_bias:
            midi_est = int(round(69.0 + 12.0 * math.log2(max(20.0, cand) / 440.0)))
            neural_bonus = float(pitch_class_bias.get(midi_est % 12, 0.0)) * 0.48

        total = vl_score + gap_score + chord_score + cadence_score + affinity_bonus + neural_bonus
        scored.append((total, float(cand)))

    scored.sort(key=lambda item: item[0], reverse=True)
    top_k = scored[:3]
    r = rng if rng is not None else random
    if len(top_k) == 1:
        return top_k[0][1]

    weights = []
    for idx, (sc, _) in enumerate(top_k):
        bio_mod = (1.0 + max(0.0, synaptic_weight) * 0.40) if idx == 0 else (0.50 + max(0.0, neuron_voltage) * 0.30)
        weights.append(max(0.05, math.exp(sc * 0.80) * bio_mod))
    return r.choices([c for _, c in top_k], weights=weights, k=1)[0]


def _compose_destination_leitmotif(
    simulator: ConnectomeSimulator,
    climax_palette: Dict[str, Any],
    rng: random.Random,
) -> List[float]:
    """Destination-First: Önce doruk (climax) sahnesinin 4 notalık kahraman ana temasını besteler."""
    scale = climax_palette["scale_freqs"]
    chords = climax_palette["chords"]
    motif: List[float] = []
    tonic = 261.63
    n0 = min(scale, key=lambda f: abs(f - tonic))
    motif.append(float(n0))

    prev_f = float(n0)
    prev_semi = 0.0
    for step_i in range(1, 4):
        cands = simulator.step(pacing_mode="climax", tension=0.55)
        pc_bias = simulator.get_pitch_class_bias()
        win_v = float(cands[0]["v"]) if cands else 0.85
        chord_tones = chords[step_i % len(chords)]["tones"]
        nxt = choose_perceptual_next_note(
            prev_freq=prev_f,
            prev_step_semitones=prev_semi,
            candidate_freqs=scale,
            chord_freqs=chord_tones,
            tonic_freq=tonic,
            step_in_bar=step_i,
            bar_in_phrase=3 if step_i == 3 else step_i,
            neuron_voltage=win_v,
            synaptic_weight=0.72,
            tension=0.50,
            repeat_streak=0,
            pitch_class_bias=pc_bias,
            prefer_heroic_leap=(step_i == 1),
            rng=rng,
        )
        prev_semi = _semitone_diff(prev_f, nxt)
        prev_f = nxt
        motif.append(float(nxt))

    return motif


_EPIC_CLIMAX_KWS = ("climax", "doruk", "güneş", "sun", "fırlama", "roket", "patlama", "zafer", "final_epic", "epic_climax", "zirve")
_EPIC_HEROIC_KWS = ("epik", "epic", "kahraman", "heroic", "süpermen", "superman", "uçuş", "flight", "soaring", "aksiyon", "action", "kovalamaca", "chase", "savaş", "battle", "yükseliş", "şelale", "hızlı")
_SLOW_EMOTIONAL_KWS = ("slow", "yavaş", "duygusal", "emotional", "hüzün", "sad", "romantik", "romantic", "veda", "aşk", "anı", "memory", "sessiz", "dingin", "nostaljik", "melancholic", "dram")
_CALM_KWS = ("sakin", "calm", "sahil", "gün batımı", "sunset", "sohbet", "çay", "kahve", "kafe", "apartman", "kaleiçi", "yat limanı", "gece", "night", "huzur")
_TENSE_KWS = ("gerilim", "tense", "şüphe", "suspicion", "tehlike", "gizem", "mystery", "korku", "şok", "shocked", "anxious", "karanlık", "takip", "anomali")


def infer_scene_mood(scene: Dict[str, Any]) -> str:
    explicit = str(scene.get("music_style") or scene.get("pacing") or scene.get("mood") or "").strip().lower()
    if explicit in MOOD_PALETTES:
        return explicit
    if explicit in ("epic_climax", "climax", "doruk", "final_epic"):
        return "epic_climax"
    if explicit in ("epic", "epik", "heroic", "action", "aksiyon", "hızlı", "fast"):
        return "heroic_flight"
    if explicit in ("slow", "yavaş", "emotional", "duygusal", "romantic", "romantik", "sad", "hüzün"):
        return "slow_emotional"
    if explicit in ("calm", "sakin", "chill", "ambient"):
        return "calm"
    if explicit in ("tense", "gerilim", "mystery", "gizem"):
        return "tense"

    if scene.get("isIntro"):
        return "intro_cosmic"

    env = str(scene.get("environment") or "").strip().lower()
    beat_kind = str(scene.get("beatKind") or "").strip().lower()
    emotion = str(scene.get("emotion") or "").strip().lower()
    suspicion = int(scene.get("suspicion") or 0)
    combined_text = " ".join([
        env, beat_kind, emotion,
        str(scene.get("action") or "").lower(),
        str(scene.get("visual_prompt") or "").lower(),
        str(scene.get("text") or "").lower(),
        str(scene.get("dialogue") or "").lower(),
    ])

    if any(k in combined_text for k in _EPIC_CLIMAX_KWS):
        return "epic_climax"
    if any(k in combined_text for k in _EPIC_HEROIC_KWS):
        return "heroic_flight"
    if env == "silicon_core" or emotion in ("revelation", "awakening"):
        return "revelation_final"
    if beat_kind == "world_anomaly" or suspicion >= 68:
        return "world_anomaly"
    if env in ("blackhole_horizon", "launch_pad", "deep_space_cockpit", "orbital_station"):
        return "tense" if suspicion >= 38 or emotion in ("tense", "shocked", "anxious") else "cosmic_epic"
    if suspicion >= 35 or any(k in combined_text for k in _TENSE_KWS):
        return "tense"
    if any(k in combined_text for k in _SLOW_EMOTIONAL_KWS):
        return "slow_emotional"
    if env in ("ali_workshop", "nasa_briefing") or emotion == "curious":
        return "curious"
    if any(k in combined_text for k in _CALM_KWS):
        return "calm"
    return "calm"


def render_adaptive_film_bgm(
    scenes: List[Dict[str, Any]],
    output_wav_path: str | Path,
    *,
    seed: int = 42,
    num_neurons: int = 1024,
    duck_during_speech: bool = True,
    base_gain: float = 0.84,
    fps: int = 24,
) -> Dict[str, Any]:
    """
    Sahneye göre otomatik enstrüman kadrosu seçen 5-Stem (STR, BR, WW, PERC, SYNTH)
    Sinek Beyni orkestral film müziği motoru.
    """
    out_path = Path(output_wav_path)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    rng = random.Random(seed)
    simulator = ConnectomeSimulator(num_neurons=num_neurons, seed=seed)
    lobe_totals = {"melody": 0, "harmony": 0, "rhythm": 0, "gaba": 0}

    # 1. LEKE SEANSI (Spotting) + SAHNEYE ÖZEL ENSTRÜMAN KADROSU
    timeline_windows: List[Dict[str, Any]] = []
    cue_sheet: List[Dict[str, Any]] = []
    cursor = 0.0
    for idx, sc in enumerate(scenes):
        dur = max(1.5, float(sc.get("durationInSeconds") or sc.get("durationSec") or 3.0))
        mood_id = infer_scene_mood(sc)
        pal = MOOD_PALETTES.get(mood_id, MOOD_PALETTES["calm"])
        pacing = pal["pacing_mode"]
        cast = select_scene_instrumentation(sc, mood_id, pacing)
        w = {
            "index": idx,
            "start": cursor,
            "end": cursor + dur,
            "dur": dur,
            "mood": mood_id,
            "pacing": pacing,
            "cast": cast,
            "is_intro": bool(sc.get("isIntro")),
            "has_speech": bool(str(sc.get("text") or "").strip()) and not bool(sc.get("isIntro")),
        }
        timeline_windows.append(w)
        cue_sheet.append({
            "cue": idx + 1,
            "smpte_in": _sec_to_smpte(cursor, fps=fps),
            "smpte_out": _sec_to_smpte(cursor + dur, fps=fps),
            "mood": mood_id,
            "pacing": pacing,
            "ensemble_profile": cast["profile"],
            "instruments": cast["instruments_tr"],
        })
        cursor += dur

    total_sec = max(4.0, cursor)
    total_samples = int(total_sec * SAMPLE_RATE)

    # 2. FRAME-LOCKED TEMPO MATEMATİĞİ (B = M * T / 60)
    median_dur = sorted(w["dur"] for w in timeline_windows)[len(timeline_windows) // 2]
    locked_bpm = round(240.0 / median_dur, 2)
    if locked_bpm < 66.0:
        locked_bpm *= 2.0
    elif locked_bpm > 108.0:
        locked_bpm *= 0.5
    beat_sec = 60.0 / locked_bpm

    # 3. DESTINATION-FIRST LEITMOTIF BESTELEME
    has_climax = any(w["pacing"] in ("epic", "climax") for w in timeline_windows)
    climax_pal = MOOD_PALETTES["epic_climax"] if has_climax else MOOD_PALETTES["slow_emotional"]
    hero_leitmotif = _compose_destination_leitmotif(simulator, climax_pal, rng)

    # 4. 5-STEM OTOBÜS MİMARİSİ
    str_legato = VoiceTrack(total_samples, max_polyphony=6, choke_decay_sec=0.14)
    str_spiccato = VoiceTrack(total_samples, max_polyphony=6, choke_decay_sec=0.05)
    br_lead = VoiceTrack(total_samples, max_polyphony=4, choke_decay_sec=0.12)
    br_low = VoiceTrack(total_samples, max_polyphony=3, choke_decay_sec=0.18)
    ww_keys_guitar = VoiceTrack(total_samples, max_polyphony=6, choke_decay_sec=0.08)
    ww_wind_harp = VoiceTrack(total_samples, max_polyphony=4, choke_decay_sec=0.09)
    perc_track = VoiceTrack(total_samples, max_polyphony=6, choke_decay_sec=0.04)
    synth_pad = VoiceTrack(total_samples, max_polyphony=4, choke_decay_sec=0.25)

    intervals_log: List[float] = []
    moods_used: set[str] = set()
    total_spikes = 0
    hit_points_sec: List[float] = []
    cut_hit_offset_sec = 2.0 / float(fps)

    # 5. SAHNE BAZLI ENSTRÜMAN İCRASI
    for w_idx, win in enumerate(timeline_windows):
        mood_id = win["mood"]
        moods_used.add(mood_id)
        palette = MOOD_PALETTES.get(mood_id, MOOD_PALETTES["calm"])
        pacing = win["pacing"]
        cast = win["cast"]
        is_speech = bool(win["has_speech"]) and duck_during_speech
        chords = palette["chords"]
        chord_obj = chords[w_idx % len(chords)]
        root_f = float(chord_obj["root"])
        tones = [float(x) for x in chord_obj["tones"]]

        # Sahne geçişinde Zil Kreşendosu (sakin -> epik/doruk geçişlerinde)
        if w_idx > 0:
            prev_pacing = timeline_windows[w_idx - 1]["pacing"]
            if pacing in ("epic", "climax") and prev_pacing != pacing:
                hit_t = win["start"] + cut_hit_offset_sec
                hit_points_sec.append(round(hit_t, 3))
                swell_dur = 1.45
                swell_start = max(0, int((hit_t - swell_dur * 0.78) * SAMPLE_RATE))
                perc_track.play_note(
                    render_cymbal_swell(duration=swell_dur, velocity=0.60 if pacing == "epic" else 0.78),
                    swell_start, 5000.0, pan=0.50, gain=0.76,
                )

        # Yumuşak Sound Bridge Pedi (sadece çok ince arka plan bağı)
        pad_start = int(win["start"] * SAMPLE_RATE)
        pad_vel = 0.20 if pacing == "slow" else (0.30 if pacing == "build" else 0.36)
        synth_pad.play_note(
            render_cinematic_pad(root_f * 2.0, duration=win["dur"] + 0.90, velocity=pad_vel),
            pad_start, root_f * 2.0, pan=0.50, gain=0.55, negative_delay_ms=-120.0,
        )

        num_beats = max(2, int(round(win["dur"] / beat_sec)))
        prev_mel: Optional[float] = None
        prev_semi = 0.0

        bed_list = cast["bed"]
        rhythm_list = cast["rhythm"]
        lead_inst = cast["lead"]
        sec_lead = cast["secondary_lead"]
        accent_inst = cast["accent"]

        for b_i in range(num_beats):
            agogic_ms = 18.0 if (b_i == num_beats - 1) else rng.uniform(-7.0, 7.0)
            beat_t = win["start"] + b_i * beat_sec + (agogic_ms / 1000.0)
            if beat_t >= total_sec - 0.08:
                break
            b_sample = int(max(0.0, beat_t) * SAMPLE_RATE)

            cands = simulator.step(pacing_mode=pacing, tension=float(palette["tension"]))
            for k_lobe, cnt in simulator.last_lobe_spikes.items():
                lobe_totals[k_lobe] = lobe_totals.get(k_lobe, 0) + int(cnt)
            total_spikes += max(1, sum(simulator.last_lobe_spikes.values()))
            win_v = float(cands[0]["v"]) if cands else 0.80
            pc_bias = simulator.get_pitch_class_bias()

            # ── 1) ARMONİK ZEMİN (BED — sadece bu sahneye atanan zemin enstrümanları) ──
            if b_i == 0:
                if "cello" in bed_list:
                    str_legato.play_note(
                        render_strings_legato(root_f * 2.0, duration=win["dur"] + 0.5, velocity=0.58 if pacing == "slow" else 0.78),
                        b_sample, root_f * 2.0, pan=0.36, gain=0.72, negative_delay_ms=-155.0,
                    )
                if "tremolo" in bed_list:
                    str_legato.play_note(
                        render_strings_tremolo(tones[-1], duration=win["dur"] + 0.35, velocity=0.34 if pacing == "slow" else 0.56),
                        b_sample, tones[-1], pan=0.68, gain=0.50, negative_delay_ms=-155.0,
                    )
                if "low_brass" in bed_list:
                    br_low.play_note(
                        render_low_brass(root_f * 2.0, duration=win["dur"] + 0.5, velocity=0.74 if pacing == "epic" else 0.90),
                        b_sample, root_f * 2.0, pan=0.45, gain=0.80, negative_delay_ms=-110.0,
                    )
                if "strings_legato" in bed_list:
                    str_legato.play_note(
                        render_strings_legato(tones[-1], duration=win["dur"] + 0.45, velocity=0.78 if pacing == "epic" else 0.88),
                        b_sample, tones[-1], pan=0.72, gain=0.76, negative_delay_ms=-155.0,
                    )
                if "organ" in bed_list:
                    ww_keys_guitar.play_note(
                        render_pipe_organ_note(root_f * 2.0, duration=win["dur"] + 0.4, velocity=0.66),
                        b_sample, root_f * 2.0, pan=0.48, gain=0.72, negative_delay_ms=-90.0,
                    )

            # Pizzicato bas yürüyüşü (Akdeniz sahil veya gizem sahneleri için)
            if "pizzicato" in bed_list and b_i in (0, 2):
                piz_f = root_f * 2.0 if b_i == 0 else tones[min(2, len(tones) - 1)] * 0.5
                if piz_f < 90.0:
                    piz_f *= 2.0
                str_spiccato.play_note(
                    render_strings_pizzicato(piz_f, duration=0.70, velocity=0.66 if b_i == 0 else 0.52),
                    b_sample, piz_f, pan=0.42, gain=0.68,
                )

            # ── 2) RİTİM MOTORU (Sadece bu sahneye atanan ritim enstrümanları) ──
            if not is_speech:
                if "spiccato" in rhythm_list:
                    for sub in (0, 1):
                        sub_s = b_sample + int(sub * (beat_sec * 0.5) * SAMPLE_RATE)
                        sp_f = tones[(b_i * 2 + sub) % min(4, len(tones))]
                        sp_vel = (0.78 if pacing == "climax" else 0.68) * (1.0 if sub == 0 else 0.78)
                        str_spiccato.play_note(
                            render_strings_spiccato(sp_f, duration=0.29, velocity=sp_vel),
                            sub_s, sp_f, pan=0.28 if sub == 0 else 0.72, gain=0.72, negative_delay_ms=-35.0,
                        )
                if "timpani" in rhythm_list:
                    hit_beats = (0, 1, 2, 3) if pacing == "climax" else (0, 2)
                    if b_i in hit_beats:
                        t_vel = (0.94 if pacing == "climax" else 0.80) * (1.0 if b_i in (0, 2) else 0.72)
                        perc_track.play_note(
                            render_timpani_boom(freq=root_f, duration=1.25, velocity=t_vel),
                            b_sample, root_f, pan=0.50, gain=0.86,
                        )
                if "tick" in rhythm_list:
                    perc_track.play_note(render_clock_tick(velocity=0.30), b_sample, 2400.0, pan=0.54, gain=0.42)
                if "pluck" in rhythm_list:
                    pl_f = tones[b_i % len(tones)] * 2.0
                    ww_wind_harp.play_note(render_synth_pluck(pl_f, duration=0.36, velocity=0.58), b_sample, pl_f, pan=0.62, gain=0.58)

            # ── 3) BAŞ ENSTRÜMAN (LEAD) & LEITMOTIF İCRASI ──
            play_beats = (0, 2) if pacing == "slow" else (0, 1, 2, 3)
            if not is_speech and b_i in play_beats:
                if pacing == "slow":
                    frag_idx = (w_idx * 2 + (0 if b_i == 0 else 1)) % len(hero_leitmotif)
                    mel_f = hero_leitmotif[frag_idx]
                    if b_i == 2 and rng.random() < 0.30:
                        mel_f = choose_perceptual_next_note(
                            prev_freq=prev_mel, prev_step_semitones=prev_semi,
                            candidate_freqs=palette["scale_freqs"], chord_freqs=tones,
                            tonic_freq=261.63, step_in_bar=b_i, bar_in_phrase=w_idx % 4,
                            neuron_voltage=win_v, pitch_class_bias=pc_bias, rng=rng,
                        )
                else:
                    mel_f = hero_leitmotif[b_i % len(hero_leitmotif)]
                    if pacing == "climax" and b_i == num_beats - 1:
                        mel_f = 523.25  # C5 Zafer Kadansı

                if prev_mel:
                    prev_semi = _semitone_diff(prev_mel, mel_f)
                    intervals_log.append(abs(prev_semi))
                prev_mel = mel_f

                # Sahnenin baş enstrümanını çal!
                if lead_inst == "mediterranean_guitar":
                    # Akdeniz Akustik Gitarı: Sıcak arpej + melodi (Karplus-Strong)
                    ww_keys_guitar.play_note(
                        render_mediterranean_guitar(mel_f, duration=2.1, velocity=0.80 if b_i == 0 else 0.72),
                        b_sample, mel_f, pan=0.46, gain=0.88,
                    )
                    # İnce gitar armoni teli (+1/2 vuruş sonra)
                    arp_s = b_sample + int(beat_sec * 0.5 * SAMPLE_RATE)
                    arp_f = tones[(b_i + 2) % len(tones)]
                    ww_keys_guitar.play_note(
                        render_mediterranean_guitar(arp_f, duration=1.8, velocity=0.60),
                        arp_s, arp_f, pan=0.56, gain=0.68,
                    )
                elif lead_inst == "piano":
                    ww_keys_guitar.play_note(
                        render_piano_note(mel_f, duration=2.2, velocity=0.68 if pacing == "slow" else 0.80, is_bass=False),
                        b_sample, mel_f, pan=0.50, gain=0.82,
                    )
                elif lead_inst == "french_horn":
                    if b_i in (0, 2):
                        br_lead.play_note(
                            render_french_horn(mel_f, duration=beat_sec * 1.95, velocity=0.88 if b_i == 0 else 0.82),
                            b_sample, mel_f, pan=0.54, gain=0.92, negative_delay_ms=-95.0,
                        )
                elif lead_inst == "heroic_trumpet":
                    # Kahraman Trompeti: Bir oktav parlak süper kahraman fanfarı!
                    tpt_f = mel_f * 2.0 if mel_f < 360.0 else mel_f
                    tpt_dur = beat_sec * (2.2 if b_i == num_beats - 1 else 1.25)
                    br_lead.play_note(
                        render_heroic_trumpet(tpt_f, duration=tpt_dur, velocity=0.94),
                        b_sample, tpt_f, pan=0.52, gain=0.94, negative_delay_ms=-55.0,
                    )
                elif lead_inst == "organ":
                    ww_keys_guitar.play_note(
                        render_pipe_organ_note(mel_f, duration=beat_sec * 1.8, velocity=0.76),
                        b_sample, mel_f, pan=0.50, gain=0.80, negative_delay_ms=-85.0,
                    )

                # İkincil eşlik / nefes enstrümanı
                if sec_lead == "ney_flute" and b_i == 0:
                    ney_f = mel_f * 2.0 if mel_f < 320.0 else mel_f
                    ww_wind_harp.play_note(
                        render_ney_flute(ney_f, duration=2.3, velocity=0.58),
                        b_sample, ney_f, pan=0.60, gain=0.70, negative_delay_ms=-90.0,
                    )
                elif sec_lead == "flute" and b_i == 0:
                    fl_f = mel_f * 2.0 if mel_f < 320.0 else mel_f
                    ww_wind_harp.play_note(
                        render_woodwind_flute(fl_f, duration=2.0, velocity=0.48),
                        b_sample, fl_f, pan=0.60, gain=0.58, negative_delay_ms=-70.0,
                    )
                elif sec_lead == "french_horn":
                    h_dur = beat_sec * (2.1 if b_i == num_beats - 1 else 1.25)
                    br_lead.play_note(
                        render_french_horn(mel_f, duration=h_dur, velocity=0.88),
                        b_sample, mel_f, pan=0.44, gain=0.82, negative_delay_ms=-95.0,
                    )
                elif sec_lead == "strings_legato" and b_i in (0, 2):
                    hv = mel_f * 2.0 if mel_f < 420.0 else mel_f
                    str_legato.play_note(
                        render_strings_legato(hv, duration=beat_sec * 2.0, velocity=0.82),
                        b_sample, hv, pan=0.68, gain=0.82, negative_delay_ms=-155.0,
                    )

            # ── 4) RENK / AKSAN ENSTRÜMANI (Arp glissando veya pırıltısı) ──
            if not is_speech and accent_inst == "harp":
                if pacing == "climax" and b_i == 0:
                    for gi, gf in enumerate(tones[:5]):
                        g_s = b_sample + int(gi * 0.055 * SAMPLE_RATE)
                        ww_wind_harp.play_note(render_harp_note(gf * 2.0, duration=2.2, velocity=0.68), g_s, gf * 2.0, pan=0.66, gain=0.66)
                elif pacing == "slow" and b_i == 3:
                    hf = tones[-1] * 2.0 if tones[-1] < 450.0 else tones[-1]
                    ww_wind_harp.play_note(render_harp_note(hf, duration=2.1, velocity=0.46), b_sample, hf, pan=0.64, gain=0.56)

    # 6. 5-STEM OTOBÜS TOPLAMA + STEM EQ
    str_l, str_r = apply_stem_eq(
        str_legato.buffer_l * 0.90 + str_spiccato.buffer_l * 0.78,
        str_legato.buffer_r * 0.90 + str_spiccato.buffer_r * 0.78,
        "STR",
    )
    br_l, br_r = apply_stem_eq(
        br_lead.buffer_l * 0.96 + br_low.buffer_l * 0.82,
        br_lead.buffer_r * 0.96 + br_low.buffer_r * 0.82,
        "BR",
    )
    ww_l, ww_r = apply_stem_eq(
        ww_keys_guitar.buffer_l * 0.96 + ww_wind_harp.buffer_l * 0.84,
        ww_keys_guitar.buffer_r * 0.96 + ww_wind_harp.buffer_r * 0.84,
        "WW",
    )
    perc_l, perc_r = perc_track.buffer_l * 0.88, perc_track.buffer_r * 0.88
    synth_l, synth_r = apply_stem_eq(synth_pad.buffer_l * 0.62, synth_pad.buffer_r * 0.62, "SYNTH")

    # 7. SCORING STAGE SALON YANKISI
    str_l, str_r = apply_scoring_stage_hall(str_l, str_r, wet=0.32, pre_delay_ms=26.0)
    br_l, br_r = apply_scoring_stage_hall(br_l, br_r, wet=0.36, pre_delay_ms=34.0)
    ww_l, ww_r = apply_scoring_stage_hall(ww_l, ww_r, wet=0.26, pre_delay_ms=20.0)
    perc_l, perc_r = apply_scoring_stage_hall(perc_l, perc_r, wet=0.20, pre_delay_ms=30.0)

    mix_l = str_l + br_l + ww_l + perc_l + synth_l
    mix_r = str_r + br_r + ww_r + perc_r + synth_r

    # Konuşma pencerelerinde otomatik ducking
    env = np.ones(total_samples, dtype=np.float32) * float(base_gain)
    if duck_during_speech and timeline_windows:
        for w in timeline_windows:
            i0 = max(0, min(total_samples, int(w["start"] * SAMPLE_RATE)))
            i1 = max(0, min(total_samples, int(w["end"] * SAMPLE_RATE)))
            if i1 <= i0:
                continue
            target_mul = 0.25 if w["has_speech"] else 1.0
            env[i0:i1] = float(base_gain) * target_mul
        win_len = max(64, int(SAMPLE_RATE * 0.14))
        kernel = np.ones(win_len, dtype=np.float32) / float(win_len)
        env = np.convolve(env, kernel, mode="same")

    fade_in = min(total_samples // 5, int(SAMPLE_RATE * 0.22))
    fade_out = min(total_samples // 4, int(SAMPLE_RATE * 0.80))
    if fade_in > 0:
        env[:fade_in] *= np.linspace(0.0, 1.0, fade_in, dtype=np.float32)
    if fade_out > 0:
        env[-fade_out:] *= 0.5 * (1.0 + np.cos(np.linspace(0.0, math.pi, fade_out, dtype=np.float32)))

    mix_l = np.nan_to_num(signal.sosfilt(SOS_AIR_LP, mix_l * env), nan=0.0, posinf=0.0, neginf=0.0).astype(np.float32)
    mix_r = np.nan_to_num(signal.sosfilt(SOS_AIR_LP, mix_r * env), nan=0.0, posinf=0.0, neginf=0.0).astype(np.float32)

    peak = float(max(np.max(np.abs(mix_l)), np.max(np.abs(mix_r)), 1e-6))
    target_peak = 0.89
    mix_l = np.tanh((mix_l / peak) * target_peak * 1.05) / math.tanh(1.05)
    mix_r = np.tanh((mix_r / peak) * target_peak * 1.05) / math.tanh(1.05)

    stereo = np.stack([mix_l, mix_r], axis=1)
    pcm16 = np.clip(np.nan_to_num(stereo, nan=0.0) * 32767.0, -32768, 32767).astype(np.int16)

    with wave.open(str(out_path), "wb") as wf:
        wf.setnchannels(2)
        wf.setsampwidth(2)
        wf.setframerate(SAMPLE_RATE)
        wf.writeframes(pcm16.tobytes())

    avg_semi = round(sum(intervals_log) / len(intervals_log), 2) if intervals_log else 0.0
    return {
        "path": str(out_path),
        "duration_sec": round(total_sec, 2),
        "locked_bpm": locked_bpm,
        "fps": fps,
        "num_neurons": simulator.num_neurons,
        "weights_source": simulator.weights_source,
        "total_spikes": total_spikes,
        "lobe_spikes": lobe_totals,
        "notes_played": len(intervals_log) + 1,
        "avg_interval_semitones": avg_semi,
        "moods_used": sorted(moods_used),
        "destination_leitmotif_hz": [round(f, 2) for f in hero_leitmotif],
        "hit_points_sec": hit_points_sec,
        "cue_sheet": cue_sheet,
    }
