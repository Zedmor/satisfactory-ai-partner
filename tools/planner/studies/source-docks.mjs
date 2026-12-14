// Docks of a source plant in the save (docs/18 collector line): for each item the source ships, where it waits to go out.
// That is the storage container near the source holding the most of it, else the machines that make it (a dock to place
// there, P0). Prints the docks as JSON; --write puts them into the base.json as sources[<id>].collector.docks.
// Usage: node studies/source-docks.mjs <file.sav> <base.json> --source F1 [--radius 320] [--write]
import fs from 'node:fs';
import path from 'node:path';
import os from 'node:os';
import { spawnSync } from 'node:child_process';
import { fileURLToPath } from 'node:url';

const HERE = path.dirname(fileURLToPath(import.meta.url));
const argv = process.argv.slice(2);
const opt = (k, d = null) => { const i = argv.indexOf(k); return i >= 0 ? argv[i + 1] : d; };
const [sav, basePath] = argv;
const sid = opt('--source', 'F1'), R = Number(opt('--radius', 320));
if (!sav || !basePath) { console.error('usage: node studies/source-docks.mjs <file.sav> <base.json> --source F1 [--radius 320] [--write]'); process.exit(2); }
const base = JSON.parse(fs.readFileSync(basePath, 'utf8'));
const src = (base.sources || []).find((s) => s.id === sid);
if (!src) { console.error(`no source ${sid}`); process.exit(2); }
const tmp = fs.mkdtempSync(path.join(os.tmpdir(), 'docks-'));
const r = spawnSync('node', [path.join(HERE, '..', 'save-info.mjs'), sav, '--json', path.join(tmp, 'si.json')], { encoding: 'utf8', maxBuffer: 256 << 20 });
if (r.status !== 0) { console.error((r.stderr || '').slice(-800)); process.exit(1); }
const si0 = JSON.parse(fs.readFileSync(path.join(tmp, 'si.json'), 'utf8')), si = Array.isArray(si0) ? si0[0] : si0;
fs.rmSync(tmp, { recursive: true, force: true });
const [cx, cy] = src.at, near = (p) => Math.hypot(p[0] - cx, p[1] - cy) <= R;
const shortTag = (c) => c.tag || c.id.split('.').pop();
const docks = [];
for (const item of Object.keys(src.items || {})) {
  const cont = si.inventory.containers.filter((c) => near(c.pos) && (c.items[item] || 0) > 0 && /StorageContainer/.test(c.class))   // not the game's HUB storage: it is no dock
    .sort((a, b) => b.items[item] - a.items[item])[0];
  if (cont) { docks.push({ item, at: cont.pos.map((v) => Math.round(v)), tag: shortTag(cont), kind: 'container', stock: cont.items[item] }); continue; }
  const ms = si.machines.filter((m) => near(m.pos) && (m.out || []).some((o) => o[0] === item));
  if (ms.length) {
    const full = ms.filter((m) => /full/i.test(m.state || '')), pool = full.length ? full : ms;
    const group = (m) => pool.filter((q) => Math.hypot(q.pos[0] - m.pos[0], q.pos[1] - m.pos[1]) <= 50);   // the biggest group within 50 m
    const use = pool.map(group).sort((a, b) => b.length - a.length)[0];
    const at = [0, 1, 2].map((k) => Math.round(use.reduce((a, m) => a + m.pos[k], 0) / use.length));
    docks.push({ item, at, tag: use.map((m) => m.tag).filter(Boolean).slice(0, 6).join(', '), kind: 'place a dock (P0) at these machines' });
    continue;
  }
  docks.push({ item, at: null, kind: 'not found near the source: comes from elsewhere (by train or truck into F1?)' });
}
// one dock per place: items in the same container share it
const byAt = new Map();
for (const d of docks.filter((x) => x.at)) {
  const k = d.at.join(',');
  if (!byAt.has(k)) byAt.set(k, { at: d.at, tag: d.tag, kind: d.kind, items: [] });
  byAt.get(k).items.push(d.item);
}
const out = { source: sid, radiusM: R, docks: [...byAt.values()], missing: docks.filter((d) => !d.at).map((d) => d.item) };
if (argv.includes('--write')) {
  src.collector = { ...(src.collector || {}), docks: out.docks.map(({ at, tag, items, kind }) => ({ at, tag, items, kind })) };
  fs.writeFileSync(basePath, JSON.stringify(base, null, 1) + '\n');
}
console.log(JSON.stringify(out, null, 1));
