// story_runner.js — executes data-driven Hollywood storyboard.json inside Three.js + Toon cards + CamPath.
import * as THREE from 'three';
import { Toon, Arm3D, flap, visemeAt, blinkAt } from './toon.js';
import { CamPath, smoother } from './camera.js';
import { buildSet, cullSightlineObstructions } from './sets/index.js';
import { drawOverlay } from './overlay.js';

function _createFlyingPropNode(scene, spec) {
  const kind = String(spec.kind || 'bullet').toLowerCase();
  const root = new THREE.Group();
  const body = new THREE.Group();
  const glowGroup = new THREE.Group();
  root.add(body);
  root.add(glowGroup);

  if (kind === 'rocket') {
    // Stylized retro red-white rocket aligned along +Z forward
    const hull = new THREE.Mesh(
      new THREE.CylinderGeometry(0.065, 0.08, 0.34, 14),
      new THREE.MeshLambertMaterial({ color: '#f8fafc', emissive: '#334155', emissiveIntensity: 0.25 }),
    );
    hull.rotation.x = Math.PI / 2;
    body.add(hull);
    const nose = new THREE.Mesh(
      new THREE.ConeGeometry(0.065, 0.16, 14),
      new THREE.MeshLambertMaterial({ color: '#dc2626', emissive: '#450a0a', emissiveIntensity: 0.2 }),
    );
    nose.rotation.x = Math.PI / 2;
    nose.position.z = 0.25;
    body.add(nose);
    const finMat = new THREE.MeshLambertMaterial({ color: '#ef4444' });
    for (let k = 0; k < 4; k++) {
      const fin = new THREE.Mesh(new THREE.BoxGeometry(0.018, 0.10, 0.10), finMat);
      const ang = (k * Math.PI) / 2;
      fin.position.set(Math.cos(ang) * 0.075, Math.sin(ang) * 0.075, -0.12);
      fin.rotation.z = ang + Math.PI / 2;
      body.add(fin);
    }
    const flame = new THREE.Mesh(
      new THREE.ConeGeometry(0.055, 0.22, 10),
      new THREE.MeshBasicMaterial({ color: new THREE.Color().setRGB(2.0, 1.15, 0.32) }),
    );
    flame.rotation.x = -Math.PI / 2;
    flame.position.z = -0.26;
    flame.layers.set(1);
    glowGroup.add(flame);
  } else if (kind === 'arrow') {
    const shaft = new THREE.Mesh(
      new THREE.CylinderGeometry(0.022, 0.022, 0.72, 8),
      new THREE.MeshLambertMaterial({ color: '#8a5632' }),
    );
    shaft.rotation.x = Math.PI / 2;
    body.add(shaft);
    const tip = new THREE.Mesh(
      new THREE.ConeGeometry(0.055, 0.16, 8),
      new THREE.MeshLambertMaterial({ color: '#94a3b8' }),
    );
    tip.rotation.x = Math.PI / 2;
    tip.position.z = 0.42;
    body.add(tip);
  } else if (kind === 'paper_plane') {
    const wing = new THREE.Mesh(
      new THREE.ConeGeometry(0.24, 0.56, 3),
      new THREE.MeshLambertMaterial({ color: '#f8fafc' }),
    );
    wing.rotation.x = Math.PI / 2;
    wing.scale.set(1.3, 1.0, 0.25);
    body.add(wing);
  } else if (kind === 'orb') {
    const sp = new THREE.Mesh(
      new THREE.SphereGeometry(0.16, 16, 14),
      new THREE.MeshBasicMaterial({ color: new THREE.Color().setRGB(1.8, 2.2, 2.8) }),
    );
    sp.layers.set(1);
    glowGroup.add(sp);
  } else if (kind === 'durum_wrap') {
    // Toasted lavash wrap half-sheathed in crisp white/red deli paper (rotates with flips in mid-air!)
    const wrapMat = new THREE.MeshLambertMaterial({ color: '#d9a45b', emissive: '#6e3f14', emissiveIntensity: 0.22 });
    const lavash = new THREE.Mesh(new THREE.CylinderGeometry(0.068, 0.064, 0.44, 14), wrapMat);
    lavash.rotation.x = Math.PI / 2;
    body.add(lavash);
    const paper = new THREE.Mesh(
      new THREE.CylinderGeometry(0.073, 0.070, 0.26, 14),
      new THREE.MeshLambertMaterial({ color: '#f8fafc' }),
    );
    paper.rotation.x = Math.PI / 2;
    paper.position.z = -0.095;
    body.add(paper);
    const stripe = new THREE.Mesh(
      new THREE.CylinderGeometry(0.076, 0.076, 0.055, 14),
      new THREE.MeshLambertMaterial({ color: '#dc2626' }),
    );
    stripe.rotation.x = Math.PI / 2;
    stripe.position.z = -0.06;
    body.add(stripe);
    const meat = new THREE.Mesh(
      new THREE.SphereGeometry(0.058, 10, 8),
      new THREE.MeshLambertMaterial({ color: '#7c2d12' }),
    );
    meat.position.z = 0.21;
    body.add(meat);
    const herbs = new THREE.Mesh(
      new THREE.SphereGeometry(0.042, 8, 8),
      new THREE.MeshLambertMaterial({ color: '#16a34a' }),
    );
    herbs.position.set(0.03, 0.03, 0.22);
    body.add(herbs);
  } else if (kind === 'hat' || kind === 'parcel' || kind === 'ball') {
    if (kind === 'parcel') {
      body.add(new THREE.Mesh(new THREE.BoxGeometry(0.28, 0.22, 0.28), new THREE.MeshLambertMaterial({ color: '#b47842' })));
    } else if (kind === 'ball') {
      body.add(new THREE.Mesh(new THREE.SphereGeometry(0.16, 14, 12), new THREE.MeshLambertMaterial({ color: '#f8fafc' })));
    } else {
      const brim = new THREE.Mesh(new THREE.CylinderGeometry(0.26, 0.26, 0.03, 14), new THREE.MeshLambertMaterial({ color: '#5c3d28' }));
      const crn = new THREE.Mesh(new THREE.CylinderGeometry(0.13, 0.16, 0.16, 14), new THREE.MeshLambertMaterial({ color: '#4a3020' }));
      crn.position.y = 0.09;
      body.add(brim, crn);
    }
  } else {
    // Classic western/cartoon brass/gold bullet (Reel 00:01) with copper nose & slender speed streak
    const slug = new THREE.Mesh(
      new THREE.CylinderGeometry(0.038, 0.040, 0.12, 14),
      new THREE.MeshLambertMaterial({ color: '#facc15', emissive: '#78350f', emissiveIntensity: 0.28 }),
    );
    slug.rotation.x = Math.PI / 2;
    body.add(slug);
    const tip = new THREE.Mesh(
      new THREE.ConeGeometry(0.038, 0.09, 14),
      new THREE.MeshLambertMaterial({ color: '#d97706', emissive: '#7c2d12', emissiveIntensity: 0.28 }),
    );
    tip.rotation.x = Math.PI / 2;
    tip.position.z = 0.105;
    body.add(tip);
    const baseRing = new THREE.Mesh(
      new THREE.CylinderGeometry(0.044, 0.044, 0.022, 14),
      new THREE.MeshLambertMaterial({ color: '#92400e' }),
    );
    baseRing.rotation.x = Math.PI / 2;
    baseRing.position.z = -0.068;
    body.add(baseRing);
    const streak = new THREE.Mesh(
      new THREE.ConeGeometry(0.026, 0.28, 8),
      new THREE.MeshBasicMaterial({ color: new THREE.Color().setRGB(1.6, 1.25, 0.55), transparent: true, opacity: 0.55 }),
    );
    streak.rotation.x = -Math.PI / 2;
    streak.position.z = -0.22;
    streak.layers.set(1);
    glowGroup.add(streak);
  }

  const sc = Number(spec.scale ?? 1.0);
  root.scale.setScalar(sc);
  root.visible = false;
  scene.add(root);
  return { root, spec };
}

function _createVehicleNode(scene, spec) {
  const kind = String(spec.kind || 'ebike').toLowerCase();
  const root = new THREE.Group();
  const wheels = [];
  const smokeNodes = [];

  const tireMat = new THREE.MeshLambertMaterial({ color: '#18181b' });
  const rimMat = new THREE.MeshLambertMaterial({ color: '#cbd5e1' });
  const paintCol = spec.color || (kind === 'scooter' ? '#0284c7' : (kind === 'car' ? '#dc2626' : '#f59e0b'));
  const frameMat = new THREE.MeshLambertMaterial({ color: paintCol });
  const darkMetal = new THREE.MeshLambertMaterial({ color: '#334155' });
  const lampMat = new THREE.MeshBasicMaterial({ color: new THREE.Color().setRGB(2.4, 2.1, 1.35) });

  function makeWheel(wx, wy, wz, rad = 0.29) {
    const wg = new THREE.Group();
    wg.position.set(wx, wy, wz);
    const tire = new THREE.Mesh(new THREE.TorusGeometry(rad, 0.048, 8, 18), tireMat);
    wg.add(tire);
    const hub = new THREE.Mesh(new THREE.CylinderGeometry(0.055, 0.055, 0.07, 10), rimMat);
    hub.rotation.x = Math.PI / 2;
    wg.add(hub);
    for (let s = 0; s < 3; s++) {
      const sp = new THREE.Mesh(new THREE.BoxGeometry(rad * 1.85, 0.018, 0.018), rimMat);
      sp.rotation.z = (s * Math.PI) / 3;
      wg.add(sp);
    }
    root.add(wg);
    wheels.push({ wg, rad });
  }

  if (kind === 'car') {
    const hull = new THREE.Mesh(new THREE.BoxGeometry(2.1, 0.56, 1.05), frameMat);
    hull.position.set(0, 0.50, 0);
    root.add(hull);
    const cab = new THREE.Mesh(new THREE.BoxGeometry(1.15, 0.48, 0.92), new THREE.MeshLambertMaterial({ color: '#e2e8f0' }));
    cab.position.set(-0.08, 0.98, 0);
    root.add(cab);
    for (const [wx, wz] of [[-0.68, 0.54], [0.68, 0.54], [-0.68, -0.54], [0.68, -0.54]]) {
      makeWheel(wx, 0.28, wz, 0.26);
    }
    const hl = new THREE.Mesh(new THREE.SphereGeometry(0.08, 10, 8), lampMat);
    hl.position.set(1.06, 0.52, 0.34);
    hl.layers.set(1);
    root.add(hl);
  } else {
    // ebike / bicycle / scooter / cart oriented riding along +X
    const rWheel = kind === 'scooter' ? 0.24 : 0.31;
    makeWheel(-0.56, rWheel, 0, rWheel);
    makeWheel(0.56, rWheel, 0, rWheel);

    // Lower deck/frame + battery pack
    const bar1 = new THREE.Mesh(new THREE.BoxGeometry(0.95, 0.08, 0.09), frameMat);
    bar1.position.set(0, rWheel + 0.14, 0);
    bar1.rotation.z = 0.20;
    root.add(bar1);
    const batt = new THREE.Mesh(new THREE.BoxGeometry(0.38, 0.15, 0.13), darkMetal);
    batt.position.set(-0.08, rWheel + 0.26, 0);
    root.add(batt);
    // Saddle
    const seatPost = new THREE.Mesh(new THREE.CylinderGeometry(0.03, 0.03, 0.42, 8), darkMetal);
    seatPost.position.set(-0.28, rWheel + 0.35, 0);
    root.add(seatPost);
    const saddle = new THREE.Mesh(new THREE.BoxGeometry(0.26, 0.07, 0.16), tireMat);
    saddle.position.set(-0.30, rWheel + 0.57, 0);
    root.add(saddle);
    // Front fork + handlebars + glowing electric bike headlight
    const fork = new THREE.Mesh(new THREE.CylinderGeometry(0.032, 0.032, 0.68, 8), darkMetal);
    fork.position.set(0.45, rWheel + 0.32, 0);
    fork.rotation.z = 0.22;
    root.add(fork);
    const bar = new THREE.Mesh(new THREE.CylinderGeometry(0.025, 0.025, 0.48, 8), darkMetal);
    bar.rotation.x = Math.PI / 2;
    bar.position.set(0.38, rWheel + 0.64, 0);
    root.add(bar);
    const hl = new THREE.Mesh(new THREE.SphereGeometry(0.065, 10, 8), lampMat);
    hl.position.set(0.50, rWheel + 0.56, 0);
    hl.layers.set(1);
    root.add(hl);
  }

  // Skid smoke & comic crash impact puffs attached to layer 1
  for (let i = 0; i < 6; i++) {
    const puff = new THREE.Mesh(
      new THREE.SphereGeometry(0.14 + (i % 3) * 0.06, 10, 8),
      new THREE.MeshBasicMaterial({ color: i % 2 === 0 ? '#f8fafc' : '#fde047', transparent: true, opacity: 0.78 }),
    );
    puff.layers.set(1);
    puff.visible = false;
    scene.add(puff);
    smokeNodes.push(puff);
  }

  root.scale.setScalar(Number(spec.scale ?? 1.0));
  root.visible = false;
  scene.add(root);
  return { root, wheels, smokeNodes, spec, pos: new THREE.Vector3() };
}

function _evalFlyingPos(fp, ox, u, outVec) {
  const from = Array.isArray(fp.from) ? fp.from : [-1.2, 1.25, -0.3];
  const to = Array.isArray(fp.to) ? fp.to : [1.4, 1.25, -0.3];
  const arcY = Number(fp.arc_y ?? 0.14);
  const p0x = Number(from[0]) + ox, p0y = Number(from[1]), p0z = Number(from[2]);
  const p2x = Number(to[0]) + ox, p2y = Number(to[1]), p2z = Number(to[2]);
  const mx = (p0x + p2x) * 0.5;
  const my = (p0y + p2y) * 0.5 + arcY;
  const mz = (p0z + p2z) * 0.5;
  const inv = 1 - u;
  outVec.set(
    inv * inv * p0x + 2 * inv * u * mx + u * u * p2x,
    inv * inv * p0y + 2 * inv * u * my + u * u * p2y,
    inv * inv * p0z + 2 * inv * u * mz + u * u * p2z,
  );
  return outVec;
}

function smooth01(x) {
  const c = Math.max(0, Math.min(1, x));
  return c * c * (3 - 2 * c);
}

function sampleArdyPose(clip, localT, cam, anchorPos, { loop = true } = {}) {
  const frames = clip?.frames;
  if (!Array.isArray(frames) || !frames.length) return null;
  const dur = Math.max(0.2, Number(clip.duration_sec || (frames.length / (clip.fps || 30))));
  const tEff = loop ? ((localT % dur) + dur) % dur : Math.max(0, Math.min(dur, localT));
  const u = Math.max(0, Math.min(frames.length - 1, (tEff / dur) * (frames.length - 1)));
  const i0 = Math.floor(u);
  const i1 = Math.min(frames.length - 1, i0 + 1);
  const a = u - i0;
  const j0 = frames[i0].joints;
  const j1 = frames[i1].joints;

  const idxMap = clip._idxMap || (clip._idxMap = Object.fromEntries((clip.joint_names || []).map((n, i) => [n, i])));
  const getJ = (name) => {
    const k = idxMap[name];
    if (k == null || !j0[k]) return [0, 0, 0];
    const p0 = j0[k], p1 = j1[k] || p0;
    return [
      p0[0] + (p1[0] - p0[0]) * a,
      p0[1] + (p1[1] - p0[1]) * a,
      p0[2] + (p1[2] - p0[2]) * a,
    ];
  };

  const hips = getJ('Hips');
  const head = getJ('Head');
  const chest = getJ('Spine3');
  const dxCam = cam.position.x - anchorPos[0];
  const dzCam = cam.position.z - anchorPos[2];
  const fLen = Math.hypot(dxCam, dzCam) || 1;
  const fx = dxCam / fLen, fz = dzCam / fLen;
  const rx = fz, rz = -fx;

  const rel = (name) => {
    const p = getJ(name);
    const vx = p[0] - hips[0], vz = p[2] - hips[2];
    return {
      relX: vx * rx + vz * rz,
      relZ: vx * fx + vz * fz,
      y: p[1],
    };
  };

  const lSho = rel('LeftArm'), lFore = rel('LeftForeArm'), lHand = rel('LeftHand');
  const rSho = rel('RightArm'), rFore = rel('RightForeArm'), rHand = rel('RightHand');
  const lHip = rel('LeftUpLeg'), lKnee = rel('LeftLeg'), lFoot = rel('LeftFoot'), lToe = rel('LeftToeBase');
  const rHip = rel('RightUpLeg'), rKnee = rel('RightLeg'), rFoot = rel('RightFoot'), rToe = rel('RightToeBase');
  const headR = rel('Head');

  // Heading yaw relative to camera (-1 facing left, 0 camera, +1 facing right)
  const shoDx = lSho.relX - rSho.relX, shoDz = lSho.relZ - rSho.relZ;
  const yawCrossX = -shoDz; // shoVec cross +Y projected on right
  const yawLen = Math.hypot(shoDx, shoDz) || 1;
  const lookYaw = Math.max(-0.95, Math.min(0.95, (yawCrossX / yawLen) * 0.95));

  const unit2D = (aX, aY, bX, bY) => {
    const dx = bX - aX, dy = -(bY - aY); // canvas +Y is down, 3D +Y is up
    const ln = Math.hypot(dx, dy) || 1;
    return [dx / ln, dy / ln];
  };

  const buildLeg = (hip, knee, foot, toe) => ({
    hipRelX: hip.relX,
    kneeRelX: knee.relX,
    kneeY: knee.y,
    footRelX: foot.relX,
    footY: foot.y,
    toeRelX: toe.relX,
    shoeAng: Math.atan2(-(toe.y - foot.y), toe.relX - foot.relX),
    z: (knee.relZ + foot.relZ) * 0.5,
  });

  const spineDx = headR.relX;
  const spineDy = Math.max(0.35, headR.y - hips[1]);
  const spineTiltDeg = Math.atan2(spineDx, spineDy) * (180 / Math.PI);

  return {
    hipsY: hips[1],
    groundY: Number(clip.ground_y ?? 0.045),
    chestZ: Math.max(rel('Spine1').relZ, rel('Spine3').relZ),
    spineTiltDeg,
    headShiftX: spineDx * 260,
    lookYaw,
    locomotionDx: hips[0],
    lArm: {
      shoRelX: lSho.relX,
      uDir: unit2D(lSho.relX, lSho.y, lFore.relX, lFore.y),
      fDir: unit2D(lFore.relX, lFore.y, lHand.relX, lHand.y),
      z: (lSho.relZ + lFore.relZ + lHand.relZ) / 3,
    },
    rArm: {
      shoRelX: rSho.relX,
      uDir: unit2D(rSho.relX, rSho.y, rFore.relX, rFore.y),
      fDir: unit2D(rFore.relX, rFore.y, rHand.relX, rHand.y),
      z: (rSho.relZ + rFore.relZ + rHand.relZ) / 3,
    },
    lLeg: buildLeg(lHip, lKnee, lFoot, lToe),
    rLeg: buildLeg(rHip, rKnee, rFoot, rToe),
  };
}

export function initStoryboardRunner(ctx, storyboard) {
  const { scene, cam, env, fps = 30, words = [], ardyClips = {} } = ctx;
  const setNames = Array.isArray(storyboard.sets) && storyboard.sets.length ? storyboard.sets : ['bedroom_desk'];
  const builtSets = {};
  const setCenters = {};

  setNames.forEach((setId, idx) => {
    const ox = idx * 120;
    const built = buildSet(scene, setId, ox, storyboard.set_events || {}, storyboard.custom_sets || null);
    builtSets[setId] = built;
    setCenters[setId] = ox;
  });

  // Build actors
  const actors = {};
  const castSpecs = storyboard.cast || {};
  const actorNames = Object.keys(castSpecs);
  for (const role of actorNames) {
    const toon = new Toon(castSpecs[role], scene);
    actors[role] = {
      toon,
      armL: new Arm3D(scene, toon),
      armR: new Arm3D(scene, toon),
      seed: role.split('').reduce((a, ch) => a + ch.charCodeAt(0), 7),
    };
  }

  // Remap camera keys with each set's world X offset so shots inside different sets remain isolated & whip-pan works automatically
  const camKeys = (storyboard.camera_keys || []).map((k) => {
    const ox = setCenters[k.set] ?? 0;
    return {
      ...k,
      pos: [k.pos[0] + ox, k.pos[1], k.pos[2]],
      look: [k.look[0] + ox, k.look[1], k.look[2]],
    };
  });

  const camPath = new CamPath(camKeys.length ? camKeys : [
    { t: 0, pos: [0, 1.5, 4.2], look: [0, 1.25, 0], fov: 46 },
  ], { fps, creep: 0.28, drift: 0.14 });

  for (const kc of storyboard.kicks || []) {
    camPath.kick(kc.t, kc.amp ?? 1.0);
  }

  const flyingNodes = (Array.isArray(storyboard.flying_props) ? storyboard.flying_props : []).map((fp) =>
    _createFlyingPropNode(scene, fp),
  );
  const vehicleNodes = (Array.isArray(storyboard.vehicles) ? storyboard.vehicles : []).map((vh) =>
    _createVehicleNode(scene, vh),
  );
  const flashAtList = Array.isArray(storyboard.flash_at) ? storyboard.flash_at.map((v) => Number(v)) : [];
  const _fpPos = new THREE.Vector3();
  const _fpNext = new THREE.Vector3();
  const _fpDir = new THREE.Vector3();
  const _fpRight = new THREE.Vector3();
  const _fpCamPos = new THREE.Vector3();
  const _fpLook = new THREE.Vector3();
  const _upY = new THREE.Vector3(0, 1, 0);

  // Expression swap times per actor (blink 2 frames before expression swap)
  const swapTimesByActor = {};
  const shots = storyboard.shots || [];
  const speakerTimeline = Array.isArray(storyboard.speaker_timeline) ? storyboard.speaker_timeline : [];
  for (const sh of shots) {
    for (const [role, actSpec] of Object.entries(sh.actors || {})) {
      if (actSpec && actSpec.expr) {
        (swapTimesByActor[role] ||= []).push(sh.start);
      }
    }
  }

  function findActiveTurn(t) {
    for (const tr of speakerTimeline) {
      if (t >= tr.start_sec - 0.03 && t <= tr.end_sec + 0.03) return tr;
    }
    return null;
  }

  function turnTalkWeight(role, t) {
    if (!speakerTimeline.length) return 0;
    const ramp = 0.28;
    let w = 0;
    for (const tr of speakerTimeline) {
      if (tr.role !== role) continue;
      if (t < tr.start_sec - 0.12 || t > tr.end_sec + 0.12) continue;
      const inW = smooth01((t - (tr.start_sec - 0.08)) / ramp);
      const outW = smooth01(((tr.end_sec + 0.08) - t) / ramp);
      w = Math.max(w, Math.min(inW, outW));
    }
    return w;
  }

  function updateFrame(t) {
    const camState = camPath.apply(cam, t);
    // Active shot & previous shot lookup
    let shotIdx = 0;
    for (let i = 0; i < shots.length; i++) {
      if (t >= shots[i].start && t <= shots[i].end + 0.001) {
        shotIdx = i;
        break;
      }
    }
    const activeShot = shots[shotIdx] || { start: 0, end: 999, set: setNames[0], actors: {}, look: {} };
    const nextShot = shotIdx + 1 < shots.length ? shots[shotIdx + 1] : null;
    const prevShot = shotIdx > 0 ? shots[shotIdx - 1] : null;
    const activeSetId = activeShot.set && builtSets[activeShot.set] ? activeShot.set : setNames[0];

    // Determine which set the camera is actually inside (critical during midpoint of whip-pans!)
    let visualSetId = activeSetId;
    let bestDist = Infinity;
    for (const sid of setNames) {
      const d = Math.abs(cam.position.x - (setCenters[sid] || 0));
      if (d < bestDist) {
        bestDist = d;
        visualSetId = sid;
      }
    }
    const visualShot = (nextShot && nextShot.set === visualSetId && visualSetId !== activeSetId)
      ? nextShot
      : activeShot;
    const activeSet = builtSets[visualSetId] || builtSets[activeSetId];
    const ox = setCenters[visualSetId] ?? (setCenters[activeSetId] || 0);

    // Flying 3D props + optional object_follow shallow-DOF chase camera
    let followFocusOverride = null;
    for (const fnObj of flyingNodes) {
      const fp = fnObj.spec || {};
      const t0 = Number(fp.t0 ?? 0);
      const t1 = Number(fp.t1 ?? t0 + 1);
      if (t >= t0 && t <= t1 && t1 > t0) {
        const u = Math.max(0, Math.min(1, (t - t0) / (t1 - t0)));
        const fpOx = setCenters[fp.set] ?? ox;
        _evalFlyingPos(fp, fpOx, u, _fpPos);
        _evalFlyingPos(fp, fpOx, Math.min(1, u + 0.04), _fpNext);
        _fpDir.copy(_fpNext).sub(_fpPos);
        if (_fpDir.lengthSq() < 1e-6) _fpDir.set(1, 0, 0);
        _fpDir.normalize();

        fnObj.root.visible = true;
        fnObj.root.position.copy(_fpPos);
        fnObj.root.lookAt(_fpPos.x + _fpDir.x, _fpPos.y + _fpDir.y, _fpPos.z + _fpDir.z);
        const spinFlips = Number(fp.spin_flips ?? 0);
        if (spinFlips > 0) {
          fnObj.root.rotateX(u * Math.PI * 2 * spinFlips);
          fnObj.root.rotateZ(u * Math.PI * 3);
        } else {
          fnObj.root.rotateZ(t * 9.5);
        }

        if (fp.follow_camera) {
          _fpRight.crossVectors(_fpDir, _upY);
          if (_fpRight.lengthSq() < 1e-5) _fpRight.set(0, 0, 1);
          _fpRight.normalize();
          const chaseDist = Number(fp.chase_dist ?? 1.15);
          const sideOff = Number(fp.side_offset ?? 0.34);
          _fpCamPos.copy(_fpPos)
            .addScaledVector(_fpDir, -chaseDist * 0.55)
            .addScaledVector(_fpRight, sideOff)
            .add(new THREE.Vector3(0, 0.14, 0));
          _fpLook.copy(_fpPos).addScaledVector(_fpDir, 0.32);

          // Smoothly ease into/out of chase camera during entry/exit 15%
          const blendIn = smooth01(u / 0.16);
          const blendOut = smooth01((1 - u) / 0.16);
          const wCam = Math.min(blendIn, blendOut);
          cam.position.lerp(_fpCamPos, 0.65 + 0.35 * wCam);
          camState.look.lerp(_fpLook, 0.72 + 0.28 * wCam);
          cam.up.set(0, 1, 0);
          cam.lookAt(camState.look);
          cam.fov = (cam.fov || 46) * (1 - wCam) + Number(fp.fov ?? 36) * wCam;
          cam.updateProjectionMatrix();

          followFocusOverride = {
            focus: Math.max(0.5, cam.position.distanceTo(_fpPos)),
            coc: Number(fp.dof_coc ?? 11.5),
            range: Number(fp.dof_range ?? 3.0),
          };
        }
      } else {
        fnObj.root.visible = false;
      }
    }

    // 3D Vehicles & Physical Crash / Skid Animation
    const isMoving = camState.moving > 0.05;
    const activeRiders = {};
    for (const vObj of vehicleNodes) {
      const vh = vObj.spec || {};
      const t0 = Number(vh.t0 ?? 0);
      const t1 = Number(vh.t1 ?? 999);
      if (vh.set && vh.set !== visualSetId && !isMoving) {
        vObj.root.visible = false;
        vObj.smokeNodes.forEach((p) => { p.visible = false; });
        continue;
      }
      if (t < t0 - 0.05 || t > t1 + 0.05) {
        vObj.root.visible = false;
        vObj.smokeNodes.forEach((p) => { p.visible = false; });
        continue;
      }
      vObj.root.visible = true;
      const vOx = setCenters[vh.set] ?? ox;
      const from = Array.isArray(vh.from) ? vh.from : [-3.8, 0.0, 0.95];
      const to = Array.isArray(vh.to) ? vh.to : [0.2, 0.0, 0.45];
      const crashT = vh.crash_at != null ? Number(vh.crash_at) : null;
      const skidT = vh.skid_at != null ? Number(vh.skid_at) : (crashT != null ? crashT - 0.65 : null);
      const rideEnd = crashT != null ? crashT : t1;
      const rideU = Math.max(0, Math.min(1, (t - t0) / Math.max(0.25, rideEnd - t0)));

      let vx = Number(from[0]) + (Number(to[0]) - Number(from[0])) * rideU + vOx;
      let vy = Number(from[1]) + (Number(to[1]) - Number(from[1])) * rideU;
      let vz = Number(from[2]) + (Number(to[2]) - Number(from[2])) * rideU;
      const dxDir = Number(to[0]) - Number(from[0]);
      const dzDir = Number(to[2]) - Number(from[2]);
      let heading = Math.atan2(-dzDir, dxDir);
      let rollTilt = 0;

      // Skid wobble right before crash
      if (skidT != null && t >= skidT && (crashT == null || t <= crashT)) {
        const su = Math.max(0, Math.min(1, (t - skidT) / Math.max(0.2, (crashT ?? t1) - skidT)));
        rollTilt = Math.sin(su * Math.PI * 3) * 0.24;
        heading += Math.sin(su * Math.PI * 2) * 0.16;
      }
      // Post-crash slide + bike tipping onto pavement
      if (crashT != null && t > crashT) {
        const cu = smooth01((t - crashT) / 0.48);
        const dirN = Math.hypot(dxDir, dzDir) || 1;
        vx = Number(to[0]) + vOx + (dxDir / dirN) * 0.45 * cu;
        vz = Number(to[2]) + (dzDir / dirN) * 0.45 * cu + 0.18 * cu;
        vy = Number(to[1]) + 0.08 * cu;
        rollTilt = 1.24 * cu; // bike tipped flat on side
        heading += 0.35 * cu;
      }

      vObj.root.position.set(vx, vy, vz);
      vObj.root.rotation.set(0, heading, 0);
      vObj.root.rotateX(rollTilt);
      vObj.pos.set(vx, vy, vz);

      // Rotate wheels proportionally to riding progress
      const totalDist = Math.hypot(dxDir, dzDir);
      for (const w of vObj.wheels) {
        w.wg.rotation.z = -(rideU * totalDist) / Math.max(0.15, w.rad);
      }

      // Track active rider attachment while still upright on the bike
      if (vh.rider_role && (crashT == null || t <= crashT)) {
        activeRiders[vh.rider_role] = {
          px: vx - 0.16,
          py: vy + 0.32,
          pz: vz + 0.02,
          lean: dxDir >= 0 ? 10 : -10,
          look: dxDir >= 0 ? 0.55 : -0.55,
        };
      }

      // Skid puffs + Crash impact comic star burst
      const inSkid = skidT != null && t >= skidT && (crashT == null || t < crashT);
      const inCrashBurst = crashT != null && t >= crashT && t <= crashT + 0.55;
      vObj.smokeNodes.forEach((puff, idx) => {
        if (inCrashBurst) {
          const bu = (t - crashT) / 0.55;
          const ang = (idx / vObj.smokeNodes.length) * Math.PI * 2;
          const r = 0.25 + bu * 0.95;
          puff.visible = true;
          puff.position.set(vx + Math.cos(ang) * r, vy + 0.45 + bu * 0.55 + (idx % 2) * 0.2, vz + Math.sin(ang) * r * 0.4);
          puff.scale.setScalar(Math.max(0.15, (1 - bu) * 1.45));
        } else if (inSkid && idx < 3) {
          const su = ((t - skidT) * 3.0 + idx * 0.33) % 1;
          puff.visible = true;
          puff.position.set(vx - 0.55 - su * 0.45, vy + 0.15 + su * 0.25, vz);
          puff.scale.setScalar(0.55 * (1 - su * 0.5));
        } else {
          puff.visible = false;
        }
      });
    }

    // Sight-line culling keeps camera sightlines unobstructed inside buildings/streets
    if (activeSet && activeSet.group) {
      cullSightlineObstructions(activeSet.group, cam.position, camState.look);
    }

    // Keep source & destination set lights on while camera is moving so whip-pans never flash dark
    for (const sid of setNames) {
      const s = builtSets[sid];
      const keepVisible = sid === visualSetId || sid === activeSetId || isMoving;
      if (s.lights) s.lights.visible = sid === visualSetId || sid === activeSetId || (isMoving && camState.moving > 0.25);
      if (s.group) s.group.visible = keepVisible;
      if (keepVisible && s.tick) s.tick(t);
    }

    // Live exact-t speaker lookup from speaker_timeline so lip-sync NEVER lags or sticks to wrong speaker
    const activeTurn = findActiveTurn(t);
    const speakingRole = speakerTimeline.length
      ? (activeTurn ? activeTurn.role : null)
      : (visualShot.speaker || 'narrator');
    const visibleActors = visualShot.actors || {};
    const voiceOpenBase = flap(env, t, fps, 0.82);

    // Smooth actor position/scale blend & walk-in/walk-out timing
    const dtShot = Math.max(0, t - activeShot.start);
    const blendProgress = smoother(dtShot / 0.35);

    for (const role of actorNames) {
      const actorObj = actors[role];
      const spec = visibleActors[role];
      const prevSameSetSpec = (prevShot && prevShot.set === visualShot.set && prevShot.actors) ? prevShot.actors[role] : null;

      // Smooth zero-slip walk-out when departing on same set instead of disappearing in 1 frame
      if (!spec) {
        if (prevSameSetSpec && dtShot < 0.38) {
          const outU = smoother(dtShot / 0.38);
          const xStart = prevSameSetSpec.pos ? prevSameSetSpec.pos[0] : 0.35;
          const xTarget = xStart >= 0 ? 1.52 : -1.52;
          const pxOut = xStart + (xTarget - xStart) * outU + ox;
          const pyOut = prevSameSetSpec.pos ? prevSameSetSpec.pos[1] : 0;
          const pzOut = prevSameSetSpec.pos ? prevSameSetSpec.pos[2] : -0.45;
          const outScale = prevSameSetSpec.scale ?? 1.0;
          const outDistWorld = Math.abs((xTarget - xStart) * outU);
          const outDistPx = outDistWorld / Math.max(0.0005, actorObj.toon.px * outScale);
          const outDir = xTarget >= xStart ? 1 : -1;
          actorObj.toon.show();
          actorObj.toon.place(pxOut, pyOut, pzOut, cam, prevSameSetSpec.tint || [1, 1, 1], outScale, prevSameSetSpec.pitch || 0);
          if (activeSet && activeSet.keyPos) {
            actorObj.toon.castFrom(new THREE.Vector3(activeSet.keyPos[0] + ox, activeSet.keyPos[1], activeSet.keyPos[2]), false);
          }
          actorObj.toon.draw({
            expr: 'neutral',
            look: outDir * 0.72,
            mouth: 0,
            viseme: 'closed',
            blink: blinkAt(t, actorObj.seed, swapTimesByActor[role] || [], fps),
            lit: prevSameSetSpec.lit ?? activeSet?.litSide ?? -1,
            rim: activeSet?.rim || null,
            armL: [14, 12],
            armR: [14, 12],
            rigParams: {
              distancePx: outDistPx,
              speedNorm: outU < 0.96 ? 1.0 : 0.0,
              gait: prevSameSetSpec.gait || 'walk_normal',
              pose: 'idle_stand',
              facingDir: outDir,
              beatT: dtShot,
            },
            t,
          });
          actorObj.armL.hide();
          actorObj.armR.hide();
        } else {
          const wantNarrPip = (
            storyboard.presentation_mode === 'corner_pip' ||
            storyboard.presentation_mode === 'dramatic_reenactment' ||
            storyboard.presentation_mode === 'host_bookends' ||
            Boolean(visualShot.show_narrator_pip)
          );
          if (role === 'narrator' && wantNarrPip) {
            const isMouthPip = Boolean(speakingRole === 'narrator');
            const visPip = isMouthPip ? visemeAt(words, t) : { shape: 'closed', openK: 0 };
            const mouthPip = isMouthPip ? flap(env, t, fps, visPip.openK) : 0;
            actorObj.toon.draw({
              expr: isMouthPip ? 'smile' : 'focused',
              look: 0.08,
              lookY: -0.02,
              mouth: mouthPip,
              viseme: isMouthPip ? visPip.shape : 'closed',
              tilt: isMouthPip ? Math.sin(t * 5.2 + actorObj.seed) * 1.6 * Math.min(1, mouthPip * 1.4) : 0,
              blink: blinkAt(t, actorObj.seed, swapTimesByActor[role] || [], fps),
              lit: -1,
              rim: activeSet?.rim || null,
              armL: isMouthPip ? [24 + Math.sin(t * 3.6) * 8, 22] : [14, 12],
              armR: isMouthPip ? [26 - Math.sin(t * 3.6) * 6, 20] : [14, 12],
              propR: castSpecs[role]?.signatureProp || 'lantern',
              t,
            });
          }
          actorObj.toon.hide();
          actorObj.armL.hide();
          actorObj.armR.hide();
        }
        continue;
      }

      actorObj.toon.show();
      const x1 = spec.pos ? spec.pos[0] : 0;
      const y1 = spec.pos ? spec.pos[1] : 0;
      const z1 = spec.pos ? spec.pos[2] : 0;

      let px;
      let py = y1;
      let pz = z1;
      let distWorld = 0;
      let speedNorm = 0;
      let gaitFacing = (spec.look ?? 0) >= -0.05 ? 1 : -1;
      if (!prevSameSetSpec && spec.enter && dtShot < 0.45 && prevShot && prevShot.set === visualShot.set) {
        // Zero-slip walk-in from off-stage edge (pelvis bob handled inside 2-bone IK rig)
        const inU = smoother(dtShot / 0.45);
        const enterX = spec.enter === 'left' ? -1.48 : 1.48;
        px = enterX + (x1 - enterX) * inU + ox;
        distWorld = Math.abs((x1 - enterX) * inU);
        gaitFacing = (x1 - enterX) >= 0 ? 1 : -1;
        speedNorm = dtShot < 0.43 ? 1.0 : 0.0;
      } else if (Array.isArray(spec.from_pos) && Array.isArray(spec.to_pos)) {
        const shotSpan = Math.max(0.4, (activeShot.end ?? t + 1) - (activeShot.start ?? 0));
        const walkU = Math.max(0, Math.min(1, dtShot / shotSpan));
        const fromX = Number(spec.from_pos[0]);
        const fromY = Number(spec.from_pos[1] ?? y1);
        const fromZ = Number(spec.from_pos[2] ?? z1);
        const toX = Number(spec.to_pos[0]);
        const toY = Number(spec.to_pos[1] ?? y1);
        const toZ = Number(spec.to_pos[2] ?? z1);
        px = fromX + (toX - fromX) * walkU + ox;
        py = fromY + (toY - fromY) * walkU;
        pz = fromZ + (toZ - fromZ) * walkU;
        const dxPath = toX - fromX;
        const dzPath = toZ - fromZ;
        const totalDist = Math.hypot(dxPath, dzPath);
        distWorld = Math.hypot((px - ox) - fromX, pz - fromZ);
        if (Math.abs(dxPath) > 0.02) gaitFacing = dxPath >= 0 ? 1 : -1;
        if (totalDist > 0.05) {
          const easeIn = Math.min(1, dtShot / 0.12);
          const easeOut = Math.min(1, Math.max(0, (shotSpan - dtShot) / 0.15));
          speedNorm = easeIn * easeOut;
        }
      } else {
        const mixK = prevSameSetSpec ? blendProgress : 1;
        const x0 = prevSameSetSpec?.pos ? prevSameSetSpec.pos[0] : x1;
        const y0 = prevSameSetSpec?.pos ? prevSameSetSpec.pos[1] : y1;
        const z0 = prevSameSetSpec?.pos ? prevSameSetSpec.pos[2] : z1;
        px = x0 + (x1 - x0) * mixK + ox;
        py = y0 + (y1 - y0) * mixK;
        pz = z0 + (z1 - z0) * mixK;
        const blendDist = prevSameSetSpec ? Math.hypot(x1 - x0, z1 - z0) : 0;
        if (blendDist > 0.08 && mixK < 0.98) {
          distWorld = blendDist * mixK;
          speedNorm = Math.min(1, (1 - mixK) * 4);
          if (Math.abs(x1 - x0) > 0.02) gaitFacing = (x1 - x0) >= 0 ? 1 : -1;
        } else if (spec.action === 'jog' || spec.action === 'walk') {
          const virtualSpeed = spec.action === 'jog' ? 2.1 : 1.3;
          distWorld = dtShot * virtualSpeed;
          speedNorm = 1.0;
        }
      }

      let rollDeg = Number(spec.roll_deg || 0);
      let extraLean = 0;
      let forcedExpr = null;
      let overrideLookX = null;

      // Rider attachment onto moving vehicle
      const riderAttach = activeRiders[role];
      if (riderAttach) {
        px = riderAttach.px;
        py = riderAttach.py;
        pz = riderAttach.pz;
        extraLean = riderAttach.lean;
        overrideLookX = riderAttach.look;
      }

      // Collision fall / tumble onto sidewalk
      const fallAt = spec.fall_at != null ? Number(spec.fall_at) : (spec.action === 'crash_fall' ? activeShot.start : null);
      if (fallAt != null && t >= fallAt) {
        const fu = smooth01((t - fallAt) / 0.45);
        const kbX = Number(spec.knockback_x ?? 0.55);
        const kbRoll = Number(spec.knockback_roll ?? 74);
        px += kbX * fu;
        py += Math.sin(fu * Math.PI) * 0.48 - 0.14 * fu;
        rollDeg = kbRoll * fu;
        forcedExpr = 'surprised';
      }

      const mixK = prevSameSetSpec ? blendProgress : 1;
      const sc0 = prevSameSetSpec?.scale ?? (spec.scale ?? 1.0);
      const sc1 = spec.scale ?? 1.0;
      const scale = sc0 + (sc1 - sc0) * mixK;
      const lk0 = prevSameSetSpec?.look ?? (spec.look ?? 0);
      const lk1 = spec.look ?? 0;
      const lookX = overrideLookX != null ? overrideLookX : (lk0 + (lk1 - lk0) * mixK);

      const actorSpecies = castSpecs[role]?.species || 'egghead';
      const canUseArdy = actorSpecies === 'egghead' || actorSpecies === 'human_actor';
      const useArdy = Boolean((spec.use_ardy || storyboard.force_ardy) && canUseArdy && spec.ardy_clip && ardyClips[spec.ardy_clip]);
      const ardyClipObj = useArdy ? ardyClips[spec.ardy_clip] : null;
      const ardyShouldLoop = spec.ardy_loop !== undefined ? Boolean(spec.ardy_loop) : spec.ardy_clip !== 'walk_stop_turn';
      const ardyLocalT = (spec.ardy_clip === 'walk_stop_turn' || spec.ardy_shot_time) ? dtShot : t;
      const ardyPose = (ardyClipObj && !riderAttach && !(fallAt != null && t >= fallAt))
        ? sampleArdyPose(ardyClipObj, ardyLocalT, cam, [px, py, pz], { loop: ardyShouldLoop })
        : null;

      if (ardyPose && spec.ardy_move_root) {
        const movePx = Math.max(-0.62, Math.min(0.62, ardyPose.locomotionDx * 0.34));
        px += movePx;
      }

      const effGait = spec.gait || (spec.action === 'jog' ? 'jog' : (spec.action === 'run' ? 'run' : 'walk_normal'));
      const effPose = spec.pose || (spec.slumped ? 'sit_slumped' : (['sit_chair', 'sit_slumped', 'hold_phone_ear', 'hand_over', 'shock_jump', 'cry_kneel'].includes(spec.action) ? spec.action : 'idle_stand'));
      const distPx = distWorld / Math.max(0.0005, actorObj.toon.px * scale);
      const rigParams = (ardyPose || riderAttach || (fallAt != null && t >= fallAt)) ? null : {
        distancePx: distPx,
        speedNorm,
        gait: effGait,
        pose: effPose,
        facingDir: gaitFacing,
        beatT: dtShot,
      };

      actorObj.toon.place(px, py, pz, cam, spec.tint || [1, 1, 1], scale, spec.pitch || 0, rollDeg);

      if (activeSet && activeSet.keyPos) {
        const kp = new THREE.Vector3(activeSet.keyPos[0] + ox, activeSet.keyPos[1], activeSet.keyPos[2]);
        actorObj.toon.castFrom(kp, false);
      }
      if (activeSet && (activeSet.sunHex || activeSet.hemiHex)) {
        actorObj.toon.applySceneLight(activeSet.sunHex, activeSet.hemiHex, 0.20);
      }

      // Smooth turn-scoped arm gesture envelope (never hard-toggled by voiceOpen > 0.05!)
      const isMouthActive = Boolean(speakingRole && role === speakingRole);
      const vis = isMouthActive ? visemeAt(words, t) : { shape: 'closed', openK: 0 };
      const mouthVal = isMouthActive ? flap(env, t, fps, vis.openK) : (spec.mouth || 0);
      const talkW = speakerTimeline.length
        ? turnTalkWeight(role, t)
        : (role === speakingRole ? 1 : 0);
      const waveA = Math.sin(t * 3.6 + actorObj.seed) * (0.65 + 0.35 * voiceOpenBase);
      const waveB = Math.cos(t * 2.9 + actorObj.seed * 0.7) * (0.65 + 0.35 * voiceOpenBase);
      const restL = [14, 12], restR = [14, 12];
      const talkL = [24 + waveA * 9, 25 + waveB * 5];
      const talkR = [27 - waveA * 6, 22 + waveB * 4];
      const armL = spec.armL || [restL[0] + (talkL[0] - restL[0]) * talkW, restL[1] + (talkL[1] - restL[1]) * talkW];
      const armR = spec.armR || [restR[0] + (talkR[0] - restR[0]) * talkW, restR[1] + (talkR[1] - restR[1]) * talkW];

      actorObj.toon.draw({
        expr: forcedExpr || spec.expr || 'neutral',
        look: lookX,
        lookY: spec.lookY ?? 0,
        mouth: mouthVal,
        viseme: isMouthActive ? vis.shape : 'closed',
        tilt: (spec.tilt || 0) + (isMouthActive ? Math.sin(t * 5.2 + actorObj.seed) * 1.6 * Math.min(1, mouthVal * 1.4) : 0),
        blink: blinkAt(t, actorObj.seed, swapTimesByActor[role] || [], fps),
        sweat: spec.sweat || 0,
        tears: spec.tears || 0,
        blush: spec.blush || 0,
        heart: spec.heart || 0,
        heartbreak: spec.heartbreak || 0,
        breath: spec.breath || 0,
        action: spec.action || null,
        slumped: Boolean(spec.slumped),
        laughMarks: spec.expr === 'laugh' ? 0.85 : (spec.laughMarks || 0),
        lit: spec.lit ?? activeSet?.litSide ?? -1,
        rim: activeSet?.rim || null,
        armL,
        armR,
        propL: spec.propL || null,
        propR: spec.propR || null,
        lean: (spec.lean || 0) + extraLean + talkW * Math.sin(t * 2.2 + actorObj.seed) * 1.4,
        ardyPose,
        rigParams,
        t,
      });

      if (spec.reachWorldR) {
        actorObj.armR.set(1, new THREE.Vector3(spec.reachWorldR[0] + ox, spec.reachWorldR[1], spec.reachWorldR[2]), { sag: 0.08 });
      } else {
        actorObj.armR.hide();
      }
      if (spec.reachWorldL) {
        actorObj.armL.set(-1, new THREE.Vector3(spec.reachWorldL[0] + ox, spec.reachWorldL[1], spec.reachWorldL[2]), { sag: 0.08 });
      } else {
        actorObj.armL.hide();
      }
    }

    let flashVal = 0;
    const flashDur = 4 / Math.max(1, fps);
    for (const tf of flashAtList) {
      if (t >= tf && t < tf + flashDur) {
        const x = (t - tf) / flashDur;
        const tri = x < 0.25 ? (x / 0.25) : ((1 - x) / 0.75);
        flashVal = Math.max(flashVal, 0.85 * Math.max(0, tri));
      }
    }
    const blurSamples = camState.moving > 0.12 ? 6 : 1;
    const lookCfg = {
      ...(activeSet?.look || {}),
      ...(activeShot.look || {}),
      ...(followFocusOverride || {}),
      flash: Math.max(Number((activeShot.look || {}).flash || 0), flashVal),
      blur: blurSamples,
    };
    return lookCfg;
  }

  function renderOverlay(g, t) {
    let activeShot = shots[0] || {};
    for (let i = 0; i < shots.length; i++) {
      if (t >= shots[i].start && t <= shots[i].end + 0.001) {
        activeShot = shots[i];
        break;
      }
    }
    const hideNarrator = Boolean(
      storyboard.hide_narrator ||
      storyboard.narrator_mode === 'none' ||
      storyboard.presentation_mode === 'no_narrator'
    );
    const wantPip = !hideNarrator && (
      storyboard.presentation_mode === 'corner_pip' ||
      Boolean(activeShot.show_narrator_pip)
    );
    const narrTalkW = speakerTimeline.length
      ? turnTalkWeight('narrator', t)
      : (activeShot.speaker === 'narrator' ? 1 : 0);
    if (
      wantPip &&
      narrTalkW > 0.02 &&
      actors.narrator &&
      actors.narrator.toon &&
      actors.narrator.toon.c &&
      !actors.narrator.toon.mesh.visible
    ) {
      const ov = storyboard.overlays || {};
      const shud = ov.status_hud;
      const hasTopHud = Boolean(
        (shud && t >= (shud.start ?? 0) && t <= (shud.end ?? 999)) ||
        (ov.badges || []).some((b) => t >= b.start && t <= b.end) ||
        (ov.counters || []).some((c) => t >= c.start && t <= c.end)
      );
      const pipW = Math.round(ctx.W * (ctx.W > ctx.H ? 0.135 : 0.215));
      const pipH = Math.round(pipW * 1.12);
      const k = ctx.W / 1080;
      const slideX = -(1 - Math.min(1, narrTalkW)) * 28 * k;
      const px = Math.round(ctx.W * 0.038 + slideX);
      const py = Math.round(ctx.H * (hasTopHud ? 0.165 : 0.052));
      const activeTurn = findActiveTurn(t);
      const speakingNow = activeTurn ? activeTurn.role : null;
      const isSpeaking = speakingNow === 'narrator';
      const srcC = actors.narrator.toon.c;

      g.save();
      g.globalAlpha = Math.min(1, narrTalkW);
      g.shadowColor = 'rgba(8, 12, 24, 0.65)';
      g.shadowBlur = 16 * k;
      g.shadowOffsetY = 6 * k;
      g.beginPath();
      g.roundRect(px, py, pipW, pipH, 24 * k);
      g.fillStyle = 'rgba(13, 18, 32, 0.90)';
      g.fill();
      g.shadowColor = 'transparent';

      g.save();
      g.clip();
      g.drawImage(
        srcC,
        srcC.width * 0.13,
        srcC.height * 0.03,
        srcC.width * 0.74,
        srcC.height * 0.56,
        px,
        py + pipH * 0.03,
        pipW,
        pipH * 0.98
      );
      // Optional crisp host badge along bottom edge of PiP frame
      const hostLabel = String(storyboard.host_label || '').trim();
      if (hostLabel) {
        const barH = 34 * k;
        g.fillStyle = 'rgba(10, 14, 24, 0.86)';
        g.fillRect(px, py + pipH - barH, pipW, barH);
        g.fillStyle = '#fbbf24';
        g.font = `900 ${Math.round(18 * k)}px "Arial Black", sans-serif`;
        g.textAlign = 'center';
        g.textBaseline = 'middle';
        g.fillText(hostLabel.toLocaleUpperCase('tr-TR'), px + pipW / 2, py + pipH - barH / 2 + 1 * k, pipW - 16 * k);
      }
      g.restore();

      g.beginPath();
      g.roundRect(px, py, pipW, pipH, 24 * k);
      g.lineWidth = (isSpeaking ? 6 : 3.5) * k;
      g.strokeStyle = isSpeaking ? '#fbbf24' : 'rgba(248, 250, 252, 0.45)';
      g.stroke();
      g.restore();
    }
    drawOverlay(g, storyboard.overlays, t, ctx.W, ctx.H);
  }

  return { updateFrame, renderOverlay, dur: storyboard.duration_sec || 10 };
}
