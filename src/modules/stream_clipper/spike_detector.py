"""
StreamPulse Spike Detector
Detects chat bursts (velocity z-score >= 2.5, sentiment hype keywords) and audio decibel spikes.
"""

import math
import re
from collections import deque
from dataclasses import dataclass, field
from typing import List, Optional, Tuple, Dict, Any


HYPE_KEYWORDS: Dict[str, float] = {
    "kekw": 2.2,
    "omg": 1.8,
    "wtf": 2.0,
    "pog": 2.0,
    "poggers": 2.2,
    "clutch": 2.5,
    "no way": 2.2,
    "clip it": 2.5,
    "clip": 1.5,
    "aimbot": 2.0,
    "hacker": 2.0,
    "gg": 1.4,
    "w": 1.5,
    "lmao": 1.5,
    "lol": 1.0,
    "insane": 2.0,
    "sheesh": 1.8,
    "holy": 1.6,
    "headshot": 2.0,
    "bruh": 1.4,
    "unreal": 2.0,
    "cheater": 1.8,
    "cooked": 1.7,
}


@dataclass
class ChatMessage:
    timestamp: float  # Seconds from stream start
    author: str
    text: str


@dataclass
class SpikeEvent:
    timestamp: float  # Spike peak timestamp (seconds)
    z_score: float
    keyword_score: float = 1.0
    confidence: float = 0.8
    trigger_type: str = "chat"  # "chat", "audio", or "hybrid"
    metadata: Dict[str, Any] = field(default_factory=dict)

    @property
    def clip_window(self) -> Tuple[float, float]:
        """Calculates default retrospective slice window [T-25s, T+15s]."""
        start = max(0.0, self.timestamp - 25.0)
        end = self.timestamp + 15.0
        return (start, end)


class ChatSpikeDetector:
    """
    Monitors live chat stream with sliding window velocity and keyword density z-score analysis.
    """

    def __init__(
        self,
        window_size_sec: float = 30.0,
        z_score_threshold: float = 2.5,
        min_messages: int = 5,
        cooldown_sec: float = 35.0,
    ):
        self.window_size_sec = float(window_size_sec)
        self.z_score_threshold = float(z_score_threshold)
        self.min_messages = min_messages
        self.cooldown_sec = cooldown_sec

        self._buffer: deque = deque()
        self._history_velocities: List[float] = []
        self._last_trigger_time: float = -999.0

    def _calc_keyword_score(self, text: str) -> float:
        cleaned = text.lower()
        score = 0.0
        for token, weight in HYPE_KEYWORDS.items():
            if re.search(r"\b" + re.escape(token) + r"\b", cleaned):
                score += weight
        # Exclamation marks & caps bonus
        excl_count = text.count("!")
        if excl_count >= 3:
            score += 0.5
        if text.isupper() and len(text) > 4:
            score += 0.8
        return score

    def add_message(self, msg: ChatMessage) -> Optional[SpikeEvent]:
        """
        Ingests a chat message and checks if a spike has been reached.
        Returns a SpikeEvent if threshold exceeded and outside cooldown.
        """
        self._buffer.append(msg)
        current_time = msg.timestamp

        # Purge messages older than window_size_sec
        while self._buffer and self._buffer[0].timestamp < (current_time - self.window_size_sec):
            self._buffer.popleft()

        count = len(self._buffer)
        if count < self.min_messages:
            return None

        # Compute velocity: messages per second
        time_span = max(1.0, current_time - self._buffer[0].timestamp)
        velocity = count / time_span

        # Compute keyword score in window
        total_kw_score = sum(self._calc_keyword_score(m.text) for m in self._buffer)
        kw_density = total_kw_score / max(1, count)

        # Update baseline velocity stats
        self._history_velocities.append(velocity)
        if len(self._history_velocities) > 120:
            self._history_velocities.pop(0)

        # Baseline mean and standard deviation
        n = len(self._history_velocities)
        if n < 4:
            return None

        mean_v = sum(self._history_velocities) / n
        variance = sum((x - mean_v) ** 2 for x in self._history_velocities) / n
        std_v = math.sqrt(variance)

        if std_v < 0.001:
            z_score = 0.0
        else:
            z_score = (velocity - mean_v) / std_v

        # Check cooldown
        if (current_time - self._last_trigger_time) < self.cooldown_sec:
            return None

        # Spike criteria: high z-score velocity AND significant hype keywords
        # If z-score >= threshold or (z-score >= 1.8 with high keyword density)
        is_spike = (z_score >= self.z_score_threshold) or (z_score >= 1.8 and kw_density >= 1.5)

        if is_spike:
            self._last_trigger_time = current_time
            confidence = min(1.0, (z_score / 4.0) * 0.6 + (kw_density / 3.0) * 0.4)
            return SpikeEvent(
                timestamp=current_time,
                z_score=round(z_score, 2),
                keyword_score=round(kw_density, 2),
                confidence=round(confidence, 3),
                trigger_type="chat",
                metadata={
                    "velocity": round(velocity, 2),
                    "window_messages": count,
                    "mean_velocity": round(mean_v, 2),
                    "std_velocity": round(std_v, 2),
                },
            )

        return None

    def process_batch(self, messages: List[ChatMessage]) -> List[SpikeEvent]:
        """Processes a chronological batch of messages, returning all detected spikes."""
        spikes = []
        for msg in sorted(messages, key=lambda m: m.timestamp):
            ev = self.add_message(msg)
            if ev:
                spikes.append(ev)
        return spikes


class AudioSpikeDetector:
    """
    Detects sudden audio volume peaks and scream/reaction bursts in livestream audio.
    """

    def __init__(
        self,
        rms_multiplier_threshold: float = 2.8,
        min_peak_db: float = -18.0,
        cooldown_sec: float = 30.0,
    ):
        self.rms_multiplier_threshold = rms_multiplier_threshold
        self.min_peak_db = min_peak_db
        self.cooldown_sec = cooldown_sec

    def detect_peaks_from_samples(
        self,
        time_series: List[Tuple[float, float]],  # List of (timestamp, rms_energy)
    ) -> List[SpikeEvent]:
        """
        Analyzes a sequence of (timestamp, rms_value) pairs.
        """
        if not time_series:
            return []

        spikes = []
        rolling_window = deque()
        last_trigger = -999.0

        for ts, rms in time_series:
            rolling_window.append(rms)
            if len(rolling_window) > 40:
                rolling_window.popleft()

            if len(rolling_window) < 10:
                continue

            mean_rms = sum(rolling_window) / len(rolling_window)
            ratio = rms / max(1e-5, mean_rms)

            # Convert to approximate dB
            approx_db = 20.0 * math.log10(max(1e-5, rms))

            if (
                ratio >= self.rms_multiplier_threshold
                and approx_db >= self.min_peak_db
                and (ts - last_trigger) >= self.cooldown_sec
            ):
                last_trigger = ts
                conf = min(1.0, (ratio / 5.0) * 0.7 + 0.3)
                spikes.append(
                    SpikeEvent(
                        timestamp=ts,
                        z_score=round(ratio, 2),
                        keyword_score=0.0,
                        confidence=round(conf, 3),
                        trigger_type="audio",
                        metadata={"rms": round(rms, 4), "approx_db": round(approx_db, 1), "rms_ratio": round(ratio, 2)},
                    )
                )

        return spikes


class HybridTrigger:
    """
    Fuses chat spike signals with audio reaction peaks for maximum precision.
    """

    def __init__(self, time_tolerance_sec: float = 4.0):
        self.time_tolerance_sec = time_tolerance_sec

    def correlate(
        self,
        chat_spikes: List[SpikeEvent],
        audio_spikes: List[SpikeEvent],
    ) -> List[SpikeEvent]:
        """
        Merges events. If a chat spike and audio spike occur within tolerance,
        produces a boosted 'hybrid' spike event. Unpaired spikes are preserved with lower weight.
        """
        fused: List[SpikeEvent] = []
        matched_audio = set()

        for c_spike in chat_spikes:
            best_match: Optional[SpikeEvent] = None
            min_diff = self.time_tolerance_sec + 1.0

            for a_spike in audio_spikes:
                diff = abs(c_spike.timestamp - a_spike.timestamp)
                if diff <= self.time_tolerance_sec and diff < min_diff:
                    min_diff = diff
                    best_match = a_spike

            if best_match:
                matched_audio.add(best_match.timestamp)
                combined_ts = (c_spike.timestamp + best_match.timestamp) / 2.0
                combined_conf = min(1.0, (c_spike.confidence * 0.6) + (best_match.confidence * 0.5))
                fused.append(
                    SpikeEvent(
                        timestamp=combined_ts,
                        z_score=max(c_spike.z_score, best_match.z_score),
                        keyword_score=c_spike.keyword_score,
                        confidence=round(combined_conf, 3),
                        trigger_type="hybrid",
                        metadata={
                            "chat_ts": c_spike.timestamp,
                            "audio_ts": best_match.timestamp,
                            "delta_sec": round(min_diff, 2),
                            "chat_metadata": c_spike.metadata,
                            "audio_metadata": best_match.metadata,
                        },
                    )
                )
            else:
                fused.append(c_spike)

        # Include unpaired audio spikes with high confidence
        for a_spike in audio_spikes:
            if a_spike.timestamp not in matched_audio and a_spike.confidence >= 0.7:
                fused.append(a_spike)

        fused.sort(key=lambda x: x.timestamp)
        return fused


def cluster_spikes(
    spikes: List[SpikeEvent],
    min_gap_sec: float = 50.0,
    max_spikes: int = 10,
) -> List[SpikeEvent]:
    """
    Filters out overlapping spike events and returns distinct burst moments.
    Picks the highest confidence spikes first, enforcing at least min_gap_sec between moments,
    and returns up to max_spikes sorted chronologically.
    """
    if not spikes:
        return []

    # Sort candidates by confidence and z_score descending
    candidates = sorted(spikes, key=lambda s: (s.confidence, s.z_score), reverse=True)
    selected: List[SpikeEvent] = []

    for cand in candidates:
        if any(abs(cand.timestamp - sel.timestamp) < min_gap_sec for sel in selected):
            continue
        selected.append(cand)
        if max_spikes > 0 and len(selected) >= max_spikes:
            break

    # Re-sort chronologically for sequential production
    selected.sort(key=lambda s: s.timestamp)
    return selected

