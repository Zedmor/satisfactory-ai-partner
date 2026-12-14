// Plans for the 3D viewer: a planned base (a base.py run with its project.json from project.mjs) as a model on the map,
// next to what is built. Every work package keeps its levels: building block (master plan site or link), facility model
// (layout.json: machines, belts, pipes, rails, slab), drawings (cad/), blueprints (bp/), and its stage and materials.
// Usage: node plans.mjs <base-run-dir> <viewer-run-dir> [--name base-1] [--save <file.sav>]
// Links <viewer-run-dir>/plans/<name> to the base run's viewer export with its original drawings and lists the plan in
// <viewer-run-dir>/plans/index.json. Runs project.mjs first when project.json is missing or --save is given.
// Frames: layout.json is local metres (x east, y north, z up from the floor, origin at the slab's south-west corner,
// meta.facility.origin = that corner in the world); the viewer data is game world metres (x east, y south, z up).
// As built: tile-bp writes model Y onto the game's +Y (south), so what is in the blueprints comes out as the N-S mirror of the
// drawings (manifest.json asBuilt: built y = 2 x lineM - y). The plan shows it that way: the blueprint content mirrored, the
// parts placed by hand on world features (miners on nodes, extractors on water) where they are drawn, and the hand-routed
// runs on their as-built routes. Sites without a manifest (no blueprints) are shown as drawn.
import fs from 'node:fs';
import path from 'node:path';
import { spawnSync } from 'node:child_process';
import { fileURLToPath } from 'node:url';
import { publishPlan } from './publish-plan.mjs';

const HERE = path.dirname(fileURLToPath(import.meta.url));
const argv = process.argv.slice(2);
const opt = (k, d = null) => { const i = argv.indexOf(k); return i >= 0 ? argv[i + 1] : d; };
const [run, vrun] = argv;
if (!run || !vrun || !fs.existsSync(path.join(run, 'masterplan.json'))) { console.error('usage: node plans.mjs <base-run-dir> <viewer-run-dir> [--name n] [--save f.sav]'); process.exit(2); }
const name = (opt('--name') || path.basename(path.resolve(run))).replace(/[^\w.-]+/g, '_');
const fieldIssue = ['r1','r2','r3','e1','c1','c2','w1','c3','c4','n2'].some(id=>fs.existsSync(path.join(run,'commission',id+'-asbuilt.json'))) &&
  fs.existsSync(path.join(run,'project.json')) &&
  JSON.parse(fs.readFileSync(path.join(run,'project.json'),'utf8')).library?.dir==='installed';
if (!fs.existsSync(path.join(run, 'project.json')) || (opt('--save') && !fieldIssue)) {
  const r = spawnSync('node', [path.join(HERE, '../planner/project.mjs'), run, ...(opt('--save') ? ['--save', opt('--save')] : []), '--terrain', vrun], { encoding: 'utf8' });   // this viewer run's terrain: ground fill per site
  if (r.status !== 0) { console.error(r.stderr || r.stdout); process.exit(1); }
}
const PJ = JSON.parse(fs.readFileSync(path.join(run, 'project.json'), 'utf8'));
const c5Built=name==='c5-sheets' && fs.existsSync(path.join(run,'commission/c5-asbuilt.json'));
const c7Built=name==='c7-cubes' && fs.existsSync(path.join(run,'commission/asbuilt.json'));
if(c7Built)PJ.packages.find(p=>p.id==='F-C7').glazingDeferred=true;
const c6Built=name==='c6-powder' && fs.existsSync(path.join(run,'commission/c6-asbuilt.json'));
if(c6Built)PJ.packages.find(p=>p.id==='F-C6').glazingDeferred=true;
if(c5Built)PJ.packages.find(p=>p.id==='F-C5').glazingDeferred=true;
const t1Built = name==='t1-propulsion' && fs.existsSync(path.join(run,'commission/asbuilt.json'));
const t2Built=t1Built && fs.existsSync(path.join(run,'commission/t2/asbuilt.json'));
if(t2Built){
  const t=PJ.packages.find(p=>p.id==='F-T2');
  const {modelOrigin}=JSON.parse(fs.readFileSync(path.join(run,'commission/t2/works.json')));
  t.glazingDeferred=true;
  t.fieldDeltaY=modelOrigin[1]-t.at[1];
  t.at[1]=modelOrigin[1];
  for(const k of ['y0','y1']) t.footprint[k]+=t.fieldDeltaY;
}
if (t1Built) PJ.packages.find(p=>p.id==='F-T1').glazingDeferred=true;
const master = JSON.parse(fs.readFileSync(path.join(run, 'masterplan.json'), 'utf8'));
PJ.fieldChecks = [...(master.warnings || []), ...(PJ.summary.gates?.['G0 site plan']?.warnings || [])];
if (fieldIssue) {
  PJ.fieldChecks = PJ.fieldChecks.filter(note=>!note.startsWith('grid:'));
  PJ.fieldChecks.push(PJ.summary.power.note);
}
const unlockFile = path.join(run, 'unlocks.json');
if (PJ.meta.unlocks === 'save' && fs.existsSync(unlockFile)) PJ.plannedUnlocks = JSON.parse(fs.readFileSync(unlockFile, 'utf8')).planned || [];
for (const site of master.sites) {
  if (site.kind === 'source' && site.note) PJ.fieldChecks.push(site.id + ' · ' + site.note);
}
// The stage summary normally lists only the lead product. Show every delivered stream.
for (const p of PJ.packages.filter(p => p.type === 'production' && p.facts?.delivers)) {
  const products = Object.entries(p.facts.delivers).map(([item, rate]) => `${item} ${rate}/min`);
  if (!products.length) continue;
  p.what = products.join(' · ');
  const stage = PJ.stages.find(s => s.id === p.stage);
  const i = stage?.delivers.indexOf(`${p.facts.item} ${p.facts.rate}/min`);
  if (i >= 0) stage.delivers.splice(i, 1, ...products);
}
const r1 = (v) => Math.round(v * 10) / 10;

// --- geometry: instanced boxes (the viewer's group format), lines, outlines, labels ---
const groups = [], gIndex = new Map(), pkgLines = {}, outlines = [], labels = [], ports = {}, tileOutlines = [], markers = [];   // markers: grid tie-in, water intake, resource nodes   // tileOutlines: where each library blueprint is placed   // pkgLines[package index] = { belts, pipes, rails, lifts }
const ROLE_COLOR = { process: '#f0a35e', generator: '#f5d76e', storage: '#b48cff', station: '#ff8a7a', platform: '#ff8a7a', extractor: '#7fd18b', slab: '#c9d3de', node: '#9fb3c8', tiein: '#ffd54f',
  concrete: '#b4b9be', window: '#8fc1e3', band: '#3a3f44', door: '#e8a317', column: '#5f6368', stair: '#7e57c2', landing: '#9575cd', roof: '#7d8287',
  plinth: '#6e7479', frame: '#2b2f33', rack: '#e8a317', light: '#fff2b3', apron: '#9a9da0', court: '#7c8084', road: '#4b4f53', railbed: '#8a7a66', pillar: '#a5a8ab' };   // shell: the default colour plan of tile-bp.mjs (PALETTE); windows drawn as glass
const FN_SIZE = { Build_PipeStorageTank_C: [4, 4, 8], Build_IndustrialTank_C: [8, 8, 15] };
const FN_NAME = { Build_PipeStorageTank_C: 'Fluid Buffer', Build_IndustrialTank_C: 'Industrial Fluid Buffer', Build_PipelineJunction_Cross_C: 'Pipeline Junction',
  Build_PipelinePump_C: 'Pipeline Pump Mk.1', Build_PipelinePumpMk2_C: 'Pipeline Pump Mk.2', Build_Valve_C: 'Valve' };
const WALL_T = 0.5, WALL_NAME = { concrete: 'Concrete wall', window: 'Window wall', band: 'Steel wall band', door: 'Door (gate wall)' };
// part: the building shell, which the viewer can hide to look inside: 'wall' (walls, windows, doors, bands), 'roof', 'structure' (columns, stairs)
function put(pi, key, label, role, size, c, yawWorld, info, part = null, rotation = null) {
  const k = `${key}|${size.join('x')}`;
  let gi = gIndex.get(k);
  if (gi === undefined) { gi = groups.length; gIndex.set(k, gi); groups.push({ key: k, label, cat: 'plan', role, part, color: ROLE_COLOR[role] || '#9fb3c8', shape: 'box', size, inst: [], info: [], pkg: [] }); }
  const g = groups[gi], h = yawWorld / 2;
  const q = rotation || [0, 0, Math.sin(h), Math.cos(h)];
  g.inst.push(...c.map(r1), ...q.map(v => Math.round(v * 1e4) / 1e4));
  g.info.push(info); g.pkg.push(pi);
}
function siteModel(pi, p) {
  if(p.installedMiner) {
    const m=p.installedMiner,[x,y,z]=p.at;
    put(pi,m.actor,'Miner Mk.2','extractor',m.size,[x,y,z+m.size[2]/2],m.yaw*Math.PI/180,p.what);
    markers.push({pkg:pi,kind:'node',at:m.outlet,socket:true,text:p.id+' · '+p.what});
    return;
  }
  if (!p.files?.layout) return;
  if (p.support) {
    const structure = JSON.parse(fs.readFileSync(path.join(run, path.dirname(p.files.layout), 'frame.json'), 'utf8'));
    if (structure.name !== p.support.name || structure.pads.length !== p.support.pads || structure.members.length !== p.support.members)
      throw Error('Structure and bill differ for '+p.id);
    for (const pad of structure.pads)
      put(pi, p.id+'-pad', 'Pier base', 'concrete', [8,8,4], pad.center, 0, p.id+' · Bearing at '+pad.ground+' m', 'structure');
    for (const {p:a,q:b,role} of structure.members) {
      const [x,y,z] = b.map((n,i)=>n-a[i]), length = Math.hypot(x,y,z);
      // Quaternion carrying local +X along a measured member, including braces.
      const raw = [0,-z,y,length+x], norm = Math.hypot(...raw);
      const q = norm < 1e-7 ? [0,0,1,0] : raw.map(n=>n/norm);
      put(pi,p.id+'-'+role,role,'column',[r1(length),1,1],a.map((n,i)=>(n+b[i])/2),0,p.id+' · '+role+' '+r1(length)+' m','structure',q);
    }
  }
  const lay = JSON.parse(fs.readFileSync(path.join(run, p.files.layout), 'utf8'));
  if (p.fieldDeltaY) lay.meta.facility.origin.worldY+=p.fieldDeltaY;
  if (p.fieldYaw) {
    if (lay.meta.facility.world.yaw !== -p.fieldYaw) throw Error('Check orientation for '+p.id);
    PJ.fieldChecks.push(p.id+' · Game yaw '+p.fieldYaw+'° about the slab centre.'+(fieldIssue?'':' Check footings and external connections before placement.'));
  }
  const water = p.facts?.water, field = water?.field;
  const F = lay.meta.facility || {}, ox = F.origin?.worldX, oy = F.origin?.worldY, z0 = F.world?.z ?? p.at[2], yaw = ((F.world?.yaw || 0) * Math.PI) / 180;
  if (ox === undefined) return;
  const cy = Math.cos(yaw), sy = Math.sin(yaw);
  const cells = lay.site?.offsetsM?.length ? lay.site.offsetsM : [[0, 0, 0]];
  const manifest = p.files.manifest ? JSON.parse(fs.readFileSync(path.join(run, p.files.manifest), 'utf8')) : null;
  const tbs = p.files.manifest ? path.join(run, path.dirname(p.files.manifest), 'tile-bp-summary.json') : null;
  const storage = (tbs && fs.existsSync(tbs) ? JSON.parse(fs.readFileSync(tbs, 'utf8')).basis?.storage : null) || [];   // the unlock basis tile-bp used
  const tileFile = new Map((manifest?.tiles || []).map((t) => [t.id, t.files?.sbp]));
  const AB = manifest?.asBuilt?.mirror ? manifest.asBuilt : null, Y2 = AB ? 2 * AB.mirror.lineM : 0;
  const fixed = (m) => m.handPlaced && !m.onSlab;   // placed by hand on a world feature: stays where it is drawn
  const hrIds = new Set([...(lay.facility?.handRouted?.belts || []), ...(lay.facility?.handRouted?.pipes || [])]);
  const hrBuilt = new Map((AB?.handRouted || []).map((x) => [x.id, x.points]));
  const hpNodes = new Set((lay.facility?.handRouted?.fluidNodes || []).map((x) => (typeof x === 'string' ? x : x?.id)));
  for (const [cx, cyy, cz] of cells) {
    const W = (x, y, z) => { const lx = x + cx, ly = y + cyy; return [ox + lx * cy - ly * sy, oy - (lx * sy + ly * cy), z0 + z + cz]; };   // local (y north) -> world (y south)
    const Wb = AB ? (x, y, z) => W(x, Y2 - y, z) : W;   // blueprint content as built (the N-S mirror)
    const tileOf = (fid, x, y) => (lay.tiles || []).find((t) => t.floor === fid && x >= t.x0 && x <= t.x1 && y >= t.y0 && y <= t.y1);
    for (const f of lay.floors) {
      const pad = p.type === 'outpost' && lay.facility?.pad;
      const { x0, y0, x1, y1 } = pad || { x0: 0, y0: 0, x1: lay.building.length, y1: lay.building.width };
      const L = x1 - x0, Wd = y1 - y0, z = f.ffl, slab = pad ? Wb : W;
      put(pi, `${p.id}-slab`, 'Slab', 'slab', [L, Wd, 1], slab(x0 + L / 2, y0 + Wd / 2, z - 0.5), -yaw, `${p.id} ${f.id} slab ${L} x ${Wd} m, floor +${z} m${AB ? ' · shown as built: the N-S mirror of the drawings' : ''}`);
      const o = [[x0, y0], [x1, y0], [x1, y1], [x0, y1], [x0, y0]].map(([x, y]) => slab(x, y, z + 0.05));
      outlines.push({ pkg: pi, pts: o.map((v) => v.map(r1)) });
      for (const m of f.machines) {
        if (field && m.class === water.extractorClass) {
          const [x,y,z] = water.at;
          put(pi,m.class,m.machine,'extractor',[m.w,m.l,m.h],[x,y,z+m.h/2],Math.PI/2,m.tag+' · Installed lake intake');
          continue;
        }
        const t = tileOf(f.id, m.x, m.y), my = ((m.yaw || 0) * Math.PI) / 180, mb = AB && !fixed(m);
        const info = `${m.tag} · ${m.machine}${m.item ? `: ${m.item}` : ''}${m.handPlaced || /Miner|WaterPump|OilPump|Fracking/.test(m.class) ? ' · PLACE BY HAND' : ''}` +
          ` · ${p.id} ${f.id}${t ? ` · tile ${t.id}${tileFile.get(t.id) ? ` (${tileFile.get(t.id)})` : ''}` : ''}`;
        put(pi, m.class, m.machine, m.role || 'process', [m.w, m.l, m.h], (mb ? Wb : W)(m.x, m.y, z + (m.z || 0) + m.h / 2), mb ? -(yaw - my) : -(yaw + my), info);
      }
      const lines = (pkgLines[pi] ||= { belts: [], pipes: [], rails: [], lifts: [] });
      const poly = (arr, pts, dz = 0, F = Wb) => { for (let i = 0; i + 1 < pts.length; i++) arr.push(...F(pts[i][0], pts[i][1], z + (pts[i][2] ?? dz)).map(r1), ...F(pts[i + 1][0], pts[i + 1][1], z + (pts[i + 1][2] ?? dz)).map(r1)); };
      const runOf = (arr, b, dz) => (hrIds.has(b.id) ? poly(arr, (AB && hrBuilt.get(b.id)) || b.points, dz, W) : poly(arr, b.points, dz));   // hand-routed: the as-built route (drawn frame)
      for (const b of f.belts || []) runOf(lines.belts, b, 0);
      for (const b of f.pipes || []) {
        if (field && b.id===lay.facility.water.trunk) {
          for (let j=1;j<field.line.length;j++) lines.pipes.push(...field.line[j-1].map(r1),...field.line[j].map(r1));
        } else runOf(lines.pipes, b, 1.75);
      }
      for (const b of f.rails || []) poly(lines.rails, b.points, 0.15);
      for (const l of f.lifts || []) lines.lifts.push(...Wb(l.x, l.y, z + l.z0).map(r1), ...Wb(l.x, l.y, z + l.z1).map(r1));
      for (const l of f.risers || []) lines.lifts.push(...Wb(l.x, l.y, z + l.z0).map(r1), ...Wb(l.x, l.y, z + l.z1).map(r1));
      for (const n of f.fluidNodes || []) {   // by class: a Fluid Buffer is 4 x 4 x 8 m, an Industrial Fluid Buffer 8 x 8 x 15 m (tile-bp picks the buffer from the unlocks)
        const cls = n.class || (n.kind === 'buffer' ? (storage.includes('Build_IndustrialTank_C') ? 'Build_IndustrialTank_C' : 'Build_PipeStorageTank_C') : null);
        const size = FN_SIZE[cls] || [2, 2, 2], tall = !!FN_SIZE[cls];
        if (field && hpNodes.has(n.id)) continue;
        put(pi, `fluid-${cls || n.kind}`, FN_NAME[cls] || n.kind, 'node', size, (hpNodes.has(n.id) ? W : Wb)(n.x, n.y, z + (tall ? size[2] / 2 : n.z ?? 1.75)), 0, `${n.id || n.tag || n.kind} · ${FN_NAME[cls] || n.kind} · ${p.id} ${f.id}`);
      }
      // shell, as cad.py model_elements: every wall piece (8 m modules) on the slab edge, openings left open; columns
      if (!p.openCore && !p.issuedWalls) for (const w of f.walls || []) {
        if (w.kind === 'opening' || (p.glazingDeferred && w.kind === 'window')) continue;
        const len = w.a1 - w.a0, h = w.z1 - w.z0, am = (w.a0 + w.a1) / 2, zc = z + (w.z0 + w.z1) / 2, sn = w.side === 'S' || w.side === 'N';
        const role = w.kind === 'concrete' && w.z0 < 1e-6 ? 'plinth' : w.kind;
        put(pi, `wall-${role}`, WALL_NAME[w.kind] || 'Wall', role, sn ? [len, WALL_T, h] : [WALL_T, len, h], sn ? Wb(am, w.fixed ?? (w.side === 'S' ? 0 : Wd), zc) : Wb(w.fixed ?? (w.side === 'W' ? 0 : L), am, zc), -yaw,
          `${p.id} ${f.id} ${WALL_NAME[w.kind] || w.kind}, ${w.side} side, ${len} x ${h} m at +${w.z0} m`, 'wall');
      }
      if (!p.openCore) for (const c of f.columns || []) put(pi, 'column', 'Column', 'column', [0.7, 0.7, f.height - 1], Wb(c.x, c.y, z + (f.height - 1) / 2), -yaw, `${p.id} ${f.id} column`, 'structure');
      // facade frame and racks (structural beams, 0.5 m square) and ceiling lights (docs/17)
      for (const bm of f.frame || []) {
        if(p.openCore && bm.role!=='rack')continue;
        const d = [0, 1, 2].map((k) => bm.p1[k] - bm.p0[k]), len = Math.hypot(...d), ax = d.map((v) => Math.abs(v) > 1e-6);
        const size = ax[0] ? [len, 0.5, 0.5] : ax[1] ? [0.5, len, 0.5] : [0.5, 0.5, len];
        put(pi, `beam-${bm.role}`, bm.role === 'rack' ? 'Rack beam' : 'Frame beam', bm.role === 'rack' ? 'rack' : 'frame', size.map(r1),
          Wb((bm.p0[0] + bm.p1[0]) / 2, (bm.p0[1] + bm.p1[1]) / 2, z + (bm.p0[2] + bm.p1[2]) / 2), -yaw, `${p.id} ${f.id} ${bm.role} beam ${r1(len)} m`, bm.role === 'rack' ? 'structure' : 'wall');
      }
      if (!p.openCore) for (const lt of f.lights || []) put(pi, 'light', 'Ceiling light', 'light', [1.2, 1.2, 0.4], Wb(lt.x, lt.y, z + lt.z - 0.3), -yaw, `${p.id} ${f.id} ceiling light`, 'structure');
    }
    // site works of a hub module (docs/18): built by hand on the pad around the building, as built (they mirror with it)
    const SW = lay.facility?.site;
    if (SW) {
      const lines = (pkgLines[pi] ||= { belts: [], pipes: [], rails: [], lifts: [] });
      for (const a of SW.areas || []) {
        const role = a.kind === 'road' ? 'road' : a.kind === 'court' ? 'court' : 'apron';
        put(pi, `site-${role}`, a.label, role, [a.x1 - a.x0, a.y1 - a.y0, 0.6].map(r1), Wb((a.x0 + a.x1) / 2, (a.y0 + a.y1) / 2, -0.35 - (role === 'apron' ? 0 : 0.05)), -yaw, `${p.id} ${a.label} · site works, by hand`);
      }
      for (const m of SW.machines || []) {
        const my = ((m.yaw || 0) * Math.PI) / 180;
        put(pi, m.class, m.machine, m.role || 'station', [m.w, m.l, m.h], Wb(m.x, m.y, (m.z || 0) + m.h / 2), -(yaw - my),
          `${m.tag} · ${m.machine}${m.dock ? ` (${m.dock.load ? 'load' : 'unload'}${m.dock.link ? ', ' + m.dock.link : ''})` : ''} · ${p.id} site works · PLACE BY HAND`);
      }
      for (const r of SW.reserved || []) {
        const o = [[r.x0, r.y0], [r.x1, r.y0], [r.x1, r.y1], [r.x0, r.y1], [r.x0, r.y0]].map(([x, y]) => Wb(x, y, (r.z || 0) + 0.1).map(r1));
        outlines.push({ pkg: pi, pts: o, reserved: true, label: `${r.label} (room kept, not built yet) · ${p.id}` });
      }
      const poly = (arr, pts) => { for (let i = 0; i + 1 < pts.length; i++) arr.push(...Wb(...pts[i]).map(r1), ...Wb(...pts[i + 1]).map(r1)); };
      for (const r of SW.rails || []) {
        poly(lines.rails, r.points.map((q) => [q[0], q[1], (q[2] || 0) + 0.15]));
        for (let i = 0; i + 1 < r.points.length; i++) {
          const [a, b] = [r.points[i], r.points[i + 1]], len = Math.hypot(b[0] - a[0], b[1] - a[1]);
          put(pi, 'site-railbed', 'Track bed', 'railbed', [r1(len), 5, 0.4], Wb((a[0] + b[0]) / 2, (a[1] + b[1]) / 2, 0.0), -(yaw + Math.atan2(b[1] - a[1], b[0] - a[0])), `${p.id} siding ${r.id} · ${r.note || ''}`);
        }
      }
      for (const b of SW.belts || []) poly(lines.belts, b.points);
      for (const l of SW.lifts || []) lines.lifts.push(...Wb(l.x, l.y, l.z0).map(r1), ...Wb(l.x, l.y, l.z1).map(r1));
    }
    // roof (halls: roof tiles RF; open yards have none), stair tower: flights drawn as steps, landings
    const hall = (lay.tiles || []).some((t) => t.floor === 'RF') || lay.floors.some((f) => (f.walls || []).length);
    if (hall && !p.openCore) {
      const last = lay.floors[lay.floors.length - 1], roof = lay.building.height ?? last.ffl + last.height, L = lay.building.length, Wd = lay.building.width;
      const rf = (lay.tiles || []).filter((t) => t.floor === 'RF' && t.row !== 'ST');
      if (rf.length) {   // roof slab tiles: stepped roofs (process blocks) have their own height per tile column
        for (const t of rf) put(pi, `${p.id}-roof`, 'Roof', 'roof', [t.x1 - t.x0, t.y1 - t.y0, 1], W((t.x0 + t.x1) / 2, (t.y0 + t.y1) / 2, t.ffl - 0.5), -yaw,
          `${p.id} roof ${t.x1 - t.x0} x ${t.y1 - t.y0} m at +${t.ffl} m`, 'roof');
      } else put(pi, `${p.id}-roof`, 'Roof', 'roof', [L, Wd, 1], W(L / 2, Wd / 2, roof - 0.5), -yaw, `${p.id} roof ${L} x ${Wd} m at +${roof} m`, 'roof');
    }
    for (const fl of lay.stair?.flights || []) {
      const dz = fl.z1 - fl.z0, dy = fl.yTo - fl.yFrom, n = Math.max(2, Math.round(Math.abs(dz) / 0.5)), run = Math.abs(dy) / n, w = fl.x1 - fl.x0;
      for (let i = 0; i < n; i++) {
        const top = fl.z0 + (dz * (i + 1)) / n, h = Math.abs(dz) / n + 0.3;
        put(pi, 'stair-step', 'Stairs', 'stair', [w, r1(run), r1(h)], Wb((fl.x0 + fl.x1) / 2, fl.yFrom + (dy * (i + 0.5)) / n, top - h / 2), -yaw, `${p.id} stair flight ${fl.floor || ''} +${fl.z0} to +${fl.z1} m`, 'structure');
      }
    }
    for (const ld of lay.stair?.landings || []) put(pi, 'stair-landing', 'Landing', 'landing', [ld.x1 - ld.x0, ld.y1 - ld.y0, 0.3], Wb((ld.x0 + ld.x1) / 2, (ld.y0 + ld.y1) / 2, ld.z - 0.15), -yaw, `${p.id} stair landing +${ld.z} m`, 'structure');
    const bpOf = new Map((p.blueprints || []).flatMap((b) => b.tiles.map((t) => [t, b.id])));
    for (const t of lay.tiles || []) {
      const zt = t.ffl + 0.25, q = [[t.x0, t.y0], [t.x1, t.y0], [t.x1, t.y1], [t.x0, t.y1], [t.x0, t.y0]].map(([x, y]) => Wb(x, y, zt).map(r1));
      tileOutlines.push({ pkg: pi, bp: bpOf.get(t.id) || null, tile: t.id, pts: q });
    }
    // facility ports (process blocks and facilities): where each link attaches; by link id, the power port, the node and water intakes
    for (const pt of lay.facility?.ports || []) {
      const P = Wb(pt.x, pt.y, (pt.z || 0) + 1).map(r1);   // ports are blueprint ends: as built
      if (pt.link) ports[`${p.id}|${pt.link}`] ||= P;
      if (pt.mode === 'power') ports[`${p.id}|power`] ||= P;
      if (pt.via === 'node' && pt.node) ports[`${p.id}|node:${pt.node}`] ||= P;
      if (pt.via === 'water') ports[`${p.id}|water`] ||= P;
    }
    if (cx === cells[0][0] && cyy === cells[0][1]) {
      const wt = field ? water : lay.facility?.water;
      if (field) {
        ports[`${p.id}|water`] = field.line.at(-1);
        for (const [n,file] of (field.workshop?['lake','main','service']:['lake','main']).entries()) {
          const kit=JSON.parse(fs.readFileSync(path.join(run,file+'.json'),'utf8'));
          if (kit.name!==field.stamps[n]) throw Error('Water schedule mismatch');
          serviceWalk(pi,kit);
          for (const [x,y,z] of kit.deck) put(pi,'service-deck','Deck','slab',[8,8,1],[x,y,z-.5],0,kit.name+' · Deck');
        }
        if(field.workshop){
          const [x,y,z]=field.workshop;
          put(pi,'service-shop','Equipment Workshop','node',[6,8,4],[x,y,z+2],0,'P1 · Equipment Workshop');
          markers.push({pkg:pi,kind:'node',at:field.workshop,text:'EQUIPMENT WORKSHOP · +148'});
          markers.push({pkg:pi,kind:'hazard',at:[1306.76,494.83,149.14],text:'HEALTH LOSS ON DECK · CHECK EXPOSURE · DO NOT IDLE'});
          put(pi,'guard-north','Guard rail','rack',[4,.1,1],[1300,492,148.5],0,'T landing · stairs south','structure');
        }
        field.pumps.forEach((at,j)=>put(pi,'booster','Pump','node',[2,2,3],at,0,lay.facility.water.pumpIds[j]+' · Vertical lift'));
        for (const [x,y,z] of field.poles) put(pi,'water-pole','Power pole','tiein',[.38,.38,7],[x,y,z-3.5],0,'Intake power');
        for (const [a,b] of field.cables) {
          const [x,y,z]=b.map((n,i)=>n-a[i]), len=Math.hypot(x,y,z);
          const q=[0,-z,y,len+x], norm=Math.hypot(...q);
          put(pi,'water-wire','Power line','tiein',[r1(len),.1,.1],a.map((n,i)=>(n+b[i])/2),0,'Water supply · power line','structure',norm<1e-7?[0,0,1,0]:q.map(n=>n/norm));
        }
        markers.push({pkg:pi,kind:'hazard',at:[1276,494,148],text:'WEST WALK · RADIATION OBSERVED · CHECK HUD'});
      }
      if (wt?.at) markers.push({ pkg: pi, kind: 'water', at: wt.at.map(r1), port: ports[`${p.id}|water`] || null,
        text: `WATER INTAKE · ${wt.extractors || 1}× extractor · ${r1(wt.perMin || 0)} m³/min${wt.confirmed ? '' : ' (check the water in the game)'}` });
      for (const f of lay.floors) for (const m of f.machines) if (m.handPlaced && m.node) {
        markers.push({ pkg: pi, kind: 'node', at: (fixed(m) ? W : Wb)(m.x, m.y, f.ffl + (m.z || 0) + (m.h || 4) + 2).map(r1), port: ports[`${p.id}|node:${m.node}`] || null, text: `${m.tag} on ${m.node} · place by hand` });
      }
    }
    const top = W(lay.building.length / 2, lay.building.width / 2, (lay.building.height || 10) + 4);
    if (cx === cells[0][0] && cyy === cells[0][1]) labels.push({ pkg: pi, text: p.id, at: top.map(r1) });
  }
}
PJ.packages.forEach((p, pi) => { if (p.kind === 'site') siteModel(pi, p); });
// nodes the outposts mine: markers stay the viewer's resource nodes; links: ends at the facility ports (else the site point)
const at = new Map(PJ.packages.filter((p) => p.kind === 'site').map((p) => [p.id, p.at]));
// world ends: the facility port of the link (by its id; power lines: the site's power port), else the grid tie-in or the
// master plan's end point, else the site point; via: the plan's bends (e.g. a power line along a feeder belt)
const portOf = (sid, p) => ports[`${sid}|${p.id}`] || (p.type === 'power' ? ports[`${sid}|power`] : null);
// routed links (rail, roads: route.py points with their z): the track bed on the route, pillars where it stands above the ground
for (const [p, pi] of PJ.packages.map((p, pi) => [p, pi])) {
  if (p.kind !== 'link' || !p.ground || !p.points?.length) continue;
  const pts = p.points;
  let run = 0;
  for (let i = 0; i + 1 < pts.length; i++) {
    const a = pts[i], b = pts[i + 1], len = Math.hypot(b[0] - a[0], b[1] - a[1]);
    if (len < 0.1) continue;
    const ang = Math.atan2(b[1] - a[1], b[0] - a[0]), zc = (a[2] + b[2]) / 2;
    put(pi, 'route-railbed', p.type === 'rail' ? 'Track bed (planned route)' : 'Road (planned route)', 'railbed', [r1(len + 0.5), p.type === 'rail' ? 5 : 8, 0.5], [(a[0] + b[0]) / 2, (a[1] + b[1]) / 2, zc - 0.25], -ang,
      `${p.id} ${p.from} → ${p.to} · planned route ${p.lengthM} m, grade ${Math.round((p.route?.grade || 0) * 1000) / 10} % · ${r1(zc)} m`);
    run += len;
    const g = (p.ground[i] + p.ground[i + 1]) / 2, h = zc - 0.5 - g;
    if (h > 1.5 && run >= 16) {   // a pillar every 16 m where the track is more than 1.5 m above the ground
      run = 0;
      put(pi, 'route-pillar', 'Pillar', 'pillar', [1.5, 1.5, r1(h)], [(a[0] + b[0]) / 2, (a[1] + b[1]) / 2, g + h / 2], -ang, `${p.id} pillar ${r1(h)} m`);
    }
  }
}
// crossings of a routed road (or rail): a marker where a bridge or a flyover is needed
for (const [p, pi] of PJ.packages.map((p, pi) => [p, pi])) {
  for (const c of p.crossings || []) markers.push({ pkg: pi, kind: 'cross', at: c.at.map(r1), port: null,
    text: `${p.id} crosses ${c.with}: ${p.type === 'belt' ? (c.kind === 'rail' ? 'belt over the track (8 m clear)' : 'over or under it') : c.kind === 'rail' ? 'bridge' : c.kind === 'belt or pipe' ? 'belt over the road' : 'pass over or under'}` });
}
// collector lines (docs/18): the one belt inside a source plant past its docks, a merger at each, to the head
const collectorLines = [];
for (const [p, pi] of PJ.packages.map((p, pi) => [p, pi])) {
  const c = p.collector;
  if (!c?.points?.length) continue;
  collectorLines.push({ pkg: pi, mode: 'belt', a: c.points[0].map(r1), b: c.points[c.points.length - 1].map(r1), via: c.points.slice(1, -1).map((q) => q.map(r1)), collector: true });
  c.docks.forEach((d, k) => markers.push({ pkg: pi, kind: 'dock', at: [d.at[0], d.at[1], d.at[2] + 8].map(r1), port: null,
    dockTag: d.tag, dockAt: d.at, dockNote: master.sites.find(s => s.kind === 'source' && s.id === d.tag)?.note || d.kind,
    text: `${p.id} dock ${k + 1}/${c.docks.length} ${d.tag || ''}: ${d.items.map((it) => `${it} ${r1(d.adds?.[it] ?? 0)}/min`).join(', ')} · merges onto the collector (${r1(d.loadAfter)}/min after)${/place/.test(d.kind || '') ? ' · dock to place (P0)' : ''}` }));
}
const rooftopDesign = name==='r3' && fs.existsSync(path.join(run,'field.json'));
if (rooftopDesign) (await import('./r3-plan.mjs')).rooftop(run,PJ,put,tileOutlines);
const links = PJ.packages.map((p, pi) => [p, pi]).filter(([p]) => p.kind === 'link').map(([p, pi]) => ({
  pkg: pi, mode: p.type, a: p.fieldRoute ? p.ends[0] : portOf(p.from, p) || (p.from === 'GRID' ? p.ends?.[0] : null) || at.get(p.from) || p.ends?.[0],
  ...(p.fieldRoute ? { fieldRoute: true } : {}),
  b: p.fieldRoute ? p.ends[1] : portOf(p.to, p) || at.get(p.to) || p.ends?.[1], ...(p.points?.length > 2 ? { via: p.points.slice(1, -1).map((q) => q.map(r1)) } : {}),
  ...(p.along ? { along: p.along } : {}), ...(p.from === 'GRID' ? { tieIn: true } : {}), ...(p.ground ? { routed: true } : {}), ...(p.existing ? { existing: true } : {}) })).concat(collectorLines);
for (const [pi,p] of PJ.packages.entries()) {
  if (p.serviceWalk) serviceWalk(pi,p.serviceWalk);
  if (fieldIssue && p.id==='F-R2') {
    PJ.fieldChecks.push('R2 is installed on the E1 roof. Cross west from C2. Inspect vegetation and walk the access route. Plastic feed is intermittent.');
    put(pi,'terrace','E1 roof terrace','concrete',[16,40,1],[800,-684,157.5],0,'Reused E1 roof · access from C2','structure');
    for(const [at,text] of [[[832,-700,160],'C2  /  WEST TO R2'],[[792,-700,158],'R2  /  EAST ENTRY'],
        [[753.5,-690,166],'ST-101  /  CABLE'],[[760.5,-690,166],'ST-102  /  BOARDS'],
        [[771.5,-690,166],'ST-103  /  PLASTIC'],[[780.5,-690,166],'ST-104  /  COMPUTERS TO R1']])
      markers.push({pkg:pi,kind:'tiein',at,socket:true,text});
  }
  if (fieldIssue && ['F-E1','F-C2','F-R2'].includes(p.id)) {
    const photos=p.id==='F-R2'?['r2-overview','r2-bridge','r2-line','r2-west','r2-lobby','r2-inputs']:
      p.id==='F-C2'?['c2-overview','c2-stair','c2-lobby','c2-rate']:['lobby-cycles','lobby-inputs','north','north-inlet','rods-paid','rods-unlocked','magnet-line','magnet-lobby'];
    for(const id of photos) {
      const file='commission/'+id+'.png';
      if (fs.existsSync(path.join(run,file)) && !p.files.drawings.includes(file)) p.files.drawings.push(file);
    }
  }
  if (p.openCore && p.id==='F-C2') {
    PJ.fieldChecks.push('C2 installed above C1. The production deck is open. The architecture study includes the future enclosure.');
    for(const [at,text] of [[[824,-660,144],'C1 WEST · CLIMB TO C2'],[[842,-731.5,166],'ST-101 · COPPER IN'],[[842,-740.5,166],'ST-102 · CABLE TO 1B01']])
      markers.push({pkg:pi,kind:'tiein',at,socket:true,text});
  }
  if(p.northDock){
    const d=p.northDock,[x,y,z]=d.deck;
    serviceWalk(pi,d);
    put(pi,d.name,'Elevator receiver','storage',[5,8,4],[x,y,z+2],0,'E1 · North buffer · ADS and Magnetic Field Generators');
    put(pi,'north-slab','Service deck','slab',[8,8,1],[x,y,z-.5],0,'North receiver · +104 m');
    for(const r of d.runs)
      (r.lift?pkgLines[pi].lifts:pkgLines[pi].belts).push(...r.from.map(r1),...r.to.map(r1));
    markers.push({pkg:pi,kind:'node',at:d.end,socket:true,text:'ELEVATOR · INPUT 5'});
    PJ.fieldChecks.push('Foreman transfers ST-106 cargo to the north buffer. Belts and a descending lift connect the buffer to elevator Input 5.');
  }
  if (fieldIssue && p.id==='F-N2') {
    if (fs.existsSync(path.resolve(run,'../n3/commission/n3-shift.json'))) {
      p.fieldNote+=' After the T2 and C7 orders shipped, the N2 blender was set to 10% for 0.15 frames/min. Original kit rate is 1/min.';
    }
    PJ.fieldChecks.push(p.fieldNote);
    for (const [x,y,z] of p.gas.tanks)
      put(pi,'gas-buffer','Nitrogen buffer','tank',[5,5,8],[x,y,z+4],0,'400 m³');
    for (const center of p.gas.decks)
      put(pi,'gas-deck','Tank deck','concrete',[8,8,1],center,0,'Stack','structure');
    for (const line of p.gas.lines)
      for(let i=1;i<line.length;i++) pkgLines[pi].pipes.push(...line[i-1].map(r1),...line[i].map(r1));
    markers.push({pkg:pi,kind:'tiein',at:[912.5,968.5,130],socket:true,text:'N2  /  FUSED FRAMES'});
  }
  if (fieldIssue && p.id==='F-C3') {
    PJ.fieldChecks.push(p.fieldNote,'The reference hall drawings include future glazing.');
    const {name,xyz:[x,y,z],line,end,socket,poles,feeder}=p.mine;
    put(pi,name,'Miner Mk.1','extractor',[6,10,6],[x,y-3,z+3],0,'Iron ore · pure node 518');
    put(pi,name+'-tower','Drill tower','extractor',[4,4,18],[x,y,z+9],0,'Iron ore · 120/min at full supply');
    for (const [at,text] of [[socket,'518  /  IRON'],[end,'ST-101  /  ORE'],[[1313.5,-8.5,197],'ST-102  /  FRAMES'],[[1306.5,-8.5,197],'ST-103  /  PLATES']])
      markers.push({pkg:pi,kind:'tiein',at,socket:true,text});
    for(let i=1;i<line.length;i++){
      const a=line[i-1],b=line[i];
      if(Math.hypot(...a.map((v,j)=>b[j]-v))<.01) continue;
      const vertical=Math.hypot(a[0]-b[0],a[1]-b[1])<.001;
      (vertical?pkgLines[pi].lifts:pkgLines[pi].belts).push(...a,...b);
    }
    for(const [u,v,h] of [poles[1],feeder])
      put(pi,'c3-post','Power pole','tiein',[.38,.38,7],[u,v,h-3.5],0,'C3 · circuit 3');
    links.push({pkg:pi,mode:'power',fieldRoute:true,a:poles[0],via:[poles[1]],b:poles[2]});
  }
  if (fieldIssue && p.id==='F-W1') {
    PJ.fieldChecks.push('W1 · '+p.fieldNote+' The architectural drawings show future glazing.');
    markers.push({pkg:pi,kind:'tiein',at:[1582,-92,172],socket:true,text:'NE  /  ROCK'});
    const {name,xyz:[x,y,z],line,end,socket,poles}=p.mine;
    put(pi,name,'Miner Mk.2','extractor',[16,8,18],[x,y,z+9],0,'Copper · Node 513 · 240/min capacity');
    for (const [at,text] of [[socket,'513  /  COPPER'],[end,'ST-101  /  ORE'],[[1571.5,120.5,176],'ST-102  /  PIPE'],[[1571.5,129.5,176],'ST-103  /  WIRING']])
      markers.push({pkg:pi,kind:'tiein',at,socket:true,text});
    for (let i=1;i<line.length;i++){
      const a=line[i-1],b=line[i];
      const lift=Math.hypot(a[0]-b[0],a[1]-b[1])<.001;
      (lift?pkgLines[pi].lifts:pkgLines[pi].belts).push(...a.map(r1),...b.map(r1));
    }
    for(const [x,y,z] of poles.slice(1,-1))
      put(pi,'feeder-pole','Power pole','tiein',[.38,.38,7],[x,y,z-3.5],0,'W1 feeder');
    links.push({pkg:pi,mode:'power',fieldRoute:true,a:poles.at(-2),b:poles.at(-1)});
  }
  if (p.mine && p.openCore) {
    const {name,xyz:[x,y,z],line,socket,end}=p.mine;
    put(pi,name,'Miner Mk.2','extractor',[14,16,18],[x,y,z+9],0,'Limestone · Node 439_1 · 120/min');
    markers.push({pkg:pi,kind:'node',at:socket,socket:true,text:'439_1 · LIMESTONE'});
    markers.push({pkg:pi,kind:'node',at:end,socket:true,text:'ST-102 · RECEIVING'});
    const layer=pkgLines[pi];
    for(let i=1;i<line.length;i++){
      const a=line[i-1],b=line[i];
      (Math.abs(a[2]-b[2])>.1?layer.lifts:layer.belts).push(...a.map(r1),...b.map(r1));
    }
    PJ.fieldChecks.push('C1 open production floor installed. The original architecture drawings include the deferred enclosure.');
  }
}
function serviceWalk(pi,asBuilt) {
  for (const pad of asBuilt.pads)
    put(pi,'service-foot','Bearing','concrete',pad.small ? [4,4,2] : [8,8,4],pad.small ? [pad.center[0],pad.center[1],pad.center[2]+1] : pad.center,0,'Ground '+pad.ground+' m','structure');
  for (const {p:a,q:b,role} of asBuilt.members) {
    const [x,y,z] = b.map((n,i)=>n-a[i]), len = Math.hypot(x,y,z);
    const v = [0,-z,y,len+x], norm = Math.hypot(...v);
    put(pi,'service-'+role,role,'column',[r1(len),.55,.55],a.map((n,i)=>(n+b[i])/2),0,'Service · '+role,'structure',norm<1e-7?[0,0,1,0]:v.map(n=>n/norm));
  }
  for (const {x,y,z,yaw} of asBuilt.guards || [])
    put(pi,'service-guard','Guard rail','rack',[.1,4,1],[x,y,z+.5],yaw*Math.PI/180,'Edge protection','structure');
  for (const {kind,yaw=0,p:[x,y,z]} of asBuilt.path || []) {
    if (kind==='Stairs') {
      const az=yaw*Math.PI/180;
      for (let t=0;t<8;t++) put(pi,'tread','Stairs','apron',[.5,4,.2],[x+Math.cos(az)*(t/2-1.75),y+Math.sin(az)*(t/2-1.75),z+.15+t/2],az,'Access stairs','structure');
    } else if(kind==='Ramp' && yaw===0) {
      const pitch=-Math.atan2(2,4)/2;
      put(pi,'walk-ramp','Ramp','apron',[Math.hypot(4,2),4,.2],[x,y,z+.9],0,'Service ramp · east +2 m','structure',[0,Math.sin(pitch),0,Math.cos(pitch)]);
    } else put(pi,'walk','Landing','apron',[4,4,.2],[x,y,z-.1],0,'Service walk','structure');
  }
}
for (const p of PJ.packages) if (p.support?.installed)
  PJ.fieldChecks.push(p.support.name+' installed · '+p.support.pads+' footings and '+p.support.members+' members. '+(fieldIssue?'The material bill includes the frame.':'Materials exclude the installed frame.'));

for(const [pi,p] of PJ.packages.entries()) if(p.conveyor==='HUB-P1-BX'){
  const kit=JSON.parse(fs.readFileSync(path.join(run,'bx.json'),'utf8'));
  if(kit.name!==p.conveyor || JSON.stringify(p.ends)!==JSON.stringify([kit.start,kit.end])) throw Error('L-03 schedule mismatch');
  serviceWalk(pi,kit);
  put(pi,'bx-merge','Merger','node',[2,2,2],kit.merger,0,'BX · Mk.2 hall inlet · 120/min');
  markers.push({pkg:pi,kind:'node',at:kit.start,socket:true,text:'BX · BUFFER OUTLET'});
}
for(const [pi,p] of PJ.packages.entries()) if(p.conveyor==='HUB-P1-Coal'){
  const [kit,intake]=['coal','coal-intake'].map(n=>JSON.parse(fs.readFileSync(path.join(run,n+'.json'),'utf8')));
  const idx=PJ.packages.findIndex(k=>k.type==='power'&&k.along===p.id);
  const grid=PJ.packages[idx];
  if(kit.name!==p.conveyor || JSON.stringify(p.ends)!==JSON.stringify([kit.source,kit.end])
      || JSON.stringify(grid?.points)!==JSON.stringify(kit.poles))throw Error('L-01 schedule mismatch');
  serviceWalk(pi,kit);
  serviceWalk(pi,intake);
  put(pi,'coal-merge','Merger','node',[2,2,2],intake.merger,0,'Coal intake · two spare ports');
  for(const [x,y,z] of kit.poles.slice(1,-1))
    put(idx,'coal-pole','Mk.1 pole','tiein',[.38,.38,7],[x,y,z-3.5],0,'Coal mine · circuit 3');
  markers.push({pkg:pi,kind:'node',at:kit.end,socket:true,text:'COAL · Mk.1 INLET · 60/min'});
}
for(const [pi,p] of PJ.packages.entries()) if(p.conveyor==='HUB-P1-Quartz'){
  const kit=JSON.parse(fs.readFileSync(path.join(run,'quartz.json'),'utf8'));
  const idx=PJ.packages.findIndex(k=>k.type==='power'&&k.along===p.id);
  if(kit.name!==p.conveyor || JSON.stringify(p.ends)!==JSON.stringify([kit.start,kit.end])
      || JSON.stringify(PJ.packages[idx]?.points)!==JSON.stringify(kit.poles))throw Error('L-02 schedule mismatch');
  serviceWalk(pi,kit);
  put(pi,'quartz-merge','Merger','node',[2,2,2],kit.merger,0,'Raw quartz · west merger');
  for(const [x,y,z] of kit.poles.slice(1,-1))
    put(idx,'quartz-pole','Mk.1 pole','tiein',[.38,.38,7],[x,y,z-3.5],0,'Quartz mine · circuit 3');
  markers.push({pkg:pi,kind:'node',at:kit.end,socket:true,text:'QUARTZ · Mk.1 INLET · 60/min'});
}
for(const [pi,p] of PJ.packages.entries()) if(p.freight){
  const freight=JSON.parse(fs.readFileSync(path.join(run,'l2-freight.json'),'utf8'));
  const lines=pkgLines[pi]={belts:[],lifts:[],rails:[],pipes:[]};
  function draw(arr,pts){
    for(let i=1;i<pts.length;i++)arr.push(...pts[i-1].map(r1),...pts[i].map(r1));
  }
  for(const kit of freight.routes){
    serviceWalk(pi,kit);
    for(const line of kit.lines)draw(lines[line.kind],line.pts);
    if(kit.merger)put(pi,'freight-mix','Merger','node',[2,2,2],kit.merger,Math.PI,'Sheets + casings · car 2');
  }
  draw(lines.rails,freight.tracks[1]);
  const names={98:'HM-1 FREIGHT',96:'LOAD COPPER',93:'UNLOAD ALUMINUM',90:'P1 ALUMINUM WORKS',88:'LOAD ALUMINUM',85:'UNLOAD COPPER'};
  for(const station of freight.stations){
    const [x,y,z]=station.at,label=names[station.id.slice(-2)];
    put(pi,'l2-platform','Station deck','railbed',[16,32,1],[x,y,z-.5],station.yaw*Math.PI/180,label);
    markers.push({pkg:pi,kind:'node',at:[x,y,z+9],text:label});
  }
}
const pw = PJ.summary.power || {};
if (pw.source === 'grid' && pw.tieIn) {   // the grid tie-in: the existing line end the plan draws its power from
  const pi = PJ.packages.findIndex((p) => p.kind === 'link' && p.type === 'power' && p.from === 'GRID');
  const route = PJ.packages[pi];
  if (fieldIssue && route?.fieldRoute && !route.feeder) {
    const north=PJ.packages.some(p=>p.openCore&&p.mine);
    const text = route.to==='F-C4'?'North steel · Circuit 8':route.to==='F-R3'?'R2 west · Circuit 3':route.to==='F-N2'?'N1 tower · Circuit 3':route.to==='F-C3'?'W1 north · Circuit 3':route.to==='F-W1'?'P1 quartz branch · Circuit 3':route.to==='F-R2'?'West refinery pole · Circuit 3':route.to==='F-C2'?'C1 south · Circuit 3':north?'Circuit 3 · North feeder':'G3 · Circuit 3 · Connected feeder';
    if(north) for(const [x,y,z] of route.points.slice(1,-1))
      put(pi,'feeder-pole','Power pole','tiein',[.38,.38,7],[x,y,z-3.5],0,text);
    put(pi, 'grid-tiein', 'Grid tie-in', 'tiein', [.8,.8,.8], pw.tieIn, 0, text);
    markers.push({pkg:pi, kind:'tiein', at:pw.tieIn, socket:true, text});
  } else if (route?.fieldRoute) {
    const asBuilt = route.feeder && JSON.parse(fs.readFileSync(path.join(run, 'feeder.json'), 'utf8'));
    if (asBuilt) {
      if (asBuilt.name !== route.feeder || JSON.stringify(asBuilt.poles) !== JSON.stringify(route.points)
          || JSON.stringify(asBuilt.deck) !== JSON.stringify(route.deckCenters)) throw Error('Feeder schedules differ');
      if (route.feeder === 'HUB-P1-Feeder')
        markers.push({pkg:pi, kind:'hazard', at:[1234.25,560,131.2], text:'WEST LANDING · RADIATION OBSERVED · CHECK HUD'});
      serviceWalk(pi,asBuilt);
    }
    const status = asBuilt ? 'Installed' : 'Planned';
    for (const [x, y, z] of route.deckCenters || []) {
      put(pi, 'feeder-deck', status+' service deck', 'slab', [8, 8, 1], [x, y, z - 0.5], 0, status+' feeder support');
    }
    for (const [x, y, z] of route.points.slice(1, -1)) {
      const deck = route.deckCenters?.find(([dx, dy]) => Math.abs(x-dx)<4 && Math.abs(y-dy)<4);
      const h = deck && z > deck[2] ? z - deck[2] : rooftopDesign ? 7 : 6;
      put(pi, 'feeder-pole', status+' power pole', 'tiein', [0.38, 0.38, h], [x, y, z - h / 2], 0, status+' Mk.1 pole · socket ' + z + ' m');
    }
    put(pi, 'grid-socket', 'Station connection', 'tiein', [0.8, 0.8, 0.8], pw.tieIn, 0, rooftopDesign ? 'R2 west socket' : 'Station power socket');
    markers.push({ pkg: pi, kind: 'tiein', at: pw.tieIn, socket: true, text: rooftopDesign ? 'R2 · CIRCUIT 3 · PROPOSED FEEDER' : 'STATION · CIRCUIT ' + pw.circuit + ' · '+status.toUpperCase()+' FEEDER' });
  } else if (pi >= 0) {
    const tieLabel = `GRID TIE-IN · ${r1(pw.spareMW || 0)} MW planned`;
    put(pi, 'grid-tiein', 'Grid tie-in', 'tiein', [2, 2, 12], [pw.tieIn[0], pw.tieIn[1], (pw.tieIn[2] || 0) + 6], 0, tieLabel + ' · verify live reserve before connecting');
    markers.push({ pkg: pi, kind: 'tiein', at: [pw.tieIn[0], pw.tieIn[1], (pw.tieIn[2] || 0) + 14].map(r1), text: tieLabel });
  }
}

const southFile = path.join(run, 'g3.json');
const southIndex = PJ.packages.findIndex(p => p.id === 'PL-F-R1' && p.type === 'power');
if (southIndex >= 0 && fs.existsSync(southFile)) {
  const g = JSON.parse(fs.readFileSync(southFile, 'utf8'));
  const p = PJ.packages[southIndex], [x,y,z] = g.center;
  const info = fieldIssue ? 'G3 · 250 MW · circuit 3 · feeds R1' : 'G3 · proposed 250 MW · verify sustained supply before R1';
  put(southIndex,g.name,'G3 fuel generator','generator',[20,20,26.57],[x,y,z+13.285],g.yaw*Math.PI/180,info);
  for (const [px,py,pz] of g.power.slice(0,2))
    put(southIndex,'G3-pole','Mk.1 pole','tiein',[.38,.38,7],[px,py,pz-3.5],0,info);
  const lines = pkgLines[southIndex] ??= {belts:[],lifts:[],rails:[],pipes:[]};
  for (const run of [g.fieldPipe,g.run])
    for (let i=1;i<run.length;i++) lines.pipes.push(...run[i-1],...run[i]);
  links.push({pkg:southIndex,mode:'power',a:g.fieldWire[0],via:g.power.slice(0,2),b:g.power.at(-1),fieldRoute:true});
  markers.push({pkg:southIndex,kind:'tiein',at:[x,y,z+30],text:info});
  p.generationStudy = g;
  p.files = {...p.files,drawings:['site-cad/G3.png'],dxf:['site-cad/G3.dxf']};
  PJ.fieldChecks.push('G3 is a separate utility job. Its materials are outside the R1 hall and feeder totals.');
}
if (name==='o2' && fs.existsSync(path.join(run,'commission/verified-extractor.json')) &&
    fs.existsSync(path.join(run,'site-cad/O2.png'))) {
  const p=PJ.packages.find(pkg=>pkg.id==='F-O2');
  if (p) {
    p.files ??= {};
    p.files.drawings=['site-cad/O2.png','commission/o2-source.png',...(p.files.drawings||[])];
    p.files.dxf=['site-cad/O2.dxf',...(p.files.dxf||[])];
    PJ.fieldChecks.push('Node 458 extractor and west bypass installed. Extractor isolated. Crude line and plant proposed.');
  }
}
if (name==='n3' && fs.existsSync(path.join(run,'commission/water-asbuilt.json'))) {
  const p=PJ.packages.find(pkg=>pkg.id==='F-N3');
  const w=JSON.parse(fs.readFileSync(path.join(run,'commission/water-asbuilt.json'),'utf8'));
  if (!p || w.session!=='test' || w.placements.length!==2 || w.fill!==50) throw new Error('Review N3 well receipts');
  const pkg=PJ.packages.indexOf(p);
  p.files ??= {};
  p.files.drawings=['site-cad/N3-survey.png','site-cad/N3-flow.png','commission/N3-water.png','commission/N3-duty.png',...(p.files.drawings||[])];
  p.files.dxf=['site-cad/N3-survey.dxf','site-cad/N3-flow.dxf',...(p.files.dxf||[])];
  const installed=fs.existsSync(path.join(run,'commission/utilities-verified.json'));
  if (installed) {
    const read=k=>JSON.parse(fs.readFileSync(path.join(run,'commission',k+'.json'),'utf8'));
    const proof=read('utilities-verified'), hall=read('works'), header=read('gas-kit'), route=read('gas-profile');
    if(proof.gas.joints.length!==18 || proof.water.joints.length!==16 || proof.wires.length!==3 ||
       proof.checks[0].name!==header.name || proof.checks[0].count!==header.entities) throw Error('Review utility issue');
    const metres=v=>[v.x/100,v.y/100,v.z/100];
    const pipe=line=>{
      for(let i=1;i<line.length;i++)pkgLines[pkg].pipes.push(...line[i-1].map(r1),...line[i].map(r1));
    };
    serviceWalk(pkg,hall);
    serviceWalk(pkg,{members:header.members,pads:[]});
    for(const pad of header.pads)put(pkg,'header-base','Bearing','concrete',[4,4,4],pad.center,0,'Header footing','structure');
    for(const [x,y,z] of route.centers){
      put(pkg,'header-deck','Buffer platform','concrete',[8,8,1],[x,y,z-.5],0,'Nitrogen header','structure');
      put(pkg,'header-buffer','Nitrogen buffer','tank',[6,6,8],[x,y,z+4],0,'400 m³ nitrogen');
    }
    for(const {line}of hall.risers)pipe(line);
    for(const r of route.runs)pipe(r.probes.map(v=>v.p));
    for(const k of ['water-link','gas-outlet','gas-intake'])pipe(read('n3-'+k).preview.trace.map(metres));
    for(const k of ['lower','upper'])put(pkg,'water-lift','Pump Mk.1','machine',[3.4,1.2,3.5],
      metres(read('n3-'+k+'-lift').result.position_cm),0,'Water riser · 4 MW');
    const [x,y,z]=metres(read('n3-switchpost').result.position_cm);
    put(pkg,'water-post','Power pole','column',[.5,.5,7],[x,y,z+3.5],0,'N3 pump supply');
    for(const k of ['n3-lo-feed','n3-hi-feed','n3-post-feed','hall-feeder']){
      const [a,b]=read(k).sockets.map(metres);
      const feeder=links.find(l=>PJ.packages[l.pkg].id==='PL-F-N3');
      if(k==='hall-feeder'&&feeder)Object.assign(feeder,{a,b,fieldRoute:true});
      else links.push({pkg,mode:'power',a,b,fieldRoute:true});
    }
    p.fieldNote='Installed and producing. Water 81 via two Mk.1 pumps. Nitrogen 42 via three buffer platforms. Keep N2 on outlet 40.';
    p.files.drawings.unshift('commission/N3-startup.png','commission/N3-running.png','commission/N3-blender.png');
    if (fs.existsSync(path.join(run,'commission/n3-operating.json'))) {
      const op=read('n3-operating');
      if (op.rate!==3 || op.seconds<300 || Math.abs(op.arrivals-op.seconds/20)>1 || !(op.power>40 && op.power<42) ||
          Object.entries(op.inputs).length!==5 || Object.entries(p.facts.external).some(([key,input])=>Math.abs(op.inputs[key]-input.rate*1.25)>.001 || !Number.isFinite(op.inputs[key]))) {
        throw Error('Check N3 operating revision and installed recipes');
      }
      p.operation=op;
      p.title='North cooling hall · Installed 3/min · Original kit 2.4/min';
      p.what='Cooling System · 3/min installed · 2.4/min kit';
      p.fieldNote+=' Assembler 80%, blender 50%. Operating rates appear on PFD 02. Kit, fill lists and stage estimates retain the original settings.';
      p.files.drawings.unshift('site-cad/N3-operating.png');
      p.files.dxf.unshift('site-cad/N3-operating.dxf');
      PJ.siteDrawings.unshift('site-cad/N3-operating.png');
      if (fs.existsSync(path.join(run,'commission/n3-shift.json'))) {
        const shift=read('n3-shift');
        if (!(shift.seconds>=350 && shift.rate===3.3 && shift.minutes===220 &&
              shift.power>36 && shift.power<39 && Math.abs(shift.received-shift.seconds*.055)<=2)) {
          throw Error('Verify N3 temporary settings against receipts');
        }
        p.title='North cooling hall · 3/min continuous · 3.3/min trial';
        p.what='Cooling System · 3/min continuous · 3.3/min with stored gas';
        p.fieldNote+=' PFD 03 shows the temporary 55% blender setting for at most 220 game minutes. N2 at 10%. See telemetry for the current rate.';
        p.files.drawings.unshift('site-cad/N3-shift.png','site-cad/N3-dispatch.png');
        p.files.dxf.unshift('site-cad/N3-shift.dxf');
        PJ.siteDrawings.unshift('site-cad/N3-shift.png','site-cad/N3-dispatch.png');
      }
    }
    PJ.fieldChecks.push(p.fieldNote,proof.file+' · '+proof.hash.slice(0,12)+' · 34 verified joints. Original kit bill excludes field utilities. Stairs and glazing remain open.');
  } else {
  p.fieldNote='Water well installed on circuit 3. The cooling hall, pipe runs, support steel and hall feeder remain proposed.';
  PJ.fieldChecks.push(p.fieldNote,'Well 13 and outlet 81 verified in '+w.file+' · '+w.hash.slice(0,12)+'. Source fill only. Allow two pump positions for the water lift. The material list excludes the installed well and field works.');
  }
  for(const [i,a] of w.placements.entries()) {
    const [x,y,z]=a.at, size=i?[5,5,5.7]:[15,15,22.5];
    const label=i?'81 · Water outlet installed':'13 · Water core installed';
    groups.push({key:a.id,label,cat:'plan',shape:'box',role:'machine',size,color:'#47cee3',inst:[x,y,z+size[2]/2,0,0,0,1],info:[label],pkg:[pkg]});
  }
  markers.push({pkg,kind:'node',socket:true,text:installed?'81 · Connected to N3':'81 · Open socket · '+w.rate.toFixed(1)+' m³/min during fill',at:w.port});
  links.push({pkg,mode:'power',a:w.wire.pair[0],b:w.wire.pair[1],fieldRoute:true});
}
if (c5Built || c6Built) {
  const site=c6Built?'C6':'C5', id=site.toLowerCase(), node=c6Built?'514':'515';
  const read=k=>JSON.parse(fs.readFileSync(path.join(run,'commission',k+'.json'),'utf8'));
  const supply=c6Built && fs.existsSync(path.join(run,'commission/c6-operating.json'));
  const proof=read(supply?'c6-supplement':id+'-asbuilt'),feed=read('feed'),mine=read('mine');
  if(proof.wires.length!==(c6Built?2:4)||proof.path.length!==(c6Built?13:10)||proof.checks.reduce((n,v)=>n+v.count,0)!==(c6Built?707:795))throw Error('Review '+site+' receipts');
  const pi=PJ.packages.findIndex(p=>p.id==='F-'+site),p=PJ.packages[pi];
  const power=PJ.packages.findIndex(p=>p.id==='PL-F-'+site);
  const metres=v=>[v.x/100,v.y/100,v.z/100];
  for(const k of c6Built?['works','feed']:['works','north','south','feed']){
    const m=read(k);
    serviceWalk(pi,m);
    for(const {xyz:[x,y,z]}of m.roots.filter(r=>r.kind==='Build_PowerPoleMk1_C'))
      put(pi,id+'-pole','Power pole','tiein',[.38,.38,7],[x,y,z+3.5],0,site+' · circuit 3');
  }
  for(let i=1;i<feed.line.length;i++){
    const a=feed.line[i-1],b=feed.line[i];
    if(a.every((v,k)=>v===b[k]))continue;
    const vertical=Math.hypot(a[0]-b[0],a[1]-b[1])<.01 && Math.abs(a[2]-b[2])>1;
    (vertical?pkgLines[pi].lifts:pkgLines[pi].belts).push(...a.map(r1),...b.map(r1));
  }
  const [x,y,z]=metres(mine.result.position_cm);
  put(pi,id+'-miner',c6Built?'Miner Mk.2':'Miner Mk.1','extractor',c6Built?[14,6,18]:[6,10,18],[x,y,z+9],0,node+' · Copper ore '+(c6Built?240:120)+'/min');
  markers.push({pkg:pi,kind:'node',socket:true,text:node+' · '+site+' copper intake',at:[x,y,z]});
  const original=links.find(l=>l.pkg===power);
  for(const [i,w]of proof.wires.entries()){
    const [a,b]=w.sockets.map(metres);
    if(!i)Object.assign(original,{a,b,fieldRoute:true});
    else links.push({pkg:power,mode:'power',a,b,fieldRoute:true});
  }
  const sheet=c6Built?'site-cad/C6-survey':'site-cad/C5-services';
  p.files.drawings.unshift(sheet+'.png','commission/'+site+'-hall.png',...(c6Built?['commission/C6-mine.png']:[]));
  p.files.dxf.unshift(sheet+'.dxf');
  p.fieldNote=c6Built?
    'Installed on circuit 3. Pure node 514 feeds ST-101 through two lifts. '+(proof.fitted?'Powder recipe fitted. Check live output.':'CN-101 awaits Particle Enrichment at 80% clock. Smelters will stop when buffers fill.')+' Clear foliage and add access stairs.':
    'Installed on circuit 3. Node 515 feeds ST-101 via two lifts beneath C3. ST-102 supplies HM-1. Access stairs still required.';
  if(supply){
    const op=read('c6-operating');
    if(proof.pending!==1 || proof.fitted!=='Recipe_CopperDust_C' || op.seconds<600 || !(op.arrivals*60/op.seconds>=47) ||
       op.rate!==50 || op.power!==36 || op.inputs['Copper Ore']!==240 || op.inputs['W1 Copper Ingot']!==60)
      throw Error('Review CN-101 operating test');
    p.title='East copper works · 50/min with W1 · Original kit 40/min';
    p.what='Copper Powder · 50/min with W1 · 40/min on local ore';
    p.operation=op;
    p.fieldNote='Installed. CN-101 at 100% uses 240 ingots/min from local smelting and 60/min from W1 via Foreman and HM-1. Read the operating sheet first. The kit and survey show 80% without W1. Access stairs and foliage remain open.';
    p.files.drawings.unshift('site-cad/C6-supply.png');
    p.files.dxf.unshift('site-cad/C6-supply.dxf');
    PJ.siteDrawings.unshift('site-cad/C6-supply.png');
  }
  p.fieldCost=proof.total;
  PJ.fieldChecks.unshift(p.fieldNote,proof.source+' · '+proof.hash.slice(0,12)+' · '+(c6Built?710:800)+' placements including mine and field wires. Original tile BOM excludes the supports and field works.');
} else if (name==='c5-sheets') {
  const note='Design only. Confirm 515, ground, rail and W1 clearances, support steel, receiving dock and grid headroom. Preserve 513 for W1 and 514 for powder.';
  PJ.fieldChecks.push(note);
  for(const p of PJ.packages.filter(p=>p.kind==='site'))p.fieldNote=note;
}
if (!c6Built && name==='c6-powder') {
  const p=PJ.packages.find(pkg=>pkg.id==='F-C6');
  p.fieldNote='Design only. Unlock Particle Enrichment before building. Feed ST-101 directly from 514. Leave W1 and C5 in service. Check both lift connections and the power margin.';
  PJ.fieldChecks.unshift(p.fieldNote,'The 20 surveyed supports, mine, ore conveyor and field power are outside the tile bill. Prime with 240 ore from 514.');
  for (const [kind,ext] of [['drawings','png'],['dxf','dxf']]) {
    const file='site-cad/C6-survey.'+ext;
    if (fs.existsSync(path.join(run,file))) p.files[kind].unshift(file);
  }
}
if (c7Built) {
  const read=k=>JSON.parse(fs.readFileSync(path.join(run,'commission',k+'.json'),'utf8'));
  const proof=read('asbuilt'),works=read('works'),power=read('power');
  const pkg=PJ.packages.findIndex(p=>p.id==='F-C7'),p=PJ.packages[pkg];
  const hall=proof.stamps[0];
  if(!hall.feeder || hall.sockets!==36 || hall.wires!==5 || proof.stamps.length!==3 ||
     proof.stamps.reduce((n,v)=>n+Object.values(v.counts).reduce((a,b)=>a+b,0),0)!==works.entities)
    throw Error('Review C7 receipts');
  serviceWalk(pkg,works);
  for(const {xyz:[x,y,z]} of works.roots.filter(r=>r.kind==='Build_PowerPoleMk1_C'))
    put(pkg,'c7-pole','Power pole','tiein',[.38,.38,7],[x,y,z+3.5],0,'C7 · circuit 3');
  const [a,b]=power.sockets.map(v=>[v.x/100,v.y/100,v.z/100]);
  Object.assign(links.find(l=>PJ.packages[l.pkg].id==='PL-F-C7'),{a,b,fieldRoute:true});
  p.fieldCost={...works.cost,Desc_Cable_C:works.cost.Desc_Cable_C+power.charged.Desc_Cable_C};
  p.fieldNote='Installed at +176 m with three assemblies and one field feeder. AS-101 at 25%. ST-103 holds finished cubes. Foliage, stairs and glazing remain open.';
  p.files.drawings.unshift('site-cad/C7-field.png','commission/C7-dock.png','commission/C7-aisle.png');
  p.files.dxf.unshift('site-cad/C7-field.dxf');
  PJ.fieldChecks.unshift(p.fieldNote,proof.source+' · '+proof.hash.slice(0,12)+' · 352 paid placements. West R4, East R3 and Hall R4 replace the original tile set.');
} else if (name==='c7-cubes') {
  const p=PJ.packages.find(pkg=>pkg.id==='F-C7');
  p.fieldNote='Surveyed design. Twelve field supports, the feeder and lighting circuits will be issued with the assembled hall. Confirm Particle Enrichment before installation.';
  PJ.fieldChecks.unshift(p.fieldNote);
}
if (t1Built) {
  const read=k=>JSON.parse(fs.readFileSync(path.join(run,'commission',k+'.json'),'utf8'));
  const checks=[];
  for(const id of (t2Built?['T1','T2']:['T1'])){
    const prefix=id==='T1'?'':'t2/';
    const proof=read(prefix+'asbuilt'),hall=read(prefix+'works'),stamp=proof.stamps[0];
    const pkg=PJ.packages.findIndex(p=>p.id==='F-'+id), p=PJ.packages[pkg];
    if(stamp.name!==hall.name || stamp.sockets!==80 || stamp.wires!==10 || !stamp.feeder ||
       Object.values(stamp.counts).reduce((a,b)=>a+b,0)!==hall.entities ||
       hall.modelOrigin[1]!==p.at[1]) throw Error('Review '+id+' commissioning receipt');
    serviceWalk(pkg,hall);
    for(const {xyz:[x,y,z]} of hall.roots.filter(r=>r.kind==='Build_PowerPoleMk1_C'))
      put(pkg,id.toLowerCase()+'-pole','Power pole','tiein',[.38,.38,7],[x,y,z+3.5],0,id+' · circuit 3');
    const feeder=links.find(l=>PJ.packages[l.pkg].id==='PL-F-'+id);
    Object.assign(feeder,{a:[668,792.007,139.977],b:[hall.service[0],hall.service[1],hall.service[2]+7],fieldRoute:true});
    p.fieldNote=id+' installed on circuit 3. '+(id==='T2'?'Rocket line at 60% clock, 2 m north of design. Reserve the first 60 Turbo Motors for the HUB and accelerator. ':'Turbo Motor line at 32% clock. ')+'Operator supplied. Glazing, stairs and permanent freight access remain open.';
    const photos=id==='T1'?['exterior','docks','belts']:['exterior','docks','lines'];
    p.files.drawings.unshift(...photos.map(x=>'commission/'+id+'-'+x+'.png'));
    if(t2Built){
      p.files.drawings.unshift('site-cad/Propulsion.png');
      p.files.dxf.unshift('site-cad/Propulsion.dxf');
    }
    p.fieldCost={...stamp.cost};
    for(const [item,qty] of Object.entries(stamp.extra)) p.fieldCost[item]=(p.fieldCost[item]||0)+qty;
    checks.push(p.fieldNote,id+' verified in '+proof.source+' · '+proof.hash.slice(0,12)+' · '+(hall.entities+1)+' parts, 40 belt joints and one field feeder.');
  }
  if(!t2Built){
    const next=PJ.packages.find(p=>p.id==='F-T2');
    next.fieldNote='T2 rocket bay is a design only. Check ground and services before release.';
    checks.push(next.fieldNote);
  }
  PJ.fieldChecks.unshift(...checks,'Use the installed drawing for setout. The original tile bill excludes support steel and includes deferred glazing.');
} else if (name==='t1-propulsion') {
  const note='Design only. Verify five unresolved ground probes, foundations, manufacturer ports and west tower capacity. Run the motor and rocket bays in shifts.';
  PJ.fieldChecks.push(note);
  for(const p of PJ.packages.filter(p=>p.kind==='site'))p.fieldNote=note;
}
const sites = PJ.packages.filter((p) => p.kind === 'site');
const box = sites.reduce((b, p) => [Math.min(b[0], p.footprint?.x0 ?? p.at[0]), Math.min(b[1], p.footprint?.y0 ?? p.at[1]), Math.max(b[2], p.footprint?.x1 ?? p.at[0]), Math.max(b[3], p.footprint?.y1 ?? p.at[1])], [1e9, 1e9, -1e9, -1e9]);
if (fieldIssue && sites.some(p=>p.id==="F-C3")) box.splice(0,4,1274,-118,1550,28);
if(c6Built) box.splice(0,4,1350,10,1590,165);
if(c5Built) box.splice(0,4,1380,-112,1550,105);
if (name==='n3' && PJ.packages.some(p=>p.id==='F-N3' && p.fieldNote)) box.splice(0,4,812,810,1020,1005);
if (rooftopDesign) box.splice(0,4,680,-704,808,-664);
const plan = { name, ...PJ, extent: box.map(r1), center: [r1((box[0] + box[2]) / 2), r1((box[1] + box[3]) / 2), r1(sites.reduce((a, p) => a + p.at[2], 0) / Math.max(1, sites.length))],
  geometry: { groups: groups.map((g) => ({ ...g, n: g.info.length })), lines: pkgLines, outlines, labels, links, tiles: tileOutlines, markers } };
console.log(JSON.stringify({ ...publishPlan(run, vrun, plan), boxes: groups.reduce((a, g) => a + g.info.length, 0), groups: groups.length,
  lineSegments: Object.values(pkgLines).reduce((a, k) => a + Object.values(k).reduce((b, l) => b + l.length / 6, 0), 0), links: links.length, markers: markers.length }));
