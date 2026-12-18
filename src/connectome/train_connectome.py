#!/usr/bin/env python3
"""
src/connectome/train_connectome.py
==================================
"fon music" NotebookLM Sinema Müziği Üretim Mantığı ile Baştan Eğitilen
1024 Nöronlu, 4 Loblu Drosophila Connectome Film Müziği Eğiticisi.

"fon music" Kaynaklarından Entegre Edilen Çekirdek İlkeler:
1. Destination-First Leitmotif Arc (Önce Doruk Teması -> Geriye Dönük Fragmanlar)
2. Dramaturjik Paralel / Kontrapuntal Anlatı & Leke Seansı (Spotting) Modları
3. Expression Maps / Artikülasyon Uzmanlaşması (Legato, Spiccato, Tremolo, Pizzicato, Brass Heroic)
4. Yakın Ses Yönlendirme (Voice-Leading), Gap-Fill Çözülmesi ve Güçlü V->I Kadans Çekimi
5. "Less Is More" + GABAerjik Disonans / Mekanik Tekrar Freni (%18.75 İnhibitör Lob)

Mimari (1024 Nöron):
- Lob 0 (0..447)    : Melodi & Leitmotif Lobu (448 Excitatory) — 32 perde yuvası x 14 nöron
- Lob 1 (448..671)  : Armoni & Kadans Lobu (224 Excitatory) — tonik/dominant çekimi, Lydian/Minör/Türk dizileri
- Lob 2 (672..831)  : Artikülasyon & Dramaturji Lobu (160 Excitatory) — slow_legato / build_spiccato / epic_brass / climax_tutti
- Lob 3 (832..1023) : GABAerjik İnhibitör Lob (192 Inhibitory, %18.75) — disonans, triton ve aşırı tekrar freni
"""

from __future__ import annotations

import argparse
import json
import math
import random
from pathlib import Path
from typing import Any, Dict, List, Tuple

import numpy as np

NUM_NEURONS = 1024
MELODY_START, MELODY_END = 0, 448        # 448 excitatory (32 pitch slots x 14 neurons)
HARMONY_START, HARMONY_END = 448, 672    # 224 excitatory (12 pitch classes + cadential hubs)
RHYTHM_START, RHYTHM_END = 672, 832      # 160 excitatory (4 dramaturgic/articulation zones x 40 neurons)
GABA_START, GABA_END = 832, 1024         # 192 inhibitory (18.75% biological GABAergic ratio)

PITCH_SLOTS = 32
NEURONS_PER_SLOT = (MELODY_END - MELODY_START) // PITCH_SLOTS  # 14

HARMONIC_AFFINITY = {
    0: 0.86,   # Unison / Oktav
    7: 0.96,   # Tam 5'li (Kahramanlık & Leitmotif omurgası)
    5: 0.90,   # Tam 4'lü (Açık sinematik aralık)
    4: 0.92,   # Majör 3'lü (Sıcak çözülme)
    3: 0.90,   # Minör 3'lü (Duygusal / Dramatik çekirdek)
    9: 0.82,   # Majör 6'lı (Lirik yükseliş)
    8: 0.78,   # Minör 6'lı (Sinematik hüzün)
    2: 0.84,   # Majör 2'li (Doğal adım adım akış)
    10: 0.52,  # Minör 7'li
    11: 0.44,  # Majör 7'li (Lider ses)
    1: 0.10,   # Minör 2'li (Sert disonans — GABA frenli)
    6: 0.06,   # Triton (Sert gerilim — GABA frenli)
}

# "fon music" Destination-First Leitmotif + Film Scoring Eğitim Külliyatı
# Format: (suite_name, dramaturgy_mode, [(midi_note, beat_strength, phrase_role), ...])
# phrase_role: "motif_frag", "develop", "climax", "cadence"
FON_MUSIC_CORPUS: List[Tuple[str, str, List[Tuple[int, float, str]]]] = [
    # 1. Destination-First Kahramanlık Yayı (C Lydian / Majör — Superman & Gök Uçuşu)
    ("fon_heroic_climax_destination", "climax", [
        (60, 1.0, "climax"), (67, 0.95, "climax"), (69, 0.80, "climax"), (71, 0.85, "climax"),
        (72, 1.0, "climax"), (74, 0.90, "climax"), (76, 1.0, "climax"), (79, 1.0, "climax"),
        (76, 0.80, "develop"), (74, 0.75, "develop"), (72, 0.95, "cadence"), (71, 0.70, "cadence"), (72, 1.0, "cadence"),
    ]),
    ("fon_heroic_early_fragment", "slow", [
        (60, 1.0, "motif_frag"), (64, 0.70, "motif_frag"), (67, 0.90, "motif_frag"), (64, 0.65, "motif_frag"),
        (62, 0.75, "develop"), (60, 0.95, "cadence"), (67, 0.85, "motif_frag"), (65, 0.70, "develop"),
        (64, 0.80, "develop"), (62, 0.75, "cadence"), (60, 1.0, "cadence"),
    ]),
    ("fon_heroic_soaring_build", "epic", [
        (60, 1.0, "motif_frag"), (67, 0.90, "develop"), (66, 0.75, "develop"), (67, 0.95, "develop"),
        (71, 0.85, "develop"), (72, 1.0, "climax"), (74, 0.85, "climax"), (72, 0.80, "develop"),
        (69, 0.75, "develop"), (67, 0.90, "develop"), (72, 1.0, "cadence"),
    ]),
    ("fon_brass_noble_fanfare", "epic", [
        (55, 1.0, "motif_frag"), (60, 0.95, "develop"), (64, 0.85, "develop"), (67, 1.0, "climax"),
        (65, 0.75, "develop"), (64, 0.80, "develop"), (62, 0.85, "develop"), (67, 0.95, "climax"),
        (72, 1.0, "climax"), (71, 0.80, "cadence"), (72, 1.0, "cadence"),
    ]),

    # 2. "Less Is More" İntim & Duygusal Slow Yaylar (Piyano + Yaylı Tremolo / Çello)
    ("fon_intimate_sunset_arc", "slow", [
        (64, 1.0, "motif_frag"), (62, 0.65, "motif_frag"), (60, 0.85, "motif_frag"), (64, 0.75, "develop"),
        (67, 0.95, "develop"), (65, 0.70, "develop"), (64, 0.80, "develop"), (62, 0.75, "cadence"),
        (60, 1.0, "cadence"), (57, 0.80, "motif_frag"), (60, 0.85, "develop"), (62, 0.75, "cadence"), (60, 1.0, "cadence"),
    ]),
    ("fon_melancholic_nocturne", "slow", [
        (65, 1.0, "motif_frag"), (68, 0.80, "motif_frag"), (72, 0.95, "develop"), (70, 0.75, "develop"),
        (68, 0.80, "develop"), (67, 0.70, "develop"), (65, 0.95, "cadence"),
        (63, 0.75, "develop"), (65, 0.85, "develop"), (68, 0.95, "develop"), (67, 0.75, "cadence"), (65, 1.0, "cadence"),
    ]),
    ("fon_minimalist_satie_calm", "slow", [
        (66, 1.0, "motif_frag"), (69, 0.80, "motif_frag"), (67, 0.70, "develop"), (66, 0.80, "develop"),
        (61, 0.75, "develop"), (59, 0.65, "develop"), (61, 0.80, "cadence"), (62, 1.0, "cadence"),
        (57, 0.90, "motif_frag"), (62, 0.80, "develop"), (66, 0.85, "develop"), (64, 0.75, "cadence"), (62, 1.0, "cadence"),
    ]),
    ("fon_tender_resolution", "slow", [
        (69, 1.0, "motif_frag"), (67, 0.70, "motif_frag"), (64, 0.85, "develop"), (62, 0.70, "develop"),
        (60, 0.95, "cadence"), (62, 0.70, "develop"), (64, 0.85, "develop"), (67, 0.95, "climax"),
        (65, 0.75, "develop"), (64, 0.80, "cadence"), (60, 1.0, "cadence"),
    ]),

    # 3. Gerilim, Gizem & Ostinato Tırmanış (Spiccato Yaylı + Pulslar)
    ("fon_spiccato_tension_build", "build", [
        (62, 1.0, "motif_frag"), (65, 0.80, "motif_frag"), (69, 0.90, "develop"), (67, 0.75, "develop"),
        (65, 0.80, "develop"), (64, 0.70, "develop"), (62, 0.95, "develop"),
        (67, 0.90, "develop"), (69, 0.95, "climax"), (70, 0.85, "climax"), (69, 0.80, "cadence"), (62, 1.0, "cadence"),
    ]),
    ("fon_dorian_mystery_arc", "build", [
        (62, 1.0, "motif_frag"), (64, 0.70, "motif_frag"), (65, 0.85, "develop"), (69, 0.95, "develop"),
        (67, 0.75, "develop"), (65, 0.80, "develop"), (64, 0.70, "develop"), (62, 0.95, "cadence"),
        (60, 0.75, "develop"), (62, 0.90, "develop"), (65, 0.85, "develop"), (64, 0.75, "cadence"), (62, 1.0, "cadence"),
    ]),
    ("fon_zimmer_harmonic_pedal", "epic", [
        (57, 1.0, "motif_frag"), (64, 0.80, "develop"), (60, 0.75, "develop"), (64, 0.80, "develop"),
        (59, 1.0, "develop"), (64, 0.80, "develop"), (62, 0.75, "develop"), (64, 0.85, "develop"),
        (60, 1.0, "climax"), (67, 0.95, "climax"), (69, 0.90, "climax"), (72, 1.0, "cadence"),
    ]),

    # 4. Akdeniz & Türk Sineması Lirik Makam Motifleri (Antalya Atmosferi)
    ("fon_mediterranean_nihavend", "slow", [
        (62, 1.0, "motif_frag"), (64, 0.70, "motif_frag"), (65, 0.85, "develop"), (67, 0.90, "develop"),
        (69, 1.0, "climax"), (70, 0.75, "develop"), (69, 0.80, "develop"), (67, 0.75, "develop"),
        (65, 0.85, "develop"), (64, 0.70, "cadence"), (62, 1.0, "cadence"),
    ]),
    ("fon_anatolian_kurdi_wind", "slow", [
        (64, 1.0, "motif_frag"), (65, 0.75, "motif_frag"), (67, 0.85, "develop"), (69, 1.0, "climax"),
        (67, 0.80, "develop"), (65, 0.75, "develop"), (64, 0.90, "cadence"),
        (62, 0.70, "develop"), (64, 0.85, "develop"), (67, 0.90, "develop"), (65, 0.75, "cadence"), (64, 1.0, "cadence"),
    ]),
    ("fon_epic_victory_cadence", "climax", [
        (65, 1.0, "develop"), (69, 0.85, "develop"), (72, 0.95, "climax"),
        (67, 1.0, "develop"), (71, 0.85, "develop"), (74, 0.95, "climax"),
        (72, 1.0, "climax"), (76, 0.95, "climax"), (79, 1.0, "climax"), (76, 0.80, "cadence"), (72, 1.0, "cadence"),
    ]),
]


def _freq_to_midi(freq: float) -> int:
    if freq <= 20.0:
        return 60
    midi = int(round(69.0 + 12.0 * math.log2(freq / 440.0)))
    while midi < 48:
        midi += 12
    while midi > 79:
        midi -= 12
    return midi


def load_genres_data_phrases(genres_json_path: Path) -> List[Tuple[str, str, List[Tuple[int, float, str]]]]:
    """genres_data.json içindeki 11 türden akıcı ses yönlendirmeli eğitim cümleleri çıkarır."""
    if not genres_json_path.exists():
        return []
    data = json.loads(genres_json_path.read_text(encoding="utf-8"))
    extracted: List[Tuple[str, str, List[Tuple[int, float, str]]]] = []

    mode_map = {
        "emotional": "slow",
        "romantic": "slow",
        "peaceful": "slow",
        "oriental": "slow",
        "epic": "climax",
        "rock": "epic",
        "pop": "epic",
        "rap": "build",
        "mysterious": "build",
        "jazz": "build",
        "baroque": "build",
    }

    for genre_id, gobj in data.items():
        movements = gobj.get("movements", [])
        if not movements:
            continue
        mode = mode_map.get(genre_id, "build")
        phrase: List[Tuple[int, float, str]] = []
        last_midi: int | None = None

        for m_idx, mov in enumerate(movements):
            solo_freqs = mov.get("pianoSolo") or []
            violin_freqs = mov.get("violinNotes") or []
            cand_midis = sorted({_freq_to_midi(float(f)) for f in (solo_freqs[:8] + violin_freqs[:4]) if float(f) > 30.0})
            if not cand_midis:
                continue
            role = "motif_frag" if m_idx < 2 else ("climax" if m_idx >= len(movements) - 2 else "develop")
            if last_midi is None:
                cur = cand_midis[len(cand_midis) // 2]
            else:
                cur = min(cand_midis, key=lambda m: abs(m - last_midi) + (3 if m == last_midi else 0))
            phrase.append((cur, 1.0, role))
            last_midi = cur
            for step_i in range(2):
                nxt = min(
                    cand_midis,
                    key=lambda m: (
                        abs(abs(m - last_midi) - 3)
                        + (4 if m == last_midi else 0)
                        - HARMONIC_AFFINITY.get(abs(m - last_midi) % 12, 0.2) * 2.2
                    ),
                )
                phrase.append((nxt, 0.72 if step_i == 0 else 0.88, role))
                last_midi = nxt

        cad = gobj.get("finalCadence", {})
        for f in (cad.get("pianoNotes") or [])[:3]:
            phrase.append((_freq_to_midi(float(f)), 1.0, "cadence"))

        if len(phrase) >= 8:
            extracted.append((f"genre_{genre_id}", mode, phrase))

    return extracted


def _midi_to_slot(midi_note: int) -> int:
    return max(0, min(PITCH_SLOTS - 1, int(midi_note) - 48))


def _slot_neurons(slot: int) -> List[int]:
    base = MELODY_START + slot * NEURONS_PER_SLOT
    return list(range(base, base + NEURONS_PER_SLOT))


def _harmony_neurons_for_pc(pc: int) -> List[int]:
    pc = int(pc) % 12
    return [n for n in range(HARMONY_START, HARMONY_END) if (n - HARMONY_START) % 12 == pc]


def _dramaturgy_neurons_for_mode(mode: str) -> List[int]:
    """Lob 2: 4 dramaturji/artikülasyon alt bölgesi (slow, build, epic, climax)."""
    span = (RHYTHM_END - RHYTHM_START) // 4  # 40 nöron / mod
    idx_map = {"slow": 0, "build": 1, "medium": 1, "epic": 2, "climax": 3}
    z = idx_map.get(mode, 1)
    start = RHYTHM_START + z * span
    return list(range(start, min(RHYTHM_END, start + span)))


def _gaba_neurons_for_pc(pc: int) -> List[int]:
    pc = int(pc) % 12
    return [n for n in range(GABA_START, GABA_END) if (n - GABA_START) % 12 == pc]


def _fon_music_dopamine(
    prev_midi: int,
    next_midi: int,
    prev_delta: int,
    beat_strength: float,
    role: str,
) -> float:
    """
    "fon music" kuramına göre müzikal dopamin ödülü:
    - Akıcı adım (2-4 yarım ton) en yüksek ödül
    - Kahramanlık 4'lü/5'li sıçramaları güçlü vuruş ve climax/motif rollerinde ödüllendirilir
    - Geniş sıçrama sonrası ters yönde adım (Gap-Fill) ekstra ödül alır
    - Disonant minör 2'li, triton ve mekanik tekrar ağır ceza alır
    """
    delta = next_midi - prev_midi
    dist = abs(delta)
    pc_diff = dist % 12
    aff = HARMONIC_AFFINITY.get(pc_diff, 0.25)

    if 2 <= dist <= 4:
        vl = 0.98
    elif dist in (5, 7):
        vl = 0.96 if (beat_strength >= 0.85 or role in ("climax", "motif_frag")) else 0.84
    elif dist == 1:
        vl = 0.42 if role == "cadence" else 0.18
    elif dist == 0:
        vl = 0.05 if role == "cadence" else -0.52
    elif dist in (8, 9):
        vl = 0.48
    elif dist == 6:
        vl = -0.90  # Triton cezası
    else:
        vl = -0.78

    # Gap-fill ödülü: önceki adım >=5 yarım ton ise ters yönde 1-4 yarım ton çözülme
    gap_bonus = 0.0
    if abs(prev_delta) >= 5 and delta != 0:
        if (prev_delta > 0 and -4 <= delta <= -1) or (prev_delta < 0 and 1 <= delta <= 4):
            gap_bonus = 0.26

    cadence_bonus = 0.18 if (role == "cadence" and pc_diff in (0, 2, 5, 7)) else 0.0
    reward = 0.52 * vl + 0.36 * (aff * 2.0 - 0.8) + gap_bonus + cadence_bonus
    return max(-1.0, min(1.0, reward))


def build_initial_topology(rng: random.Random) -> Tuple[np.ndarray, List[str], List[int]]:
    """1024 nöronluk başlangıç topolojisi (W[pre, post])."""
    W = np.zeros((NUM_NEURONS, NUM_NEURONS), dtype=np.float32)
    neuron_types: List[str] = []
    lobe_ids: List[int] = []

    for i in range(NUM_NEURONS):
        if i < MELODY_END:
            neuron_types.append("excitatory")
            lobe_ids.append(0)
        elif i < HARMONY_END:
            neuron_types.append("excitatory")
            lobe_ids.append(1)
        elif i < RHYTHM_END:
            neuron_types.append("excitatory")
            lobe_ids.append(2)
        else:
            neuron_types.append("inhibitory")
            lobe_ids.append(3)

    for i in range(MELODY_START, MELODY_END):
        for j in rng.sample(range(MELODY_START, MELODY_END), 16):
            if i != j:
                W[i, j] = rng.uniform(0.04, 0.18)

    for i in range(MELODY_START, MELODY_END):
        pc_i = ((i - MELODY_START) // NEURONS_PER_SLOT) % 12
        for h in _harmony_neurons_for_pc(pc_i):
            if rng.random() < 0.25:
                W[i, h] = rng.uniform(0.08, 0.22)
                W[h, i] = rng.uniform(0.08, 0.20)

    for r in range(RHYTHM_START, RHYTHM_END):
        for t in rng.sample(range(MELODY_START, HARMONY_END), 16):
            W[r, t] = rng.uniform(0.06, 0.16)

    for g in range(GABA_START, GABA_END):
        for t in rng.sample(range(MELODY_START, MELODY_END), 22):
            W[g, t] = -rng.uniform(0.08, 0.22)
        for s in rng.sample(range(MELODY_START, MELODY_END), 14):
            W[s, g] = rng.uniform(0.10, 0.24)

    return W, neuron_types, lobe_ids


def evaluate_connectome_matrix(W: np.ndarray, steps: int = 280, seed: int = 99) -> Dict[str, Any]:
    """Konnektomu serbest çalıştırıp ürettiği geçişlerin armoni, akıcılık ve disonans oranını ölçer."""
    rng = np.random.default_rng(seed)
    v = rng.uniform(0.12, 0.40, size=NUM_NEURONS).astype(np.float32)
    v[_slot_neurons(12)] = 0.88  # C4 açılış uyarımı
    threshold = 0.78
    decay = 0.85
    refractory = np.zeros(NUM_NEURONS, dtype=np.int32)

    prev_slot: int | None = None
    affinities: List[float] = []
    smooth_count = 0
    dissonant_count = 0
    total_transitions = 0
    active_neurons: set[int] = set()

    for _ in range(steps):
        noise = rng.uniform(0.0, 0.055, size=NUM_NEURONS).astype(np.float32)
        v = np.where(refractory > 0, 0.0, np.clip((v + noise) * decay, -0.5, 2.0))
        refractory = np.maximum(0, refractory - 1)

        spikes = np.where(v >= threshold)[0]
        if len(spikes) == 0:
            top_m = int(np.argmax(v[MELODY_START:MELODY_END])) + MELODY_START
            spikes = np.array([top_m], dtype=np.int64)

        mel_spikes = [int(s) for s in spikes if MELODY_START <= s < MELODY_END]
        winner_slot: int | None = None
        if mel_spikes:
            slot_energy: Dict[int, float] = {}
            for ms in mel_spikes:
                sl = (ms - MELODY_START) // NEURONS_PER_SLOT
                slot_energy[sl] = slot_energy.get(sl, 0.0) + float(v[ms])
            winner_slot = max(slot_energy.items(), key=lambda kv: kv[1])[0]

        prop_spikes = [int(s) for s in spikes if s >= MELODY_END]
        if winner_slot is not None:
            prop_spikes.extend([ms for ms in mel_spikes if (ms - MELODY_START) // NEURONS_PER_SLOT == winner_slot])

        for s in prop_spikes[:32]:
            active_neurons.add(s)
            v += W[s] * 0.22
            v[s] = 0.0
            refractory[s] = 3

        if winner_slot is not None:
            for mn in _slot_neurons(winner_slot):
                v[mn] = 0.0
                refractory[mn] = 2
            if prev_slot is not None and winner_slot != prev_slot:
                dist = abs(winner_slot - prev_slot)
                pc_diff = dist % 12
                aff = HARMONIC_AFFINITY.get(pc_diff, 0.25)
                affinities.append(aff)
                total_transitions += 1
                if 2 <= dist <= 5 or dist == 7:
                    smooth_count += 1
                if pc_diff in (1, 6):
                    dissonant_count += 1
            prev_slot = winner_slot

    harmony = round(float(sum(affinities) / len(affinities)), 4) if affinities else 0.0
    smoothness = round(float(smooth_count / total_transitions), 4) if total_transitions else 0.0
    dissonance_rate = round(float(dissonant_count / total_transitions), 4) if total_transitions else 0.0
    return {
        "harmony_score": harmony,
        "voice_leading_smoothness": smoothness,
        "dissonance_rate": dissonance_rate,
        "transitions_evaluated": total_transitions,
        "active_unique_neurons": len(active_neurons),
    }


def train_1024_connectome(
    epochs: int = 60,
    seed: int = 42,
    midi_dir: Path | None = None,
) -> Dict[str, Any]:
    rng = random.Random(seed)
    np.random.seed(seed)

    W, neuron_types, lobe_ids = build_initial_topology(rng)
    pre_metrics = evaluate_connectome_matrix(W, seed=seed + 101)

    corpus = list(FON_MUSIC_CORPUS)
    # "fon music" Destination-First film scoring çekirdeğine 2x ağırlık ver
    corpus.extend(FON_MUSIC_CORPUS)
    genres_path = Path(__file__).parent / "genres_data.json"
    genre_phrases = load_genres_data_phrases(genres_path)
    corpus.extend(genre_phrases)

    loaded_midi_count = 0
    if midi_dir and midi_dir.exists():
        try:
            import mido  # type: ignore
            for mf in sorted(midi_dir.glob("*.mid*")):
                mid = mido.MidiFile(str(mf))
                seq: List[Tuple[int, float, str]] = []
                for msg in mid:
                    if msg.type == "note_on" and msg.velocity > 0:
                        n_clamped = max(48, min(79, int(msg.note)))
                        seq.append((n_clamped, min(1.0, msg.velocity / 100.0), "develop"))
                if len(seq) >= 8:
                    corpus.append((f"midi_{mf.stem}", "build", seq[:128]))
                    loaded_midi_count += 1
        except Exception:
            pass

    lr_ltp = 0.062
    lr_ltd = 0.044
    lr_gaba = 0.056

    for ep in range(epochs):
        rng.shuffle(corpus)
        decay_lr = 1.0 - 0.50 * (ep / max(1, epochs))
        for _suite, mode, phrase in corpus:
            d_pool = _dramaturgy_neurons_for_mode(mode)
            prev_delta = 0
            for k in range(len(phrase) - 1):
                m_prev, _s_prev, _r_prev = phrase[k]
                m_next, s_next, r_next = phrase[k + 1]
                dopamine = _fon_music_dopamine(m_prev, m_next, prev_delta, s_next, r_next)
                prev_delta = m_next - m_prev

                pre_mel = _slot_neurons(_midi_to_slot(m_prev))
                post_mel = _slot_neurons(_midi_to_slot(m_next))
                pre_har = _harmony_neurons_for_pc(m_prev % 12)
                post_har = _harmony_neurons_for_pc(m_next % 12)

                # 1. Melodi -> Melodi STDP (Asimetrik LTP + Rekabetçi LTD)
                if dopamine > 0.15:
                    delta = lr_ltp * decay_lr * dopamine * (0.75 + 0.25 * s_next)
                    W[pre_mel, MELODY_START:MELODY_END] *= (1.0 - 0.030 * decay_lr)
                    for i in pre_mel:
                        for j in post_mel:
                            if i != j:
                                W[i, j] = min(0.96, W[i, j] + delta)
                    # Leitmotif ileri hafıza (2 adım ötesi uyumlu hedef)
                    if k + 2 < len(phrase):
                        m_next2, _, r_next2 = phrase[k + 2]
                        dop2 = _fon_music_dopamine(m_prev, m_next2, 0, 0.7, r_next2)
                        if dop2 > 0.35:
                            post_mel2 = _slot_neurons(_midi_to_slot(m_next2))
                            for i in pre_mel[:6]:
                                for j in post_mel2[:6]:
                                    if i != j:
                                        W[i, j] = min(0.88, W[i, j] + delta * 0.25)
                else:
                    delta = lr_ltd * decay_lr * max(0.28, abs(dopamine))
                    for i in pre_mel:
                        for j in post_mel:
                            if i != j:
                                W[i, j] = max(0.0, W[i, j] - delta)

                # 2. Armoni & Kadans Lobu <-> Melodi
                if dopamine > 0.20:
                    h_delta = lr_ltp * decay_lr * dopamine * (0.50 if r_next == "cadence" else 0.38)
                    W[pre_har, MELODY_START:MELODY_END] *= (1.0 - 0.014 * decay_lr)
                    for h in pre_har[:8]:
                        for j in post_mel[:8]:
                            W[h, j] = min(0.92, W[h, j] + h_delta)
                    for i in post_mel[:8]:
                        for h in post_har[:8]:
                            W[i, h] = min(0.92, W[i, h] + h_delta)

                # 3. Dramaturji / Artikülasyon Lobu -> Moda uygun Melodi aktivasyonu
                d_active = rng.sample(d_pool, min(8, len(d_pool)))
                for d_id in d_active:
                    for j in post_mel[:4]:
                        W[d_id, j] = min(0.84, W[d_id, j] + lr_ltp * decay_lr * 0.18)

                # 4. GABAerjik İnhibitör Fren: Disonans (m2, triton) ve kaba sıçramaları sustur
                g_pool = _gaba_neurons_for_pc(m_prev % 12)
                prev_slot_idx = _midi_to_slot(m_prev)
                for g in g_pool[:6]:
                    for i in pre_mel[:4]:
                        W[i, g] = min(0.88, W[i, g] + lr_gaba * decay_lr * 0.28)
                    for slot in range(PITCH_SLOTS):
                        dist_sl = abs(slot - prev_slot_idx)
                        pc_diff = dist_sl % 12
                        if pc_diff in (1, 6) or dist_sl > 8:
                            for target_m in _slot_neurons(slot)[:5]:
                                W[g, target_m] = max(-0.98, W[g, target_m] - lr_gaba * decay_lr * 0.56)

        # Homeostatik Sinaptik Ölçekleme
        for i in range(GABA_START):
            row_sum = float(np.sum(np.maximum(0.0, W[i])))
            if row_sum > 14.0:
                W[i] *= (14.0 / row_sum)
        for g in range(GABA_START, NUM_NEURONS):
            neg_sum = float(np.sum(np.abs(np.minimum(0.0, W[g]))))
            if neg_sum > 14.0:
                W[g] *= (14.0 / neg_sum)

    # Zayıf gürültü sinapslarını buda
    W[np.abs(W) < 0.08] = 0.0
    post_metrics = evaluate_connectome_matrix(W, seed=seed + 101)

    graph: List[List[Dict[str, Any]]] = []
    total_synapses = 0
    for i in range(NUM_NEURONS):
        row = W[i]
        nz = np.where(np.abs(row) >= 0.08)[0]
        if len(nz) > 28:
            top_idx = nz[np.argsort(np.abs(row[nz]))[-28:]]
        else:
            top_idx = nz
        edges = []
        for j in sorted(int(x) for x in top_idx):
            w_val = round(float(row[j]), 4)
            if abs(w_val) >= 0.08:
                edges.append({"target": j, "weight": w_val})
        total_synapses += len(edges)
        graph.append(edges)

    return {
        "num_neurons": NUM_NEURONS,
        "architecture": "1024-Neuron 4-Lobe Film-Scoring Connectome (fon music: Leitmotif/Harmony/Articulation/GABA)",
        "training_basis": "NotebookLM 'fon music' (Sinema Müziğinin Üretim Mantığı — Destination-First Leitmotif, Voice-Leading, Gap-Fill, Expression Maps, GABA Dissonance Control)",
        "lobes": {
            "melody": [MELODY_START, MELODY_END],
            "harmony": [HARMONY_START, HARMONY_END],
            "rhythm": [RHYTHM_START, RHYTHM_END],
            "gaba_inhibitory": [GABA_START, GABA_END],
        },
        "pitch_slots": PITCH_SLOTS,
        "neurons_per_slot": NEURONS_PER_SLOT,
        "total_training_suites": len(corpus),
        "external_midi_files": loaded_midi_count,
        "epochs": epochs,
        "total_synapses": total_synapses,
        "harmony_score": post_metrics["harmony_score"],
        "voice_leading_smoothness": post_metrics["voice_leading_smoothness"],
        "dissonance_rate": post_metrics["dissonance_rate"],
        "pre_training_metrics": pre_metrics,
        "post_training_metrics": post_metrics,
        "neuron_types": neuron_types,
        "lobe_ids": lobe_ids,
        "graph": graph,
    }


def main():
    parser = argparse.ArgumentParser(description="Train 1024-neuron Film-Scoring Connectome from 'fon music' principles")
    parser.add_argument("--epochs", type=int, default=60)
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--midi-dir", type=str, default="")
    parser.add_argument("--out", type=str, default=str(Path(__file__).parent / "connectome_weights_1024.json"))
    args = parser.parse_args()

    midi_path = Path(args.midi_dir) if args.midi_dir else None
    payload = train_1024_connectome(epochs=args.epochs, seed=args.seed, midi_dir=midi_path)

    out_path = Path(args.out)
    out_path.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")

    print(f"SAVED: {out_path} ({out_path.stat().st_size // 1024} KiB)")
    print(f"NUM_NEURONS: {payload['num_neurons']} | TOTAL_SYNAPSES: {payload['total_synapses']} | SUITES: {payload['total_training_suites']}")
    print(f"PRE_TRAINING : {payload['pre_training_metrics']}")
    print(f"POST_TRAINING: {payload['post_training_metrics']}")


if __name__ == "__main__":
    main()
