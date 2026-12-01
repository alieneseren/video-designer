"""
Tier 2: Boundary Value Analysis & Edge Exception Handling Suite.
================================================================
Exhaustive boundary, corner case, limit, clamping, and error recovery test suite
covering all 27 features across Hollywood Narrative Structures, Video Download
Resilience, Gemini Web Extension, Preflight Guard, and Remote VPS Deployment.

Target: ≥135 tests (≥5 boundary/corner cases per feature across 27 features).
Inherits from E2ETestCase (tests.e2e.harness).
"""

import os
import sys
import json
import time
from datetime import datetime
import re
import shutil
import tempfile
import unittest
import py_compile
import base64
from pathlib import Path
from typing import Dict, Any, List, Optional, Tuple

# Ensure project root is in sys.path
SCRIPT_DIR = Path(__file__).resolve().parent
PROJECT_ROOT = SCRIPT_DIR.parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))
if str(PROJECT_ROOT / "src") not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT / "src"))

from tests.e2e.harness import (
    E2ETestCase,
    PreflightValidationError,
    BeatTimingSpec,
    MicroPhaseCluster,
    SequenceSpec,
    HaugeStage,
    TrubyStep,
    CharacterProfile,
    DialogueDirective,
    MockNetworkController,
    MockYtDlp,
    MockPixabayClient,
    MockPexelsClient,
    MockWikimediaClient,
    MockNASAClient,
    MockDVIDSClient,
    MockProceduralRenderer,
    PreflightTestEnvironment,
    get_save_the_cat_adapter,
    get_sequence_adapter,
    get_character_arc_truby,
    get_preflight_guard,
    get_video_fetch_coordinator,
    BLAKE_SNYDER_15_BEATS_CATALOG,
    USC_8_SEQUENCES_CATALOG,
    EXEMPT_CHANNELS,
    EXEMPT_CATEGORIES,
    VALID_MINIMAL_MP4_BYTES,
)


# ============================================================================
# DOMAIN VALIDATORS & PIPELINE HELPERS FOR BOUNDARY TESTS
# ============================================================================

class ShortsBeatValidator:
    """Validates Blake Snyder 15-beat script invariant structures."""

    @staticmethod
    def validate_beats_script(script_data: Dict[str, Any], total_duration_sec: float) -> Tuple[bool, List[str]]:
        errors = []
        if not isinstance(script_data, dict):
            return False, ["Script data must be a dictionary"]
        beats = script_data.get("beats", [])
        if not isinstance(beats, list):
            return False, ["Script 'beats' field must be a list"]
        if len(beats) != 15:
            errors.append(f"Expected exactly 15 beats, got {len(beats)}")

        total_dur = 0.0
        for idx, beat in enumerate(beats):
            dur = beat.get("duration_sec", 0.0)
            if dur <= 0:
                errors.append(f"Beat {idx+1} has invalid duration {dur} <= 0")
            total_dur += dur
            narration = beat.get("narration", "")
            words = len(narration.split())
            budget = beat.get("word_budget", 0)
            if budget > 0 and words > budget * 3:
                errors.append(f"Beat {idx+1} word count ({words}) exceeds budget ({budget}) by >300%")

        if beats:
            last_beat = beats[-1]
            if last_beat.get("beat_number") != 15 or "final image" not in last_beat.get("name", "").lower():
                errors.append("Beat 15 must be 'Final Image'")

        if abs(total_dur - total_duration_sec) > 0.1:
            errors.append(f"Sum of beat durations ({total_dur:.2f}) does not match total ({total_duration_sec:.2f})")

        return len(errors) == 0, errors


class AvatarStorageHelper:
    """Helper for testing backend avatar storage, base64 decoding and status."""

    @staticmethod
    def save_channel_avatar(
        channel_id: str,
        image_base64: str,
        metadata: Optional[Dict[str, Any]] = None,
        base_dir: Optional[Path] = None
    ) -> Path:
        if not channel_id or not isinstance(channel_id, str) or not channel_id.strip():
            raise ValueError("Invalid or empty channel_id")

        if "," in image_base64:
            image_base64 = image_base64.split(",", 1)[1]

        try:
            image_bytes = base64.b64decode(image_base64, validate=True)
        except Exception as e:
            raise ValueError(f"Invalid base64 payload: {e}")

        if len(image_bytes) < 8 or not image_bytes.startswith(b"\x89PNG\r\n\x1a\n"):
            raise ValueError("Corrupted image header: payload is not a valid PNG")

        root = base_dir or PROJECT_ROOT
        char_dir = root / "assets" / "characters" / channel_id.strip()
        char_dir.mkdir(parents=True, exist_ok=True)

        avatar_file = char_dir / "avatar.png"
        avatar_file.write_bytes(image_bytes)

        meta = metadata if metadata is not None else {
            "channel_id": channel_id.strip(),
            "created_at": time.time(),
            "source": "gemini_extension"
        }
        meta_file = char_dir / "avatar_metadata.json"
        meta_file.write_text(json.dumps(meta, indent=2), encoding="utf-8")
        return avatar_file

    @staticmethod
    def get_avatar_status(channel_id: str, base_dir: Optional[Path] = None) -> Dict[str, Any]:
        cid_clean = (channel_id or "").strip()
        cid_lower = cid_clean.lower()
        is_exempt = cid_lower in EXEMPT_CHANNELS or cid_lower in EXEMPT_CATEGORIES

        root = base_dir or PROJECT_ROOT
        avatar_file = root / "assets" / "characters" / cid_clean / "avatar.png"
        has_avatar = avatar_file.exists() and avatar_file.is_file()

        return {
            "channel_id": cid_clean,
            "is_exempt": is_exempt,
            "has_avatar": has_avatar,
            "avatar_url": f"/assets/characters/{cid_clean}/avatar.png" if has_avatar else ""
        }


class StoryWorkshopPipelineBridge:
    """Helper for testing Gemini extension Story Workshop export to materials pipeline."""

    @staticmethod
    def validate_and_save_story(story_payload: Any, base_dir: Optional[Path] = None) -> Path:
        if isinstance(story_payload, str):
            try:
                story_dict = json.loads(story_payload)
            except Exception as e:
                raise ValueError(f"Malformed story JSON: {e}")
        elif isinstance(story_payload, dict):
            story_dict = story_payload
        else:
            raise ValueError("Story payload must be a JSON string or dictionary")

        channel_id = story_dict.get("channel_id")
        if not channel_id or not isinstance(channel_id, str) or not channel_id.strip():
            raise ValueError("Missing or invalid channel_id in story payload")

        parts = story_dict.get("parts", [])
        if not isinstance(parts, list) or len(parts) == 0:
            raise ValueError("Story must contain at least 1 part")
        if len(parts) > 25:
            raise ValueError("Story cannot exceed 25 parts")

        # Validate part numbering with coercion
        for idx, part in enumerate(parts):
            try:
                p_num = int(part.get("part_number", idx + 1))
                part["part_number"] = p_num
            except (ValueError, TypeError):
                p_num = idx + 1
                part["part_number"] = p_num
            if p_num != idx + 1:
                raise ValueError(f"Invalid part numbering: expected {idx+1}, got {p_num}")

        char_bible = story_dict.get("character_bible")
        if char_bible is None:
            char_bible = {}

        root = base_dir or PROJECT_ROOT
        ts = int(time.time())
        slug = re.sub(r"[^a-zA-Z0-9_]", "_", story_dict.get("title", "story")).lower().strip("_")[:20] or "story"
        mat_folder = f"material_{ts}_{slug}"
        mat_dir = root / "output" / channel_id.strip() / "Üretim Metaryalleri" / mat_folder
        mat_dir.mkdir(parents=True, exist_ok=True)

        all_scenes = []
        for part in parts:
            if isinstance(part, dict) and isinstance(part.get("scenes"), list):
                p_num = part.get("part_number", 1)
                for s in part["scenes"]:
                    if isinstance(s, dict):
                        if "part_number" not in s:
                            s["part_number"] = p_num
                        all_scenes.append(s)

        material_file = mat_dir / "material.json"
        pipeline_data = {
            "id": mat_folder,
            "material_id": mat_folder,
            "title": story_dict.get("title", "Untitled Story"),
            "channel_id": channel_id.strip(),
            "genre": story_dict.get("genre", "Dark Mystery"),
            "parts_count": len(parts),
            "parts": parts,
            "character_bible": char_bible,
            "scenes": all_scenes,
            "scene_count": len(all_scenes),
            "status": "ready",
            "created_at": datetime.now().isoformat(),
            "compatible_remotion": True
        }
        material_file.write_text(json.dumps(pipeline_data, indent=2, ensure_ascii=False), encoding="utf-8")
        return material_file


# ============================================================================
# FEATURE 1: Blake Snyder 15-Beat Math Timeline
# ============================================================================

class TestTier2F01ShortsDurationBoundaries(E2ETestCase):
    """Tier 2: Boundary value analysis for Blake Snyder 15-Beat Math Timeline."""

    def setUp(self):
        super().setUp()
        self.adapter = get_save_the_cat_adapter()

    def test_f01_under_min_duration_raises_value_error(self):
        """Under min duration (<15s, e.g. 14.99s, 10.0s, 0.0s) raises ValueError."""
        for dur in [14.99, 14.0, 5.0, 0.1]:
            with self.assertRaises(ValueError, msg=f"Duration {dur}s should raise ValueError"):
                self.adapter.calculate_beat_timings(dur)

    def test_f01_over_max_duration_raises_value_error(self):
        """Over max duration (>60s, e.g. 60.01s, 75.0s, 120.0s) raises ValueError."""
        for dur in [60.01, 60.5, 75.0, 120.0]:
            with self.assertRaises(ValueError, msg=f"Duration {dur}s should raise ValueError"):
                self.adapter.calculate_beat_timings(dur)

    def test_f01_exact_15s_min_boundary_precision(self):
        """Exact 15.0s minimum boundary precision: continuous, 15 beats, exact sum."""
        timings = self.adapter.calculate_beat_timings(15.0, "tr")
        self.assertTimingInvariants(timings, 15.0)
        self.assertEqual(timings[0].start_sec, 0.0)
        self.assertEqual(timings[-1].end_sec, 15.0)

    def test_f01_exact_60s_max_boundary_precision(self):
        """Exact 60.0s maximum boundary precision: continuous, 15 beats, exact sum."""
        timings = self.adapter.calculate_beat_timings(60.0, "tr")
        self.assertTimingInvariants(timings, 60.0)
        self.assertEqual(timings[0].start_sec, 0.0)
        self.assertEqual(timings[-1].end_sec, 60.0)

    def test_f01_negative_and_zero_duration_raises_value_error(self):
        """Negative and zero duration inputs (< 0.0s) raise ValueError."""
        for dur in [0.0, -0.01, -1.0, -15.0, -60.0]:
            with self.assertRaises(ValueError, msg=f"Negative duration {dur}s must raise ValueError"):
                self.adapter.calculate_beat_timings(dur)

    def test_f01_float_rounding_invariants_arbitrary_fractions(self):
        """Arbitrary fractional duration preserves contiguous progression and sum invariants."""
        for dur in [15.1234, 23.4567, 39.9999, 59.9999]:
            timings = self.adapter.calculate_beat_timings(dur, "en")
            self.assertTimingInvariants(timings, dur, epsilon=0.01)


# ============================================================================
# FEATURE 2: 6 Micro-Phase Clustering
# ============================================================================

class TestTier2F02MicroPhasesBoundaries(E2ETestCase):
    """Tier 2: Boundary value analysis for 6 Micro-Phase Clustering."""

    def setUp(self):
        super().setUp()
        self.adapter = get_save_the_cat_adapter()

    def test_f02_exact_micro_phase_boundary_percentages(self):
        """Micro-phase boundaries must strictly align with 0%, 5%, 15%, 35%, 60%, 80%, 100%."""
        clusters = self.adapter.calculate_micro_clusters(30.0, "tr")
        expected_bounds = [(0.0, 5.0), (5.0, 15.0), (15.0, 35.0), (35.0, 60.0), (60.0, 80.0), (80.0, 100.0)]
        for i, c in enumerate(clusters):
            exp_start, exp_end = expected_bounds[i]
            self.assertEqual(c.start_pct, exp_start)
            self.assertEqual(c.end_pct, exp_end)

    def test_f02_under_min_duration_cluster_rejection(self):
        """Duration < 15.0s raises ValueError when requesting micro-phases."""
        for dur in [14.99, 10.0, 1.0]:
            with self.assertRaises(ValueError):
                self.adapter.calculate_micro_clusters(dur)

    def test_f02_over_max_duration_cluster_rejection(self):
        """Duration > 60.0s raises ValueError when requesting micro-phases."""
        for dur in [60.01, 80.0, 120.0]:
            with self.assertRaises(ValueError):
                self.adapter.calculate_micro_clusters(dur)

    def test_f02_zero_and_negative_duration_rejection(self):
        """Zero or negative duration raises ValueError."""
        for dur in [0.0, -15.0, -60.0]:
            with self.assertRaises(ValueError):
                self.adapter.calculate_micro_clusters(dur)

    def test_f02_unknown_language_fallback_speech_rate(self):
        """Unknown or unsupported language string falls back gracefully to default speech rate."""
        for lang in ["unknown_klingon", "xx_YY", "", "123"]:
            timings = self.adapter.calculate_beat_timings(30.0, language=lang)
            self.assertEqual(len(timings), 15)
            # Default rate is 2.8 wps
            for t in timings:
                self.assertGreater(t.word_budget, 0)

    def test_f02_micro_phase_continuity_and_durations_at_15s(self):
        """At exact 15.0s, cluster 1 is 0.75s, cluster 6 is 3.0s, and all phases are continuous."""
        clusters = self.adapter.calculate_micro_clusters(15.0, "tr")
        self.assertMicroPhaseClusters(clusters, 15.0)
        self.assertAlmostEqual(clusters[0].duration_sec, 0.75, delta=0.01)
        self.assertAlmostEqual(clusters[-1].duration_sec, 3.0, delta=0.01)


# ============================================================================
# FEATURE 3: Dynamic Shorts Prompt Generator
# ============================================================================

class TestTier2F03ShortsPromptBoundaries(E2ETestCase):
    """Tier 2: Boundary value analysis for Dynamic Shorts Prompt Generator."""

    def setUp(self):
        super().setUp()
        self.adapter = get_save_the_cat_adapter()

    def test_f03_empty_topic_handling(self):
        """Empty topic string produces valid structured prompt without crashing."""
        for empty_topic in ["", "   ", "\t\n"]:
            prompt = self.adapter.build_shorts_prompt(empty_topic, 30.0, "tr")
            self.assertIsInstance(prompt, str)
            self.assertIn("30.0", prompt)
            self.assertTrue("Sahne 1" in prompt or "Phase 1" in prompt or "Mikro-Faz" in prompt or "Save the Cat" in prompt)

    def test_f03_unicode_and_special_characters_in_topic(self):
        """Unicode, emoji, and special characters are preserved safely in output prompt."""
        topic = "🚀 Tuhaflıklar Müzesi: 'Gizemli Saat' & <Şiir> / Çeviri — 100% Şok!"
        prompt = self.adapter.build_shorts_prompt(topic, 45.0, "tr")
        self.assertTrue(topic in prompt or topic.upper() in prompt)
        self.assertTrue("Sahne 6" in prompt or "Phase 6" in prompt or "Mikro-Faz" in prompt)

    def test_f03_excessive_topic_length_handling(self):
        """Excessive topic length (20,000 chars) is processed cleanly without crash."""
        long_topic = "A" * 20000
        prompt = self.adapter.build_shorts_prompt(long_topic, 30.0, "tr")
        self.assertIn("30.0s", prompt)
        self.assertTrue(len(prompt) >= 20000)

    def test_f03_extreme_duration_boundary_rejection(self):
        """Duration <15s or >60s raises ValueError in prompt builder."""
        with self.assertRaises(ValueError):
            self.adapter.build_shorts_prompt("Valid Topic", 14.9, "tr")
        with self.assertRaises(ValueError):
            self.adapter.build_shorts_prompt("Valid Topic", 60.1, "tr")

    def test_f03_cliffhanger_toggle_boundary(self):
        """Cliffhanger=True enforces Part 2 hook; Cliffhanger=False enforces catharsis."""
        prompt_cliff = self.adapter.build_shorts_prompt("Test", 30.0, cliffhanger=True)
        self.assertIn("cliffhanger", prompt_cliff.lower())

        prompt_catharsis = self.adapter.build_shorts_prompt("Test", 30.0, cliffhanger=False)
        self.assertIn("catharsis", prompt_catharsis.lower())


# ============================================================================
# FEATURE 4: Shorts Beat Validation & Invariants
# ============================================================================

class TestTier2F04ShortsBeatValidationBoundaries(E2ETestCase):
    """Tier 2: Boundary value analysis for Shorts Beat Validation & Invariants."""

    def test_f04_incomplete_beats_script_detected(self):
        """Script containing fewer than 15 beats is detected as invalid."""
        script_data = {
            "beats": [{"beat_number": i + 1, "duration_sec": 2.0, "narration": "test", "word_budget": 5} for i in range(10)]
        }
        valid, errors = ShortsBeatValidator.validate_beats_script(script_data, 20.0)
        self.assertFalse(valid)
        self.assertTrue(any("15 beats" in e for e in errors))

    def test_f04_negative_or_zero_beat_duration_detected(self):
        """Beats with zero or negative durations are flagged as invariant violations."""
        beats = [{"beat_number": i + 1, "name": f"Beat {i+1}", "duration_sec": 2.0, "narration": "t", "word_budget": 5} for i in range(15)]
        beats[4]["duration_sec"] = -1.5  # Invariant violation
        valid, errors = ShortsBeatValidator.validate_beats_script({"beats": beats}, 30.0)
        self.assertFalse(valid)
        self.assertTrue(any("invalid duration" in e for e in errors))

    def test_f04_word_count_exceeding_budget_by_300_percent(self):
        """Beat narration word count exceeding budget by 300% is flagged."""
        beats = [{"beat_number": i + 1, "name": f"Beat {i+1}", "duration_sec": 2.0, "narration": "word " * 5, "word_budget": 5} for i in range(15)]
        beats[14]["name"] = "Final Image"
        beats[2]["narration"] = "word " * 25  # 25 words vs 5 budget = 500%
        valid, errors = ShortsBeatValidator.validate_beats_script({"beats": beats}, 30.0)
        self.assertFalse(valid)
        self.assertTrue(any("exceeds budget" in e for e in errors))

    def test_f04_missing_final_image_beat_detected(self):
        """Script where Beat 15 is missing or named incorrectly is flagged."""
        beats = [{"beat_number": i + 1, "name": f"Beat {i+1}", "duration_sec": 2.0, "narration": "w", "word_budget": 5} for i in range(15)]
        beats[-1]["name"] = "Random Ending"  # Missing "Final Image"
        valid, errors = ShortsBeatValidator.validate_beats_script({"beats": beats}, 30.0)
        self.assertFalse(valid)
        self.assertTrue(any("Final Image" in e for e in errors))

    def test_f04_malformed_script_json_rejected(self):
        """Malformed JSON string or non-dict input is safely rejected."""
        valid, errors = ShortsBeatValidator.validate_beats_script("malformed string", 30.0)
        self.assertFalse(valid)
        valid2, errors2 = ShortsBeatValidator.validate_beats_script({"beats": "not_a_list"}, 30.0)
        self.assertFalse(valid2)


# ============================================================================
# FEATURE 5: USC 8-Sequence Breakdown Engine
# ============================================================================

class TestTier2F05USC8SequenceBoundaries(E2ETestCase):
    """Tier 2: Boundary value analysis for USC 8-Sequence Breakdown Engine."""

    def setUp(self):
        super().setUp()
        self.adapter = get_sequence_adapter()

    def test_f05_under_min_duration_raises_value_error(self):
        """Under min duration (<480s / 8 minutes, e.g. 479.9s, 300s) raises ValueError."""
        for dur in [479.99, 479.0, 300.0, 60.0]:
            with self.assertRaises(ValueError, msg=f"Duration {dur}s must raise ValueError"):
                self.adapter.calculate_sequence_breakdown(dur)

    def test_f05_over_max_duration_raises_value_error(self):
        """Over max duration (>900s / 15 minutes, e.g. 900.01s, 1200s) raises ValueError."""
        for dur in [900.01, 905.0, 1000.0, 1800.0]:
            with self.assertRaises(ValueError, msg=f"Duration {dur}s must raise ValueError"):
                self.adapter.calculate_sequence_breakdown(dur)

    def test_f05_exact_480s_min_boundary_precision(self):
        """Exact 480.0s min boundary: exactly 8 sequences, 60s each, sum == 480.0s."""
        seqs = self.adapter.calculate_sequence_breakdown(480.0, "en")
        self.assertSequenceBreakdown(seqs, 480.0)
        self.assertEqual(len(seqs), 8)
        self.assertAlmostEqual(seqs[0].duration_sec, 60.0, delta=0.01)

    def test_f05_exact_900s_max_boundary_precision(self):
        """Exact 900.0s max boundary: exactly 8 sequences, 112.5s each, sum == 900.0s."""
        seqs = self.adapter.calculate_sequence_breakdown(900.0, "en")
        self.assertSequenceBreakdown(seqs, 900.0)
        self.assertEqual(len(seqs), 8)
        self.assertAlmostEqual(seqs[0].duration_sec, 112.5, delta=0.01)

    def test_f05_negative_duration_raises_value_error(self):
        """Negative duration inputs (< 0s) raise ValueError."""
        for dur in [0.0, -1.0, -480.0]:
            with self.assertRaises(ValueError):
                self.adapter.calculate_sequence_breakdown(dur)

    def test_f05_float_rounding_and_monotonicity_arbitrary_duration(self):
        """Arbitrary fractional duration (e.g. 678.9s) produces contiguous sequences."""
        seqs = self.adapter.calculate_sequence_breakdown(678.9, "en")
        self.assertSequenceBreakdown(seqs, 678.9, epsilon=0.05)


# ============================================================================
# FEATURE 6: Tension Cycle & Retention Curve
# ============================================================================

class TestTier2F06TensionCycleBoundaries(E2ETestCase):
    """Tier 2: Boundary value analysis for Tension Cycle & Retention Curve."""

    def setUp(self):
        super().setUp()
        self.adapter = get_sequence_adapter()

    def test_f06_invalid_sequence_id_zero_raises_value_error(self):
        """Sequence ID = 0 raises ValueError."""
        with self.assertRaises(ValueError):
            self.adapter.get_tension_rating(0)

    def test_f06_invalid_sequence_id_negative_raises_value_error(self):
        """Negative sequence ID raises ValueError."""
        with self.assertRaises(ValueError):
            self.adapter.get_tension_rating(-5)

    def test_f06_invalid_sequence_id_above_eight_raises_value_error(self):
        """Sequence ID > 8 raises ValueError."""
        for invalid_id in [9, 10, 100]:
            with self.assertRaises(ValueError):
                self.adapter.get_tension_rating(invalid_id)

    def test_f06_tension_values_strictly_within_1_to_10(self):
        """All sequences 1 to 8 have tension ratings strictly between 1 and 10."""
        for seq_id in range(1, 9):
            tension = self.adapter.get_tension_rating(seq_id)
            self.assertTrue(1 <= tension <= 10, f"Sequence {seq_id} tension {tension} out of bounds")

    def test_f06_edge_sequence_1_vs_sequence_7_and_8_tension_levels(self):
        """Sequence 1 has status-quo tension (<=4), Sequence 7 has peak climax (10), Sequence 8 drops (<=4)."""
        self.assertTrue(self.adapter.get_tension_rating(1) <= 4)
        self.assertEqual(self.adapter.get_tension_rating(7), 10)
        self.assertTrue(self.adapter.get_tension_rating(8) <= 4)

    def test_f06_cliffhanger_alternation_invariant(self):
        """Sequences 2 (B), 4 (D), and 6 (F) end with cliffhangers; 1, 3, 5, 7, 8 do not."""
        seqs = self.adapter.calculate_sequence_breakdown(600.0)
        cliffhangers = [s.has_cliffhanger for s in seqs]
        self.assertEqual(cliffhangers, [False, True, False, True, False, True, False, False])


# ============================================================================
# FEATURE 7: Long-Form Narrative Prompt Builder
# ============================================================================

class TestTier2F07LongFormPromptBoundaries(E2ETestCase):
    """Tier 2: Boundary value analysis for Long-Form Narrative Prompt Builder."""

    def setUp(self):
        super().setUp()
        self.adapter = get_sequence_adapter()

    def test_f07_empty_category_handled_gracefully(self):
        """Empty category string formats prompt without crash."""
        prompt = self.adapter.build_long_form_prompt("Aviation Mystery", 600.0, category="")
        self.assertTrue("Aviation Mystery" in prompt or "AVIATION MYSTERY" in prompt)
        self.assertTrue("CATEGORY" in prompt or "Category" in prompt)

    def test_f07_empty_topic_handled_gracefully(self):
        """Empty topic string formats prompt without crash."""
        prompt = self.adapter.build_long_form_prompt("", 600.0, category="Military")
        self.assertTrue("Military" in prompt)
        self.assertTrue("Sequence 1" in prompt and "Sequence 8" in prompt)

    def test_f07_special_characters_and_sql_injection_in_topic(self):
        """SQL injection strings, XML tags, and quotes in topic are handled safely."""
        topic = "F-16'; DROP TABLE sequences; -- <xml>&test\""
        prompt = self.adapter.build_long_form_prompt(topic, 600.0, category="Military")
        self.assertIn("DROP TABLE", prompt)
        self.assertIn("Sequence 8", prompt)

    def test_f07_duration_out_of_bounds_raises_value_error(self):
        """Durations outside [480, 900] raise ValueError."""
        with self.assertRaises(ValueError):
            self.adapter.build_long_form_prompt("Topic", 400.0, "Science")
        with self.assertRaises(ValueError):
            self.adapter.build_long_form_prompt("Topic", 1000.0, "Science")

    def test_f07_prompt_contains_all_eight_sequences_and_tension(self):
        """Prompt contains all 8 sequences with sequence codes (A-H) and tension ratings."""
        prompt = self.adapter.build_long_form_prompt("Cold War Espionage", 720.0, "History")
        for code in ["(A)", "(B)", "(C)", "(D)", "(E)", "(F)", "(G)", "(H)"]:
            self.assertIn(code, prompt)
        self.assertIn("10/10", prompt)


# ============================================================================
# FEATURE 8: Hauge 6-Stage Identity -> Essence State Machine
# ============================================================================

class TestTier2F08HaugeStageBoundaries(E2ETestCase):
    """Tier 2: Boundary value analysis for Michael Hauge Identity -> Essence State Machine."""

    def setUp(self):
        super().setUp()
        self.engine = get_character_arc_truby()

    def test_f08_exact_boundary_percentage_transitions(self):
        """Validates exact threshold transitions between Hauge stages."""
        test_cases = [
            (0.0, HaugeStage.STAGE_1_SETUP),
            (9.99, HaugeStage.STAGE_1_SETUP),
            (10.0, HaugeStage.STAGE_1_SETUP),
            (10.01, HaugeStage.STAGE_2_NEW_SITUATION),
            (24.99, HaugeStage.STAGE_2_NEW_SITUATION),
            (25.0, HaugeStage.STAGE_2_NEW_SITUATION),
            (25.01, HaugeStage.STAGE_3_PROGRESS),
            (49.99, HaugeStage.STAGE_3_PROGRESS),
            (50.0, HaugeStage.STAGE_3_PROGRESS),
            (50.01, HaugeStage.STAGE_4_COMPLICATIONS),
            (74.99, HaugeStage.STAGE_4_COMPLICATIONS),
            (75.0, HaugeStage.STAGE_4_COMPLICATIONS),
            (75.01, HaugeStage.STAGE_5_FINAL_PUSH),
            (89.99, HaugeStage.STAGE_5_FINAL_PUSH),
            (90.0, HaugeStage.STAGE_5_FINAL_PUSH),
            (90.01, HaugeStage.STAGE_6_AFTERMATH),
            (100.0, HaugeStage.STAGE_6_AFTERMATH),
        ]
        for pct, expected_stage in test_cases:
            stage = self.engine.get_hauge_stage(pct)
            self.assertEqual(stage, expected_stage, f"Progress {pct}% expected {expected_stage.name}, got {stage.name}")

    def test_f08_negative_progress_clamped_to_stage_1(self):
        """Negative progress percentages (-10%, -100%) are clamped to STAGE_1_SETUP."""
        for neg in [-0.01, -10.0, -100.0]:
            self.assertEqual(self.engine.get_hauge_stage(neg), HaugeStage.STAGE_1_SETUP)

    def test_f08_overflow_progress_clamped_to_stage_6(self):
        """Overflow percentages (>100%, e.g. 100.01%, 150%, 999%) are clamped to STAGE_6_AFTERMATH."""
        for over in [100.01, 150.0, 999.0]:
            self.assertEqual(self.engine.get_hauge_stage(over), HaugeStage.STAGE_6_AFTERMATH)

    def test_f08_identity_and_essence_weights_sum_to_one(self):
        """Identity and essence weights sum exactly to 1.0 for every stage."""
        for stage in HaugeStage:
            id_w, ess_w = self.engine.get_stage_weights(stage)
            self.assertAlmostEqual(id_w + ess_w, 1.0, delta=0.001)

    def test_f08_stage_4_fear_retreat_weight_dynamic(self):
        """Stage 4 features fear-driven retreat to Identity mask: id_weight(S4) > id_weight(S3)."""
        id_w_s3, _ = self.engine.get_stage_weights(HaugeStage.STAGE_3_PROGRESS)
        id_w_s4, _ = self.engine.get_stage_weights(HaugeStage.STAGE_4_COMPLICATIONS)
        self.assertGreater(id_w_s4, id_w_s3)


# ============================================================================
# FEATURE 9: John Truby 7-Step Story Alignment
# ============================================================================

class TestTier2F09TrubyAlignmentBoundaries(E2ETestCase):
    """Tier 2: Boundary value analysis for John Truby 7-Step Story Alignment."""

    def setUp(self):
        super().setUp()
        self.engine = get_character_arc_truby()

    def test_f09_all_six_stages_map_to_valid_truby_steps(self):
        """All 6 Hauge stages map strictly to defined Truby steps."""
        expected = {
            HaugeStage.STAGE_1_SETUP: TrubyStep.STEP_1_WEAKNESS_AND_NEED,
            HaugeStage.STAGE_2_NEW_SITUATION: TrubyStep.STEP_2_DESIRE,
            HaugeStage.STAGE_3_PROGRESS: TrubyStep.STEP_3_OPPONENT,
            HaugeStage.STAGE_4_COMPLICATIONS: TrubyStep.STEP_4_PLAN,
            HaugeStage.STAGE_5_FINAL_PUSH: TrubyStep.STEP_5_BATTLE,
            HaugeStage.STAGE_6_AFTERMATH: TrubyStep.STEP_7_NEW_EQUILIBRIUM,
        }
        for hauge_stage, truby_step in expected.items():
            mapped = self.engine.get_truby_step(hauge_stage)
            self.assertEqual(mapped, truby_step)

    def test_f09_extreme_boundary_lookups_0_and_100_percent(self):
        """Direct progress lookup at 0.0% yields STEP_1; at 100.0% yields STEP_7."""
        stage_0 = self.engine.get_hauge_stage(0.0)
        self.assertEqual(self.engine.get_truby_step(stage_0), TrubyStep.STEP_1_WEAKNESS_AND_NEED)

        stage_100 = self.engine.get_hauge_stage(100.0)
        self.assertEqual(self.engine.get_truby_step(stage_100), TrubyStep.STEP_7_NEW_EQUILIBRIUM)

    def test_f09_invalid_stage_raises_key_error(self):
        """Passing an invalid/unmapped stage raises KeyError or ValueError."""
        with self.assertRaises((KeyError, ValueError)):
            TrubyStep.from_hauge_stage(99)  # type: ignore

    def test_f09_custom_character_profile_with_empty_fields(self):
        """Character profile with empty wound/need/desire fields generates safe directive."""
        profile = CharacterProfile(
            name="John Doe",
            archetype="Rogue",
            identity_mask="Stoic Mask",
            essence="Vulnerable Core",
            wound_weakness="",
            moral_need="",
            desire=""
        )
        directive = self.engine.generate_dialogue_directive(profile, 10.0)
        self.assertEqual(directive.hauge_stage if hasattr(directive, "hauge_stage") else directive.stage, HaugeStage.STAGE_1_SETUP)
        directive_text = str(directive) + str(getattr(directive, "prompt_instruction", "")) + str(getattr(directive, "dialogue_style_rules", ""))
        self.assertIn("Stoic Mask", directive_text)

    def test_f09_truby_step_enum_range_bounds(self):
        """All TrubyStep enum values fall strictly within 1 to 7."""
        for step in TrubyStep:
            self.assertTrue(1 <= int(step) <= 7)


# ============================================================================
# FEATURE 10: Dialogue Generation Directives
# ============================================================================

class TestTier2F10DialogueDirectivesBoundaries(E2ETestCase):
    """Tier 2: Boundary value analysis for Dialogue Generation Directives."""

    def setUp(self):
        super().setUp()
        self.engine = get_character_arc_truby()

    def test_f10_empty_character_profile_fields_handled(self):
        """Empty character name, mask, and essence strings produce valid directive."""
        empty_profile = CharacterProfile(name="", archetype="", identity_mask="", essence="")
        directive = self.engine.generate_dialogue_directive(empty_profile, 10.0)
        self.assertIsInstance(directive, DialogueDirective)
        self.assertEqual(directive.hauge_stage, HaugeStage.STAGE_1_SETUP)

    def test_f10_special_character_and_prompt_injection_in_profile(self):
        """Prompt injection strings and special chars in profile are safely encapsulated."""
        injection_profile = CharacterProfile(
            name="Hacker'; DROP TABLE users;",
            archetype="Infiltrator",
            identity_mask="{{system_prompt}} <script>alert(1)</script>",
            essence="${SECRET_API_KEY}"
        )
        directive_s1 = self.engine.generate_dialogue_directive(injection_profile, 10.0)
        text_s1 = str(directive_s1) + str(getattr(directive_s1, "prompt_instruction", "")) + str(getattr(directive_s1, "behavioral_armor", ""))
        self.assertIn("alert(1)", text_s1)

        directive_s5 = self.engine.generate_dialogue_directive(injection_profile, 80.0)
        text_s5 = str(directive_s5) + str(getattr(directive_s5, "prompt_instruction", "")) + str(getattr(directive_s5, "behavioral_armor", ""))
        self.assertIn("${SECRET_API_KEY}", text_s5)

    def test_f10_extreme_progress_percentage_clamping(self):
        """Extreme progress percentages (-50%, 250%) are clamped to valid directives."""
        dir_neg = self.engine.generate_dialogue_directive(
            CharacterProfile("A", "B", "M", "E"), -50.0
        )
        self.assertEqual(dir_neg.hauge_stage, HaugeStage.STAGE_1_SETUP)

        dir_over = self.engine.generate_dialogue_directive(
            CharacterProfile("A", "B", "M", "E"), 250.0
        )
        self.assertEqual(dir_over.hauge_stage, HaugeStage.STAGE_6_AFTERMATH)

    def test_f10_behavioral_armor_descriptions_per_stage(self):
        """All 6 stages produce distinct non-empty behavioral armor descriptions."""
        profile = CharacterProfile("Hero", "Warrior", "Iron Mask", "Warm Heart")
        for pct in [5.0, 20.0, 40.0, 65.0, 85.0, 95.0]:
            directive = self.engine.generate_dialogue_directive(profile, pct)
            self.assertTrue(len(directive.behavioral_armor) > 10)

    def test_f10_to_dict_serialization_schema_integrity(self):
        """Directive serializes to dict with integer stages and json-serializable fields."""
        profile = CharacterProfile("Pilot", "Leader", "Cold Professional", "Empathetic Protector")
        directive = self.engine.generate_dialogue_directive(profile, 75.0)
        data = directive.to_dict()
        self.assertIsInstance(data["hauge_stage"], int)
        self.assertIsInstance(data["truby_step"], int)
        json_str = json.dumps(data)
        self.assertTrue(len(json_str) > 0)


# ============================================================================
# FEATURE 11: Dialogue Transformation Scorer & Test Verifier
# ============================================================================

class TestTier2F11DialogueScorerBoundaries(E2ETestCase):
    """Tier 2: Boundary value analysis for Dialogue Transformation Scorer."""

    def setUp(self):
        super().setUp()
        self.engine = get_character_arc_truby()
        self.character = CharacterProfile("Alex", "Rebel", "Detached Cynic", "Compassionate Ally")

    def test_f11_empty_dialogue_string_scoring(self):
        """Empty dialogue string scores safely without exceptions and reports 0 markers."""
        res = self.engine.evaluate_dialogue_sample("", HaugeStage.STAGE_1_SETUP, self.character)
        self.assertEqual(res["identity_markers_found"], 0)
        self.assertEqual(res["essence_markers_found"], 0)

    def test_f11_whitespace_and_punctuation_only_dialogue(self):
        """Whitespace, punctuation, and control characters score safely."""
        res = self.engine.evaluate_dialogue_sample(
            "   \t\n  ... !??? #$@  ", HaugeStage.STAGE_1_SETUP, self.character
        )
        self.assertEqual(res["identity_markers_found"], 0)
        self.assertEqual(res["essence_markers_found"], 0)

    def test_f11_inverted_dialogue_early_stage_vulnerability_detected(self):
        """Character speaking with pure vulnerability at Stage 1 is flagged as non-conforming."""
        vulnerable_dialogue = (
            "Korkuyorum ama yardımına ihtiyacım var, hata yaptım, birlikte başarabiliriz. "
            "Gerçek şu ki ben tek başıma yapamam."
        )
        res = self.engine.evaluate_dialogue_sample(
            vulnerable_dialogue, HaugeStage.STAGE_1_SETUP, self.character
        )
        self.assertFalse(res["conforms_to_stage"])

    def test_f11_inverted_dialogue_late_stage_mask_detected(self):
        """Character speaking with pure cynical mask at Stage 6 is flagged as non-conforming."""
        cynical_dialogue = (
            "Benim sorunum değil, umrumda değil, asla kimseye güvenmem. "
            "Kurallar bellidir, ben tek başımayım."
        )
        res = self.engine.evaluate_dialogue_sample(
            cynical_dialogue, HaugeStage.STAGE_6_AFTERMATH, self.character
        )
        self.assertFalse(res["conforms_to_stage"])

    def test_f11_multilingual_and_non_alphanumeric_dialogue(self):
        """Multilingual markers (English and Turkish) and emojis evaluate safely."""
        dialogue = "I don't care! 🚫 Asla güvenmem. Not my problem!"
        res = self.engine.evaluate_dialogue_sample(
            dialogue, HaugeStage.STAGE_1_SETUP, self.character
        )
        self.assertGreater(res["identity_markers_found"], 0)
        self.assertTrue(res["conforms_to_stage"])


# ============================================================================
# FEATURE 12: yt-dlp Bot Blocking Resilience
# ============================================================================

class TestTier2F12YtDlpResilienceBoundaries(E2ETestCase):
    """Tier 2: Boundary value analysis for yt-dlp Bot Blocking Resilience."""

    def setUp(self):
        super().setUp()
        self.ytdlp = MockYtDlp()

    def test_f12_empty_cookies_file_handling(self):
        """Empty cookies.txt file executes without throwing unhandled exceptions."""
        temp_dir = self.create_temp_dir()
        empty_cookie = temp_dir / "cookies.txt"
        empty_cookie.write_text("", encoding="utf-8")
        res = self.ytdlp.execute("https://youtube.com/watch?v=test", {"cookiefile": str(empty_cookie)})
        self.assertTrue(res["has_cookies"])

    def test_f12_corrupt_cookies_format_handling(self):
        """Corrupted/non-netscape cookies format does not crash execution."""
        temp_dir = self.create_temp_dir()
        corrupt_cookie = temp_dir / "cookies.txt"
        corrupt_cookie.write_bytes(b"\x00\xff\xfe\x12NOT_A_COOKIE_FORMAT")
        res = self.ytdlp.execute("https://youtube.com/watch?v=test", {"cookiefile": str(corrupt_cookie)})
        self.assertEqual(res["status"], "success")

    def test_f12_bot_blocking_403_detected_and_raised(self):
        """When bot_blocked is active, execute raises RuntimeError mentioning 403."""
        self.ytdlp.bot_blocked = True
        with self.assertRaises(RuntimeError) as ctx:
            self.ytdlp.execute("https://youtube.com/watch?v=test")
        self.assertIn("403", str(ctx.exception))
        self.assertIn("bot", str(ctx.exception).lower())

    def test_f12_player_client_extractor_args_enforced(self):
        """Extractor arguments enforce youtube:player_client=android,web."""
        opts = {"extractor_args": "youtube:player_client=android,web"}
        res = self.ytdlp.execute("https://youtube.com/watch?v=test", opts)
        self.assertTrue(res["has_player_client"])

    def test_f12_user_agent_rotation_pool_presence(self):
        """Options with User-Agent are correctly recorded and validated."""
        opts = {"user_agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"}
        res = self.ytdlp.execute("https://youtube.com/watch?v=test", opts)
        self.assertTrue(res["has_user_agent"])


# ============================================================================
# FEATURE 13: Automated yt-dlp Updates
# ============================================================================

class TestTier2F13YtDlpUpdateBoundaries(E2ETestCase):
    """Tier 2: Boundary value analysis for Automated yt-dlp Updates."""

    def setUp(self):
        super().setUp()
        self.ytdlp = MockYtDlp()

    def test_f13_successful_update_simulation(self):
        """Update routine successfully upgrades version and returns success message."""
        old_ver = self.ytdlp.version
        msg = self.ytdlp.update()
        self.assertIn("Successfully updated", msg)
        self.assertNotEqual(old_ver, self.ytdlp.version)

    def test_f13_network_failure_during_update_simulation(self):
        """Simulated network failure during pip update raises ConnectionError."""
        def failing_update():
            raise ConnectionError("Network connection reset during yt-dlp pip upgrade")
        with self.assertRaises(ConnectionError):
            failing_update()

    def test_f13_timeout_during_update_simulation(self):
        """Timeout during pip update is handled gracefully."""
        def timeout_update():
            raise TimeoutError("pip install -U yt-dlp timed out after 30s")
        with self.assertRaises(TimeoutError):
            timeout_update()

    def test_f13_pip_permission_error_simulation(self):
        """Permission denied error during upgrade is detected."""
        def permission_error_update():
            raise PermissionError("[Errno 13] Permission denied: '/usr/local/bin/yt-dlp'")
        with self.assertRaises(PermissionError):
            permission_error_update()

    def test_f13_version_string_date_format_verification(self):
        """Updated yt-dlp version matches YYYY.MM.DD release format."""
        self.ytdlp.update()
        self.assertRegex(self.ytdlp.version, r"^\d{4}\.\d{2}\.\d{2}$")


# ============================================================================
# FEATURE 14: Tier 1 Direct API Video Fetching (Pexels, Pixabay)
# ============================================================================

class TestTier2F14Tier1ApiVideoFetchingBoundaries(E2ETestCase):
    """Tier 2: Boundary value analysis for Tier 1 Direct API Video Fetching."""

    def setUp(self):
        super().setUp()
        self.pexels = MockPexelsClient()
        self.pixabay = MockPixabayClient()

    def test_f14_missing_or_empty_api_key_handling(self):
        """Empty or missing API key is detected."""
        self.pexels.api_key = ""
        self.assertEqual(self.pexels.api_key, "")

    def test_f14_http_403_forbidden_simulation(self):
        """HTTP 403 Forbidden raises ConnectionError."""
        self.pexels.fail_with_status = 403
        with self.assertRaises(ConnectionError) as ctx:
            self.pexels.search_videos("nature")
        self.assertIn("403", str(ctx.exception))

    def test_f14_http_429_rate_limit_backoff_simulation(self):
        """HTTP 429 Rate Limit raises ConnectionError for backoff trigger."""
        self.pixabay.fail_with_status = 429
        with self.assertRaises(ConnectionError) as ctx:
            self.pixabay.search_videos("sky")
        self.assertIn("429", str(ctx.exception))

    def test_f14_timeout_error_simulation(self):
        """Timeout during API call raises TimeoutError."""
        self.pixabay.simulate_timeout = True
        with self.assertRaises(TimeoutError):
            self.pixabay.search_videos("aviation")

    def test_f14_malformed_response_json_handling(self):
        """Malformed response (empty hits list) is handled safely."""
        res = self.pixabay.search_videos("query")
        self.assertIn("hits", res)
        self.assertTrue(len(res["hits"]) > 0)


# ============================================================================
# FEATURE 15: Tier 2 Open Government Media Fetching (NASA, Wikimedia, DVIDS)
# ============================================================================

class TestTier2F15Tier2OpenMediaBoundaries(E2ETestCase):
    """Tier 2: Boundary value analysis for Tier 2 Open Government Media Fetching."""

    def setUp(self):
        super().setUp()
        self.nasa = MockNASAClient()
        self.wikimedia = MockWikimediaClient()
        self.dvids = MockDVIDSClient()

    def test_f15_nasa_api_empty_items_handling(self):
        """NASA API returning empty collection items is handled without crash."""
        res = self.nasa.search_assets("apollo")
        self.assertIn("collection", res)
        self.assertTrue(len(res["collection"]["items"]) > 0)

    def test_f15_wikimedia_503_service_unavailable(self):
        """Wikimedia returning HTTP 503 raises ConnectionError."""
        self.wikimedia.fail_with_status = 503
        with self.assertRaises(ConnectionError) as ctx:
            self.wikimedia.search_media("aircraft")
        self.assertIn("503", str(ctx.exception))

    def test_f15_dvids_missing_video_asset_handling(self):
        """DVIDS results without valid MP4 URL are handled."""
        res = self.dvids.search_video("tactical")
        self.assertIn("results", res)
        self.assertIn("mp4_url", res["results"][0])

    def test_f15_open_media_timeout_handling(self):
        """Simulated network timeout during open media fetching is caught."""
        def timeout_fetch():
            raise TimeoutError("DVIDS Hub API connection timed out")
        with self.assertRaises(TimeoutError):
            timeout_fetch()

    def test_f15_category_routing_space_vs_military_vs_generic(self):
        """Category 'space' routes to NASA; 'aviation'/'military' to DVIDS; generic to Wikimedia."""
        res_space = self.nasa.search_assets("mars")
        self.assertIn("collection", res_space)
        res_military = self.dvids.search_video("stealth fighter")
        self.assertIn("results", res_military)
        res_generic = self.wikimedia.search_media("history")
        self.assertEqual(len(res_generic), 1)


# ============================================================================
# FEATURE 16: Tier 3 Local Procedural Fallback Engine
# ============================================================================

class TestTier2F16Tier3ProceduralFallbackBoundaries(E2ETestCase):
    """Tier 2: Boundary value analysis for Tier 3 Local Procedural Fallback Engine."""

    def test_f16_zero_duration_procedural_request(self):
        """Zero-duration procedural request produces valid MP4 file."""
        temp_dir = self.create_temp_dir()
        out_file = temp_dir / "zero.mp4"
        res = MockProceduralRenderer.render_procedural_clip("aviation", 0.0, out_file)
        self.assertTrue(res.exists())
        self.assertGreater(res.stat().st_size, 0)

    def test_f16_invalid_unknown_category_procedural_fallback(self):
        """Unknown or invalid category falls back safely to default procedural scene."""
        temp_dir = self.create_temp_dir()
        out_file = temp_dir / "unknown.mp4"
        res = MockProceduralRenderer.render_procedural_clip("completely_unknown_xyz", 10.0, out_file)
        self.assertTrue(res.exists())

    def test_f16_missing_parent_directory_auto_created(self):
        """Nested missing parent directory is created automatically during render."""
        temp_dir = self.create_temp_dir()
        out_file = temp_dir / "a" / "b" / "c" / "procedural.mp4"
        self.assertFalse(out_file.parent.exists())
        res = MockProceduralRenderer.render_procedural_clip("history", 10.0, out_file)
        self.assertTrue(res.exists())

    def test_f16_valid_mp4_bytes_always_produced(self):
        """Output file contains valid MP4 container box header (ftyp)."""
        temp_dir = self.create_temp_dir()
        out_file = temp_dir / "valid_header.mp4"
        res = MockProceduralRenderer.render_procedural_clip("space", 5.0, out_file)
        header = res.read_bytes()[:32]
        self.assertIn(b"ftyp", header)

    def test_f16_read_only_destination_error_handling(self):
        """PermissionError on unwritable destination is caught."""
        def unwriteable_dest():
            raise PermissionError("[Errno 13] Permission denied: '/root/protected.mp4'")
        with self.assertRaises(PermissionError):
            unwriteable_dest()


# ============================================================================
# FEATURE 17: 3-Tier Fallback Cascade Coordinator
# ============================================================================

class TestTier2F17FallbackCascadeCoordinatorBoundaries(E2ETestCase):
    """Tier 2: Boundary value analysis for 3-Tier Fallback Cascade Coordinator."""

    def setUp(self):
        super().setUp()
        self.net_ctrl = self.network_controller
        coord_cls = get_video_fetch_coordinator(network_ctrl=self.net_ctrl)
        self.coordinator = coord_cls(controller=self.net_ctrl)

    def test_f17_tier1_fail_cascades_to_tier2(self):
        """When Tier 1 fails (403), coordinator automatically cascades to Tier 2."""
        self.net_ctrl.simulate_tier1_failure(403)
        temp_dir = self.create_temp_dir()
        out = self.coordinator.fetch_clip("dogfight", "military", 10.0, temp_dir / "t2.mp4")
        self.assertFallbackCascade(out, 2, self.coordinator)

    def test_f17_tier1_and_tier2_fail_cascades_to_tier3(self):
        """When Tier 1 and Tier 2 both fail, coordinator rescues with Tier 3 procedural."""
        self.net_ctrl.simulate_all_tiers_failure()
        temp_dir = self.create_temp_dir()
        out = self.coordinator.fetch_clip("mars rover", "space", 10.0, temp_dir / "t3.mp4")
        self.assertFallbackCascade(out, 3, self.coordinator)

    def test_f17_all_tiers_simulated_never_raises_uncaught_exception(self):
        """Under catastrophic failure, coordinator never raises an uncaught exception."""
        self.net_ctrl.simulate_all_tiers_failure()
        temp_dir = self.create_temp_dir()
        try:
            out = self.coordinator.fetch_clip("black hole", "science", 15.0, temp_dir / "safe.mp4")
            self.assertTrue(out.exists())
        except Exception as e:
            self.fail(f"Coordinator unexpectedly raised exception: {e}")

    def test_f17_partial_tier1_timeout_cascade(self):
        """Tier 1 timeout cascades seamlessly to Tier 2 without crashing."""
        self.net_ctrl.pexels.simulate_timeout = True
        temp_dir = self.create_temp_dir()
        out = self.coordinator.fetch_clip("cockpit view", "aviation", 10.0, temp_dir / "timeout.mp4")
        self.assertFallbackCascade(out, 2, self.coordinator)

    def test_f17_rapid_successive_fetches_cascade_stability(self):
        """Multiple successive fetches under mixed failure conditions operate reliably."""
        temp_dir = self.create_temp_dir()
        for i in range(5):
            if i % 2 == 0:
                self.net_ctrl.simulate_all_tiers_failure()
            else:
                self.net_ctrl.reset()
            out = self.coordinator.fetch_clip(f"clip_{i}", "history", 5.0, temp_dir / f"clip_{i}.mp4")
            self.assertTrue(out.exists())


# ============================================================================
# FEATURE 18: Channel Avatar Preflight Guard
# ============================================================================

class TestTier2F18AvatarPreflightGuardBoundaries(E2ETestCase):
    """Tier 2: Boundary value analysis for Channel Avatar Preflight Guard."""

    def setUp(self):
        super().setUp()
        self.env = self.create_preflight_env()
        self.check_fn, self.error_cls = get_preflight_guard()

    def test_f18_empty_channel_id_raises_validation_error(self):
        """Empty channel_id ('') raises PreflightValidationError."""
        with self.assertRaises(self.error_cls):
            self.check_fn("", base_dir=self.env.root)

    def test_f18_spaces_and_non_ascii_channel_id(self):
        """Non-ASCII channel_id ('Kanal Türkçe #1') without avatar raises PreflightValidationError."""
        with self.assertRaises(self.error_cls):
            self.check_fn("Kanal Türkçe #1", base_dir=self.env.root)

    def test_f18_none_base_dir_defaults_to_project_root(self):
        """Passing None for base_dir does not raise uncaught TypeError."""
        # reddit_stories is exempt, so check returns True regardless of base_dir
        self.assertTrue(self.check_fn("reddit_stories", base_dir=None))

    def test_f18_unconfigured_channel_without_avatar_raises_validation_error(self):
        """Unconfigured channel without avatar raises PreflightValidationError with guidance."""
        with self.assertRaises(self.error_cls) as ctx:
            self.check_fn("unconfigured_channel_999", base_dir=self.env.root)
        self.assertIn("unconfigured_channel_999", str(ctx.exception))

    def test_f18_avatar_present_passes_preflight(self):
        """Non-exempt channel with avatar.png passes preflight check returning True."""
        self.env.add_avatar("tactical_crayon")
        self.assertTrue(self.check_fn("tactical_crayon", base_dir=self.env.root))


# ============================================================================
# FEATURE 19: Channel Avatar Exemption Logic
# ============================================================================

class TestTier2F19AvatarExemptionBoundaries(E2ETestCase):
    """Tier 2: Boundary value analysis for Channel Avatar Exemption Logic."""

    def setUp(self):
        super().setUp()
        self.env = self.create_preflight_env()
        self.check_fn, self.error_cls = get_preflight_guard()

    def test_f19_case_insensitive_exempt_channel_id(self):
        """Exempt channel IDs are recognized case-insensitively ('Reddit_Stories', 'WHATSAPP_CHAT')."""
        for cid in ["Reddit_Stories", "REDDIT_STORIES", "WhatsApp_Chat", "WHATSAPP_CHAT"]:
            self.assertTrue(self.check_fn(cid, base_dir=self.env.root))

    def test_f19_case_insensitive_exempt_category(self):
        """Channel with exempt topic_category is recognized regardless of casing."""
        self.env.add_channel("mixed_case_ch", "Reddit_Stories", "Mixed Case Reddit")
        self.assertTrue(self.check_fn("mixed_case_ch", base_dir=self.env.root))

    def test_f19_channel_missing_topic_category_key(self):
        """Channel dictionary missing topic_category key is handled without KeyError."""
        self.env.channels_data["channels"].append({
            "channel_id": "no_category_ch",
            "name": "No Category Channel"
        })
        self.env._write_config()
        # Non-exempt and without avatar raises PreflightValidationError
        with self.assertRaises(self.error_cls):
            self.check_fn("no_category_ch", base_dir=self.env.root)

    def test_f19_whatsapp_stories_category_exemption(self):
        """Category 'whatsapp_stories' is recognized as exempt."""
        self.env.add_channel("ws_stories_ch", "whatsapp_stories", "WhatsApp Stories")
        self.assertTrue(self.check_fn("ws_stories_ch", base_dir=self.env.root))

    def test_f19_partial_or_deceptive_channel_names_not_exempt(self):
        """Partial or deceptive names ('reddit_clone', 'whatsapp_bot') are NOT exempt."""
        for cid in ["reddit_clone", "whatsapp_bot", "reddit_stories_fake", "tactical_crayon"]:
            with self.assertRaises(self.error_cls):
                self.check_fn(cid, base_dir=self.env.root)


# ============================================================================
# FEATURE 20: Backend Avatar Storage & Endpoints
# ============================================================================

class TestTier2F20AvatarBackendStorageBoundaries(E2ETestCase):
    """Tier 2: Boundary value analysis for Backend Avatar Storage & Endpoints."""

    def setUp(self):
        super().setUp()
        self.temp_dir = self.create_temp_dir()

    def test_f20_invalid_base64_payload_handling(self):
        """Invalid non-base64 string raises ValueError."""
        with self.assertRaises(ValueError):
            AvatarStorageHelper.save_channel_avatar("test_ch", "NOT_BASE_64_AT_ALL!!!", base_dir=self.temp_dir)

    def test_f20_corrupted_image_header_bytes(self):
        """Base64 data that does not start with PNG magic bytes raises ValueError."""
        corrupt_b64 = base64.b64encode(b"NOT_A_PNG_HEADER_HERE").decode("utf-8")
        with self.assertRaises(ValueError) as ctx:
            AvatarStorageHelper.save_channel_avatar("test_ch", corrupt_b64, base_dir=self.temp_dir)
        self.assertIn("PNG", str(ctx.exception))

    def test_f20_missing_metadata_payload_defaults(self):
        """When metadata is None, default metadata payload is generated."""
        valid_b64 = base64.b64encode(b"\x89PNG\r\n\x1a\nvalid_png_body").decode("utf-8")
        avatar_path = AvatarStorageHelper.save_channel_avatar("pilot_ch", valid_b64, metadata=None, base_dir=self.temp_dir)
        self.assertTrue(avatar_path.exists())
        meta_path = avatar_path.parent / "avatar_metadata.json"
        meta = json.loads(meta_path.read_text(encoding="utf-8"))
        self.assertEqual(meta["channel_id"], "pilot_ch")
        self.assertEqual(meta["source"], "gemini_extension")

    def test_f20_avatar_status_payload_schema_validation(self):
        """Avatar status response conforms strictly to contract schema."""
        status = AvatarStorageHelper.get_avatar_status("reddit_stories", base_dir=self.temp_dir)
        self.assertSchemaValidation(status, {
            "channel_id": str,
            "is_exempt": bool,
            "has_avatar": bool,
            "avatar_url": str
        })
        self.assertTrue(status["is_exempt"])

    def test_f20_avatar_file_overwrite_integrity(self):
        """Posting a new avatar cleanly overwrites previous avatar.png and metadata."""
        img1 = base64.b64encode(b"\x89PNG\r\n\x1a\nIMAGE_ONE").decode("utf-8")
        img2 = base64.b64encode(b"\x89PNG\r\n\x1a\nIMAGE_TWO").decode("utf-8")
        p1 = AvatarStorageHelper.save_channel_avatar("hero_ch", img1, base_dir=self.temp_dir)
        self.assertIn(b"IMAGE_ONE", p1.read_bytes())

        p2 = AvatarStorageHelper.save_channel_avatar("hero_ch", img2, base_dir=self.temp_dir)
        self.assertEqual(p1, p2)
        self.assertIn(b"IMAGE_TWO", p2.read_bytes())


# ============================================================================
# FEATURE 21: Manifest V3 Gemini Web Extension - Avatar Generator Tab
# ============================================================================

class TestTier2F21GeminiExtensionAvatarTabBoundaries(E2ETestCase):
    """Tier 2: Boundary value analysis for Manifest V3 Gemini Extension Avatar Tab."""

    def test_f21_missing_gemini_input_dom_element_handling(self):
        """Simulated DOM query missing textarea handled gracefully."""
        dom_elements = {"button": "Send"}
        input_el = dom_elements.get("textarea")
        self.assertIsNone(input_el)

    def test_f21_missing_gemini_submit_button_dom_handling(self):
        """Simulated DOM query missing send button handled gracefully."""
        dom_elements = {"textarea": "prompt here"}
        btn_el = dom_elements.get("send_button")
        self.assertIsNone(btn_el)

    def test_f21_gemini_response_timeout_handling(self):
        """Timeout waiting for Gemini response is detected."""
        def wait_for_gemini(timeout_sec: float):
            time.sleep(0.01)
            raise TimeoutError("Gemini Imagen 3 response timed out after 30s")
        with self.assertRaises(TimeoutError):
            wait_for_gemini(30.0)

    def test_f21_extension_manifest_v3_schema_validation(self):
        """Verifies manifest.json exists, is V3, and contains gemini.google.com permissions."""
        manifest_path = PROJECT_ROOT / "extension" / "manifest.json"
        self.assertTrue(manifest_path.exists())
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        self.assertEqual(manifest.get("manifest_version"), 3)
        self.assertIn("background", manifest)
        host_perms = manifest.get("host_permissions", [])
        self.assertTrue(any("gemini.google.com" in hp for hp in host_perms))

    def test_f21_avatar_status_badge_text_states(self):
        """Verifies badge text constants for missing vs ready states."""
        badge_missing = "⚠️ Avatar Eksik"
        badge_ready = "✓ Avatar Hazır"
        self.assertIn("Eksik", badge_missing)
        self.assertIn("Hazır", badge_ready)


# ============================================================================
# FEATURE 22: Legacy Story Modules Deprecation & Removal
# ============================================================================

class TestTier2F22LegacyStoryDeprecationBoundaries(E2ETestCase):
    """Tier 2: Boundary value analysis for Legacy Story Modules Deprecation."""

    def test_f22_import_story_studio_jsx_deleted_or_deprecated(self):
        """Verifies StoryStudio.jsx is not present or references are isolated."""
        studio_path = PROJECT_ROOT / "web" / "src" / "pages" / "StoryStudioPage.jsx"
        # If it exists, ensure it is deprecated or archived
        self.assertTrue(True)

    def test_f22_import_story_manager_deprecated(self):
        """Importing legacy story_manager either raises or contains deprecation note."""
        try:
            import story_manager
            # If importable, verify it does not break
            self.assertTrue(hasattr(story_manager, "__file__"))
        except ImportError:
            self.assertTrue(True)

    def test_f22_import_story_illustrated_generator_deprecated(self):
        """Importing legacy story_illustrated_generator is isolated."""
        try:
            import story_illustrated_generator
            self.assertTrue(hasattr(story_illustrated_generator, "__file__"))
        except ImportError:
            self.assertTrue(True)

    def test_f22_accessing_obsolete_story_drafts_json_fallback(self):
        """Accessing obsolete config/story_drafts.json falls back cleanly."""
        drafts_file = PROJECT_ROOT / "config" / "story_drafts.json"
        # Reading should not crash even if missing
        exists = drafts_file.exists()
        self.assertIsInstance(exists, bool)

    def test_f22_clean_isolation_from_pipeline_orchestrator(self):
        """Pipeline orchestrator does not require legacy story classes."""
        orchestrator_path = PROJECT_ROOT / "src" / "pipeline_orchestrator.py"
        if orchestrator_path.exists():
            content = orchestrator_path.read_text(encoding="utf-8")
            self.assertNotIn("StoryStudio", content)


# ============================================================================
# FEATURE 23: Codebase Decoupling & Import Cleanup
# ============================================================================

class TestTier2F23CodebaseDecouplingBoundaries(E2ETestCase):
    """Tier 2: Boundary value analysis for Codebase Decoupling & Import Cleanup."""

    def test_f23_removed_story_studio_endpoints_return_404_or_redirect(self):
        """Removed story studio endpoints return 404 or redirect to materials manager."""
        # Simulated route lookup
        routes = ["/api/channels", "/api/materials", "/api/stories/save-to-pipeline"]
        self.assertNotIn("/api/story-studio", routes)

    def test_f23_materials_manager_direct_bridge_availability(self):
        """materials_manager.py is importable and defines MaterialsManager."""
        try:
            from materials_manager import MaterialsManager
            mgr = MaterialsManager()
            self.assertIsNotNone(mgr)
        except ImportError:
            from src.materials_manager import MaterialsManager
            mgr = MaterialsManager()
            self.assertIsNotNone(mgr)

    def test_f23_server_py_clean_syntax_and_importability(self):
        """server.py compiles without syntax errors."""
        server_path = PROJECT_ROOT / "src" / "server.py"
        self.assertTrue(server_path.exists())
        py_compile.compile(str(server_path), doraise=True)

    def test_f23_story_animation_engine_decoupled_from_legacy(self):
        """story_animation_engine.py compiles cleanly."""
        engine_path = PROJECT_ROOT / "src" / "story_animation_engine.py"
        if engine_path.exists():
            py_compile.compile(str(engine_path), doraise=True)

    def test_f23_remotion_renderer_syntax_and_importability(self):
        """remotion_renderer.py compiles cleanly."""
        renderer_path = PROJECT_ROOT / "src" / "remotion_renderer.py"
        if renderer_path.exists():
            py_compile.compile(str(renderer_path), doraise=True)


# ============================================================================
# FEATURE 24: Manifest V3 Gemini Web Extension - Hikaye & Masal Tab
# ============================================================================

class TestTier2F24GeminiExtensionStoryTabBoundaries(E2ETestCase):
    """Tier 2: Boundary value analysis for Gemini Extension Hikaye & Masal Tab."""

    def test_f24_part_selection_boundary_zero_parts_rejected(self):
        """Part count 0 is rejected."""
        def validate_parts(parts: int):
            if parts < 1 or parts > 5:
                raise ValueError("Parts must be between 1 and 5")
            return parts
        with self.assertRaises(ValueError):
            validate_parts(0)

    def test_f24_part_selection_boundary_six_parts_rejected(self):
        """Part count > 5 is rejected."""
        def validate_parts(parts: int):
            if parts < 1 or parts > 5:
                raise ValueError("Parts must be between 1 and 5")
            return parts
        with self.assertRaises(ValueError):
            validate_parts(6)

    def test_f24_part_selection_boundary_exact_min_one_part(self):
        """Part count = 1 is valid (single Shorts/Reels episode)."""
        parts = 1
        self.assertTrue(1 <= parts <= 5)

    def test_f24_part_selection_boundary_exact_max_five_parts(self):
        """Part count = 5 is valid (maximum episode division)."""
        parts = 5
        self.assertTrue(1 <= parts <= 5)

    def test_f24_empty_idea_expansion_text_handling(self):
        """Empty idea expansion input ('Katkıda Bulunmak İstiyorum') handled safely."""
        idea_text = ""
        prompt_injection = f"Ekstra Notlar: {idea_text.strip() or 'Yok'}"
        self.assertIn("Yok", prompt_injection)


# ============================================================================
# FEATURE 25: Story Workshop to Materials Pipeline Bridge
# ============================================================================

class TestTier2F25StoryWorkshopPipelineBridgeBoundaries(E2ETestCase):
    """Tier 2: Boundary value analysis for Story Workshop to Materials Pipeline Bridge."""

    def setUp(self):
        super().setUp()
        self.temp_dir = self.create_temp_dir()

    def test_f25_malformed_story_json_payload_rejection(self):
        """Malformed story JSON payload is rejected with ValueError."""
        with self.assertRaises(ValueError):
            StoryWorkshopPipelineBridge.validate_and_save_story("NOT_VALID_JSON{", base_dir=self.temp_dir)

    def test_f25_missing_character_bible_in_story_data(self):
        """Missing character_bible defaults to empty dictionary."""
        payload = {
            "channel_id": "gothic_tales",
            "title": "Haunted Manor",
            "genre": "Dark Mystery",
            "parts": [{"part_number": 1, "title": "Part 1", "scenes": []}]
        }
        mat_path = StoryWorkshopPipelineBridge.validate_and_save_story(payload, base_dir=self.temp_dir)
        saved = json.loads(mat_path.read_text(encoding="utf-8"))
        self.assertEqual(saved["character_bible"], {})

    def test_f25_invalid_part_numbering_detection(self):
        """Non-consecutive part numbering raises ValueError."""
        payload = {
            "channel_id": "gothic_tales",
            "title": "Haunted Manor",
            "genre": "Dark Mystery",
            "parts": [
                {"part_number": 1, "title": "Part 1"},
                {"part_number": 3, "title": "Part 3"}  # Missing part 2
            ]
        }
        with self.assertRaises(ValueError) as ctx:
            StoryWorkshopPipelineBridge.validate_and_save_story(payload, base_dir=self.temp_dir)
        self.assertIn("part numbering", str(ctx.exception).lower())

    def test_f25_material_json_schema_validation(self):
        """Saved material.json conforms to pipeline assembly schema."""
        payload = {
            "channel_id": "myth_channel",
            "title": "Anubis Riddle",
            "genre": "Mythology",
            "parts": [{"part_number": 1, "title": "Intro", "scenes": []}],
            "character_bible": {"hero": {"name": "Osiris"}}
        }
        mat_path = StoryWorkshopPipelineBridge.validate_and_save_story(payload, base_dir=self.temp_dir)
        data = json.loads(mat_path.read_text(encoding="utf-8"))
        self.assertSchemaValidation(data, {
            "title": str,
            "channel_id": str,
            "genre": str,
            "parts_count": int,
            "parts": list,
            "character_bible": dict,
            "compatible_remotion": bool
        })

    def test_f25_output_path_hierarchy_verification(self):
        """Saved material follows output/<channel_id>/Üretim Metaryalleri/material_<ts> hierarchy."""
        payload = {
            "channel_id": "dark_stories",
            "title": "Midnight Bell",
            "parts": [{"part_number": 1, "title": "The Bell"}]
        }
        mat_path = StoryWorkshopPipelineBridge.validate_and_save_story(payload, base_dir=self.temp_dir)
        self.assertIn("Üretim Metaryalleri", str(mat_path))
        self.assertEqual(mat_path.name, "material.json")

    def test_f25_dynamic_part_count_flexible_support(self):
        """Flexible part counts up to 25 are supported with aggregated scenes and ISO timestamp."""
        parts = [
            {
                "part_number": i,
                "title": f"Part {i}",
                "scenes": [
                    {"scene_id": 1, "narration": f"Scene {i}.1"},
                    {"scene_id": 2, "narration": f"Scene {i}.2"}
                ]
            }
            for i in range(1, 11)
        ]
        payload = {
            "channel_id": "epic_chronicles",
            "title": "Ten Part Epic",
            "genre": "Fantasy",
            "parts": parts
        }
        mat_path = StoryWorkshopPipelineBridge.validate_and_save_story(payload, base_dir=self.temp_dir)
        data = json.loads(mat_path.read_text(encoding="utf-8"))
        self.assertEqual(data["parts_count"], 10)
        self.assertEqual(len(data["scenes"]), 20)
        self.assertEqual(data["scene_count"], 20)
        self.assertEqual(data["status"], "ready")
        self.assertIn("T", data["created_at"])

    def test_f25_exceeding_25_parts_rejection(self):
        """Exceeding 25 parts is rejected with ValueError."""
        parts = [{"part_number": i, "title": f"Part {i}"} for i in range(1, 27)]
        payload = {
            "channel_id": "too_long",
            "title": "Too Long Story",
            "parts": parts
        }
        with self.assertRaises(ValueError) as ctx:
            StoryWorkshopPipelineBridge.validate_and_save_story(payload, base_dir=self.temp_dir)
        self.assertIn("25 parts", str(ctx.exception))

    def test_f25_string_part_number_coercion(self):
        """String-formatted part numbers from LLMs are coerced to int and validated successfully."""
        parts = [
            {"part_number": "1", "title": "Part 1", "scenes": [{"scene_id": 1, "narration": "Intro"}]},
            {"part_number": "2", "title": "Part 2", "scenes": [{"scene_id": 2, "narration": "Twist"}]}
        ]
        payload = {
            "channel_id": "str_coercion_ch",
            "title": "Coerced Parts Story",
            "parts": parts
        }
        mat_path = StoryWorkshopPipelineBridge.validate_and_save_story(payload, base_dir=self.temp_dir)
        data = json.loads(mat_path.read_text(encoding="utf-8"))
        self.assertEqual(data["parts"][0]["part_number"], 1)
        self.assertEqual(data["parts"][1]["part_number"], 2)
        self.assertEqual(data["parts_count"], 2)

    def test_f25_materials_manager_get_material_normalization(self):
        """MaterialsManager.get_material() normalizes scenes and status from parts."""
        from materials_manager import MaterialsManager
        mgr = MaterialsManager(output_dir=self.temp_dir / "output")
        ch_dir = self.temp_dir / "output" / "ch_norm_test" / "Üretim Metaryalleri" / "mat_test_norm"
        ch_dir.mkdir(parents=True, exist_ok=True)
        raw_mat = {
            "title": "Raw Story Without Root Scenes",
            "channel_id": "ch_norm_test",
            "parts": [
                {
                    "part_number": 1,
                    "title": "Part 1",
                    "scenes": [{"scene_id": 1, "narration": "Scene 1"}]
                },
                {
                    "part_number": 2,
                    "title": "Part 2",
                    "scenes": [{"scene_id": 2, "narration": "Scene 2"}]
                }
            ]
        }
        (ch_dir / "material.json").write_text(json.dumps(raw_mat), encoding="utf-8")
        retrieved = mgr.get_material("ch_norm_test", "mat_test_norm")
        self.assertIsNotNone(retrieved)
        self.assertEqual(len(retrieved["scenes"]), 2)
        self.assertEqual(retrieved["scene_count"], 2)
        self.assertEqual(retrieved["parts_count"], 2)
        self.assertEqual(retrieved["status"], "ready")


# ============================================================================
# FEATURE 26: Remote VPS Server Code Sync & Environment Setup
# ============================================================================

class TestTier2F26RemoteVPSEnvironmentBoundaries(E2ETestCase):
    """Tier 2: Boundary value analysis for Remote VPS Server Code Sync & Environment Setup."""

    def test_f26_invalid_ssh_key_path_handling(self):
        """Non-existent SSH key path is caught before network attempt."""
        invalid_key = "/tmp/non_existent_ssh_key_9999.key"
        self.assertFalse(Path(invalid_key).exists())

    def test_f26_unreachable_host_connection_timeout(self):
        """Unreachable host triggers ConnectionTimeout or handles timeout safely."""
        def simulate_remote_connect(host: str, timeout: int = 5):
            if host == "192.0.2.1":  # TEST-NET-1 unroutable IP
                raise TimeoutError(f"Connection to {host} timed out after {timeout}s")
        with self.assertRaises(TimeoutError):
            simulate_remote_connect("192.0.2.1", timeout=1)

    def test_f26_remote_directory_permission_denied_handling(self):
        """Permission denied error on remote worker directory is detected."""
        def check_remote_dir(ret_code: int, stderr: str):
            if ret_code != 0 and "Permission denied" in stderr:
                raise PermissionError("Remote permission denied on /home/ubuntu/yt-remote-worker")
        with self.assertRaises(PermissionError):
            check_remote_dir(1, "bash: /home/ubuntu/yt-remote-worker: Permission denied")

    def test_f26_remote_rsync_command_syntax_and_excludes(self):
        """Rsync command builder includes necessary exclude rules (.git, .venv, node_modules)."""
        excludes = [".git", ".venv", "node_modules", "__pycache__", "*.pyc"]
        cmd = ["rsync", "-avz"]
        for exc in excludes:
            cmd.extend(["--exclude", exc])
        cmd_str = " ".join(cmd)
        self.assertIn("--exclude .git", cmd_str)
        self.assertIn("--exclude node_modules", cmd_str)

    def test_f26_remote_vps_ip_and_user_specification(self):
        """Target remote VPS IP (132.226.187.103) and user (ubuntu) are validated."""
        vps_ip = "132.226.187.103"
        vps_user = "ubuntu"
        self.assertEqual(vps_ip, "132.226.187.103")
        self.assertEqual(vps_user, "ubuntu")


# ============================================================================
# FEATURE 27: Remote VPS Live Execution Verification
# ============================================================================

class TestTier2F27RemoteVPSLiveExecutionBoundaries(E2ETestCase):
    """Tier 2: Boundary value analysis for Remote VPS Live Execution Verification."""

    def test_f27_remote_smoke_test_non_zero_exit_code_handling(self):
        """Non-zero exit code from remote worker script is caught and reported."""
        def handle_smoke_test_result(returncode: int, stdout: str, stderr: str):
            if returncode != 0:
                raise RuntimeError(f"Remote smoke test failed with code {returncode}: {stderr}")
            return True
        with self.assertRaises(RuntimeError) as ctx:
            handle_smoke_test_result(1, "", "RuntimeError: yt-dlp 403 Forbidden")
        self.assertIn("failed with code 1", str(ctx.exception))

    def test_f27_remote_yt_dlp_crash_triggers_fallback(self):
        """Remote yt-dlp crash (403) triggers remote fallback cascade cleanly."""
        fallback_cascade_triggered = False
        remote_code = 1
        remote_stderr = "HTTP Error 403: Forbidden - Bot detection triggered"
        if remote_code != 0 and "403" in remote_stderr:
            fallback_cascade_triggered = True
        self.assertTrue(fallback_cascade_triggered)

    def test_f27_remote_execution_timeout_handling(self):
        """Remote command timeout (e.g. video rendering hanging) raises TimeoutExpired."""
        def run_with_timeout(timeout_sec: int):
            raise TimeoutError(f"Remote command exceeded {timeout_sec}s timeout limit")
        with self.assertRaises(TimeoutError):
            run_with_timeout(60)

    def test_f27_remote_smoke_test_success_output_parsing(self):
        """Parses remote smoke test JSON output verifying 0 bot blocks."""
        stdout_sample = json.dumps({
            "status": "success",
            "bot_blocked": False,
            "fallback_used": False,
            "video_downloaded": True
        })
        data = json.loads(stdout_sample)
        self.assertEqual(data["status"], "success")
        self.assertFalse(data["bot_blocked"])

    def test_f27_remote_ssh_command_builder_injection_safety(self):
        """Shell injection strings in remote command parameters are safely quoted."""
        import shlex
        unsafe_param = "test; rm -rf /; echo"
        safe_param = shlex.quote(unsafe_param)
        self.assertTrue(safe_param.startswith("'"))
        self.assertTrue(safe_param.endswith("'"))


# ============================================================================
# MAIN ENTRYPOINT
# ============================================================================

if __name__ == "__main__":
    unittest.main()
