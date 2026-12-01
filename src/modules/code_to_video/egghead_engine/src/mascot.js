// mascot.js — @CourtRat-style procedural channel mascot hosts + custom sprite host renderer
// Shares toon.js shading, PLUM ink outline, blinkAt, visemeAt, and Canvas -> Three.js Card pipeline.

import * as THREE from 'three';
import { evaluateRigState, drawArticulatedLeg, drawArticulatedArm } from './rig2d_kinematics.js';

export const MASCOT_SPECIES = [
  'lantern_cat',
  'court_mouse',
  'wise_owl',
  'clever_fox',
  'mystic_crow',
  'pocket_dragon',
  'clockwork_bot',
  'wise_uncle',
  'human_actor',
  'custom_sprite',
];

const clamp = (x, a, b) => Math.max(a, Math.min(b, x));

function shadeHex(hex, k) {
  const c = new THREE.Color(hex || '#d98842');
  c.multiplyScalar(k);
  return '#' + c.getHexString();
}

function drawMascotMouth(g, w, h, f, fx, fy, lw, PLUM, EXPR, turn, isBeak = false, defaultStyle = 'smile') {
  const E = EXPR[f.expr] || EXPR.neutral;
  const mx = fx + turn * w * 0.03;
  const my = fy + h * 0.24;
  const m = clamp(f.mouth || 0, 0, 1);
  const sg = turn < 0 ? -1 : 1;
  const vis = f.viseme || 'wide_e';
  const kind = E.mouth;

  g.strokeStyle = PLUM;
  g.lineWidth = lw * 0.88;
  g.lineCap = 'round';
  g.lineJoin = 'round';

  if (isBeak) {
    // Articulated upper + lower beak for wise_owl / mystic_crow synced to mouth & viseme
    const bw = w * (vis === 'wide_e' ? 0.135 : vis === 'round_o' ? 0.095 : 0.115);
    const open = (m > 0.08 && vis !== 'closed') ? (0.04 + m * (vis === 'open_a' ? 0.135 : vis === 'round_o' ? 0.11 : 0.08)) : 0.0;
    const upperH = w * 0.075;
    if (open > 0.01) {
      // Dark open throat + pink tongue inside beak
      g.fillStyle = '#5a1f2e';
      g.beginPath();
      g.moveTo(mx - bw * 0.82, my - w * 0.04);
      g.lineTo(mx + bw * 0.82, my - w * 0.04);
      g.quadraticCurveTo(mx, my + w * (0.02 + open), mx - bw * 0.82, my - w * 0.04);
      g.closePath();
      g.fill();
      if (m > 0.35) {
        g.fillStyle = '#e06a74';
        g.beginPath();
        g.ellipse(mx, my + w * (open * 0.35), bw * 0.42, w * Math.min(0.03, open * 0.38), 0, 0, 6.29);
        g.fill();
      }
      // Lower beak dropping down
      g.fillStyle = '#d48628';
      g.beginPath();
      g.moveTo(mx - bw * 0.78, my - w * 0.02);
      g.quadraticCurveTo(mx, my + w * (0.045 + open), mx + bw * 0.78, my - w * 0.02);
      g.closePath();
      g.fill();
      g.stroke();
    }
    // Upper beak triangle
    g.fillStyle = '#f2aa36';
    g.beginPath();
    g.moveTo(mx - bw, my - w * 0.065);
    g.quadraticCurveTo(mx, my - w * 0.105, mx + bw, my - w * 0.065);
    g.quadraticCurveTo(mx + bw * 0.35, my + upperH * 0.45, mx, my + upperH * 0.65);
    g.quadraticCurveTo(mx - bw * 0.35, my + upperH * 0.45, mx - bw, my - w * 0.065);
    g.closePath();
    g.fill();
    g.stroke();
    return;
  }

  const isTalking = m > 0.08 && vis !== 'closed';
  if (isTalking || kind === 'o') {
    const k = isTalking ? m : Math.max(0.75, m);
    const effVis = isTalking ? vis : 'round_o';
    const dMouth = (mw, mh, withTeeth, withTongue) => {
      const topY = my - mh * 0.28;
      const shp = () => {
        g.beginPath();
        g.moveTo(mx - mw, topY);
        g.quadraticCurveTo(mx, topY - w * 0.01, mx + mw, topY);
        g.quadraticCurveTo(mx + mw * 0.92, topY + mh, mx, topY + mh);
        g.quadraticCurveTo(mx - mw * 0.92, topY + mh, mx - mw, topY);
        g.closePath();
      };
      shp();
      g.fillStyle = '#5a1f2e';
      g.fill();
      g.save();
      shp();
      g.clip();
      if (withTeeth) {
        g.fillStyle = '#ffffff';
        g.fillRect(mx - mw, topY - w * 0.008, mw * 2, Math.max(w * 0.018, mh * 0.28));
      }
      if (withTongue) {
        g.fillStyle = '#e06a74';
        g.beginPath();
        g.ellipse(mx, topY + mh * 0.88, mw * 0.58, mh * 0.40, 0, 0, 6.29);
        g.fill();
      }
      g.restore();
      shp();
      g.stroke();
    };

    if (effVis === 'open_a') {
      dMouth(w * (0.074 + k * 0.026), w * (0.048 + k * 0.048), k > 0.26, k > 0.30);
    } else if (effVis === 'wide_e') {
      dMouth(w * (0.082 + k * 0.022), w * (0.026 + k * 0.024), k > 0.22, k > 0.55);
    } else if (effVis === 'narrow_f') {
      dMouth(w * (0.056 + k * 0.014), w * (0.018 + k * 0.016), k > 0.25, false);
    } else {
      g.fillStyle = '#5a1f2e';
      g.beginPath();
      g.ellipse(mx, my + w * 0.01, w * (0.036 + k * 0.018), w * (0.032 + k * 0.034), 0, 0, 6.29);
      g.fill();
      g.stroke();
      if (k > 0.52) {
        g.save();
        g.clip();
        g.fillStyle = '#e06a74';
        g.beginPath();
        g.ellipse(mx, my + w * (0.024 + k * 0.038), w * 0.036, w * 0.026, 0, 0, 6.29);
        g.fill();
        g.restore();
      }
    }
    return;
  }

  if (kind === 'grin') {
    const k = 0.52 + 0.45 * (f.expr === 'laugh' ? 0.5 : 0.3);
    const mw = w * 0.115;
    const mh = w * 0.105 * k;
    const shp = () => {
      g.beginPath();
      g.moveTo(mx - mw, my - w * 0.022);
      g.lineTo(mx + mw, my - w * 0.022);
      g.quadraticCurveTo(mx + mw * 0.92, my + mh, mx, my + mh);
      g.quadraticCurveTo(mx - mw * 0.92, my + mh, mx - mw, my - w * 0.022);
      g.closePath();
    };
    shp();
    g.fillStyle = '#5a1f2e';
    g.fill();
    g.save();
    shp();
    g.clip();
    g.fillStyle = '#ffffff';
    g.fillRect(mx - mw, my - w * 0.03, mw * 2, w * 0.044);
    g.restore();
    shp();
    g.stroke();
    return;
  }

  g.beginPath();
  if (kind === 'frown') {
    g.moveTo(mx - w * 0.048, my + w * 0.016);
    g.quadraticCurveTo(mx, my - w * 0.026, mx + w * 0.048, my + w * 0.016);
  } else if (kind === 'wavy') {
    g.moveTo(mx - w * 0.052, my);
    g.quadraticCurveTo(mx - w * 0.026, my - w * 0.024, mx, my);
    g.quadraticCurveTo(mx + w * 0.026, my + w * 0.024, mx + w * 0.052, my);
  } else if (kind === 'smirk') {
    g.moveTo(mx - sg * w * 0.03, my + w * 0.008);
    g.quadraticCurveTo(mx + sg * w * 0.034, my + w * 0.04, mx + sg * w * 0.072, my - w * 0.02);
  } else if (defaultStyle === 'cat_w') {
    g.moveTo(mx - w * 0.052, my - w * 0.006);
    g.quadraticCurveTo(mx - w * 0.026, my + w * 0.028, mx, my - w * 0.004);
    g.quadraticCurveTo(mx + w * 0.026, my + w * 0.028, mx + w * 0.052, my - w * 0.006);
  } else {
    g.moveTo(mx - w * 0.054, my - w * 0.006);
    g.quadraticCurveTo(mx, my + w * 0.042, mx + w * 0.054, my - w * 0.006);
  }
  g.stroke();
}

function drawEyewear(g, eyewear, fx, ey, w, PLUM) {
  if (!eyewear || eyewear === 'none') return;
  const gxL = fx - w * 0.142;
  const gxR = fx + w * 0.142;
  const r = w * 0.108;

  if (eyewear === 'monocle') {
    const mx = gxR;
    const my = ey - w * 0.012;
    g.save();
    // Soft translucent glass tint
    g.fillStyle = 'rgba(220, 244, 255, 0.22)';
    g.beginPath();
    g.arc(mx, my, r, 0, 6.29);
    g.fill();
    // Gold monocle rim + dark outer ink
    g.strokeStyle = PLUM;
    g.lineWidth = 9;
    g.beginPath();
    g.arc(mx, my, r, 0, 6.29);
    g.stroke();
    g.strokeStyle = '#eab308';
    g.lineWidth = 5;
    g.beginPath();
    g.arc(mx, my, r, 0, 6.29);
    g.stroke();
    // Subtle specular glint
    g.strokeStyle = 'rgba(255,255,255,0.68)';
    g.lineWidth = 3.5;
    g.beginPath();
    g.arc(mx, my, r * 0.68, -Math.PI * 0.85, -Math.PI * 0.45);
    g.stroke();
    // Gold chain hanging gracefully from outer rim
    g.strokeStyle = '#eab308';
    g.lineWidth = 3.8;
    g.beginPath();
    g.moveTo(mx + r * 0.92, my + r * 0.35);
    g.quadraticCurveTo(mx + r * 1.12, my + r * 1.55, mx + r * 0.32, my + r * 2.55);
    g.stroke();
    g.restore();
    return;
  }

  if (eyewear === 'vintage_tinted') {
    const rw = w * 0.122;
    const rh = w * 0.088;
    g.save();
    for (const mx of [gxL, gxR]) {
      const my = ey - w * 0.008;
      // Smoked warm amber-brown retro lens (eyes/blinks still readable inside)
      g.fillStyle = 'rgba(42, 24, 12, 0.44)';
      g.beginPath();
      g.roundRect(mx - rw, my - rh, rw * 2, rh * 2, 16);
      g.fill();
      // Subtle diagonal glass highlight
      g.strokeStyle = 'rgba(255, 244, 214, 0.34)';
      g.lineWidth = 3.2;
      g.beginPath();
      g.moveTo(mx - rw * 0.62, my + rh * 0.35);
      g.lineTo(mx - rw * 0.12, my - rh * 0.58);
      g.stroke();
      // Outer dark ink + warm gold retro frame
      g.strokeStyle = PLUM;
      g.lineWidth = 7.5;
      g.beginPath();
      g.roundRect(mx - rw, my - rh, rw * 2, rh * 2, 16);
      g.stroke();
      g.strokeStyle = '#d9a441';
      g.lineWidth = 4.2;
      g.beginPath();
      g.roundRect(mx - rw, my - rh, rw * 2, rh * 2, 16);
      g.stroke();
    }
    // Classic double bridge & temple arms
    const by = ey - w * 0.008;
    g.strokeStyle = PLUM;
    g.lineWidth = 5.5;
    g.beginPath();
    g.moveTo(gxL + rw, by - 8);
    g.lineTo(gxR - rw, by - 8);
    g.moveTo(gxL + rw, by - 1);
    g.lineTo(gxR - rw, by - 1);
    g.moveTo(gxL - rw, by - 4);
    g.lineTo(gxL - rw * 1.42, by - 9);
    g.moveTo(gxR + rw, by - 4);
    g.lineTo(gxR + rw * 1.42, by - 9);
    g.stroke();
    g.strokeStyle = '#d9a441';
    g.lineWidth = 2.8;
    g.beginPath();
    g.moveTo(gxL + rw, by - 8);
    g.lineTo(gxR - rw, by - 8);
    g.moveTo(gxL + rw, by - 1);
    g.lineTo(gxR - rw, by - 1);
    g.stroke();
    g.restore();
    return;
  }

  // Round gold/dark glasses
  g.save();
  g.strokeStyle = PLUM;
  g.lineWidth = 6.5;
  g.beginPath();
  g.arc(gxL, ey - 2, r, 0, 6.29);
  g.stroke();
  g.beginPath();
  g.arc(gxR, ey - 2, r, 0, 6.29);
  g.stroke();
  g.beginPath();
  g.moveTo(gxL + r, ey - 2);
  g.lineTo(gxR - r, ey - 2);
  g.stroke();
  g.restore();
}

function drawMascotFaceFeatures(g, w, h, f, L, H) {
  const { PLUM, EXPR } = H;
  const E = EXPR[f.expr] || EXPR.neutral;
  const turn = clamp(f.look || 0, -1, 1);
  const tv = clamp(f.lookY || 0, -1, 1);
  const fx = turn * w * 0.095;
  const fy = tv * h * 0.04;
  const gx = (f.gazeX ?? turn) * w * 0.014;
  const gy = (f.gazeY ?? tv) * w * 0.012;
  const lw = w * 0.036;
  const ey = fy - h * 0.085;
  const bk = f.blink || 0;
  const shut = bk > 0.75;
  const half = bk > 0.25 && !shut;

  g.lineCap = 'round';
  g.lineJoin = 'round';

  const sp = L.species || 'lantern_cat';
  const isUncle = sp === 'wise_uncle';

  // Eyes & expressive brows
  for (const s of [-1, 1]) {
    const far = Math.max(0, s * turn);
    const q = 1 - 0.18 * far;
    const x = fx + s * w * (0.142 - 0.018 * far);
    const up = E.browUp && s === (turn < 0 ? -1 : 1) ? 1 : 0;
    const by = fy + h * (E.by - 0.06 * up) + (f.brow || 0) * h * -0.04;
    const bl = w * (isUncle ? 0.094 : 0.084) * q;
    const bt = E.bt * (up ? -0.5 : 1);
    const xi = x - s * bl;
    const xo = x + s * bl;
    const yi = by + bt * bl * 1.1;
    const yo = by - bt * bl * 0.5;
    const cxm = (xi + xo) / 2;
    const cym = (yi + yo) / 2 - w * 0.022 * (E.bc + up * 0.8);

    g.strokeStyle = isUncle ? '#454a56' : PLUM;
    g.fillStyle = PLUM;
    g.lineWidth = isUncle ? lw * 1.16 : lw * 0.92;
    g.beginPath();
    g.moveTo(xi, yi);
    g.quadraticCurveTo(cxm, cym, xo, yo);
    g.stroke();
    if (isUncle) {
      g.strokeStyle = '#d4d8e2';
      g.lineWidth = lw * 0.34;
      g.beginPath();
      g.moveTo(xi, yi - 3.5);
      g.quadraticCurveTo(cxm, cym - 3.5, xo, yo - 3.5);
      g.stroke();
    }

    if (shut || E.eye === 'lid') {
      const lid = clamp((E.lid == null ? (isUncle ? 0.32 : 0.24) : E.lid) + (f.lid || 0) + (half ? 0.38 : 0), 0, 0.95);
      const rx = w * 0.062 * q;
      const ry = w * (0.118 - 0.095 * lid);
      const hl = w * 0.082 * q;
      g.save();
      g.translate(x, ey - w * 0.026);
      g.rotate(-s * (E.lt || 0));
      if (shut) {
        g.lineWidth = lw;
        g.beginPath();
        g.moveTo(-hl, w * 0.028);
        g.quadraticCurveTo(0, w * 0.05, hl, w * 0.028);
        g.stroke();
      } else {
        g.save();
        g.beginPath();
        g.rect(-rx * 3, 0, rx * 6, ry * 3);
        g.clip();
        g.beginPath();
        g.ellipse(gx * q * 1.4, gy * 0.5, rx, ry, 0, 0, 6.29);
        g.fill();
        g.restore();
        g.lineWidth = lw;
        g.beginPath();
        g.moveTo(-hl, 0);
        g.lineTo(hl, 0);
        g.stroke();
      }
      g.restore();
    } else if (E.eye === 'round') {
      const r = w * E.r * (1 - 0.1 * far);
      const xr = fx + s * r * 0.98 + turn * w * 0.01;
      g.fillStyle = '#ffffff';
      g.lineWidth = lw * 0.8;
      g.beginPath();
      g.arc(xr, ey, r, 0, 6.29);
      g.fill();
      g.stroke();
      g.fillStyle = PLUM;
      g.beginPath();
      g.arc(xr + gx * 1.8, ey + gy * 1.8 + w * 0.004, w * 0.028, 0, 6.29);
      g.fill();
    } else if (E.eye === 'arc') {
      g.lineWidth = lw;
      g.beginPath();
      g.moveTo(x - w * 0.058 * q, ey + w * 0.014);
      g.quadraticCurveTo(x, ey - w * 0.065, x + w * 0.058 * q, ey + w * 0.014);
      g.stroke();
    } else if (isUncle) {
      // Authoritative heavy-lidded Ramiz Dayi gaze by default
      const rx = w * 0.054 * q;
      const ry = w * 0.068;
      g.fillStyle = PLUM;
      g.save();
      g.beginPath();
      g.rect(x - rx * 1.5, ey - ry * 0.58, rx * 3, ry * 2.2);
      g.clip();
      g.beginPath();
      g.ellipse(x + gx, ey + gy, rx, ry, 0, 0, 6.29);
      g.fill();
      g.restore();
      g.strokeStyle = PLUM;
      g.lineWidth = lw * 0.72;
      g.beginPath();
      g.moveTo(x - rx * 1.15, ey - ry * 0.52);
      g.lineTo(x + rx * 1.15, ey - ry * 0.52);
      g.stroke();
    } else {
      g.beginPath();
      g.ellipse(x + gx, ey + gy, w * 0.044 * q, w * 0.070, 0, 0, 6.29);
      g.fill();
    }

    if (isUncle) {
      g.strokeStyle = 'rgba(130, 86, 62, 0.55)';
      g.lineWidth = 3;
      g.beginPath();
      g.moveTo(x - w * 0.05 * q, ey + h * 0.078);
      g.quadraticCurveTo(x, ey + h * 0.095, x + w * 0.05 * q, ey + h * 0.078);
      g.stroke();
    }
  }

  // Eyelashes for feminine characters & tear rims when crying
  if (sp === 'human_actor' && L.eyelashes && !shut) {
    g.strokeStyle = PLUM;
    g.lineWidth = 4.2;
    for (const s of [-1, 1]) {
      const lx = fx + s * w * (0.142 - 0.02 * Math.max(0, s * turn));
      g.beginPath();
      g.moveTo(lx + s * w * 0.055, ey - w * 0.025);
      g.lineTo(lx + s * w * 0.092, ey - w * 0.055);
      g.moveTo(lx + s * w * 0.042, ey - w * 0.042);
      g.lineTo(lx + s * w * 0.072, ey - w * 0.076);
      g.stroke();
    }
  }

  if (f.tears && f.tears > 0.05) {
    const tSec = Number(f.t || 0);
    const tearA = clamp(Number(f.tears), 0, 1);
    g.save();
    for (const s of [-1, 1]) {
      const far = Math.max(0, s * turn);
      const tx = fx + s * w * (0.142 - 0.018 * far);
      const ty = ey + w * 0.042;
      // Glistening watery rim under eye
      g.strokeStyle = `rgba(186, 230, 253, ${0.85 * tearA})`;
      g.lineWidth = 6.5;
      g.beginPath();
      g.moveTo(tx - w * 0.055, ty);
      g.quadraticCurveTo(tx, ty + w * 0.022, tx + w * 0.055, ty);
      g.stroke();
      // Vertical tear streak down cheek + falling animated droplet
      const dropY = ty + h * 0.03 + ((tSec * 120 + (s > 0 ? 45 : 0)) % (h * 0.22));
      g.fillStyle = `rgba(125, 211, 252, ${0.88 * tearA})`;
      g.strokeStyle = PLUM;
      g.lineWidth = 3.2;
      g.beginPath();
      g.moveTo(tx + s * 4, ty + 4);
      g.quadraticCurveTo(tx + s * 11, ty + h * 0.11, tx + s * 3, ty + h * 0.16);
      g.quadraticCurveTo(tx - s * 8, ty + h * 0.11, tx + s * 4, ty + 4);
      g.fill();
      g.beginPath();
      g.ellipse(tx, dropY, 7.5, 11.5, 0, 0, 6.29);
      g.fill();
      g.stroke();
    }
    g.restore();
  }

  if (f.blush && f.blush > 0.05) {
    const ba = clamp(Number(f.blush), 0, 1) * 0.45;
    g.save();
    for (const s of [-1, 1]) {
      const bx = fx + s * w * 0.23;
      const by = fy + h * 0.11;
      g.fillStyle = `rgba(244, 114, 142, ${ba})`;
      g.beginPath();
      g.ellipse(bx, by, w * 0.088, h * 0.046, s * -0.15, 0, 6.29);
      g.fill();
    }
    g.restore();
  }

  const mx = fx + turn * w * 0.03;

  // Nose & whiskers for mammals OR human nose/folds for wise_uncle / human_actor
  if (sp === 'lantern_cat' || sp === 'court_mouse' || sp === 'clever_fox' || sp === 'pocket_dragon') {
    const ny = fy + h * 0.055;
    if (sp === 'pocket_dragon') {
      // Twin dragon nostrils
      g.fillStyle = PLUM;
      g.beginPath();
      g.ellipse(mx - w * 0.042, ny, 5.5, 4.2, -0.3, 0, 6.29);
      g.ellipse(mx + w * 0.042, ny, 5.5, 4.2, 0.3, 0, 6.29);
      g.fill();
    } else {
      // Pink rounded cat/mouse/fox nose (matching @CourtRat!)
      g.fillStyle = sp === 'clever_fox' ? '#241826' : '#f27894';
      g.strokeStyle = PLUM;
      g.lineWidth = 4.5;
      g.beginPath();
      g.ellipse(mx, ny, w * 0.052, h * 0.036, 0, 0, 6.29);
      g.fill();
      g.stroke();
      // Subtle nose shine
      g.fillStyle = 'rgba(255,255,255,0.45)';
      g.beginPath();
      g.ellipse(mx - w * 0.014, ny - h * 0.01, w * 0.016, h * 0.009, 0, 0, 6.29);
      g.fill();
    }

    if (sp === 'lantern_cat' || sp === 'court_mouse' || sp === 'clever_fox') {
      g.strokeStyle = PLUM;
      g.lineWidth = 3.2;
      for (const s of [-1, 1]) {
        for (const [dy, tilt] of [[-11, -0.14], [0, 0.02], [11, 0.16]]) {
          g.beginPath();
          g.moveTo(mx + s * w * 0.11, ny + 8 + dy * 0.55);
          g.lineTo(mx + s * w * 0.34, ny + 8 + dy * 1.15 + tilt * 12);
          g.stroke();
        }
      }
    }
  } else if (isUncle || sp === 'human_actor') {
    const ny = fy + h * 0.045;
    const nx = fx + turn * w * 0.055;
    g.fillStyle = shadeHex(L.furColor || '#efc3a0', 0.87);
    g.beginPath();
    g.ellipse(nx, ny + h * 0.012, w * (isUncle ? 0.052 : 0.038), h * (isUncle ? 0.038 : 0.028), 0, 0, 6.29);
    g.fill();
    g.strokeStyle = PLUM;
    g.lineWidth = isUncle ? 4.4 : 3.8;
    g.beginPath();
    g.moveTo(nx - turn * w * 0.01, ny - h * 0.068);
    g.quadraticCurveTo(nx + w * (isUncle ? 0.046 : 0.034) * (turn >= 0 ? 1 : -1), ny + h * 0.01, nx + w * 0.028, ny + h * 0.038);
    g.quadraticCurveTo(nx, ny + h * 0.050, nx - w * 0.028, ny + h * 0.038);
    g.stroke();
    if (isUncle) {
      // Soft character smile/dignity lines flanking cheeks
      g.strokeStyle = 'rgba(130, 86, 62, 0.45)';
      g.lineWidth = 3.2;
      for (const s of [-1, 1]) {
        g.beginPath();
        g.moveTo(mx + s * w * 0.125, ny + h * 0.06);
        g.quadraticCurveTo(mx + s * w * 0.185, ny + h * 0.15, mx + s * w * 0.165, ny + h * 0.24);
        g.stroke();
      }
    }
  }

  const isBird = sp === 'wise_owl' || sp === 'mystic_crow';
  const defMouth = (sp === 'lantern_cat' || sp === 'clever_fox') ? 'cat_w' : 'smile';
  drawEyewear(g, L.eyewear, fx, ey, w, PLUM);

  if (isUncle) {
    // Draw animated mouth slightly below mustache arch so vowels never clip
    drawMascotMouth(g, w, h, f, fx, fy + h * 0.036, lw, PLUM, EXPR, turn, false, 'smile');
    // Iconic curved salt-and-pepper Ramiz Dayı mustache framing upper lip
    const mushY = fy + h * 0.172;
    const mushW = w * 0.238;
    const mushH = w * 0.088;
    const mp = () => {
      g.beginPath();
      g.moveTo(mx, mushY - mushH * 0.42);
      g.bezierCurveTo(mx + mushW * 0.48, mushY - mushH * 0.54, mx + mushW * 0.98, mushY - mushH * 0.08, mx + mushW, mushY + mushH * 0.78);
      g.quadraticCurveTo(mx + mushW * 0.54, mushY + mushH * 0.42, mx, mushY + mushH * 0.14);
      g.quadraticCurveTo(mx - mushW * 0.54, mushY + mushH * 0.42, mx - mushW, mushY + mushH * 0.78);
      g.bezierCurveTo(mx - mushW * 0.98, mushY - mushH * 0.08, mx - mushW * 0.48, mushY - mushH * 0.54, mx, mushY - mushH * 0.42);
      g.closePath();
    };
    g.save();
    mp();
    g.fillStyle = '#404550';
    g.fill();
    g.clip();
    g.strokeStyle = 'rgba(218, 224, 234, 0.55)';
    g.lineWidth = 3.2;
    for (const s of [-1, 1]) {
      g.beginPath();
      g.moveTo(mx + s * 6, mushY - mushH * 0.16);
      g.quadraticCurveTo(mx + s * mushW * 0.52, mushY - mushH * 0.12, mx + s * mushW * 0.85, mushY + mushH * 0.42);
      g.stroke();
    }
    g.restore();
    g.strokeStyle = PLUM;
    g.lineWidth = 5;
    mp();
    g.stroke();
  } else {
    drawMascotMouth(g, w, h, f, fx, fy, lw, PLUM, EXPR, turn, isBird, defMouth);
  }
}

function drawBackTailAndWings(g, sp, L, cx, bodyTop, bodyBot, bw, p, H) {
  const { PLUM, shaded, ink, shade } = H;
  const t = Number(p.t || 0);
  const fur = L.furColor || '#d98842';
  const furDark = shadeHex(fur, 0.72);
  const mouthLift = (p.mouth || 0) * 0.35;

  if (sp === 'lantern_cat' || sp === 'court_mouse' || sp === 'clever_fox' || sp === 'pocket_dragon') {
    const dir = p.flip ? 1 : -1;
    const wag = Math.sin(t * 2.8 + mouthLift * 3.0) * 22;
    const tailColor = sp === 'court_mouse' ? '#f295a8' : fur;
    g.save();
    g.lineCap = 'round';
    g.lineJoin = 'round';
    const x0 = cx - dir * bw * 0.28;
    const y0 = bodyBot - 48;
    const x1 = x0 - dir * 115;
    const y1 = y0 - 20 + wag * 0.4;
    const x2 = x0 - dir * 165;
    const y2 = y0 - 155 + wag;

    const tailW = sp === 'clever_fox' ? 42 : sp === 'court_mouse' ? 14 : 26;
    g.strokeStyle = PLUM;
    g.lineWidth = tailW + 14;
    g.beginPath();
    g.moveTo(x0, y0);
    g.bezierCurveTo(x1, y1, x2 - dir * 18, y2 + 45, x2, y2);
    g.stroke();

    g.strokeStyle = tailColor;
    g.lineWidth = tailW;
    g.beginPath();
    g.moveTo(x0, y0);
    g.bezierCurveTo(x1, y1, x2 - dir * 18, y2 + 45, x2, y2);
    g.stroke();

    if (sp === 'clever_fox') {
      // Fluffy cream fox tail tip
      g.fillStyle = L.bellyColor || '#fff7eb';
      g.strokeStyle = PLUM;
      g.lineWidth = 7;
      g.beginPath();
      g.arc(x2, y2, 24, 0, 6.29);
      g.fill();
      g.stroke();
    }
    g.restore();
  }

  if (sp === 'pocket_dragon') {
    const flapWing = Math.sin(t * 4.5 + mouthLift * 4) * 14;
    const wingCol = shade(L.cloth || '#2b5876', 1.15);
    for (const s of [-1, 1]) {
      const wp = () => {
        g.beginPath();
        g.moveTo(cx + s * bw * 0.25, bodyTop + 95);
        g.quadraticCurveTo(cx + s * (bw * 0.95), bodyTop - 10 + flapWing, cx + s * (bw * 1.12), bodyTop + 125 + flapWing);
        g.quadraticCurveTo(cx + s * (bw * 0.65), bodyTop + 175, cx + s * bw * 0.25, bodyTop + 195);
        g.closePath();
      };
      shaded(g, wp, { cx: cx + s * bw * 0.65, cy: bodyTop + 90, w: bw, h: 200 }, wingCol, shadeHex(wingCol, 0.72), { lit: p.lit ?? -1 });
      ink(g, wp);
    }
  }
}

function drawBackEarsAndHorns(g, sp, L, hw, hh, p, H) {
  const { PLUM, shaded, ink, OUT } = H;
  const t = Number(p.t || 0);
  const fur = L.furColor || '#d98842';
  const furDark = shadeHex(fur, 0.74);
  const lit = p.lit ?? -1;

  if (sp === 'lantern_cat' || sp === 'clever_fox') {
    const earH = sp === 'clever_fox' ? hh * 0.94 : hh * 0.84;
    for (const s of [-1, 1]) {
      const twitch = s === 1 ? Math.sin(t * 2.1) * 0.04 : 0;
      g.save();
      g.translate(s * hw * 0.31, -hh * 0.34);
      g.rotate(s * 0.22 + twitch);
      const ep = () => {
        g.beginPath();
        g.moveTo(-hw * 0.16, hh * 0.05);
        g.quadraticCurveTo(-hw * 0.06, -earH * 0.45, 0, -earH * 0.56);
        g.quadraticCurveTo(hw * 0.08, -earH * 0.45, hw * 0.17, hh * 0.05);
        g.closePath();
      };
      shaded(g, ep, { cx: 0, cy: -earH * 0.25, w: hw * 0.34, h: earH * 0.65 }, fur, furDark, { lit });
      ink(g, ep);
      g.fillStyle = sp === 'clever_fox' ? '#f8efe2' : '#f49bb0';
      g.beginPath();
      g.moveTo(-hw * 0.09, 0);
      g.quadraticCurveTo(0, -earH * 0.38, hw * 0.09, 0);
      g.closePath();
      g.fill();
      g.restore();
    }
  } else if (sp === 'court_mouse') {
    for (const s of [-1, 1]) {
      const ex = s * hw * 0.39;
      const ey = -hh * 0.41;
      const er = hw * 0.23;
      const ep = () => {
        g.beginPath();
        g.arc(ex, ey, er, 0, 6.29);
      };
      shaded(g, ep, { cx: ex, cy: ey, w: er * 2, h: er * 2 }, fur, furDark, { lit });
      g.strokeStyle = PLUM;
      g.lineWidth = OUT - 1;
      ep();
      g.stroke();
      g.fillStyle = '#f295a8';
      g.beginPath();
      g.arc(ex, ey, er * 0.64, 0, 6.29);
      g.fill();
    }
  } else if (sp === 'wise_owl') {
    for (const s of [-1, 1]) {
      g.fillStyle = furDark;
      g.strokeStyle = PLUM;
      g.lineWidth = OUT - 2;
      g.beginPath();
      g.moveTo(s * hw * 0.22, -hh * 0.38);
      g.lineTo(s * hw * 0.46, -hh * 0.68);
      g.lineTo(s * hw * 0.40, -hh * 0.26);
      g.closePath();
      g.fill();
      g.stroke();
    }
  } else if (sp === 'pocket_dragon') {
    for (const s of [-1, 1]) {
      g.fillStyle = L.accent || '#f5c242';
      g.strokeStyle = PLUM;
      g.lineWidth = OUT - 2;
      g.beginPath();
      g.moveTo(s * hw * 0.20, -hh * 0.38);
      g.quadraticCurveTo(s * hw * 0.34, -hh * 0.72, s * hw * 0.42, -hh * 0.78);
      g.quadraticCurveTo(s * hw * 0.38, -hh * 0.50, s * hw * 0.32, -hh * 0.32);
      g.closePath();
      g.fill();
      g.stroke();
    }
  } else if (sp === 'clockwork_bot') {
    const glow = Math.sin(t * 4.2) > -0.2 ? '#60f0ff' : '#38bdf8';
    g.strokeStyle = PLUM;
    g.lineWidth = 10;
    g.beginPath();
    g.moveTo(0, -hh * 0.46);
    g.lineTo(0, -hh * 0.76);
    g.stroke();
    g.fillStyle = glow;
    g.beginPath();
    g.arc(0, -hh * 0.80, 18, 0, 6.29);
    g.fill();
    g.stroke();
  }
}

function drawWiseUncleMascot(g, L, p, H) {
  const { CW, SOLE, OUT, PLUM, PROPS, shaded, rimLight, under, ink, limb, shade } = H;
  const cx = CW / 2;
  const lit = p.lit ?? -1;
  const hw = L.headW || 286;
  const hh = L.headH || 256;
  const bwBase = L.bodyW || 226;
  const rig = (p.rigState || p.rigParams)
    ? (p.rigState || evaluateRigState({
        ...p.rigParams,
        t: Number(p.t || 0),
        dims: {
          cx,
          hipY: 654,
          soleY: SOLE - 14,
          shoulderY: 354,
          shoulderHalfW: bwBase * 0.41,
          hipSpread: 44,
          upperArmLen: 116,
          foreArmLen: 108,
          headY: 198,
        },
      }))
    : null;
  const dyBob = rig ? rig.pelvisBobY : 0;
  const bodyTop = 304 + dyBob;
  const bodyBot = 678 + dyBob;
  const profileK = rig ? clamp(rig.profileK || 0, 0, 1) * 0.22 : 0;
  const bw = bwBase * (1 - profileK * 0.2);

  const skin = L.furColor || '#d9a984';
  const shirt = L.bellyColor || '#f4ede1';
  const coat = L.cloth || '#1c1b22';
  const scarf = L.trim || '#9b2226';
  const turn = clamp(p.look || 0, -1, 1);

  const useRigArmsUncle = Boolean(rig && (rig.isMoving || (rig.mode && rig.mode !== 'idle_stand')));
  const unclePropFn = (s) => {
    const explicit = s < 0 ? p.propL : p.propR;
    if (explicit && PROPS[explicit]) return (c2, x, y, sd) => PROPS[explicit](c2, x, y, sd, p);
    if (rig && rig.mode === 'hold_phone_ear' && ((rig.legs?.[1]?.facingDir ?? 1) === s)) {
      return (c2, x, y, sd) => PROPS.phone(c2, x, y, sd, p);
    }
    return null;
  };
  if (useRigArmsUncle) {
    for (const a of (rig.arms || []).filter((ar) => ar.z < 0 && !(ar.side < 0 ? p.noArmL : p.noArmR))) {
      drawArticulatedArm(g, a, unclePropFn(a.side), { outline: PLUM, handColor: skin, limbWidth: 15, handR: 16 });
    }
  }

  // 1. Tailored charcoal trousers & polished dark Oxford shoes
  if (rig) {
    for (const leg of rig.legs || []) {
      drawArticulatedLeg(g, leg, {
        outline: PLUM,
        limbStyle: 'trousers',
        pantsColor: shadeHex(coat, 1.15),
        shoeColor: '#18151d',
        limbWidth: 22,
        innerWidth: 11,
        shoeRx: 28,
        shoeRy: 13,
        whiteSole: false,
      });
    }
  } else {
    for (const s of [-1, 1]) {
      const fx = cx + s * 48;
      g.strokeStyle = PLUM;
      g.lineWidth = 22;
      g.lineCap = 'round';
      g.beginPath();
      g.moveTo(cx + s * 42, bodyBot - 24);
      g.lineTo(fx, SOLE - 14);
      g.stroke();
      g.strokeStyle = shadeHex(coat, 1.15);
      g.lineWidth = 11;
      g.stroke();
      g.fillStyle = '#18151d';
      g.strokeStyle = PLUM;
      g.lineWidth = 6;
      g.beginPath();
      g.ellipse(fx + s * 12, SOLE - 12, 28, 13, 0, 0, 6.29);
      g.fill();
      g.stroke();
    }
  }

  // 2. Authoritative double-breasted coat torso
  const bodyPath = () => {
    g.beginPath();
    g.moveTo(cx - bw * 0.42, bodyTop + 14);
    g.quadraticCurveTo(cx, bodyTop - 12, cx + bw * 0.42, bodyTop + 14);
    g.bezierCurveTo(cx + bw * 0.58, bodyTop + 120, cx + bw * 0.55, bodyBot - 52, cx + bw * 0.45, bodyBot - 8);
    g.quadraticCurveTo(cx, bodyBot + 14, cx - bw * 0.45, bodyBot - 8);
    g.bezierCurveTo(cx - bw * 0.55, bodyBot - 52, cx - bw * 0.58, bodyTop + 120, cx - bw * 0.42, bodyTop + 14);
    g.closePath();
  };
  const bb = { cx, cy: (bodyTop + bodyBot) / 2, w: bw * 1.16, h: bodyBot - bodyTop };
  under(g, bodyPath, lit, 0.85);
  shaded(g, bodyPath, bb, coat, shade(coat, 0.55), { lit, blur: 18, push: 0.18, lift: 0.1 });

  g.save();
  bodyPath();
  g.clip();
  // Crisp ivory open-collar shirt V-neck
  g.fillStyle = shirt;
  g.strokeStyle = PLUM;
  g.lineWidth = 5;
  g.beginPath();
  g.moveTo(cx - 48, bodyTop - 4);
  g.lineTo(cx + 48, bodyTop - 4);
  g.lineTo(cx, bodyTop + 154);
  g.closePath();
  g.fill();
  g.stroke();

  // Burgundy silk fular / scarf tucked inside collar
  g.fillStyle = scarf;
  g.beginPath();
  g.moveTo(cx - 34, bodyTop + 2);
  g.quadraticCurveTo(cx, bodyTop + 14, cx + 34, bodyTop + 2);
  g.lineTo(cx + 18, bodyTop + 128);
  g.lineTo(cx, bodyTop + 152);
  g.lineTo(cx - 18, bodyTop + 128);
  g.closePath();
  g.fill();
  g.strokeStyle = '#d9a441';
  g.lineWidth = 3;
  g.beginPath();
  g.moveTo(cx - 10, bodyTop + 34);
  g.quadraticCurveTo(cx, bodyTop + 56, cx + 10, bodyTop + 34);
  g.stroke();

  // Tailored notched coat lapels (crisp charcoal contrast)
  const lapelCol = '#2d2c38';
  for (const s of [-1, 1]) {
    g.fillStyle = lapelCol;
    g.strokeStyle = PLUM;
    g.lineWidth = 5;
    g.beginPath();
    g.moveTo(cx + s * 46, bodyTop - 4);
    g.lineTo(cx + s * 86, bodyTop + 54);
    g.lineTo(cx + s * 64, bodyTop + 72);
    g.lineTo(cx + s * 78, bodyTop + 88);
    g.lineTo(cx + s * 6, bodyTop + 168);
    g.closePath();
    g.fill();
    g.stroke();
  }

  // Folded burgundy breast pocket square
  g.fillStyle = scarf;
  g.strokeStyle = PLUM;
  g.lineWidth = 4;
  g.beginPath();
  g.moveTo(cx + 38, bodyTop + 148);
  g.lineTo(cx + 52, bodyTop + 124);
  g.lineTo(cx + 68, bodyTop + 132);
  g.lineTo(cx + 78, bodyTop + 148);
  g.closePath();
  g.fill();
  g.stroke();

  // Antique brass double-breasted buttons
  g.fillStyle = '#d9a441';
  g.strokeStyle = PLUM;
  g.lineWidth = 4;
  for (const rowY of [bodyTop + 196, bodyTop + 258]) {
    for (const s of [-1, 1]) {
      g.beginPath();
      g.arc(cx + s * 28, rowY, 8.5, 0, 6.29);
      g.fill();
      g.stroke();
    }
  }
  g.restore();

  rimLight(g, bodyPath, bb, p.rim, lit);
  ink(g, bodyPath);

  // 3. Articulated arms, warm olive skin hands, and props (tespih / tea_glass)
  const sh = bodyTop + 50;
  if (useRigArmsUncle) {
    for (const a of (rig.arms || []).filter((ar) => ar.z >= 0 && !(ar.side < 0 ? p.noArmL : p.noArmR))) {
      drawArticulatedArm(g, a, unclePropFn(a.side), { outline: PLUM, handColor: skin, limbWidth: 15, handR: 16 });
    }
  } else {
    const aL = p.armL || [18, 12];
    const aR = p.armR || [24, 18];
    const hL = p.noArmL ? null : limb(g, cx - bw * 0.41, sh, aL[0], aL[1], 116, 108, 15, -1);
    const hR = p.noArmR ? null : limb(g, cx + bw * 0.41, sh, aR[0], aR[1], 116, 108, 15, 1);
    for (const [hPt, prop, s] of [[hL, p.propL, -1], [hR, p.propR, 1]]) {
      if (!hPt) continue;
      if (prop && PROPS[prop]) PROPS[prop](g, hPt[0], hPt[1], s, p);
      g.fillStyle = skin;
      g.strokeStyle = PLUM;
      g.lineWidth = 5.5;
      g.beginPath();
      g.arc(hPt[0], hPt[1], 16, 0, 6.29);
      g.fill();
      g.stroke();
    }
  }

  // 4. Head, human ears, slicked-back silver hair, subtle jaw stubble & wise features
  g.save();
  g.translate(cx, 198 + dyBob);
  g.rotate(((p.tilt || 0) + (rig ? (rig.leanDeg * 0.45 + rig.headLagDeg) : 0)) * (Math.PI / 180));

  for (const s of [-1, 1]) {
    const ex = s * hw * 0.49 - turn * hw * 0.03;
    const ey = hh * 0.03;
    g.fillStyle = shadeHex(skin, 0.88);
    g.strokeStyle = PLUM;
    g.lineWidth = OUT - 2;
    g.beginPath();
    g.ellipse(ex, ey, 21, 32, s * 0.14, 0, 6.29);
    g.fill();
    g.stroke();
    g.strokeStyle = shadeHex(skin, 0.65);
    g.lineWidth = 3.5;
    g.beginPath();
    g.arc(ex - s * 3, ey, 11, s > 0 ? -1.1 : 2.0, s > 0 ? 1.1 : 4.2);
    g.stroke();
  }

  const headPathFn = () => {
    const rw = hw * 0.48;
    const rh = hh * 0.49;
    g.beginPath();
    g.moveTo(0, -rh);
    g.bezierCurveTo(rw * 0.78, -rh, rw * 1.02, -rh * 0.14, rw * 0.94, rh * 0.42);
    g.bezierCurveTo(rw * 0.86, rh * 0.92, rw * 0.34, rh * 1.02, 0, rh * 1.02);
    g.bezierCurveTo(-rw * 0.34, rh * 1.02, -rw * 0.86, rh * 0.92, -rw * 0.94, rh * 0.42);
    g.bezierCurveTo(-rw * 1.02, -rh * 0.14, -rw * 0.78, -rh, 0, -rh);
    g.closePath();
  };
  const hb = { cx: 0, cy: 0, w: hw, h: hh };
  under(g, headPathFn, lit);
  shaded(g, headPathFn, hb, skin, shade(skin, 0.78), { lit, blur: 15, push: 0.1, lift: 0.08, grow: 1.02 });
  rimLight(g, headPathFn, hb, p.rim, lit);

  // Subtle lower-jaw stubble shadow
  g.save();
  headPathFn();
  g.clip();
  g.fillStyle = 'rgba(54, 58, 68, 0.18)';
  g.beginPath();
  g.ellipse(0, hh * 0.42, hw * 0.42, hh * 0.25, 0, 0, Math.PI);
  g.closePath();
  g.fill();
  g.restore();

  ink(g, headPathFn);

  // Sculpted slicked-back salt-and-pepper silver hair & sideburns
  const hairPath = () => {
    g.beginPath();
    g.moveTo(-hw * 0.47, -hh * 0.04);
    g.bezierCurveTo(-hw * 0.54, -hh * 0.56, -hw * 0.22, -hh * 0.72, 0, -hh * 0.68);
    g.bezierCurveTo(hw * 0.26, -hh * 0.72, hw * 0.54, -hh * 0.56, hw * 0.47, -hh * 0.04);
    g.lineTo(hw * 0.42, -hh * 0.12);
    g.quadraticCurveTo(hw * 0.34, -hh * 0.38, 0, -hh * 0.34);
    g.quadraticCurveTo(-hw * 0.34, -hh * 0.38, -hw * 0.42, -hh * 0.12);
    g.closePath();
  };
  g.save();
  hairPath();
  g.fillStyle = '#5c6370';
  g.fill();
  g.clip();
  // Soft swept top sheen & organic salt-and-pepper silver waves (zero hard stripes)
  const hairGr = g.createLinearGradient(0, -hh * 0.68, 0, -hh * 0.22);
  hairGr.addColorStop(0, 'rgba(226, 232, 240, 0.52)');
  hairGr.addColorStop(0.55, 'rgba(148, 163, 184, 0.18)');
  hairGr.addColorStop(1, 'rgba(30, 41, 59, 0.25)');
  g.fillStyle = hairGr;
  g.fillRect(-hw * 0.6, -hh * 0.76, hw * 1.2, hh * 0.8);
  g.strokeStyle = 'rgba(226, 232, 240, 0.42)';
  g.lineWidth = 3.2;
  for (const ox of [-hw * 0.24, 0, hw * 0.22]) {
    g.beginPath();
    g.moveTo(ox - 16, -hh * 0.36);
    g.bezierCurveTo(ox - 4, -hh * 0.52, ox + 18, -hh * 0.58, ox + 48, -hh * 0.54);
    g.stroke();
  }
  g.restore();
  g.strokeStyle = PLUM;
  g.lineWidth = OUT - 2;
  hairPath();
  g.stroke();

  drawMascotFaceFeatures(g, hw, hh, p, { ...L, furColor: skin, species: 'wise_uncle' }, H);
  g.restore();
}

function drawHumanActorOverlays(g, cx, p, hw, hh, PLUM) {
  const tSec = Number(p.t || 0);
  if (p.breath && p.breath > 0.05) {
    const ba = clamp(Number(p.breath), 0, 1);
    const drift = (tSec * 1.4) % 1;
    g.save();
    for (let k = 0; k < 3; k++) {
      const u = (drift + k * 0.33) % 1;
      const px = cx + (p.look >= 0 ? 1 : -1) * (42 + u * 88);
      const py = 258 - u * 34 + Math.sin(tSec * 3 + k) * 6;
      const rr = 14 + u * 24;
      g.fillStyle = `rgba(226, 240, 255, ${(1 - u) * 0.46 * ba})`;
      g.beginPath();
      g.arc(px, py, rr, 0, 6.29);
      g.fill();
    }
    g.restore();
  }
  if (p.heart && p.heart > 0.05) {
    const ha = clamp(Number(p.heart), 0, 1);
    const pulse = 1.0 + 0.14 * Math.sin(tSec * 6.5);
    const bob = Math.sin(tSec * 3.2) * 8;
    g.save();
    g.translate(cx + hw * 0.56, 128 + bob);
    g.scale(pulse, pulse);
    g.globalAlpha = ha;
    g.fillStyle = '#fb7185';
    g.strokeStyle = PLUM;
    g.lineWidth = 4.5;
    g.beginPath();
    g.moveTo(0, 18);
    g.bezierCurveTo(-28, -4, -30, -28, -12, -30);
    g.bezierCurveTo(-2, -31, 0, -18, 0, -16);
    g.bezierCurveTo(0, -18, 2, -31, 12, -30);
    g.bezierCurveTo(30, -28, 28, -4, 0, 18);
    g.closePath();
    g.fill();
    g.stroke();
    g.restore();
  }
  if (p.heartbreak && p.heartbreak > 0.05) {
    const hb = clamp(Number(p.heartbreak), 0, 1);
    const bob = Math.sin(tSec * 4.0) * 6;
    g.save();
    g.translate(cx + hw * 0.54, 132 + bob);
    g.globalAlpha = hb;
    g.fillStyle = '#e11d48';
    g.strokeStyle = PLUM;
    g.lineWidth = 4.5;
    g.beginPath();
    g.moveTo(0, 22);
    g.bezierCurveTo(-30, -4, -32, -30, -13, -32);
    g.bezierCurveTo(-3, -33, 0, -20, 0, -18);
    g.bezierCurveTo(0, -20, 3, -33, 13, -32);
    g.bezierCurveTo(32, -30, 30, -4, 0, 22);
    g.closePath();
    g.fill();
    g.stroke();
    // Sharp jagged crack down the center
    g.strokeStyle = '#ffffff';
    g.lineWidth = 4;
    g.beginPath();
    g.moveTo(0, -18);
    g.lineTo(-7, -4);
    g.lineTo(6, 4);
    g.lineTo(-2, 18);
    g.stroke();
    g.restore();
  }
  if (p.sweat && p.sweat > 0.05) {
    g.save();
    g.globalAlpha = clamp(Number(p.sweat), 0, 1);
    g.fillStyle = '#7dd3fc';
    g.strokeStyle = PLUM;
    g.lineWidth = 4.5;
    g.beginPath();
    g.moveTo(cx + hw * 0.44, 118);
    g.quadraticCurveTo(cx + hw * 0.58, 162, cx + hw * 0.46, 174);
    g.quadraticCurveTo(cx + hw * 0.34, 162, cx + hw * 0.44, 118);
    g.closePath();
    g.fill();
    g.stroke();
    g.restore();
  }
}

function drawHumanActor(g, L, p, H) {
  const { CW, SOLE, OUT, PLUM, PROPS, shaded, rimLight, under, ink, limb, shade } = H;
  const cx = CW / 2;
  const lit = p.lit ?? -1;
  const tSec = Number(p.t || 0);
  const arch = L.archetype || 'student_boy';
  const isGirl = arch === 'student_girl' || arch === 'modern_adult_f';
  const isCousin = arch === 'cousin_tough';
  const isJog = p.action === 'jog';
  const isWalk = p.action === 'walk';
  const slumped = Boolean(p.slumped);

  const hw = L.headW || (isGirl ? 260 : 270);
  const hh = L.headH || (isGirl ? 244 : 250);
  const ardy = !slumped && p.ardyPose ? p.ardyPose : null;
  const bwBase = L.bodyW || (isGirl ? 182 : (isCousin ? 222 : 204));
  const baseBodyBot = isGirl && L.skirt !== false ? 660 : 668;
  const rig = !ardy && (p.rigState || p.rigParams)
    ? (p.rigState || evaluateRigState({
        ...p.rigParams,
        t: tSec,
        dims: {
          cx,
          hipY: baseBodyBot - 26,
          soleY: SOLE - 14,
          shoulderY: 356,
          shoulderHalfW: bwBase * 0.40,
          hipSpread: 40,
          upperArmLen: 112,
          foreArmLen: 104,
          headY: 198,
        },
      }))
    : null;
  const dyBob = ardy
    ? clamp((ardy.hipsY - 0.90) * 240, -24, 24)
    : (rig ? rig.pelvisBobY : 0);
  const profileK = ardy
    ? clamp(Math.abs(ardy.lookYaw ?? p.look ?? 0), 0, 1)
    : (rig ? clamp(rig.profileK || 0, 0, 1) * 0.25 : 0);
  const spineTiltDeg = ardy
    ? clamp(ardy.spineTiltDeg || 0, -9, 9)
    : (rig ? clamp(rig.leanDeg || 0, -18, 18) : 0);
  const bodyTop = (slumped ? 334 : 306) + dyBob;
  const bodyBot = baseBodyBot + dyBob;
  const bw = bwBase * (1 - profileK * 0.20);

  const skin = L.skinColor || L.furColor || (isGirl ? '#f4cdb0' : (isCousin ? '#dfb08c' : '#efc3a0'));
  const hairCol = L.hairColor || (isGirl ? '#3a222c' : (isCousin ? '#1e202b' : '#261c24'));
  const topCol = L.cloth || (isGirl ? '#9b3d5c' : (arch === 'friend_boy' ? '#3d6b59' : (isCousin ? '#1f2433' : '#2d4a6e')));
  const innerCol = L.bellyColor || (isCousin ? '#141720' : '#f8f4ec');
  const pantsCol = L.pantsColor || (isGirl ? '#272a42' : (isCousin ? '#1a1d28' : '#283654'));
  const shoeCol = isGirl ? '#3b242c' : (isCousin ? '#18181f' : '#e2e8f0');
  const turn = clamp(
    ardy && ardy.lookYaw != null ? (p.look || 0) * 0.35 + ardy.lookYaw * 0.65 : (p.look || 0),
    -1,
    1,
  );
  const hxOff = ardy ? clamp(ardy.headShiftX || 0, -28, 28) : 0;

  const stride = (!ardy && !rig && (isJog || isWalk)) ? Math.sin(tSec * (isJog ? 11.5 : 6.8)) : 0;
  const bobY = (!ardy && !rig && (isJog || isWalk)) ? Math.abs(stride) * (isJog ? 24 : 11) : 0;

  const drawHumanArdyArm = (armSpec, prop) => {
    if (!armSpec) return;
    const sideSign = armSpec.shoRelX >= 0 ? 1 : -1;
    const sx = cx + clamp((armSpec.shoRelX || 0) * 260, -bw * 0.36, bw * 0.36);
    const sy = bodyTop + 50;
    let ux = (armSpec.uDir?.[0] ?? sideSign * 0.2) * 0.78 + sideSign * 0.16 * 0.22;
    let uy = (armSpec.uDir?.[1] ?? 0.96) * 0.78 + 0.98 * 0.22;
    const uLen = Math.hypot(ux, uy) || 1;
    ux /= uLen; uy /= uLen;
    let fx = (armSpec.fDir?.[0] ?? sideSign * 0.15) * 0.78 + sideSign * 0.14 * 0.22;
    let fy = (armSpec.fDir?.[1] ?? 0.96) * 0.78 + 0.98 * 0.22;
    const fLen = Math.hypot(fx, fy) || 1;
    fx /= fLen; fy /= fLen;
    const ex = sx + ux * 108;
    const ey = sy + uy * 108;
    const hx = ex + fx * 102;
    const hy = ey + fy * 102;
    g.strokeStyle = PLUM;
    g.lineWidth = isGirl ? 12.5 : 14.5;
    g.lineCap = 'round';
    g.lineJoin = 'round';
    g.beginPath();
    g.moveTo(sx, sy);
    g.quadraticCurveTo(ex, ey, hx, hy);
    g.stroke();
    if (prop && PROPS[prop]) PROPS[prop](g, hx, hy, sideSign, p);
    g.fillStyle = skin;
    g.strokeStyle = PLUM;
    g.lineWidth = 5;
    g.beginPath();
    g.arc(hx, hy, isGirl ? 14 : 15.5, 0, 6.29);
    g.fill();
    g.stroke();
  };

  let backArms = [];
  let frontArms = [];
  if (ardy) {
    const armEntries = [
      p.noArmL ? null : { spec: ardy.lArm, prop: p.propL, z: ardy.lArm?.z ?? 0 },
      p.noArmR ? null : { spec: ardy.rArm, prop: p.propR, z: ardy.rArm?.z ?? 0 },
    ].filter(Boolean);
    backArms = armEntries.filter((a) => a.z < ardy.chestZ - 0.015).sort((a, b) => a.z - b.z);
    frontArms = armEntries.filter((a) => a.z >= ardy.chestZ - 0.015).sort((a, b) => a.z - b.z);
  }

  g.save();
  if (bobY) g.translate(0, -bobY);

  // Back long wavy hair behind torso for student_girl / modern_adult_f
  if (isGirl && (L.hairStyle || 'long_wavy') !== 'bun') {
    g.save();
    g.translate(cx + hxOff, (slumped ? 226 : 198) + dyBob);
    g.rotate(((p.tilt || 0) + spineTiltDeg * 0.45 + (slumped ? -7 : 0)) * (Math.PI / 180));
    const backHairFn = () => {
      g.beginPath();
      g.moveTo(-hw * 0.56, -hh * 0.08);
      g.bezierCurveTo(-hw * 0.62, -hh * 0.64, 0, -hh * 0.68, hw * 0.56, -hh * 0.08);
      g.bezierCurveTo(hw * 0.68, hh * 0.45, hw * 0.64, hh * 0.88, hw * 0.46, hh * 1.12);
      g.quadraticCurveTo(0, hh * 1.02, -hw * 0.46, hh * 1.12);
      g.bezierCurveTo(-hw * 0.64, hh * 0.88, -hw * 0.68, hh * 0.45, -hw * 0.56, -hh * 0.08);
      g.closePath();
    };
    shaded(g, backHairFn, { cx: 0, cy: hh * 0.22, w: hw * 1.3, h: hh * 1.8 }, hairCol, shadeHex(hairCol, 0.68), { lit });
    ink(g, backHairFn);
    g.restore();
  }

  // Layer 0 (when ARDY or rig2d IK active): Back arm(s) cleanly behind torso & legs
  const useRigArmsHuman = Boolean(!ardy && rig && (rig.isMoving || (rig.mode && rig.mode !== 'idle_stand')));
  const humanPropFn = (s) => {
    const explicit = s < 0 ? p.propL : p.propR;
    if (explicit && PROPS[explicit]) return (c2, x, y, sd) => PROPS[explicit](c2, x, y, sd, p);
    if (rig && rig.mode === 'hold_phone_ear' && ((rig.legs?.[1]?.facingDir ?? 1) === s)) {
      return (c2, x, y, sd) => PROPS.phone(c2, x, y, sd, p);
    }
    return null;
  };
  for (const a of backArms) drawHumanArdyArm(a.spec, a.prop);
  if (useRigArmsHuman) {
    for (const a of (rig.arms || []).filter((ar) => ar.z < 0 && !(ar.side < 0 ? p.noArmL : p.noArmR))) {
      drawArticulatedArm(g, a, humanPropFn(a.side), {
        outline: PLUM,
        handColor: skin,
        limbWidth: isGirl ? 12.5 : 14.5,
        handR: isGirl ? 14 : 15.5,
      });
    }
  }

  // Backpack straps / silhouette behind shoulders for students
  if ((arch === 'student_boy' || arch === 'student_girl') && L.backpack !== false && !isJog) {
    g.fillStyle = arch === 'student_girl' ? '#6d3548' : '#1e2c44';
    g.strokeStyle = PLUM;
    g.lineWidth = OUT - 2;
    g.beginPath();
    g.roundRect(cx - bw * 0.58, bodyTop + 44, bw * 1.16, 200, 32);
    g.fill();
    g.stroke();
  }

  // Layer 1: Real trousers / legs + sneakers/boots (ALWAYS behind hoodie/cardigan/skirt!)
  if (ardy) {
    const legSpanY = (SOLE - 14) - (bodyBot - 22);
    const shoeProfileK = clamp((Math.abs(ardy.lookYaw ?? 0) - 0.20) / 0.45, 0, 1);
    const legEntries = [ardy.lLeg, ardy.rLeg].filter(Boolean).sort((a, b) => (a.z ?? 0) - (b.z ?? 0));
    for (const leg of legEntries) {
      const sx = cx + clamp((leg.hipRelX || 0) * 360, -bw * 0.24, bw * 0.24);
      const sy = bodyBot - 26;
      const kx = sx + clamp(((leg.kneeRelX || 0) - (leg.hipRelX || 0)) * 420, -150, 150);
      const ky = sy + clamp((ardy.hipsY - (leg.kneeY || 0.45)) * 420, 60, legSpanY - 40);
      const ax = sx + clamp(((leg.footRelX || 0) - (leg.hipRelX || 0)) * 420, -210, 210);
      const ay = clamp((SOLE - 14) - Math.max(0, (leg.footY || ardy.groundY) - ardy.groundY) * 420, sy + 95, SOLE - 12);

      g.strokeStyle = PLUM;
      g.lineWidth = isGirl ? 24 : 28;
      g.lineCap = 'round';
      g.lineJoin = 'round';
      g.beginPath();
      g.moveTo(sx, sy);
      g.quadraticCurveTo(kx, ky, ax, ay);
      g.stroke();

      g.strokeStyle = pantsCol;
      g.lineWidth = isGirl ? 13 : 16;
      g.stroke();

      const footFwd = Math.abs((leg.toeRelX || 0) - (leg.footRelX || 0)) > 0.015
        ? Math.sign(leg.toeRelX - leg.footRelX)
        : ((ardy.lookYaw ?? 0) >= 0 ? 1 : -1);
      const shoeAng = clamp(leg.shoeAng || 0, -0.32, 0.32) * shoeProfileK;
      g.save();
      g.translate(ax + footFwd * 12, ay + 2);
      g.rotate(shoeAng);
      g.fillStyle = shoeCol;
      g.strokeStyle = PLUM;
      g.lineWidth = 5.5;
      g.beginPath();
      g.ellipse(0, 0, 27, 13, 0, 0, 6.29);
      g.fill();
      g.stroke();
      if (!isCousin) {
        g.fillStyle = '#ffffff';
        g.fillRect(-16, 4, 34, 4.5);
      }
      g.restore();
    }
  } else if (rig) {
    for (const leg of rig.legs || []) {
      drawArticulatedLeg(g, leg, {
        outline: PLUM,
        limbStyle: 'trousers',
        pantsColor: pantsCol,
        shoeColor: shoeCol,
        limbWidth: isGirl ? 24 : 28,
        innerWidth: isGirl ? 13 : 16,
        shoeRx: 27,
        shoeRy: 13,
        whiteSole: !isCousin,
      });
    }
  } else {
    for (const s of [-1, 1]) {
      const legSw = s * stride * (isJog ? 52 : 28);
      const liftFoot = Math.max(0, -s * stride) * (isJog ? 24 : 10);
      const fx = cx + s * 44 + legSw;
      const fy = SOLE - 14 - liftFoot;
      const kx = (cx + s * 40 + fx) * 0.5 + (isJog ? legSw * 0.25 : 0);
      const ky = (bodyBot - 22 + fy) * 0.5 - (liftFoot * 0.3);

      g.strokeStyle = PLUM;
      g.lineWidth = isGirl ? 24 : 28;
      g.lineCap = 'round';
      g.beginPath();
      g.moveTo(cx + s * 40, bodyBot - 26);
      g.quadraticCurveTo(kx, ky, fx, fy);
      g.stroke();

      g.strokeStyle = pantsCol;
      g.lineWidth = isGirl ? 13 : 16;
      g.stroke();

      // Sneakers / boots
      g.fillStyle = shoeCol;
      g.strokeStyle = PLUM;
      g.lineWidth = 5.5;
      g.beginPath();
      g.ellipse(fx + s * 12, fy + 2, 27, 13, 0, 0, 6.29);
      g.fill();
      g.stroke();
      if (!isCousin) {
        g.fillStyle = '#ffffff';
        g.fillRect(fx + s * 2 - 14, fy + 6, 36, 5);
      }
    }
  }

  // Layer 2: Torso & modern wardrobe (rotated gently by ARDY spine lean)
  g.save();
  if (spineTiltDeg) {
    g.translate(cx, bodyBot);
    g.rotate(spineTiltDeg * 0.55 * (Math.PI / 180));
    g.translate(-cx, -bodyBot);
  }
  const bodyPath = () => {
    g.beginPath();
    g.moveTo(cx - bw * 0.42, bodyTop + 14);
    g.quadraticCurveTo(cx, bodyTop - 12, cx + bw * 0.42, bodyTop + 14);
    g.bezierCurveTo(cx + bw * 0.56, bodyTop + 120, cx + bw * 0.54, bodyBot - 52, cx + bw * 0.44, bodyBot - 8);
    g.quadraticCurveTo(cx, bodyBot + 14, cx - bw * 0.44, bodyBot - 8);
    g.bezierCurveTo(cx - bw * 0.54, bodyBot - 52, cx - bw * 0.56, bodyTop + 120, cx - bw * 0.42, bodyTop + 14);
    g.closePath();
  };
  const bb = { cx, cy: (bodyTop + bodyBot) / 2, w: bw * 1.14, h: bodyBot - bodyTop };
  under(g, bodyPath, lit, 0.85);
  shaded(g, bodyPath, bb, topCol, shadeHex(topCol, 0.65), { lit, blur: 18, push: 0.18, lift: 0.1 });

  g.save();
  bodyPath();
  g.clip();
  // Inner collar / tee or turtleneck
  g.fillStyle = innerCol;
  g.strokeStyle = PLUM;
  g.lineWidth = 5;
  g.beginPath();
  g.moveTo(cx - 42, bodyTop - 4);
  g.lineTo(cx + 42, bodyTop - 4);
  g.lineTo(cx + 16, bodyTop + 132);
  g.lineTo(cx - 16, bodyTop + 132);
  g.closePath();
  g.fill();
  g.stroke();

  if (arch === 'student_boy' || arch === 'friend_boy') {
    // Clean zip line + hoodie drawstrings
    g.strokeStyle = shadeHex(topCol, 0.5);
    g.lineWidth = 4;
    g.beginPath();
    g.moveTo(cx, bodyTop + 120);
    g.lineTo(cx, bodyBot);
    g.stroke();
    g.strokeStyle = '#f8fafc';
    g.lineWidth = 4.5;
    for (const s of [-1, 1]) {
      g.beginPath();
      g.moveTo(cx + s * 22, bodyTop + 28);
      g.lineTo(cx + s * 24, bodyTop + 102);
      g.stroke();
    }
    if (arch === 'student_boy' && L.backpack !== false && !isJog) {
      // Dark backpack shoulder straps
      g.fillStyle = '#182235';
      g.strokeStyle = PLUM;
      g.lineWidth = 4;
      for (const s of [-1, 1]) {
        g.beginPath();
        g.roundRect(cx + s * bw * 0.31 - 12, bodyTop + 4, 24, 195, 10);
        g.fill();
        g.stroke();
      }
    }
  } else if (isCousin) {
    // Leather jacket diagonal zip & notched lapels
    g.fillStyle = '#2d3345';
    g.strokeStyle = PLUM;
    g.lineWidth = 4.5;
    for (const s of [-1, 1]) {
      g.beginPath();
      g.moveTo(cx + s * 40, bodyTop);
      g.lineTo(cx + s * 78, bodyTop + 56);
      g.lineTo(cx + s * 14, bodyTop + 148);
      g.closePath();
      g.fill();
      g.stroke();
    }
  } else if (isGirl) {
    // Cardigan buttons
    g.fillStyle = '#f4ede1';
    g.strokeStyle = PLUM;
    g.lineWidth = 3.5;
    for (const yy of [bodyTop + 150, bodyTop + 210, bodyTop + 270]) {
      g.beginPath();
      g.arc(cx, yy, 6.5, 0, 6.29);
      g.fill();
      g.stroke();
    }
  }
  g.restore();

  rimLight(g, bodyPath, bb, p.rim, lit);
  ink(g, bodyPath);

  // Pleated dark navy school skirt when student_girl
  if (isGirl && L.skirt !== false) {
    const skY = bodyBot - 48;
    const skH = 128;
    g.fillStyle = pantsCol;
    g.strokeStyle = PLUM;
    g.lineWidth = OUT - 2;
    g.beginPath();
    g.moveTo(cx - bw * 0.44, skY);
    g.lineTo(cx + bw * 0.44, skY);
    g.lineTo(cx + bw * 0.62, skY + skH);
    g.quadraticCurveTo(cx, skY + skH + 14, cx - bw * 0.62, skY + skH);
    g.closePath();
    g.fill();
    g.stroke();
    g.strokeStyle = shadeHex(pantsCol, 0.55);
    g.lineWidth = 3.5;
    for (const s of [-0.32, -0.11, 0.11, 0.32]) {
      g.beginPath();
      g.moveTo(cx + bw * s, skY + 6);
      g.lineTo(cx + bw * s * 1.28, skY + skH);
      g.stroke();
    }
  }

  // Warm human neck connecting body and head cleanly
  g.fillStyle = shadeHex(skin, 0.88);
  g.strokeStyle = PLUM;
  g.lineWidth = 5.5;
  g.beginPath();
  g.roundRect(cx - 24, bodyTop - 36, 48, 52, 12);
  g.fill();
  g.stroke();
  g.restore(); // end torso/neck spineTilt rotation

  // 3. Layer 3 (Front arms when ARDY or rig2d IK active, or procedural arms fallback)
  if (ardy) {
    for (const a of frontArms) drawHumanArdyArm(a.spec, a.prop);
  } else if (useRigArmsHuman) {
    for (const a of (rig.arms || []).filter((ar) => ar.z >= 0 && !(ar.side < 0 ? p.noArmL : p.noArmR))) {
      drawArticulatedArm(g, a, humanPropFn(a.side), {
        outline: PLUM,
        handColor: skin,
        limbWidth: isGirl ? 12.5 : 14.5,
        handR: isGirl ? 14 : 15.5,
      });
    }
  } else {
    const sh = bodyTop + 50;
    let aL = p.armL || (slumped ? [8, 4] : [18, 12]);
    let aR = p.armR || (slumped ? [8, 4] : [20, 14]);
    if (isJog) {
      const sw = stride * 26;
      aL = [26 + sw, 48];
      aR = [26 - sw, 48];
    } else if (isWalk && !p.armL && !p.armR) {
      const sw = stride * 14;
      aL = [16 + sw, 14];
      aR = [16 - sw, 14];
    }
    const hL = p.noArmL ? null : limb(g, cx - bw * 0.40, sh, aL[0], aL[1], 112, 104, isGirl ? 12.5 : 14.5, -1);
    const hR = p.noArmR ? null : limb(g, cx + bw * 0.40, sh, aR[0], aR[1], 112, 104, isGirl ? 12.5 : 14.5, 1);
    for (const [hPt, prop, s] of [[hL, p.propL, -1], [hR, p.propR, 1]]) {
      if (!hPt) continue;
      if (prop && PROPS[prop]) PROPS[prop](g, hPt[0], hPt[1], s, p);
      g.fillStyle = skin;
      g.strokeStyle = PLUM;
      g.lineWidth = 5;
      g.beginPath();
      g.arc(hPt[0], hPt[1], isGirl ? 14 : 15.5, 0, 6.29);
      g.fill();
      g.stroke();
    }
  }

  // 4. Layer 4: Head, human ears, natural hair & expressive human eyes/mouth
  const headLag = rig ? (rig.headLagDeg || 0) : 0;
  g.save();
  g.translate(cx + hxOff, (slumped ? 226 : 198) + dyBob);
  g.rotate(((p.tilt || 0) + spineTiltDeg * 0.45 + headLag + (slumped ? -8 : 0)) * (Math.PI / 180));

  for (const s of [-1, 1]) {
    const ex = s * hw * 0.48 - turn * hw * 0.03;
    const ey = hh * 0.03;
    g.fillStyle = shadeHex(skin, 0.88);
    g.strokeStyle = PLUM;
    g.lineWidth = OUT - 3;
    g.beginPath();
    g.ellipse(ex, ey, 17, 26, s * 0.14, 0, 6.29);
    g.fill();
    g.stroke();
  }

  const headPathFn = () => {
    const rw = hw * 0.47;
    const rh = hh * 0.48;
    g.beginPath();
    g.moveTo(0, -rh);
    g.bezierCurveTo(rw * 0.80, -rh, rw * 1.00, -rh * 0.12, rw * 0.90, rh * 0.42);
    g.bezierCurveTo(rw * 0.82, rh * 0.90, rw * 0.30, rh * 1.02, 0, rh * 1.02);
    g.bezierCurveTo(-rw * 0.30, rh * 1.02, -rw * 0.82, rh * 0.90, -rw * 0.90, rh * 0.42);
    g.bezierCurveTo(-rw * 1.00, -rh * 0.12, -rw * 0.80, -rh, 0, -rh);
    g.closePath();
  };
  const hb = { cx: 0, cy: 0, w: hw, h: hh };
  under(g, headPathFn, lit);
  shaded(g, headPathFn, hb, skin, shadeHex(skin, 0.80), { lit, blur: 14, push: 0.1, lift: 0.08, grow: 1.02 });
  rimLight(g, headPathFn, hb, p.rim, lit);
  if (isCousin) {
    g.save();
    headPathFn();
    g.clip();
    g.fillStyle = 'rgba(42, 46, 58, 0.16)';
    g.beginPath();
    g.ellipse(0, hh * 0.44, hw * 0.40, hh * 0.24, 0, 0, Math.PI);
    g.closePath();
    g.fill();
    g.restore();
  }
  ink(g, headPathFn);

  // Natural layered front hair (respecting eyes & face clarity)
  g.save();
  g.fillStyle = hairCol;
  g.strokeStyle = PLUM;
  g.lineWidth = OUT - 2.5;
  g.lineJoin = 'round';
  if (isGirl) {
    // Soft side-parted wavy fringe + cute amber/gold hair clip
    g.beginPath();
    g.moveTo(-hw * 0.48, -hh * 0.04);
    g.bezierCurveTo(-hw * 0.56, -hh * 0.58, -hw * 0.18, -hh * 0.72, 0, -hh * 0.68);
    g.bezierCurveTo(hw * 0.24, -hh * 0.72, hw * 0.56, -hh * 0.56, hw * 0.48, -hh * 0.04);
    g.quadraticCurveTo(hw * 0.36, -hh * 0.30, hw * 0.08, -hh * 0.26);
    g.quadraticCurveTo(-hw * 0.16, -hh * 0.38, -hw * 0.48, -hh * 0.04);
    g.closePath();
    g.fill();
    g.stroke();
    g.fillStyle = L.accent || '#fbbf24';
    g.lineWidth = 4;
    g.beginPath();
    g.roundRect(hw * 0.20, -hh * 0.34, 24, 10, 4);
    g.fill();
    g.stroke();
  } else if (isCousin) {
    // Crisp high-fade buzz/pompadour silhouette
    g.beginPath();
    g.moveTo(-hw * 0.44, -hh * 0.14);
    g.bezierCurveTo(-hw * 0.46, -hh * 0.56, -hw * 0.20, -hh * 0.68, 0, -hh * 0.66);
    g.bezierCurveTo(hw * 0.22, -hh * 0.68, hw * 0.46, -hh * 0.56, hw * 0.44, -hh * 0.14);
    g.quadraticCurveTo(0, -hh * 0.38, -hw * 0.44, -hh * 0.14);
    g.closePath();
    g.fill();
    g.stroke();
  } else {
    // Tousled youth hair with lively texture
    g.beginPath();
    g.moveTo(-hw * 0.48, -hh * 0.06);
    g.bezierCurveTo(-hw * 0.56, -hh * 0.54, -hw * 0.28, -hh * 0.76, -hw * 0.04, -hh * 0.70);
    g.lineTo(hw * 0.10, -hh * 0.80);
    g.bezierCurveTo(hw * 0.38, -hh * 0.74, hw * 0.56, -hh * 0.50, hw * 0.48, -hh * 0.06);
    g.quadraticCurveTo(hw * 0.30, -hh * 0.34, hw * 0.06, -hh * 0.24);
    g.quadraticCurveTo(-hw * 0.16, -hh * 0.36, -hw * 0.48, -hh * 0.06);
    g.closePath();
    g.fill();
    g.stroke();
  }
  g.restore();

  drawMascotFaceFeatures(g, hw, hh, { ...p, look: turn, expr: slumped && !p.expr ? 'worried' : p.expr }, {
    ...L,
    furColor: skin,
    species: 'human_actor',
    eyelashes: isGirl,
  }, H);
  g.restore();

  drawHumanActorOverlays(g, cx, p, hw, hh, PLUM);
  g.restore();
}

export function drawMascot(g, L, p = {}, H) {
  const { CW, CH, TOP, SOLE, OUT, PLUM, PROPS, EXPR, shaded, rimLight, under, ink, limb, mitten, shade } = H;
  const sp = L.species || 'lantern_cat';

  g.setTransform(1, 0, 0, 1, 0, 0);
  g.clearRect(0, 0, CW * 1.5, CH * 1.5);
  const RES = 1.5;
  g.setTransform(RES, 0, 0, RES, 0, TOP * RES);

  const cx = CW / 2;
  const lit = p.lit ?? -1;
  g.translate(cx, SOLE);
  if (p.flip) g.scale(-1, 1);
  g.rotate((p.lean || 0) * (Math.PI / 180));
  g.translate(-cx, -SOLE);

  if (sp === 'wise_uncle') {
    drawWiseUncleMascot(g, L, p, H);
    return;
  }
  if (sp === 'human_actor') {
    drawHumanActor(g, L, p, H);
    return;
  }

  // Special mode: User uploaded custom mascot sprite (.png / .webp)
  if (sp === 'custom_sprite' && L._spriteImg && L._spriteImg.complete && L._spriteImg.naturalWidth > 0) {
    const img = L._spriteImg;
    const bounce = Math.abs(Math.sin((p.t || 0) * 6.5)) * (p.mouth || 0) * 14;
    const maxW = CW * 0.76;
    const maxH = SOLE - 40;
    const sc = Math.min(maxW / img.naturalWidth, maxH / img.naturalHeight);
    const dw = img.naturalWidth * sc;
    const dh = img.naturalHeight * sc * (1 + (p.mouth || 0) * 0.035);
    g.save();
    g.drawImage(img, cx - dw / 2, SOLE - dh - 10 - bounce, dw, dh);
    g.restore();
    return;
  }

  const hw = L.headW || 284;
  const hh = L.headH || 252;
  const bwBase = L.bodyW || 210;
  const rig = (p.rigState || p.rigParams)
    ? (p.rigState || evaluateRigState({
        ...p.rigParams,
        t: Number(p.t || 0),
        dims: {
          cx,
          hipY: 656,
          soleY: SOLE - 14,
          shoulderY: 354,
          shoulderHalfW: bwBase * 0.39,
          hipSpread: 44,
          upperArmLen: 116,
          foreArmLen: 108,
          headY: 198,
        },
      }))
    : null;
  const dyBob = rig ? rig.pelvisBobY : 0;
  const bodyTop = 304 + dyBob;
  const bodyBot = 678 + dyBob;
  const bw = bwBase * (1 - (rig ? clamp(rig.profileK || 0, 0, 1) * 0.18 : 0));
  const fur = L.furColor || (sp === 'court_mouse' ? '#a66e46' : sp === 'wise_owl' ? '#6d5444' : sp === 'clever_fox' ? '#d96528' : sp === 'mystic_crow' ? '#262b44' : sp === 'pocket_dragon' ? '#2c8c6c' : sp === 'clockwork_bot' ? '#b88b3a' : '#d98842');
  const belly = L.bellyColor || (sp === 'mystic_crow' ? '#3a4266' : sp === 'clockwork_bot' ? '#d9b56a' : '#f7e3c4');
  const cloak = L.cloth || (sp === 'court_mouse' ? '#5e1a28' : '#1c2a48');
  const trim = L.trim || '#f59e0b';

  const useRigArmsMascot = Boolean(rig && (rig.isMoving || (rig.mode && rig.mode !== 'idle_stand')));
  const mascotPropFn = (s) => {
    const explicit = s < 0 ? p.propL : p.propR;
    if (explicit && PROPS[explicit]) return (c2, x, y, sd) => PROPS[explicit](c2, x, y, sd, p);
    if (rig && rig.mode === 'hold_phone_ear' && ((rig.legs?.[1]?.facingDir ?? 1) === s)) {
      return (c2, x, y, sd) => PROPS.phone(c2, x, y, sd, p);
    }
    return null;
  };
  if (useRigArmsMascot) {
    for (const a of (rig.arms || []).filter((ar) => ar.z < 0 && !(ar.side < 0 ? p.noArmL : p.noArmR))) {
      drawArticulatedArm(g, a, mascotPropFn(a.side), { outline: PLUM, handColor: PLUM, limbWidth: 13, handR: 15.5 });
    }
  }

  // 1. Animated tail / wings behind character
  drawBackTailAndWings(g, sp, { ...L, furColor: fur, bellyColor: belly, cloth: cloak }, cx, bodyTop, bodyBot, bw, p, H);

  // 2. Stubby mascot legs + paws/claws
  const pawCol = (sp === 'court_mouse' || sp === 'lantern_cat' || sp === 'clever_fox') ? '#f295a8' : PLUM;
  if (rig) {
    for (const leg of rig.legs || []) {
      drawArticulatedLeg(g, leg, {
        outline: PLUM,
        limbStyle: 'stick',
        shoeColor: pawCol,
        limbWidth: 14,
        shoeRx: 26,
        shoeRy: 13,
        whiteSole: false,
      });
    }
  } else {
    for (const s of [-1, 1]) {
      const fx = cx + s * 46;
      g.strokeStyle = PLUM;
      g.lineWidth = 14;
      g.lineCap = 'round';
      g.beginPath();
      g.moveTo(cx + s * 40, bodyBot - 22);
      g.lineTo(fx, SOLE - 14);
      g.stroke();
      g.fillStyle = pawCol;
      g.strokeStyle = PLUM;
      g.lineWidth = 6;
      g.beginPath();
      g.ellipse(fx + s * 10, SOLE - 12, 26, 13, 0, 0, 6.29);
      g.fill();
      g.stroke();
    }
  }

  // 3. Fur / feather torso
  const bodyPath = () => {
    g.beginPath();
    g.moveTo(cx - bw * 0.36, bodyTop + 16);
    g.quadraticCurveTo(cx, bodyTop - 10, cx + bw * 0.36, bodyTop + 16);
    g.bezierCurveTo(cx + bw * 0.56, bodyTop + 125, cx + bw * 0.54, bodyBot - 52, cx + bw * 0.42, bodyBot - 6);
    g.quadraticCurveTo(cx, bodyBot + 16, cx - bw * 0.42, bodyBot - 6);
    g.bezierCurveTo(cx - bw * 0.54, bodyBot - 52, cx - bw * 0.56, bodyTop + 125, cx - bw * 0.36, bodyTop + 16);
    g.closePath();
  };
  const bb = { cx, cy: (bodyTop + bodyBot) / 2, w: bw * 1.12, h: bodyBot - bodyTop };
  under(g, bodyPath, lit, 0.85);
  shaded(g, bodyPath, bb, fur, shade(fur, 0.68), { lit, blur: 18, push: 0.2, lift: 0.1 });

  // Cream belly oval + optional owl/dragon markings inside body clip
  g.save();
  bodyPath();
  g.clip();
  g.fillStyle = belly;
  g.beginPath();
  g.ellipse(cx, (bodyTop + bodyBot) * 0.54, bw * 0.33, (bodyBot - bodyTop) * 0.38, 0, 0, 6.29);
  g.fill();
  if (sp === 'wise_owl') {
    g.strokeStyle = shade(fur, 0.72);
    g.lineWidth = 4.5;
    for (let row = 0; row < 4; row++) {
      const yy = bodyTop + 150 + row * 44;
      g.beginPath();
      g.arc(cx - 22, yy, 16, 0.15, Math.PI - 0.15);
      g.stroke();
      g.beginPath();
      g.arc(cx + 22, yy, 16, 0.15, Math.PI - 0.15);
      g.stroke();
    }
  } else if (sp === 'clockwork_bot') {
    // Brass chest gauge plate
    g.strokeStyle = PLUM;
    g.lineWidth = 6;
    g.beginPath();
    g.roundRect(cx - 46, bodyTop + 120, 92, 72, 12);
    g.stroke();
    g.fillStyle = '#38bdf8';
    g.beginPath();
    g.arc(cx, bodyTop + 156, 16, 0, 6.29);
    g.fill();
    g.stroke();
  }

  // @CourtRat-style Royal short cape/mantle over upper shoulders + gold trim + clasp
  const capeBot = bodyTop + 188;
  g.fillStyle = cloak;
  g.beginPath();
  g.moveTo(cx - bw * 0.65, bodyTop - 16);
  g.lineTo(cx + bw * 0.65, bodyTop - 16);
  g.lineTo(cx + bw * 0.62, capeBot - 14);
  g.quadraticCurveTo(cx + bw * 0.25, capeBot + 16, cx, capeBot - 6);
  g.quadraticCurveTo(cx - bw * 0.25, capeBot + 16, cx - bw * 0.62, capeBot - 14);
  g.closePath();
  g.fill();
  g.strokeStyle = trim;
  g.lineWidth = 7;
  g.beginPath();
  g.moveTo(cx - bw * 0.56, capeBot - 18);
  g.quadraticCurveTo(cx - bw * 0.24, capeBot + 10, cx, capeBot - 10);
  g.quadraticCurveTo(cx + bw * 0.24, capeBot + 10, cx + bw * 0.56, capeBot - 18);
  g.stroke();
  g.restore();

  rimLight(g, bodyPath, bb, p.rim, lit);
  ink(g, bodyPath);

  // Gold cloak clasp at center collar
  g.fillStyle = trim;
  g.strokeStyle = PLUM;
  g.lineWidth = 5;
  g.beginPath();
  g.arc(cx, bodyTop + 56, 12, 0, 6.29);
  g.fill();
  g.stroke();

  // 4. Articulated toon arms + held props (lantern / pointer / book / etc.)
  const sh = bodyTop + 50;
  if (useRigArmsMascot) {
    for (const a of (rig.arms || []).filter((ar) => ar.z >= 0 && !(ar.side < 0 ? p.noArmL : p.noArmR))) {
      drawArticulatedArm(g, a, mascotPropFn(a.side), { outline: PLUM, handColor: PLUM, limbWidth: 13, handR: 15.5 });
    }
  } else {
    const aL = p.armL || [18, 12];
    const aR = p.armR || [24, 18];
    const hL = p.noArmL ? null : limb(g, cx - bw * 0.39, sh, aL[0], aL[1], 116, 108, 13, -1);
    const hR = p.noArmR ? null : limb(g, cx + bw * 0.39, sh, aR[0], aR[1], 116, 108, 13, 1);
    for (const [hPt, prop, s] of [[hL, p.propL, -1], [hR, p.propR, 1]]) {
      if (!hPt) continue;
      if (prop && PROPS[prop]) PROPS[prop](g, hPt[0], hPt[1], s, p);
      mitten(g, hPt[0], hPt[1], s);
    }
  }

  // 5. Head, ears/horns, muzzle patch & animated viseme face
  g.save();
  g.translate(cx, 198 + dyBob);
  g.rotate(((p.tilt || 0) + (rig ? (rig.leanDeg * 0.45 + rig.headLagDeg) : 0)) * (Math.PI / 180));
  drawBackEarsAndHorns(g, sp, { ...L, furColor: fur, accent: trim }, hw, hh, p, H);

  const headPathFn = () => {
    const rw = hw * 0.5;
    const rh = hh * 0.48;
    g.beginPath();
    if (sp === 'clockwork_bot') {
      g.roundRect(-rw, -rh, hw, hh * 0.96, 46);
    } else {
      // Soft slightly wide-cheek animal head silhouette
      g.moveTo(0, -rh);
      g.bezierCurveTo(rw * 0.78, -rh, rw * 1.06, -rh * 0.15, rw * 0.98, rh * 0.38);
      g.bezierCurveTo(rw * 0.92, rh * 0.94, rw * 0.36, rh, 0, rh);
      g.bezierCurveTo(-rw * 0.36, rh, -rw * 0.92, rh * 0.94, -rw * 0.98, rh * 0.38);
      g.bezierCurveTo(-rw * 1.06, -rh * 0.15, -rw * 0.78, -rh, 0, -rh);
      g.closePath();
    }
  };
  const hb = { cx: 0, cy: 0, w: hw, h: hh };
  under(g, headPathFn, lit);
  shaded(g, headPathFn, hb, fur, shade(fur, 0.74), { lit, blur: 15, push: 0.1, lift: 0.08, grow: 1.02 });
  rimLight(g, headPathFn, hb, p.rim, lit);

  // Cream muzzle / cheek patch clipped inside head
  if (sp !== 'clockwork_bot') {
    const turn = clamp(p.look || 0, -1, 1);
    const fx = turn * hw * 0.095;
    const fy = clamp(p.lookY || 0, -1, 1) * hh * 0.04;
    g.save();
    headPathFn();
    g.clip();
    g.fillStyle = belly;
    g.beginPath();
    g.ellipse(fx, fy + hh * 0.18, hw * 0.25, hh * 0.22, 0, 0, 6.29);
    g.fill();
    g.restore();
  }
  ink(g, headPathFn);

  // Mystic crow optional wizard hat
  if (sp === 'mystic_crow') {
    g.fillStyle = cloak;
    g.strokeStyle = PLUM;
    g.lineWidth = OUT - 2;
    g.beginPath();
    g.moveTo(-hw * 0.38, -hh * 0.34);
    g.quadraticCurveTo(-hw * 0.08, -hh * 0.96, hw * 0.12, -hh * 1.04);
    g.quadraticCurveTo(hw * 0.28, -hh * 0.68, hw * 0.38, -hh * 0.34);
    g.closePath();
    g.fill();
    g.stroke();
    g.beginPath();
    g.ellipse(0, -hh * 0.34, hw * 0.56, hh * 0.1, 0, 0, 6.29);
    g.fill();
    g.stroke();
  }

  drawMascotFaceFeatures(g, hw, hh, p, L, H);
  g.restore();
}
