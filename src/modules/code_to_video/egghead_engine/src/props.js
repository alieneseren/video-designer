// props.js — 3D modular props crafted in Three.js for the 12 Modern & Fantasy sets.
import * as THREE from 'three';
import { mergeGeometries } from 'three/addons/utils/BufferGeometryUtils.js';
import { D } from './paint.js';
import { addBlend } from './fx.js';

export const HDR = (r, g, b) => new THREE.Color().setRGB(r, g, b);

const KANDIL = [
  [0, -0.172], [0.03, -0.172], [0.036, -0.16], [0.022, -0.146],
  [0.05, -0.118], [0.064, -0.085], [0.056, -0.05], [0.036, -0.03],
  [0.034, -0.022], [0.056, 0],
];
let _kGeo, _kTex, _fGeo, _hTex;

function haloTex() {
  if (_hTex) return _hTex;
  const c = document.createElement('canvas'); c.width = c.height = 128; const g = c.getContext('2d');
  const gr = g.createRadialGradient(64, 64, 0, 64, 64, 64);
  gr.addColorStop(0, 'rgba(255,255,255,.30)');
  gr.addColorStop(0.285, 'rgba(255,255,255,1)');
  gr.addColorStop(0.55, 'rgba(255,255,255,.32)');
  gr.addColorStop(1, 'rgba(255,255,255,0)');
  g.fillStyle = gr; g.fillRect(0, 0, 128, 128);
  return (_hTex = new THREE.CanvasTexture(c));
}
function kandilGeo() { return (_kGeo ||= new THREE.LatheGeometry(KANDIL.map(([r, y]) => new THREE.Vector2(r, y)), 28)); }
function flameGeo() {
  return (_fGeo ||= new THREE.LatheGeometry(
    [[0, 0], [0.012, 0.006], [0.016, 0.02], [0.011, 0.042], [0.004, 0.06], [0, 0.07]].map(([r, y]) => new THREE.Vector2(r, y)),
    14,
  ));
}
function kandilTex() {
  if (_kTex) return _kTex;
  const c = document.createElement('canvas'); c.width = 512; c.height = 256; const g = c.getContext('2d');
  const gr = g.createLinearGradient(0, 0, 0, 256);
  gr.addColorStop(0, D('#ffe9a8')); gr.addColorStop(0.2, D('#58d0c8')); gr.addColorStop(0.5, D('#ffd98a'));
  gr.addColorStop(0.8, D('#1f8f98')); gr.addColorStop(1, D('#14506a'));
  g.fillStyle = gr; g.fillRect(0, 0, 512, 256);
  for (const [y, h, col] of [[14, 12, '#f0b846'], [84, 9, '#f0b846'], [176, 9, '#f0b846'], [226, 12, '#c8922e']]) {
    g.fillStyle = D(col); g.fillRect(0, y, 512, h);
  }
  _kTex = new THREE.CanvasTexture(c); _kTex.colorSpace = THREE.SRGBColorSpace; _kTex.wrapS = THREE.RepeatWrapping;
  return _kTex;
}
export const kandilParts = { geo: kandilGeo, flame: flameGeo, tex: kandilTex };

export function kandil({ chain = 0.2, s = 1, light = 5, range = 7, decay = 1.6, halo = 0.5 } = {}) {
  const g = new THREE.Group();
  const brass = new THREE.MeshLambertMaterial({ color: '#e0a83c', emissive: '#7a5210' });
  const ring = new THREE.Mesh(new THREE.TorusGeometry(0.017, 0.005, 8, 18), brass); ring.rotation.y = Math.PI / 2; g.add(ring);
  const body = new THREE.Group(); body.position.y = -chain; body.scale.setScalar(s); g.add(body);
  const glass = new THREE.Mesh(kandilGeo(), new THREE.MeshBasicMaterial({ map: kandilTex(), color: HDR(1.25, 1.2, 1.1), side: THREE.DoubleSide }));
  glass.castShadow = true; body.add(glass);
  for (let k = 0; k < 3; k++) {
    const a = k / 3 * Math.PI * 2 + 0.5;
    const p0 = new THREE.Vector3(Math.cos(a) * 0.058 * s, -chain - 0.052 * s, Math.sin(a) * 0.058 * s);
    const p1 = new THREE.Vector3(0, -0.016, 0);
    const c = new THREE.Mesh(new THREE.CylinderGeometry(0.0026, 0.0026, p0.distanceTo(p1), 5), brass);
    c.position.copy(p0).lerp(p1, 0.5); c.quaternion.setFromUnitVectors(new THREE.Vector3(0, 1, 0), p1.clone().sub(p0).normalize());
    g.add(c);
  }
  const flame = new THREE.Mesh(flameGeo(), new THREE.MeshBasicMaterial({ color: HDR(3.4, 2.1, 0.62) }));
  flame.position.y = -0.012; body.add(flame);
  const pl = new THREE.PointLight('#ffb060', light, range, decay); pl.position.y = 0.05; body.add(pl);
  let hs = null;
  if (halo) {
    hs = new THREE.Sprite(addBlend(new THREE.SpriteMaterial({ map: haloTex(), color: '#ffb25c', opacity: halo })));
    hs.position.y = -0.075; hs.scale.setScalar(0.62); hs.layers.set(1); body.add(hs);
  }
  g.light = pl; g.flame = flame; g.body = body; g.halo = hs; g.haloK = 1;
  g.flicker = (t) => {
    const f = 1 + 0.14 * Math.sin(t * 31) * Math.sin(t * 17) + 0.06 * Math.sin(t * 53);
    flame.scale.set(1, f, 1); flame.rotation.z = 0.1 * Math.sin(t * 9.3);
    pl.intensity = light * (0.92 + 0.08 * f);
    if (hs) hs.material.opacity = halo * g.haloK * (0.9 + 0.1 * f);
  };
  return g;
}

export function voussoirArch({ span = 8, rise = 3, thick = 0.7, depth = 1, n = 17, colors = ['#b8323a', '#f1e7d2'], bevel = 0.035 } = {}) {
  const lists = [[], []], P = (a, r) => [(span / 2 + r) * Math.cos(a), (rise + r) * Math.sin(a)];
  for (let k = 0; k < n; k++) {
    const a0 = Math.PI * k / n, a1 = Math.PI * (k + 1) / n, sh = new THREE.Shape(), st = 3;
    for (let i = 0; i <= st; i++) { const [x, y] = P(a0 + (a1 - a0) * i / st, 0); i ? sh.lineTo(x, y) : sh.moveTo(x, y); }
    for (let i = st; i >= 0; i--) { const [x, y] = P(a0 + (a1 - a0) * i / st, thick); sh.lineTo(x, y); }
    sh.closePath();
    const bt = bevel * 2;
    const geo = bevel
      ? new THREE.ExtrudeGeometry(sh, { depth: depth - 2 * bt, bevelEnabled: true, bevelThickness: bt, bevelSize: bevel, bevelOffset: -bevel, bevelSegments: 1 })
      : new THREE.ExtrudeGeometry(sh, { depth, bevelEnabled: false });
    geo.translate(0, 0, -depth / 2 + (bevel ? bt : 0));
    lists[k % 2].push(geo);
  }
  const g = new THREE.Group();
  lists.forEach((list, i) => {
    if (!list.length) return;
    const m = new THREE.Mesh(mergeGeometries(list), new THREE.MeshLambertMaterial({ color: colors[i] }));
    m.castShadow = m.receiveShadow = true; g.add(m);
  });
  return g;
}

export function spandrel({ width, height, span, rise, thick = 0.7, mat }) {
  const sh = new THREE.Shape(), rx = span / 2 + thick * 0.5, ry = rise + thick * 0.5;
  const a0 = Math.acos(Math.min(1, width / 2 / rx));
  sh.moveTo(-width / 2, ry * Math.sin(a0));
  for (let i = 1; i <= 40; i++) { const a = Math.PI - a0 - (Math.PI - 2 * a0) * i / 40; sh.lineTo(rx * Math.cos(a), ry * Math.sin(a)); }
  sh.lineTo(width / 2, height); sh.lineTo(-width / 2, height); sh.closePath();
  const m = new THREE.Mesh(new THREE.ShapeGeometry(sh, 24), mat);
  m.castShadow = m.receiveShadow = true; return m;
}

export function deskLamp({ shadeColor = '#2e6f68', light = 8, range = 9, halo = 0.65 } = {}) {
  const g = new THREE.Group();
  const brass = new THREE.MeshLambertMaterial({ color: '#d8a648' });
  const base = new THREE.Mesh(new THREE.CylinderGeometry(0.14, 0.17, 0.04, 18), brass); base.position.y = 0.02; g.add(base);
  const stem = new THREE.Mesh(new THREE.CylinderGeometry(0.018, 0.02, 0.42, 10), brass); stem.position.set(-0.04, 0.22, 0); stem.rotation.z = -0.15; g.add(stem);
  const arm = new THREE.Mesh(new THREE.CylinderGeometry(0.015, 0.015, 0.22, 10), brass); arm.position.set(0.04, 0.44, 0); arm.rotation.z = 1.1; g.add(arm);
  const head = new THREE.Group(); head.position.set(0.12, 0.41, 0); head.rotation.z = -0.25; g.add(head);
  const shade = new THREE.Mesh(new THREE.ConeGeometry(0.14, 0.16, 18, 1, true), new THREE.MeshLambertMaterial({ color: shadeColor, side: THREE.DoubleSide }));
  head.add(shade);
  const bulb = new THREE.Mesh(new THREE.SphereGeometry(0.045, 14, 12), new THREE.MeshBasicMaterial({ color: HDR(3.2, 2.3, 1.0) }));
  bulb.position.y = -0.05; bulb.userData.noShadow = true; head.add(bulb);
  const pl = new THREE.PointLight('#ffc878', light, range, 1.5); pl.position.y = -0.08; pl.castShadow = true; head.add(pl);
  let hs = null;
  if (halo) {
    hs = new THREE.Sprite(addBlend(new THREE.SpriteMaterial({ map: haloTex(), color: '#ffc068', opacity: halo })));
    hs.position.y = -0.06; hs.scale.setScalar(0.75); hs.layers.set(1); head.add(hs);
  }
  g.light = pl; g.halo = hs;
  g.flicker = (t) => { const k = 0.96 + 0.04 * Math.sin(t * 19); pl.intensity = light * k; };
  return g;
}

export function pendantLamp({ wireLen = 0.9, shadeColor = '#c8503a', light = 10, range = 11 } = {}) {
  const g = new THREE.Group();
  const cord = new THREE.Mesh(new THREE.CylinderGeometry(0.01, 0.01, wireLen, 6), new THREE.MeshLambertMaterial({ color: '#2b2436' }));
  cord.position.y = wireLen / 2; g.add(cord);
  const shade = new THREE.Mesh(new THREE.ConeGeometry(0.24, 0.2, 20, 1, true), new THREE.MeshLambertMaterial({ color: shadeColor, side: THREE.DoubleSide }));
  g.add(shade);
  const bulb = new THREE.Mesh(new THREE.SphereGeometry(0.055, 14, 12), new THREE.MeshBasicMaterial({ color: HDR(3.3, 2.4, 1.1) }));
  bulb.position.y = -0.07; g.add(bulb);
  const pl = new THREE.PointLight('#ffd08a', light, range, 1.4); pl.position.y = -0.1; pl.castShadow = true; g.add(pl);
  const hs = new THREE.Sprite(addBlend(new THREE.SpriteMaterial({ map: haloTex(), color: '#ffc878', opacity: 0.6 })));
  hs.position.y = -0.08; hs.scale.setScalar(0.95); hs.layers.set(1); g.add(hs);
  g.light = pl;
  return g;
}

export function teaGlassSet() {
  const g = new THREE.Group();
  const saucer = new THREE.Mesh(new THREE.CylinderGeometry(0.075, 0.045, 0.016, 18), new THREE.MeshLambertMaterial({ color: '#f3efe6' }));
  saucer.position.y = 0.008; g.add(saucer);
  const prof = [[0, 0], [0.025, 0], [0.036, 0.028], [0.021, 0.068], [0.031, 0.105]].map(([r, y]) => new THREE.Vector2(r, y));
  const tea = new THREE.Mesh(new THREE.LatheGeometry(prof.slice(0, 4), 16), new THREE.MeshLambertMaterial({ color: '#9c2218', emissive: '#380906' }));
  tea.position.y = 0.016; g.add(tea);
  const rim = new THREE.Mesh(new THREE.LatheGeometry(prof, 16), new THREE.MeshLambertMaterial({ color: '#d8f0ff', transparent: true, opacity: 0.45 }));
  rim.position.y = 0.016; rim.scale.setScalar(1.06); g.add(rim);
  return g;
}

export function monitorScreen({ w = 1.4, h = 0.85, accent = '#48e5ff' } = {}) {
  const g = new THREE.Group();
  const frame = new THREE.Mesh(new THREE.BoxGeometry(w + 0.08, h + 0.08, 0.06), new THREE.MeshLambertMaterial({ color: '#262842' }));
  g.add(frame);
  const c = document.createElement('canvas'); c.width = 512; c.height = 320; const cx = c.getContext('2d');
  cx.fillStyle = D('#131b42'); cx.fillRect(0, 0, 512, 320);
  cx.strokeStyle = D(accent); cx.lineWidth = 5;
  cx.beginPath(); cx.moveTo(40, 260); cx.lineTo(135, 195); cx.lineTo(240, 215); cx.lineTo(350, 110); cx.lineTo(465, 55); cx.stroke();
  for (let i = 0; i < 4; i++) {
    cx.fillStyle = i === 3 ? D('#ffd84a') : D(accent);
    cx.fillRect(60 + i * 105, 220 - i * 42, 48, 40 + i * 42);
  }
  const scr = new THREE.Mesh(new THREE.PlaneGeometry(w, h), new THREE.MeshBasicMaterial({ map: new THREE.CanvasTexture(c), color: HDR(1.35, 1.35, 1.45) }));
  scr.position.z = 0.032; g.add(scr);
  const pl = new THREE.PointLight(accent, 4.5, 7, 1.6); pl.position.z = 0.5; g.add(pl);
  g.light = pl;
  return g;
}

export function bookshelf({ w = 2.0, h = 2.6, d = 0.36, rows = 4, seed = 17 } = {}) {
  const g = new THREE.Group();
  const wood = new THREE.MeshLambertMaterial({ color: '#6b4228' });
  const back = new THREE.Mesh(new THREE.BoxGeometry(w, h, 0.04), new THREE.MeshLambertMaterial({ color: '#4c2e1c' }));
  back.position.set(0, h / 2, -d / 2 + 0.02); g.add(back);
  for (const sx of [-1, 1]) {
    const side = new THREE.Mesh(new THREE.BoxGeometry(0.06, h, d), wood);
    side.position.set(sx * (w / 2 - 0.03), h / 2, 0); g.add(side);
  }
  const colors = ['#b8323a', '#2c689c', '#2e7d5a', '#d49a35', '#7e4898', '#c8603a'];
  let s = seed >>> 0 || 1;
  const rnd = () => ((s = (s * 1664525 + 1013904223) >>> 0) / 4294967296);
  for (let r = 0; r <= rows; r++) {
    const y = 0.05 + r * ((h - 0.1) / rows);
    const plank = new THREE.Mesh(new THREE.BoxGeometry(w, 0.05, d), wood); plank.position.set(0, y, 0); g.add(plank);
    if (r < rows) {
      let x = -w / 2 + 0.12;
      while (x < w / 2 - 0.18) {
        const bw = 0.06 + rnd() * 0.05, bh = 0.26 + rnd() * 0.14;
        const bk = new THREE.Mesh(new THREE.BoxGeometry(bw, bh, d * 0.72), new THREE.MeshLambertMaterial({ color: colors[Math.floor(rnd() * colors.length)] }));
        bk.position.set(x + bw / 2, y + 0.025 + bh / 2, 0.02); g.add(bk);
        x += bw + 0.02;
      }
    }
  }
  return g;
}

export function fireplace({ w = 1.9, h = 1.6 } = {}) {
  const g = new THREE.Group();
  const stone = new THREE.MeshLambertMaterial({ color: '#847488' });
  const frame = new THREE.Mesh(new THREE.BoxGeometry(w, h, 0.45), stone); frame.position.y = h / 2; g.add(frame);
  const mantel = new THREE.Mesh(new THREE.BoxGeometry(w + 0.24, 0.12, 0.58), new THREE.MeshLambertMaterial({ color: '#5c3c28' }));
  mantel.position.y = h + 0.05; g.add(mantel);
  const hole = new THREE.Mesh(new THREE.BoxGeometry(w * 0.56, h * 0.54, 0.12), new THREE.MeshBasicMaterial({ color: '#261a2e' }));
  hole.position.set(0, h * 0.28, 0.2); g.add(hole);
  const fire = new THREE.Mesh(new THREE.ConeGeometry(0.24, 0.42, 10), new THREE.MeshBasicMaterial({ color: HDR(3.5, 1.85, 0.45) }));
  fire.position.set(0, 0.24, 0.28); fire.userData.noShadow = true; g.add(fire);
  const pl = new THREE.PointLight('#ff9a42', 14, 13, 1.4); pl.position.set(0, 0.55, 0.7); pl.castShadow = true; g.add(pl);
  const hs = new THREE.Sprite(addBlend(new THREE.SpriteMaterial({ map: haloTex(), color: '#ff9640', opacity: 0.75 })));
  hs.position.set(0, 0.35, 0.35); hs.scale.setScalar(1.3); hs.layers.set(1); g.add(hs);
  g.light = pl;
  g.flicker = (t) => {
    const f = 1 + 0.16 * Math.sin(t * 23) + 0.08 * Math.cos(t * 37);
    fire.scale.set(1, f, 1);
    pl.intensity = 14 * (0.9 + 0.1 * f);
  };
  return g;
}

export function wallGear({ r = 0.7, teeth = 14, depth = 0.08, color = '#d6a449' } = {}) {
  const sh = new THREE.Shape();
  for (let i = 0; i < teeth * 2; i++) {
    const a = (i / (teeth * 2)) * Math.PI * 2;
    const rad = i % 2 === 0 ? r * 1.14 : r * 0.9;
    if (i === 0) sh.moveTo(Math.cos(a) * rad, Math.sin(a) * rad);
    else sh.lineTo(Math.cos(a) * rad, Math.sin(a) * rad);
  }
  sh.closePath();
  const hole = new THREE.Path(); hole.absarc(0, 0, r * 0.25, 0, Math.PI * 2, true); sh.holes.push(hole);
  const geo = new THREE.ExtrudeGeometry(sh, { depth, bevelEnabled: true, bevelThickness: 0.015, bevelSize: 0.015, bevelSegments: 1 });
  const m = new THREE.Mesh(geo, new THREE.MeshLambertMaterial({ color }));
  m.castShadow = m.receiveShadow = true;
  return m;
}
