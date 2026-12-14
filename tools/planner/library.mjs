// Blueprint library of a planned base: every distinct blueprint of every site, once, with a readable name, its bill of
// materials, and every place it goes. Tiles with the same design (layout.py design key, checked again by tile-bp.mjs) are
// one blueprint, also across sites: the roofs, stair towers and outpost pads of a base are a few blueprints placed many times.
// Usage: node library.mjs <base-run-dir>   (after base.py --blueprints)
// Writes <run>/library/B01-<kind>-<size>.sbp + .sbpcfg (install this one folder), library.json and library.md.
// Materials: bom.mjs per blueprint (estimates, about ±25 % on belts); the base total is the sum of blueprint x placements,
// plus what is built by hand (couplings between tiles, hand-placed machines, links), which project.mjs adds.
import fs from 'node:fs';
import path from 'node:path';
import { spawnSync } from 'node:child_process';
import { fileURLToPath } from 'node:url';
import * as K from './bp-kit.mjs';
import { GD_PATH, loadGameData } from './savelib.mjs';

const HERE = path.dirname(fileURLToPath(import.meta.url));
const run = process.argv[2];
if (!run || !fs.existsSync(path.join(run, 'masterplan.json'))) { console.error('usage: node library.mjs <base-run-dir>'); process.exit(2); }
const J = (f) => (fs.existsSync(f) ? JSON.parse(fs.readFileSync(f, 'utf8')) : null);
const MP = J(path.join(run, 'masterplan.json'));
const G = loadGameData().gameData;
const lib = new Map();   // design -> { src, site, tile, sizeM, uses: [{site, tiles, placements}] }
for (const s of MP.sites) {
  const d = path.join(run, s.kind === 'production' ? 'production' : 'facilities', s.id), bp = path.join(d, 'bp');
  const man = J(path.join(bp, 'manifest.json')), lay = J(path.join(d, 'layout.json'));
  if (!man || !lay) continue;
  const frame=J(path.join(d,'frame.json'));
  if (frame?.tiles?.length && frame.bounds) {
    if(frame.id!==s.id)throw Error('Frame site mismatch');
    for(const t of frame.tiles){
      if(!/^[\w-]+$/.test(t.name))throw Error('Invalid support name');
      const src=path.join(d,'structure',t.name+'.sbp'),cfg=src+'cfg';
      const native=K.loadBlueprint(src,cfg);
      const prices=Object.fromEntries(native.header.itemCosts.map(([o,n])=>[K.short(o.pathName),n]));
      if (!Object.keys(prices).length || Object.keys({...prices,...t.cost}).some(k=>prices[k]!==t.cost[k]))
        throw Error('Check frame cost '+t.name);
      lib.set(s.id+':frame:'+t.name,{src,cfg,site:s.id,tile:{support:t.name,placeOrder:-1},
        sizeM:t.sizeM,uses:[{site:s.id,tiles:[t.name],placements:1}]});
    }
  }
  const cells = man.site?.offsetsM?.length || 1;
  const list = man.blueprints || man.tiles.map((t) => ({ sbp: t.files.sbp, sbpcfg: t.files.sbpcfg, design: t.design || `${s.id}:${t.id}`, sizeM: t.sizeM, tiles: [t.id], placements: cells }));
  for (const b of list) {
    const key = b.design || `${s.id}:${b.tiles[0]}`;
    if (!lib.has(key)) lib.set(key, { src: path.join(bp, b.sbp), cfg: path.join(bp, b.sbpcfg), site: s.id, tile: lay.tiles.find((t) => t.id === b.tiles[0]), sizeM: b.sizeM, uses: [] });
    lib.get(key).uses.push({ site: s.id, tiles: b.tiles, placements: b.placements });
  }
}
if (!lib.size) { console.error('no blueprints in this run (base.py --blueprints first)'); process.exit(1); }

// readable names: what the blueprint mostly holds, and its size
const nameOf = (c) => G.buildings[c]?.displayName || c.replace(/^Build_|_C$/g, '');
const kindOf = (t, site) => {
  if (t?.support) return t.support;
  if (!t) return 'Tile';
  if (t.row === 'ST') return t.floor === 'RF' ? 'Stair-top' : 'Stairs';
  if (t.floor === 'RF') return 'Roof';
  const ms = (t.machines || []);
  if (ms.length) {
    const top = Object.entries(ms.reduce((a, m) => { const k = `${nameOf(m.class)}${m.item ? ' ' + m.item : ''}`; a[k] = (a[k] || 0) + 1; return a; }, {})).sort((a, b) => b[1] - a[1]);
    return top.slice(0, 2).map(([k, n]) => `${n}x ${k}`).join(' + ');
  }
  if ((t.belts || []).length || (t.pipes || []).length) return `${site} connections`;
  if ((t.walls || []).length) return 'Wall';
  return 'Slab';
};
const entries = [...lib.entries()].map(([design, e]) => ({ design, ...e, placements: e.uses.reduce((a, u) => a + u.placements, 0), kind: kindOf(e.tile, e.site) }))
  .sort((a, b) => b.placements - a.placements || a.site.localeCompare(b.site) || (a.tile?.placeOrder ?? 0) - (b.tile?.placeOrder ?? 0));
const out = path.join(run, 'library');
fs.rmSync(out, { recursive: true, force: true });
fs.mkdirSync(out, { recursive: true });
const seen = new Set();
entries.forEach((e, i) => {
  const size = (e.sizeM || []).slice(0, 2).map((v) => Math.round(v)).join('x');
  let base = `B${String(i + 1).padStart(2, '0')}-${e.kind}-${size}`.replace(/[^\w.+-]+/g, '-').replace(/-+/g, '-').slice(0, 60);
  while (seen.has(base)) base += 'b';
  seen.add(base);
  e.id = `B${String(i + 1).padStart(2, '0')}`; e.name = base;
  const bp = K.loadBlueprint(e.src, e.cfg, base);
  bp.config.description = `${e.id} ${e.kind} ${size} m | placed ${e.placements}x: ${e.uses.map((u) => `${u.site} ${u.tiles.join(' ')}`).join('; ')} | ${MP.meta.name} (library.json)`.slice(0, 1000);
  K.writeBlueprint(bp, out, base);
});
// bill of materials per blueprint
const tmp = path.join(out, '.bom.json');
const r = spawnSync('node', [path.join(HERE, 'bom.mjs'), GD_PATH, ...entries.map((e) => path.join(out, `${e.name}.sbp`)), '--out', tmp], { encoding: 'utf8' });
const B = r.status === 0 ? JSON.parse(fs.readFileSync(tmp, 'utf8')) : null;
fs.rmSync(tmp, { force: true });
const total = {};
for (const e of entries) {
  e.bom = B?.perFile?.[`${e.name}.sbp`] || {};
  for (const [k, v] of Object.entries(e.bom)) total[k] = (total[k] || 0) + v * e.placements;
}
const sorted = (o) => Object.fromEntries(Object.entries(o).sort((a, b) => b[1] - a[1]));
const perSite = {};
for (const e of entries) for (const u of e.uses) (perSite[u.site] ||= []).push({ id: e.id, name: e.name, count: u.placements, tiles: u.tiles });
const tiles = entries.reduce((a, e) => a + e.placements, 0);
const res = {
  base: MP.meta.name, run: path.basename(path.resolve(run)), generated: new Date().toISOString().slice(0, 16).replace('T', ' ') + ' UTC',
  blueprints: entries.length, placements: tiles,
  note: 'Use the site manifest (bp/manifest.json) for the hall and the frame.json schedule for support stamps when present. Material estimates include repeated placements. See project.json for joins, equipment placed by hand and links.',
  list: entries.map((e) => ({ id: e.id, name: e.name, file: `${e.name}.sbp`, kind: e.kind, sizeM: e.sizeM, design: e.design, placements: e.placements, uses: e.uses, bom: e.bom })),
  perSite, bom: sorted(total),
};
fs.writeFileSync(path.join(out, 'library.json'), JSON.stringify(res, null, 1));
const fmt = (o, n = 6) => Object.entries(o).slice(0, n).map(([k, v]) => `${v.toLocaleString('en-US')} ${k}`).join(', ') + (Object.keys(o).length > n ? ', …' : '');
fs.writeFileSync(path.join(out, 'library.md'), [`# Blueprint library: ${MP.meta.name}`, '',
  `${entries.length} blueprints for ${tiles} placements. Install this folder once: \`scripts/install-blueprints.sh ${path.join('tools/planner/runs', res.run, 'library')} "<SessionName>"\`.`, '',
  '| Id | Blueprint | Size (m) | Placed | Where | Materials (each) |', '|---|---|---|---|---|---|',
  ...entries.map((e) => `| ${e.id} | ${e.kind} | ${(e.sizeM || []).map((v) => Math.round(v)).join(' x ')} | ${e.placements} | ${e.uses.map((u) => `${u.site} ${u.tiles.join(' ')}`).join('; ')} | ${fmt(e.bom)} |`), '',
  `Total for all placements: ${fmt(res.bom, 99)}.`, '', res.note, ''].join('\n'));
console.log(JSON.stringify({ library: out, blueprints: entries.length, placements: tiles, bomItems: Object.keys(total).length, bomOk: !!B }));
