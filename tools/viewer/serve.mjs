// Local web server for the 3D viewer. It binds to 127.0.0.1 only, on purpose: it serves data from your save, so nothing on
// the network can reach it. To look at it from another machine, use an SSH tunnel (ssh -L 8649:127.0.0.1:8649 <this-host>).
// Usage: node serve.mjs <outdir from extract.mjs> [--port 8649]
// Read-only: GET/HEAD of three fixed folders (web/, three.js, the outdir); no directory listings, no paths outside them.
// Documents from the data folder (plan drawings: review.html, SVG) are served sandboxed: they run in their own opaque
// origin and cannot touch the viewer page.
import http from 'node:http';
import fs from 'node:fs';
import { pipeline } from 'node:stream';
import { createGzip } from 'node:zlib';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

const HERE = path.dirname(fileURLToPath(import.meta.url));
const HOST = '127.0.0.1';
const argv = process.argv.slice(2);
const dataDir = argv[0] && !argv[0].startsWith('--') ? path.resolve(argv[0]) : null;
if (!dataDir || !fs.existsSync(path.join(dataDir, 'world.json'))) {
  console.error('usage: node serve.mjs <outdir with world.json> [--port 8649]   (run extract.mjs first)');
  process.exit(2);
}
const port = Number(argv.includes('--port') ? argv[argv.indexOf('--port') + 1] : process.env.VIEWER_PORT || 8649);
const ROOTS = {
  '/web/': path.join(HERE, 'web'),
  '/vendor/three/': path.join(HERE, 'node_modules/three'),
  '/data/': dataDir,
};
const TYPES = { '.html': 'text/html; charset=utf-8', '.js': 'text/javascript; charset=utf-8', '.json': 'application/json',
  '.bin': 'application/octet-stream', '.jpg': 'image/jpeg', '.png': 'image/png', '.css': 'text/css', '.svg': 'image/svg+xml',
  '.dxf': 'application/octet-stream', '.obj': 'text/plain; charset=utf-8', '.mtl': 'text/plain; charset=utf-8' };

function resolve(urlPath) {
  if (urlPath === '/' || urlPath === '/index.html') return path.join(HERE, 'web/index.html');
  for (const [prefix, root] of Object.entries(ROOTS)) {
    if (!urlPath.startsWith(prefix)) continue;
    const rel = urlPath.slice(prefix.length);
    const full = path.resolve(root, '.' + path.sep + rel);
    return full.startsWith(root + path.sep) ? full : null;
  }
  return null;
}

const server = http.createServer((req, res) => {
  if (req.method !== 'GET' && req.method !== 'HEAD') { res.writeHead(405, { Allow: 'GET, HEAD' }).end(); return; }
  let url, urlPath;
  try { url = new URL(req.url, 'http://localhost'); urlPath = decodeURIComponent(url.pathname); } catch { res.writeHead(400).end(); return; }
  let file = urlPath.includes('\0') ? null : resolve(urlPath);
  if (!file || !TYPES[path.extname(file)]) { res.writeHead(404).end('not found'); return; }
  if (url.searchParams.get('max') === '2048' && /^\/data\/tex-(world|base)\.jpg$/.test(urlPath)) {
    const small = file.replace(/\.jpg$/, '-2048.jpg');
    const source = fs.statSync(file, {throwIfNoEntry:false});
    const preview = fs.statSync(small, {throwIfNoEntry:false});
    if (source && preview?.isFile() && preview.mtimeMs >= source.mtimeMs) file = small;
  }
  // The save watcher replaces world.json atomically. Read metadata and bytes
  // from the same open file even when a new save arrives during a request.
  fs.open(file, 'r', (err, fd) => {
    if (err) { res.writeHead(404).end('not found'); return; }
    const close = () => fs.close(fd, () => {});
    let st;
    try { st = fs.fstatSync(fd, { bigint: true }); } catch { close(); res.writeHead(404).end(); return; }
    if (!st.isFile() || res.destroyed) { close(); res.writeHead(404).end(); return; }
    const doc = urlPath.startsWith('/data/') && /\.(html|svg)$/.test(file);
    const tag = `W/"${st.ino}-${st.size}-${st.mtimeNs}-${st.ctimeNs}"`;
    const text = st.size >= 4096n && /\.(js|json|html|css|svg)$/.test(file);
    const headers = { 'Content-Type': TYPES[path.extname(file)], 'Cache-Control': 'private, no-cache',
      ETag: tag, ...(text ? {Vary: 'Accept-Encoding'} : {}),
      'X-Content-Type-Options': 'nosniff', ...(doc ? { 'Content-Security-Policy': 'sandbox allow-scripts allow-popups' } : {}) };
    if (req.headers['if-none-match']?.split(/\s*,\s*/).some(v => v === '*' || v === tag || v === tag.slice(2))) {
      close(); res.writeHead(304, headers).end(); return;
    }
    const gzip = text && req.headers['accept-encoding']?.split(',').some(value =>
      /^\s*gzip\s*(?:;\s*q=(?:1(?:\.0*)?|0?\.\d*[1-9]\d*)\s*)?$/i.test(value));
    res.writeHead(200, { ...headers, ...(gzip ? { 'Content-Encoding': 'gzip' } : { 'Content-Length': String(st.size) }) });
    if (req.method === 'HEAD') { close(); res.end(); return; }
    const stream = fs.createReadStream(file, { fd });
    pipeline(stream, ...(gzip ? [createGzip({level: 1})] : []), res, () => {});
  });
});
server.on('error', (e) => {
  console.error(e.code === 'EADDRINUSE' ? `port ${port} is in use by another program: pick another with --port` : String(e));
  process.exit(1);
});
server.listen(port, HOST, () => console.log(`viewer: http://${HOST}:${server.address().port}/   (data: ${dataDir})`));
