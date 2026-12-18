"""
tests/test_narrative_director_v2.py
====================================
Unit & integration test suite for Narrative Director v2 (Architectural Guide Sections 2, 3, 5, 7):
1. Dramatic Motor inference & Pydantic v2 ShotProductionSchema / McKee / Hitchcock specs
2. Scaled USC 8-Sequence & Shorts 6-Phase blueprint orchestration
3. NarrativeDiagnosticValidator (early drop-off, cognitive fatigue, orphan plant, 3D asset lock)
4. story_shot_director.build_hollywood_storyboard integration (Shorts 9:16 + Long 16:9)
5. story_audio_mixer.mix_story_audio with real temp WAV + procedural leitmotif cues
6. script_writer._build_prompt narrative block injection & WhatsApp preservation
"""

import math
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
import numpy as np

PROJECT_ROOT = Path(__file__).resolve().parent.parent
SRC_DIR = PROJECT_ROOT / "src"
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from src.narrative_engine import (
    AuditoryDesignSpec,
    CameraFraming,
    DramaBlueprint,
    DramaticIronySpec,
    DramaticMotorType,
    EmotionalCurveState,
    ExpectationGapSpec,
    LeitmotifCue,
    LeitmotifTheme,
    NarrativeBeatSpec,
    NarrativeDiagnosticValidator,
    NeurocognitionDirective,
    PipelineRoute,
    PlantPayoffItem,
    PlantType,
    SequenceMetadataSpec,
    ShotProductionSchema,
    build_narrative_blueprint,
    build_narrative_prompt_block,
    compute_scaled_sequences,
    derive_neurocognition_for_shot,
    infer_dramatic_motor,
    plan_leitmotif_cues,
)
from src.modules.code_to_video.story_shot_director import build_hollywood_storyboard
from src.modules.code_to_video.story_audio_mixer import mix_story_audio
from src.script_writer import _build_prompt


class TestNarrativeDirectorV2Core(unittest.TestCase):
    def test_infer_dramatic_motor_mapping(self):
        self.assertEqual(
            infer_dramatic_motor("USS Zumwalt $22B stealth destroyer disaster", category="crayon_combat"),
            DramaticMotorType.INSTITUTIONALIZED,
        )
        self.assertEqual(
            infer_dramatic_motor("Kayıp mektubun sırrı ve gece yarısı ihanet soruşturması", category="story"),
            DramaticMotorType.WHYDUNIT,
        )
        self.assertEqual(
            infer_dramatic_motor("What if a tiny black hole appeared in your bedroom?", category="what_if"),
            DramaticMotorType.OUT_OF_THE_BOTTLE,
        )
        self.assertEqual(
            infer_dramatic_motor("Lise öğrencisinin sabah otobüs durağındaki 18 aylık dönüşümü", category="story"),
            DramaticMotorType.GOLDEN_FLEECE,
        )

    def test_schema_models_and_expectation_gap(self):
        gap = ExpectationGapSpec(
            expected_outcome="Hero tries to tap his bus card confidently",
            reality_response="Validator beeps YETERSİZ BAKİYE in front of the entire class",
            gap_intensity=0.9,
        )
        irony = DramaticIronySpec(
            audience_knowledge="Viewer already saw his cousin emptied the card last night",
            character_knowledge="Hero thinks he has 200 TL balance",
            bomb_revealed_at_pct=8.0,
        )
        schema = ShotProductionSchema(
            shot_id="SHOT_001",
            sequence_metadata=SequenceMetadataSpec(
                sequence_number=1,
                dramatic_question="Will Ali survive the embarrassment?",
                dangling_cause="Everyone turns to look at the validator",
                target_duration_seconds=3.4,
                tension_rating=7,
            ),
            narrative_beat=NarrativeBeatSpec(
                beat_type="Catalyst",
                character_internal_state="Identity armor cracking",
                expectation_gap=gap.reality_response,
                dramatic_irony=irony,
                plant_payoff_ref="plant_card",
            ),
            retention_and_neurocognition=NeurocognitionDirective(
                emotional_curve_state=EmotionalCurveState.SPIKE,
                camera_framing=CameraFraming.EXTREME_CLOSE_UP,
                temporal_stretching=0.68,
                mirror_neuron_trigger="wide_eyes_freeze",
            ),
            visual_generation_parameters={
                "pipeline_route": PipelineRoute.THREEJS_3D_BENDY,
                "character_anchor_id": "male_1",
                "set_id": "city_bus_interior",
                "camera_preset": "tight_punch",
            },
            auditory_design=AuditoryDesignSpec(
                dialogue_line="Yetersiz bakiye!",
                speaker_role="male_1",
                leitmotif_ref=LeitmotifTheme.TENSION_OSTINATO.value,
                sound_fx=["impact"],
            ),
        )
        dumped = schema.to_storyboard_meta()
        self.assertEqual(dumped["visual_generation_parameters"]["pipeline_route"], "ThreeJS_3D_Bendy")
        self.assertEqual(dumped["narrative_beat"]["dramatic_irony"]["bomb_revealed_at_pct"], 8.0)

    def test_scaled_sequences_and_blueprint_modes(self):
        short_bp = build_narrative_blueprint(45.0, "Bus Card", "Ali otobüs kartını okuttu", lang="tr", category="story")
        self.assertEqual(short_bp["mode"], "shorts_6phase")
        self.assertEqual(len(short_bp["sequences"]), 6)

        # Mid-long 260s must scale cleanly without violating SequenceApproachAdapter [480, 900] bounds
        mid_bp = build_narrative_blueprint(260.0, "USS Zumwalt", "Stealth cruiser disaster", lang="en", category="crayon_combat")
        self.assertEqual(mid_bp["mode"], "long_8sequence")
        self.assertEqual(len(mid_bp["sequences"]), 8)
        self.assertAlmostEqual(mid_bp["sequences"][0]["start_sec"], 0.0, places=3)
        self.assertAlmostEqual(mid_bp["sequences"][-1]["end_sec"], 260.0, places=3)

        full_seqs = compute_scaled_sequences(600.0, lang="en")
        self.assertEqual(len(full_seqs), 8)
        self.assertAlmostEqual(full_seqs[-1]["end_sec"], 600.0, places=3)

    def test_diagnostic_validator_checks_and_auto_heal(self):
        validator = NarrativeDiagnosticValidator()
        base_sb = {
            "duration_sec": 30.0,
            "sets": ["bus_stop_morning"],
            "custom_sets": {},
            "cast": {"male_1": {"species": "egghead"}},
            "camera_keys": [{"t": 0.0, "set": "bus_stop_morning", "pos": [0, 1, 4], "look": [0, 1, 0], "fov": 45}],
            "shots": [
                {
                    "shot_index": 0,
                    "start": 0.0,
                    "end": 5.0,
                    "set": "bus_stop_morning",
                    "actors": {"male_1": {}},
                    "narrative_meta": {
                        "retention_and_neurocognition": {
                            "emotional_curve_state": "Plateau",
                            "camera_framing": "Wide Shot",
                            "temporal_stretching": 1.0,
                        },
                        "sequence_metadata": {"sequence_number": 1, "has_relief_beat": False},
                    },
                },
                {
                    "shot_index": 1,
                    "start": 5.0,
                    "end": 10.0,
                    "set": "bus_stop_morning",
                    "actors": {"male_1": {}},
                    "narrative_meta": {"retention_and_neurocognition": {"emotional_curve_state": "Spike", "camera_framing": "Close-Up"}},
                },
                {
                    "shot_index": 2,
                    "start": 10.0,
                    "end": 15.0,
                    "set": "bus_stop_morning",
                    "actors": {"male_1": {}},
                    "narrative_meta": {"retention_and_neurocognition": {"emotional_curve_state": "Spike", "camera_framing": "Close-Up"}},
                },
                {
                    "shot_index": 3,
                    "start": 15.0,
                    "end": 20.0,
                    "set": "bus_stop_morning",
                    "actors": {"male_1": {}},
                    "narrative_meta": {"retention_and_neurocognition": {"emotional_curve_state": "Spike", "camera_framing": "Close-Up"}},
                },
            ],
        }
        bp = DramaBlueprint(
            episode_id="ep_diag",
            mode="shorts_6phase",
            duration_sec=30.0,
            language="tr",
            plants_payoffs=[
                PlantPayoffItem(plant_id="p_card", plant_type=PlantType.ESTABLISHING, prop_or_detail="bus card", planted_shot_idx=0, payoff_shot_idx=None)
            ],
        )
        rep = validator.validate(base_sb, blueprint=bp, auto_heal=True)
        codes = {i.code for i in rep.issues}
        self.assertIn("EARLY_DROPOFF_RISK", codes)
        self.assertIn("COGNITIVE_FATIGUE", codes)
        self.assertIn("ORPHAN_PLANT", codes)
        self.assertTrue(rep.passed)
        # Auto-heal upgraded Shot 0 (to Spike) -> Shots 0,1,2 became 3 Spikes -> Shot 2 healed to Plateau relief
        self.assertEqual(base_sb["shots"][0]["narrative_meta"]["retention_and_neurocognition"]["camera_framing"], "Close-Up")
        self.assertEqual(base_sb["shots"][2]["narrative_meta"]["retention_and_neurocognition"]["emotional_curve_state"], "Plateau")

        # Asset lock violation triggers error (passed=False)
        bad_sb = {
            "duration_sec": 10.0,
            "sets": ["bus_stop_morning"],
            "cast": {"male_1": {}},
            "shots": [{"shot_index": 0, "set": "unknown_mars_set", "actors": {"ghost_actor": {}}}],
        }
        bad_rep = validator.validate(bad_sb, auto_heal=False)
        self.assertFalse(bad_rep.passed)
        self.assertIn("ASSET_LOCK_VIOLATION", {i.code for i in bad_rep.issues})


class TestStoryDirectorAndMixerIntegration(unittest.TestCase):
    def _sample_words(self, text: str, dur: float):
        toks = text.split()
        step = dur / max(1, len(toks))
        return {"words": [{"word": w, "start": round(i * step, 3), "end": round((i + 0.9) * step, 3)} for i, w in enumerate(toks)], "duration": dur}

    def test_build_hollywood_storyboard_short_and_long(self):
        short_text = "Ali sabah otobüs durağına koştu ama kartında yetersiz bakiye görünce şok oldu."
        sb_short = build_hollywood_storyboard(
            title="Otobüs Kartı Şoku",
            narration_text=short_text,
            speaker_timeline=[{"role": "narrator", "start_sec": 0.0, "end_sec": 24.0, "text": short_text}],
            words_data=self._sample_words(short_text, 24.0),
            duration_sec=24.0,
            lang="tr",
            aspect_ratio="9:16",
        )
        for legacy_key in ("hollywood_phases", "camera_keys", "shots", "cues", "flash_at", "kicks", "cast", "sets"):
            self.assertIn(legacy_key, sb_short)
        self.assertEqual(sb_short["drama_blueprint"]["mode"], "shorts_6phase")
        self.assertTrue(sb_short["diagnostic_report"]["passed"])
        self.assertTrue(len(sb_short["leitmotif_cues"]) >= 1)
        for sh in sb_short["shots"]:
            self.assertIn("narrative_meta", sh)

        # Long-form 260s 16:9
        long_text = " ".join(["Ali lise yıllarında otobüs sırasındayken büyük bir sır ve ihanet ortaya çıktı."] * 10)
        sb_long = build_hollywood_storyboard(
            title="18 Aylık Lise Aşkı",
            narration_text=long_text,
            speaker_timeline=[
                {"role": "narrator", "start_sec": 0.0, "end_sec": 120.0, "text": long_text},
                {"role": "male_1", "start_sec": 120.0, "end_sec": 260.0, "text": long_text},
            ],
            words_data=self._sample_words(long_text, 260.0),
            duration_sec=260.0,
            lang="tr",
            story_profile={"category": "story"},
            aspect_ratio="16:9",
        )
        self.assertEqual(sb_long["drama_blueprint"]["mode"], "long_8sequence")
        self.assertEqual(len(sb_long["drama_blueprint"]["sequences"]), 8)
        self.assertTrue(sb_long["diagnostic_report"]["passed"])
        self.assertTrue(len(sb_long["leitmotif_cues"]) >= 2)

    def test_mix_story_audio_with_leitmotif_cues(self):
        sr = 48000
        dur = 6.0
        tt = np.arange(int(sr * dur), dtype=np.float32) / sr
        voice_pcm = (np.sin(2 * np.pi * 220.0 * tt) * 0.25).astype(np.float32)

        with tempfile.TemporaryDirectory() as td:
            td_path = Path(td)
            voice_wav = td_path / "voice.wav"
            out_plain = td_path / "mix_plain.wav"
            out_leit = td_path / "mix_leit.wav"

            subprocess.run(
                ["ffmpeg", "-v", "error", "-y", "-f", "f32le", "-ar", str(sr), "-ac", "1", "-i", "-", str(voice_wav)],
                input=voice_pcm.tobytes(),
                check=True,
            )

            res_plain = mix_story_audio(
                voice_wav=voice_wav,
                cues=[{"t": 1.0, "type": "whoosh", "dur": 0.5}],
                duration_sec=dur,
                out_mix_wav=out_plain,
            )
            self.assertTrue(out_plain.exists())
            self.assertEqual(res_plain["leitmotif_count"], 0)

            res_leit = mix_story_audio(
                voice_wav=voice_wav,
                cues=[{"t": 1.0, "type": "impact", "dur": 0.5}],
                duration_sec=dur,
                out_mix_wav=out_leit,
                leitmotif_cues=[
                    {"motif": "military_brass", "trigger_sec": 2.0, "preroll_sec": 1.5, "duration_sec": 2.5, "intensity": 0.75},
                    {"motif": "relief_warm", "trigger_sec": 4.2, "preroll_sec": 0.5, "duration_sec": 1.5, "intensity": 0.55},
                ],
            )
            self.assertTrue(out_leit.exists())
            self.assertEqual(res_leit["leitmotif_count"], 2)


class TestScriptWriterPromptIntegration(unittest.TestCase):
    def test_prompt_injection_and_whatsapp_isolation(self):
        p_crayon, _, _ = _build_prompt(
            {"topic_category": "crayon_combat", "language": "en", "shorts_mode": False, "edit_options": {"video_duration": 620}},
            planned_topic="USS Zumwalt $22B Stealth Ship",
        )
        self.assertIn("HOLLYWOOD 8-SEQUENCE & SUSPENSE ARCHITECTURE", p_crayon)
        self.assertIn("Hitchcock Information Asymmetry", p_crayon)

        p_story, _, _ = _build_prompt(
            {"topic_category": "story", "language": "tr", "shorts_mode": False, "edit_options": {"video_duration": 240}},
            planned_topic="Lise Aşkı",
        )
        self.assertIn("HOLLYWOOD & TÜRK DİZİSİ ANLATI MİMARİSİ", p_story)

        # Opt-out works cleanly
        p_off, _, _ = _build_prompt(
            {"topic_category": "story", "language": "tr", "shorts_mode": False, "edit_options": {"narrative_director": False}},
            planned_topic="Lise Aşkı",
        )
        self.assertNotIn("ANLATI MİMARİSİ", p_off)

        # WhatsApp prompt remains 100% untouched
        p_wa, _, _ = _build_prompt(
            {"topic_category": "whatsapp_stories", "language": "tr", "shorts_mode": True},
            planned_topic="Komşu Kavgası",
        )
        self.assertNotIn("Save the Cat", p_wa)
        self.assertNotIn("Hitchcock", p_wa)
        self.assertNotIn("8-Sekans", p_wa)


if __name__ == "__main__":
    unittest.main()
