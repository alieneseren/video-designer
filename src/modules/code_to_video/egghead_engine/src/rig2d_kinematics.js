// rig2d_kinematics.js — Shared Zero-Slip 2-Bone Analytical IK & Stride-Locked 2D Locomotion Engine
// Used by both egghead_engine (Three.js Toon/Mascot canvases) and puppet_comedy (2D Shorts renderer).

const clamp = (x, a, b) => Math.max(a, Math.min(b, x));
const lerp = (a, b, t) => a + (b - a) * t;
const smooth01 = (x) => {
  const c = clamp(x, 0, 1);
  return c * c * (3 - 2 * c);
};
const DEG = Math.PI / 180;

export const GAIT_PRESETS = {
  walk_normal: {
    strideLen: 265,
    stepLift: 46,
    bobAmp: 12,
    leanDeg: 5,
    armSwing: 0.96,
    footRoll: 0.38,
    crouchY: 2,
    headDroop: 0,
  },
  walk_tired: {
    strideLen: 215,
    stepLift: 24,
    bobAmp: 8,
    leanDeg: 10,
    armSwing: 0.48,
    footRoll: 0.22,
    crouchY: 7,
    headDroop: 8,
  },
  walk_sneak: {
    strideLen: 235,
    stepLift: 56,
    bobAmp: 6,
    leanDeg: 13,
    armSwing: 0.72,
    footRoll: 0.45,
    crouchY: 13,
    headDroop: 4,
  },
  walk_happy: {
    strideLen: 280,
    stepLift: 58,
    bobAmp: 20,
    leanDeg: 2,
    armSwing: 1.15,
    footRoll: 0.42,
    crouchY: 0,
    headDroop: -3,
  },
  jog: {
    strideLen: 315,
    stepLift: 74,
    bobAmp: 22,
    leanDeg: 12,
    armSwing: 1.25,
    footRoll: 0.50,
    crouchY: 8,
    headDroop: 0,
  },
  run: {
    strideLen: 350,
    stepLift: 90,
    bobAmp: 26,
    leanDeg: 17,
    armSwing: 1.42,
    footRoll: 0.56,
    crouchY: 10,
    headDroop: 2,
  },
};

export const POSE_PRESETS = new Set([
  'idle_stand',
  'sit_chair',
  'sit_slumped',
  'hold_phone_ear',
  'hand_over',
  'shock_jump',
  'cry_kneel',
]);

/**
 * Exact 2-bone analytical Inverse Kinematics solver in Canvas coordinates (+X right, +Y down).
 * bendDir = +facingDir bends knees forward (+X when facing right, -X when facing left).
 * bendDir = -facingDir bends elbows backward (-X when facing right, +X when facing left).
 */
export function solveTwoBoneIK(rootX, rootY, targetX, targetY, len1, len2, bendDir = 1) {
  const L1 = Math.max(4, Number(len1) || 100);
  const L2 = Math.max(4, Number(len2) || 100);
  const dx = targetX - rootX;
  const dy = targetY - rootY;
  const rawDist = Math.hypot(dx, dy);

  const minReach = Math.abs(L1 - L2) + 0.01;
  const maxReach = (L1 + L2) * 0.996;
  const d = clamp(rawDist < 1e-4 ? minReach : rawDist, minReach, maxReach);

  const cosAlpha = clamp((L1 * L1 + d * d - L2 * L2) / (2 * L1 * d), -1, 1);
  const alpha = Math.acos(cosAlpha);
  const baseAng = rawDist < 1e-4 ? Math.PI * 0.5 : Math.atan2(dy, dx);
  const sign = bendDir >= 0 ? 1 : -1;
  const jointAng = baseAng - sign * alpha;

  const jx = rootX + Math.cos(jointAng) * L1;
  const jy = rootY + Math.sin(jointAng) * L1;

  // Compute exact end point using actual segment direction from joint -> target,
  // preserving exact L2 bone length even if target was beyond maxReach or inside minReach.
  const exRaw = targetX - jx;
  const eyRaw = targetY - jy;
  const eLen = Math.hypot(exRaw, eyRaw);
  const ex = eLen > 1e-5 ? jx + (exRaw / eLen) * L2 : jx;
  const ey = eLen > 1e-5 ? jy + (eyRaw / eLen) * L2 : jy + L2;

  return {
    root: { x: rootX, y: rootY },
    joint: { x: jx, y: jy },
    end: { x: ex, y: ey },
  };
}

function defaultDims(dims = {}) {
  const cx = Number(dims.cx ?? 384);
  const hipY = Number(dims.hipY ?? 644);
  const soleY = Number(dims.soleY ?? 986);
  const legSpan = Math.max(60, soleY - hipY);
  const thighLen = Number(dims.thighLen ?? legSpan * 0.518);
  const shinLen = Number(dims.shinLen ?? legSpan * 0.518);
  const shoulderY = Number(dims.shoulderY ?? 356);
  const shoulderHalfW = Number(dims.shoulderHalfW ?? 72);
  const upperArmLen = Number(dims.upperArmLen ?? legSpan * 0.33);
  const foreArmLen = Number(dims.foreArmLen ?? legSpan * 0.305);
  const hipSpread = Number(dims.hipSpread ?? 34);
  const headY = Number(dims.headY ?? 200);
  const armBaseDist = Number(dims.armBaseDist ?? (upperArmLen + foreArmLen) * 0.78);
  return {
    cx,
    hipY,
    soleY,
    legSpan,
    thighLen,
    shinLen,
    shoulderY,
    shoulderHalfW,
    upperArmLen,
    foreArmLen,
    hipSpread,
    headY,
    armBaseDist,
  };
}

function solveLegFootTarget(rootX, rootY, footX, footY, L1, L2, facingDir, footAngle, side, z) {
  const solved = solveTwoBoneIK(rootX, rootY, footX, footY, L1, L2, facingDir);
  return {
    side,
    z,
    root: solved.root,
    joint: solved.joint,
    end: solved.end,
    footAngle,
    facingDir,
  };
}

function solveArmTarget(rootX, rootY, handX, handY, L1, L2, facingDir, side, z, bendOverride = null) {
  const bDir = bendOverride != null ? bendOverride : -facingDir;
  const solved = solveTwoBoneIK(rootX, rootY, handX, handY, L1, L2, bDir);
  return {
    side,
    z,
    root: solved.root,
    joint: solved.joint,
    end: solved.end,
  };
}

/**
 * Computes deterministic, contact-locked gait targets from traveled pixel distance.
 * When speedNorm > 0, stance foot moves backward relative to body root at the exact
 * opposite rate of world displacement (zero ground slip).
 */
export function sampleGait(distancePx = 0, speedNorm = 0, style = 'walk_normal', facingDir = 1, rawDims = {}) {
  const D = defaultDims(rawDims);
  const cfg = GAIT_PRESETS[style] || GAIT_PRESETS.walk_normal;
  const dir = facingDir >= 0 ? 1 : -1;
  const sp = clamp(Number(speedNorm) || 0, 0, 1);

  // Scale stride & bounce cleanly to character proportions (covering both tall eggheads & stubbier 2D puppets)
  const propScale = Math.max(D.legSpan / 342, D.shoulderHalfW / 82 * 0.88);
  const vScale = D.legSpan / 342;
  const strideLen = cfg.strideLen * propScale;
  const stepLift = cfg.stepLift * vScale;
  const bobAmp = cfg.bobAmp * vScale;
  const crouchY = cfg.crouchY * vScale;

  // Cycle fraction wrapped smoothly to [0, 1)
  const rawCycle = (Number(distancePx) || 0) / Math.max(20, strideLen);
  const phaseA = ((rawCycle % 1) + 1) % 1;
  const phaseB = (phaseA + 0.5) % 1;

  // 4-phase vertical pelvis wave (peaks twice per full cycle at passing positions)
  const bobY = (-Math.cos(phaseA * Math.PI * 4) * bobAmp * 0.5 + crouchY) * sp;
  const hipY = D.hipY + bobY;
  const shoulderY = D.shoulderY + bobY;

  const halfStride = strideLen * 0.25;
  const restFootSpread = D.hipSpread * 0.85;

  const evalLegCycle = (phase, side) => {
    // Profile depth narrows hip separation visually while keeping distinct front/back legs
    const depthSign = side * dir; // -1 = back leg (farther from viewer), +1 = front leg
    const profileK = sp * 0.82;
    const hipX = D.cx + lerp(side * D.hipSpread, side * D.hipSpread * 0.35, profileK);

    let footXWalk;
    let footYWalk;
    let footAngleWalk;

    if (phase < 0.5) {
      // STANCE PHASE: linear sweep from +halfStride to -halfStride cancels forward body travel exactly
      const s = phase * 2; // 0..1
      footXWalk = D.cx + dir * (halfStride * (1 - 2 * s));
      footYWalk = D.soleY;
      // Subtle heel-strike settle -> flat -> toe-off lift angle
      if (s < 0.16) {
        footAngleWalk = dir * cfg.footRoll * 0.45 * (1 - s / 0.16);
      } else if (s > 0.82) {
        footAngleWalk = -dir * cfg.footRoll * 0.65 * ((s - 0.82) / 0.18);
      } else {
        footAngleWalk = 0;
      }
    } else {
      // SWING PHASE: foot lifts, bends knee smoothly forward, and swings -halfStride -> +halfStride
      const u = (phase - 0.5) * 2; // 0..1
      const su = smooth01(u);
      footXWalk = D.cx + dir * (-halfStride + su * halfStride * 2);
      const arc = Math.sin(u * Math.PI);
      footYWalk = D.soleY - arc * stepLift;
      // Sneak leads softly with toe down; normal/run tilts heel-down near landing
      footAngleWalk = style === 'walk_sneak'
        ? dir * 0.22 * arc
        : dir * cfg.footRoll * lerp(-0.55, 0.52, su) * (0.35 + 0.65 * arc);
    }

    const idleFootX = D.cx + side * restFootSpread;
    const idleFootY = D.soleY;
    const footX = lerp(idleFootX, footXWalk, sp);
    const footY = lerp(idleFootY, footYWalk, sp);
    const footAng = lerp(0, footAngleWalk, sp);

    return solveLegFootTarget(
      hipX,
      hipY,
      footX,
      footY,
      D.thighLen,
      D.shinLen,
      dir,
      footAng,
      side,
      depthSign,
    );
  };

  // Back leg draws first, front leg draws after (plus slight swing priority)
  const legLeft = evalLegCycle(phaseA, -1);
  const legRight = evalLegCycle(phaseB, 1);
  const legs = [legLeft, legRight].sort((a, b) => a.z - b.z);

  // Opposite-phase arm swing synced directly to stride angle
  const armPhase = phaseA * Math.PI * 2;
  const evalArmCycle = (side, phaseSign) => {
    const depthSign = side * dir; // -1 = back arm (behind torso), +1 = front arm
    const profileK = sp * 0.82;
    const sx = D.cx + lerp(side * D.shoulderHalfW, side * D.shoulderHalfW * 0.42, profileK);
    const sy = shoulderY;

    const swingWave = Math.sin(armPhase + (phaseSign > 0 ? 0 : Math.PI));
    const armArc = swingWave * cfg.armSwing * sp;

    // Rest hand hangs comfortably near side hip; swing arcs forward & slightly up at extremes
    const restHX = sx + side * D.shoulderHalfW * 0.16;
    const restHY = sy + D.armBaseDist;

    const swingHX = sx + dir * armArc * (D.upperArmLen * 1.45);
    const swingHY = sy + D.armBaseDist - Math.abs(armArc) * (D.upperArmLen * 0.48) - (style === 'jog' || style === 'run' ? D.upperArmLen * 0.34 : 0);

    const hx = lerp(restHX, swingHX, sp);
    const hy = lerp(restHY, swingHY, sp);

    return solveArmTarget(
      sx,
      sy,
      hx,
      hy,
      D.upperArmLen,
      D.foreArmLen,
      dir,
      side,
      depthSign,
      -dir,
    );
  };

  // Left arm swings opposite to left leg (front when right leg swings forward -> +1)
  const armLeft = evalArmCycle(-1, -1);
  const armRight = evalArmCycle(1, 1);
  const arms = [armLeft, armRight].sort((a, b) => a.z - b.z);

  return {
    legs,
    arms,
    pelvisBobY: bobY,
    leanDeg: dir * cfg.leanDeg * sp,
    headLagDeg: -Math.sin(phaseA * Math.PI * 2) * 2.4 * sp + dir * cfg.headDroop * sp,
    profileK: sp * 0.82,
    squashX: 1,
    squashY: 1,
    isMoving: sp > 0.05,
    mode: sp > 0.05 ? style : 'idle_stand',
  };
}

/**
 * Evaluates full-body expressive pose targets (sitting, phone-to-ear, handing over prop, shock jump, kneel).
 */
export function samplePose(poseName = 'idle_stand', t = 0, facingDir = 1, rawDims = {}, opts = {}) {
  const D = defaultDims(rawDims);
  const dir = facingDir >= 0 ? 1 : -1;
  const pose = String(poseName || 'idle_stand');

  let pelvisBobY = 0;
  let leanDeg = 0;
  let headLagDeg = 0;
  let squashX = 1;
  let squashY = 1;
  let profileK = 0.25;

  const breath = Math.sin((Number(t) || 0) * 2.8) * (D.legSpan * 0.008);

  // Default standing foot / hand targets
  let lFoot = { x: D.cx - D.hipSpread * 0.9, y: D.soleY, ang: 0 };
  let rFoot = { x: D.cx + D.hipSpread * 0.9, y: D.soleY, ang: 0 };
  let lHand = { x: D.cx - D.shoulderHalfW * 1.15, y: D.shoulderY + D.armBaseDist };
  let rHand = { x: D.cx + D.shoulderHalfW * 1.15, y: D.shoulderY + D.armBaseDist };

  if (pose === 'sit_chair' || pose === 'sitting') {
    pelvisBobY = D.legSpan * 0.34;
    profileK = 0.35;
    leanDeg = dir * 2;
    const kneeOut = dir * D.thighLen * 0.62;
    lFoot = { x: D.cx - D.hipSpread * 0.72 + kneeOut, y: D.soleY - D.legSpan * 0.06, ang: 0 };
    rFoot = { x: D.cx + D.hipSpread * 0.72 + kneeOut * 1.05, y: D.soleY - D.legSpan * 0.06, ang: 0 };
    lHand = { x: D.cx - D.shoulderHalfW * 0.92 + dir * 24, y: D.shoulderY + pelvisBobY + D.upperArmLen * 1.25 };
    rHand = { x: D.cx + D.shoulderHalfW * 0.92 + dir * 28, y: D.shoulderY + pelvisBobY + D.upperArmLen * 1.25 };
  } else if (pose === 'sit_slumped') {
    pelvisBobY = D.legSpan * 0.38 + breath * 0.4;
    profileK = 0.35;
    leanDeg = dir * 13;
    headLagDeg = dir * 9;
    const kneeOut = dir * D.thighLen * 0.58;
    lFoot = { x: D.cx - D.hipSpread * 0.68 + kneeOut, y: D.soleY - D.legSpan * 0.05, ang: 0 };
    rFoot = { x: D.cx + D.hipSpread * 0.68 + kneeOut * 1.04, y: D.soleY - D.legSpan * 0.05, ang: 0 };
    lHand = { x: D.cx + dir * D.shoulderHalfW * 0.45, y: D.shoulderY + pelvisBobY + D.upperArmLen * 1.38 };
    rHand = { x: D.cx + dir * D.shoulderHalfW * 0.72, y: D.shoulderY + pelvisBobY + D.upperArmLen * 1.38 };
  } else if (pose === 'hold_phone_ear') {
    pelvisBobY = breath;
    profileK = 0.25;
    leanDeg = dir * -2;
    const phoneX = D.cx + dir * D.shoulderHalfW * 0.72;
    const phoneY = D.headY + (D.legSpan * 0.08);
    if (dir >= 0) {
      rHand = { x: phoneX, y: phoneY };
    } else {
      lHand = { x: phoneX, y: phoneY };
    }
  } else if (pose === 'hand_over') {
    pelvisBobY = breath;
    leanDeg = dir * 8;
    const reachX = D.cx + dir * (D.shoulderHalfW + D.upperArmLen * 1.45);
    const reachY = D.shoulderY + D.upperArmLen * 0.35;
    if (dir >= 0) {
      rHand = { x: reachX, y: reachY };
    } else {
      lHand = { x: reachX, y: reachY };
    }
  } else if (pose === 'shock_jump') {
    const beatT = clamp(Number(opts.beatT ?? t) || 0, 0, 1.2);
    const jumpDur = 0.55;
    const u = clamp(beatT / jumpDur, 0, 1);
    const arc = Math.sin(u * Math.PI);
    const airY = arc * D.legSpan * 0.38;
    pelvisBobY = -airY;
    squashX = u < 0.16 ? 1.12 : (1 - arc * 0.10);
    squashY = u < 0.16 ? 0.88 : (1 + arc * 0.12);
    leanDeg = -dir * 6 * arc;
    // Tuck knees upward during jump arc
    const tuckY = D.soleY - airY * 1.35;
    lFoot = { x: D.cx - D.hipSpread * 1.05 - dir * 18 * arc, y: tuckY, ang: -dir * 0.35 * arc };
    rFoot = { x: D.cx + D.hipSpread * 1.05 + dir * 24 * arc, y: tuckY - 14 * arc, ang: dir * 0.35 * arc };
    lHand = { x: D.cx - D.shoulderHalfW * 1.45, y: D.shoulderY + pelvisBobY - D.upperArmLen * 0.85 * arc };
    rHand = { x: D.cx + D.shoulderHalfW * 1.45, y: D.shoulderY + pelvisBobY - D.upperArmLen * 0.85 * arc };
  } else if (pose === 'cry_kneel') {
    pelvisBobY = D.legSpan * 0.44;
    leanDeg = dir * 14;
    headLagDeg = dir * 11;
    // Knees planted forward, feet tucked back
    lFoot = { x: D.cx - D.hipSpread * 0.65 - dir * D.shinLen * 0.72, y: D.soleY, ang: dir * 0.35 };
    rFoot = { x: D.cx + D.hipSpread * 0.65 - dir * D.shinLen * 0.62, y: D.soleY, ang: dir * 0.35 };
    const faceCoverY = D.headY + pelvisBobY + D.legSpan * 0.10;
    lHand = { x: D.cx + dir * 24 - 16, y: faceCoverY };
    rHand = { x: D.cx + dir * 24 + 16, y: faceCoverY };
  } else {
    pelvisBobY = breath;
  }

  const hipY = D.hipY + pelvisBobY;
  const shoulderY = D.shoulderY + pelvisBobY;

  const legL = solveLegFootTarget(
    D.cx - D.hipSpread * (1 - profileK * 0.35),
    hipY,
    lFoot.x,
    lFoot.y,
    D.thighLen,
    D.shinLen,
    dir,
    lFoot.ang,
    -1,
    -1 * dir,
  );
  const legR = solveLegFootTarget(
    D.cx + D.hipSpread * (1 - profileK * 0.35),
    hipY,
    rFoot.x,
    rFoot.y,
    D.thighLen,
    D.shinLen,
    dir,
    rFoot.ang,
    1,
    1 * dir,
  );
  const legs = [legL, legR].sort((a, b) => a.z - b.z);

  const sLX = D.cx - D.shoulderHalfW * (1 - profileK * 0.35);
  const sRX = D.cx + D.shoulderHalfW * (1 - profileK * 0.35);
  const armL = solveArmTarget(sLX, shoulderY, lHand.x, lHand.y, D.upperArmLen, D.foreArmLen, dir, -1, -1 * dir);
  const armR = solveArmTarget(sRX, shoulderY, rHand.x, rHand.y, D.upperArmLen, D.foreArmLen, dir, 1, 1 * dir);
  const arms = [armL, armR].sort((a, b) => a.z - b.z);

  return {
    legs,
    arms,
    pelvisBobY,
    leanDeg,
    headLagDeg,
    profileK,
    squashX,
    squashY,
    isMoving: false,
    mode: pose,
  };
}

export function blendRigState(a, b, alpha) {
  if (!a) return b;
  if (!b) return a;
  const k = smooth01(alpha);
  if (k <= 0.001) return a;
  if (k >= 0.999) return b;

  const blendPart = (pa, pb) => ({
    ...pb,
    z: lerp(pa.z ?? 0, pb.z ?? 0, k),
    footAngle: lerp(pa.footAngle ?? 0, pb.footAngle ?? 0, k),
    root: { x: lerp(pa.root.x, pb.root.x, k), y: lerp(pa.root.y, pb.root.y, k) },
    joint: { x: lerp(pa.joint.x, pb.joint.x, k), y: lerp(pa.joint.y, pb.joint.y, k) },
    end: { x: lerp(pa.end.x, pb.end.x, k), y: lerp(pa.end.y, pb.end.y, k) },
  });

  const bySide = (list, side) => list.find((it) => it.side === side) || list[0];
  const legs = [-1, 1].map((s) => blendPart(bySide(a.legs, s), bySide(b.legs, s))).sort((x, y) => x.z - y.z);
  const arms = [-1, 1].map((s) => blendPart(bySide(a.arms, s), bySide(b.arms, s))).sort((x, y) => x.z - y.z);

  return {
    legs,
    arms,
    pelvisBobY: lerp(a.pelvisBobY, b.pelvisBobY, k),
    leanDeg: lerp(a.leanDeg, b.leanDeg, k),
    headLagDeg: lerp(a.headLagDeg, b.headLagDeg, k),
    profileK: lerp(a.profileK, b.profileK, k),
    squashX: lerp(a.squashX ?? 1, b.squashX ?? 1, k),
    squashY: lerp(a.squashY ?? 1, b.squashY ?? 1, k),
    isMoving: Boolean(b.isMoving),
    mode: b.mode,
  };
}

/**
 * Single deterministic evaluator combining gait locomotion & expressive poses.
 */
export function evaluateRigState({
  distancePx = 0,
  speedNorm = 0,
  gait = 'walk_normal',
  pose = 'idle_stand',
  t = 0,
  facingDir = 1,
  dims = {},
  opts = {},
} = {}) {
  const sp = clamp(Number(speedNorm) || 0, 0, 1);
  if (sp > 0.02) {
    const walking = sampleGait(distancePx, sp, gait, facingDir, dims);
    if (pose && POSE_PRESETS.has(pose) && pose !== 'idle_stand') {
      // Allow upper-body poses like hold_phone_ear while walking!
      const poseState = samplePose(pose, t, facingDir, dims, opts);
      if (pose === 'hold_phone_ear' || pose === 'hand_over') {
        const frontArm = poseState.arms.find((a) => a.z >= 0) || poseState.arms[1];
        const idx = walking.arms.findIndex((a) => a.side === frontArm.side);
        if (idx >= 0) walking.arms[idx] = frontArm;
      }
    }
    return walking;
  }
  const effPose = POSE_PRESETS.has(pose) ? pose : (pose === 'sitting' ? 'sit_chair' : 'idle_stand');
  return samplePose(effPose, t, facingDir, dims, opts);
}

/**
 * Draws an articulated 2-bone leg (Hip -> Knee -> Ankle) + rotated cartoon shoe.
 * Supports limbStyle: 'trousers' (StickmanDunyasi / human_actor) or 'stick' (1 Fikra Daha / egghead).
 */
export function drawArticulatedLeg(ctx, leg, cfg = {}) {
  if (!leg) return;
  const outline = cfg.outline || '#2a1a2c';
  const limbStyle = cfg.limbStyle || 'stick';
  const pantsColor = cfg.pantsColor || '#283654';
  const shoeColor = cfg.shoeColor || outline;
  const limbWidth = Number(cfg.limbWidth ?? (limbStyle === 'trousers' ? 26 : 13));
  const innerWidth = Number(cfg.innerWidth ?? Math.round(limbWidth * 0.56));
  const shoeRx = Number(cfg.shoeRx ?? 26);
  const shoeRy = Number(cfg.shoeRy ?? 12.5);
  const whiteSole = Boolean(cfg.whiteSole ?? (limbStyle === 'trousers'));
  const dir = leg.facingDir >= 0 ? 1 : -1;

  ctx.save();
  ctx.lineCap = 'round';
  ctx.lineJoin = 'round';

  // Two straight-bone segments meeting cleanly at exact IK knee joint
  const traceLeg = () => {
    ctx.beginPath();
    ctx.moveTo(leg.root.x, leg.root.y);
    ctx.lineTo(leg.joint.x, leg.joint.y);
    ctx.lineTo(leg.end.x, leg.end.y);
  };

  traceLeg();
  ctx.strokeStyle = outline;
  ctx.lineWidth = limbWidth;
  ctx.stroke();

  if (limbStyle === 'trousers') {
    traceLeg();
    ctx.strokeStyle = pantsColor;
    ctx.lineWidth = innerWidth;
    ctx.stroke();
  }

  // Articulated shoe / paw at ankle with heel-to-toe orientation
  ctx.save();
  ctx.translate(leg.end.x + dir * (shoeRx * 0.34), leg.end.y + shoeRy * 0.25);
  ctx.rotate(leg.footAngle || 0);
  ctx.fillStyle = shoeColor;
  ctx.strokeStyle = outline;
  ctx.lineWidth = cfg.shoeStrokeWidth ?? 5;
  ctx.beginPath();
  ctx.ellipse(0, 0, shoeRx, shoeRy, 0, 0, Math.PI * 2);
  ctx.fill();
  if (limbStyle === 'trousers' || shoeColor !== outline) {
    ctx.stroke();
  }
  if (whiteSole) {
    ctx.fillStyle = '#ffffff';
    ctx.fillRect(-shoeRx * 0.62, shoeRy * 0.36, shoeRx * 1.24, Math.max(3, shoeRy * 0.34));
  }
  ctx.restore();

  ctx.restore();
}

/**
 * Draws an articulated 2-bone arm (Shoulder -> Elbow -> Hand) + optional held prop.
 */
export function drawArticulatedArm(ctx, arm, propDrawFn = null, cfg = {}) {
  if (!arm) return;
  const outline = cfg.outline || '#2a1a2c';
  const handColor = cfg.handColor || outline;
  const sleeveColor = cfg.sleeveColor || null;
  const limbWidth = Number(cfg.limbWidth ?? 13);
  const handR = Number(cfg.handR ?? 15.5);

  ctx.save();
  ctx.lineCap = 'round';
  ctx.lineJoin = 'round';

  const traceArm = () => {
    ctx.beginPath();
    ctx.moveTo(arm.root.x, arm.root.y);
    ctx.lineTo(arm.joint.x, arm.joint.y);
    ctx.lineTo(arm.end.x, arm.end.y);
  };

  traceArm();
  ctx.strokeStyle = outline;
  ctx.lineWidth = limbWidth;
  ctx.stroke();

  if (sleeveColor) {
    traceArm();
    ctx.strokeStyle = sleeveColor;
    ctx.lineWidth = Math.max(4, limbWidth * 0.54);
    ctx.stroke();
  }

  if (typeof propDrawFn === 'function') {
    propDrawFn(ctx, arm.end.x, arm.end.y, arm.side);
  }

  ctx.fillStyle = handColor;
  ctx.strokeStyle = outline;
  ctx.lineWidth = 5;
  ctx.beginPath();
  ctx.arc(arm.end.x, arm.end.y, handR, 0, Math.PI * 2);
  ctx.fill();
  if (handColor !== outline) {
    ctx.stroke();
  }

  ctx.restore();
}
