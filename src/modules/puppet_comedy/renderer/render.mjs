// render.mjs — Frame-exact Chrome/Puppeteer -> FFmpeg stdin pipe renderer (zero temp PNGs on disk!)
// Reuses puppeteer-core already installed in src/modules/code_to_video/egghead_engine/node_modules.

import fs from 'node:fs';
import http from 'node:http';
import path from 'node:path';
import { createRequire } from 'node:module';
import { spawn, execFileSync } from 'node:child_process';
import { fileURLToPath } from 'node:url';

const __dirname = path.dirname(fileURLToPath(import.meta.url));
const BASE_DIR = path.resolve(__dirname, '../../../..');
const FONTS_DIR = path.join(BASE_DIR, 'procedural_styles/core/fonts');
const eggheadReq = createRequire(path.join(BASE_DIR, 'src/modules/code_to_video/egghead_engine/package.json'));
const puppeteer = eggheadReq('puppeteer-core');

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

function findChrome() {
  const candidates = [
    process.env.CHROME_PATH,
    '/Applications/Google Chrome.app/Contents/MacOS/Google Chrome',
    '/Applications/Chromium.app/Contents/MacOS/Chromium',
    '/usr/bin/google-chrome',
    '/usr/bin/chromium',
  ].filter(Boolean);
  for (const c of candidates) {
    if (fs.existsSync(c)) return c;
  }
  throw new Error('Google Chrome bulunamadı.');
}

const MIME = {
  '.html': 'text/html; charset=utf-8',
  '.js': 'application/javascript; charset=utf-8',
  '.css': 'text/css; charset=utf-8',
  '.json': 'application/json; charset=utf-8',
  '.woff2': 'font/woff2',
  '.png': 'image/png',
  '.jpg': 'image/jpeg',
};

function startStaticServer(jobDir) {
  const server = http.createServer((req, res) => {
    const cleanUrl = (req.url || '/').split('?')[0];
    if (cleanUrl === '/favicon.ico') {
      res.writeHead(204);
      res.end();
      return;
    }
    let filePath = null;
    if (cleanUrl === '/' || cleanUrl === '/index.html') {
      filePath = path.join(__dirname, 'index.html');
    } else if (cleanUrl.startsWith('/renderer/')) {
      filePath = path.join(__dirname, cleanUrl.slice('/renderer/'.length));
    } else if (cleanUrl.startsWith('/fonts/')) {
      filePath = path.join(FONTS_DIR, cleanUrl.slice('/fonts/'.length));
    } else if (cleanUrl.startsWith('/job/')) {
      filePath = path.join(jobDir, cleanUrl.slice('/job/'.length));
    }

    if (!filePath || !fs.existsSync(filePath) || fs.statSync(filePath).isDirectory()) {
      console.error('404_URL:', cleanUrl, '->', filePath);
      res.writeHead(404);
      res.end('Not found');
      return;
    }
    const ext = path.extname(filePath).toLowerCase();
    res.writeHead(200, { 'Content-Type': MIME[ext] || 'application/octet-stream' });
    fs.createReadStream(filePath).pipe(res);
  });

  return new Promise((resolve) => {
    server.listen(0, '127.0.0.1', () => {
      resolve({ server, port: server.address().port });
    });
  });
}

const args = parseArgs(process.argv.slice(2));
const jobDir = path.resolve(args['job-dir'] || '');
if (!jobDir || !fs.existsSync(path.join(jobDir, 'scene_plan.json'))) {
  console.error('Missing --job-dir with scene_plan.json');
  process.exit(2);
}

const crf = Math.max(12, Math.min(28, Math.round(Number(args.crf || 18))));
const CHROME = findChrome();
const { server, port } = await startStaticServer(jobDir);

let browser;
try {
  browser = await puppeteer.launch({
    executablePath: CHROME,
    headless: true,
    protocolTimeout: 0,
    args: [
      '--hide-scrollbars',
      '--force-device-scale-factor=1',
      '--enable-gpu-rasterization',
    ],
  });

  const page = await browser.newPage();
  const errors = [];
  page.on('pageerror', (e) => {
    errors.push(e.message);
    console.error('PAGEERROR:', e.message);
  });
  page.on('console', (m) => {
    if (m.type() === 'error') {
      errors.push(m.text());
      console.error('CONSOLE_ERROR:', m.text());
    }
  });

  await page.setViewport({ width: 540, height: 960 });
  await page.goto(`http://127.0.0.1:${port}/index.html`, { waitUntil: 'load', timeout: 60000 });
  await page.waitForFunction(() => Boolean(window.__ready), { timeout: 60000 });
  if (errors.length > 0) {
    throw new Error(`Renderer page errors: ${errors.join(' | ')}`);
  }

  const meta = await page.evaluate(() => window.__meta);

  const grab = async (tSec, fmt = 'jpeg') => {
    const dataUrl = await page.evaluate((t, useJpg) => {
      window.render(t);
      const c = document.getElementById('out');
      return useJpg ? c.toDataURL('image/jpeg', 0.94) : c.toDataURL('image/png');
    }, tSec, fmt === 'jpeg');
    return Buffer.from(dataUrl.slice(dataUrl.indexOf(',') + 1), 'base64');
  };

  if (args['preview-out']) {
    const previewOut = path.resolve(args['preview-out']);
    fs.mkdirSync(path.dirname(previewOut), { recursive: true });
    const count = Math.max(4, Math.min(16, Math.round(Number(args.count || 12))));
    const cols = Math.round(Number(args.cols || 6));
    const stillsDir = path.join(jobDir, '_preview_stills');
    fs.mkdirSync(stillsDir, { recursive: true });

    const files = [];
    for (let i = 0; i < count; i++) {
      const t = (meta.DUR * (i + 0.35)) / count;
      const fp = path.join(stillsDir, `p_${String(i).padStart(2, '0')}.jpg`);
      fs.writeFileSync(fp, await grab(t, 'jpeg'));
      files.push(fp);
    }

    const inputs = files.flatMap((f) => ['-i', f]);
    const scaleF = files.map((_, i) => `[${i}:v]scale=270:480[v${i}]`).join(';');
    const layout = files.map((_, i) => `${(i % cols) * 270}_${Math.floor(i / cols) * 480}`).join('|');
    const filt = `${scaleF};${files.map((_, i) => `[v${i}]`).join('')}xstack=inputs=${files.length}:layout=${layout}:fill=black`;

    execFileSync('ffmpeg', ['-y', '-loglevel', 'error', ...inputs, '-filter_complex', filt, '-q:v', '3', previewOut]);
    fs.rmSync(stillsDir, { recursive: true, force: true });
    console.log('PREVIEW_OK', previewOut);
  } else {
    const outPath = path.resolve(args.out || path.join(jobDir, 'out.mp4'));
    fs.mkdirSync(path.dirname(outPath), { recursive: true });
    const fps = meta.FPS || 30;
    const totalFrames = Math.max(1, Math.round(meta.DUR * fps));
    const tmpSilent = `${outPath}.silent.mp4`;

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
        'mjpeg',
        '-i',
        '-',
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

    const ffDone = new Promise((resolve, reject) => {
      ff.on('error', reject);
      ff.on('close', (code) => (code === 0 ? resolve() : reject(new Error(`ffmpeg exited ${code}`))));
    });

    const t0 = Date.now();
    for (let i = 0; i < totalFrames; i++) {
      const buf = await grab(i / fps, 'jpeg');
      if (!ff.stdin.write(buf)) {
        await new Promise((r) => ff.stdin.once('drain', r));
      }
      if (i === 0 || i % 60 === 0 || i === totalFrames - 1) {
        console.log(`frame ${i + 1}/${totalFrames}  (${((Date.now() - t0) / 1000).toFixed(1)}s)`);
      }
    }
    ff.stdin.end();
    await ffDone;

    const audioArg = args.audio ? path.resolve(args.audio) : null;
    if (audioArg && fs.existsSync(audioArg)) {
      execFileSync('ffmpeg', [
        '-y',
        '-loglevel',
        'error',
        '-i',
        tmpSilent,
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
        '192k',
        '-shortest',
        '-movflags',
        '+faststart',
        outPath,
      ]);
      fs.rmSync(tmpSilent, { force: true });
    } else {
      fs.renameSync(tmpSilent, outPath);
    }
    console.log('RENDER_OK', outPath);
  }
} finally {
  if (browser) await browser.close();
  server.close();
}
