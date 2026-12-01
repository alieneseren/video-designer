import json
import subprocess
import tempfile
import unittest
import urllib.request
import urllib.error
from pathlib import Path
from unittest.mock import patch

import numpy as np
import soundfile as sf

from src.channel_manager import DEFAULT_STORY_PROFILE, ChannelManager
from src.modules.code_to_video.egghead_story_engine import EggheadStoryEngine
from src.modules.code_to_video.engine import CodeToVideoEngine
from src.modules.code_to_video.story_audio_mixer import mix_story_audio
from src.modules.code_to_video.story_series import split_story_hybrid
from src.modules.code_to_video.story_shot_director import (
    ALL_SETS,
    FANTASY_SETS,
    MODERN_SETS,
    build_hollywood_storyboard,
    compute_hollywood_phases,
    select_story_sets,
)
from src.modules.code_to_video.story_voice_cast import (
    build_word_timeline_json,
    extract_lip_envelope,
    trim_speech_pauses_and_pace,
)
from src.voice_clone_manager import (
    BLOCKED_COPYRIGHT_CLONE_IDS,
    SAFE_DEFAULT_CLONE_ID,
    VoiceCloneManager,
    resolve_safe_clone_id,
)


def _write_speech_like_wav(path: Path, segments_sec, sr: int = 24000) -> None:
    """Writes a WAV containing alternating speech-like bursts and silence gaps."""
    chunks = []
    t_off = 0.0
    for is_speech, dur in segments_sec:
        n = int(round(dur * sr))
        t = np.arange(n, dtype=np.float32) / sr + t_off
        if is_speech:
            sig = (0.35 * np.sin(2 * np.pi * 185 * t) + 0.15 * np.sin(2 * np.pi * 370 * t)).astype(np.float32)
        else:
            sig = np.zeros(n, dtype=np.float32)
        chunks.append(sig)
        t_off += dur
    sf.write(str(path), np.concatenate(chunks), sr)


class TestEggheadStoryEngine(unittest.TestCase):
    def test_default_profile_is_egghead_with_safe_clone(self):
        self.assertEqual(DEFAULT_STORY_PROFILE["visual_engine"], "egghead_toon_story")
        self.assertEqual(DEFAULT_STORY_PROFILE["voice_cast"]["narrator"], SAFE_DEFAULT_CLONE_ID)
        self.assertAlmostEqual(float(DEFAULT_STORY_PROFILE["viral_tempo"]), 1.04, places=2)
        self.assertEqual(DEFAULT_STORY_PROFILE["narration_style"], "staccato_hud_ab")
        self.assertTrue(DEFAULT_STORY_PROFILE["interactive_choice_ending"])

    def test_hollywood_phases_clamp_short_and_long_durations(self):
        for dur in (9.0, 32.0, 95.0):
            phases = compute_hollywood_phases(dur, lang="tr")
            self.assertEqual(len(phases), 6)
            self.assertEqual(phases[0]["phase"], "visual_hook")
            self.assertEqual(phases[-1]["phase"], "catharsis")
            self.assertAlmostEqual(phases[-1]["end_sec"], dur, delta=0.05)

    def test_16_modular_sets_modern_and_fantasy_selection(self):
        self.assertEqual(len(MODERN_SETS), 14)
        self.assertEqual(len(FANTASY_SETS), 12)
        self.assertEqual(len(ALL_SETS), 26)

        is_mod, sets_iq, prop_iq = select_story_sets("IQ'n 1.000.000 Olsaydı?", "Beyin fırtınası ve 1000 sayfa kitap.")
        self.assertTrue(is_mod)
        self.assertIn("bedroom_desk", sets_iq)
        self.assertEqual(prop_iq, "brain_glow")

        is_mod_f, sets_fant, prop_fant = select_story_sets("Gizemli Orman Kulesi", "Cadı büyüsü ve gizli saat sandığı.")
        self.assertFalse(is_mod_f)
        self.assertIn("forest_clearing", sets_fant)

        is_mod_s, sets_sea, prop_sea = select_story_sets("Fırtınalı Deniz Feneri", "Dev dalgalar ve eski gemi.")
        self.assertFalse(is_mod_s)
        self.assertIn("stormy_lighthouse", sets_sea)
        self.assertEqual(prop_sea, "lantern")

    def test_grounded_cast_looks_stay_ordinary_in_atmospheric_sets(self):
        from src.modules.code_to_video.story_shot_director import _build_cast_looks

        profile = {"presentation_mode": "dramatic_reenactment"}
        cast = _build_cast_looks(
            ["male_1", "female_1", "elder_mystery"],
            is_modern=False,
            story_profile=profile,
            story_text="Saatçi atölyesinde Nermin Hanım sıradan bir vatandaştı.",
        )

        self.assertEqual(cast["male_1"]["species"], "human_actor")
        self.assertEqual(cast["female_1"]["species"], "human_actor")
        self.assertEqual(cast["female_1"]["hairStyle"], "long")
        self.assertIsNone(cast["female_1"].get("hat"))
        self.assertNotEqual(cast["female_1"]["outfit"], "robe")
        self.assertIsNone(cast["elder_mystery"].get("hat"))
        self.assertNotEqual(cast["elder_mystery"]["outfit"], "robe")

        wizard_cast = _build_cast_looks(
            ["elder_mystery"],
            is_modern=True,
            story_profile=profile,
            story_text="Yaşlı büyücü yıldızlı gözlemevinde bekliyordu.",
        )
        self.assertEqual(wizard_cast["elder_mystery"]["hat"], "wizard")

    def test_negative_context_cloud_lighthouse_single_world_and_no_noise_bursts(self):
        title = "Bulutların Üstündeki Kayıp Fener Kulesi"
        narration = (
            "[ANLATICI]: Denizin ortasında değil, bulutların tam üstünde yükselen ve sadece kaybolan "
            "rüyalara yol gösteren bir fener kulesi olduğunu biliyor muydunuz? Bakın, altın bir ışık yanıyor. "
            '[GIZEMLI]: "Yıldız tozu rüzgarı estiğinde kapı açılır." '
            '[KADIN_1]: "Gökyüzü denizinde yolunu kaybeden her dilek yuvasını bulur." '
            '[ERKEK_1]: "Peki senin en büyük hayalin bu gece o ışığa ulaşmaya hazır mı?"'
        )
        is_mod, sets_sky, prop_sky = select_story_sets(title, narration)
        self.assertFalse(is_mod)
        self.assertEqual(sets_sky, ["cloud_tower"])
        self.assertEqual(prop_sky, "lantern")

        timeline = [
            {"role": "narrator", "label": "ANLATICI", "color": "#fbbf24", "start_sec": 0.0, "end_sec": 10.0,
             "text": "Denizin ortasında değil, bulutların tam üstünde yükselen bir fener kulesi olduğunu biliyor muydunuz? Bakın, altın bir ışık yanıyor."},
            {"role": "elder_mystery", "label": "BİLGE / GİZEMLİ", "color": "#fb7185", "start_sec": 10.2, "end_sec": 15.0,
             "text": "Yıldız tozu rüzgarı estiğinde kapı açılır."},
            {"role": "female_1", "label": "KADIN 1", "color": "#f472b6", "start_sec": 15.2, "end_sec": 20.5,
             "text": "Gökyüzü denizinde yolunu kaybeden her dilek yuvasını bulur."},
            {"role": "male_1", "label": "ERKEK 1", "color": "#38bdf8", "start_sec": 20.7, "end_sec": 26.0,
             "text": "Peki senin en büyük hayalin hazır mı?"},
        ]
        words_data = build_word_timeline_json(timeline, 26.4)
        sb = build_hollywood_storyboard(
            title=title,
            narration_text=narration,
            speaker_timeline=timeline,
            words_data=words_data,
            duration_sec=26.4,
        )
        self.assertEqual(sb["sets"], ["cloud_tower"])
        self.assertEqual(sb["overlays"]["bursts"], [])
        self.assertEqual(len(sb["speaker_timeline"]), 4)
        # Every speaker turn must have a matching shot where that speaker is active & present in actors
        for tr in sb["speaker_timeline"]:
            mid_t = (tr["start_sec"] + tr["end_sec"]) * 0.5
            matching_shots = [s for s in sb["shots"] if s["start"] <= mid_t <= s["end"] + 0.01]
            self.assertTrue(matching_shots, f"Missing shot covering {tr['role']} at {mid_t}")
            self.assertEqual(matching_shots[0]["speaker"], tr["role"])
            self.assertIn(tr["role"], matching_shots[0]["actors"])

    def test_smooth_flap_and_captions_suppress_generic_role_pills(self):
        node_script = """
import { flap } from './src/modules/code_to_video/egghead_engine/src/toon.js';
import { shouldDrawSpeakerPill } from './src/modules/code_to_video/egghead_engine/src/captions.js';
const env = new Array(30).fill(0.7);
const vals = Array.from({ length: 12 }, (_, i) => flap(env, 0.1 + i / 60, 30));
const minVal = Math.min(...vals);
const suppressBilge = shouldDrawSpeakerPill({ role: 'elder_mystery', label: 'BİLGE / GİZEMLİ' });
const suppressErkek = shouldDrawSpeakerPill({ role: 'male_1', label: 'ERKEK 1' });
const allowCustom = shouldDrawSpeakerPill({ role: 'male_1', display_name: 'Mimar Sinan' });
console.log(JSON.stringify({ minVal, suppressBilge, suppressErkek, allowCustom }));
"""
        proc = subprocess.run(["node", "--input-type=module", "-e", node_script], capture_output=True, text=True, check=True)
        out = json.loads(proc.stdout.strip().splitlines()[-1])
        self.assertGreater(out["minVal"], 0.50)  # Smooth modulation never drops to 0.25 strobe
        self.assertFalse(out["suppressBilge"])
        self.assertFalse(out["suppressErkek"])
        self.assertTrue(out["allowCustom"])

    def test_hollywood_storyboard_first_5s_hook_and_camera_safety(self):
        timeline = [
            {
                "role": "narrator",
                "label": "ANLATICI",
                "color": "#fbbf24",
                "start_sec": 0.0,
                "end_sec": 7.0,
                "text": "IQ'n bir gecede 1.000.000 olsaydı, bak ne olurdu. Bakın, her kitap üç dakikada biterdi.",
            },
            {
                "role": "female_1",
                "label": "KADIN 1",
                "color": "#f472b6",
                "start_sec": 7.2,
                "end_sec": 13.0,
                "text": "Peki beynimiz bu hıza nasıl dayanırdı?",
            },
            {
                "role": "male_1",
                "label": "ERKEK 1",
                "color": "#38bdf8",
                "start_sec": 13.2,
                "end_sec": 22.0,
                "text": "Bütün bilim insanları ofiste şaşkına dönerdi!",
            },
        ]
        words_data = build_word_timeline_json(timeline, 22.5)
        self.assertGreater(len(words_data["words"]), 15)
        self.assertLessEqual(words_data["words"][0]["start"], 0.05)

        sb = build_hollywood_storyboard(
            title="IQ'n Bir Gecede 1.000.000 Olsaydı?",
            narration_text=" ".join(t["text"] for t in timeline),
            speaker_timeline=timeline,
            words_data=words_data,
            duration_sec=22.5,
        )
        first_5s_shots = [s for s in sb["shots"] if s["start"] <= 5.0]
        self.assertGreaterEqual(len(first_5s_shots), 3)
        self.assertGreaterEqual(len(sb["sets"]), 3)
        self.assertTrue(any(k.get("move") == "whip" for k in sb["camera_keys"]))
        self.assertTrue(sb["overlays"]["badges"])
        self.assertTrue(sb["overlays"]["counters"])
        self.assertTrue(sb["overlays"]["bursts"])

    def test_bosluk_kes_trims_excessive_silence_and_applies_tempo(self):
        with tempfile.TemporaryDirectory() as td:
            td_p = Path(td)
            raw = td_p / "raw.wav"
            paced = td_p / "paced.wav"
            # 0.9s leading silence, 1.0s speech, 1.2s middle pause, 1.0s speech, 0.8s tail silence = 4.9s
            _write_speech_like_wav(raw, [(False, 0.9), (True, 1.0), (False, 1.2), (True, 1.0), (False, 0.8)])
            res = trim_speech_pauses_and_pace(raw, paced, text="Birinci cümle. İkinci cümle.", tempo=1.20)
            self.assertTrue(paced.exists())
            self.assertGreaterEqual(res["trimmed_runs"], 2)
            self.assertLess(res["out_dur"], 2.8)
            env = extract_lip_envelope(paced, fps=30)
            self.assertGreater(len(env), 30)
            self.assertTrue(all(0.0 <= v <= 1.0 for v in env))

    def test_studio_audio_mixer_outputs_48k_stereo_wav(self):
        with tempfile.TemporaryDirectory() as td:
            td_p = Path(td)
            vox = td_p / "vox.wav"
            out_mix = td_p / "mix.wav"
            _write_speech_like_wav(vox, [(True, 2.0), (False, 0.3), (True, 2.0)])
            cues = [
                {"t": 0.2, "type": "pop", "dur": 0.4},
                {"t": 2.1, "type": "whoosh", "dur": 0.5},
                {"t": 3.5, "type": "boom", "dur": 0.8},
            ]
            res = mix_story_audio(vox, cues, duration_sec=4.5, out_mix_wav=out_mix, bgm_level="balanced")
            self.assertTrue(res["mixed"])
            self.assertTrue(out_mix.exists())
            info = sf.info(str(out_mix))
            self.assertEqual(info.samplerate, 48000)
            self.assertEqual(info.channels, 2)
            self.assertGreater(info.duration, 4.0)

    def test_egghead_engine_available_and_serves_safely_no_traversal(self):
        eng = EggheadStoryEngine()
        self.assertTrue(eng.is_available())
        # Verify serve.mjs confines both / and /job/ against ../ traversal
        node_script = """
import { startServer } from './src/modules/code_to_video/egghead_engine/serve.mjs';
import os from 'node:os';
const { server, port } = await startServer({ jobDir: os.tmpdir() });
const r1 = await fetch(`http://127.0.0.1:${port}/../engine.py`);
const r2 = await fetch(`http://127.0.0.1:${port}/job/../../etc/passwd`);
const r3 = await fetch(`http://127.0.0.1:${port}/index.html`);
console.log(JSON.stringify({ s1: r1.status, s2: r2.status, s3: r3.status }));
server.close();
"""
        proc = subprocess.run(["node", "--input-type=module", "-e", node_script], capture_output=True, text=True, check=True)
        statuses = json.loads(proc.stdout.strip().splitlines()[-1])
        self.assertEqual(statuses["s1"], 404)
        self.assertEqual(statuses["s2"], 404)
        self.assertEqual(statuses["s3"], 200)

    def test_code_to_video_engine_routes_story_to_egghead_and_skips_remotion(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp_root = Path(tmp)
            (tmp_root / "remotion" / "public" / "media").mkdir(parents=True, exist_ok=True)
            (tmp_root / "remotion" / "src" / "compositions").mkdir(parents=True, exist_ok=True)
            (tmp_root / "output").mkdir(parents=True, exist_ok=True)
            (tmp_root / "scratch").mkdir(parents=True, exist_ok=True)

            eng = CodeToVideoEngine(base_dir=tmp_root)

            def _fake_synth(self_vcm, text, output_path, **kw):
                _write_speech_like_wav(Path(output_path), [(True, 1.4), (False, 0.2), (True, 1.4)])
                return True

            def _fake_egg_render(self_egg, out_mp4, **kw):
                Path(out_mp4).parent.mkdir(parents=True, exist_ok=True)
                Path(out_mp4).write_bytes(b"FAKE_EGGHEAD_MP4" * 400)
                return {
                    "mode": "egghead_toon_story",
                    "video_path": str(out_mp4),
                    "duration_sec": 7.5,
                    "sets_used": ["bedroom_desk", "kitchen_tea", "office_boardroom"],
                    "shots_count": 6,
                    "words_count": 24,
                    "hollywood_phases": 6,
                    "audio_mix": {"mixed": True, "sfx_count": 5},
                }

            with patch.object(eng, "_run_preflight_still", side_effect=AssertionError("Remotion must be skipped")), \
                 patch("src.voice_clone_manager.VoiceCloneManager.synthesize_speech", _fake_synth), \
                 patch("src.modules.code_to_video.egghead_story_engine.EggheadStoryEngine.is_available", return_value=True), \
                 patch("src.modules.code_to_video.egghead_story_engine.EggheadStoryEngine.render_story_episode", _fake_egg_render), \
                 patch("src.modules.code_to_video.engine.subprocess.run"):
                res = eng.render_code_video(
                    channel_id="ch_story_tr",
                    prompt_topic="IQ'n Bir Gecede 1.000.000 Olsaydı?",
                    style_preset="storybook_noir",
                    voice_text="[ANLATICI]: IQ'n bir gecede bir milyon olsaydı ne olurdu? [KADIN_1]: İnanılmaz olurdu!",
                    is_vertical=True,
                    visual_engine="auto",
                    bgm_level="off",
                )

            self.assertEqual(res["visual_engine"], "egghead_toon_story")
            self.assertFalse(res["has_custom_component"])
            self.assertEqual(res["voice_clone_id"], SAFE_DEFAULT_CLONE_ID)
            self.assertEqual(res["captions_count"], 24)
            self.assertEqual(res["fps"], 30)
            self.assertEqual(res["scene_videos_count"], 3)

    def test_phonetic_viseme_shapes_and_jaw_flap(self):
        node_script = """
import { visemeAt, flap } from './src/modules/code_to_video/egghead_engine/src/toon.js';
const words = [{ word: 'masal', start: 0.0, end: 1.0 }, { word: 'oldu', start: 1.1, end: 2.0 }];
const v_m = visemeAt(words, 0.05);
const v_a = visemeAt(words, 0.25);
const v_s = visemeAt(words, 0.45);
const v_o = visemeAt(words, 1.15);
const env = new Array(90).fill(0.75);
const jawM = flap(env, 0.05, 30, v_m.openK);
const jawA = flap(env, 0.25, 30, v_a.openK);
console.log(JSON.stringify({ m: v_m.shape, a: v_a.shape, s: v_s.shape, o: v_o.shape, jawM, jawA }));
"""
        proc = subprocess.run(["node", "--input-type=module", "-e", node_script], capture_output=True, text=True, check=True)
        out = json.loads(proc.stdout.strip().splitlines()[-1])
        self.assertEqual(out["m"], "closed")
        self.assertEqual(out["a"], "open_a")
        self.assertEqual(out["s"], "wide_e")
        self.assertEqual(out["o"], "round_o")
        self.assertGreater(out["jawA"], out["jawM"])

    def test_persistent_stage_blocking_no_random_popping_in_out(self):
        timeline = [
            {"role": "narrator", "start_sec": 0.0, "end_sec": 9.0, "color": "#fbbf24",
             "text": "Uzun bir açılış cümlesi başlıyor ve burada sadece anlatıcı tek başına ekranda durur."},
            {"role": "elder_mystery", "start_sec": 9.2, "end_sec": 19.5, "color": "#fb7185",
             "text": "Bilge uzun uzun anlatır, konuk hiçbir alt açıda kaybolmaz, kamera ona yaklaşır ve açılır."},
        ]
        words_data = build_word_timeline_json(timeline, 20.0)
        sb = build_hollywood_storyboard("Bulut Fener Kulesi", " ".join(t["text"] for t in timeline), timeline, words_data, 20.0)
        # During narrator Turn 0, narrator is solo (no random pop-in of partner!)
        turn0_shots = [s for s in sb["shots"] if s["end"] <= 9.2]
        self.assertTrue(turn0_shots)
        for s in turn0_shots:
            self.assertEqual(list(s["actors"].keys()), ["narrator"])
        # During long guest turn, both stay persistently on stage across all sub-shots and first guest shot has enter="right"
        guest_shots = [s for s in sb["shots"] if s["start"] >= 9.0]
        self.assertGreaterEqual(len(guest_shots), 2)
        self.assertEqual(guest_shots[0]["actors"]["elder_mystery"].get("enter"), "right")
        for s in guest_shots:
            self.assertIn("elder_mystery", s["actors"])
            self.assertIn("narrator", s["actors"])

    def test_3_minute_180s_episode_split_and_storyboard(self):
        long_text = " ".join([f"Cümle numarası {i} gizemli kulede yankılandı." for i in range(1, 160)])
        res = split_story_hybrid(long_text, episode_count=0, title="Üç Dakikalık Seri", language="tr", target_duration_sec=180)
        self.assertEqual(res["target_duration_sec"], 180)
        self.assertGreaterEqual(len(res["episodes"]), 1)
        self.assertEqual(res["episodes"][0]["target_duration_sec"], 180)
        self.assertGreater(res["episodes"][0]["estimated_duration_sec"], 100.0)

        sb = build_hollywood_storyboard(
            "Üç Dakikalık Bölüm",
            long_text,
            [{"role": "narrator", "start_sec": 0.0, "end_sec": 179.0, "color": "#fbbf24", "text": long_text}],
            {"words": [], "duration": 180.0},
            duration_sec=180.0,
        )
        self.assertAlmostEqual(sb["duration_sec"], 180.0, delta=0.1)
        self.assertGreaterEqual(len(sb["shots"]), 10)

    def test_blocked_copyright_hybrid_clones_redirect_safely(self):
        self.assertEqual(resolve_safe_clone_id("vc_hybrid_marcus_chris_enes"), SAFE_DEFAULT_CLONE_ID)
        self.assertEqual(resolve_safe_clone_id("vc_ttsmaker_enes_hybrid"), SAFE_DEFAULT_CLONE_ID)
        self.assertEqual(resolve_safe_clone_id("vc_ttsmaker_female_hybrid"), "vc_story_cast_female_young")
        vcm = VoiceCloneManager()
        listed_ids = {c.get("id") for c in vcm.list_clones()}
        self.assertTrue(BLOCKED_COPYRIGHT_CLONE_IDS.isdisjoint(listed_ids))
        self.assertEqual(vcm.get_active_clone().get("id"), SAFE_DEFAULT_CLONE_ID)

    def test_channel_mascot_host_specs_and_auto_unique_assignment(self):
        # 1. Storyboard assigns lantern_cat / court_mouse presenter while keeping story guests egghead
        tl = [
            {"role": "narrator", "start_sec": 0.0, "end_sec": 4.0, "color": "#fbbf24", "text": "Bakın, İstanbul surları önünde dev bir zincir gerilmişti."},
            {"role": "male_2", "start_sec": 4.2, "end_sec": 8.0, "color": "#34d399", "text": "Gemileri karadan yürüteceğiz!"},
        ]
        profile_cat = {
            "presentation_mode": "in_scene_guide",
            "host": {
                "species": "lantern_cat",
                "fur_hex": "#d98842",
                "belly_hex": "#f7e3c4",
                "cloak_hex": "#1c2a48",
                "accent_hex": "#f59e0b",
                "eyewear": "monocle",
                "signature_prop": "lantern",
            },
        }
        sb = build_hollywood_storyboard(
            title="Gemileri Karadan Yürüten Sultan",
            narration_text=" ".join(t["text"] for t in tl),
            speaker_timeline=tl,
            words_data=build_word_timeline_json(tl, 8.5),
            duration_sec=8.5,
            story_profile=profile_cat,
        )
        self.assertEqual(sb["presentation_mode"], "in_scene_guide")
        self.assertEqual(sb["cast"]["narrator"]["species"], "lantern_cat")
        self.assertEqual(sb["cast"]["narrator"]["eyewear"], "monocle")
        self.assertEqual(sb["cast"]["male_2"]["species"], "egghead")
        self.assertTrue(sb.get("ambience"))

        # 2. mascot.js + toon.js syntax & species export verification
        node_check = "import { MASCOT_SPECIES } from './src/modules/code_to_video/egghead_engine/src/mascot.js'; console.log(JSON.stringify(MASCOT_SPECIES));"
        proc = subprocess.run(["node", "--input-type=module", "-e", node_check], capture_output=True, text=True, check=True)
        species_list = json.loads(proc.stdout.strip().splitlines()[-1])
        self.assertIn("lantern_cat", species_list)
        self.assertIn("court_mouse", species_list)

        # 3. Consecutive new story channels get unique mascot species automatically
        with tempfile.TemporaryDirectory() as tmp:
            cfg = Path(tmp) / "channels.json"
            mgr = ChannelManager(config_path=cfg)
            with patch("src.stickman_engine.blender_character_forge.BlenderCharacterForge.is_available", return_value=False), \
                 patch("stickman_engine.blender_character_forge.BlenderCharacterForge.is_available", return_value=False):
                ch1 = mgr.add_channel("st_1", "Masal 1", "tr", topic_category="story")
                ch2 = mgr.add_channel("st_2", "Masal 2", "tr", topic_category="story")
                ch3 = mgr.add_channel("st_3", "Masal 3", "tr", topic_category="story")
            sp_set = {
                ch1["story_profile"]["host"]["species"],
                ch2["story_profile"]["host"]["species"],
                ch3["story_profile"]["host"]["species"],
            }
            self.assertEqual(len(sp_set), 3)

    def test_mixer_with_ambience_bed_outputs_clean_48k_stereo(self):
        with tempfile.TemporaryDirectory() as td:
            td_p = Path(td)
            vox = td_p / "vox.wav"
            amb = td_p / "amb.wav"
            out_mix = td_p / "mix.wav"
            _write_speech_like_wav(vox, [(True, 2.0), (False, 0.3), (True, 2.0)])
            _write_speech_like_wav(amb, [(True, 4.5)], sr=48000)
            res = mix_story_audio(
                vox,
                [{"t": 0.3, "type": "pop", "dur": 0.4}],
                duration_sec=4.5,
                out_mix_wav=out_mix,
                bgm_level="balanced",
                ambience_source_path=amb,
            )
            self.assertTrue(res["mixed"])
            self.assertTrue(res["ambience_used"])
            info = sf.info(str(out_mix))
            self.assertEqual(info.samplerate, 48000)
            self.assertEqual(info.channels, 2)

    def test_code_to_video_persists_cc_by_bgm_attribution_in_metadata(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp_root = Path(tmp)
            (tmp_root / "remotion" / "public" / "media").mkdir(parents=True, exist_ok=True)
            (tmp_root / "remotion" / "src" / "compositions").mkdir(parents=True, exist_ok=True)
            (tmp_root / "output").mkdir(parents=True, exist_ok=True)
            (tmp_root / "scratch").mkdir(parents=True, exist_ok=True)

            bgm_src = tmp_root / "cc_by_track.wav"
            _write_speech_like_wav(bgm_src, [(True, 3.0)], sr=24000)
            eng = CodeToVideoEngine(base_dir=tmp_root)
            fake_pkg = {
                "path": bgm_src,
                "track_id": "ov_attr_demo",
                "track_title": "Golden Horizon",
                "source": "openverse_api",
                "credits": [
                    {
                        "track_id": "ov_attr_demo",
                        "title": "Golden Horizon",
                        "creator": "Aria",
                        "license": "by",
                        "license_version": "4.0",
                        "license_url": "https://creativecommons.org/licenses/by/4.0/",
                        "foreign_landing_url": "https://freesound.org/s/999",
                        "requires_attribution": True,
                    }
                ],
                "attribution_text": '🎵 Music Credits:\n• "Golden Horizon" by Aria — CC BY 4.0',
                "multi_mood": False,
            }

            def _fake_synth(self_vcm, text, output_path, **kw):
                _write_speech_like_wav(Path(output_path), [(True, 1.4), (False, 0.2), (True, 1.4)])
                return True

            def _fake_egg_render(self_egg, out_mp4, **kw):
                Path(out_mp4).parent.mkdir(parents=True, exist_ok=True)
                Path(out_mp4).write_bytes(b"FAKE_EGGHEAD_MP4" * 400)
                return {
                    "mode": "egghead_toon_story",
                    "video_path": str(out_mp4),
                    "duration_sec": 7.5,
                    "sets_used": ["cloud_tower"],
                    "shots_count": 4,
                    "words_count": 12,
                    "hollywood_phases": 6,
                    "audio_mix": {"mixed": True},
                }

            with patch("src.dynamic_audio_provider.resolve_dynamic_bgm_package", return_value=fake_pkg), \
                 patch("src.voice_clone_manager.VoiceCloneManager.synthesize_speech", _fake_synth), \
                 patch("src.modules.code_to_video.egghead_story_engine.EggheadStoryEngine.is_available", return_value=True), \
                 patch("src.modules.code_to_video.egghead_story_engine.EggheadStoryEngine.render_story_episode", _fake_egg_render), \
                 patch("src.modules.code_to_video.engine.subprocess.run"):
                res = eng.render_code_video(
                    channel_id="ch_story_tr",
                    prompt_topic="Fenerli Kedi Masalı",
                    style_preset="storybook_noir",
                    voice_text="[ANLATICI]: Fenerli Kedi sahneye çıktı. [GIZEMLI]: Yıldız tozu parlıyor!",
                    is_vertical=True,
                    visual_engine="auto",
                    bgm_track="dynamic",
                    bgm_level="balanced",
                    seo_description="Masal açıklaması.",
                )

            self.assertIn("🎵 Music Credits:", res["description"])
            self.assertIn("Golden Horizon", res["description"])
            vinfo = json.loads((Path(res["video_path"]).parent / "video_info.json").read_text(encoding="utf-8"))
            self.assertIn("Golden Horizon", vinfo["description"])
            self.assertEqual(vinfo["bgm_credits"][0]["creator"], "Aria")

    def test_v24_staccato_hud_overlays_with_and_without_ab_choice(self):
        script_ab = (
            "[ANLATICI]: Bu adama 60 milyon dolar verdiler. Gün 6/30 başlıyor. "
            "60 metre, 5 kat, helikopter pisti, sinema. Onaylandı! "
            "Kalan 35 milyon dolar. Telefonuna bir mesaj geldi: Avukatlık ücreti 500 bin dolar kesildi. "
            "Ağzı kurudu. Kural 2, son uyarı. "
            "[ERKEK_1]: \"Piyango...\" [GIZEMLI]: \"Kayıtlarda yok.\" "
            "[ANLATICI]: Ne yapsın? A. Kameralara çıksın. B. Elmas maske taksın. Yorumlara A ya da B yazın."
        )
        narr_part_1 = script_ab.split("[ERKEK_1]")[0].replace("[ANLATICI]:", "").strip()
        tl = [
            {"role": "narrator", "start_sec": 0.0, "end_sec": 12.0, "color": "#fbbf24", "text": narr_part_1},
            {"role": "male_1", "start_sec": 12.3, "end_sec": 14.0, "color": "#38bdf8", "text": "Piyango..."},
            {"role": "elder_mystery", "start_sec": 14.3, "end_sec": 16.5, "color": "#fb7185", "text": "Kayıtlarda yok."},
            {"role": "narrator", "start_sec": 16.8, "end_sec": 24.0, "color": "#fbbf24", "text": "Ne yapsın? A. Kameralara çıksın. B. Elmas maske taksın. Yorumlara A ya da B yazın."},
        ]
        words_data = build_word_timeline_json(tl, 24.5)

        sb_with_ab = build_hollywood_storyboard(
            title="60 Milyon ve 30 Gün",
            narration_text=script_ab,
            speaker_timeline=tl,
            words_data=words_data,
            duration_sec=24.5,
            story_profile={"presentation_mode": "in_scene_guide", "narration_style": "staccato_hud_ab", "interactive_choice_ending": True},
        )
        ov = sb_with_ab["overlays"]
        self.assertIsNotNone(ov.get("status_hud"))
        self.assertIn("GÜN", ov["status_hud"]["day_label"])
        expense_steps = [st for st in (ov["status_hud"].get("steps") or []) if "SON HARCAMA:" in str(st.get("sub") or "")]
        self.assertTrue(expense_steps)
        self.assertEqual(expense_steps[0]["main"], "35 MİLYON DOLAR")
        self.assertEqual(expense_steps[0]["sub"], "SON HARCAMA: 500 BİN DOLAR")
        self.assertGreaterEqual(len(ov.get("chip_stacks") or []), 1)
        chip_labels = [it["label"] for it in ov["chip_stacks"][0]["items"]]
        self.assertIn("HELİKOPTER PİSTİ", chip_labels)
        self.assertGreaterEqual(len(ov.get("message_cards") or []), 1)
        self.assertIn("AVUKATLIK ÜCRETİ 500 BİN DOLAR", ov["message_cards"][0]["body"])
        self.assertGreaterEqual(len(ov.get("ecg_pulses") or []), 1)
        self.assertGreaterEqual(len(ov.get("quote_bubbles") or []), 1)
        self.assertEqual(len(ov.get("choice_cards") or []), 1)
        self.assertEqual(ov["choice_cards"][0]["option_a"], "Kameralara çıksın")
        self.assertEqual(ov["choice_cards"][0]["option_b"], "Elmas maske taksın")

        # Same script with interactive_choice_ending=False must suppress A/B choice cards cleanly
        sb_no_ab = build_hollywood_storyboard(
            title="60 Milyon ve 30 Gün",
            narration_text=script_ab,
            speaker_timeline=tl,
            words_data=words_data,
            duration_sec=24.5,
            story_profile={"presentation_mode": "in_scene_guide", "narration_style": "staccato_hud_ab", "interactive_choice_ending": False},
        )
        self.assertEqual(sb_no_ab["overlays"].get("choice_cards"), [])

    def test_v24_karaoke_captions_js_grouping(self):
        js_code = """
        import { groupWords, shouldDrawSpeakerPill } from './src/modules/code_to_video/egghead_engine/src/captions.js';
        const words = [
          { word: 'Bu', start: 0.0, end: 0.25, role: 'narrator', color: '#fbbf24' },
          { word: 'adama', start: 0.26, end: 0.55, role: 'narrator', color: '#fbbf24' },
          { word: 'altmış', start: 0.56, end: 0.85, role: 'narrator', color: '#fbbf24' },
          { word: 'milyon.', start: 0.86, end: 1.25, role: 'narrator', color: '#fbbf24' },
          { word: 'Bakın.', start: 1.50, end: 1.90, role: 'male_1', display_name: 'Komiser', color: '#38bdf8' },
          { word: 'Gidiyoruz.', start: 1.92, end: 2.40, role: 'male_1', display_name: 'Komiser', color: '#38bdf8' }
        ];
        const groups = groupWords(words);
        console.log(JSON.stringify({ groups, showPill: shouldDrawSpeakerPill(groups[groups.length - 1]) }));
        """
        proc = subprocess.run(["node", "--input-type=module", "-e", js_code], capture_output=True, text=True, check=True)
        parsed = json.loads(proc.stdout.strip().splitlines()[-1])
        groups = parsed["groups"]
        self.assertEqual(len(groups), 4)
        self.assertEqual(groups[0]["text"], "Bu adama altmış")
        self.assertEqual(len(groups[0]["words"]), 3)
        self.assertEqual(groups[1]["text"], "milyon.")
        self.assertTrue(parsed["showPill"])

    def test_v24_staccato_pacing_and_series_wpm(self):
        from src.modules.code_to_video.story_series import extract_story_hud_metadata, split_story_hybrid

        sample_tr = (
            "Gün 1/30 başlıyor. Bu adama 60 milyon verdiler. Onaylandı! Kalan 51 milyon dolar. "
            "Ne yapsın? A. Yat alsın. B. Otel alsın.\n---\n"
            "Gün 2/30 devam ediyor. Kalan 20 milyon dolar. Final zamanı."
        )
        bp_ab = split_story_hybrid(
            sample_tr,
            episode_count=2,
            title="60 Milyon Deneyi",
            language="tr",
            narration_style="staccato_hud_ab",
            interactive_choice_ending=True,
        )
        self.assertEqual(bp_ab["narration_style"], "staccato_hud_ab")
        self.assertTrue(bp_ab["interactive_choice_ending"])
        self.assertIn("Yorumlara A ya da B", bp_ab["episodes"][0]["description"])
        self.assertTrue(bp_ab["episodes"][0]["hud_metadata"]["has_choices"])
        self.assertEqual(bp_ab["episodes"][0]["hud_metadata"]["option_a"], "Yat alsın")
        self.assertEqual(bp_ab["episodes"][0]["hud_metadata"]["option_b"], "Otel alsın")

        bp_no_ab = split_story_hybrid(
            sample_tr,
            episode_count=2,
            title="60 Milyon Deneyi",
            language="tr",
            narration_style="staccato_hud_ab",
            interactive_choice_ending=False,
        )
        self.assertFalse(bp_no_ab["interactive_choice_ending"])
        self.assertNotIn("Yorumlara A ya da B", bp_no_ab["episodes"][0]["description"])
        meta_hud = extract_story_hud_metadata("Gün 6/30. Kalan 35 milyon dolar.", ep_num=1, total_eps=3)
        self.assertEqual(meta_hud["day_label"], "GÜN 6/30")

        with tempfile.TemporaryDirectory() as td:
            in_w = Path(td) / "staccato_in.wav"
            out_w = Path(td) / "staccato_out.wav"
            _write_speech_like_wav(in_w, [(True, 0.9), (False, 1.1), (True, 0.8), (False, 1.0), (True, 0.7)], sr=24000)
            res = trim_speech_pauses_and_pace(
                in_w,
                out_w,
                text="Gitti. Ne var? Geldi.",
                tempo=1.04,
                pacing_profile="staccato_viral",
            )
            self.assertTrue(out_w.exists())
            self.assertGreaterEqual(res["trimmed_runs"], 2)

    def test_v25_niyaz_bagriyanik_channel_wise_uncle_and_youtube_integration(self):
        from unittest.mock import MagicMock
        from src.routers.channels import get_channels_and_groups
        from src.youtube_uploader_api import YouTubeUploaderAPI

        mgr = ChannelManager()
        ch_niyaz = mgr.get_channel("niyaz_bagriyanik")
        self.assertIsNotNone(ch_niyaz)
        self.assertEqual(ch_niyaz["name"], "Niyaz Bağrıyanık")
        self.assertEqual(ch_niyaz["youtube_handle"], "@NiyazBağrıyanık")
        self.assertEqual(ch_niyaz["language"], "tr")
        self.assertEqual(ch_niyaz["topic_category"], "story")
        self.assertEqual(ch_niyaz["voice_clone_id"], "vc_story_cast_elder_bass")
        sp_n = ch_niyaz["story_profile"]
        self.assertEqual(sp_n["host"]["species"], "wise_uncle")
        self.assertEqual(sp_n["host"]["eyewear"], "vintage_tinted")
        self.assertEqual(sp_n["host"]["signature_prop"], "tespih")
        self.assertEqual(sp_n["host"]["persona_style"], "ramiz_dayi")
        self.assertEqual(sp_n["voice_cast"]["narrator"], "vc_story_cast_elder_bass")
        self.assertEqual(sp_n["voice_cast"]["elder_mystery"], "vc_1792006785")

        # Existing Fenerli Kedi channel untouched
        ch_cat = mgr.get_channel("ch_story_tr")
        self.assertIsNotNone(ch_cat)
        self.assertEqual(ch_cat["story_profile"]["host"]["species"], "lantern_cat")

        # Storyboard puts Niyaz Bağrıyanık with tespih + tea_glass in fireplace_library
        tl = [
            {"role": "narrator", "start_sec": 0.0, "end_sec": 5.0, "color": "#fbbf24", "text": "Yeğen, eski kütüphanede şömine yanarken kaderin hesabı açılır."},
        ]
        sb = build_hollywood_storyboard(
            title="Kaderin Hesabı",
            narration_text=tl[0]["text"],
            speaker_timeline=tl,
            words_data=build_word_timeline_json(tl, 5.5),
            duration_sec=5.5,
            lang="tr",
            story_profile=sp_n,
        )
        self.assertEqual(sb["cast"]["narrator"]["species"], "wise_uncle")
        self.assertAlmostEqual(sb["cast"]["narrator"]["height"], 1.56, places=2)
        self.assertEqual(sb["cast"]["narrator"]["signatureProp"], "tespih")
        self.assertEqual(sb["cast"]["narrator"]["eyewear"], "vintage_tinted")
        self.assertEqual(sb["sets"][0], "fireplace_library")
        self.assertEqual(sb["shots"][0]["actors"]["narrator"]["propR"], "tespih")
        self.assertEqual(sb["shots"][0]["actors"]["narrator"].get("propL"), "tea_glass")

        # Node smoke test: mascot.js exports wise_uncle and extension normalizeChannelString handles Turkish @handle
        ext_src = Path("extension/content.js").read_text(encoding="utf-8")
        js_norm_block = ext_src[ext_src.index("function normalizeChannelString"):ext_src.index("function isGenericChannelWord")]
        js_code = (
            "import { MASCOT_SPECIES } from './src/modules/code_to_video/egghead_engine/src/mascot.js';\n"
            + js_norm_block + "\n"
            + "console.log(JSON.stringify({\n"
            + "  hasUncle: MASCOT_SPECIES.includes('wise_uncle'),\n"
            + "  hMatch: isChannelMatch('@NiyazBağrıyanık', 'Niyaz Bağrıyanık'),\n"
            + "  idNorm: normalizeChannelString('@NiyazBağrıyanık') === normalizeChannelString('niyaz_bagriyanik')\n"
            + "}));\n"
        )
        proc = subprocess.run(["node", "--input-type=module", "-e", js_code], capture_output=True, text=True, check=True)
        parsed = json.loads(proc.stdout.strip().splitlines()[-1])
        self.assertTrue(parsed["hasUncle"])
        self.assertTrue(parsed["hMatch"])
        self.assertTrue(parsed["idNorm"])

        # Channels router exposes youtube_handle and story_host
        items = get_channels_and_groups()
        api_niyaz = next((x for x in items if x.get("id") == "niyaz_bagriyanik"), None)
        self.assertIsNotNone(api_niyaz)
        self.assertEqual(api_niyaz["youtube_handle"], "@NiyazBağrıyanık")
        self.assertEqual(api_niyaz["story_host"]["species"], "wise_uncle")

        # YouTubeUploaderAPI resolves defaultLanguage='tr' from channel config
        with tempfile.TemporaryDirectory() as td:
            dummy_vid = Path(td) / "demo.mp4"
            dummy_vid.write_bytes(b"\x00\x00\x00\x20ftypmp42")
            api = YouTubeUploaderAPI(credentials_dir=td)
            mock_svc = MagicMock()
            mock_req = MagicMock()
            mock_req.next_chunk.return_value = (None, {"id": "yt_niyaz_1"})
            mock_svc.videos.return_value.insert.return_value = mock_req
            with patch.object(api, "get_service", return_value=mock_svc):
                api.upload_and_schedule(
                    channel_id="niyaz_bagriyanik",
                    video_path=str(dummy_vid),
                    title="Test",
                    description="Desc",
                    tags=["hikaye"],
                    publish_at_iso="2026-12-01T18:00:00Z",
                    auto_cleanup=False,
                    channel_config=ch_niyaz,
                )
            insert_kwargs = mock_svc.videos.return_value.insert.call_args.kwargs
            self.assertEqual(insert_kwargs["body"]["snippet"]["defaultLanguage"], "tr")

    def test_v3_dramatic_reenactment_and_vps_dispatch(self):
        from unittest.mock import MagicMock
        from fastapi.testclient import TestClient
        from src.modules.code_to_video.story_voice_cast import parse_story_dialogue
        from src.remote_runner import RemoteRunner
        from src.server import app

        script_path = Path("/Users/alienes/Downloads/3_b_l_ml_k_lise_a_k_hikayesi_senaryosu.txt")
        self.assertTrue(script_path.exists(), f"Senaryo bulunamadı: {script_path}")
        raw_text = script_path.read_text(encoding="utf-8")

        bp = split_story_hybrid(raw_text, episode_count=3, title="18 Aylık Lise Aşkı")
        self.assertEqual(bp["total_episodes"], 3)
        self.assertEqual(len(bp["episodes"]), 3)

        sp_niyaz = ChannelManager().get_channel("niyaz_bagriyanik")["story_profile"]
        combined_sets = set()
        storyboards = []

        for ep in bp["episodes"]:
            self.assertEqual(len(ep.get("scene_beats") or []), 5)
            narration = ep.get("narration") or ""
            self.assertNotIn("[KONU ÖZETİ]", narration)
            self.assertNotIn("Beat 1", narration)
            self.assertNotIn("[SAHNE", narration)

            turns = parse_story_dialogue(narration)
            cur = 0.0
            tl = []
            for t in turns:
                d = max(1.8, len((t.get("text") or "").split()) * 0.42)
                tl.append({
                    "role": t["role"],
                    "start_sec": round(cur, 2),
                    "end_sec": round(cur + d, 2),
                    "text": t["text"],
                    "color": "#fbbf24",
                })
                cur += d + 0.15
            dur = round(cur + 0.5, 2)
            words = build_word_timeline_json(tl, dur)
            sb = build_hollywood_storyboard(
                title=ep["title"],
                narration_text=narration,
                speaker_timeline=tl,
                words_data=words,
                duration_sec=dur,
                lang="tr",
                story_profile=sp_niyaz,
                scene_beats=ep["scene_beats"],
            )
            self.assertEqual(sb["presentation_mode"], "dramatic_reenactment")
            self.assertEqual(sb["cast"]["narrator"]["species"], "wise_uncle")
            self.assertEqual(sb["cast"]["male_1"]["species"], "human_actor")
            self.assertEqual(sb["cast"]["female_1"]["species"], "human_actor")
            self.assertTrue(any(s.get("show_narrator_pip") for s in sb["shots"]))
            combined_sets.update(sb["sets"])
            storyboards.append(sb)

        for req_set in (
            "bus_stop_morning",
            "city_bus_interior",
            "park_morning_run",
            "school_classroom",
            "rainy_street_night",
            "bedroom_night",
        ):
            self.assertIn(req_set, combined_sets)
        self.assertNotIn("office_boardroom", combined_sets)
        self.assertNotIn("world_podium", combined_sets)

        ep1_sb, ep2_sb, ep3_sb = storyboards
        self.assertEqual(ep1_sb["shots"][0]["set"], "bus_stop_morning")
        self.assertIn("validator_alert_t", ep1_sb["set_events"])
        ep1_quotes = " ".join(q.get("text", "") for q in (ep1_sb.get("overlays") or {}).get("quote_bubbles", []))
        self.assertIn("YETERSİZ BAKİYE!", ep1_quotes)
        self.assertIn("90 KG → 80 KG", ep1_quotes)
        self.assertIn("validator_ok_t", ep2_sb["set_events"])
        self.assertIn("school_classroom", ep2_sb["sets"])
        self.assertIn("bedroom_night", ep3_sb["sets"])
        ep3_cards = (ep3_sb.get("overlays") or {}).get("message_cards", [])
        self.assertTrue(any(c.get("style") == "whatsapp" for c in ep3_cards))

        from src.modules.code_to_video.story_shot_director import _match_beat_set
        self.assertEqual(
            _match_beat_set("O tek kelime Ali'nin dünyasını başına yıktı.", True, "school_classroom", "school_classroom"),
            "school_classroom",
        )
        self.assertEqual(
            _match_beat_set("Arkadaşlarından biri yanına yaklaştı ve yıkılan dünyasını bir cümleyle yeniden kurdu.", True, "school_classroom", "school_classroom"),
            "school_classroom",
        )

        runner = RemoteRunner()
        mock_scp = MagicMock()
        mock_scp.return_value.returncode = 0
        with patch.object(runner, "sync_story_assets_to_vps", return_value={"synced": True}) as m_sync, \
             patch("src.remote_runner.subprocess.run", mock_scp), \
             patch.object(runner, "_run_ssh_cmd", return_value=(0, "ok", "")) as m_ssh:
            disp = runner.dispatch_story_series(
                job_id="story_vps_test_1",
                channel_id="niyaz_bagriyanik",
                payload={
                    "series_folder": "lise_aski_test",
                    "series_title": "18 Aylık Lise Aşkı",
                    "episodes": bp["episodes"],
                },
            )
        self.assertTrue(disp["success"])
        self.assertEqual(disp["execution_target"], "vps")
        self.assertEqual(disp["status"], "queued")
        m_sync.assert_called_once_with("niyaz_bagriyanik")
        self.assertTrue(mock_scp.called)
        self.assertTrue(m_ssh.called)

        client = TestClient(app)
        with patch("src.remote_runner.RemoteRunner.dispatch_story_series", return_value={
            "success": True,
            "job_id": "story_vps_mock_99",
            "execution_target": "vps",
            "status": "queued",
            "message": "VPS kuyruğuna eklendi",
        }) as m_disp, \
             patch("src.modules.code_to_video.engine.CodeToVideoEngine.render_code_video") as m_local:
            resp = client.post("/api/code-to-video/story-series/render-backend", json={
                "channel_id": "niyaz_bagriyanik",
                "series_folder": "lise_aski_test",
                "series_title": "18 Aylık Lise Aşkı",
                "execution_target": "vps",
                "episodes": bp["episodes"],
            })
        self.assertEqual(resp.status_code, 200)
        body = resp.json()
        self.assertTrue(body["success"])
        self.assertEqual(body["execution_target"], "vps")
        m_disp.assert_called_once()
        m_local.assert_not_called()

    def test_v31_friend_lipsync_disambiguation_and_protagonist_voice(self):
        from src.modules.code_to_video.story_shot_director import _choreograph_beat_actors
        from src.modules.code_to_video.story_voice_cast import parse_story_dialogue

        script_path = Path("/Users/alienes/Downloads/3_b_l_ml_k_lise_a_k_hikayesi_senaryosu.txt")
        self.assertTrue(script_path.exists())
        bp = split_story_hybrid(script_path.read_text(encoding="utf-8"), episode_count=3, title="18 Aylık Lise Aşkı")

        ep1_turns = parse_story_dialogue(bp["episodes"][0]["narration"])
        ep2_turns = parse_story_dialogue(bp["episodes"][1]["narration"])
        ep3_turns = parse_story_dialogue(bp["episodes"][2]["narration"])

        self.assertEqual([t["role"] for t in ep1_turns], ["narrator", "male_1", "narrator"])
        self.assertEqual([t["role"] for t in ep2_turns], ["narrator", "male_2", "narrator", "female_1", "narrator"])
        self.assertEqual([t["role"] for t in ep3_turns], ["narrator", "male_2", "narrator", "elder_mystery", "narrator"])

        # Explicit [ARKADAS] / [BASKAHRAMAN] tags also resolve properly
        custom_turns = parse_story_dialogue('[BASKAHRAMAN]: "Geldim." [ARKADAS]: "Hoş geldin."')
        self.assertEqual([t["role"] for t in custom_turns], ["male_1", "male_2"])

        # Protagonist (male_1) uses Yeni Kayıt 3 (vc_1792868444), friend uses vc_story_cast_male_deep, Niyaz narrator unchanged
        ch_niyaz = ChannelManager().get_channel("niyaz_bagriyanik")
        vc_niyaz = ch_niyaz["story_profile"]["voice_cast"]
        self.assertEqual(vc_niyaz["male_1"], "vc_1792868444")
        self.assertEqual(vc_niyaz["male_2"], "vc_story_cast_male_deep")
        self.assertEqual(vc_niyaz["narrator"], "vc_story_cast_elder_bass")
        self.assertEqual(DEFAULT_STORY_PROFILE["voice_cast"]["male_1"], "vc_1792868444")
        self.assertEqual(DEFAULT_STORY_PROFILE["voice_cast"]["male_2"], "vc_story_cast_male_deep")

        # Stage choreography guarantees speaking friend is on stage and listening Ali stays closed-mouth
        cast = {
            "narrator": {"species": "wise_uncle"},
            "male_1": {"species": "human_actor", "archetype": "student_boy"},
            "male_2": {"species": "human_actor", "archetype": "friend_boy"},
            "female_1": {"species": "human_actor", "archetype": "student_girl"},
        }
        actors = _choreograph_beat_actors(
            beat_text="Kanka git numarasını iste, biz de sana tüyo veririz. Ali'nin kalbi hızlandı.",
            sp_role="male_2",
            cur_set="school_classroom",
            cast=cast,
            prev_actors={},
            switched_set=False,
            is_modern=True,
        )
        self.assertIn("male_2", actors)
        self.assertIn("male_1", actors)
        self.assertNotEqual(actors["male_1"]["expr"], "surprised")

    def test_v32_episode4_final_true_story(self):
        from src.modules.code_to_video.story_series import _parse_structured_episode_body
        from src.modules.code_to_video.story_shot_director import _match_beat_set
        from src.modules.code_to_video.story_voice_cast import parse_story_dialogue

        ep4_path = Path("/Users/alienes/Downloads/4_b_l_m_final_senaryosu.txt")
        self.assertTrue(ep4_path.exists())
        parsed = _parse_structured_episode_body(ep4_path.read_text(encoding="utf-8"))
        self.assertEqual(len(parsed["scene_beats"]), 5)

        narration = parsed["narration"].rstrip() + " Yeğen... bu anlattığım bir masal değil, yaşanmış gerçek bir hikâyeydi. Ve işte, Ali'nin hikâyesinin sonu."
        turns = parse_story_dialogue(narration)
        self.assertEqual([t["role"] for t in turns], ["narrator", "male_2", "narrator", "male_2", "narrator"])

        cur, tl = 0.0, []
        for t in turns:
            d = max(1.8, len(t["text"].split()) * 0.42)
            tl.append({"role": t["role"], "start_sec": round(cur, 2), "end_sec": round(cur + d, 2), "text": t["text"], "color": "#fbbf24"})
            cur += d + 0.15
        dur = round(cur + 0.5, 2)
        sp_niyaz = ChannelManager().get_channel("niyaz_bagriyanik")["story_profile"]
        sb = build_hollywood_storyboard(
            title="18 Aylık Lise Aşkı — Bölüm 4/4 (Final)",
            narration_text=narration,
            speaker_timeline=tl,
            words_data=build_word_timeline_json(tl, dur),
            duration_sec=dur,
            lang="tr",
            story_profile=sp_niyaz,
            scene_beats=parsed["scene_beats"],
        )
        self.assertEqual(sb["shots"][-1]["set"], "fireplace_library")
        self.assertFalse(sb["shots"][-1].get("show_narrator_pip"))
        self.assertIn("narrator", sb["shots"][-1].get("actors") or {})
        q_texts = " ".join(q.get("text", "") for q in (sb.get("overlays") or {}).get("quote_bubbles", []))
        self.assertIn("GERÇEK BİR HİKAYEDİR — HİKAYENİN SONU", q_texts)
        self.assertEqual(
            _match_beat_set("Uzaktan geçen okul otobüsüne son bir bakış.", True, "school_classroom", "school_classroom"),
            "bus_stop_morning",
        )

    def test_ardy_integration_director_cache_and_fallback(self):
        from src.modules.code_to_video.ardy_motion_engine import ArdyMotionEngine

        # 1. Default story profile enables ARDY smoothly
        self.assertTrue(DEFAULT_STORY_PROFILE.get("ardy_motion"))

        # 2. Graceful fallback when .venv_ardy or weights are absent (e.g. headless VPS)
        with tempfile.TemporaryDirectory() as td:
            missing_eng = ArdyMotionEngine(base_dir=Path(td))
            self.assertFalse(missing_eng.is_available())
            self.assertIsNone(missing_eng.get_or_generate_clip("walk_stop_turn"))
            self.assertEqual(
                missing_eng.resolve_storyboard_clips({"shots": [{"actors": {"male_1": {"ardy_clip": "idle_talk"}}}]}, Path(td)),
                {},
            )

            # 3. Cached clip hits without invoking subprocess & resolves into /job/ardy_motions/
            cache_dir = Path(td) / "assets" / "ardy_motion_cache"
            cache_dir.mkdir(parents=True, exist_ok=True)
            sample_clip = {
                "fps": 30,
                "duration_sec": 2.0,
                "ground_y": 0.045,
                "joint_names": ["Hips", "Spine1", "Spine3", "Head", "LeftArm", "LeftForeArm", "LeftHand", "RightArm", "RightForeArm", "RightHand", "LeftUpLeg", "LeftLeg", "LeftFoot", "LeftToeBase", "RightUpLeg", "RightLeg", "RightFoot", "RightToeBase"],
                "frames": [{"t": i / 30.0, "cam_x": 0.0, "root": [0, 0.9, 0], "joints": [[0, 0.9, 0]] * 18} for i in range(60)],
            }
            (cache_dir / "walk_stop_turn.json").write_text(json.dumps(sample_clip), encoding="utf-8")
            job_dir = Path(td) / "job"
            resolved = missing_eng.resolve_storyboard_clips(
                {"shots": [{"actors": {"male_1": {"ardy_clip": "walk_stop_turn"}}}]},
                job_dir,
            )
            self.assertEqual(resolved, {"walk_stop_turn": "/job/ardy_motions/walk_stop_turn.json"})
            self.assertTrue((job_dir / "ardy_motions" / "walk_stop_turn.json").exists())

        # 4. Story Shot Director tags Egg-Head actors with ARDY clips while sparing mascots & slumped actors
        narration = (
            "[ANLATICI]: Sabah soğukta otobüs durağında bekledi. "
            "[ERKEK_1]: \"Koşu parkında hiç pes etmedim.\" "
            "[KADIN_1]: \"Gerçekten inanılmaz!\""
        )
        tl = [
            {"role": "narrator", "start_sec": 0.0, "end_sec": 4.0, "text": "Sabah soğukta otobüs durağında bekledi.", "color": "#fbbf24"},
            {"role": "male_1", "start_sec": 4.2, "end_sec": 8.2, "text": "Koşu parkında hiç pes etmedim.", "color": "#38bdf8"},
            {"role": "female_1", "start_sec": 8.4, "end_sec": 12.0, "text": "Gerçekten inanılmaz!", "color": "#f472b6"},
        ]
        sb = build_hollywood_storyboard(
            title="Sabah Durağı ve Park Koşusu",
            narration_text=narration,
            speaker_timeline=tl,
            words_data=build_word_timeline_json(tl, 12.5),
            duration_sec=12.5,
            lang="tr",
            story_profile={"presentation_mode": "in_scene_guide", "host": {"species": "lantern_cat"}},
            scene_beats=[
                {"start_sec": 4.1, "end_sec": 8.3, "ardy_motion": "jog_park"},
            ],
        )
        all_specs = []
        for sh in sb["shots"]:
            for role, spec in (sh.get("actors") or {}).items():
                all_specs.append((role, spec))
                if role == "narrator":
                    self.assertNotIn("ardy_clip", spec)
                elif not spec.get("slumped") and not spec.get("reachWorldR"):
                    self.assertIn(spec.get("ardy_clip"), {"walk_stop_turn", "walk_right", "walk_left", "jog_park", "idle_talk"})
        jog_clips = [sp.get("ardy_clip") for r, sp in all_specs if r == "male_1" and sp.get("ardy_clip") == "jog_park"]
        self.assertTrue(len(jog_clips) >= 1)

        # 5. serve.mjs serves nested /job/ardy_motions/*.json over HTTP 200
        with tempfile.TemporaryDirectory() as td:
            sub_dir = Path(td) / "ardy_motions"
            sub_dir.mkdir(parents=True, exist_ok=True)
            (sub_dir / "walk_stop_turn.json").write_text('{"ok": true}', encoding="utf-8")
            eng_dir = Path(__file__).resolve().parents[1] / "src" / "modules" / "code_to_video" / "egghead_engine"
            test_js = f"""
import {{ startServer }} from './serve.mjs';
const {{ server, port }} = await startServer({{ port: 0, jobDir: {json.dumps(td)} }});
try {{
  const r = await fetch(`http://127.0.0.1:${{port}}/job/ardy_motions/walk_stop_turn.json`);
  console.log('STATUS', r.status, await r.text());
}} finally {{
  server.close();
}}
"""
            proc = subprocess.run(
                ["node", "--input-type=module", "-e", test_js],
                cwd=str(eng_dir),
                capture_output=True,
                text=True,
                timeout=15,
                check=True,
            )
            self.assertIn('STATUS 200 {"ok": true}', proc.stdout)

    def test_custom_sets_per_story_sanitization_and_16x9_blocking(self):
        from src.modules.code_to_video.engine import CodeToVideoEngine

        sample_code = """
export const VideoConfig = { title: "Usta Firinci" };
export const GeneratedComponent = () => null;
```story-scenes-json
{
  "custom_sets": {
    "usta_firin!@#": {
      "label": "USTA FIRIN",
      "indoor": true,
      "wall_hex": "#e8d5b7",
      "floor": "wood",
      "props": [
        {"kind": "counter", "x": 0.0, "z": -1.4, "w": 2.4},
        {"kind": "sign_board", "x": 0.0, "y": 2.1, "z": -2.4, "label": "USTA FIRIN"},
        {"kind": "forbidden_hack_prop", "x": 0.0, "z": 0.0}
      ]
    }
  },
  "scene_beats": [
    {"start_sec": 0.0, "end_sec": 4.2, "set": "usta_firin", "ardy_motion": "walk_stop_turn"}
  ]
}
```
"""
        extracted = CodeToVideoEngine._extract_story_scenes_json(sample_code)
        self.assertIsNotNone(extracted)
        self.assertIn("usta_firin!@#", extracted["custom_sets"])
        tl = [
            {"role": "narrator", "start_sec": 0.0, "end_sec": 4.0, "text": "Sıcak ekmek kokusu fırından taştı.", "color": "#fbbf24"},
            {"role": "male_1", "start_sec": 4.2, "end_sec": 8.0, "text": "Bu tarif yüz yıllık dede mirası.", "color": "#38bdf8"},
        ]
        sb = build_hollywood_storyboard(
            title="Usta Firinci",
            narration_text=" ".join(t["text"] for t in tl),
            speaker_timeline=tl,
            words_data=build_word_timeline_json(tl, 8.5),
            duration_sec=8.5,
            lang="tr",
            custom_sets=extracted["custom_sets"],
            scene_beats=extracted["scene_beats"],
            aspect_ratio="16:9",
        )
        self.assertEqual(sb["aspect_ratio"], "16:9")
        self.assertIn("usta_firin", sb["custom_sets"])
        prop_kinds = [p["kind"] for p in sb["custom_sets"]["usta_firin"]["props"]]
        self.assertEqual(prop_kinds, ["counter", "sign_board"])
        self.assertEqual(sb["shots"][0]["set"], "usta_firin")
        two_char_shots = [s for s in sb["shots"] if len(s.get("actors") or {}) >= 2]
        self.assertTrue(two_char_shots)
        xs = sorted(abs(a["pos"][0]) for a in two_char_shots[0]["actors"].values())
        self.assertAlmostEqual(xs[-1], 0.68, places=2)

    def test_16x9_story_cartoon_allows_600s_while_vertical_caps_at_185s(self):
        from src.modules.code_to_video.engine import CodeToVideoEngine

        with tempfile.TemporaryDirectory() as tmp:
            tmp_root = Path(tmp)
            (tmp_root / "remotion" / "public" / "media").mkdir(parents=True, exist_ok=True)
            (tmp_root / "remotion" / "src" / "compositions").mkdir(parents=True, exist_ok=True)
            (tmp_root / "output").mkdir(parents=True, exist_ok=True)
            eng = CodeToVideoEngine(base_dir=tmp_root)

            captured_calls = []

            def _fake_egg_render(self_egg, **kw):
                captured_calls.append(kw)
                out_p = Path(kw["out_mp4"])
                out_p.parent.mkdir(parents=True, exist_ok=True)
                out_p.write_bytes(b"MP4" * 200)
                return {"duration_sec": kw["duration_sec"], "sets_used": ["bus_stop_morning"], "words_count": 100, "audio_mix": {"mixed": True}}

            def _fake_synth(self_vcm, text, output_path, **kw):
                Path(output_path).write_bytes(b"RIFF" + b"\x00" * 2048)
                return True

            with patch("src.voice_clone_manager.VoiceCloneManager.synthesize_speech", _fake_synth), \
                 patch.object(eng, "master_voice_audio", return_value=False), \
                 patch.object(eng, "measure_audio_duration", return_value=None), \
                 patch("src.modules.code_to_video.egghead_story_engine.EggheadStoryEngine.is_available", return_value=True), \
                 patch("src.modules.code_to_video.egghead_story_engine.EggheadStoryEngine.render_story_episode", _fake_egg_render), \
                 patch("src.modules.code_to_video.engine.subprocess.run"):
                res_wide = eng.render_code_video(
                    channel_id="ch_story_wide",
                    prompt_topic="Uzun Çizgi Film",
                    style_preset="storybook_noir",
                    is_vertical=False,
                    fps=30,
                    duration_sec=540.0,
                    visual_engine="egghead_toon_story",
                    voice_text="[ANLATICI]: On dakikalık 16:9 çizgi film testi.",
                    show_subtitles=False,
                    bgm_level="off",
                    use_story_voice_cast=False,
                )
                res_vert = eng.render_code_video(
                    channel_id="ch_story_vert",
                    prompt_topic="Kısa Shorts",
                    style_preset="storybook_noir",
                    is_vertical=True,
                    fps=30,
                    duration_sec=540.0,
                    visual_engine="egghead_toon_story",
                    voice_text="[ANLATICI]: Dikey shorts 185s sınırı.",
                    show_subtitles=False,
                    bgm_level="off",
                    use_story_voice_cast=False,
                )

            self.assertAlmostEqual(res_wide["duration"], 540.0, places=1)
            self.assertEqual(res_wide["fps"], 24)
            self.assertAlmostEqual(res_vert["duration"], 185.0, places=1)
            self.assertEqual(len(captured_calls), 2)

    def test_egghead_casts_real_story_characters_and_assigns_ardy_for_family_and_everyday_stories(self):
        narration = (
            "[ANLATICI]: Küçük bir kasaba tren istasyonunda her sabah aynı saatte bekleyen yaşlı bir adam vardı. "
            "Genç bir çocuk ona yaklaştı. Avukat mektubu uzattı. Kadın gözleri dolarak gülümsedi."
        )
        timeline = [
            {"role": "narrator", "start_sec": 0.0, "end_sec": 12.0, "color": "#fbbf24", "text": narration},
        ]
        words = build_word_timeline_json(timeline, 12.0)
        sp = ChannelManager().get_channel("niyaz_bagriyanik")["story_profile"]
        sb = build_hollywood_storyboard(
            title="Tren İstasyonunda Bekleyen Yaşlı Adam",
            narration_text=narration,
            speaker_timeline=timeline,
            words_data=words,
            duration_sec=12.0,
            lang="tr",
            story_profile=sp,
        )
        self.assertEqual(sb["presentation_mode"], "dramatic_reenactment")
        self.assertTrue(any(r in sb["cast"] for r in ("elder_mystery", "male_1", "female_1", "male_2")))
        non_narrator_actors_on_stage = [
            role
            for sh in sb["shots"]
            for role in (sh.get("actors") or {}).keys()
            if role != "narrator"
        ]
        self.assertTrue(non_narrator_actors_on_stage, f"Expected story characters on stage, got shots={sb['shots']}")
        self.assertTrue(sb.get("ardy_requests"), f"Expected ARDY clips requested, got {sb.get('ardy_requests')}")
        self.assertTrue(
            any(act.get("ardy_clip") for sh in sb["shots"] for act in (sh.get("actors") or {}).values()),
            "Expected active ARDY clips on cast actors",
        )

    def test_procedural_sfx_and_true_peak_limiter(self):
        import numpy as np
        from src.modules.code_to_video.procedural_sfx import (
            SR,
            build_word_duck_envelope,
            limit_true_peak,
            synthesize_sfx,
        )

        for kind in ("gunshot", "bullet_whiz", "rocket_ignite", "oof", "whoa", "applause", "wood_crack", "splash_big"):
            clip = synthesize_sfx(kind, seed=11)
            self.assertIsNotNone(clip, f"Missing synthesized clip for {kind}")
            self.assertEqual(clip.dtype, np.float32)
            self.assertGreater(len(clip), int(0.1 * SR))
            self.assertTrue(np.all(np.isfinite(clip)))
            self.assertGreater(float(np.max(np.abs(clip))), 0.05)

        t = np.linspace(0.0, 0.5, int(0.5 * SR), dtype=np.float32)
        loud = np.stack([1.85 * np.sin(2.0 * np.pi * 440.0 * t), 1.85 * np.sin(2.0 * np.pi * 440.0 * t)], axis=1)
        limited = limit_true_peak(loud, ceil_dbtp=-1.2, sr=SR)
        ceil_lin = 10.0 ** (-1.1 / 20.0)
        self.assertLessEqual(float(np.max(np.abs(limited))), ceil_lin)

        duck = build_word_duck_envelope(
            [{"word": "merhaba", "start": 0.2, "end": 0.6}],
            total_samples=SR,
            sr=SR,
            duck_db=-4.0,
        )
        self.assertEqual(len(duck), SR)
        self.assertLess(float(duck[int(0.4 * SR)]), 0.85)
        self.assertGreater(float(duck[int(0.95 * SR)]), 0.90)

    def test_video_qa_metrics_and_frozen_detection(self):
        import subprocess
        from src.modules.code_to_video.video_qa import run_video_qa

        with tempfile.TemporaryDirectory() as td:
            td_p = Path(td)
            moving_mp4 = td_p / "moving.mp4"
            frozen_mp4 = td_p / "frozen.mp4"
            sheet_jpg = td_p / "sheet.jpg"

            subprocess.run(
                [
                    "ffmpeg", "-y", "-f", "lavfi", "-i", "testsrc=duration=1.5:size=360x640:rate=30",
                    "-f", "lavfi", "-i", "sine=frequency=330:duration=1.5:sample_rate=48000",
                    "-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "aac", str(moving_mp4),
                ],
                capture_output=True,
                check=True,
                timeout=30,
            )
            subprocess.run(
                [
                    "ffmpeg", "-y", "-f", "lavfi", "-i", "color=c=#3b82f6:s=360x640:d=1.5:r=30",
                    "-f", "lavfi", "-i", "sine=frequency=330:duration=1.5:sample_rate=48000",
                    "-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "aac", str(frozen_mp4),
                ],
                capture_output=True,
                check=True,
                timeout=30,
            )

            qa_mov = run_video_qa(moving_mp4, contact_sheet_path=sheet_jpg, fps_override=30.0)
            self.assertEqual(qa_mov["width"], 360)
            self.assertEqual(qa_mov["height"], 640)
            self.assertTrue(qa_mov["has_audio"])
            self.assertEqual(qa_mov["black_frames"], [])
            self.assertEqual(qa_mov["frozen_spans"], [])
            self.assertGreaterEqual(qa_mov["score"], 80)
            self.assertTrue(sheet_jpg.exists())

            qa_frz = run_video_qa(frozen_mp4, fps_override=30.0)
            self.assertTrue(qa_frz["frozen_spans"], f"Expected frozen_spans on static frame video, got {qa_frz}")

    def test_director_reel_sets_hats_flying_props_and_flash(self):
        narr_west = "[ANLATICI]: Vahşi Batı kasabasında iki kovboy düello için karşılaştı! [ERKEK_1]: Sıra bende."
        tl = [{"role": "narrator", "start_sec": 0.0, "end_sec": 8.0, "color": "#fbbf24", "text": narr_west}]
        words = build_word_timeline_json(tl, 12.0)
        sb_west = build_hollywood_storyboard(
            title="Vahşi Batı Düellosu ve Uçan Kurşun",
            narration_text=narr_west,
            speaker_timeline=tl,
            words_data=words,
            duration_sec=12.0,
            lang="tr",
        )
        self.assertEqual(sb_west["sets"][0], "wild_west_town")
        self.assertEqual(sb_west["cast"].get("male_1", {}).get("hat"), "cowboy_hat")
        self.assertTrue(sb_west.get("flying_props"), "Expected auto bullet flying_prop in wild_west_town")
        self.assertEqual(sb_west["flying_props"][0]["kind"], "bullet")
        self.assertTrue(sb_west.get("flash_at"), "Expected hook flash_at pulse")
        self.assertTrue(any(c.get("type") == "gunshot" for c in sb_west.get("cues", [])))

        narr_robot = "[ANLATICI]: Ay'a gitmek isteyen küçük robot çatıda roket rampasını ateşledi!"
        words_r = build_word_timeline_json(
            [{"role": "narrator", "start_sec": 0.0, "end_sec": 10.0, "color": "#38bdf8", "text": narr_robot}],
            12.0,
        )
        sb_robot = build_hollywood_storyboard(
            title="Ay'a Gitmek İsteyen Küçük Robot ve Roket",
            narration_text=narr_robot,
            speaker_timeline=[{"role": "narrator", "start_sec": 0.0, "end_sec": 10.0, "color": "#38bdf8", "text": narr_robot}],
            words_data=words_r,
            duration_sec=12.0,
            lang="tr",
        )
        self.assertEqual(sb_robot["sets"][0], "rooftop_moon_workshop")
        self.assertTrue(sb_robot.get("flying_props"))
        self.assertEqual(sb_robot["flying_props"][0]["kind"], "rocket")

    def test_render_endpoint_accepts_llm_shaped_list_custom_sets_and_string_beats(self):
        from fastapi.testclient import TestClient
        import src.server as server_mod

        captured = {}

        def _fake_render_task(channel_id: str, exec_id: str, payload):
            captured["channel_id"] = channel_id
            captured["norm"] = server_mod._normalize_code_video_payload_fields(payload)

        with patch.object(server_mod, "run_code_to_video_task", side_effect=_fake_render_task):
            client = TestClient(server_mod.app)
            rsp = client.post(
                "/api/code-to-video/render",
                json={
                    "channel_id": "ch_test",
                    "row_id": 7,
                    "prompt_topic": "",
                    "plan_title": "Küçük Robot",
                    "keywords": ["robot", "ay"],
                    "seo_tags": "robot, roket, uzay",
                    "visual_engine": "egghead_toon_story",
                    "custom_sets": [{"id": "moon_roof", "mode": "outdoor", "props": []}],
                    "scene_beats": ["Açılış kancası", {"set": "moon_roof", "description": "Roket kalkışı"}],
                    "storyboard_override": {
                        "sets": ["moon_roof"],
                        "cast": [{"role": "male_1", "hat": "robot_antenna"}],
                        "flying_props": [{"kind": "rocket", "t0": 2.0, "t1": 3.5, "follow_camera": True}],
                    },
                },
            )
            self.assertEqual(rsp.status_code, 200, rsp.text)
            body = rsp.json()
            self.assertTrue(body.get("success"))
            self.assertTrue(body.get("exec_id"))
            norm = captured["norm"]
            self.assertEqual(norm["row_id"], "7")
            self.assertEqual(norm["prompt_topic"], "Küçük Robot")
            self.assertEqual(norm["keywords"], "robot, ay")
            self.assertEqual(norm["seo_tags"], ["robot", "roket", "uzay"])
            self.assertIn("moon_roof", norm["custom_sets"])
            self.assertEqual(norm["scene_beats"][0], {"description": "Açılış kancası"})
            self.assertEqual(norm["storyboard_override"]["cast"]["male_1"]["hat"], "robot_antenna")

    def test_sanitize_narration_strips_gemini_ui_and_kod_snippet_json(self):
        from src.modules.code_to_video.story_voice_cast import (
            parse_story_dialogue,
            sanitize_story_narration,
            sanitize_story_title,
        )

        raw = """Gemini şunu dedi
**VİDEO BAŞLIĞI:** **DÜRÜM YERKEN GELEN**
[ANLATICI]: On sekiz kiloluk elektrikli bisiklet yirmi beş kilometre hızla çarpınca, havada uçan tek şey sıcacık bir Adana dürüm oldu!
[ERKEK_1]: Abi çok özür dilerim, vallahi görmedim!
[GIZEMLI]: İşin sırrı şu: Bir damla hoşgörü her kazayı kahkahaya çevirir.
Kod snippet'i
{ "sets": ["neighborhood_street"], "custom_sets": [{ "id": "durumcu_sokagi" }], "flying_props": [{ "kind": "rocket" }] }
"""
        clean = sanitize_story_narration(raw)
        self.assertNotIn("Gemini şunu dedi", clean)
        self.assertNotIn("Kod snippet", clean)
        self.assertNotIn("durumcu_sokagi", clean)
        self.assertNotIn("flying_props", clean)
        self.assertNotIn("**VİDEO BAŞLIĞI", clean)
        self.assertIn("Adana dürüm", clean)

        turns = parse_story_dialogue(raw)
        joined = " ".join(t["text"] for t in turns)
        self.assertNotIn("Kod snippet", joined)
        self.assertNotIn("flying_props", joined)
        self.assertIn("hoşgörü", joined)
        self.assertEqual(sanitize_story_title("**VİDEO BAŞLIĞI:** **DÜRÜM YERKEN GELEN**"), "DÜRÜM YERKEN GELEN")

    def test_durum_ebike_crash_choreography_no_rocket_no_fake_whatsapp_or_heart(self):
        narr = (
            "[ANLATICI]: On sekiz kiloluk elektrikli bisiklet çarpınca, havada uçan tek şey sıcacık bir Adana dürüm oldu! "
            "Oğuzhan fren sıktı ama tekerlek kaydı. Dürüm havada üç takla attı ve ikisi kaldırıma kapaklandı. "
            "[ERKEK_1]: Abi çok özür dilerim, vallahi görmedim! "
            "[ANLATICI]: Adam yerdeki dürüme baktı ve gülümsedi. "
            "[GIZEMLI]: İşin sırrı şu: Bir damla hoşgörü kazayı kahkahaya çevirir."
        )
        tl = [
            {"role": "narrator", "start_sec": 0.0, "end_sec": 12.0, "color": "#fbbf24", "text": narr},
            {"role": "male_1", "start_sec": 12.2, "end_sec": 15.0, "color": "#38bdf8", "text": "Abi çok özür dilerim!"},
            {"role": "elder_mystery", "start_sec": 15.2, "end_sec": 20.0, "color": "#fb7185", "text": "Bir damla hoşgörü yeter."},
        ]
        words = build_word_timeline_json(tl, 22.0)
        sb = build_hollywood_storyboard(
            title="**VİDEO BAŞLIĞI:** Dürüm Yerken Gelen Kaza",
            narration_text=narr,
            speaker_timeline=tl,
            words_data=words,
            duration_sec=22.0,
            lang="tr",
            custom_sets={"durumcu_sokagi": {"description": "dark empty room without props"}},
            storyboard_override={"flying_props": [{"kind": "rocket", "t0": 3.0, "t1": 5.0}]},
        )
        self.assertEqual(sb["custom_sets"], {}, "Empty custom_sets with <2 props must be rejected")
        self.assertEqual(sb["sets"][0], "neighborhood_street")
        self.assertTrue(sb.get("vehicles"), "Expected auto 3D ebike vehicle choreography")
        self.assertEqual(sb["vehicles"][0]["kind"], "ebike")
        self.assertIsNotNone(sb["vehicles"][0]["crash_at"])
        self.assertEqual(sb["flying_props"][0]["kind"], "durum_wrap")
        self.assertFalse(any(fp.get("kind") == "rocket" for fp in sb["flying_props"]))
        self.assertEqual(sb["overlays"]["message_cards"], [], "Must NOT show fake WhatsApp without phone/message cues")
        self.assertFalse(any("**" in b.get("text", "") for b in sb["overlays"]["badges"]))
        for sh in sb["shots"]:
            self.assertNotIn("female_1", sh.get("actors", {}))
            for act in (sh.get("actors") or {}).values():
                self.assertEqual(act.get("heart", 0), 0)
                self.assertEqual(act.get("blush", 0), 0)
        self.assertTrue(any(c.get("type") == "crash_impact" for c in sb.get("cues", [])))

    def test_mystery_story_no_false_heartbreak_and_offscreen_radio(self):
        narr = (
            "[ANLATICI] Fırtına Gölkıyı'na vurduğu an bütün saatler 00.17'de durdu. "
            "Arda cep saatinin yanında duran telsizi dinledi; kayıp babası Cem'in çağrı kodu duyuldu. "
            "[KADIN_1] Bu sinyal kapalı fenerden geliyor. "
            "[ANLATICI] Ece haritada fenerin bodrumunu işaretledi. Telsiz cızırdadı. "
            "[ERKEK_2] Hayır Arda, feneri sakın yakma."
        )
        tl = [
            {"role": "narrator", "start_sec": 0.0, "end_sec": 12.0, "color": "#fbbf24", "text": "Fırtına Gölkıyı'na vurduğu an bütün saatler 00.17'de durdu. Arda cep saatinin yanında duran telsizi dinledi; kayıp babası Cem'in çağrı kodu duyuldu."},
            {"role": "female_1", "start_sec": 12.2, "end_sec": 16.0, "color": "#f472b6", "text": "Bu sinyal kapalı fenerden geliyor."},
            {"role": "narrator", "start_sec": 16.2, "end_sec": 24.0, "color": "#fbbf24", "text": "Ece haritada fenerin bodrumunu işaretledi. Telsiz cızırdadı."},
            {"role": "male_2", "start_sec": 24.2, "end_sec": 29.0, "color": "#34d399", "text": "Hayır Arda, feneri sakın yakma."},
        ]
        words = build_word_timeline_json(tl, 29.5)
        sb = build_hollywood_storyboard(
            title="00:17: Kayıp Fener",
            narration_text=narr,
            speaker_timeline=tl,
            words_data=words,
            duration_sec=29.5,
            lang="tr",
            story_profile={"presentation_mode": "dramatic_reenactment", "host": {"species": "wise_uncle", "studio_env": "fireplace_library"}},
            scene_beats=[
                {"start_sec": 0, "end_sec": 12, "set": "clockmaker_workshop", "description": "Saatçi atölyesi cep saati ve telsiz."},
                {"start_sec": 12, "end_sec": 29.5, "set": "stormy_lighthouse", "description": "Fırtınalı fener ve telsiz sinyali."},
            ],
        )
        # 1. Zero false romance/heartbreak
        for sh in sb["shots"]:
            for role, act in (sh.get("actors") or {}).items():
                self.assertEqual(act.get("heartbreak", 0), 0, f"Unexpected heartbreak on {role}")
                self.assertEqual(act.get("heart", 0), 0, f"Unexpected heart on {role}")
                self.assertNotEqual(act.get("propR"), "phone_chat", f"Unexpected phone_chat in mystery on {role}")
        # 2. Offscreen radio voice ("Hayır Arda, feneri sakın yakma") must NOT spawn male_2 physically on stage
        radio_shots = [sh for sh in sb["shots"] if sh.get("speaker") == "male_2"]
        self.assertTrue(radio_shots)
        for rs in radio_shots:
            self.assertNotIn("male_2", rs.get("actors") or {})
        # 3. PiP must appear ONLY on narrator beats (never during character dialogue)
        self.assertTrue(any(sh.get("show_narrator_pip") for sh in sb["shots"]))
        for sh in sb["shots"]:
            if sh.get("speaker") != "narrator":
                self.assertFalse(sh.get("show_narrator_pip"), "PiP must be hidden when character speaks")

    def test_no_narrator_channel_mode(self):
        narr = "[ERKEK_1] Bu saat neden geriye gidiyor? [KADIN_1] Fenerden sinyal geliyor, acele et!"
        tl = [
            {"role": "male_1", "start_sec": 0.0, "end_sec": 5.0, "color": "#38bdf8", "text": "Bu saat neden geriye gidiyor?"},
            {"role": "female_1", "start_sec": 5.2, "end_sec": 10.5, "color": "#f472b6", "text": "Fenerden sinyal geliyor, acele et!"},
        ]
        words = build_word_timeline_json(tl, 11.0)
        sb = build_hollywood_storyboard(
            title="Anlatıcısız Diyalog",
            narration_text=narr,
            speaker_timeline=tl,
            words_data=words,
            duration_sec=11.0,
            lang="tr",
            story_profile={"narrator_mode": "none", "host": {"name": "HiddenHost", "species": "wise_uncle"}},
        )
        self.assertTrue(sb["hide_narrator"])
        self.assertEqual(sb["narrator_mode"], "none")
        self.assertNotIn("narrator", sb["cast"])
        for sh in sb["shots"]:
            self.assertFalse(sh.get("show_narrator_pip"))
            self.assertNotIn("narrator", sh.get("actors") or {})

    def test_closeup_camera_locks_actor_x(self):
        narr = "[ERKEK_1] Dinle beni Ece. [KADIN_1] Duyuyorum Arda."
        tl = [
            {"role": "male_1", "start_sec": 0.0, "end_sec": 4.5, "color": "#38bdf8", "text": "Dinle beni Ece."},
            {"role": "female_1", "start_sec": 4.7, "end_sec": 9.5, "color": "#f472b6", "text": "Duyuyorum Arda."},
        ]
        words = build_word_timeline_json(tl, 10.0)
        sb = build_hollywood_storyboard(
            title="Kadraj Kilidi",
            narration_text=narr,
            speaker_timeline=tl,
            words_data=words,
            duration_sec=10.0,
            lang="tr",
            story_profile={"presentation_mode": "dramatic_reenactment"},
        )
        looks_x = [abs(k["look"][0]) for k in sb["camera_keys"] if len(k.get("look", [])) >= 1]
        self.assertTrue(any(lx >= 0.40 for lx in looks_x), f"Expected closeups locked on ±0.42, got {looks_x}")

    def test_zero_slip_locomotion_and_contextual_ik_poses(self):
        narr = (
            "[ERKEK_1] Yağmurda yorgun adımlarla yürüyorum. "
            "[ERKEK_1] Oğlum telefonla aradı. "
            "[ERKEK_1] Gece masada faturalara baktım."
        )
        tl = [
            {"role": "male_1", "start_sec": 0.0, "end_sec": 3.5, "color": "#38bdf8", "text": "Yağmurda yorgun adımlarla yürüyorum."},
            {"role": "male_1", "start_sec": 3.7, "end_sec": 7.0, "color": "#38bdf8", "text": "Oğlum telefonla aradı."},
            {"role": "male_1", "start_sec": 7.2, "end_sec": 11.0, "color": "#38bdf8", "text": "Gece masada faturalara baktım."},
        ]
        words = build_word_timeline_json(tl, 11.5)
        sb = build_hollywood_storyboard(
            title="Yorgun Baba",
            narration_text=narr,
            speaker_timeline=tl,
            words_data=words,
            duration_sec=11.5,
            lang="tr",
            story_profile={"narrator_mode": "none", "presentation_mode": "dramatic_reenactment"},
            scene_beats=[
                {"start_sec": 0.0, "end_sec": 3.6, "set": "rainy_street_night"},
                {"start_sec": 3.6, "end_sec": 7.1, "set": "rainy_street_night", "pose": "hold_phone_ear"},
                {"start_sec": 7.1, "end_sec": 11.5, "set": "bedroom_desk", "pose": "sit_slumped"},
            ],
        )
        # Traversal shot in rainy street must assign path & tired gait
        walk_shots = [sh for sh in sb["shots"] if (sh.get("actors") or {}).get("male_1", {}).get("from_pos")]
        self.assertTrue(walk_shots, "Expected zero-slip walk traversal on rainy street")
        self.assertEqual(walk_shots[0]["actors"]["male_1"]["gait"], "walk_tired")
        # Poses assigned cleanly
        poses = [sh["actors"]["male_1"].get("pose") for sh in sb["shots"] if "male_1" in (sh.get("actors") or {})]
        self.assertIn("hold_phone_ear", poses)
        self.assertIn("sit_slumped", poses)


if __name__ == "__main__":
    unittest.main()
