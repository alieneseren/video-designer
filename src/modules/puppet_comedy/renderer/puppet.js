// puppet.js — 2D Vector Cutout Puppet Rig (Fikri Kereviz / Cyanide & Happiness aesthetic)
// Thick warm-dark outlines, round expressive heads, stick arms/legs, cel cheek shading,
// 13 eye/brow expressions, audio-reactive lip-sync mouths, and comedic anime/cartoon FX.

import { roundRectPath } from './sets.js';
import { evaluateRigState, drawArticulatedLeg, drawArticulatedArm } from './rig2d_kinematics.js';

function drawEyesAndBrows(ctx, expr, vis, t, charSeed) {
  const outline = vis.outline || '#2C221E';
  // Deterministic natural blink every ~3.4s for non-locked expressions
  const blinkAllowed = ['normal', 'happy', 'smug', 'suspicious', 'stuffed', 'drool'].includes(expr);
  const blinkCycle = (t + charSeed * 1.37) % 3.5;
  const isBlinking = blinkAllowed && blinkCycle > 3.36;

  const lx = -22;
  const rx = 22;
  const ey = -8;

  ctx.save();
  ctx.strokeStyle = outline;
  ctx.lineCap = 'round';
  ctx.lineJoin = 'round';

  const drawLashes = (ex, eyeY, dir) => {
    if (!vis.lashes) return;
    ctx.lineWidth = 4;
    ctx.beginPath();
    ctx.moveTo(ex + dir * 10, eyeY - 7);
    ctx.lineTo(ex + dir * 17, eyeY - 13);
    ctx.moveTo(ex + dir * 12, eyeY - 2);
    ctx.lineTo(ex + dir * 19, eyeY - 5);
    ctx.stroke();
  };

  if (isBlinking || expr === 'closed_laugh') {
    ctx.lineWidth = 5.5;
    for (const [ex, dir] of [[lx, -1], [rx, 1]]) {
      ctx.beginPath();
      if (expr === 'closed_laugh') {
        // Happy arched ^ ^ eyes
        ctx.arc(ex, ey + 4, 12, Math.PI * 1.12, Math.PI * 1.88);
      } else {
        ctx.moveTo(ex - 11, ey);
        ctx.quadraticCurveTo(ex, ey + 5, ex + 11, ey);
      }
      ctx.stroke();
    }
    // High happy brows
    ctx.lineWidth = vis.brows_thick ? 6 : 4.5;
    ctx.beginPath();
    ctx.moveTo(lx - 13, ey - 20);
    ctx.quadraticCurveTo(lx, ey - 27, lx + 11, ey - 20);
    ctx.moveTo(rx - 11, ey - 20);
    ctx.quadraticCurveTo(rx, ey - 27, rx + 13, ey - 20);
    ctx.stroke();
    ctx.restore();
    return;
  }

  if (expr === 'cry') {
    // Squeezed > < eyes with streaming cyan cartoon tears!
    ctx.lineWidth = 6;
    ctx.beginPath();
    ctx.moveTo(lx - 13, ey - 9);
    ctx.lineTo(lx + 7, ey);
    ctx.lineTo(lx - 13, ey + 9);
    ctx.moveTo(rx + 13, ey - 9);
    ctx.lineTo(rx - 7, ey);
    ctx.lineTo(rx + 13, ey + 9);
    ctx.stroke();

    // Streaming anime tear waterfalls
    const wave = Math.sin(t * 24) * 3;
    ctx.fillStyle = '#38BDF8';
    ctx.strokeStyle = '#0284C7';
    ctx.lineWidth = 2.5;
    for (const ex of [lx - 4, rx + 4]) {
      ctx.beginPath();
      ctx.moveTo(ex - 6, ey + 7);
      ctx.quadraticCurveTo(ex - 9 + wave, ey + 34, ex - 4, ey + 64);
      ctx.lineTo(ex + 6, ey + 64);
      ctx.quadraticCurveTo(ex + 9 + wave, ey + 34, ex + 6, ey + 7);
      ctx.closePath();
      ctx.fill();
      ctx.stroke();
    }
    ctx.restore();
    return;
  }

  if (expr === 'shock' || expr === 'panic') {
    // Big white sclera circles with tiny shaky pupils!
    const jitter = expr === 'panic' ? Math.sin(t * 55) * 1.8 : 0;
    for (const ex of [lx, rx]) {
      ctx.fillStyle = '#FFFFFF';
      ctx.lineWidth = 4.5;
      ctx.beginPath();
      ctx.arc(ex, ey, 15.5, 0, Math.PI * 2);
      ctx.fill();
      ctx.stroke();
      ctx.fillStyle = outline;
      ctx.beginPath();
      ctx.arc(ex + jitter, ey + jitter * 0.5, expr === 'panic' ? 4.2 : 5.5, 0, Math.PI * 2);
      ctx.fill();
    }
    // Raised dramatic brows
    ctx.lineWidth = vis.brows_thick ? 6 : 4.5;
    ctx.beginPath();
    ctx.moveTo(lx - 14, ey - 24);
    ctx.quadraticCurveTo(lx, ey - 33, lx + 12, ey - 22);
    ctx.moveTo(rx - 12, ey - 22);
    ctx.quadraticCurveTo(rx, ey - 33, rx + 14, ey - 24);
    ctx.stroke();
    ctx.restore();
    return;
  }

  if (expr === 'drool' || expr === 'puppy') {
    // Huge glistening sparkly cartoon eyes!
    for (const [ex, dir] of [[lx, -1], [rx, 1]]) {
      ctx.fillStyle = outline;
      ctx.beginPath();
      ctx.ellipse(ex, ey, 14, 16, 0, 0, Math.PI * 2);
      ctx.fill();
      // Big sparkle + tiny secondary sparkle
      const pulse = 1 + Math.sin(t * 14) * 0.14;
      ctx.fillStyle = '#FFFFFF';
      ctx.beginPath();
      ctx.arc(ex - 4, ey - 5, 5.2 * pulse, 0, Math.PI * 2);
      ctx.fill();
      ctx.beginPath();
      ctx.arc(ex + 5, ey + 5, 2.5 * pulse, 0, Math.PI * 2);
      ctx.fill();
      drawLashes(ex, ey, dir);
    }
    // Worried/eager upturned brows
    ctx.lineWidth = vis.brows_thick ? 5.5 : 4;
    ctx.beginPath();
    ctx.moveTo(lx - 13, ey - 20);
    ctx.lineTo(lx + 11, ey - 26);
    ctx.moveTo(rx - 11, ey - 26);
    ctx.lineTo(rx + 13, ey - 20);
    ctx.stroke();
    ctx.restore();
    return;
  }

  // Standard glossy dark-ink oval cartoon eyes (matches reference ref2/hi.jpg!)
  const rxEye = expr === 'stuffed' ? 11.5 : 10.5;
  const ryEye = expr === 'stuffed' ? 12.5 : 13.5;

  for (const [ex, dir] of [[lx, -1], [rx, 1]]) {
    ctx.fillStyle = outline;
    ctx.beginPath();
    ctx.ellipse(ex, ey, rxEye, ryEye, 0, 0, Math.PI * 2);
    ctx.fill();

    // Subtle crisp eye shine
    ctx.fillStyle = '#FFFFFF';
    ctx.beginPath();
    ctx.arc(ex - 3.5, ey - 4.5, 3.2, 0, Math.PI * 2);
    ctx.fill();
    drawLashes(ex, ey, dir);
  }

  // Half-lids for smug / suspicious / deadpan
  if (expr === 'smug' || expr === 'suspicious' || expr === 'deadpan') {
    ctx.fillStyle = vis.skin;
    ctx.fillRect(lx - 16, ey - 18, 32, 14);
    ctx.fillRect(rx - 16, ey - 18, 32, 14);
    ctx.lineWidth = 4.5;
    ctx.beginPath();
    ctx.moveTo(lx - 14, ey - 4);
    ctx.lineTo(lx + 14, ey - 4);
    ctx.moveTo(rx - 14, ey - 4);
    ctx.lineTo(rx + 14, ey - 4);
    ctx.stroke();
  }

  // Eyebrows by expression
  ctx.lineWidth = vis.brows_thick ? 6 : 4.5;
  ctx.beginPath();
  if (expr === 'angry') {
    ctx.moveTo(lx - 14, ey - 24);
    ctx.lineTo(lx + 12, ey - 14);
    ctx.moveTo(rx + 14, ey - 24);
    ctx.lineTo(rx - 12, ey - 14);
  } else if (expr === 'suspicious') {
    // One brow raised, one flat!
    ctx.moveTo(lx - 14, ey - 18);
    ctx.lineTo(lx + 12, ey - 18);
    ctx.moveTo(rx - 12, ey - 23);
    ctx.quadraticCurveTo(rx, ey - 32, rx + 14, ey - 22);
  } else if (expr === 'smug') {
    ctx.moveTo(lx - 13, ey - 20);
    ctx.quadraticCurveTo(lx, ey - 28, lx + 12, ey - 19);
    ctx.moveTo(rx - 12, ey - 18);
    ctx.lineTo(rx + 14, ey - 24);
  } else if (expr === 'deadpan') {
    ctx.moveTo(lx - 14, ey - 17);
    ctx.lineTo(lx + 12, ey - 17);
    ctx.moveTo(rx - 12, ey - 17);
    ctx.lineTo(rx + 14, ey - 17);
  } else if (expr === 'stuffed') {
    // Innocent guilty raised eyebrows
    ctx.moveTo(lx - 14, ey - 21);
    ctx.quadraticCurveTo(lx, ey - 29, lx + 12, ey - 24);
    ctx.moveTo(rx - 12, ey - 24);
    ctx.quadraticCurveTo(rx, ey - 29, rx + 14, ey - 21);
  } else {
    // Happy / Normal friendly arched brows
    ctx.moveTo(lx - 13, ey - 21);
    ctx.quadraticCurveTo(lx, ey - 27, lx + 11, ey - 21);
    ctx.moveTo(rx - 11, ey - 21);
    ctx.quadraticCurveTo(rx, ey - 27, rx + 13, ey - 21);
  }
  ctx.stroke();
  ctx.restore();
}

function drawMouth(ctx, expr, vis, isSpeaking, amp, t) {
  const outline = vis.outline || '#2C221E';
  const my = 27;

  ctx.save();
  ctx.strokeStyle = outline;
  ctx.lineWidth = 4.5;
  ctx.lineCap = 'round';
  ctx.lineJoin = 'round';

  // Stuffed chipmunk cheeks override (can still mumble slightly when speaking!)
  if (expr === 'stuffed') {
    const mumble = isSpeaking ? Math.sin(t * 28) * 3 : 0;
    // Bulging rosy cheeks on both sides
    ctx.fillStyle = 'rgba(244, 114, 128, 0.48)';
    ctx.beginPath();
    ctx.ellipse(-44, 24, 17, 13, -0.15, 0, Math.PI * 2);
    ctx.ellipse(44, 24, 17, 13, 0.15, 0, Math.PI * 2);
    ctx.fill();
    // Puffed cheek crease arcs
    ctx.lineWidth = 4;
    ctx.beginPath();
    ctx.arc(-28, 26, 9, Math.PI * 0.65, Math.PI * 1.45);
    ctx.stroke();
    ctx.beginPath();
    ctx.arc(28, 26, 9, -Math.PI * 0.45, Math.PI * 0.35);
    ctx.stroke();
    // Tightly crammed wavy mouth
    ctx.beginPath();
    ctx.moveTo(-22, my + mumble * 0.3);
    ctx.quadraticCurveTo(-8, my - 4 - mumble, 0, my + 2);
    ctx.quadraticCurveTo(8, my + 7 + mumble, 22, my - mumble * 0.3);
    ctx.stroke();
    // Tiny crumbs stuck near corner of mouth
    ctx.fillStyle = '#C98A42';
    ctx.beginPath();
    ctx.arc(28, my + 12, 3.5, 0, Math.PI * 2);
    ctx.arc(-24, my + 14, 2.8, 0, Math.PI * 2);
    ctx.fill();
    ctx.restore();
    return;
  }

  // Quantize lip-sync openness to 15fps stepped cartoon frames for authentic animation snap!
  const stepT = Math.floor(t * 15) / 15;
  const openAmt = isSpeaking
    ? Math.max(0.18, Math.min(1.0, amp * 1.65 + 0.12 * Math.sin(stepT * 42)))
    : 0;

  if (expr === 'cry' || expr === 'panic') {
    // Dramatic screaming open mouth (like reference bottom row!)
    const h = 24 + openAmt * 10;
    ctx.fillStyle = '#6E1E24';
    ctx.beginPath();
    ctx.moveTo(-26, my + 12);
    ctx.quadraticCurveTo(0, my - h, 26, my + 12);
    ctx.quadraticCurveTo(0, my + 4, -26, my + 12);
    ctx.closePath();
    ctx.fill();
    ctx.stroke();
    // Pink tongue
    ctx.fillStyle = '#F07184';
    ctx.beginPath();
    ctx.ellipse(0, my + 5, 13, 6, 0, 0, Math.PI * 2);
    ctx.fill();
    ctx.restore();
    return;
  }

  if (expr === 'drool') {
    // Open hungry awe mouth + animated drool drop!
    ctx.fillStyle = '#6E1E24';
    ctx.beginPath();
    ctx.ellipse(0, my + 2, 16, 13 + openAmt * 6, 0, 0, Math.PI * 2);
    ctx.fill();
    ctx.stroke();
    // Glistening drool
    const dropLen = 18 + Math.sin(t * 6) * 5;
    ctx.fillStyle = 'rgba(125, 211, 252, 0.85)';
    ctx.strokeStyle = '#0284C7';
    ctx.lineWidth = 2.5;
    ctx.beginPath();
    ctx.moveTo(9, my + 10);
    ctx.quadraticCurveTo(16, my + 10 + dropLen, 10, my + 16 + dropLen);
    ctx.quadraticCurveTo(4, my + 10 + dropLen, 11, my + 10);
    ctx.fill();
    ctx.stroke();
    ctx.restore();
    return;
  }

  // Active talking mouth (cartoony D-shape with upper teeth + pink tongue)
  if (isSpeaking && openAmt > 0.22) {
    const mw = 22 + openAmt * 11;
    const mh = 10 + openAmt * 19;
    const isNegative = ['angry', 'shock', 'suspicious', 'deadpan'].includes(expr);

    ctx.fillStyle = '#5E1B20';
    ctx.beginPath();
    if (isNegative) {
      ctx.ellipse(0, my + 2, mw * 0.78, mh * 0.72, 0, 0, Math.PI * 2);
    } else {
      // Classic happy/expressive D-shaped cartoon mouth
      ctx.moveTo(-mw, my - 5);
      ctx.quadraticCurveTo(0, my - 2, mw, my - 5);
      ctx.quadraticCurveTo(mw * 0.85, my + mh, 0, my + mh);
      ctx.quadraticCurveTo(-mw * 0.85, my + mh, -mw, my - 5);
    }
    ctx.closePath();
    ctx.fill();

    // Clip teeth & tongue inside mouth
    ctx.save();
    ctx.clip();
    // Upper white teeth band
    ctx.fillStyle = '#FFFFFF';
    ctx.fillRect(-mw, my - 8, mw * 2, 9);
    // Pink tongue at bottom
    ctx.fillStyle = '#EB6B82';
    ctx.beginPath();
    ctx.ellipse(0, my + mh * 0.85, mw * 0.65, mh * 0.42, 0, 0, Math.PI * 2);
    ctx.fill();
    ctx.restore();

    ctx.stroke();
    ctx.restore();
    return;
  }

  // Resting (non-speaking) mouths per expression
  if (expr === 'closed_laugh' || expr === 'happy') {
    // Big cheerful open smile with teeth & tongue (like ref2/hi.jpg)
    ctx.fillStyle = '#5E1B20';
    ctx.beginPath();
    ctx.moveTo(-26, my - 6);
    ctx.quadraticCurveTo(0, my - 2, 26, my - 6);
    ctx.quadraticCurveTo(22, my + 21, 0, my + 21);
    ctx.quadraticCurveTo(-22, my + 21, -26, my - 6);
    ctx.closePath();
    ctx.fill();
    ctx.save();
    ctx.clip();
    ctx.fillStyle = '#FFFFFF';
    ctx.fillRect(-28, my - 8, 56, 9);
    ctx.fillStyle = '#EB6B82';
    ctx.beginPath();
    ctx.ellipse(0, my + 16, 16, 8, 0, 0, Math.PI * 2);
    ctx.fill();
    ctx.restore();
    ctx.stroke();
  } else if (expr === 'smug') {
    ctx.beginPath();
    ctx.moveTo(-18, my + 2);
    ctx.quadraticCurveTo(6, my + 8, 22, my - 7);
    ctx.stroke();
  } else if (expr === 'shock') {
    ctx.fillStyle = '#5E1B20';
    ctx.beginPath();
    ctx.ellipse(0, my + 4, 11, 14, 0, 0, Math.PI * 2);
    ctx.fill();
    ctx.stroke();
  } else if (expr === 'angry') {
    ctx.beginPath();
    ctx.moveTo(-18, my + 7);
    ctx.quadraticCurveTo(0, my - 5, 18, my + 7);
    ctx.stroke();
  } else if (expr === 'deadpan' || expr === 'suspicious') {
    ctx.beginPath();
    ctx.moveTo(-16, my + 3);
    ctx.lineTo(16, my + 1);
    ctx.stroke();
  } else {
    // Normal warm cartoon smile
    ctx.beginPath();
    ctx.moveTo(-18, my - 1);
    ctx.quadraticCurveTo(0, my + 12, 18, my - 1);
    ctx.stroke();
  }
  ctx.restore();
}

function drawBackHair(ctx, vis, headR) {
  if (vis.hair_style !== 'wavy_shoulder') return;
  const outline = vis.outline || '#2C221E';
  ctx.save();
  ctx.fillStyle = vis.hair_color;
  ctx.strokeStyle = outline;
  ctx.lineWidth = 5.5;
  ctx.lineJoin = 'round';

  // Flowing wavy shoulder-length hair behind head & torso
  ctx.beginPath();
  ctx.moveTo(-headR * 0.95, -headR * 0.25);
  ctx.bezierCurveTo(-headR * 1.48, headR * 0.2, -headR * 1.42, headR * 1.45, -headR * 1.05, headR * 2.05);
  ctx.quadraticCurveTo(-headR * 0.65, headR * 2.25, -headR * 0.35, headR * 1.9);
  ctx.lineTo(headR * 0.45, headR * 1.95);
  ctx.quadraticCurveTo(headR * 0.95, headR * 2.2, headR * 1.18, headR * 1.65);
  ctx.bezierCurveTo(headR * 1.42, headR * 1.0, headR * 1.35, headR * 0.05, headR * 0.92, -headR * 0.42);
  ctx.quadraticCurveTo(0, -headR * 1.35, -headR * 0.95, -headR * 0.25);
  ctx.closePath();
  ctx.fill();
  ctx.stroke();

  // Warm hair sheen streaks
  ctx.strokeStyle = vis.hair_highlight || '#B3684B';
  ctx.lineWidth = 5;
  ctx.beginPath();
  ctx.moveTo(-headR * 1.02, headR * 0.2);
  ctx.quadraticCurveTo(-headR * 1.15, headR * 0.9, -headR * 0.85, headR * 1.55);
  ctx.moveTo(headR * 0.98, headR * 0.25);
  ctx.quadraticCurveTo(headR * 1.08, headR * 0.85, headR * 0.86, headR * 1.4);
  ctx.stroke();
  ctx.restore();
}

function drawFrontHair(ctx, vis, headR) {
  const outline = vis.outline || '#2C221E';
  ctx.save();
  ctx.fillStyle = vis.hair_color;
  ctx.strokeStyle = outline;
  ctx.lineWidth = 5.5;
  ctx.lineJoin = 'round';
  ctx.lineCap = 'round';

  if (vis.hair_style === 'tuft_messy') {
    // Mert's signature messy cap with 2 lively upward tufts!
    ctx.beginPath();
    ctx.moveTo(-headR * 0.96, -headR * 0.22);
    ctx.bezierCurveTo(-headR * 1.05, -headR * 0.95, -headR * 0.45, -headR * 1.24, -headR * 0.14, -headR * 1.16);
    // Tuft 1
    ctx.quadraticCurveTo(-headR * 0.22, -headR * 1.52, headR * 0.08, -headR * 1.32);
    // Tuft 2
    ctx.quadraticCurveTo(headR * 0.26, -headR * 1.56, headR * 0.42, -headR * 1.18);
    ctx.bezierCurveTo(headR * 0.92, -headR * 1.12, headR * 1.06, -headR * 0.58, headR * 0.95, -headR * 0.18);
    // Front bangs zigzag across forehead
    ctx.quadraticCurveTo(headR * 0.58, -headR * 0.52, headR * 0.22, -headR * 0.44);
    ctx.quadraticCurveTo(-headR * 0.05, -headR * 0.65, -headR * 0.36, -headR * 0.42);
    ctx.quadraticCurveTo(-headR * 0.68, -headR * 0.55, -headR * 0.96, -headR * 0.22);
    ctx.closePath();
    ctx.fill();
    ctx.stroke();
  } else if (vis.hair_style === 'side_sweep') {
    // Kaan's cool swept-up spiky hairstyle
    ctx.beginPath();
    ctx.moveTo(-headR * 0.96, -headR * 0.16);
    ctx.bezierCurveTo(-headR * 1.08, -headR * 0.92, -headR * 0.55, -headR * 1.18, -headR * 0.18, -headR * 1.12);
    // Cool upward sweep peak
    ctx.quadraticCurveTo(-headR * 0.38, -headR * 1.52, headR * 0.18, -headR * 1.38);
    ctx.quadraticCurveTo(headR * 0.52, -headR * 1.48, headR * 0.62, -headR * 1.15);
    ctx.bezierCurveTo(headR * 1.02, -headR * 0.95, headR * 1.06, -headR * 0.48, headR * 0.94, -headR * 0.12);
    ctx.quadraticCurveTo(headR * 0.55, -headR * 0.56, 0, -headR * 0.54);
    ctx.quadraticCurveTo(-headR * 0.6, -headR * 0.58, -headR * 0.96, -headR * 0.16);
    ctx.closePath();
    ctx.fill();
    ctx.stroke();
  } else if (vis.hair_style === 'wavy_shoulder') {
    // Defne's parted bangs + signature mint hair clip!
    ctx.beginPath();
    ctx.moveTo(-headR * 0.98, -headR * 0.18);
    ctx.bezierCurveTo(-headR * 1.02, -headR * 1.02, -headR * 0.25, -headR * 1.24, headR * 0.06, -headR * 1.12);
    ctx.bezierCurveTo(headR * 0.65, -headR * 1.18, headR * 1.06, -headR * 0.72, headR * 0.96, -headR * 0.14);
    ctx.quadraticCurveTo(headR * 0.56, -headR * 0.62, headR * 0.14, -headR * 0.68);
    ctx.quadraticCurveTo(-headR * 0.28, -headR * 0.48, -headR * 0.98, -headR * 0.18);
    ctx.closePath();
    ctx.fill();
    ctx.stroke();

    // Signature mint-green hair clip!
    ctx.save();
    ctx.translate(headR * 0.56, -headR * 0.62);
    ctx.rotate(0.42);
    ctx.fillStyle = vis.clip_color || '#5EEAD4';
    roundRectPath(ctx, -16, -6, 32, 12, 6);
    ctx.fill();
    ctx.strokeStyle = outline;
    ctx.lineWidth = 3.5;
    ctx.stroke();
    ctx.restore();
  }
  ctx.restore();
}

function drawTorso(ctx, vis, torsoW, torsoH) {
  const outline = vis.outline || '#2C221E';
  ctx.save();
  ctx.strokeStyle = outline;
  ctx.lineWidth = 5.5;
  ctx.lineJoin = 'round';
  ctx.lineCap = 'round';

  // Tapered rounded cartoon torso (slightly wider at bottom)
  ctx.beginPath();
  ctx.moveTo(-torsoW * 0.46, 0);
  ctx.quadraticCurveTo(0, -10, torsoW * 0.46, 0);
  ctx.lineTo(torsoW * 0.52, torsoH - 12);
  ctx.quadraticCurveTo(0, torsoH + 14, -torsoW * 0.52, torsoH - 12);
  ctx.closePath();
  ctx.fillStyle = vis.shirt_color;
  ctx.fill();

  // Cel shading shadow strip on right side of torso
  ctx.save();
  ctx.clip();
  ctx.fillStyle = vis.shirt_shadow;
  ctx.fillRect(torsoW * 0.18, -15, torsoW * 0.5, torsoH + 35);
  ctx.restore();

  // Re-stroke torso outline cleanly
  ctx.stroke();

  if (vis.outfit === 'hoodie') {
    // Hood collar rim
    ctx.fillStyle = vis.shirt_shadow;
    ctx.beginPath();
    ctx.ellipse(0, 4, torsoW * 0.34, 13, 0, 0, Math.PI * 2);
    ctx.fill();
    ctx.stroke();
    // Two cream hoodie drawstrings
    ctx.strokeStyle = vis.accent_color || '#FFF6DF';
    ctx.lineWidth = 5;
    ctx.beginPath();
    ctx.moveTo(-12, 12);
    ctx.quadraticCurveTo(-15, 38, -11, 56);
    ctx.moveTo(12, 12);
    ctx.quadraticCurveTo(15, 38, 12, 54);
    ctx.stroke();
    // Kangaroo pocket line
    ctx.strokeStyle = outline;
    ctx.lineWidth = 3.5;
    ctx.beginPath();
    ctx.moveTo(-26, torsoH - 18);
    ctx.lineTo(-18, torsoH - 52);
    ctx.lineTo(18, torsoH - 52);
    ctx.lineTo(26, torsoH - 18);
    ctx.stroke();
  } else if (vis.outfit === 'sweater_necklace') {
    // Cute pearl necklace beads along collar (nod to cartoon elegance)
    ctx.fillStyle = vis.accent_color || '#FFFDF7';
    ctx.strokeStyle = outline;
    ctx.lineWidth = 3.5;
    for (let i = -3; i <= 3; i++) {
      const px = i * 11;
      const py = 12 + (9 - i * i) * 1.25;
      ctx.beginPath();
      ctx.arc(px, py, 6.2, 0, Math.PI * 2);
      ctx.fill();
      ctx.stroke();
    }
  } else if (vis.outfit === 'bomber_jacket') {
    // Inner crisp white tee center stripe
    ctx.fillStyle = vis.accent_color || '#F8FAFC';
    roundRectPath(ctx, -17, -2, 34, torsoH + 2, 4);
    ctx.fill();
    ctx.stroke();
  }
  ctx.restore();
}

function drawStickArms(ctx, pose, vis, torsoW, t, isSpeaking) {
  const outline = vis.outline || '#2C221E';
  const talkWave = isSpeaking ? Math.sin(t * 14) * 12 : Math.sin(t * 2.5) * 3;
  const shY = 26;
  const lx = -torsoW * 0.44;
  const rx = torsoW * 0.44;

  ctx.save();
  ctx.strokeStyle = outline;
  ctx.lineWidth = 9.5;
  ctx.lineCap = 'round';
  ctx.lineJoin = 'round';

  const drawArm = (sx, sy, cx, cy, ex, ey) => {
    ctx.beginPath();
    ctx.moveTo(sx, sy);
    ctx.quadraticCurveTo(cx, cy, ex, ey);
    ctx.stroke();
  };

  if (pose === 'hips') {
    drawArm(lx, shY, lx - 48, shY + 34, lx - 6, shY + 78);
    drawArm(rx, shY, rx + 48, shY + 34, rx + 6, shY + 78);
  } else if (pose === 'shrug' || pose === 'hands_up') {
    const lift = pose === 'hands_up' ? -68 : -22;
    drawArm(lx, shY, lx - 44, shY + 20, lx - 58, shY + lift + talkWave * 0.5);
    drawArm(rx, shY, rx + 44, shY + 20, rx + 58, shY + lift - talkWave * 0.5);
  } else if (pose === 'point') {
    drawArm(lx, shY, lx - 24, shY + 46, lx - 14, shY + 86);
    drawArm(rx, shY, rx + 46, shY + 6, rx + 92, shY - 12 + talkWave * 0.6);
  } else if (pose === 'facepalm') {
    drawArm(lx, shY, lx - 22, shY + 44, lx - 12, shY + 84);
    drawArm(rx, shY, rx + 44, shY - 20, 14, -76);
  } else if (pose === 'clutch_stomach') {
    const tremor = Math.sin(t * 36) * 4;
    drawArm(lx, shY, lx - 36, shY + 56, -10 + tremor, shY + 82);
    drawArm(rx, shY, rx + 36, shY + 56, 10 + tremor, shY + 82);
  } else if (pose === 'wave') {
    const wv = Math.sin(t * 14) * 18;
    drawArm(lx, shY, lx - 24, shY + 48, lx - 14, shY + 86);
    drawArm(rx, shY, rx + 46, shY - 14, rx + 56 + wv, shY - 72);
  } else if (pose === 'eating_frenzy') {
    // Ultra-fast cartoon blur-arm shoveling food into mouth!
    const f1 = Math.sin(t * 34);
    const f2 = Math.cos(t * 34);
    drawArm(lx, shY, lx - 32, shY + 12, -16 + f1 * 24, -36 + f2 * 22);
    drawArm(rx, shY, rx + 48, shY + 20, 26 + f2 * 28, -28 - f1 * 24);
    // Little burger/fry chunks in motion!
    ctx.fillStyle = '#FACC15';
    ctx.strokeStyle = outline;
    ctx.lineWidth = 3;
    ctx.beginPath();
    ctx.arc(14 + f2 * 26, -32 - f1 * 22, 10, 0, Math.PI * 2);
    ctx.fill();
    ctx.stroke();
  } else if (pose === 'hold_tea') {
    drawArm(lx, shY, lx - 26, shY + 48, lx - 14, shY + 84);
    drawArm(rx, shY, rx + 34, shY + 42, rx + 56, shY + 14 + talkWave * 0.4);
  } else if (pose === 'hold_plate') {
    drawArm(lx, shY, lx - 44, shY + 46, lx - 18, shY + 62);
    drawArm(rx, shY, rx + 44, shY + 46, rx + 18, shY + 62);
  } else if (pose === 'lean_in') {
    drawArm(lx, shY, lx - 28, shY + 44, lx + 8, shY + 84);
    drawArm(rx, shY, rx + 36, shY + 40, rx + 54, shY + 76);
  } else {
    // Idle / sitting relaxed arms with subtle speaking gesture
    drawArm(lx, shY, lx - 22, shY + 48, lx - 12, shY + 88 - talkWave * 0.3);
    drawArm(rx, shY, rx + 26, shY + 44, rx + 22 + talkWave * 0.5, shY + 82 - Math.abs(talkWave) * 0.6);
  }
  ctx.restore();
}

function drawFX(ctx, fxList, headR, t) {
  if (!fxList || fxList.length === 0) return;
  const outline = '#2C221E';
  ctx.save();

  for (const fx of fxList) {
    if (fx === 'sweat') {
      const dropY = (t * 28) % 24;
      ctx.save();
      ctx.translate(headR * 0.84, -headR * 0.38 + dropY);
      ctx.fillStyle = '#38BDF8';
      ctx.strokeStyle = outline;
      ctx.lineWidth = 3.5;
      ctx.beginPath();
      ctx.moveTo(0, -14);
      ctx.quadraticCurveTo(13, 6, 0, 14);
      ctx.quadraticCurveTo(-13, 6, 0, -14);
      ctx.fill();
      ctx.stroke();
      ctx.restore();
    } else if (fx === 'anger') {
      const pulse = 1 + Math.sin(t * 22) * 0.12;
      ctx.save();
      ctx.translate(headR * 0.72, -headR * 0.78);
      ctx.scale(pulse, pulse);
      ctx.strokeStyle = '#EF4444';
      ctx.lineWidth = 5;
      ctx.lineCap = 'round';
      for (const [sx, sy] of [[-1, -1], [1, -1], [-1, 1], [1, 1]]) {
        ctx.beginPath();
        ctx.moveTo(sx * 14, sy * 3);
        ctx.quadraticCurveTo(sx * 5, sy * 5, sx * 3, sy * 14);
        ctx.stroke();
      }
      ctx.restore();
    } else if (fx === 'blush') {
      ctx.fillStyle = 'rgba(244, 114, 150, 0.45)';
      ctx.beginPath();
      ctx.ellipse(-36, 14, 14, 7.5, 0, 0, Math.PI * 2);
      ctx.ellipse(36, 14, 14, 7.5, 0, 0, Math.PI * 2);
      ctx.fill();
    } else if (fx === 'exclaim' || fx === 'question') {
      const bounce = Math.abs(Math.sin(t * 10)) * 10;
      ctx.save();
      ctx.translate(0, -headR * 1.55 - bounce);
      ctx.font = '700 66px "Fredoka", sans-serif';
      ctx.textAlign = 'center';
      ctx.textBaseline = 'middle';
      ctx.lineWidth = 10;
      ctx.strokeStyle = outline;
      const sym = fx === 'exclaim' ? '!' : '?';
      ctx.strokeText(sym, 0, 0);
      ctx.fillStyle = fx === 'exclaim' ? '#EF4444' : '#FACC15';
      ctx.fillText(sym, 0, 0);
      ctx.restore();
    } else if (fx === 'shock_lines') {
      ctx.save();
      ctx.strokeStyle = outline;
      ctx.lineWidth = 4.5;
      ctx.lineCap = 'round';
      for (let i = 0; i < 6; i++) {
        const ang = -Math.PI * 0.85 + (i / 5) * Math.PI * 0.7;
        const r1 = headR * 1.18 + Math.sin(t * 30 + i) * 4;
        const r2 = headR * 1.52;
        ctx.beginPath();
        ctx.moveTo(Math.cos(ang) * r1, Math.sin(ang) * r1);
        ctx.lineTo(Math.cos(ang) * r2, Math.sin(ang) * r2);
        ctx.stroke();
      }
      ctx.restore();
    } else if (fx === 'rumble') {
      // Comic wavy rumble lines + "GURRR!" near stomach
      const shk = Math.sin(t * 44) * 5;
      ctx.save();
      ctx.translate(shk, headR * 2.1);
      ctx.strokeStyle = '#DC2626';
      ctx.lineWidth = 5;
      for (const dir of [-1, 1]) {
        ctx.beginPath();
        ctx.arc(dir * 52, 0, 22, dir > 0 ? -0.7 : Math.PI - 0.7, dir > 0 ? 0.7 : Math.PI + 0.7);
        ctx.stroke();
        ctx.beginPath();
        ctx.arc(dir * 66, 0, 28, dir > 0 ? -0.6 : Math.PI - 0.6, dir > 0 ? 0.6 : Math.PI + 0.6);
        ctx.stroke();
      }
      ctx.font = '700 34px "Fredoka", sans-serif';
      ctx.textAlign = 'center';
      ctx.lineWidth = 7;
      ctx.strokeStyle = outline;
      ctx.strokeText('GURRRR!', 0, 6);
      ctx.fillStyle = '#FACC15';
      ctx.fillText('GURRRR!', 0, 6);
      ctx.restore();
    } else if (fx === 'sparkles') {
      for (let i = 0; i < 4; i++) {
        const a = t * 2.5 + i * 1.57;
        const sx = Math.cos(a) * (headR * 1.25);
        const sy = Math.sin(a) * (headR * 0.9) - 20;
        const sc = 0.7 + 0.4 * Math.sin(t * 10 + i * 2);
        ctx.save();
        ctx.translate(sx, sy);
        ctx.scale(sc, sc);
        ctx.fillStyle = '#FDE047';
        ctx.strokeStyle = outline;
        ctx.lineWidth = 2.5;
        ctx.beginPath();
        for (let k = 0; k < 8; k++) {
          const r = k % 2 === 0 ? 14 : 5;
          const ka = (k * Math.PI) / 4;
          if (k === 0) ctx.moveTo(Math.cos(ka) * r, Math.sin(ka) * r);
          else ctx.lineTo(Math.cos(ka) * r, Math.sin(ka) * r);
        }
        ctx.closePath();
        ctx.fill();
        ctx.stroke();
        ctx.restore();
      }
    } else if (fx === 'crumbs') {
      ctx.fillStyle = '#D97706';
      for (let i = 0; i < 7; i++) {
        const p = (t * 4.2 + i * 0.27) % 1;
        const ang = -2.4 + i * 0.8;
        const dist = 34 + p * 85;
        ctx.beginPath();
        ctx.arc(Math.cos(ang) * dist, 28 + Math.sin(ang) * dist + p * p * 45, 4.5 * (1 - p * 0.4), 0, Math.PI * 2);
        ctx.fill();
      }
    }
  }
  ctx.restore();
}

export function drawPuppet(ctx, charDef, state, opts) {
  const {
    t = 0,
    beatT = 0,
    beatDur = 2.0,
    isSpeaking = false,
    amp = 0,
    charSeed = 1,
  } = opts;

  const vis = charDef.visual;
  const expr = state.expr || 'normal';
  const pose = state.pose || 'idle';
  const facing = state.facing === 'left' ? -1 : 1;
  const scale = (vis.height_scale || 1.0) * (state.scale || 1.0);
  const headR = vis.head_radius || 76;
  const torsoW = 104;
  const torsoH = 148;
  const legH = 148;

  // Pop-in spring squash & stretch at start of dramatic beats
  let popSX = 1;
  let popSY = 1;
  if (state.pop && beatT < 0.28) {
    const p = beatT / 0.28;
    const bounce = Math.sin(p * Math.PI) * Math.exp(-p * 3.5);
    popSX = 1 - bounce * 0.14;
    popSY = 1 + bounce * 0.16;
  }

  // Subtle idle breathing + speaking energy bob
  const breath = Math.sin(t * 3.2 + charSeed) * 0.014;
  const speakBob = isSpeaking ? -Math.min(10, amp * 18) : 0;
  const frenzyShakeX = pose === 'eating_frenzy' ? Math.sin(t * 48) * 6 : 0;
  const frenzyShakeY = pose === 'eating_frenzy' ? Math.cos(t * 38) * 5 : 0;
  const rumbleShake = (state.fx || []).includes('rumble') ? Math.sin(t * 50) * 4 : 0;

  let x = (state.x ?? 540) + frenzyShakeX + rumbleShake;
  let feetY = state.y ?? 1445;

  const walkPoseGait = {
    walk: 'walk_normal',
    walk_normal: 'walk_normal',
    walk_tired: 'walk_tired',
    walk_sneak: 'walk_sneak',
    walk_happy: 'walk_happy',
    jog: 'jog',
    run: 'run',
  };

  let distPx = 0;
  let speedNorm = 0;
  let gaitDir = facing;

  // Deterministic stride-locked locomotion (zero ground slip)
  if (state.from_x != null && state.to_x != null) {
    const fx0 = Number(state.from_x);
    const tx1 = Number(state.to_x);
    const u = Math.max(0, Math.min(1, beatT / Math.max(0.2, beatDur)));
    x = fx0 + (tx1 - fx0) * u + frenzyShakeX + rumbleShake;
    distPx = Math.abs(x - fx0) / Math.max(0.25, scale);
    const totalDx = tx1 - fx0;
    if (Math.abs(totalDx) > 4) gaitDir = totalDx >= 0 ? 1 : -1;
    if (Math.abs(totalDx) > 8) {
      const easeIn = Math.min(1, beatT / 0.12);
      const easeOut = Math.min(1, Math.max(0, (beatDur - beatT) / 0.14));
      speedNorm = easeIn * easeOut;
    }
  } else if (pose === 'walk_out') {
    const startExit = Math.max(0.4, beatDur - 0.55);
    const p = Math.max(0, Math.min(1, (beatT - startExit) / 0.55));
    const dxExit = p * 340;
    x += facing * dxExit;
    distPx = dxExit / Math.max(0.25, scale);
    speedNorm = (p > 0.01 && p < 0.98) ? 1.0 : 0.0;
  } else if (pose === 'walk_in') {
    const p = Math.min(1, beatT / 0.38);
    const dxIn = (1 - p) * 260;
    x -= facing * dxIn;
    distPx = (p * 260) / Math.max(0.25, scale);
    speedNorm = p < 0.98 ? 1.0 : 0.0;
  } else if (walkPoseGait[pose]) {
    const vSpeed = pose === 'run' ? 430 : (pose === 'jog' ? 360 : (pose === 'walk_tired' ? 185 : 270));
    distPx = (beatT * vSpeed) / Math.max(0.25, scale);
    speedNorm = 1.0;
  }

  const gaitName = state.gait || walkPoseGait[pose] || 'walk_normal';
  const rigPoseMap = {
    sitting: 'sit_chair',
    sit_chair: 'sit_chair',
    sit_slumped: 'sit_slumped',
    hold_phone_ear: 'hold_phone_ear',
    hand_over: 'hand_over',
    shock_jump: 'shock_jump',
    cry_kneel: 'cry_kneel',
  };
  const rigPose = rigPoseMap[pose] || 'idle_stand';
  const torsoTopY = -legH - torsoH;
  const rig = evaluateRigState({
    distancePx: distPx,
    speedNorm,
    gait: gaitName,
    pose: rigPose,
    t,
    facingDir: gaitDir,
    dims: {
      cx: 0,
      hipY: -legH,
      soleY: -10,
      shoulderY: torsoTopY + 26,
      shoulderHalfW: torsoW * 0.44,
      hipSpread: 22,
      upperArmLen: 58,
      foreArmLen: 56,
      armBaseDist: 86,
      headY: torsoTopY - headR * 0.95,
    },
    opts: { beatT },
  });

  ctx.save();
  ctx.translate(x, feetY);
  ctx.scale(scale * popSX * (rig.squashX ?? 1), scale * (1 + breath) * popSY * (rig.squashY ?? 1));

  const outline = vis.outline || '#2C221E';
  const shoeColor = vis.shoe_color || outline;
  const pantsColor = vis.pants_color || '#334155';
  const limbStyle = vis.limb_style || (vis.pants_color ? 'trousers' : 'stick');
  const useIKArms = Boolean(rig.isMoving || ['hold_phone_ear', 'hand_over', 'shock_jump', 'cry_kneel'].includes(pose));

  const drawPhoneProp = (c2, hx, hy) => {
    if (pose !== 'hold_phone_ear') return;
    c2.save();
    c2.translate(hx + gaitDir * 4, hy - 8);
    c2.rotate(-0.18 * gaitDir);
    c2.fillStyle = '#1E293B';
    c2.strokeStyle = outline;
    c2.lineWidth = 4;
    roundRectPath(c2, -10, -20, 20, 36, 5);
    c2.fill();
    c2.stroke();
    c2.fillStyle = '#38BDF8';
    roundRectPath(c2, -6, -15, 12, 24, 3);
    c2.fill();
    c2.restore();
  };

  // --- BACK IK ARM (when walking or IK action active) ---
  if (useIKArms) {
    for (const a of (rig.arms || []).filter((ar) => ar.z < 0)) {
      drawArticulatedArm(ctx, a, null, { outline, handColor: outline, limbWidth: 9.5, handR: 7.5 });
    }
  }

  // --- 2-BONE IK LEGS + SHOES (sorted back -> front) ---
  for (const leg of rig.legs || []) {
    drawArticulatedLeg(ctx, leg, {
      outline,
      limbStyle,
      pantsColor,
      shoeColor,
      limbWidth: limbStyle === 'trousers' ? 16 : 10,
      innerWidth: 9,
      shoeRx: 15,
      shoeRy: 7.5,
      shoeStrokeWidth: 3.5,
      whiteSole: limbStyle === 'trousers',
    });
  }

  // Translate up to torso top (neck) with vertical pelvis bob/sit crouch
  ctx.translate(0, torsoTopY + (rig.pelvisBobY || 0));

  // Subtle lean from pose or gait
  const leanAngle = pose === 'lean_in'
    ? facing * 0.14
    : pose === 'eating_frenzy'
      ? facing * 0.2
      : ((rig.leanDeg || 0) * Math.PI) / 180;
  ctx.rotate(leanAngle);

  // Back hair layer (behind torso & head)
  ctx.save();
  ctx.translate(0, -headR * 0.95 + speakBob + frenzyShakeY);
  ctx.scale(facing, 1);
  drawBackHair(ctx, vis, headR);
  ctx.restore();

  // --- TORSO ---
  drawTorso(ctx, vis, torsoW, torsoH);

  // --- ARMS (front IK arm in torso-offset coords, or rich comedic manual poses) ---
  if (useIKArms) {
    ctx.save();
    ctx.translate(0, -(torsoTopY + (rig.pelvisBobY || 0)));
    ctx.rotate(-leanAngle);
    for (const a of (rig.arms || []).filter((ar) => ar.z >= 0)) {
      drawArticulatedArm(ctx, a, drawPhoneProp, { outline, handColor: outline, limbWidth: 9.5, handR: 7.5 });
    }
    ctx.restore();
  } else {
    ctx.save();
    ctx.scale(facing, 1);
    drawStickArms(ctx, pose, vis, torsoW, t, isSpeaking);
    ctx.restore();
  }

  // --- HEAD ---
  ctx.save();
  const headTilt = (isSpeaking
    ? Math.sin(t * 9.5 + charSeed) * 0.055 * (0.4 + amp)
    : Math.sin(t * 1.8 + charSeed) * 0.025) + ((rig.headLagDeg || 0) * Math.PI) / 180;
  ctx.translate(0, -headR * 0.95 + speakBob + frenzyShakeY);
  ctx.rotate(headTilt);
  ctx.scale(facing, 1);

  // Head base circle/oval (slightly puffed wider when expr === 'stuffed'!)
  const headRX = expr === 'stuffed' ? headR * 1.14 : headR;
  const headRY = headR * 1.03;

  ctx.fillStyle = vis.skin;
  ctx.strokeStyle = outline;
  ctx.lineWidth = 6;
  ctx.beginPath();
  ctx.ellipse(0, 0, headRX, headRY, 0, 0, Math.PI * 2);
  ctx.fill();

  // Soft cel cheek/chin shadow crescent (matches reference warmth!)
  ctx.save();
  ctx.clip();
  ctx.fillStyle = vis.skin_shadow;
  ctx.beginPath();
  ctx.arc(headRX * 0.22, headRY * 0.2, headRX * 1.08, 0, Math.PI * 2);
  ctx.fill();
  ctx.fillStyle = vis.skin;
  ctx.beginPath();
  ctx.arc(headRX * 0.06, -headRY * 0.06, headRX * 0.98, 0, Math.PI * 2);
  ctx.fill();
  ctx.restore();

  // Re-stroke head outline cleanly
  ctx.beginPath();
  ctx.ellipse(0, 0, headRX, headRY, 0, 0, Math.PI * 2);
  ctx.stroke();

  // Light stubble dots for Kaan
  if (vis.stubble) {
    ctx.fillStyle = 'rgba(74, 58, 48, 0.35)';
    for (let sx = -42; sx <= 42; sx += 11) {
      for (let sy = 26; sy <= 54; sy += 11) {
        if (sx * sx / (headRX * headRX) + sy * sy / (headRY * headRY) < 0.78) {
          ctx.beginPath();
          ctx.arc(sx + ((sy * 7) % 5) - 2, sy, 1.5, 0, Math.PI * 2);
          ctx.fill();
        }
      }
    }
  }

  // Facial features shifted slightly toward gaze direction (+10px right in local flipped space)
  ctx.save();
  ctx.translate(10, 4);
  drawEyesAndBrows(ctx, expr, vis, t, charSeed);
  drawMouth(ctx, expr, vis, isSpeaking, amp, t);
  ctx.restore();

  // Front hair & hair accessories
  drawFrontHair(ctx, vis, headR);

  // Comic FX overlays attached to head/character
  drawFX(ctx, state.fx, headR, t);

  ctx.restore(); // end head
  ctx.restore(); // end puppet
}
