// Form-factor study table: reads <out-dir>/<plant>-<floors>/ written by formfactor.sh and prints one markdown row per layout.
// Usage: node tools/planner/studies/ffmetrics.mjs <out-dir>
import fs from 'node:fs';
import path from 'node:path';
const root = process.argv[2];
const J = (f) => (fs.existsSync(f) ? JSON.parse(fs.readFileSync(f, 'utf8')) : null);
const rows = [];
for (const d of fs.readdirSync(root).sort()) {
  const p = path.join(root, d), lay = J(path.join(p, 'layout.json')), c = J(path.join(p, 'cand.json')), g = J(path.join(p, 'gates.json')), b = J(path.join(p, 'bom.json'));
  if (!lay || !c?.candidates?.length) { if (fs.existsSync(path.join(p, 'log.txt'))) rows.push({ id: d, fail: true }); continue; }
  const m = c.candidates[0].metrics, B = lay.building;
  let belt = 0, lift = 0, walls = 0;
  for (const f of lay.floors) {
    for (const x of f.belts || []) for (let i = 0; i + 1 < x.points.length; i++) { const [a, q] = [x.points[i], x.points[i + 1]]; belt += Math.hypot(q[0] - a[0], q[1] - a[1], (q[2] || 0) - (a[2] || 0)); }
    for (const l of [...(f.lifts || []), ...(f.risers || [])]) lift += Math.abs(l.z1 - l.z0);
    walls += (f.walls || []).filter((w) => w.kind !== 'opening').length;
  }
  const sum = (o) => Object.values(o || {}).reduce((a, v) => a + v, 0);
  rows.push({ id: d, asked: (d.match(/-(\d)\w*$/) || [])[1] || '?', floors: lay.floors.length, size: `${B.length}x${B.width}x${B.height}`, foot: B.length * B.width, tiles: lay.stats?.tiles?.count, couplings: m.couplings, risers: m.risers,
    walk: m.maxWalkM, beltM: Math.round(belt), liftM: Math.round(lift), walls, G2: g?.['G2 layout']?.pass, conc: b?.total?.Concrete, shellItems: sum(b?.shell), processItems: sum(b?.process), total: sum(b?.total),
    silica: b?.total?.Silica || 0, beltBp: Math.round(Object.entries(b?.beltMetres || {}).filter(([k]) => /Belt/.test(k)).reduce((a, [, v]) => a + v, 0)), liftBp: Math.round(Object.entries(b?.beltMetres || {}).filter(([k]) => /Lift/.test(k)).reduce((a, [, v]) => a + v, 0)), machines: m.machines, mpf: m.machinesPerFloor.join('/') });
}
console.log('| plant | floors asked | F | size m | footprint m2 | tiles | couplings | risers m | max walk m | belt m (bp) | lift m (bp) | walls | G2 | shell items | process items | concrete | per floor |');
console.log('|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|');
for (const r of rows) console.log(r.fail ? `| ${r.id} | failed |` : `| ${r.id.replace(/-\d\w*$/, '')} | ${r.asked} | ${r.floors} | ${r.size} | ${r.foot.toLocaleString('en-US')} | ${r.tiles} | ${r.couplings} | ${r.liftM} | ${r.walk} | ${r.beltBp} | ${r.liftBp} | ${r.walls} | ${r.G2 ? 'pass' : 'FAIL'} | ${r.shellItems} | ${r.processItems} | ${r.conc} | ${r.mpf} |`);
