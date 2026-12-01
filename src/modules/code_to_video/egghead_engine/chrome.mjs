// chrome.mjs — finds local Google Chrome / Chromium for puppeteer-core (zero bundled binary download).
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';

function findPlaywrightChrome() {
  try {
    const pwDir = path.join(os.homedir(), '.cache', 'ms-playwright');
    if (!fs.existsSync(pwDir)) return null;
    const dirs = fs.readdirSync(pwDir).filter((d) => d.startsWith('chromium-')).sort().reverse();
    for (const d of dirs) {
      for (const rel of ['chrome-linux-arm64/chrome', 'chrome-linux/chrome', 'chrome-mac-arm64/Google Chrome for Testing.app/Contents/MacOS/Google Chrome for Testing']) {
        const p = path.join(pwDir, d, rel);
        if (fs.existsSync(p)) return p;
      }
    }
  } catch (_) {}
  return null;
}

export function findChrome() {
  if (process.env.CHROME_PATH) {
    const resolved = path.resolve(process.env.CHROME_PATH);
    if (!fs.existsSync(resolved)) {
      console.error(`CHROME_PATH not found: ${resolved}`);
      process.exit(1);
    }
    return resolved;
  }
  const local = process.env.LOCALAPPDATA;
  const pwChrome = process.platform === 'linux' ? findPlaywrightChrome() : null;
  const list = [
    pwChrome,
    '/Applications/Google Chrome.app/Contents/MacOS/Google Chrome',
    '/Applications/Chromium.app/Contents/MacOS/Chromium',
    '/usr/bin/google-chrome',
    '/usr/bin/google-chrome-stable',
    '/usr/bin/chromium',
    '/usr/bin/chromium-browser',
    '/snap/bin/chromium',
    local && path.join(local, 'Google/Chrome/Application/chrome.exe'),
  ].filter(Boolean);
  const hit = list.find((p) => fs.existsSync(p));
  if (!hit) {
    console.error('Chrome/Chromium not found. Set CHROME_PATH environment variable.');
    process.exit(1);
  }
  return hit;
}
