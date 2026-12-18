#!/usr/bin/env python3
"""
Drosophila Connectome Orchestral & Film-Scoring Audio Synthesizer
=================================================================
Rebuilt around the "fon music" NotebookLM cinematic production pipeline:
- 5-Family Orchestral Instrument Synthesis (STR, BR, WW, PERC, SYNTH/FX)
- Expression Map Articulations:
  * Strings: Legato Swell, Spiccato, Tremolo, Pizzicato
  * Brass: Warm French Horn Ensemble (velocity-mapped brass bloom), Low Brass / Trombone
  * Woodwinds & Keys: Concert Grand Piano (hammer warmth + soundboard resonance), Orchestral Flute, Concert Harp
  * Percussion: Orchestral Timpani / Taiko Boom, Cinematic Cymbal Swell
  * Synth/FX: Warm Analog Scoring Pad (for Sound Bridges across cuts)
- Scoring Stage Hall Reverb (Pre-delay + Diffused Schroeder/Allpass stereo hall, zero metallic comb-echo)
- Per-Stem Orchestral EQ (mud-cut around 280Hz, rumble high-pass, smooth air rolloff)
"""

import os
import json
import math
import wave
import random
import numpy as np
from pathlib import Path
from scipy import signal

SAMPLE_RATE = 44100
FPS = 30


def json_default(obj):
    if isinstance(obj, (np.integer, np.int64, np.int32, np.int16, np.int8)):
        return int(obj)
    elif isinstance(obj, (np.floating, np.float64, np.float32)):
        return float(obj)
    elif isinstance(obj, np.ndarray):
        return obj.tolist()
    return str(obj)


GENRES_FILE = Path(__file__).parent / "genres_data.json"
if GENRES_FILE.exists():
    with open(GENRES_FILE, "r", encoding="utf-8") as f:
        GENRES = json.load(f)
else:
    GENRES = {}

SCALES = {
    "f_minor_pentatonic": {
        "name": "F Minor Pentatonic (Chopin Nocturne)",
        "genre_id": "emotional",
        "freqs": [174.61, 207.65, 233.08, 261.63, 311.13, 349.23, 415.30, 466.16, 523.25, 622.25, 698.46, 830.61]
    },
    "d_dorian": {
        "name": "D Dorian (Mysterious Cinema)",
        "genre_id": "mysterious",
        "freqs": [146.83, 164.81, 174.61, 196.00, 220.00, 246.94, 261.63, 293.66, 329.63, 349.23, 392.00, 440.00, 523.25]
    },
    "c_lydian": {
        "name": "C Lydian (Peaceful Ambient)",
        "genre_id": "peaceful",
        "freqs": [130.81, 146.83, 164.81, 185.00, 196.00, 220.00, 246.94, 261.63, 293.66, 329.63, 370.00, 392.00, 523.25]
    },
    "a_hirajoshi": {
        "name": "A Hirajoshi (Deep Neural Zen)",
        "genre_id": "oriental",
        "freqs": [110.00, 123.47, 130.81, 164.81, 174.61, 220.00, 246.94, 261.63, 329.63, 349.23, 440.00, 493.88]
    }
}

HARMONIC_AFFINITY = {
    0: 0.86,
    7: 0.96,
    5: 0.90,
    4: 0.92,
    3: 0.90,
    9: 0.82,
    8: 0.78,
    2: 0.84,
    10: 0.52,
    11: 0.44,
    1: 0.10,
    6: 0.06,
}


class ConnectomeSimulator:
    """
    1024-neuron 4-Lobe Biological Film-Scoring Connectome:
    Lob 0: Melody/Leitmotif | Lob 1: Harmony/Cadence | Lob 2: Articulation/Dramaturgy | Lob 3: GABA Inhibitory
    """
    def __init__(self, num_neurons: int = 1024, seed: int = None):
        self.num_neurons = int(num_neurons)
        if seed is not None:
            np.random.seed(seed)
            random.seed(seed)

        self.coords = []
        for i in range(self.num_neurons):
            theta = np.random.uniform(0, 2 * np.pi)
            phi = np.random.uniform(-np.pi / 2, np.pi / 2)
            r = np.random.uniform(0.35, 0.95)
            x = r * np.cos(phi) * np.cos(theta)
            y = r * np.sin(phi) * 1.15
            z = r * np.cos(phi) * np.sin(theta)
            self.coords.append({"id": int(i), "x": float(x), "y": float(y), "z": float(z)})

        self.voltages = np.random.uniform(0.18, 0.52, size=self.num_neurons).astype(np.float32)
        self.refractory = np.zeros(self.num_neurons, dtype=np.int32)
        self.decay = 0.86 if self.num_neurons >= 256 else 0.94
        self.threshold = 0.78 if self.num_neurons >= 256 else 0.80
        self.neuron_types = ["excitatory"] * self.num_neurons
        self.lobe_ids = [0] * self.num_neurons
        self.lobes = {}
        self.pitch_slots = 32
        self.neurons_per_slot = 14
        self.weights_source = "fallback"
        self.last_lobe_spikes = {"melody": 0, "harmony": 0, "rhythm": 0, "gaba": 0}

        self.graph = [[] for _ in range(self.num_neurons)]
        if self.num_neurons == 1024:
            possible_paths = [
                Path(__file__).parent / "connectome_weights_1024.json",
                Path(__file__).parent.parent / "connectome_weights_1024.json",
            ]
        elif self.num_neurons == 512:
            possible_paths = [
                Path(__file__).parent / "connectome_weights_512.json",
                Path(__file__).parent.parent / "connectome_weights_512.json",
            ]
        else:
            possible_paths = [
                Path(__file__).parent / "classical_connectome_weights.json",
                Path(__file__).parent.parent / "classical_connectome_weights.json",
            ]

        loaded = False
        for wp in possible_paths:
            if wp.exists():
                try:
                    with open(wp, "r", encoding="utf-8") as wf:
                        wdata = json.load(wf)
                        loaded_graph = wdata.get("graph", [])
                        if len(loaded_graph) == self.num_neurons:
                            self.graph = loaded_graph
                            if isinstance(wdata.get("neuron_types"), list) and len(wdata["neuron_types"]) == self.num_neurons:
                                self.neuron_types = wdata["neuron_types"]
                            if isinstance(wdata.get("lobe_ids"), list) and len(wdata["lobe_ids"]) == self.num_neurons:
                                self.lobe_ids = wdata["lobe_ids"]
                            self.lobes = wdata.get("lobes", {})
                            self.pitch_slots = int(wdata.get("pitch_slots", 32))
                            self.neurons_per_slot = int(wdata.get("neurons_per_slot", 14))
                            self.weights_source = wp.name
                            loaded = True
                            break
                except Exception:
                    pass

        if not loaded:
            for i in range(self.num_neurons):
                for j in range(self.num_neurons):
                    if i != j:
                        semitone = abs(j - i) % 12
                        affinity = HARMONIC_AFFINITY.get(semitone, 0.25)
                        if random.random() < affinity * (0.05 if self.num_neurons >= 256 else 0.30):
                            self.graph[i].append({"target": int(j), "weight": float(round(0.15 + affinity * 0.65, 4))})

    def step(self, pacing_mode: str = "build", tension: float = 0.35) -> list[dict]:
        noise_amp = 0.06 + 0.05 * min(1.0, max(0.0, float(tension)))
        noise = np.random.uniform(0.0, noise_amp, size=self.num_neurons).astype(np.float32)

        # Lob 2: 4 dramaturji bölgesi (slow, build/medium, epic, climax)
        if self.lobes and "rhythm" in self.lobes:
            r0, r1 = self.lobes["rhythm"]
            span = max(1, (r1 - r0) // 4)
            z_map = {"slow": 0, "build": 1, "medium": 1, "epic": 2, "climax": 3}
            z = z_map.get(pacing_mode, 1)
            z0 = r0 + z * span
            z1 = min(r1, z0 + span)
            drive = 0.14 if z == 0 else (0.18 if z == 1 else (0.22 if z == 2 else 0.26))
            self.voltages[z0:z1] += drive

        self.voltages = np.where(
            self.refractory > 0,
            0.0,
            np.clip((self.voltages + noise) * self.decay, -0.5, 2.0),
        )
        self.refractory = np.maximum(0, self.refractory - 1)

        spikes = np.where(self.voltages >= self.threshold)[0]
        if len(spikes) == 0 and self.num_neurons >= 256:
            mel_end = self.lobes.get("melody", [0, min(448, self.num_neurons)])[1]
            top_m = int(np.argmax(self.voltages[:mel_end]))
            spikes = np.array([top_m], dtype=np.int64)

        candidates = [{"idx": int(s), "v": float(self.voltages[s])} for s in spikes]
        self.voltages[spikes] = 0.0
        self.refractory[spikes] = 2

        lobe_counts = {"melody": 0, "harmony": 0, "rhythm": 0, "gaba": 0}
        lobe_names = ("melody", "harmony", "rhythm", "gaba")
        for s in spikes:
            lid = self.lobe_ids[int(s)] if int(s) < len(self.lobe_ids) else 0
            lobe_counts[lobe_names[lid % 4]] += 1
        self.last_lobe_spikes = lobe_counts

        prop_scale = 0.24 if self.num_neurons >= 256 else 0.35
        for c in candidates[:32]:
            s = c["idx"]
            for edge in self.graph[s]:
                target = int(edge["target"])
                if target < self.num_neurons and self.refractory[target] == 0:
                    self.voltages[target] += float(edge["weight"]) * prop_scale

        if self.lobes and "melody" in self.lobes:
            m0, m1 = self.lobes["melody"]
            mel_cands = [c for c in candidates if m0 <= c["idx"] < m1]
            if mel_cands:
                mel_cands.sort(key=lambda c: c["v"], reverse=True)
                return mel_cands

        candidates.sort(key=lambda c: c["v"], reverse=True)
        return candidates

    def get_pitch_class_bias(self) -> dict[int, float]:
        pc_energy = np.zeros(12, dtype=np.float32)
        if self.lobes and "melody" in self.lobes:
            m0, m1 = self.lobes["melody"]
            nps = max(1, self.neurons_per_slot)
            for idx in range(m0, min(m1, self.num_neurons)):
                slot = (idx - m0) // nps
                pc_energy[slot % 12] += float(self.voltages[idx])
            h0, h1 = self.lobes.get("harmony", (m1, m1))
            for idx in range(h0, min(h1, self.num_neurons)):
                pc_energy[(idx - h0) % 12] += float(self.voltages[idx]) * 0.80
        else:
            for idx in range(self.num_neurons):
                pc_energy[idx % 12] += float(self.voltages[idx])
        max_abs = float(np.max(np.abs(pc_energy))) if np.max(np.abs(pc_energy)) > 1e-6 else 1.0
        return {pc: float(pc_energy[pc] / max_abs) for pc in range(12)}


class VoiceTrack:
    """Stereo polyphonic voice track with Negative Delay support and smooth voice stealing."""
    def __init__(self, total_samples: int, max_polyphony: int = 4, choke_decay_sec: float = 0.060):
        self.total_samples = total_samples
        self.max_polyphony = max_polyphony
        self.choke_decay_sec = choke_decay_sec
        self.buffer_l = np.zeros(total_samples, dtype=np.float32)
        self.buffer_r = np.zeros(total_samples, dtype=np.float32)
        self.active_voices = []

    def play_note(
        self,
        sound: np.ndarray,
        start_idx: int,
        freq: float,
        pan: float = 0.5,
        gain: float = 1.0,
        negative_delay_ms: float = 0.0,
    ):
        """
        Adds mono or stereo sound at start_idx shifted earlier by negative_delay_ms
        (per 'fon music' Negative Track Delay compensation for bowed/brass attacks).
        """
        if len(sound) == 0:
            return
        shift = int(SAMPLE_RATE * (negative_delay_ms / 1000.0))
        eff_start = start_idx + shift  # negative_delay_ms < 0 shifts earlier
        src_offset = 0
        if eff_start < 0:
            src_offset = -eff_start
            eff_start = 0
        if eff_start >= self.total_samples or src_offset >= len(sound):
            return

        snd = sound[src_offset:]
        self.active_voices = [v for v in self.active_voices if v["end"] > eff_start]

        while len(self.active_voices) >= self.max_polyphony:
            oldest = self.active_voices.pop(0)
            if oldest["end"] > eff_start:
                damp_len = min(int(SAMPLE_RATE * self.choke_decay_sec), self.total_samples - eff_start)
                if damp_len > 0:
                    damp_curve = np.exp(-np.linspace(0, 4.5, damp_len, dtype=np.float32))
                    self.buffer_l[eff_start:eff_start + damp_len] *= damp_curve
                    self.buffer_r[eff_start:eff_start + damp_len] *= damp_curve
                clear_start = eff_start + damp_len
                clear_end = min(self.total_samples, oldest["end"])
                if clear_end > clear_start:
                    self.buffer_l[clear_start:clear_end] = 0.0
                    self.buffer_r[clear_start:clear_end] = 0.0

        end_idx = min(self.total_samples, eff_start + len(snd))
        actual_len = end_idx - eff_start
        clamped_pan = max(0.08, min(0.92, float(pan)))
        # Equal-power stereo panning
        angle = clamped_pan * (math.pi * 0.5)
        gl = math.cos(angle) * gain
        gr = math.sin(angle) * gain

        if snd.ndim == 2 and snd.shape[1] == 2:
            self.buffer_l[eff_start:end_idx] += snd[:actual_len, 0] * gl * 1.414
            self.buffer_r[eff_start:end_idx] += snd[:actual_len, 1] * gr * 1.414
        else:
            self.buffer_l[eff_start:end_idx] += snd[:actual_len] * gl
            self.buffer_r[eff_start:end_idx] += snd[:actual_len] * gr

        self.active_voices.append({"start": eff_start, "end": end_idx, "freq": float(freq)})

    def clear_pedal(self, at_sample: int, release_sec: float = 0.080):
        if not self.active_voices or at_sample >= self.total_samples:
            return
        damp_len = min(int(SAMPLE_RATE * release_sec), self.total_samples - at_sample)
        if damp_len > 0:
            damp_curve = np.exp(-np.linspace(0, 4.5, damp_len, dtype=np.float32))
            self.buffer_l[at_sample:at_sample + damp_len] *= damp_curve
            self.buffer_r[at_sample:at_sample + damp_len] *= damp_curve
        self.active_voices = []


def get_butter_filter(cutoff_hz, btype="lowpass", order=2):
    nyq = 0.5 * SAMPLE_RATE
    if btype in ("bandpass", "bandstop"):
        if isinstance(cutoff_hz, (list, tuple)):
            norm = [min(max(float(f) / nyq, 0.004), 0.99) for f in cutoff_hz]
        else:
            c = float(cutoff_hz)
            norm = [min(max((c * 0.70) / nyq, 0.004), 0.99), min(max((c * 1.40) / nyq, 0.004), 0.99)]
    else:
        norm = min(max(float(cutoff_hz) / nyq, 0.004), 0.99)
    return signal.butter(order, norm, btype=btype, output="sos")


SOS_CELLO = get_butter_filter(680, "lowpass", order=2)
SOS_VIOLIN = get_butter_filter(3200, "lowpass", order=2)
SOS_HORN_WARM = get_butter_filter(1850, "lowpass", order=2)
SOS_HORN_BRIGHT = get_butter_filter(3200, "lowpass", order=2)
SOS_LOW_BRASS = get_butter_filter(1150, "lowpass", order=2)
SOS_PAD = get_butter_filter(1400, "lowpass", order=2)
SOS_FLUTE = get_butter_filter(2800, "lowpass", order=2)
SOS_GUITAR = get_butter_filter(1650, "lowpass", order=2)
SOS_GUITAR_AMP = get_butter_filter(3200, "lowpass", order=2)
SOS_PLUCK = get_butter_filter(2400, "lowpass", order=2)
SOS_SNARE = get_butter_filter([1100, 3600], "bandpass", order=2)
SOS_HAT = get_butter_filter(7500, "highpass", order=2)
SOS_CRASH = get_butter_filter(3800, "highpass", order=2)
SOS_ORGAN = get_butter_filter(2400, "lowpass", order=2)
SOS_TICK = get_butter_filter([2400, 5200], "bandpass", order=2)
SOS_TIMPANI = get_butter_filter(420, "lowpass", order=2)

# Per-Stem EQ Filters (fon music §4 & §6: Rumble cleanup + Mud-cut ~280Hz)
SOS_HP_STR = get_butter_filter(65, "highpass", order=2)
SOS_HP_BR = get_butter_filter(75, "highpass", order=2)
SOS_HP_WW = get_butter_filter(100, "highpass", order=2)
SOS_HP_SYNTH = get_butter_filter(65, "highpass", order=2)
SOS_MUD_BAND = get_butter_filter([210, 360], "bandpass", order=2)
SOS_AIR_LP = get_butter_filter(11500, "lowpass", order=2)


def apply_stem_eq(buf_l: np.ndarray, buf_r: np.ndarray, stem_type: str) -> tuple[np.ndarray, np.ndarray]:
    """Applies clean orchestral stem EQ: rumble HPF + subtle 280Hz mud carve."""
    hp_map = {"STR": SOS_HP_STR, "BR": SOS_HP_BR, "WW": SOS_HP_WW, "SYNTH": SOS_HP_SYNTH}
    out_l, out_r = buf_l.astype(np.float32), buf_r.astype(np.float32)
    if stem_type in hp_map:
        out_l = signal.sosfilt(hp_map[stem_type], out_l).astype(np.float32)
        out_r = signal.sosfilt(hp_map[stem_type], out_r).astype(np.float32)
    if stem_type in ("STR", "BR", "SYNTH"):
        mud_cut = 0.24 if stem_type == "BR" else 0.18
        out_l = out_l - signal.sosfilt(SOS_MUD_BAND, out_l).astype(np.float32) * mud_cut
        out_r = out_r - signal.sosfilt(SOS_MUD_BAND, out_r).astype(np.float32) * mud_cut
    return out_l, out_r


def apply_scoring_stage_hall(
    buf_l: np.ndarray,
    buf_r: np.ndarray,
    wet: float = 0.30,
    pre_delay_ms: float = 28.0,
) -> tuple[np.ndarray, np.ndarray]:
    """
    Lush Scoring Stage Hall Reverb (Decca Tree / Ambient mic feel from 'fon music' §5).
    Uses pre-delay + smooth damped FDN-style feedback taps + low-pass air absorption,
    completely avoiding metallic comb-filter ringing.
    """
    n = len(buf_l)
    if n < 2048 or wet <= 0.001:
        return buf_l.copy(), buf_r.copy()

    pre = int(SAMPLE_RATE * pre_delay_ms / 1000.0)
    in_l = np.zeros(n, dtype=np.float32)
    in_r = np.zeros(n, dtype=np.float32)
    if pre < n:
        in_l[pre:] = buf_l[: n - pre]
        in_r[pre:] = buf_r[: n - pre]

    # Warm hall absorption before diffusion (real halls absorb highs > 4.2kHz)
    sos_hall_lp = get_butter_filter(4200, "lowpass", order=2)
    sos_hall_hp = get_butter_filter(140, "highpass", order=2)
    send_l = signal.sosfilt(sos_hall_hp, signal.sosfilt(sos_hall_lp, in_l)).astype(np.float32)
    send_r = signal.sosfilt(sos_hall_hp, signal.sosfilt(sos_hall_lp, in_r)).astype(np.float32)

    # Dense prime-spaced early reflections + smooth decaying tail
    rev_l = np.zeros(n, dtype=np.float32)
    rev_r = np.zeros(n, dtype=np.float32)
    taps = [
        (19.3, 0.24, 0.14),
        (31.7, 0.16, 0.22),
        (47.9, 0.20, 0.12),
        (67.3, 0.12, 0.18),
        (93.1, 0.16, 0.10),
        (127.7, 0.10, 0.15),
        (173.3, 0.13, 0.09),
        (229.1, 0.08, 0.12),
        (307.9, 0.09, 0.07),
        (401.3, 0.06, 0.08),
        (523.7, 0.06, 0.05),
        (677.1, 0.04, 0.05),
        (853.9, 0.03, 0.04),
        (1061.3, 0.025, 0.025),
    ]
    for delay_ms, g_same, g_cross in taps:
        d = int(SAMPLE_RATE * delay_ms / 1000.0)
        if 0 < d < n:
            rev_l[d:] += send_l[: n - d] * g_same + send_r[: n - d] * g_cross
            rev_r[d:] += send_r[: n - d] * g_same + send_l[: n - d] * g_cross

    # Soft diffusion smoothing pass on reverb tail so it sounds velvety, never grainy
    sos_diff = get_butter_filter(3000, "lowpass", order=1)
    rev_l = signal.sosfilt(sos_diff, rev_l).astype(np.float32)
    rev_r = signal.sosfilt(sos_diff, rev_r).astype(np.float32)

    return (buf_l + rev_l * wet).astype(np.float32), (buf_r + rev_r * wet).astype(np.float32)


# =====================================================================
# 5-FAMILY ORCHESTRAL SYNTHESIS ENGINE (fon music Expression Maps)
# =====================================================================

def render_piano_note(freq: float, duration: float = 2.4, velocity: float = 0.75, is_bass: bool = False) -> np.ndarray:
    """
    Concert Grand Piano with felt hammer thump, velocity-mapped harmonic bloom,
    subtle stereo unison string detune, and natural two-stage acoustic decay.
    """
    n = max(64, int(SAMPLE_RATE * duration))
    t = np.linspace(0, duration, n, False, dtype=np.float32)

    vel = max(0.15, min(1.0, float(velocity)))
    # Two-stage acoustic piano decay (initial string bloom + warm sustain tail)
    fast_tau = 0.45 if not is_bass else 0.75
    slow_tau = (2.8 if is_bass else 1.85) * (0.85 + 0.3 * vel)
    env = 0.38 * np.exp(-t / fast_tau) + 0.62 * np.exp(-t / slow_tau)

    atk = min(n // 4, int(SAMPLE_RATE * 0.008))
    if atk > 2:
        env[:atk] *= np.linspace(0.0, 1.0, atk, dtype=np.float32) ** 0.7
    rel = min(n // 4, int(SAMPLE_RATE * 0.12))
    if rel > 4:
        env[-rel:] *= np.linspace(1.0, 0.0, rel, dtype=np.float32)

    # Rich acoustic harmonics with slight real-string inharmonicity (B * k^2)
    b_inharm = 0.00018 if not is_bass else 0.00008
    harmonics = [
        (1, 1.00, 1.0),
        (2, 0.42 * (0.65 + 0.35 * vel), 1.35),
        (3, 0.18 * (0.50 + 0.50 * vel), 1.95),
        (4, 0.09 * vel, 2.7),
        (5, 0.045 * vel, 3.6),
    ]
    tone = np.zeros(n, dtype=np.float32)
    for k, amp, damp in harmonics:
        fk = float(freq) * k * math.sqrt(1.0 + b_inharm * k * k)
        if fk < 9500.0:
            h_env = np.exp(-t * damp * 0.55)
            # Dual-string slight detune on fundamental & 2nd harmonic for warm piano chorus
            if k <= 2:
                tone += (np.sin(2.0 * np.pi * fk * t) * 0.62 + np.sin(2.0 * np.pi * (fk * 1.0009) * t) * 0.38) * amp * h_env
            else:
                tone += np.sin(2.0 * np.pi * fk * t) * amp * h_env

    if is_bass and freq < 220.0:
        tone += 0.24 * np.sin(2.0 * np.pi * (freq * 0.5) * t) * np.exp(-t * 0.9)

    # Soft felt hammer thump (first 18ms)
    hammer = np.random.uniform(-1.0, 1.0, n).astype(np.float32) * np.exp(-t * 140.0)
    hammer = signal.sosfilt(get_butter_filter(900, "lowpass", order=2), hammer) * 0.14 * vel

    out = (tone * env + hammer) * (0.38 if is_bass else 0.34) * vel
    return np.tanh(out * 1.08).astype(np.float32)


def render_strings_legato(freq: float, duration: float = 3.0, velocity: float = 0.78) -> np.ndarray:
    """
    Lush Orchestral String Ensemble (Legato Swell):
    5 detuned bowed voices + delayed human vibrato + warm body filter.
    Designed to be paired with Negative Track Delay (-150ms to -180ms).
    """
    n = max(64, int(SAMPLE_RATE * duration))
    t = np.linspace(0, duration, n, False, dtype=np.float32)
    vel = max(0.15, min(1.0, float(velocity)))

    # Delayed expressive vibrato (blooms after bow grabs the string)
    vib_depth = 0.0055 * (1.0 - np.exp(-t * 2.8))
    vib = np.sin(2.0 * np.pi * 5.3 * t) * vib_depth

    detunes = (-0.0052, -0.0024, 0.0, 0.0027, 0.0056)
    weights = (0.16, 0.22, 0.26, 0.21, 0.15)
    ensemble = np.zeros(n, dtype=np.float32)

    for det, w in zip(detunes, weights):
        inst_f = float(freq) * (1.0 + det + vib)
        phase = 2.0 * np.pi * np.cumsum(inst_f) / SAMPLE_RATE
        # Bowed string spectrum: warm sawtooth-like fundamental + 2nd + 3rd + 4th
        voice = (
            0.55 * np.sin(phase)
            + 0.26 * np.sin(phase * 2.0)
            + 0.13 * np.sin(phase * 3.0)
            + 0.06 * np.sin(phase * 4.0)
        )
        ensemble += voice * w

    # Expressive bow swell envelope (180ms swell-in, gentle sustain, smooth 450ms release)
    atk = min(n // 2, int(SAMPLE_RATE * 0.18))
    rel = min(n // 2, int(SAMPLE_RATE * 0.45))
    env = np.ones(n, dtype=np.float32)
    if atk > 4:
        env[:atk] = np.maximum(0.0, np.sin(np.linspace(0.0, math.pi * 0.5, atk, dtype=np.float32))) ** 1.35
    if rel > 4:
        env[-rel:] *= np.maximum(0.0, np.cos(np.linspace(0.0, math.pi * 0.5, rel, dtype=np.float32))) ** 1.3

    raw = ensemble * env * 0.42 * vel
    filtered = signal.sosfilt(SOS_VIOLIN if freq >= 240.0 else SOS_CELLO, raw)
    return filtered.astype(np.float32)


def render_strings_spiccato(freq: float, duration: float = 0.34, velocity: float = 0.78) -> np.ndarray:
    """Crisp rhythmic orchestral spiccato strings (pair with -35ms Negative Track Delay)."""
    n = max(64, int(SAMPLE_RATE * duration))
    t = np.linspace(0, duration, n, False, dtype=np.float32)
    vel = max(0.15, min(1.0, float(velocity)))

    ensemble = np.zeros(n, dtype=np.float32)
    for det, w in ((-0.0035, 0.30), (0.0, 0.40), (0.0038, 0.30)):
        ph = 2.0 * np.pi * float(freq) * (1.0 + det) * t
        ensemble += (0.50 * np.sin(ph) + 0.28 * np.sin(ph * 2.0) + 0.15 * np.sin(ph * 3.0) + 0.07 * np.sin(ph * 4.0)) * w

    # Rosin bow bite transient
    rosin = np.random.uniform(-1.0, 1.0, n).astype(np.float32) * np.exp(-t * 85.0) * 0.12
    env = np.exp(-t * 9.5)
    atk = min(n // 4, int(SAMPLE_RATE * 0.024))
    if atk > 2:
        env[:atk] *= np.linspace(0.0, 1.0, atk, dtype=np.float32)

    raw = (ensemble + rosin) * env * 0.44 * vel
    return signal.sosfilt(SOS_VIOLIN, raw).astype(np.float32)


def render_strings_tremolo(freq: float, duration: float = 2.6, velocity: float = 0.58) -> np.ndarray:
    """Shimmering cinematic string tremolo for calm wonder or rising suspense."""
    base = render_strings_legato(freq, duration=duration, velocity=velocity)
    n = len(base)
    t = np.linspace(0, duration, n, False, dtype=np.float32)
    trem = 0.78 + 0.22 * np.sin(2.0 * np.pi * 11.5 * t)
    return (base * trem).astype(np.float32)


def render_strings_pizzicato(freq: float, duration: float = 0.65, velocity: float = 0.72) -> np.ndarray:
    """Warm plucked orchestral pizzicato bass/cello."""
    n = max(64, int(SAMPLE_RATE * duration))
    t = np.linspace(0, duration, n, False, dtype=np.float32)
    vel = max(0.15, min(1.0, float(velocity)))
    ph = 2.0 * np.pi * float(freq) * t
    tone = 0.70 * np.sin(ph) + 0.24 * np.sin(ph * 2.0) * np.exp(-t * 6.0) + 0.06 * np.sin(ph * 3.0) * np.exp(-t * 14.0)
    env = np.exp(-t * 5.2)
    atk = min(n // 6, int(SAMPLE_RATE * 0.008))
    if atk > 2:
        env[:atk] *= np.linspace(0.0, 1.0, atk, dtype=np.float32)
    return signal.sosfilt(SOS_CELLO, tone * env * 0.52 * vel).astype(np.float32)


def render_french_horn(freq: float, duration: float = 2.6, velocity: float = 0.85) -> np.ndarray:
    """
    Noble Cinematic French Horn Ensemble (Brass Stem):
    3 unison horns with golden harmonic bloom (brightness opens dynamically with swell).
    Pair with -90ms Negative Track Delay.
    """
    n = max(64, int(SAMPLE_RATE * duration))
    t = np.linspace(0, duration, n, False, dtype=np.float32)
    vel = max(0.20, min(1.0, float(velocity)))

    # Horn attack envelope: warm 95ms brass bloom, rich sustain, 320ms hall release
    atk = min(n // 2, int(SAMPLE_RATE * 0.095))
    rel = min(n // 2, int(SAMPLE_RATE * 0.34))
    env = np.ones(n, dtype=np.float32)
    if atk > 4:
        env[:atk] = np.maximum(0.0, np.sin(np.linspace(0.0, math.pi * 0.5, atk, dtype=np.float32))) ** 1.4
    if rel > 4:
        env[-rel:] *= np.maximum(0.0, np.cos(np.linspace(0.0, math.pi * 0.5, rel, dtype=np.float32))) ** 1.35

    # Slight pitch scoop on attack (classic real French Horn lip-lock, ~12 cents over 55ms)
    scoop = 1.0 - 0.007 * np.exp(-t * 42.0)
    vib = 1.0 + 0.0028 * np.sin(2.0 * np.pi * 4.8 * t) * (1.0 - np.exp(-t * 3.0))

    warm_layer = np.zeros(n, dtype=np.float32)
    bright_layer = np.zeros(n, dtype=np.float32)
    for det, w in ((-0.0032, 0.30), (0.0, 0.42), (0.0035, 0.28)):
        inst_f = float(freq) * (1.0 + det) * scoop * vib
        ph = 2.0 * np.pi * np.cumsum(inst_f) / SAMPLE_RATE
        warm_layer += (0.58 * np.sin(ph) + 0.30 * np.sin(ph * 2.0) + 0.12 * np.sin(ph * 3.0)) * w
        bright_layer += (0.28 * np.sin(ph * 3.0) + 0.22 * np.sin(ph * 4.0) + 0.14 * np.sin(ph * 5.0) + 0.08 * np.sin(ph * 6.0)) * w

    # Dynamic brass bloom: upper harmonics rise smoothly with swell & velocity
    bloom = (env ** 1.6) * (0.45 + 0.55 * vel)
    warm_f = signal.sosfilt(SOS_HORN_WARM, warm_layer * env)
    bright_f = signal.sosfilt(SOS_HORN_BRIGHT, bright_layer * bloom)

    combined = (warm_f * 0.72 + bright_f * 0.42) * 0.50 * vel
    return np.tanh(combined * 1.18).astype(np.float32)


def render_low_brass(freq: float, duration: float = 3.2, velocity: float = 0.85) -> np.ndarray:
    """Deep cinematic Trombone / Tuba foundation for epic swell & climax."""
    n = max(64, int(SAMPLE_RATE * duration))
    t = np.linspace(0, duration, n, False, dtype=np.float32)
    vel = max(0.20, min(1.0, float(velocity)))

    atk = min(n // 2, int(SAMPLE_RATE * 0.12))
    rel = min(n // 2, int(SAMPLE_RATE * 0.40))
    env = np.ones(n, dtype=np.float32)
    if atk > 4:
        env[:atk] = np.maximum(0.0, np.sin(np.linspace(0.0, math.pi * 0.5, atk, dtype=np.float32))) ** 1.4
    if rel > 4:
        env[-rel:] *= np.maximum(0.0, np.cos(np.linspace(0.0, math.pi * 0.5, rel, dtype=np.float32))) ** 1.3

    tone = np.zeros(n, dtype=np.float32)
    for det, w in ((-0.0025, 0.48), (0.0025, 0.52)):
        ph = 2.0 * np.pi * float(freq) * (1.0 + det) * t
        tone += (0.50 * np.sin(ph) + 0.30 * np.sin(ph * 2.0) + 0.16 * np.sin(ph * 3.0) + 0.08 * np.sin(ph * 4.0)) * w

    filtered = signal.sosfilt(SOS_LOW_BRASS, tone * env) * 0.48 * vel
    return np.tanh(filtered * 1.25).astype(np.float32)


def render_heroic_trumpet(freq: float, duration: float = 2.2, velocity: float = 0.88) -> np.ndarray:
    """
    Bright Cinematic Heroic Trumpet (Brass Stem):
    Crisp brass attack, focused upper harmonics (2nd-7th), subtle noble vibrato.
    Ideal for superhero flight & solar climax fanfare. Pair with -55ms Negative Delay.
    """
    n = max(64, int(SAMPLE_RATE * duration))
    t = np.linspace(0, duration, n, False, dtype=np.float32)
    vel = max(0.20, min(1.0, float(velocity)))

    atk = min(n // 2, int(SAMPLE_RATE * 0.055))
    rel = min(n // 2, int(SAMPLE_RATE * 0.24))
    env = np.ones(n, dtype=np.float32)
    if atk > 4:
        env[:atk] = np.maximum(0.0, np.sin(np.linspace(0.0, math.pi * 0.5, atk, dtype=np.float32))) ** 1.15
    if rel > 4:
        env[-rel:] *= np.maximum(0.0, np.cos(np.linspace(0.0, math.pi * 0.5, rel, dtype=np.float32))) ** 1.25

    vib = 1.0 + 0.0042 * np.sin(2.0 * np.pi * 5.6 * t) * (1.0 - np.exp(-t * 3.5))
    scoop = 1.0 - 0.004 * np.exp(-t * 60.0)

    tone = np.zeros(n, dtype=np.float32)
    for det, w in ((-0.0022, 0.35), (0.0, 0.40), (0.0024, 0.25)):
        inst_f = float(freq) * (1.0 + det) * scoop * vib
        ph = 2.0 * np.pi * np.cumsum(inst_f) / SAMPLE_RATE
        tone += (
            0.36 * np.sin(ph)
            + 0.34 * np.sin(ph * 2.0)
            + 0.24 * np.sin(ph * 3.0)
            + 0.16 * np.sin(ph * 4.0)
            + 0.10 * np.sin(ph * 5.0)
            + 0.05 * np.sin(ph * 6.0)
        ) * w

    # Dynamic brightness bloom
    sos_tpt = get_butter_filter(4400, "lowpass", order=2)
    filtered = signal.sosfilt(sos_tpt, tone * env) * 0.44 * vel
    return np.tanh(filtered * 1.15).astype(np.float32)


def render_mediterranean_guitar(freq: float, duration: float = 2.2, velocity: float = 0.78) -> np.ndarray:
    """
    Warm Mediterranean Nylon Acoustic Guitar using Karplus-Strong physical string modeling
    + wooden body resonance. Ideal for Antalya coastal / Kaleiçi / sunset scenes.
    """
    n = max(64, int(SAMPLE_RATE * duration))
    f_clamped = max(75.0, min(1400.0, float(freq)))
    vel = max(0.15, min(1.0, float(velocity)))

    period = max(8, int(round(SAMPLE_RATE / f_clamped)))
    # Warm finger-plucked initial excitation (low-passed noise burst)
    rng = np.random.default_rng(int(f_clamped * 100) % 100000)
    exc = rng.uniform(-1.0, 1.0, period).astype(np.float32)
    exc = exc - float(np.mean(exc))
    # Smooth nylon-string finger pluck (gentle rolloff)
    if period > 6:
        exc = np.convolve(exc, np.array([0.2, 0.6, 0.2], dtype=np.float32), mode="same")

    out = np.zeros(n, dtype=np.float32)
    buf = exc.copy()
    decay = 0.9965 if f_clamped < 350.0 else 0.9945
    pos = 0
    for i in range(n):
        nxt = (pos + 1) % period
        val = 0.5 * (buf[pos] + buf[nxt]) * decay
        out[i] = buf[pos]
        buf[pos] = val
        pos = nxt

    # Warm guitar soundboard body resonance (~220Hz warmth + gentle air filter)
    t = np.linspace(0, duration, n, False, dtype=np.float32)
    env = np.exp(-t / max(0.8, duration * 0.65))
    rel = min(n // 5, int(SAMPLE_RATE * 0.14))
    if rel > 4:
        env[-rel:] *= np.linspace(1.0, 0.0, rel, dtype=np.float32)

    body = signal.sosfilt(get_butter_filter(2600, "lowpass", order=2), out * env)
    return (body * 0.62 * vel).astype(np.float32)


def render_ney_flute(freq: float, duration: float = 2.3, velocity: float = 0.68) -> np.ndarray:
    """Breathy expressive Mediterranean/Anatolian wooden flute / ney."""
    n = max(64, int(SAMPLE_RATE * duration))
    t = np.linspace(0, duration, n, False, dtype=np.float32)
    vel = max(0.15, min(1.0, float(velocity)))

    vib = 1.0 + 0.0055 * np.sin(2.0 * np.pi * 4.8 * t) * (1.0 - np.exp(-t * 2.6))
    scoop = 1.0 - 0.008 * np.exp(-t * 28.0)
    ph = 2.0 * np.pi * np.cumsum(float(freq) * scoop * vib) / SAMPLE_RATE
    tone = 0.74 * np.sin(ph) + 0.19 * np.sin(ph * 2.0) + 0.05 * np.sin(ph * 3.0)
    # Soft airy reed breath noise
    breath = np.random.uniform(-1.0, 1.0, n).astype(np.float32)
    breath = signal.sosfilt(get_butter_filter([900, 3200], "bandpass", order=2), breath) * 0.14

    atk = min(n // 2, int(SAMPLE_RATE * 0.12))
    rel = min(n // 2, int(SAMPLE_RATE * 0.34))
    env = np.ones(n, dtype=np.float32)
    if atk > 4:
        env[:atk] = np.maximum(0.0, np.sin(np.linspace(0.0, math.pi * 0.5, atk, dtype=np.float32))) ** 1.3
    if rel > 4:
        env[-rel:] *= np.maximum(0.0, np.cos(np.linspace(0.0, math.pi * 0.5, rel, dtype=np.float32))) ** 1.3

    return signal.sosfilt(SOS_FLUTE, (tone + breath) * env * 0.38 * vel).astype(np.float32)


def render_woodwind_flute(freq: float, duration: float = 2.0, velocity: float = 0.65) -> np.ndarray:
    """Warm lyrical orchestral flute/woodwind for calm & intimate scenes."""
    n = max(64, int(SAMPLE_RATE * duration))
    t = np.linspace(0, duration, n, False, dtype=np.float32)
    vel = max(0.15, min(1.0, float(velocity)))

    vib = 1.0 + 0.004 * np.sin(2.0 * np.pi * 5.0 * t) * (1.0 - np.exp(-t * 3.2))
    ph = 2.0 * np.pi * np.cumsum(float(freq) * vib) / SAMPLE_RATE
    tone = 0.78 * np.sin(ph) + 0.18 * np.sin(ph * 2.0) + 0.04 * np.sin(ph * 3.0)
    breath = np.random.uniform(-1.0, 1.0, n).astype(np.float32) * 0.06 * np.exp(-t * 4.5)

    atk = min(n // 2, int(SAMPLE_RATE * 0.085))
    rel = min(n // 2, int(SAMPLE_RATE * 0.28))
    env = np.ones(n, dtype=np.float32)
    if atk > 4:
        env[:atk] = np.linspace(0.0, 1.0, atk, dtype=np.float32) ** 1.3
    if rel > 4:
        env[-rel:] *= np.linspace(1.0, 0.0, rel, dtype=np.float32) ** 1.3

    return signal.sosfilt(SOS_FLUTE, (tone + breath) * env * 0.34 * vel).astype(np.float32)


def render_cinematic_pad(freq: float, duration: float = 4.0, velocity: float = 0.55) -> np.ndarray:
    """Warm analog scoring pad / drone for seamless Sound Bridges across scene cuts."""
    n = max(64, int(SAMPLE_RATE * duration))
    t = np.linspace(0, duration, n, False, dtype=np.float32)
    vel = max(0.10, min(1.0, float(velocity)))

    pad = np.zeros(n, dtype=np.float32)
    for det, w in ((-0.006, 0.25), (-0.002, 0.25), (0.002, 0.25), (0.006, 0.25)):
        ph = 2.0 * np.pi * float(freq) * (1.0 + det) * t
        pad += (0.62 * np.sin(ph) + 0.26 * np.sin(ph * 2.0) + 0.12 * np.sin(ph * 0.5)) * w

    atk = min(n // 2, int(SAMPLE_RATE * 0.45))
    rel = min(n // 2, int(SAMPLE_RATE * 0.85))
    env = np.ones(n, dtype=np.float32)
    if atk > 4:
        env[:atk] = np.sin(np.linspace(0.0, math.pi * 0.5, atk, dtype=np.float32))
    if rel > 4:
        env[-rel:] *= np.cos(np.linspace(0.0, math.pi * 0.5, rel, dtype=np.float32))

    return signal.sosfilt(SOS_PAD, pad * env * 0.32 * vel).astype(np.float32)


def render_timpani_boom(freq: float = 65.41, duration: float = 1.45, velocity: float = 0.88) -> np.ndarray:
    """Deep orchestral timpani / cinematic taiko hit (warm membrane pitch-drop, never techno kick)."""
    n = max(64, int(SAMPLE_RATE * duration))
    t = np.linspace(0, duration, n, False, dtype=np.float32)
    vel = max(0.15, min(1.0, float(velocity)))

    base_f = max(44.0, min(110.0, float(freq)))
    inst_f = base_f * (1.0 + 0.42 * np.exp(-t * 24.0))
    ph = 2.0 * np.pi * np.cumsum(inst_f) / SAMPLE_RATE

    # Kettledrum membrane overtones (1.0, 1.50, 1.98)
    body = (
        0.66 * np.sin(ph) * np.exp(-t * 2.6)
        + 0.24 * np.sin(ph * 1.50) * np.exp(-t * 4.5)
        + 0.10 * np.sin(ph * 1.98) * np.exp(-t * 7.5)
    )
    mallet = np.random.uniform(-1.0, 1.0, n).astype(np.float32) * np.exp(-t * 65.0) * 0.20
    atk = min(n // 8, int(SAMPLE_RATE * 0.007))
    if atk > 2:
        body[:atk] *= np.linspace(0.0, 1.0, atk, dtype=np.float32)

    out = signal.sosfilt(SOS_TIMPANI, (body + mallet) * vel) * 0.72
    return np.tanh(out * 1.2).astype(np.float32)


def render_cymbal_swell(duration: float = 1.6, velocity: float = 0.60) -> np.ndarray:
    """Smooth orchestral cymbal crescendo leading right into a visual hit-point cut."""
    n = max(64, int(SAMPLE_RATE * duration))
    t = np.linspace(0, duration, n, False, dtype=np.float32)
    vel = max(0.10, min(1.0, float(velocity)))

    noise = np.random.uniform(-1.0, 1.0, n).astype(np.float32)
    # Metallic shimmer band
    shimmer = signal.sosfilt(SOS_CRASH, noise)
    peak_idx = int(n * 0.78)
    env = np.zeros(n, dtype=np.float32)
    if peak_idx > 4:
        env[:peak_idx] = (np.linspace(0.0, 1.0, peak_idx, dtype=np.float32)) ** 2.6
    tail_len = n - peak_idx
    if tail_len > 4:
        env[peak_idx:] = np.exp(-np.linspace(0.0, 4.5, tail_len, dtype=np.float32))

    return (shimmer * env * 0.26 * vel).astype(np.float32)


# --- Backward-compatible instrument helpers ---

def render_cello_note(freq: float, duration: float = 3.6, velocity: float = 0.82) -> np.ndarray:
    return render_strings_legato(freq, duration=duration, velocity=velocity)


def render_violin_note(freq: float, duration: float = 2.8, velocity: float = 0.75) -> np.ndarray:
    return render_strings_legato(freq, duration=duration, velocity=velocity)


def render_pipe_organ_note(freq: float, duration: float = 3.2, velocity: float = 0.75) -> np.ndarray:
    n = max(64, int(SAMPLE_RATE * duration))
    t = np.linspace(0, duration, n, False, dtype=np.float32)
    registers = [(0.5, 0.34), (1.0, 0.44), (1.0022, 0.20), (2.0, 0.22), (3.0, 0.10)]
    tone = np.zeros(n, dtype=np.float32)
    for ratio, weight in registers:
        f_reg = max(28.0, min(6400.0, float(freq) * ratio))
        tone += np.sin(2.0 * np.pi * f_reg * t) * weight
    env = np.ones(n, dtype=np.float32)
    atk = min(n // 2, int(SAMPLE_RATE * 0.14))
    rel = min(n // 2, int(SAMPLE_RATE * 0.45))
    if atk > 4:
        env[:atk] = np.linspace(0.0, 1.0, atk, dtype=np.float32) ** 1.4
    if rel > 4:
        env[-rel:] *= np.linspace(1.0, 0.0, rel, dtype=np.float32) ** 1.3
    filtered = signal.sosfilt(SOS_ORGAN, tone * env * 0.44 * velocity)
    return np.tanh(filtered * 1.1).astype(np.float32)


def render_clock_tick(velocity: float = 0.35) -> np.ndarray:
    duration = 0.048
    n = int(SAMPLE_RATE * duration)
    t = np.linspace(0, duration, n, False, dtype=np.float32)
    noise = np.random.uniform(-1.0, 1.0, n).astype(np.float32)
    tick_band = signal.sosfilt(SOS_TICK, noise) * np.exp(-t * 95.0)
    wood_tap = np.sin(2.0 * np.pi * 1180.0 * t) * np.exp(-t * 110.0) * 0.45
    return ((tick_band * 0.70 + wood_tap) * velocity).astype(np.float32)


def render_guitar_note(freq: float, duration: float = 1.9, velocity: float = 0.72) -> np.ndarray:
    n = max(64, int(SAMPLE_RATE * duration))
    t = np.linspace(0, duration, n, False, dtype=np.float32)
    env = np.exp(-t / (duration / 2.6))
    atk = int(SAMPLE_RATE * 0.005)
    if n > atk:
        env[:atk] = np.linspace(0.0001, 1.0, atk, dtype=np.float32)
    ph = 2.0 * np.pi * float(freq) * t
    tone = 0.65 * np.sin(ph) + 0.25 * np.sin(ph * 2.0) + 0.10 * np.sin(ph * 3.0) * np.exp(-t * 4.0)
    return signal.sosfilt(SOS_GUITAR, tone * env * 0.40 * velocity).astype(np.float32)


def render_harp_note(freq: float, duration: float = 2.4, velocity: float = 0.70) -> np.ndarray:
    n = max(64, int(SAMPLE_RATE * duration))
    t = np.linspace(0, duration, n, False, dtype=np.float32)
    ph = 2.0 * np.pi * float(freq) * t
    tone = 0.72 * np.sin(ph) + 0.22 * np.sin(ph * 2.0) * np.exp(-t * 2.2) + 0.06 * np.sin(ph * 3.0) * np.exp(-t * 5.0)
    env = np.exp(-t / 0.78)
    atk = int(SAMPLE_RATE * 0.006)
    if n > atk:
        env[:atk] = np.linspace(0.001, 1.0, atk, dtype=np.float32)
    return (tone * env * 0.38 * velocity).astype(np.float32)


def render_synth_pluck(freq: float, duration: float = 0.35, velocity: float = 0.70) -> np.ndarray:
    n = max(64, int(SAMPLE_RATE * duration))
    t = np.linspace(0, duration, n, False, dtype=np.float32)
    saw = signal.sawtooth(2 * np.pi * float(freq) * t)
    env = np.exp(-t / 0.24)
    atk = int(SAMPLE_RATE * 0.004)
    if n > atk:
        env[:atk] = np.linspace(0.001, 1.0, atk, dtype=np.float32)
    return signal.sosfilt(SOS_PLUCK, saw * env * 0.36 * velocity).astype(np.float32)


def render_808_sub_bass(freq: float, duration: float = 0.65, velocity: float = 0.85) -> np.ndarray:
    n = max(64, int(SAMPLE_RATE * duration))
    t = np.linspace(0, duration, n, False, dtype=np.float32)
    pitch = max(36.0, min(68.0, float(freq) * 0.5))
    inst_freq = pitch * (1.0 + 0.45 * np.exp(-t * 24.0))
    phase = 2 * np.pi * np.cumsum(inst_freq) / SAMPLE_RATE
    env = np.exp(-t * 3.2)
    atk = min(n // 8, int(SAMPLE_RATE * 0.012))
    if atk > 2:
        env[:atk] *= np.linspace(0.0, 1.0, atk, dtype=np.float32)
    return (np.tanh(np.sin(phase) * env * velocity * 1.25) * 0.75).astype(np.float32)


def render_kick(velocity: float = 0.90) -> np.ndarray:
    return render_timpani_boom(freq=58.0, duration=0.85, velocity=velocity)


def render_snare(velocity: float = 0.80) -> np.ndarray:
    duration = 0.22
    n = int(SAMPLE_RATE * duration)
    t = np.linspace(0, duration, n, False, dtype=np.float32)
    noise = np.random.uniform(-1.0, 1.0, n).astype(np.float32)
    snap = signal.sosfilt(SOS_SNARE, noise) * np.exp(-t * 18.0) * 0.60
    body_phase = 2 * np.pi * np.cumsum(85.0 + 95.0 * np.exp(-t * 25.0)) / SAMPLE_RATE
    body = np.sin(body_phase) * np.exp(-t * 20.0) * 0.38
    return ((snap + body) * velocity * 0.75).astype(np.float32)


def render_hihat(is_open: bool = False, velocity: float = 0.45) -> np.ndarray:
    duration = 0.20 if is_open else 0.045
    n = int(SAMPLE_RATE * duration)
    t = np.linspace(0, duration, n, False, dtype=np.float32)
    noise = np.random.uniform(-1.0, 1.0, n).astype(np.float32)
    return (signal.sosfilt(SOS_HAT, noise) * np.exp(-t * (14.0 if is_open else 75.0)) * 0.35 * velocity).astype(np.float32)


def render_crash(velocity: float = 0.65) -> np.ndarray:
    return render_cymbal_swell(duration=1.35, velocity=velocity)


def freq_to_note_name(freq: float) -> str:
    names = ["C", "C#", "D", "D#", "E", "F", "F#", "G", "G#", "A", "A#", "B"]
    if freq <= 0:
        return "C4"
    midi = int(round(69 + 12 * math.log2(max(10.0, freq) / 440.0)))
    return f"{names[midi % 12]}{(midi // 12) - 1}"


def synthesize_audio_and_spikes(
    duration_sec: float = 15.0,
    genre_id: str = "emotional",
    scale_name: str = None,
    bpm: float = None,
    output_dir: Path = None,
    track_title: str = "Synaptic Resonance #1"
) -> dict:
    """Backward-compatible wrapper delegating to the upgraded 5-stem orchestral scorer."""
    from src.connectome.adaptive_film_scorer import render_adaptive_film_bgm
    out_dir = output_dir or (Path(__file__).parent / "public")
    out_dir.mkdir(parents=True, exist_ok=True)
    mood_map = {"epic": "heroic_flight", "emotional": "slow_emotional", "mysterious": "tense", "peaceful": "calm"}
    mood = mood_map.get(genre_id, "slow_emotional")
    res = render_adaptive_film_bgm(
        scenes=[{"durationInSeconds": float(duration_sec), "music_style": mood, "text": ""}],
        output_wav_path=out_dir / "audio.wav",
        seed=42,
        num_neurons=1024,
        duck_during_speech=False,
    )
    return {
        "title": track_title,
        "genre": genre_id,
        "bpm": bpm or 96.0,
        "durationSec": float(duration_sec),
        "totalFrames": int(duration_sec * FPS),
        "totalSpikes": int(res.get("total_spikes", 0)),
        "neuronsCount": int(res.get("num_neurons", 1024)),
        "audioFile": "audio.wav",
    }
