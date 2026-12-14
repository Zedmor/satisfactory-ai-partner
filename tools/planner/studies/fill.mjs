// Ground fill per form factor: foundations needed to level each plant of a base run on the viewer terrain (approximate).
// The game does not need fill (foundations float); this only compares looks and cost. Usage:
// node tools/planner/studies/fill.mjs <viewer-run-dir> <base-run-dir> <formfactor-out-dir>
import fs from 'node:fs';
const [vrun, run, ff] = process.argv.slice(2);
if (!ff) { console.error('usage: node fill.mjs <viewer-run-dir> <base-run-dir> <formfactor-out-dir>'); process.exit(2); }
const t = JSON.parse(fs.readFileSync(`${vrun}/terrain.json`, 'utf8')), b = fs.readFileSync(`${vrun}/terrain.bin`);
const g = { ...t, h: new Float32Array(b.buffer, b.byteOffset, b.length / 4) };
const at = (x, y) => { const fx = ((x - g.west) / (g.east - g.west)) * (g.nx - 1), fy = ((y - g.north) / (g.south - g.north)) * (g.ny - 1);
  const i = Math.min(Math.floor(fx), g.nx - 2), j = Math.min(Math.floor(fy), g.ny - 2), u = fx - i, v = fy - j, n = g.nx, h = g.h;
  return (h[j * n + i] * (1 - u) + h[j * n + i + 1] * u) * (1 - v) + (h[(j + 1) * n + i] * (1 - u) + h[(j + 1) * n + i + 1] * u) * v; };
const MP = JSON.parse(fs.readFileSync(`${run}/masterplan.json`, 'utf8'));
for (const s of MP.sites.filter((x) => x.kind === 'production')) {
  const out = [];
  for (const k of [1, 2, 3]) {
    const f = `${ff}/${s.id}-${k}/layout.json`;
    if (!fs.existsSync(f)) continue;
    const L = JSON.parse(fs.readFileSync(f, 'utf8'));
    if (L.floors.length !== k) continue;
    const { length: Lx, width: Wy } = L.building, cells = [];
    for (let x = 4; x < Lx; x += 8) for (let y = 4; y < Wy; y += 8) cells.push(at(s.x - Lx / 2 + x, s.y - Wy / 2 + y));
    const lvl = Math.max(...cells), lo = Math.min(...cells), n = cells.reduce((a, z) => a + Math.ceil(Math.max(0, lvl - z) / 4), 0);
    out.push(`${k}F ${Lx}x${Wy}: ground range ${Math.round(lvl - lo)} m, ${n} fill foundations (${n * 5} concrete)`);
  }
  console.log(s.id, '|', out.join(' | '));
}
