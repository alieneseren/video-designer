"""
sim_to_remotion.py
==================
SQLite'ta saklanan kelimesi kelimesine (verbatim) simülasyon/dizi bölümlerini,
"Klasörden Stickman Video" (`remotion_folder_studio.py`) ile doğrudan render
edilebilen eksiksiz bir **3D Three.js WebGL** (veya 2D) Remotion projesine derler.

Özellikler:
- İzole Post-Prodüksiyon 25 sn 3D İntro (`ChipZoomIntro.tsx`):
  Evren (Kara Delik) -> Dünya (Antalya) -> MacBook Pro (M4) -> Silikon Çip Devreleri.
  (Bu intro metni bölüm simülasyonu bittikten sonra eklenir; yerel LLM bunu görmez.)
- Tüm 7 Bölüm Mekânı için Tam 3D Sahne + Eklemli Karakterler (`SimFilmVideo3D.tsx`):
  Antalya Sahili, CR-6 Atölyesi, NASA Merkezi, Fırlatma Rampası, Uzay Gemisi Kokpiti,
  Yörünge İstasyonu, Kara Delik Olay Ufku ve Silikon Çekirdek (Wireframe Çöküşlü).
- Sinek Beyni Harmonik Adaptif Müzik Motoru (`adaptiveBgm: true`) entegrasyonu.
"""

from __future__ import annotations

import json
import math
import re
import struct
import time
import uuid
import wave
from pathlib import Path
from typing import Any, Dict, List

try:
    from src.connectome.adaptive_film_scorer import render_adaptive_film_bgm
except ImportError:
    from connectome.adaptive_film_scorer import render_adaptive_film_bgm

BASE_DIR = Path(__file__).resolve().parents[2]
SIM_PROJECTS_ROOT = BASE_DIR / "scratch" / "sim_film_projects"


def _write_wav_mono(path: Path, samples: List[float], sample_rate: int = 44100) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with wave.open(str(path), "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sample_rate)
        frames = bytearray()
        for s in samples:
            clamped = max(-0.98, min(0.98, float(s)))
            frames.extend(struct.pack("<h", int(clamped * 32767)))
        wf.writeframes(bytes(frames))


def _synthesize_sim_sfx(sfx_dir: Path) -> None:
    sr = 44100
    # 1. glitch_static.wav (0.45s crisp digital glitch burst)
    n_glitch = int(sr * 0.45)
    glitch_samples = []
    for i in range(n_glitch):
        t = i / sr
        env = math.exp(-t * 7.5)
        tone = math.sin(2 * math.pi * (180 + 950 * ((i * 37) % 13) / 13.0) * t)
        snap = 0.6 if (i % 410 < 18) else 0.15
        glitch_samples.append(tone * env * snap * 0.7)
    _write_wav_mono(sfx_dir / "glitch_static.wav", glitch_samples, sr)

    # 2. heartbeat_tension.wav (0.9s double thud)
    n_hb = int(sr * 0.9)
    hb_samples = []
    for i in range(n_hb):
        t = i / sr
        p1 = math.exp(-((t - 0.15) ** 2) / 0.0018) * math.sin(2 * math.pi * 58 * t)
        p2 = 0.75 * math.exp(-((t - 0.36) ** 2) / 0.0022) * math.sin(2 * math.pi * 52 * t)
        hb_samples.append((p1 + p2) * 0.85)
    _write_wav_mono(sfx_dir / "heartbeat_tension.wav", hb_samples, sr)

    # 3. clock_tick.wav (0.6s eerie tick)
    n_ck = int(sr * 0.6)
    ck_samples = []
    for i in range(n_ck):
        t = i / sr
        t1 = math.exp(-max(0.0, t - 0.05) * 45.0) * math.sin(2 * math.pi * 1400 * t) if t >= 0.05 else 0.0
        t2 = 0.7 * math.exp(-max(0.0, t - 0.35) * 45.0) * math.sin(2 * math.pi * 1100 * t) if t >= 0.35 else 0.0
        ck_samples.append((t1 + t2) * 0.6)
    _write_wav_mono(sfx_dir / "clock_tick.wav", ck_samples, sr)

    # 4. chip_zoom_riser.wav (1.2s cosmic sweep into silicon)
    n_riser = int(sr * 1.2)
    riser_samples = []
    for i in range(n_riser):
        t = i / sr
        freq = 65.0 + 420.0 * (t / 1.2) ** 2
        env = min(1.0, t * 4.0) * math.exp(-max(0.0, t - 0.85) * 4.5)
        riser_samples.append(math.sin(2 * math.pi * freq * t) * env * 0.65)
    _write_wav_mono(sfx_dir / "chip_zoom_riser.wav", riser_samples, sr)


def _clean_line(text: str) -> str:
    return re.sub(r"\s+", " ", str(text or "")).strip()


def _infer_emotion_from_text(text: str, suspicion: int, default_emotion: str) -> str:
    low = text.lower()
    if any(k in low for k in ("gerçek değil", "kopya", "not real", "sim_id", "wireframe")):
        return "revelation"
    if any(k in low for k in ("şok", "olamaz", "imkansız", "dondu", "froze", "impossible")):
        return "shocked"
    if suspicion >= 60:
        return "tense"
    if any(k in low for k in ("neden", "nasıl", "garip", "tuhaf", "why", "strange")):
        return "curious"
    return default_emotion


def _build_intro_scenes(sim: Dict[str, Any]) -> List[Dict[str, Any]]:
    lang = sim.get("language", "tr")
    intro_cfg = sim.get("intro_config") or {}
    lines = intro_cfg.get("lines") or []
    if not lines:
        lines = [
            {
                "id": "intro_1",
                "environment": "intro_cosmos",
                "text": (
                    f"Ben {sim.get('persona_name', 'Ali')}. {sim.get('town_name', 'Antalya')} kıyısında kod yazan sıradan bir bilgisayar mühendisiydim."
                    if lang == "tr"
                    else f"I'm {sim.get('persona_name', 'Ali')}, an ordinary software engineer living by the coast of {sim.get('town_name', 'Antalya')}."
                ),
                "durationSec": 6.2,
            },
            {
                "id": "intro_2",
                "environment": "intro_earth_antalya",
                "text": (
                    "Bir çekilişi kazanıp NASA gezisine gittiğimde ve uzaya fırlatıldığımda hayatımın macerasına çıktığımı sandım."
                    if lang == "tr"
                    else "When a NASA raffle trip turned into a deep-space mission, I thought it was the adventure of a lifetime."
                ),
                "durationSec": 6.4,
            },
            {
                "id": "intro_3",
                "environment": "intro_macbook_desk",
                "text": (
                    "Rüzgârı, korkuyu, yerçekimini her şeyi gerçek hissettim."
                    if lang == "tr"
                    else "I felt the wind, the gravity, and every single heartbeat."
                ),
                "durationSec": 5.0,
            },
            {
                "id": "intro_4",
                "environment": "intro_silicon_chip",
                "text": (
                    "Ama aslında... ben hiç gerçek olmamışım."
                    if lang == "tr"
                    else "But the truth was... I was never real at all."
                ),
                "durationSec": 5.6,
            },
        ]

    intro_scenes: List[Dict[str, Any]] = []
    for idx, ln in enumerate(lines, start=1):
        sid = str(ln.get("id") or f"intro_{idx}")
        txt = _clean_line(ln.get("text") or "")
        if not txt:
            continue
        dur = max(3.5, float(ln.get("durationSec") or ln.get("durationInSeconds") or 5.8))
        intro_scenes.append({
            "id": sid,
            "title": f"İntro {idx}/4" if lang == "tr" else f"Intro {idx}/4",
            "dayNumber": 0,
            "isIntro": True,
            "speaker": "ali" if sim.get("series_template") else "subject",
            "speakerGender": "male",
            "speakerLabel": f"{sim.get('persona_name', 'Ali')} [GİRİŞ]" if lang == "tr" else f"{sim.get('persona_name', 'Ali')} [PROLOGUE]",
            "beatKind": "intro",
            "environment": str(ln.get("environment") or "intro_cosmos"),
            "suspicion": 0,
            "text": txt,
            "emotion": "intro",
            "audioFile": f"audio/{sid}.wav",
            "sfxFile": "sfx/chip_zoom_riser.wav" if idx == len(lines) else "",
            "sfxVolume": 0.25 if idx == len(lines) else 0.0,
            "durationInSeconds": dur,
        })
    return intro_scenes


def _select_verbatim_scenes(
    sim: Dict[str, Any],
    days: List[Dict[str, Any]],
    max_scenes: int = 36,
) -> List[Dict[str, Any]]:
    scenes: List[Dict[str, Any]] = []
    lang = sim.get("language", "tr")
    persona_name = sim.get("persona_name") or "Ali Enes"
    is_series = bool(sim.get("series_template"))

    for day in days:
        d_num = int(day.get("day_number") or 1)
        susp_before = int(day.get("suspicion_before") or 0)
        susp_after = int(day.get("suspicion_after") or susp_before)
        anomaly_id = str(day.get("anomaly_id") or "normal_day")
        transcript = day.get("transcript") or []
        total_items = max(1, len(transcript))

        for idx, item in enumerate(transcript):
            progress_ratio = (idx + 1) / total_items
            interp_susp = int(round(susp_before + (susp_after - susp_before) * progress_ratio))
            role = item.get("role")
            env = str(item.get("environment") or (
                "blackhole_horizon" if interp_susp >= 60 else "antalya_coast"
            ))
            if role == "world":
                txt = _clean_line(item.get("speech") or item.get("raw") or "")
                if not txt:
                    continue
                sp = str(item.get("speaker") or "narrator")
                sp_label = str(item.get("speakerLabel") or ("GÖZLEM" if sp == "narrator" else sp.upper()))
                sp_gender = "female" if sp == "elena" else "male"
                is_glitch_turn = anomaly_id != "normal_day" and idx >= max(2, total_items // 2)
                emo = _infer_emotion_from_text(txt, interp_susp, "tense" if is_glitch_turn else "calm")
                scenes.append({
                    "id": f"d{d_num}_w{idx+1}",
                    "title": f"{'Bölüm' if is_series else 'Gün'} {d_num} · {sp_label}",
                    "dayNumber": d_num,
                    "isIntro": False,
                    "speaker": sp,
                    "speakerGender": sp_gender,
                    "speakerLabel": sp_label,
                    "beatKind": "world_anomaly" if is_glitch_turn else "world",
                    "environment": env,
                    "suspicion": interp_susp,
                    "text": txt,
                    "emotion": emo,
                    "audioFile": f"audio/d{d_num}_w{idx+1}.wav",
                    "sfxFile": "sfx/glitch_static.wav" if is_glitch_turn else "sfx/clock_tick.wav",
                    "sfxVolume": 0.24 if is_glitch_turn else 0.14,
                    "durationInSeconds": max(3.2, min(14.0, round(len(txt.split()) / 2.15 + 0.65, 2))),
                })
            else:
                thought = _clean_line(item.get("thought") or "")
                speech = _clean_line(item.get("speech") or "")
                subj_sp = str(item.get("speaker") or ("ali" if is_series else "subject"))
                if thought:
                    emo_t = _infer_emotion_from_text(thought, interp_susp, "curious")
                    scenes.append({
                        "id": f"d{d_num}_t{idx+1}",
                        "title": f"{'Bölüm' if is_series else 'Gün'} {d_num} · {'İç Ses' if lang == 'tr' else 'Thought'}",
                        "dayNumber": d_num,
                        "isIntro": False,
                        "speaker": subj_sp,
                        "speakerGender": "male",
                        "speakerLabel": f"{persona_name} [İÇ SES]" if lang == "tr" else f"{persona_name} [THOUGHT]",
                        "beatKind": "inner_thought",
                        "environment": env,
                        "suspicion": interp_susp,
                        "text": thought,
                        "emotion": emo_t,
                        "audioFile": f"audio/d{d_num}_t{idx+1}.wav",
                        "sfxFile": "sfx/heartbeat_tension.wav" if interp_susp >= 30 else "",
                        "sfxVolume": 0.20,
                        "durationInSeconds": max(3.0, min(13.0, round(len(thought.split()) / 2.15 + 0.55, 2))),
                    })
                if speech:
                    emo_s = _infer_emotion_from_text(speech, interp_susp, "calm")
                    scenes.append({
                        "id": f"d{d_num}_s{idx+1}",
                        "title": f"{'Bölüm' if is_series else 'Gün'} {d_num} · {persona_name}",
                        "dayNumber": d_num,
                        "isIntro": False,
                        "speaker": subj_sp,
                        "speakerGender": "male",
                        "speakerLabel": persona_name,
                        "beatKind": "dialogue",
                        "environment": env,
                        "suspicion": interp_susp,
                        "text": speech,
                        "emotion": emo_s,
                        "audioFile": f"audio/d{d_num}_s{idx+1}.wav",
                        "sfxFile": "sfx/glitch_static.wav" if (anomaly_id != "normal_day" and idx >= len(transcript) - 2) else "",
                        "sfxVolume": 0.18,
                        "durationInSeconds": max(3.0, min(13.0, round(len(speech.split()) / 2.15 + 0.55, 2))),
                    })

    if not scenes:
        raise ValueError("Seçilen simülasyon günlerinde/bölümlerinde işlenecek transkript bulunamadı.")

    if len(scenes) <= max_scenes:
        return scenes

    keep_indices = {0, len(scenes) - 1}
    step = len(scenes) / max(1, max_scenes - 2)
    cur = step
    while len(keep_indices) < max_scenes and int(round(cur)) < len(scenes) - 1:
        keep_indices.add(int(round(cur)))
        cur += step
    return [scenes[i] for i in sorted(keep_indices)]


_CHIP_ZOOM_INTRO_TSX = """import React, { useMemo } from "react";
import { AbsoluteFill, interpolate, useCurrentFrame, useVideoConfig } from "remotion";
import { ThreeCanvas } from "@remotion/three";
import { useThree } from "@react-three/fiber";

const IntroCameraRig: React.FC<{ pos: [number, number, number]; target: [number, number, number] }> = ({ pos, target }) => {
  const camera = useThree((s) => s.camera);
  camera.position.set(pos[0], pos[1], pos[2]);
  camera.lookAt(target[0], target[1], target[2]);
  camera.updateMatrixWorld();
  return null;
};

export const ChipZoomIntro: React.FC<{
  text: string;
  environment: string;
  sceneIndex: number;
  width: number;
  height: number;
}> = ({ text, environment, sceneIndex, width, height }) => {
  const frame = useCurrentFrame();
  const { durationInFrames } = useVideoConfig();
  const t = Math.min(1, frame / Math.max(1, durationInFrames));

  const stage = useMemo(() => {
    if (environment === "intro_earth_antalya") return 1;
    if (environment === "intro_macbook_desk") return 2;
    if (environment === "intro_silicon_chip") return 3;
    return Math.min(3, sceneIndex);
  }, [environment, sceneIndex]);

  const camZ = interpolate(t, [0, 1], [stage === 0 ? 11.5 : stage === 1 ? 8.8 : stage === 2 ? 7.0 : 5.4, 2.3]);
  const camY = interpolate(t, [0, 1], [stage === 2 ? 2.5 : 1.5, stage === 3 ? 0.85 : 0.4]);
  const camX = interpolate(t, [0, 1], [stage % 2 === 0 ? -0.9 : 0.9, 0]);
  const spin = frame * 0.018;

  const stars = useMemo(() => {
    const arr: Array<[number, number, number, number]> = [];
    for (let i = 0; i < 140; i++) {
      const a = i * 2.39996;
      const rad = 7 + (i % 15) * 0.9;
      const y = ((i * 19) % 24) - 12;
      arr.push([Math.cos(a) * rad, y, Math.sin(a) * rad - 4, 0.04 + (i % 3) * 0.025]);
    }
    return arr;
  }, []);

  const circuitNodes = useMemo(() => {
    const arr: Array<[number, number]> = [];
    for (let x = -3; x <= 3; x += 1) {
      for (let z = -2; z <= 2; z += 1) {
        arr.push([x * 0.68, z * 0.68]);
      }
    }
    return arr;
  }, []);

  return (
    <AbsoluteFill style={{ backgroundColor: "#02040a" }}>
      <ThreeCanvas
        width={width}
        height={height}
        camera={{ position: [camX, camY, camZ], fov: 44 }}
        gl={{ antialias: true, powerPreference: "high-performance" }}
      >
        <IntroCameraRig pos={[camX, camY, camZ]} target={[0, stage === 2 ? 0.15 : 0, 0]} />
        <color attach="background" args={[stage === 3 ? "#030712" : "#02040c"]} />
        <fog attach="fog" args={["#02040c", 5, 26]} />
        <ambientLight intensity={0.5} />
        <directionalLight position={[5, 8, 6]} intensity={1.9} color="#7dd3fc" />
        <pointLight position={[-4, 2.5, 4]} intensity={2.4} color="#f59e0b" />

        {/* Deterministik Yıldız Alanı */}
        {stage <= 1 && stars.map(([sx, sy, sz, sr], idx) => (
          <mesh key={`st_${idx}`} position={[sx, sy, sz]}>
            <sphereGeometry args={[sr, 6, 6]} />
            <meshBasicMaterial color={idx % 5 === 0 ? "#bae6fd" : "#e2e8f0"} />
          </mesh>
        ))}

        {stage === 0 && (
          <group rotation={[0.32, spin, 0.08]}>
            <mesh>
              <sphereGeometry args={[1.25, 36, 36]} />
              <meshStandardMaterial color="#000000" roughness={0.05} metalness={0.95} />
            </mesh>
            <mesh rotation={[Math.PI / 2.15, 0, 0]}>
              <torusGeometry args={[2.35, 0.24, 24, 80]} />
              <meshStandardMaterial color="#f97316" emissive="#ea580c" emissiveIntensity={1.9} />
            </mesh>
            <mesh rotation={[Math.PI / 2.15, 0, 0]}>
              <torusGeometry args={[3.25, 0.09, 18, 80]} />
              <meshStandardMaterial color="#38bdf8" emissive="#0284c7" emissiveIntensity={1.4} />
            </mesh>
            {/* Kutup Jetleri */}
            <mesh position={[0, 2.6, 0]}>
              <cylinderGeometry args={[0.04, 0.28, 3.8, 16]} />
              <meshStandardMaterial color="#38bdf8" emissive="#0ea5e9" emissiveIntensity={1.2} transparent opacity={0.5} />
            </mesh>
            <mesh position={[0, -2.6, 0]}>
              <cylinderGeometry args={[0.28, 0.04, 3.8, 16]} />
              <meshStandardMaterial color="#38bdf8" emissive="#0ea5e9" emissiveIntensity={1.2} transparent opacity={0.5} />
            </mesh>
          </group>
        )}

        {stage === 1 && (
          <group rotation={[0.18, spin * 0.65, 0]}>
            <mesh>
              <sphereGeometry args={[1.95, 40, 40]} />
              <meshStandardMaterial color="#0369a1" roughness={0.5} metalness={0.2} />
            </mesh>
            {/* Kara Kıtası & Akdeniz */}
            <mesh position={[0.4, 0.6, 1.38]} rotation={[0.2, 0.2, 0]}>
              <sphereGeometry args={[0.68, 20, 20]} />
              <meshStandardMaterial color="#15803d" roughness={0.85} />
            </mesh>
            <mesh scale={[1.06, 1.06, 1.06]}>
              <sphereGeometry args={[1.95, 28, 28]} />
              <meshStandardMaterial color="#38bdf8" wireframe transparent opacity={0.28} />
            </mesh>
            {/* Antalya Işık İşareti */}
            <mesh position={[0.52, 0.62, 1.86]}>
              <sphereGeometry args={[0.11, 16, 16]} />
              <meshStandardMaterial color="#fbbf24" emissive="#f59e0b" emissiveIntensity={3.0} />
            </mesh>
          </group>
        )}

        {stage === 2 && (
          <group rotation={[0.08, Math.sin(frame * 0.015) * 0.14, 0]}>
            <mesh position={[0, -0.78, 0]}>
              <boxGeometry args={[6.2, 0.26, 3.5]} />
              <meshStandardMaterial color="#1e293b" roughness={0.7} />
            </mesh>
            {/* MacBook Pro Alüminyum Gövde */}
            <mesh position={[0, -0.54, 0.22]}>
              <boxGeometry args={[2.6, 0.12, 1.75]} />
              <meshStandardMaterial color="#94a3b8" metalness={0.85} roughness={0.25} />
            </mesh>
            <mesh position={[0, 0.36, -0.65]} rotation={[-0.16, 0, 0]}>
              <boxGeometry args={[2.6, 1.72, 0.08]} />
              <meshStandardMaterial color="#0f172a" emissive="#0284c7" emissiveIntensity={0.6 + t * 0.9} metalness={0.7} />
            </mesh>
            {/* Ekranda Kod Satırları */}
            {[0.75, 0.45, 0.15, -0.15].map((ly, li) => (
              <mesh key={li} position={[-0.25, ly, -0.57]} rotation={[-0.16, 0, 0]}>
                <boxGeometry args={[1.45 - li * 0.18, 0.1, 0.02]} />
                <meshStandardMaterial color="#38bdf8" emissive="#38bdf8" emissiveIntensity={1.6} />
              </mesh>
            ))}
            {/* Kırmızı STH Mini Araba Totemi */}
            <mesh position={[1.85, -0.57, 0.45]} rotation={[0, -0.4, 0]}>
              <boxGeometry args={[0.42, 0.16, 0.22]} />
              <meshStandardMaterial color="#dc2626" metalness={0.75} roughness={0.2} />
            </mesh>
          </group>
        )}

        {stage === 3 && (
          <group rotation={[0.42, Math.sin(frame * 0.02) * 0.22, 0]}>
            {/* M4 24GB Silikon Çip Katmanı */}
            <mesh position={[0, -0.18, 0]}>
              <boxGeometry args={[6.0, 0.2, 4.8]} />
              <meshStandardMaterial color="#020617" metalness={0.85} roughness={0.2} />
            </mesh>
            <mesh position={[0, 0.05, 0]}>
              <boxGeometry args={[2.0, 0.24, 2.0]} />
              <meshStandardMaterial color="#0f172a" emissive="#0ea5e9" emissiveIntensity={1.2} metalness={0.9} roughness={0.1} />
            </mesh>
            {circuitNodes.map(([nx, nz], idx) => (
              <mesh key={idx} position={[nx, 0.1, nz]}>
                <boxGeometry args={[0.13, 0.08 + 0.08 * Math.abs(Math.sin(frame * 0.24 + idx)), 0.13]} />
                <meshStandardMaterial
                  color={idx % 3 === 0 ? "#f43f5e" : "#38bdf8"}
                  emissive={idx % 3 === 0 ? "#e11d48" : "#0284c7"}
                  emissiveIntensity={1.7}
                />
              </mesh>
            ))}
          </group>
        )}
      </ThreeCanvas>

      <div
        style={{
          position: "absolute",
          left: width > height ? 140 : 48,
          right: width > height ? 140 : 48,
          bottom: width > height ? 58 : 160,
          textAlign: "center",
          padding: "18px 28px",
          borderRadius: 16,
          background: "rgba(2, 6, 23, 0.80)",
          border: stage === 3 ? "1.5px solid rgba(244,63,94,0.75)" : "1.5px solid rgba(56,189,248,0.5)",
          boxShadow: "0 14px 40px rgba(0,0,0,0.65)",
        }}
      >
        <div
          style={{
            fontSize: width > height ? 32 : 36,
            fontWeight: 800,
            color: stage === 3 ? "#fda4af" : "#f8fafc",
            lineHeight: 1.35,
            letterSpacing: -0.2,
          }}
        >
          {text}
        </div>
      </div>
    </AbsoluteFill>
  );
};
"""

_SIM_VIDEO_3D_TSX = """import React, { useMemo } from "react";
import {
  AbsoluteFill,
  Audio,
  Sequence,
  interpolate,
  staticFile,
  useCurrentFrame,
  useVideoConfig,
} from "remotion";
import { ThreeCanvas } from "@remotion/three";
import { useThree } from "@react-three/fiber";
import timelineData from "./timeline.json";
import { ChipZoomIntro } from "./ChipZoomIntro";

type SimScene = {
  id: string;
  title?: string;
  dayNumber?: number;
  isIntro?: boolean;
  speaker: string;
  speakerLabel?: string;
  beatKind?: string;
  environment?: string;
  suspicion?: number;
  text: string;
  emotion?: string;
  audioFile: string;
  sfxFile?: string;
  sfxVolume?: number;
  durationInSeconds?: number;
};

const CameraRig: React.FC<{ pos: [number, number, number]; target: [number, number, number] }> = ({ pos, target }) => {
  const camera = useThree((s) => s.camera);
  camera.position.set(pos[0], pos[1], pos[2]);
  camera.lookAt(target[0], target[1], target[2]);
  camera.updateMatrixWorld();
  return null;
};

const CharacterRig3D: React.FC<{
  speaker: string;
  beatKind?: string;
  emotion?: string;
  env: string;
  collapseWireframe: boolean;
  frame: number;
  posX?: number;
}> = ({ speaker, beatKind, emotion, env, collapseWireframe, frame, posX = 0 }) => {
  const armSwing = Math.sin(frame * 0.14) * 0.22;
  const headNod = Math.sin(frame * 0.10) * 0.07;
  const breathe = Math.sin(frame * 0.08) * 0.025;
  const jawScale = beatKind === "dialogue" || beatKind === "world" ? 0.65 + Math.abs(Math.sin(frame * 0.52)) * 0.85 : 0.25;
  const isThought = beatKind === "inner_thought";
  const isElena = speaker === "elena";
  const isCaptain = speaker === "kaptan";

  const jacketColor = isElena
    ? "#0284c7"
    : isCaptain
    ? "#475569"
    : env === "antalya_coast" || env === "ali_workshop"
    ? "#1e293b"
    : "#e2e8f0";

  const hairColor = isElena ? "#7c2d12" : "#0f172a";

  return (
    <group position={[posX, -0.2 + breathe, 0]} rotation={[0, Math.sin(frame * 0.035) * 0.18, 0]}>
      {/* Bacaklar */}
      <mesh position={[-0.22, -0.56, 0]}>
        <cylinderGeometry args={[0.11, 0.1, 0.92, 14]} />
        <meshStandardMaterial color="#0f172a" roughness={0.6} wireframe={collapseWireframe} />
      </mesh>
      <mesh position={[0.22, -0.56, 0]}>
        <cylinderGeometry args={[0.11, 0.1, 0.92, 14]} />
        <meshStandardMaterial color="#0f172a" roughness={0.6} wireframe={collapseWireframe} />
      </mesh>
      {/* Gövde / Mont veya Uzay Kıyafeti */}
      <mesh position={[0, 0.22, 0]}>
        <boxGeometry args={[0.72, 0.98, 0.4]} />
        <meshStandardMaterial color={jacketColor} roughness={0.42} metalness={0.15} wireframe={collapseWireframe} />
      </mesh>
      {/* Yaka Vurgusu */}
      <mesh position={[0, 0.68, 0.16]}>
        <boxGeometry args={[0.42, 0.12, 0.14]} />
        <meshStandardMaterial color={isElena ? "#38bdf8" : "#f59e0b"} emissive={isThought ? "#8b5cf6" : "#000000"} emissiveIntensity={0.4} wireframe={collapseWireframe} />
      </mesh>
      {/* Kollar */}
      <mesh position={[-0.5, 0.28, 0]} rotation={[armSwing, 0, 0.16]}>
        <cylinderGeometry args={[0.095, 0.085, 0.82, 12]} />
        <meshStandardMaterial color={jacketColor} wireframe={collapseWireframe} />
      </mesh>
      <mesh position={[0.5, 0.28, 0]} rotation={[-armSwing, 0, -0.16]}>
        <cylinderGeometry args={[0.095, 0.085, 0.82, 12]} />
        <meshStandardMaterial color={jacketColor} wireframe={collapseWireframe} />
      </mesh>
      {/* Kafa & Saç & Yüz */}
      <group position={[0, 0.98, 0]} rotation={[headNod, 0, 0]}>
        <mesh>
          <sphereGeometry args={[0.31, 28, 28]} />
          <meshStandardMaterial color="#f8d5b8" roughness={0.45} wireframe={collapseWireframe} />
        </mesh>
        {/* Saç Başlığı */}
        <mesh position={[0, 0.11, -0.03]}>
          <sphereGeometry args={[0.315, 22, 22, 0, Math.PI * 2, 0, Math.PI * 0.56]} />
          <meshStandardMaterial color={hairColor} roughness={0.75} wireframe={collapseWireframe} />
        </mesh>
        {/* Gözler */}
        <mesh position={[-0.11, 0.05, 0.27]}>
          <sphereGeometry args={[0.048, 12, 12]} />
          <meshStandardMaterial color="#ffffff" />
        </mesh>
        <mesh position={[-0.11, 0.05, 0.305]}>
          <sphereGeometry args={[0.024, 10, 10]} />
          <meshStandardMaterial color="#0f172a" />
        </mesh>
        <mesh position={[0.11, 0.05, 0.27]}>
          <sphereGeometry args={[0.048, 12, 12]} />
          <meshStandardMaterial color="#ffffff" />
        </mesh>
        <mesh position={[0.11, 0.05, 0.305]}>
          <sphereGeometry args={[0.024, 10, 10]} />
          <meshStandardMaterial color="#0f172a" />
        </mesh>
        {/* Kaşlar (Duygu Tepkili) */}
        <mesh position={[-0.11, 0.13, 0.275]} rotation={[0, 0, emotion === "tense" || emotion === "shocked" ? -0.25 : 0.08]}>
          <boxGeometry args={[0.095, 0.024, 0.025]} />
          <meshStandardMaterial color={hairColor} />
        </mesh>
        <mesh position={[0.11, 0.13, 0.275]} rotation={[0, 0, emotion === "tense" || emotion === "shocked" ? 0.25 : -0.08]}>
          <boxGeometry args={[0.095, 0.024, 0.025]} />
          <meshStandardMaterial color={hairColor} />
        </mesh>
        {/* Dudak Senkronlu Ağız */}
        <mesh position={[0, -0.1, 0.27]} scale={[1, jawScale, 1]}>
          <boxGeometry args={[0.13, 0.05, 0.045]} />
          <meshStandardMaterial color="#7f1d1d" />
        </mesh>
      </group>
    </group>
  );
};

const Scene3DWorld: React.FC<{ scene: SimScene; sceneIdx: number; width: number; height: number }> = ({
  scene,
  sceneIdx,
  width,
  height,
}) => {
  const frame = useCurrentFrame();
  const { durationInFrames } = useVideoConfig();
  const t = Math.min(1, frame / Math.max(1, durationInFrames));
  const env = scene.environment || "antalya_coast";
  const suspicion = Math.max(0, Math.min(100, Number(scene.suspicion || 0)));
  const collapseWireframe = env === "silicon_core" || suspicion >= 78;
  const isThought = scene.beatKind === "inner_thought";
  const isAnomaly = scene.beatKind === "world_anomaly";

  const camX = interpolate(t, [0, 1], [sceneIdx % 2 === 0 ? -1.8 : 1.8, sceneIdx % 2 === 0 ? 1.1 : -1.1]);
  const camY = interpolate(t, [0, 1], [2.25, 1.55]);
  const camZ = interpolate(t, [0, 1], [6.8, 4.7]);

  const bgHex =
    env === "antalya_coast" ? "#082f49" :
    env === "ali_workshop" ? "#1e1b4b" :
    env === "nasa_briefing" ? "#0b132b" :
    env === "launch_pad" ? "#172554" :
    env === "silicon_core" ? "#020617" : "#030712";

  const accentHex =
    isAnomaly ? "#f43f5e" :
    isThought ? "#a78bfa" :
    env === "antalya_coast" ? "#fbbf24" :
    env === "silicon_core" ? "#22d3ee" : "#38bdf8";

  const waveBars = useMemo(() => [-4, -3, -2, -1, 0, 1, 2, 3, 4], []);

  return (
    <AbsoluteFill style={{ backgroundColor: bgHex }}>
      <ThreeCanvas
        width={width}
        height={height}
        camera={{ position: [camX, camY, camZ], fov: 44 }}
        gl={{ antialias: true, powerPreference: "high-performance" }}
      >
        <CameraRig pos={[camX, camY, camZ]} target={[0, 0.45, 0]} />
        <color attach="background" args={[bgHex]} />
        <fog attach="fog" args={[bgHex, 7, 25]} />
        <ambientLight intensity={0.62} />
        <directionalLight position={[4, 8, 6]} intensity={1.65} color="#ffffff" />
        <pointLight position={[-3.5, 2.5, 2.5]} intensity={2.0} color={accentHex} />

        {/* Zemin */}
        <mesh rotation={[-Math.PI / 2, 0, 0]} position={[0, -1.18, 0]}>
          <planeGeometry args={[32, 32, 18, 18]} />
          <meshStandardMaterial
            color={env === "antalya_coast" ? "#0c4a6e" : "#0f172a"}
            wireframe={collapseWireframe || env === "silicon_core"}
            roughness={0.75}
          />
        </mesh>

        {/* 1) Antalya Sahili: Gün Batımı, Hareketli Dalga Şeritleri & İskele Feneri */}
        {env === "antalya_coast" && (
          <group>
            <mesh position={[3.2, 2.6, -9]}>
              <sphereGeometry args={[1.35, 28, 28]} />
              <meshStandardMaterial color="#fbbf24" emissive="#f59e0b" emissiveIntensity={1.6} wireframe={collapseWireframe} />
            </mesh>
            {waveBars.map((wb, i) => (
              <mesh key={wb} position={[wb * 1.4, -1.05 + Math.sin(frame * 0.1 + i) * 0.08, -3.5 - (i % 3) * 1.2]}>
                <boxGeometry args={[2.2, 0.14, 0.55]} />
                <meshStandardMaterial color="#0284c7" emissive="#0369a1" emissiveIntensity={0.35} wireframe={collapseWireframe} />
              </mesh>
            ))}
            <mesh position={[-2.3, -0.45, -1.2]}>
              <boxGeometry args={[1.9, 0.25, 2.6]} />
              <meshStandardMaterial color="#78350f" roughness={0.85} wireframe={collapseWireframe} />
            </mesh>
            {/* Olta Kamışı */}
            <mesh position={[-1.4, 0.45, -0.6]} rotation={[0.45, 0, -0.35]}>
              <cylinderGeometry args={[0.02, 0.035, 2.6, 8]} />
              <meshStandardMaterial color="#cbd5e1" />
            </mesh>
          </group>
        )}

        {/* 2) Ali Atölyesi: Masa + Çift Monitör + Creality CR-6 3D Yazıcı + Bağlama + Kırmızı STH */}
        {env === "ali_workshop" && (
          <group>
            <mesh position={[0, -0.68, -1.6]}>
              <boxGeometry args={[5.4, 0.22, 2.2]} />
              <meshStandardMaterial color="#334155" roughness={0.65} wireframe={collapseWireframe} />
            </mesh>
            {/* Çift Monitör */}
            <mesh position={[-0.6, 0.25, -2.1]}>
              <boxGeometry args={[1.7, 1.05, 0.08]} />
              <meshStandardMaterial color="#0f172a" emissive="#0284c7" emissiveIntensity={0.65} wireframe={collapseWireframe} />
            </mesh>
            <mesh position={[1.15, 0.25, -1.95]} rotation={[0, -0.25, 0]}>
              <boxGeometry args={[1.45, 0.95, 0.08]} />
              <meshStandardMaterial color="#0f172a" emissive="#10b981" emissiveIntensity={0.45} wireframe={collapseWireframe} />
            </mesh>
            {/* Creality CR-6 3D Yazıcı */}
            <group position={[-2.35, -0.05, -1.5]}>
              <mesh>
                <boxGeometry args={[1.05, 1.15, 0.95]} />
                <meshStandardMaterial color="#1e293b" wireframe />
              </mesh>
              <mesh position={[0, -0.45, 0]}>
                <boxGeometry args={[0.85, 0.1, 0.85]} />
                <meshStandardMaterial color="#f59e0b" emissive="#d97706" emissiveIntensity={0.7} />
              </mesh>
            </group>
            {/* Kırmızı STH Araba */}
            <mesh position={[2.0, -0.5, -1.1]} rotation={[0, 0.4, 0]}>
              <boxGeometry args={[0.38, 0.15, 0.2]} />
              <meshStandardMaterial color="#dc2626" metalness={0.8} roughness={0.2} />
            </mesh>
          </group>
        )}

        {/* 3) NASA Gözlem Merkezi: Dev Dalga Ekranları & Holografik Kara Delik Masası */}
        {env === "nasa_briefing" && (
          <group>
            <mesh position={[0, 1.35, -3.6]}>
              <boxGeometry args={[7.2, 3.0, 0.16]} />
              <meshStandardMaterial color="#090d1a" emissive="#0284c7" emissiveIntensity={0.42} wireframe={collapseWireframe} />
            </mesh>
            {/* Ekranda Hareketli WOA Sinyal Çubukları */}
            {waveBars.map((wb, i) => (
              <mesh key={wb} position={[wb * 0.65, 1.2 + Math.sin(frame * 0.15 + i * 0.7) * 0.35, -3.45]}>
                <boxGeometry args={[0.25, 0.8 + Math.abs(Math.cos(frame * 0.12 + i)) * 0.7, 0.05]} />
                <meshStandardMaterial color="#22d3ee" emissive="#06b6d4" emissiveIntensity={1.5} />
              </mesh>
            ))}
            <mesh position={[1.9, -0.45, -1.2]}>
              <cylinderGeometry args={[1.1, 1.25, 0.65, 24]} />
              <meshStandardMaterial color="#1e293b" wireframe={collapseWireframe} />
            </mesh>
          </group>
        )}

        {/* 4) Fırlatma Rampası */}
        {env === "launch_pad" && (
          <group position={[2.4, 0.8, -3.8]}>
            <mesh>
              <cylinderGeometry args={[0.5, 0.7, 4.8, 22]} />
              <meshStandardMaterial color="#e2e8f0" metalness={0.55} wireframe={collapseWireframe} />
            </mesh>
            <mesh position={[0, 2.8, 0]}>
              <coneGeometry args={[0.5, 1.1, 22]} />
              <meshStandardMaterial color="#ef4444" wireframe={collapseWireframe} />
            </mesh>
          </group>
        )}

        {/* 5) Derin Uzay Kokpiti / İstasyon / Kara Delik */}
        {(env === "blackhole_horizon" || env === "deep_space_cockpit" || env === "orbital_station") && (
          <group position={[0, 1.5, -5.8]} rotation={[0.28, frame * 0.015, 0]}>
            <mesh>
              <sphereGeometry args={[1.4, 34, 34]} />
              <meshStandardMaterial color="#000000" wireframe={collapseWireframe} />
            </mesh>
            <mesh rotation={[Math.PI / 2.2, 0, 0]}>
              <torusGeometry args={[2.65, 0.22, 18, 68]} />
              <meshStandardMaterial color="#f97316" emissive="#ea580c" emissiveIntensity={1.6} wireframe={collapseWireframe} />
            </mesh>
            <mesh rotation={[Math.PI / 2.2, 0, 0]}>
              <torusGeometry args={[3.4, 0.08, 14, 68]} />
              <meshStandardMaterial color="#38bdf8" emissive="#0284c7" emissiveIntensity={1.1} wireframe={collapseWireframe} />
            </mesh>
          </group>
        )}

        {/* 6) Silikon Çekirdek */}
        {env === "silicon_core" && (
          <group position={[0, 0.4, -2.8]} rotation={[0.25, frame * 0.02, 0]}>
            <mesh>
              <torusGeometry args={[2.9, 0.09, 14, 52]} />
              <meshStandardMaterial color="#22d3ee" emissive="#06b6d4" emissiveIntensity={1.9} />
            </mesh>
            <mesh position={[0, 0, -1.2]}>
              <boxGeometry args={[3.8, 2.4, 0.12]} />
              <meshStandardMaterial color="#0f172a" emissive="#38bdf8" emissiveIntensity={0.7} wireframe />
            </mesh>
          </group>
        )}

        {/* Konuşan Karakter */}
        <CharacterRig3D
          speaker={scene.speaker}
          beatKind={scene.beatKind}
          emotion={scene.emotion}
          env={env}
          collapseWireframe={collapseWireframe}
          frame={frame}
          posX={scene.speaker === "elena" ? 0.65 : scene.speaker === "kaptan" ? -0.65 : 0}
        />
      </ThreeCanvas>

      {/* Üst HUD */}
      <div
        style={{
          position: "absolute",
          top: width > height ? 26 : 52,
          left: width > height ? 48 : 34,
          right: width > height ? 48 : 34,
          display: "flex",
          justifyContent: "space-between",
          alignItems: "center",
          gap: 18,
          padding: "11px 18px",
          borderRadius: 14,
          background: "rgba(5, 9, 20, 0.78)",
          border: `1px solid ${accentHex}55`,
        }}
      >
        <div style={{ display: "flex", alignItems: "center", gap: 10 }}>
          <div style={{ width: 10, height: 10, borderRadius: 99, background: isAnomaly ? "#ef4444" : "#10b981" }} />
          <span style={{ color: "#f8fafc", fontWeight: 800, fontSize: width > height ? 19 : 23 }}>
            BÖLÜM {scene.dayNumber || 1} · {env.replace("_", " ").toUpperCase()}
          </span>
        </div>
        <div style={{ flex: 1, maxWidth: 440 }}>
          <div style={{ display: "flex", justifyContent: "space-between", fontSize: 15, fontWeight: 700, color: "#cbd5e1", marginBottom: 4 }}>
            <span>ŞÜPHE METRESİ</span>
            <span style={{ color: suspicion >= 65 ? "#fb7185" : suspicion >= 30 ? "#fbbf24" : "#34d399" }}>
              %{suspicion}
            </span>
          </div>
          <div style={{ height: 8, borderRadius: 99, background: "rgba(148,163,184,0.22)", overflow: "hidden" }}>
            <div style={{ width: `${Math.max(4, suspicion)}%`, height: "100%", background: suspicion >= 65 ? "#f43f5e" : suspicion >= 30 ? "#f59e0b" : "#10b981" }} />
          </div>
        </div>
      </div>

      {/* Alt Altyazı Kartı */}
      <div
        style={{
          position: "absolute",
          left: width > height ? 110 : 42,
          right: width > height ? 110 : 42,
          bottom: width > height ? 44 : 130,
          padding: "18px 26px",
          borderRadius: 18,
          background: "rgba(3, 6, 16, 0.86)",
          border: `1.5px solid ${accentHex}70`,
        }}
      >
        <div
          style={{
            display: "inline-block",
            padding: "4px 12px",
            borderRadius: 999,
            background: `${accentHex}28`,
            color: accentHex,
            fontSize: width > height ? 17 : 21,
            fontWeight: 800,
            marginBottom: 8,
          }}
        >
          {scene.speakerLabel || scene.speaker}
        </div>
        <div
          style={{
            fontSize: width > height ? 27 : 33,
            lineHeight: 1.35,
            fontWeight: 700,
            color: isThought ? "#ddd6fe" : "#f8fafc",
            fontStyle: isThought ? "italic" : "normal",
          }}
        >
          {scene.text}
        </div>
      </div>
    </AbsoluteFill>
  );
};

export const SimFilmVideo3D: React.FC = () => {
  const { width, height, fps } = useVideoConfig();
  const scenes = (timelineData.scenes || []) as SimScene[];
  const bgmFile = String((timelineData as any).bgmFile || "");

  let cursorFrame = 0;
  let introCounter = 0;

  return (
    <AbsoluteFill style={{ backgroundColor: "#02040a" }}>
      {bgmFile && <Audio src={staticFile(bgmFile)} volume={0.85} />}
      {scenes.map((scene, idx) => {
        const durSec = Math.max(2.0, Number(scene.durationInSeconds || 4));
        const durFrames = Math.max(30, Math.round(durSec * fps));
        const fromFrame = cursorFrame;
        cursorFrame += durFrames;
        const introIdx = scene.isIntro ? introCounter++ : 0;

        return (
          <Sequence key={scene.id} from={fromFrame} durationInFrames={durFrames}>
            {scene.isIntro ? (
              <ChipZoomIntro
                text={scene.text}
                environment={scene.environment || "intro_cosmos"}
                sceneIndex={introIdx}
                width={width}
                height={height}
              />
            ) : (
              <Scene3DWorld scene={scene} sceneIdx={idx} width={width} height={height} />
            )}
            {scene.audioFile && Number(scene.durationInSeconds || 0) > 0 && (
              <Audio src={staticFile(scene.audioFile)} />
            )}
            {scene.sfxFile && (
              <Audio src={staticFile(scene.sfxFile)} volume={Number(scene.sfxVolume || 0.2)} />
            )}
          </Sequence>
        );
      })}
    </AbsoluteFill>
  );
};
"""

_SIM_VIDEO_2D_TSX = """import React from "react";
import {
  AbsoluteFill,
  Audio,
  Sequence,
  interpolate,
  spring,
  staticFile,
  useCurrentFrame,
  useVideoConfig,
} from "remotion";
import timelineData from "./timeline.json";

type SimScene = {
  id: string;
  dayNumber?: number;
  speaker: string;
  speakerLabel?: string;
  beatKind?: string;
  suspicion?: number;
  text: string;
  audioFile: string;
  sfxFile?: string;
  sfxVolume?: number;
  durationInSeconds?: number;
};

const SceneVisual: React.FC<{ scene: SimScene; isVertical: boolean; personaName: string }> = ({
  scene,
  isVertical,
  personaName,
}) => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();
  const isThought = scene.beatKind === "inner_thought";
  const isAnomaly = scene.beatKind === "world_anomaly";
  const suspicion = Math.max(0, Math.min(100, Number(scene.suspicion || 0)));
  const enter = spring({ frame, fps, config: { damping: 16, stiffness: 130 } });
  const pulse = Math.sin(frame * 0.28);
  const mouthOpen = scene.beatKind === "dialogue" ? 4 + Math.abs(Math.sin(frame * 0.55)) * 10 : 2;
  const accentColor = isAnomaly ? "#f43f5e" : isThought ? "#8b5cf6" : "#38bdf8";

  return (
    <AbsoluteFill style={{ background: "#060913", color: "#f8fafc", fontFamily: "system-ui, sans-serif" }}>
      <div
        style={{
          position: "absolute",
          top: isVertical ? 68 : 34,
          left: isVertical ? 44 : 56,
          right: isVertical ? 44 : 56,
          display: "flex",
          justifyContent: "space-between",
          alignItems: "center",
          padding: "14px 20px",
          borderRadius: 16,
          background: "rgba(9, 13, 24, 0.82)",
          border: `1px solid ${accentColor}55`,
        }}
      >
        <span style={{ fontSize: 22, fontWeight: 800 }}>GÜN / BÖLÜM {scene.dayNumber || 1}</span>
        <span style={{ fontSize: 18, fontWeight: 700, color: accentColor }}>ŞÜPHE %{suspicion}</span>
      </div>
      <div style={{ position: "absolute", inset: 0, display: "flex", alignItems: "center", justifyContent: "center", transform: `translateY(${interpolate(enter, [0, 1], [16, 0])}px)` }}>
        <svg width={640} height={460} viewBox="0 0 800 600">
          <g transform={`translate(400, ${410 + pulse * 3})`}>
            <line x1="-18" y1="-75" x2="-24" y2="0" stroke="#e2e8f0" strokeWidth="14" strokeLinecap="round" />
            <line x1="18" y1="-75" x2="24" y2="0" stroke="#e2e8f0" strokeWidth="14" strokeLinecap="round" />
            <rect x="-34" y="-168" width="68" height="98" rx="22" fill="#1e293b" stroke={accentColor} strokeWidth="3" />
            <circle cx="0" cy="-214" r="42" fill="#f1f5f9" stroke={accentColor} strokeWidth="3.5" />
            <rect x="-11" y="-202" width="22" height={mouthOpen} rx="6" fill="#0f172a" />
          </g>
        </svg>
      </div>
      <div style={{ position: "absolute", left: 60, right: 60, bottom: isVertical ? 140 : 54, padding: "20px 26px", borderRadius: 18, background: "rgba(5,8,16,0.88)", border: `1px solid ${accentColor}77` }}>
        <div style={{ color: accentColor, fontSize: 18, fontWeight: 800, marginBottom: 8 }}>{scene.speakerLabel || personaName}</div>
        <div style={{ fontSize: isVertical ? 34 : 28, fontWeight: 700, fontStyle: isThought ? "italic" : "normal" }}>{scene.text}</div>
      </div>
    </AbsoluteFill>
  );
};

export const SimFilmVideo: React.FC = () => {
  const { width, height, fps } = useVideoConfig();
  const isVertical = height > width;
  const scenes = (timelineData.scenes || []) as SimScene[];
  const personaName = String((timelineData as any).personaName || "Denek");
  const bgmFile = String((timelineData as any).bgmFile || "");
  let cursorFrame = 0;

  return (
    <AbsoluteFill style={{ backgroundColor: "#020408" }}>
      {bgmFile && <Audio src={staticFile(bgmFile)} volume={0.85} />}
      {scenes.map((scene) => {
        const durSec = Math.max(2.0, Number(scene.durationInSeconds || 4));
        const durFrames = Math.max(30, Math.round(durSec * fps));
        const fromFrame = cursorFrame;
        cursorFrame += durFrames;
        return (
          <Sequence key={scene.id} from={fromFrame} durationInFrames={durFrames}>
            <SceneVisual scene={scene} isVertical={isVertical} personaName={personaName} />
            {scene.audioFile && Number(scene.durationInSeconds || 0) > 0 && <Audio src={staticFile(scene.audioFile)} />}
            {scene.sfxFile && <Audio src={staticFile(scene.sfxFile)} volume={Number(scene.sfxVolume || 0.2)} />}
          </Sequence>
        );
      })}
    </AbsoluteFill>
  );
};
"""


def build_simulation_remotion_project(
    sim: Dict[str, Any],
    days: List[Dict[str, Any]],
    aspect_ratio: str = "16:9",
    max_scenes: int = 36,
    subject_voice_id: str = "",
    narrator_voice_id: str = "vc_1796244111",
    elena_voice_id: str = "vc_1796157722",
    kaptan_voice_id: str = "vc_1796244160",
    render_mode: str = "3d",
    include_intro: bool = True,
    use_connectome_bgm: bool = True,
    output_base_dir: Path | None = None,
) -> Path:
    """Seçilen simülasyon günlerinden/bölümlerinden 3D (veya 2D) Remotion proje klasörü üretir."""
    if not days:
        raise ValueError("Film üretmek için en az bir simülasyon günü veya bölümü seçilmelidir.")

    is_vertical = str(aspect_ratio or "16:9").strip() == "9:16"
    width = 1080 if is_vertical else 1920
    height = 1920 if is_vertical else 1080
    fps = 30
    lang = sim.get("language", "tr")
    persona_name = sim.get("persona_name") or "Ali Enes"
    eff_subject_voice = subject_voice_id or sim.get("voice_clone_id") or "vc_1796243800"
    eff_mode = "2d" if str(render_mode or "3d").strip().lower() == "2d" else "3d"
    composition_id = "SimFilmVideo3D" if eff_mode == "3d" else "SimFilmVideo"

    body_scenes = _select_verbatim_scenes(sim, days, max_scenes=max_scenes)
    intro_scenes = _build_intro_scenes(sim) if include_intro else []
    scenes = intro_scenes + body_scenes

    day_nums = sorted({int(d.get("day_number") or 1) for d in days})
    day_label = f"Bolum_{day_nums[0]}" if len(day_nums) == 1 else f"Bolum_{day_nums[0]}-{day_nums[-1]}"

    base_root = Path(output_base_dir) if output_base_dir else SIM_PROJECTS_ROOT
    base_root.mkdir(parents=True, exist_ok=True)
    proj_dir = (base_root / f"{sim['id']}_{day_label}_{int(time.time())}_{uuid.uuid4().hex[:5]}").resolve()
    (proj_dir / "src").mkdir(parents=True, exist_ok=True)
    (proj_dir / "public" / "audio").mkdir(parents=True, exist_ok=True)
    _synthesize_sim_sfx(proj_dir / "public" / "sfx")

    if use_connectome_bgm:
        render_adaptive_film_bgm(
            scenes=scenes,
            output_wav_path=proj_dir / "public" / "audio" / "bgm_connectome.wav",
            seed=42 + day_nums[0],
            duck_during_speech=True,
        )

    title = (
        f"{sim['name']} — {day_label.replace('_', ' ')}"
        if lang == "tr"
        else f"{sim['name']} — Episode {day_nums[0]}"
    )

    timeline = {
        "compositionId": composition_id,
        "fps": fps,
        "width": width,
        "height": height,
        "renderMode": eff_mode,
        "personaName": persona_name,
        "adaptiveBgm": bool(use_connectome_bgm),
        "bgmFile": "audio/bgm_connectome.wav" if use_connectome_bgm else "",
        "bgmSeed": 42 + day_nums[0],
        "series": {
            "isSeries": True,
            "seriesSlug": f"sim-{sim['id']}",
            "seriesTitle": sim["name"],
            "episodeNumber": day_nums[-1],
        },
        "characters": [
            {"id": "ali", "name": persona_name, "gender": "male", "accent": "tr_native", "role": "lead", "suggestedVoiceId": eff_subject_voice},
            {"id": "subject", "name": persona_name, "gender": "male", "accent": "tr_native", "role": "lead", "suggestedVoiceId": eff_subject_voice},
            {"id": "narrator", "name": "Gözlemci", "gender": "male", "accent": "tr_native", "role": "narrator", "suggestedVoiceId": narrator_voice_id},
            {"id": "elena", "name": "Dr. Elena Vance", "gender": "female", "accent": "foreign_tr_en", "role": "supporting", "suggestedVoiceId": elena_voice_id},
            {"id": "kaptan", "name": "Kaptan", "gender": "male", "accent": "tr_native", "role": "supporting", "suggestedVoiceId": kaptan_voice_id},
        ],
        "scenes": scenes,
    }

    (proj_dir / "src" / "timeline.json").write_text(
        json.dumps(timeline, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )

    deps = {
        "@remotion/cli": "4.0.529",
        "react": "18.3.1",
        "react-dom": "18.3.1",
        "remotion": "4.0.529",
    }
    if eff_mode == "3d":
        deps.update({
            "three": "0.169.0",
            "@remotion/three": "4.0.529",
            "@react-three/fiber": "8.17.10",
            "@react-three/drei": "9.114.0",
        })

    package_json = {
        "name": f"sim-film-{sim['id']}",
        "version": "1.0.0",
        "private": True,
        "scripts": {
            "build": f"remotion render src/index.ts {composition_id} out/video.mp4",
        },
        "dependencies": deps,
    }
    (proj_dir / "package.json").write_text(
        json.dumps(package_json, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )

    (proj_dir / "remotion.config.ts").write_text(
        'import { Config } from "@remotion/cli/config";\nConfig.setVideoImageFormat("jpeg");\n',
        encoding="utf-8",
    )

    tsconfig = {
        "compilerOptions": {
            "target": "ES2022",
            "module": "ESNext",
            "moduleResolution": "bundler",
            "jsx": "react-jsx",
            "strict": False,
            "esModuleInterop": True,
            "skipLibCheck": True,
            "forceConsistentCasingInFileNames": True,
            "resolveJsonModule": True,
        },
        "include": ["src/**/*", "remotion.config.ts"],
    }
    (proj_dir / "tsconfig.json").write_text(
        json.dumps(tsconfig, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )

    (proj_dir / "src" / "index.ts").write_text(
        'import { registerRoot } from "remotion";\nimport { RemotionRoot } from "./Root";\nregisterRoot(RemotionRoot);\n',
        encoding="utf-8",
    )

    import_comp = (
        'import { SimFilmVideo3D as ActiveComp } from "./SimFilmVideo3D";'
        if eff_mode == "3d"
        else 'import { SimFilmVideo as ActiveComp } from "./SimFilmVideo";'
    )
    root_tsx = f"""import React from "react";
import {{ Composition }} from "remotion";
{import_comp}
import timelineData from "./timeline.json";

export const RemotionRoot: React.FC = () => {{
  const fps = Number(timelineData.fps || 30);
  const width = Number(timelineData.width || {width});
  const height = Number(timelineData.height || {height});
  const totalSec = (timelineData.scenes || []).reduce(
    (sum: number, s: {{ durationInSeconds?: number }}) => sum + Math.max(2.0, Number(s.durationInSeconds || 4)),
    0
  );
  const totalFrames = Math.max(60, Math.round(totalSec * fps));

  return (
    <Composition
      id="{composition_id}"
      component={{ActiveComp}}
      durationInFrames={{totalFrames}}
      fps={{fps}}
      width={{width}}
      height={{height}}
      calculateMetadata={{() => {{
        const dynSec = (timelineData.scenes || []).reduce(
          (sum: number, s: {{ durationInSeconds?: number }}) => sum + Math.max(2.0, Number(s.durationInSeconds || 4)),
          0
        );
        return {{
          durationInFrames: Math.max(60, Math.round(dynSec * fps)),
          fps,
          width,
          height,
        }};
      }}}}
    />
  );
}};
"""
    (proj_dir / "src" / "Root.tsx").write_text(root_tsx, encoding="utf-8")
    if eff_mode == "3d":
        (proj_dir / "src" / "ChipZoomIntro.tsx").write_text(_CHIP_ZOOM_INTRO_TSX, encoding="utf-8")
        (proj_dir / "src" / "SimFilmVideo3D.tsx").write_text(_SIM_VIDEO_3D_TSX, encoding="utf-8")
    else:
        (proj_dir / "src" / "SimFilmVideo.tsx").write_text(_SIM_VIDEO_2D_TSX, encoding="utf-8")

    metadata = {
        "title": title[:100],
        "description": (
            f"{sim['name']} — {persona_name} ({sim['town_name']}). Yerel LM Studio / AI simülasyonundan "
            f"kelimesi kelimesine 3D Three.js ve Sinek Beyni harmonik müziğiyle üretilmiştir."
        ),
        "tags": ["yapay zeka", "simülasyon", "3d animasyon", "klon aklın uyanışı", "bilimkurgu", persona_name],
        "language": lang,
        "shorts_mode": is_vertical,
        "render_mode": eff_mode,
        "channel_id": sim.get("channel_id") or "",
        "series_slug": f"sim-{sim['id']}",
        "series_title": sim["name"],
    }
    (proj_dir / "metadata.json").write_text(
        json.dumps(metadata, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )

    return proj_dir
