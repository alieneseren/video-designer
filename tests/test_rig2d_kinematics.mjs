import test from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import path from 'node:path';

import {
  GAIT_PRESETS,
  solveTwoBoneIK,
  sampleGait,
  samplePose,
  blendRigState,
  evaluateRigState,
} from '../src/modules/code_to_video/egghead_engine/src/rig2d_kinematics.js';

const dist = (a, b) => Math.hypot(a.x - b.x, a.y - b.y);

test('solveTwoBoneIK preserves bone lengths and bends knees forward', () => {
  const L1 = 180;
  const L2 = 180;
  const root = { x: 384, y: 644 };

  for (const dir of [1, -1]) {
    for (const dx of [-60, -25, 0, 25, 60]) {
      const target = { x: root.x + dx, y: 986 };
      const solved = solveTwoBoneIK(root.x, root.y, target.x, target.y, L1, L2, dir);

      assert.ok(Math.abs(dist(solved.root, solved.joint) - L1) < 1e-4, 'thigh length exact');
      assert.ok(Math.abs(dist(solved.joint, solved.end) - L2) < 1e-4, 'shin length exact');
      assert.ok(dist(solved.end, target) < 1e-4, 'foot reaches reachable target');

      const midX = (solved.root.x + solved.end.x) * 0.5;
      if (dir > 0) {
        assert.ok(solved.joint.x > midX, `knee (${solved.joint.x}) must bend forward (+X) > midX (${midX})`);
      } else {
        assert.ok(solved.joint.x < midX, `knee (${solved.joint.x}) must bend forward (-X) < midX (${midX})`);
      }
    }
  }
});

test('sampleGait stance foot has zero world-space slip across all gaits', () => {
  const dims = { cx: 384, hipY: 644, soleY: 986, thighLen: 185, shinLen: 185 };

  for (const style of ['walk_normal', 'walk_tired', 'walk_sneak', 'run']) {
    const stride = GAIT_PRESETS[style].strideLen;
    for (const dir of [1, -1]) {
      let anchorWorldX = null;
      // Sweep strictly inside leg-B's stance half (distance in [0.05..0.42] * stride -> leg with side=-1 has phaseA in [0.05..0.42])
      for (let f = 0.05; f <= 0.42; f += 0.05) {
        const dPx = f * stride;
        const worldBodyX = 100 + dir * dPx;
        const st = sampleGait(dPx, 1.0, style, dir, dims);
        const stanceLeg = st.legs.find((l) => l.side === -1);
        assert.ok(stanceLeg, 'stance leg found');
        // Leg must stay planted on the ground during stance
        assert.ok(Math.abs(stanceLeg.end.y - dims.soleY) < 1e-3, `${style} stance foot lifted off ground`);

        const footWorldX = worldBodyX + (stanceLeg.end.x - dims.cx);
        if (anchorWorldX === null) {
          anchorWorldX = footWorldX;
        } else {
          const slip = Math.abs(footWorldX - anchorWorldX);
          assert.ok(slip < 1.5, `${style} dir=${dir} slipped by ${slip}px at phase ${f}`);
        }
      }
    }
  }
});

test('speedNorm=0 enforces stationary idle stance regardless of distancePx', () => {
  const a = sampleGait(0, 0, 'walk_normal', 1);
  const b = sampleGait(217, 0, 'walk_normal', 1);
  assert.equal(a.isMoving, false);
  assert.equal(a.mode, 'idle_stand');
  assert.ok(Math.abs(a.legs[0].end.x - b.legs[0].end.x) < 1e-6);
  assert.ok(Math.abs(a.legs[1].end.x - b.legs[1].end.x) < 1e-6);
});

test('poses solve sit_chair, hold_phone_ear, shock_jump and blend smoothly', () => {
  const sit = samplePose('sit_chair', 0, 1);
  const stand = samplePose('idle_stand', 0, 1);
  assert.ok(sit.pelvisBobY > 80, 'sit_chair lowers pelvis significantly');
  const sitFrontLeg = sit.legs.find((l) => l.side === 1);
  assert.ok(sitFrontLeg.joint.x > sitFrontLeg.root.x + 60, 'seated knee projects forward');

  const phone = evaluateRigState({ speedNorm: 0, pose: 'hold_phone_ear', facingDir: 1, t: 0.5 });
  const frontArm = phone.arms.find((a) => a.side === 1);
  assert.ok(frontArm.end.y < frontArm.root.y, 'hold_phone_ear raises hand above shoulder');

  const midBlend = blendRigState(stand, sit, 0.5);
  assert.ok(midBlend.pelvisBobY > stand.pelvisBobY && midBlend.pelvisBobY < sit.pelvisBobY);

  const jump = samplePose('shock_jump', 0.25, 1, {}, { beatT: 0.275 });
  assert.ok(jump.pelvisBobY < -50, 'shock_jump elevates pelvis mid-air');
});

test('egghead_engine and puppet_comedy rig2d_kinematics.js are byte-identical', () => {
  const root = path.resolve(path.dirname(new URL(import.meta.url).pathname), '..');
  const a = fs.readFileSync(path.join(root, 'src/modules/code_to_video/egghead_engine/src/rig2d_kinematics.js'));
  const b = fs.readFileSync(path.join(root, 'src/modules/puppet_comedy/renderer/rig2d_kinematics.js'));
  assert.equal(Buffer.compare(a, b), 0, 'Both engine copies of rig2d_kinematics.js must remain identical');
});
