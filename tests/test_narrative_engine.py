"""
tests/test_narrative_engine.py
==============================
Comprehensive Verification Test Suite for the Hollywood Narrative Engine.
Covers:
1. Blake Snyder Save the Cat (15 Beats, Micro-Clusters, Speech Rates, Prompt Generation, Validation)
2. USC 8-Sequence Approach (8 Sequences, 4 Acts, Retention Tension Curve, Prompts, Validation)
3. Michael Hauge & John Truby Character Arc (6 Stages, Boundary Clamping, Directives, Scoring, Arc Validation)
4. Package Clean Exports & Interface Compliance
"""

import math
from pathlib import Path
import sys
import unittest

PROJECT_ROOT = Path(__file__).resolve().parent.parent
SRC_DIR = PROJECT_ROOT / "src"
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from narrative_engine import (
    ActId,
    BeatTimingSpec,
    CharacterArcTruby,
    CharacterProfile,
    DialogueDirective,
    HaugeStage,
    MicroPhaseCluster,
    SaveTheCatAdapter,
    SaveTheCatBeatType,
    SequenceApproachAdapter,
    SequenceId,
    SequenceSpec,
    ShortMicroPhase,
    StageBoundarySpec,
    TrubyStep,
)


class TestSaveTheCatAdapter(unittest.TestCase):
    def setUp(self):
        self.adapter = SaveTheCatAdapter()

    def test_duration_boundary_exceptions(self):
        # Under minimum (< 15.0)
        with self.assertRaises(ValueError):
            self.adapter.calculate_beat_timings(14.9)
        with self.assertRaises(ValueError):
            self.adapter.calculate_micro_clusters(14.9)

        # Over maximum (> 60.0)
        with self.assertRaises(ValueError):
            self.adapter.calculate_beat_timings(60.1)
        with self.assertRaises(ValueError):
            self.adapter.calculate_micro_clusters(60.1)

        # Non-finite values
        with self.assertRaises(ValueError):
            self.adapter.calculate_beat_timings(float("nan"))
        with self.assertRaises(ValueError):
            self.adapter.calculate_beat_timings(float("inf"))

    def test_timing_monotonicity_and_sum(self):
        for duration in [15.0, 25.0, 30.0, 45.0, 50.0, 60.0]:
            beats = self.adapter.calculate_beat_timings(duration, language="tr")
            self.assertEqual(len(beats), 15)
            self.assertEqual(beats[0].start_sec, 0.0)
            self.assertAlmostEqual(beats[-1].end_sec, duration, places=3)
            total_dur = sum(b.duration_sec for b in beats)
            self.assertAlmostEqual(total_dur, duration, places=3)

            for i in range(1, 15):
                self.assertAlmostEqual(beats[i].start_sec, beats[i - 1].end_sec, places=3)
                self.assertGreater(beats[i].duration_sec, 0.0)

    def test_micro_phase_clusters(self):
        for duration in [15.0, 30.0, 50.0, 60.0]:
            clusters = self.adapter.calculate_micro_clusters(duration, language="tr")
            self.assertEqual(len(clusters), 6)
            self.assertEqual(clusters[0].phase, ShortMicroPhase.VISUAL_HOOK)
            self.assertEqual(clusters[1].phase, ShortMicroPhase.CATALYST)
            self.assertEqual(clusters[2].phase, ShortMicroPhase.DEBATE_AND_FUN)
            self.assertEqual(clusters[3].phase, ShortMicroPhase.MIDPOINT_TWIST)
            self.assertEqual(clusters[4].phase, ShortMicroPhase.CRISIS_PEAK)
            self.assertEqual(clusters[5].phase, ShortMicroPhase.CATHARSIS)

            self.assertEqual(clusters[0].constituent_beats, [1, 2])
            self.assertEqual(clusters[1].constituent_beats, [3, 4])
            self.assertEqual(clusters[2].constituent_beats, [5, 6, 7, 8])
            self.assertEqual(clusters[3].constituent_beats, [9])
            self.assertEqual(clusters[4].constituent_beats, [10, 11, 12])
            self.assertEqual(clusters[5].constituent_beats, [13, 14, 15])

            self.assertEqual(clusters[0].start_sec, 0.0)
            self.assertAlmostEqual(clusters[-1].end_sec, duration, places=3)
            self.assertAlmostEqual(sum(c.duration_sec for c in clusters), duration, places=3)

    def test_speech_rate_word_budgets(self):
        self.assertEqual(self.adapter.get_speech_rate("tr"), 2.8)
        self.assertEqual(self.adapter.get_speech_rate("en"), 3.2)
        self.assertEqual(self.adapter.get_speech_rate("ja"), 3.0)
        self.assertEqual(self.adapter.get_speech_rate("ko"), 3.0)
        self.assertEqual(self.adapter.get_speech_rate("zh"), 3.0)
        self.assertEqual(self.adapter.get_speech_rate("unknown"), 3.0)
        self.assertEqual(self.adapter.get_speech_rate(None), 3.0)

        for duration in [15.0, 30.0, 50.0, 60.0]:
            beats_tr = self.adapter.calculate_beat_timings(duration, language="tr")
            beats_en = self.adapter.calculate_beat_timings(duration, language="en")
            total_words_tr = sum(b.target_word_count for b in beats_tr)
            total_words_en = sum(b.target_word_count for b in beats_en)
            self.assertEqual(total_words_tr, round(duration * 2.8))
            self.assertEqual(total_words_en, round(duration * 3.2))

            clusters_tr = self.adapter.calculate_micro_clusters(duration, language="tr")
            clusters_en = self.adapter.calculate_micro_clusters(duration, language="en")
            self.assertEqual(sum(c.target_word_count for c in clusters_tr), round(duration * 2.8))
            self.assertEqual(sum(c.target_word_count for c in clusters_en), round(duration * 3.2))

    def test_shorts_prompt_builder(self):
        prompt_cliff = self.adapter.build_shorts_prompt(
            topic="Bermuda Şeytan Üçgeni",
            total_duration_sec=50.0,
            language="tr",
            cliffhanger=True,
            part_info={"part_index": 1, "part_count": 3}
        )
        self.assertIn("Save the Cat", prompt_cliff)
        self.assertIn("Bermuda Şeytan Üçgeni", prompt_cliff)
        self.assertIn("CLIFFHANGER", prompt_cliff)
        self.assertIn("Part 1 / 3", prompt_cliff)

        prompt_res = self.adapter.build_shorts_prompt(
            topic="Lost Cosmonauts",
            total_duration_sec=45.0,
            language="en",
            cliffhanger=False
        )
        self.assertIn("Save the Cat", prompt_res)
        self.assertIn("Lost Cosmonauts", prompt_res)
        self.assertIn("COMPLETE RESOLUTION", prompt_res)

        sys_prompt = self.adapter.build_system_prompt("tr")
        self.assertIn("Hollywood senaryo mimarisi", sys_prompt)

    def test_script_validation(self):
        valid_script = {
            "title": "Bermuda Sırrı",
            "description": "Gizemli olaylar",
            "scenes": [
                {"scene_id": 1, "micro_phase": "visual_hook", "narration": "Kelime " * 11, "image_prompt": "img 1"},
                {"scene_id": 2, "micro_phase": "catalyst", "narration": "Kelime " * 12, "image_prompt": "img 2"},
                {"scene_id": 3, "micro_phase": "debate_and_fun", "narration": "Kelime " * 12, "image_prompt": "img 3"},
                {"scene_id": 4, "micro_phase": "midpoint_twist", "narration": "Kelime " * 12, "image_prompt": "img 4"},
                {"scene_id": 5, "micro_phase": "crisis_peak", "narration": "Kelime " * 12, "image_prompt": "img 5"},
                {"scene_id": 6, "micro_phase": "catharsis", "narration": ("Kelime " * 10) + "Sizce ne oldu?", "image_prompt": "img 6"},
            ]
        }
        ok, errs = self.adapter.validate_script(valid_script, 25.0, "tr")
        self.assertTrue(ok, f"Validation failed: {errs}")

        # Missing scenes
        ok_bad, errs_bad = self.adapter.validate_script({}, 25.0, "tr")
        self.assertFalse(ok_bad)

        # Out of bounds duration
        ok_dur, errs_dur = self.adapter.validate_script(valid_script, 10.0, "tr")
        self.assertFalse(ok_dur)

    def test_script_validation_failure_modes(self):
        base_scenes = [
            {"scene_id": 1, "micro_phase": "visual_hook", "narration": "Kelime " * 11, "image_prompt": "img 1"},
            {"scene_id": 2, "micro_phase": "catalyst", "narration": "Kelime " * 12, "image_prompt": "img 2"},
            {"scene_id": 3, "micro_phase": "debate_and_fun", "narration": "Kelime " * 12, "image_prompt": "img 3"},
            {"scene_id": 4, "micro_phase": "midpoint_twist", "narration": "Kelime " * 12, "image_prompt": "img 4"},
            {"scene_id": 5, "micro_phase": "crisis_peak", "narration": "Kelime " * 12, "image_prompt": "img 5"},
            {"scene_id": 6, "micro_phase": "catharsis", "narration": "Kelime " * 12, "image_prompt": "img 6"},
        ]

        # 1. Less than 3 scenes
        ok_short, errs_short = self.adapter.validate_script({"scenes": base_scenes[:2]}, 25.0, "tr")
        self.assertFalse(ok_short)
        self.assertTrue(any("minimum 3 scenes" in e for e in errs_short))

        # 2. Empty narration
        bad_narr = [dict(s) for s in base_scenes]
        bad_narr[1]["narration"] = ""
        ok_narr, errs_narr = self.adapter.validate_script({"scenes": bad_narr}, 25.0, "tr")
        self.assertFalse(ok_narr)
        self.assertTrue(any("empty 'narration'" in e for e in errs_narr))

        # 3. Empty image_prompt
        bad_img = [dict(s) for s in base_scenes]
        bad_img[2]["image_prompt"] = "  "
        ok_img, errs_img = self.adapter.validate_script({"scenes": bad_img}, 25.0, "tr")
        self.assertFalse(ok_img)
        self.assertTrue(any("empty 'image_prompt'" in e for e in errs_img))

        # 4. Under word budget (< 75%)
        under_scenes = [
            {"scene_id": 1, "micro_phase": "visual_hook", "narration": "Kelime", "image_prompt": "img 1"},
            {"scene_id": 2, "micro_phase": "catalyst", "narration": "Kelime", "image_prompt": "img 2"},
            {"scene_id": 3, "micro_phase": "catharsis", "narration": "Kelime", "image_prompt": "img 3"},
        ]
        ok_under, errs_under = self.adapter.validate_script({"scenes": under_scenes}, 50.0, "tr")
        self.assertFalse(ok_under)
        self.assertTrue(any("below budget minimum" in e for e in errs_under))

        # 5. Over word budget (> 125%)
        over_scenes = [
            {"scene_id": 1, "micro_phase": "visual_hook", "narration": "Kelime " * 60, "image_prompt": "img 1"},
            {"scene_id": 2, "micro_phase": "catalyst", "narration": "Kelime " * 60, "image_prompt": "img 2"},
            {"scene_id": 3, "micro_phase": "catharsis", "narration": "Kelime " * 60, "image_prompt": "img 3"},
        ]
        ok_over, errs_over = self.adapter.validate_script({"scenes": over_scenes}, 20.0, "tr")
        self.assertFalse(ok_over)
        self.assertTrue(any("exceeds budget maximum" in e for e in errs_over))

        # 6. Wrong first/last micro-phase
        wrong_phase = [dict(s) for s in base_scenes]
        wrong_phase[0]["micro_phase"] = "catalyst"
        wrong_phase[-1]["micro_phase"] = "crisis_peak"
        ok_phase, errs_phase = self.adapter.validate_script({"scenes": wrong_phase}, 25.0, "tr")
        self.assertFalse(ok_phase)
        self.assertTrue(any("expected 'visual_hook'" in e for e in errs_phase))
        self.assertTrue(any("expected 'catharsis'" in e for e in errs_phase))

        # 7. Cliffhanger mismatch
        cliff_mismatch = [dict(s) for s in base_scenes]
        cliff_mismatch[-1]["narration"] = "Ve olay bitti, 2. Bölüm için takipte kalın!"
        ok_cm, errs_cm = self.adapter.validate_script({"scenes": cliff_mismatch}, 25.0, "tr", cliffhanger=False)
        self.assertFalse(ok_cm)
        self.assertTrue(any("cliffhanger is False" in e for e in errs_cm))

        closure_mismatch = [dict(s) for s in base_scenes]
        closure_mismatch[-1]["narration"] = "Sonunda her şey çözüldü ve sonsuza kadar mutlu yaşadılar."
        ok_clm, errs_clm = self.adapter.validate_script({"scenes": closure_mismatch}, 25.0, "tr", cliffhanger=True)
        self.assertFalse(ok_clm)
        self.assertTrue(any("cliffhanger is True" in e for e in errs_clm))

    def test_system_prompt_languages(self):
        tr_prompt = self.adapter.build_system_prompt("tr")
        en_prompt = self.adapter.build_system_prompt("en")
        self.assertIn("Save the Cat", tr_prompt)
        self.assertIn("Save the Cat", en_prompt)
        self.assertIn("Hollywood", tr_prompt)
        self.assertIn("Hollywood", en_prompt)

    def test_schema_generator(self):
        schema = self.adapter.build_gemini_response_schema(use_genai_types=False)
        self.assertEqual(schema["type"], "object")
        self.assertIn("scenes", schema["properties"])


class TestSequenceApproachAdapter(unittest.TestCase):
    def setUp(self):
        self.adapter = SequenceApproachAdapter()

    def test_duration_boundary_exceptions(self):
        with self.assertRaises(ValueError):
            self.adapter.calculate_sequence_breakdown(479.9)
        with self.assertRaises(ValueError):
            self.adapter.calculate_sequence_breakdown(900.1)
        with self.assertRaises(ValueError):
            self.adapter.calculate_sequence_breakdown(float("nan"))
        with self.assertRaises(ValueError):
            self.adapter.calculate_sequence_breakdown(float("inf"))

    def test_eight_sequences_and_timing_sum(self):
        for duration in [480.0, 600.0, 720.0, 900.0]:
            seqs = self.adapter.calculate_sequence_breakdown(duration, language="en")
            self.assertEqual(len(seqs), 8)
            self.assertEqual(seqs[0].start_sec, 0.0)
            self.assertAlmostEqual(seqs[-1].end_sec, duration, places=2)
            total_dur = sum(s.duration_sec for s in seqs)
            self.assertAlmostEqual(total_dur, duration, places=2)

            for i in range(1, 8):
                self.assertAlmostEqual(seqs[i].start_sec, seqs[i - 1].end_sec, places=2)
                self.assertGreater(seqs[i].duration_sec, 0.0)

            total_words = sum(s.target_word_count for s in seqs)
            self.assertEqual(total_words, int(round(duration * 3.2)))

    def test_act_distribution_and_tension_curve(self):
        seqs = self.adapter.calculate_sequence_breakdown(720.0, language="en")
        # Check Acts
        self.assertEqual(seqs[0].act, ActId.ACT_I)
        self.assertEqual(seqs[1].act, ActId.ACT_I)
        self.assertEqual(seqs[2].act, ActId.ACT_II_A)
        self.assertEqual(seqs[3].act, ActId.ACT_II_A)
        self.assertEqual(seqs[4].act, ActId.ACT_II_B)
        self.assertEqual(seqs[5].act, ActId.ACT_II_B)
        self.assertEqual(seqs[6].act, ActId.ACT_III)
        self.assertEqual(seqs[7].act, ActId.ACT_III)

        # Check canonical tension curve ratings: [4, 6, 5, 7, 7, 9, 10, 3]
        expected_tensions = [4, 6, 5, 7, 7, 9, 10, 3]
        actual_tensions = [s.tension_rating for s in seqs]
        self.assertEqual(actual_tensions, expected_tensions)

        # Check cliffhangers
        self.assertFalse(seqs[0].has_sequence_cliffhanger)
        self.assertTrue(seqs[1].has_sequence_cliffhanger)
        self.assertFalse(seqs[2].has_sequence_cliffhanger)
        self.assertTrue(seqs[3].has_sequence_cliffhanger)
        self.assertFalse(seqs[4].has_sequence_cliffhanger)
        self.assertTrue(seqs[5].has_sequence_cliffhanger)
        self.assertFalse(seqs[6].has_sequence_cliffhanger)
        self.assertFalse(seqs[7].has_sequence_cliffhanger)

    def test_get_tension_rating_lookup(self):
        letters = ["a", "b", "c", "d", "e", "f", "g", "h"]
        for seq_num, expected in [(1, 4), (2, 6), (3, 5), (4, 7), (5, 7), (6, 9), (7, 10), (8, 3)]:
            self.assertEqual(self.adapter.get_tension_rating(seq_num), expected)
            self.assertEqual(self.adapter.get_tension_rating(f"seq_{seq_num}_{letters[seq_num-1]}"), expected)
            self.assertEqual(self.adapter.get_tension_rating(letters[seq_num-1]), expected)

        with self.assertRaises(ValueError):
            self.adapter.get_tension_rating(0)
        with self.assertRaises(ValueError):
            self.adapter.get_tension_rating(9)

    def test_sequence_prompt_builder(self):
        prompt = self.adapter.build_sequence_prompt(
            topic="SR-71 Blackbird Skunk Works Secret",
            total_duration_sec=720.0,
            category="aviation",
            language="en"
        )
        self.assertIn("USC 8-Sequence", prompt)
        self.assertIn("SR-71 Blackbird", prompt)
        self.assertIn("Sequence 7 (G)", prompt)
        self.assertIn("Tension Level: 10/10", prompt)
        self.assertIn("AVIATION & FLIGHT SAFETY", prompt)
        self.assertIn("Gate 5 Compliance", prompt)

        # Check PROJECT.md alias build_long_form_prompt
        prompt_alias = self.adapter.build_long_form_prompt(
            topic="Operation Barbarossa Logistics",
            total_duration_sec=600.0,
            category="tactical_military",
            language="en"
        )
        self.assertIn("TACTICAL MILITARY", prompt_alias)

    def test_sequence_script_validation(self):
        valid_script = {
            "title": "SR-71 Documentary",
            "sequences": [
                {
                    "sequence_number": i,
                    "act": (ActId.ACT_I.value if i <= 2 else ActId.ACT_II_A.value if i <= 4 else ActId.ACT_II_B.value if i <= 6 else ActId.ACT_III.value),
                    "tension_rating": [4, 6, 5, 7, 7, 9, 10, 3][i - 1],
                    "scenes": [
                        {"scene_number": 1, "narration": f"Narration for seq {i}", "visual_query": f"Physical camera shot {i}"}
                    ]
                }
                for i in range(1, 9)
            ]
        }
        ok, errs = self.adapter.validate_sequence_script(valid_script, total_duration_sec=720.0)
        self.assertTrue(ok, f"Expected valid script, got errors: {errs}")

        # Inverted climax tension (Seq 7 not peak)
        invalid_script = dict(valid_script)
        invalid_seqs = [dict(s) for s in valid_script["sequences"]]
        invalid_seqs[6]["tension_rating"] = 5  # Climax dropped
        invalid_script["sequences"] = invalid_seqs

        ok_bad, errs_bad = self.adapter.validate_sequence_script(invalid_script, total_duration_sec=720.0)
        self.assertFalse(ok_bad)
        self.assertTrue(any("climax" in e.lower() for e in errs_bad))

    def test_sequence_script_validation_failure_modes(self):
        # 1. Non-dict input
        ok, errs = self.adapter.validate_sequence_script("not a dict")
        self.assertFalse(ok)

        # 2. Missing sequences or scenes
        ok_empty, errs_empty = self.adapter.validate_sequence_script({})
        self.assertFalse(ok_empty)

        # 3. Scenes with incomplete sequence numbers
        bad_scenes = {
            "scenes": [
                {"sequence_number": 1, "narration": "text", "visual_query": "cam"},
                {"sequence_number": 2, "narration": "text", "visual_query": "cam"}
            ]
        }
        ok_sc, errs_sc = self.adapter.validate_sequence_script(bad_scenes)
        self.assertFalse(ok_sc)
        self.assertTrue(any("coverage" in e.lower() for e in errs_sc))

        # 4. Wrong sequence count (!= 8)
        ok_cnt, errs_cnt = self.adapter.validate_sequence_script({"sequences": [{"sequence_number": 1}]})
        self.assertFalse(ok_cnt)
        self.assertTrue(any("exactly 8" in e.lower() for e in errs_cnt))

        # 5. Invalid tension ratings (Seq 6 < Seq 5, Midpoint <= Seq 3, Catharsis > 5)
        bad_tension_script = {
            "sequences": [
                {
                    "sequence_number": i,
                    "act": (ActId.ACT_I.value if i <= 2 else ActId.ACT_II_A.value if i <= 4 else ActId.ACT_II_B.value if i <= 6 else ActId.ACT_III.value),
                    "tension_rating": [4, 6, 6, 5, 8, 7, 10, 6][i - 1],  # Seq 4 (5) <= Seq 3 (6), Seq 6 (7) < Seq 5 (8), Seq 8 (6) > 5
                    "scenes": [{"scene_number": 1, "narration": "text", "visual_query": "cam"}]
                }
                for i in range(1, 9)
            ]
        }
        ok_ten, errs_ten = self.adapter.validate_sequence_script(bad_tension_script)
        self.assertFalse(ok_ten)
        self.assertTrue(any("sequence 4" in e.lower() for e in errs_ten))
        self.assertTrue(any("sequence 6" in e.lower() for e in errs_ten))
        self.assertTrue(any("sequence 8" in e.lower() for e in errs_ten))

        # 6. Missing narration or visual query in scene
        empty_scene_script = {
            "sequences": [
                {
                    "sequence_number": i,
                    "act": (ActId.ACT_I.value if i <= 2 else ActId.ACT_II_A.value if i <= 4 else ActId.ACT_II_B.value if i <= 6 else ActId.ACT_III.value),
                    "tension_rating": [4, 6, 5, 7, 7, 9, 10, 3][i - 1],
                    "scenes": [{"scene_number": 1, "narration": "", "visual_query": ""}]
                }
                for i in range(1, 9)
            ]
        }
        ok_es, errs_es = self.adapter.validate_sequence_script(empty_scene_script)
        self.assertFalse(ok_es)
        self.assertTrue(any("empty narration" in e.lower() for e in errs_es))

    def test_domain_guidelines_coverage(self):
        for cat in ["aviation", "tactical_military", "history", "science", "general_essay"]:
            prompt = self.adapter.build_sequence_prompt(
                topic=f"Test Topic {cat}",
                total_duration_sec=600.0,
                category=cat,
                language="en"
            )
            self.assertIn("USC 8-Sequence", prompt)
            self.assertIn(f"Test Topic {cat}", prompt)


class TestCharacterArcTruby(unittest.TestCase):
    def setUp(self):
        self.arc = CharacterArcTruby()
        self.hero = CharacterProfile(
            character_id="hero_1",
            name="Kaptan Demir",
            archetype="Cynical Veteran",
            psychological_weakness="Korku ve yalnızlık travması",
            moral_weakness="Kimseye güvenmeyip ekibini tehlikeye atması",
            true_need="Sevgi ve ortak dayanışmaya teslim olmak",
            desire="Gizli dosyayı ele geçirip emekli olmak",
            identity_mask="Soğukkanlı profesyonel paralı asker",
            essence="Koruyucu, fedakar lider",
            voice_tone="Alaycı, sert ve mesafeli"
        )

    def test_boundary_clamping_and_exceptions(self):
        st_neg, tr_neg, id_neg, es_neg = self.arc.get_stage_for_progress(-20.0)
        self.assertEqual(st_neg, HaugeStage.STAGE_1_LIVING_IN_IDENTITY)
        self.assertEqual(id_neg, 1.0)
        self.assertEqual(es_neg, 0.0)

        st_over, tr_over, id_over, es_over = self.arc.get_stage_for_progress(150.0)
        self.assertEqual(st_over, HaugeStage.STAGE_6_TRANSFORMED_EQUILIBRIUM)
        self.assertEqual(id_over, 0.0)
        self.assertEqual(es_over, 1.0)

        with self.assertRaises(ValueError):
            self.arc.get_stage_for_progress(float("nan"))
        with self.assertRaises(ValueError):
            self.arc.get_stage_for_progress(float("inf"))

    def test_hauge_stage_and_truby_step_resolution(self):
        cases = [
            (0.0, HaugeStage.STAGE_1_LIVING_IN_IDENTITY, TrubyStep.WEAKNESS_AND_NEED, 1.0, 0.0),
            (9.99, HaugeStage.STAGE_1_LIVING_IN_IDENTITY, TrubyStep.WEAKNESS_AND_NEED, 1.0, 0.0),
            (10.0, HaugeStage.STAGE_2_GLIMPSE_AND_RETREAT, TrubyStep.DESIRE, 0.8, 0.2),
            (24.99, HaugeStage.STAGE_2_GLIMPSE_AND_RETREAT, TrubyStep.DESIRE, 0.8, 0.2),
            (25.0, HaugeStage.STAGE_3_OSCILLATION, TrubyStep.OPPONENT, 0.5, 0.5),
            (40.0, HaugeStage.STAGE_3_OSCILLATION, TrubyStep.PLAN, 0.5, 0.5),
            (50.0, HaugeStage.STAGE_4_FEAR_AND_RELAPSE, TrubyStep.BATTLE, 0.7, 0.3),
            (74.99, HaugeStage.STAGE_4_FEAR_AND_RELAPSE, TrubyStep.BATTLE, 0.7, 0.3),
            (75.0, HaugeStage.STAGE_5_ABANDONING_ARMOR, TrubyStep.SELF_REVELATION, 0.1, 0.9),
            (89.99, HaugeStage.STAGE_5_ABANDONING_ARMOR, TrubyStep.SELF_REVELATION, 0.1, 0.9),
            (90.0, HaugeStage.STAGE_6_TRANSFORMED_EQUILIBRIUM, TrubyStep.NEW_EQUILIBRIUM, 0.0, 1.0),
            (100.0, HaugeStage.STAGE_6_TRANSFORMED_EQUILIBRIUM, TrubyStep.NEW_EQUILIBRIUM, 0.0, 1.0),
        ]
        for p, exp_st, exp_tr, exp_id, exp_es in cases:
            st, tr, id_w, es_w = self.arc.get_stage_for_progress(p)
            self.assertEqual(st, exp_st, f"Failed stage at {p}%")
            self.assertEqual(tr, exp_tr, f"Failed truby at {p}%")
            self.assertAlmostEqual(id_w, exp_id, places=4, msg=f"Failed id_w at {p}%")
            self.assertAlmostEqual(es_w, exp_es, places=4, msg=f"Failed es_w at {p}%")
            self.assertAlmostEqual(id_w + es_w, 1.0, places=4)
            # Helper method checks
            self.assertEqual(self.arc.get_hauge_stage(p), exp_st)

    def test_dialogue_directive_generation(self):
        directive_early = self.arc.get_dialogue_directive(self.hero, 5.0)
        self.assertEqual(directive_early.stage, HaugeStage.STAGE_1_LIVING_IN_IDENTITY)
        self.assertIn("Kimlik İçinde Yaşamak", directive_early.prompt_instruction or "")
        self.assertIn(self.hero.identity_mask, "".join(directive_early.dialogue_style_rules))

        directive_climax = self.arc.generate_dialogue_directive(self.hero, 80.0)
        self.assertEqual(directive_climax.stage, HaugeStage.STAGE_5_ABANDONING_ARMOR)
        self.assertIn(self.hero.essence, "".join(directive_climax.dialogue_style_rules))

    def test_format_character_system_prompt(self):
        prompt = self.arc.format_character_system_prompt(self.hero)
        self.assertIn("SYSTEM CHARACTER PROFILE", prompt)
        self.assertIn(self.hero.name, prompt)
        self.assertIn(self.hero.identity_mask, prompt)
        self.assertIn(self.hero.essence, prompt)
        self.assertIn("TRANSFORMATION INVARIANT", prompt)

    def test_evaluate_dialogue_sample(self):
        # Empty text
        empty_res = self.arc.evaluate_dialogue_sample("", HaugeStage.STAGE_1_LIVING_IN_IDENTITY, self.hero)
        self.assertFalse(empty_res["passes_assertion"])
        self.assertEqual(empty_res["identity_score"], 0.0)

        # Stage 1: Defensive cynical text passes
        stage1_good = "Kimseye güvenmem. Benim işim bu, çekil git ve karışma."
        res1 = self.arc.evaluate_dialogue_sample(stage1_good, HaugeStage.STAGE_1_LIVING_IN_IDENTITY, self.hero)
        self.assertTrue(res1["passes_assertion"])
        self.assertGreater(res1["identity_score"], res1["essence_score"])

        # Stage 1: Highly vulnerable text fails assertion
        stage1_bad = "Korkuyorum, sana ihtiyacım var, özür dilerim beni affet."
        res1_bad = self.arc.evaluate_dialogue_sample(stage1_bad, HaugeStage.STAGE_1_LIVING_IN_IDENTITY, self.hero)
        self.assertFalse(res1_bad["passes_assertion"])

        # Stage 6: Authentic vulnerable text passes
        stage6_good = "Korku bitti. Birlikte yürüdük, minnettarım ve artık yanındayım."
        res6 = self.arc.evaluate_dialogue_sample(stage6_good, HaugeStage.STAGE_6_TRANSFORMED_EQUILIBRIUM, self.hero)
        self.assertTrue(res6["passes_assertion"])
        self.assertGreater(res6["essence_score"], res6["identity_score"])

    def test_validate_dialogue_arc(self):
        # Empty timeline
        valid, errs = self.arc.validate_dialogue_arc([], self.hero)
        self.assertFalse(valid)
        self.assertIn("empty", errs[0].lower())

        # Valid progressive timeline
        valid_timeline = [
            {"progress_pct": 5.0, "dialogue": "Benim işim bu, kimseye güvenmem, çekil git."},
            {"progress_pct": 18.0, "dialogue": "Sadece dosyayı alacağım, fazlası umurumda değil."},
            {"progress_pct": 35.0, "dialogue": "Belki plan çalışır, ama ters giderseniz sizi bırakırım."},
            {"progress_pct": 60.0, "dialogue": "Biliyordum! Hepiniz batırdınız, yalnız çalışmalıydım!"},
            {"progress_pct": 80.0, "dialogue": "Hata yaptım. Korkum yüzünden sizi kırdım, özür dilerim."},
            {"progress_pct": 95.0, "dialogue": "Korku bitti. Birlikte kazandık, artık yeni bir hayat var."}
        ]
        is_valid, errs = self.arc.validate_dialogue_arc(valid_timeline, self.hero)
        self.assertTrue(is_valid, f"Expected valid arc, got errors: {errs}")
        self.assertEqual(len(errs), 0)

        # Inverted timeline (vulnerable first, defensive last)
        inverted_timeline = [
            {"progress_pct": 5.0, "dialogue": "Çok korkuyorum, lütfen beni affedin, size ihtiyacım var."},
            {"progress_pct": 95.0, "dialogue": "Saçmalık! Kimseye güvenmem, hepinizden nefret ediyorum."}
        ]
        is_inv_valid, inv_errs = self.arc.validate_dialogue_arc(inverted_timeline, self.hero)
        self.assertFalse(is_inv_valid)
        self.assertGreater(len(inv_errs), 0)

    def test_stage_boundary_spec_weight_invariant(self):
        # Valid sum == 1.0
        spec = StageBoundarySpec(
            stage=HaugeStage.STAGE_1_LIVING_IN_IDENTITY,
            truby_step=TrubyStep.WEAKNESS_AND_NEED,
            start_pct=0.0,
            end_pct=10.0,
            identity_weight=0.7,
            essence_weight=0.3,
            stage_name_en="Test",
            stage_name_tr="Test",
            description="Test"
        )
        self.assertEqual(spec.identity_weight + spec.essence_weight, 1.0)

        # Invalid sum != 1.0 raises ValueError
        with self.assertRaises(ValueError):
            StageBoundarySpec(
                stage=HaugeStage.STAGE_1_LIVING_IN_IDENTITY,
                truby_step=TrubyStep.WEAKNESS_AND_NEED,
                start_pct=0.0,
                end_pct=10.0,
                identity_weight=0.7,
                essence_weight=0.5,  # 0.7 + 0.5 = 1.2 != 1.0
                stage_name_en="Test",
                stage_name_tr="Test",
                description="Test"
            )

    def test_all_stages_dialogue_evaluation(self):
        # Stage 2: glimpse of desire
        res2 = self.arc.evaluate_dialogue_sample(
            "Benim işim bu ama belki de haklıydın.",
            HaugeStage.STAGE_2_GLIMPSE_AND_RETREAT,
            self.hero
        )
        self.assertIn("stage", res2)

        # Stage 3: oscillation permits mixed
        res3 = self.arc.evaluate_dialogue_sample(
            "Birlikte deneyebiliriz ama asla taviz vermem.",
            HaugeStage.STAGE_3_OSCILLATION,
            self.hero
        )
        self.assertTrue(res3["passes_assertion"])

        # Stage 4: fear and relapse
        res4 = self.arc.evaluate_dialogue_sample(
            "Biliyordum, kimseye güvenmemeliydim, çekil git!",
            HaugeStage.STAGE_4_FEAR_AND_RELAPSE,
            self.hero
        )
        self.assertTrue(res4["passes_assertion"])

        # Stage 5: abandoning armor
        res5 = self.arc.evaluate_dialogue_sample(
            "Korkuyorum... Hata yaptım, özür dilerim, yanındayım.",
            HaugeStage.STAGE_5_ABANDONING_ARMOR,
            self.hero
        )
        self.assertTrue(res5["passes_assertion"])

    def test_validate_dialogue_arc_missing_fields_and_types(self):
        # Entry not a dict
        ok, errs = self.arc.validate_dialogue_arc(["not a dict"], self.hero)
        self.assertFalse(ok)
        self.assertTrue(any("not a dictionary" in e for e in errs))

        # Entry missing progress_pct
        ok2, errs2 = self.arc.validate_dialogue_arc([{"dialogue": "hello"}], self.hero)
        self.assertFalse(ok2)
        self.assertTrue(any("missing required 'progress_pct'" in e for e in errs2))

        # Entry non-numeric progress_pct
        ok3, errs3 = self.arc.validate_dialogue_arc([{"progress_pct": "not-a-number"}], self.hero)
        self.assertFalse(ok3)
        self.assertTrue(any("invalid non-numeric" in e for e in errs3))

    def test_validate_dialogue_arc_non_finite_and_type_resilience(self):
        # Non-finite values: float nan, float inf, float -inf, str "nan", str "inf", str "-inf", str "1e309"
        non_finite_cases = [
            float("nan"),
            float("inf"),
            float("-inf"),
            "nan",
            "inf",
            "-inf",
            "1e309"
        ]
        for val in non_finite_cases:
            with self.subTest(val=val):
                timeline = [{"progress_pct": val, "dialogue": "Masked speech"}]
                ok, errs = self.arc.validate_dialogue_arc(timeline, self.hero)
                self.assertFalse(ok)
                self.assertTrue(
                    any("invalid non-numeric" in e.lower() or "non-finite" in e.lower() for e in errs),
                    f"Expected non-finite error for {val}, got: {errs}"
                )

        # Non-list and non-tuple inputs
        non_list_cases = [123, "abc", None, True, False, {"not": "a list"}]
        for val in non_list_cases:
            with self.subTest(val=val):
                ok, errs = self.arc.validate_dialogue_arc(val, self.hero)
                self.assertFalse(ok)
                self.assertGreater(len(errs), 0)
                self.assertTrue(
                    any("list of dictionaries" in e or "cannot be empty" in e for e in errs),
                    f"Expected list/tuple type error for {val}, got: {errs}"
                )

    def test_validate_dialogue_arc_single_scene_fails(self):
        single_scene_timeline = [
            {"progress_pct": 50.0, "dialogue": "Whatever happens, happens."}
        ]
        ok, errs = self.arc.validate_dialogue_arc(single_scene_timeline, self.hero)
        self.assertFalse(ok)
        self.assertEqual(
            errs,
            ["Dialogue timeline must contain at least 2 scenes to establish an arc."]
        )


class TestNarrativeEnginePackaging(unittest.TestCase):
    def test_clean_exports(self):
        import narrative_engine
        expected_exports = [
            "SaveTheCatAdapter", "SaveTheCatBeatType", "ShortMicroPhase", "BeatTimingSpec", "MicroPhaseCluster",
            "SequenceApproachAdapter", "SequenceId", "ActId", "SequenceSpec",
            "CharacterArcTruby", "HaugeStage", "TrubyStep", "StageBoundarySpec", "CharacterProfile", "DialogueDirective"
        ]
        for item in expected_exports:
            self.assertTrue(hasattr(narrative_engine, item), f"Missing export: {item}")
            self.assertIn(item, narrative_engine.__all__)

    def test_instantiations(self):
        stc = SaveTheCatAdapter()
        seq = SequenceApproachAdapter()
        arc = CharacterArcTruby()
        self.assertIsNotNone(stc)
        self.assertIsNotNone(seq)
        self.assertIsNotNone(arc)


if __name__ == "__main__":
    unittest.main()
