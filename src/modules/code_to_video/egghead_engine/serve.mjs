// serve.mjs — hardened 127.0.0.1 loopback static server for egghead_engine + optional confined jobDir.
import http from 'node:http';
import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

const ROOT = path.resolve(path.dirname(fileURLToPath(import.meta.url)));

const TYPES = {
  '.html': 'text/html; charset=utf-8',
  '.js': 'text/javascript; charset=utf-8',
  '.mjs': 'text/javascript; charset=utf-8',
  '.css': 'text/css; charset=utf-8',
  '.json': 'application/json; charset=utf-8',
  '.png': 'image/png',
  '.jpg': 'image/jpeg',
  '.jpeg': 'image/jpeg',
  '.webp': 'image/webp',
  '.wav': 'audio/wav',
  '.ttf': 'font/ttf',
  '.otf': 'font/otf',
  '.woff2': 'font/woff2',
};

const JOB_ALLOWED_EXT = new Set(['.json', '.png', '.jpg', '.jpeg', '.webp', '.wav']);

function isInside(baseDir, targetPath) {
  const rel = path.relative(baseDir, targetPath);
  return rel !== '' && !rel.startsWith('..') && !path.isAbsolute(rel);
}

function sendFile(p, rsp) {
  const ext = path.extname(p).toLowerCase();
  const ctype = TYPES[ext];
  if (!ctype || !fs.existsSync(p) || fs.statSync(p).isDirectory()) {
    rsp.writeHead(404);
    rsp.end();
    return;
  }
  rsp.writeHead(200, {
    'Content-Type': ctype,
    'Cache-Control': 'no-store',
    'X-Content-Type-Options': 'nosniff',
  });
  fs.createReadStream(p).pipe(rsp);
}

export function startServer({ port = 0, jobDir = null } = {}) {
  const JOB_ROOT = jobDir ? path.resolve(jobDir) : null;
  return new Promise((resolve) => {
    const server = http.createServer((req, rsp) => {
      if (req.method !== 'GET' && req.method !== 'HEAD') {
        rsp.writeHead(405);
        rsp.end();
        return;
      }
      let reqPath = '/';
      try {
        reqPath = decodeURIComponent(new URL(req.url || '/', 'http://127.0.0.1').pathname);
      } catch {
        rsp.writeHead(400);
        rsp.end();
        return;
      }

      if (reqPath === '/favicon.ico') {
        rsp.writeHead(204);
        rsp.end();
        return;
      }

      if (JOB_ROOT && reqPath.startsWith('/job/')) {
        const sub = reqPath.slice('/job/'.length).replace(/^\/+/, '');
        const p = path.resolve(JOB_ROOT, sub);
        const ext = path.extname(p).toLowerCase();
        if (!isInside(JOB_ROOT, p) || !JOB_ALLOWED_EXT.has(ext)) {
          rsp.writeHead(404);
          rsp.end();
          return;
        }
        sendFile(p, rsp);
        return;
      }

      const rel = (reqPath === '/' ? 'index.html' : reqPath.replace(/^\/+/, ''));
      const p = path.resolve(ROOT, rel);
      if (p !== ROOT && !isInside(ROOT, p)) {
        rsp.writeHead(404);
        rsp.end();
        return;
      }
      sendFile(p, rsp);
    });
    server.listen(port, '127.0.0.1', () => {
      const addr = server.address();
      resolve({ server, port: typeof addr === 'object' && addr ? addr.port : port });
    });
  });
}
