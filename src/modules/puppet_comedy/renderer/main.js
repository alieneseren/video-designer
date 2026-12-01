// main.js — Deterministic frame renderer for Puppet Comedy 2D Shorts.
// Exposes window.__ready, window.__meta, and window.render(t) for Chrome/Puppeteer capture.

import { drawCafeBackground, drawChair, drawCafeTable } from './sets.js';
import { drawPuppet } from './puppet.js';
import { getCameraTransform, applyCamera } from './camera.js';
import { drawHookBanner, drawSubtitles, drawSpeedLines, drawTimeCard } from './overlay.js';

const W = 1080;
const H = 1920;

const canvas = document.getElementById('out');
canvas.width = W;
canvas.height = H;
const ctx = canvas.getContext('2d');

let SCENE_DATA = null;
let LIP_ENV = [];
let CAPTIONS = [];

const DEFAULT_SEATS = {
  mert:  { x: 255, y: 1385, facing: 'right', layer: 'mid' },
  defne: { x: 825, y: 1385, facing: 'left',  layer: 'mid' },
  kaan:  { x: 540, y: 1320, facing: 'left',  layer: 'back' },
};

const CHAR_SEEDS = { mert: 1, defne: 2, kaan: 3 };

function findBeat(t) {
  const beats = SCENE_DATA.beats || [];
  for (let i = 0; i < beats.length; i++) {
    const b = beats[i];
    if (t >= b.start_sec && t < b.end_sec) return b;
  }
  return beats[beats.length - 1] || null;
}

function getAmpAt(t) {
  if (!LIP_ENV || LIP_ENV.length === 0) return 0;
  const fps = SCENE_DATA.fps || 30;
  const idx = Math.max(0, Math.min(LIP_ENV.length - 1, Math.floor(t * fps)));
  return Number(LIP_ENV[idx] || 0);
}

window.render = function render(t) {
  if (!SCENE_DATA) return;
  const beat = findBeat(t);
  if (!beat) return;

  const beatT = Math.max(0, t - (beat.start_sec || 0));
  const fps = SCENE_DATA.fps || 30;
  const amp = getAmpAt(t);

  ctx.save();
  ctx.clearRect(0, 0, W, H);

  // Special full-screen intertitle card (e.g. "5 DAKİKA SONRA...")
  if (beat.intertitle) {
    drawTimeCard(ctx, W, H, beat.intertitle, beatT);
    ctx.restore();
    return;
  }

  // --- WORLD PASS (with 9:16 virtual camera) ---
  ctx.save();
  const cam = getCameraTransform(beat, t, beatT);
  applyCamera(ctx, W, H, cam);

  // 1. Cafe Background
  drawCafeBackground(ctx, t);

  // 2. Back-layer characters (e.g. Kaan arriving behind table)
  const chars = beat.characters || {};
  const cast = SCENE_DATA.cast || {};

  const drawCharById = (cid) => {
    const st = chars[cid];
    if (!st || st.visible === false) return;
    const def = cast[cid];
    if (!def) return;
    const merged = { ...DEFAULT_SEATS[cid], ...st };
    const isSpeaking =
      beat.active_speaker === cid &&
      beat.speech_start_sec !== null &&
      t >= beat.speech_start_sec &&
      t <= beat.speech_end_sec;

    drawPuppet(ctx, def, merged, {
      t,
      beatT,
      beatDur: Math.max(0.2, (beat.end_sec || 1) - (beat.start_sec || 0)),
      isSpeaking,
      amp: isSpeaking ? amp : 0,
      charSeed: CHAR_SEEDS[cid] || 1,
    });
  };

  for (const cid of Object.keys(chars)) {
    const merged = { ...DEFAULT_SEATS[cid], ...chars[cid] };
    if (merged.layer === 'back') drawCharById(cid);
  }

  // 3. Cafe chairs behind Mert & Defne (unless open-floor beat)
  const hideFurniture = Boolean(beat.hide_furniture || beat.table_props?.visible === false);
  if (!hideFurniture) {
    drawChair(ctx, 240, 1410, 1);
    drawChair(ctx, 840, 1410, -1);
  }

  // 4. Mid-layer seated characters (Mert & Defne)
  for (const cid of Object.keys(chars)) {
    const merged = { ...DEFAULT_SEATS[cid], ...chars[cid] };
    if (merged.layer !== 'back' && merged.layer !== 'front') drawCharById(cid);
  }

  // 5. Cafe table + props (tea, iced drink, giant food platter)
  if (!hideFurniture) {
    drawCafeTable(ctx, beat.table_props || {}, t);
  }

  // 6. Front-layer characters (if anyone steps in front of the table)
  for (const cid of Object.keys(chars)) {
    const merged = { ...DEFAULT_SEATS[cid], ...chars[cid] };
    if (merged.layer === 'front') drawCharById(cid);
  }

  ctx.restore(); // end world camera pass

  // --- SCREEN-SPACE EFFECTS & OVERLAYS ---
  if (beat.speed_lines) {
    drawSpeedLines(ctx, W, H, t);
  }

  // Quick white comic flash on dramatic transitions
  if (beat.flash && beatT < 0.14) {
    ctx.fillStyle = `rgba(255, 255, 255, ${(1 - beatT / 0.14) * 0.72})`;
    ctx.fillRect(0, 0, W, H);
  }

  // Top Turkish Shorts Hook Banner
  drawHookBanner(
    ctx,
    W,
    SCENE_DATA.hook_lines,
    t,
    Number(SCENE_DATA.hook_duration_sec ?? 4.6),
  );

  // Bottom Word-Highlighted Subtitles
  if (SCENE_DATA.show_subtitles !== false) {
    drawSubtitles(ctx, W, H, CAPTIONS, fps, t);
  }

  ctx.restore();
};

async function boot() {
  try {
    if (document.fonts && document.fonts.ready) {
      await document.fonts.ready;
    }
  } catch (_) {}

  const [sceneRes, lipRes, capRes] = await Promise.all([
    fetch('/job/scene_plan.json'),
    fetch('/job/lip_env.json'),
    fetch('/job/captions.json'),
  ]);
  SCENE_DATA = await sceneRes.json();
  LIP_ENV = await lipRes.json();
  CAPTIONS = await capRes.json();

  window.__meta = {
    DUR: Number(SCENE_DATA.duration_sec || 10),
    FPS: Number(SCENE_DATA.fps || 30),
    WIDTH: W,
    HEIGHT: H,
  };
  window.render(0);
  window.__ready = true;
}

boot().catch((err) => {
  console.error('BOOT_ERROR:', err);
});
