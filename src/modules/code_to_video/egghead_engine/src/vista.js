// vista.js — holed walls, parallax window panoramas, and rich procedural backdrops (modern + fantasy).
import * as THREE from 'three';
import { rng, D } from './paint.js';
export { D };

export function holedWall(w, h, [x0, y0, x1, y1], mat) {
  const sh = new THREE.Shape();
  sh.moveTo(-w / 2, 0); sh.lineTo(w / 2, 0); sh.lineTo(w / 2, h); sh.lineTo(-w / 2, h); sh.closePath();
  const p = new THREE.Path();
  p.moveTo(x0, y0); p.lineTo(x0, y1); p.lineTo(x1, y1); p.lineTo(x1, y0); p.closePath();
  sh.holes.push(p);
  return new THREE.Mesh(new THREE.ShapeGeometry(sh), mat);
}

const VISTA_V = `varying vec3 vW; void main(){ vec4 w = modelMatrix * vec4(position, 1.0); vW = w.xyz; gl_Position = projectionMatrix * viewMatrix * w; }`;
const VISTA_F = `
uniform sampler2D map; uniform float yaw; uniform float az; uniform vec2 el; uniform float gain; varying vec3 vW;
void main(){
  vec3 d = normalize(vW - cameraPosition);
  float a = atan(d.x, d.z) - yaw; a = atan(sin(a), cos(a));
  float e = asin(clamp(d.y, -1.0, 1.0));
  vec2 uv = vec2(0.5 - a / az, clamp((e - el.x) / (el.y - el.x), 0.002, 0.998));
  gl_FragColor = vec4(texture2D(map, uv).rgb * gain, 1.0);
}`;

export function vistaMat(map, { yaw = 0, az = Math.PI / 2, el = [-0.2, 0.6], gain = 1 } = {}) {
  map.wrapS = THREE.RepeatWrapping;
  map.wrapT = THREE.ClampToEdgeWrapping;
  map.anisotropy = 8;
  return new THREE.ShaderMaterial({
    vertexShader: VISTA_V,
    fragmentShader: VISTA_F,
    uniforms: {
      map: { value: map },
      yaw: { value: yaw },
      az: { value: az },
      el: { value: new THREE.Vector2(...el) },
      gain: { value: gain },
    },
  });
}

function pano(w, h, azDeg, el0, el1) {
  const c = document.createElement('canvas'); c.width = w; c.height = h;
  return { c, g: c.getContext('2d'), w, h, s: w / azDeg, X: (r) => w * (0.5 + r / azDeg), Y: (e) => h * (1 - (e - el0) / (el1 - el0)) };
}
const eachWrap = (P, r, fn) => { for (const k of [-1, 0, 1]) fn(P.X(r) + k * P.w); };
function finish(P) { const t = new THREE.CanvasTexture(P.c); t.colorSpace = THREE.SRGBColorSpace; return t; }
const INK = 'rgba(16,18,48,.82)';

export function nightCityTex({ w = 2048, h = 1024, seed = 21 } = {}) {
  const P = pano(w, h, 90, -10, 35), { g, X, Y, s } = P, R = rng(seed);
  const H0 = 4.6;
  let gr = g.createLinearGradient(0, Y(35), 0, Y(H0));
  gr.addColorStop(0, D('#0c1250')); gr.addColorStop(0.45, D('#1c2f8e')); gr.addColorStop(0.8, D('#4257c4')); gr.addColorStop(1, D('#9a86dc'));
  g.fillStyle = gr; g.fillRect(0, 0, w, h);
  for (let i = 0; i < 650; i++) {
    const x = R() * w, e = H0 + 2 + R() * 30, big = R() < 0.05, r = (0.8 + R() * 1.6) * (big ? 1.8 : 1);
    g.globalAlpha = 0.35 + R() * 0.65; g.fillStyle = R() < 0.2 ? D('#ffe6b8') : D('#eef2ff');
    g.beginPath(); g.arc(x, Y(e), r, 0, 6.29); g.fill();
  }
  g.globalAlpha = 1;
  const MR = -2.0, ME = 12.0, mr = 2.0 * s;
  eachWrap(P, MR, (x) => {
    const halo = g.createRadialGradient(x, Y(ME), mr * 0.7, x, Y(ME), mr * 5.0);
    halo.addColorStop(0, 'rgba(214,226,255,.55)'); halo.addColorStop(0.4, 'rgba(170,190,255,.2)'); halo.addColorStop(1, 'rgba(150,170,255,0)');
    g.fillStyle = halo; g.fillRect(x - mr * 5, Y(ME) - mr * 5, mr * 10, mr * 10);
    g.fillStyle = D('#fff6dc'); g.beginPath(); g.arc(x, Y(ME), mr, 0, 6.29); g.fill();
    g.strokeStyle = D('#2a2f6a'); g.lineWidth = 3; g.stroke();
  });
  gr = g.createLinearGradient(0, Y(H0), 0, Y(-10)); gr.addColorStop(0, D('#394ea8')); gr.addColorStop(1, D('#141c56'));
  g.fillStyle = gr; g.fillRect(0, Y(H0), w, Y(-10) - Y(H0));
  for (let r = -45; r < 45; r += 1.4 + R() * 1.4) {
    const top = 0.5 + R() * 2.2, x = X(r), y = Y(top), ww = (0.9 + R() * 1.4) * s;
    g.fillStyle = D('#161c58'); g.strokeStyle = D('#090c30'); g.lineWidth = 3;
    g.beginPath(); g.rect(x, y, ww, Y(-10) - y); g.fill(); g.stroke();
    g.fillStyle = D('#ffc86a');
    for (let k = 0; k < 2; k++) if (R() < 0.6) g.fillRect(x + ww * (0.2 + k * 0.35), y + 0.3 * s, 0.16 * s, 0.22 * s);
  }
  return finish(P);
}

export function modernCityNightTex({ w = 2048, h = 1024, seed = 42 } = {}) {
  const P = pano(w, h, 90, -10, 35), { g, X, Y, s } = P, R = rng(seed);
  const gr = g.createLinearGradient(0, 0, 0, h);
  gr.addColorStop(0, D('#0f1646')); gr.addColorStop(0.55, D('#1f2f78')); gr.addColorStop(1, D('#493e86'));
  g.fillStyle = gr; g.fillRect(0, 0, w, h);
  for (let i = 0; i < 420; i++) {
    g.globalAlpha = 0.4 + R() * 0.55; g.fillStyle = D('#dce7ff');
    g.beginPath(); g.arc(R() * w, Y(6 + R() * 26), 1 + R() * 1.5, 0, 6.29); g.fill();
  }
  g.globalAlpha = 1;
  // Moonlight crescent
  eachWrap(P, 8, (x) => {
    const y = Y(16);
    g.fillStyle = D('#eef4ff'); g.beginPath(); g.arc(x, y, 2.1 * s, 0, 6.29); g.fill();
    g.fillStyle = D('#1a286a'); g.beginPath(); g.arc(x + 0.7 * s, y - 0.5 * s, 1.8 * s, 0, 6.29); g.fill();
  });
  // Layered modern skyscrapers
  for (const [col, minH, maxH, step] of [[D('#1b2458'), 4, 14, 3.2], [D('#131942'), 2, 11, 2.4]]) {
    for (let r = -45; r < 45; r += step) {
      const top = minH + R() * (maxH - minH), x = X(r), y = Y(top), ww = (1.6 + R() * 1.8) * s;
      g.fillStyle = col; g.strokeStyle = INK; g.lineWidth = 3;
      g.beginPath(); g.rect(x, y, ww, h - y); g.fill(); g.stroke();
      for (let yy = y + 14; yy < Y(-4); yy += 20) {
        for (let xx = x + 10; xx < x + ww - 10; xx += 18) {
          if (R() < 0.45) {
            g.fillStyle = R() < 0.35 ? D('#55e4ff') : D('#ffd57a');
            g.fillRect(xx, yy, 9, 11);
          }
        }
      }
    }
  }
  return finish(P);
}

export function dayGardenTex({ w = 2048, h = 1024, seed = 31 } = {}) {
  const P = pano(w, h, 90, -22, 23), { g, X, Y, s } = P, R = rng(seed);
  let gr = g.createLinearGradient(0, 0, 0, Y(0));
  gr.addColorStop(0, D('#2a7de0')); gr.addColorStop(0.55, D('#66b6f6')); gr.addColorStop(1, D('#d4f0ff'));
  g.fillStyle = gr; g.fillRect(0, 0, w, h);
  for (const [r, e, k] of [[-12, 13, 1.3], [3, 9, 0.8], [18, 14, 1.4], [-30, 11, 1.1]]) {
    eachWrap(P, r, (x) => {
      const u = s * k, y = Y(e);
      g.fillStyle = D('#ffffff'); g.strokeStyle = INK; g.lineWidth = 3;
      for (const [dx, dy, rr] of [[-1.6, 0, 1.0], [0, -0.7, 1.3], [1.6, 0, 1.0]]) {
        g.beginPath(); g.arc(x + dx * u, y + dy * u, rr * u, 0, 6.29); g.fill();
      }
    });
  }
  gr = g.createLinearGradient(0, Y(0), 0, h);
  gr.addColorStop(0, D('#8fd8ee')); gr.addColorStop(0.28, D('#78c962')); gr.addColorStop(1, D('#3f8f3a'));
  g.fillStyle = gr; g.fillRect(0, Y(0), w, h - Y(0));
  for (let i = 0; i < 40; i++) {
    const x = X(-45 + R() * 90), y = Y(-3 - R() * 14), u = (0.45 + R() * 0.4) * s;
    g.strokeStyle = INK; g.lineWidth = 3; g.fillStyle = D('#7a4a2a');
    g.fillRect(x - u * 0.14, y, u * 0.28, u * 1.1);
    g.fillStyle = D('#3f9a48'); g.beginPath(); g.arc(x, y, u * 0.8, 0, 6.29); g.fill(); g.stroke();
  }
  return finish(P);
}

export function enchantedForestTex({ w = 2048, h = 1024, seed = 67 } = {}) {
  const P = pano(w, h, 90, -15, 30), { g, X, Y, s } = P, R = rng(seed);
  const gr = g.createLinearGradient(0, 0, 0, h);
  gr.addColorStop(0, D('#101748')); gr.addColorStop(0.5, D('#21367a')); gr.addColorStop(1, D('#274762'));
  g.fillStyle = gr; g.fillRect(0, 0, w, h);
  eachWrap(P, 0, (x) => {
    const halo = g.createRadialGradient(x, Y(15), 20, x, Y(15), 4.5 * s);
    halo.addColorStop(0, 'rgba(200,224,255,0.6)'); halo.addColorStop(1, 'rgba(100,140,220,0)');
    g.fillStyle = halo; g.fillRect(x - 5 * s, Y(15) - 5 * s, 10 * s, 10 * s);
    g.fillStyle = D('#eef6ff'); g.beginPath(); g.arc(x, Y(15), 1.8 * s, 0, 6.29); g.fill();
  });
  for (const [col, count, sc] of [[D('#1e385c'), 38, 1.0], [D('#132242'), 32, 1.35]]) {
    for (let i = 0; i < count; i++) {
      const x = X(-45 + R() * 90), u = (1.2 + R() * 0.8) * s * sc, yb = h;
      g.fillStyle = col; g.strokeStyle = INK; g.lineWidth = 3;
      g.beginPath(); g.moveTo(x - u, yb); g.lineTo(x, Y(12 * sc - R() * 5)); g.lineTo(x + u, yb); g.closePath();
      g.fill(); g.stroke();
    }
  }
  for (let i = 0; i < 80; i++) {
    g.fillStyle = R() < 0.6 ? D('#ffe07a') : D('#78f5d0');
    g.globalAlpha = 0.55 + R() * 0.4;
    g.beginPath(); g.arc(R() * w, Y(-8 + R() * 20), 2 + R() * 3, 0, 6.29); g.fill();
  }
  g.globalAlpha = 1;
  return finish(P);
}

export function stormySeaTex({ w = 2048, h = 1024, seed = 88 } = {}) {
  const P = pano(w, h, 90, -15, 30), { g, X, Y, s } = P, R = rng(seed);
  const gr = g.createLinearGradient(0, 0, 0, Y(2));
  gr.addColorStop(0, D('#10153a')); gr.addColorStop(0.6, D('#25346e')); gr.addColorStop(1, D('#4e5d9e'));
  g.fillStyle = gr; g.fillRect(0, 0, w, Y(2));
  for (let i = 0; i < 24; i++) {
    const x = X(-45 + R() * 90), y = Y(6 + R() * 18);
    g.fillStyle = i % 2 ? D('#283364') : D('#394886');
    g.beginPath(); g.ellipse(x, y, 4 * s, 1.3 * s, 0, 0, 6.29); g.fill();
  }
  const wg = g.createLinearGradient(0, Y(2), 0, h);
  wg.addColorStop(0, D('#27477a')); wg.addColorStop(1, D('#121f45'));
  g.fillStyle = wg; g.fillRect(0, Y(2), w, h - Y(2));
  g.strokeStyle = D('#9cc2ff'); g.lineWidth = 3;
  for (let i = 0; i < 180; i++) {
    const x = R() * w, y = Y(-12 + R() * 13);
    g.globalAlpha = 0.2 + R() * 0.35;
    g.beginPath(); g.moveTo(x, y); g.lineTo(x + 25 + R() * 45, y - 3); g.stroke();
  }
  g.globalAlpha = 1;
  return finish(P);
}

export function cloudSkyTex({ w = 2048, h = 1024, seed = 91 } = {}) {
  const P = pano(w, h, 90, -18, 34), { g, X, Y, s } = P, R = rng(seed);
  // Deep twilight indigo sky warming gently toward golden-apricot cloud horizon (kept under HDR bloom 1.0!)
  const gr = g.createLinearGradient(0, 0, 0, Y(-2));
  gr.addColorStop(0, D('#0b1340'));
  gr.addColorStop(0.48, D('#1f3478'));
  gr.addColorStop(0.80, D('#4e5fa6'));
  gr.addColorStop(1, D('#b88554'));
  g.fillStyle = gr; g.fillRect(0, 0, w, h);

  // Stars in upper sky
  for (let i = 0; i < 520; i++) {
    const x = R() * w, e = 6 + R() * 27;
    const big = R() < 0.06;
    g.globalAlpha = (0.35 + R() * 0.65) * Math.min(1, (e - 4) / 12);
    g.fillStyle = R() < 0.35 ? D('#ffd98c') : D('#e2ebff');
    g.beginPath(); g.arc(x, Y(e), (0.9 + R() * 1.5) * (big ? 1.8 : 1), 0, 6.29); g.fill();
  }
  g.globalAlpha = 1;

  // Soft warm crescent moon halo (subtle luminance so horizon stays crisp)
  eachWrap(P, -4.0, (x) => {
    const ym = Y(16);
    const halo = g.createRadialGradient(x, ym, 16, x, ym, 4.2 * s);
    halo.addColorStop(0, 'rgba(235,215,168,0.45)');
    halo.addColorStop(0.45, 'rgba(210,175,115,0.16)');
    halo.addColorStop(1, 'rgba(200,165,110,0)');
    g.fillStyle = halo; g.fillRect(x - 5 * s, ym - 5 * s, 10 * s, 10 * s);
    g.fillStyle = D('#ebe2c2'); g.beginPath(); g.arc(x, ym, 1.75 * s, 0, 6.29); g.fill();
  });

  // Layered fluffy sea of clouds across lower sky & horizon (controlled luminance)
  const cloudBands = [
    { elev: -1.5, n: 26, col: D('#8e9ad0'), hi: D('#d2b494'), sc: 1.45 },
    { elev: -6.5, n: 28, col: D('#a4afd8'), hi: D('#dfd0bc'), sc: 1.7 },
    { elev: -12.0, n: 30, col: D('#7a87ba'), hi: D('#c4a68c'), sc: 2.0 },
  ];
  for (const band of cloudBands) {
    for (let i = 0; i < band.n; i++) {
      const r = -45 + (i / band.n) * 90 + (R() - 0.5) * 4;
      eachWrap(P, r, (x) => {
        const y = Y(band.elev + (R() - 0.5) * 2.2);
        const u = s * band.sc * (0.75 + R() * 0.5);
        g.fillStyle = band.col;
        g.beginPath(); g.ellipse(x, y, u * 2.3, u * 1.15, 0, 0, 6.29); g.fill();
        g.fillStyle = band.hi;
        g.beginPath(); g.ellipse(x - u * 0.4, y - u * 0.35, u * 1.4, u * 0.78, 0, 0, 6.29); g.fill();
      });
    }
  }
  return finish(P);
}

export function starryCosmosTex({ w = 2048, h = 1024, seed = 97 } = {}) {
  const P = pano(w, h, 90, -14, 34), { g, X, Y, s } = P, R = rng(seed);
  const gr = g.createLinearGradient(0, 0, 0, h);
  gr.addColorStop(0, D('#070b2e'));
  gr.addColorStop(0.5, D('#182468'));
  gr.addColorStop(0.85, D('#2c246e'));
  gr.addColorStop(1, D('#121844'));
  g.fillStyle = gr; g.fillRect(0, 0, w, h);

  // Soft aurora / nebula ribbons
  for (const [e0, col, a] of [[18, '#46e5ff', 0.14], [10, '#c084fc', 0.16], [5, '#ffd87a', 0.10]]) {
    g.strokeStyle = col; g.globalAlpha = a; g.lineWidth = 42; g.lineCap = 'round';
    g.beginPath();
    for (let x = 0; x <= w; x += 32) {
      const y = Y(e0 + Math.sin(x * 0.008 + e0) * 3.5);
      x === 0 ? g.moveTo(x, y) : g.lineTo(x, y);
    }
    g.stroke();
  }
  g.globalAlpha = 1;

  for (let i = 0; i < 900; i++) {
    const x = R() * w, y = R() * h;
    g.globalAlpha = 0.28 + R() * 0.72;
    g.fillStyle = R() < 0.25 ? D('#ffd98a') : (R() < 0.5 ? D('#9ee8ff') : D('#ffffff'));
    g.beginPath(); g.arc(x, y, 0.7 + R() * 1.9, 0, 6.29); g.fill();
  }
  g.globalAlpha = 1;

  // Ringed planet + warm moon
  eachWrap(P, 11, (x) => {
    const py = Y(16);
    g.fillStyle = D('#e89f5c'); g.beginPath(); g.arc(x, py, 1.9 * s, 0, 6.29); g.fill();
    g.strokeStyle = D('#ffd89a'); g.lineWidth = 6;
    g.beginPath(); g.ellipse(x, py, 3.8 * s, 0.85 * s, -0.25, 0, 6.29); g.stroke();
  });
  return finish(P);
}

export function desertDuskTex({ w = 2048, h = 1024, seed = 103 } = {}) {
  const P = pano(w, h, 90, -16, 30), { g, X, Y, s } = P, R = rng(seed);
  const gr = g.createLinearGradient(0, 0, 0, Y(1));
  gr.addColorStop(0, D('#121a52'));
  gr.addColorStop(0.45, D('#5a3974'));
  gr.addColorStop(0.82, D('#d46e4b'));
  gr.addColorStop(1, D('#f4ba6a'));
  g.fillStyle = gr; g.fillRect(0, 0, w, Y(1) + 4);

  for (let i = 0; i < 280; i++) {
    g.globalAlpha = 0.3 + R() * 0.55; g.fillStyle = D('#fff2d2');
    g.beginPath(); g.arc(R() * w, Y(8 + R() * 20), 0.9 + R() * 1.4, 0, 6.29); g.fill();
  }
  g.globalAlpha = 1;

  // Sun/moon disc low near dunes
  eachWrap(P, -6, (x) => {
    const sy = Y(8);
    g.fillStyle = D('#ffe39f'); g.beginPath(); g.arc(x, sy, 2.4 * s, 0, 6.29); g.fill();
  });

  // Layered desert dunes & distant pyramid silhouette
  for (const [baseE, amp, col] of [[3.5, 2.2, D('#8c5134')], [1.0, 1.8, D('#a8653e')], [-2.5, 1.6, D('#c27d4a')]]) {
    g.fillStyle = col; g.beginPath(); g.moveTo(0, h);
    for (let x = 0; x <= w; x += 24) {
      const y = Y(baseE + Math.sin(x * 0.005 + amp) * amp);
      g.lineTo(x, y);
    }
    g.lineTo(w, h); g.closePath(); g.fill();
  }
  eachWrap(P, 14, (x) => {
    const py = Y(1.2), u = 4.5 * s;
    g.fillStyle = D('#703e28'); g.beginPath();
    g.moveTo(x - u, py); g.lineTo(x, py - u * 0.72); g.lineTo(x + u, py); g.closePath(); g.fill();
  });
  return finish(P);
}

export function morningStreetMistTex({ w = 2048, h = 1024, seed = 115 } = {}) {
  const P = pano(w, h, 90, -14, 30), { g, X, Y, s } = P, R = rng(seed);
  // Melancholic cold morning slate-blue sky warming to amber sunrise near horizon
  const gr = g.createLinearGradient(0, 0, 0, Y(0));
  gr.addColorStop(0, D('#24345c'));
  gr.addColorStop(0.50, D('#546894'));
  gr.addColorStop(0.84, D('#b58874'));
  gr.addColorStop(1, D('#f2be7a'));
  g.fillStyle = gr; g.fillRect(0, 0, w, h);

  // Soft low morning sun glow
  eachWrap(P, 9, (x) => {
    const sy = Y(5.5);
    const halo = g.createRadialGradient(x, sy, 14, x, sy, 5.5 * s);
    halo.addColorStop(0, 'rgba(255, 226, 158, 0.72)');
    halo.addColorStop(0.45, 'rgba(242, 180, 108, 0.25)');
    halo.addColorStop(1, 'rgba(242, 180, 108, 0)');
    g.fillStyle = halo; g.fillRect(x - 6 * s, sy - 6 * s, 12 * s, 12 * s);
  });

  // Distant silhouettes of apartment buildings & utility poles in morning fog
  for (let r = -45; r < 45; r += 3.0) {
    const top = 1.5 + R() * 8.0, x = X(r), y = Y(top), ww = (2.0 + R() * 2.2) * s;
    g.fillStyle = D('#2f3c5c'); g.strokeStyle = INK; g.lineWidth = 2.5;
    g.fillRect(x, y, ww, h - y); g.strokeRect(x, y, ww, h - y);
    for (let yy = y + 18; yy < Y(-4); yy += 24) {
      for (let xx = x + 12; xx < x + ww - 14; xx += 22) {
        if (R() < 0.22) {
          g.fillStyle = D('#ffd98c'); g.fillRect(xx, yy, 9, 12);
        }
      }
    }
  }
  // Low drifting mist veil at street level
  const mist = g.createLinearGradient(0, Y(3), 0, h);
  mist.addColorStop(0, 'rgba(186, 204, 232, 0)');
  mist.addColorStop(0.55, 'rgba(186, 204, 232, 0.28)');
  mist.addColorStop(1, 'rgba(130, 148, 178, 0.42)');
  g.fillStyle = mist; g.fillRect(0, Y(3), w, h - Y(3));
  return finish(P);
}

export function cityStreetDayTex({ w = 2048, h = 1024, seed = 127 } = {}) {
  const P = pano(w, h, 90, -16, 28), { g, X, Y, s } = P, R = rng(seed);
  const gr = g.createLinearGradient(0, 0, 0, Y(-2));
  gr.addColorStop(0, D('#4e7ec2'));
  gr.addColorStop(0.65, D('#8ab4e6'));
  gr.addColorStop(1, D('#e6c99e'));
  g.fillStyle = gr; g.fillRect(0, 0, w, h);

  // Urban storefronts, residential blocks & street trees passing outside bus windows
  for (let r = -45; r < 45; r += 3.2) {
    const top = 3 + R() * 11, x = X(r), y = Y(top), ww = (2.4 + R() * 1.8) * s;
    const cols = ['#8c6e5c', '#6e7e98', '#9c866e', '#586c8a'];
    g.fillStyle = D(cols[Math.floor(R() * cols.length)]);
    g.strokeStyle = INK; g.lineWidth = 3;
    g.fillRect(x, y, ww, h - y); g.strokeRect(x, y, ww, h - y);
    for (let yy = y + 18; yy < Y(-6); yy += 28) {
      for (let xx = x + 12; xx < x + ww - 16; xx += 24) {
        g.fillStyle = R() < 0.35 ? D('#cbe4ff') : D('#394c6e');
        g.fillRect(xx, yy, 13, 18);
      }
    }
  }
  for (let i = 0; i < 24; i++) {
    const x = X(-44 + i * 3.8), y = Y(-4);
    g.fillStyle = D('#3e7d4a'); g.strokeStyle = INK; g.lineWidth = 2.5;
    g.beginPath(); g.arc(x, y, 1.35 * s, 0, 6.29); g.fill(); g.stroke();
  }
  return finish(P);
}

export function schoolCourtyardTex({ w = 2048, h = 1024, seed = 139 } = {}) {
  const P = pano(w, h, 90, -18, 26), { g, X, Y, s } = P, R = rng(seed);
  const gr = g.createLinearGradient(0, 0, 0, Y(0));
  gr.addColorStop(0, D('#4c87cc'));
  gr.addColorStop(0.7, D('#96c8f4'));
  gr.addColorStop(1, D('#e8f2dc'));
  g.fillStyle = gr; g.fillRect(0, 0, w, Y(0));
  g.fillStyle = D('#558f4c'); g.fillRect(0, Y(0), w, h - Y(0));
  // Courtyard trees & warm brick wing
  for (let i = 0; i < 22; i++) {
    const x = X(-42 + i * 4.0 + R()), u = (1.1 + R() * 0.5) * s, y = Y(-1 - R() * 4);
    g.fillStyle = D('#70482e'); g.fillRect(x - u * 0.14, y, u * 0.28, u * 1.4);
    g.fillStyle = D('#3f8e4a'); g.strokeStyle = INK; g.lineWidth = 2.5;
    g.beginPath(); g.arc(x, y, u * 0.9, 0, 6.29); g.fill(); g.stroke();
  }
  return finish(P);
}

export function rainyNightStreetTex({ w = 2048, h = 1024, seed = 149 } = {}) {
  const P = pano(w, h, 90, -12, 32), { g, X, Y, s } = P, R = rng(seed);
  const gr = g.createLinearGradient(0, 0, 0, h);
  gr.addColorStop(0, D('#0a102b'));
  gr.addColorStop(0.55, D('#18244d'));
  gr.addColorStop(1, D('#293864'));
  g.fillStyle = gr; g.fillRect(0, 0, w, h);

  for (let r = -45; r < 45; r += 2.8) {
    const top = 3 + R() * 12, x = X(r), y = Y(top), ww = (2.0 + R() * 2.0) * s;
    g.fillStyle = D('#131b38'); g.strokeStyle = D('#080c1e'); g.lineWidth = 3;
    g.fillRect(x, y, ww, h - y); g.strokeRect(x, y, ww, h - y);
    for (let yy = y + 18; yy < Y(-4); yy += 24) {
      for (let xx = x + 10; xx < x + ww - 14; xx += 20) {
        if (R() < 0.28) {
          g.fillStyle = R() < 0.7 ? D('#ffcf70') : D('#7cd2ff');
          g.fillRect(xx, yy, 9, 13);
        }
      }
    }
  }
  // Falling diagonal rain streaks baked softly into night sky backdrop
  g.strokeStyle = 'rgba(176, 210, 255, 0.24)'; g.lineWidth = 2;
  for (let i = 0; i < 240; i++) {
    const rx = R() * w, ry = R() * h;
    g.beginPath(); g.moveTo(rx, ry); g.lineTo(rx - 14, ry + 54); g.stroke();
  }
  return finish(P);
}
