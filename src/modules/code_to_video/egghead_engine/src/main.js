// main.js — loads /job/storyboard.json, /job/words.json, /job/env.json and exposes window.render(t).
import * as THREE from 'three';
import { Post } from './post.js';
import { groupWords, drawCaption } from './captions.js';
import { initStoryboardRunner } from './story_runner.js';

const q = new URLSearchParams(location.search);
const SCALE = parseFloat(q.get('scale') || '1');
const baseW = parseInt(q.get('width') || '1080', 10);
const baseH = parseInt(q.get('height') || '1920', 10);
const W = Math.round(baseW * SCALE);
const H = Math.round(baseH * SCALE);

const glc = document.getElementById('gl');
const out = document.getElementById('out');
glc.width = W; glc.height = H;
out.width = W; out.height = H;

const renderer = new THREE.WebGLRenderer({
  canvas: glc,
  antialias: false,
  preserveDrawingBuffer: true,
  powerPreference: 'high-performance',
});
renderer.setPixelRatio(1);
renderer.setSize(W, H, false);
renderer.outputColorSpace = THREE.SRGBColorSpace;
renderer.toneMapping = THREE.NoToneMapping;
renderer.shadowMap.enabled = true;
renderer.shadowMap.type = THREE.PCFSoftShadowMap;
renderer.shadowMap.autoUpdate = false;

const g = out.getContext('2d');

const [storyboard, wordsPayload, env] = await Promise.all([
  fetch('/job/storyboard.json').then((r) => r.json()),
  fetch('/job/words.json').then((r) => r.json()).catch(() => ({ words: [] })),
  fetch('/job/env.json').then((r) => r.json()).catch(() => []),
]);

for (const spec of Object.values(storyboard.cast || {})) {
  if (spec && spec.spriteUrl) {
    spec._spriteImg = await new Promise((resolve) => {
      const im = new Image();
      im.onload = () => resolve(im);
      im.onerror = () => resolve(null);
      im.src = spec.spriteUrl;
    });
  }
}

const ardyClips = {};
const ardyEntries = Object.entries(storyboard.ardy_clips || {});
if (ardyEntries.length) {
  await Promise.all(
    ardyEntries.map(async ([clipId, clipUrl]) => {
      try {
        const rsp = await fetch(clipUrl);
        if (rsp.ok) ardyClips[clipId] = await rsp.json();
      } catch {
        // Graceful fallback to procedural motion
      }
    }),
  );
}

const fps = Number(storyboard.fps || 30);
const groups = groupWords(wordsPayload.words || []);
const scene = new THREE.Scene();
const cam = new THREE.PerspectiveCamera(48, W / H, 0.1, 400);
const ctx = { THREE, scene, cam, renderer, W, H, fps, words: wordsPayload.words || [], env, ardyClips };

const runner = initStoryboardRunner(ctx, storyboard);
const post = new Post(renderer, W, H);

window.render = (t) => {
  const look = runner.updateFrame(t) || {};
  const n = look.blur ? Math.max(2, Math.round(look.blur)) : 1;
  if (n === 1) {
    post.render(scene, cam, look);
    g.globalAlpha = 1;
    g.drawImage(glc, 0, 0);
  } else {
    for (let k = 0; k < n; k++) {
      const tk = t + ((k + 0.5) / n - 0.5) * (0.5 / fps);
      const subLook = runner.updateFrame(tk) || look;
      post.render(scene, cam, subLook);
      g.globalAlpha = 1 / (k + 1);
      g.drawImage(glc, 0, 0);
    }
    g.globalAlpha = 1;
  }
  if (!q.has('nocap') && look.captions !== false) {
    drawCaption(g, groups, t, W, H);
  }
  runner.renderOverlay(g, t);
};

window.__meta = {
  DUR: Number(storyboard.duration_sec || wordsPayload.duration || 15),
  FPS: fps,
  W,
  H,
};
window.__ready = true;
