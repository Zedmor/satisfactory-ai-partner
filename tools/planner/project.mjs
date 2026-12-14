// Project plan for a planned base (a base.py run): work packages, bill of materials, construction stages, and, with a
// save, the materials each stage needs against what is in storage. Planning as on a real project: every site, link and
// power line is a work package with its drawings, blueprints and materials; stages say what to build first and what each
// stage needs, so materials can be gathered stage by stage.
// Usage: node project.mjs <base-run-dir> [--save <file.sav>] [--terrain <viewer-run-dir>] [--out <dir>]   (writes <dir or run>/project.json, project.md)
// --terrain: the viewer run's approximate terrain; every site then shows how much the ground falls away under it and the
// foundations (8 x 8 x 4 m) that would fill it with the slab at the highest point. Optional: foundations need no support in
// the game, so the fill is only added to the materials with --solid-fill.
//
// Work packages: one per site (storage hub, outposts, power plant, production plants), one per link (belt, pipe, truck,
// train, drone), one power line from the power plant to every site that draws power.
// Materials: blueprints are costed with bom.mjs (the plant as assembled, or every tile); parts that are placed by hand
// (miners, water extractors) add their game build cost; links use the master plan's estimate; sites without blueprints
// (before tier 4) use the master plan's machine estimate. Power lines: one Power Pole Mk.1 and one Power Line per 90 m
// (estimate). Vehicles are not costed (the game data has no cost for them).
// Stages (construction order): 1 power and its fuel (the power plant, the outposts and storage that feed it), 2 raw
// material intake (the other outposts), then production plants, suppliers before the plants that use their output.
// A link is built with the later of its two ends.
// Checks: every material must be makeable with the run's unlock basis (<run>/unlocks.json, the save's purchases, when the run
// has one; else, with --save, the save's tier and MAM research; else the plan's tier); with --save, each stage's materials
// (running total) against the items in storage, with the base's net production of each.
import fs from 'node:fs';
import path from 'node:path';
import { spawnSync } from 'node:child_process';
import { fileURLToPath } from 'node:url';
import { GD_PATH, loadGameData, parseSave, analyze, tagBuildings } from './savelib.mjs';

const HERE = path.dirname(fileURLToPath(import.meta.url));
const PY = path.join(HERE, '.venv/bin/python');
const argv = process.argv.slice(2);
const opt = (k, d = null) => { const i = argv.indexOf(k); return i >= 0 ? argv[i + 1] : d; };
import {createHash} from 'node:crypto';
const run = argv[0];
if (!run || !fs.existsSync(path.join(run, 'masterplan.json'))) { console.error('usage: node project.mjs <base-run-dir> [--save <file.sav>] [--out <dir>]'); process.exit(2); }
const outDir = opt('--out', run);
fs.mkdirSync(outDir, { recursive: true });
const J = (...p) => { const f = path.join(run, ...p); return fs.existsSync(f) ? JSON.parse(fs.readFileSync(f, 'utf8')) : null; };
const rel = (f) => path.relative(run, f).split(path.sep).join('/');

const gd = loadGameData();
const G = gd.gameData;
const MP = J('masterplan.json'), SP = J('siteplan.json'), SUM = J('base-summary.json') || { sites: {}, gates: {} };
const LIB = J('library', 'library.json');   // library.mjs: every distinct blueprint of the base once, with its materials
const base = J('base-resolved.json') || J('base.json') || {};
const nameOf = (c) => G.items[c]?.displayName || G.resources?.[c]?.displayName || G.buildings[c]?.displayName || c.replace(/^(Desc_|BP_ItemDescriptor|Build_)|_C$/g, '');
const add = (to, from, k = 1) => { for (const [i, n] of Object.entries(from || {})) to[i] = (to[i] || 0) + n * k; return to; };
const costOf = (cls) => Object.fromEntries((G.buildings[cls]?.buildCost || []).map((c) => [nameOf(c.itemClassName), c.amount]));
const round = (o) => Object.fromEntries(Object.entries(o).filter(([, n]) => n > 0).sort((a, b) => b[1] - a[1]).map(([k, n]) => [k, Math.ceil(n - 1e-9)]));
const r1 = (v) => Math.round(v * 10) / 10;
// ground under a footprint (approximate terrain from the viewer run): foundations to level it
const TER = (() => {
  const d = opt('--terrain'); if (!d || !fs.existsSync(path.join(d, 'terrain.json'))) return null;
  const t = JSON.parse(fs.readFileSync(path.join(d, 'terrain.json'), 'utf8')), b = fs.readFileSync(path.join(d, t.file || 'terrain.bin'));
  return { ...t, h: new Float32Array(b.buffer, b.byteOffset, b.length / 4) };
})();
const groundAt = (x, y) => {
  const g = TER, fx = ((x - g.west) / (g.east - g.west)) * (g.nx - 1), fy = ((y - g.north) / (g.south - g.north)) * (g.ny - 1);
  const i = Math.max(0, Math.min(Math.floor(fx), g.nx - 2)), j = Math.max(0, Math.min(Math.floor(fy), g.ny - 2)), u = fx - i, v = fy - j, n = g.nx, h = g.h;
  return (h[j * n + i] * (1 - u) + h[j * n + i + 1] * u) * (1 - v) + (h[(j + 1) * n + i] * (1 - u) + h[(j + 1) * n + i + 1] * u) * v;
};
const fillOf = (fp) => {
  if (!TER || !fp) return null;
  const z = [];
  for (let x = fp.x0 + 4; x < fp.x1; x += 8) for (let y = fp.y0 + 4; y < fp.y1; y += 8) z.push(groundAt(x, y));
  if (!z.length) return null;
  const top = Math.max(...z), n = z.reduce((a, h) => a + Math.ceil(Math.max(0, top - h - 0.5) / 4), 0);
  return { foundations: n, groundRangeM: r1(top - Math.min(...z)) };
};

// --- work packages: sites ---
const dirOf = (s) => path.join(run, s.kind === 'production' ? 'production' : 'facilities', s.id);
const files = (d, sub, re) => (fs.existsSync(path.join(d, sub)) ? fs.readdirSync(path.join(d, sub)).filter((f) => re.test(f)).sort().map((f) => rel(path.join(d, sub, f))) : []);
const bomOf = (args) => {   // bom.mjs on a blueprint folder (the assembled plant, else every tile) or on the given .sbp files (perFile)
  const tmp = path.join(outDir, `.bom-${process.pid}-${Math.random().toString(36).slice(2, 8)}.json`);
  const r = spawnSync('node', [path.join(HERE, 'bom.mjs'), GD_PATH, ...args, '--out', tmp], { encoding: 'utf8' });
  if (r.status !== 0 || !fs.existsSync(tmp)) return null;
  const b = JSON.parse(fs.readFileSync(tmp, 'utf8')); fs.rmSync(tmp); return b;
};
const mk = (t) => String(t || 'Mk1').replace(/^Mk/, '');
const BELT_C = (t) => `Build_ConveyorBeltMk${mk(t)}_C`, LIFT_C = (t) => `Build_ConveyorLiftMk${mk(t)}_C`, PIPE_C = (t) => (mk(t) === '2' ? 'Build_PipelineMK2_C' : 'Build_Pipeline_C');
const dist3 = (a, b) => Math.hypot(b[0] - a[0], b[1] - a[1], (b[2] ?? 0) - (a[2] ?? 0));
// hand-routed runs: the terrain belts and pipes to the hand-placed miners and extractors, their pumps, poles and lines. They are
// in no blueprint; priced with the bom.mjs rules (belts per 2 m, lifts per 2 m of height, pipes per piece of up to 4 m, 3 Cable a line),
// at their as-built route when tile-bp gives one (manifest.json asBuilt: the blueprints come out as the N-S mirror of the drawings,
// the hand-placed ends stay on their world features), else as drawn.
function handRoutedBom(lay, built) {
  const hr = lay?.facility?.handRouted;
  if (!hr) return null;
  const byId = (k) => new Map((lay.floors || []).flatMap((f) => f[k] || []).map((x) => [x.id, x]));
  const B = byId('belts'), PP = byId('pipes'), N = byId('fluidNodes'), bom = {}, runs = [];
  const asb = new Map((built?.handRouted || []).map((x) => [x.id, x]));
  const ptsOf = (id, x) => asb.get(id)?.points || x.points;
  const drawn = (id) => (asb.has(id) ? { asBuilt: true, drawnM: asb.get(id).drawnM } : {});
  for (const id of hr.belts || []) {
    const b = B.get(id);
    if (!b?.points) continue;
    const P = ptsOf(id, b);
    let belt = 0, lift = 0;
    for (let i = 1; i < P.length; i++) {
      const a = P[i - 1], c = P[i], h = Math.hypot(c[0] - a[0], c[1] - a[1]), v = Math.abs((c[2] ?? 0) - (a[2] ?? 0));
      if (h < 0.05) lift += v; else belt += Math.hypot(h, v);
    }
    add(bom, costOf(BELT_C(b.tier)), belt / 2); add(bom, costOf(LIFT_C(b.tier)), lift / 2);
    runs.push({ id, kind: 'belt', tier: b.tier || 'Mk1', item: b.item, beltM: r1(belt), liftM: r1(lift), ...drawn(id) });
  }
  for (const id of hr.pipes || []) {
    const p = PP.get(id);
    if (!p?.points) continue;
    const P = ptsOf(id, p);
    let L = 0, n = 0;
    for (let i = 1; i < P.length; i++) { const l = dist3(P[i - 1], P[i]); L += l; n += Math.max(1, Math.round(l / 4)); }
    add(bom, costOf(PIPE_C(p.tier)), n);
    runs.push({ id, kind: 'pipe', tier: p.tier || 'Mk1', item: p.fluid, lengthM: r1(L), pieces: n, ...drawn(id) });
  }
  for (const x of hr.fluidNodes || []) {
    const n = N.get(typeof x === 'string' ? x : x.id), cls = n?.class || (n?.kind === 'pump' ? (mk(n.tier) === '2' ? 'Build_PipelinePumpMk2_C' : 'Build_PipelinePump_C') : null);
    if (cls) { add(bom, costOf(cls)); runs.push({ id: n.id, kind: n.kind, class: cls }); }
  }
  add(bom, costOf('Build_PowerPoleMk1_C'), (hr.poles || []).length);
  add(bom, { [nameOf('Desc_Cable_C')]: 3 }, (hr.powerLines || []).length);
  return { bom, runs, poles: (hr.poles || []).length, lines: (hr.powerLines || []).length };
}
const asBuiltTxt = (r) => (r.asBuilt && Math.abs((r.lengthM ?? r1(r.beltM + r.liftM)) - r.drawnM) > 0.05 ? ` as built (drawn ${r.drawnM} m)` : '');
const runTxt = (r) => (r.kind === 'pipe' ? `${r.id} ${r.lengthM} m pipe ${r.tier}${asBuiltTxt(r)}` : r.kind === 'belt' ? `${r.id} ${r1(r.beltM + r.liftM)} m belt ${r.tier}${asBuiltTxt(r)}` : `${r.id} ${nameOf(r.class)}`);
const manifestOf = (d) => { const f = path.join(d, 'bp', 'manifest.json'); return fs.existsSync(f) ? JSON.parse(fs.readFileSync(f, 'utf8')) : null; };
function siteBom(s, lay) {
  const d = dirOf(s), bp = path.join(d, 'bp');
  const field = s.water?.field;
  const hand = (lay?.facility?.handPlaced || []).filter(h => !field || !lay.facility.handRouted.fluidNodes.includes(h.tag)).map((h) => ({ ...h, name: nameOf(h.class) }));
  // Installed water packages include both pumps and their supports. Count the extractor separately.
  let hr = handRoutedBom(lay, manifestOf(d)?.asBuilt);
  if (field) {
    if (hr.runs.some(r => r.kind === 'belt') || lay.facility.handRouted.pipes.length !== 1) throw Error('Expected only one water main');
    hr = {bom:Object.fromEntries(Object.entries(field.cost).map(([k,v]) => [nameOf(k),v])),
      runs:[{id:lay.facility.water.trunk, kind:'pipe', lengthM:s.water.mainM, tier:s.water.pipe},
            ...lay.facility.water.pumpIds.map(id=>({id,kind:'pump',class:s.water.pumpClass}))],
      poles:field.poles.length,lines:field.cables.length};
  }
  const byHand = `${hand.length ? ` + ${hand.length} placed by hand (${hand.map((h) => h.tag).join(', ')})` : ''}` +
    `${hr && (hr.runs.length || hr.poles) ? ` + hand-routed: ${[...hr.runs.map(runTxt), hr.poles ? `${hr.poles} pole${hr.poles > 1 ? 's' : ''} and ${hr.lines} line${hr.lines > 1 ? 's' : ''}` : ''].filter(Boolean).join(', ')}` : ''}`;
  if (fs.existsSync(bp) && fs.readdirSync(bp).some((f) => f.endsWith('.sbp'))) {
    const b = bomOf([bp]);
    if (b) {
      const bom = { ...b.total };
      for (const h of hand) add(bom, costOf(h.class));
      if (hr) add(bom, hr.bom);
      const sw = lay?.facility?.site?.cost || [];   // a hub module's site works: aprons and roads, the siding, outside belts
      for (const c of sw) add(bom, costOf(c.class), c.n);
      return { bom, source: `blueprints (bom.mjs, ${b.files.length} file${b.files.length > 1 ? 's' : ''})${byHand}${sw.length ? ` + site works (${sw.map((c) => c.what).join('; ')})` : ''}`, hand, hr };
    }
  }
  return { bom: { ...(MP.bom?.bySite?.[s.id] || {}) }, source: 'master plan estimate (machines only: no blueprints)', hand, hr };
}
// A process block is built in two parts. Part 1: the pad and the first cells (the tiles from the intake end up to the last cell
// that only needs the block's own intake: the miner on its node, the water extractor) with that intake. Part 2, once the
// feeders run: the remaining cells, the docks and the joins between tiles (bridges and lines across the cuts). Each tile
// blueprint is costed on its own (bom.mjs per file); part 2 is the site's whole bill (the assembled plant and the intake)
// minus part 1, so the two parts add up to the work package.
function blockParts(s, lay, d, hand, hr, siteTotal) {
  if (lay?.meta?.facility?.kind !== 'block' || !lay.facility?.block || !lay.tiles?.length) return null;
  const bp = path.join(d, 'bp'), mf = path.join(bp, 'manifest.json');
  const man = fs.existsSync(mf) ? JSON.parse(fs.readFileSync(mf, 'utf8')) : null;
  const fileOf = new Map((man?.tiles || []).map((t) => [t.id, t.files?.sbp]));
  const tfiles = [...fileOf.values()].filter((f) => f && fs.existsSync(path.join(bp, f))).map((f) => path.join(bp, f));
  if (!tfiles.length) return null;
  const tb = bomOf(tfiles), asm = bomOf([bp]);
  if (!tb || !asm) return null;
  const F = lay.facility, BK = F.block;
  const local = new Set((F.ports || []).filter((p) => p.dir === 'in' && (p.via === 'node' || p.via === 'water')).map((p) => p.item));
  const first = new Set();
  for (let again = true; again;) {
    again = false;
    for (const st of lay.steps || []) {
      if (first.has(st.item) || !(st.inputs || []).every((i) => local.has(i.item))) continue;
      first.add(st.item); again = true;
      for (const o of [...(st.products || []), ...(st.byproducts || [])]) local.add(o.item);
    }
  }
  const cellOf = new Map((BK.cells || []).flatMap((c) => (c.machines || []).map((m) => [m, c])));
  const order = BK.intakeEnd === 'west' ? (t) => t.x0 : (t) => -t.x1;   // tiles from the intake end
  const tiles = [...lay.tiles].sort((a, b) => order(a) - order(b));
  let last = -1;
  tiles.forEach((t, i) => { if ((t.machines || []).some((m) => first.has(cellOf.get(m.tag)?.step))) last = i; });
  if (last < 0 || last === tiles.length - 1) return null;
  const pw = (ts) => ts.reduce((a, t) => a + (t.machines || []).reduce((b, m) => b + (m.powerMW || 0), 0), 0);
  const siteMW = MP.power?.demandMW?.[s.id] || s.powerMW || 0, intakeMW = Math.max(0, siteMW - pw(lay.tiles));
  const sum = (ts) => ts.reduce((a, t) => add(a, tb.perFile[fileOf.get(t.id)] || {}), {});
  const intake = {};
  for (const h of hand) add(intake, costOf(h.class));
  if (hr) add(intake, hr.bom);
  const t1 = tiles.slice(0, last + 1), t2 = tiles.slice(last + 1);
  const stepsOn = (ts) => [...new Set(ts.flatMap((t) => (t.machines || []).map((m) => cellOf.get(m.tag)?.step).filter(Boolean)))];
  const tagsOn = (ts) => ts.flatMap((t) => (t.machines || []).map((m) => m.tag));
  const docksOn = (ts) => ts.flatMap((t) => (t.machines || []).filter((m) => /Storage|Container/.test(m.class)).map((m) => m.tag));
  const fills = (F.docks?.input || []).filter((k) => k.stock > 0).map((k) => ({ kind: 'fill', site: s.id, tag: k.tag, item: k.item, amount: k.stock, container: nameOf(k.class),
    text: `fill ${k.stock} ${k.item} into the input container ${k.tag}`, note: k.note || null }));
  // steps: every step with a machine on the part's tiles; runs: those that run with the local intake alone (part 1), waits: the
  // others, which run once the feeders arrive
  const mkPart = (n, ts, bom, mw, what) => ({ part: n, id: `${s.id}.${n}`, tiles: ts.map((t) => t.id), machines: tagsOn(ts), steps: stepsOn(ts),
    ...(n === 1 ? { runs: stepsOn(ts).filter((x) => first.has(x)), waits: stepsOn(ts).filter((x) => !first.has(x)) } : {}), docks: docksOn(ts),
    bom: round(bom), powerMW: r1(mw), what, tasks: fills.filter((f) => docksOn(ts).includes(f.tag)) });
  const hands = [...hand.map((h) => h.tag), ...(hr?.runs || []).map((r) => r.id)];
  const p1 = round(add(sum(t1), intake)), whole = round(siteTotal || add({ ...asm.total }, intake)), rest = {};
  for (const [i, n] of Object.entries(whole)) if (n - (p1[i] || 0) > 0) rest[i] = n - (p1[i] || 0);
  return { first: [...first], parts: [
    mkPart(1, t1, p1, intakeMW + pw(t1), `pad and first cells (${t1.map((t) => t.id).join(', ')}: ${stepsOn(t1).join(', ')})${hands.length ? `, local intake (${hands.join(', ')})` : ''}`),
    mkPart(2, t2, rest, pw(t2), `remaining cells and docks (${t2.map((t) => t.id).join(', ')}: ${stepsOn(t2).join(', ')}${docksOn(t2).length ? `; docks ${docksOn(t2).join(', ')}` : ''}), joins between tiles`),
  ] };
}
const sp = new Map((SP?.sites || []).map((x) => [x.id, x]));
const packages = [];
for (const s of MP.sites) {
  if (s.kind === 'source' || s.kind === 'station') continue;   // planned in another run or already built: only their links are built here
  if (s.installedMiner) {
    const m=s.installedMiner, n=s.nodes[0], [w,l,h]=m.size;
    packages.push({ id:s.id,kind:'site',type:s.kind,facilityKind:s.kind,title:s.id+' · '+n.item+' mine',
      what:'Installed '+n.miner+' · target '+n.rate+'/min', at:[s.x,s.y,s.z], size:Math.abs(m.yaw)===90?[l,w,h]:[w,l,h], installedMiner:m,
      footprint:sp.get(s.id), machines:1,powerMW:n.powerMW, facts:{nodes:[{...n,at:[n.x,n.y,n.z]}],out:s.items},
      bom:round(MP.bom.bySite[s.id]),bomSource:s.note,handPlaced:[],tasks:[],tiles:0,blueprints:[],gates:{},
      files:{layout:null,drawings:files(run,'site-cad',s.id==='OP-02-Co'?/^P1-coal\.png$/:/^P1-quartz\.png$/),dxf:files(run,'site-cad',s.id==='OP-02-Co'?/^P1-coal\.dxf$/:/^P1-quartz\.dxf$/),blueprints:[]} });
    continue;
  }
  const d = dirOf(s), lay = fs.existsSync(path.join(d, 'layout.json')) ? JSON.parse(fs.readFileSync(path.join(d, 'layout.json'), 'utf8')) : null;
  const { bom, source, hand, hr } = siteBom(s, lay);
  const lightingFile=path.join(run,'commission','lit.json');
  const issued=fs.existsSync(lightingFile)?JSON.parse(fs.readFileSync(lightingFile,'utf8')):null;
  const lighting=issued?.fieldLighting;
  if(lighting?.site===s.id){
    const grid=MP.power, count=issued.branches.reduce((n,b)=>n+b.length-1,0);
    if(grid.source!=='grid'||grid.demandMW[s.id]!==grid.totalDemandMW||
       lighting.mw!==2*count||lighting.cable!==3*count||issued.cost.Desc_Cable_C!==bom.Cable+lighting.cable||
       !fs.existsSync(path.join(run,issued.bp+'.sbp')))throw Error('Check the lighting issue for '+s.id);
    bom.Cable+=lighting.cable;
    s.fieldLighting=lighting;
    grid.totalDemandMW=grid.demandMW[s.id]=s.powerMW=r1(grid.totalDemandMW+lighting.mw);
    grid.withSwitchedMW=r1(grid.withSwitchedMW+lighting.mw);
    grid.requiredMW=Math.ceil(grid.totalDemandMW*(1+lighting.margin)*10)/10;
    grid.overloadMW=Math.max(0,grid.requiredMW-grid.supplyMW);
    grid.marginPct=r1(100*(grid.supplyMW/grid.totalDemandMW-1));
    if(grid.overloadMW>0)throw Error('Lighting exceeds reserved power');
  }
  const bk = blockParts(s, lay, d, hand, hr, bom);
  const g = SUM.sites?.[s.id] || {};
  const foot = sp.get(s.id);
  const framePath = path.join(d,'frame.json');
  if (!s.support && fs.existsSync(framePath)) {
    const f = JSON.parse(fs.readFileSync(framePath,'utf8'));
    if (f.tiles?.length && f.bounds) {
      if (f.id !== s.id || !foot || ['x0','x1','y0','y1','z'].some(k=>foot[k]!==f.bounds[k]))
        throw Error('Re-survey the support frame for '+s.id);
      const total = {};
      for(const tile of f.tiles) {
        if (!/^[\w-]+$/.test(tile.name) || !['sbp','sbpcfg'].every(ext=>fs.existsSync(path.join(d,'structure',tile.name+'.'+ext))))
          throw Error('Missing support stamp '+tile.name);
        add(total,tile.cost);
      }
      if (new Set(f.tiles.map(t=>t.name)).size!==f.tiles.length || Object.keys({...total,...f.cost}).some(k=>f.cost[k]!==total[k]))
        throw Error('Frame material mismatch '+s.id);
      s.support={name:f.name,pads:f.pads.length,members:f.members.length,placements:f.tiles.length,
        bom:Object.fromEntries(Object.entries(total).map(([k,n])=>[nameOf(k),n]))};
      const receipt = path.join(run,'commission','frames-verified.json');
      if (opt('--save') && fs.existsSync(receipt)) {
        const r = JSON.parse(fs.readFileSync(receipt,'utf8'));
        const digest = file=>createHash('sha256').update(fs.readFileSync(file)).digest('hex');
        if (r.site===s.id && r.saveHash===digest(opt('--save')) && r.frameHash===digest(framePath)
            && r.parts===f.pads.length+f.members.length && JSON.stringify(r.cost)===JSON.stringify(f.cost))
          s.support.installed = true;
      }
    }
  }
  const fill = s.support ? null : fillOf(foot);
  if (s.support?.bom && !s.support.installed) {
    add(bom,s.support.bom);
    if (bk) add(bk.parts[0].bom,s.support.bom);
  }
  if (fill?.foundations && argv.includes('--solid-fill')) add(bom, costOf('Build_Foundation_8x4_01_C'), fill.foundations);
  const facts = s.kind === 'storage' ? { bays: (lay?.facility?.storage || []).map((b) => ({ tag: b.tag, item: b.item, containers: b.containers, capacity: b.capacityItems, inRate: b.inRate, outRate: b.outRate, bufferMin: b.bufferMin })) }
    : s.kind === 'outpost' ? { nodes: (s.nodes || []).map((n) => ({ item: n.item, purity: n.purity, miner: n.miner, rate: n.rate, at: [n.x, n.y, n.z] })), out: s.items }
    : s.kind === 'power' ? { generator: nameOf(s.generator), count: s.count, fuel: s.fuel, fuelPerMin: s.fuelPerMin, producedMW: s.producedMW, water: s.water }
    : s.kind === 'yard' ? { for: s.for, standard: s.standard, modules: s.modules, containers: s.containers, windowMin: s.windowMin, build: s.build, inputs: s.inputs, ships: s.ships, receives: s.receives, via: s.via }
    : { item: s.item, rate: s.rate, inputs: s.inputs, buy: s.buy, powerMW: s.powerMW,
      ...(s.outputs ? { outputs: s.outputs } : {}), ...(s.delivers ? { delivers: s.delivers } : {}), ...(s.overflow ? { overflow: s.overflow } : {}),
      ...(s.external ? { external: s.external } : {}), ...(s.nodes ? { nodes: s.nodes.map((n) => ({ id: n.id, item: n.item, purity: n.purity, miner: n.miner, clock: n.clock, rate: n.rate, at: [n.x, n.y, n.z] })) } : {}),
      ...(s.water ? { water: s.water } : {}) };
  const what = s.kind === 'storage' ? `central storage: ${Object.keys(s.items || {}).length} items, ${(lay?.facility?.storage || []).length} bays`
    : s.kind === 'outpost' ? `raw material intake: ${Object.entries(s.items || {}).map(([i, r]) => `${i} ${r}/min`).join(', ')}`
    : s.kind === 'power' ? `power: ${s.count} x ${nameOf(s.generator)}, ${s.producedMW} MW (${s.fuel} ${s.fuelPerMin}/min, water ${s.water?.perMin || 0} m3/min)`
    : s.kind === 'yard' ? `yard for ${s.for || s.id}: ${s.modules} x ${s.standard} (${s.containers.count} containers)${s.via ? ` by ${s.via.join('/')}` : ''}; stocks ${Object.values(s.build || {}).reduce((a, v) => a + v, 0).toLocaleString('en-US')} items of building materials`
    : Object.keys(s.delivers || {}).length > 1
      ? Object.entries(s.delivers).map(([name,rate]) => `${name} ${rate}/min`).join(' + ')
      : `production: ${s.item} ${s.rate}/min`;
  packages.push({
    id: s.id, kind: 'site', type: s.kind, facilityKind: lay?.meta?.facility?.kind || null, title: lay?.meta?.title || `${s.id}: ${what}`, what, at: [s.x, s.y, s.z],
    ...(lay?.meta?.facility?.kind === 'block' && lay.floors ? {equipment: Object.fromEntries(['process','storage'].map(role =>
      [role, lay.floors.reduce((n,f) => n + f.machines.filter(m => m.role === role).length, 0)]))} : {}),
    footprint: foot ? { x0: foot.x0, x1: foot.x1, y0: foot.y0, y1: foot.y1, z: foot.z } : null,
    size: g.size || (lay ? [lay.building.length, lay.building.width, lay.building.height] : null), machines: g.machines ?? lay?.floors?.reduce((a, f) => a + f.machines.length, 0) ?? s.machines,
    powerMW: s.kind === 'power' ? -s.producedMW : MP.power?.demandMW?.[s.id] || s.powerMW || 0, facts, bom: round(bom), fill,
    ...(s.support ? {support:s.support} : {}),
    ...(s.fieldLighting ? {fieldLighting:s.fieldLighting} : {}),
    bomSource: source + (s.support?.installed ? ' · '+s.support.name+' installed and excluded' : s.support ? ' + '+s.support.name : '') + (fill?.foundations && argv.includes('--solid-fill') ? ` + ground fill: ${fill.foundations} foundations 8x4 (ground ${fill.groundRangeM} m from high to low, approximate terrain)` : ''),
    drawMW: Object.entries(MP.power?.demandMW || {}).filter(([k]) => k.startsWith(`${s.id} (`)).reduce((a, [, v]) => a + v, 0),   // e.g. a power plant's water extractors
    handPlaced: hand.map((h) => ({ tag: h.tag, name: h.name, reason: h.reason })),
    ...(lay?.facility?.fieldYaw ? {fieldYaw:lay.facility.fieldYaw} : {}),
    ...(manifestOf(d)?.asBuilt ? { asBuilt: { mirror: manifestOf(d).asBuilt.mirror, note: lay?.facility?.fieldYaw
        ? 'Apply the local Y mirror before rotating the assembled blueprint by '+lay.facility.fieldYaw+'° in the game. Check the field locations of the tiles.'
        : manifestOf(d).asBuilt.note } } : {}),
    ...(hr?.runs.length || hr?.poles ? { handRouted: { runs: hr.runs, poles: hr.poles, lines: hr.lines, bom: round(hr.bom) } } : {}),
    ...(bk ? { parts: bk.parts, firstCells: bk.first } : {}),
    // supplies and products of the site: every output and external input, with the first fill of each input container
    // (a block's input and output docks; a hub's facility.docks holds its stations and belt intakes instead)
    ...(Array.isArray(lay?.facility?.docks?.input) || Array.isArray(lay?.facility?.docks?.output) ? { docks: {
      input: (lay.facility.docks.input || []).map((k) => ({ tag: k.tag, item: k.item, kind: k.kind, ratePerMin: k.outRate, stock: k.stock || 0, note: k.note || null })),
      output: (lay.facility.docks.output || []).map((k) => ({ tag: k.tag, item: k.item, kind: k.kind, ratePerMin: k.inRate, bufferMin: k.bufferMin })) } } : {}),
    tasks: bk ? bk.parts.flatMap((q) => q.tasks) : (Array.isArray(lay?.facility?.docks?.input) ? lay.facility.docks.input : []).filter((k) => k.stock > 0).map((k) => ({ kind: 'fill', site: s.id, tag: k.tag, item: k.item, amount: k.stock,
      container: nameOf(k.class), text: `fill ${k.stock} ${k.item} into the input container ${k.tag}`, note: k.note || null })),
    files: {
      layout: lay ? rel(path.join(d, 'layout.json')) : null,
      drawings: [...(s.water?.field ? files(run,'site-cad',/^P1-.*\.png$/) : []), ...files(d, 'cad', /\.(png|svg)$/)],
      dxf: [...(s.water?.field ? files(run,'site-cad',/^P1-.*\.dxf$/) : []), ...files(d, 'cad', /\.dxf$/)],
      review: files(d, 'cad', /^review\.html$/)[0] || null, model: files(d, 'cad', /^model\.obj$/)[0] || null,
      blueprints: [...files(d, 'bp', /\.sbp$/),...(s.support?.placements ? files(d,'structure',/\.sbp$/) : [])], manifest: files(d, 'bp', /^manifest\.json$/)[0] || null,
    },
    tiles: (g.tiles ?? lay?.tiles?.length ?? 0) + (s.support?.installed ? 0 : s.support?.placements || 0),
    blueprints: LIB?.perSite?.[s.id] || [],   // [{id, name, count, tiles}] from the base library
    gates: Object.fromEntries(['G1', 'G2', 'G3', 'G4'].filter((k) => g[k]).map((k) => [k, { pass: g[k].pass, failed: g[k].failed, warnings: g[k].warnings }])),
  });
}
// --- links ---
const reserved = MP.links.filter((l) => l.future);   // rail corridors to future stations: planned, not built in this project
for (const l of MP.links) {
  if (l.future) continue;
  const pl = l.mode === 'power';   // a power line of the master plan (grid power: from the tie-in, and along the feeders)
  packages.push({ id: l.id, kind: 'link', type: l.mode, from: l.from, to: l.to,
    title: pl ? `${l.id}: power line ${l.from === 'GRID' ? 'grid tie-in' : l.from} → ${l.to}` : `${l.id}: ${l.from} → ${l.to} by ${l.mode}`,
    what: pl ? `power ${r1(l.carriesMW || 0)} MW${l.along ? ` along ${l.along}` : ''}` : l.mode === 'rail' ? `trunk segment: ${l.tracks === 2 ? 'double' : 'single'} track ${l.lengthM} m, ${l.signals || 0} block signals`
      : `${l.mode} ${l.items.map((i) => `${i.item} ${i.rate}/min`).join(', ')}${l.via ? ` (on the trunk: ${l.via.join(', ')})` : ''}`,
    items: l.items, lengthM: l.lengthM, tier: l.tier || null, units: l.units,
    utilisation: l.utilisation, trip: l.trip || null, powerMW: l.powerMW || 0, bom: round(MP.bom?.byLink?.[l.id] || {}),
    ends: l.points ? [l.points[0], l.points[l.points.length - 1]] : null, points: l.points || null, ...(l.along ? { along: l.along } : {}),
    ...(l.fieldRoute ? { fieldRoute: true, deckCenters: l.deckCenters, feeder: l.feeder } : {}),
    ...(l.conveyor ? {conveyor:l.conveyor, files:{
      drawings:files(run,'site-cad',l.conveyor==='HUB-P1-Quartz'?/^P1-quartz\.png$/:l.conveyor==='HUB-P1-Coal'?/^P1-coal\.png$/:/^P1-bauxite\.png$/),
      dxf:files(run,'site-cad',l.conveyor==='HUB-P1-Quartz'?/^P1-quartz\.dxf$/:l.conveyor==='HUB-P1-Coal'?/^P1-coal\.dxf$/:/^P1-bauxite\.dxf$/)}} : {}),
    ...(l.ground ? { ground: l.ground, route: l.route } : {}), ...(l.existing ? { existing: true } : {}), ...(l.future ? { future: true } : {}),
    ...(l.crossings?.length ? { crossings: l.crossings } : {}), ...(l.road ? { road: l.road } : {}),
    ...(l.collector ? { collector: { head: l.collector.head, points: l.collector.points, lengthM: l.collector.lengthM, mergers: l.collector.mergers, note: l.collector.note,
      docks: l.collector.docks.map((d) => ({ at: d.at, items: d.items, tag: d.tag, kind: d.kind, adds: d.adds, loadAfter: d.loadAfter })) } } : {}),
    bomSource: l.fieldRoute ? l.note : pl ? `master plan estimate: ${l.spans} pole${l.spans > 1 ? 's' : ''} and lines, one per 90 m` : 'master plan estimate' + (l.collector ? ` (with the collector line inside ${l.from}: ${Math.round(l.collector.lengthM)} m of belt past ${l.collector.mergers} docks, a merger at each)` : '') + (/(truck|train|drone)/.test(l.mode) ? ` (stations${l.road ? `, the road: ${l.road.foundations} foundations, ${l.road.widthM} m wide` : ''}; vehicles not costed)` : ''),
    handBuilt: l.fieldRoute ? l.note : pl ? 'strung by hand' : l.existing ? 'already built (the save)' : l.ground ? 'built by hand along the planned route (route.py, approximate terrain)' : 'routed by hand across the terrain' });
}
// Transfer equipment is costed once here. The L2 civil works have their own bill.
const freight=J('l2-freight.json');
if(freight){
  const bill={},points=freight.tracks[0];
  for(const route of freight.routes)for(const [item,n] of Object.entries(route.cost))add(bill,{[nameOf(item)]:n});
  const lengthM=r1(points.slice(1).reduce((total,b,i)=>total+Math.hypot(...b.map((x,j)=>x-points[i][j])),0));
  const note='Installed freight conveyors and supports. Rail, stations and rolling stock charged separately to L2. Second track is reserved.';
  packages.push({id:'P1-L2',kind:'link',type:'rail',from:'HM-1',to:'F-P1',title:'L2 · Hamburg and Aluminum Works',
    what:'Car 1 · copper to P1. Car 2 · casings and sheets to HM-1. Design rates below.',
    items:[{item:'Copper Ingot',rate:10},{item:'Aluminum Casing',rate:60},{item:'Alclad Aluminum Sheet',rate:30}],
    lengthM,points,ends:[points[0],points.at(-1)],existing:true,fieldRoute:true,freight:true,powerMW:0,bom:round(bill),bomSource:note,handBuilt:note,
    files:{drawings:files(run,'site-cad',/^P1-freight\.png$/),dxf:files(run,'site-cad',/^P1-freight\.dxf$/)}});
}
// --- power lines: power plant -> every site that draws power ---
const plants = MP.sites.filter((s) => s.kind === 'power');
for (const s of MP.sites.filter((x) => x.kind !== 'power' && (MP.power?.demandMW?.[x.id] || x.powerMW))) {
  const pp = plants.map((p) => [p, Math.hypot(p.x - s.x, p.y - s.y)]).sort((a, b) => a[1] - b[1])[0];
  if (!pp) continue;
  const spans = Math.max(1, Math.ceil(pp[1] / 90));
  packages.push({ id: `PL-${s.id}`, kind: 'link', type: 'power', from: pp[0].id, to: s.id, title: `PL-${s.id}: power line ${pp[0].id} → ${s.id}`,
    what: `power ${r1(MP.power.demandMW[s.id] || s.powerMW)} MW`, lengthM: Math.round(pp[1]), powerMW: 0,
    bom: round(add(add({}, costOf('Build_PowerPoleMk1_C'), spans), costOf('Build_PowerLine_C'), spans)), bomSource: `estimate: ${spans} pole${spans > 1 ? 's' : ''} and lines, one per 90 m`,
    handBuilt: 'strung by hand' });
}
const pkg = new Map(packages.map((p) => [p.id, p]));

// --- stages ---
const site = new Map(MP.sites.map((s) => [s.id, s]));
const fuelItems = new Set(plants.map((p) => p.fuel));
const feedsPower = new Set();   // sites whose links carry fuel towards a power plant (the hub, fuel outposts)
for (const l of MP.links) if (site.get(l.to)?.kind === 'power') feedsPower.add(l.from);
for (const l of MP.links) if (feedsPower.has(l.to) && l.items.some((i) => fuelItems.has(i.item))) feedsPower.add(l.from);
const made = new Map(MP.sites.filter((s) => s.kind === 'production').map((s) => [s.item, s.id]));
const depth = new Map();
const depthOf = (id, seen = new Set()) => {
  if (depth.has(id)) return depth.get(id);
  if (seen.has(id)) return 1;
  seen.add(id);
  const s = site.get(id), sup = (s.buy || []).concat(Object.keys(s.inputs || {})).map((i) => made.get(i)).filter((x) => x && x !== id);
  const d = 1 + Math.max(0, ...sup.map((x) => depthOf(x, seen)));
  depth.set(id, d); return d;
};
const stageKey = (s) => (s.kind === 'power' || feedsPower.has(s.id) ? 1 : ['outpost', 'storage', 'yard', 'source', 'station'].includes(s.kind) ? 2 : 2 + depthOf(s.id));
const sKey = new Map(MP.sites.map((s) => [s.id, stageKey(s)]));
// Work units: a package, or a part of a process block. With process blocks (grid power, a block at its own nodes) the stages
// follow the build dependencies: 1 the power line from the grid tie-in, the pad, the local intake and the first cells;
// 2 the outposts and their feeders (with the power line along them); 3 the remaining cells and the docks; then any other plant.
const blockIds = new Set(packages.filter((p) => p.parts).map((p) => p.id));
const blockMode = blockIds.size > 0;
const units = packages.flatMap((p) => (p.parts ? p.parts.map((q) => ({ ...q, kind: 'part', type: p.type, pkg: p, site: p.id }))
  : [{ id: p.id, kind: p.kind, type: p.type, pkg: p, site: p.kind === 'site' ? p.id : null, bom: p.bom, powerMW: p.powerMW, drawMW: p.drawMW, what: p.what, tasks: p.tasks || [] }]));
const keyB = (id) => (id === 'GRID' ? 1 : blockIds.has(id) ? 2 : site.get(id)?.kind === 'production' ? 2 + depthOf(id) : sKey.get(id) ?? 1);
for (const u of units) {
  if (!blockMode) u._k = u.kind === 'link' ? Math.max(sKey.get(u.pkg.from) ?? 1, sKey.get(u.pkg.to) ?? 1) : sKey.get(u.id);
  else if (u.kind === 'part') u._k = u.part === 1 ? 1 : 3;
  else if (u.kind === 'link') u._k = u.pkg.from === 'GRID' ? 1 : Math.max(keyB(u.pkg.from), keyB(u.pkg.to));
  else u._k = keyB(u.id);
}
const keys = [...new Set(units.map((u) => u._k))].sort((a, b) => a - b);
const stages = [], cum = {};
const outputNames = (u) => Object.keys(u.pkg.facts?.delivers || {}).length > 1
  ? Object.keys(u.pkg.facts.delivers).join(' + ') : site.get(u.site).item;
let supply = MP.power?.source === 'grid' ? MP.power.spareMW : 0, demand = 0;   // grid power: the spare capacity at the tie-in
const deliversOf = (u) => {
  const p = u.pkg;
  if (u.kind === 'site' && p.type === 'production' && Object.keys(p.facts.delivers || {}).length > 1)
    return Object.entries(p.facts.delivers).map(([item, rate]) => `${item} ${rate}/min`).join(', ');
  if (u.kind === 'part') return `${u.site} part ${u.part}: ${(u.runs || u.steps).join(', ')}${u.waits?.length ? ` (${u.waits.join(', ')} built; they run once the feeders arrive)` : ''}` +
    `${u.docks.length ? ` (docks ${u.docks.join(', ')})` : ''}`;
  return p.type === 'power' ? `${-p.powerMW} MW` : p.type === 'outpost' ? p.what.replace(/^raw material intake: /, '') : p.type === 'production' ? `${p.facts.item} ${p.facts.rate}/min` : p.type === 'yard' ? p.what : `storage ${p.facts.bays?.length ?? 0} bays`;
};
for (const [n, k] of keys.entries()) {
  const us = units.filter((u) => u._k === k);
  const ss = us.filter((u) => u.kind === 'site' || u.kind === 'part');
  const title = blockMode ? (k === 1 ? 'Power line, pad, local intake and first cells' : k === 2 ? 'Outposts and feeders' : k === 3 ? 'Remaining cells and docks'
      : `Production: ${ss.map((u) => site.get(u.site).item).join(', ')}`)
    : k === 1 ? (plants.length ? 'Power and its fuel' : 'Storage and intake') : k === 2 ? (MP.sites.some((x) => x.kind === 'yard') ? 'Logistics: hub, yards and transport' : 'Raw material intake and storage')
    : `Production: ${ss.map(outputNames).join(', ')}`;
  const bom = round(us.reduce((a, u) => add(a, u.bom), {}));
  add(cum, bom);
  supply += ss.filter((u) => u.type === 'power').reduce((a, u) => a - u.powerMW, 0);
  demand += us.reduce((a, u) => a + Math.max(0, u.powerMW || 0) + (u.drawMW || 0), 0);
  const why = blockMode ? (k === 1 ? 'Power comes first: the line from the grid tie-in. Then the pad and the cells that only need the block\'s own intake (the miner on its node, the water extractor), so they run and can be checked before the feeders arrive.'
      : k === 2 ? 'The outposts and the feeder belts, with the power line along them, bring the other raw materials to the block.'
      : k === 3 ? 'The cells that need the feeders\' materials, the docks and the joins between tiles; then the first fill of the input container.'
      : 'These plants need the products of the stages before.')
    : k === 1 ? 'Everything else needs power: the generators, their water and the fuel supply that keeps them running come first.'
    : k === 2 ? (MP.sites.some((x) => x.kind === 'yard') ? 'Rail first (docs/13 principle 5): the hub warehouse and its terminal, the trunk, the yards and the truck routes, so every later site is built from its yard and supplied by train.'
      : 'Raw materials into central storage, so the plants can start as soon as they are built.')
    : ss.some(u => Object.keys(u.pkg.facts?.external || {}).length)
      ? 'Connect each external supply before startup. The input containers cover the first batches only.'
      : `These plants only need raw materials${k > 3 ? ' and the products of the stages before' : ''}.`;
  const tasks = us.flatMap((u) => u.tasks || []);
  stages.push({ id: `S${n + 1}`, title, why, packages: us.map((u) => u.id), sites: [...new Set(ss.map((u) => u.site))], delivers: ss.map(deliversOf), bom, cumulative: round(cum),
    ...(tasks.length ? { tasks } : {}),
    power: { supplyMW: r1(supply), demandMW: r1(demand), ok: plants.length || MP.power?.source === 'grid' ? supply >= demand : true,
      ...(MP.power?.source === 'grid' ? { source: 'grid', note: 'supply: the spare capacity of the grid at the tie-in (an input of the plan)' } : {}) } });
  for (const u of us) {
    if (u.kind === 'part') { const q = u.pkg.parts.find((x) => x.part === u.part); q.stage = `S${n + 1}`; for (const t of q.tasks) t.stage = `S${n + 1}`; }
    else { u.pkg.stage = `S${n + 1}`; for (const t of u.pkg.tasks || []) t.stage = `S${n + 1}`; }
  }
}
for (const p of packages) if (p.parts) { p.stages = p.parts.map((q) => q.stage); p.stage = p.stages[0]; }
const total = round(packages.reduce((a, p) => add(a, p.bom), {}));

// --- checks: makeable materials, stock in the save ---
let save = null;
if (opt('--save')) {
  const ctx = parseSave(opt('--save'));
  const A = analyze(ctx, gd, { tags: tagBuildings(ctx, { write: false }) });   // the save's building ids (SML4 ...), read only
  save = { file: path.basename(opt('--save')), session: A.header.session, saved: A.header.saved, tier: A.unlocks.tier, mam: A.unlocks.mam,
    stock: Object.fromEntries(A.inventory.totals.filter((t) => t.stored > 0).map((t) => [t.item, t.stored])),
    net: Object.fromEntries(A.balance.map((b) => [b.item, b.netNow])), made: new Set(A.balance.filter((b) => b.makers > 0).map((b) => b.item)),
    buffers: Object.fromEntries(A.inventory.totals.filter((t) => t.inMachines > 0).map((t) => [t.item, t.inMachines])), power: { maxMW: A.power.maxMW, nowMW: A.power.nowMW },
    outputFull: (item) => A.machines.filter((m) => m.tag && (m.state || '').startsWith('output full') && (m.state || '').includes(item)).map((m) => m.tag) };
}
const ufile = MP.meta.unlocks?.basis === 'save' ? path.join(run, MP.meta.unlocks.file || 'unlocks.json') : null;
const UB = ufile && fs.existsSync(ufile) ? JSON.parse(fs.readFileSync(ufile, 'utf8')) : null;   // the run's unlock basis: what the save has bought
const tier = UB ? UB.tier : save ? save.tier : MP.meta.tier;
const mamOf = (m) => (Array.isArray(m) ? m.join(',') : m);
const mam = UB ? (UB.mam || []).join(',') : save ? save.mam.join(',') : (mamOf(base.mam) || 'none');
const py = spawnSync(PY, ['-I', '-c', `import sys, json; sys.path.insert(0, sys.argv[1]); import techlevel
gd = json.load(open(sys.argv[2]))["gameData"]
u = techlevel.unlocked(gd, int(sys.argv[3]), bought=techlevel.load_unlocks(sys.argv[5])) if sys.argv[5] else techlevel.unlocked(gd, int(sys.argv[3]), sys.argv[4] or "none")
ok = set(u["machines"])
out = {p["displayName"] for r in u["recipes"] if r in gd["recipes"] for p in gd["recipes"][r].get("products", [])
       if not gd["recipes"][r].get("producedInClasses") or any(c in ok for c in gd["recipes"][r]["producedInClasses"])}
print(json.dumps(sorted(out | {v["displayName"] for v in gd.get("resources", {}).values()})))`, HERE, GD_PATH, String(tier), mam || 'none', UB ? ufile : ''], { encoding: 'utf8' });
const makeable = py.status === 0 ? new Set(JSON.parse(py.stdout)) : null;
const notMakeable = makeable ? Object.keys(total).filter((i) => !makeable.has(i)) : [];
const checks = { tier, mam: mam || 'none', unlocks: UB ? 'save' : 'tier',
  basis: UB?.planned?.length ? `the planned research included (${UB.planned.join(', ')})` : UB ? `the save's unlocks (session "${UB.session}", tier ${UB.tier}: ${UB.schematics.length} schematics bought, MAM: ${(UB.mam || []).length} researched)`
    : save ? `the save ${save.file} (tier ${save.tier}, MAM: ${save.mam.length} researched)` : `the plan's tier ${MP.meta.tier}`,
  notMakeable, ok: !notMakeable.length, note: makeable ? null : `techlevel.py failed: ${(py.stderr || '').slice(-200)}` };
// Items the base does not make and that are crafted by hand (a Craft Bench or Equipment Workshop recipe, e.g. the Portable
// Miners of a Miner Mk.2, the Quartz Crystal of the signs) become hand-craft tasks; their ingredients join the stock check, and
// raw resources among them are mined by hand at a node.
const RAW = new Set(Object.values(G.resources || {}).map((r) => r.displayName));
const craftOf = (item) => Object.values(G.recipes).find((r) => r.inWorkshop && !r.isAlternate && (r.products || []).some((x) => nameOf(x.itemClassName) === item));
const nodeOf = (item) => { for (const s of MP.sites) for (const n of s.nodes || []) if (n.item === item) return `${s.id}'s node at (${Math.round(n.x)}, ${Math.round(n.y)})`; return 'a node'; };
function stockCheck(need) {
  const short = {}, crafts = [], mine = {}, extra = {};
  for (const [i, n] of Object.entries(need)) {
    const have = save.stock[i] || 0;
    if (have >= n) continue;
    const r = !save.made.has(i) && craftOf(i);
    if (!r) { short[i] = n - have; continue; }
    const per = r.products.find((x) => nameOf(x.itemClassName) === i).amount, k = Math.ceil((n - have) / per);
    const from = Object.fromEntries(r.ingredients.map((x) => [nameOf(x.itemClassName), x.amount * k]));
    const at = r.producedInClasses?.length ? 'Craft Bench' : 'Equipment Workshop';
    crafts.push({ item: i, amount: k * per, crafts: k, at, from, text: `craft ${k * per} ${i} at the ${at} from ${Object.entries(from).map(([j, m]) => `${m} ${j}`).join(' and ')}` });
    add(extra, from);
  }
  const forCrafts = {};   // ingredients of the hand crafts that come from storage (raw ones are mined by hand)
  for (const [j, n] of Object.entries(extra)) {
    if (RAW.has(j)) { mine[j] = { amount: n, text: `mine ${n} ${j} by hand at ${nodeOf(j)}` }; continue; }
    forCrafts[j] = n;
    const tot = (need[j] || 0) + n, have = save.stock[j] || 0;
    if (have < tot) short[j] = tot - have; else delete short[j];
  }
  return { short, crafts, mine, forCrafts };
}
if (save) {
  const crafted = {}, mined = {};   // the shortage is a running total; the hand tasks of a stage are what it adds
  for (const s of stages) {
    const { short, crafts: allCrafts, mine: allMine, forCrafts } = stockCheck(s.cumulative);
    const crafts = allCrafts.map((c) => {
      const k = c.crafts - (crafted[c.item] || 0), per = c.amount / c.crafts;
      crafted[c.item] = c.crafts;
      if (k <= 0) return null;
      const from = Object.fromEntries(Object.entries(c.from).map(([j, m]) => [j, (m / c.crafts) * k]));
      return { ...c, amount: k * per, crafts: k, from, text: `craft ${k * per} ${c.item} at the ${c.at} from ${Object.entries(from).map(([j, m]) => `${m} ${j}`).join(' and ')}` };
    }).filter(Boolean);
    const mine = Object.fromEntries(Object.entries(allMine).map(([j, m]) => {
      const n = m.amount - (mined[j] || 0); mined[j] = m.amount;
      return n > 0 ? [j, { amount: n, text: `mine ${n} ${j} by hand at ${nodeOf(j)}` }] : null;
    }).filter(Boolean));
    s.stock = { covered: !Object.keys(short).length, short: round(short), forCrafts: round(forCrafts),
      eta: Object.fromEntries(Object.entries(short).map(([i, n]) => [i, save.net[i] > 0.05 ? `${r1(n / save.net[i] / 60)} h at +${r1(save.net[i])}/min` : save.made.has(i) ? 'made, but nothing spare now' : 'not made in this base'])),
      inMachines: Object.fromEntries(Object.keys(short).filter((i) => save.buffers[i] > 0).map((i) => [i, save.buffers[i]])),
      ...(crafts.length ? { crafts } : {}), ...(Object.keys(mine).length ? { mine: Object.values(mine) } : {}),
      note: 'Running total against the items in storage; items crafted by hand count as their ingredients (forCrafts, running): short = running total + forCrafts - in storage. Short items that sit in machine buffers (inMachines) can be collected by hand. crafts and mine are what this stage adds.' };
    s.power.grid = MP.power?.source === 'grid' ? { installedMW: save.power.maxMW, currentMW: save.power.nowMW, note: 'the save\'s generators: installed and running now (context; the plan uses the spare capacity)' } : undefined;
    for (const t of s.tasks || []) if (t.kind === 'fill') {   // a supply, not a construction material: from storage, else from machine outputs
      const st = save.stock[t.item] || 0, buf = save.buffers[t.item] || 0;
      t.check = { stored: st, inMachines: buf, covered: st + buf >= t.amount, fromStorage: Math.min(st, t.amount), fromMachines: Math.max(0, Math.min(t.amount - st, buf)),
        short: Math.max(0, t.amount - st - buf), takeFrom: st >= t.amount ? [] : save.outputFull(t.item).slice(0, 8) };
    }
  }
}
const project = {
  meta: { name: MP.meta.name, tier: MP.meta.tier, unlocks: MP.meta.unlocks?.basis || 'tier', designer: MP.meta.designer, belt: MP.meta.belt, modes: MP.meta.modes, run: path.basename(path.resolve(run)),
    generated: new Date().toISOString().slice(0, 16).replace('T', ' ') + ' UTC', save: save && { file: save.file, session: save.session, saved: save.saved, tier: save.tier } },
  summary: { sites: MP.sites.length, links: MP.links.filter((l) => l.mode !== 'power').length, powerLines: packages.filter((p) => p.type === 'power' && p.kind === 'link').length,
    machines: packages.reduce((a, p) => a + (p.machines || 0), 0), tiles: packages.reduce((a, p) => a + (p.tiles || 0), 0),
    handPlaced: packages.reduce((a, p) => a + (p.handPlaced?.length || 0), 0), power: MP.power, gatesPass: !!SUM.pass, gates: SUM.gates,
    targets: base.targets || [], stages: stages.length,
    ...(save && MP.power?.source === 'grid' ? { grid: { spareMW: MP.power.spareMW, installedMW: save.power.maxMW, currentMW: save.power.nowMW,
      note: 'stage supply is the spare capacity at the tie-in (an input); the save\'s installed and running generator capacity is context' } } : {}),
    tasks: stages.flatMap((s) => s.tasks || []).length },
  packages, stages, bom: { total, items: Object.keys(total).length, note: 'Blueprints costed with bom.mjs (estimates, calibrated to about ±25%); links and power lines are estimates; vehicles not costed.' },
  checks, siteDrawings: fs.existsSync(path.join(run, 'site-cad')) ? files(run, 'site-cad', /\.(png|svg)$/) : [],
  library: LIB ? { blueprints: LIB.blueprints, placements: LIB.placements, dir: 'library', note: LIB.note, bom: LIB.bom,
    list: LIB.list.map(({ id, name, file, kind, sizeM, placements, uses, bom }) => ({ id, name, file, kind, sizeM, placements, uses, bom })) } : null,
};
fs.mkdirSync(outDir, { recursive: true });
fs.writeFileSync(path.join(outDir, 'project.json'), JSON.stringify(project, null, 1));

// --- project.md ---
const unitOf = new Map(units.map((u) => [u.id, u]));
const fmt = (o, n = 99) => Object.entries(o).slice(0, n).map(([i, v]) => `${v.toLocaleString('en-US')} ${i}`).join(', ') || '-';
const md = [`# Project plan: ${MP.meta.name}`, '',
  ...packages.filter(p=>p.fieldLighting).map(p=>`**Lighting** · The hall includes ${p.fieldLighting.mw} MW and ${p.fieldLighting.cable} cable for lighting.\n`),
  ...packages.filter(p=>p.support?.installed).map(p=>`**${p.support.name} installed** · The save verifies ${p.support.pads} footings and ${p.support.members} members. Remaining quantities exclude ${fmt(p.support.bom)}.\n`),
  `Tier ${MP.meta.tier} · designer ${MP.meta.designer || 'none (hand-build)'} · ${MP.sites.length} sites, ${project.summary.links} links, ${project.summary.powerLines} power lines · ` +
  `${project.summary.machines} machines, ${project.summary.tiles} blueprint tiles, ${project.summary.handPlaced} parts placed by hand · gates ${SUM.pass ? 'PASS' : 'FAIL'}.`, '',
  (MP.power.source === 'grid' ? `Power: from the existing grid at (${MP.power.tieIn.slice(0, 2).map(Math.round).join(', ')}): ${MP.power.totalDemandMW} MW demand, ${MP.power.requiredMW} MW with the margin, of ${MP.power.spareMW} MW spare (an input, not read from the save).`
    : `Power: ${MP.power.supplyMW} MW supply for ${MP.power.totalDemandMW} MW demand (margin ${MP.power.marginPct}%).`) + (save ? ` Stock checked against ${save.file} (session "${save.session}", saved ${save.saved}).` : ''), '',
  checks.ok ? `All materials can be made with ${checks.basis}.` : `**Not makeable with ${checks.basis}: ${notMakeable.join(', ')}.** Unlock them first or change the design.`, '',
  ...(reserved.length ? [`Reserved for growth (planned, not built here): ${reserved.map((l) => `${l.id} ${l.from}–${l.to} ${Math.round(l.lengthM)} m`).join(', ')}. Keep these corridors free.`, ''] : []),
  '## Stages', '',
  '| Stage | Build | Delivers | Materials (this stage) | Power after (MW) | ' + (save ? 'Short in storage (running total) |' : '') , '|---|---|---|---|---|' + (save ? '---|' : ''),
  ...stages.map((s) => `| ${s.id} ${s.title} | ${s.packages.join(', ')} | ${s.delivers.join('; ')} | ${fmt(s.bom, 8)}${Object.keys(s.bom).length > 8 ? ' …' : ''} | ${s.power.supplyMW} / ${s.power.demandMW} |` +
    (save ? ` ${s.stock.covered ? 'covered' : fmt(s.stock.short, 6)} |` : '')), '',
  ...stages.flatMap((s) => [`### ${s.id}: ${s.title}`, '', s.why, '', `Build: ${s.packages.map((id) => `${id} (${unitOf.get(id)?.what || ''})`).join('; ')}.`, '',
    ...(s.tasks?.length ? [`Tasks: ${s.tasks.map((t) => t.text + (t.check ? ` (${t.check.covered ? `${t.check.fromStorage} from storage${t.check.fromMachines ? `, ${t.check.fromMachines} from machine outputs${t.check.takeFrom.length ? `: ${t.check.takeFrom.join(', ')}` : ''}` : ''}` : `short ${t.check.short}`})` : '')).join('; ')}.`, ''] : []),
    ...(s.stock?.crafts?.length || s.stock?.mine?.length ? [`By hand (not made in this base): ${[...(s.stock.crafts || []).map((c) => c.text), ...(s.stock.mine || []).map((m) => m.text)].join('; ')}.`, ''] : []),
    ...(s.power.grid ? [`Power: ${s.power.demandMW} MW of ${s.power.supplyMW} MW spare at the tie-in (the save: ${s.power.grid.installedMW} MW installed, ${s.power.grid.currentMW} MW running now).`, ''] : []),
    '| Material | This stage | Running total |' + (save ? ' For hand crafts | In storage | Short | When |' : ''), '|---|---|---|' + (save ? '---|---|---|---|' : ''),
    ...[...new Set([...Object.keys(s.bom), ...Object.keys(s.stock?.forCrafts || {}), ...Object.keys(s.stock?.short || {})])].map((i) => {
      const n = s.bom[i] || 0, c = s.stock?.forCrafts?.[i] || 0, num = (v) => (v ? v.toLocaleString('en-US') : '-');
      return `| ${i} | ${num(n)} | ${num(s.cumulative[i] || 0)} |` + (save ? ` ${num(c)} | ${(save.stock[i] || 0).toLocaleString('en-US')} | ${(s.stock.short[i] || 0).toLocaleString('en-US')} | ${s.stock.eta[i] || ''} |` : '');
    }), ...(save && Object.keys(s.stock?.forCrafts || {}).length ? ['', 'Short = running total + for hand crafts (the ingredients of the items crafted by hand so far) - in storage.'] : []), '']),
  '## Work packages', '', '| Id | Stage | Kind | What | Materials | Drawings | Blueprints | By hand | Gates |', '|---|---|---|---|---|---|---|---|---|',
  ...packages.map((p) => `| ${p.id} | ${(p.stages || [p.stage]).join(', ')} | ${p.kind === 'site' ? p.type : `${p.type} link`} | ${p.what}${p.lengthM ? ` (${p.lengthM} m)` : ''} | ${fmt(p.bom, 5)}${Object.keys(p.bom).length > 5 ? ' …' : ''} | ` +
    `${p.files?.drawings?.length || 0} | ${p.files?.blueprints?.length || 0} | ${p.handPlaced?.map((h) => h.tag).join(', ') || p.handBuilt || ''} | ${Object.entries(p.gates || {}).map(([g, v]) => `${g} ${v.pass ? 'pass' : 'FAIL'}`).join(' ')} |`), '',
  ...packages.filter(p=>p.fieldYaw).map(p=>'**'+p.id+' orientation** · Turn the assembled kit '+p.fieldYaw+'° about its centre in game coordinates. Use the field survey for tile locations.'),
  ...(packages.some((p) => p.asBuilt && (p.handRouted?.runs || []).some((r) => r.asBuilt)) ? ['## As built', '',
    'The blueprints put model Y onto the game\'s +Y (south): each site is built as the N-S mirror of its drawings; the parts placed by hand on world features (miners, extractors) stay where they are drawn, so the hand-routed runs are priced at their as-built routes (estimates).', '',
    ...packages.filter((p) => p.asBuilt && (p.handRouted?.runs || []).some((r) => r.asBuilt)).map((p) => `- ${p.id}: ${p.asBuilt.mirror.rule}; ${p.handRouted.runs.filter((r) => r.asBuilt).map((r) => `${r.id} ${r.kind === 'pipe' ? r.lengthM : r1(r.beltM + r.liftM)} m (drawn ${r.drawnM} m)`).join(', ')}.`), ''] : []),
  ...(LIB ? ['## Blueprint library', '', `${LIB.blueprints} blueprints for ${LIB.placements} placements (all sites). Install the folder \`library/\` once.`, '',
    '| Id | Blueprint | Placed | Materials (each) |', '|---|---|---|---|',
    ...LIB.list.map((b) => `| ${b.id} | ${b.kind} ${(b.sizeM || []).slice(0, 2).map(Math.round).join('x')} | ${b.placements} | ${fmt(b.bom, 5)}${Object.keys(b.bom).length > 5 ? ' …' : ''} |`), ''] : []),
  '## Bill of materials (whole project)', '', '| Material | Amount |', '|---|---|', ...Object.entries(total).map(([i, n]) => `| ${i} | ${n.toLocaleString('en-US')} |`), '',
  project.bom.note, '',
];
fs.writeFileSync(path.join(outDir, 'project.md'), md.join('\n'));
console.log(JSON.stringify({ project: path.join(outDir, 'project.json'), packages: packages.length, stages: stages.map((s) => `${s.id} ${s.title}`), materials: Object.keys(total).length,
  makeable: checks.ok, notMakeable, blueprints: LIB ? `${LIB.blueprints} for ${LIB.placements} placements` : null, stock: save ? stages.map((s) => `${s.id} ${s.stock.covered ? 'covered' : Object.keys(s.stock.short).length + ' short'}`) : null }));
