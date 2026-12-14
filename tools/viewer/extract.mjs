// 3D viewer data from a save: buildings (shaped boxes and cylinders), foundations and walls, belts, pipes, hypertubes, rails,
// power lines, vehicles, resource nodes, labels, plus the analysis from savelib.mjs (item balance, production chains,
// inventory, factories) linked to the buildings. The save is untrusted data: it is only parsed.
// Usage: node extract.mjs <file.sav> <outdir> [--no-tiles] [--offline] [--grid 512]
// Building ids ("CPG9") come from savelib.tagBuildings (a registry, so they stay the same in later saves), as in save-info.mjs reports.
// Writes <outdir>/world.json, ground.json, analysis.json, map imagery (fetch_tiles.py) and terrain (terrain.py).
// Coordinates stay in the game's frame (metres; x east, y south, z up; quaternions as saved); the browser converts them.
import fs from 'node:fs';
import {getPriority, setPriority} from 'node:os';
import path from 'node:path';
import { spawnSync } from 'node:child_process';
import { fileURLToPath } from 'node:url';
import { parseSave, loadGameData, analyze, tagBuildings, cls, leaf, val, owner, posM, placedInstance } from '../planner/savelib.mjs';

const HERE = path.dirname(fileURLToPath(import.meta.url));
const ROOT = path.resolve(HERE, '../..');
// fallback world map image (Satisfactory Wiki, CC BY-NC-SA, content (c) Coffee Stain Studios; personal use, never commit)
const MAP_IMAGE = process.env.SF_MAP_IMAGE || path.join(ROOT, 'references/satisfactory-logistics-map/frontend/public/map.jpg');
const MAP = { west: -3246.98832031, east: 4253.01167969, north: -3750, south: 3750 };   // metres; the same square as the tiles

const argv = process.argv.slice(2);
// The save watcher starts this process while the game is running. Only
// lower the parser's priority, leaving the bot and HTTP requests responsive.
if (process.platform === 'linux' && argv.includes('--data-only') && getPriority() < 10) {
  try { setPriority(10); } catch (err) { console.warn('Background priority unavailable:',err.code); }
}
const [savePath, outDir] = argv;
if (!savePath || !outDir) { console.error('usage: node extract.mjs <file.sav> <outdir> [--no-tiles] [--offline] [--grid 512]'); process.exit(2); }
const opt = (k, d) => { const i = argv.indexOf(k); return i >= 0 ? argv[i + 1] : d; };
fs.mkdirSync(outDir, { recursive: true });

const ctx = parseSave(savePath);
const gd = loadGameData();
const tags = tagBuildings(ctx);
const A = analyze(ctx, gd, { tags });
const { objs, byName } = ctx;
const B = gd.gameData.buildings;

// --- geometry helpers (game frame, cm) ---
const rot = (q, v) => {   // v' = v + 2w(u x v) + 2u x (u x v)
  const ux = q.x, uy = q.y, uz = q.z, w = q.w;
  const cx = uy * v.z - uz * v.y, cy = uz * v.x - ux * v.z, cz = ux * v.y - uy * v.x;
  const dx = uy * cz - uz * cy, dy = uz * cx - ux * cz, dz = ux * cy - uy * cx;
  return { x: v.x + 2 * (w * cx + dx), y: v.y + 2 * (w * cy + dy), z: v.z + 2 * (w * cz + dz) };
};
const add = (a, b) => ({ x: a.x + b.x, y: a.y + b.y, z: a.z + b.z });
const num = (q) => ({ x: +q.x || 0, y: +q.y || 0, z: +q.z || 0, w: q.w === undefined ? 1 : +q.w || 0 });
const T = (o) => ({ p: num(o.transform?.translation || {}), q: num(o.transform?.rotation || { w: 1 }) });
const r1 = (v) => Math.round(v * 10) / 10;
const m3 = (v) => [r1(v.x / 100), r1(v.y / 100), r1(v.z / 100)];
const q4 = (q) => [q.x, q.y, q.z, q.w].map((v) => Math.round(v * 1e4) / 1e4);

// --- shapes: parts in the building's own frame, metres: o = [x, y, bottom z] offset from the pivot, s = [x, y, z] size ---
// Approximate (wiki sizes, rounded); the pivot is taken as the centre of the footprint on the floor.
const box = (w, l, h, o = [0, 0, 0], c) => ({ shape: 'box', s: [w, l, h], o, c });
const cyl = (d, h, o = [0, 0, 0], c) => ({ shape: 'cyl', s: [d, d, h], o, c });
const SHAPES = {
  Build_StandaloneWidgetSign_SmallVeryWide_C: [box(.12,4,.92,[0,0,-.46],'#217999')],
  Build_IndicatorPole_C: [cyl(.12,2),cyl(.28,1,[0,0,2],'#91d2ed')],
  Build_WorkBench_C: [box(3,1.6,1.3)],
  Build_SmelterMk1_C: [box(6, 9, 6), cyl(3, 9, [0, 2, 0])],
  Build_ConstructorMk1_C: [box(8, 10, 7)],
  Build_AssemblerMk1_C: [box(10, 15, 9), box(6, 6, 2.5, [0, 0, 9])],
  Build_FoundryMk1_C: [box(10, 9, 7), cyl(3, 9, [-2.5, 2, 0]), cyl(3, 9, [2.5, 2, 0])],
  Build_ManufacturerMk1_C: [box(18, 20, 10), box(10, 10, 3, [0, 0, 10])],
  Build_OilRefinery_C: [box(10, 20, 12), cyl(5, 31, [0, -5, 0])],
  Build_Packager_C: [box(8, 8, 9)], Build_Blender_C: [box(18, 16, 12), cyl(6, 15, [4, 3, 0])],
  Build_HadronCollider_C: [box(24, 38, 20), cyl(14, 32, [0, 6, 0])], Build_Converter_C: [box(16, 16, 12), cyl(8, 16)],
  Build_QuantumEncoder_C: [box(22, 48, 20)],
  Build_MinerMk1_C: [box(6, 10, 6, [0, -3, 0]), box(4, 4, 18)], Build_MinerMk2_C: [box(6, 10, 6, [0, -3, 0]), box(4, 4, 18)],
  Build_MinerMk3_C: [box(6, 10, 6, [0, -3, 0]), box(4, 4, 18)],
  Build_WaterPump_C: [box(20, 20, 6), cyl(6, 24, [0, 0, 0])], Build_OilPump_C: [box(8, 14, 6), box(4, 4, 16, [0, 2, 0])],
  Build_FrackingSmasher_C: [cyl(20, 10), cyl(8, 23)], Build_FrackingExtractor_C: [box(4, 4, 6)],
  Build_GeneratorCoal_C: [box(10, 26, 14), cyl(7, 36, [0, 8, 0])], Build_GeneratorFuel_C: [box(20, 20, 6), cyl(16, 27, [0, 0, 0])],
  Build_GeneratorBiomass_C: [box(8, 8, 7)], Build_GeneratorBiomass_Automated_C: [box(8, 8, 7)], Build_GeneratorIntegratedBiomass_C: [box(3, 3, 4)],
  Build_GeneratorNuclear_C: [box(36, 43, 20), cyl(30, 49, [0, 4, 0])], Build_GeneratorGeoThermal_C: [box(20, 20, 30)],
  Build_PowerStorageMk1_C: [box(6, 6, 12)],
  Build_StorageContainerMk1_C: [box(5, 10, 4)], Build_StorageContainerMk2_C: [box(5, 10, 8)], Build_StoragePlayer_C: [box(2, 2, 2)],
  Build_PipeStorageTank_C: [cyl(8, 11)], Build_IndustrialTank_C: [cyl(16, 14)], Build_CentralStorage_C: [box(8, 8, 8)],
  Build_TruckStation_C: [box(22, 18, 1), box(10, 18, 10, [6, 0, 0])],
  Build_TrainStation_C: [box(16, 38, 1.5), box(10, 24, 10, [0, 0, 1.5])],
  Build_TrainDockingStation_C: [box(16, 38, 1.5), box(10, 30, 8, [0, 0, 1.5])], Build_TrainDockingStationLiquid_C: [box(16, 38, 1.5), cyl(10, 9, [0, 0, 1.5])],
  Build_TrainPlatformEmpty_C: [box(16, 38, 1.5)], Build_TrainPlatformEmpty_02_C: [box(16, 38, 1.5)],
  Build_DroneStation_C: [box(24, 24, 9)], Build_PipeHyperStart_C: [box(4, 6, 4)],
  Build_SpaceElevator_C: [box(54, 54, 12), cyl(26, 40, [0, 0, 12]), cyl(10, 110, [0, 0, 0])],
  Build_TradingPost_C: [box(22, 13, 8), box(8, 8, 4, [0, 0, 8])], Build_Mam_C: [box(10, 14, 8)], Build_Workshop_C: [box(6, 8, 4)],
  Build_ResourceSink_C: [box(16, 13, 10), cyl(10, 20, [0, -2, 0])], Build_ResourceSinkShop_C: [box(4, 6, 6)],
  Build_PowerPoleMk1_C: [cyl(0.6, 7)], Build_PowerPoleMk2_C: [cyl(0.7, 9)], Build_PowerPoleMk3_C: [cyl(0.9, 13)], Build_PowerTower_C: [box(3, 3, 30)],
  Build_PowerSwitch_C: [box(2, 2, 3)], Build_PriorityPowerSwitch_C: [box(2, 2, 3)],
  // vehicles: length along x (forward)
  BP_Locomotive_C: [box(18, 4, 5)], BP_FreightWagon_C: [box(17, 4, 4.5)], BP_Truck_C: [box(10, 4, 4.5)], BP_Tractor_C: [box(6, 3, 3.5)],
  BP_Explorer_C: [box(5, 3, 3)], BP_Golfcart_C: [box(3, 2, 2)], BP_GolfcartGold_C: [box(3, 2, 2)],
};
const SMALL = /^Build_(ConveyorAttachment|PipelinePump|PipelineJunction|Valve|PipelineMk2Junction)/;   // 2 x 2 x 2 m
const AS_LINE = /^Build_(ConveyorBelt|ConveyorLift|Pipeline(Mk2)?(NoIndicator)?_C|PipeHyper_C|RailroadTrack|PowerLine)/;
const SKIP = /^Build_(VehiclePath|ConveyorPole|ConveyorPoleStackable|ConveyorPoleWall|ConveyorCeilingAttachment|PipelineSupport|PipeSupportStackable|PipelineSupportWall|PipeHyperSupport|HyperPoleStackable|Ladder|PipelineFlowIndicator|HubTerminal|WorkBenchIntegrated|StorageIntegrated|Locker|Potty|PowerPoleWall)/i;
const VEHICLE = /^BP_(Locomotive|FreightWagon|Truck|Tractor|Explorer|Golfcart|GolfcartGold)_C$/;

const CAT = (c) => {
  if (VEHICLE.test(c)) return 'vehicles';
  if (/Smelter|Constructor|Assembler|Foundry|Manufacturer|OilRefinery|Packager|Blender|HadronCollider|Converter|QuantumEncoder/.test(c)) return 'production';
  if (/Miner|WaterPump|OilPump|Fracking/.test(c)) return 'extraction';
  if (/Generator|PowerStorage|PowerPole|PowerTower|PowerSwitch/.test(c)) return 'power';
  if (/Storage|Tank|CentralStorage/.test(c)) return 'storage';
  if (/Train|Truck|Drone|PipeHyperStart/.test(c)) return 'transport';
  if (/ConveyorAttachment|Pipeline|Valve/.test(c)) return 'logistics';
  if (/SpaceElevator|TradingPost|Mam|Workshop|ResourceSink/.test(c)) return 'special';
  return 'other';
};
const COLOR = {
  Build_SmelterMk1_C: '#c8743a', Build_FoundryMk1_C: '#a85a2c', Build_ConstructorMk1_C: '#e89a45', Build_AssemblerMk1_C: '#e8b545',
  Build_ManufacturerMk1_C: '#d9534f', Build_OilRefinery_C: '#8a6bbf', Build_Packager_C: '#b98ad8', Build_Blender_C: '#6f8fd8',
  Build_GeneratorCoal_C: '#e0c040', Build_GeneratorFuel_C: '#f0a030', Build_PowerPoleMk1_C: '#d8c68a', Build_PowerPoleMk2_C: '#d8c68a', Build_PowerPoleMk3_C: '#d8c68a',
  production: '#e89a45', extraction: '#5fb760', power: '#f0d040', storage: '#9a7fd1', transport: '#d25f5f', logistics: '#4aa3df',
  special: '#f4f4f4', vehicles: '#35c8d8', other: '#9aa0a6',
};
const dname = (c) => B[c]?.displayName || c.replace(/^(Build|BP)_|_C$/g, '').replace(/_/g, ' ');

// --- boxes ---
const groups = [], gIndex = new Map();
const refs = new Map();   // actor instanceName -> [[group, instance], ...]
function put(key, label, cat, color, shape, size, center, q, info, id) {
  let gi = gIndex.get(key);
  if (gi === undefined) { gi = groups.length; gIndex.set(key, gi); groups.push({ key, label, cat, color, shape, size, inst: [], info: [] }); }
  const g = groups[gi];
  g.inst.push(...m3(center), ...q4(q));
  g.info.push(info);
  if (id) { if (!refs.has(id)) refs.set(id, []); refs.get(id).push([gi, g.info.length - 1]); }
}
const lines = { belts: [], lifts: [], pipes: [], hyper: [], rails: [], power: [] };
// lineInfo[kind]: [segments, label] runs, one per piece, so the viewer can say what a hovered line is
const lineInfo = { belts: [], lifts: [], pipes: [], hyper: [], rails: [], power: [] };
const polyline = (arr, pts, label) => {
  for (let i = 0; i + 1 < pts.length; i++) arr.push(...m3(pts[i]), ...m3(pts[i + 1]));
  const k = Object.keys(lines).find((x) => lines[x] === arr), n = Math.max(0, pts.length - 1);
  if (!n) return;
  let L = 0; for (let i = 0; i + 1 < pts.length; i++) L += Math.hypot(pts[i + 1].x - pts[i].x, pts[i + 1].y - pts[i].y, pts[i + 1].z - pts[i].z) / 100;
  lineInfo[k].push([n, `${label} · ${L >= 1000 ? (L / 1000).toFixed(2) + ' km' : Math.round(L) + ' m'}`]);
};
function spline(o) {
  const { p, q } = T(o);
  const pts = (val(o, 'mSplineData', []) || []).map((v) => ({
    L: num(v.properties.Location.value), A: num(v.properties.ArriveTangent.value), D: num(v.properties.LeaveTangent.value) }));
  const out = [];
  for (let i = 0; i + 1 < pts.length; i++) {
    const p0 = pts[i].L, m0 = pts[i].D, p1 = pts[i + 1].L, m1 = pts[i + 1].A;
    const n = Math.max(1, Math.min(24, Math.ceil(Math.hypot(p1.x - p0.x, p1.y - p0.y, p1.z - p0.z) / 400)));
    for (let k = i === 0 ? 0 : 1; k <= n; k++) {
      const t = k / n, t2 = t * t, t3 = t2 * t;
      const a = 2 * t3 - 3 * t2 + 1, b = t3 - 2 * t2 + t, c = -2 * t3 + 3 * t2, d = t3 - t2;
      out.push(add(p, rot(q, { x: a * p0.x + b * m0.x + c * p1.x + d * m1.x, y: a * p0.y + b * m0.y + c * p1.y + d * m1.y, z: a * p0.z + b * m0.z + c * p1.z + d * m1.z })));
    }
  }
  return out;
}
const height = (c) => Math.max(...(SHAPES[c] || [box(2, 2, 2)]).map((s) => s.o[2] + s.s[2]));
const wireEnd = (o, port) => {
  const c = cls(o), { p, q } = T(o), h = height(c);
  // Measured component offsets in local cm. Towers have separate
  // high-voltage and distribution connections.
  if (c === 'Build_PowerTower_C' && ['PowerTowerConnection','PowerConnection'].includes(port))
    return add(p, rot(q, { x: 0, y: 0, z: port === 'PowerTowerConnection' ? 2770 : 1210 }));
  if (c === 'Build_FrackingSmasher_C' && port === 'FGPowerConnection1')
    return add(p, rot(q, { x: 0, y: -405.72, z: 1153.45 }));
  return add(p, rot(q, { x: 0, y: 0, z: (/PowerPole|PowerTower/.test(c) ? h : h * 0.6) * 100 }));
};

const machineById = new Map(A.machines.map((m) => [m.id, m]));
const tagTop = new Map();   // instanceName -> where its id label goes (m, game frame): just over the building
const unknown = {};
// footprints for the terrain (terrain.py): floors = foundation tops, feet = bottoms of buildings and rails; [x, y, z, half w, half l, yaw]
const floors = [], feet = [];
const yaw = (q) => Math.atan2(2 * (q.w * q.z + q.x * q.y), 1 - 2 * (q.y * q.y + q.z * q.z));
const foot = (arr, p, z, hw, hl, a) => arr.push([r1(p.x / 100), r1(p.y / 100), r1(z / 100), r1(hw), r1(hl), Math.round(a * 1000) / 1000]);
for (const o of objs) {
  const c = cls(o);
  if (!(c.startsWith('Build_') || VEHICLE.test(c)) || SKIP.test(c)) continue;
  if (AS_LINE.test(c)) {
    if (/^Build_ConveyorBelt/.test(c)) polyline(lines.belts, spline(o), dname(c));
    else if (/^Build_ConveyorLift/.test(c)) {
      const { p, q } = T(o), tt = val(o, 'mTopTransform', null)?.properties?.Translation?.value;
      if (tt) polyline(lines.lifts, [p, add(p, rot(q, num(tt)))], dname(c));
    } else if (/^Build_Pipeline/.test(c)) polyline(lines.pipes, spline(o), dname(c));
    else if (c === 'Build_PipeHyper_C') polyline(lines.hyper, spline(o), 'Hypertube');
    else if (/^Build_RailroadTrack/.test(c)) { const sp = spline(o); polyline(lines.rails, sp, `Railway (the save) · z ${Math.round(sp[0]?.z / 100)}–${Math.round(sp[sp.length - 1]?.z / 100)} m`); for (const pt of sp) foot(feet, pt, pt.z, 2.5, 2.5, 0); }
    else if (c === 'Build_PowerLine_C') {
      const ends = ['source', 'target'].map((k) => o.specialProperties?.[k]?.pathName).map((pn) => pn && byName.get(owner(pn)));
      const nm = (e) => machineById.get(e.instanceName)?.tag || dname(cls(e));
      if (ends[0] && ends[1]) polyline(lines.power, ends.map((v,i) => wireEnd(v,
        o.specialProperties[i ? 'target' : 'source'].pathName.split('.').at(-1))), `Power line ${nm(ends[0])} – ${nm(ends[1])}`);
    }
    continue;
  }
  const parts = SHAPES[c] || (SMALL.test(c) ? [box(2, 2, 2)] : null);
  if (!parts) unknown[c] = (unknown[c] || 0) + 1;
  const { p, q } = T(o);
  const cat = CAT(c), m = machineById.get(o.instanceName);
  if (cat !== 'vehicles') { const s0 = (parts || [box(2, 2, 2)])[0]; foot(feet, add(p, rot(q, { x: s0.o[0] * 100, y: s0.o[1] * 100, z: 0 })), p.z, Math.max(0.5, s0.s[0] / 2), Math.max(0.5, s0.s[1] / 2), yaw(q)); }
  const tg = tags.get(o.instanceName);
  if (tg) tagTop.set(o.instanceName, m3(add(p, { x: 0, y: 0, z: (height(c) + 1.2) * 100 })));
  const sign = c === 'Build_StandaloneWidgetSign_SmallVeryWide_C' &&
    val(o,'mPrefabTextElementSaveData',[]).find(t=>t.properties?.ElementName?.value==='Name')?.properties?.Text?.value;
  const info = (tg ? `${tg} · ` : '') + (typeof sign==='string' && sign ? sign + ' · saved sign' : m ? `${dname(c)}: ${m.recipe}` : dname(c));
  (parts || [box(2, 2, 2)]).forEach((s, i) => {
    const center = add(p, rot(q, { x: s.o[0] * 100, y: s.o[1] * 100, z: (s.o[2] + s.s[2] / 2) * 100 }));
    put(`${c}#${i}`, dname(c), cat, s.c || COLOR[c] || COLOR[cat], s.shape, s.s, center, q, info, o.instanceName);
  });
}

// Local +X runs along beams and uphill on access flights. The saved pivot is
// the start of a beam or the XY midpoint and low walking elevation of a flight.
function accessPart(c, inst, p, q) {
  const piece = (size, x, y, z, color = '#8499ac') => {
    const mid = add(p, rot(q, { x: x*100, y: y*100, z: z*100 }));
    put(c+'#'+size.join('/')+color, dname(c), 'structure', color, 'box', size, mid, q, dname(c));
  };
  if (c === 'Build_Beam_C') {
    const length = inst.instanceSpecificData?.properties?.BeamLength?.value / 100;
    if (!Number.isFinite(length) || length <= 0) return false;
    piece([length, 1, 1], length/2, 0, 0, '#61788a');
    return true;
  }
  const guard = (x,y,side) => {
    piece(side ? [4,.08,.1] : [.08,4,.1],x,y,1.05,'#e1ae58');
    for (const d of [-1.91,1.91]) piece([.08,.08,1.05],x+(side?d:0),y+(side?0:d),.525);
  };
  if (c === 'Build_Railing_01_C') { guard(0,0,false); return true; }
  const kind = c.match(/^Build_Catwalk(Straight|T|Corner|Stairs|Ramp)_C$/)?.[1];
  if (!kind) return false;
  const rise = kind === 'Stairs' ? 4 : kind === 'Ramp' ? 2 : 0;
  const n = rise ? 16 : 1;
  for (let i=0;i<n;i++) {
    const x = -2+(i+.5)*4/n, z = rise*(i+.5)/n;
    piece([4/n,4,.18],x,0,z-.09);
    if (rise) for (const y of [-1.95,1.95]) {
      piece([4/n,.08,.12],x,y,z+1.05,'#e1ae58');
      if (i%5===0) piece([.08,.08,1.05],x,y,z+.525);
    }
  }
  if (kind === 'T' || kind === 'Corner') guard(1.95,0,false);
  if (kind === 'Straight' || kind === 'Corner') guard(0,-1.95,true);
  if (kind === 'Straight') guard(0,1.95,true);
  foot(floors,p,p.z+rise*50,2,2,yaw(q));
  return true;
}

// lightweight buildables (foundations, walls, ramps; stored apart from the actors since 1.0)
const lw = objs.find((o) => cls(o) === 'FGLightweightBuildableSubsystem');
for (const t of lw?.specialProperties?.buildables || []) {
  const c = leaf(t.typeReference?.pathName);
  let size = [4, 4, 1], anchor = 'center', color = '#8c939c', m;
  if ((m = c.match(/(Foundation|Ramp|Roof|QuarterPipe)[A-Za-z_]*?(\d+)x(\d+)/))) size = [+m[2], +m[2], +m[3]];
  else if ((m = c.match(/Wall[A-Za-z_]*?(\d+)x(\d+)/))) { size = [0.5, +m[1], +m[2]]; anchor = 'bottom'; color = '#b4bac1'; }   // a wall runs along its local Y (checked: walls on foundation edges)
  else if (/Foundation/.test(c)) size = [8, 8, 4];
  else if (!/^Build_(Catwalk(Straight|T|Corner|Stairs|Ramp)|Railing_01|Beam)_C$/.test(c))
    unknown[c] = (unknown[c] || 0) + (t.instances?.filter(placedInstance).length || 0);
  for (const inst of t.instances || []) {
    if (!placedInstance(inst)) continue;
    const p = num(inst.transform.translation), q = num(inst.transform.rotation);
    if (accessPart(c, inst, p, q)) continue;
    const center = anchor === 'bottom' ? add(p, rot(q, { x: 0, y: 0, z: size[2] * 50 })) : p;
    put(c, dname(c), 'structure', color, 'box', size, center, q, dname(c));
    if (anchor === 'center') foot(floors, p, p.z + size[2] * 50, size[0] / 2, size[1] / 2, yaw(q));
  }
}

// --- labels: landmarks, named stations, factories, you ---
const labels = [];
const lbl = (text, o, prio, dz = 6) => { const { p } = T(o); labels.push({ text, at: m3(add(p, { x: 0, y: 0, z: (height(cls(o)) + dz) * 100 })), prio }); };
const stationName = new Map();
for (const o of objs) {
  if (!/StationIdentifier$/.test(cls(o))) continue;
  const st = val(o, 'mStation', null)?.pathName, nm = val(o, 'mStationName', null);
  const text = nm?.value || (typeof nm === 'string' ? nm : null);
  if (st && text) stationName.set(st, text);
}
for (const o of objs) {
  const c = cls(o);
  if (c === 'Build_TradingPost_C') lbl('HUB', o, 10);
  else if (c === 'Build_SpaceElevator_C') lbl('Space Elevator', o, 9);
  else if (c === 'Build_Mam_C') lbl('MAM', o, 5);
  else if (c === 'Build_ResourceSink_C') lbl('AWESOME Sink', o, 4);
  else if (c === 'Build_TrainStation_C') lbl(`🚉 ${stationName.get(o.instanceName) || 'Train station'}`, o, 7);
  else if (c === 'Build_TruckStation_C') lbl(`🚚 ${stationName.get(o.instanceName) || 'Truck station'}`, o, 6);
}
const me = objs.find((o) => cls(o) === 'Char_Player_C');
if (me) { const { p, q } = T(me); put('player', 'You', 'player', '#ff3df2', 'cyl', [1.6, 1.6, 2], add(p, { x: 0, y: 0, z: 0 }), q, 'You (where the save was made)'); labels.push({ text: '★ You', at: m3(add(p, { x: 0, y: 0, z: 600 })), prio: 8 }); }
for (const f of A.factories.slice(0, 12)) labels.push({ text: `${f.id}: ${f.name}`, at: [f.center[0], f.center[1], f.center[2] + 30], prio: 3, factory: f.id });

// --- resource nodes (all on the map), marked used when a miner or extractor sits on them ---
const used = new Set(A.machines.map((m) => m.node).filter(Boolean));
const RES = { Desc_OreIron_C: 'Iron Ore', Desc_OreCopper_C: 'Copper Ore', Desc_Stone_C: 'Limestone', Desc_Coal_C: 'Coal', Desc_OreGold_C: 'Caterium Ore',
  Desc_RawQuartz_C: 'Raw Quartz', Desc_Sulfur_C: 'Sulfur', Desc_OreBauxite_C: 'Bauxite', Desc_OreUranium_C: 'Uranium', Desc_SAM_C: 'SAM',
  Desc_LiquidOil_C: 'Crude Oil', Desc_NitrogenGas_C: 'Nitrogen Gas', Desc_Water_C: 'Water', Desc_Geyser_C: 'Geyser' };
const nodes = gd.resourceNodes.filter((n) => n.kind !== 'frackingCore').map((n) => ({
  id: n.id, item: RES[n.resourceClass] || (n.kind === 'geyser' ? 'Geyser' : n.resourceClass?.replace(/^Desc_|_C$/g, '') || n.kind),
  purity: n.purity || 'normal', kind: n.kind, used: used.has(n.id), at: [r1(n.x / 100), r1(n.y / 100), r1(n.z / 100)] }));

// smart / programmable splitter rules: [[output, item], ...]; outputs named as the connectors in the save (Output1..3)
function sortRules(o) {
  const OUT = ['Output1', 'Output2', 'Output3'];
  return (val(o, 'mSortRules', []) || []).map((r) => {
    const it = leaf(r.properties?.ItemClass?.value?.pathName || '');
    const name = { Desc_Wildcard_C: 'Any', Desc_Overflow_C: 'Overflow', Desc_None_C: 'None', Desc_AnyUndefined_C: 'Any undefined' }[it]
      || gd.gameData.items[it]?.displayName || gd.gameData.resources?.[it]?.displayName || it.replace(/^Desc_|_C$/g, '');
    return [OUT[r.properties?.OutputIndex?.value ?? 0] || `output ${r.properties?.OutputIndex?.value}`, name];
  });
}

// --- production and inventory, linked to the 3D instances ---
const hubRefs = [...refs.entries()].find(([k]) => /TradingPost/.test(k))?.[1] || [];
const fOf = new Map(); for (const f of A.factories) for (const id of f.machines) fOf.set(id, f.id);
const prod = {
  power: A.power,
  machines: A.machines.map((m) => ({ ref: refs.get(m.id) || [], tag: m.tag, top: tagTop.get(m.id), name: m.name, kind: m.kind, recipe: m.recipe, util: m.util, clock: m.clock,
    state: m.state, network: m.network, in: m.in.map(([i, r, u]) => [i, r1(r), u]), out: m.out.map(([i, r, u]) => [i, r1(r), u]), buffer: m.buffer || {},
    factory: fOf.get(m.id) || null, at: m.pos })),
  balance: A.balance, factories: A.factories.map((f) => ({ ...f, machines: undefined, n: f.machines.length })),
  containers: A.inventory.containers.map((c) => ({ ref: refs.get(c.id) || (c.class === 'Build_StorageIntegrated_C' ? hubRefs : []), tag: c.tag, top: tagTop.get(c.id),
    name: c.name, items: c.items, at: c.pos })),
  totals: A.inventory.totals,
  networks: A.fluidNetworks,
  // everything else with an id: splitters, mergers, pumps, valves, junctions, the HUB, sinks, vehicles, hypertube entrances
  others: objs.filter((o) => tags.has(o.instanceName) && !machineById.has(o.instanceName) && !A.inventory.containers.some((c) => c.id === o.instanceName))
    .map((o) => ({ ref: refs.get(o.instanceName) || [], tag: tags.get(o.instanceName), top: tagTop.get(o.instanceName), name: dname(cls(o)), cat: CAT(cls(o)), at: posM(o),
      rules: cls(o) === 'Build_ConveyorAttachmentSplitterSmart_C' || cls(o) === 'Build_ConveyorAttachmentSplitterProgrammable_C' ? sortRules(o) : undefined })),
};

// --- ground samples for the terrain: things that sit on the ground ---
const GROUND = /^(BP_(CreatureSpawner|DropPod|CrashSiteDebris|ResourceDeposit|BerryBush|NutBush|Shroom_01|SporeFlower|FrackingSatellite|FrackingCore|ResourceNodeGeyser|ResourceNode|MercerShrine|WAT1|WAT2|Crate)_C|Char_(Hog|AlphaHog|CliffHog|NuclearHog|SpitterForestAlpha|CrabHatcher|BigCrabHatcher|NonFlyingBird)_C)$/;
const ground = [];
for (const n of gd.resourceNodes) ground.push([n.x / 100, n.y / 100, n.z / 100]);
for (const n of gd.collectibles || []) ground.push([n.x / 100, n.y / 100, n.z / 100]);
for (const n of gd.lootPickups || []) ground.push([n.x / 100, n.y / 100, n.z / 100]);
for (const o of objs) if (GROUND.test(cls(o))) { const { p } = T(o); ground.push([p.x / 100, p.y / 100, p.z / 100]); }
const waterLevels = A.machines.filter((m) => m.class === 'Build_WaterPump_C').map((m) => m.pos);

// base extent (for the detailed texture and terrain patch): buildings, not far outposts' poles
const pts = A.machines.map((m) => m.pos).concat(A.inventory.containers.map((c) => c.pos));
const xs = pts.map((p) => p[0]).sort((a, b) => a - b), ys = pts.map((p) => p[1]).sort((a, b) => a - b);
const base = xs.length ? [xs[0] - 600, ys[0] - 600, xs[xs.length - 1] + 600, ys[ys.length - 1] + 600].map(Math.round) : null;

const h = A.header, u = A.unlocks;
const world = {
  meta: { session: h.session, saved: h.saved, play: h.play, file: h.file, tier: u.tier, designer: u.designer, spaceElevator: u.spaceElevator,
    power: A.power, mods: h.mods, hub: A.where.hubM, player: A.where.playerM, baseExtent: base, unknownClasses: unknown },
  map: { ...MAP, image: 'map.jpg', credit: 'Map: satisfactoryinteractivemap.com terrain tiles / Satisfactory Wiki; game content © Coffee Stain Studios' },
  groups: groups.map((g) => ({ ...g, n: g.info.length })), lines, lineInfo, labels, nodes, prod, waterLevels,
};
fs.writeFileSync(path.join(outDir, 'world.json'), JSON.stringify(world));
fs.writeFileSync(path.join(outDir, 'ground.json'), JSON.stringify({ points: ground, waterLevels, floors, feet, base, nodes: nodes.map((n) => n.at) }));
fs.writeFileSync(path.join(outDir, 'analysis.json'), JSON.stringify(A));
// Existing viewer runs already have the map imagery and terrain mesh.
if (argv.includes('--data-only')) process.exit(0);

const py = path.join(ROOT, 'tools/planner/.venv/bin/python');
const PY = fs.existsSync(py) ? py : 'python3';
const run = (args) => { const r = spawnSync(PY, ['-I', ...args], { encoding: 'utf8' }); process.stdout.write(r.stdout || ''); process.stderr.write(r.stderr || ''); return r.status === 0; };
let tiles = false;
if (!argv.includes('--no-tiles')) {
  tiles = run([path.join(HERE, 'fetch_tiles.py'), outDir, '--zoom', '4', ...(base ? ['--patch', base.join(','), '--patch-zoom', '5'] : []), ...(argv.includes('--offline') ? ['--offline'] : [])]);
}
// fallback imagery when the tiles are not there (offline, first run with --no-tiles)
if (!fs.existsSync(path.join(outDir, 'tiles.json')) && fs.existsSync(MAP_IMAGE)) fs.copyFileSync(MAP_IMAGE, path.join(outDir, 'map.jpg'));
const terr = run([path.join(HERE, 'terrain.py'), outDir, '--grid', opt('--grid', '512')]);
console.log(JSON.stringify({ boxes: groups.reduce((a, g) => a + g.info.length, 0), groups: groups.length, lineSegments: Object.values(lines).reduce((a, l) => a + l.length / 6, 0),
  labels: labels.length, nodes: nodes.length, machines: prod.machines.length, containers: prod.containers.length, factories: prod.factories.length, ids: tags.size,
  groundSamples: ground.length, unknownClasses: unknown, tiles, terrain: terr }));
