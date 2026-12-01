// overlay.js — Viral narrative HUD layers (@maveratropi / @merakettiler):
// status_hud, chip_stacks, quote_bubbles, message_cards, ecg_pulses, choice_cards,
// strike_escalations, countdowns + classic badges, counters, bursts.
const FONT_STACK = '"Arial Black", ui-rounded, "SF Pro Rounded", "Helvetica Neue", Helvetica, Arial, sans-serif';
const backOut = (x) => (x <= 0 ? 0 : x >= 1 ? 1 : 1 + 2.70158 * (x - 1) ** 3 + 1.70158 * (x - 1) ** 2);

function drawStatusHud(g, spec, t, W, H, k) {
  if (!spec || (spec.start !== undefined && t < spec.start) || (spec.end !== undefined && t > spec.end)) {
    return false;
  }
  const steps = Array.isArray(spec.steps) ? spec.steps : [];
  let activeMain = spec.value_label || '';
  let activeSub = spec.sub_label || '';
  let activeAlert = spec.alert_label || '';
  let activeDay = spec.day_label || 'BÖLÜM 1';

  for (const st of steps) {
    if (t >= Number(st.t || 0)) {
      if (st.main) activeMain = st.main;
      if (st.sub !== undefined) activeSub = st.sub;
      if (st.alert !== undefined) activeAlert = st.alert;
      if (st.day) activeDay = st.day;
    }
  }

  const cardW = Math.min(W * 0.90, 960 * k);
  const cardH = 122 * k;
  const cx = W / 2;
  const cy = H * 0.095;
  const x0 = cx - cardW / 2;
  const y0 = cy - cardH / 2;

  g.save();
  g.shadowColor = 'rgba(8, 12, 24, 0.55)';
  g.shadowBlur = 18 * k;
  g.shadowOffsetY = 6 * k;
  g.fillStyle = 'rgba(15, 22, 40, 0.90)';
  g.beginPath();
  g.roundRect(x0, y0, cardW, cardH, 24 * k);
  g.fill();
  g.shadowColor = 'transparent';
  g.strokeStyle = 'rgba(251, 191, 36, 0.55)';
  g.lineWidth = 3 * k;
  g.stroke();

  // Left yellow Day / Episode badge
  const leftW = 140 * k;
  const leftH = 84 * k;
  const lx = x0 + 18 * k;
  const ly = cy - leftH / 2;
  g.fillStyle = '#ffd83b';
  g.beginPath();
  g.roundRect(lx, ly, leftW, leftH, 16 * k);
  g.fill();
  g.fillStyle = '#140c1c';
  g.textAlign = 'center';
  g.textBaseline = 'middle';
  const dayParts = String(activeDay).toLocaleUpperCase('tr-TR').split(' ');
  if (dayParts.length >= 2) {
    g.font = `900 ${Math.round(22 * k)}px ${FONT_STACK}`;
    g.fillText(dayParts[0], lx + leftW / 2, ly + leftH * 0.34, leftW - 14 * k);
    g.font = `900 ${Math.round(30 * k)}px ${FONT_STACK}`;
    g.fillText(dayParts.slice(1).join(' '), lx + leftW / 2, ly + leftH * 0.68, leftW - 14 * k);
  } else {
    g.font = `900 ${Math.round(26 * k)}px ${FONT_STACK}`;
    g.fillText(dayParts[0], lx + leftW / 2, cy, leftW - 14 * k);
  }

  // Optional right Alert pill
  const hasAlert = Boolean(activeAlert);
  const rightW = hasAlert ? 136 * k : 0;
  if (hasAlert) {
    const rx = x0 + cardW - rightW - 18 * k;
    const ry = cy - leftH / 2;
    g.fillStyle = '#ef4444';
    g.beginPath();
    g.roundRect(rx, ry, rightW, leftH, 16 * k);
    g.fill();
    g.fillStyle = '#ffffff';
    g.font = `900 ${Math.round(21 * k)}px ${FONT_STACK}`;
    const aLines = String(activeAlert).toLocaleUpperCase('tr-TR').split(' ');
    if (aLines.length >= 2) {
      g.fillText(aLines[0], rx + rightW / 2, ry + leftH * 0.36, rightW - 12 * k);
      g.fillText(aLines.slice(1).join(' '), rx + rightW / 2, ry + leftH * 0.68, rightW - 12 * k);
    } else {
      g.fillText(aLines[0], rx + rightW / 2, cy, rightW - 12 * k);
    }
  }

  // Center numeric/target header + sub status
  const midX0 = lx + leftW + 22 * k;
  const midMaxW = cardW - leftW - rightW - (hasAlert ? 78 * k : 56 * k);
  g.textAlign = 'left';
  if (activeSub) {
    g.fillStyle = '#94a3b8';
    g.font = `800 ${Math.round(18 * k)}px ${FONT_STACK}`;
    g.fillText('HEDEF / DURUM', midX0, y0 + 24 * k, midMaxW);
    g.fillStyle = '#ffffff';
    g.font = `900 ${Math.round(38 * k)}px ${FONT_STACK}`;
    g.fillText(String(activeMain || '').toLocaleUpperCase('tr-TR'), midX0, y0 + 60 * k, midMaxW);
    g.fillStyle = '#4ade80';
    g.font = `800 ${Math.round(19 * k)}px ${FONT_STACK}`;
    g.fillText(String(activeSub).toLocaleUpperCase('tr-TR'), midX0, y0 + 96 * k, midMaxW);
  } else {
    g.fillStyle = '#ffffff';
    g.font = `900 ${Math.round(36 * k)}px ${FONT_STACK}`;
    g.fillText(String(activeMain || '').toLocaleUpperCase('tr-TR'), midX0, cy + 1 * k, midMaxW);
  }

  g.restore();
  return true;
}

function drawChipStacks(g, chipStacks, t, W, H, k) {
  const active = (chipStacks || []).find((cs) => t >= cs.start && t <= cs.end);
  if (!active || !Array.isArray(active.items) || !active.items.length) return;

  const visibleItems = active.items.filter((it) => t >= Number(it.t ?? active.start) - 0.05);
  if (!visibleItems.length) return;

  g.save();
  const padX = 24 * k;
  const gapX = 14 * k;
  const gapY = 12 * k;
  const chipH = 54 * k;
  const maxRowW = W * 0.88;
  g.font = `900 ${Math.round(25 * k)}px ${FONT_STACK}`;

  // Compute wrapped centered rows
  const rows = [];
  let curRow = [];
  let curW = 0;
  for (const it of visibleItems) {
    const label = String(it.label || '').toLocaleUpperCase('tr-TR').trim();
    if (!label) continue;
    const chipW = Math.min(maxRowW, Math.max(120 * k, g.measureText(label).width + padX * 2));
    if (curRow.length && curW + gapX + chipW > maxRowW) {
      rows.push({ items: curRow, width: curW });
      curRow = [{ ...it, label, chipW }];
      curW = chipW;
    } else {
      curW = curRow.length ? curW + gapX + chipW : chipW;
      curRow.push({ ...it, label, chipW });
    }
  }
  if (curRow.length) rows.push({ items: curRow, width: curW });

  const baseY = H * 0.195;
  for (let ri = 0; ri < Math.min(2, rows.length); ri++) {
    const row = rows[ri];
    let x = W / 2 - row.width / 2;
    const cy = baseY + ri * (chipH + gapY);
    for (const it of row.items) {
      const age = Math.max(0, t - Number(it.t ?? active.start));
      const sc = age < 0.16 ? 0.65 + 0.35 * backOut(age / 0.16) : 1.0;
      const dark = it.tone === 'dark';
      g.save();
      g.translate(x + it.chipW / 2, cy);
      g.scale(sc, sc);
      g.shadowColor = 'rgba(10,12,24,0.35)';
      g.shadowBlur = 10 * k;
      g.shadowOffsetY = 4 * k;
      g.fillStyle = dark ? '#0f172a' : '#f8fafc';
      g.beginPath();
      g.roundRect(-it.chipW / 2, -chipH / 2, it.chipW, chipH, 16 * k);
      g.fill();
      g.shadowColor = 'transparent';
      g.strokeStyle = dark ? '#fbbf24' : '#140c1c';
      g.lineWidth = 4 * k;
      g.stroke();
      g.fillStyle = dark ? '#ffffff' : '#0f172a';
      g.textAlign = 'center';
      g.textBaseline = 'middle';
      g.fillText(it.label, 0, 1 * k, it.chipW - 18 * k);
      g.restore();
      x += it.chipW + gapX;
    }
  }
  g.restore();
}

function drawQuoteBubbles(g, bubbles, t, W, H, k) {
  const active = (bubbles || []).find((b) => t >= b.start && t <= b.end);
  if (!active || !active.text) return;
  const u = Math.min(1, (t - active.start) / 0.18);
  const out = active.end - t < 0.16 ? Math.max(0, (active.end - t) / 0.16) : 1;
  const sc = (0.7 + 0.3 * backOut(u)) * out;
  if (sc <= 0.05) return;

  const txt = String(active.text).toLocaleUpperCase('tr-TR').trim();
  const st = active.style || 'gold';
  const bg = st === 'danger' ? '#ffffff' : (st === 'ok' ? '#16a34a' : '#ffd83b');
  const fg = st === 'danger' ? '#dc2626' : (st === 'ok' ? '#ffffff' : '#140c1c');
  const border = st === 'danger' ? '#dc2626' : '#140c1c';

  g.save();
  g.translate(W / 2, H * (active.y ?? 0.255));
  g.scale(sc, sc);
  g.font = `900 ${Math.round(34 * k)}px ${FONT_STACK}`;
  const tw = Math.min(W * 0.84, Math.max(240 * k, g.measureText(txt).width + 58 * k));
  const th = 72 * k;
  g.shadowColor = 'rgba(10,12,24,0.45)';
  g.shadowBlur = 14 * k;
  g.shadowOffsetY = 6 * k;
  g.fillStyle = bg;
  g.beginPath();
  g.roundRect(-tw / 2, -th / 2, tw, th, 20 * k);
  g.fill();
  g.shadowColor = 'transparent';
  g.strokeStyle = border;
  g.lineWidth = 5 * k;
  g.stroke();
  g.fillStyle = fg;
  g.textAlign = 'center';
  g.textBaseline = 'middle';
  g.fillText(txt, 0, 2 * k, tw - 32 * k);
  g.restore();
}

function drawMessageCards(g, cards, t, W, H, k) {
  const active = (cards || []).find((m) => t >= m.start && t <= m.end);
  if (!active) return;
  const u = Math.min(1, (t - active.start) / 0.24);
  const out = active.end - t < 0.18 ? Math.max(0, (active.end - t) / 0.18) : 1;
  const sc = (0.75 + 0.25 * backOut(u)) * out;
  if (sc <= 0.05) return;

  const isWa = active.style === 'whatsapp';
  const cw = Math.min(W * 0.80, 620 * k);
  const rawBody = String(active.body || '').trim();
  const displayBody = isWa ? rawBody : rawBody.toLocaleUpperCase('tr-TR');

  g.save();
  g.font = `800 ${Math.round((isWa ? 24 : 26) * k)}px ${FONT_STACK}`;
  const iw = cw - 36 * k;
  const words = displayBody.split(/\s+/).filter(Boolean);
  const lines = [];
  let cur = '';
  for (const w of words) {
    const cand = cur ? `${cur} ${w}` : w;
    if (cur && g.measureText(cand).width > iw - 32 * k && lines.length < 3) {
      lines.push(cur);
      cur = w;
    } else {
      cur = cand;
    }
  }
  if (cur) lines.push(cur);

  const lineH = 32 * k;
  const ih = Math.max(76 * k, (lines.length * lineH) + 28 * k);
  const ch = 58 * k + ih + 16 * k;
  const px = W * 0.5;
  const py = H * (active.y ?? 0.255);

  g.translate(px, py);
  g.scale(sc, sc);
  g.shadowColor = 'rgba(8,10,20,0.58)';
  g.shadowBlur = 20 * k;
  g.shadowOffsetY = 8 * k;
  g.fillStyle = isWa ? '#0b1c18' : '#0f172a';
  g.beginPath();
  g.roundRect(-cw / 2, -ch / 2, cw, ch, 24 * k);
  g.fill();
  g.shadowColor = 'transparent';
  g.strokeStyle = isWa ? '#22c55e' : '#38bdf8';
  g.lineWidth = 4 * k;
  g.stroke();

  g.fillStyle = isWa ? '#4ade80' : '#94a3b8';
  g.font = `900 ${Math.round(20 * k)}px ${FONT_STACK}`;
  g.textAlign = 'center';
  g.textBaseline = 'middle';
  g.fillText(String(active.header || (isWa ? '💬 WHATSAPP MESAJI' : '📩 YENİ MESAJ')).toLocaleUpperCase('tr-TR'), 0, -ch / 2 + 28 * k, cw - 32 * k);

  // Inner chat/notification bubble
  g.fillStyle = isWa ? '#dcf8c6' : '#ffffff';
  g.beginPath();
  g.roundRect(-iw / 2, -ch / 2 + 54 * k, iw, ih, 16 * k);
  g.fill();

  g.fillStyle = '#0f172a';
  g.font = `800 ${Math.round((isWa ? 24 : 26) * k)}px ${FONT_STACK}`;
  const startY = -ch / 2 + 54 * k + ih / 2 - ((lines.length - 1) * lineH) / 2;
  lines.forEach((ln, idx) => {
    g.fillText(ln, 0, startY + idx * lineH, iw - 28 * k);
  });
  g.restore();
}

function drawEcgPulses(g, pulses, t, W, H, k) {
  const active = (pulses || []).find((p) => t >= p.start && t <= p.end);
  if (!active) return;

  const cx = W / 2;
  const cy = H * 0.255;
  const w = Math.min(W * 0.72, 620 * k);

  g.save();
  g.lineCap = 'round';
  g.lineJoin = 'round';
  g.strokeStyle = '#ff3b5c';
  g.lineWidth = 7 * k;
  g.shadowColor = 'rgba(255, 59, 92, 0.55)';
  g.shadowBlur = 14 * k;

  const segs = 40;
  const phase = (t - active.start) * 4.5;
  g.beginPath();
  for (let i = 0; i <= segs; i++) {
    const u = i / segs;
    const x = cx - w / 2 + u * w;
    const cycle = ((u * 3.0 - phase) % 1 + 1) % 1;
    let spike = 0;
    if (cycle > 0.38 && cycle < 0.44) spike = -0.35;
    else if (cycle >= 0.44 && cycle < 0.50) spike = 1.0;
    else if (cycle >= 0.50 && cycle < 0.56) spike = -0.55;
    const y = cy - spike * 42 * k;
    if (i === 0) g.moveTo(x, y);
    else g.lineTo(x, y);
  }
  g.stroke();

  const bpm = active.bpm || 168;
  g.shadowColor = 'transparent';
  g.font = `900 ${Math.round(36 * k)}px ${FONT_STACK}`;
  g.textAlign = 'center';
  g.textBaseline = 'middle';
  g.strokeStyle = '#140c1c';
  g.lineWidth = 10 * k;
  const lbl = `♥ ${bpm} BPM`;
  g.strokeText(lbl, cx, cy + 56 * k);
  g.fillStyle = '#ff4d6d';
  g.fillText(lbl, cx, cy + 56 * k);
  g.restore();
}

function drawStrikeEscalations(g, strikes, t, W, H, k) {
  const active = (strikes || []).find((s) => t >= s.start && t <= s.end);
  if (!active) return;

  g.save();
  const cx = W / 2;
  const cyTop = H * 0.20;
  const cyBot = H * 0.27;
  g.textAlign = 'center';
  g.textBaseline = 'middle';

  // Crossed-out old value
  g.font = `900 ${Math.round(54 * k)}px ${FONT_STACK}`;
  const oldTxt = String(active.old_text || '');
  g.strokeStyle = '#140c1c';
  g.lineWidth = 12 * k;
  g.strokeText(oldTxt, cx, cyTop);
  g.fillStyle = '#e2e8f0';
  g.fillText(oldTxt, cx, cyTop);
  const ow = g.measureText(oldTxt).width;
  g.strokeStyle = '#ef4444';
  g.lineWidth = 9 * k;
  g.beginPath();
  g.moveTo(cx - ow * 0.58, cyTop + 12 * k);
  g.lineTo(cx + ow * 0.58, cyTop - 12 * k);
  g.stroke();

  // Giant new value
  g.font = `900 ${Math.round(74 * k)}px ${FONT_STACK}`;
  const newTxt = String(active.new_text || '');
  g.strokeStyle = '#140c1c';
  g.lineWidth = 15 * k;
  g.strokeText(newTxt, cx, cyBot);
  g.fillStyle = '#ffd83b';
  g.fillText(newTxt, cx, cyBot);
  g.restore();
}

function drawCountdowns(g, countdowns, t, W, H, k) {
  const active = (countdowns || []).find((c) => t >= c.start && t <= c.end);
  if (!active) return;
  const u = Math.min(1, (t - active.start) / 0.16);
  const sc = 0.72 + 0.28 * backOut(u);

  g.save();
  g.translate(W / 2, H * 0.23);
  g.scale(sc, sc);
  g.font = `900 ${Math.round(92 * k)}px ${FONT_STACK}`;
  g.textAlign = 'center';
  g.textBaseline = 'middle';
  g.strokeStyle = '#140c1c';
  g.lineWidth = 18 * k;
  g.strokeText(String(active.text), 0, 0);
  g.fillStyle = '#ef4444';
  g.fillText(String(active.text), 0, 0);
  g.restore();
}

function drawChoiceCards(g, cards, t, W, H, k) {
  const active = (cards || []).find((c) => t >= c.start && t <= c.end);
  if (!active) return;
  const u = Math.min(1, (t - active.start) / 0.24);
  const sc = 0.78 + 0.22 * backOut(u);
  if (sc <= 0.05) return;

  const boxW = Math.min(W * 0.88, 860 * k);
  const rowH = 74 * k;
  const cx = W / 2;
  const baseY = H * 0.195;

  g.save();
  g.translate(cx, baseY);
  g.scale(sc, sc);

  const items = [
    { key: 'A', label: active.option_a || 'A Seçeneği', bg: '#ffd83b', fg: '#140c1c', dy: 0 },
    { key: 'B', label: active.option_b || 'B Seçeneği', bg: '#38bdf8', fg: '#0f172a', dy: rowH + 14 * k },
  ];

  for (const it of items) {
    g.shadowColor = 'rgba(8,10,20,0.55)';
    g.shadowBlur = 14 * k;
    g.shadowOffsetY = 6 * k;
    g.fillStyle = 'rgba(15, 22, 40, 0.94)';
    g.beginPath();
    g.roundRect(-boxW / 2, it.dy, boxW, rowH, 18 * k);
    g.fill();
    g.shadowColor = 'transparent';
    g.strokeStyle = it.bg;
    g.lineWidth = 4 * k;
    g.stroke();

    // Key badge
    const bw = 54 * k;
    const bh = 54 * k;
    g.fillStyle = it.bg;
    g.beginPath();
    g.roundRect(-boxW / 2 + 12 * k, it.dy + 10 * k, bw, bh, 12 * k);
    g.fill();
    g.fillStyle = it.fg;
    g.font = `900 ${Math.round(30 * k)}px ${FONT_STACK}`;
    g.textAlign = 'center';
    g.textBaseline = 'middle';
    g.fillText(it.key, -boxW / 2 + 12 * k + bw / 2, it.dy + rowH / 2 + 1 * k);

    g.fillStyle = '#ffffff';
    g.font = `900 ${Math.round(24 * k)}px ${FONT_STACK}`;
    g.textAlign = 'left';
    g.fillText(String(it.label).toLocaleUpperCase('tr-TR'), -boxW / 2 + 80 * k, it.dy + rowH / 2 + 1 * k, boxW - 100 * k);
  }

  if (active.cta) {
    const ctaY = (rowH + 14 * k) * 2 + 24 * k;
    g.fillStyle = '#140c1c';
    const ctaTxt = String(active.cta).toLocaleUpperCase('tr-TR');
    g.font = `900 ${Math.round(22 * k)}px ${FONT_STACK}`;
    const ctw = Math.min(boxW, Math.max(280 * k, g.measureText(ctaTxt).width + 44 * k));
    g.beginPath();
    g.roundRect(-ctw / 2, ctaY - 22 * k, ctw, 44 * k, 14 * k);
    g.fill();
    g.strokeStyle = '#fbbf24';
    g.lineWidth = 3 * k;
    g.stroke();
    g.fillStyle = '#ffd83b';
    g.textAlign = 'center';
    g.fillText(ctaTxt, 0, ctaY + 1 * k, ctw - 20 * k);
  }

  g.restore();
}

export function drawOverlay(g, overlaySpec, t, W, H) {
  if (!overlaySpec) return;
  const k = W / 1080;
  const badges = overlaySpec.badges || [];
  const counters = overlaySpec.counters || [];
  const bursts = overlaySpec.bursts || [];

  const hudDrawn = drawStatusHud(g, overlaySpec.status_hud, t, W, H, k);

  // 1. Top comic pill badge (suppressed while status_hud occupies the same top slot)
  const activeBadge = !hudDrawn ? badges.find((b) => t >= b.start && t <= b.end) : null;
  if (activeBadge) {
    const u = Math.min(1, (t - activeBadge.start) / 0.28);
    const out = activeBadge.end - t < 0.2 ? Math.max(0, (activeBadge.end - t) / 0.2) : 1;
    const sc = (0.65 + 0.35 * backOut(u)) * out;
    if (sc > 0.05) {
      g.save();
      const px = W / 2, py = H * 0.105;
      g.translate(px, py);
      g.scale(sc, sc);
      const label = String(activeBadge.text || '').toLocaleUpperCase('tr-TR');
      let fontPx = Math.round(30 * k);
      g.font = `900 ${fontPx}px ${FONT_STACK}`;
      const maxPillW = W * 0.86;
      while (fontPx > 20 * k && g.measureText(label).width + 54 * k > maxPillW) {
        fontPx -= 2;
        g.font = `900 ${fontPx}px ${FONT_STACK}`;
      }
      const tw = Math.min(maxPillW, Math.max(220 * k, g.measureText(label).width + 54 * k));
      const th = 66 * k;

      g.shadowColor = 'rgba(12,8,24,0.45)';
      g.shadowBlur = 14 * k;
      g.shadowOffsetY = 7 * k;
      g.fillStyle = activeBadge.bg || '#ffd83b';
      g.beginPath(); g.roundRect(-tw / 2, -th / 2, tw, th, 20 * k); g.fill();
      g.shadowColor = 'transparent';
      g.strokeStyle = '#140c1c';
      g.lineWidth = 6 * k;
      g.stroke();

      g.fillStyle = activeBadge.fg || '#1a1124';
      g.textAlign = 'center';
      g.textBaseline = 'middle';
      g.fillText(label, 0, 2 * k, tw - 32 * k);
      g.restore();
    }
  }

  // 2. Animated Counter pill
  const activeCounter = counters.find((c) => t >= c.start && t <= c.end);
  if (activeCounter) {
    const p = Math.max(0, Math.min(1, (t - activeCounter.start) / Math.max(0.2, activeCounter.end - activeCounter.start)));
    const eased = 1 - Math.pow(1 - p, 2);
    const val = Math.round(activeCounter.from + (activeCounter.to - activeCounter.from) * eased);
    const fmt = val.toLocaleString('tr-TR');
    const txt = `${activeCounter.prefix || ''}${fmt}${activeCounter.suffix ? ' ' + activeCounter.suffix : ''}`.trim();
    g.save();
    const px = W / 2, py = H * (hudDrawn || activeBadge ? 0.175 : 0.115);
    g.font = `900 ${Math.round(36 * k)}px ${FONT_STACK}`;
    const tw = Math.max(180 * k, g.measureText(txt).width + 46 * k);
    const th = 60 * k;
    g.fillStyle = '#140c1c';
    g.beginPath(); g.roundRect(px - tw / 2 + 4 * k, py - th / 2 + 5 * k, tw, th, 16 * k); g.fill();
    g.fillStyle = '#38bdf8';
    g.beginPath(); g.roundRect(px - tw / 2, py - th / 2, tw, th, 16 * k); g.fill();
    g.strokeStyle = '#140c1c'; g.lineWidth = 5 * k; g.stroke();
    g.fillStyle = '#ffffff'; g.textAlign = 'center'; g.textBaseline = 'middle';
    g.strokeStyle = '#140c1c'; g.lineWidth = 6 * k; g.strokeText(txt, px, py + 1 * k);
    g.fillText(txt, px, py + 1 * k);
    g.restore();
  }

  // 3. New modular narrative layers (@maveratropi & @merakettiler cues)
  drawChipStacks(g, overlaySpec.chip_stacks, t, W, H, k);
  drawMessageCards(g, overlaySpec.message_cards, t, W, H, k);
  drawQuoteBubbles(g, overlaySpec.quote_bubbles, t, W, H, k);
  drawEcgPulses(g, overlaySpec.ecg_pulses, t, W, H, k);
  drawStrikeEscalations(g, overlaySpec.strike_escalations, t, W, H, k);
  drawCountdowns(g, overlaySpec.countdowns, t, W, H, k);
  drawChoiceCards(g, overlaySpec.choice_cards, t, W, H, k);

  // 4. Comic Impact Pop Text (suppressed if ending A/B choice card is occupying upper band)
  const choiceActive = (overlaySpec.choice_cards || []).some((c) => t >= c.start && t <= c.end);
  const activeBurst = !choiceActive ? bursts.find((b) => t >= b.start && t <= b.end) : null;
  if (activeBurst) {
    const u = Math.min(1, (t - activeBurst.start) / 0.16);
    const out = activeBurst.end - t < 0.16 ? Math.max(0, (activeBurst.end - t) / 0.16) : 1;
    const sc = backOut(u) * out;
    if (sc > 0.05) {
      g.save();
      g.translate(W * (activeBurst.x ?? 0.5), H * (activeBurst.y ?? 0.24));
      g.rotate(((activeBurst.rot ?? -5) * Math.PI) / 180);
      g.scale(sc, sc);
      g.font = `900 ${Math.round(62 * k)}px ${FONT_STACK}`;
      g.textAlign = 'center'; g.textBaseline = 'middle'; g.lineJoin = 'round';
      g.strokeStyle = '#140c1c'; g.lineWidth = 14 * k;
      g.strokeText(activeBurst.text, 0, 0);
      g.fillStyle = activeBurst.color || '#ffe03b';
      g.fillText(activeBurst.text, 0, 0);
      g.restore();
    }
  }
}
