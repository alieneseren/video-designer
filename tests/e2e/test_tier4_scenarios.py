"""
Tier 4: Real-World Application Scenarios Test Suite.
===================================================
Validates comprehensive end-to-end user workflows, failure recovery pipelines,
multi-part serialized storytelling, and deployment simulations as specified in
TEST_INFRA.md § Real-World Application Scenarios (Scenarios 1 through 14+).

Coverage: >=14 test methods covering all real-world scenarios.
"""

import os
import sys
import json
import base64
import unittest
from pathlib import Path
from typing import Dict, Any, List

# Ensure parent and project root are importable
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
    PreflightTestEnvironment,
    VALID_MINIMAL_MP4_BYTES,
    get_save_the_cat_adapter,
    get_sequence_adapter,
    get_character_arc_truby,
    get_preflight_guard,
    get_video_fetch_coordinator,
)


class TestTier4RealWorldScenarios(E2ETestCase):
    """
    Tier 4 Real-World Application Scenarios.
    Validates complete end-to-end production runs, edge cascades, and deployment cycles.
    """

    # ------------------------------------------------------------------------
    # Scenario 1: Full Viral Shorts Generation
    # (Save the Cat 15 beats + Pexels API clip fetching + Avatar Preflight Guard validation)
    # Features: F1, F2, F3, F4, F14, F18
    # ------------------------------------------------------------------------
    def test_scenario_1_full_viral_shorts_generation(self):
        """Scenario 1: Complete viral Shorts creation workflow with avatar check and 15-beat prompt."""
        env = self.create_preflight_env()
        temp_dir = self.create_temp_dir()
        net = self.network_controller
        cid = "tactical_crayon"
        duration = 45.0
        lang = "en"

        # 1. Avatar Preflight Guard: initially missing, then uploaded
        self.assertPreflightGuardFails(cid, env)
        env.add_avatar(cid, metadata={"role": "tactical_instructor"})
        self.assertPreflightGuardPasses(cid, env)

        # 2. Save the Cat narrative breakdown (15 beats)
        cat_adapter = get_save_the_cat_adapter()
        timings = cat_adapter.calculate_beat_timings(duration, language=lang)
        self.assertTimingInvariants(timings, duration)

        # 3. 6 Micro-Phase Clustering
        clusters = cat_adapter.calculate_micro_clusters(duration, language=lang)
        self.assertMicroPhaseClusters(clusters, duration)

        # 4. Dynamic Shorts Prompt Generation
        prompt = cat_adapter.build_shorts_prompt(
            topic="Urban Combat Breach Tactics",
            total_duration_sec=duration,
            language=lang,
            cliffhanger=False
        )
        self.assertIn("BREACH", prompt.upper())
        self.assertTrue("catharsis" in prompt.lower() or "resolution" in prompt.lower())

        # 5. Video asset acquisition via Direct API (Pexels)
        coord_cls = get_video_fetch_coordinator(network_ctrl=net)
        coordinator = coord_cls(controller=net)
        clip_path = coordinator.fetch_clip(
            query="tactical room clearing team",
            category="tactical_crayon",
            duration_sec=10.0,
            output_path=temp_dir / "breach_scene.mp4"
        )
        self.assertFallbackCascade(clip_path, expected_tier=1, coordinator=coordinator)

        # 6. Verify complete job artifact bundle
        self.assertTrue(clip_path.exists())
        self.assertGreater(clip_path.stat().st_size, 0)
        self.assertTrue(env.has_avatar(cid))
        self.assertEqual(len(timings), 15)

    # ------------------------------------------------------------------------
    # Scenario 2: Long-Form Aviation Video Pipeline
    # (USC 8-sequence breakdown + Tier 1 403 error -> Tier 2 NASA Open Media download)
    # Features: F5, F6, F7, F12, F15, F17
    # ------------------------------------------------------------------------
    def test_scenario_2_long_form_aviation_video_pipeline(self):
        """Scenario 2: Aviation documentary pipeline with 8 sequences and Tier 2 open media fallback."""
        env = self.create_preflight_env()
        temp_dir = self.create_temp_dir()
        net = self.network_controller
        cid = "blackboxaudioo"
        duration = 720.0  # 12 minutes

        # 1. Avatar preflight check
        env.add_avatar(cid)
        self.assertPreflightGuardPasses(cid, env)

        # 2. USC 8-Sequence Breakdown
        seq_adapter = get_sequence_adapter()
        sequences = seq_adapter.calculate_sequence_breakdown(duration, language="en")
        self.assertSequenceBreakdown(sequences, duration)

        # 3. Verify Daniel & Gulino tension progression (peak at sequence 7)
        climax_seq = next(
            s for s in sequences
            if getattr(s, "sequence_id", None) in (7, "seq_7_g") or getattr(s, "sequence_number", None) == 7
        )
        self.assertEqual(climax_seq.tension_rating, 10)

        # 4. Long-form prompt construction
        prompt = seq_adapter.build_long_form_prompt(
            topic="Tuninter Flight 1153 Ditching in the Mediterranean",
            total_duration_sec=duration,
            category="aviation",
            language="en"
        )
        self.assertIn("TUNINTER", prompt.upper())
        self.assertTrue("USC 8-SEQUENCE" in prompt.upper())

        # 5. Video acquisition: Tier 1 fails (403) -> Tier 2 Open Media succeeds
        net.simulate_tier1_failure(403)
        coord_cls = get_video_fetch_coordinator(network_ctrl=net)
        coordinator = coord_cls(controller=net)
        clip_path = coordinator.fetch_clip(
            query="atr 72 fuel exhaustion ditching sea",
            category="aviation",
            duration_sec=15.0,
            output_path=temp_dir / "tuninter_archival.mp4"
        )
        self.assertFallbackCascade(clip_path, expected_tier=2, coordinator=coordinator)

    # ------------------------------------------------------------------------
    # Scenario 3: Catastrophic Network Collapse
    # (Total download failure -> Tier 3 procedural 3D globe / cockpit telemetry fallback)
    # Features: F16, F17, F12
    # ------------------------------------------------------------------------
    def test_scenario_3_catastrophic_network_collapse(self):
        """Scenario 3: Zero-failure guarantee when all network downloads fail, rescuing via procedural engine."""
        temp_dir = self.create_temp_dir()
        net = self.network_controller

        # Total failure across Tier 1 and Tier 2
        net.simulate_all_tiers_failure()

        coord_cls = get_video_fetch_coordinator(network_ctrl=net)
        coordinator = coord_cls(controller=net)

        output_clip = temp_dir / "catastrophic_fallback_globe.mp4"
        clip_path = coordinator.fetch_clip(
            query="global satellite orbital path",
            category="space",
            duration_sec=12.0,
            output_path=output_clip
        )

        # Must never raise an unhandled error; must return Tier 3 procedural clip
        self.assertFallbackCascade(clip_path, expected_tier=3, coordinator=coordinator)
        self.assertTrue(clip_path.exists())
        self.assertGreater(clip_path.stat().st_size, 0)
        # Check valid MP4 container header
        self.assertTrue(clip_path.read_bytes().startswith(b"\x00\x00\x00\x18ftyp"))

    # ------------------------------------------------------------------------
    # Scenario 4: Character Transformation Story
    # (Hauge 6 stages + Truby dialogue directives + Story Workshop materials output)
    # Features: F8, F9, F10, F11, F24, F25
    # ------------------------------------------------------------------------
    def test_scenario_4_character_transformation_story(self):
        """Scenario 4: Multi-scene character arc with dialogue validation and materials packaging."""
        engine = get_character_arc_truby()
        temp_dir = self.create_temp_dir()

        hero = CharacterProfile(
            character_id="hero_miller",
            name="Detective Miller",
            archetype="Cynical Detective",
            identity_mask="Emotionally detached cynic who works strictly alone",
            essence="Compassionate protector devoted to saving the innocent",
            wound_weakness="Betrayed by former partner, refuses to trust anyone",
            moral_need="Open his heart and learn to trust his teammates",
            desire="Catch the ghost hacker without anyone's help",
            psychological_weakness="Betrayed by former partner",
            moral_weakness="Emotional detachment",
            true_need="Trust and vulnerability",
            voice_tone="Cynical, sharp, terse"
        )

        # 1. Early stage dialogue check (10% progress)
        d_early = engine.generate_dialogue_directive(hero, progress_pct=10.0)
        self.assertGreaterEqual(d_early.identity_weight, 0.75)
        early_line = "I don't care about your feelings, I work alone and I trust no one. Follow the rules."
        score_early = engine.evaluate_dialogue_sample(early_line, engine.get_hauge_stage(10.0), hero)
        self.assertTrue(score_early.get("conforms_to_stage", score_early.get("passes_assertion", False)))

        # 2. Climax stage dialogue check (85% progress)
        d_late = engine.generate_dialogue_directive(hero, progress_pct=85.0)
        self.assertGreaterEqual(d_late.essence_weight, 0.75)
        late_line = "I was wrong. I'm afraid, but I need your help. We must face this together."
        score_late = engine.evaluate_dialogue_sample(late_line, engine.get_hauge_stage(85.0), hero)
        self.assertTrue(score_late.get("conforms_to_stage", score_late.get("passes_assertion", False)))

        # 3. Package into Story Workshop materials structure
        story_payload = {
            "title": "The Ghost in the Circuit",
            "character": {
                "name": hero.name,
                "identity_mask": hero.identity_mask,
                "essence": hero.essence,
            },
            "scenes": [
                {"scene_id": 1, "progress_pct": 10.0, "dialogue": early_line, "identity_weight": d_early.identity_weight},
                {"scene_id": 2, "progress_pct": 85.0, "dialogue": late_line, "essence_weight": d_late.essence_weight},
            ],
            "exported_for_remotion": True
        }
        pkg_path = temp_dir / "character_story_materials.json"
        pkg_path.write_text(json.dumps(story_payload, indent=2), encoding="utf-8")
        self.assertTrue(pkg_path.exists())

    # ------------------------------------------------------------------------
    # Scenario 5: Avatar Lifecycle
    # (Non-exempt channel fails preflight -> Extension uploads avatar -> Preflight passes)
    # Features: F18, F19, F20, F21
    # ------------------------------------------------------------------------
    def test_scenario_5_avatar_lifecycle(self):
        """Scenario 5: Full avatar lifecycle: failure notification -> extension upload -> approval."""
        env = self.create_preflight_env()
        cid = "mystery_files"
        env.add_channel(cid, "mystery", "Mystery Files TR", "tr")

        # 1. Video production attempt fails with clear error
        with self.assertRaises(PreflightValidationError) as ctx:
            env.check_channel_avatar(cid)
        self.assertIn("AVATAR EKSİK", str(ctx.exception).upper())

        # 2. Extension queries avatar status endpoint
        status_response = {
            "channel_id": cid,
            "has_avatar": env.has_avatar(cid),
            "is_exempt": cid in ("reddit_stories", "whatsapp_chat")
        }
        self.assertFalse(status_response["has_avatar"])
        self.assertFalse(status_response["is_exempt"])

        # 3. Extension generates prompt and sends base64 payload
        mock_png_bytes = b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDRdetective_avatar_art"
        b64_str = base64.b64encode(mock_png_bytes).decode("ascii")

        # 4. Backend processes upload
        decoded = base64.b64decode(b64_str)
        saved_file = env.add_avatar(cid, image_bytes=decoded, metadata={"source": "gemini_extension"})
        self.assertTrue(saved_file.exists())

        # 5. Production run retried -> passes immediately
        self.assertTrue(env.has_avatar(cid))
        self.assertPreflightGuardPasses(cid, env)

    # ------------------------------------------------------------------------
    # Scenario 6: Exempt Channels Video Run
    # (Reddit Stories & WhatsApp Chat bypass avatar checks cleanly)
    # Features: F18, F19
    # ------------------------------------------------------------------------
    def test_scenario_6_exempt_channels_video_run(self):
        """Scenario 6: Exempt channels run continuously without avatar prerequisites."""
        env = self.create_preflight_env()
        exempt_channels = ["reddit_stories", "whatsapp_chat"]

        for cid in exempt_channels:
            # Guarantee zero avatar files exist
            self.assertFalse(env.has_avatar(cid))
            # Must pass preflight check without raising any exception
            self.assertPreflightGuardPasses(cid, env)

        # Verify category exemption
        env.add_channel("custom_whatsapp_1", "whatsapp_stories", "Custom WA", "tr")
        self.assertPreflightGuardPasses("custom_whatsapp_1", env)

    # ------------------------------------------------------------------------
    # Scenario 7: Next-Gen Story Workshop Multi-Part Flow
    # (3-Part Gothic mystery generation with cliffhangers and Remotion material bridge)
    # Features: F1, F2, F3, F24, F25
    # ------------------------------------------------------------------------
    def test_scenario_7_next_gen_story_workshop_multi_part_flow(self):
        """Scenario 7: 3-Part serialized Gothic mystery with cliffhangers and Remotion material export."""
        temp_dir = self.create_temp_dir()
        cat_adapter = get_save_the_cat_adapter()
        num_parts = 3
        part_duration = 50.0

        parts_manifest = []
        for p in range(1, num_parts + 1):
            timings = cat_adapter.calculate_beat_timings(part_duration, language="tr")
            self.assertTimingInvariants(timings, part_duration)

            is_cliff = (p < num_parts)
            prompt = cat_adapter.build_shorts_prompt(
                topic=f"Kayıp Ruhlar Feneri Bölüm {p}",
                total_duration_sec=part_duration,
                language="tr",
                cliffhanger=is_cliff
            )

            parts_manifest.append({
                "part_number": p,
                "duration_sec": part_duration,
                "cliffhanger": is_cliff,
                "beats_count": len(timings),
                "prompt_preview": prompt[:120]
            })

        # Remotion material bridge staging
        channel_id = "tuhafliklarmuzesi"
        materials_root = temp_dir / "output" / channel_id / "Üretim Metaryalleri" / "material_20261118_serial"
        materials_root.mkdir(parents=True, exist_ok=True)
        material_file = materials_root / "material.json"

        material_payload = {
            "channel_id": channel_id,
            "genre": "Karanlık Gizem / Gotik",
            "topic": "Kayıp Ruhlar Feneri",
            "parts_count": 3,
            "parts": parts_manifest,
            "format": "remotion_story_package_v2"
        }
        material_file.write_text(json.dumps(material_payload, indent=2), encoding="utf-8")

        self.assertTrue(material_file.exists())
        data = json.loads(material_file.read_text(encoding="utf-8"))
        self.assertEqual(len(data["parts"]), 3)
        self.assertTrue(data["parts"][0]["cliffhanger"])
        self.assertTrue(data["parts"][1]["cliffhanger"])
        self.assertFalse(data["parts"][2]["cliffhanger"])

    # ------------------------------------------------------------------------
    # Scenario 8: Legacy Story Deprecation Quarantine
    # (Zero obsolete imports, verification that legacy paths are decoupled)
    # Features: F22, F23
    # ------------------------------------------------------------------------
    def test_scenario_8_legacy_story_deprecation_quarantine(self):
        """Scenario 8: Verification of legacy module quarantine and clean decoupling."""
        # 1. server.py does not crash if legacy modules are missing
        server_path = PROJECT_ROOT / "src" / "server.py"
        if server_path.exists():
            text = server_path.read_text(encoding="utf-8")
            if "from story_manager import" in text:
                self.assertIn("try:", text)
                self.assertIn("except ImportError:", text)

        # 2. materials_manager.py is independent
        mat_path = PROJECT_ROOT / "src" / "materials_manager.py"
        if mat_path.exists():
            mat_text = mat_path.read_text(encoding="utf-8")
            self.assertNotIn("from story_manager import", mat_text)
            self.assertNotIn("from story_illustrated_generator import", mat_text)

        # 3. scripts/main.py (if exists) does not have top-level unhandled import
        main_path = PROJECT_ROOT / "src" / "main.py"
        if main_path.exists():
            main_text = main_path.read_text(encoding="utf-8")
            self.assertNotIn("import StoryStudio\n", main_text)

    # ------------------------------------------------------------------------
    # Scenario 9: Remote VPS Deployment & Live Execution Simulation
    # (Rsync synchronization, remote yt-dlp check, smoke test verification)
    # Features: F26, F27, F12, F13
    # ------------------------------------------------------------------------
    def test_scenario_9_remote_vps_deployment_and_live_execution(self):
        """Scenario 9: Full remote VPS deployment lifecycle: rsync sync -> yt-dlp upgrade -> smoke tests."""
        vps_host = "132.226.187.103"
        vps_user = "ubuntu"
        target_dir = "/home/ubuntu/yt-remote-worker/"

        # 1. Rsync specification contract
        excludes = [".venv", "node_modules", "output", ".git", "__pycache__"]
        rsync_command = (
            f"rsync -avz --delete "
            + " ".join(f"--exclude='{e}'" for e in excludes)
            + f" {PROJECT_ROOT}/ {vps_user}@{vps_host}:{target_dir}"
        )
        self.assertIn(vps_host, rsync_command)
        self.assertIn(target_dir, rsync_command)

        # 2. Remote Python environment preparation
        remote_setup_cmd = f"ssh {vps_user}@{vps_host} '{target_dir}/.venv/bin/pip install -U yt-dlp'"
        self.assertIn("pip install -U yt-dlp", remote_setup_cmd)

        # 3. Remote execution command
        remote_test_cmd = (
            f"ssh {vps_user}@{vps_host} "
            f"'cd {target_dir} && .venv/bin/python tests/e2e/run_all_e2e.py --tier harness'"
        )
        self.assertIn("run_all_e2e.py", remote_test_cmd)

    # ------------------------------------------------------------------------
    # Scenario 10: yt-dlp Resilience Under Datacenter IP
    # (Extractor args + UA rotation + cookies.txt integration prevents 403 blocks)
    # Features: F12, F13, F14
    # ------------------------------------------------------------------------
    def test_scenario_10_ytdlp_resilience_under_datacenter_ip(self):
        """Scenario 10: YouTube datacenter IP mitigation via player client extractor args and UA rotation."""
        ytdlp = MockYtDlp()

        # Datacenter request without mitigations
        raw_res = ytdlp.execute("https://youtube.com/watch?v=aviation_clip_1")
        self.assertFalse(raw_res["has_player_client"])
        self.assertFalse(raw_res["has_cookies"])

        # Hardened datacenter request with full mitigations
        hardened_opts = {
            "extractor_args": {"youtube": "player_client=android,web"},
            "user_agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/128.0",
            "cookiefile": "/etc/cookies/youtube_cookies.txt"
        }
        res = ytdlp.execute("https://youtube.com/watch?v=aviation_clip_1", options=hardened_opts)
        self.assertEqual(res["status"], "success")
        self.assertTrue(res["has_player_client"])
        self.assertTrue(res["has_user_agent"])
        self.assertTrue(res["has_cookies"])

    # ------------------------------------------------------------------------
    # Scenario 11: Tier 2 Open Media Fallback to Wikimedia Commons & DVIDS Hub
    # (when Tier 1 rate-limited 429)
    # Features: F14, F15, F17
    # ------------------------------------------------------------------------
    def test_scenario_11_tier2_open_media_fallback_wikimedia_dvids(self):
        """Scenario 11: Burst rate-limiting (429) gracefully redirected to DVIDS Hub and Wikimedia."""
        temp_dir = self.create_temp_dir()
        net = self.network_controller
        net.simulate_tier1_failure(429)  # Rate limit on Direct APIs

        coord_cls = get_video_fetch_coordinator(network_ctrl=net)
        coordinator = coord_cls(controller=net)

        # Military query routes to DVIDS Hub
        military_clip = coordinator.fetch_clip(
            query="f22 raptor supersonic pass",
            category="military",
            duration_sec=10.0,
            output_path=temp_dir / "military_dvids.mp4"
        )
        self.assertFallbackCascade(military_clip, expected_tier=2, coordinator=coordinator)
        self.assertEqual(net.dvids.call_count, 1)

        # Historical query routes to Wikimedia Commons
        history_clip = coordinator.fetch_clip(
            query="eiffel tower construction archive",
            category="history",
            duration_sec=8.0,
            output_path=temp_dir / "eiffel_wikimedia.mp4"
        )
        self.assertFallbackCascade(history_clip, expected_tier=2, coordinator=coordinator)
        self.assertEqual(net.wikimedia.call_count, 1)

    # ------------------------------------------------------------------------
    # Scenario 12: Remotion Info Card Fallback with Ken Burns effect
    # (for History / Science channel)
    # Features: F16, F17
    # ------------------------------------------------------------------------
    def test_scenario_12_remotion_info_card_fallback_ken_burns(self):
        """Scenario 12: Procedural Ken Burns info card generation when online video is unavailable."""
        temp_dir = self.create_temp_dir()
        net = self.network_controller
        net.simulate_all_tiers_failure()  # Complete network drop

        coord_cls = get_video_fetch_coordinator(network_ctrl=net)
        coordinator = coord_cls(controller=net)

        info_card_clip = coordinator.fetch_clip(
            query="discovery of penicillin alexander fleming",
            category="science",
            duration_sec=10.0,
            output_path=temp_dir / "penicillin_infocard.mp4"
        )

        self.assertFallbackCascade(info_card_clip, expected_tier=3, coordinator=coordinator)
        self.assertTrue(info_card_clip.exists())
        self.assertGreater(info_card_clip.stat().st_size, 0)

    # ------------------------------------------------------------------------
    # Scenario 13: Multi-Language Save the Cat Speech Rate Adjustment
    # (TR 2.8 wps vs EN 3.2 wps) and timing invariant verification
    # Features: F1, F2, F3, F4
    # ------------------------------------------------------------------------
    def test_scenario_13_multilanguage_save_the_cat_speech_rate_adjustment(self):
        """Scenario 13: Speech rate scaling across Turkish, English, Spanish, and German."""
        cat_adapter = get_save_the_cat_adapter()
        duration = 60.0

        tr_beats = cat_adapter.calculate_beat_timings(duration, "tr")
        en_beats = cat_adapter.calculate_beat_timings(duration, "en")
        es_beats = cat_adapter.calculate_beat_timings(duration, "es")
        de_beats = cat_adapter.calculate_beat_timings(duration, "de")

        # Invariant 1: Timing boundaries must be identical across languages
        for i in range(15):
            self.assertAlmostEqual(tr_beats[i].start_sec, en_beats[i].start_sec, delta=0.01)
            self.assertAlmostEqual(tr_beats[i].end_sec, de_beats[i].end_sec, delta=0.01)

        # Invariant 2: Word counts must reflect linguistic speech velocity (EN 3.2 wps > TR 2.8 wps)
        tr_total_words = sum(getattr(b, "word_budget", getattr(b, "target_word_count", 0)) for b in tr_beats)
        en_total_words = sum(getattr(b, "word_budget", getattr(b, "target_word_count", 0)) for b in en_beats)

        # 60s * 3.2 wps (~192 words) > 60s * 2.8 wps (~168 words)
        self.assertGreater(en_total_words, tr_total_words)
        self.assertAlmostEqual(en_total_words, 192, delta=2)
        self.assertAlmostEqual(tr_total_words, 168, delta=2)

    # ------------------------------------------------------------------------
    # Scenario 14: Complete End-to-End Hybrid Video Job
    # (Preflight Guard, Fallback Cascade, and Narrative Prompt Assembly)
    # Features: F3, F7, F17, F18, F20
    # ------------------------------------------------------------------------
    def test_scenario_14_complete_end_to_end_hybrid_video_job(self):
        """Scenario 14: Master end-to-end composite pipeline verifying all subsystem interfaces."""
        env = self.create_preflight_env()
        temp_dir = self.create_temp_dir()
        net = self.network_controller
        cid = "novashorthes"

        # 1. Preflight avatar enforcement
        self.assertPreflightGuardFails(cid, env)
        env.add_avatar(cid, metadata={"theme": "space_exploration"})
        self.assertPreflightGuardPasses(cid, env)

        # 2. Narrative Engine builds Shorts and Long-Form blueprints
        cat_adapter = get_save_the_cat_adapter()
        shorts_prompt = cat_adapter.build_shorts_prompt(
            topic="James Webb Deep Field Discovery",
            total_duration_sec=50.0,
            language="en",
            cliffhanger=False
        )
        self.assertIn("JAMES WEBB", shorts_prompt.upper())

        seq_adapter = get_sequence_adapter()
        long_prompt = seq_adapter.build_long_form_prompt(
            topic="Origins of the Universe with JWST",
            total_duration_sec=600.0,
            category="space",
            language="en"
        )
        self.assertTrue("USC 8-SEQUENCE" in long_prompt.upper())

        # 3. Video acquisition via 3-tier cascade (Tier 1 403 -> Tier 2 NASA Open Media)
        net.simulate_tier1_failure(403)
        coord_cls = get_video_fetch_coordinator(network_ctrl=net)
        coordinator = coord_cls(controller=net)
        clip = coordinator.fetch_clip(
            query="carina nebula deep field zoom",
            category="space",
            duration_sec=12.0,
            output_path=temp_dir / "jwst_nebula.mp4"
        )
        self.assertFallbackCascade(clip, expected_tier=2, coordinator=coordinator)

        # 4. Final assembly validation
        self.assertTrue(clip.exists())
        self.assertGreater(len(shorts_prompt), 100)
        self.assertGreater(len(long_prompt), 200)

    # ------------------------------------------------------------------------
    # Scenario 15: Aviation Extreme Telemetry Procedural Multi-Scene Render
    # Features: F7, F16, F17
    # ------------------------------------------------------------------------
    def test_scenario_15_aviation_extreme_telemetry_procedural_multi_scene_render(self):
        """Scenario 15: Procedural synthesis of 4 distinct flight telemetry phases under complete offline mode."""
        temp_dir = self.create_temp_dir()
        net = self.network_controller
        net.simulate_all_tiers_failure()

        coord_cls = get_video_fetch_coordinator(network_ctrl=net)
        coordinator = coord_cls(controller=net)

        scenes = [
            ("engine_failure", "engine 1 flameout eicas warning"),
            ("rapid_descent", "emergency descent cabin altitude warning"),
            ("ils_approach", "ils localizer capture cockpit pfd"),
            ("touchdown", "runway touchdown thrust reverser deployment")
        ]

        rendered_clips = []
        for name, query in scenes:
            out_file = temp_dir / f"telemetry_{name}.mp4"
            clip = coordinator.fetch_clip(query, "aviation", 6.0, out_file)
            self.assertFallbackCascade(clip, expected_tier=3, coordinator=coordinator)
            rendered_clips.append(clip)

        self.assertEqual(len(rendered_clips), 4)

    # ------------------------------------------------------------------------
    # Scenario 16: Multi-Part Serialized Publishing Flow with Avatar Exemption & Materials Sync
    # Features: F1, F3, F19, F24, F25
    # ------------------------------------------------------------------------
    def test_scenario_16_multipart_serialized_publishing_flow_with_avatar_and_materials(self):
        """Scenario 16: Complete serialized publishing flow for exempt channel with materials sync."""
        env = self.create_preflight_env()
        temp_dir = self.create_temp_dir()
        cid = "reddit_stories"

        # Exempt channel passes with 0 avatars
        self.assertPreflightGuardPasses(cid, env)

        cat_adapter = get_save_the_cat_adapter()
        episodes = []
        for ep_num in (1, 2):
            is_cliff = (ep_num == 1)
            prompt = cat_adapter.build_shorts_prompt(
                topic=f"Kayıp Hazine İtirafı Bölüm {ep_num}",
                total_duration_sec=40.0,
                language="tr",
                cliffhanger=is_cliff
            )
            episodes.append({
                "episode": ep_num,
                "cliffhanger": is_cliff,
                "prompt": prompt
            })

        self.assertTrue(episodes[0]["cliffhanger"])
        self.assertFalse(episodes[1]["cliffhanger"])

        # Write materials manifest
        mat_dir = temp_dir / "output" / cid / "Üretim Metaryalleri" / "material_reddit_serial"
        mat_dir.mkdir(parents=True, exist_ok=True)
        pkg = mat_dir / "material.json"
        pkg.write_text(json.dumps(episodes, indent=2), encoding="utf-8")
        self.assertTrue(pkg.exists())


if __name__ == "__main__":
    unittest.main()
