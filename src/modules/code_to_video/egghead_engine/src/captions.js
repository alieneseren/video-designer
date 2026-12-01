// captions.js — Boxless, heavy Turkish-safe 2-3 word UPPERCASE karaoke captions (active yellow #FFD83B, surrounding white).
const GENERIC_ROLE_LABELS = new Set([
  'ANLATICI', 'ERKEK 1', 'ERKEK 2', 'KADIN 1', 'KADIN 2', 'BİLGE / GİZEMLİ',
  'NARRATOR', 'MALE 1', 'MALE 2', 'FEMALE 1', 'FEMALE 2', 'ELDER / MYSTERY',
]);

export function shouldDrawSpeakerPill(caption) {
  if (!caption || caption.role === 'narrator') return false;
  const rawName = String(caption.display_name || '').trim();
  if (!rawName) return false;
  return !GENERIC_ROLE_LABELS.has(rawName.toLocaleUpperCase('tr-TR'));
}

export function groupWords(words) {
  const out = [];
  if (!Array.isArray(words) || words.length === 0) return out;

  let i = 0;
  while (i < words.length) {
    const first = words[i];
    const role = first.role || 'narrator';
    const chunk = [first];
    let charLen = String(first.word || '').trim().length;

    while (chunk.length < 3 && i + chunk.length < words.length) {
      const prev = chunk[chunk.length - 1];
      const prevText = String(prev.word || '').trim();
      // Break cleanly on strong punctuation boundaries so rhythmic pauses stay aligned with new phrases
      if (/[.!?…:]$/.test(prevText)) break;
      const nxt = words[i + chunk.length];
      if ((nxt.role || 'narrator') !== role) break;
      const nxtText = String(nxt.word || '').trim();
      if (!nxtText) {
        chunk.push(nxt);
        continue;
      }
      const nextLen = charLen + 1 + nxtText.length;
      if (chunk.length >= 2 && (nextLen > 20 || /[,;—]$/.test(prevText))) break;
      if (nextLen > 22) break;
      chunk.push(nxt);
      charLen = nextLen;
    }

    const joined = chunk.map((w) => String(w.word || '').trim()).filter(Boolean).join(' ');
    const last = chunk[chunk.length - 1];
    out.push({
      text: joined,
      start: Number(first.start || 0),
      end: Number(last.end || first.end || 0),
      role,
      label: first.label || '',
      display_name: first.display_name || '',
      color: first.color || '#ffffff',
      emphasis: chunk.some((w) => Boolean(w.emphasis)),
      words: chunk.map((w) => ({
        text: String(w.word || '').trim(),
        start: Number(w.start || 0),
        end: Number(w.end || 0),
        emphasis: Boolean(w.emphasis),
      })),
    });
    i += chunk.length;
  }

  for (let k = 0; k < out.length; k++) {
    out[k].until = out[k + 1] ? out[k + 1].start : out[k].end + 0.45;
  }
  return out;
}

const FONT_STACK = '"Arial Black", ui-rounded, "SF Pro Rounded", "Helvetica Neue", Helvetica, Arial, sans-serif';

function cleanToken(raw) {
  return String(raw || '').replace(/^"|"$/g, '').replace(/"/g, '').trim().toLocaleUpperCase('tr-TR');
}

export function drawCaption(g, groups, t, W, H, { size = 68, y = 0.79 } = {}) {
  const c = groups.find((item) => t >= item.start - 0.02 && t < item.until);
  if (!c) return;

  const scaleK = Math.min(W, H) / 1080;
  const age = Math.max(0, t - c.start);
  const groupPop = age < 0.06 ? 1.05 - (age / 0.06) * 0.05 : 1.0;

  // Build karaoke tokens (preserve backward compatibility if pre-grouped without .words)
  const rawTokens = Array.isArray(c.words) && c.words.length
    ? c.words
    : String(c.text || '').split(/\s+/).filter(Boolean).map((w) => ({
        text: w,
        start: c.start,
        end: c.end,
        emphasis: Boolean(c.emphasis),
      }));

  const tokens = rawTokens
    .map((wt) => ({ ...wt, up: cleanToken(wt.text) }))
    .filter((wt) => wt.up);
  if (!tokens.length) return;

  let activeIdx = tokens.findIndex((wt) => t >= wt.start - 0.02 && t <= wt.end + 0.04);
  if (activeIdx < 0) {
    for (let k = tokens.length - 1; k >= 0; k--) {
      if (t >= tokens[k].start - 0.02) {
        activeIdx = k;
        break;
      }
    }
    if (activeIdx < 0) activeIdx = 0;
  }

  let s = size * scaleK * groupPop;
  const cx = W / 2;
  const cyBase = H * (W > H ? 0.84 : y);

  g.save();
  g.textAlign = 'left';
  g.textBaseline = 'middle';
  g.lineJoin = 'round';
  g.miterLimit = 2;

  // Auto-fit font size slightly for long Turkish phrases, split into max 2 balanced lines if needed
  const maxWidth = W * 0.86;
  g.font = `900 ${s}px ${FONT_STACK}`;
  const spaceW = g.measureText(' ').width;
  const totalSingleW = tokens.reduce((acc, tok, idx) => acc + g.measureText(tok.up).width + (idx > 0 ? spaceW : 0), 0);

  let lines = [tokens.map((tok, idx) => ({ ...tok, idx }))];
  if (totalSingleW > maxWidth && tokens.length >= 2) {
    const splitAt = Math.ceil(tokens.length / 2);
    lines = [
      tokens.slice(0, splitAt).map((tok, idx) => ({ ...tok, idx })),
      tokens.slice(splitAt).map((tok, idx) => ({ ...tok, idx: splitAt + idx })),
    ];
    const line1W = lines[0].reduce((a, tok, i) => a + g.measureText(tok.up).width + (i > 0 ? spaceW : 0), 0);
    const line2W = lines[1].reduce((a, tok, i) => a + g.measureText(tok.up).width + (i > 0 ? spaceW : 0), 0);
    const widest = Math.max(line1W, line2W);
    if (widest > maxWidth) {
      s = s * (maxWidth / widest);
      g.font = `900 ${s}px ${FONT_STACK}`;
    }
  } else if (totalSingleW > maxWidth) {
    s = s * (maxWidth / totalSingleW);
    g.font = `900 ${s}px ${FONT_STACK}`;
  }

  // Speaker pill when explicit named guest character is talking
  if (shouldDrawSpeakerPill(c)) {
    g.save();
    g.textAlign = 'center';
    const tagSize = Math.round(24 * scaleK);
    g.font = `900 ${tagSize}px ${FONT_STACK}`;
    const labelText = c.display_name.toLocaleUpperCase('tr-TR');
    const tw = Math.max(96 * scaleK, g.measureText(labelText).width + 30 * scaleK);
    const th = 36 * scaleK;
    const topLineOffset = lines.length > 1 ? s * 0.62 : 0;
    const py = cyBase - topLineOffset - s * 0.94;
    g.fillStyle = '#140c1c';
    g.beginPath(); g.roundRect(cx - tw / 2, py - th / 2, tw, th, 14 * scaleK); g.fill();
    g.strokeStyle = c.color || '#38bdf8'; g.lineWidth = 3 * scaleK; g.stroke();
    g.fillStyle = c.color || '#38bdf8';
    g.fillText(labelText, cx, py + 1 * scaleK);
    g.restore();
  }

  const lineGap = s * 1.16;
  const startY = lines.length > 1 ? cyBase - lineGap * 0.45 : cyBase;
  const guestAccent = c.role && c.role !== 'narrator' && c.color ? c.color : '#ffd83b';
  const curSpaceW = g.measureText(' ').width * 1.12;

  // Sleek translucent dark scrim behind active caption block so text pops on bright or dark sets
  const maxBlockW = Math.max(
    ...lines.map((lt) => {
      const ws = lt.map((tok) => g.measureText(tok.up).width);
      return ws.reduce((a, b) => a + b, 0) + Math.max(0, lt.length - 1) * curSpaceW;
    })
  );
  const scrimW = Math.min(W * 0.92, maxBlockW + 46 * scaleK);
  const scrimH = (lines.length * lineGap) + 24 * scaleK;
  const scrimY = (lines.length > 1 ? cyBase + 4 * scaleK : cyBase) - scrimH * 0.5;
  g.save();
  g.fillStyle = 'rgba(12, 10, 22, 0.56)';
  g.beginPath();
  g.roundRect(cx - scrimW / 2, scrimY, scrimW, scrimH, 18 * scaleK);
  g.fill();
  g.restore();

  for (let li = 0; li < lines.length; li++) {
    const lineTokens = lines[li];
    const lineY = startY + li * lineGap;
    const widths = lineTokens.map((tok) => g.measureText(tok.up).width);
    const totalLineW = widths.reduce((a, b) => a + b, 0) + Math.max(0, lineTokens.length - 1) * curSpaceW;
    let cursorX = cx - totalLineW / 2;

    for (let ti = 0; ti < lineTokens.length; ti++) {
      const tok = lineTokens[ti];
      const w = widths[ti];
      const isActive = tok.idx === activeIdx;
      const fill = isActive ? guestAccent : (tok.emphasis && !c.words?.length ? '#ffe03b' : '#ffffff');

      g.save();
      const txCenter = cursorX + w / 2;
      g.translate(txCenter, lineY);
      if (isActive) {
        g.scale(1.06, 1.06);
      }
      g.font = `900 ${s}px ${FONT_STACK}`;
      g.textAlign = 'center';
      g.shadowColor = 'rgba(10,6,20,0.72)';
      g.shadowBlur = s * 0.24;
      g.shadowOffsetY = s * 0.08;
      g.strokeStyle = '#140c1c';
      g.lineWidth = s * 0.24;
      g.strokeText(tok.up, 0, 0);

      g.shadowColor = 'transparent';
      g.fillStyle = fill;
      g.fillText(tok.up, 0, 0);
      g.restore();

      cursorX += w + curSpaceW;
    }
  }

  g.restore();
}
