// camera.js — 9:16 Virtual camera framing presets, punch-in zooms, and comedic shake.

const CAMERA_PRESETS = {
  wide:          { x: 540, y: 1125, zoom: 1.14 },
  two_shot:      { x: 540, y: 1110, zoom: 1.28 },
  over_table:    { x: 520, y: 1095, zoom: 1.44 },
  cu_mert:       { x: 310, y: 1065, zoom: 2.05 },
  cu_defne:      { x: 770, y: 1065, zoom: 2.05 },
  cu_kaan:       { x: 540, y: 980,  zoom: 1.92 },
  extreme_mert:  { x: 285, y: 1020, zoom: 2.55 },
  extreme_defne: { x: 795, y: 1025, zoom: 2.50 },
  extreme_kaan:  { x: 540, y: 940,  zoom: 2.38 },
  table_insert:  { x: 545, y: 1150, zoom: 2.15 },
};

function easeOutCubic(x) {
  const c = Math.max(0, Math.min(1, x));
  return 1 - Math.pow(1 - c, 3);
}

export function getCameraTransform(beat, t, beatT) {
  const preset = CAMERA_PRESETS[beat.camera || 'wide'] || CAMERA_PRESETS.wide;
  let x = preset.x + (beat.cam_dx || 0);
  let y = preset.y + (beat.cam_dy || 0);
  let zoom = preset.zoom * (beat.cam_zoom_mult || 1.0);

  // Optional gentle drift or comedic punch-in zoom
  const beatDur = Math.max(0.2, (beat.end_sec || 1) - (beat.start_sec || 0));
  const p = Math.max(0, Math.min(1, beatT / beatDur));

  if (beat.cam_motion === 'punch_in') {
    zoom *= 1 + 0.13 * easeOutCubic(Math.min(1, beatT / 0.22));
  } else if (beat.cam_motion === 'slow_zoom_in') {
    zoom *= 1 + 0.08 * p;
  } else if (beat.cam_motion === 'slow_zoom_out') {
    zoom *= 1.07 - 0.07 * p;
  } else {
    // Subtle living camera breathing (+2.5% drift)
    zoom *= 1 + 0.025 * p;
  }

  // Comedic shock / rumble / eating frenzy camera shake
  const shakeAmt = Number(beat.cam_shake || 0);
  if (shakeAmt > 0) {
    const decay = beat.cam_shake_sustained ? 1.0 : Math.exp(-beatT * 3.5);
    x += Math.sin(t * 62) * shakeAmt * 18 * decay;
    y += Math.cos(t * 53) * shakeAmt * 14 * decay;
  }

  return { x, y, zoom };
}

export function applyCamera(ctx, W, H, cam) {
  ctx.translate(W * 0.5, H * 0.5);
  ctx.scale(cam.zoom, cam.zoom);
  ctx.translate(-cam.x, -cam.y);
}
