// overlay.js — Screen-space Turkish Shorts UI:
// 1. Classic top cartoon hook banner (thick black outline, white + yellow highlight)
// 2. Dynamic word-highlighted Turkish subtitles at the bottom (speaker badge + pop scale)
// 3. Optional comic speed-lines & cut flash transitions

import { roundRectPath } from './sets.js';

const FONT_STACK = '"Fredoka", "Arial Rounded MT Bold", "Helvetica Neue", sans-serif';

export function drawSpeedLines(ctx, W, H, t, color = 'rgba(44, 34, 30, 0.22)') {
  ctx.save();
  ctx.translate(W * 0.5, H * 0.5);
  ctx.fillStyle = color;
  const count = 28;
  for (let i = 0; i < count; i++) {
    const a = (i / count) * Math.PI * 2 + Math.floor(t * 16) * 0.07;
    const innerR = 420 + ((i * 73) % 130);
    ctx.save();
    ctx.rotate(a);
    ctx.beginPath();
    ctx.moveTo(innerR, 0);
    ctx.lineTo(1300, -18);
    ctx.lineTo(1300, 18);
    ctx.closePath();
    ctx.fill();
    ctx.restore();
  }
  ctx.restore();
}

export function drawHookBanner(ctx, W, hookLines, t, hookDuration = 4.6) {
  if (!hookLines || hookLines.length === 0 || t > hookDuration) return;

  // Smooth pop-in (0..0.22s) and crisp fade-out (last 0.3s)
  let alpha = 1;
  let scale = 1;
  if (t < 0.22) {
    const p = t / 0.22;
    scale = 0.85 + 0.15 * (1 - Math.pow(1 - p, 3));
    alpha = p;
  } else if (t > hookDuration - 0.3) {
    alpha = Math.max(0, (hookDuration - t) / 0.3);
  }

  ctx.save();
  ctx.globalAlpha = alpha;
  ctx.translate(W * 0.5, 224);
  ctx.scale(scale, scale);

  const fontSize = 62;
  const lineH = 74;
  ctx.font = `700 ${fontSize}px ${FONT_STACK}`;
  ctx.textAlign = 'center';
  ctx.textBaseline = 'middle';
  ctx.lineJoin = 'round';
  ctx.lineCap = 'round';

  const startY = -((hookLines.length - 1) * lineH) * 0.5;

  hookLines.forEach((lineObj, idx) => {
    const text = typeof lineObj === 'string' ? lineObj : lineObj.text;
    const isHighlight = typeof lineObj === 'object' ? Boolean(lineObj.highlight) : idx === 1;
    const y = startY + idx * lineH;

    // Subtle dark drop shadow
    ctx.lineWidth = 16;
    ctx.strokeStyle = 'rgba(20, 14, 10, 0.55)';
    ctx.strokeText(text, 0, y + 6);

    // Thick comic black stroke
    ctx.lineWidth = 15;
    ctx.strokeStyle = '#18120F';
    ctx.strokeText(text, 0, y);

    // Crisp white or punchy yellow fill
    ctx.fillStyle = isHighlight ? '#FFE600' : '#FFFFFF';
    ctx.fillText(text, 0, y);
  });

  ctx.restore();
}

export function drawTimeCard(ctx, W, H, text, beatT) {
  if (!text) return;
  const pop = Math.min(1, beatT / 0.18);
  const scale = 0.82 + 0.18 * (1 - Math.pow(1 - pop, 3));

  ctx.save();
  // Classic SpongeBob/Turkish-cartoon quick intertitle card
  ctx.fillStyle = '#2B213A';
  ctx.fillRect(0, 0, W, H);
  // Subtle comic dots pattern
  ctx.fillStyle = 'rgba(250, 204, 21, 0.12)';
  for (let gx = 40; gx < W; gx += 72) {
    for (let gy = 40; gy < H; gy += 72) {
      ctx.beginPath();
      ctx.arc(gx, gy, 10, 0, Math.PI * 2);
      ctx.fill();
    }
  }

  ctx.translate(W * 0.5, H * 0.48);
  ctx.scale(scale, scale);
  ctx.font = `700 84px ${FONT_STACK}`;
  ctx.textAlign = 'center';
  ctx.textBaseline = 'middle';
  ctx.lineJoin = 'round';
  ctx.lineWidth = 18;
  ctx.strokeStyle = '#140E0C';

  const lines = String(text).split('\n');
  const lh = 104;
  const y0 = -((lines.length - 1) * lh) * 0.5;
  lines.forEach((ln, i) => {
    ctx.strokeText(ln, 0, y0 + i * lh);
    ctx.fillStyle = i === 0 ? '#FFE600' : '#FFFFFF';
    ctx.fillText(ln, 0, y0 + i * lh);
  });
  ctx.restore();
}

export function drawSubtitles(ctx, W, H, captions, fps, t) {
  if (!captions || captions.length === 0) return;
  const frame = Math.floor(t * fps);

  let active = null;
  for (const cap of captions) {
    const sf = cap.startFrame || 0;
    const ef = sf + (cap.durationInFrames || 1);
    if (frame >= sf && frame < ef) {
      active = cap;
      break;
    }
  }
  if (!active) return;

  const words = active.words || [];
  if (words.length === 0) return;

  const speakerLabel = active.speakerLabel || '';
  const speakerColor = active.speakerColor || '#FACC15';

  // Keep cleanly below table/characters yet safely above YouTube Shorts bottom UI
  const baseY = H - 330;

  ctx.save();

  // 1. Compact speaker pill above caption line
  if (speakerLabel) {
    ctx.font = `700 30px ${FONT_STACK}`;
    const pillW = Math.max(126, ctx.measureText(speakerLabel).width + 44);
    const pillH = 46;
    const px = W * 0.5 - pillW * 0.5;
    const py = baseY - 82;

    roundRectPath(ctx, px, py, pillW, pillH, 23);
    ctx.fillStyle = speakerColor;
    ctx.fill();
    ctx.strokeStyle = '#18120F';
    ctx.lineWidth = 5;
    ctx.stroke();

    ctx.fillStyle = '#18120F';
    ctx.textAlign = 'center';
    ctx.textBaseline = 'middle';
    ctx.fillText(speakerLabel, W * 0.5, py + pillH * 0.5 + 1);
  }

  // 2. Measure and center word-highlighted caption line
  const baseSize = 58;
  const gap = 18;
  ctx.textBaseline = 'middle';
  ctx.lineJoin = 'round';
  ctx.lineCap = 'round';

  const measured = words.map((w) => {
    const isCurrent = frame >= (w.startFrame || 0) && frame < (w.endFrame || 0);
    const fSize = isCurrent ? 64 : baseSize;
    ctx.font = `700 ${fSize}px ${FONT_STACK}`;
    const text = String(w.word || '');
    return {
      text,
      isCurrent,
      fSize,
      width: ctx.measureText(text).width,
    };
  });

  // Fit inside max width 960px if a chunk is unusually wide
  const totalW = measured.reduce((acc, m) => acc + m.width, 0) + gap * Math.max(0, measured.length - 1);
  const fitScale = totalW > 950 ? 950 / totalW : 1.0;

  ctx.translate(W * 0.5, baseY);
  ctx.scale(fitScale, fitScale);

  // Subtle dark pill backdrop for guaranteed mobile readability
  const bgW = totalW + 58;
  const bgH = 92;
  roundRectPath(ctx, -bgW * 0.5, -bgH * 0.5, bgW, bgH, 22);
  ctx.fillStyle = 'rgba(20, 14, 12, 0.52)';
  ctx.fill();

  let curX = -totalW * 0.5;
  ctx.textAlign = 'left';
  for (const m of measured) {
    ctx.font = `700 ${m.fSize}px ${FONT_STACK}`;
    const wy = m.isCurrent ? -4 : 0;

    // Thick black outline
    ctx.lineWidth = 14;
    ctx.strokeStyle = '#140E0C';
    ctx.strokeText(m.text, curX, wy);

    // Active word pops in speaker's accent color, others stay crisp white
    ctx.fillStyle = m.isCurrent ? speakerColor : '#FFFFFF';
    ctx.fillText(m.text, curX, wy);

    curX += m.width + gap;
  }

  ctx.restore();
}
