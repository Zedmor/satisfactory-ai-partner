// Construction bill of materials for generated blueprints.
// Usage: node bom.mjs <sf-game-data.json> <blueprints-dir | file.sbp ...> [--out bom.json] [--md bom.md]
// Uses <dir>/*-ASSEMBLED.sbp when present (the whole plant), else sums every tile .sbp.
// Costs: discrete objects × game buildCost; belts buildCost per 2 m of spline; lifts buildCost per 2 m of height;
// power lines 3 cable each. Calibrated against the game-computed itemCosts of 4 community blueprints
// (Mk2 belt 0.52/m and lift 1.00/m fitted; Mk1/Mk3 within about ±25%, so treat totals as estimates).
// Pipes: buildCost × max(1, round(arc length / 4 m)) per pipe piece; exact on the copper/plastic residual of v52 #11161, #12364,
// #11708 and v46 #8369, -5/-6% on #10013/#11488 (the old buildCost-per-2 m rule overshot by about 85% on the pipes alone).
// Rails: buildCost × (1 + ceil((L - 18 m) / 12 m)) per track piece (wiki rule); exact on the Steel Pipe residual of #11103 and #11110
// and the Steel Beam residual of #11423. Integrated station tracks are part of the station (no cost); so is the truck station's
// FGDockingStationInfo actor.
import fs from 'node:fs';
import { pieceCost } from './blueprint-cost.mjs';
import path from 'node:path';
import { Parser } from '../bp-lab/node_modules/@etothepii/satisfactory-file-parser/build/index.js';   // resolved from this file; run npm ci in tools/bp-lab

const args = process.argv.slice(2);
const opt = (k) => { const i = args.indexOf(k); if (i < 0) return null; const v = args[i + 1]; args.splice(i, 2); return v; };
const outJson = opt('--out'), outMd = opt('--md');
const gd = JSON.parse(fs.readFileSync(args.shift(), 'utf8')).gameData;
let files = [];
for (const a of args) {
  if (fs.statSync(a).isDirectory()) {
    const sbp = fs.readdirSync(a).filter((f) => f.endsWith('.sbp')).sort();
    const asm = sbp.filter((f) => /ASSEMBLED/.test(f));
    files.push(...(asm.length ? asm : sbp).map((f) => path.join(a, f)));
  } else files.push(a);
}

const SHELL = /Foundation|Wall|Roof|Ramp|Stair|Catwalk|Walkway|Pillar|Beam|Fence|Railing|Window|Door|Gate|Frame_|Sign|Light|Quarter|Corner|Barrier|Ladder/;
const name = (cls) => gd.items[cls]?.displayName ?? cls.replace(/^Desc_|_C$/g, '');
const add = (m, item, n) => { m[item] = (m[item] ?? 0) + n; };

const tot = { process: {}, shell: {} }, counts = {}, metres = {}, pieces = {};
let lines = 0; const unpriced = {}, perFile = {};
for (const f of files) {
  const mine = {};
  const cfg = f.replace(/\.sbp$/, '.sbpcfg');
  const bp = Parser.ParseBlueprintFiles('x', new Uint8Array(fs.readFileSync(f)).buffer, new Uint8Array(fs.readFileSync(cfg)).buffer);
  for (const o of bp.objects) {
    if (o.type !== 'SaveEntity') continue;
    const cls = o.typePath.split('.').pop();
    const cost = gd.buildings[cls]?.buildCost ?? []; if (!gd.buildings[cls]) unpriced[cls] = (unpriced[cls] ?? 0) + 1;
    const bucket = SHELL.test(cls) ? tot.shell : tot.process;
    counts[cls] = (counts[cls] ?? 0) + 1;
    const { multiplier: k, length, countPiece } = pieceCost(o, cls);
    if (length !== null) metres[cls] = (metres[cls] ?? 0) + length;
    if (countPiece) pieces[cls] = (pieces[cls] ?? 0) + 1;
    if (cls === 'Build_PowerLine_C') lines++;
    for (const g of cost) { add(bucket, g.itemClassName, g.amount * k); add(mine, g.itemClassName, g.amount * k); }
  }
  perFile[path.basename(f)] = mine;
}

const round = (m) => Object.fromEntries(Object.entries(m).map(([k, v]) => [name(k), Math.ceil(v)]).sort((a, b) => b[1] - a[1]));
const all = {}; for (const b of Object.values(tot)) for (const [k, v] of Object.entries(b)) add(all, k, v);
const res = {
  files: files.map((f) => path.basename(f)),
  total: round(all), process: round(tot.process), shell: round(tot.shell),
  perFile: Object.fromEntries(Object.entries(perFile).map(([f, m]) => [f, round(m)])),
  beltMetres: Object.fromEntries(Object.entries(metres).map(([k, v]) => [k.replace(/^Build_|_C$/g, ''), Math.round(v)])),
  pieces: Object.fromEntries(Object.entries(pieces).map(([k, v]) => [k.replace(/^Build_|_C$/g, ''), v])),
  powerLines: lines, unpriced: Object.fromEntries(Object.entries(unpriced).filter(([k]) => k !== 'Build_RailroadTrackIntegrated_C' && k !== 'FGDockingStationInfo')),
  machines: Object.fromEntries(Object.entries(counts).filter(([k]) => gd.buildings[k]?.powerConsumption > 0 && !/Conveyor|Pole|Light/.test(k)).map(([k, v]) => [gd.buildings[k].displayName, v])),
  note: 'Estimate: belts/lifts at buildCost per 2 m, pipes buildCost x round(L/4 m) per piece, rails buildCost x (1 + ceil((L-18)/12)) per piece, power lines 3 cable; fitted to game itemCosts (belts within about ±25%, pipes and rails within about 6%).',
};
if (outJson) fs.writeFileSync(outJson, JSON.stringify(res, null, 1));
const table = (m) => Object.entries(m).map(([k, v]) => `| ${k} | ${v} |`).join('\n');
const md = `# Construction bill of materials\n\nFrom ${res.files.join(', ')}. ${res.note}\n\n` +
  `## Total\n\n| Item | Qty |\n|---|---|\n${table(res.total)}\n\n## Process (machines, belts, lifts, power)\n\n| Item | Qty |\n|---|---|\n${table(res.process)}\n\n` +
  `## Shell (foundations, walls, roof, stairs, catwalks)\n\n| Item | Qty |\n|---|---|\n${table(res.shell)}\n\n## Machines\n\n| Machine | Count |\n|---|---|\n${table(res.machines)}\n`;
if (outMd) fs.writeFileSync(outMd, md);
if (!outJson && !outMd) console.log(md);
else console.log(JSON.stringify({ total: res.total, machines: res.machines }));
