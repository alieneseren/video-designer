// sets/index.js — 16 modular 3D Three.js sets (7 Modern/What-If + 9 Fairy-Tale/Fantasy/Atmospheric).
// Every set enforces: non-black shadows, warm+cool balance, 1 visible HDR light source, real shadows, vista panoramas.
import * as THREE from 'three';
import { stoneTex, woodTex, carpetTex, wallTex, ciniTex, frizTex, painted, flat } from '../paint.js';
import { holedWall, vistaMat, nightCityTex, modernCityNightTex, dayGardenTex, enchantedForestTex, stormySeaTex, cloudSkyTex, starryCosmosTex, desertDuskTex, morningStreetMistTex, cityStreetDayTex, schoolCourtyardTex, rainyNightStreetTex } from '../vista.js';
import { kandil, voussoirArch, deskLamp, pendantLamp, teaGlassSet, monitorScreen, bookshelf, fireplace, wallGear, HDR } from '../props.js';
import { beam, glow, Smoke } from '../fx.js';

export const AVAILABLE_SETS = [
  'bedroom_desk', 'kitchen_tea', 'cafe_okey', 'office_boardroom', 'server_corridor', 'world_podium', 'neon_rooftop',
  'bus_stop_morning', 'city_bus_interior', 'school_classroom', 'park_morning_run', 'rainy_street_night', 'bedroom_night',
  'neighborhood_street',
  'fireplace_library', 'clockmaker_workshop', 'forest_clearing', 'castle_hall', 'village_square', 'stormy_lighthouse',
  'cloud_tower', 'starry_observatory', 'ancient_desert',
  'wild_west_town', 'historic_bridge', 'rooftop_moon_workshop',
];

const _sightBox = new THREE.Box3();
const _sightCenter = new THREE.Vector3();
const _sightSize = new THREE.Vector3();
const _sightRayDir = new THREE.Vector3();
const _sightToMesh = new THREE.Vector3();
const _sightProj = new THREE.Vector3();

/**
 * Sight-line culling: hides cullable foreground buildings/walls lying strictly between camPos and lookPos
 * (or clipping inside camera near field) on the current frame, restoring everything else first.
 */
export function cullSightlineObstructions(setGroup, camPos, lookPos) {
  if (!setGroup || !camPos || !lookPos) return;
  const distCamLook = camPos.distanceTo(lookPos);
  _sightRayDir.copy(lookPos).sub(camPos);
  if (distCamLook > 1e-4) _sightRayDir.divideScalar(distCamLook);

  setGroup.traverse((obj) => {
    if (!obj.isMesh || !obj.userData || !obj.userData.cullable) return;
    obj.visible = true;
    if (distCamLook < 0.5) return;
    _sightBox.setFromObject(obj);
    _sightBox.getCenter(_sightCenter);
    _sightBox.getSize(_sightSize);
    const radius = Math.max(0.45, Math.min(2.6, Math.max(_sightSize.x, _sightSize.z) * 0.48));
    const camToObj = camPos.distanceTo(_sightCenter);
    if (camToObj < Math.max(1.25, radius * 0.85)) {
      obj.visible = false;
      return;
    }
    _sightToMesh.copy(_sightCenter).sub(camPos);
    const tAlong = _sightToMesh.dot(_sightRayDir);
    if (tAlong > 0.35 && tAlong < distCamLook - 0.55) {
      _sightProj.copy(camPos).addScaledVector(_sightRayDir, tAlong);
      const perp = _sightCenter.distanceTo(_sightProj);
      if (perp < radius * 0.92) {
        obj.visible = false;
      }
    }
  });
}

function _extractLightHexes(lightGroup, fallbackSun = '#ffd699', fallbackHemi = '#b8cff8') {
  let sunHex = fallbackSun;
  let hemiHex = fallbackHemi;
  if (lightGroup && Array.isArray(lightGroup.children)) {
    for (const ch of lightGroup.children) {
      if (ch.isHemisphereLight && ch.color) {
        hemiHex = '#' + ch.color.getHexString();
      } else if ((ch.isSpotLight || ch.isDirectionalLight) && ch.color) {
        sunHex = '#' + ch.color.getHexString();
      }
    }
  }
  return { sunHex, hemiHex };
}

function enableShadows(g) {
  g.traverse((o) => {
    if (!o.isMesh || o.isInstancedMesh) return;
    if (o.material && o.material.isMeshLambertMaterial) o.receiveShadow = true;
    if (/Box|Cylinder|Extrude|Lathe|Torus/.test(o.geometry.type) && !o.userData.noShadow) {
      o.castShadow = true;
    }
  });
}

function addBox(g, sx, sy, sz, x, y, z, mat) {
  const m = new THREE.Mesh(new THREE.BoxGeometry(sx, sy, sz), mat);
  m.position.set(x, y, z);
  g.add(m);
  return m;
}

function addTable(g, x, z, { w = 1.6, d = 0.85, h = 0.76, color = '#9c6638' } = {}) {
  const mat = painted(woodTex({ base: color, rep: [1, 1] }));
  addBox(g, w, 0.08, d, x, h - 0.04, z, mat);
  for (const dx of [-w * 0.42, w * 0.42]) {
    for (const dz of [-d * 0.4, d * 0.4]) {
      const leg = new THREE.Mesh(new THREE.CylinderGeometry(0.035, 0.03, h - 0.06, 8), mat);
      leg.position.set(x + dx, (h - 0.06) / 2, z + dz);
      g.add(leg);
    }
  }
}

function addWallWindow(g, x, y, z, w, h, texFn, camHint, frameColor = '#584438') {
  const frameM = flat(frameColor);
  addBox(g, w + 0.24, 0.12, 0.2, x, y + h / 2 + 0.04, z + 0.04, frameM);
  addBox(g, w + 0.34, 0.1, 0.28, x, y - h / 2 - 0.04, z + 0.06, frameM);
  addBox(g, 0.1, h + 0.12, 0.2, x - w / 2 - 0.04, y, z + 0.04, frameM);
  addBox(g, 0.1, h + 0.12, 0.2, x + w / 2 + 0.04, y, z + 0.04, frameM);
  addBox(g, 0.05, h, 0.08, x, y, z + 0.05, frameM);
  const yaw = Math.atan2(x - camHint[0], z - camHint[2]);
  const pane = new THREE.Mesh(new THREE.PlaneGeometry(w, h), vistaMat(texFn(), { yaw, az: Math.PI / 2, gain: 1.25 }));
  pane.position.set(x, y, z + 0.03);
  g.add(pane);
  return pane;
}

function createRoomShell(g, { w = 10, h = 6, d = 10, floorMat, wallMat, sideMat, ceilMat, trimColor = '#d6b87c' }) {
  const fl = new THREE.Mesh(new THREE.PlaneGeometry(w, d), floorMat);
  fl.rotation.x = -Math.PI / 2; fl.receiveShadow = true; g.add(fl);
  const cl = new THREE.Mesh(new THREE.PlaneGeometry(w, d), ceilMat || flat('#4a4468'));
  cl.rotation.x = Math.PI / 2; cl.position.y = h; g.add(cl);

  const mkWall = (ww, hh, x, y, z, ry, mat) => {
    const m = new THREE.Mesh(new THREE.PlaneGeometry(ww, hh), mat);
    m.position.set(x, y, z); m.rotation.y = ry; m.receiveShadow = true; g.add(m); return m;
  };
  mkWall(w, h, 0, h / 2, -d / 2, 0, wallMat);
  mkWall(d, h, -w / 2, h / 2, 0, Math.PI / 2, sideMat || wallMat);
  mkWall(d, h, w / 2, h / 2, 0, -Math.PI / 2, sideMat || wallMat);

  if (trimColor) {
    const tm = flat(trimColor);
    addBox(g, w, 0.18, 0.08, 0, 0.09, -d / 2 + 0.04, tm);
    addBox(g, 0.08, 0.18, d, -w / 2 + 0.04, 0.09, 0, tm);
    addBox(g, 0.08, 0.18, d, w / 2 - 0.04, 0.09, 0, tm);
  }
}

function keySpotLight(color, intensity, pos, target, angle = 0.65) {
  const l = new THREE.SpotLight(color, intensity, 0, angle, 0.45, 0);
  l.position.set(...pos); l.target.position.set(...target); l.castShadow = true;
  l.shadow.mapSize.set(1024, 1024); l.shadow.camera.near = 1; l.shadow.camera.far = 40;
  l.shadow.bias = -0.0007; l.shadow.normalBias = 0.03; l.shadow.radius = 3;
  return l;
}

const CUSTOM_VISTAS = {
  night_city: modernCityNightTex,
  night_arch: nightCityTex,
  day_city: cityStreetDayTex,
  morning_mist: morningStreetMistTex,
  school: schoolCourtyardTex,
  rainy: rainyNightStreetTex,
  garden: dayGardenTex,
  forest: enchantedForestTex,
  ocean: stormySeaTex,
  clouds: cloudSkyTex,
  cosmos: starryCosmosTex,
  desert: desertDuskTex,
};

function makeCustomFloorMat(kind, baseColor) {
  const col = baseColor || '#7a5438';
  if (kind === 'stone' || kind === 'tile' || kind === 'asphalt') {
    return painted(stoneTex({ base: col, rep: [4, 4] }));
  }
  if (kind === 'carpet' || kind === 'rug') {
    return painted(carpetTex({ base: col, border: '#eab308', accent: '#ffffff', rep: [2, 2] }));
  }
  if (kind === 'grass') {
    return painted(stoneTex({ base: baseColor || '#2f6a3b', rep: [5, 5] }));
  }
  return painted(woodTex({ base: col, rep: [2, 2] }));
}

function makeSignBoard(text, bgHex = '#1e293b', borderHex = '#f59e0b', textHex = '#f8fafc', w = 1.6, h = 0.56) {
  const grp = new THREE.Group();
  const c = document.createElement('canvas');
  c.width = 512;
  c.height = 192;
  const ctx = c.getContext('2d');
  ctx.fillStyle = bgHex;
  ctx.fillRect(0, 0, 512, 192);
  ctx.strokeStyle = borderHex;
  ctx.lineWidth = 14;
  ctx.strokeRect(10, 10, 492, 172);
  ctx.fillStyle = textHex;
  ctx.font = '900 54px "Arial Black", sans-serif';
  ctx.textAlign = 'center';
  ctx.textBaseline = 'middle';
  ctx.fillText(String(text || 'SAHNE').slice(0, 26), 256, 98, 460);
  const tex = new THREE.CanvasTexture(c);
  tex.colorSpace = THREE.SRGBColorSpace;
  addBox(grp, w + 0.08, h + 0.08, 0.08, 0, 0, -0.02, flat(borderHex));
  const face = new THREE.Mesh(
    new THREE.PlaneGeometry(w, h),
    new THREE.MeshBasicMaterial({ map: tex }),
  );
  face.position.set(0, 0, 0.03);
  face.userData.noShadow = true;
  grp.add(face);
  return grp;
}

function addCustomPropItem(g, L, ticks, item) {
  if (!item || typeof item !== 'object') return;
  const kind = String(item.kind || 'box').toLowerCase();
  const pos = Array.isArray(item.pos) ? item.pos : [0, 0, -2];
  const sz = Array.isArray(item.size) ? item.size : [0.8, 0.8, 0.8];
  const px = Number(pos[0] || 0), py = Number(pos[1] || 0), pz = Number(pos[2] || -2);
  const sx = Math.max(0.05, Number(sz[0] || 0.8)), sy = Math.max(0.05, Number(sz[1] || 0.8)), szd = Math.max(0.05, Number(sz[2] || 0.8));
  const rotY = Number(item.rotY || 0);
  const col = item.color || '#8a5a3a';
  const acc = item.accent || '#fbbf24';

  const holder = new THREE.Group();
  holder.position.set(px, py, pz);
  holder.rotation.y = rotY;

  if (kind === 'table') {
    addTable(holder, 0, 0, { w: sx, d: szd, h: sy, color: col });
  } else if (kind === 'chair') {
    const mat = flat(col);
    addBox(holder, sx, 0.06, szd, 0, sy * 0.5, 0, mat);
    addBox(holder, sx, sy * 0.5, 0.06, 0, sy * 0.78, -szd * 0.45, mat);
    for (const dx of [-sx * 0.4, sx * 0.4]) {
      for (const dz of [-szd * 0.4, szd * 0.4]) {
        addBox(holder, 0.06, sy * 0.5, 0.06, dx, sy * 0.25, dz, mat);
      }
    }
  } else if (kind === 'bench') {
    const mat = painted(woodTex({ base: col, rep: [1, 1] }));
    addBox(holder, sx, 0.08, szd, 0, 0.45, 0, mat);
    addBox(holder, sx, 0.44, 0.07, 0, 0.72, -szd * 0.44, mat);
    addBox(holder, 0.09, 0.45, szd * 0.86, -sx * 0.42, 0.225, 0, flat('#1e293b'));
    addBox(holder, 0.09, 0.45, szd * 0.86, sx * 0.42, 0.225, 0, flat('#1e293b'));
  } else if (kind === 'desk_lamp') {
    const lamp = deskLamp({ shadeColor: col, light: 10, range: 9 });
    holder.add(lamp);
    ticks.push((t) => lamp.flicker(t));
  } else if (kind === 'pendant_lamp') {
    const pl = pendantLamp({ shadeColor: col, light: 12, range: 11 });
    holder.add(pl);
  } else if (kind === 'bookshelf') {
    holder.add(bookshelf({ w: sx, h: sy, d: szd, rows: 4, seed: Math.round((px + 10) * 7) }));
  } else if (kind === 'fireplace') {
    const fp = fireplace({ w: sx, h: sy });
    holder.add(fp);
    ticks.push((t) => fp.tick(t));
  } else if (kind === 'monitor') {
    holder.add(monitorScreen({ w: sx, h: sy, glow: acc }));
  } else if (kind === 'arch') {
    holder.add(voussoirArch({ span: sx, h: sy, color: col }));
  } else if (kind === 'bed') {
    addBox(holder, sx, sy * 0.55, szd, 0, sy * 0.275, 0, flat('#4a3228'));
    addBox(holder, sx * 0.94, sy * 0.28, szd * 0.94, 0, sy * 0.62, 0, flat(col));
    addBox(holder, sx * 0.76, sy * 0.22, szd * 0.24, 0, sy * 0.84, -szd * 0.34, flat('#f8fafc'));
  } else if (kind === 'counter') {
    addBox(holder, sx, sy, szd, 0, sy / 2, 0, flat(col));
    addBox(holder, sx + 0.08, 0.08, szd + 0.08, 0, sy + 0.04, 0, flat(acc));
  } else if (kind === 'door') {
    addBox(holder, sx, sy, 0.12, 0, sy / 2, 0, flat(col));
    const knob = new THREE.Mesh(new THREE.SphereGeometry(0.045, 10, 10), flat(acc));
    knob.position.set(sx * 0.34, sy * 0.48, 0.08);
    holder.add(knob);
  } else if (kind === 'rug') {
    const rm = new THREE.Mesh(new THREE.PlaneGeometry(sx, szd), painted(carpetTex({ base: col, border: acc, accent: '#ffffff', rep: [1, 1] })));
    rm.rotation.x = -Math.PI / 2;
    rm.position.y = 0.015;
    rm.receiveShadow = true;
    holder.add(rm);
  } else if (kind === 'tree') {
    const trunk = new THREE.Mesh(new THREE.CylinderGeometry(sx * 0.16, sx * 0.22, sy * 0.45, 10), flat('#5a3921'));
    trunk.position.y = sy * 0.225;
    holder.add(trunk);
    const crown = new THREE.Mesh(new THREE.SphereGeometry(sx * 0.72, 14, 12), flat(col || '#2c6b3f'));
    crown.position.y = sy * 0.68;
    holder.add(crown);
  } else if (kind === 'streetlight') {
    const pole = new THREE.Mesh(new THREE.CylinderGeometry(0.05, 0.07, sy, 10), flat('#22283a'));
    pole.position.y = sy / 2;
    holder.add(pole);
    const bulb = new THREE.Mesh(new THREE.SphereGeometry(0.18, 12, 12), new THREE.MeshBasicMaterial({ color: acc }));
    bulb.position.set(0.32, sy, 0);
    bulb.userData.noShadow = true;
    holder.add(bulb);
    const pl = new THREE.PointLight(acc, 5.5, 9.0);
    pl.position.set(0.32, sy - 0.1, 0);
    L.add(pl);
  } else if (kind === 'building') {
    const b = addBox(holder, sx, sy, szd, 0, sy / 2, 0, flat(col || '#2c3a5e'));
    b.userData.cullable = true;
    for (let r = 0; r < 3; r++) {
      for (let cI = -1; cI <= 1; cI += 2) {
        const win = new THREE.Mesh(new THREE.PlaneGeometry(sx * 0.22, sy * 0.12), new THREE.MeshBasicMaterial({ color: acc }));
        win.position.set(cI * sx * 0.22, sy * (0.28 + r * 0.24), szd * 0.51);
        win.userData.noShadow = true;
        holder.add(win);
      }
    }
  } else if (kind === 'cylinder') {
    const m = new THREE.Mesh(new THREE.CylinderGeometry(sx * 0.5, sx * 0.5, sy, 16), flat(col));
    m.position.y = sy / 2;
    holder.add(m);
  } else if (kind === 'sphere') {
    const m = new THREE.Mesh(new THREE.SphereGeometry(sx * 0.5, 16, 14), flat(col));
    m.position.y = sx * 0.5;
    holder.add(m);
  } else if (kind === 'cone') {
    const m = new THREE.Mesh(new THREE.ConeGeometry(sx * 0.5, sy, 16), flat(col));
    m.position.y = sy / 2;
    holder.add(m);
  } else if (kind === 'crystal') {
    const m = new THREE.Mesh(
      new THREE.OctahedronGeometry(sx * 0.5, 0),
      new THREE.MeshBasicMaterial({ color: col || '#38bdf8' }),
    );
    m.position.y = sy * 0.5;
    m.userData.noShadow = true;
    holder.add(m);
    ticks.push((t) => { m.rotation.y = t * 1.4; m.position.y = sy * 0.5 + Math.sin(t * 2.5) * 0.08; });
  } else if (kind === 'portal_ring') {
    const m = new THREE.Mesh(
      new THREE.TorusGeometry(sx * 0.5, 0.11, 12, 32),
      new THREE.MeshBasicMaterial({ color: acc || '#38bdf8' }),
    );
    m.position.y = sx * 0.55;
    m.userData.noShadow = true;
    holder.add(m);
    ticks.push((t) => { m.rotation.z = t * 1.1; });
  } else if (kind === 'sign_board') {
    holder.add(makeSignBoard(item.text || 'HOŞ GELDİNİZ', col || '#1e293b', acc || '#fbbf24', '#ffffff', sx, sy));
  } else {
    addBox(holder, sx, sy, szd, 0, sy / 2, 0, flat(col));
  }
  g.add(holder);
}

export function buildCustomSet(scene, customSpec = {}, offsetX = 0, _setEvents = {}) {
  const g = new THREE.Group(); g.position.x = offsetX; scene.add(g);
  const L = new THREE.Group(); L.position.x = offsetX; scene.add(L);
  const ticks = [];
  const spec = customSpec && typeof customSpec === 'object' ? customSpec : {};
  const mode = String(spec.mode || 'indoor').toLowerCase();
  const lg = spec.lighting && typeof spec.lighting === 'object' ? spec.lighting : {};

  let look = {
    sat: Number(lg.sat ?? 1.14),
    contrast: Number(lg.contrast ?? 1.08),
    vignette: Number(lg.vignette ?? 0.22),
    lift: [0.05, 0.048, 0.085],
    bloom: Number(lg.bloom ?? 0.85),
    focus: 4.5,
    coc: 2.0,
    range: 6,
  };

  if (mode === 'outdoor') {
    const skyTop = spec.sky_top || '#172554';
    const skyBot = spec.sky_bottom || '#60a5fa';
    const vistaTex = vistaMat(
      spec.window_vista && CUSTOM_VISTAS[spec.window_vista]
        ? CUSTOM_VISTAS[spec.window_vista]()
        : cityStreetDayTex(),
      { yaw: 0, az: Math.PI / 2, gain: 1.25 },
    );
    const fl = new THREE.Mesh(new THREE.PlaneGeometry(18, 16), makeCustomFloorMat(spec.floor_mat || 'stone', spec.floor_color || '#475569'));
    fl.rotation.x = -Math.PI / 2;
    fl.receiveShadow = true;
    g.add(fl);
    const back = new THREE.Mesh(new THREE.PlaneGeometry(24, 11), vistaTex);
    back.position.set(0, 4.8, -7.8);
    back.userData.noShadow = true;
    g.add(back);
    const skyBand = new THREE.Mesh(new THREE.PlaneGeometry(26, 5.5), new THREE.MeshBasicMaterial({ color: skyTop }));
    skyBand.position.set(0, 9.5, -8.1);
    skyBand.userData.noShadow = true;
    g.add(skyBand);
    if (spec.moon_or_sun) {
      const orbCol = spec.moon_or_sun === 'sun' ? '#fde047' : '#e0f2fe';
      const orb = new THREE.Mesh(new THREE.CircleGeometry(0.85, 24), new THREE.MeshBasicMaterial({ color: orbCol }));
      orb.position.set(3.2, 5.8, -7.2);
      orb.userData.noShadow = true;
      g.add(orb);
    }
    const parts = String(spec.particles || '').toLowerCase();
    if (parts === 'rain' || parts === 'snow' || parts === 'embers') {
      const drops = [];
      const col = parts === 'embers' ? '#fb923c' : (parts === 'snow' ? '#f8fafc' : '#93c5fd');
      for (let i = 0; i < 36; i++) {
        const dGeo = parts === 'rain' ? new THREE.BoxGeometry(0.015, 0.24, 0.015) : new THREE.SphereGeometry(0.03, 6, 6);
        const dm = new THREE.Mesh(dGeo, new THREE.MeshBasicMaterial({ color: col }));
        dm.position.set(-4.5 + (i % 12) * 0.82, 4.5, -4.5 + Math.floor(i / 12) * 1.8);
        dm.userData.noShadow = true;
        g.add(dm);
        drops.push({ m: dm, spd: parts === 'rain' ? 4.4 : 0.9, dir: parts === 'embers' ? 1 : -1, phase: (i * 0.37) % 5.0 });
      }
      ticks.push((t) => {
        for (const d of drops) {
          d.m.position.y = d.dir < 0 ? (5.0 - ((t * d.spd + d.phase) % 5.0)) : (((t * d.spd + d.phase) % 4.5) + 0.2);
        }
      });
    }
  } else {
    const rw = Math.max(5.5, Math.min(14, Number(spec.w || 8.4)));
    const rh = Math.max(3.6, Math.min(8, Number(spec.h || 4.8)));
    const rd = Math.max(5.5, Math.min(14, Number(spec.d || 8.4)));
    createRoomShell(g, {
      w: rw, h: rh, d: rd,
      floorMat: makeCustomFloorMat(spec.floor_mat || 'wood', spec.floor_color || '#8c5f3c'),
      wallMat: painted(wallTex({ base: spec.wall_color || '#4a5a8a', night: true, cols: 2, rows: [0], rep: [2, 1] })),
      trimColor: spec.trim_color || '#e2c99b',
    });
    if (spec.window_vista) {
      const vistaFn = CUSTOM_VISTAS[spec.window_vista] || modernCityNightTex;
      addWallWindow(g, Number(spec.window_x ?? -1.5), rh * 0.47, -rd / 2 + 0.05, 2.0, 1.7, vistaFn, [0, 1.6, 3.8], spec.trim_color || '#3b3252');
    }
  }

  for (const item of (Array.isArray(spec.props) ? spec.props.slice(0, 40) : [])) {
    addCustomPropItem(g, L, ticks, item);
  }

  const skyHex = lg.sky_hex || '#88a8f8';
  const grdHex = lg.ground_hex || '#383052';
  L.add(new THREE.HemisphereLight(skyHex, grdHex, Number(lg.hemi_intensity ?? 1.75)));
  const kPos = Array.isArray(lg.key_pos) ? lg.key_pos : [2.4, 4.2, 2.0];
  const key = keySpotLight(lg.key_hex || '#ffd699', Number(lg.key_intensity ?? 3.1), kPos, [0, 1.0, -0.5], 0.78);
  L.add(key, key.target);

  enableShadows(g);
  const { sunHex: cSunHex, hemiHex: cHemiHex } = _extractLightHexes(L, lg.key_hex || '#ffd699', skyHex);
  return {
    group: g,
    lights: L,
    keyPos: kPos,
    litSide: kPos[0] >= 0 ? 1 : -1,
    sunHex: cSunHex,
    hemiHex: cHemiHex,
    rim: { color: lg.rim_hex || '#ffbe6b', a: Number(lg.rim_alpha ?? 0.45), w: 0.42 },
    look,
    tick: (t) => { for (const fn of ticks) fn(t); },
  };
}

export function buildSet(scene, setId, offsetX = 0, setEvents = {}, customSets = null) {
  if (customSets && typeof customSets === 'object' && customSets[setId]) {
    return buildCustomSet(scene, customSets[setId], offsetX, setEvents);
  }
  const g = new THREE.Group(); g.position.x = offsetX; scene.add(g);
  const L = new THREE.Group(); L.position.x = offsetX; scene.add(L);
  const ticks = [];
  let keyPos = [-1.5, 2.8, 1.5];
  let litSide = -1;
  let rim = { color: '#ffbe6b', a: 0.42, w: 0.4 };
  let look = { sat: 1.14, contrast: 1.08, vignette: 0.22, lift: [0.055, 0.048, 0.095], bloom: 0.9, focus: 4.5, coc: 2.2, range: 6 };

  if (setId === 'bedroom_desk') {
    createRoomShell(g, {
      w: 8, h: 4.8, d: 8,
      floorMat: painted(woodTex({ base: '#9e6c42', rep: [2, 2] })),
      wallMat: painted(wallTex({ base: '#6f78b8', night: true, cols: 2, rows: [0], rep: [2, 1] })),
      trimColor: '#d9c49e',
    });
    addWallWindow(g, 1.4, 2.2, -3.96, 1.9, 1.7, modernCityNightTex, [0, 1.6, 3.8], '#3b3252');
    addTable(g, -0.7, -2.4, { w: 1.9, d: 0.85, color: '#8a5634' });
    const lamp = deskLamp({ shadeColor: '#36968a', light: 11, range: 10 }); lamp.position.set(-1.35, 0.76, -2.4); g.add(lamp);
    ticks.push((t) => lamp.flicker(t));
    // Stack of colorful books + mug on desk
    addBox(g, 0.34, 0.07, 0.26, -0.45, 0.79, -2.35, flat('#d9464a'));
    addBox(g, 0.3, 0.07, 0.24, -0.43, 0.86, -2.35, flat('#f0b840'));
    const shelf = bookshelf({ w: 1.3, h: 2.3, d: 0.34, rows: 4, seed: 3 }); shelf.position.set(-2.9, 0, -3.7); g.add(shelf);
    L.add(new THREE.HemisphereLight('#8899f5', '#4c3d75', 1.85));
    const moon = keySpotLight('#9ec0ff', 2.8, [4, 4.5, -6], [0, 1, 0], 0.7); L.add(moon, moon.target);
    keyPos = [-1.35, 1.3, -2.4];
  } else if (setId === 'kitchen_tea') {
    createRoomShell(g, {
      w: 7.5, h: 4.4, d: 7.5,
      floorMat: painted(woodTex({ base: '#b07a45', rep: [2, 2] })),
      wallMat: painted(ciniTex({ kind: 'yildiz', ground: '#f4eee0', a: '#4b86d4', b: '#3eb8ad', c: '#e0604a', rep: [6, 3.5] })),
      sideMat: painted(stoneTex({ base: '#edd49c', rep: [2, 1] })),
      trimColor: '#c9a66b',
    });
    // Holed wall window on the right so bright daylight panorama shines in
    addWallWindow(g, 1.6, 2.0, -3.7, 2.0, 1.7, dayGardenTex, [0, 1.6, 3.8], '#8c5a32');
    addTable(g, 0, -1.6, { w: 2.0, d: 1.0, color: '#a8703c' });
    for (const dx of [-0.36, 0.36]) { const tg = teaGlassSet(); tg.position.set(dx, 0.76, -1.55); tg.scale.setScalar(1.3); g.add(tg); }
    const pot = new THREE.Mesh(new THREE.CylinderGeometry(0.11, 0.14, 0.26, 16), flat('#d9dde6')); pot.position.set(0, 0.89, -1.7); g.add(pot);
    const pLamp = pendantLamp({ wireLen: 1.4, shadeColor: '#d45a3c', light: 12, range: 11 }); pLamp.position.set(0, 2.95, -1.6); g.add(pLamp);
    L.add(new THREE.HemisphereLight('#a8d8ff', '#5d5284', 2.0));
    const sun = keySpotLight('#ffe3ad', 3.4, [4.5, 4.2, -5.5], [0, 0.9, -1.2], 0.75); L.add(sun, sun.target);
    keyPos = [0, 2.9, -1.6]; rim = { color: '#ffd994', a: 0.45, w: 0.38 };
    look = { ...look, lift: [0.06, 0.055, 0.10], contrast: 1.07 };
  } else if (setId === 'cafe_okey') {
    createRoomShell(g, {
      w: 8.5, h: 4.8, d: 8.5,
      floorMat: painted(carpetTex({ base: '#9e323c', band: '#d8a440', rep: [4, 4] })),
      wallMat: painted(wallTex({ base: '#e2cba4', cols: 3, rows: [0], rep: [2, 1] })),
      trimColor: '#d9a441',
    });
    const dado = new THREE.Mesh(new THREE.PlaneGeometry(8.5, 1.0), painted(ciniTex({ kind: 'lale', rep: [8, 1] })));
    dado.position.set(0, 0.5, -4.21); g.add(dado);
    addWallWindow(g, -1.6, 2.3, -4.2, 2.0, 1.8, nightCityTex, [0, 1.5, 3.8], '#5e3c26');
    addTable(g, 0, -1.5, { w: 1.65, d: 1.15, color: '#3b8258' });
    for (const dx of [-0.4, 0.4]) { const tg = teaGlassSet(); tg.position.set(dx, 0.76, -1.5); tg.scale.setScalar(1.3); g.add(tg); }
    const pLamp = pendantLamp({ wireLen: 1.5, shadeColor: '#d99838', light: 13, range: 11 }); pLamp.position.set(0, 2.9, -1.5); g.add(pLamp);
    L.add(new THREE.HemisphereLight('#8594ee', '#4f4074', 1.8));
    const moon = keySpotLight('#98b4ff', 2.5, [-3.5, 3.8, -6], [0, 1, 0], 0.7); L.add(moon, moon.target);
    keyPos = [0, 2.9, -1.5];
  } else if (setId === 'office_boardroom') {
    createRoomShell(g, {
      w: 9.0, h: 5.0, d: 9.0,
      floorMat: painted(woodTex({ base: '#6e728c', rep: [3, 3] })),
      wallMat: painted(stoneTex({ base: '#bcc6de', rep: [3, 2] })),
      trimColor: '#3d4868',
    });
    addWallWindow(g, 2.2, 2.3, -4.45, 2.6, 2.1, modernCityNightTex, [0, 1.6, 4.0], '#2c3452');
    const scr = monitorScreen({ w: 2.3, h: 1.3, accent: '#38bdf8' }); scr.position.set(-1.3, 2.2, -4.4); g.add(scr);
    addTable(g, 0, -1.5, { w: 2.5, d: 1.1, color: '#4c3e48' });
    const lamp = deskLamp({ shadeColor: '#f59e0b', light: 10, range: 10 }); lamp.position.set(-0.95, 0.76, -1.5); g.add(lamp);
    ticks.push((t) => lamp.flicker(t));
    L.add(new THREE.HemisphereLight('#82a6ff', '#404878', 1.9));
    const key = keySpotLight('#ffd294', 2.8, [-2, 4.2, -1], [0, 1, -1.5], 0.75); L.add(key, key.target);
    keyPos = [-0.95, 1.3, -1.5]; rim = { color: '#62e5ff', a: 0.45, w: 0.4 };
  } else if (setId === 'server_corridor') {
    createRoomShell(g, {
      w: 7.5, h: 4.8, d: 12.0,
      floorMat: painted(stoneTex({ base: '#343c5e', rep: [3, 4] })),
      wallMat: painted(stoneTex({ base: '#2c3354', rep: [3, 2] })),
      trimColor: '#38bdf8',
    });
    const ledColors = [HDR(0.3, 2.6, 3.2), HDR(3.0, 1.8, 0.4)];
    const racks = [];
    for (const sx of [-2.3, 2.3]) {
      for (let z = -4.2; z <= -0.6; z += 1.8) {
        addBox(g, 0.9, 2.6, 1.2, sx, 1.3, z, flat('#232946'));
        const strip = new THREE.Mesh(
          new THREE.BoxGeometry(0.06, 2.1, 0.08),
          new THREE.MeshBasicMaterial({ color: ledColors[(Math.abs(Math.round(z)) + (sx > 0 ? 1 : 0)) % 2] }),
        );
        strip.position.set(sx - Math.sign(sx) * 0.46, 1.3, z + 0.4); strip.userData.noShadow = true; g.add(strip);
        racks.push(strip);
      }
    }
    const scr = monitorScreen({ w: 1.8, h: 1.15, accent: '#ffe03b' }); scr.position.set(0, 1.9, -5.85); g.add(scr);
    const coolShaft = beam(g, [0, 4.8, -2.5], [0, 0, -2.5], { r0: 0.4, r1: 1.5, color: '#66d8ff', strength: 0.24 });
    L.add(new THREE.HemisphereLight('#6f96ff', '#2f2d5e', 1.8));
    const warm = new THREE.PointLight('#ffbd66', 11, 10, 1.5); warm.position.set(0, 2.3, -1.8); warm.castShadow = true; L.add(warm);
    ticks.push((t) => { coolShaft.material.uniforms.uT.value = t; });
    keyPos = [0, 2.3, -1.8]; rim = { color: '#58e2ff', a: 0.5, w: 0.42 };
  } else if (setId === 'world_podium') {
    createRoomShell(g, {
      w: 11, h: 6.0, d: 11,
      floorMat: painted(carpetTex({ base: '#243c7a', band: '#f0b846', rep: [4, 4] })),
      wallMat: painted(wallTex({ base: '#29356e', night: true, cols: 3, rows: [0], rep: [2, 1] })),
      trimColor: '#e8b648',
    });
    const podium = new THREE.Mesh(new THREE.CylinderGeometry(1.4, 1.6, 0.36, 28), flat('#3a487a'));
    podium.position.set(0, 0.18, -1.5); g.add(podium);
    const globe = new THREE.Mesh(new THREE.SphereGeometry(0.62, 24, 18), new THREE.MeshBasicMaterial({ color: HDR(0.4, 1.6, 2.6), wireframe: true }));
    globe.position.set(0, 2.6, -2.4); globe.userData.noShadow = true; g.add(globe);
    const ring = new THREE.Mesh(new THREE.TorusGeometry(0.85, 0.04, 8, 48), new THREE.MeshBasicMaterial({ color: HDR(2.8, 2.2, 0.6) }));
    ring.position.set(0, 2.6, -2.4); ring.rotation.x = 1.1; ring.userData.noShadow = true; g.add(ring);
    beam(g, [0, 5.8, -1.5], [0, 0.2, -1.5], { r0: 0.5, r1: 2.1, color: '#ffe599', strength: 0.22 });
    ticks.push((t) => { globe.rotation.y = t * 0.55; ring.rotation.y = -t * 0.7; });
    L.add(new THREE.HemisphereLight('#8ea6ff', '#453b7a', 1.85));
    const spot = keySpotLight('#ffd88a', 3.6, [0, 5.6, -1.2], [0, 0.4, -1.5], 0.65); L.add(spot, spot.target);
    keyPos = [0, 5.4, -1.2]; rim = { color: '#ffd86b', a: 0.48, w: 0.42 };
  } else if (setId === 'fireplace_library') {
    createRoomShell(g, {
      w: 9.0, h: 5.5, d: 9.0,
      floorMat: painted(carpetTex({ base: '#9e2c36', band: '#d8a642', rep: [4, 4] })),
      wallMat: painted(woodTex({ base: '#6e4a32', rep: [2, 2] })),
      trimColor: '#c99b49',
    });
    const hearth = fireplace({ w: 2.0, h: 1.6 }); hearth.position.set(-1.6, 0, -4.25); g.add(hearth);
    const moonWin = addWallWindow(g, 1.8, 2.4, -4.45, 1.8, 2.1, nightCityTex, [0, 1.6, 4.0], '#4a3022');
    const shelfL = bookshelf({ w: 2.0, h: 3.0, d: 0.4, rows: 5, seed: 7 }); shelfL.position.set(-3.4, 0, -2.2); shelfL.rotation.y = Math.PI / 2; g.add(shelfL);
    const shelfR = bookshelf({ w: 2.0, h: 3.0, d: 0.4, rows: 5, seed: 12 }); shelfR.position.set(3.4, 0, -2.2); shelfR.rotation.y = -Math.PI / 2; g.add(shelfR);
    addTable(g, 1.3, -1.5, { w: 1.45, d: 0.8, color: '#7a4a2a' });
    ticks.push((t) => hearth.flicker(t));
    L.add(new THREE.HemisphereLight('#8394f2', '#4c3a6e', 1.8));
    const moon = keySpotLight('#9eb8ff', 2.8, [3.2, 4.5, -7], [0, 1, -1], 0.72); L.add(moon, moon.target);
    keyPos = [-1.6, 0.7, -3.5]; rim = { color: '#ffa852', a: 0.52, w: 0.45 };
  } else if (setId === 'clockmaker_workshop') {
    createRoomShell(g, {
      w: 8.8, h: 5.0, d: 8.8,
      floorMat: painted(woodTex({ base: '#784e2c', rep: [2, 2] })),
      wallMat: painted(stoneTex({ base: '#8e7758', seam: '#52402b', rep: [3, 2] })),
      trimColor: '#5e3d24',
    });
    // Stormy night window instead of bright daytime garden
    addWallWindow(g, 2.05, 2.45, -4.32, 1.85, 1.95, rainyNightStreetTex, [0, 1.5, 4.0], '#4e331f');
    const gear1 = wallGear({ r: 0.95, teeth: 14, color: '#d8a648' }); gear1.position.set(-1.75, 2.65, -4.25); g.add(gear1);
    const gear2 = wallGear({ r: 0.62, teeth: 10, color: '#b87e3c' }); gear2.position.set(-0.35, 2.10, -4.22); g.add(gear2);

    // Vintage wall clocks frozen at 00:17
    for (const [cx, cy, cr] of [[-2.75, 3.05, 0.34], [-0.45, 3.45, 0.28], [0.65, 2.75, 0.32]]) {
      const rim = new THREE.Mesh(new THREE.CylinderGeometry(cr, cr, 0.06, 20), flat('#c89238'));
      rim.rotation.x = Math.PI / 2; rim.position.set(cx, cy, -4.30); g.add(rim);
      const face = new THREE.Mesh(new THREE.CircleGeometry(cr * 0.84, 20), flat('#f5ead2'));
      face.position.set(cx, cy, -4.265); g.add(face);
      // Hour hand (12) + minute hand (00:17 -> ~102 deg)
      const hHand = new THREE.Mesh(new THREE.BoxGeometry(0.024, cr * 0.48, 0.015), flat('#241a14'));
      hHand.position.set(cx, cy + cr * 0.22, -4.255); g.add(hHand);
      const mHand = new THREE.Mesh(new THREE.BoxGeometry(cr * 0.66, 0.018, 0.015), flat('#9b2226'));
      mHand.position.set(cx + cr * 0.26, cy - cr * 0.05, -4.25); mHand.rotation.z = -0.22; g.add(mHand);
    }

    // Wooden shelf behind workbench
    addBox(g, 3.6, 0.08, 0.42, -1.2, 1.85, -4.15, flat('#5a3921'));

    // Workbench table with glowing antique radio (telsiz), brass pocket watch & warm lamp
    addTable(g, 0, -1.55, { w: 2.35, d: 0.98, color: '#6b4223' });
    // Antique radio on left-center of workbench
    addBox(g, 0.42, 0.28, 0.22, -0.52, 0.90, -1.50, flat('#3a271c'));
    const dial = new THREE.Mesh(new THREE.PlaneGeometry(0.24, 0.09), new THREE.MeshBasicMaterial({ color: HDR(0.4, 2.2, 1.0) }));
    dial.position.set(-0.52, 0.92, -1.385); dial.userData.noShadow = true; g.add(dial);
    const ant = new THREE.Mesh(new THREE.CylinderGeometry(0.008, 0.012, 0.42, 6), flat('#cbd5e1'));
    ant.position.set(-0.66, 1.18, -1.55); g.add(ant);

    // Golden pocket watch + warm amber desk lamp on workbench
    const pWatch = new THREE.Mesh(new THREE.CylinderGeometry(0.11, 0.11, 0.03, 18), flat('#eab308'));
    pWatch.position.set(0.18, 0.775, -1.36); g.add(pWatch);
    const pFace = new THREE.Mesh(new THREE.CircleGeometry(0.085, 16), flat('#fffbeb'));
    pFace.rotation.x = -Math.PI / 2; pFace.position.set(0.18, 0.793, -1.36); g.add(pFace);
    const pHand = new THREE.Mesh(new THREE.BoxGeometry(0.06, 0.008, 0.012), flat('#1e1b18'));
    pHand.position.set(0.18, 0.798, -1.36); g.add(pHand);

    const deskL = deskLamp({ shadeColor: '#b45309', light: 10, range: 9, halo: 0.75 });
    deskL.position.set(0.75, 0.76, -1.62); g.add(deskL);
    const lmp = kandil({ chain: 0.85, s: 1.35, light: 9, range: 10, halo: 0.7 }); lmp.position.set(-0.75, 3.35, -1.55); g.add(lmp);
    const dust = new Smoke(g, { color: '#ffd98e', maxPoints: 90, H: 1920, additive: true });
    dust.wisps.push({
      n: 24, size: 0.06, alpha: 0.42, speed: 0.03,
      path: (u, t, i) => [Math.sin(i * 1.9 + t * 0.4) * 2.2, 0.9 + (i % 5) * 0.4 + Math.cos(t * 0.5 + i) * 0.15, -1.5 + Math.cos(i * 2.1) * 1.4],
    });
    ticks.push((t) => {
      gear1.rotation.z = t * 0.35; gear2.rotation.z = -t * 0.52;
      pHand.rotation.y = -t * 1.6;
      const radioPulse = 0.65 + 0.35 * Math.sin(t * 7.5);
      dial.material.color.setRGB(0.25 * radioPulse, 1.9 * radioPulse, 0.85 * radioPulse);
      lmp.flicker(t); deskL.flicker(t + 0.6); dust.update(t);
    });
    L.add(new THREE.HemisphereLight('#6f8cd4', '#4d3a2c', 1.75));
    const key = keySpotLight('#ffd07a', 3.1, [2.8, 4.1, -5.8], [0, 1.0, -1.5], 0.72); L.add(key, key.target);
    const winBlue = keySpotLight('#6fa3ff', 1.9, [2.05, 2.5, -4.2], [0.1, 1.0, -0.8], 0.8); L.add(winBlue, winBlue.target);
    keyPos = [-0.75, 2.4, -1.55];
    rim = { color: '#ffbe66', a: 0.48, w: 0.42 };
    look = { ...look, sat: 1.02, contrast: 1.10, lift: [0.04, 0.03, 0.05], vignette: 0.28 };
  } else if (setId === 'forest_clearing') {
    const fl = new THREE.Mesh(new THREE.PlaneGeometry(24, 24), painted(stoneTex({ base: '#2c5446', bw: 64, bh: 64, rep: [6, 6] })));
    fl.rotation.x = -Math.PI / 2; fl.receiveShadow = true; g.add(fl);
    const skyBackdrop = new THREE.Mesh(new THREE.PlaneGeometry(24, 11), vistaMat(enchantedForestTex(), { yaw: Math.PI, az: Math.PI * 0.7, gain: 1.25 }));
    skyBackdrop.position.set(0, 4.5, -8.5); g.add(skyBackdrop);
    const trunkM = painted(woodTex({ base: '#583b2c', rep: [1, 3] })), leafM = flat('#2b6b4a');
    for (const [x, z, sc] of [[-2.6, -3.4, 1.1], [2.8, -3.8, 1.2], [-3.8, -1.5, 0.9], [3.6, -1.2, 1.0]]) {
      const tr = new THREE.Mesh(new THREE.CylinderGeometry(0.18 * sc, 0.28 * sc, 3.8 * sc, 8), trunkM); tr.position.set(x, 1.9 * sc, z); g.add(tr);
      const cn = new THREE.Mesh(new THREE.ConeGeometry(1.1 * sc, 2.5 * sc, 10), leafM); cn.position.set(x, 3.9 * sc, z); g.add(cn);
    }
    const post = new THREE.Mesh(new THREE.CylinderGeometry(0.05, 0.06, 2.2, 8), flat('#423648')); post.position.set(-1.35, 1.1, -1.8); g.add(post);
    const lmp = kandil({ chain: 0.25, s: 1.35, light: 12, range: 11, halo: 0.8 }); lmp.position.set(-1.35, 2.15, -1.55); g.add(lmp);
    const moonBeam = beam(g, [3.0, 7.5, -6.0], [0.4, 0, -1.0], { r0: 0.6, r1: 2.2, color: '#9cc2ff', strength: 0.2 });
    const bugs = new Smoke(g, { color: '#ffe57f', maxPoints: 180, H: 1920, additive: true });
    bugs.wisps.push({
      n: 36, size: 0.12, alpha: 0.75, speed: 0.06,
      path: (u, t, i) => [Math.sin(i * 1.7 + t * 0.8) * 2.5, 0.5 + (i % 5) * 0.45 + Math.cos(t + i) * 0.25, -2.5 + Math.cos(i * 2.3 + t) * 1.5],
    });
    ticks.push((t) => { lmp.flicker(t); moonBeam.material.uniforms.uT.value = t; bugs.update(t); });
    L.add(new THREE.HemisphereLight('#8aa4ff', '#323462', 1.85));
    const moon = keySpotLight('#a3beff', 3.1, [3.5, 6.5, -7], [0, 0.8, -1.5], 0.72); L.add(moon, moon.target);
    keyPos = [-1.35, 1.9, -1.55];
  } else if (setId === 'castle_hall') {
    createRoomShell(g, {
      w: 11, h: 7.5, d: 12,
      floorMat: painted(carpetTex({ base: '#a42c38', band: '#d9a441', rep: [5, 5] })),
      wallMat: painted(stoneTex({ base: '#dfd0b4', rep: [4, 2.5] })),
      trimColor: '#d9a441',
    });
    const arch = voussoirArch({ span: 6.0, rise: 2.6, thick: 0.7, depth: 0.8, n: 15 }); arch.position.set(0, 3.0, -5.6); g.add(arch);
    addWallWindow(g, 0, 2.8, -5.9, 2.8, 2.4, nightCityTex, [0, 1.8, 4.5], '#4c3c36');
    const lmpL = kandil({ chain: 0.5, s: 1.5, light: 11, range: 12, halo: 0.7 }); lmpL.position.set(-2.3, 3.3, -2.2); g.add(lmpL);
    const lmpR = kandil({ chain: 0.5, s: 1.5, light: 11, range: 12, halo: 0.7 }); lmpR.position.set(2.3, 3.3, -2.2); g.add(lmpR);
    ticks.push((t) => { lmpL.flicker(t); lmpR.flicker(t + 1.2); });
    L.add(new THREE.HemisphereLight('#8a98f5', '#4c3e78', 1.8));
    const moon = keySpotLight('#a3b8ff', 2.8, [0, 5.5, -8], [0, 1, -1], 0.75); L.add(moon, moon.target);
    keyPos = [-2.3, 2.8, -2.2];
  } else if (setId === 'village_square') {
    const fl = new THREE.Mesh(new THREE.PlaneGeometry(24, 24), painted(stoneTex({ base: '#6e7596', bw: 96, bh: 64, rep: [6, 6] })));
    fl.rotation.x = -Math.PI / 2; fl.receiveShadow = true; g.add(fl);
    const bg = new THREE.Mesh(new THREE.PlaneGeometry(24, 12), vistaMat(nightCityTex(), { yaw: Math.PI, az: Math.PI * 0.75, gain: 1.2 }));
    bg.position.set(0, 5.0, -9.0); g.add(bg);
    for (const [x, z, w, h, roofCol] of [[-3.1, -4.5, 2.4, 3.2, '#b84238'], [3.2, -4.8, 2.6, 3.5, '#3b5c9e']]) {
      addBox(g, w, h, 2.4, x, h / 2, z, painted(stoneTex({ base: '#dccaa6', rep: [2, 2] })));
      const roof = new THREE.Mesh(new THREE.ConeGeometry(w * 0.78, 1.4, 4), flat(roofCol));
      roof.position.set(x, h + 0.7, z); roof.rotation.y = Math.PI / 4; g.add(roof);
      const win = new THREE.Mesh(new THREE.PlaneGeometry(0.65, 0.75), new THREE.MeshBasicMaterial({ color: HDR(2.2, 1.6, 0.75) }));
      win.position.set(x, h * 0.56, z + 1.22); win.userData.noShadow = true; g.add(win);
    }
    const post = new THREE.Mesh(new THREE.CylinderGeometry(0.06, 0.08, 2.7, 8), flat('#2e2a3c')); post.position.set(-1.3, 1.35, -2.0); g.add(post);
    const lmp = kandil({ chain: 0.25, s: 1.4, light: 13, range: 12, halo: 0.8 }); lmp.position.set(-1.3, 2.6, -1.75); g.add(lmp);
    ticks.push((t) => lmp.flicker(t));
    L.add(new THREE.HemisphereLight('#8ea4f8', '#3c386e', 1.85));
    const moon = keySpotLight('#9fb8ff', 3.0, [4, 6.5, -7], [0, 0.8, -1.5], 0.72); L.add(moon, moon.target);
    keyPos = [-1.3, 2.35, -1.75];
  } else if (setId === 'stormy_lighthouse') {
    const fl = new THREE.Mesh(new THREE.PlaneGeometry(36, 36), painted(stoneTex({ base: '#495678', seam: '#2d3752', rep: [8, 8] })));
    fl.rotation.x = -Math.PI / 2; fl.receiveShadow = true; g.add(fl);
    const sea = new THREE.Mesh(new THREE.PlaneGeometry(46, 16), vistaMat(stormySeaTex(), { yaw: Math.PI, az: Math.PI * 0.75, gain: 1.2 }));
    sea.position.set(0, 4.8, -10.5); g.add(sea);

    // Jagged coastal rocks along pier edge
    const rockM = flat('#252e45');
    for (const [rx, ry, rz, rr] of [[-2.8, 0.35, -3.4, 0.75], [-1.9, 0.25, -4.1, 0.55], [0.2, 0.22, -4.3, 0.62], [3.3, 0.42, -3.8, 0.85]]) {
      const rk = new THREE.Mesh(new THREE.DodecahedronGeometry(rr, 0), rockM);
      rk.position.set(rx, ry, rz); rk.scale.set(1.3, 0.85, 1.0); rk.rotation.y = rx; g.add(rk);
    }

    // Animated ocean wave crests
    const waveMat = flat('#26426e');
    const waves = [];
    for (let i = 0; i < 4; i++) {
      const wv = new THREE.Mesh(new THREE.BoxGeometry(14, 0.14, 0.42), waveMat);
      wv.position.set(-1.5 + i * 0.9, 0.15 + i * 0.05, -5.6 - i * 1.1);
      g.add(wv); waves.push({ wv, baseY: wv.position.y, idx: i });
    }

    // Distant fishing boat silhouette with blinking SOS light
    const boatGrp = new THREE.Group();
    const hull = new THREE.Mesh(new THREE.BoxGeometry(0.95, 0.22, 0.32), flat('#141928'));
    const cabin = new THREE.Mesh(new THREE.BoxGeometry(0.32, 0.24, 0.24), flat('#1e263b'));
    cabin.position.set(0.08, 0.20, 0);
    const sosLight = new THREE.Mesh(new THREE.SphereGeometry(0.075, 10, 8), new THREE.MeshBasicMaterial({ color: HDR(3.2, 1.8, 0.5) }));
    sosLight.position.set(0.18, 0.38, 0); sosLight.userData.noShadow = true;
    boatGrp.add(hull, cabin, sosLight);
    boatGrp.position.set(-2.4, 0.35, -7.8);
    g.add(boatGrp);

    // Lighthouse tower + dome cap + sweeping beacon
    const tower = new THREE.Mesh(new THREE.CylinderGeometry(0.95, 1.35, 6.2, 18), painted(stoneTex({ base: '#e8dec8', rep: [2, 3] })));
    tower.position.set(1.8, 3.1, -4.6); g.add(tower);
    const band = new THREE.Mesh(new THREE.CylinderGeometry(1.06, 1.15, 1.5, 18), flat('#c83a3e')); band.position.set(1.8, 3.6, -4.6); g.add(band);
    const beacon = new THREE.Mesh(new THREE.CylinderGeometry(0.6, 0.6, 0.75, 14), new THREE.MeshBasicMaterial({ color: HDR(3.4, 2.5, 0.9) }));
    beacon.position.set(1.8, 6.45, -4.6); beacon.userData.noShadow = true; g.add(beacon);
    const dome = new THREE.Mesh(new THREE.ConeGeometry(0.85, 0.9, 16), flat('#242f48'));
    dome.position.set(1.8, 7.25, -4.6); g.add(dome);
    const sweep = beam(g, [1.8, 6.45, -4.6], [-4.5, 2.0, 2.0], { r0: 0.45, r1: 2.3, color: '#ffe89a', strength: 0.28 });

    // Iron pier post + bracket arm supporting the lantern (zero floating kandil!)
    const lPost = new THREE.Mesh(new THREE.CylinderGeometry(0.055, 0.075, 2.45, 8), flat('#202638'));
    lPost.position.set(-1.35, 1.22, -1.85); g.add(lPost);
    const lArm = new THREE.Mesh(new THREE.BoxGeometry(0.28, 0.06, 0.06), flat('#202638'));
    lArm.position.set(-1.24, 2.42, -1.80); g.add(lArm);
    const lmp = kandil({ chain: 0.22, s: 1.35, light: 12, range: 12, halo: 0.8 }); lmp.position.set(-1.14, 2.38, -1.78); g.add(lmp);

    // Wind-slanted storm rain streaks
    const stRainMat = new THREE.MeshBasicMaterial({ color: '#a8ccf8', transparent: true, opacity: 0.34 });
    const stRain = [];
    for (let i = 0; i < 42; i++) {
      const m = new THREE.Mesh(new THREE.CylinderGeometry(0.0022, 0.0018, 0.52, 3), stRainMat);
      m.rotation.z = -0.22;
      const rx = ((i * 71) % 100) / 100 * 6.0 - 3.0;
      const rz = -3.8 + ((i * 41) % 100) / 100 * 4.5;
      const spd = 5.2 + (i % 4) * 0.7;
      const ph = ((i * 23) % 100) / 100 * 5.0;
      m.position.set(rx, 2.5, rz); m.userData.noShadow = true; g.add(m);
      stRain.push({ m, spd, ph });
    }

    ticks.push((t) => {
      lmp.flicker(t);
      sweep.rotation.y = Math.sin(t * 0.8) * 0.35;
      sweep.material.uniforms.uT.value = t;
      for (const w of waves) w.wv.position.y = w.baseY + Math.sin(t * 2.4 + w.idx * 1.1) * 0.10;
      boatGrp.position.y = 0.34 + Math.sin(t * 2.1) * 0.08;
      boatGrp.rotation.z = Math.sin(t * 1.8) * 0.09;
      const sos = (t % 3.2) < 1.35 && Math.sin(t * 14) > 0 ? 1 : 0.08;
      sosLight.material.color.setRGB(3.2 * sos, 1.8 * sos, 0.5 * sos);
      for (const rd of stRain) rd.m.position.y = 5.2 - ((t * rd.spd + rd.ph) % 5.4);
    });
    L.add(new THREE.HemisphereLight('#8fb2ff', '#3c4876', 2.05));
    const stormKey = keySpotLight('#ffd688', 3.2, [1.8, 6.4, -4.6], [0, 1.0, -1.2], 0.8); L.add(stormKey, stormKey.target);
    const pierFill = keySpotLight('#7ea8ff', 1.8, [-1.5, 2.6, 2.4], [0, 0.6, -0.6], 0.9); L.add(pierFill, pierFill.target);
    keyPos = [-1.14, 2.2, -1.78];
    rim = { color: '#ffe08a', a: 0.45, w: 0.4 };
    look = { ...look, contrast: 1.10, lift: [0.05, 0.06, 0.10], vignette: 0.26 };
  } else if (setId === 'cloud_tower') {
    // Elevated moonlit sky terrace surrounded by fluffy clouds, golden sky-lighthouse & floating stardust
    const deck = new THREE.Mesh(
      new THREE.CylinderGeometry(3.8, 4.1, 0.36, 32),
      painted(stoneTex({ base: '#cfd6ee', seam: '#6f79a6', bw: 96, bh: 48, rep: [4, 4] })),
    );
    deck.position.set(0, -0.18, -1.1); deck.receiveShadow = true; g.add(deck);
    const goldRim = new THREE.Mesh(new THREE.TorusGeometry(3.82, 0.06, 10, 48), flat('#e8b856'));
    goldRim.rotation.x = Math.PI / 2; goldRim.position.set(0, 0.01, -1.1); g.add(goldRim);

    const skyBackdrop = new THREE.Mesh(
      new THREE.PlaneGeometry(30, 15),
      vistaMat(cloudSkyTex(), { yaw: Math.PI, az: Math.PI * 0.78, gain: 0.86 }),
    );
    skyBackdrop.position.set(0, 5.1, -9.8); g.add(skyBackdrop);

    // 3D fluffy cloud puffs ringing the terrace (muted so key lighting doesn't blow out bloom)
    const cloudCream = flat('#b2bce0'), cloudGold = flat('#ccb294');
    const puffs = [
      [-3.4, -0.35, -3.0, 1.25], [-2.1, -0.55, -4.6, 1.4], [-4.1, 0.25, -5.2, 1.5],
      [3.5, -0.3, -2.6, 1.3], [4.0, 0.4, -5.5, 1.6], [0.2, -0.8, -5.8, 1.8],
    ];
    for (const [cx, cy, cz, r] of puffs) {
      const m1 = new THREE.Mesh(new THREE.SphereGeometry(r, 18, 14), cloudCream);
      m1.position.set(cx, cy, cz); m1.scale.set(1.35, 0.65, 1.0); m1.userData.noShadow = true; g.add(m1);
      const m2 = new THREE.Mesh(new THREE.SphereGeometry(r * 0.72, 16, 12), cloudGold);
      m2.position.set(cx + r * 0.55, cy + r * 0.22, cz + 0.15); m2.scale.set(1.2, 0.6, 0.9); m2.userData.noShadow = true; g.add(m2);
    }

    // Golden-lit Sky Lighthouse Tower rising above clouds
    const tower = new THREE.Mesh(
      new THREE.CylinderGeometry(0.9, 1.32, 6.4, 20),
      painted(stoneTex({ base: '#f0e5ce', seam: '#968068', rep: [2, 3] })),
    );
    tower.position.set(1.75, 3.1, -4.5); g.add(tower);
    const goldBand = new THREE.Mesh(new THREE.CylinderGeometry(0.99, 1.08, 1.15, 20), flat('#e8b246'));
    goldBand.position.set(1.75, 4.1, -4.5); g.add(goldBand);
    const roofDome = new THREE.Mesh(new THREE.ConeGeometry(1.12, 1.1, 18), flat('#2f3f7a'));
    roofDome.position.set(1.75, 7.2, -4.5); g.add(roofDome);
    const beacon = new THREE.Mesh(new THREE.CylinderGeometry(0.58, 0.58, 0.78, 16), new THREE.MeshBasicMaterial({ color: HDR(3.5, 2.6, 0.95) }));
    beacon.position.set(1.75, 6.42, -4.5); beacon.userData.noShadow = true; g.add(beacon);

    // Sweeping golden lighthouse beam + floating stardust particles
    const sweep = beam(g, [1.75, 6.42, -4.5], [-4.2, 2.2, 2.2], { r0: 0.45, r1: 2.3, color: '#ffdf88', strength: 0.28 });
    const lmp = kandil({ chain: 0.22, s: 1.35, light: 12, range: 12, halo: 0.85 });
    const post = new THREE.Mesh(new THREE.CylinderGeometry(0.05, 0.06, 2.35, 8), flat('#3a3556'));
    post.position.set(-1.35, 1.17, -1.85); g.add(post);
    lmp.position.set(-1.35, 2.3, -1.65); g.add(lmp);

    const stardust = new Smoke(g, { color: '#ffe57a', maxPoints: 220, H: 1920, additive: true });
    stardust.wisps.push({
      n: 48, size: 0.13, alpha: 0.85, speed: 0.055,
      path: (u, t, i) => [
        Math.sin(i * 1.9 + t * 0.7) * 3.0,
        0.4 + ((u * 4.5 + (i % 6) * 0.4) % 4.2),
        -2.4 + Math.cos(i * 2.1 + t * 0.6) * 1.8,
      ],
    });
    ticks.push((t) => {
      lmp.flicker(t);
      sweep.rotation.y = Math.sin(t * 0.65) * 0.35;
      sweep.material.uniforms.uT.value = t;
      stardust.update(t);
    });
    L.add(new THREE.HemisphereLight('#9fb6ff', '#4b407d', 1.95));
    const skyKey = keySpotLight('#ffdf8e', 3.4, [1.75, 6.4, -4.5], [0, 1.0, -1.0], 0.82);
    L.add(skyKey, skyKey.target);
    keyPos = [1.75, 5.2, -4.5];
    rim = { color: '#ffd978', a: 0.52, w: 0.44 };
    look = { ...look, sat: 1.16, bloom: 0.96, lift: [0.06, 0.052, 0.105] };
  } else if (setId === 'starry_observatory') {
    createRoomShell(g, {
      w: 9.5, h: 6.2, d: 9.5,
      floorMat: painted(stoneTex({ base: '#3f4875', bw: 96, bh: 64, rep: [4, 4] })),
      wallMat: painted(stoneTex({ base: '#505b92', rep: [4, 2] })),
      trimColor: '#e5b858',
    });
    addWallWindow(g, 0.2, 2.7, -4.7, 3.8, 2.6, starryCosmosTex, [0, 1.6, 4.2], '#2d3566');
    const arch = voussoirArch({ span: 4.4, rise: 1.6, thick: 0.5, depth: 0.6, n: 13, colors: ['#e5b858', '#334078'] });
    arch.position.set(0.2, 2.4, -4.4); g.add(arch);
    // Brass telescope
    const tube = new THREE.Mesh(new THREE.CylinderGeometry(0.11, 0.16, 1.5, 16), flat('#d9a848'));
    tube.position.set(-1.6, 1.35, -2.3); tube.rotation.z = -0.6; tube.rotation.y = 0.25; g.add(tube);
    const tri = new THREE.Mesh(new THREE.CylinderGeometry(0.06, 0.28, 1.2, 8), flat('#5c3e26'));
    tri.position.set(-1.6, 0.6, -2.3); g.add(tri);
    // Rotating cosmic orrery
    const planet = new THREE.Mesh(new THREE.SphereGeometry(0.32, 18, 14), new THREE.MeshBasicMaterial({ color: HDR(2.2, 1.6, 0.85) }));
    planet.position.set(1.4, 2.5, -2.6); planet.userData.noShadow = true; g.add(planet);
    const ring = new THREE.Mesh(new THREE.TorusGeometry(0.55, 0.03, 8, 36), new THREE.MeshBasicMaterial({ color: HDR(0.7, 2.1, 2.8) }));
    ring.position.set(1.4, 2.5, -2.6); ring.rotation.x = 1.15; ring.userData.noShadow = true; g.add(ring);
    const lmp = kandil({ chain: 0.6, s: 1.35, light: 11, range: 11, halo: 0.78 });
    lmp.position.set(1.4, 3.7, -2.2); g.add(lmp);
    const dust = new Smoke(g, { color: '#ffe680', maxPoints: 160, H: 1920, additive: true });
    dust.wisps.push({
      n: 36, size: 0.11, alpha: 0.78, speed: 0.05,
      path: (u, t, i) => [Math.cos(i * 1.5 + t * 0.6) * 2.4, 0.6 + ((u * 3.5 + i * 0.2) % 3.2), -2.4 + Math.sin(i * 1.9 + t) * 1.4],
    });
    ticks.push((t) => { lmp.flicker(t); ring.rotation.y = t * 0.65; dust.update(t); });
    L.add(new THREE.HemisphereLight('#8ca8ff', '#3a346e', 1.85));
    const starKey = keySpotLight('#ffd88a', 3.0, [0.2, 4.8, -5.5], [0, 1.0, -1.2], 0.75);
    L.add(starKey, starKey.target);
    keyPos = [1.4, 2.9, -2.2]; rim = { color: '#9ee8ff', a: 0.45, w: 0.42 };
  } else if (setId === 'ancient_desert') {
    const fl = new THREE.Mesh(new THREE.PlaneGeometry(24, 24), painted(stoneTex({ base: '#cfa06a', bw: 96, bh: 64, rep: [6, 6] })));
    fl.rotation.x = -Math.PI / 2; fl.receiveShadow = true; g.add(fl);
    const dusk = new THREE.Mesh(new THREE.PlaneGeometry(26, 13), vistaMat(desertDuskTex(), { yaw: Math.PI, az: Math.PI * 0.75, gain: 1.22 }));
    dusk.position.set(0, 4.8, -9.2); g.add(dusk);
    const arch = voussoirArch({ span: 5.4, rise: 2.2, thick: 0.65, depth: 0.8, n: 13, colors: ['#c27e46', '#ead4ae'] });
    arch.position.set(0, 2.6, -4.8); g.add(arch);
    for (const sx of [-2.8, 2.8]) {
      addBox(g, 0.75, 2.8, 0.8, sx, 1.4, -4.8, painted(stoneTex({ base: '#dfbe8e', rep: [1, 2] })));
    }
    const post = new THREE.Mesh(new THREE.CylinderGeometry(0.06, 0.08, 2.3, 8), flat('#4d3326'));
    post.position.set(-1.35, 1.15, -1.9); g.add(post);
    const lmp = kandil({ chain: 0.25, s: 1.35, light: 12, range: 11, halo: 0.8 });
    lmp.position.set(-1.35, 2.25, -1.7); g.add(lmp);
    ticks.push((t) => lmp.flicker(t));
    L.add(new THREE.HemisphereLight('#ffb878', '#4a3264', 1.9));
    const sunKey = keySpotLight('#ffc878', 3.2, [-3.0, 5.5, -6.5], [0, 1.0, -1.0], 0.75);
    L.add(sunKey, sunKey.target);
    keyPos = [-1.35, 2.1, -1.7]; rim = { color: '#ffbe6b', a: 0.5, w: 0.44 };
  } else if (setId === 'neon_rooftop') {
    const fl = new THREE.Mesh(new THREE.PlaneGeometry(22, 22), painted(stoneTex({ base: '#4a5272', bw: 96, bh: 96, rep: [6, 6] })));
    fl.rotation.x = -Math.PI / 2; fl.receiveShadow = true; g.add(fl);
    const cityBg = new THREE.Mesh(new THREE.PlaneGeometry(26, 13), vistaMat(modernCityNightTex(), { yaw: Math.PI, az: Math.PI * 0.75, gain: 1.22 }));
    cityBg.position.set(0, 5.0, -9.2); g.add(cityBg);
    // Rooftop safety parapet + ventilation unit
    addBox(g, 11, 0.85, 0.35, 0, 0.42, -4.6, flat('#333958'));
    addBox(g, 1.8, 1.2, 1.1, -2.3, 0.6, -3.2, flat('#2a304d'));
    // Glowing neon gateway arch on rooftop
    const neonC = new THREE.MeshBasicMaterial({ color: HDR(0.4, 2.6, 3.2) });
    const neonM = new THREE.MeshBasicMaterial({ color: HDR(3.0, 0.8, 2.2) });
    const stripL = new THREE.Mesh(new THREE.BoxGeometry(0.08, 3.1, 0.08), neonC); stripL.position.set(-1.8, 1.55, -2.4); stripL.userData.noShadow = true; g.add(stripL);
    const stripR = new THREE.Mesh(new THREE.BoxGeometry(0.08, 3.1, 0.08), neonM); stripR.position.set(1.8, 1.55, -2.4); stripR.userData.noShadow = true; g.add(stripR);
    const topBar = new THREE.Mesh(new THREE.BoxGeometry(3.68, 0.08, 0.08), neonC); topBar.position.set(0, 3.1, -2.4); topBar.userData.noShadow = true; g.add(topBar);
    const pLamp = pendantLamp({ wireLen: 1.2, shadeColor: '#38bdf8', light: 10, range: 10 });
    pLamp.position.set(0, 3.0, -1.6); g.add(pLamp);
    L.add(new THREE.HemisphereLight('#7ba4ff', '#352b64', 1.85));
    const key = keySpotLight('#ffd688', 2.9, [3.2, 5.2, -5.5], [0, 1.0, -1.0], 0.74);
    L.add(key, key.target);
    keyPos = [0, 2.9, -1.6]; rim = { color: '#5ce4ff', a: 0.48, w: 0.42 };
  } else if (setId === 'bus_stop_morning') {
    // Sidewalk & wet street asphalt + misty sunrise street + illuminated DURAK bus shelter
    const street = new THREE.Mesh(new THREE.PlaneGeometry(24, 16), painted(stoneTex({ base: '#2c354c', seam: '#1f2638', bw: 128, bh: 128, rep: [8, 6] })));
    street.rotation.x = -Math.PI / 2; street.position.z = 5.0; street.receiveShadow = true; g.add(street);
    const sidewalk = new THREE.Mesh(new THREE.PlaneGeometry(24, 10), painted(stoneTex({ base: '#626c86', seam: '#3c455c', bw: 96, bh: 64, rep: [8, 4] })));
    sidewalk.rotation.x = -Math.PI / 2; sidewalk.position.set(0, 0.04, -5.2); sidewalk.receiveShadow = true; g.add(sidewalk);
    addBox(g, 24, 0.08, 0.24, 0, 0.04, -0.35, flat('#8a94ad'));
    // Painted dashed street markings
    for (let dx = -4.5; dx <= 4.5; dx += 2.2) {
      addBox(g, 1.1, 0.015, 0.14, dx, 0.01, 1.35, flat('#dbe3f4'));
    }
    const backdrop = new THREE.Mesh(new THREE.PlaneGeometry(28, 14), vistaMat(morningStreetMistTex(), { yaw: Math.PI, az: Math.PI * 0.75, gain: 1.24 }));
    backdrop.position.set(0, 4.8, -9.6); g.add(backdrop);
    // Steel & glass bus shelter on back-right sidewalk
    const shCol = flat('#2b3348');
    addBox(g, 3.6, 0.14, 1.35, 0.45, 2.68, -2.55, shCol);
    for (const px of [-1.25, 0.45, 2.15]) {
      addBox(g, 0.11, 2.7, 0.11, px, 1.35, -3.12, shCol);
    }
    const glassPane = new THREE.Mesh(
      new THREE.PlaneGeometry(3.3, 2.2),
      new THREE.MeshBasicMaterial({ color: '#94b8e8', transparent: true, opacity: 0.28, side: THREE.DoubleSide }),
    );
    glassPane.position.set(0.45, 1.45, -3.10); glassPane.userData.noShadow = true; g.add(glassPane);
    // Illuminated DURAK sign lightbox
    const signC = document.createElement('canvas'); signC.width = 256; signC.height = 128;
    const scx = signC.getContext('2d');
    scx.fillStyle = '#0f2752'; scx.fillRect(0, 0, 256, 128);
    scx.strokeStyle = '#fbbf24'; scx.lineWidth = 10; scx.strokeRect(8, 8, 240, 112);
    scx.fillStyle = '#fbbf24'; scx.font = '900 46px Arial Black, sans-serif';
    scx.textAlign = 'center'; scx.textBaseline = 'middle'; scx.fillText('DURAK', 128, 66);
    addBox(g, 0.08, 2.55, 0.08, -1.65, 1.28, -2.15, shCol);
    const signBox = new THREE.Mesh(
      new THREE.BoxGeometry(0.68, 0.36, 0.08),
      new THREE.MeshBasicMaterial({ map: new THREE.CanvasTexture(signC), color: HDR(1.25, 1.25, 1.25) }),
    );
    signBox.position.set(-1.65, 2.42, -2.12); signBox.userData.noShadow = true; g.add(signBox);
    // Wooden bus bench inside shelter
    const woodB = painted(woodTex({ base: '#8c5a34', rep: [2, 1] }));
    addBox(g, 2.1, 0.08, 0.44, 0.55, 0.52, -2.75, woodB);
    addBox(g, 2.1, 0.28, 0.07, 0.55, 0.82, -2.95, woodB);
    addBox(g, 0.08, 0.52, 0.40, -0.35, 0.26, -2.75, shCol);
    addBox(g, 0.08, 0.52, 0.40, 1.45, 0.26, -2.75, shCol);
    // Tall amber streetlamp on left + cool mist drift
    addBox(g, 0.09, 3.6, 0.09, -2.35, 1.8, -2.25, shCol);
    const lampBulb = new THREE.Mesh(new THREE.SphereGeometry(0.16, 14, 12), new THREE.MeshBasicMaterial({ color: HDR(3.2, 2.2, 0.95) }));
    lampBulb.position.set(-2.15, 3.55, -2.15); lampBulb.userData.noShadow = true; g.add(lampBulb);
    const mistBeam = beam(g, [-2.15, 3.5, -2.15], [-0.4, 0.0, -0.4], { r0: 0.28, r1: 1.75, color: '#ffd588', strength: 0.22 });
    const fog = new Smoke(g, { color: '#bfd4f5', maxPoints: 140, H: 1920, additive: false });
    fog.wisps.push({
      n: 26, size: 0.28, alpha: 0.22, speed: 0.04,
      path: (u, t, i) => [((u * 9.0 + i * 0.8 + t * 0.35) % 9.0) - 4.5, 0.25 + (i % 4) * 0.28, -2.8 + (i % 3) * 0.9],
    });
    ticks.push((t) => { mistBeam.material.uniforms.uT.value = t; fog.update(t); });
    L.add(new THREE.HemisphereLight('#84a4d8', '#333b56', 1.85));
    const lampKey = keySpotLight('#ffc878', 3.4, [-2.15, 3.7, -2.0], [0.2, 0.8, -0.6], 0.82);
    L.add(lampKey, lampKey.target);
    keyPos = [-2.15, 3.4, -2.0]; rim = { color: '#ffd280', a: 0.50, w: 0.44 };
    look = { ...look, sat: 1.08, lift: [0.05, 0.055, 0.085], vignette: 0.26 };
  } else if (setId === 'city_bus_interior') {
    // Transit bus cabin with scrolling morning city windows, blue seats, yellow rails & live red/green card validator!
    createRoomShell(g, {
      w: 5.8, h: 4.1, d: 11.0,
      floorMat: painted(stoneTex({ base: '#343d52', seam: '#232a3a', bw: 64, bh: 64, rep: [4, 6] })),
      wallMat: painted(stoneTex({ base: '#7c8ba8', rep: [2, 2] })),
      sideMat: painted(stoneTex({ base: '#6f7e9c', rep: [4, 2] })),
      ceilMat: flat('#a6b2c9'),
      trimColor: '#e5a922',
    });
    // Panoramic moving city windows left, right, and rear
    const winTex = cityStreetDayTex();
    winTex.wrapS = THREE.RepeatWrapping;
    const winMat = new THREE.MeshBasicMaterial({ map: winTex, color: HDR(1.08, 1.08, 1.12) });
    for (const wx of [-2.86, 2.86]) {
      const wPane = new THREE.Mesh(new THREE.PlaneGeometry(8.6, 1.65), winMat);
      wPane.position.set(wx, 2.05, -0.5);
      wPane.rotation.y = wx < 0 ? Math.PI / 2 : -Math.PI / 2;
      wPane.userData.noShadow = true; g.add(wPane);
    }
    const backWin = new THREE.Mesh(new THREE.PlaneGeometry(3.8, 1.55), winMat);
    backWin.position.set(0, 2.08, -5.44); backWin.userData.noShadow = true; g.add(backWin);
    // Overhead LED interior strip
    const ceilLed = new THREE.Mesh(new THREE.BoxGeometry(0.42, 0.06, 8.8), new THREE.MeshBasicMaterial({ color: HDR(2.2, 2.3, 2.5) }));
    ceilLed.position.set(0, 4.02, -0.6); ceilLed.userData.noShadow = true; g.add(ceilLed);
    // Blue padded passenger seats along sides
    const seatBlue = flat('#25589a');
    for (const zz of [-4.1, -2.5, -1.2]) {
      for (const sx of [-1.75, 1.75]) {
        addBox(g, 1.05, 0.45, 0.56, sx, 0.42, zz, seatBlue);
        addBox(g, 1.05, 0.72, 0.14, sx, 0.92, zz - 0.24, seatBlue);
      }
    }
    // Vertical yellow grab poles & overhead hand straps
    const railMat = flat('#eab308');
    for (const [rx, rz] of [[-0.95, -1.6], [0.95, -1.6], [-0.95, -3.2], [0.95, -3.2]]) {
      const pole = new THREE.Mesh(new THREE.CylinderGeometry(0.036, 0.036, 4.0, 10), railMat);
      pole.position.set(rx, 2.0, rz); g.add(pole);
    }
    // Interactive Card Validator Pillar in mid-right foreground so hero can tap bus card!
    const valPole = new THREE.Mesh(new THREE.CylinderGeometry(0.042, 0.046, 1.45, 12), flat('#334155'));
    valPole.position.set(0.88, 0.725, -0.82); g.add(valPole);
    const valBody = new THREE.Mesh(new THREE.BoxGeometry(0.32, 0.44, 0.24), flat('#eab308'));
    valBody.position.set(0.88, 1.24, -0.78); valBody.rotation.y = -0.35; g.add(valBody);
    const valCanv = document.createElement('canvas'); valCanv.width = 256; valCanv.height = 192;
    const vg = valCanv.getContext('2d');
    const valTex = new THREE.CanvasTexture(valCanv); valTex.colorSpace = THREE.SRGBColorSpace;
    const valScr = new THREE.Mesh(new THREE.PlaneGeometry(0.26, 0.22), new THREE.MeshBasicMaterial({ map: valTex, color: HDR(1.35, 1.35, 1.35) }));
    valScr.position.set(0.84, 1.29, -0.64); valScr.rotation.y = -0.35; valScr.userData.noShadow = true; g.add(valScr);
    const valGlowMat = new THREE.MeshBasicMaterial({ color: HDR(0.4, 1.8, 2.8) });
    const valLed = new THREE.Mesh(new THREE.BoxGeometry(0.26, 0.05, 0.04), valGlowMat);
    valLed.position.set(0.84, 1.43, -0.65); valLed.rotation.y = -0.35; valLed.userData.noShadow = true; g.add(valLed);
    let lastValState = '';
    const paintValidator = (mode) => {
      if (mode === lastValState) return;
      lastValState = mode;
      vg.fillStyle = mode === 'alert' ? '#b91c1c' : (mode === 'ok' ? '#15803d' : '#0f294a');
      vg.fillRect(0, 0, 256, 192);
      vg.strokeStyle = mode === 'alert' ? '#fca5a5' : (mode === 'ok' ? '#86efac' : '#38bdf8');
      vg.lineWidth = 8; vg.strokeRect(8, 8, 240, 176);
      vg.fillStyle = '#ffffff'; vg.textAlign = 'center'; vg.textBaseline = 'middle';
      if (mode === 'alert') {
        vg.font = '900 32px Arial Black, sans-serif';
        vg.fillText('YETERSİZ', 128, 74);
        vg.fillText('BAKİYE!', 128, 122);
        valGlowMat.color.copy(HDR(3.6, 0.45, 0.45));
      } else if (mode === 'ok') {
        vg.font = '900 34px Arial Black, sans-serif';
        vg.fillText('OKUNDU ✓', 128, 96);
        valGlowMat.color.copy(HDR(0.5, 3.2, 1.1));
      } else {
        vg.font = '900 28px Arial Black, sans-serif';
        vg.fillText('KART', 128, 76);
        vg.fillText('OKUTUN', 128, 118);
        valGlowMat.color.copy(HDR(0.4, 1.9, 3.0));
      }
      valTex.needsUpdate = true;
    };
    paintValidator('idle');
    const alertT = setEvents && Number.isFinite(Number(setEvents.validator_alert_t)) ? Number(setEvents.validator_alert_t) : null;
    const okT = setEvents && Number.isFinite(Number(setEvents.validator_ok_t)) ? Number(setEvents.validator_ok_t) : null;
    ticks.push((t) => {
      winTex.offset.x = (t * 0.055) % 1;
      if (alertT !== null && t >= alertT - 0.15 && t <= alertT + 3.6) paintValidator('alert');
      else if (okT !== null && t >= okT - 0.15 && t <= okT + 2.6) paintValidator('ok');
      else paintValidator('idle');
    });
    L.add(new THREE.HemisphereLight('#b8d4ff', '#3a4262', 1.95));
    const busKey = keySpotLight('#fff0c8', 3.0, [0, 3.9, 1.2], [0, 1.0, -0.8], 0.85);
    L.add(busKey, busKey.target);
    keyPos = [0, 3.7, -0.4]; rim = { color: '#7dd3fc', a: 0.42, w: 0.38 };
  } else if (setId === 'school_classroom') {
    createRoomShell(g, {
      w: 9.5, h: 4.8, d: 9.5,
      floorMat: painted(woodTex({ base: '#a87442', rep: [3, 3] })),
      wallMat: painted(wallTex({ base: '#d9dec4', frame: '#5e4432', cols: 3, rows: [0], rep: [2, 1] })),
      trimColor: '#7a5234',
    });
    // Green chalkboard centered on back wall
    addBox(g, 4.0, 1.95, 0.08, 0, 2.35, -4.68, flat('#6e4427'));
    addBox(g, 3.76, 1.72, 0.09, 0, 2.35, -4.66, flat('#1f4f3c'));
    addBox(g, 3.8, 0.08, 0.16, 0, 1.46, -4.58, flat('#7a4e2e'));
    // Wall clock above chalkboard
    const clk = new THREE.Mesh(new THREE.CylinderGeometry(0.32, 0.32, 0.07, 24), flat('#f8fafc'));
    clk.rotation.x = Math.PI / 2; clk.position.set(0, 3.75, -4.66); g.add(clk);
    const clkRim = new THREE.Mesh(new THREE.TorusGeometry(0.32, 0.03, 8, 24), flat('#334155'));
    clkRim.position.set(0, 3.75, -4.62); g.add(clkRim);
    // Courtyard sunlit windows
    addWallWindow(g, -2.75, 2.3, -4.68, 1.6, 1.8, schoolCourtyardTex, [0, 1.5, 4.0], '#5c3c28');
    addWallWindow(g, 2.75, 2.3, -4.68, 1.6, 1.8, schoolCourtyardTex, [0, 1.5, 4.0], '#5c3c28');
    // Wooden student desks placed cleanly on left & right midground
    for (const [dx, dz] of [[-1.75, -2.1], [1.75, -2.1], [-1.75, -3.55], [1.75, -3.55]]) {
      addTable(g, dx, dz, { w: 1.25, d: 0.68, h: 0.74, color: '#b57b45' });
      addBox(g, 0.34, 0.06, 0.26, dx - 0.12, 0.77, dz, flat('#2563eb'));
    }
    const pL = pendantLamp({ wireLen: 1.15, shadeColor: '#eab308', light: 11, range: 11 });
    pL.position.set(-1.3, 3.55, -1.6); g.add(pL);
    const pR = pendantLamp({ wireLen: 1.15, shadeColor: '#eab308', light: 11, range: 11 });
    pR.position.set(1.3, 3.55, -1.6); g.add(pR);
    L.add(new THREE.HemisphereLight('#c4e0ff', '#6a5b4e', 2.05));
    const sunKey = keySpotLight('#ffe6b0', 3.2, [-3.0, 4.6, -5.0], [0, 1.0, -0.8], 0.78);
    L.add(sunKey, sunKey.target);
    keyPos = [-1.3, 3.2, -1.6]; rim = { color: '#ffd98e', a: 0.44, w: 0.38 };
  } else if (setId === 'park_morning_run') {
    const grass = new THREE.Mesh(new THREE.PlaneGeometry(26, 26), painted(stoneTex({ base: '#346644', seam: '#264d32', bw: 96, bh: 96, rep: [8, 8] })));
    grass.rotation.x = -Math.PI / 2; grass.receiveShadow = true; g.add(grass);
    const path = new THREE.Mesh(new THREE.PlaneGeometry(3.4, 22), painted(stoneTex({ base: '#8c837c', seam: '#5c5550', bw: 80, bh: 48, rep: [3, 10] })));
    path.rotation.x = -Math.PI / 2; path.position.y = 0.02; path.receiveShadow = true; g.add(path);
    const skyBg = new THREE.Mesh(new THREE.PlaneGeometry(28, 14), vistaMat(morningStreetMistTex(), { yaw: Math.PI, az: Math.PI * 0.75, gain: 1.28 }));
    skyBg.position.set(0, 4.9, -9.4); g.add(skyBg);
    // Flanking park trees
    const trunkMat = painted(woodTex({ base: '#5c3c28', rep: [1, 3] }));
    const foliageMat = flat('#367848');
    for (const [tx, tz, sc] of [[-2.6, -2.5, 1.05], [2.7, -2.8, 1.15], [-3.1, -5.0, 1.2], [3.2, -5.2, 1.05]]) {
      const tr = new THREE.Mesh(new THREE.CylinderGeometry(0.16 * sc, 0.24 * sc, 2.8 * sc, 8), trunkMat);
      tr.position.set(tx, 1.4 * sc, tz); g.add(tr);
      const cr = new THREE.Mesh(new THREE.SphereGeometry(1.15 * sc, 14, 12), foliageMat);
      cr.position.set(tx, 3.2 * sc, tz); g.add(cr);
    }
    // Park bench & lamp post
    addBox(g, 1.6, 0.08, 0.45, 2.05, 0.52, -2.2, painted(woodTex({ base: '#8c5a34', rep: [2, 1] })));
    addBox(g, 0.08, 3.4, 0.08, -2.0, 1.7, -2.2, flat('#2a3040'));
    const sunShaft = beam(g, [3.2, 6.8, -6.5], [-0.5, 0, -0.5], { r0: 0.6, r1: 2.3, color: '#ffe099', strength: 0.24 });
    ticks.push((t) => { sunShaft.material.uniforms.uT.value = t; });
    L.add(new THREE.HemisphereLight('#a8ceff', '#4b5e46', 1.95));
    const sunKey = keySpotLight('#ffd888', 3.4, [3.2, 6.2, -6.0], [0, 0.9, -0.5], 0.8);
    L.add(sunKey, sunKey.target);
    keyPos = [3.0, 5.2, -5.0]; litSide = 1; rim = { color: '#ffd980', a: 0.48, w: 0.42 };
  } else if (setId === 'rainy_street_night') {
    const road = new THREE.Mesh(new THREE.PlaneGeometry(36, 36), painted(stoneTex({ base: '#2c354f', seam: '#1a2034', bw: 96, bh: 64, rep: [8, 8] })));
    road.rotation.x = -Math.PI / 2; road.receiveShadow = true; g.add(road);
    addBox(g, 36, 0.10, 4.4, 0, 0.05, -3.5, painted(stoneTex({ base: '#3d4968', rep: [8, 2] })));
    const rainBg = new THREE.Mesh(new THREE.PlaneGeometry(46, 16), vistaMat(rainyNightStreetTex(), { yaw: Math.PI, az: Math.PI * 0.75, gain: 1.2 }));
    rainBg.position.set(0, 4.9, -9.4); g.add(rainBg);
    // Flanking dark urban walls with warm apartment glow
    for (const [bx, col] of [[-4.2, '#1f2640'], [4.2, '#1c233c']]) {
      addBox(g, 2.2, 5.5, 4.8, bx, 2.75, -3.5, flat(col));
    }
    const post = new THREE.Mesh(new THREE.CylinderGeometry(0.06, 0.08, 3.6, 8), flat('#1e2436'));
    post.position.set(-1.55, 1.8, -2.15); g.add(post);
    const bulb = new THREE.Mesh(new THREE.SphereGeometry(0.16, 14, 12), new THREE.MeshBasicMaterial({ color: HDR(3.4, 2.3, 0.95) }));
    bulb.position.set(-1.35, 3.55, -2.05); bulb.userData.noShadow = true; g.add(bulb);
    const puddle = new THREE.Mesh(new THREE.CircleGeometry(1.15, 20), new THREE.MeshBasicMaterial({ color: '#ffd98e', transparent: true, opacity: 0.18 }));
    puddle.rotation.x = -Math.PI / 2; puddle.position.set(-0.55, 0.015, -1.05); g.add(puddle);
    const rainCone = beam(g, [-1.35, 3.5, -2.05], [-0.2, 0, -0.5], { r0: 0.25, r1: 1.85, color: '#ffcf7a', strength: 0.26 });
    // Thin translucent wind-slanted 3D rain streaks (no thick metal rods)
    const rainMat = new THREE.MeshBasicMaterial({ color: '#b8d8ff', transparent: true, opacity: 0.34 });
    const rainDrops = [];
    for (let i = 0; i < 48; i++) {
      const m = new THREE.Mesh(new THREE.CylinderGeometry(0.0022, 0.0018, 0.46, 3), rainMat);
      m.rotation.z = -0.18;
      const rx = ((i * 73) % 100) / 100 * 5.4 - 2.7;
      const rz = -3.4 + ((i * 37) % 100) / 100 * 4.4;
      const spd = 4.8 + (i % 5) * 0.65;
      const phase = ((i * 19) % 100) / 100 * 5.5;
      m.position.set(rx, 2.5, rz); m.userData.noShadow = true; g.add(m);
      rainDrops.push({ m, rx, rz, spd, phase });
    }
    ticks.push((t) => {
      rainCone.material.uniforms.uT.value = t;
      for (const rd of rainDrops) {
        rd.m.position.y = 5.0 - ((t * rd.spd + rd.phase) % 5.2);
      }
    });
    L.add(new THREE.HemisphereLight('#6f90db', '#272f4d', 1.85));
    const stKey = keySpotLight('#ffc46b', 3.4, [-1.35, 3.6, -2.0], [0.0, 0.8, -0.5], 0.78);
    L.add(stKey, stKey.target);
    const lowFill = keySpotLight('#82a6f5', 1.4, [0.4, 2.2, 2.6], [0, 0.6, -0.6], 0.9);
    L.add(lowFill, lowFill.target);
    keyPos = [-1.35, 3.5, -2.0]; rim = { color: '#ffbe6b', a: 0.50, w: 0.44 };
    look = { ...look, sat: 0.98, contrast: 1.10, lift: [0.05, 0.06, 0.10], vignette: 0.28 };
  } else if (setId === 'bedroom_night') {
    createRoomShell(g, {
      w: 8.2, h: 4.8, d: 8.2,
      floorMat: painted(woodTex({ base: '#6e4a32', rep: [2, 2] })),
      wallMat: painted(wallTex({ base: '#3e4c78', night: true, cols: 2, rows: [0], rep: [2, 1] })),
      trimColor: '#4e3c36',
    });
    addWallWindow(g, -1.6, 2.25, -4.05, 1.85, 1.7, modernCityNightTex, [0, 1.6, 3.8], '#282d46');
    // Bed frame + indigo quilt on left
    addBox(g, 1.55, 0.42, 2.2, -2.2, 0.21, -2.5, flat('#4a3228'));
    addBox(g, 1.48, 0.22, 2.1, -2.2, 0.50, -2.5, flat('#334e86'));
    addBox(g, 1.15, 0.16, 0.48, -2.2, 0.66, -3.28, flat('#e2e8f0'));
    // Tall framed wall mirror on back-right (transformation / mirror confrontation scene)
    addBox(g, 1.24, 2.25, 0.08, 1.35, 1.55, -3.96, flat('#5a3c28'));
    const mirrorGlass = new THREE.Mesh(
      new THREE.PlaneGeometry(1.06, 2.04),
      new THREE.MeshBasicMaterial({ color: '#9ab4d8' }),
    );
    mirrorGlass.position.set(1.35, 1.55, -3.90); mirrorGlass.userData.noShadow = true; g.add(mirrorGlass);
    // Nightstand + warm amber lamp
    addTable(g, 1.95, -2.2, { w: 0.95, d: 0.72, h: 0.72, color: '#6e462c' });
    const lamp = deskLamp({ shadeColor: '#d97706', light: 12, range: 11 });
    lamp.position.set(1.95, 0.72, -2.2); g.add(lamp);
    ticks.push((t) => lamp.flicker(t));
    L.add(new THREE.HemisphereLight('#6f85d4', '#2e2b54', 1.75));
    const moonKey = keySpotLight('#8eb2ff', 2.6, [-1.6, 4.2, -5.2], [0, 1.0, 0], 0.74);
    L.add(moonKey, moonKey.target);
    keyPos = [1.95, 1.25, -2.2]; litSide = 1; rim = { color: '#ffb868', a: 0.46, w: 0.42 };
  } else if (setId === 'wild_west_town') {
    // Dusty sunlit frontier street flanked by painted saloon, gunsmith & bank buildings
    const dustRoad = new THREE.Mesh(
      new THREE.PlaneGeometry(36, 28),
      painted(stoneTex({ base: '#c99762', seam: '#9c6e42', bw: 96, bh: 72, rep: [9, 7] })),
    );
    dustRoad.rotation.x = -Math.PI / 2; dustRoad.receiveShadow = true; g.add(dustRoad);
    // Bright sunny western desert sky + canyon vista (clean golden-tan street like reference)
    const westSky = new THREE.Mesh(
      new THREE.PlaneGeometry(44, 19),
      vistaMat(cityStreetDayTex(), { yaw: Math.PI, az: Math.PI * 0.72, gain: 1.36 }),
    );
    westSky.position.set(0, 6.6, -12.8); g.add(westSky);
    // Raised wooden boardwalks on left & right sides
    const boardMat = painted(woodTex({ base: '#8c5a34', rep: [4, 1] }));
    addBox(g, 28, 0.20, 2.2, 0, 0.10, -4.6, boardMat);
    addBox(g, 28, 0.20, 2.2, 0, 0.10, 4.6, boardMat);
    // Western storefronts (back row + flanking side row marked cullable so camera never clips walls)
    const storefronts = [
      [-6.8, -6.4, 4.8, 4.8, 3.6, '#b85038', 'SALOON', '#3b1c14', '#fbbf24'],
      [-1.4, -6.6, 4.6, 5.4, 3.6, '#2e5c8a', 'GUNS', '#1e293b', '#f8fafc'],
      [4.2, -6.4, 4.8, 4.6, 3.6, '#c78a3b', 'BANK', '#451a03', '#fef3c7'],
      [-7.2, 6.4, 4.6, 4.6, 3.6, '#9c6038', 'SHERIFF', '#291a12', '#f8fafc'],
      [4.8, 6.4, 4.6, 4.4, 3.6, '#486b42', 'STORE', '#1e3a1e', '#fef08a'],
    ];
    for (const [bx, bz, bw, bh, bd, bCol, signTxt, sBg, sFg] of storefronts) {
      const bMesh = addBox(g, bw, bh, bd, bx, bh / 2, bz, painted(woodTex({ base: bCol, rep: [2, 2] })));
      bMesh.userData.cullable = true;
      // False-front parapet & porch awning
      const signDir = bz < 0 ? 1 : -1;
      addBox(g, bw + 0.16, 0.16, 1.5, bx, 2.65, bz + signDir * (bd / 2 + 0.72), painted(woodTex({ base: '#6e4526', rep: [2, 1] })));
      for (const pxOff of [-bw * 0.42, bw * 0.42]) {
        const postM = addBox(g, 0.14, 2.6, 0.14, bx + pxOff, 1.3, bz + signDir * (bd / 2 + 1.32), boardMat);
        postM.userData.cullable = true;
      }
      const sb = makeSignBoard(signTxt, sBg, '#f59e0b', sFg, Math.min(2.6, bw * 0.56), 0.72);
      sb.position.set(bx, 3.45, bz + signDir * (bd / 2 + 0.08));
      if (signDir < 0) sb.rotation.y = Math.PI;
      g.add(sb);
    }
    // Barrels & hitching rail props along boardwalk edge
    addBox(g, 0.55, 0.75, 0.55, -3.5, 0.375, -3.5, painted(woodTex({ base: '#6e4222', rep: [1, 1] })));
    addBox(g, 2.4, 0.08, 0.08, 2.2, 0.92, -3.55, boardMat);
    addBox(g, 0.09, 0.92, 0.09, 1.15, 0.46, -3.55, boardMat);
    addBox(g, 0.09, 0.92, 0.09, 3.25, 0.46, -3.55, boardMat);
    // Warm sunlit western atmosphere + floating dust motes
    const dust = new Smoke(g, { color: '#ffe6b8', maxPoints: 900, H: 1920, additive: true, near: 1.4 });
    dust.wisps = Array.from({ length: 12 }, (_, idx) => ({
      n: 20, size: 0.07, alpha: 0.22, speed: 0.08 + (idx % 3) * 0.03, seed: idx,
      path: (u, t) => [-7 + idx * 1.3 + u * 2.4, 0.3 + ((idx * 0.47 + u * 1.5) % 2.4), -3.5 + (idx % 5) * 1.4],
    }));
    const sunShaftW = beam(g, [-4.5, 8.2, -5.5], [1.2, 0.0, 0.2], { r0: 0.9, r1: 3.2, color: '#ffe09c', strength: 0.20 });
    ticks.push((t) => { dust.update(t); sunShaftW.material.uniforms.uT.value = t; });
    L.add(new THREE.HemisphereLight('#e0ecff', '#8a6b4e', 2.25));
    const westSun = keySpotLight('#fff0cc', 3.5, [-5.5, 8.0, 4.5], [0, 0.8, -0.5], 0.86);
    L.add(westSun, westSun.target);
    keyPos = [-5.5, 8.0, 4.5]; litSide = -1; rim = { color: '#ffe099', a: 0.48, w: 0.42 };
    look = { sat: 1.18, contrast: 1.08, lift: [0.06, 0.052, 0.08], vignette: 0.20, bloom: 0.75, focus: 4.0, coc: 4.2, range: 5.5 };
  } else if (setId === 'historic_bridge') {
    // 19th-century iron/stone suspension bridge over a shimmering river flanked by town houses
    const river = new THREE.Mesh(
      new THREE.PlaneGeometry(40, 28),
      painted(stoneTex({ base: '#275b8c', seam: '#1d456b', bw: 96, bh: 64, rep: [10, 8] })),
    );
    river.rotation.x = -Math.PI / 2; river.position.y = -0.55; river.receiveShadow = true; g.add(river);
    // Bridge timber deck
    const deckMat = painted(woodTex({ base: '#8c623d', rep: [6, 2] }));
    addBox(g, 24, 0.24, 4.2, 0, -0.02, -0.6, deckMat);
    // Stone bridge towers/pylons + iron chains
    const stoneM = painted(stoneTex({ base: '#9b9187', seam: '#5c534c', bw: 64, bh: 44, rep: [2, 3] }));
    for (const pxTower of [-5.5, 5.5]) {
      for (const pzSide of [-2.55, 1.35]) {
        const tw = addBox(g, 0.72, 4.4, 0.72, pxTower, 2.0, pzSide, stoneM);
        tw.userData.cullable = true;
      }
      addBox(g, 0.72, 0.55, 4.4, pxTower, 4.15, -0.6, stoneM);
    }
    // Suspension cables & vertical hangers
    const ironM = flat('#232938');
    for (const pzRail of [-2.5, 1.3]) {
      for (let seg = -9; seg <= 9; seg++) {
        const hx = seg * 1.1;
        const cableY = 1.65 + (Math.abs(Math.abs(hx) - 5.5) ** 2) * 0.045;
        addBox(g, 0.06, Math.max(0.4, cableY), 0.06, hx, cableY * 0.5, pzRail, ironM);
      }
      addBox(g, 23, 0.08, 0.08, 0, 0.88, pzRail, ironM);
    }
    // Background river-bank townhouses + bright daytime sky vista
    const daySky = new THREE.Mesh(
      new THREE.PlaneGeometry(40, 16),
      vistaMat(cityStreetDayTex(), { yaw: Math.PI, az: Math.PI * 0.78, gain: 1.32 }),
    );
    daySky.position.set(0, 5.8, -11.8); g.add(daySky);
    for (const [bx, bh, bCol] of [[-7.8, 4.6, '#b8483c'], [-4.6, 5.2, '#d99b48'], [4.6, 4.8, '#4e78a8'], [7.8, 4.2, '#8c5638']]) {
      const th = addBox(g, 2.6, bh, 2.6, bx, bh / 2 - 0.3, -8.5, flat(bCol));
      th.userData.cullable = true;
    }
    // Bridge St George flag banner
    const flagSb = makeSignBoard('1831', '#f8fafc', '#dc2626', '#dc2626', 0.9, 0.58);
    flagSb.position.set(5.5, 4.85, -0.6); g.add(flagSb);
    const bridgeGlow = beam(g, [-4.0, 8.0, -5.0], [0.5, 0.0, -0.5], { r0: 0.9, r1: 3.0, color: '#fff0bd', strength: 0.18 });
    ticks.push((t) => { bridgeGlow.material.uniforms.uT.value = t; });
    L.add(new THREE.HemisphereLight('#a8d0ff', '#4b5563', 2.0));
    const bridgeSun = keySpotLight('#ffe4a8', 3.4, [-4.5, 7.6, 4.2], [0, 0.8, -0.5], 0.82);
    L.add(bridgeSun, bridgeSun.target);
    keyPos = [-4.5, 7.6, 4.2]; litSide = -1; rim = { color: '#ffd98a', a: 0.48, w: 0.42 };
    look = { sat: 1.20, contrast: 1.10, lift: [0.055, 0.048, 0.09], vignette: 0.22, bloom: 0.88, focus: 5.0, coc: 3.4, range: 6.5 };
  } else if (setId === 'rooftop_moon_workshop') {
    // Stylized rooftop inventor terrace under giant luminous full moon & starry skyline
    const roofTile = new THREE.Mesh(
      new THREE.PlaneGeometry(18, 16),
      painted(stoneTex({ base: '#3e4766', seam: '#252c44', bw: 80, bh: 64, rep: [6, 5] })),
    );
    roofTile.rotation.x = -Math.PI / 2; roofTile.receiveShadow = true; g.add(roofTile);
    // Low brick rooftop parapet walls
    const brickMat = painted(stoneTex({ base: '#593b42', seam: '#362229', bw: 72, bh: 38, rep: [6, 1] }));
    addBox(g, 18, 0.85, 0.35, 0, 0.425, -4.8, brickMat);
    addBox(g, 0.35, 0.85, 16, -6.2, 0.425, 0, brickMat);
    addBox(g, 0.35, 0.85, 16, 6.2, 0.425, 0, brickMat);
    // Deep starry night sky + giant HDR moon + distant glowing city skyline silhouettes
    const nightSky = new THREE.Mesh(
      new THREE.PlaneGeometry(36, 20),
      vistaMat(starryCosmosTex(), { yaw: Math.PI, az: Math.PI * 0.72, gain: 1.25 }),
    );
    nightSky.position.set(0, 7.0, -13.0); g.add(nightSky);
    const fullMoon = new THREE.Mesh(
      new THREE.SphereGeometry(2.15, 28, 22),
      new THREE.MeshBasicMaterial({ color: HDR(1.22, 1.18, 1.02) }),
    );
    fullMoon.position.set(2.5, 5.8, -11.4); fullMoon.userData.noShadow = true; g.add(fullMoon);
    for (const [cx, ch, cw] of [[-6.5, 4.2, 1.9], [-4.2, 5.8, 1.7], [-1.8, 3.6, 1.8], [4.6, 5.1, 1.9], [7.0, 3.9, 1.8]]) {
      const sk = addBox(g, cw, ch, 1.6, cx, ch * 0.5 - 1.4, -7.8, flat('#171e36'));
      sk.userData.cullable = true;
    }
    // Inventor workbench + warm desk lamp on left, red-white rocket launchpad gantry on right
    addTable(g, -2.05, -2.2, { w: 1.85, d: 0.86, h: 0.78, color: '#7a4d2c' });
    const blueprint = new THREE.Mesh(new THREE.PlaneGeometry(0.95, 0.58), new THREE.MeshBasicMaterial({ color: '#38bdf8' }));
    blueprint.rotation.x = -Math.PI / 2; blueprint.position.set(-1.95, 0.79, -2.18); g.add(blueprint);
    const benchLamp = deskLamp({ shadeColor: '#0284c7', light: 12, range: 11 });
    benchLamp.position.set(-2.65, 0.78, -2.35); g.add(benchLamp);
    // Rocket launchpad base & steel gantry tower
    addBox(g, 1.5, 0.22, 1.5, 2.0, 0.11, -2.25, flat('#334155'));
    addBox(g, 0.16, 2.6, 0.16, 2.55, 1.35, -2.45, flat('#dc2626'));
    addBox(g, 0.75, 0.12, 0.16, 2.25, 2.15, -2.45, flat('#94a3b8'));
    const moonBeam = beam(g, [2.4, 5.6, -10.5], [0.0, 0.2, -1.0], { r0: 0.9, r1: 3.1, color: '#b7d4ff', strength: 0.24 });
    const spark = new Smoke(g, { color: '#93c5fd', maxPoints: 700, H: 1920, additive: true, near: 1.2 });
    spark.wisps = Array.from({ length: 10 }, (_, idx) => ({
      n: 16, size: 0.06, alpha: 0.34, speed: 0.10 + (idx % 3) * 0.04, seed: idx,
      path: (u, t) => [-3.5 + idx * 0.8, 0.4 + ((u * 3.2 + idx * 0.4) % 3.2), -3.2 + (idx % 4) * 1.1],
    }));
    ticks.push((t) => { benchLamp.flicker(t); moonBeam.material.uniforms.uT.value = t; spark.update(t); });
    L.add(new THREE.HemisphereLight('#7a9af2', '#262348', 1.8));
    const moonKeyR = keySpotLight('#b8d4ff', 3.0, [2.4, 5.6, -9.5], [0, 1.0, -0.5], 0.8);
    L.add(moonKeyR, moonKeyR.target);
    keyPos = [2.4, 5.6, -9.5]; litSide = 1; rim = { color: '#9cc4ff', a: 0.55, w: 0.44 };
    look = { sat: 1.18, contrast: 1.10, lift: [0.048, 0.045, 0.088], vignette: 0.24, bloom: 1.12, focus: 4.2, coc: 3.8, range: 6.0 };
  } else if (setId === 'neighborhood_street') {
    // Golden-hour Anatolian cobblestone/asphalt neighborhood street with DÜRÜMCÜ, KAFE, sidewalk & wooden stools
    const road = new THREE.Mesh(
      new THREE.PlaneGeometry(36, 18),
      painted(stoneTex({ base: '#444c63', seam: '#2b3245', bw: 96, bh: 64, rep: [10, 5] })),
    );
    road.rotation.x = -Math.PI / 2; road.position.set(0, 0, 2.2); road.receiveShadow = true; g.add(road);
    // Sidewalk strip + raised granite curb along back (z = -0.35..-5.0)
    const sidewalkMat = painted(stoneTex({ base: '#9e8f7b', seam: '#6e6253', bw: 80, bh: 56, rep: [10, 4] }));
    addBox(g, 36, 0.14, 5.2, 0, 0.07, -2.95, sidewalkMat);
    addBox(g, 36, 0.16, 0.28, 0, 0.08, -0.35, flat('#b8ad9c'));
    // Bright late-afternoon golden sky + street horizon backdrop
    const streetSky = new THREE.Mesh(
      new THREE.PlaneGeometry(42, 18),
      vistaMat(cityStreetDayTex(), { yaw: Math.PI, az: Math.PI * 0.72, gain: 1.38 }),
    );
    streetSky.position.set(0, 6.2, -12.2); g.add(streetSky);
    // Colorful neighborhood storefronts (`DÜRÜMCÜ`, `KAFE`, `FIRIN`)
    const shops = [
      [-6.2, -6.2, 4.8, 5.4, 3.4, '#c25438', 'DÜRÜM', '#451a03', '#fef08a'],
      [-0.6, -6.4, 5.2, 5.8, 3.6, '#2f6b78', 'KAFE', '#0f172a', '#f8fafc'],
      [5.4, -6.2, 4.8, 5.2, 3.4, '#b8833e', 'FIRIN', '#3b1c14', '#fde68a'],
    ];
    for (const [sx, sz, sw, sh, sd, bCol, signTxt, sBg, sFg] of shops) {
      const shM = addBox(g, sw, sh, sd, sx, sh / 2, sz, painted(stoneTex({ base: bCol, seam: '#2e2420', bw: 90, bh: 44, rep: [2, 2] })));
      shM.userData.cullable = true;
      // Striped shop awning + storefront window glow
      addBox(g, sw * 0.88, 0.14, 1.05, sx, 2.55, sz + sd / 2 + 0.45, flat('#dc2626'));
      const winM = new THREE.Mesh(new THREE.PlaneGeometry(sw * 0.56, 1.35), new THREE.MeshBasicMaterial({ color: HDR(1.35, 1.05, 0.65) }));
      winM.position.set(sx, 1.45, sz + sd / 2 + 0.04); winM.userData.noShadow = true; g.add(winM);
      const sb = makeSignBoard(signTxt, sBg, '#f59e0b', sFg, Math.min(2.4, sw * 0.52), 0.66);
      sb.position.set(sx, 3.35, sz + sd / 2 + 0.08); g.add(sb);
    }
    // Small wooden stools outside DÜRÜM & KAFE + classic streetlamp
    const stoolMat = painted(woodTex({ base: '#8c5a34', rep: [1, 1] }));
    for (const [stX, stZ] of [[-2.4, -2.0], [-1.7, -2.15], [1.9, -2.05]]) {
      addBox(g, 0.42, 0.06, 0.42, stX, 0.48, stZ, stoolMat);
      addBox(g, 0.07, 0.46, 0.07, stX, 0.23, stZ, flat('#3f2c1c'));
    }
    const post = new THREE.Mesh(new THREE.CylinderGeometry(0.06, 0.08, 3.6, 8), flat('#1e293b'));
    post.position.set(3.15, 1.8, -1.65); g.add(post);
    const lanternHead = new THREE.Mesh(new THREE.SphereGeometry(0.20, 12, 10), new THREE.MeshBasicMaterial({ color: HDR(2.2, 1.5, 0.7) }));
    lanternHead.position.set(3.15, 3.65, -1.65); lanternHead.userData.noShadow = true; g.add(lanternHead);
    // Low golden-hour sun shaft streaming along the narrow street
    const goldenShaft = beam(g, [-5.5, 7.2, 3.5], [1.0, 0.0, -0.5], { r0: 0.9, r1: 3.2, color: '#ffdf9a', strength: 0.22 });
    const motes = new Smoke(g, { color: '#ffebb3', maxPoints: 700, H: 1920, additive: true, near: 1.2 });
    motes.wisps = Array.from({ length: 10 }, (_, idx) => ({
      n: 16, size: 0.065, alpha: 0.24, speed: 0.08 + (idx % 3) * 0.03, seed: idx,
      path: (u, t) => [-5 + idx * 1.1 + u * 2.0, 0.35 + ((u * 2.0 + idx * 0.4) % 2.2), -2.2 + (idx % 4) * 1.0],
    }));
    ticks.push((t) => { goldenShaft.material.uniforms.uT.value = t; motes.update(t); });
    L.add(new THREE.HemisphereLight('#ffe5b4', '#695042', 2.2));
    const goldenSun = keySpotLight('#ffd488', 3.5, [-5.5, 7.2, 4.2], [0, 0.8, -0.4], 0.86);
    L.add(goldenSun, goldenSun.target);
    keyPos = [-5.5, 7.2, 4.2]; litSide = -1; rim = { color: '#ffd584', a: 0.50, w: 0.42 };
    look = { sat: 1.22, contrast: 1.09, lift: [0.055, 0.046, 0.078], vignette: 0.20, bloom: 0.82, focus: 4.2, coc: 3.4, range: 5.8 };
  } else {
    return buildSet(scene, 'bedroom_desk', offsetX, setEvents, customSets);
  }

  enableShadows(g);
  const { sunHex, hemiHex } = _extractLightHexes(L, '#ffd699', '#9ab8f8');
  return {
    group: g,
    lights: L,
    keyPos,
    litSide,
    sunHex,
    hemiHex,
    rim,
    look,
    tick: (t) => { for (const fn of ticks) fn(t); },
  };
}
