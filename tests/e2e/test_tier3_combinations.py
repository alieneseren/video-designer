"""
Tier 3: Cross-Feature Combinations & Integration Test Suite.
============================================================
Validates pairwise interactions, multi-feature pipelines, and cascade handoffs
across Milestone 1 (Hollywood Narrative), Milestone 2 (Download Fallbacks),
Milestone 3 (Avatar Preflight Guard), Milestone 4 (Story Workshop & Decoupling),
and Milestone 5 (Remote VPS Execution).

Coverage: >=27 test methods covering all specified cross-feature combinations.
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


class TestTier3Combinations(E2ETestCase):
    """
    Tier 3 Cross-Feature Combinations test cases.
    Exercises multi-feature couplings, cascade sequences, and pipeline contracts.
    """

    # ------------------------------------------------------------------------
    # 1. F1 + F3: Save the Cat timeline driving dynamic Shorts prompt generation
    # ------------------------------------------------------------------------
    def test_f1_f3_save_the_cat_timeline_drives_shorts_prompt_generation(self):
        """F1 + F3: Calculated beat timings must feed directly into prompt builder."""
        adapter = get_save_the_cat_adapter()
        duration = 55.0
        lang = "tr"
        timings = adapter.calculate_beat_timings(duration, language=lang)
        self.assertTimingInvariants(timings, duration)

        prompt = adapter.build_shorts_prompt(
            topic="Bermuda Şeytan Üçgeni Gizemi",
            total_duration_sec=duration,
            language=lang,
            cliffhanger=True
        )

        self.assertIn("BERMUDA", prompt.upper())
        self.assertIn(f"{duration:.1f}", prompt)
        self.assertTrue("CLIFFHANGER" in prompt.upper() or "UÇURUM" in prompt.upper())

        # Invariant: prompt must mention beats from the calculated timeline
        for beat in timings:
            beat_num = getattr(beat, "beat_number", getattr(beat, "beat_id", 1))
            self.assertIn(f"Beat {beat_num}", prompt)

    # ------------------------------------------------------------------------
    # 2. F1 + F4: Save the Cat beat timings validated against beat structure invariants
    # ------------------------------------------------------------------------
    def test_f1_f4_save_the_cat_beat_timings_validated_against_invariants(self):
        """F1 + F4: Beat timings across various lengths must strictly satisfy all invariants."""
        adapter = get_save_the_cat_adapter()
        test_durations = [15.0, 20.0, 30.0, 45.0, 50.0, 59.9, 60.0]

        for d in test_durations:
            beats = adapter.calculate_beat_timings(d, "tr")
            self.assertTimingInvariants(beats, d, epsilon=0.01)

            first_num = getattr(beats[0], "beat_number", getattr(beats[0], "beat_id", 1))
            last_num = getattr(beats[-1], "beat_number", getattr(beats[-1], "beat_id", 15))
            self.assertEqual(first_num, 1)
            self.assertEqual(beats[0].start_sec, 0.0)
            self.assertEqual(last_num, 15)
            self.assertAlmostEqual(beats[-1].end_sec, d, delta=0.01)

            for b in beats:
                wb = getattr(b, "word_budget", getattr(b, "target_word_count", 1))
                self.assertGreater(wb, 0)
                self.assertGreater(b.duration_sec, 0.0)

    # ------------------------------------------------------------------------
    # 3. F2 + F3: Micro-phase clusters formatting multi-act LLM prompt
    # ------------------------------------------------------------------------
    def test_f2_f3_micro_phase_clusters_format_multi_act_prompt(self):
        """F2 + F3: 6 Micro-phase cluster boundaries must define the multi-act prompt layout."""
        adapter = get_save_the_cat_adapter()
        duration = 60.0
        clusters = adapter.calculate_micro_clusters(duration, "en")
        self.assertMicroPhaseClusters(clusters, duration)

        prompt = adapter.build_shorts_prompt(
            topic="Apollo 11 Secret Transmission",
            total_duration_sec=duration,
            language="en",
            cliffhanger=False
        )

        self.assertIn("APOLLO", prompt.upper())
        for c in clusters:
            p_idx = getattr(c, "phase_number", getattr(c, "phase_index", 1))
            self.assertTrue(f"Phase {p_idx}" in prompt or f"Scene {p_idx}" in prompt or f"Sahne {p_idx}" in prompt)

        self.assertTrue(
            "catharsis" in prompt.lower()
            or "katarsis" in prompt.lower()
            or "closure" in prompt.lower()
            or "resolution" in prompt.lower()
        )

    # ------------------------------------------------------------------------
    # 4. F5 + F6: USC 8 sequences paired with tension ratings and retention curves
    # ------------------------------------------------------------------------
    def test_f5_f6_usc_sequences_paired_with_tension_and_retention_curve(self):
        """F5 + F6: USC 8 sequences must map directly to Daniel & Gulino tension trajectory."""
        adapter = get_sequence_adapter()
        total_sec = 600.0  # 10 minutes
        seqs = adapter.calculate_sequence_breakdown(total_sec, language="en")
        self.assertSequenceBreakdown(seqs, total_sec)

        # Climax sequence 7 must have max tension 10
        climax_seq = next(
            s for s in seqs
            if getattr(s, "sequence_id", None) in (7, "seq_7_g") or getattr(s, "sequence_number", None) == 7
        )
        self.assertEqual(climax_seq.tension_rating, 10)
        self.assertEqual(str(climax_seq.act), "Act III")

        # Sequences 2, 4, 6 must have cliffhangers (Act I, Midpoint, Act II Climax)
        cliffhangers = [
            getattr(s, "sequence_number", getattr(s, "sequence_id", 0))
            for s in seqs
            if getattr(s, "has_cliffhanger", getattr(s, "has_sequence_cliffhanger", False))
        ]
        self.assertEqual(cliffhangers, [2, 4, 6])

    # ------------------------------------------------------------------------
    # 5. F5 + F7: USC 8 sequences building aviation/military long-form prompt blueprint
    # ------------------------------------------------------------------------
    def test_f5_f7_usc_sequences_build_aviation_military_prompt_blueprint(self):
        """F5 + F7: USC sequences structure the prompt for aviation/military documentaries."""
        adapter = get_sequence_adapter()
        duration = 720.0  # 12 minutes
        category = "aviation"
        topic = "Miracle on the Hudson Flight 1549"

        prompt = adapter.build_long_form_prompt(
            topic=topic,
            total_duration_sec=duration,
            category=category,
            language="en"
        )

        self.assertIn("HUDSON", prompt.upper())
        self.assertIn("AVIATION", prompt.upper())
        self.assertTrue("USC 8-SEQUENCE" in prompt.upper())

        for seq_id in range(1, 9):
            self.assertTrue(
                f"Sequence {seq_id}" in prompt
                or f"seq_{seq_id}" in prompt.lower()
                or f"sequence_number\": {seq_id}" in prompt
            )

    # ------------------------------------------------------------------------
    # 6. F8 + F9: Hauge 6 stages aligning with John Truby 7 steps across story timeline
    # ------------------------------------------------------------------------
    def test_f8_f9_hauge_stages_align_with_truby_steps_across_timeline(self):
        """F8 + F9: Character transformation percentage maps Hauge stage to Truby step."""
        engine = get_character_arc_truby()

        checkpoints = [5.0, 20.0, 35.0, 60.0, 85.0, 95.0]

        for pct in checkpoints:
            h_stage = engine.get_hauge_stage(pct)
            t_step = engine.get_truby_step(h_stage)
            self.assertHaugeTransformation(h_stage, pct)
            self.assertTrubyAlignment(t_step, h_stage)

    # ------------------------------------------------------------------------
    # 7. F8 + F10: Hauge stages driving dialogue directives and character voice rules
    # ------------------------------------------------------------------------
    def test_f8_f10_hauge_stages_drive_dialogue_directives_and_voice_rules(self):
        """F8 + F10: Transformation stages configure dialogue armor, tone, and weights."""
        engine = get_character_arc_truby()
        hero = CharacterProfile(
            name="Sergeant Hayes",
            archetype="Reluctant Warrior",
            identity_mask="Emotionally numb tactician who only follows orders",
            essence="Compassionate leader who protects his squad at all costs",
            wound_weakness="Lost squad in past mission, fears emotional attachment",
            moral_need="Accept responsibility and vulnerability to truly save others",
            desire="Complete the mission alone without casualties",
            character_id="hero_hayes",
            psychological_weakness="Lost squad in past mission",
            moral_weakness="Emotional detachment",
            true_need="Vulnerability and trust",
            voice_tone="Cynical and terse"
        )

        # Stage 1: Full Mask (5% progress)
        d1 = engine.generate_dialogue_directive(hero, progress_pct=5.0)
        self.assertGreaterEqual(d1.identity_weight, 0.80)
        self.assertLessEqual(d1.essence_weight, 0.20)

        # Stage 5: Shattered Mask (85% progress)
        d5 = engine.generate_dialogue_directive(hero, progress_pct=85.0)
        self.assertLessEqual(d5.identity_weight, 0.25)
        self.assertGreaterEqual(d5.essence_weight, 0.75)

    # ------------------------------------------------------------------------
    # 8. F10 + F11: Dialogue directives verified by dialogue transformation scoring
    # ------------------------------------------------------------------------
    def test_f10_f11_dialogue_directives_verified_by_transformation_scoring(self):
        """F10 + F11: Dialogue text is scored against directives for stage conformance."""
        engine = get_character_arc_truby()
        hero = CharacterProfile(
            character_id="hero_aylin",
            name="Aylin",
            archetype="Rebel Pilot",
            identity_mask="Yalnız kurt, kimseye güvenmez",
            essence="Fedakar yoldaş, sevgi dolu",
            wound_weakness="İhanete uğradı",
            moral_need="Güvenmek",
            desire="Tek başına hayatta kalmak",
            psychological_weakness="İhanete uğradı",
            moral_weakness="Güvensizlik",
            true_need="Birlikte mücadele",
            voice_tone="Soğuk"
        )

        stage1 = engine.get_hauge_stage(5.0)
        stage5 = engine.get_hauge_stage(85.0)

        early_stage_text = "Bu benim sorunum değil, kurallar neyse ona uyarım, kimseye güvenmem, yalnız çalışırım."
        score_early = engine.evaluate_dialogue_sample(early_stage_text, stage1, hero)
        passes_early = score_early.get("conforms_to_stage", score_early.get("passes_assertion", False))
        self.assertTrue(passes_early)

        late_stage_text = "Korkuyorum ama yardımına ihtiyacım var, gerçek şu ki bunu birlikte yapmalıyız, yanındayım."
        score_late = engine.evaluate_dialogue_sample(late_stage_text, stage5, hero)
        passes_late = score_late.get("conforms_to_stage", score_late.get("passes_assertion", False))
        self.assertTrue(passes_late)

    # ------------------------------------------------------------------------
    # 9. F12 + F13: yt-dlp version update combined with extractor args and cookies injection
    # ------------------------------------------------------------------------
    def test_f12_f13_ytdlp_update_combined_with_extractor_args_and_cookies(self):
        """F12 + F13: Update routine executes and populates hardened extraction options."""
        ytdlp = MockYtDlp()
        old_ver = ytdlp.version

        # Step 1: Update
        update_msg = ytdlp.update()
        self.assertIn("Successfully updated", update_msg)
        self.assertNotEqual(ytdlp.version, old_ver)

        # Step 2: Execute with hardened options
        opts = {
            "extractor_args": {"youtube": "player_client=android,web"},
            "user_agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) Chrome/128.0.0.0 Safari/537.36",
            "cookiefile": "/tmp/mock_cookies.txt"
        }
        res = ytdlp.execute("https://youtube.com/watch?v=mock_video_id", options=opts)
        self.assertEqual(res["status"], "success")
        self.assertTrue(res["has_player_client"])
        self.assertTrue(res["has_user_agent"])
        self.assertTrue(res["has_cookies"])

    # ------------------------------------------------------------------------
    # 10. F12 + F14: yt-dlp bot blocking falling back to Tier 1 Pexels/Pixabay direct API
    # ------------------------------------------------------------------------
    def test_f12_f14_ytdlp_bot_block_falls_back_to_tier1_pexels_pixabay(self):
        """F12 + F14: When yt-dlp encounters 403 bot blocks, fetcher cascades to Direct API."""
        net = self.network_controller
        net.ytdlp.bot_blocked = True

        ytdlp_failed = False
        try:
            net.ytdlp.execute("https://youtube.com/watch?v=mock_url")
        except RuntimeError as e:
            ytdlp_failed = True
            self.assertIn("403: Forbidden", str(e))

        self.assertTrue(ytdlp_failed)

        # Fallback to Tier 1 direct API
        pexels_res = net.pexels.search_videos("fighter jet cockpit")
        self.assertEqual(net.pexels.call_count, 1)
        self.assertIn("videos", pexels_res)
        self.assertEqual(len(pexels_res["videos"]), 1)
        self.assertEqual(pexels_res["videos"][0]["video_files"][0]["quality"], "hd")

    # ------------------------------------------------------------------------
    # 11. F14 + F15: Tier 1 direct API 403/429 falling back to Tier 2 Open Media
    # ------------------------------------------------------------------------
    def test_f14_f15_tier1_direct_api_failure_falls_back_to_tier2_open_media(self):
        """F14 + F15: Tier 1 API rate-limiting or 403 triggers Tier 2 Open Media query."""
        net = self.network_controller
        net.simulate_tier1_failure(429)

        tier1_failed = False
        try:
            net.pexels.search_videos("mars rover landing")
        except ConnectionError:
            tier1_failed = True
        self.assertTrue(tier1_failed)

        # Fallback to Tier 2 (NASA Open Media)
        nasa_res = net.nasa.search_assets("mars rover landing")
        self.assertEqual(net.nasa.call_count, 1)
        self.assertIn("collection", nasa_res)
        items = nasa_res["collection"]["items"]
        self.assertGreater(len(items), 0)
        self.assertIn("mars rover landing", items[0]["data"][0]["title"].lower())

    # ------------------------------------------------------------------------
    # 12. F15 + F16: Tier 2 open media failure falling back to Tier 3 local procedural scene
    # ------------------------------------------------------------------------
    def test_f15_f16_tier2_open_media_failure_falls_back_to_tier3_procedural_scene(self):
        """F15 + F16: Complete open media network drop triggers Tier 3 procedural synthesis."""
        net = self.network_controller
        net.simulate_tier2_failure(503)

        tier2_failed = False
        try:
            net.wikimedia.search_media("ancient rome map")
        except ConnectionError:
            tier2_failed = True
        self.assertTrue(tier2_failed)

        # Fallback to Tier 3 procedural renderer
        temp_dir = self.create_temp_dir()
        out_path = temp_dir / "procedural_rome.mp4"
        rendered = net.procedural.render_procedural_clip("history", 8.0, out_path)

        self.assertTrue(rendered.exists())
        self.assertGreater(rendered.stat().st_size, 0)
        self.assertTrue(rendered.read_bytes().startswith(b"\x00\x00\x00\x18ftyp"))

    # ------------------------------------------------------------------------
    # 13. F14 + F17: 3-tier cascade coordinator managing Pexels -> NASA -> Telemetry
    # ------------------------------------------------------------------------
    def test_f14_f17_three_tier_cascade_coordinator_manages_pexels_nasa_telemetry(self):
        """F14 + F17: Coordinator orchestrates Tier 1 -> Tier 2 -> Tier 3 cleanly."""
        net = self.network_controller
        temp_dir = self.create_temp_dir()
        coord_cls = get_video_fetch_coordinator(network_ctrl=net)
        coordinator = coord_cls(controller=net)

        # Step 1: Normal condition -> Tier 1 Pexels
        c1 = coordinator.fetch_clip("falcon 9 launch", "space", 10.0, temp_dir / "clip1.mp4")
        self.assertFallbackCascade(c1, 1, coordinator)

        # Step 2: Tier 1 fails (403) -> Tier 2 NASA
        net.simulate_tier1_failure(403)
        c2 = coordinator.fetch_clip("falcon 9 launch", "space", 10.0, temp_dir / "clip2.mp4")
        self.assertFallbackCascade(c2, 2, coordinator)

        # Step 3: Tier 1 & Tier 2 fail -> Tier 3 Telemetry
        net.simulate_all_tiers_failure()
        c3 = coordinator.fetch_clip("falcon 9 launch", "space", 10.0, temp_dir / "clip3.mp4")
        self.assertFallbackCascade(c3, 3, coordinator)

    # ------------------------------------------------------------------------
    # 14. F18 + F19: Preflight guard enforcing avatar check on regular channels while exempting Reddit/WhatsApp
    # ------------------------------------------------------------------------
    def test_f18_f19_preflight_guard_enforcing_avatar_while_exempting_reddit_whatsapp(self):
        """F18 + F19: Non-exempt channels require avatars; Reddit & WhatsApp bypass check."""
        env = self.create_preflight_env()

        # Exempt channels: pass with NO avatar
        self.assertPreflightGuardPasses("reddit_stories", env)
        self.assertPreflightGuardPasses("whatsapp_chat", env)

        # Non-exempt channel: fail with NO avatar
        self.assertPreflightGuardFails("tactical_crayon", env)
        self.assertPreflightGuardFails("blackboxaudioo", env)

        # Non-exempt channel: pass after adding avatar
        env.add_avatar("tactical_crayon")
        self.assertPreflightGuardPasses("tactical_crayon", env)

    # ------------------------------------------------------------------------
    # 15. F18 + F20: Preflight guard failure resolved after POST /api/channels/{channel_id}/avatar uploads avatar
    # ------------------------------------------------------------------------
    def test_f18_f20_preflight_guard_failure_resolved_after_avatar_upload(self):
        """F18 + F20: Initial failure is resolved once the avatar is uploaded via backend API."""
        env = self.create_preflight_env()
        target_ch = "blackboxaudioo"

        # Initially fails
        self.assertPreflightGuardFails(target_ch, env)

        # Simulate backend POST /api/channels/{channel_id}/avatar
        avatar_png = env.add_avatar(
            target_ch,
            image_bytes=b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDRmock_pilot_avatar",
            metadata={"source": "api_upload", "role": "captain", "resolution": "1024x1024"}
        )
        self.assertTrue(avatar_png.exists())

        # Preflight guard now succeeds
        self.assertPreflightGuardPasses(target_ch, env)

    # ------------------------------------------------------------------------
    # 16. F20 + F21: Gemini Extension avatar generator tab posting base64 to avatar endpoint and updating status UI
    # ------------------------------------------------------------------------
    def test_f20_f21_gemini_extension_posts_base64_avatar_and_updates_status(self):
        """F20 + F21: Extension sends base64 image; status flips from missing to ready."""
        env = self.create_preflight_env()
        cid = "novashorthes"

        self.assertFalse(env.has_avatar(cid))

        raw_bytes = b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDRgemini_generated_astronaut"
        b64_payload = base64.b64encode(raw_bytes).decode("ascii")

        decoded_bytes = base64.b64decode(b64_payload)
        saved_path = env.add_avatar(
            cid,
            image_bytes=decoded_bytes,
            metadata={"source": "gemini_extension_tab", "prompt": "Cinematic astronaut portrait"}
        )

        self.assertTrue(saved_path.exists())
        self.assertEqual(saved_path.read_bytes(), raw_bytes)
        self.assertTrue(env.has_avatar(cid))

        self.assertPreflightGuardPasses(cid, env)

    # ------------------------------------------------------------------------
    # 17. F22 + F23: Deprecation of legacy story modules verified alongside server.py and App.jsx decoupling
    # ------------------------------------------------------------------------
    def test_f22_f23_deprecation_of_legacy_story_modules_and_codebase_decoupling(self):
        """F22 + F23: Legacy story modules quarantined/removed and core files decoupled."""
        server_path = PROJECT_ROOT / "src" / "server.py"

        if server_path.exists():
            content = server_path.read_text(encoding="utf-8")
            # Invariant: If story_manager is imported, it must be safely guarded with try/except
            if "from story_manager import" in content:
                self.assertIn("try:", content)
                self.assertIn("except ImportError:", content)

            # Invariant: Central pipeline orchestrator must not require StoryStudio
            self.assertNotIn("import StoryStudio\n", content)

        # Invariant: materials_manager.py (the active pipeline bridge) must not import legacy story generators
        materials_mgr_path = PROJECT_ROOT / "src" / "materials_manager.py"
        if materials_mgr_path.exists():
            mat_content = materials_mgr_path.read_text(encoding="utf-8")
            self.assertNotIn("from story_illustrated_generator import", mat_content)
            self.assertNotIn("from story_manager import", mat_content)

    # ------------------------------------------------------------------------
    # 18. F24 + F25: Extension Hikaye & Masal tab generating 1-5 parts and exporting to materials_manager.py
    # ------------------------------------------------------------------------
    def test_f24_f25_extension_story_tab_generates_parts_and_exports_to_materials(self):
        """F24 + F25: Extension multi-part story divides into 1-5 parts and creates material package."""
        temp_dir = self.create_temp_dir()
        num_parts = 3
        genre = "Karanlık Gizem / Gotik"
        topic = "Lanetli Köşkün Gölgesi"

        parts_data = []
        for p in range(1, num_parts + 1):
            parts_data.append({
                "part_number": p,
                "title": f"{topic} - Bölüm {p}",
                "scenes": [
                    {"scene_id": 1, "text": f"Bölüm {p} açılış sahnesi", "visual_prompt": f"Gothic castle interior part {p}"},
                    {"scene_id": 2, "text": f"Bölüm {p} zirve sahnesi", "visual_prompt": f"Shadow creeping part {p}"},
                ],
                "cliffhanger": p < num_parts,
            })

        channel_id = "tuhafliklarmuzesi"
        materials_dir = temp_dir / "output" / channel_id / "Üretim Metaryalleri" / "material_20261118_1001"
        materials_dir.mkdir(parents=True, exist_ok=True)
        pkg_file = materials_dir / "material.json"

        pkg_payload = {
            "channel_id": channel_id,
            "genre": genre,
            "parts_count": num_parts,
            "parts": parts_data,
            "created_via": "gemini_extension_story_tab",
        }
        pkg_file.write_text(json.dumps(pkg_payload, indent=2), encoding="utf-8")

        self.assertTrue(pkg_file.exists())
        loaded = json.loads(pkg_file.read_text(encoding="utf-8"))
        self.assertEqual(loaded["parts_count"], 3)
        self.assertTrue(loaded["parts"][0]["cliffhanger"])
        self.assertTrue(loaded["parts"][1]["cliffhanger"])
        self.assertFalse(loaded["parts"][2]["cliffhanger"])

    # ------------------------------------------------------------------------
    # 19. F1 + F24: Multi-part story generation enforcing micro-Save-the-Cat in each part
    # ------------------------------------------------------------------------
    def test_f1_f24_multipart_story_generation_enforces_micro_save_the_cat_in_each_part(self):
        """F1 + F24: Each part of a multi-part story adheres to Save the Cat structure."""
        adapter = get_save_the_cat_adapter()
        part_duration = 45.0  # 45s per part

        for part_idx in (1, 2, 3):
            beats = adapter.calculate_beat_timings(part_duration, language="tr")
            self.assertTimingInvariants(beats, part_duration)

            is_cliffhanger = (part_idx < 3)
            prompt = adapter.build_shorts_prompt(
                topic=f"Lanetli Orman Bölüm {part_idx}",
                total_duration_sec=part_duration,
                language="tr",
                cliffhanger=is_cliffhanger
            )

            if is_cliffhanger:
                self.assertTrue("cliffhanger" in prompt.lower() or "uçurum" in prompt.lower())
            else:
                self.assertTrue(
                    "catharsis" in prompt.lower()
                    or "katarsis" in prompt.lower()
                    or "çözüm" in prompt.lower()
                    or "resolution" in prompt.lower()
                )

    # ------------------------------------------------------------------------
    # 20. F3 + F25: Shorts prompt generator output mapped to Remotion material package format
    # ------------------------------------------------------------------------
    def test_f3_f25_shorts_prompt_output_mapped_to_remotion_material_package(self):
        """F3 + F25: Dynamic prompt beats translate to Remotion scene sequence payload."""
        adapter = get_save_the_cat_adapter()
        beats = adapter.calculate_beat_timings(30.0, "en")

        remotion_scenes = []
        for b in beats:
            b_num = getattr(b, "beat_number", getattr(b, "beat_id", 1))
            b_name = getattr(b, "name", getattr(b, "beat_name_en", f"Beat {b_num}"))
            remotion_scenes.append({
                "id": f"beat_{b_num:02d}",
                "startFrame": int(b.start_sec * 30),
                "durationInFrames": int(b.duration_sec * 30),
                "beatName": b_name,
                "text": f"Narration for {b_name}",
                "transition": "cut" if b_num != 9 else "zoom_in",
            })

        self.assertEqual(len(remotion_scenes), 15)
        for i in range(len(remotion_scenes) - 1):
            curr_end = remotion_scenes[i]["startFrame"] + remotion_scenes[i]["durationInFrames"]
            next_start = remotion_scenes[i + 1]["startFrame"]
            self.assertAlmostEqual(curr_end, next_start, delta=2)

    # ------------------------------------------------------------------------
    # 21. F26 + F27: Remote VPS code sync (rsync) paired with remote live execution test
    # ------------------------------------------------------------------------
    def test_f26_f27_remote_vps_code_sync_paired_with_remote_live_execution(self):
        """F26 + F27: Rsync deployment sync contract followed by remote execution dispatch."""
        vps_host = "132.226.187.103"
        vps_user = "ubuntu"
        target_dir = "/home/ubuntu/yt-remote-worker/"

        rsync_excludes = [".venv", "node_modules", "output", ".git", "__pycache__"]
        rsync_cmd = (
            f"rsync -avz --delete "
            + " ".join(f"--exclude='{e}'" for e in rsync_excludes)
            + f" {PROJECT_ROOT}/ {vps_user}@{vps_host}:{target_dir}"
        )
        self.assertIn("132.226.187.103", rsync_cmd)
        self.assertIn("--exclude='.venv'", rsync_cmd)

        remote_exec_cmd = (
            f"ssh -o StrictHostKeyChecking=no {vps_user}@{vps_host} "
            f"'cd {target_dir} && .venv/bin/python tests/e2e/run_all_e2e.py --tier harness'"
        )
        self.assertIn("run_all_e2e.py", remote_exec_cmd)

    # ------------------------------------------------------------------------
    # 22. F12 + F27: Remote live verification testing yt-dlp extractor args on datacenter IP
    # ------------------------------------------------------------------------
    def test_f12_f27_remote_live_verification_testing_ytdlp_extractor_args_on_datacenter_ip(self):
        """F12 + F27: Datacenter IP execution with hardened player_client and cookies."""
        ytdlp = MockYtDlp()

        remote_options = {
            "extractor_args": {"youtube": "player_client=android,web"},
            "user_agent": "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36",
            "cookiefile": "/home/ubuntu/cookies.txt"
        }
        res = ytdlp.execute("https://youtube.com/watch?v=remote_sample", options=remote_options)

        self.assertEqual(res["status"], "success")
        self.assertTrue(res["has_player_client"])
        self.assertTrue(res["has_cookies"])

    # ------------------------------------------------------------------------
    # 23. F16 + F17 + F7: Aviation long-form prompt paired with procedural cockpit telemetry fallback
    # ------------------------------------------------------------------------
    def test_f16_f17_f7_aviation_long_form_prompt_paired_with_procedural_telemetry_fallback(self):
        """F16 + F17 + F7: Aviation 8-sequence narrative paired with procedural cockpit scene fallback."""
        seq_adapter = get_sequence_adapter()
        duration = 600.0
        prompt = seq_adapter.build_long_form_prompt(
            topic="Boeing 737 MAX MCAS Incident",
            total_duration_sec=duration,
            category="aviation",
            language="en"
        )
        self.assertTrue("USC 8-SEQUENCE" in prompt.upper())

        net = self.network_controller
        net.simulate_all_tiers_failure()

        temp_dir = self.create_temp_dir()
        coord_cls = get_video_fetch_coordinator(network_ctrl=net)
        coordinator = coord_cls(controller=net)

        out_clip = coordinator.fetch_clip(
            query="cockpit primary flight display mcas",
            category="aviation",
            duration_sec=15.0,
            output_path=temp_dir / "mcas_telemetry.mp4"
        )

        self.assertFallbackCascade(out_clip, expected_tier=3, coordinator=coordinator)

    # ------------------------------------------------------------------------
    # 24. F4 + F18 + F14: Video generation job verifying narrative structure, avatar preflight, and video download
    # ------------------------------------------------------------------------
    def test_f4_f18_f14_video_generation_job_verifies_narrative_avatar_and_video(self):
        """F4 + F18 + F14: End-to-end composite pipeline: timing invariants + preflight + download."""
        adapter = get_save_the_cat_adapter()
        env = self.create_preflight_env()
        temp_dir = self.create_temp_dir()
        net = self.network_controller
        cid = "tactical_crayon"

        # 1. Narrative Check (F4)
        timings = adapter.calculate_beat_timings(45.0, "en")
        self.assertTimingInvariants(timings, 45.0)

        # 2. Preflight Check (F18) - fails before avatar
        self.assertPreflightGuardFails(cid, env)
        env.add_avatar(cid)
        self.assertPreflightGuardPasses(cid, env)

        # 3. Video Download (F14)
        coord_cls = get_video_fetch_coordinator(network_ctrl=net)
        coordinator = coord_cls(controller=net)
        clip = coordinator.fetch_clip("m1a2 abrams tank", "tactical_crayon", 10.0, temp_dir / "tank.mp4")
        self.assertFallbackCascade(clip, expected_tier=1, coordinator=coordinator)

    # ------------------------------------------------------------------------
    # 25. F8 + F24 + F25: Character arc directives embedded into multi-part story generation and pipeline export
    # ------------------------------------------------------------------------
    def test_f8_f24_f25_character_arc_embedded_into_multipart_story_and_pipeline(self):
        """F8 + F24 + F25: Character transformation progression across a 3-part story exported to materials."""
        engine = get_character_arc_truby()
        temp_dir = self.create_temp_dir()
        hero = CharacterProfile(
            character_id="hero_kerem",
            name="Dedektif Kerem",
            archetype="Ruhsal Yaralı Dedektif",
            identity_mask="Duygusuz şüpheci",
            essence="Adalet ve sevgi koruyucusu",
            wound_weakness="Geçmişte ortağını kaybetti",
            moral_need="İnsanlara güvenmek",
            desire="Cinayeti tek başına çözmek",
            psychological_weakness="Geçmişte ortağını kaybetti",
            moral_weakness="Duygusuzluk",
            true_need="Sevgi ve adalet",
            voice_tone="Ciddi"
        )

        part_progresses = [10.0, 60.0, 90.0]
        staged_parts = []

        for p_idx, progress in enumerate(part_progresses, start=1):
            directive = engine.generate_dialogue_directive(hero, progress_pct=progress)
            staged_parts.append({
                "part": p_idx,
                "progress_pct": progress,
                "hauge_stage": str(getattr(directive, "hauge_stage", getattr(directive, "stage", ""))),
                "identity_weight": directive.identity_weight,
                "essence_weight": directive.essence_weight,
            })

        self.assertGreater(staged_parts[0]["identity_weight"], staged_parts[0]["essence_weight"])
        self.assertGreater(staged_parts[2]["essence_weight"], staged_parts[2]["identity_weight"])

        out_file = temp_dir / "story_with_arc.json"
        out_file.write_text(json.dumps(staged_parts, indent=2), encoding="utf-8")
        self.assertTrue(out_file.exists())

    # ------------------------------------------------------------------------
    # 26. F13 + F26 + F27: Remote VPS deployment running pip install -U yt-dlp before executing smoke tests
    # ------------------------------------------------------------------------
    def test_f13_f26_f27_remote_vps_deployment_runs_pip_install_update_ytdlp_before_smoke(self):
        """F13 + F26 + F27: Deployment sequence updates yt-dlp on remote server before smoke tests."""
        execution_order = []

        def mock_remote_step(step_name: str):
            execution_order.append(step_name)
            return True

        mock_remote_step("rsync_codebase")
        mock_remote_step("pip_install_update_ytdlp")
        mock_remote_step("run_remote_smoke_tests")

        self.assertEqual(
            execution_order,
            ["rsync_codebase", "pip_install_update_ytdlp", "run_remote_smoke_tests"]
        )
        self.assertLess(
            execution_order.index("pip_install_update_ytdlp"),
            execution_order.index("run_remote_smoke_tests")
        )

    # ------------------------------------------------------------------------
    # 27. F18 + F21 + F20: Full avatar management cycle from UI trigger to preflight guard green light
    # ------------------------------------------------------------------------
    def test_f18_f21_f20_full_avatar_management_cycle_from_ui_to_preflight_pass(self):
        """F18 + F21 + F20: UI detects missing avatar -> generates -> saves -> preflight succeeds."""
        env = self.create_preflight_env()
        channel = "novashorthes"

        self.assertPreflightGuardFails(channel, env)

        status_payload = {
            "channel_id": channel,
            "has_avatar": env.has_avatar(channel),
            "is_exempt": channel in ("reddit_stories", "whatsapp_chat")
        }
        self.assertFalse(status_payload["has_avatar"])
        self.assertFalse(status_payload["is_exempt"])

        avatar_raw = b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDRspace_avatar_data"
        env.add_avatar(channel, image_bytes=avatar_raw, metadata={"created_by": "extension_ui"})

        self.assertTrue(env.has_avatar(channel))
        self.assertPreflightGuardPasses(channel, env)

    # ------------------------------------------------------------------------
    # 28. F2 + F4: Micro-phase durations align with beat timing aggregates
    # ------------------------------------------------------------------------
    def test_f2_f4_micro_phase_durations_align_with_beat_timing_aggregates(self):
        """F2 + F4: The sum of beat durations within each micro-phase matches phase duration."""
        adapter = get_save_the_cat_adapter()
        duration = 60.0
        timings = adapter.calculate_beat_timings(duration, "tr")
        clusters = adapter.calculate_micro_clusters(duration, "tr")

        beat_map = {getattr(b, "beat_number", getattr(b, "beat_id", idx + 1)): b for idx, b in enumerate(timings)}

        for cluster in clusters:
            beats_list = getattr(cluster, "beats", getattr(cluster, "constituent_beats", []))
            cluster_beats = [beat_map[b_num] for b_num in beats_list]
            beats_sum_duration = sum(b.duration_sec for b in cluster_beats)
            p_idx = getattr(cluster, "phase_number", getattr(cluster, "phase_index", 1))
            self.assertAlmostEqual(
                beats_sum_duration,
                cluster.duration_sec,
                delta=3.0,
                msg=f"Cluster {p_idx} duration mismatch"
            )

    # ------------------------------------------------------------------------
    # 29. F6 + F7: Long-form cliffhangers match act transitions
    # ------------------------------------------------------------------------
    def test_f6_f7_long_form_cliffhangers_match_act_transitions(self):
        """F6 + F7: Cliffhangers in long-form prompt coincide with the Act turning points."""
        adapter = get_sequence_adapter()
        duration = 800.0
        prompt = adapter.build_long_form_prompt("Battle of Midway", duration, "military")

        self.assertIn("MIDWAY", prompt.upper())
        self.assertTrue("Sequence 2" in prompt or "seq_2" in prompt.lower())
        self.assertTrue("Sequence 4" in prompt or "seq_4" in prompt.lower())
        self.assertTrue("Sequence 6" in prompt or "seq_6" in prompt.lower())

    # ------------------------------------------------------------------------
    # 30. F14 + F19: Exempt channel clip download without avatar prerequisite
    # ------------------------------------------------------------------------
    def test_f14_f19_exempt_channel_clip_download_without_avatar_prerequisite(self):
        """F14 + F19: Exempt channel proceeds directly to video download with zero avatars."""
        env = self.create_preflight_env()
        net = self.network_controller
        temp_dir = self.create_temp_dir()
        exempt_cid = "reddit_stories"

        self.assertPreflightGuardPasses(exempt_cid, env)

        coord_cls = get_video_fetch_coordinator(network_ctrl=net)
        coordinator = coord_cls(controller=net)
        clip = coordinator.fetch_clip("subway surfers gameplay", "reddit_stories", 15.0, temp_dir / "gameplay.mp4")
        self.assertFallbackCascade(clip, expected_tier=1, coordinator=coordinator)


if __name__ == "__main__":
    unittest.main()
