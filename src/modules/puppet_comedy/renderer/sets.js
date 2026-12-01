// sets.js — Warm pastel 2D vector Cafe set, furniture, Turkish tea glass, iced coffee, and feast platter.

const INK = '#2C221E';

export function roundRectPath(ctx, x, y, w, h, r) {
  const rr = Math.min(r, w * 0.5, h * 0.5);
  ctx.beginPath();
  ctx.moveTo(x + rr, y);
  ctx.arcTo(x + w, y, x + w, y + h, rr);
  ctx.arcTo(x + w, y + h, x, y + h, rr);
  ctx.arcTo(x, y + h, x, y, rr);
  ctx.arcTo(x, y, x + w, y, rr);
  ctx.closePath();
}

export function drawCafeBackground(ctx, t) {
  // Base warm cream cafe wall
  ctx.fillStyle = '#FAF5E4';
  ctx.fillRect(-400, -400, 1880, 2720);

  // Subtle vertical warm wallpaper stripes
  ctx.fillStyle = 'rgba(229, 212, 175, 0.28)';
  for (let x = -300; x < 1450; x += 96) {
    ctx.fillRect(x, -200, 36, 1700);
  }

  // Big sunlit cafe window panes (center-right & left)
  const drawWindow = (wx, wy, ww, wh) => {
    ctx.save();
    ctx.fillStyle = '#FFFDF5';
    ctx.fillRect(wx, wy, ww, wh);
    // Warm sunlit sky gradient outside window
    const grad = ctx.createLinearGradient(wx, wy, wx, wy + wh);
    grad.addColorStop(0, '#FFF8DF');
    grad.addColorStop(1, '#F3E9CE');
    ctx.fillStyle = grad;
    ctx.fillRect(wx + 12, wy + 12, ww - 24, wh - 24);

    // Diagonal sunbeams inside window
    ctx.fillStyle = 'rgba(255, 255, 255, 0.65)';
    ctx.beginPath();
    ctx.moveTo(wx + ww * 0.15, wy + 12);
    ctx.lineTo(wx + ww * 0.45, wy + 12);
    ctx.lineTo(wx + 12, wy + wh * 0.55);
    ctx.lineTo(wx + 12, wy + wh * 0.28);
    ctx.closePath();
    ctx.fill();

    // Window wooden frame
    ctx.strokeStyle = '#D5BC94';
    ctx.lineWidth = 18;
    ctx.strokeRect(wx, wy, ww, wh);
    // Mullions
    ctx.lineWidth = 12;
    ctx.beginPath();
    ctx.moveTo(wx, wy + wh * 0.52);
    ctx.lineTo(wx + ww, wy + wh * 0.52);
    ctx.moveTo(wx + ww * 0.5, wy);
    ctx.lineTo(wx + ww * 0.5, wy + wh);
    ctx.stroke();

    // Crisp outer ink outline
    ctx.strokeStyle = '#9D8362';
    ctx.lineWidth = 3;
    ctx.strokeRect(wx - 9, wy - 9, ww + 18, wh + 18);
    ctx.restore();
  };

  drawWindow(40, 260, 380, 900);
  drawWindow(660, 260, 410, 900);

  // Lower wall wainscoting
  ctx.fillStyle = '#EFE4C8';
  ctx.fillRect(-400, 1180, 1880, 320);
  ctx.strokeStyle = '#C9B18A';
  ctx.lineWidth = 5;
  ctx.beginPath();
  ctx.moveTo(-400, 1180);
  ctx.lineTo(1480, 1180);
  ctx.stroke();

  // Floor with warm cafe tiles
  ctx.fillStyle = '#E8DCC3';
  ctx.fillRect(-400, 1460, 1880, 800);
  ctx.strokeStyle = 'rgba(165, 140, 108, 0.35)';
  ctx.lineWidth = 3;
  for (let gx = -300; gx <= 1400; gx += 180) {
    ctx.beginPath();
    ctx.moveTo(gx, 1460);
    ctx.lineTo(gx - 220, 2200);
    ctx.stroke();
  }
  ctx.beginPath();
  ctx.moveTo(-400, 1460);
  ctx.lineTo(1480, 1460);
  ctx.strokeStyle = '#B89E78';
  ctx.lineWidth = 4;
  ctx.stroke();

  // Diagonal warm sunlight shaft across the cafe
  ctx.save();
  ctx.fillStyle = 'rgba(255, 250, 228, 0.34)';
  ctx.beginPath();
  ctx.moveTo(640, 180);
  ctx.lineTo(1180, 180);
  ctx.lineTo(660, 1520);
  ctx.lineTo(120, 1520);
  ctx.closePath();
  ctx.fill();
  ctx.restore();

  // Hanging "AÇIK" door/window sign on the left (gently sways)
  ctx.save();
  const sway = Math.sin(t * 1.4) * 0.025;
  ctx.translate(155, 590);
  ctx.rotate(sway);
  // Nail
  ctx.fillStyle = '#C59A5B';
  ctx.strokeStyle = INK;
  ctx.lineWidth = 3;
  ctx.beginPath();
  ctx.arc(0, 0, 8, 0, Math.PI * 2);
  ctx.fill();
  ctx.stroke();
  // Hanging string
  ctx.strokeStyle = '#7A634C';
  ctx.lineWidth = 3;
  ctx.beginPath();
  ctx.moveTo(-58, 56);
  ctx.lineTo(0, 4);
  ctx.lineTo(58, 56);
  ctx.stroke();
  // Sign plaque
  roundRectPath(ctx, -74, 54, 148, 66, 10);
  ctx.fillStyle = '#FFFDF7';
  ctx.fill();
  ctx.strokeStyle = '#8C7458';
  ctx.lineWidth = 4;
  ctx.stroke();
  ctx.fillStyle = '#4B3A2C';
  ctx.font = '700 34px "Fredoka", "Arial Rounded MT Bold", sans-serif';
  ctx.textAlign = 'center';
  ctx.textBaseline = 'middle';
  ctx.fillText('AÇIK', 0, 89);
  ctx.restore();

  // Top decorative cafe scalloped awning ("KAFE • ÇAY • KAHVE")
  ctx.save();
  ctx.fillStyle = '#EFE2C6';
  ctx.fillRect(-200, 0, 1480, 118);
  ctx.strokeStyle = '#C8B28E';
  ctx.lineWidth = 4;
  ctx.beginPath();
  for (let sx = -180; sx < 1300; sx += 90) {
    ctx.arc(sx + 45, 118, 45, 0, Math.PI);
  }
  ctx.fillStyle = '#EFE2C6';
  ctx.fill();
  ctx.stroke();

  ctx.fillStyle = '#8B7356';
  ctx.font = '700 32px "Fredoka", sans-serif';
  ctx.textAlign = 'center';
  ctx.fillText('KAFE  •  ÇAY  •  KAHVE  •  TATLI', 540, 86);
  ctx.restore();
}

export function drawChair(ctx, x, y, facing = 1) {
  ctx.save();
  ctx.translate(x, y);
  ctx.scale(facing, 1);

  ctx.lineCap = 'round';
  ctx.lineJoin = 'round';
  ctx.strokeStyle = INK;
  ctx.lineWidth = 5;

  // Back wooden leg & tall backrest
  ctx.fillStyle = '#9E734E';
  roundRectPath(ctx, -78, -260, 26, 260, 6);
  ctx.fill();
  ctx.stroke();

  // Horizontal backrest slats
  ctx.fillStyle = '#B4845C';
  roundRectPath(ctx, -76, -238, 22, 34, 4);
  ctx.fill();
  ctx.stroke();
  roundRectPath(ctx, -76, -182, 22, 34, 4);
  ctx.fill();
  ctx.stroke();

  // Front leg
  ctx.fillStyle = '#8E6442';
  roundRectPath(ctx, 42, -110, 22, 110, 5);
  ctx.fill();
  ctx.stroke();

  // Seat cushion/plank
  ctx.fillStyle = '#B88961';
  roundRectPath(ctx, -84, -124, 156, 26, 8);
  ctx.fill();
  ctx.stroke();

  ctx.restore();
}

export function drawCafeTable(ctx, props = {}, t = 0) {
  const cx = 540;
  const topY = 1205;
  const rx = 248;
  const ry = 52;

  ctx.save();
  ctx.lineCap = 'round';
  ctx.lineJoin = 'round';

  // Floor shadow under table
  ctx.fillStyle = 'rgba(72, 52, 34, 0.14)';
  ctx.beginPath();
  ctx.ellipse(cx, 1518, 210, 32, 0, 0, Math.PI * 2);
  ctx.fill();

  // Pedestal base
  ctx.fillStyle = '#DFD5C5';
  ctx.strokeStyle = INK;
  ctx.lineWidth = 5;
  ctx.beginPath();
  ctx.ellipse(cx, 1505, 116, 24, 0, 0, Math.PI * 2);
  ctx.fill();
  ctx.stroke();

  // Pedestal pole
  ctx.fillStyle = '#CFC3B0';
  roundRectPath(ctx, cx - 18, topY + 40, 36, 365, 8);
  ctx.fill();
  ctx.stroke();

  // Table wooden rim (3D thickness)
  ctx.fillStyle = '#855C3C';
  ctx.beginPath();
  ctx.ellipse(cx, topY + 20, rx, ry, 0, 0, Math.PI);
  ctx.lineTo(cx - rx, topY);
  ctx.ellipse(cx, topY, rx, ry, 0, Math.PI, 0, true);
  ctx.closePath();
  ctx.fill();
  ctx.stroke();

  // Tabletop surface
  ctx.fillStyle = '#A87852';
  ctx.beginPath();
  ctx.ellipse(cx, topY, rx, ry, 0, 0, Math.PI * 2);
  ctx.fill();
  ctx.stroke();

  // Subtle wood highlight reflection
  ctx.fillStyle = 'rgba(255, 240, 215, 0.16)';
  ctx.beginPath();
  ctx.ellipse(cx - 48, topY - 10, 130, 18, -0.05, 0, Math.PI * 2);
  ctx.fill();

  // --- TABLE PROPS ---
  // 1. Mert's Turkish "ince belli" tea glass (left side of table)
  if (props.tea !== false) {
    drawTurkishTea(ctx, cx - 155, topY + 4);
  }

  // 2. Defne's iced drink with straw (right side of table)
  if (props.iced_drink !== false) {
    drawIcedDrink(ctx, cx + 162, topY + 2);
  }

  // 3. Giant delicious feast plate (center / slightly right)
  // props.feast_state: "hidden" | "full" | "half" | "empty"
  const feastState = props.feast_state || 'hidden';
  if (feastState !== 'hidden') {
    drawFeastPlatter(ctx, cx + 10, topY - 6, feastState, t);
  }

  ctx.restore();
}

export function drawTurkishTea(ctx, x, y) {
  ctx.save();
  ctx.translate(x, y);
  ctx.strokeStyle = INK;
  ctx.lineWidth = 4;

  // Saucer
  ctx.fillStyle = '#F7F2E8';
  ctx.beginPath();
  ctx.ellipse(0, 4, 34, 10, 0, 0, Math.PI * 2);
  ctx.fill();
  ctx.stroke();

  // Ince belli glass silhouette
  ctx.beginPath();
  ctx.moveTo(-16, -46);
  ctx.quadraticCurveTo(-11, -24, -18, 0);
  ctx.quadraticCurveTo(0, 6, 18, 0);
  ctx.quadraticCurveTo(11, -24, 16, -46);
  ctx.closePath();
  ctx.fillStyle = 'rgba(255, 255, 255, 0.55)';
  ctx.fill();

  // Tea liquid inside
  ctx.save();
  ctx.clip();
  ctx.fillStyle = '#9E2A1C';
  ctx.fillRect(-24, -34, 48, 42);
  ctx.fillStyle = '#C84428';
  ctx.beginPath();
  ctx.ellipse(0, -34, 15, 4, 0, 0, Math.PI * 2);
  ctx.fill();
  ctx.restore();

  // Glass outline & rim
  ctx.beginPath();
  ctx.moveTo(-16, -46);
  ctx.quadraticCurveTo(-11, -24, -18, 0);
  ctx.quadraticCurveTo(0, 6, 18, 0);
  ctx.quadraticCurveTo(11, -24, 16, -46);
  ctx.stroke();

  ctx.beginPath();
  ctx.ellipse(0, -46, 16, 4.5, 0, 0, Math.PI * 2);
  ctx.stroke();

  // Shine highlight
  ctx.strokeStyle = 'rgba(255,255,255,0.75)';
  ctx.lineWidth = 3;
  ctx.beginPath();
  ctx.moveTo(-10, -36);
  ctx.quadraticCurveTo(-7, -20, -11, -6);
  ctx.stroke();
  ctx.restore();
}

export function drawIcedDrink(ctx, x, y) {
  ctx.save();
  ctx.translate(x, y);
  ctx.strokeStyle = INK;
  ctx.lineWidth = 4;

  // Straw
  ctx.strokeStyle = '#22B8CF';
  ctx.lineWidth = 7;
  ctx.beginPath();
  ctx.moveTo(8, -10);
  ctx.lineTo(18, -82);
  ctx.stroke();
  ctx.strokeStyle = INK;
  ctx.lineWidth = 2.5;
  ctx.stroke();

  // Tall clear glass
  ctx.beginPath();
  ctx.moveTo(-22, -62);
  ctx.lineTo(-16, 4);
  ctx.quadraticCurveTo(0, 10, 16, 4);
  ctx.lineTo(22, -62);
  ctx.closePath();
  ctx.fillStyle = 'rgba(235, 248, 255, 0.72)';
  ctx.fill();
  ctx.strokeStyle = INK;
  ctx.lineWidth = 4;
  ctx.stroke();

  // Ice cubes inside
  ctx.fillStyle = 'rgba(255,255,255,0.92)';
  ctx.strokeStyle = '#8FB4C7';
  ctx.lineWidth = 2.5;
  roundRectPath(ctx, -12, -24, 16, 16, 3);
  ctx.fill();
  ctx.stroke();
  roundRectPath(ctx, 2, -18, 14, 15, 3);
  ctx.fill();
  ctx.stroke();
  roundRectPath(ctx, -5, -42, 15, 14, 3);
  ctx.fill();
  ctx.stroke();

  // Rim
  ctx.strokeStyle = INK;
  ctx.lineWidth = 4;
  ctx.beginPath();
  ctx.ellipse(0, -62, 22, 5, 0, 0, Math.PI * 2);
  ctx.stroke();
  ctx.restore();
}

export function drawFeastPlatter(ctx, x, y, state, t) {
  ctx.save();
  ctx.translate(x, y);
  ctx.strokeStyle = INK;
  ctx.lineWidth = 4.5;

  // Large white ceramic oval platter
  ctx.fillStyle = '#FFFDF9';
  ctx.beginPath();
  ctx.ellipse(0, 0, 102, 34, 0, 0, Math.PI * 2);
  ctx.fill();
  ctx.stroke();

  // Inner plate ring
  ctx.strokeStyle = '#DDD2C0';
  ctx.lineWidth = 3;
  ctx.beginPath();
  ctx.ellipse(0, 0, 78, 22, 0, 0, Math.PI * 2);
  ctx.stroke();

  ctx.strokeStyle = INK;
  ctx.lineWidth = 4;

  if (state === 'empty') {
    // Only crumbs + lonely parsley leaf + fork!
    ctx.fillStyle = '#C98A42';
    for (const [cx, cy, r] of [[-26, 2, 4], [12, -6, 3.5], [34, 6, 4.5], [-8, 10, 3], [22, 11, 3]]) {
      ctx.beginPath();
      ctx.arc(cx, cy, r, 0, Math.PI * 2);
      ctx.fill();
    }
    // Sauce smudge
    ctx.fillStyle = 'rgba(192, 57, 43, 0.35)';
    ctx.beginPath();
    ctx.ellipse(-18, -4, 24, 7, 0.2, 0, Math.PI * 2);
    ctx.fill();
    ctx.restore();
    return;
  }

  // Delicious mountain: stacked golden burger/lahmacun wraps + golden fries + chocolate cake slice!
  const drawFry = (fx, fy, ang) => {
    ctx.save();
    ctx.translate(fx, fy);
    ctx.rotate(ang);
    ctx.fillStyle = '#FACC15';
    roundRectPath(ctx, -5, -24, 10, 32, 3);
    ctx.fill();
    ctx.stroke();
    ctx.restore();
  };

  // Golden fries pile on left
  if (state === 'full') {
    drawFry(-52, -10, -0.35);
    drawFry(-42, -16, -0.1);
    drawFry(-32, -12, 0.22);
    drawFry(-48, -4, 0.45);
  } else {
    drawFry(-44, -6, 0.3);
  }

  // Stacked juicy double burger / pide center-left
  const drawBurger = (bx, by, scale = 1) => {
    ctx.save();
    ctx.translate(bx, by);
    ctx.scale(scale, scale);
    // Bottom bun
    ctx.fillStyle = '#E09A48';
    roundRectPath(ctx, -36, -6, 72, 16, 7);
    ctx.fill();
    ctx.stroke();
    // Lettuce
    ctx.fillStyle = '#4ADE80';
    ctx.beginPath();
    ctx.moveTo(-38, -6);
    for (let i = -30; i <= 34; i += 14) {
      ctx.quadraticCurveTo(i - 6, -14, i, -6);
    }
    ctx.lineTo(38, -2);
    ctx.lineTo(-38, -2);
    ctx.closePath();
    ctx.fill();
    ctx.stroke();
    // Patty
    ctx.fillStyle = '#6B3420';
    roundRectPath(ctx, -37, -20, 74, 15, 7);
    ctx.fill();
    ctx.stroke();
    // Melted cheddar cheese triangle
    ctx.fillStyle = '#FBBF24';
    ctx.beginPath();
    ctx.moveTo(-34, -20);
    ctx.lineTo(34, -20);
    ctx.lineTo(14, -8);
    ctx.lineTo(-8, -16);
    ctx.lineTo(-22, -6);
    ctx.closePath();
    ctx.fill();
    ctx.stroke();
    // Top domed sesame bun
    ctx.fillStyle = '#E8A550';
    ctx.beginPath();
    ctx.arc(0, -20, 36, Math.PI, 0);
    ctx.closePath();
    ctx.fill();
    ctx.stroke();
    // Sesame seeds
    ctx.fillStyle = '#FFF7D6';
    for (const [sx, sy] of [[-14, -36], [0, -42], [15, -34], [-4, -30]]) {
      ctx.beginPath();
      ctx.ellipse(sx, sy, 3.5, 2, 0.3, 0, Math.PI * 2);
      ctx.fill();
    }
    ctx.restore();
  };

  drawBurger(state === 'full' ? -6 : 4, -8, state === 'full' ? 1.05 : 0.85);

  // Chocolate drizzle cake / baklava tower on right (when full)
  if (state === 'full') {
    ctx.save();
    ctx.translate(50, -6);
    ctx.fillStyle = '#FDE68A';
    ctx.beginPath();
    ctx.moveTo(-26, 6);
    ctx.lineTo(26, 6);
    ctx.lineTo(26, -34);
    ctx.lineTo(-20, -44);
    ctx.closePath();
    ctx.fill();
    ctx.stroke();
    // Chocolate ganache top
    ctx.fillStyle = '#5C2C1D';
    ctx.beginPath();
    ctx.moveTo(-21, -44);
    ctx.lineTo(27, -34);
    ctx.lineTo(27, -20);
    ctx.quadraticCurveTo(14, -14, 6, -24);
    ctx.quadraticCurveTo(-6, -15, -21, -26);
    ctx.closePath();
    ctx.fill();
    ctx.stroke();
    // Cherry on top!
    ctx.fillStyle = '#EF4444';
    ctx.beginPath();
    ctx.arc(4, -46, 9, 0, Math.PI * 2);
    ctx.fill();
    ctx.stroke();
    ctx.restore();
  }

  // Rising warm aroma steam wisps!
  ctx.save();
  ctx.strokeStyle = 'rgba(255, 255, 255, 0.85)';
  ctx.lineWidth = 4;
  for (let i = 0; i < 3; i++) {
    const sx = -32 + i * 32;
    const phase = (t * 2.2 + i * 0.9) % 1;
    const alpha = Math.sin(phase * Math.PI) * 0.75;
    ctx.strokeStyle = `rgba(255, 252, 240, ${alpha.toFixed(2)})`;
    ctx.beginPath();
    const baseY = -58 - phase * 42;
    ctx.moveTo(sx, baseY + 26);
    ctx.bezierCurveTo(sx - 12, baseY + 14, sx + 12, baseY + 2, sx, baseY - 12);
    ctx.stroke();
  }
  ctx.restore();

  ctx.restore();
}
