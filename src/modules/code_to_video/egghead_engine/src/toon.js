// toon.js — 2D egg-head & mascot host characters rendered onto camera-facing cards in the 3D world, with 3D Arms & modern/fantasy accessories.
import * as THREE from 'three';
import { drawMascot } from './mascot.js';
import { evaluateRigState, drawArticulatedLeg, drawArticulatedArm } from './rig2d_kinematics.js';

export const PLUM = '#2a1a2c';
const CW = 768, CH = 1184, TOP = 160, SOLE = 1000;
const RES = 1.5;
const OUT = 13;
const THIN = 7.5, HEAVY = 10.5;
const LIMB = 13;
const D2R = Math.PI / 180;
const clamp = (x, a, b) => Math.max(a, Math.min(b, x));

function shade(hex, k) {
  const c = new THREE.Color(hex);
  c.multiplyScalar(k);
  return '#' + c.getHexString();
}
function blurOn(g, px) {
  g.filter = `blur(${px * RES}px)`;
}

function headPath(g, w, h, asym = 0, v = {}) {
  const a = w / 2, b = (h / 2) * (v.r || 1), egg = v.egg ?? -0.11, nT = v.nT ?? 1.75, nB = v.nB ?? 2.3, N = 72, P = [];
  for (let i = 0; i < N; i++) {
    const t = (i / N) * Math.PI * 2, c = Math.cos(t), sn = Math.sin(t), n = sn < 0 ? nT : nB;
    let X = Math.sign(c) * Math.abs(c) ** (2 / n);
    const Y = Math.sign(sn) * Math.abs(sn) ** (2 / n);
    X *= (1 + egg * Y) * (1 + asym * X * (0.55 + 0.45 * Y));
    P.push([a * X, b * Y]);
  }
  g.beginPath();
  for (let i = 0; i <= N; i++) {
    const p = P[i % N], q = P[(i + 1) % N], m = [(p[0] + q[0]) / 2, (p[1] + q[1]) / 2];
    if (i) g.quadraticCurveTo(p[0], p[1], m[0], m[1]);
    else g.moveTo(m[0], m[1]);
  }
  g.closePath();
}

function under(g, path, lit, k = 1) {
  g.save();
  g.translate(-lit * HEAVY * 0.55 * k, HEAVY * 0.83 * k);
  g.fillStyle = PLUM; g.strokeStyle = PLUM; g.lineWidth = THIN; g.lineJoin = 'round';
  path(); g.fill(); g.stroke();
  g.restore();
}
function ink(g, path) {
  g.strokeStyle = PLUM; g.lineWidth = THIN; g.lineJoin = 'round';
  path(); g.stroke();
}
function variation(look) {
  let hsh = 7;
  for (const ch of JSON.stringify(look)) hsh = (hsh * 31 + ch.charCodeAt(0)) % 9973;
  const r = (k) => (((hsh * (k + 3) * 7919) % 1000) / 1000) - 0.5;
  return { egg: -0.11 + r(1) * 0.05, nT: 1.75 + r(2) * 0.2, nB: 2.3 + r(3) * 0.2, r: 1 + r(4) * 0.04 };
}

function shaded(g, path, bounds, base, dark, { lit = -1, blur = 14, push = 0.1, lift = 0.07, grow = 1 } = {}) {
  path(); g.save(); g.clip();
  g.fillStyle = dark; g.fill();
  blurOn(g, blur); g.fillStyle = base;
  const b = bounds;
  g.beginPath(); g.ellipse(b.cx + lit * b.w * push, b.cy - b.h * lift, b.w * 0.5 * grow, b.h * 0.5 * grow, 0, 0, 6.29); g.fill();
  g.filter = 'none'; g.restore();
}

function rimLight(g, path, bounds, rim, lit) {
  if (!rim || !rim.a) return;
  path(); g.save(); g.clip();
  const b = bounds, x0 = b.cx + lit * b.w * 0.5, x1 = b.cx + lit * b.w * (0.5 - (rim.w ?? 0.42));
  const gr = g.createLinearGradient(x0, 0, x1, 0);
  gr.addColorStop(0, rim.color); gr.addColorStop(1, 'rgba(0,0,0,0)');
  g.globalAlpha = rim.a; g.fillStyle = gr; g.fillRect(b.cx - b.w, b.cy - b.h, b.w * 2, b.h * 2);
  g.restore();
}

function limb(g, x0, y0, a1, a2, l1, l2, w, side) {
  const s = side;
  const x1 = x0 + Math.sin(a1 * D2R) * l1 * s, y1 = y0 + Math.cos(a1 * D2R) * l1;
  const a = a1 + a2;
  const x2 = x1 + Math.sin(a * D2R) * l2 * s, y2 = y1 + Math.cos(a * D2R) * l2;
  g.strokeStyle = PLUM; g.lineWidth = w; g.lineCap = 'round'; g.lineJoin = 'round';
  g.beginPath(); g.moveTo(x0, y0); g.quadraticCurveTo(x1, y1, x2, y2); g.stroke();
  return [x2, y2, a * s];
}
function mitten(g, x, y, s) {
  g.fillStyle = PLUM; g.beginPath(); g.arc(x, y, 17, 0, 6.29); g.fill();
  g.beginPath(); g.arc(x - s * 11, y - 13, 8.5, 0, 6.29); g.fill();
}

// Hand-held props (modern + fantasy/historical)
const PROPS = {
  brush(g, x, y, s) {
    g.save(); g.translate(x, y); g.rotate(-0.5 * s); g.fillStyle = '#9a6a3a'; g.strokeStyle = PLUM; g.lineWidth = 6;
    g.beginPath(); g.roundRect(-6, -70, 12, 90, 5); g.fill(); g.stroke();
    g.fillStyle = '#f2e6c8'; g.beginPath(); g.roundRect(-14, -112, 28, 46, 8); g.fill(); g.stroke(); g.restore();
  },
  lantern(g, x, y) {
    g.save(); g.translate(x, y); g.strokeStyle = PLUM; g.lineWidth = 6;
    g.beginPath(); g.moveTo(0, 0); g.lineTo(0, 22); g.stroke();
    const gr = g.createRadialGradient(0, 70, 4, 0, 70, 46);
    gr.addColorStop(0, '#fff6c8'); gr.addColorStop(1, '#f2a43a');
    g.fillStyle = gr; g.beginPath(); g.roundRect(-30, 22, 60, 90, 14); g.fill(); g.stroke();
    g.fillStyle = '#5a3a28';
    g.beginPath(); g.roundRect(-36, 14, 72, 14, 6); g.fill(); g.stroke();
    g.beginPath(); g.roundRect(-36, 108, 72, 14, 6); g.fill(); g.stroke();
    g.restore();
  },
  scroll(g, x, y, s) {
    g.save(); g.translate(x, y); g.rotate(-0.35 * s); g.fillStyle = '#f1e2bd'; g.strokeStyle = PLUM; g.lineWidth = 6;
    g.beginPath(); g.roundRect(-14, -60, 28, 120, 12); g.fill(); g.stroke();
    g.fillStyle = '#b8323a'; g.fillRect(-14, -4, 28, 9); g.restore();
  },
  pen(g, x, y, s) {
    g.save(); g.translate(x, y); g.rotate(-0.7 * s); g.strokeStyle = PLUM; g.lineWidth = 5; g.fillStyle = '#c99a5a';
    g.beginPath(); g.moveTo(-5, -60); g.lineTo(5, -60); g.lineTo(3, 24); g.lineTo(0, 34); g.lineTo(-3, 24); g.closePath();
    g.fill(); g.stroke(); g.restore();
  },
  book(g, x, y, s) {
    g.save(); g.translate(x, y); g.rotate(-0.22 * s); g.strokeStyle = PLUM; g.lineWidth = 6;
    g.fillStyle = '#2d68a8'; g.beginPath(); g.roundRect(-42, -56, 84, 104, 10); g.fill(); g.stroke();
    g.fillStyle = '#f5eed8'; g.beginPath(); g.roundRect(-30, -44, 64, 82, 6); g.fill(); g.stroke();
    g.fillStyle = '#ffd64d'; g.fillRect(-18, -28, 38, 12); g.restore();
  },
  phone(g, x, y, s) {
    g.save(); g.translate(x, y); g.rotate(-0.18 * s); g.strokeStyle = PLUM; g.lineWidth = 6;
    g.fillStyle = '#1f2338'; g.beginPath(); g.roundRect(-24, -46, 48, 86, 10); g.fill(); g.stroke();
    g.fillStyle = '#62e5ff'; g.beginPath(); g.roundRect(-18, -36, 36, 64, 5); g.fill();
    g.fillStyle = '#fff59d'; g.fillRect(-10, -14, 20, 12); g.restore();
  },
  tea_glass(g, x, y) {
    g.save(); g.translate(x, y - 16); g.strokeStyle = PLUM; g.lineWidth = 6;
    g.fillStyle = '#f2ece0'; g.beginPath(); g.ellipse(0, 32, 34, 9, 0, 0, 6.29); g.fill(); g.stroke();
    g.fillStyle = '#a8281c';
    g.beginPath(); g.moveTo(-20, -32); g.bezierCurveTo(-12, -4, -26, 12, -16, 28);
    g.lineTo(16, 28); g.bezierCurveTo(26, 12, 12, -4, 20, -32); g.closePath(); g.fill(); g.stroke();
    g.fillStyle = '#e6f5ff'; g.fillRect(-17, -42, 34, 10); g.strokeRect(-17, -42, 34, 10); g.restore();
  },
  coffee(g, x, y) {
    g.save(); g.translate(x, y); g.strokeStyle = PLUM; g.lineWidth = 6;
    g.beginPath(); g.arc(24, -8, 14, -Math.PI / 2, Math.PI / 2); g.stroke();
    g.fillStyle = '#f4efe6'; g.beginPath(); g.roundRect(-22, -32, 44, 54, 10); g.fill(); g.stroke();
    g.fillStyle = '#5a321e'; g.beginPath(); g.ellipse(0, -30, 18, 6, 0, 0, 6.29); g.fill(); g.restore();
  },
  key(g, x, y, s) {
    g.save(); g.translate(x, y); g.rotate(-0.4 * s); g.strokeStyle = PLUM; g.lineWidth = 6; g.fillStyle = '#f0b846';
    g.beginPath(); g.arc(0, -48, 22, 0, 6.29); g.fill(); g.stroke();
    g.fillStyle = '#f5eed8'; g.beginPath(); g.arc(0, -48, 9, 0, 6.29); g.fill(); g.stroke();
    g.fillStyle = '#f0b846'; g.fillRect(-6, -26, 12, 66); g.strokeRect(-6, -26, 12, 66);
    g.fillRect(6, 18, 18, 10); g.fillRect(6, 0, 14, 9); g.restore();
  },
  clock(g, x, y) {
    g.save(); g.translate(x, y - 10); g.strokeStyle = PLUM; g.lineWidth = 6;
    g.fillStyle = '#e8b648'; g.beginPath(); g.arc(0, 0, 38, 0, 6.29); g.fill(); g.stroke();
    g.fillStyle = '#fff9eb'; g.beginPath(); g.arc(0, 0, 28, 0, 6.29); g.fill(); g.stroke();
    g.lineWidth = 5; g.beginPath(); g.moveTo(0, 0); g.lineTo(0, -18); g.moveTo(0, 0); g.lineTo(14, 6); g.stroke(); g.restore();
  },
  magnifying_glass(g, x, y, s) {
    g.save(); g.translate(x, y); g.rotate(-0.35 * s); g.strokeStyle = PLUM; g.lineWidth = 6;
    g.fillStyle = '#7a4b2a'; g.beginPath(); g.roundRect(-6, -12, 12, 54, 5); g.fill(); g.stroke();
    g.fillStyle = '#bae8ff'; g.beginPath(); g.arc(0, -48, 34, 0, 6.29); g.fill(); g.stroke();
    g.strokeStyle = '#fff'; g.lineWidth = 4; g.beginPath(); g.arc(-10, -56, 12, Math.PI, Math.PI * 1.45); g.stroke(); g.restore();
  },
  brain_glow(g, x, y) {
    g.save(); g.translate(x, y - 28); g.strokeStyle = PLUM; g.lineWidth = 6;
    const gr = g.createRadialGradient(0, 0, 6, 0, 0, 56);
    gr.addColorStop(0, '#fff275'); gr.addColorStop(0.55, '#48e5ff'); gr.addColorStop(1, 'rgba(72,229,255,0)');
    g.fillStyle = gr; g.beginPath(); g.arc(0, 0, 56, 0, 6.29); g.fill();
    g.fillStyle = '#ffb3d6';
    for (const [dx, dy, r] of [[-14, -4, 18], [14, -4, 18], [-8, 12, 15], [8, 12, 15], [0, -14, 16]]) {
      g.beginPath(); g.arc(dx, dy, r, 0, 6.29); g.fill(); g.stroke();
    }
    g.restore();
  },
  wand(g, x, y, s) {
    g.save(); g.translate(x, y); g.rotate(-0.55 * s); g.strokeStyle = PLUM; g.lineWidth = 6;
    g.fillStyle = '#5c3828'; g.beginPath(); g.roundRect(-5, -86, 10, 108, 5); g.fill(); g.stroke();
    g.fillStyle = '#ffe45e'; g.beginPath();
    for (let k = 0; k < 10; k++) {
      const a = (k / 10) * Math.PI * 2 - Math.PI / 2, r = k % 2 ? 12 : 26;
      if (k === 0) g.moveTo(Math.cos(a) * r, -96 + Math.sin(a) * r);
      else g.lineTo(Math.cos(a) * r, -96 + Math.sin(a) * r);
    }
    g.closePath(); g.fill(); g.stroke(); g.restore();
  },
  laptop_tablet(g, x, y, s) {
    g.save(); g.translate(x, y); g.rotate(0.15 * s); g.strokeStyle = PLUM; g.lineWidth = 6;
    g.fillStyle = '#334155'; g.beginPath(); g.roundRect(-38, -50, 76, 56, 8); g.fill(); g.stroke();
    g.fillStyle = '#60f0ff'; g.beginPath(); g.roundRect(-30, -42, 60, 40, 4); g.fill(); g.restore();
  },
  trophy(g, x, y) {
    g.save(); g.translate(x, y - 20); g.strokeStyle = PLUM; g.lineWidth = 6; g.fillStyle = '#ffd140';
    g.beginPath(); g.moveTo(-28, -42); g.lineTo(28, -42); g.quadraticCurveTo(22, 6, 0, 12); g.quadraticCurveTo(-22, 6, -28, -42);
    g.fill(); g.stroke();
    g.fillRect(-6, 12, 12, 20); g.fillRect(-18, 30, 36, 12); g.strokeRect(-18, 30, 36, 12); g.restore();
  },
  pointer(g, x, y, s) {
    g.save(); g.translate(x, y); g.rotate(-0.55 * s); g.strokeStyle = PLUM; g.lineWidth = 5;
    g.fillStyle = '#7a4b2a'; g.beginPath(); g.roundRect(-5, -96, 10, 124, 5); g.fill(); g.stroke();
    g.fillStyle = '#ffd65a'; g.beginPath(); g.arc(0, -104, 14, 0, 6.29); g.fill(); g.stroke();
    g.restore();
  },
  quill(g, x, y, s) {
    g.save(); g.translate(x, y); g.rotate(-0.45 * s); g.strokeStyle = PLUM; g.lineWidth = 5;
    g.fillStyle = '#f8f3e3';
    g.beginPath(); g.moveTo(0, 18); g.quadraticCurveTo(-26, -38, -8, -108);
    g.quadraticCurveTo(18, -58, 4, 18); g.closePath(); g.fill(); g.stroke();
    g.fillStyle = '#eab308'; g.beginPath(); g.roundRect(-4, 10, 8, 22, 3); g.fill(); g.stroke();
    g.restore();
  },
  tespih(g, x, y, s, p) {
    const sway = Math.sin(((p && p.t) || 0) * 3.4) * 0.15;
    g.save();
    g.translate(x, y);
    g.rotate(sway + 0.08 * s);
    // Cord loop
    g.strokeStyle = '#3b2416';
    g.lineWidth = 3.2;
    g.beginPath();
    g.ellipse(0, 48, 22, 30, 0, 0, 6.29);
    g.stroke();
    // 11 amber beads around the oval cord
    const beadCount = 12;
    for (let i = 1; i < beadCount; i++) {
      const ang = (i / beadCount) * Math.PI * 2;
      const bx = Math.sin(ang) * 22;
      const by = 48 - Math.cos(ang) * 30;
      g.fillStyle = i % 2 === 0 ? '#d97706' : '#b45309';
      g.strokeStyle = PLUM;
      g.lineWidth = 3.6;
      g.beginPath();
      g.arc(bx, by, 7.2, 0, 6.29);
      g.fill();
      g.stroke();
      g.fillStyle = 'rgba(254, 243, 199, 0.75)';
      g.beginPath();
      g.arc(bx - 2.1, by - 2.1, 2.2, 0, 6.29);
      g.fill();
    }
    // Golden imame clasp held in fingers
    g.fillStyle = '#eab308';
    g.strokeStyle = PLUM;
    g.lineWidth = 4.2;
    g.beginPath();
    g.roundRect(-5.5, -6, 11, 22, 5);
    g.fill();
    g.stroke();
    // Burgundy silk tassel (püskül) below bottom bead
    g.fillStyle = '#9b2226';
    g.strokeStyle = PLUM;
    g.lineWidth = 4;
    g.beginPath();
    g.moveTo(-4, 78);
    g.lineTo(4, 78);
    g.lineTo(10, 102);
    g.quadraticCurveTo(0, 106, -10, 102);
    g.closePath();
    g.fill();
    g.stroke();
    g.fillStyle = '#eab308';
    g.beginPath();
    g.roundRect(-5, 74, 10, 6, 3);
    g.fill();
    g.stroke();
    g.restore();
  },
  bus_card(g, x, y, s) {
    g.save();
    g.translate(x, y);
    g.rotate(-0.24 * s);
    g.fillStyle = '#1d7ed6';
    g.strokeStyle = PLUM;
    g.lineWidth = 5.5;
    g.beginPath();
    g.roundRect(-34, -22, 68, 44, 8);
    g.fill();
    g.stroke();
    // Gold EMV chip + contactless waves
    g.fillStyle = '#fbbf24';
    g.fillRect(-22, -8, 16, 12);
    g.strokeStyle = '#ffffff';
    g.lineWidth = 3.2;
    for (const r of [10, 17]) {
      g.beginPath();
      g.arc(6, 0, r, -0.7, 0.7);
      g.stroke();
    }
    g.restore();
  },
  phone_chat(g, x, y, s) {
    g.save();
    g.translate(x, y);
    g.rotate(-0.14 * s);
    g.strokeStyle = PLUM;
    g.lineWidth = 6;
    g.fillStyle = '#161b2e';
    g.beginPath();
    g.roundRect(-27, -50, 54, 96, 12);
    g.fill();
    g.stroke();
    // Glowing WhatsApp screen
    g.fillStyle = '#0f2924';
    g.beginPath();
    g.roundRect(-21, -40, 42, 74, 6);
    g.fill();
    g.fillStyle = '#075e54';
    g.fillRect(-21, -40, 42, 14);
    // Outgoing & incoming message bubbles
    g.fillStyle = '#dcf8c6';
    g.beginPath();
    g.roundRect(-10, -20, 26, 12, 4);
    g.fill();
    g.fillStyle = '#f1f5f9';
    g.beginPath();
    g.roundRect(-17, -2, 30, 16, 4);
    g.fill();
    g.fillStyle = '#ef4444';
    g.beginPath();
    g.arc(16, -34, 6, 0, 6.29);
    g.fill();
    g.restore();
  },
  radio(g, x, y, s, p) {
    const pulse = 0.6 + 0.4 * Math.sin(((p && p.t) || 0) * 9.0);
    g.save();
    g.translate(x, y);
    g.rotate(-0.16 * s);
    g.strokeStyle = PLUM;
    g.lineWidth = 5.5;
    // Antenna
    g.fillStyle = '#334155';
    g.fillRect(-16 * s, -84, 7, 42);
    g.strokeRect(-16 * s, -84, 7, 42);
    // Walkie-talkie body
    g.fillStyle = '#273244';
    g.beginPath();
    g.roundRect(-24, -44, 48, 82, 9);
    g.fill();
    g.stroke();
    // Speaker grille lines
    g.strokeStyle = '#64748b';
    g.lineWidth = 3.2;
    for (const gy of [-4, 6, 16]) {
      g.beginPath(); g.moveTo(-14, gy); g.lineTo(14, gy); g.stroke();
    }
    // Glowing emerald dial + blinking red transmit LED
    g.fillStyle = `rgba(52, 211, 153, ${pulse.toFixed(2)})`;
    g.fillRect(-15, -34, 30, 18);
    g.fillStyle = '#ef4444';
    g.beginPath(); g.arc(12, -39, 4.5, 0, 6.29); g.fill();
    g.restore();
  },
  paper_note(g, x, y, s) {
    g.save();
    g.translate(x, y);
    g.rotate(0.18 * s);
    g.fillStyle = '#fef3c7';
    g.strokeStyle = PLUM;
    g.lineWidth = 5.5;
    g.beginPath();
    g.roundRect(-26, -32, 52, 60, 6);
    g.fill();
    g.stroke();
    g.strokeStyle = '#2563eb';
    g.lineWidth = 4;
    for (const yy of [-14, -2, 10]) {
      g.beginPath();
      g.moveTo(-16, yy);
      g.lineTo(14, yy);
      g.stroke();
    }
    g.restore();
  },
  dumbbell(g, x, y, s) {
    g.save();
    g.translate(x, y);
    g.rotate(0.25 * s);
    g.strokeStyle = PLUM;
    g.lineWidth = 5;
    g.fillStyle = '#64748b';
    g.fillRect(-26, -5, 52, 10);
    g.strokeRect(-26, -5, 52, 10);
    g.fillStyle = '#1e293b';
    for (const dx of [-24, 24]) {
      g.beginPath();
      g.roundRect(dx - 8, -22, 16, 44, 5);
      g.fill();
      g.stroke();
    }
    g.restore();
  },
  umbrella(g, x, y, s) {
    g.save();
    g.translate(x, y);
    g.rotate(0.14 * s);
    g.strokeStyle = PLUM;
    g.lineWidth = 5.5;
    // Wooden shaft & handle held in hand
    g.fillStyle = '#78482a';
    g.fillRect(-3.5, -130, 7, 134);
    g.strokeRect(-3.5, -130, 7, 134);
    // Wide protective navy umbrella canopy
    g.fillStyle = '#283e6e';
    g.beginPath();
    g.arc(0, -118, 66, Math.PI, 0);
    g.quadraticCurveTo(32, -126, 0, -118);
    g.quadraticCurveTo(-32, -126, -66, -118);
    g.closePath();
    g.fill();
    g.stroke();
    g.restore();
  },
  revolver(g, x, y, s) {
    g.save();
    g.translate(x, y);
    g.scale(s >= 0 ? 1 : -1, 1);
    g.rotate(-0.12);
    g.strokeStyle = PLUM;
    g.lineWidth = 5.5;
    g.lineJoin = 'round';
    // Wooden grip
    g.fillStyle = '#7c4a26';
    g.beginPath();
    g.moveTo(-14, 2);
    g.lineTo(-26, 36);
    g.lineTo(-6, 38);
    g.lineTo(4, 6);
    g.closePath();
    g.fill();
    g.stroke();
    // Steel frame + rotating cylinder
    g.fillStyle = '#334155';
    g.beginPath();
    g.roundRect(-14, -14, 34, 22, 5);
    g.fill();
    g.stroke();
    g.fillStyle = '#475569';
    g.beginPath();
    g.roundRect(-2, -13, 18, 18, 4);
    g.fill();
    g.stroke();
    // Long barrel pointing forward
    g.fillStyle = '#1e293b';
    g.beginPath();
    g.roundRect(16, -13, 44, 13, 3);
    g.fill();
    g.stroke();
    // Front sight blade
    g.beginPath();
    g.moveTo(54, -13);
    g.lineTo(57, -21);
    g.lineTo(60, -13);
    g.closePath();
    g.fill();
    g.stroke();
    g.restore();
  },
  rocket_mini(g, x, y, s) {
    g.save();
    g.translate(x, y);
    g.rotate(0.28 * (s >= 0 ? 1 : -1));
    g.strokeStyle = PLUM;
    g.lineWidth = 5.5;
    g.lineJoin = 'round';
    // Fins
    g.fillStyle = '#dc2626';
    g.beginPath();
    g.moveTo(-14, 18); g.lineTo(-30, 36); g.lineTo(-10, 32); g.closePath();
    g.fill(); g.stroke();
    g.beginPath();
    g.moveTo(14, 18); g.lineTo(30, 36); g.lineTo(10, 32); g.closePath();
    g.fill(); g.stroke();
    // White hull
    g.fillStyle = '#f8fafc';
    g.beginPath();
    g.ellipse(0, 0, 18, 36, 0, 0, Math.PI * 2);
    g.fill(); g.stroke();
    // Red nose cone
    g.fillStyle = '#ef4444';
    g.beginPath();
    g.moveTo(-15, -18); g.quadraticCurveTo(0, -52, 15, -18); g.closePath();
    g.fill(); g.stroke();
    // Cyan porthole
    g.fillStyle = '#38bdf8';
    g.beginPath(); g.arc(0, 2, 8, 0, Math.PI * 2); g.fill(); g.stroke();
    g.restore();
  },
  telescope(g, x, y, s) {
    g.save();
    g.translate(x, y);
    g.rotate(-0.35 * (s >= 0 ? 1 : -1));
    g.strokeStyle = PLUM;
    g.lineWidth = 5;
    g.fillStyle = '#d97706';
    g.beginPath(); g.roundRect(-24, -7, 28, 14, 4); g.fill(); g.stroke();
    g.fillStyle = '#f59e0b';
    g.beginPath(); g.roundRect(2, -10, 34, 20, 5); g.fill(); g.stroke();
    g.fillStyle = '#38bdf8';
    g.beginPath(); g.ellipse(36, 0, 4, 9, 0, 0, Math.PI * 2); g.fill(); g.stroke();
    g.restore();
  },
  wrench(g, x, y, s) {
    g.save();
    g.translate(x, y);
    g.rotate(0.32 * (s >= 0 ? 1 : -1));
    g.strokeStyle = PLUM;
    g.lineWidth = 5;
    g.fillStyle = '#94a3b8';
    g.beginPath(); g.roundRect(-7, -34, 14, 68, 5); g.fill(); g.stroke();
    g.beginPath(); g.arc(0, -38, 16, 0.3 * Math.PI, 2.7 * Math.PI); g.fill(); g.stroke();
    g.fillStyle = '#0f172a';
    g.fillRect(-5, -52, 10, 14);
    g.restore();
  },
  flag_pole(g, x, y, s) {
    g.save();
    g.translate(x, y);
    g.rotate(0.08 * (s >= 0 ? 1 : -1));
    g.strokeStyle = PLUM;
    g.lineWidth = 5;
    g.fillStyle = '#78482a';
    g.fillRect(-3.5, -92, 7, 110);
    g.strokeRect(-3.5, -92, 7, 110);
    g.fillStyle = '#f8fafc';
    g.fillRect(3.5, -90, 56, 36);
    g.strokeRect(3.5, -90, 56, 36);
    g.fillStyle = '#dc2626';
    g.fillRect(26, -90, 11, 36);
    g.fillRect(3.5, -77, 56, 10);
    g.restore();
  },
  durum_wrap(g, x, y, s) {
    g.save();
    g.translate(x, y);
    g.rotate(0.42 * (s >= 0 ? 1 : -1));
    g.strokeStyle = PLUM;
    g.lineWidth = 5;
    g.lineJoin = 'round';
    // Toasted lavash wrap cylinder
    g.fillStyle = '#d9a45b';
    g.beginPath();
    g.roundRect(-12, -38, 24, 72, 10);
    g.fill();
    g.stroke();
    // Crisp paper wrapper around bottom two-thirds with red stripe
    g.fillStyle = '#f8fafc';
    g.beginPath();
    g.roundRect(-13, -8, 26, 44, 6);
    g.fill();
    g.stroke();
    g.fillStyle = '#ef4444';
    g.fillRect(-11, 6, 22, 7);
    // Grilled kebab meat & fresh parsley peeking out top
    g.fillStyle = '#7c2d12';
    g.beginPath(); g.arc(-2, -34, 6, 0, Math.PI * 2); g.fill();
    g.fillStyle = '#16a34a';
    g.beginPath(); g.arc(5, -35, 5, 0, Math.PI * 2); g.fill();
    g.restore();
  },
};

// Hats & Modern/Fantasy headwear
function hat(g, kind, w, h, look, lit) {
  g.strokeStyle = PLUM; g.lineWidth = OUT - 1; g.lineJoin = 'round'; g.lineCap = 'round';
  if (kind === 'sarik' || kind === 'sarik-big') {
    const big = kind === 'sarik-big', tw = w * (big ? 1.12 : 0.98), th = h * (big ? 0.66 : 0.46), y0 = -h * 0.4, cy = y0 - th * 0.42;
    g.fillStyle = '#c23a40'; g.beginPath(); g.ellipse(0, cy - th * 0.5, tw * 0.2, th * 0.26, 0, 0, 6.29); g.fill(); g.stroke();
    const wrap = () => { g.beginPath(); g.ellipse(0, cy, tw / 2, th * 0.58, 0, 0, 6.29); };
    shaded(g, wrap, { cx: 0, cy, w: tw, h: th * 1.16 }, '#ffffff', look.hatShade || '#cfc8dc', { lit, blur: 16, push: 0.11, lift: 0.1 });
    g.strokeStyle = PLUM; g.lineWidth = OUT - 1; wrap(); g.stroke();
  } else if (kind === 'beanie' || kind === 'kulah') {
    const col = look.hatColor || '#d9573b';
    const cap = () => {
      g.beginPath(); g.moveTo(-w * 0.44, -h * 0.36); g.quadraticCurveTo(-w * 0.4, -h * 0.88, 0, -h * 0.90);
      g.quadraticCurveTo(w * 0.4, -h * 0.88, w * 0.44, -h * 0.36); g.closePath();
    };
    shaded(g, cap, { cx: 0, cy: -h * 0.63, w: w * 0.88, h: h * 0.54 }, shade(col, 1.12), shade(col, 0.72), { lit, blur: 12, push: 0.14, lift: 0.12 });
    g.strokeStyle = PLUM; cap(); g.stroke();
    g.fillStyle = shade(col, 0.72); g.beginPath(); g.roundRect(-w * 0.47, -h * 0.43, w * 0.94, h * 0.13, 14); g.fill(); g.stroke();
  } else if (kind === 'cap') {
    const col = look.hatColor || '#3268b8';
    const dome = () => { g.beginPath(); g.arc(0, -h * 0.32, w * 0.45, Math.PI, 0); g.closePath(); };
    shaded(g, dome, { cx: 0, cy: -h * 0.52, w: w * 0.9, h: h * 0.45 }, shade(col, 1.12), shade(col, 0.68), { lit });
    g.strokeStyle = PLUM; dome(); g.stroke();
    g.fillStyle = shade(col, 0.75); g.beginPath(); g.roundRect(-w * 0.18, -h * 0.36, w * 0.72, h * 0.11, 10); g.fill(); g.stroke();
  } else if (kind === 'headphones') {
    const col = look.hatColor || '#38bdf8';
    g.strokeStyle = PLUM; g.lineWidth = 22;
    g.beginPath(); g.arc(0, -h * 0.08, w * 0.54, Math.PI * 1.08, -Math.PI * 0.08); g.stroke();
    g.strokeStyle = col; g.lineWidth = 10; g.stroke();
    for (const s of [-1, 1]) {
      g.fillStyle = '#1e293b'; g.strokeStyle = PLUM; g.lineWidth = 9;
      g.beginPath(); g.ellipse(s * w * 0.54, -h * 0.02, 24, 42, 0, 0, 6.29); g.fill(); g.stroke();
      g.fillStyle = col; g.beginPath(); g.ellipse(s * w * 0.56, -h * 0.02, 10, 22, 0, 0, 6.29); g.fill();
    }
  } else if (kind === 'crown') {
    const col = look.hatColor || '#f5c242';
    g.fillStyle = col; g.strokeStyle = PLUM; g.lineWidth = OUT - 2;
    g.beginPath();
    g.moveTo(-w * 0.34, -h * 0.36); g.lineTo(-w * 0.38, -h * 0.78); g.lineTo(-w * 0.15, -h * 0.54);
    g.lineTo(0, -h * 0.86); g.lineTo(w * 0.15, -h * 0.54); g.lineTo(w * 0.38, -h * 0.78); g.lineTo(w * 0.34, -h * 0.36);
    g.closePath(); g.fill(); g.stroke();
    g.fillStyle = '#e63e4a'; g.beginPath(); g.arc(0, -h * 0.52, 11, 0, 6.29); g.fill(); g.stroke();
  } else if (kind === 'wizard' || kind === 'hood') {
    const col = look.hatColor || '#3c3078';
    if (kind === 'wizard') {
      g.fillStyle = col; g.strokeStyle = PLUM; g.lineWidth = OUT - 2;
      g.beginPath(); g.moveTo(-w * 0.42, -h * 0.36); g.quadraticCurveTo(-w * 0.1, -h * 1.1, w * 0.12, -h * 1.18);
      g.quadraticCurveTo(w * 0.32, -h * 0.75, w * 0.42, -h * 0.36); g.closePath(); g.fill(); g.stroke();
      g.fillStyle = shade(col, 0.82); g.beginPath(); g.ellipse(0, -h * 0.36, w * 0.62, h * 0.11, 0, 0, 6.29); g.fill(); g.stroke();
    } else {
      // Back cowl/hood silhouette (drawn behind head via drawHairBack)
      g.fillStyle = shade(col, 0.72); g.strokeStyle = PLUM; g.lineWidth = OUT - 1;
      g.beginPath(); g.ellipse(0, 0, w * 0.56, h * 0.54, 0, 0, 6.29); g.fill(); g.stroke();
    }
  } else if (kind === 'cook') {
    const o = -h * 0.1;
    const puff = () => {
      g.beginPath(); g.moveTo(-w * 0.3, o - h * 0.5);
      g.bezierCurveTo(-w * 0.62, o - h * 0.62, -w * 0.46, o - h * 1.12, -w * 0.12, o - h * 0.98);
      g.bezierCurveTo(-w * 0.04, o - h * 1.2, w * 0.22, o - h * 1.18, w * 0.2, o - h * 0.98);
      g.bezierCurveTo(w * 0.5, o - h * 1.1, w * 0.6, o - h * 0.62, w * 0.3, o - h * 0.5); g.closePath();
    };
    shaded(g, puff, { cx: 0, cy: o - h * 0.82, w: w * 0.96, h: h * 0.62 }, '#ffffff', '#d2ccdc', { lit });
    g.strokeStyle = PLUM; puff(); g.stroke();
    g.fillStyle = '#f6f3ee'; g.beginPath(); g.roundRect(-w * 0.33, o - h * 0.56, w * 0.66, h * 0.24, 10); g.fill(); g.stroke();
  } else if (kind === 'cowboy_hat') {
    const col = look.hatColor || '#5c3d28';
    // Curved Stetson crown
    const crown = () => {
      g.beginPath();
      g.moveTo(-w * 0.36, -h * 0.36);
      g.quadraticCurveTo(-w * 0.34, -h * 0.88, -w * 0.14, -h * 0.86);
      g.quadraticCurveTo(0, -h * 0.78, w * 0.14, -h * 0.86);
      g.quadraticCurveTo(w * 0.34, -h * 0.88, w * 0.36, -h * 0.36);
      g.closePath();
    };
    shaded(g, crown, { cx: 0, cy: -h * 0.62, w: w * 0.72, h: h * 0.52 }, shade(col, 1.18), shade(col, 0.7), { lit, blur: 12, push: 0.14, lift: 0.1 });
    g.strokeStyle = PLUM; g.lineWidth = OUT - 1; crown(); g.stroke();
    // Dark leather band
    g.fillStyle = '#291a12';
    g.fillRect(-w * 0.34, -h * 0.44, w * 0.68, h * 0.08);
    // Wide curved brim
    g.fillStyle = shade(col, 0.92);
    g.beginPath();
    g.moveTo(-w * 0.76, -h * 0.36);
    g.quadraticCurveTo(-w * 0.42, -h * 0.25, 0, -h * 0.29);
    g.quadraticCurveTo(w * 0.42, -h * 0.25, w * 0.76, -h * 0.36);
    g.quadraticCurveTo(w * 0.42, -h * 0.43, 0, -h * 0.39);
    g.quadraticCurveTo(-w * 0.42, -h * 0.43, -w * 0.76, -h * 0.36);
    g.closePath();
    g.fill(); g.stroke();
  } else if (kind === 'soldier_shako') {
    const col = look.hatColor || '#1e293b';
    // Tall shako cylinder + red plume
    g.fillStyle = '#dc2626';
    g.beginPath(); g.ellipse(0, -h * 0.98, w * 0.09, h * 0.15, 0, 0, 6.29); g.fill(); g.stroke();
    const cyl = () => {
      g.beginPath();
      g.moveTo(-w * 0.36, -h * 0.36);
      g.lineTo(-w * 0.42, -h * 0.88);
      g.lineTo(w * 0.42, -h * 0.88);
      g.lineTo(w * 0.36, -h * 0.36);
      g.closePath();
    };
    shaded(g, cyl, { cx: 0, cy: -h * 0.62, w: w * 0.84, h: h * 0.54 }, shade(col, 1.2), shade(col, 0.68), { lit });
    g.strokeStyle = PLUM; cyl(); g.stroke();
    // Gold front badge + visor
    g.fillStyle = '#fbbf24';
    g.beginPath(); g.arc(0, -h * 0.60, w * 0.10, 0, 6.29); g.fill(); g.stroke();
    g.fillStyle = '#0f172a';
    g.beginPath(); g.ellipse(0, -h * 0.34, w * 0.45, h * 0.08, 0, 0, Math.PI); g.fill(); g.stroke();
  } else if (kind === 'robot_antenna') {
    const col = look.hatColor || '#38bdf8';
    // Steel headband cap
    g.fillStyle = '#64748b';
    g.beginPath(); g.roundRect(-w * 0.44, -h * 0.46, w * 0.88, h * 0.16, 12); g.fill(); g.stroke();
    // Antenna mast + glowing cyan orb
    g.fillStyle = '#94a3b8';
    g.beginPath(); g.roundRect(-6, -h * 0.84, 12, h * 0.40, 5); g.fill(); g.stroke();
    g.fillStyle = col;
    g.beginPath(); g.arc(0, -h * 0.88, 17, 0, 6.29); g.fill(); g.stroke();
    g.fillStyle = '#ffffff';
    g.beginPath(); g.arc(-5, -h * 0.90, 5, 0, 6.29); g.fill();
  } else if (kind === 'aviator_goggles') {
    g.fillStyle = '#78482a';
    g.beginPath(); g.roundRect(-w * 0.46, -h * 0.36, w * 0.92, h * 0.11, 8); g.fill(); g.stroke();
    for (const sx of [-1, 1]) {
      g.fillStyle = '#d97706';
      g.beginPath(); g.ellipse(sx * w * 0.18, -h * 0.31, w * 0.15, h * 0.11, 0, 0, 6.29); g.fill(); g.stroke();
      g.fillStyle = '#38bdf8';
      g.beginPath(); g.ellipse(sx * w * 0.18, -h * 0.31, w * 0.11, h * 0.075, 0, 0, 6.29); g.fill();
    }
  }
}

function drawHairBack(g, style, color, w, h) {
  if (!style || (style !== 'long' && style !== 'bun')) return;
  g.fillStyle = color || '#2d2336';
  g.strokeStyle = PLUM; g.lineWidth = 10; g.lineJoin = 'round';
  if (style === 'bun') {
    g.beginPath(); g.arc(0, -h * 0.64, w * 0.18, 0, 6.29); g.fill(); g.stroke();
  } else if (style === 'long') {
    g.beginPath();
    g.moveTo(-w * 0.56, -h * 0.05);
    g.quadraticCurveTo(-w * 0.58, -h * 0.62, 0, -h * 0.64);
    g.quadraticCurveTo(w * 0.58, -h * 0.62, w * 0.56, -h * 0.05);
    g.quadraticCurveTo(w * 0.62, h * 0.45, w * 0.44, h * 0.72);
    g.lineTo(-w * 0.44, h * 0.72);
    g.quadraticCurveTo(-w * 0.62, h * 0.45, -w * 0.56, -h * 0.05);
    g.closePath();
    g.fill(); g.stroke();
  }
}

function drawHair(g, style, color, w, h) {
  if (!style || style === 'bald') return;
  g.fillStyle = color || '#2d2336';
  g.strokeStyle = PLUM; g.lineWidth = 8; g.lineJoin = 'round';
  if (style === 'spiky') {
    g.beginPath();
    g.moveTo(-w * 0.38, -h * 0.36);
    g.lineTo(-w * 0.44, -h * 0.64); g.lineTo(-w * 0.18, -h * 0.52);
    g.lineTo(0, -h * 0.74); g.lineTo(w * 0.18, -h * 0.52);
    g.lineTo(w * 0.44, -h * 0.62); g.lineTo(w * 0.38, -h * 0.36);
    g.quadraticCurveTo(0, -h * 0.48, -w * 0.38, -h * 0.36); g.closePath();
    g.fill(); g.stroke();
  } else if (style === 'short' || style === 'curly') {
    g.beginPath();
    for (let i = -3; i <= 3; i++) {
      g.arc(i * w * 0.11, -h * 0.44 + Math.abs(i) * 8, style === 'curly' ? 28 : 22, 0, 6.29);
    }
    g.fill(); g.stroke();
  } else if (style === 'long' || style === 'bun') {
    // Neat front bangs above the brow only (never occluding the face)
    g.beginPath();
    g.moveTo(-w * 0.42, -h * 0.30);
    g.quadraticCurveTo(-w * 0.12, -h * 0.56, 0, -h * 0.38);
    g.quadraticCurveTo(w * 0.16, -h * 0.56, w * 0.42, -h * 0.30);
    g.quadraticCurveTo(w * 0.34, -h * 0.55, 0, -h * 0.56);
    g.quadraticCurveTo(-w * 0.34, -h * 0.55, -w * 0.42, -h * 0.30);
    g.closePath();
    g.fill(); g.stroke();
  }
}

const EXPR = {
  neutral:    { eye: 'lid', lid: 0.30, lt: 0,     by: -0.27, bt: 0,     bc: 0.5, mouth: 'flat' },
  smile:      { eye: 'lid', lid: 0.22, lt: -0.03, by: -0.29, bt: -0.06, bc: 0.9, mouth: 'smile' },
  smug:       { eye: 'lid', lid: 0.47, lt: -0.03, by: -0.26, bt: -0.04, bc: 0.6, mouth: 'smirk', browUp: 1 },
  focused:    { eye: 'lid', lid: 0.40, lt: 0.10,  by: -0.21, bt: 0.17,  bc: 0.3, mouth: 'flat' },
  angry:      { eye: 'lid', lid: 0.38, lt: 0.24,  by: -0.18, bt: 0.38,  bc: 0.2, mouth: 'frown' },
  proud:      { eye: 'lid', lid: 0.36, lt: -0.05, by: -0.3,  bt: -0.1,  bc: 0.9, mouth: 'smile' },
  surprised:  { eye: 'round', r: 0.108, by: -0.37, bt: -0.06, bc: 1.3, mouth: 'o' },
  worried:    { eye: 'round', r: 0.09,  by: -0.33, bt: -0.34, bc: 0.4, mouth: 'wavy' },
  laugh:      { eye: 'arc',             by: -0.3,  bt: -0.12, bc: 1.0, mouth: 'grin' },
  grin:       { eye: 'oval',            by: -0.33, bt: -0.08, bc: 1.0, mouth: 'grin' },
  tense:      { eye: 'lid', lid: 0.34, lt: 0.14,  by: -0.22, bt: 0.24,  bc: 0.25, mouth: 'taut' },
  scared:     { eye: 'round', r: 0.105, by: -0.36, bt: -0.36, bc: 0.35, mouth: 'wavy' },
  shocked:    { eye: 'round', r: 0.115, by: -0.39, bt: -0.16, bc: 0.85, mouth: 'o' },
  grim:       { eye: 'lid', lid: 0.38, lt: 0.18,  by: -0.20, bt: 0.28,  bc: 0.2, mouth: 'frown' },
  determined: { eye: 'lid', lid: 0.32, lt: 0.16,  by: -0.22, bt: 0.26,  bc: 0.35, mouth: 'taut' },
};

function face(g, w, h, f, L) {
  const E = EXPR[f.expr] || EXPR.neutral;
  const turn = clamp(f.look || 0, -1, 1), tv = clamp(f.lookY || 0, -1, 1);
  const fx = turn * w * 0.1, fy = tv * h * 0.045 + (L.hat ? h * 0.035 : 0);
  const gx = (f.gazeX ?? turn) * w * 0.014, gy = (f.gazeY ?? tv) * w * 0.012;
  const lw = w * 0.038, ey = fy - h * 0.045, bk = f.blink || 0, shut = bk > 0.75, half = bk > 0.25 && !shut;
  g.lineCap = 'round'; g.lineJoin = 'round'; g.strokeStyle = PLUM; g.fillStyle = PLUM;
  for (const s of [-1, 1]) {
    const far = Math.max(0, s * turn), q = 1 - 0.2 * far;
    const x = fx + s * w * (0.14 - 0.02 * far);
    const up = E.browUp && s === (turn < 0 ? -1 : 1) ? 1 : 0;
    const by = fy + h * (E.by - 0.06 * up) + (f.brow || 0) * h * -0.04;
    const bl = w * 0.09 * q, bt = E.bt * (up ? -0.5 : 1);
    const xi = x - s * bl, xo = x + s * bl, yi = by + bt * bl * 1.1, yo = by - bt * bl * 0.5;
    const cxm = (xi + xo) / 2, cym = (yi + yo) / 2 - w * 0.024 * (E.bc + up * 0.8);
    g.strokeStyle = PLUM; g.lineWidth = lw * 0.95;
    g.beginPath(); g.moveTo(xi, yi); g.quadraticCurveTo(cxm, cym, xo, yo); g.stroke();

    if (shut || E.eye === 'lid') {
      const lid = clamp((E.lid == null ? 0.3 : E.lid) + (f.lid || 0) + (half ? 0.38 : 0), 0, 0.95);
      const rx = w * 0.066 * q, ry = w * (0.125 - 0.1 * lid), hl = w * 0.086 * q;
      g.save(); g.translate(x, ey - w * 0.03); g.rotate(-s * (E.lt || 0));
      if (shut) {
        g.lineWidth = lw; g.beginPath(); g.moveTo(-hl, w * 0.03); g.quadraticCurveTo(0, w * 0.055, hl, w * 0.03); g.stroke();
      } else {
        g.save(); g.beginPath(); g.rect(-rx * 3, 0, rx * 6, ry * 3); g.clip();
        g.beginPath(); g.ellipse(gx * q * 1.4, gy * 0.5, rx, ry, 0, 0, 6.29); g.fill(); g.restore();
        g.lineWidth = lw; g.beginPath(); g.moveTo(-hl, 0); g.lineTo(hl, 0); g.stroke();
      }
      g.restore();
    } else if (E.eye === 'round') {
      const r = w * E.r * (1 - 0.1 * far), xr = fx + s * r * 0.98 + turn * w * 0.01;
      g.fillStyle = '#ffffff'; g.lineWidth = lw * 0.8; g.beginPath(); g.arc(xr, ey, r, 0, 6.29); g.fill(); g.stroke();
      g.fillStyle = PLUM; g.beginPath(); g.arc(xr + gx * 1.8, ey + gy * 1.8 + w * 0.004, w * 0.03, 0, 6.29); g.fill();
    } else if (E.eye === 'arc') {
      g.lineWidth = lw; g.beginPath(); g.moveTo(x - w * 0.062 * q, ey + w * 0.014); g.quadraticCurveTo(x, ey - w * 0.07, x + w * 0.062 * q, ey + w * 0.014); g.stroke();
    } else {
      g.beginPath(); g.ellipse(x + gx, ey + gy, w * 0.046 * q, w * 0.074, 0, 0, 6.29); g.fill();
    }
  }

  // Optional glasses
  if (L.glasses) {
    g.strokeStyle = PLUM; g.lineWidth = 6.5;
    const gxL = fx - w * 0.14, gxR = fx + w * 0.14;
    if (L.glasses === 'round') {
      g.beginPath(); g.arc(gxL, ey - 2, w * 0.115, 0, 6.29); g.stroke();
      g.beginPath(); g.arc(gxR, ey - 2, w * 0.115, 0, 6.29); g.stroke();
    } else {
      g.beginPath(); g.roundRect(gxL - w * 0.115, ey - w * 0.09, w * 0.23, w * 0.15, 8); g.stroke();
      g.beginPath(); g.roundRect(gxR - w * 0.115, ey - w * 0.09, w * 0.23, w * 0.15, 8); g.stroke();
    }
    g.beginPath(); g.moveTo(gxL + w * 0.115, ey - 2); g.lineTo(gxR - w * 0.115, ey - 2); g.stroke();
  }

  // Mouth (5 cartoon phonetic visemes: open_a, wide_e, round_o, narrow_f, closed)
  const mx = fx + turn * w * 0.03, my = fy + h * 0.2, m = clamp(f.mouth || 0, 0, 1), sg = turn < 0 ? -1 : 1;
  g.strokeStyle = PLUM; g.lineWidth = lw * 0.95;
  const kind = E.mouth;
  const vis = f.viseme || 'wide_e';
  if (kind === 'grin') {
    const k = 0.55 + 0.45 * Math.max(m, f.expr === 'laugh' ? 0.5 : 0.3), mw = w * 0.135, mh = w * 0.13 * k;
    const shp = () => {
      g.beginPath(); g.moveTo(mx - mw, my - w * 0.03); g.lineTo(mx + mw, my - w * 0.03);
      g.quadraticCurveTo(mx + mw * 0.92, my + mh, mx, my + mh);
      g.quadraticCurveTo(mx - mw * 0.92, my + mh, mx - mw, my - w * 0.03); g.closePath();
    };
    shp(); g.fillStyle = '#5a1f2e'; g.fill();
    g.save(); shp(); g.clip();
    g.fillStyle = '#ffffff'; g.fillRect(mx - mw, my - w * 0.04, mw * 2, w * 0.056);
    g.restore(); g.lineWidth = lw * 0.95; shp(); g.stroke();
  } else if ((m > 0.08 && vis !== 'closed') || kind === 'o') {
    const k = kind === 'o' ? Math.max(0.75, m) : m;
    const effVis = kind === 'o' ? 'round_o' : vis;
    const dMouth = (mw, mh, withTeeth, withTongue) => {
      const topY = my - mh * 0.25;
      const shp = () => {
        g.beginPath();
        g.moveTo(mx - mw, topY);
        g.quadraticCurveTo(mx, topY - w * 0.012, mx + mw, topY);
        g.quadraticCurveTo(mx + mw * 0.92, topY + mh, mx, topY + mh);
        g.quadraticCurveTo(mx - mw * 0.92, topY + mh, mx - mw, topY);
        g.closePath();
      };
      shp(); g.fillStyle = '#5a1f2e'; g.fill();
      g.save(); shp(); g.clip();
      if (withTeeth) {
        g.fillStyle = '#ffffff';
        g.fillRect(mx - mw, topY - w * 0.01, mw * 2, Math.max(w * 0.022, mh * 0.30));
      }
      if (withTongue) {
        g.fillStyle = '#e06a74';
        g.beginPath(); g.ellipse(mx, topY + mh * 0.88, mw * 0.62, mh * 0.42, 0, 0, 6.29); g.fill();
      }
      g.restore();
      g.lineWidth = lw * 0.95; shp(); g.stroke();
    };
    if (effVis === 'open_a') {
      dMouth(w * (0.088 + k * 0.032), w * (0.055 + k * 0.058), k > 0.25, k > 0.30);
    } else if (effVis === 'wide_e') {
      dMouth(w * (0.095 + k * 0.026), w * (0.030 + k * 0.030), k > 0.22, k > 0.55);
    } else if (effVis === 'narrow_f') {
      dMouth(w * (0.068 + k * 0.016), w * (0.020 + k * 0.020), k > 0.25, false);
    } else {
      // round_o
      g.fillStyle = '#5a1f2e';
      g.beginPath(); g.ellipse(mx, my + w * 0.014, w * (0.042 + k * 0.020), w * (0.036 + k * 0.042), 0, 0, 6.29); g.fill(); g.stroke();
      if (k > 0.55) {
        g.save(); g.clip(); g.fillStyle = '#e06a74';
        g.beginPath(); g.ellipse(mx, my + w * (0.03 + k * 0.045), w * 0.042, w * 0.032, 0, 0, 6.29); g.fill(); g.restore();
      }
    }
  } else {
    g.beginPath();
    if (kind === 'smile') { g.moveTo(mx - w * 0.075, my - w * 0.012); g.quadraticCurveTo(mx, my + w * 0.06, mx + w * 0.075, my - w * 0.012); }
    else if (kind === 'smirk') { g.moveTo(mx - sg * w * 0.035, my + w * 0.012); g.quadraticCurveTo(mx + sg * w * 0.04, my + w * 0.05, mx + sg * w * 0.088, my - w * 0.028); }
    else if (kind === 'frown') { g.moveTo(mx - w * 0.058, my + w * 0.022); g.quadraticCurveTo(mx, my - w * 0.036, mx + w * 0.058, my + w * 0.022); }
    else if (kind === 'taut') { g.moveTo(mx - w * 0.056, my + w * 0.012); g.quadraticCurveTo(mx, my - w * 0.008, mx + w * 0.056, my + w * 0.014); }
    else if (kind === 'wavy') { g.moveTo(mx - w * 0.062, my); g.quadraticCurveTo(mx - w * 0.03, my - w * 0.034, mx, my); g.quadraticCurveTo(mx + w * 0.03, my + w * 0.034, mx + w * 0.062, my); }
    else { g.moveTo(mx - sg * w * 0.048, my + w * 0.004); g.lineTo(mx + sg * w * 0.048, my + w * 0.004); }
    g.stroke();
  }
}

function beard(g, w, h, L, lit) {
  const col = L.beard, len = L.beardLen ?? 0.72;
  const shp = () => {
    g.beginPath(); g.moveTo(-w * 0.48, -h * 0.04);
    g.bezierCurveTo(-w * 0.5, h * 0.34, -w * 0.28, h * (len - 0.1), 0, h * len);
    g.bezierCurveTo(w * 0.28, h * (len - 0.1), w * 0.5, h * 0.34, w * 0.48, -h * 0.04);
    g.bezierCurveTo(w * 0.38, h * 0.2, w * 0.2, h * 0.31, 0, h * 0.31);
    g.bezierCurveTo(-w * 0.2, h * 0.31, -w * 0.38, h * 0.2, -w * 0.48, -h * 0.04); g.closePath();
  };
  shaded(g, shp, { cx: 0, cy: h * 0.38, w: w * 1.02, h: h * 0.85 }, col, shade(col, 0.8), { lit });
  g.strokeStyle = PLUM; g.lineWidth = OUT - 2; g.lineJoin = 'round'; shp(); g.stroke();
}

export class Toon {
  constructor(look, scene) {
    this.look = look || {};
    this.c = document.createElement('canvas'); this.c.width = CW * RES; this.c.height = CH * RES;
    this.g = this.c.getContext('2d');
    this.tex = new THREE.CanvasTexture(this.c);
    this.tex.colorSpace = THREE.SRGBColorSpace; this.tex.anisotropy = 8;
    const H = this.look.height || 1.72, px = H / (SOLE - 84);
    this.px = px;
    const geo = new THREE.PlaneGeometry(CW * px, CH * px);
    geo.translate(0, (CH / 2 - (CH - SOLE - TOP)) * px, 0);
    this.mat = new THREE.MeshBasicMaterial({ map: this.tex, transparent: true, depthWrite: true, alphaTest: 0.02, side: THREE.DoubleSide });
    this.mesh = new THREE.Mesh(geo, this.mat); this.mesh.layers.set(1);

    const sc = document.createElement('canvas'); sc.width = sc.height = 128; const sx = sc.getContext('2d');
    const gr = sx.createRadialGradient(64, 64, 0, 64, 64, 64);
    gr.addColorStop(0, 'rgba(34,20,44,1)'); gr.addColorStop(0.62, 'rgba(34,20,44,1)'); gr.addColorStop(1, 'rgba(34,20,44,0)');
    sx.fillStyle = gr; sx.fillRect(0, 0, 128, 128);
    const sg = new THREE.PlaneGeometry(0.72, 0.72); sg.rotateX(-Math.PI / 2);
    this.shadow = new THREE.Mesh(sg, new THREE.MeshBasicMaterial({ map: new THREE.CanvasTexture(sc), transparent: true, opacity: 0.36, depthWrite: false }));
    this.shadow.layers.set(1); this.shadow.renderOrder = -1;

    this.caster = new THREE.Mesh(geo, new THREE.MeshBasicMaterial({ map: this.tex, alphaTest: 0.5, colorWrite: false, depthWrite: false, side: THREE.DoubleSide }));
    this.caster.castShadow = true; this.caster.userData.shadowOnly = true;
    (scene.userData.shadowOnly ||= []).push(this.caster);
    scene.add(this.mesh); scene.add(this.shadow); scene.add(this.caster);
    this.key = '';
    this._sceneTint = [1, 1, 1];
    this._baseTint = [1, 1, 1];
  }
  applySceneLight(sunHex, hemiHex, shadeK = 0.22) {
    if (!sunHex && !hemiHex) {
      this._sceneTint = [1, 1, 1];
      return;
    }
    const cSun = new THREE.Color(sunHex || '#ffffff');
    const cHemi = new THREE.Color(hemiHex || '#ffffff');
    const mixR = cSun.r * 0.65 + cHemi.r * 0.35;
    const mixG = cSun.g * 0.65 + cHemi.g * 0.35;
    const mixB = cSun.b * 0.65 + cHemi.b * 0.35;
    const k = clamp(Number(shadeK ?? 0.22), 0, 0.45);
    this._sceneTint = [
      clamp(1.0 * (1 - k) + mixR * k, 0.78, 1.06),
      clamp(1.0 * (1 - k) + mixG * k, 0.78, 1.06),
      clamp(1.0 * (1 - k) + mixB * k, 0.78, 1.06),
    ];
    this.mat.color.setRGB(
      this._baseTint[0] * this._sceneTint[0],
      this._baseTint[1] * this._sceneTint[1],
      this._baseTint[2] * this._sceneTint[2],
    );
  }
  place(x, y, z, cam, tint = [1, 1, 1], scale = 1, pitch = 0, rollDeg = 0) {
    this.mesh.position.set(x, y, z); this.mesh.scale.setScalar(scale);
    this.mesh.rotation.order = 'YXZ'; this.mesh.rotation.x = pitch;
    this.mesh.rotation.y = Math.atan2(cam.position.x - x, cam.position.z - z);
    this.mesh.rotation.z = (rollDeg || 0) * D2R;
    this.shadow.position.set(x, y + 0.012, z); this.shadow.scale.set(scale, 1, scale * 0.5); this.shadow.rotation.y = this.mesh.rotation.y;
    this._baseTint = [tint[0] ?? 1, tint[1] ?? 1, tint[2] ?? 1];
    this.mat.color.setRGB(
      this._baseTint[0] * this._sceneTint[0],
      this._baseTint[1] * this._sceneTint[1],
      this._baseTint[2] * this._sceneTint[2],
    );
    this.caster.position.copy(this.mesh.position); this.caster.scale.copy(this.mesh.scale); this.caster.rotation.copy(this.mesh.rotation);
  }
  castFrom(light, isDir = false) {
    const m = this.mesh.position, dx = isDir ? -light.x : light.x - m.x, dz = isDir ? -light.z : light.z - m.z;
    this.caster.rotation.set(0, Math.atan2(dx, dz), 0);
    const n = Math.hypot(dx, dz) || 1, sc = this.mesh.scale.x;
    this.shadow.position.set(m.x - (dx / n) * 0.15 * sc, m.y + 0.012, m.z - (dz / n) * 0.15 * sc);
    this.shadow.rotation.y = Math.atan2(dx, dz); this.shadow.scale.set(sc * 0.82, 1, sc * 1.1);
  }
  hide() { this.mesh.visible = this.shadow.visible = this.caster.visible = false; }
  show() { this.mesh.visible = this.shadow.visible = this.caster.visible = true; }
  toWorld(dx, y, lift = 0.004) {
    const s = this.px * this.mesh.scale.x, ry = this.mesh.rotation.y, pt = this.mesh.rotation.x, m = this.mesh.position;
    const lx = dx * s, ly = (SOLE - y) * s, fwd = ly * Math.sin(pt) + lift;
    return new THREE.Vector3(m.x + Math.cos(ry) * lx + Math.sin(ry) * fwd, m.y + ly * Math.cos(pt), m.z - Math.sin(ry) * lx + Math.cos(ry) * fwd);
  }
  shoulder(side) { return this.toWorld(side * (this.look.bodyW || 184) * 0.36, this.shY ?? 356); }
  draw(p = {}) {
    const isMascot = Boolean(this.look && this.look.species && this.look.species !== 'egghead');
    const needsTime = Boolean(isMascot || p.ardyPose || p.rigParams || p.rigState || p.tears || p.breath || p.heart || p.heartbreak || p.action === 'jog' || p.action === 'walk');
    const key = JSON.stringify(p, (k, v) => {
      if (k === 't' && !needsTime) return undefined;
      return typeof v === 'number' ? Math.round(v * 200) / 200 : v;
    });
    if (key === this.key) return;
    this.key = key;
    if (isMascot) {
      drawMascot(this.g, this.look, p, {
        CW, CH, TOP, SOLE, OUT, THIN, HEAVY, LIMB, PLUM, PROPS, EXPR,
        shaded, rimLight, under, ink, limb, mitten, shade,
      });
      this.shY = 354;
      this.tex.needsUpdate = true;
      return;
    }
    const g = this.g, L = this.look;
    g.setTransform(1, 0, 0, 1, 0, 0); g.clearRect(0, 0, CW * RES, CH * RES); g.setTransform(RES, 0, 0, RES, 0, TOP * RES);
    const cx = CW / 2, lit = p.lit ?? -1;
    g.translate(cx, SOLE); if (p.flip) g.scale(-1, 1); g.rotate((p.lean || 0) * D2R); g.translate(-cx, -SOLE);
    const hw = L.headW || 276, hh = L.headH || 258;
    const robe = L.body === 'robe' || L.outfit === 'cloak' || L.outfit === 'robe';
    const ardy = p.ardyPose || null;
    const bwBase = L.bodyW || 184;
    const rig = !ardy && (p.rigState || p.rigParams)
      ? (p.rigState || evaluateRigState({
          ...p.rigParams,
          t: p.t || 0,
          dims: {
            cx,
            hipY: (robe ? 965 : 648) - 22,
            soleY: SOLE - 14,
            shoulderY: 356,
            shoulderHalfW: bwBase * (robe ? 0.8 : 0.86) * 0.44,
            hipSpread: 36,
            upperArmLen: 120,
            foreArmLen: 112,
            headY: 200,
          },
        }))
      : null;
    const dyBob = ardy
      ? clamp((ardy.hipsY - 0.90) * 240, -24, 24)
      : (rig ? rig.pelvisBobY : 0);
    const bodyTop = 306 + dyBob, bodyBot = (robe ? 965 : 648) + dyBob;
    const profileK = ardy
      ? clamp(Math.abs(ardy.lookYaw ?? p.look ?? 0), 0, 1)
      : (rig ? clamp(rig.profileK || 0, 0, 1) * 0.25 : 0);
    const bw = bwBase * (1 - profileK * 0.24);
    const tw = bw * (robe ? 0.8 : 0.86), bwid = robe ? bw * 1.3 : bw;
    const spineTiltDeg = ardy
      ? clamp(ardy.spineTiltDeg || 0, -9, 9)
      : (rig ? clamp(rig.leanDeg || 0, -18, 18) : 0);
    const sh = bodyTop + 50;

    const drawArdyArm = (armSpec, prop, explicitSide) => {
      if (!armSpec) return;
      const sideSign = explicitSide ?? (armSpec.shoRelX >= 0 ? 1 : -1);
      // Anchor to outer shoulder edge and ensure elbow/hand clear the tapered coat torso cleanly
      const sx = cx + sideSign * (tw * 0.50);
      const sy = sh;
      let ux = (armSpec.uDir?.[0] ?? sideSign * 0.42) * 0.65 + sideSign * 0.42 * 0.35;
      if (sideSign * ux < 0.34) ux = sideSign * 0.34;
      let uy = (armSpec.uDir?.[1] ?? 0.90) * 0.75 + 0.90 * 0.25;
      const uLen = Math.hypot(ux, uy) || 1;
      ux /= uLen; uy /= uLen;
      let fx = (armSpec.fDir?.[0] ?? sideSign * 0.24) * 0.65 + sideSign * 0.24 * 0.35;
      if (sideSign * fx < 0.14) fx = sideSign * 0.14;
      let fy = (armSpec.fDir?.[1] ?? 0.92) * 0.75 + 0.92 * 0.25;
      const fLen = Math.hypot(fx, fy) || 1;
      fx /= fLen; fy /= fLen;

      const ex = sx + ux * 112;
      const ey = sy + uy * 112;
      const hx = ex + fx * 102;
      const hy = ey + fy * 102;
      g.strokeStyle = PLUM; g.lineWidth = LIMB + 0.5; g.lineCap = 'round'; g.lineJoin = 'round';
      g.beginPath(); g.moveTo(sx, sy); g.quadraticCurveTo(ex, ey, hx, hy); g.stroke();
      if (prop && PROPS[prop]) PROPS[prop](g, hx, hy, sideSign, p);
      mitten(g, hx, hy, sideSign);
    };

    const drawTorsoLayer = () => {
      g.save();
      if (spineTiltDeg) {
        g.translate(cx, bodyBot);
        g.rotate(spineTiltDeg * 0.55 * D2R);
        g.translate(-cx, -bodyBot);
      }
      const bodyPath = () => {
        g.beginPath();
        g.moveTo(cx - tw / 2, bodyTop + 26);
        g.quadraticCurveTo(cx - tw / 2, bodyTop - 8, cx, bodyTop - 8); g.quadraticCurveTo(cx + tw / 2, bodyTop - 8, cx + tw / 2, bodyTop + 26);
        g.bezierCurveTo(cx + bwid / 2, bodyTop + 130, cx + bwid / 2 + 4, bodyBot - 54, cx + bwid / 2 - 12, bodyBot - 10);
        g.quadraticCurveTo(cx, bodyBot + 14, cx - bwid / 2 + 12, bodyBot - 10);
        g.bezierCurveTo(cx - bwid / 2 - 4, bodyBot - 54, cx - bwid / 2, bodyTop + 130, cx - tw / 2, bodyTop + 26);
        g.closePath();
      };
      const bb = { cx, cy: (bodyTop + bodyBot) / 2, w: bwid * 1.02, h: bodyBot - bodyTop };
      const cloth = L.cloth || '#2f7a6a';
      under(g, bodyPath, lit, 0.8);
      shaded(g, bodyPath, bb, cloth, L.clothDark || shade(cloth, 0.62), { lit, blur: 18, push: 0.2, lift: 0.1 });
      g.save(); bodyPath(); g.clip();
      if (L.outfit === 'suit') {
        g.fillStyle = '#ffffff'; g.beginPath(); g.moveTo(cx - 28, bodyTop); g.lineTo(cx + 28, bodyTop); g.lineTo(cx, bodyTop + 110); g.closePath(); g.fill();
        g.fillStyle = L.tie || '#d9384a'; g.beginPath(); g.moveTo(cx - 10, bodyTop + 20); g.lineTo(cx + 10, bodyTop + 20); g.lineTo(cx + 14, bodyTop + 145); g.lineTo(cx, bodyTop + 165); g.lineTo(cx - 14, bodyTop + 145); g.closePath(); g.fill();
      } else if (L.outfit === 'hoodie') {
        g.strokeStyle = '#ffffff'; g.lineWidth = 5;
        g.beginPath(); g.moveTo(cx - 24, bodyTop + 28); g.lineTo(cx - 24, bodyTop + 92); g.moveTo(cx + 24, bodyTop + 28); g.lineTo(cx + 24, bodyTop + 92); g.stroke();
      } else if (L.trim) {
        g.fillStyle = L.trim; g.fillRect(cx - 10, bodyTop, 20, bodyBot - bodyTop);
        g.fillRect(cx - bwid, bodyBot - 46, bwid * 2, 14);
      }
      if (L.sash) {
        const sy = bodyTop + 176; g.fillStyle = L.sash; g.fillRect(cx - bwid, sy, bwid * 2, 34);
      }
      g.restore();
      rimLight(g, bodyPath, bb, p.rim, lit);
      ink(g, bodyPath);
      g.restore();
    };

    // Soft ground contact shadow disc beneath feet
    const shGrad = g.createRadialGradient(cx, SOLE - 2, 10, cx, SOLE - 2, 130);
    shGrad.addColorStop(0, 'rgba(15, 18, 30, 0.38)');
    shGrad.addColorStop(1, 'rgba(15, 18, 30, 0)');
    g.fillStyle = shGrad;
    g.beginPath();
    g.ellipse(cx, SOLE - 2, 128, 22, 0, 0, 6.29);
    g.fill();

    if (ardy) {
      // Strict 5-Layer Anatomical Paint Order:
      // 0: Back Arm -> 1: Both ARDY Legs (ALWAYS behind torso!) -> 2: Native Tapered Torso -> 3: Front Arm -> 4: Egg-Head
      const armEntries = [
        p.noArmL ? null : { spec: ardy.lArm, prop: p.propL, side: -1, z: ardy.lArm?.z ?? 0 },
        p.noArmR ? null : { spec: ardy.rArm, prop: p.propR, side: 1, z: ardy.rArm?.z ?? 0 },
      ].filter(Boolean);
      const backArms = armEntries.filter((a) => a.z < ardy.chestZ - 0.015).sort((a, b) => a.z - b.z);
      const frontArms = armEntries.filter((a) => a.z >= ardy.chestZ - 0.015).sort((a, b) => a.z - b.z);

      for (const a of backArms) drawArdyArm(a.spec, a.prop, a.side);

      if (!robe) {
        const legSpanY = (SOLE - 14) - (bodyBot - 22);
        const shoeProfileK = clamp((Math.abs(ardy.lookYaw ?? 0) - 0.20) / 0.45, 0, 1);
        const legEntries = [ardy.lLeg, ardy.rLeg].filter(Boolean).sort((a, b) => (a.z ?? 0) - (b.z ?? 0));
        for (const leg of legEntries) {
          const sx = cx + clamp((leg.hipRelX || 0) * 360, -bw * 0.24, bw * 0.24);
          const sy = bodyBot - 22;
          const kx = sx + clamp(((leg.kneeRelX || 0) - (leg.hipRelX || 0)) * 420, -150, 150);
          const ky = sy + clamp((ardy.hipsY - (leg.kneeY || 0.45)) * 420, 60, legSpanY - 40);
          const ax = sx + clamp(((leg.footRelX || 0) - (leg.hipRelX || 0)) * 420, -210, 210);
          const ay = clamp((SOLE - 14) - Math.max(0, (leg.footY || ardy.groundY) - ardy.groundY) * 420, sy + 95, SOLE - 12);
          g.strokeStyle = PLUM; g.lineWidth = LIMB + 1.5; g.lineCap = 'round'; g.lineJoin = 'round';
          g.beginPath(); g.moveTo(sx, sy); g.quadraticCurveTo(kx, ky, ax, ay); g.stroke();

          const footFwd = Math.abs((leg.toeRelX || 0) - (leg.footRelX || 0)) > 0.015
            ? Math.sign(leg.toeRelX - leg.footRelX)
            : ((ardy.lookYaw ?? 0) >= 0 ? 1 : -1);
          const shoeAng = clamp(leg.shoeAng || 0, -0.32, 0.32) * shoeProfileK;
          g.save();
          g.translate(ax + footFwd * 12, ay + 2);
          g.rotate(shoeAng);
          g.fillStyle = PLUM; g.beginPath(); g.ellipse(0, 0, 27, 13, 0, 0, 6.29); g.fill();
          g.restore();
        }
      } else {
        for (const s of [-1, 1]) { g.fillStyle = PLUM; g.beginPath(); g.ellipse(cx + s * 50, SOLE - 12, 30, 14, 0, 0, 6.29); g.fill(); }
      }

      drawTorsoLayer();
      for (const a of frontArms) drawArdyArm(a.spec, a.prop, a.side);
      this.shY = sh;
    } else if (rig) {
      const useRigArms = Boolean(rig.isMoving || (rig.mode && rig.mode !== 'idle_stand'));
      const propForSide = (s) => {
        const explicit = s < 0 ? p.propL : p.propR;
        if (explicit && PROPS[explicit]) return (c2, x, y, sd) => PROPS[explicit](c2, x, y, sd, p);
        if (rig.mode === 'hold_phone_ear' && ((rig.legs?.[1]?.facingDir ?? 1) === s)) {
          return (c2, x, y, sd) => PROPS.phone(c2, x, y, sd, p);
        }
        return null;
      };
      const backRigArms = useRigArms ? (rig.arms || []).filter((a) => a.z < 0 && !(a.side < 0 ? p.noArmL : p.noArmR)) : [];
      const frontRigArms = useRigArms ? (rig.arms || []).filter((a) => a.z >= 0 && !(a.side < 0 ? p.noArmL : p.noArmR)) : [];

      for (const a of backRigArms) drawArticulatedArm(g, a, propForSide(a.side), { outline: PLUM, limbWidth: LIMB });

      if (!robe) {
        for (const leg of rig.legs || []) {
          drawArticulatedLeg(g, leg, { outline: PLUM, limbStyle: 'stick', limbWidth: LIMB, shoeColor: PLUM, whiteSole: false });
        }
      } else {
        for (const s of [-1, 1]) { g.fillStyle = PLUM; g.beginPath(); g.ellipse(cx + s * 50, SOLE - 12, 30, 14, 0, 0, 6.29); g.fill(); }
      }

      drawTorsoLayer();

      if (useRigArms) {
        for (const a of frontRigArms) drawArticulatedArm(g, a, propForSide(a.side), { outline: PLUM, limbWidth: LIMB });
      } else {
        const aL = p.armL || [12, 8], aR = p.armR || [12, 8];
        const hL = p.noArmL ? null : limb(g, cx - bw * 0.36, sh, aL[0], aL[1], 120, 112, LIMB, -1);
        const hR = p.noArmR ? null : limb(g, cx + bw * 0.36, sh, aR[0], aR[1], 120, 112, LIMB, 1);
        for (const [h, prop, s] of [[hL, p.propL, -1], [hR, p.propR, 1]]) {
          if (!h) continue;
          if (prop && PROPS[prop]) PROPS[prop](g, h[0], h[1], s, p);
          mitten(g, h[0], h[1], s);
        }
      }
      this.shY = sh;
    } else {
      if (!robe) {
        for (const s of [-1, 1]) {
          g.strokeStyle = PLUM; g.lineWidth = LIMB; g.lineCap = 'round';
          const fx = cx + s * 40;
          g.beginPath(); g.moveTo(cx + s * 36, bodyBot - 20); g.lineTo(fx, SOLE - 14); g.stroke();
          g.fillStyle = PLUM; g.beginPath(); g.ellipse(fx + s * 13, SOLE - 12, 27, 13, 0, 0, 6.29); g.fill();
        }
      } else {
        for (const s of [-1, 1]) { g.fillStyle = PLUM; g.beginPath(); g.ellipse(cx + s * 50, SOLE - 12, 30, 14, 0, 0, 6.29); g.fill(); }
      }

      drawTorsoLayer();

      const aL = p.armL || [12, 8], aR = p.armR || [12, 8];
      const hL = p.noArmL ? null : limb(g, cx - bw * 0.36, sh, aL[0], aL[1], 120, 112, LIMB, -1);
      const hR = p.noArmR ? null : limb(g, cx + bw * 0.36, sh, aR[0], aR[1], 120, 112, LIMB, 1);
      for (const [h, prop, s] of [[hL, p.propL, -1], [hR, p.propR, 1]]) {
        if (!h) continue;
        if (prop && PROPS[prop]) PROPS[prop](g, h[0], h[1], s, p);
        mitten(g, h[0], h[1], s);
      }
      this.shY = sh;
    }

    // Head
    const hxOff = ardy ? clamp(ardy.headShiftX || 0, -28, 28) : 0;
    const headLag = rig ? (rig.headLagDeg || 0) : 0;
    g.save(); g.translate(cx + hxOff, 200 + dyBob); g.rotate(((p.tilt || 0) + spineTiltDeg * 0.45 + headLag) * D2R);
    const effLook = ardy && ardy.lookYaw != null ? (p.look ?? 0) * 0.35 + ardy.lookYaw * 0.65 : (p.look || 0);
    const asym = clamp(effLook, -1, 1) * 0.08, hv = (this.hv ||= variation(L));
    const hb = { cx: 0, cy: 0, w: hw, h: hh }, hp = () => headPath(g, hw, hh, asym, hv);
    if (L.hat === 'hood') hat(g, L.hat, hw, hh, L, lit);
    if (L.hairStyle === 'long' || L.hairStyle === 'bun') drawHairBack(g, L.hairStyle, L.hairColor, hw, hh);
    under(g, hp, lit);
    shaded(g, hp, hb, '#ffffff', p.shade || L.shade || '#e6e1f4', { lit, blur: 15, push: 0.09, lift: 0.08, grow: 1.02 });
    rimLight(g, hp, hb, p.rim, lit);
    ink(g, hp);
    if (L.hairStyle && (!L.hat || L.hat === 'crown')) drawHair(g, L.hairStyle, L.hairColor, hw, hh);
    if (L.beard) beard(g, hw, hh, L, lit);
    if (L.hat && L.hat !== 'hood') hat(g, L.hat, hw, hh, L, lit);
    face(g, hw, hh, { ...p, look: effLook }, L);
    if (p.sweat) {
      g.globalAlpha = Math.min(1, p.sweat); g.fillStyle = '#9fd4ff'; g.strokeStyle = PLUM; g.lineWidth = 5;
      g.beginPath(); g.moveTo(hw * 0.44, -hh * 0.3); g.quadraticCurveTo(hw * 0.58, -hh * 0.08, hw * 0.47, -hh * 0.04);
      g.quadraticCurveTo(hw * 0.35, -hh * 0.08, hw * 0.44, -hh * 0.3); g.fill(); g.stroke(); g.globalAlpha = 1;
    }
    if (p.laughMarks) {
      g.strokeStyle = PLUM; g.lineWidth = 6; g.lineCap = 'round'; g.globalAlpha = p.laughMarks;
      for (const s of [-1, 1]) for (let k = 0; k < 3; k++) {
        const a = (-40 + k * 25) * D2R;
        g.beginPath(); g.moveTo(s * (hw * 0.62 + 6), -hh * 0.1 + Math.sin(a) * 60);
        g.lineTo(s * (hw * 0.62 + 36), -hh * 0.1 + Math.sin(a) * 80); g.stroke();
      }
      g.globalAlpha = 1;
    }
    g.restore();
    this.tex.needsUpdate = true;
  }
}

export class Arm3D {
  constructor(scene, toon) {
    this.toon = toon; const px = toon.px;
    this.mat = new THREE.MeshBasicMaterial({ color: PLUM });
    this.tube = new THREE.Mesh(new THREE.BufferGeometry(), this.mat); this.tube.layers.set(1); this.tube.frustumCulled = false;
    this.dot = new THREE.Mesh(new THREE.SphereGeometry(17 * px, 20, 14), this.mat); this.dot.layers.set(1);
    this.r = (LIMB / 2) * px; scene.add(this.tube); scene.add(this.dot); this.hide();
  }
  set(side, hand, { sag = 0.06, tint = [1, 1, 1] } = {}) {
    const a = this.toon.shoulder(side), mid = a.clone().lerp(hand, 0.5);
    mid.y -= sag; mid.x += side * sag * 0.8 * Math.cos(this.toon.mesh.rotation.y);
    this.tube.geometry.dispose();
    this.tube.geometry = new THREE.TubeGeometry(new THREE.QuadraticBezierCurve3(a, mid, hand), 14, this.r, 6, false);
    this.dot.position.copy(hand); this.mat.color.set(PLUM).multiply(new THREE.Color().setRGB(...tint));
    this.tube.visible = this.dot.visible = true;
  }
  hide() { this.tube.visible = this.dot.visible = false; }
}

export function visemeAt(words, t) {
  if (!Array.isArray(words) || !words.length || t < 0) {
    return { shape: 'wide_e', openK: 0.72 };
  }
  const w = words.find((item) => t >= (item.start ?? 0) - 0.02 && t <= (item.end ?? 0) + 0.02);
  if (!w || !w.word) return { shape: 'wide_e', openK: 0.68 };
  const letters = String(w.word).replace(/[^\p{L}]/gu, '').toLocaleLowerCase('tr-TR');
  if (!letters.length) return { shape: 'wide_e', openK: 0.68 };
  const dur = Math.max(0.06, (w.end ?? 0) - (w.start ?? 0));
  const u = Math.max(0, Math.min(0.999, (t - (w.start ?? 0)) / dur));
  const ch = letters[Math.min(letters.length - 1, Math.floor(u * letters.length))];
  if ('mbp'.includes(ch)) return { shape: 'closed', openK: 0.08 };
  if ('aâ'.includes(ch)) return { shape: 'open_a', openK: 1.0 };
  if ('oöuü'.includes(ch)) return { shape: 'round_o', openK: 0.85 };
  if ('eiısüşçctdnlr'.includes(ch)) return { shape: 'wide_e', openK: 0.78 };
  return { shape: 'narrow_f', openK: 0.48 };
}

export function flap(env, t, fps = 30, visemeOpenK = 0.85) {
  if (!env || !env.length || t < 0) return 0;
  const f = t * fps;
  const i0 = Math.max(0, Math.min(env.length - 1, Math.floor(f)));
  const i1 = Math.max(0, Math.min(env.length - 1, i0 + 1));
  const frac = f - Math.floor(f);
  const a = (env[i0] || 0) * (1 - frac) + (env[i1] || 0) * frac;
  if (a < 0.06) return 0;
  const jawPulse = 0.42 + 0.58 * visemeOpenK * (0.72 + 0.28 * Math.sin(t * 20.0));
  return Math.min(1, a * 1.32 * jawPulse);
}

export function blinkAt(t, seed = 1, swaps = [], fps = 30) {
  const shape = (f) => (f < 0 || f > 3 ? 0 : f === 0 || f === 3 ? 0.5 : 1);
  let v = 0;
  for (const ts of swaps) v = Math.max(v, shape(Math.round((t - ts) * fps) + 2));
  let s = seed * 7.31, start = 0.5 + (seed % 3) * 0.35;
  while (start < t + 0.2) {
    v = Math.max(v, shape(Math.floor((t - start) * fps + 1e-6)));
    s = (s * 9301 + 49297) % 233280;
    start += 0.9 + (s / 233280) * 1.5;
  }
  return v;
}
