// render.mjs — frame-exact Puppeteer + WebGL2/Metal capture piping PNG frames into FFmpeg.
import puppeteer from 'puppeteer-core';
import fs from 'node:fs';
import path from 'node:path';
import { spawn, execFileSync } from 'node:child_process';
import { startServer } from './serve.mjs';
import { findChrome } from './chrome.mjs';

function parseArgs(argv) {
  const out = {};
  for (const raw of argv) {
    if (!raw.startsWith('--')) continue;
    const eq = raw.indexOf('=');
    if (eq === -1) out[raw.slice(2)] = '1';
    else out[raw.slice(2, eq)] = raw.slice(eq + 1);
  }
  return out;
}

const args = parseArgs(process.argv.slice(2));
const rawJobDir = args['job-dir'];
if (!rawJobDir) {
  console.error('Missing required --job-dir=<path>');
  process.exit(2);
}
const jobDir = path.resolve(rawJobDir);
const storyboardPath = path.join(jobDir, 'storyboard.json');
if (!fs.existsSync(storyboardPath)) {
  console.error(`storyboard.json not found in ${jobDir}`);
  process.exit(2);
}

const width = Math.max(240, Math.min(2160, Math.round(Number(args.width || 1080))));
const height = Math.max(240, Math.min(3840, Math.round(Number(args.height || 1920))));
const scale = Math.max(0.25, Math.min(2.0, Number(args.scale || 1.0)));
const crf = Math.max(10, Math.min(30, Math.round(Number(args.crf || 18))));
const nocap = args.nocap === '1' || args.nocap === 'true';
const captureFormat = String(args['capture-format'] || 'png').toLowerCase() === 'jpeg' ? 'jpeg' : 'png';

const CHROME = findChrome();
const PLATFORM_ARGS = process.platform === 'win32'
  ? ['--use-angle=d3d11', '--enable-gpu-rasterization']
  : process.platform === 'darwin'
    ? ['--use-angle=metal', '--enable-gpu-rasterization']
    : [
        '--no-sandbox',
        '--disable-setuid-sandbox',
        '--disable-dev-shm-usage',
        '--use-gl=angle',
        '--use-angle=swiftshader',
        '--enable-unsafe-swiftshader',
        '--disable-gpu-sandbox',
      ];

const { server, port } = await startServer({ jobDir });
let browser;
try {
  browser = await puppeteer.launch({
    executablePath: CHROME,
    headless: true,
    protocolTimeout: 0,
    args: [
      '--ignore-gpu-blocklist',
      ...PLATFORM_ARGS,
      '--hide-scrollbars',
      '--force-device-scale-factor=1',
    ],
  });

  const page = await browser.newPage();
  const pageErrors = [];
  page.on('pageerror', (e) => {
    pageErrors.push(e.message);
    console.error('PAGEERROR:', e.message);
  });
  page.on('console', (m) => {
    if (m.type() === 'error') {
      console.error('CONSOLE_ERROR:', m.text());
    }
  });

  const vw = Math.max(320, Math.round(width * scale * 0.5));
  const vh = Math.max(320, Math.round(height * scale * 0.5));
  await page.setViewport({ width: vw, height: vh });

  const url = `http://127.0.0.1:${port}/index.html?capture=1&width=${width}&height=${height}&scale=${scale}${nocap ? '&nocap=1' : ''}`;
  await page.goto(url, { waitUntil: 'load', timeout: 60000 });
  if (pageErrors.length > 0) {
    throw new Error(`Browser page errors: ${pageErrors.join(' | ')}`);
  }
  await page.waitForFunction(() => Boolean(window.__ready), { timeout: 120000 });
  const meta = await page.evaluate(() => window.__meta);

  if (pageErrors.length > 0) {
    throw new Error(`Browser page errors: ${pageErrors.join(' | ')}`);
  }

  const grab = async (t, fmt = 'png') => {
    const dataUrl = await page.evaluate((timeSec, useJpg) => {
      window.render(timeSec);
      const c = document.getElementById('out');
      return useJpg ? c.toDataURL('image/jpeg', 0.93) : c.toDataURL('image/png');
    }, t, fmt === 'jpeg');
    return Buffer.from(dataUrl.slice(dataUrl.indexOf(',') + 1), 'base64');
  };

  if (args['frame-out']) {
    const tFrame = Math.max(0, Number(args.from || 0.25));
    const frameOut = path.resolve(args['frame-out']);
    fs.mkdirSync(path.dirname(frameOut), { recursive: true });
    fs.writeFileSync(frameOut, await grab(tFrame, 'png'));
    console.log('FRAME_OK', frameOut);
  } else if (args.stills) {
    const times = args.stills
      .split(',')
      .map((s) => Number(s.trim()))
      .filter((n) => Number.isFinite(n) && n >= 0);
    const stillsDir = path.join(jobDir, 'stills');
    fs.mkdirSync(stillsDir, { recursive: true });
    const files = [];
    for (const t of times) {
      const f = path.join(stillsDir, `s_${t.toFixed(2)}.png`);
      fs.writeFileSync(f, await grab(t));
      files.push(f);
    }
    if (args['stills-out'] && files.length > 0) {
      const sheetOut = path.resolve(args['stills-out']);
      fs.mkdirSync(path.dirname(sheetOut), { recursive: true });
      const cols = Math.min(files.length, Math.max(1, Math.round(Number(args.cols || 5))));
      const inputs = files.flatMap((f) => ['-i', f]);
      const lay = files.map((_, i) => `${(i % cols) * 360}_${Math.floor(i / cols) * 640}`).join('|');
      const scaleF = files.map((_, i) => `[${i}:v]scale=360:640[v${i}]`).join(';');
      const filt = files.length === 1
        ? '[0:v]scale=360:640'
        : `${scaleF};${files.map((_, i) => `[v${i}]`).join('')}xstack=inputs=${files.length}:layout=${lay}:fill=black`;
      execFileSync('ffmpeg', ['-y', '-loglevel', 'error', ...inputs, '-filter_complex', filt, '-q:v', '3', sheetOut]);
      console.log('STILLS_OK', sheetOut);
    }
  } else {
    const outPath = path.resolve(args.out || path.join(jobDir, 'render_out.mp4'));
    fs.mkdirSync(path.dirname(outPath), { recursive: true });
    const fps = meta.FPS || 30;
    const from = Math.max(0, Number(args.from || 0));
    const to = Math.max(from + 0.1, Number(args.to || meta.DUR || 10));
    const totalFrames = Math.max(1, Math.round((to - from) * fps));
    const tmpSilent = outPath + '.silent.mp4';

    const ff = spawn(
      'ffmpeg',
      [
        '-y',
        '-loglevel',
        'error',
        '-f',
        'image2pipe',
        '-framerate',
        String(fps),
        '-c:v',
        captureFormat === 'jpeg' ? 'mjpeg' : 'png',
        '-i',
        '-',
        ...(Math.abs(scale - 1.0) > 0.01 ? ['-vf', `scale=${width}:${height}:flags=lanczos`] : []),
        '-c:v',
        'libx264',
        '-preset',
        'medium',
        '-crf',
        String(crf),
        '-pix_fmt',
        'yuv420p',
        '-movflags',
        '+faststart',
        tmpSilent,
      ],
      { stdio: ['pipe', 'inherit', 'inherit'] },
    );

    const ffExit = new Promise((resolve, reject) => {
      ff.on('error', reject);
      ff.on('close', (code) => (code === 0 ? resolve() : reject(new Error(`ffmpeg exited ${code}`))));
    });

    const tStart = Date.now();
    for (let i = 0; i < totalFrames; i++) {
      const buf = await grab(from + i / fps, captureFormat);
      if (!ff.stdin.write(buf)) {
        await new Promise((r) => ff.stdin.once('drain', r));
      }
      if (i === 0 || i % 15 === 0 || i === totalFrames - 1) {
        console.log(`frame ${i + 1}/${totalFrames}  ${((Date.now() - tStart) / 1000).toFixed(1)}s`);
      }
    }
    ff.stdin.end();
    await ffExit;

    const audioArg = args.audio ? path.resolve(args.audio) : null;
    if (audioArg && fs.existsSync(audioArg)) {
      execFileSync('ffmpeg', [
        '-y',
        '-loglevel',
        'error',
        '-i',
        tmpSilent,
        '-ss',
        String(from),
        '-t',
        String(to - from),
        '-i',
        audioArg,
        '-map',
        '0:v:0',
        '-map',
        '1:a:0',
        '-c:v',
        'copy',
        '-c:a',
        'aac',
        '-b:a',
        '256k',
        '-shortest',
        '-movflags',
        '+faststart',
        outPath,
      ]);
      fs.unlinkSync(tmpSilent);
    } else {
      fs.renameSync(tmpSilent, outPath);
    }
    console.log('RENDER_OK', outPath);
  }
} finally {
  if (browser) await browser.close().catch(() => {});
  server.close();
}
