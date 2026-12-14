#!/usr/bin/env node
// tile-bp.mjs: turn a layout model (layout.py JSON) into Satisfactory blueprints, one per composite tile, plus manifest.json,
// an assembled whole-building blueprint (for experiments; larger than any Blueprint Designer) and an offline verification.
// Usage: node tile-bp.mjs <layout.json> <outDir> [--slab concrete|ficsit] [--no-assembled] [--native-costs]
// --slab: the foundation material; default: concrete when the unlock basis has it, else the FICSIT foundation (same cost).
//
// Frames. Layout: metres, origin at the building SW corner at L1 floor level, X east, Y north, Z up, element z local to its floor.
// Blueprint: centimetres, origin at the tile centre (x = y = 0) with the slab top at z = 0. Model X/Y map straight onto
// Unreal X/Y; Unreal +Y is south on the in-game compass, so the built factory is the N-S mirror image of the drawings
// (internally consistent: every piece and port offset was measured in Unreal's own frame).
// Pieces are cloned from community blueprints (read by path only). The output header is SCIM #10327 (save version 52).
import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
import * as K from './bp-kit.mjs';
import { PIPE_BEND_R, pipeSpline, setPipeSpline } from './pipe-spline.mjs';
import { loadGameData } from './savelib.mjs';
import { stampCost } from './blueprint-cost.mjs';

const argv = process.argv.slice(2);
const flag = (n) => argv.includes(n);
const opt = (n, d) => (argv.includes(n) ? argv[argv.indexOf(n) + 1] : d);
const [layoutPath, outDir] = argv.filter((a, i) => !a.startsWith('--') && !(i > 0 && argv[i - 1] === '--slab'));
if (!layoutPath || !outDir) { console.error('usage: node tile-bp.mjs <layout.json> <outDir> [--slab concrete|ficsit] [--no-assembled] [--native-costs]'); process.exit(2); }
const SLAB = opt('--slab', null);   // null: from the unlock basis (below)
const nativeCosts = flag('--native-costs');
const costBuildings = nativeCosts ? loadGameData().gameData.buildings : null;
let recipeTable;
// A block keeps all four physical Manufacturer sockets in the CAD. Only
// introduce a spare port when both the recipe and assigned inputs agree.
function processInputs(m) {
  if (m.class !== 'Build_ManufacturerMk1_C' || !Array.isArray(m.io?.in)) return m.in;
  recipeTable ??= loadGameData().gameData.recipes;
  const r = recipeTable[m.recipe];
  const names = (r?.ingredients ?? []).map(v => v.displayName).sort();
  const planned = m.io.in.map(v => v.item).sort();
  if (!r?.producedInClasses?.includes(m.class) || !names.length || names.length > m.in.length ||
      names.length !== planned.length || names.some((name, i) => name !== planned[i]) ||
      m.io.in.some(v => !(v.rate > 0))) {
    throw new Error(`${m.tag}: Manufacturer inputs disagree with ${m.recipe}`);
  }
  return m.in.slice(0, names.length);
}
const L = JSON.parse(fs.readFileSync(layoutPath, 'utf8'));
// template blueprints (community .sbp files, gitignored): <repo>/downloads/scim-<id>/bp.sbp; fetch with scripts/fetch-templates.sh
const DOWNLOADS = process.env.SF_DOWNLOADS || path.resolve(path.dirname(fileURLToPath(import.meta.url)), '../../downloads');
const TEMPLATE_IDS = ['2654', '2475', '4047', '10013', '10327'];
const lib = new K.TemplateLib(DOWNLOADS, TEMPLATE_IDS);
const BASE = lib.bps['10327'];
const VER = BASE.header.saveVersion;
const S = L.stats.tiles.sizeM, DESIGNER = L.stats.tiles.designer;
const PORT_Z = L.meta.conventions?.portZ ?? 1;
const FLOORS = Object.fromEntries(L.floors.map((f) => [f.id, f]));
const fac = new K.Factory(2000000000);
const problems = [];    // layout-model problems (reported, not fixed)
const warnings = [];
const problem = (code, msg, where) => problems.push({ code, msg, where });
if (!DESIGNER) problem('designer-class', `the layout has no Blueprint Designer (stats.tiles.designer is ${DESIGNER}; tiers 0-3): the tiles are written as a geometry test only, ${S} m each, and cannot be opened in the game's designer; build from the plan by hand`, 'meta');
const once = new Set();
const warnOnce = (k, msg) => { if (!once.has(k)) { once.add(k); warnings.push(msg); } };

// ============================================================ calibration (all offsets in cm, local frame at yaw 0)
const CAL = [];
const cal = (item, value, status, evidence) => CAL.push({ item, value, status, evidence });
// Conveyor attachments: yaw 0 = main flow along +X. n = outward normal (the side the partner is on).
const NODE_PORTS = {
  splitter: { Input1: { p: [-100, 0, 0], n: [-1, 0], role: 'in' }, Output1: { p: [100, 0, 0], n: [1, 0], role: 'out' }, Output2: { p: [0, 100, 0], n: [0, 1], role: 'out' }, Output3: { p: [0, -100, 0], n: [0, -1], role: 'out' } },
  merger: { Input1: { p: [-100, 0, 0], n: [-1, 0], role: 'in' }, Input2: { p: [0, 100, 0], n: [0, 1], role: 'in' }, Input3: { p: [0, -100, 0], n: [0, -1], role: 'in' }, Output1: { p: [100, 0, 0], n: [1, 0], role: 'out' } },
};
cal('splitter/merger connectors', 'Input1 (-1,0,0) m, Output1 (+1,0,0), splitter Output2 (0,+1) / Output3 (0,-1), merger Input2 (0,+1) / Input3 (0,-1); pivot at belt height; main flow = local +X', 'calibrated', 'belt spline ends on 450+ attachment connectors in #10013, #10327, #2475, #2654 (v36 #4047 splitters disagree on Output2/3 side; v46/v52 majority used)');
// Machines: connector names (template components), power connector offset (from power-line cached endpoints).
const MACH = {
  Build_SmelterMk1_C: { power: [220, -310, 480], ev: '#2654, 10 wires' },
  Build_ConstructorMk1_C: { power: [210, -470, 690], ev: '#2654 + #10013, 43 wires' },
  Build_AssemblerMk1_C: { power: [480, 70, 670], ev: '#2475 + #2654, 10 wires' },
  Build_ManufacturerMk1_C: { power: [840, 500, 1010], ev: '#2475, 3 wires' },
  Build_FoundryMk1_C: { power: [420, -360, 560], ev: '#10327, 3 wires' },
};
for (const [k, v] of Object.entries(MACH)) cal(`${k} power connector`, `(${v.power.map((c) => c / 100).join(', ')}) m`, 'calibrated', v.ev);
const POLE_CONN = [0, 0, 700];
cal('PowerPoleMk1 connector', '(0, 0, 7) m above the pole pivot', 'calibrated', '#10013 + #2475 wires');
cal('machine port lift positions', 'taken from the layout (layout.py PORTS); lift axis = port, base/top connector at the axis, lift +X faces the machine', 'calibrated (smelter, constructor, assembler inputs; foundry inputs) / estimated (foundry output, manufacturer inputs)', 'lifts snapped to machines in #2654, #2475; belt connectors in #10327 #10013 (connector + 3 m = lift axis)');
cal('belt spline', 'actor at start, identity rotation, 2 points; inner tangents = L/2, outer tangents unit; Any0 = start (input), Any1 = end (output)', 'calibrated', '235 straight belts in all five templates');
cal('belt corners', 'a horizontal corner in a belt polyline is one belt spline with the corner rounded: bend points 2 m before/after the corner, bend tangents 1.657 x radius (circular arc); legs keep L/2 tangents', 'calibrated (radius and tangent ratio)', 'game-built 90-degree belt bends in #11709, #11103 (chord 2.8 m = radius 2 m, tangent 3.3 m = 1.66 r)');
cal('lifts joined to facility buildings', 'a model lift standing at a facility port point (q.x/q.y, beyond q.face) is joined by reference to the buildings.json connector; accepted standoff 0 to 3 m along the connector normal', 'calibrated (range)', 'lifts joined to containers, freight platforms, drone ports and coal generators in #11103 #11488 #10412 #10299 #12364: 0, 1, 2, 2.08, 2.5, 2.58, 3 m');
cal('conveyor lift', 'actor at the input end (ConveyorAny0), mTopTransform = output end (ConveyorAny1) with signed height, no mIsReversed (v52 style); both connectors on the lift axis; base faces local +X, top faces local +X turned by the top rotation', 'calibrated', '98 lifts in #10013 (none reversed), lift-to-attachment relative yaw in #10013/#2654/#2475, #10327 lifts with negative height');
cal('foundation pivot', 'centre of the slab (top = z + 0.5 m)', 'calibrated', '#2654 foundations at z 950 under machines at 1000; #2475 850/900');
cal('wall pivot', 'bottom centre, 8 m width along local Y, centred on the foundation edge', 'calibrated', '#4047 wall lines on foundation edges (+-10 cm)');
cal('wall facing', 'local +X outward', 'estimated', 'concrete/window walls in #4047 use both yaws on one line; facing not observable offline');
cal('wall thickness', '0.5 m (bounds tolerance only)', 'estimated', 'not measurable from the templates');
cal('beam', 'Build_Beam_C: pivot at the start, along local +X, mLength in cm; vertical beams point local +X up', 'calibrated (ends)', '390 of 459 beam ends in #11161 and 26 of 33 in #10412 meet another beam, pillar or foundation with this convention (5-47 with a centred pivot); cross-section centre at the pivot is estimated');
cal('ceiling light', 'Build_CeilingLight_C pivot at the ceiling mount, hanging down; not wired in the blueprint (one wire per tile by hand)', 'estimated', '#11708 (2 lights; a light takes 2 wires, so lights can be chained)');
cal('custom colours', 'mCustomizationData = SwatchDesc_Custom + OverrideColorData (PrimaryColor, SecondaryColor; linear RGB) as in #8371', 'estimated', 'shape from #8371 manufacturers; whether the game keeps a custom colour on a concrete wall is not checked');
cal('FICSIT walls', 'Build_Wall_8x4_01_C, Build_Wall_Window_8x4_01_C and Build_Wall_Orange_8x1_C placed like the concrete 8x4 / steel 8x1 walls', 'estimated', 'same wall base class; not measured in #11709 / #11488');
cal('lift floor hole', 'pivot at slab centre (z = -0.5 m), mSnappedBuildingThickness 100; lift end at the hole pivot; lift.mSnappedPassthroughs[0] = hole at the lift base, [1] at the top; hole.mBottomSnappedConnection = lift below', 'calibrated', '#10327 floor hole + Mk4 lift');
cal('lift floor hole, lift above', 'hole.mTopSnappedConnection = lift connector above (property name mirrors mBottomSnappedConnection)', 'estimated', 'no template has a lift above a hole');
cal('catwalk stairs', 'pivot at the bottom centre of the 4x4 m footprint, rises 4 m toward local +X', 'calibrated (one chain)', '#4047 stairs-T-stairs chain');
cal('catwalk T', 'pivot at deck centre, railed side local +X', 'calibrated', 'HM-1 in-game replacement and Pioneer traversal at Z 144 m and 140 m');
cal('railing', 'Railing_01 pivot at the edge centre, 4 m run along local Y', 'estimated', '#4047 railings are ambiguous');
cal('sign', 'front face = local +Y, pivot at the sign centre, text elements Name/Label', 'calibrated (facing)', '#4047 wall signs face outward with front = local +Y');
cal('power line', 'transform at the target connector, identity rotation; CachedRelativeLocations [source - target, 0]; Locations = absolute blueprint-frame ends; mCachedLength = distance', 'calibrated (format) / estimated (rotation)', 'v52 lines in #10013 and #10327');
cal('machine clock', 'mCurrentPotential + mPendingPotential FloatProperty, only when clock != 1', 'calibrated (shape)', 'mPendingPotential in #2475 and #10013');
cal('designerDimension', 'max(4, ceil(tile size / 8 m)) per axis (the parser writes at least 4, like the Mk1 designer)', 'estimated', 'templates only show cubic 4/5/6 values; non-cubic values untested in game');
cal('itemCosts', nativeCosts ? 'Per-stamp construction takeoff with native item descriptors' : 'empty (re-save in the Blueprint Designer to compute, where the tile fits)', 'estimated', '-');

// ------------------------------------------------------------ facility buildings (tools/planner/buildings.json, shared with layout/cad)
const BUILD = Object.fromEntries(Object.entries(JSON.parse(fs.readFileSync(new URL('./buildings.json', import.meta.url), 'utf8'))).filter(([k]) => !k.startsWith('_')));
const DES_RANK = { mk1: 1, mk2: 2, mk3: 3 };
const desRank = (s) => DES_RANK[String(s ?? '').toLowerCase()] ?? 0;
const isFacilityMachine = (m) => !MACH[m.class] && !!BUILD[m.class];
const LIFT_SNAP_MAX = 3;   // m: lift axis to building connector, lifts joined to buildings.json classes (#11103 #11488 #10412 #10299 #12364: 0, 1, 2, 2.08, 2.5, 2.58, 3 m)
const PIPE_CLS = { Mk1: 'Build_Pipeline_C', Mk2: 'Build_PipelineMK2_C' };
const PIPE_CAP = { Mk1: 300, Mk2: 600 };
const PUMP_HEAD = { Mk1: 20, Mk2: 50 }, SOURCE_HEAD = 10;
const PIPE_MAX_M = 56, RAIL_MAX_M = 96, BELT_BEND_R = 2, BELT_K90 = 4 * Math.tan(Math.PI / 8), BELT_MAX_M = 56;
const pipeTier = (t) => (/2/.test(String(t ?? '')) ? 'Mk2' : 'Mk1');
// unlock basis of a base run (tier sets: belts, lifts, pipes, pumps, miners, storage): the layout's meta.facility.tiers, else
// meta.tiers of the master plan above the layout (runs/<name>/masterplan.json, written by masterplan.py from techlevel.unlocked).
// A lone layout (no meta.facility) has no basis: no tier-lock checks.
const BASIS = (() => {
  const mf = L.meta?.facility;
  if (!mf) return null;
  if (mf.tiers) return { ...mf.tiers, source: 'layout meta.facility.tiers' };
  let d = path.dirname(path.resolve(layoutPath));
  for (let i = 0; i < 4; i++) {
    const f = path.join(d, 'masterplan.json');
    if (fs.existsSync(f)) {
      try {
        const mp = JSON.parse(fs.readFileSync(f, 'utf8'));
        if (mp.meta?.tiers && (!mf.unlocks?.basis || !mp.meta.unlocks?.basis || mf.unlocks.basis === mp.meta.unlocks.basis)) return { ...mp.meta.tiers, basis: mp.meta.unlocks?.basis, source: 'masterplan.json meta.tiers' };
      } catch { /* not a master plan */ }
      return null;
    }
    d = path.dirname(d);
  }
  return null;
})();
const inBasis = (kind, tier) => !BASIS?.[kind] || BASIS[kind].includes(tier);
// every building class of the basis (masterplan.json meta.tiers.buildings, from techlevel.unlocked): what a blueprint may hold
const BASIS_B = BASIS?.buildings ? new Set(BASIS.buildings) : null;
const SLAB_CONCRETE = 'Build_Foundation_Concrete_8x1_C', SLAB_FICSIT = 'Build_Foundation_8x1_01_C', SIGN_CLS = 'Build_StandaloneWidgetSign_SmallVeryWide_C';
const SLAB_CLS = SLAB ? (SLAB === 'ficsit' ? SLAB_FICSIT : SLAB_CONCRETE) : (!BASIS_B || BASIS_B.has(SLAB_CONCRETE) ? SLAB_CONCRETE : SLAB_FICSIT);
// class-locked: a written building class the basis lacks (the game does not place a blueprint with a locked building).
// Classes no schematic unlocks (parts of another building, e.g. the integrated station track) are not checked.
let LOCKS = null;
const lockInfo = () => {
  if (LOCKS) return LOCKS;
  const by = new Map();
  try {
    const G = loadGameData().gameData, S = Array.isArray(G.schematics) ? G.schematics : Object.values(G.schematics);
    const bc = (b) => `Build_${b.replace(/^Build_/, '').replace(/_C$/, '')}_C`;
    for (const x of S) for (const b of x.unlocksBuildings ?? []) (by.get(bc(b)) ?? by.set(bc(b), []).get(bc(b))).push(x);
    LOCKS = { by, name: (c) => G.buildings?.[c]?.displayName ?? c };
  } catch { LOCKS = { by: null, name: (c) => c }; }
  return LOCKS;
};
const LOCK_EXEMPT = new Set(['Build_RailroadTrackIntegrated_C']);
function classLocks(objects, where) {
  if (!BASIS_B) return;
  for (const cls of new Set(objects.filter(K.isEntity).map((o) => K.short(o.typePath)))) {
    if (!cls.startsWith('Build_') || BASIS_B.has(cls) || LOCK_EXEMPT.has(cls)) continue;
    const { by, name } = lockInfo(), src = by?.get(cls);
    if (by && !src) continue;
    const how = (src ?? []).map((x) => (x.type === 'awesome_shop' ? `AWESOME Shop "${x.displayName}"${x.cost?.[0] ? ` (${x.cost[0].amount} coupons)` : ''}` : x.type === 'milestone' ? `milestone "${x.displayName}" (tier ${x.tier})` : `${x.type} "${x.displayName || x.className}"`)).join(' or ');
    problem('class-locked', `${name(cls)} (${cls}) is not unlocked in this base's basis (${BASIS.basis ?? 'tier'})${how ? `: unlocked by ${how}` : ''}`, where);
  }
}
const tierLock = (kind, tier, what, where) => {
  if (inBasis(kind, tier)) return;
  const code = { pipes: 'pipe-tier-locked', pumps: 'pump-tier-locked', belts: 'belt-tier-locked', lifts: 'lift-tier-locked', storage: 'buffer-locked' }[kind];
  problem(code, `${what}: ${tier} is not unlocked in this base's basis (${BASIS.basis ?? 'tier'}; ${kind} ${BASIS[kind].join(', ')})`, where);
};
const v3 = (a) => [a[0], a[1], a[2] ?? 0];
// connector list of a buildings.json class: { kind: belt|pipe, dir: in|out|any, name, p: [x, y, z] cm, n: [x, y, z] }
function portsOf(cls) {
  const B = BUILD[cls], out = [];
  for (const kind of ['belt', 'pipe']) for (const dir of ['in', 'out']) (B[kind]?.[dir] ?? []).forEach((p, i) => {
    const name = B.conn?.[kind]?.[dir]?.[i];
    const n = B.normals?.[kind]?.[dir]?.[i];
    if (name) out.push({ kind, dir, name, p: K.mul(v3(p), 100), n: n ? v3(n) : null, idx: i });
  });
  (B.pipeAny ?? []).forEach((p, i) => out.push({ kind: 'pipe', dir: 'any', name: B.conn.pipeAny[i], p: K.mul(v3(p), 100), n: K.unit(v3(p)), idx: i }));
  return out;
}
// fluid nodes: class, connectors (cm, local), trim = distance from the node centre to its connector along the pipe
// the item a process machine moves through connector P (layout io lists items in the order of in/out/pipeIn/pipeOut)
function portItem(m, P) {
  const key = P.kind === 'belt' ? P.dir : P.dir === 'in' ? 'pipeIn' : 'pipeOut';
  const k = (m[key] ?? []).findIndex((q) => q.conn === P.name);
  return m.io?.[key]?.[k >= 0 ? k : P.idx]?.item;
}
function nodeSpec(n) {
  const tier = pipeTier(n.tier);
  // buffers: the Fluid Buffer unless the basis has the Industrial Fluid Buffer
  const tank = BASIS?.storage?.includes('Build_IndustrialTank_C') ? 'Build_IndustrialTank_C' : 'Build_PipeStorageTank_C';
  const cls = n.class ?? { junction: 'Build_PipelineJunction_Cross_C', pump: tier === 'Mk2' ? 'Build_PipelinePumpMk2_C' : 'Build_PipelinePump_C', valve: 'Build_Valve_C', buffer: tank }[n.kind];
  if (!cls || !BUILD[cls]) return null;
  const ports = portsOf(cls).filter((p) => p.kind === 'pipe').map((p) => ({ ...p, role: p.dir === 'in' ? 'in' : p.dir === 'out' ? 'out' : null }));
  const axial = n.kind === 'pump' || n.kind === 'valve';
  const trim = n.kind === 'buffer' ? null : Math.max(...ports.map((p) => K.len(p.p))) / 100;   // buffers: pipes end at their ports
  return { cls, ports, axial, trim, tier, B: BUILD[cls] };
}
// split a polyline into chunks of at most maxM (cuts kept 1.5 m away from corners when the run allows it)
function chunkPolyline(pts, maxM) {
  const L = plen(pts);
  if (L <= maxM + EPS) return [pts];
  const n = Math.ceil(L / maxM), cuts = [];
  const corners = []; { let s = 0; for (let i = 0; i + 1 < pts.length; i++) { s += K.len(K.sub(pts[i + 1], pts[i])); if (i + 2 < pts.length) corners.push(s); } }
  for (let k = 1; k < n; k++) {
    let s = (L * k) / n;
    for (const c of corners) if (Math.abs(s - c) < 1.5) s = c + (s < c ? -1.5 : 1.5);
    cuts.push(s);
  }
  const bounds = [0, ...cuts, L];
  return bounds.slice(1).map((s1, i) => slice(pts, bounds[i], s1));
}
cal('pipe spline', 'actor at the start, identity rotation; straight legs with tangents L/2 (outer ends unit, as belts); 90-degree corners rounded: bend points 1 m before/after the corner, bend tangents 1.523 x radius; PipelineConnection0 = start, PipelineConnection1 = end; one pipe per run between connectors, split above 56 m', 'calibrated (straight and vertical pipes, corner pattern)', '#10013 (113/123 two-point pipes L/2), #12364 vertical 11.5 m pipe L/2, game-routed corner (0,70)->(130,200) with tangents 198 in #10013; straight pipes up to 53 m in #11488 (56 m limit assumed like belts)');
cal('pipe connectors', 'pipe-to-pipe, pipe-to-machine and pipe-to-attachment links are one mConnectedComponent each way (no in/out roles); pipe end must face the partner', 'calibrated', '#10013, #11161, #12364 pipe links');
cal('pipe attachments', 'junction connectors at +-1 m on local X/Y (Connection0 -x, 1 +x, 2 +y, 3 -y); Mk1 pump and valve: Connection0 (in, faces -x) and Connection1 (out, faces +x) both at the pivot, so the pipe is cut at the pump; Mk2 pump connectors at -2 / +2 m; pumps on vertical pipes are pitched (local +X along the flow)', 'calibrated', 'pipe ends on 178 junctions, 14 Mk1 pumps (#10013), Mk2 pumps (#11161, #11110), valves (#10013)');
cal('pump head lift', 'Mk1 20 m, Mk2 50 m above the pump; sources (extractors, machine outputs, path starts) 10 m', 'estimated', 'docs/12 section 5 (game values not in the templates)');
cal('rail spline', 'Build_RailroadTrack_C: actor at the start, 2 points, Arrive = Leave = L along the track at both points; TrackConnection0 = start, TrackConnection1 = end; links are mConnectedComponents arrays (symmetric); straight pieces up to 96 m', 'calibrated', 'straight 32 m rails in #11423 (tangents 32 m), 60 track links in #11103 coincide with this convention, rails up to 96.5 m in #11488');
cal('train station / platforms', 'cloned with their integrated track (Build_RailroadTrackIntegrated_C, same relative transform): track along local X through the pivot, TrackConnection0 at +8 m, TrackConnection1 at -8 m; PlatformConnection0/1 reference TrackConnection0/1 and chain to the next platform every 16 m (mConnectedTo); each rail network carries one RailroadSubsystem power component with hidden links to every station/platform power connection, as the game exports it', 'calibrated', '#11103 (station + 4 freight platforms), #11110 (liquid platforms), #11423 (two networks, two subsystem components)');
cal('platform load mode', 'mIsInLoadMode = dock.load on truck stations and freight platforms (BoolProperty shape from the #11709 truck station); mIsOrientationReversed when a platform faces opposite to the station', 'estimated (platforms)', 'truck stations in #11709/#11708 store mIsInLoadMode; platforms in #11103 do not store it, #11488 stores mIsOrientationReversed');
cal('facility buildings', 'footprints and connector points from buildings.json (local frame at yaw 0; model yaw = game yaw); generators, storage, stations: inventories emptied, power shards removed', 'see buildings.json calibrated flags', 'tools/planner/buildings.json source fields');

// ============================================================ templates
const SRC = {
  Build_SmelterMk1_C: ['2654'], Build_ConstructorMk1_C: ['10013', '2654'], Build_AssemblerMk1_C: ['2475', '2654'],
  Build_ManufacturerMk1_C: ['2475'], Build_FoundryMk1_C: ['10327'],
  // process machines on the facility path (buildings.json connectors, not in MACH): Refinery from v52 templates
  Build_OilRefinery_C: ['10013', '11488'], Build_Blender_C: ['8371'],
  Build_ConveyorAttachmentSplitter_C: ['10013', '10327', '2475'], Build_ConveyorAttachmentMerger_C: ['10013', '10327', '2475'],
  Build_ConveyorAttachmentSplitterSmart_C: ['8371'],
  Build_PowerPoleMk1_C: ['10013', '2475'], Build_PowerLine_C: ['10013', '10327'], Build_FoundationPassthrough_Lift_C: ['10327'],
  Build_Foundation_8x1_01_C: ['2475', '2654'],
  // shell walls (FICSIT family, Base Building; estimated: same pivot as the concrete 8x4 / steel 8x1 walls)
  Build_Beam_C: ['11161', '10412'], Build_CeilingLight_C: ['11708'],
  Build_Wall_8x4_01_C: ['11709', '12006', '11423'], Build_Wall_Window_8x4_01_C: ['11488'], Build_Wall_Orange_8x1_C: ['11709', '4047', '10412'],
  // facility pieces (v52 templates first; v46 only where nothing newer has the class)
  Build_Pipeline_C: ['10013', '12364'], Build_PipelineMK2_C: ['11161', '10013'],
  Build_PipelinePump_C: ['10013', '12364'], Build_PipelinePumpMk2_C: ['11161', '11110'],
  Build_PipelineJunction_Cross_C: ['10013'], Build_Valve_C: ['10013'],
  Build_IndustrialTank_C: ['11161', '11110'], Build_PipeStorageTank_C: ['11708'],
  Build_GeneratorCoal_C: ['12364'], Build_GeneratorFuel_C: ['8369'], Build_GeneratorNuclear_C: ['8371'],
  Build_StorageContainerMk1_C: ['11709'], Build_StorageContainerMk2_C: ['10013', '11145'],
  Build_TruckStation_C: ['11709', '11708'], Build_DroneStation_C: ['11145', '10412', '10299'],
  Build_TrainStation_C: ['11103', '11110'], Build_TrainDockingStation_C: ['11103'], Build_TrainDockingStationLiquid_C: ['11110'],
  Build_RailroadTrack_C: ['11423', '11103'],
};
for (let n = 1; n <= 4; n++) { SRC[`Build_ConveyorBeltMk${n}_C`] = ['10013', '10327', '2475', '2654']; SRC[`Build_ConveyorLiftMk${n}_C`] = ['10013', '10327', '2475', '2654']; }
// Mk5 / Mk6 belts and lifts (v52 templates that have them: #10299 Mk5, #10412 and #11488 Mk6)
SRC.Build_ConveyorBeltMk5_C = ['10299', '11145', '11709']; SRC.Build_ConveyorLiftMk5_C = ['10299'];
SRC.Build_ConveyorBeltMk6_C = ['10412', '11488']; SRC.Build_ConveyorLiftMk6_C = ['10412', '11488'];
const BELT_TOP = 6;
const tpl = (cls, pred) => lib.get(cls, SRC[cls] ?? ['4047'], pred);
const cloneQ = (t, pos, q) => noteTpl(fac.clone(t, pos, q));
const BOOL_SHAPE = () => K.jclone(lib.bps['11709'].objects.find((o) => o.properties?.mIsInLoadMode).properties.mIsInLoadMode);
const boolProp = (name, value) => ({ ...BOOL_SHAPE(), name, value });
const liftTpl = (cls) => {
  try { return tpl(cls, (o) => o.properties?.mTopTransform?.value?.properties?.Rotation && !o.properties.mIsBeltUsingInputRotation && !o.properties.mIsReversed); }
  catch { return tpl(cls); }
};
const ROT_SHAPE = (() => { for (const id of ['10013', '2475']) for (const o of lib.bps[id].objects) { const r = o.properties?.mTopTransform?.value?.properties?.Rotation; if (r) return r; } throw new Error('no lift Rotation shape'); })();
const POT_SHAPE = (() => { for (const id of ['2475', '10013']) for (const o of lib.bps[id].objects) { const r = o.properties?.mPendingPotential; if (r) return r; } throw new Error('no potential shape'); })();
// recipe asset paths (recipe-paths.json, built by recipepaths.mjs from the references table, the save and the templates):
// a machine's recipePath must be the one listed for its recipe class (blocking: recipe-path-wrong); an unlisted recipe warns
const RECIPE_PATHS = (() => { try { return JSON.parse(fs.readFileSync(new URL('./recipe-paths.json', import.meta.url), 'utf8')); } catch { return {}; } })();
const recipeClassOf = (p) => String(p ?? '').split('.').pop();
const usedTemplates = {};
const noteTpl = (h) => { usedTemplates[h.cls] = `#${h.src} (save v${lib.bps[h.src].header.saveVersion})`; return h; };
const cloneOf = (t, pos, yaw) => noteTpl(fac.clone(t, pos, K.quatYaw(yaw ?? 0)));

const tierN = (t, where) => {
  const n = parseInt(String(t).replace(/\D/g, ''), 10) || 1;
  if (n > BELT_TOP) { warnOnce('tier' + t, `tier ${t} has no template; built as Mk${BELT_TOP} (${where})`); return BELT_TOP; }
  return n;
};
const machConns = (h) => {
  const names = Object.keys(h.c).filter((k) => K.short(h.c[k].typePath) === 'FGFactoryConnectionComponent');
  const num = (s) => parseInt(s.replace(/\D/g, ''), 10);
  return { in: names.filter((n) => /^Input\d+$/.test(n)).sort((a, b) => num(a) - num(b)), out: names.filter((n) => /^Output\d+$/.test(n)).sort((a, b) => num(a) - num(b)) };
};

function setRecipe(h, m) {
  const p = h.e.properties;
  const had = p.mCurrentRecipe?.value?.pathName;
  const entries = Object.entries(p).filter(([k]) => k !== 'mCurrentRecipe');
  const i = entries.findIndex(([k]) => k === 'mOutputInventory');
  entries.splice(i >= 0 ? i + 1 : entries.length, 0, ['mCurrentRecipe', K.objProp('mCurrentRecipe', m.recipePath)]);
  h.e.properties = Object.fromEntries(entries);
  if (had !== m.recipePath) {   // template filters belong to another recipe: clear item filters (the game sets them from the recipe)
    for (const n of ['InputInventory', 'OutputInventory']) {
      const inv = h.c[n]?.properties?.mAllowedItemDescriptors;
      if (inv) inv.values = inv.values.map((v) => (v.pathName.startsWith('/Game/') ? K.objRef('') : v));
    }
  }
  const rc = m.recipe && /^Recipe_/.test(m.recipe) ? m.recipe : recipeClassOf(m.recipePath), known = RECIPE_PATHS[rc];
  if (known && known !== m.recipePath) problem('recipe-path-wrong', `${m.tag}: recipe ${rc} has the asset path ${known} (recipe-paths.json), but the layout gives ${m.recipePath}: the game would not find the recipe`, m.tag);
  else if (!known) warnOnce('recipe' + m.recipePath, `recipe ${rc} is not in recipe-paths.json; its path ${m.recipePath} is inferred (unchecked)`);
}
function setClock(h, clock) {
  const p = h.e.properties;
  delete p.mCurrentPotential; delete p.mPendingPotential;
  if (Math.abs(clock - 1) > 1e-6) {
    p.mCurrentPotential = { ...K.jclone(POT_SHAPE), name: 'mCurrentPotential', value: clock };
    p.mPendingPotential = { ...K.jclone(POT_SHAPE), name: 'mPendingPotential', value: clock };
  }
  if (clock > 1 + 1e-6) warnOnce('oc' + clock, `clock ${clock} > 1 needs power shards (not added)`);
}
function setSpline(h, d, Lcm) {
  const sp = h.e.properties.mSplineData;
  if (sp.values.length !== 2) throw new Error('belt template must have 2 spline points');
  const v = (a) => ({ x: a[0], y: a[1], z: a[2] });
  const [a, b] = sp.values.map((x) => x.properties);
  a.Location.value = v([0, 0, 0]); a.ArriveTangent.value = v(d); a.LeaveTangent.value = v(K.mul(d, Lcm / 2));
  b.Location.value = v(K.mul(d, Lcm)); b.ArriveTangent.value = v(K.mul(d, Lcm / 2)); b.LeaveTangent.value = v(d);
}
function setTop(h, dzCm, topYaw) {
  const p = h.e.properties;
  p.mTopTransform.value.properties = { Rotation: { ...K.jclone(ROT_SHAPE), value: K.quatYaw(topYaw) }, Translation: K.vecStruct('Translation', [0, 0, dzCm]) };
  delete p.mIsReversed; delete p.mIsBeltUsingInputRotation;
}
function setSign(h, text, label) {
  const p = h.e.properties;
  for (const v of p.mPrefabTextElementSaveData?.values ?? []) {
    const el = v.properties.ElementName?.value;
    if (el === 'Name') v.properties.Text.value = text ?? '';
    if (el === 'Label') v.properties.Text.value = label ?? '';
  }
  const hex = (s) => { const n = parseInt(s.slice(1), 16); return { r: ((n >> 16) & 255) / 255, g: ((n >> 8) & 255) / 255, b: (n & 255) / 255, a: 1 }; };
  if (p.mForegroundColor) p.mForegroundColor.value = hex('#FF8C00');
  if (p.mBackgroundColor) p.mBackgroundColor.value = hex('#0A0A0C');
}
function stripTimestamps(h) { for (const o of h.all) delete o.properties?.mBuildTimeStamp; }
// put `key` back where the template had it (property order as the game writes it)
function withProp(props, tplProps, key, prop) {
  const order = Object.keys(tplProps ?? {}), idx = order.indexOf(key);
  const entries = Object.entries(props).filter(([k]) => k !== key);
  let at = entries.length;
  if (idx >= 0) { const later = new Set(order.slice(idx + 1)); const j = entries.findIndex(([k]) => later.has(k)); if (j >= 0) at = j; }
  entries.splice(at, 0, [key, prop]);
  return Object.fromEntries(entries);
}
function setRailSpline(h, d, Lcm) {
  const sp = h.e.properties.mSplineData;
  if (sp.values.length !== 2) throw new Error('rail template must have 2 spline points');
  const v = (a) => ({ x: a[0], y: a[1], z: a[2] });
  const [a, b] = sp.values.map((x) => x.properties), t = K.mul(d, Lcm);
  a.Location.value = v([0, 0, 0]); a.ArriveTangent.value = v(t); a.LeaveTangent.value = v(t);
  b.Location.value = v(t); b.ArriveTangent.value = v(t); b.LeaveTangent.value = v(t);
}

// ============================================================ polyline helpers (metres)
const EPS = 1e-6, TOL = 0.02;
const dedupe = (pts) => pts.filter((p, i) => i === 0 || K.len(K.sub(p, pts[i - 1])) > EPS);
const plen = (pts) => pts.slice(1).reduce((s, p, i) => s + K.len(K.sub(p, pts[i])), 0);
function paramOn(pts, P) {            // arc-length parameter of P on the polyline, or null
  let s = 0;
  for (let i = 0; i + 1 < pts.length; i++) {
    const a = pts[i], d = K.sub(pts[i + 1], a), l = K.len(d), u = K.mul(d, 1 / l);
    const t = K.dot(K.sub(P, a), u);
    if (t > -TOL && t < l + TOL && K.len(K.sub(K.add(a, K.mul(u, t)), P)) < TOL) return s + Math.max(0, Math.min(l, t));
    s += l;
  }
  return null;
}
function pointAt(pts, s) {
  let acc = 0;
  for (let i = 0; i + 1 < pts.length; i++) {
    const l = K.len(K.sub(pts[i + 1], pts[i]));
    if (s <= acc + l + EPS) return K.add(pts[i], K.mul(K.sub(pts[i + 1], pts[i]), l ? (s - acc) / l : 0));
    acc += l;
  }
  return pts[pts.length - 1];
}
function slice(pts, s0, s1) {
  const out = [pointAt(pts, s0)]; let acc = 0;
  for (let i = 0; i + 1 < pts.length; i++) { acc += K.len(K.sub(pts[i + 1], pts[i])); if (acc > s0 + EPS && acc < s1 - EPS) out.push(pts[i + 1]); }
  out.push(pointAt(pts, s1));
  return dedupe(out);
}
const axisOf = (d) => (Math.abs(d[2]) > EPS && Math.hypot(d[0], d[1]) < EPS ? 'v' : Math.abs(d[2]) < EPS ? 'h' : 's');
function runsOf(pts) {                // maximal straight runs
  const runs = [];
  for (let i = 0; i + 1 < pts.length; i++) {
    const a = pts[i], b = pts[i + 1], d = K.unit(K.sub(b, a));
    const last = runs[runs.length - 1];
    if (last && K.dot(last.d, d) > 1 - 1e-9) last.b = b; else runs.push({ a, b, d });
  }
  return runs.map((r) => ({ ...r, axis: axisOf(r.d) }));
}

// Smart Splitters (facility nodes with smart: [rule of output 0 (straight on), 1, 2]): 'overflow', 'any' or 'none' per output.
// The blueprint writes these filter rules (FilteringRules descriptors); item filters are set in the game (hub sorters).
const nodeClass = (n) => (n.kind === 'splitter' ? (n.smart ? 'Build_ConveyorAttachmentSplitterSmart_C' : 'Build_ConveyorAttachmentSplitter_C') : 'Build_ConveyorAttachmentMerger_C');
const RULE = { overflow: 'Desc_Overflow', any: 'Desc_Wildcard', none: 'Desc_None' };
function setSortRules(h, rules) {
  const sr = h.e.properties.mSortRules;
  if (!sr?.values?.length) { problem('smart-rules', 'Smart Splitter template has no mSortRules; rules left as in the template'); return; }
  const shape = sr.values[0];
  sr.values = rules.map((r, k) => {
    const v = K.jclone(shape), d = RULE[r] ?? RULE.none;
    v.properties.ItemClass.value.pathName = `/Game/FactoryGame/Resource/FilteringRules/${d}.${d}_C`;
    v.properties.OutputIndex.value = k;
    return v;
  });
  if (h.e.properties.mItemToLastOutputMap) delete h.e.properties.mItemToLastOutputMap;
}
cal('smart splitter', 'Build_ConveyorAttachmentSplitterSmart_C from #8371: same connectors as the splitter; mSortRules = one SplitterSortRule {ItemClass, OutputIndex} per output (0 straight on, 1 and 2 the sides); FilteringRules descriptors Desc_Overflow / Desc_Wildcard / Desc_None', 'estimated (Desc_None path; output index order)', '#8371 smart splitters: 0:Desc_Overflow, 1/2:Desc_Wildcard');

// node yaw from the unsplit floor belt it sits on (splitter: incoming flow; merger: outgoing flow)
function nodeYaw(n, floor) {
  const fb = floor.belts.find((b) => b.id === n.lane);
  const P = [n.x, n.y, n.z];
  if (fb) {
    const pts = dedupe(fb.points);
    for (let i = 0; i + 1 < pts.length; i++) {
      const a = pts[i], b = pts[i + 1], d = K.unit(K.sub(b, a));
      const s = paramOn([a, b], P);
      if (s === null) continue;
      const atStart = s < TOL, atEnd = s > K.len(K.sub(b, a)) - TOL;
      let dir = d;
      if (n.kind === 'splitter' && atStart && i > 0) dir = K.unit(K.sub(a, pts[i - 1]));
      if (n.kind === 'merger' && atEnd && i + 2 < pts.length) dir = K.unit(K.sub(pts[i + 2], b));
      if (axisOf(dir) !== 'h') continue;
      return K.ang(dir);
    }
  }
  problem('node-yaw', `${n.kind} at (${n.x}, ${n.y}, ${n.z}) is not on its lane ${n.lane}; yaw 0`, floor.id);
  return 0;
}

// ============================================================ tile builder
const desc = (e) => {
  if (e.kind === 'machine') return `${e.tag} ${e.comp}`;
  if (e.kind === 'node') return `${K.short(e.h.cls).replace('Build_ConveyorAttachment', '').replace('_C', '')} ${e.comp}`;
  if (e.kind === 'belt') return `belt ${e.belt} ${e.role === 'in' ? 'start' : 'end'}`;
  if (e.kind === 'pipe') return `pipe ${e.pipe} ${e.end}`;
  if (e.kind === 'fnode') return `${e.node.n.kind} ${e.comp}`;
  if (e.kind === 'hand') return `${e.tag} ${e.comp} (hand-placed)`;
  if (e.kind === 'rail') return e.station ? `${e.station.m.tag} track ${e.comp}` : `rail ${e.rail} ${e.comp}`;
  const m = e.lift.meta;
  return `${m.kind === 'riser' ? `${m.part} riser` : m.kind === 'belt-vertical' ? `lift in belt ${m.belt}` : `${m.kind} lift ${m.machine ?? ''}`} ${m.stream ?? ''} ${e.end === 'base' ? 'input' : 'output'}`.replace(/\s+/g, ' ').trim();
};
// Belts (and pipes) that meet end to start with a turn and nothing between them (an 'end' node of facility.py, a connector
// joining a lane at a corner, a header ending in its last branch) become one polyline, so the corner is rounded like any other:
// the game cannot join two belt or pipe ends at an angle. Straight joins are left alone. 'end' nodes are dropped; a pair split
// by a tile edge is joined by its coupling. Belts turn only horizontally here; pipes also turn up or down.
const tierNum = (t) => +(String(t ?? '').match(/\d+/)?.[0] ?? 0);
function chainMerge(list, blocked, vertical) {
  const at = (a, P) => K.len(K.sub(a, P)) < TOL;
  const dir = (a, b) => { const d = K.sub(b, a); return !vertical && Math.abs(d[2]) > EPS ? null : K.unit(d); };
  let out = [...list], merges = 0, changed = true;
  while (changed) {
    changed = false;
    for (const a of out) {
      const pa = dedupe(a.points ?? []); if (pa.length < 2) continue;
      const P = pa[pa.length - 1];
      if (blocked.some((q) => at(q, P))) continue;
      const ends = out.filter((x) => x.points?.length > 1 && at(x.points[x.points.length - 1], P)), starts = out.filter((x) => x.points?.length > 1 && at(x.points[0], P));
      if (ends.length !== 1 || starts.length !== 1 || starts[0] === a) continue;
      const b = starts[0], pb = dedupe(b.points), da = dir(pa[pa.length - 2], P), db = dir(P, pb[1]);
      if (!da || !db || K.dot(da, db) > 0.99) continue;
      const m = { ...a, points: [...pa, ...pb.slice(1)], startKind: a.startKind ?? a.kind, endKind: b.endKind ?? b.kind, tier: tierNum(b.tier) > tierNum(a.tier) ? b.tier : a.tier, rate: Math.max(a.rate ?? 0, b.rate ?? 0) || a.rate, to: b.to ?? a.to, mergedFrom: [...(a.mergedFrom ?? [a.id]), ...(b.mergedFrom ?? [b.id])] };
      out = out.filter((x) => x !== a && x !== b); out.push(m);
      merges++; changed = true; break;
    }
  }
  return { out, merges };
}
// kind of a belt/pipe at one of its ends: a merged polyline keeps the kinds of its first and last parts (intake, dispatch, handoff)
const endKindAt = (x, P) => (x.startKind && K.len(K.sub(P, x.points[0])) < TOL ? x.startKind : x.endKind && K.len(K.sub(P, x.points[x.points.length - 1])) < TOL ? x.endKind : x.kind);
// handRouted belts/pipes (terrain runs to hand-placed miners/extractors) are built by hand: not in the blueprint.
// Their floor-level end points (HAND_ROUTED) turn the blueprint ends that meet them into external ends.
const baseId = (id) => String(id).replace(/~\d+$/, '');
const HAND_ROUTED = L.floors.flatMap((f) => ['belts', 'pipes'].flatMap((k) => (f[k] ?? []).filter((x) => x.handRouted && x.points?.length > 1).map((x) => ({ floor: f.id, kind: k === 'belts' ? 'belt' : 'pipe', id: x.id, pts: dedupe(x.points), from: x.from, to: x.to }))));
const HAND_ROUTED_IDS = new Set(HAND_ROUTED.map((x) => x.id));
// optional parts the basis has not unlocked (the shell's walls, the columns, the stair tower's catwalks and railings): left out of the
// blueprint and listed as warnings, so a save without them still gets a working plant (build access by hand)
// shell walls: one material family for the whole shell. Concrete (Basic / Windows / Gates Concrete Walls: Concrete Wall
// Material plus the shape sets, AWESOME shop) when the basis has it, else the FICSIT walls of Base Building (FICSIT windows
// need Windowed Walls). A window panel without window walls is a solid panel; a door without a gate wall stays an open doorway.
const WALL_FAMILY = {
  concrete: { solid: 'Build_Wall_Concrete_8x4_C', window: 'Build_Wall_Concrete_8x4_Window_01_C', door: 'Build_Wall_Concrete_Gate_8x4_C' },
  ficsit: { solid: 'Build_Wall_8x4_01_C', window: 'Build_Wall_Window_8x4_01_C', door: null },   // no FICSIT gate wall in the templates
};
const BAND_CLASSES = ['Build_SteelWall_8x1_C', 'Build_Wall_Orange_8x1_C'];   // Basic Steel Walls (Steel Wall Material), else the orange FICSIT 8x1
const unlockedCls = (c) => !!c && (!BASIS_B || BASIS_B.has(c));
const wallFamily = () => (unlockedCls(WALL_FAMILY.concrete.solid) ? WALL_FAMILY.concrete : unlockedCls(WALL_FAMILY.ficsit.solid) ? WALL_FAMILY.ficsit : null);
function wallClass(w) {   // null: not built (opening, open doorway, or nothing unlocked)
  if (w.kind === 'opening') return null;
  if (w.kind === 'band') return BAND_CLASSES.find(unlockedCls) ?? null;
  const fam = wallFamily(); if (!fam) return null;
  if (w.kind === 'window') return unlockedCls(fam.window) ? fam.window : fam.solid;
  if (w.kind === 'door') return unlockedCls(fam.door) ? fam.door : null;
  return fam.solid;
}
const OPT_STAIR = ['Build_CatwalkStairs_C', 'Build_CatwalkT_C', 'Build_Railing_01_C'];
const optionalLeftOut = {};
// colour plan (docs/17): neutral greys for the structure, one accent for doors and racks; machines and pipes keep their
// functional colours. layout meta.palette (from base.json "palette") overrides any role. Custom colours: sRGB hex -> linear.
const PALETTE = { wall: '#B4B9BE', plinth: '#6E7479', band: '#3A3F44', window: '#3A3F44', door: '#E8A317', frame: '#2B2F33', rack: '#E8A317', ...(L.meta?.palette ?? {}) };
const CUSTOM_SHAPE = (() => { for (const id of ['8371']) { const o = lib.bps[id]?.objects.find((o) => o.properties?.mCustomizationData?.value?.properties?.OverrideColorData); if (o) return o.properties.mCustomizationData; } return null; })();
const lin = (hex) => { const v = parseInt(hex.slice(1), 16); return [16, 8, 0].map((k) => { const c = ((v >> k) & 255) / 255; return c <= 0.04045 ? c / 12.92 : ((c + 0.055) / 1.055) ** 2.4; }); };
function paint(h, role) {
  const hex = PALETTE[role]; if (!hex || !CUSTOM_SHAPE) return h;
  const cd = K.jclone(CUSTOM_SHAPE), oc = cd.value.properties.OverrideColorData.value.properties, [r, g, b] = lin(hex), [r2, g2, b2] = lin(PALETTE.band);
  oc.PrimaryColor.value = { r, g, b, a: 1 }; oc.SecondaryColor.value = { r: r2, g: g2, b: b2, a: 1 };
  h.e.properties.mCustomizationData = cd;
  if (h.e.properties.mColorSlot) delete h.e.properties.mColorSlot;
  painted[role] = (painted[role] ?? 0) + 1;
  return h;
}
const painted = {};
function dropLockedOptional(T) {
  if (!BASIS_B) return;
  const locked = (c) => c && !BASIS_B.has(c);
  if (T.walls?.length) {
    const keep = T.walls.filter((w) => w.kind === 'opening' || wallClass(w));
    const doors = T.walls.filter((w) => w.kind === 'door' && !wallClass(w)).length;
    if (doors) optionalLeftOut.doorways = (optionalLeftOut.doorways ?? 0) + doors;
    if (keep.length + doors < T.walls.length) optionalLeftOut.walls = (optionalLeftOut.walls ?? 0) + T.walls.length - keep.length - doors;
    T.walls = keep;
  }
  if (T.columns?.length && locked('Build_PillarBase_C')) {   // foundations need no support in the game
    optionalLeftOut.columns = (optionalLeftOut.columns ?? 0) + T.columns.length;
    T.columns = [];
  }
  if (T.frame?.length && locked('Build_Beam_C')) {   // the facade frame and the racks: Structural Beam Pack (AWESOME shop)
    optionalLeftOut.frame = (optionalLeftOut.frame ?? 0) + T.frame.length;
    T.frame = [];
  }
  if (T.lights?.length && locked('Build_CeilingLight_C')) {   // Indoor Lighting (AWESOME shop)
    optionalLeftOut.lights = (optionalLeftOut.lights ?? 0) + T.lights.length;
    T.lights = [];
  }
  if ((T.flights?.length || T.landings?.length) && OPT_STAIR.some(locked)) {
    optionalLeftOut.stairs = (optionalLeftOut.stairs ?? 0) + (T.flights?.length ?? 0);
    T.flights = []; T.landings = [];
  }
}

function dropHandRouted(T) {
  const out = [];
  for (const k of ['belts', 'pipes']) if (T[k]?.some((x) => x.handRouted || HAND_ROUTED_IDS.has(baseId(x.id)))) {
    out.push(...T[k].filter((x) => x.handRouted || HAND_ROUTED_IDS.has(baseId(x.id))).map((x) => ({ kind: k === 'belts' ? 'belt' : 'pipe', id: x.id })));
    T[k] = T[k].filter((x) => !(x.handRouted || HAND_ROUTED_IDS.has(baseId(x.id))));
  }
  if (out.length) T.handRoutedDropped = out;
}
// a blueprint end that meets a hand-routed run (at its end or along it, same floor, same kind)
const handRoutedAt = (floor, kind, P, ffl) => {   // runs ending at P first; else a run passing through P
  const Q = [P[0], P[1], P[2] - (ffl ?? 0)], mine = HAND_ROUTED.filter((x) => x.floor === floor && x.kind === kind);
  const ends = mine.filter((x) => K.len(K.sub(x.pts[0], Q)) < TOL || K.len(K.sub(x.pts[x.pts.length - 1], Q)) < TOL);
  const hit = ends.length ? ends : mine.filter((x) => paramOn(x.pts, Q) !== null).slice(0, 1);
  return hit.length ? { id: hit.map((x) => x.id).join(', '), tags: [...new Set(hit.map((x) => x.from?.tag ?? x.to?.tag).filter(Boolean))] } : null;
};
function mergeJoins(T) {
  if ((T.nodes ?? []).some((n) => n.kind === 'end')) T.nodes = T.nodes.filter((n) => n.kind !== 'end');
  const lifts = [...(T.lifts ?? []), ...(T.risers ?? [])].flatMap((l) => [[l.x, l.y, l.z0], [l.x, l.y, l.z1]]);
  const b = chainMerge(T.belts ?? [], [...(T.nodes ?? []).map((n) => [n.x, n.y, n.z]), ...lifts], false);
  if (b.merges) { T.belts = b.out; T.mergedJoins = (T.mergedJoins ?? 0) + b.merges; }
  const p = chainMerge(T.pipes ?? [], (T.fluidNodes ?? []).map((n) => [n.x, n.y, n.z ?? 0]), true);
  if (p.merges) { T.pipes = p.out; T.mergedPipeJoins = (T.mergedPipeJoins ?? 0) + p.merges; }
}
function buildTile(T) {
  const floor = FLOORS[T.floor];
  const cx = (T.x0 + T.x1) / 2, cy = (T.y0 + T.y1) / 2;
  const loc = (p) => [(p[0] - cx) * 100, (p[1] - cy) * 100, (p[2] ?? 0) * 100];
  const hs = [], eps = [], lifts = [], passes = [], powerEnds = new Map(), made = { beltRuns: 0, beltLenM: 0, beltCorners: 0, derivedLifts: 0, railings: 0, dropped: [] };
  const where = T.id;
  const add = (h) => { stripTimestamps(h); hs.push(h); return h; };
  const ep = (o) => { eps.push(o); return o; };
  const pairs = [];

  // --- slab, holes, walls, columns
  for (const [x, y] of T.slab ?? []) add(cloneOf(tpl(SLAB_CLS), loc([x, y, -0.5]), 0));
  for (const o of T.passthroughs ?? []) {
    const h = add(cloneOf(tpl('Build_FoundationPassthrough_Lift_C'), loc([o.x, o.y, -0.5]), 0));
    passes.push({ h, pos: [o.x, o.y, -0.5], stream: o.stream });
  }
  const WALL_YAW = { S: 270, N: 90, W: 180, E: 0 };
  for (const w of T.walls ?? []) {
    if (w.kind === 'opening') continue;
    const mid = (w.a0 + w.a1) / 2;
    const p = w.side === 'S' || w.side === 'N' ? [mid, w.fixed, w.z0] : [w.fixed, mid, w.z0];
    if (!['concrete', 'window', 'door', 'band'].includes(w.kind)) { problem('wall-kind', `unknown wall kind ${w.kind}`, where); continue; }
    const cls = wallClass(w);
    if (!cls) continue;   // open doorway
    if (w.kind !== 'band' && Math.abs(w.z1 - w.z0 - 4) > EPS) problem('wall-height', `${w.kind} wall ${w.z0}-${w.z1} m is not 4 m tall`, where);
    paint(add(cloneOf(tpl(cls), loc(p), WALL_YAW[w.side])), w.kind === 'concrete' ? (w.z0 < 1e-6 ? 'plinth' : 'wall') : w.kind);
  }
  for (const c of T.columns ?? []) add(cloneOf(tpl('Build_PillarBase_C'), loc([c.x, c.y, 0]), 0));
  // facade frame and racks: structural beams (pivot at the start, local +X along the beam), cut at the tile joints by layout.py
  for (const bm of T.frame ?? []) {
    const d = K.sub(bm.p1, bm.p0), len = K.len(d);
    if (len < 0.5) continue;
    const ex = d.map((v) => v / len), q = Math.abs(ex[2]) > 0.9 ? K.quatFromAxes(ex, [0, 1, 0]) : K.quatYaw(K.ang([ex[0], ex[1]]));
    const h = add(noteTpl(fac.clone(tpl('Build_Beam_C'), loc(bm.p0), q)));
    h.e.properties.mLength.value = Math.round(len * 1000) / 10;
    paint(h, bm.role === 'rack' ? 'rack' : 'frame');
  }
  for (const lt of T.lights ?? []) add(cloneOf(tpl('Build_CeilingLight_C'), loc([lt.x, lt.y, lt.z]), 0));

  // --- machines (process machines: layout PORTS + lifts; facility buildings: buildings.json connectors)
  const handPlaced = [], stations = [], fac0 = { machines: 0, pipes: 0, pipeLenM: 0, pipeCorners: 0, fluidNodes: 0, railPieces: 0, railLenM: 0, droppedPipes: [] };
  // facility.py lists hand-placed buildings per tile (T.handPlaced, full machine records) instead of in T.machines
  for (const m of T.handPlaced ?? []) if (BUILD[m.class] && !(T.machines ?? []).some((x) => x.tag === m.tag)) facilityMachine({ ...m, handPlaced: true });
  for (const m of T.machines ?? []) {
    if (isFacilityMachine(m)) { facilityMachine(m); continue; }
    const yaw = m.yaw ?? 0;
    const h = add(cloneOf(tpl(m.class), loc([m.x, m.y, m.z ?? 0]), yaw));
    // Process templates may have stock left in the input from a previous recipe.
    K.emptyInventories(h);
    delete h.e.properties.mCurrentManufacturingProgress;
    setRecipe(h, m); setClock(h, m.clock ?? 1);
    const cn = machConns(h);
    if (m.in.length > cn.in.length || m.out.length > cn.out.length) problem('ports', `${m.tag}: layout has ${m.in.length}/${m.out.length} ports, ${m.class} has ${cn.in.length}/${cn.out.length}`, where);
    processInputs(m).forEach((p, k) => cn.in[k] && ep({ pos: [p.x, p.y, PORT_Z], role: 'in', kind: 'machine', h, comp: cn.in[k], centre: [m.x, m.y], yaw, tag: m.tag }));
    m.out.forEach((p, k) => cn.out[k] && ep({ pos: [p.x, p.y, PORT_Z], role: 'out', kind: 'machine', h, comp: cn.out[k], centre: [m.x, m.y], yaw, tag: m.tag }));
    const off = MACH[m.class]?.power ?? [0, 0, 0];
    const r = K.rot2(yaw, off);
    powerEnds.set(m.tag, { h, comp: K.powerComp(h), pos: [m.x + r[0] / 100, m.y + r[1] / 100, (m.z ?? 0) + off[2] / 100] });
  }
  function facilityMachine(m) {
    const B = BUILD[m.class], yaw = m.yaw ?? 0, base = [m.x, m.y, m.z ?? 0];
    const never = !!B.designer?.never;
    const hand = !!m.handPlaced || never;
    if (never && !m.handPlaced) problem('designer-class', `${m.tag} (${B.name ?? m.class}) can never be in a blueprint but is not marked handPlaced; left out of the tile and listed under handPlaced`, where);
    else if (!hand && DESIGNER && desRank(B.designer?.min) > desRank(DESIGNER)) problem('designer-class', `${m.tag} (${B.name ?? m.class}) needs the ${B.designer.min} Blueprint Designer; this tile is ${DESIGNER} (written, but the designer cannot open it)`, where);
    const at = (p) => K.add(base, [...K.rot2(yaw, p.slice(0, 2)).map((v) => v / 100), p[2] / 100]);
    const ports = portsOf(m.class).map((P) => ({ ...P, pos: at(P.p), normal: P.n ? [...K.rot2(yaw, P.n.slice(0, 2)), P.n[2]] : null }));
    // a layout that lists its own port points must agree with buildings.json (the connector = q.face when given, else q.x/q.y).
    // facility.py convention: q.x/q.y is where a drop/rise lift stands (beyond the face); a lift standing there is joined to the
    // connector by reference, as production machines are (lifts joined to buildings stand 0 to 3 m out along the connector normal)
    for (const [dir, list, kind] of [['in', m.in, 'belt'], ['out', m.out, 'belt'], ['in', m.pipeIn, 'pipe'], ['out', m.pipeOut, 'pipe']]) (list ?? []).forEach((q, k) => {
      const P = ports.filter((p) => p.dir === dir && p.kind === kind)[k] ?? (kind === 'pipe' ? ports.filter((p) => p.kind === 'pipe' && p.dir === 'any')[k] : undefined);
      if (!P) { problem('port-mismatch', `${m.tag} ${kind} ${dir} port ${k}: buildings.json has no such connector on ${m.class}`, where); return; }
      const c = q.face ?? [q.x, q.y];
      if (Math.hypot(P.pos[0] - c[0], P.pos[1] - c[1]) > 0.05) problem('port-mismatch', `${m.tag} ${kind} ${dir} port ${k} connector at (${c.map((v) => K.round(v, 2))}) but buildings.json puts ${P.name} at (${P.pos.slice(0, 2).map((v) => K.round(v, 2))}); the blueprint uses buildings.json`, where);
      if (kind !== 'belt' || !q.face) return;
      // the lift that serves this connector: at the port point, with its machine-side end at the connector height
      // (a drop lift's lower end feeds an input; a rise lift's lower end takes an output). Stacked connectors (containers:
      // z 1 and z 5) share one port point, so the height tells them apart.
      const lift = [...(T.lifts ?? []), ...(T.risers ?? [])].find((lf) => Math.hypot(lf.x - q.x, lf.y - q.y) < 0.05
        && Math.abs((dir === 'in' ? (lf.dir === 'down' ? lf.z0 : lf.z1) : (lf.dir === 'down' ? lf.z1 : lf.z0)) - P.pos[2]) < 0.05);
      if (!lift) return;
      const d = Math.hypot(P.pos[0] - q.x, P.pos[1] - q.y);
      if (d > LIFT_SNAP_MAX + 0.01) problem('port-lift-offset', `${m.tag} ${P.name}: the lift at (${q.x}, ${q.y}) stands ${K.round(d, 2)} m from the connector; lifts joined to buildings in community blueprints stand 0 to ${LIFT_SNAP_MAX} m out, so the game may not snap it (joined by reference)`, where);
      P.liftAt = [q.x, q.y, P.pos[2]];
    });
    if (hand) {
      const rec = { m, reason: m.handPlaced ? (m.reason ?? (never ? 'never blueprintable (buildings.json designer.never)' : 'handPlaced in the model')) : 'never blueprintable (buildings.json designer.never)', ports: [] };
      for (const P of ports) rec.ports.push(ep({ pos: P.liftAt ?? P.pos, role: P.kind === 'belt' ? P.dir : undefined, fluid: P.kind === 'pipe', kind: 'hand', tag: m.tag, comp: P.name, normal: P.liftAt ? null : P.normal, optional: true, centre: [m.x, m.y] }));
      // model belts/pipes that name this building must end on one of its connectors, or nothing snaps when it is placed by hand
      for (const x of [...(T.pipes ?? []).map((q) => ['pipe', q]), ...(T.belts ?? []).map((q) => ['belt', q])]) {
        const [kind, q] = x, pts = q.points ?? []; if (pts.length < 2) continue;
        const whole = FLOORS[T.floor]?.[kind === 'pipe' ? 'pipes' : 'belts']?.find((o) => o.id === String(q.id).replace(/~\d+$/, ''))?.points ?? pts;
        for (const [side, P] of [['from', pts[0]], ['to', pts[pts.length - 1]]]) {
          if (q[side]?.tag !== m.tag) continue;
          if (K.len(K.sub(P, side === 'from' ? whole[0] : whole[whole.length - 1])) > TOL) continue;   // a tile piece: the named end is elsewhere
          const near = rec.ports.filter((e) => !!e.fluid === (kind === 'pipe')).map((e) => ({ e, d: K.len(K.sub(e.pos, P)) })).sort((u, v) => u.d - v.d)[0];
          if (!near || near.d > TOL) problem('hand-port-gap', `${kind} ${q.id} ${side === 'from' ? 'starts' : 'ends'} at (${P.map((v) => K.round(v, 2))}) for ${m.tag}, but ${near ? `its connector ${near.e.comp} is at (${near.e.pos.map((v) => K.round(v, 2))}), ${K.round(near.d, 2)} m away` : `${m.class} has no ${kind} connector in buildings.json`}: nothing to snap the hand-placed building onto`, where);
        }
      }
      handPlaced.push(rec);
      return;
    }
    const t = tpl(m.class);
    let h, track = null;
    const ownTrack = t.entity.properties?.mRailroadTrack?.value?.pathName;
    if (ownTrack) {
      [h, track] = fac.cloneGroup(t, lib.byName(t.id, ownTrack), loc(base), K.quatYaw(yaw));
      noteTpl(h); noteTpl(track); add(track);
      h.e.properties = withProp(h.e.properties, t.entity.properties, 'mRailroadTrack', K.objProp('mRailroadTrack', track.e.instanceName));
      for (const c of t.comps) {
        const ref = c.properties?.mRailroadTrackConnection?.value?.pathName; if (!ref) continue;
        const mine = h.c[c.instanceName.split('.').pop()], tc = track.c[ref.split('.').pop()];
        mine.properties = withProp(mine.properties, c.properties, 'mRailroadTrackConnection', K.objProp('mRailroadTrackConnection', tc.instanceName));
      }
    } else h = cloneOf(t, loc(base), yaw);
    add(h); fac0.machines++;
    // truck stations: the game exports a FGDockingStationInfo actor (mStation, parentObject -> the station) with each one
    const infoTpl = lib.bps[t.id].objects.find((o) => K.isEntity(o) && o.properties?.mStation?.value?.pathName === t.entity.instanceName);
    if (infoTpl) {
      const nw = fac.warnings.length;
      const ih = fac.clone({ cls: K.short(infoTpl.typePath), id: t.id, entity: K.jclone(infoTpl), comps: [] }, loc(base), K.quatYaw(yaw));
      fac.warnings.length = nw;
      ih.e.properties.mStation = K.objProp('mStation', h.e.instanceName);
      ih.e.parentObject = K.objRef(h.e.instanceName);
      add(ih);
    }
    K.emptyInventories(h);
    if (m.role === 'generator' || /Generator/.test(m.class)) setClock(h, m.clock ?? 1);
    // process machines (Refinery, Blender, ...): the layout's recipe and clock, not the template's (#10013's refineries run an
    // alternate at 95 %); every connector the recipe uses is required (machine-belt-unfed / machine-pipe-unfed when left open)
    const proc = m.role === 'process' || B.role === 'process' || Boolean(m.recipePath);
    const need = new Set();
    if (proc) {
      if (m.recipePath) setRecipe(h, m); else problem('recipe-missing', `${m.tag} (${B.name ?? m.class}) has no recipePath: the machine is written without a recipe`, where);
      setClock(h, m.clock ?? 1);
      for (const [key, kind, dir] of [['in', 'belt', 'in'], ['out', 'belt', 'out'], ['pipeIn', 'pipe', 'in'], ['pipeOut', 'pipe', 'out']]) {
        const conns = ports.filter((P) => P.kind === kind && P.dir === dir);
        (m.io?.[key] ?? []).forEach((x, k) => {
          if (!((x.rate ?? 0) > 1e-9)) return;
          const q = (m[key] ?? [])[k], P = (q?.conn && conns.find((c) => c.name === q.conn)) || conns[k];
          if (!q || !P) { problem(kind === 'pipe' ? 'machine-pipe-unfed' : 'machine-belt-unfed', `${m.tag} ${x.item} ${x.rate}/min (${dir === 'in' ? 'recipe input' : 'recipe output'}): ${!P ? `${m.class} has no ${kind} ${dir} connector ${k} in buildings.json` : 'the layout lists no port for it'}`, where); return; }
          need.add(P.name);
        });
      }
    }
    for (const P of ports) ep({ pos: P.liftAt ?? P.pos, role: P.kind === 'belt' ? P.dir : undefined, fluid: P.kind === 'pipe', kind: 'machine', facility: true, h, comp: P.name, centre: [m.x, m.y], yaw, tag: m.tag, normal: P.liftAt ? null : P.normal, optional: true,
      required: ((m.role === 'generator' || /Generator/.test(m.class)) && P.dir === 'in') || need.has(P.name), process: proc && need.has(P.name), item: proc ? portItem(m, P) : undefined });
    if (m.dock && h.e.properties.mIsInLoadMode !== undefined) h.e.properties.mIsInLoadMode.value = m.dock.load !== false;
    else if (m.dock && /TrainDockingStation/.test(m.class) && m.dock.load !== undefined) h.e.properties.mIsInLoadMode = boolProp('mIsInLoadMode', m.dock.load !== false);
    if (B.power) {
      const comp = h.c[B.power.name] ? B.power.name : K.powerComp(h);
      if (comp) powerEnds.set(m.tag, { h, comp, pos: at(K.mul(v3(B.power.at), 100)) });
    }
    if (track) {   // integrated track ends in the model frame (from the template's relative geometry)
      const q0 = t.entity.transform.rotation, P0 = K.tr(t.entity), te = lib.byName(t.id, ownTrack).entity;
      const sp = te.properties.mSplineData.values.map((v) => v.properties.Location.value);
      const endLocal = (v) => K.qrot(K.qinv(q0), K.sub(K.add(K.tr(te), K.qrot(te.transform.rotation, [v.x, v.y, v.z])), P0));
      const ends = { TrackConnection0: at(endLocal(sp[0])), TrackConnection1: at(endLocal(sp[sp.length - 1])) };
      const plat = {}; for (const c of t.comps) { const ref = c.properties?.mRailroadTrackConnection?.value?.pathName; if (ref) plat[ref.split('.').pop()] = c.instanceName.split('.').pop(); }
      const hidden = t.comps.find((c) => c.properties?.mHiddenConnections)?.instanceName.split('.').pop();
      const S0 = { m, h, track, ends, plat, hidden, yaw };
      for (const [name, pos] of Object.entries(ends)) ep({ pos, kind: 'rail', h: track, comp: name, station: S0, optional: true, normal: K.unit(K.sub(pos, base)).map((v, i) => (i === 2 ? 0 : v)) });
      stations.push(S0);
    }
  }

  // --- splitters and mergers
  const nodes = [];
  for (const n of T.nodes ?? []) {
    if (!NODE_PORTS[n.kind]) { problem('node-kind', `belt node kind '${n.kind}' at (${n.x}, ${n.y}, ${n.z}) is not splitter, merger or end; left out`, where); continue; }
    const yaw = nodeYaw(n, floor);
    const cls = nodeClass(n);
    const h = add(cloneOf(tpl(cls), loc([n.x, n.y, n.z]), yaw));
    if (n.smart) setSortRules(h, n.smart);
    for (const [name, P] of Object.entries(NODE_PORTS[n.kind])) {
      const o = K.rot2(yaw, P.p);
      ep({ pos: [n.x + o[0] / 100, n.y + o[1] / 100, n.z], role: P.role, kind: 'node', h, comp: name, centre: [n.x, n.y], optional: true, normal: K.rot2(yaw, P.n) });
    }
    nodes.push({ n, h, P: [n.x, n.y, n.z] });
  }

  // --- lifts (model drop/rise lifts, risers, and vertical runs of belts)
  const makeLift = (inPos, outPos, tier, meta) => {
    tierLock('lifts', `Mk${tierN(tier, where)}`, `lift at (${K.round(inPos[0], 2)}, ${K.round(inPos[1], 2)})${meta.machine ? ' for ' + meta.machine : meta.belt ? ' in belt ' + meta.belt : ''}`, where);
    const h = add(cloneOf(liftTpl(`Build_ConveyorLiftMk${tierN(tier, where)}_C`), loc(inPos), 0));
    const L0 = { h, inPos, outPos, meta };
    L0.base = ep({ pos: inPos, role: 'in', kind: 'lift', h, comp: 'ConveyorAny0', lift: L0, end: 'base' });
    L0.top = ep({ pos: outPos, role: 'out', kind: 'lift', h, comp: 'ConveyorAny1', lift: L0, end: 'top' });
    if (Math.abs(outPos[2] - inPos[2]) < 1 - EPS) problem('lift-short', `lift at (${inPos[0]}, ${inPos[1]}) is ${Math.abs(outPos[2] - inPos[2])} m tall`, where);
    lifts.push(L0);
    return L0;
  };
  for (const lf of T.lifts ?? []) {
    const zin = lf.dir === 'down' ? lf.z1 : lf.z0, zout = lf.dir === 'down' ? lf.z0 : lf.z1;
    makeLift([lf.x, lf.y, zin], [lf.x, lf.y, zout], lf.tier, { kind: lf.kind, machine: lf.machine });
  }
  for (const r of T.risers ?? []) {
    const hole = passes.find((p) => Math.hypot(p.pos[0] - r.x, p.pos[1] - r.y) < TOL);
    let z0 = r.z0, z1 = r.z1;
    // 'through' = a pure pass-through floor: one lift from the floor hole to the slab above (upper + lower part in one)
    const fromHole = r.part === 'upper' || r.part === 'through', toSlab = r.part === 'lower' || r.part === 'through';
    if (fromHole && hole) { if (Math.abs(z0) < EPS) z0 = -0.5; if (Math.abs(z1) < EPS) z1 = -0.5; }
    if (fromHole && !hole) problem('riser-no-hole', `${r.part} riser ${r.stream} at (${r.x}, ${r.y}) has no floor hole in this tile`, where);
    const L0 = makeLift([r.x, r.y, z0], [r.x, r.y, z1], r.tier, { kind: 'riser', part: r.part === 'through' ? 'lower' : r.part, through: r.part === 'through', stream: r.stream });
    if (toSlab) { const e = Math.abs(z1 - (T.z1)) < EPS ? L0.top : Math.abs(z0 - T.z1) < EPS ? L0.base : null; if (e) e.coupling = 'lift'; }
  }

  // --- belts: split at splitters/mergers (trim 1 m to the attachment connector), vertical runs become lifts
  for (const b of T.belts ?? []) {
    const pts = dedupe(b.points);
    if (pts.length < 2) { problem('belt-degenerate', `belt ${b.id} has zero length in this tile`, where); continue; }
    tierLock('belts', `Mk${tierN(b.tier, where)}`, `belt ${b.id}`, where);
    const total = plen(pts);
    const st = nodes.map((nd) => ({ nd, s: paramOn(pts, nd.P) })).filter((x) => x.s !== null).sort((a, c) => a.s - c.s);
    const cuts = [{ s: 0, nd: st.find((x) => x.s < TOL)?.nd }];
    for (const x of st) if (x.s > TOL && x.s < total - TOL) cuts.push({ s: x.s, nd: x.nd });
    cuts.push({ s: total, nd: st.find((x) => x.s > total - TOL)?.nd });
    for (let i = 0; i + 1 < cuts.length; i++) {
      let s0 = cuts[i].s, s1 = cuts[i + 1].s;
      const raw = slice(pts, s0, s1);
      let piece = raw;
      if (cuts[i].nd) piece = trim(piece, 'start', b.id);
      if (piece && cuts[i + 1].nd) piece = trim(piece, 'end', b.id);
      if (!piece) {   // unbuildable piece: shorter than the 1 m from the attachment centre to its connector
        const hl = runsOf(raw).filter((r) => r.axis === 'h').reduce((t, r) => t + K.len(K.sub(r.b, r.a)), 0);
        made.dropped.push({ belt: b.id, lengthM: K.round(hl, 3), trimsM: (cuts[i].nd ? 1 : 0) + (cuts[i + 1].nd ? 1 : 0) });
        continue;
      }
      // consecutive horizontal runs form one belt; a horizontal corner is rounded (radius 2 m, as game-built belts), vertical runs are lifts
      const groups = [];
      for (const r of runsOf(piece)) {
        if (K.len(K.sub(r.b, r.a)) < EPS) continue;
        const last = groups[groups.length - 1];
        if (r.axis === 'h' && last?.axis === 'h') last.runs.push(r); else groups.push({ axis: r.axis, runs: [r] });
      }
      for (const g of groups) {
        if (g.axis === 'v') { for (const r of g.runs) { makeLift(r.a, r.b, b.tier, { kind: 'belt-vertical', belt: b.id, stream: b.stream }); made.derivedLifts++; } continue; }
        if (g.axis !== 'h') { problem('belt-slope', `belt ${b.id} has a sloped segment`, where); continue; }
        const poly = [g.runs[0].a, ...g.runs.map((r) => r.b)];
        const chunks = g.runs.length === 1 && K.len(K.sub(g.runs[0].b, g.runs[0].a)) <= BELT_MAX_M + EPS ? [poly] : chunkPolyline(poly, BELT_MAX_M);
        for (const ch of chunks) {
          const runs = runsOf(ch), l = plen(ch), d0 = runs[0].d, d1 = runs[runs.length - 1].d;
          const h = add(cloneOf(tpl(`Build_ConveyorBeltMk${tierN(b.tier, where)}_C`, (o) => o.properties.mSplineData.values.length === 2), loc(ch[0]), 0));
          if (runs.length === 1) setSpline(h, d0, l * 100);
          else {
            const sp = pipeSpline(ch.map((q) => K.mul(K.sub(q, ch[0]), 100)), BELT_BEND_R, BELT_K90);
            setPipeSpline(h, sp); made.beltCorners += sp.corners;
            for (let k = 1; k < runs.length; k++) {
              if (K.dot(runs[k - 1].d, runs[k].d) < -0.99) problem('belt-reversal', `belt ${b.id} turns back on itself at (${runs[k].a})`, where);
              if (Math.min(K.len(K.sub(runs[k - 1].b, runs[k - 1].a)), K.len(K.sub(runs[k].b, runs[k].a))) < 2 * BELT_BEND_R - EPS) problem('belt-corner-tight', `belt ${b.id}: corner at (${runs[k].a.map((v) => K.round(v, 2))}) has a leg shorter than ${2 * BELT_BEND_R} m, so the bend radius is below the 2 m of game-built belts`, where);
            }
          }
          ep({ pos: ch[0], role: 'in', kind: 'belt', h, comp: 'ConveyorAny0', flow: d0, belt: b.id, bkind: endKindAt(b, ch[0]) });
          ep({ pos: ch[ch.length - 1], role: 'out', kind: 'belt', h, comp: 'ConveyorAny1', flow: d1, belt: b.id, bkind: endKindAt(b, ch[ch.length - 1]) });
          made.beltRuns++; made.beltLenM += l;
          if (l > 56 + EPS) problem('belt-long', `belt run ${b.id} is ${K.round(l, 1)} m (> 56 m)`, where);
          if (l < 0.5 - EPS) problem('belt-short', `belt run ${b.id} is ${K.round(l, 2)} m`, where);
        }
      }
    }
  }
  function trim(piece, which, id) {
    const pts = which === 'start' ? piece : [...piece].reverse();
    const d = K.sub(pts[1], pts[0]), l = K.len(d);
    if (axisOf(d) !== 'h' || l < 1 - EPS) { problem('node-trim', `belt ${id}: the piece next to a splitter/merger is ${axisOf(d) === 'h' ? K.round(l, 2) + ' m' : 'not horizontal'} long but the attachment connector is 1 m from its centre, so the piece is left out (a tile cut falls within 1 m of the attachment); a coupling bridge, if any, starts or ends at the attachment connector itself`, where); return null; }
    const out = [K.add(pts[0], K.mul(d, 1 / l)), ...pts.slice(1)];
    return dedupe(which === 'start' ? out : out.reverse());
  }

  // --- fluid nodes (junction, pump, valve, buffer): oriented by the pipes that meet them
  const fnodes = [];
  const pipePts = (T.pipes ?? []).map((p) => ({ p, pts: dedupe(p.points ?? []) })).filter((x) => x.pts.length >= 2);
  for (const n of T.fluidNodes ?? []) {
    const spec = nodeSpec(n);
    if (!spec) { problem('fluid-node-kind', `fluid node ${n.kind} at (${n.x}, ${n.y}, ${n.z}) has no class`, where); continue; }
    const P = [n.x, n.y, n.z ?? 0];
    if (n.kind === 'pump' || /PipelinePump/.test(spec.cls)) tierLock('pumps', spec.cls === 'Build_PipelinePumpMk2_C' ? 'Mk2' : 'Mk1', `pump ${n.id ?? ''} at (${P.map((v) => K.round(v, 2))})`.replace('pump  at', 'pump at'), where);
    if (spec.cls === 'Build_IndustrialTank_C' && BASIS?.storage && !BASIS.storage.includes(spec.cls)) problem('buffer-locked', `${n.kind} at (${P.map((v) => K.round(v, 2))}) is an Industrial Fluid Buffer, which this base's basis has not unlocked`, where);
    if (spec.B.designer?.never || (DESIGNER && desRank(spec.B.designer?.min) > desRank(DESIGNER))) problem('designer-class', `${n.kind} ${spec.cls} is not allowed in the ${DESIGNER} designer`, where);
    // outward directions of the pipes at the node, and the flow direction through it
    const dirs = [], flow = [];
    for (const { p, pts } of pipePts) {
      const s = paramOn(pts, P); if (s === null) continue;
      const total = plen(pts);
      if (s > TOL) { const d = dirAt(pts, s, -1); dirs.push(K.mul(d, -1)); flow.push(d); }
      if (s < total - TOL) { const d = dirAt(pts, s, 1); dirs.push(d); flow.push(d); }
      void p;
    }
    let q;
    if (spec.axial) {
      const d = flow[0] ?? v3(K.rot2(n.yaw ?? 0, [1, 0]));
      if (flow.some((f) => K.dot(f, d) < 0.99)) problem('pipe-node-axis', `${n.kind} at (${P}) has pipes that do not run straight through it`, where);
      const horiz = Math.hypot(d[0], d[1]) > 1e-6;
      const ey = horiz ? K.unit([-d[1], d[0], 0]) : v3(K.rot2(n.yaw ?? 0, [0, 1]));
      q = K.quatFromAxes(K.unit(d), ey);
    } else if (spec.trim !== null) {   // junction: connectors on local +-X, +-Y
      const vert = dirs.find((d) => Math.abs(d[2]) > 0.99), hor = dirs.find((d) => Math.abs(d[2]) < 1e-6);
      if (vert) q = K.quatFromAxes(hor ?? v3(K.rot2(n.yaw ?? 0, [1, 0])), [0, 0, 1]);
      else q = K.quatYaw(n.yaw ?? (hor ? K.ang(hor) : 0));
      const axes = [[1, 0, 0], [0, 1, 0]].map((a) => K.qrot(q, a));
      if (dirs.some((d) => !axes.some((a) => Math.abs(K.dot(a, d)) > 0.99))) problem('pipe-node-axis', `junction at (${P}) has a pipe off its four connector axes`, where);
    } else q = K.quatYaw(n.yaw ?? 0);
    const h = add(cloneQ(tpl(spec.cls), loc(P), q));
    K.emptyInventories(h); fac0.fluidNodes++;
    const rec = { n, P, h, spec, q };
    for (const c of spec.ports) ep({ pos: K.add(P, K.mul(K.qrot(q, c.p), 0.01)), kind: 'fnode', fluid: true, h, comp: c.name, normal: K.qrot(q, c.n ?? [1, 0, 0]), optional: n.kind === 'junction' || n.kind === 'buffer', role: c.role, node: rec });
    if (spec.B.power) {
      const id = n.id ?? n.tag ?? `${n.kind}@${P.map((v) => K.round(v, 2)).join(',')}`;
      rec.powerId = id;
      powerEnds.set(id, { h, comp: h.c[spec.B.power.name] ? spec.B.power.name : K.powerComp(h), pos: K.add(P, K.mul(K.qrot(q, K.mul(v3(spec.B.power.at), 100)), 0.01)) });
    }
    fnodes.push(rec);
  }

  // --- pipes: cut at junctions/pumps/valves (trimmed to their connectors), one spline per run (corners rounded), Mk1/Mk2
  for (const { p, pts } of pipePts) {
    const tier = pipeTier(p.tier), cls = PIPE_CLS[tier];
    tierLock('pipes', tier, `pipe ${p.id}`, where);
    const total = plen(pts);
    const st = fnodes.filter((x) => x.spec.trim !== null).map((nd) => ({ nd, s: paramOn(pts, nd.P) })).filter((x) => x.s !== null).sort((a, c) => a.s - c.s);
    const cuts = [{ s: 0, nd: st.find((x) => x.s < TOL)?.nd }];
    for (const x of st) if (x.s > TOL && x.s < total - TOL) cuts.push({ s: x.s, nd: x.nd });
    cuts.push({ s: total, nd: st.find((x) => x.s > total - TOL)?.nd });
    let prevEnd = null;
    for (let i = 0; i + 1 < cuts.length; i++) {
      const t0 = cuts[i].nd?.spec.trim ?? 0, t1 = cuts[i + 1].nd?.spec.trim ?? 0;
      const s0 = cuts[i].s + t0, s1 = cuts[i + 1].s - t1;
      const runs = runsOf(slice(pts, cuts[i].s, cuts[i + 1].s));
      if (!runs.length) continue;
      if ((t0 && K.len(K.sub(runs[0].b, runs[0].a)) < t0 + 0.25) || (t1 && K.len(K.sub(runs[runs.length - 1].b, runs[runs.length - 1].a)) < t1 + 0.25) || s1 - s0 < 0.25) {
        problem('pipe-node-trim', `pipe ${p.id}: the piece next to a ${cuts[i].nd ? cuts[i].nd.n.kind : cuts[i + 1].nd.n.kind} is too short to reach its connector (${K.round(s1 - s0 + t0 + t1, 2)} m, connectors ${t0 || t1} m from the centre); left out`, where);
        fac0.droppedPipes.push({ pipe: p.id, lengthM: K.round(cuts[i + 1].s - cuts[i].s, 3), trimsM: t0 + t1 });
        prevEnd = null; continue;
      }
      const piece = slice(pts, s0, s1);
      prevEnd = null;   // chunks of one piece are joined end to end; pieces meet at their node, never directly
      for (const ch of chunkPolyline(piece, PIPE_MAX_M)) {
        const org = ch[0];
        const sp = pipeSpline(ch.map((q) => K.mul(K.sub(q, org), 100)));
        if (sp.points.length < 2) continue;
        const h = add(cloneOf(tpl(cls, (o) => o.properties.mSplineData?.values.length === 2), loc(org), 0));
        setPipeSpline(h, sp);
        for (let k = 1; k + 1 < ch.length; k++) {
          const a = K.unit(K.sub(ch[k], ch[k - 1])), b = K.unit(K.sub(ch[k + 1], ch[k]));
          if (K.dot(a, b) < -0.99) problem('pipe-reversal', `pipe ${p.id} turns back on itself at (${ch[k]})`, where);
          if (Math.min(K.len(K.sub(ch[k], ch[k - 1])), K.len(K.sub(ch[k + 1], ch[k]))) < 2 * PIPE_BEND_R - EPS) problem('pipe-corner-tight', `pipe ${p.id}: corner at (${ch[k].map((v) => K.round(v, 2))}) has a leg shorter than 2 m, bend radius reduced`, where);
        }
        const d0 = K.unit(K.sub(ch[1], ch[0])), d1 = K.unit(K.sub(ch[ch.length - 1], ch[ch.length - 2]));
        const a = ep({ pos: ch[0], kind: 'pipe', fluid: true, h, comp: 'PipelineConnection0', normal: K.mul(d0, -1), pipe: p.id, pkind: endKindAt(p, ch[0]), end: 'start', tier });
        const b = ep({ pos: ch[ch.length - 1], kind: 'pipe', fluid: true, h, comp: 'PipelineConnection1', normal: d1, pipe: p.id, pkind: endKindAt(p, ch[ch.length - 1]), end: 'end', tier });
        if (prevEnd && K.len(K.sub(prevEnd.pos, a.pos)) < TOL) { prevEnd.partner = a; a.partner = prevEnd; pairs.push([prevEnd, a]); }
        prevEnd = b;
        fac0.pipes++; fac0.pipeLenM += plen(ch); fac0.pipeCorners += sp.corners;
      }
    }
  }

  // --- rails: station/platform rails come with the buildings (integrated track); other rails are straight Build_RailroadTrack_C pieces
  const rails = [];
  const railPiece = (id, a, b) => {
    const d = K.unit(K.sub(b, a)), l = K.len(K.sub(b, a));
    const h = add(cloneOf(tpl('Build_RailroadTrack_C', (o) => o.properties.mSplineData?.values.length === 2), loc(a), 0));
    setRailSpline(h, d, l * 100);
    const e0 = ep({ pos: a, kind: 'rail', h, comp: 'TrackConnection0', normal: K.mul(d, -1), optional: true, rail: id });
    const e1 = ep({ pos: b, kind: 'rail', h, comp: 'TrackConnection1', normal: d, optional: true, rail: id });
    rails.push({ id, h, e0, e1 }); fac0.railPieces++; fac0.railLenM += l;
    return [e0, e1];
  };
  const railLine = (id, pts) => {
    const runs = runsOf(pts);
    if (runs.length > 1) problem('rail-corner', `rail ${id} has ${runs.length - 1} corner(s); straight track pieces meet at an angle there (lay a curve by hand)`, where);
    if (runs.some((r) => Math.abs(r.d[2]) > 0.1)) problem('rail-grade', `rail ${id} is steeper than 10%`, where);
    for (const r of runs) {
      const L = K.len(K.sub(r.b, r.a)), n = Math.ceil(L / RAIL_MAX_M - 1e-9);
      for (let k = 0; k < n; k++) railPiece(id, K.add(r.a, K.mul(r.d, (L * k) / n)), K.add(r.a, K.mul(r.d, (L * (k + 1)) / n)));
    }
  };
  for (const r of T.rails ?? []) {
    const pts = dedupe(r.points ?? []);
    if (pts.length < 2) continue;
    if (r.kind === 'station' || r.kind === 'platform') {
      // the part covered by integrated tracks is the buildings' own; uncovered stretches become track pieces
      const iv = [];
      for (const S0 of stations) { const a = paramOn(pts, S0.ends.TrackConnection0), b = paramOn(pts, S0.ends.TrackConnection1); if (a !== null && b !== null) { iv.push([Math.min(a, b), Math.max(a, b)]); S0.onRail = r.id; } }
      iv.sort((x, y) => x[0] - y[0]);
      let s = 0; const total = plen(pts);
      for (const [a, b] of iv) { if (a - s > 0.5) railLine(r.id, slice(pts, s, a)); s = Math.max(s, b); }
      if (total - s > 0.5) railLine(r.id, slice(pts, s, total));
    } else railLine(r.id, pts);
  }
  for (const S0 of stations) if ((T.rails ?? []).length && !S0.onRail) problem('rail-mismatch', `${S0.m.tag} (${K.short(S0.m.class)}): its track (${S0.ends.TrackConnection0.map((v) => K.round(v, 2))} to ${S0.ends.TrackConnection1.map((v) => K.round(v, 2))}) is on no station/platform rail of the model`, where);

  // --- power poles and lines
  for (const p of T.poles ?? []) {
    const h = add(cloneOf(tpl('Build_PowerPoleMk1_C'), loc([p.x, p.y, p.z ?? 0]), 0));
    powerEnds.set(p.id, { h, comp: 'PowerConnection', pos: [p.x, p.y, (p.z ?? 0) + POLE_CONN[2] / 100] });
  }
  const makeLine = (a, b, frameLoc) => {
    const h = cloneOf(tpl('Build_PowerLine_C'), frameLoc(b.pos), 0);
    stripTimestamps(h);
    const sP = frameLoc(a.pos), tP = frameLoc(b.pos);
    h.e.specialProperties.source = K.objRef(a.h.c[a.comp].instanceName);
    h.e.specialProperties.target = K.objRef(b.h.c[b.comp].instanceName);
    const wi = h.e.properties.mWireInstances.values[0].properties;
    const v = (q) => ({ x: q[0], y: q[1], z: q[2] });
    wi.Locations[0].value = v(sP); wi.Locations[1].value = v(tP);
    wi.CachedRelativeLocations[0].value = v(K.sub(sP, tP)); wi.CachedRelativeLocations[1].value = v([0, 0, 0]);
    h.e.properties.mCachedLength.value = K.len(K.sub(sP, tP));
    K.addWire(a.h.c[a.comp], h.e.instanceName); K.addWire(b.h.c[b.comp], h.e.instanceName);
    return h;
  };
  for (const [a, b] of T.powerLines ?? []) {
    const A = powerEnds.get(a), B = powerEnds.get(b);
    if (!A || !B) { problem('power-end', `power line ${a} -> ${b}: end not in tile`, where); continue; }
    add(makeLine(A, B, loc));
  }

  // --- signs
  for (const s of T.signs ?? []) {
    const face = K.rot2((s.yaw ?? 0) - 90, [1, 0]);          // model yaw 90 = faces +X, 270 = faces -X (see report)
    const h = add(cloneOf(tpl('Build_StandaloneWidgetSign_SmallVeryWide_C', (o) => /Sign4x1_1/.test(o.properties?.mActivePrefabLayout?.value?.pathName ?? '')), loc([s.x, s.y, s.z]), K.ang(face) - 90));
    setSign(h, s.text, s.label);
  }

  // --- stair tower
  for (const f of T.flights ?? []) {
    const up = f.yTo > f.yFrom ? [0, 1] : [0, -1];
    add(cloneOf(tpl('Build_CatwalkStairs_C'), loc([(f.x0 + f.x1) / 2, (f.yFrom + f.yTo) / 2, f.z0]), K.ang(up)));
    if (Math.abs(f.z1 - f.z0 - 4) > EPS || Math.abs(Math.abs(f.yTo - f.yFrom) - 4) > EPS || Math.abs(f.x1 - f.x0 - 4) > EPS) problem('stair-size', 'flight is not 4x4x4 m', where);
  }
  const absZ = (z) => T.ffl + z;
  for (const ld of T.landings ?? []) {
    const north = ld.y0 > L.stair.y0 + EPS, outward = north ? [0, 1] : [0, -1];
    const flightEdgeY = north ? ld.y0 : ld.y1, outerY = north ? ld.y1 : ld.y0;
    const ym = (ld.y0 + ld.y1) / 2;
    for (let cxl = ld.x0; cxl < ld.x1 - EPS; cxl += 4) {
      // In-game check at HM-1: the T has its guard rail on local +X.
      // Point it out of the tower so both lanes remain open at the turn.
      add(cloneOf(tpl('Build_CatwalkT_C'), loc([cxl + 2, ym, ld.z]), K.ang(outward)));
      // flight edge open only if a flight in this lane starts or ends here
      const lane = L.stair.flights.some((fl) => Math.abs(fl.x0 - cxl) < EPS && ((Math.abs(fl.z0 - absZ(ld.z)) < EPS && Math.abs(fl.yFrom - flightEdgeY) < EPS) || (Math.abs(fl.z1 - absZ(ld.z)) < EPS && Math.abs(fl.yTo - flightEdgeY) < EPS)));
      if (!lane) { add(cloneOf(tpl('Build_Railing_01_C'), loc([cxl + 2, flightEdgeY, ld.z]), -90)); made.railings++; }
      if (Math.abs(cxl - L.stair.x0) < EPS) { add(cloneOf(tpl('Build_Railing_01_C'), loc([cxl, ym, ld.z]), 0)); made.railings++; }  // tower's outer (west) face
      void outerY;
    }
  }

  // --- connect: out -> in at the same point (belts, lifts, attachments, machines)
  const handoffs = [];
  const join = (a, b) => {
    a.partner = b; b.partner = a;
    if (a.kind === 'hand' || b.kind === 'hand') { const hp = a.kind === 'hand' ? a : b, o = a.kind === 'hand' ? b : a; handoffs.push({ hand: hp, end: o }); o.handoff = hp.tag; }
    else pairs.push([a, b]);
  };
  for (const a of eps) if (a.role === 'out' && !a.fluid && !a.partner) {
    const c = eps.filter((b) => b.role === 'in' && !b.fluid && b.h !== a.h && !(a.kind === 'hand' && b.kind === 'hand') && K.len(K.sub(a.pos, b.pos)) < TOL);
    if (!c.length) continue;
    const pick = c.find((b) => !b.optional) ?? c[0];
    if (c.length > 1) problem('split-missing', `output ${desc(a)} meets ${c.length} inputs at (${a.pos.map((v) => K.round(v, 2))}): ${c.map(desc).join(' and ')}; one output can feed one input, a splitter is missing (connected: ${desc(pick)})`, where);
    if (pick.partner) { problem('double', `input at (${pick.pos.map((v) => K.round(v, 2))}) fed twice`, where); continue; }
    join(a, pick);
  }
  // fluids: any two pipe connectors at one point that face each other (pipe end, attachment, machine, hand-placed port)
  const fl = eps.filter((e) => e.fluid);
  for (const a of fl) {
    if (a.partner) continue;
    const c = fl.filter((b) => b !== a && !b.partner && b.h !== a.h && !(a.kind === 'hand' && b.kind === 'hand') && K.len(K.sub(a.pos, b.pos)) < TOL && (!a.normal || !b.normal || K.dot(a.normal, b.normal) < -0.9));
    if (!c.length) continue;
    const pick = c.find((b) => b.kind !== 'pipe') ?? c[0];
    if (c.length > 1 && a.kind === 'pipe' && c.filter((b) => b.kind === 'pipe').length > 1) problem('pipe-dangling', `${c.length + 1} pipe ends meet at (${a.pos.map((v) => K.round(v, 2))}) (${[a, ...c].map(desc).join(', ')}); a junction is missing there, only two are joined`, where);
    join(a, pick);
  }
  // rails: track ends at one point; station/platform ends also chain the platforms
  const rl = eps.filter((e) => e.kind === 'rail');
  const railGroups = [];
  for (const a of rl) { if (a.group) continue; const g = rl.filter((b) => !b.group && K.len(K.sub(a.pos, b.pos)) < 0.05); for (const b of g) b.group = g; railGroups.push(g); }
  const railLinks = [];
  for (const g of railGroups) {
    if (g.length > 2) problem('rail-switch', `${g.length} track ends meet at (${g[0].pos.map((v) => K.round(v, 2))}): a switch; the game adds the switch control when the track is built by hand (none in the blueprint)`, where);
    for (let i = 0; i < g.length; i++) for (let j = i + 1; j < g.length; j++) {
      const a = g[i], b = g[j];
      if (a.h === b.h || K.dot(a.normal, b.normal) > -0.9) continue;
      K.linkTrack(a.h.c[a.comp], b.h.c[b.comp]); a.partner ??= b; b.partner ??= a; railLinks.push([a, b]);
      if (a.station && b.station) K.linkPlatforms(a.station.h.c[a.station.plat[a.comp]], b.station.h.c[b.station.plat[b.comp]]);
    }
  }
  for (const S0 of stations) {   // platform turned against the chain: mIsOrientationReversed
    const nb = stations.find((o) => o !== S0 && Object.values(S0.ends).some((p) => Object.values(o.ends).some((q) => K.len(K.sub(p, q)) < 0.05)));
    if (nb && /DockingStation/.test(S0.m.class) && Math.abs(K.norm360(S0.yaw - nb.yaw) - 180) < 1) S0.h.e.properties.mIsOrientationReversed = boolProp('mIsOrientationReversed', true);
  }
  // one RailroadSubsystem power component per rail network (stations and platforms joined by track), as the game exports it
  const railNet = new Map();
  const findNet = (h) => { let r = h; while (railNet.get(r) && railNet.get(r) !== r) r = railNet.get(r); return r; };
  for (const x of [...stations.map((s) => s.track), ...rails.map((r) => r.h)]) railNet.set(x, x);
  for (const [a, b] of railLinks) railNet.set(findNet(a.h), findNet(b.h));
  const nets = new Map();
  for (const S0 of stations) { const k = findNet(S0.track); (nets.get(k) ?? nets.set(k, []).get(k)).push(S0); }
  const subsystems = [];
  for (const group of nets.values()) {
    const comp = lib.object('11103', (o) => o.parentEntityName === K.RAIL_SUBSYSTEM);
    comp.instanceName = `${K.RAIL_SUBSYSTEM}.FGPowerConnectionComponent_${fac.seq++}`;
    comp.properties = { mHiddenConnections: K.objArrayProp('mHiddenConnections', []) };
    for (const S0 of group) if (S0.hidden && S0.h.c[S0.hidden]) {
      const tplC = tpl(S0.m.class).comps.find((c) => c.instanceName.endsWith('.' + S0.hidden));
      const pc = S0.h.c[S0.hidden];
      pc.properties = withProp(pc.properties, tplC?.properties, 'mHiddenConnections', K.objArrayProp('mHiddenConnections', [comp.instanceName]));
      comp.properties.mHiddenConnections.values.push(K.objRef(pc.instanceName));
    }
    subsystems.push(comp); hs.push({ all: [comp], cls: 'RailroadSubsystem', subsystem: true, e: null, c: {} });
  }
  for (const [a, b] of pairs) K.connect(a.h, a.comp, b.h, b.comp);
  // lift orientation from the partners
  const faceOf = (e) => {
    const p = e.partner;
    if (!p) return null;
    if (p.kind === 'belt') return K.unit((p.role === 'in' ? p.flow : K.mul(p.flow, -1)).slice(0, 2));
    if (p.kind === 'node') return K.unit(K.sub(p.centre, e.pos.slice(0, 2)));
    if ((p.kind === 'machine' && p.facility) || p.kind === 'hand') return p.normal ? K.unit(K.mul(p.normal.slice(0, 2), -1)) : null;
    if (p.kind === 'machine') { const ay = K.rot2(p.yaw, [0, 1]); return K.mul(ay, Math.sign(K.dot(K.sub(p.centre, e.pos.slice(0, 2)), ay)) || 1); }
    return null;
  };
  for (const lf of lifts) {
    const fb = faceOf(lf.base), ft = faceOf(lf.top);
    const yaw = K.ang(fb ?? ft ?? [1, 0]), topYaw = K.norm360(K.ang(ft ?? fb ?? [1, 0]) - yaw);
    lf.h.e.transform.rotation = K.quatYaw(yaw);
    setTop(lf.h, (lf.outPos[2] - lf.inPos[2]) * 100, topYaw);
  }
  // floor holes: snap the lift ends that sit on them
  for (const ps of passes) {
    const ends = eps.filter((e) => e.kind === 'lift' && K.len(K.sub(e.pos, ps.pos)) < TOL);
    if (!ends.length) problem('hole-unused', `floor hole ${ps.stream} at (${ps.pos[0]}, ${ps.pos[1]}) has no lift`, where);
    for (const e of ends) {
      const other = e.end === 'base' ? e.lift.outPos : e.lift.inPos;
      const above = other[2] > ps.pos[2];
      e.lift.h.e.properties.mSnappedPassthroughs.values[e.end === 'base' ? 0 : 1] = K.objRef(ps.h.e.instanceName);
      ps.h.e.properties[above ? 'mTopSnappedConnection' : 'mBottomSnappedConnection'] = K.objProp(above ? 'mTopSnappedConnection' : 'mBottomSnappedConnection', e.h.c[e.comp].instanceName);
      e.hole = ps; ps.used = true;
    }
  }
  // generators must be fed (fuel belt and/or pipe, water pipe)
  for (const e of eps) if (e.required && !e.partner && e.process) problem(e.fluid ? 'machine-pipe-unfed' : 'machine-belt-unfed', `${e.tag} ${e.comp} (${e.fluid ? 'pipe' : 'belt'}${e.item ? ', ' + e.item : ''}) at (${e.pos.map((v) => K.round(v, 2))}) is not connected: the recipe ${e.comp.includes('Out') ? 'output has nowhere to go' : 'input gets nothing'} in this tile`, where);
  for (const e of eps) if (e.required && !e.partner && !e.process) problem('generator-unfed', `${e.tag} ${e.comp} (${e.fluid ? 'pipe' : 'belt'}) at (${e.pos.map((v) => K.round(v, 2))}) is not connected: the generator gets no ${e.fluid ? 'water/fuel' : 'fuel'} in this tile`, where);
  // pumps need power
  const powered = new Set((T.powerLines ?? []).flat());
  for (const nd of fnodes) if (nd.powerId && !powered.has(nd.powerId)) problem('pump-unpowered', `${nd.n.kind} ${nd.powerId} has no power line in this tile (give the fluid node an id and a power line, or wire it by hand)`, where);
  // open ends
  const open = eps.filter((e) => !e.partner && !e.optional);
  const unusedNodePorts = eps.filter((e) => !e.partner && e.optional && e.kind === 'node').length;
  const railOpen = rl.filter((e) => !e.partner);

  return { T, cx, cy, loc, hs, eps, lifts, passes, powerEnds, pairs, open, unusedNodePorts, made, makeLine, handPlaced, handoffs, stations, rails, railOpen, subsystems, fnodes, fac: fac0 };
}
function dirAt(pts, s, side) {   // direction of the polyline just before (side -1) or after (side +1) arc position s
  let acc = 0;
  for (let i = 0; i + 1 < pts.length; i++) {
    const l = K.len(K.sub(pts[i + 1], pts[i])), d = K.unit(K.sub(pts[i + 1], pts[i]));
    if (side < 0 ? s > acc + TOL && s <= acc + l + TOL : s >= acc - TOL && s < acc + l - TOL) return d;
    acc += l;
  }
  return side < 0 ? K.unit(K.sub(pts[pts.length - 1], pts[pts.length - 2])) : K.unit(K.sub(pts[1], pts[0]));
}

// ============================================================ expectations from the layout (independent of the builder)
function expected(T) {
  const e = {};
  const inc = (k, n = 1) => { e[k] = (e[k] ?? 0) + n; };
  if (T.slab?.length) inc(SLAB_CLS, T.slab.length);
  for (const w of T.walls ?? []) {
    const c = wallClass(w);
    if (c) inc(c);
  }
  if (T.columns?.length) inc('Build_PillarBase_C', T.columns.length);
  const beams = (T.frame ?? []).filter((b) => K.len(K.sub(b.p1, b.p0)) >= 0.5).length;
  if (beams) inc('Build_Beam_C', beams);
  if (T.lights?.length) inc('Build_CeilingLight_C', T.lights.length);
  const st = [];
  for (const m of T.machines ?? []) {
    if (isFacilityMachine(m) && (m.handPlaced || BUILD[m.class].designer?.never)) continue;
    inc(m.class);
    if (isFacilityMachine(m) && BUILD[m.class].rail) { inc('Build_RailroadTrackIntegrated_C'); st.push(m); }
    if (m.class === 'Build_TruckStation_C') inc('FGDockingStationInfo');
  }
  for (const n of T.nodes ?? []) if (NODE_PORTS[n.kind]) inc(nodeClass(n));
  // pipes: length after the trims at junctions/pumps (one connector distance per end at a node); rails: length outside the stations
  let pipeLen = 0;
  const fn = (T.fluidNodes ?? []).map((n) => ({ P: [n.x, n.y, n.z ?? 0], trim: nodeSpec(n)?.trim })).filter((x) => x.trim !== null && x.trim !== undefined);
  for (const p of T.pipes ?? []) {
    const pts = dedupe(p.points ?? []); if (pts.length < 2) continue;
    pipeLen += plen(pts);
    for (const n of fn) { const s = paramOn(pts, n.P); if (s === null) continue; pipeLen -= n.trim * (s < TOL || s > plen(pts) - TOL ? 1 : 2); }
  }
  if (T.fluidNodes?.length) for (const n of T.fluidNodes) { const sp = nodeSpec(n); if (sp) inc(sp.cls); }
  let railLen = 0;
  for (const r of T.rails ?? []) {
    const pts = dedupe(r.points ?? []); if (pts.length < 2) continue;
    railLen += plen(pts);
    if (r.kind === 'station' || r.kind === 'platform') for (const m of st) {
      const ax = K.rot2(m.yaw ?? 0, [8, 0]), c = [m.x, m.y, m.z ?? 0];
      if (paramOn(pts, K.add(c, [ax[0], ax[1], 0])) !== null && paramOn(pts, K.sub(c, [ax[0], ax[1], 0])) !== null) railLen -= 16;
    }
  }
  let vert = 0, hlen = 0, trims = 0;
  for (const b of T.belts ?? []) {
    const pts = dedupe(b.points);
    for (const r of runsOf(pts)) { if (r.axis === 'v') vert++; if (r.axis === 'h') hlen += K.len(K.sub(r.b, r.a)); }
    for (const n of T.nodes ?? []) { if (!NODE_PORTS[n.kind]) continue; const s = paramOn(pts, [n.x, n.y, n.z]); if (s === null) continue; trims += s < TOL || s > plen(pts) - TOL ? 1 : 2; }
  }
  const lifts = (T.lifts?.length ?? 0) + (T.risers?.length ?? 0) + vert;
  if (lifts) inc('conveyor lifts (all tiers)', lifts);
  if (T.passthroughs?.length) inc('Build_FoundationPassthrough_Lift_C', T.passthroughs.length);
  if (T.poles?.length) inc('Build_PowerPoleMk1_C', T.poles.length);
  if (T.powerLines?.length) inc('Build_PowerLine_C', T.powerLines.length);
  if (T.signs?.length) inc('Build_StandaloneWidgetSign_SmallVeryWide_C', T.signs.length);
  if (T.flights?.length) inc('Build_CatwalkStairs_C', T.flights.length);
  if (T.landings?.length) inc('Build_CatwalkT_C', T.landings.reduce((s, l) => s + Math.round((l.x1 - l.x0) / 4), 0));
  return { counts: e, beltLenM: hlen - trims, pipeLenM: pipeLen, railLenM: railLen };
}
function actualCounts(objects) {
  const c = {};
  for (const o of objects) if (K.isEntity(o)) {
    let k = K.short(o.typePath);
    if (/^Build_ConveyorLiftMk\d_C$/.test(k)) k = 'conveyor lifts (all tiers)';
    if (/^Build_ConveyorBeltMk\d_C$/.test(k) || k === 'Build_Railing_01_C' || /^Build_Pipeline(MK2)?_C$/.test(k) || k === 'Build_RailroadTrack_C') continue;
    c[k] = (c[k] ?? 0) + 1;
  }
  return c;
}

// ============================================================ connector geometry from parsed objects (verification)
const PORT_OFF = {};   // machine class -> connector -> [x, y, z] cm (from the layout's PORTS via its machines)
for (const f of L.floors) for (const m of f.machines ?? []) {
  if (PORT_OFF[m.class] || isFacilityMachine(m) || !m.in) continue;
  const h = fac.clone(tpl(m.class), [0, 0, 0]); const cn = machConns(h); fac.seq--;   // names only
  PORT_OFF[m.class] = {};
  const toLocal = (p) => { const r = K.rot2(-(m.yaw ?? 0), [p.x - m.x, p.y - m.y]); return [r[0] * 100, r[1] * 100, PORT_Z * 100]; };
  m.in.forEach((p, k) => { if (cn.in[k]) PORT_OFF[m.class][cn.in[k]] = toLocal(p); });
  m.out.forEach((p, k) => { if (cn.out[k]) PORT_OFF[m.class][cn.out[k]] = toLocal(p); });
}
function connectorGeom(by, compPath) {
  const i = compPath.lastIndexOf('.'), e = by.get(compPath.slice(0, i)), name = compPath.slice(i + 1);
  if (!e) return null;
  const cls = K.short(e.typePath), q = e.transform.rotation, P = K.tr(e), yaw = K.yawOf(q);
  const out = (pos, face) => ({ pos: pos.map((v) => v / 100), face: v3(face), cls });
  const h2 = (f) => [f[0], f[1], 0];
  const splineEnd = (first) => {   // belts, pipes, rails: start faces against the start tangent, end along the end tangent
    const sp = e.properties.mSplineData.values.map((v) => v.properties);
    const pt = first ? sp[0] : sp[sp.length - 1];
    const tg = first ? sp[0].LeaveTangent.value : sp[sp.length - 1].ArriveTangent.value;
    const d = K.unit(K.qrot(q, [tg.x, tg.y, tg.z]));
    return out(K.add(P, K.qrot(q, [pt.Location.value.x, pt.Location.value.y, pt.Location.value.z])), first ? K.mul(d, -1) : d);
  };
  if (/ConveyorBelt/.test(cls)) { const g = splineEnd(name === 'ConveyorAny0'); g.face = h2(g.face); return g; }
  if (/^Build_Pipeline(MK2)?_C$/.test(cls)) return splineEnd(name === 'PipelineConnection0');
  if (/^Build_RailroadTrack(Integrated)?_C$/.test(cls)) return splineEnd(name === 'TrackConnection0');
  if (/ConveyorLift/.test(cls)) {
    const tp = e.properties.mTopTransform.value.properties, t = tp.Translation.value;
    const topYaw = tp.Rotation ? K.yawOf(tp.Rotation.value) : 0;
    return name === 'ConveyorAny0' ? out(P, h2(K.rot2(yaw, [1, 0]))) : out(K.add(P, K.qrot(q, [t.x, t.y, t.z])), h2(K.rot2(yaw + topYaw, [1, 0])));
  }
  if (/ConveyorAttachment/.test(cls)) {
    const spec = NODE_PORTS[/Splitter/.test(cls) ? 'splitter' : 'merger'][name];
    return spec ? out(K.add(P, K.qrot(q, spec.p)), h2(K.rot2(yaw, spec.n))) : null;
  }
  if (PORT_OFF[cls]?.[name]) { const o = PORT_OFF[cls][name]; const w = K.qrot(q, o); return out(K.add(P, w), h2(K.rot2(yaw, [0, Math.sign(o[1])]))); }
  if (BUILD[cls]) {   // facility buildings and fluid attachments: buildings.json connectors
    const c = portsOf(cls).find((x) => x.name === name);
    if (c) return out(K.add(P, K.qrot(q, c.p)), K.qrot(q, c.n ?? [1, 0, 0]));
    const tc = by.get(compPath)?.properties?.mRailroadTrackConnection?.value?.pathName;   // platform connection = its track end
    if (tc) { const g = connectorGeom(by, tc); return g && { ...g, cls }; }
  }
  return null;
}

// arc length (m) of an Unreal spline (cubic Hermite between points)
function splineArcM(values) {
  const sp = values.map((v) => v.properties);
  let L = 0;
  for (let i = 1; i < sp.length; i++) {
    const p0 = sp[i - 1].Location.value, p1 = sp[i].Location.value, m0 = sp[i - 1].LeaveTangent.value, m1 = sp[i].ArriveTangent.value;
    let prev = null;
    for (let k = 0; k <= 64; k++) {
      const t = k / 64, t2 = t * t, t3 = t2 * t, a = 2 * t3 - 3 * t2 + 1, b = t3 - 2 * t2 + t, c = -2 * t3 + 3 * t2, d = t3 - t2;
      const P = ['x', 'y', 'z'].map((ax) => a * p0[ax] + b * m0[ax] + c * p1[ax] + d * m1[ax]);
      if (prev) L += Math.hypot(P[0] - prev[0], P[1] - prev[1], P[2] - prev[2]);
      prev = P;
    }
  }
  return L / 100;
}
// ============================================================ verification of one parsed blueprint
function verifyBlueprint(name, written, parsed, ctx) {
  const errors = [], info = {};
  const err = (m) => errors.push(m);
  // 1. re-parse
  const wn = written.objects.map((o) => o.instanceName), pn = parsed.objects.map((o) => o.instanceName);
  info.objects = { written: wn.length, reparsed: pn.length };
  if (wn.length !== pn.length) err(`object count ${wn.length} written, ${pn.length} re-parsed`);
  const ps = new Set(pn); for (const n of wn) if (!ps.has(n)) { err(`object lost on re-parse: ${n}`); break; }
  const byW = K.refIndex(written.objects);
  let maxDT = 0;
  for (const o of parsed.objects) if (K.isEntity(o)) { const w = byW.get(o.instanceName); if (w) maxDT = Math.max(maxDT, K.len(K.sub(K.tr(o), K.tr(w)))); }
  info.maxTransformDriftCm = maxDT; if (maxDT > 0.01) err(`transforms drift ${maxDT} cm after re-parse`);
  // 2. duplicates
  const dup = pn.length - ps.size; info.duplicateNames = dup; if (dup) err(`${dup} duplicate instance names`);
  // 3. class counts
  if (ctx.expect) {
    const act = actualCounts(parsed.objects), keys = new Set([...Object.keys(act), ...Object.keys(ctx.expect.counts)]);
    const mism = [...keys].filter((k) => (act[k] ?? 0) !== (ctx.expect.counts[k] ?? 0)).map((k) => `${k}: layout ${ctx.expect.counts[k] ?? 0}, blueprint ${act[k] ?? 0}`);
    info.classCounts = { ok: !mism.length, mismatches: mism };
    for (const m of mism) err(`class count ${m}`);
    let bl = 0; for (const o of parsed.objects) if (/ConveyorBeltMk/.test(o.typePath)) { const sp = o.properties.mSplineData.values; if (sp.length > 2) { bl += splineArcM(sp); continue; } const a = sp[0].properties.Location.value, b = sp[sp.length - 1].properties.Location.value; bl += Math.hypot(b.x - a.x, b.y - a.y, b.z - a.z) / 100; }
    const corr = (ctx.dropped ?? []).reduce((t, d) => t + d.lengthM - d.trimsM, 0), bexp = ctx.expect.beltLenM - corr, btol = 0.9 * (ctx.beltCorners ?? 0);
    info.beltLengthM = { layoutMinusTrims: K.round(ctx.expect.beltLenM, 3), droppedPieces: ctx.dropped?.length ? ctx.dropped : undefined, expected: K.round(bexp, 3), blueprint: K.round(bl, 3), cornerAllowance: ctx.beltCorners ? K.round(btol, 2) : undefined };
    if (bl > bexp + 0.01 || bl < bexp - btol - 0.01) err(`belt length ${K.round(bl, 3)} m vs layout ${K.round(bexp, 3)} m`);
    // pipes: spline arc length vs model length minus node trims; each rounded corner is up to 0.45 m shorter than the polyline
    let pl = 0, rlen = 0;
    for (const o of parsed.objects) if (/\.Build_Pipeline(MK2)?_C$/.test(o.typePath)) pl += splineArcM(o.properties.mSplineData.values);
    for (const o of parsed.objects) if (/\.Build_RailroadTrack_C$/.test(o.typePath)) { const sp = o.properties.mSplineData.values; const a = sp[0].properties.Location.value, b = sp[sp.length - 1].properties.Location.value; rlen += Math.hypot(b.x - a.x, b.y - a.y, b.z - a.z) / 100; }
    const pcorr = (ctx.droppedPipes ?? []).reduce((t, d) => t + d.lengthM - d.trimsM, 0), pexp = ctx.expect.pipeLenM - pcorr, ptol = 0.45 * (ctx.pipeCorners ?? 0) + 0.01;
    if (pexp > 0 || pl > 0) {
      info.pipeLengthM = { expected: K.round(pexp, 3), blueprintArc: K.round(pl, 3), cornerAllowance: K.round(ptol, 2), droppedPieces: ctx.droppedPipes?.length ? ctx.droppedPipes : undefined };
      if (pl > pexp + 0.01 || pl < pexp - ptol) err(`pipe length ${K.round(pl, 3)} m vs model ${K.round(pexp, 3)} m (corner allowance ${K.round(ptol, 2)} m)`);
    }
    if (ctx.expect.railLenM > 0 || rlen > 0) {
      info.railLengthM = { expected: K.round(ctx.expect.railLenM, 3), blueprint: K.round(rlen, 3) };
      if (Math.abs(rlen - ctx.expect.railLenM) > 0.01) err(`rail length ${K.round(rlen, 3)} m vs model ${K.round(ctx.expect.railLenM, 3)} m`);
    }
  }
  // 4. bounds (key points: actor, belt ends, lift tops, wire ends) against the tile box and the designer cube
  const box = ctx.box, cube = ctx.cube, tol = ctx.tol ?? 0.5;
  let worst = { m: 0 }, worstCube = { m: 0 };
  const over = (p, b) => Math.max(0, b[0][0] - p[0], p[0] - b[0][1], b[1][0] - p[1], p[1] - b[1][1], b[2][0] - p[2], p[2] - b[2][1]);
  for (const o of parsed.objects) if (K.isEntity(o)) {
    const P = K.tr(o), q = o.transform.rotation, pts = [P];
    const pr = o.properties ?? {};
    if (pr.mSplineData) for (const v of pr.mSplineData.values) { const l = v.properties.Location.value; pts.push(K.add(P, K.qrot(q, [l.x, l.y, l.z]))); }
    if (pr.mTopTransform) { const t = pr.mTopTransform.value.properties.Translation.value; pts.push(K.add(P, K.qrot(q, [t.x, t.y, t.z]))); }
    if (pr.mWireInstances) for (const l of pr.mWireInstances.values[0].properties.Locations) pts.push([l.value.x, l.value.y, l.value.z]);
    const B = BUILD[K.short(o.typePath)];
    if (B?.w && B?.l && B.role !== 'fluid') for (const sx of [-0.5, 0.5]) for (const sy of [-0.5, 0.5]) for (const z of [0, B.h ?? 0]) pts.push(K.add(P, K.qrot(q, [sx * B.w * 100, sy * B.l * 100, z * 100])));
    for (const p of pts) {
      const m = p.map((v) => v / 100);
      const a = over(m, box), c = cube ? over(m, cube) : 0;
      if (a > worst.m) worst = { m: K.round(a, 3), object: K.short(o.instanceName), at: m.map((v) => K.round(v, 2)) };
      if (c > worstCube.m) worstCube = { m: K.round(c, 3), object: K.short(o.instanceName), at: m.map((v) => K.round(v, 2)) };
    }
  }
  info.bounds = { tileBoxM: box, worstOvershootM: worst, toleranceM: tol };
  info.designerCube = cube ? { cubeM: cube, worstOvershootM: worstCube, note: ctx.cubeNote } : null;
  if (worst.m > tol) err(`object outside the tile box by ${worst.m} m: ${worst.object} at ${worst.at}`);
  if (cube && worstCube.m > tol) err(`object outside the ${DESIGNER ?? `${S} m tile (no designer)`} designer cube by ${worstCube.m} m: ${worstCube.object}`);
  // 5. references and symmetry
  const ref = K.checkReferences(parsed.objects);
  info.references = { ...ref.stats, errors: ref.errors.length };
  for (const e of ref.errors.slice(0, 20)) err(e);
  // 6. connector geometry: joined connectors coincide and face each other
  const by = K.refIndex(parsed.objects);
  let geomBad = 0, faceBad = 0, checked = 0, worstGap = 0, unknown = 0, liftSnaps = 0, liftSnapMax = 0;
  const geomPair = (a, b, faceCheck = true) => {
    const A = connectorGeom(by, a), B = connectorGeom(by, b);
    if (!A || !B) { unknown++; return; }
    checked++;
    const gap = K.len(K.sub(A.pos, B.pos));
    // a lift joined by reference to a facility building's belt connector: the lift axis stands out along the connector normal
    const [Lf, Cn] = /Lift/.test(A.cls) && BUILD[B.cls] ? [A, B] : /Lift/.test(B.cls) && BUILD[A.cls] ? [B, A] : [];
    if (Lf) {
      const d = K.sub(Lf.pos, Cn.pos), fh = K.unit([Cn.face[0], Cn.face[1], 0]), along = d[0] * fh[0] + d[1] * fh[1];
      const lateral = Math.hypot(d[0] - along * fh[0], d[1] - along * fh[1]);
      if (Math.abs(d[2]) < 0.05 && lateral < 0.05 && along > -0.05 && along < LIFT_SNAP_MAX + 0.6) { liftSnaps++; liftSnapMax = Math.max(liftSnapMax, along); return; }
    }
    worstGap = Math.max(worstGap, gap);
    if (gap > 0.05) { geomBad++; if (geomBad <= 5) err(`connected ${K.short(a)} and ${K.short(b)} are ${K.round(gap, 3)} m apart`); }
    const both = /Lift/.test(A.cls) && /Lift/.test(B.cls);
    if (faceCheck && !both && K.dot(A.face, B.face) > -0.99) { faceBad++; if (faceBad <= 5) err(`connected ${K.short(a)} and ${K.short(b)} do not face each other`); }
  };
  for (const o of parsed.objects) {
    const t = o.properties?.mConnectedComponent?.value?.pathName;
    if (t && o.instanceName < t) geomPair(o.instanceName, t);
    for (const v of o.properties?.mConnectedComponents?.values ?? []) if (o.instanceName < v.pathName) geomPair(o.instanceName, v.pathName);
    const pc = o.properties?.mConnectedTo?.value?.pathName;
    if (pc && o.instanceName < pc) geomPair(o.instanceName, pc, false);
  }
  info.connectorGeometry = { pairsChecked: checked, worstGapM: K.round(worstGap, 4), misplaced: geomBad, misoriented: faceBad, unmeasured: unknown, ...(liftSnaps ? { liftsSnappedToBuildings: liftSnaps, liftStandoffMaxM: K.round(liftSnapMax, 3) } : {}) };
  // flow direction: every conveyor link joins a giving connector (Output*, belt/lift ConveyorAny1) to a receiving one (Input*, ConveyorAny0);
  // pipes have no roles, but a pump/valve must take its Connection0 from upstream (a pipe end, not a pipe start)
  const role = (n) => (/^Input/.test(n) || n === 'ConveyorAny0' ? 'in' : /^Output/.test(n) || n === 'ConveyorAny1' ? 'out' : '?');
  let dirBad = 0, links = 0, pipeLinks = 0, pumpBad = 0;
  for (const o of parsed.objects) {
    const t = o.properties?.mConnectedComponent?.value?.pathName;
    if (!t || o.instanceName > t) continue;
    if (K.short(o.typePath) !== 'FGFactoryConnectionComponent') { pipeLinks++; continue; }
    links++;
    const ra = role(K.short(o.instanceName)), rb = role(K.short(t));
    if (!((ra === 'in' && rb === 'out') || (ra === 'out' && rb === 'in'))) { dirBad++; if (dirBad <= 5) err(`link ${K.short(o.instanceName)} <-> ${K.short(t)} does not join an output to an input`); }
  }
  for (const o of parsed.objects) if (/(PipelinePump(Mk2)?|Valve)_C\.Connection[01]$/.test(o.instanceName)) {
    const t = o.properties?.mConnectedComponent?.value?.pathName; if (!t) continue;
    const up = /Connection0$/.test(o.instanceName);
    if (/PipelineConnection[01]$/.test(t) && (up ? /PipelineConnection0$/.test(t) : /PipelineConnection1$/.test(t))) { pumpBad++; if (pumpBad <= 5) err(`${K.short(o.parentEntityName)} ${K.short(o.instanceName)} is joined to a pipe ${up ? 'start' : 'end'}: the pump/valve faces against the pipe direction`); }
  }
  info.flowDirection = { links, bad: dirBad, pipeLinks, pumpsReversed: pumpBad };
  // 7. belts and lifts shape
  let beltBad = 0;
  for (const o of parsed.objects) if (/ConveyorBeltMk/.test(o.typePath)) {
    const sp = o.properties.mSplineData.values.map((v) => v.properties);
    const a = sp[0], b = sp[sp.length - 1], l = Math.hypot(b.Location.value.x, b.Location.value.y, b.Location.value.z);
    const tl = Math.hypot(a.LeaveTangent.value.x, a.LeaveTangent.value.y, a.LeaveTangent.value.z);
    if (sp.length > 2) { if (sp.some((q) => Math.abs(q.Location.value.z) > 0.01 || Math.abs(q.ArriveTangent.value.z) > 0.01 || Math.abs(q.LeaveTangent.value.z) > 0.01)) beltBad++; continue; }   // rounded corners: flat
    if (sp.length !== 2 || Math.abs(b.Location.value.z) > 0.01 || Math.abs(tl - l / 2) > 0.01) beltBad++;
  }
  info.beltShape = { bad: beltBad }; if (beltBad) err(`${beltBad} belts with unexpected spline shape`);
  // 8. recipes in header
  if (nativeCosts && (!parsed.header.itemCosts.length || JSON.stringify(parsed.header.itemCosts) !== JSON.stringify(written.header.itemCosts))) err('native item costs missing or changed on reparse');
  const refs = new Set(parsed.header.recipeReferences.map((r) => r.pathName));
  const missing = [...new Set(parsed.objects.map((o) => o.properties?.mBuiltWithRecipe?.value?.pathName).filter(Boolean))].filter((r) => !refs.has(r));
  info.recipeReferences = { header: refs.size, missing: missing.length }; for (const r of missing) err(`header lacks recipe ${r}`);
  // 9. designer dimension
  const dd = parsed.header.designerDimension;
  info.designerDimension = dd;
  if (ctx.dims && (dd.x !== ctx.dims[0] || dd.y !== ctx.dims[1] || dd.z !== ctx.dims[2])) err(`designerDimension ${JSON.stringify(dd)} != ${ctx.dims}`);
  // Read back the serialized inventories, including every component of merged tiles.
  for (const o of parsed.objects) {
    for (const stack of o.properties?.mInventoryStacks?.values ?? []) {
      const p = stack.properties;
      if (p?.Item?.value?.itemReference?.pathName || p?.NumItems?.value)
        err('Nonempty template inventory in '+o.instanceName);
    }
  }
  // 10. struct-array tag sizes valid for the output version
  let tagBad = 0; for (const o of parsed.objects) K.forEachStructArray(o.properties, (p) => { if (K.structArraySize(p, VER) !== p.structTag.binarySize) tagBad++; });
  info.structTagSizes = { bad: tagBad }; if (tagBad) err(`${tagBad} struct arrays with a wrong inner size`);
  info.saveVersion = parsed.header.saveVersion;
  return { name, ok: !errors.length, errors, ...info };
}

// ============================================================ run
fs.mkdirSync(outDir, { recursive: true });
const tag = String(L.meta.title || L.meta.project || 'factory').split(/\s+/)[0].replace(/[^A-Za-z0-9-]/g, '') || 'factory';
const prefix = `${tag}-${DESIGNER}`;
const tiles = [...L.tiles].sort((a, b) => a.placeOrder - b.placeOrder);
const results = [], verifies = {}, files = [];
const elementCounts = (T) => Object.fromEntries(['slab', 'walls', 'columns', 'frame', 'lights', 'machines', 'nodes', 'belts', 'lifts', 'risers', 'passthroughs', 'poles', 'powerLines', 'signs', 'flights', 'landings', 'pipes', 'fluidNodes', 'rails'].filter((k) => Array.isArray(T[k])).map((k) => [k, T[k].length]));
// The parser (and the smallest, Mk1, designer) uses at least 4 foundations per axis: blueprint-header.js clamps dim < 4 to 4.
const dimsOf = (sz) => sz.map((v) => Math.max(4, Math.ceil(v / 8 - 1e-9)));

for (const T of tiles) {
  dropLockedOptional(T);
  dropHandRouted(T);
  mergeJoins(T);
  const R = buildTile(T);
  const objects = R.hs.flatMap((h) => h.all);
  classLocks(objects, T.id);
  // tile height: the layout's, raised to the tallest machine standing on the slab (a refinery is 31 m: inside a Mk2 40 m cube)
  const onSlab = (T.machines ?? []).filter((m) => !(m.handPlaced || BUILD[m.class]?.designer?.never));
  const tallest = onSlab.reduce((a, m) => { const top = (m.z ?? 0) + (m.h ?? BUILD[m.class]?.h ?? 0); return top > a.top ? { top, tag: m.tag } : a; }, { top: 0, tag: null });
  const zTop = Math.max(T.z1, tallest.top);
  T.heightM = { zTop, tallest: tallest.tag, tallestTopM: tallest.top };
  const dims = dimsOf([T.size[0], T.size[1], Math.max(T.size[2] ?? 0, zTop - T.z0)]);
  const name = `${prefix}-${T.id}`;
  const desc = `[tile-bp] ${L.meta.title ?? L.meta.project} | tile ${T.id} (${T.floor}) | place ${T.placeOrder}/${tiles.length} | origin (${K.round(R.cx, 2)}, ${K.round(R.cy, 2)}, ${T.ffl}) m ${nativeCosts ? "east, south, up from the zone NW corner at L1 slab top" : "from the building SW corner at L1 floor level"} | see manifest.json`;
  const bp = K.makeBlueprint(BASE, name, objects, dims, desc);
  if (nativeCosts) bp.header.itemCosts = stampCost(bp.objects, costBuildings, lib);
  K.fixStructSizes(bp.objects, VER);
  const w = K.writeBlueprint(bp, outDir, name);
  const parsed = K.loadBlueprint(w.sbp, w.cfg, name);
  const sx = T.size[0] / 2, sy = T.size[1] / 2;
  const v = verifyBlueprint(name, bp, parsed, {
    expect: expected(T), dims, dropped: R.made.dropped, beltCorners: R.made.beltCorners, droppedPipes: R.fac.droppedPipes, pipeCorners: R.fac.pipeCorners,
    box: [[-sx, sx], [-sy, sy], [T.z0, zTop]],
    cube: [[-S / 2, S / 2], [-S / 2, S / 2], [T.z0, T.z0 + S]],
    cubeNote: T.z0 < 0 ? 'z measured from the slab top; the 1 m slab lies below the designer floor (z < 0)' : undefined,
  });
  v.openEnds = R.open.length; v.unusedAttachmentPorts = R.unusedNodePorts;
  verifies[T.id] = v;
  results.push({ T, R, name, dims, w, parsed, objects: bp.objects });
  files.push(path.basename(w.sbp), path.basename(w.cfg));
}

// ------------------------------------------------------------ one blueprint per design: identical tiles share one file
// layout.py gives every tile a design key (its content relative to the tile); tiles with the same key are written once and
// placed several times. Checked here on the generated objects too (classes and transforms); a mismatch keeps them apart.
const fingerprint = (objs) => objs.filter(K.isEntity).map((o) => {
  const t = o.transform?.translation ?? {}, q = o.transform?.rotation ?? {};
  return [K.short(o.typePath), ...['x', 'y', 'z'].map((a) => Math.round(t[a] ?? 0)), ...['x', 'y', 'z', 'w'].map((a) => Math.round(Math.abs(q[a] ?? 0) * 1000))].join('|');
}).sort().join(';');
const byDesign = new Map();
for (const r of results) {
  const first = r.T.design ? byDesign.get(r.T.design) : null;
  if (!first) { if (r.T.design) byDesign.set(r.T.design, r); r.blueprint = r; continue; }
  if (fingerprint(first.objects) !== fingerprint(r.objects)) { warnings.push(`tiles ${first.T.id} and ${r.T.id} share a design key but not their objects: kept as two blueprints`); r.blueprint = r; continue; }
  r.blueprint = first;
  for (const f of [r.w.sbp, r.w.cfg]) { fs.rmSync(f, { force: true }); files.splice(files.indexOf(path.basename(f)), 1); }
}
const BLUEPRINTS = results.filter((r) => r.blueprint === r).map((r) => ({ r, uses: results.filter((x) => x.blueprint === r) }));
for (const { r, uses } of BLUEPRINTS) {
  if (uses.length < 2) continue;
  const bp = K.loadBlueprint(r.w.sbp, r.w.cfg, r.name);
  bp.config.description = `[tile-bp] ${L.meta.title ?? L.meta.project} | one blueprint for ${uses.length} tiles: ${uses.map((x) => x.T.id).join(', ')} | see manifest.json for each placement`;
  K.writeBlueprint(bp, outDir, r.name);
}

// ------------------------------------------------------------ open ends -> couplings, problems
const absPos = (r, p) => [p[0], p[1], r.T.ffl + p[2]];
const openAll = results.flatMap((r) => r.R.open.map((e) => ({ r, e, abs: absPos(r, e.pos) })));
const nodePortsAll = results.flatMap((r) => r.R.eps.filter((e) => e.optional && !e.partner).map((e) => ({ r, e, abs: absPos(r, e.pos) })));
const claimed = new Set();
const couplings = [];
const COUPLINGS = L.couplings ?? [];
for (const c of COUPLINGS) {
  const fl = FLOORS[c.floor] ?? { ffl: 0 };
  if ((c.kind === 'belt' || c.kind === 'pipe') && HAND_ROUTED_IDS.has(baseId(c.belt ?? c.pipe))) { couplings.push({ ...c, matched: false, handRouted: true }); continue; }
  if (c.kind === 'belt') {
    const at = [c.at[0], c.at[1], fl.ffl + c.at[2]];
    const near = (x) => K.len(K.sub(x.abs, at)) < 1.05 && Math.abs(x.abs[2] - at[2]) < TOL;
    const outs = [...openAll, ...nodePortsAll].filter((x) => x.e.role === 'out' && near(x) && !claimed.has(x.e));
    const ins = [...openAll, ...nodePortsAll].filter((x) => x.e.role === 'in' && near(x) && !claimed.has(x.e));
    let A = null, B = null;
    // item travel direction at an open end: belts along their flow; attachment ports out of (outputs) or into (inputs) the attachment
    const travel = (e) => (e.kind === 'belt' ? e.flow.slice(0, 2) : e.kind === 'node' ? (e.role === 'out' ? e.normal : K.mul(e.normal, -1)) : null);
    for (const o of outs) for (const i of ins) {
      if (o.r === i.r || (o.e.optional && i.e.optional)) continue;
      const d = K.sub(i.abs, o.abs);
      if (axisOf(d) !== 'h' || K.len(d) < EPS) continue;
      const d2 = K.unit(d.slice(0, 2)), to = travel(o.e), ti = travel(i.e);
      if (!to || !ti || K.dot(d2, to) < 0.99 || K.dot(d2, ti) < 0.99) continue;   // the bridge must continue both ends straight
      if (!A || K.len(d) < K.len(K.sub(B.abs, A.abs))) { A = o; B = i; }
    }
    if (!A && process.env.TILEBP_DEBUG) console.error('UNMATCHED', c.id, JSON.stringify({ outs: outs.map((x) => [x.r.T.id, x.e.kind, x.e.comp, x.abs, travel(x.e)]), ins: ins.map((x) => [x.r.T.id, x.e.kind, x.e.comp, x.abs, travel(x.e), x.e.optional]) }));
    if (!A) { problem('coupling-unmatched', `belt coupling ${c.id} (${c.belt}) at (${c.at}) has no matching open ends`, c.floor); couplings.push({ ...c, matched: false }); continue; }
    claimed.add(A.e); claimed.add(B.e); A.e.coupling = B.e.coupling = c.id;
    couplings.push({ ...c, matched: true, out: A, in: B, gapActualM: K.round(K.len(K.sub(B.abs, A.abs)), 3) });
    if (Math.abs(K.len(K.sub(B.abs, A.abs)) - (c.gapM ?? 2)) > 0.01) problem('coupling-gap', `${c.id} (${c.belt}): bridge is ${K.round(K.len(K.sub(B.abs, A.abs)), 2)} m, not ${c.gapM} m (a splitter/merger connector lies inside the coupling gap)`, c.floor);
  } else if (c.kind === 'lift') {
    const ra = results.find((r) => r.T.id === c.tiles[0]), rb = results.find((r) => r.T.id === c.tiles[1]);
    const low = ra && openAll.find((x) => x.r === ra && x.e.kind === 'lift' && x.e.coupling === 'lift' && Math.hypot(x.e.pos[0] - c.at[0], x.e.pos[1] - c.at[1]) < TOL && !claimed.has(x.e));
    const hole = rb?.R.passes.find((p) => Math.hypot(p.pos[0] - c.at[0], p.pos[1] - c.at[1]) < TOL);
    const up = hole && rb.R.eps.find((e) => e.hole === hole);
    if (!low || !hole || !up) { problem('coupling-unmatched', `lift coupling ${c.id} (${c.stream}) at (${c.at}) not matched`, c.floor); couplings.push({ ...c, matched: false }); continue; }
    claimed.add(low.e); low.e.coupling = c.id;
    couplings.push({ ...c, matched: true, low, hole: { r: rb, ps: hole, abs: absPos(rb, hole.pos) }, up: { r: rb, e: up } });
  } else if (c.kind === 'pipe' || c.kind === 'rail') {
    // pipe: upstream pipe end (PipelineConnection1) -> downstream start (PipelineConnection0), collinear; rail: two facing track ends
    const at = [c.at[0], c.at[1], fl.ffl + (c.at[2] ?? 0)], reach = (c.gapM ?? 2) / 2 + 1.05;
    const pool = c.kind === 'pipe' ? [...new Set([...openAll, ...nodePortsAll].filter((x) => x.e.fluid && !x.e.partner))] : results.flatMap((r) => r.R.railOpen.map((e) => ({ r, e, abs: absPos(r, e.pos) })));
    const cand = pool.filter((x) => !claimed.has(x.e) && K.len(K.sub(x.abs, at)) < reach);
    let A = null, B = null;
    for (const a of cand) for (const b of cand) {
      if (a === b || a.r === b.r) continue;
      if (c.kind === 'pipe' && ((a.e.kind === 'pipe' && a.e.end === 'start') || (b.e.kind === 'pipe' && b.e.end === 'end'))) continue;   // upstream pipe end / connector -> downstream pipe start / connector (the other order is tried too)
      if (c.kind === 'rail' && a.e.comp > b.e.comp) continue;
      const d = K.sub(b.abs, a.abs); if (K.len(d) < EPS) continue;
      const u = K.unit(d);
      if (K.dot(u, a.e.normal) < 0.99 || K.dot(u, K.mul(b.e.normal, -1)) < 0.99) continue;
      if (!A || K.len(d) < K.len(K.sub(B.abs, A.abs))) { A = a; B = b; }
    }
    if (!A) { problem('coupling-unmatched', `${c.kind} coupling ${c.id} (${c.pipe ?? c.rail ?? ''}) at (${c.at}) has no matching open ends`, c.floor); couplings.push({ ...c, matched: false }); continue; }
    claimed.add(A.e); claimed.add(B.e); A.e.coupling = B.e.coupling = c.id;
    couplings.push({ ...c, matched: true, out: A, in: B, gapActualM: K.round(K.len(K.sub(B.abs, A.abs)), 3) });
    if (c.kind === 'pipe' && Math.abs(K.len(K.sub(B.abs, A.abs)) - (c.gapM ?? 2)) > 0.01) problem('coupling-gap', `${c.id} (${c.pipe}): bridge is ${K.round(K.len(K.sub(B.abs, A.abs)), 2)} m, not ${c.gapM ?? 2} m (a junction/pump connector lies inside the coupling gap)`, c.floor);
  } else if (c.kind === 'power') {
    const ra = results.find((r) => r.T.id === c.tiles[0]), rb = results.find((r) => r.T.id === c.tiles[1]);
    const A = ra?.R.powerEnds.get(c.from), B = rb?.R.powerEnds.get(c.to);
    if (!A || !B) { problem('coupling-unmatched', `power coupling ${c.id} ${c.from} -> ${c.to} not found`, c.floor); couplings.push({ ...c, matched: false }); continue; }
    couplings.push({ ...c, matched: true, A: { r: ra, ...A, abs: absPos(ra, A.pos) }, B: { r: rb, ...B, abs: absPos(rb, B.pos) } });
  }
}
// open ends not explained by a coupling. Intake/dispatch belts end at the building wall (external, by design).
const externalEnds = [];
// ends that land on a hand-placed building's connector (incl. a lift at its port point): the building is placed by hand onto them
for (const r of results) for (const { hand, end } of r.R.handoffs) externalEnds.push({ r, e: end, abs: absPos(r, end.pos), hand });
const loose = [];
for (const x of openAll) {
  if (x.e.coupling && x.e.coupling !== 'lift') continue;
  if (x.e.coupling === 'lift' && claimed.has(x.e)) continue;
  if (x.e.hole) continue;
  if ((x.e.kind === 'belt' || x.e.kind === 'pipe') && (x.e.handRouted = handRoutedAt(x.r.T.floor, x.e.kind, x.abs, FLOORS[x.r.T.floor]?.ffl))) { externalEnds.push(x); continue; }
  if (x.e.kind === 'belt' && (x.e.bkind === 'intake' || x.e.bkind === 'dispatch' || x.e.bkind === 'handoff')) { externalEnds.push(x); continue; }
  if (x.e.kind === 'pipe' && (x.e.pkind === 'handoff' || x.e.pkind === 'intake' || x.e.pkind === 'dispatch')) { externalEnds.push(x); continue; }   // link ends at the wall (pipe links)
  if (x.e.kind === 'pipe' || x.e.kind === 'fnode') {
    const mid = x.e.kind === 'pipe' && FLOORS[x.r.T.floor]?.pipes?.find((p) => p.id !== x.e.pipe && (() => { const pts = dedupe(p.points ?? []); const s = pts.length > 1 ? paramOn(pts, x.e.pos) : null; return s !== null && s > TOL && s < plen(pts) - TOL; })());
    problem('pipe-dangling', `${desc(x.e)} at (${x.e.pos.map((v) => K.round(v, 2))}) is not connected` + (mid ? ` (it meets pipe ${mid.id} mid-run: a junction is missing there)` : ' and no pipe coupling or hand-placed port covers it'), x.r.T.id);
    continue;
  }
  loose.push(x);
}
for (const r of results) for (const e of r.R.railOpen) if (!claimed.has(e)) externalEnds.push({ r, e, abs: absPos(r, e.pos) });
const byPoint = new Map();
for (const x of loose) { const k = x.r.T.id + '|' + x.e.role + '|' + x.abs.map((v) => K.round(v, 2)).join(','); (byPoint.get(k) ?? byPoint.set(k, []).get(k)).push(x); }
for (const g of byPoint.values()) {
  const x = g[0], at = x.e.pos.map((v) => K.round(v, 2));
  if (g.length > 1 && x.e.role === 'in') {
    const busFirst = g.find((y) => y.e.kind === 'belt' && y.e.bkind === 'bus'), upRiser = g.find((y) => y.e.lift?.meta?.part === 'lower');
    problem('feed-missing', `${g.map((y) => desc(y.e)).join(' and ')} all start at (${at}) and nothing feeds them` + (busFirst && upRiser ? `: the header bus flows away from the riser rack although the riser takes the stream to the next floor (bus direction rule in layout.py: average join y <= average tap y)` : ''), x.r.T.id);
  } else for (const y of g) problem('dangling', `${desc(y.e)} at (${at}) is not connected and no coupling covers it`, y.r.T.id);
}
// power links between floors: every floor power line must be inside a tile or listed as a power coupling
const tileOfEnd = new Map(); for (const r of results) for (const k of r.R.powerEnds.keys()) tileOfEnd.set(k, r);
const covered = new Set();
for (const r of results) for (const [a, b] of r.T.powerLines ?? []) covered.add(a + '>' + b);
for (const c of COUPLINGS) if (c.kind === 'power') covered.add(c.from + '>' + c.to);
const extraCouplings = [];
const HAND_TAGS = new Set([...L.floors.flatMap((f) => [...(f.machines ?? []).filter((m) => m.handPlaced || BUILD[m.class]?.designer?.never).map((m) => m.tag), ...(f.power?.poles ?? []).filter((q) => q.handPlaced).map((q) => q.id)]), ...(L.facility?.handPlaced ?? []).map((h) => h.tag)]);
const handWired = [];
const HR_LINES = new Set((L.facility?.handRouted?.powerLines ?? []).map(([a, b]) => a + '>' + b));
for (const id of L.facility?.handRouted?.poles ?? []) HAND_TAGS.add(typeof id === 'string' ? id : id.id);
for (const f of L.floors) for (const [a, b] of f.power?.lines ?? []) {
  if (covered.has(a + '>' + b) || covered.has(b + '>' + a)) continue;
  if (HAND_TAGS.has(a) || HAND_TAGS.has(b) || HR_LINES.has(a + '>' + b) || HR_LINES.has(b + '>' + a)) { handWired.push({ floor: f.id, from: a, to: b, note: 'power line to a hand-placed pole or building: wire it by hand' }); continue; }
  const ra = tileOfEnd.get(a), rb = tileOfEnd.get(b);
  problem('power-link-missing', `power line ${a} -> ${b} (floor ${f.id} list) is in no tile and in no power coupling, so floors above ${ra?.T.floor ?? '?'} get no power; added as an extra coupling (manifest, assembled blueprint)`, f.id);
  if (ra && rb) {
    const c = { id: `X-${a}-${b}`, kind: 'power', floor: f.id, tiles: [ra.T.id, rb.T.id], from: a, to: b, notInLayout: true };
    extraCouplings.push(c);
    const A = ra.R.powerEnds.get(a), B = rb.R.powerEnds.get(b);
    couplings.push({ ...c, matched: true, A: { r: ra, ...A, abs: absPos(ra, A.pos) }, B: { r: rb, ...B, abs: absPos(rb, B.pos) } });
  }
}
// pipes (whole floors, not per tile): capacity by tier, head lift between pumps
for (const f of L.floors) {
  const pumps = (f.fluidNodes ?? []).filter((n) => n.kind === 'pump').map((n) => ({ P: [n.x, n.y, n.z ?? 0], head: PUMP_HEAD[pipeTier(n.tier)] }));
  const byId = new Map((f.pipes ?? []).map((p) => [p.id, { p, pts: dedupe(p.points ?? []) }]));
  const memo = new Map();
  const ceilingAlong = (id, depth = 0) => {   // [{ s, ceil }] steps along pipe `id`
    if (memo.has(id)) return memo.get(id);
    const x = byId.get(id); if (!x || x.pts.length < 2) return [];
    memo.set(id, []);
    const { p, pts } = x;
    let ceil = pts[0][2] + SOURCE_HEAD, why = 'source';
    const par = p.from?.pipe ? byId.get(p.from.pipe) : [...byId.values()].find((o) => o.p.id !== id && o.pts.length > 1 && paramOn(o.pts, pts[0]) !== null);
    if (par && depth < 20) { const steps = ceilingAlong(par.p.id, depth + 1), s0 = paramOn(par.pts, pts[0]); const st = steps.filter((q) => q.s <= (s0 ?? Infinity) + TOL).pop(); if (st) { ceil = st.ceil; why = `pipe ${par.p.id}`; } }
    const steps = [{ s: 0, ceil }];
    const ps = pumps.map((q) => ({ ...q, s: paramOn(pts, q.P) })).filter((q) => q.s !== null).sort((a, b) => a.s - b.s);
    let acc = 0, k = 0, worst = null;
    for (let i = 0; i < pts.length; i++) {
      if (i) acc += K.len(K.sub(pts[i], pts[i - 1]));
      while (k < ps.length && ps[k].s <= acc + TOL) { if (ps[k].P[2] > ceil + 0.01 && !worst) worst = { z: ps[k].P[2], ceil, why }; ceil = Math.max(ceil, ps[k].P[2] + ps[k].head); why = 'pump'; steps.push({ s: ps[k].s, ceil }); k++; }
      if (pts[i][2] > ceil + 0.01 && (!worst || pts[i][2] - ceil > worst.z - worst.ceil)) worst = { z: pts[i][2], ceil, why, at: pts[i] };
    }
    if (worst) problem('pipe-head', `pipe ${id} rises to z ${K.round(worst.z, 2)} m but the head lift there ends at ${K.round(worst.ceil, 2)} m (from the ${worst.why}; Mk1 pump 20 m, Mk2 50 m, sources ${SOURCE_HEAD} m): add a pump lower on the rise`, f.id);
    memo.set(id, steps);
    return steps;
  };
  for (const { p } of byId.values()) {
    const tier = pipeTier(p.tier);
    if ((p.rate ?? 0) > PIPE_CAP[tier] + 1e-6) problem('pipe-over-capacity', `pipe ${p.id} carries ${p.rate} m3/min but a ${tier} pipeline takes ${PIPE_CAP[tier]}`, f.id);
    ceilingAlong(p.id);
  }
}
// power poles over the Mk1 limit (4 connections), all floors and couplings together
{
  const deg = {};
  for (const f of L.floors) for (const [a, b] of f.power?.lines ?? []) { deg[a] = (deg[a] ?? 0) + 1; deg[b] = (deg[b] ?? 0) + 1; }
  for (const f of L.floors) for (const p of f.power?.poles ?? []) if ((deg[p.id] ?? 0) > 4) problem('pole-limit', `power pole ${p.id} has ${deg[p.id]} connections (incl. the floor-to-floor link); a Power Pole Mk1 takes 4 (Mk2 7, Mk3 10). Built as Mk1 (only Mk1 has a template).`, f.id);
}
// port positions that disagree with calibrated connectors
const foundry = L.floors.flatMap((f) => f.machines).find((m) => m.class === 'Build_FoundryMk1_C');
if (foundry) problem('port-foundry-out', `Foundry output lift at local (${foundry.out[0].x - foundry.x}, ${foundry.out[0].y - foundry.y}) m (layout.py PORTS, estimated). #10327 belts put the Foundry Output2 connector at local (-2, +2, 1) m, and lifts sit 3 m beyond the connector (as for the Foundry inputs, Constructor and Assembler), so the lift should be near (-2, +5). The blueprint keeps the layout geometry; the connection is set by reference.`, 'PORTS');
const manu = L.floors.flatMap((f) => f.machines).find((m) => m.class === 'Build_ManufacturerMk1_C');
if (manu) problem('port-manufacturer-in', `Manufacturer input lifts at local y = ${manu.in[0].y - manu.y} m (layout.py PORTS). #2475 has Input0 lifts at y = -10.75 m and Input2 at -11.75 m; Input1/3 are not observed. Within 0.75 m; check in game.`, 'PORTS');
if (L.tiles.some((t) => (t.signs ?? []).length)) problem('sign-yaw', 'sign yaw convention is undefined in layout.py; interpreted as "faces (yaw - 90)": 90 faces +X (into the building from the west wall), 270 faces -X (toward the header). Game yaw = model yaw - 180 (sign front = local +Y).', 'signs');
// lane lifts next to the neighbouring header bus (estimated sizes: lift 2 m, belt 1.2 m wide)
{
  const xs = [...new Set((L.streams ?? []).map((s) => s.x))].sort((a, b) => a - b);
  const pitch = Math.min(...xs.slice(1).map((x, i) => x - xs[i]));
  if (isFinite(pitch) && pitch - 1 < 1 + 0.6) problem('clearance-bus', `lane lifts stand 1 m east of their bus (on the splitter/merger side connector) and the next header bus is ${pitch} m away: about ${K.round(pitch - 1 - 1 - 0.6, 2)} m clearance with estimated sizes (lift housing 2 m, belt 1.2 m). Check in game; a 3 m+ header pitch would clear it.`, 'header');
}
const lowerEnds = results.flatMap((r) => r.R.lifts.filter((l) => l.meta.part === 'lower'));
if (lowerEnds.length) problem('riser-gap', `lower riser parts stop at the slab underside (z = height - 1); the in-game lift-to-floor-hole snap point is the hole pivot at the slab centre, 0.5 m higher. Each lift coupling is bridged by extending the lower lift 0.5 m (done in the assembled blueprint).`, 'risers');
const degenerate = problems.filter((p) => p.code === 'belt-degenerate');
void degenerate;

// ------------------------------------------------------------ assembled whole-building blueprint
let assembled = null;
if (!flag('--no-assembled')) {
  const X0 = Math.min(...tiles.map((t) => t.x0)), X1 = Math.max(...tiles.map((t) => t.x1)), Y0 = Math.min(...tiles.map((t) => t.y0)), Y1 = Math.max(...tiles.map((t) => t.y1));
  const AX = (X0 + X1) / 2, AY = (Y0 + Y1) / 2, ZTOP = Math.max(...tiles.map((t) => t.ffl + (t.z1 ?? 0)));
  const aloc = (p) => [(p[0] - AX) * 100, (p[1] - AY) * 100, p[2] * 100];
  const objs = [], by = new Map();
  for (const r of results) {
    const off = [(r.R.cx - AX) * 100, (r.R.cy - AY) * 100, r.T.ffl * 100];
    for (const o0 of r.objects) {
      const o = K.jclone(o0);
      if (K.isEntity(o)) {
        const t = o.transform.translation; t.x += off[0]; t.y += off[1]; t.z += off[2];
        const wi = o.properties?.mWireInstances?.values?.[0]?.properties;
        if (wi) for (const l of wi.Locations) { l.value.x += off[0]; l.value.y += off[1]; l.value.z += off[2]; }
      }
      objs.push(o); by.set(o.instanceName, o);
    }
  }
  const handle = (h0) => { const e = by.get(h0.e.instanceName); const c = {}; for (const k of Object.keys(h0.c)) c[k] = by.get(h0.c[k].instanceName); return { e, c, all: [e, ...Object.values(c)] }; };
  const bridges = { belt: 0, lift: 0, power: 0, pipe: 0, rail: 0 };
  const extra = [];
  for (const c of couplings) {
    if (!c.matched) continue;
    if (c.kind === 'belt') {
      const a = c.out.abs, b = c.in.abs, d = K.unit(K.sub(b, a)), l = K.len(K.sub(b, a));
      const h = cloneOf(tpl(`Build_ConveyorBeltMk${tierN(c.tier, c.id)}_C`, (o) => o.properties.mSplineData.values.length === 2), aloc(a), 0);
      stripTimestamps(h); setSpline(h, d, l * 100);
      K.connect(handle(c.out.e.h), c.out.e.comp, h, 'ConveyorAny0'); K.connect(h, 'ConveyorAny1', handle(c.in.e.h), c.in.e.comp);
      extra.push(h); bridges.belt++;
    } else if (c.kind === 'pipe') {
      const a = c.out.abs, b = c.in.abs, d = K.sub(b, a);
      const h = cloneOf(tpl(PIPE_CLS[pipeTier(c.tier ?? c.out.e.tier)], (o) => o.properties.mSplineData?.values.length === 2), aloc(a), 0);
      stripTimestamps(h); setPipeSpline(h, pipeSpline([[0, 0, 0], K.mul(d, 100)]));
      K.connect(handle(c.out.e.h), c.out.e.comp, h, 'PipelineConnection0'); K.connect(h, 'PipelineConnection1', handle(c.in.e.h), c.in.e.comp);
      extra.push(h); bridges.pipe++;
    } else if (c.kind === 'rail') {
      const a = c.out.abs, b = c.in.abs;
      const h = cloneOf(tpl('Build_RailroadTrack_C', (o) => o.properties.mSplineData?.values.length === 2), aloc(a), 0);
      stripTimestamps(h); setRailSpline(h, K.unit(K.sub(b, a)), K.len(K.sub(b, a)) * 100);
      K.linkTrack(handle(c.out.e.h).c[c.out.e.comp], h.c.TrackConnection0); K.linkTrack(h.c.TrackConnection1, handle(c.in.e.h).c[c.in.e.comp]);
      extra.push(h); bridges.rail++;
    } else if (c.kind === 'lift') {
      const lowH = handle(c.low.e.h), upH = handle(c.up.e.h), holeE = by.get(c.hole.ps.h.e.instanceName);
      const e = c.low.e, lf = lowH.e;
      const top = lf.properties.mTopTransform.value.properties.Translation.value;
      if (e.end === 'top') top.z += 50; else { lf.transform.translation.z += 50; top.z -= 50; }
      K.connect(lowH, e.comp, upH, c.up.e.comp);
      lf.properties.mSnappedPassthroughs.values[e.end === 'base' ? 0 : 1] = K.objRef(holeE.instanceName);
      holeE.properties.mBottomSnappedConnection = K.objProp('mBottomSnappedConnection', lowH.c[e.comp].instanceName);
      bridges.lift++;
    } else if (c.kind === 'power') {
      const A = { h: handle(c.A.h), comp: c.A.comp, pos: c.A.abs }, B = { h: handle(c.B.h), comp: c.B.comp, pos: c.B.abs };
      extra.push(results[0].R.makeLine(A, B, aloc)); bridges.power++;
    }
  }
  const allObjs = [...objs, ...extra.flatMap((h) => h.all)];
  const dims = dimsOf([X1 - X0, Y1 - Y0, ZTOP + 1]);
  const name = `${prefix}-ASSEMBLED`;
  const bp = K.makeBlueprint(BASE, name, allObjs, dims, `[tile-bp] ${L.meta.title ?? L.meta.project} | whole building, all ${tiles.length} tiles merged with couplings bridged | ${X1 - X0}x${Y1 - Y0}x${ZTOP + 1} m: larger than any Blueprint Designer (for experiments / mods) | origin at the footprint centre, L1 slab top`);
  if (nativeCosts) bp.header.itemCosts = stampCost(bp.objects, costBuildings, lib);
  K.fixStructSizes(bp.objects, VER);
  const w = K.writeBlueprint(bp, outDir, name);
  const parsed = K.loadBlueprint(w.sbp, w.cfg, name);
  const v = verifyBlueprint(name, bp, parsed, { dims, box: [[X0 - AX, X1 - AX], [Y0 - AY, Y1 - AY], [-1, ZTOP]] });
  v.bridged = bridges; v.couplings = { layout: COUPLINGS.length, extra: extraCouplings.length, matched: couplings.filter((c) => c.matched).length };
  assembled = { name, files: [path.basename(w.sbp), path.basename(w.cfg)], originBuildingM: [AX, AY, 0], sizeM: [X1 - X0, Y1 - Y0, ZTOP + 1], designerDimension: dims, objects: allObjs.length, bridged: bridges, note: `Exceeds the ${DESIGNER} Blueprint Designer (${S} m): place it directly (or through a mod); it cannot be opened in a designer.` };
  verifies.ASSEMBLED = v;
  files.push(...assembled.files);
}

// ------------------------------------------------------------ manifest
const rel = (r, p) => [K.round(p[0] - r.R.cx, 3), K.round(p[1] - r.R.cy, 3), K.round(p[2], 3)];
const tileCouplings = (r) => {
  const out = [];
  for (const c of couplings) {
    if (!c.matched) continue;
    if (c.kind === 'belt') {
      if (c.out.r === r) out.push({ id: c.id, kind: 'belt', role: 'out (upstream end)', item: c.item, stream: c.stream, tier: c.tier, partnerTile: c.in.r.T.id, atTileM: rel(r, c.out.e.pos), bridgeM: c.gapActualM, attachesTo: c.out.e.kind === 'node' ? `${K.short(c.out.e.h.cls)} ${c.out.e.comp}` : undefined });
      if (c.in.r === r) out.push({ id: c.id, kind: 'belt', role: 'in (downstream end)', item: c.item, stream: c.stream, tier: c.tier, partnerTile: c.out.r.T.id, atTileM: rel(r, c.in.e.pos), bridgeM: c.gapActualM, attachesTo: c.in.e.kind === 'node' ? `${K.short(c.in.e.h.cls)} ${c.in.e.comp}` : undefined });
    } else if (c.kind === 'lift') {
      if (c.low.r === r) out.push({ id: c.id, kind: 'lift', role: 'lower riser top (extend 0.5 m into the hole above)', item: c.item, stream: c.stream, tier: c.tier, partnerTile: c.hole.r.T.id, atTileM: rel(r, c.low.e.pos) });
      if (c.hole.r === r) out.push({ id: c.id, kind: 'lift', role: 'floor hole (upper riser already snapped)', item: c.item, stream: c.stream, tier: c.tier, partnerTile: c.low.r.T.id, atTileM: rel(r, c.hole.ps.pos) });
    } else if (c.kind === 'pipe' || c.kind === 'rail') {
      const what = c.kind === 'pipe' ? 'pipe' : 'track';
      if (c.out.r === r) out.push({ id: c.id, kind: c.kind, role: c.kind === 'pipe' ? 'upstream pipe end' : 'track end', pipe: c.pipe, rail: c.rail, tier: c.tier, partnerTile: c.in.r.T.id, atTileM: rel(r, c.out.e.pos), bridgeM: c.gapActualM, note: `lay a ${c.gapActualM} m ${what} to the partner tile` });
      if (c.in.r === r) out.push({ id: c.id, kind: c.kind, role: c.kind === 'pipe' ? 'downstream pipe start' : 'track end', pipe: c.pipe, rail: c.rail, tier: c.tier, partnerTile: c.out.r.T.id, atTileM: rel(r, c.in.e.pos), bridgeM: c.gapActualM });
    } else if (c.kind === 'power') {
      const note = c.notInLayout ? 'floor-to-floor link missing from the layout couplings (added here)' : undefined;
      if (c.A.r === r) out.push({ id: c.id, kind: 'power', role: 'source', from: c.from, to: c.to, partnerTile: c.B.r.T.id, atTileM: rel(r, c.A.pos), note });
      if (c.B.r === r) out.push({ id: c.id, kind: 'power', role: 'target', from: c.from, to: c.to, partnerTile: c.A.r.T.id, atTileM: rel(r, c.B.pos), note });
    }
  }
  return out;
};
// site: k identical cells; one set of blueprint files, placed once per cell (cell offset + tile offset)
const SITE = L.site?.offsetsM?.length ? L.site : { cells: 1, pitchM: null, offsetsM: [[0, 0, 0]], arrangement: 'single cell (layout has no site block)' };
const placementsOf = (r) => SITE.offsetsM.map((o, k) => {
  const off = [o[0] + r.T.offset[0], o[1] + r.T.offset[1], (o[2] ?? 0) + (r.T.offset[2] ?? r.T.ffl)];
  const org = [o[0] + r.R.cx, o[1] + r.R.cy, (o[2] ?? 0) + r.T.ffl];
  return { cell: k + 1, offsetM: off.map((v) => K.round(v, 3)), offsetCm: off.map((v) => Math.round(v * 100)), originM: org.map((v) => K.round(v, 3)), originCm: org.map((v) => Math.round(v * 100)) };
});
// hand-placed buildings: skipped in the tiles; listed with the belt/pipe ends that connect to them
const absB = (r, p) => [K.round(p[0], 3), K.round(p[1], 3), K.round(r.T.ffl + p[2], 3)];
const handEntry = (r, hp) => ({
  tag: hp.m.tag, class: hp.m.class, name: BUILD[hp.m.class]?.name, role: hp.m.role, reason: hp.reason, tile: r.T.id, floor: r.T.floor,
  atBuildingM: absB(r, [hp.m.x, hp.m.y, hp.m.z ?? 0]), atTileM: rel(r, [hp.m.x, hp.m.y, hp.m.z ?? 0]), yaw: hp.m.yaw ?? 0, node: hp.m.node,
  connects: hp.ports.filter((e) => e.partner).map((e) => ({ port: e.comp, kind: e.fluid ? 'pipe' : 'belt', to: desc(e.partner), atBuildingM: absB(r, e.pos), atTileM: rel(r, e.pos), note: e.fluid ? 'pipe end in the tile stops here: snap the hand-placed building onto it' : 'belt end in the tile stops here: snap the hand-placed building onto it' })),
  unusedPorts: hp.ports.filter((e) => !e.partner).map((e) => e.comp),
});
const HAND = [];
for (const r of results) for (const hp of r.R.handPlaced) HAND.push(handEntry(r, hp));
for (const h of L.facility?.handPlaced ?? []) {
  const x = HAND.find((y) => y.tag === h.tag);
  if (x) { x.reason = h.reason ?? x.reason; continue; }
  const m = L.floors.flatMap((f) => (f.machines ?? []).map((mm) => ({ ...mm, floor: f.id }))).find((mm) => mm.tag === h.tag);
  HAND.push({ tag: h.tag, class: h.class, name: BUILD[h.class]?.name, reason: h.reason, tile: null, floor: m?.floor, atBuildingM: m ? [m.x, m.y, (FLOORS[m.floor]?.ffl ?? 0) + (m.z ?? 0)] : undefined, yaw: m?.yaw, connects: [], note: 'listed in facility.handPlaced; not inside any tile' });
}
for (const h of HAND) { const hr = HAND_ROUTED.filter((x) => x.from?.tag === h.tag || x.to?.tag === h.tag); if (hr.length) h.handRouted = hr.map((x) => ({ kind: x.kind, id: x.id, startM: x.pts[0], endM: x.pts[x.pts.length - 1], note: 'build this run by hand as well' })); }
// ------------------------------------------------------------ as built (the N-S mirror)
// The blueprints put model Y onto Unreal +Y, which is south in the game: placed tile by tile, the blueprint content comes out as
// the N-S mirror of the drawings about the middle of the tile rows (built y = Y2 - y, Y2 = lowest tile y0 + highest tile y1;
// one tile row: its centre line), with each tile at originBuiltM (couplings between rows meet only in that arrangement). What
// is placed by hand on world features (miners on nodes, extractors on water) stays where it is drawn, so a hand-routed run
// between the two is re-routed: the stub at the hand-placed building (its port, a lift) stays, then a square route to the
// mirrored end (along the edge for an east/west port, round the nearer slab end for a south/north one). Lengths are estimates.
const TY = tiles.length ? [Math.min(...tiles.map((t) => t.y0)), Math.max(...tiles.map((t) => t.y1))] : [0, L.building?.width ?? 0];
const Y2 = TY[0] + TY[1], LX = L.building?.length ?? Math.max(0, ...tiles.map((t) => t.x1));
const mirY = (p) => [p[0], K.round(Y2 - p[1], 3), p[2] ?? 0];
const FIXED = L.floors.flatMap((f) => (f.machines ?? []).filter((m) => m.handPlaced && !m.onSlab).map((m) => ({ ...m, floor: f.id })));
const fixedAt = (floor, p) => FIXED.find((m) => m.floor === floor && Math.hypot(p[0] - m.x, p[1] - m.y) <= Math.max(m.w ?? 0, m.l ?? 0) / 2 + 3);
const offSlab = (p) => p[0] < 0.25 || p[0] > LX - 0.25 || p[1] < TY[0] + 0.25 || p[1] > TY[1] - 0.25;
const polyLen = (pts) => pts.slice(1).reduce((a, q, i) => a + K.len(K.sub(q, pts[i])), 0);
function squarePath(pts) {   // drop repeated points and the middle point of collinear legs (a back-track included)
  const out = [];
  for (const p of pts) {
    if (out.length && K.len(K.sub(p, out[out.length - 1])) < 1e-6) continue;
    while (out.length >= 2) {
      const a = out[out.length - 2], b = out[out.length - 1];
      if (K.len(K.cross(K.sub(b, a), K.sub(p, b))) > 1e-6 * Math.max(1, K.len(K.sub(b, a)) * K.len(K.sub(p, b)))) break;
      out.pop();
    }
    out.push(p);
  }
  return out;
}
function builtRoute(x) {
  const pts = x.pts.map((p) => [p[0], p[1], p[2] ?? 0]), n = pts.length;
  const fa = fixedAt(x.floor, pts[0]), fb = fixedAt(x.floor, pts[n - 1]);
  if (fa && fb) return { how: 'both ends placed by hand on world features: as drawn', pts, fixed: [fa.tag, fb.tag] };
  if (!fa && !fb) return { how: 'both ends in the blueprints (or with them): the mirror of the drawn run', pts: pts.map(mirY), fixed: [] };
  const seq = fa ? pts : [...pts].reverse(), F = fa || fb;   // from the fixed end to the end that moves
  const P = seq[seq.length - 1], Pm = mirY(P);
  // the stub at the hand-placed building (its port, a lift up) stays; then a square route to the mirrored end
  let k = 0;
  while (k + 1 < seq.length - 1 && Math.hypot(seq[k + 1][0] - seq[k][0], seq[k + 1][1] - seq[k][1]) <= 2) k++;
  const A = seq[k], keep = seq.slice(0, k + 1);
  const [face, gap] = [['W', P[0]], ['E', LX - P[0]], ['S', P[1] - TY[0]], ['N', TY[1] - P[1]]].sort((u, v) => u[1] - v[1])[0];
  const last = seq[seq.length - 2], alongY = Math.abs(last[0] - P[0]) < 0.05;   // the drawn run's last leg
  let via, where;
  if (gap <= 1 && (face === 'S' || face === 'N')) {   // a port on the south/north edge moves to the opposite edge: round the nearer slab end, 2 m off it
    const xe = A[0] < LX / 2 ? -2 : LX + 2, out = face === 'S' ? 2 : -2;
    via = [[xe, A[1], A[2]], [xe, Pm[1] + out, A[2]], [Pm[0], Pm[1] + out, A[2]], Pm];
    where = `to the ${face === 'S' ? 'north' : 'south'} edge`;
  } else if (gap <= 1 || !alongY) {   // a port on the east/west edge moves along it: along y, then in to the port
    via = [[A[0], Pm[1], A[2]], Pm];
    where = gap <= 1 ? `along the ${face === 'E' ? 'east' : 'west'} edge` : 'across the slab';
  } else {   // an end inside the slab reached along y (as drawn): along x, then along y to it
    via = [[Pm[0], A[1], A[2]], Pm];
    where = 'across the slab';
  }
  let built = squarePath([...keep, ...via]);
  if (!fa) built = built.reverse();
  return { how: `${F.tag} stays on its world position; the ${x.kind === 'pipe' ? 'pipe' : 'belt'} end in the blueprint moves ${where} (built y = ${K.round(Y2, 3)} - drawn y)`, pts: built.map((p) => p.map((v) => K.round(v, 3))), fixed: [F.tag] };
}
const AS_BUILT = {
  mirror: { axis: 'y', lineM: K.round(Y2 / 2, 3), rule: `built y = ${K.round(Y2, 3)} - drawn y (building frame, y north) for everything in the blueprints` },
  note: `The blueprints put model Y onto Unreal +Y (south in the game), so the built ${L.meta.facility?.kind ?? 'building'} is the N-S mirror of the drawings about y = ${K.round(Y2 / 2, 3)} m: place each tile at originBuiltM (the same as originBuildingM for one tile row). Hand-placed buildings on world features stay where they are drawn; the hand-routed runs below are re-routed to the mirrored ends (estimates).`,
  ports: (L.facility?.ports ?? []).filter((q) => q.x !== undefined && q.y !== undefined).map((q) => ({ id: q.id, drawnM: [q.x, q.y, q.z ?? 0], builtM: mirY([q.x, q.y, q.z ?? 0]) })),
  handRouted: HAND_ROUTED.map((x) => {
    const b = builtRoute(x);
    return { id: x.id, kind: x.kind, floor: x.floor, drawnM: K.round(polyLen(x.pts.map((p) => [p[0], p[1], p[2] ?? 0])), 1), builtM: K.round(polyLen(b.pts), 1), how: b.how, fixed: b.fixed, points: b.pts };
  }),
};
const BLOCKING = new Set(['designer-class', 'pipe-dangling', 'pipe-over-capacity', 'pipe-head', 'port-mismatch', 'machine-belt-unfed', 'machine-pipe-unfed',
  'recipe-path-wrong', 'recipe-missing', 'pipe-tier-locked', 'pump-tier-locked', 'belt-tier-locked', 'lift-tier-locked', 'buffer-locked', 'split-missing', 'class-locked']);
const manifest = {
  generator: 'tools/planner/tile-bp.mjs', layout: path.resolve(layoutPath), project: L.meta.project, title: L.meta.title, rev: L.meta.rev,
  designer: DESIGNER, designerSizeM: S, saveVersion: VER, buildVersion: BASE.header.buildVersion,
  frames: {
    building: L.meta.conventions?.origin + '; ' + L.meta.conventions?.axes,
    blueprint: 'cm; origin at the tile centre (x = y = 0), slab top at z = 0; Unreal X = model X (east), Unreal Y = model Y (north in the model, south on the in-game compass)',
  },
  howToPlace: [
    'Copy every .sbp + .sbpcfg pair into FactoryGame/Saved/SaveGames/blueprints/<SessionName>/ and reload the save (or use a hot-load mod).',
    'Identical tiles share one blueprint (blueprints[]): tiles[].files names the file to place at each tile position, so one blueprint is placed several times.',
    nativeCosts ? 'Place floor tiles in placeOrder, then roof tiles. Use the zone world-center schedule at yaw zero.' : 'Place tiles in placeOrder: floor by floor, bottom up; on each floor the stair tower first, then row A (south) to row C (north), columns 1, 2, 3 west to east; roof (RF) last.',
    nativeCosts ? 'Game placement originBuildingM is the tile center in metres east, south and up from the zone NW corner at slab top.' : `Each blueprint origin is the tile centre at slab-top level. Put it at the building position originBuildingM (metres from the building SW corner at L1 floor level, z = floor level). Floor tiles are whole 8 m foundations and meet edge to edge on one 8 m grid; the stair tower (8 x 12 m, no slab) stands outside the west wall at y = 8..20 m, so its centre is 2 m off that grid in y.`,
    nativeCosts ? 'Positive Unreal Y points south in game; use world-center placement schedules.' : 'In game the model Y axis (north in the drawings) points south on the compass, so the building appears mirrored N-S against the drawings; the blueprints are consistent with each other. With more than one tile row, place each tile at originBuiltM (the mirrored arrangement) so the couplings between rows meet; asBuilt lists where the ports and the hand-routed runs end up.',
    'Floor tiles include their 1 m slab below z = 0: aim the hologram so the slab top sits at the floor level (the roof tiles are slab only).',
    'Then make the couplings listed per tile: belt couplings are short belts (2 m, sometimes 1 m) between the open ends at the tile edge; lift couplings extend the lower riser 0.5 m up into the floor hole of the tile above (the upper riser is already snapped to that hole); power couplings are power lines between the listed poles/machines.',
    nativeCosts ? 'Native header costs are per-stamp quantities from the construction takeoff. Verify in the game build preview.' : 'Header costs are empty: re-save a tile in the Blueprint Designer to recompute its cost where it fits.',
    'Several identical cells (site.cells > 1): build cell 1 completely, then repeat the same files for each further cell at its placements[] position (site.order lists every placement).',
    'Facilities: build every handPlaced[] entry by hand (extractors, miners, anything a blueprint cannot hold) at atBuildingM / yaw and snap it onto the listed belt and pipe ends; pipe and track couplings are short pipes / straight tracks between the listed ends; externalEnds of kind handoff/rail are where the links (belts, pipelines, rail lines) continue.',
    'Pipes: set each pump/valve to the flow in the model (pump flow follows the pipe direction); trains: set the platforms to load/unload per the model if the blueprint did not keep it.',
  ],
  tiles: results.map((r) => ({
    id: r.T.id, placeOrder: r.T.placeOrder, floor: r.T.floor, ffl: r.T.ffl, files: { sbp: path.basename(r.blueprint.w.sbp), sbpcfg: path.basename(r.blueprint.w.cfg) }, blueprintName: r.blueprint.name,
    design: r.T.design, sharedWith: r.blueprint !== r ? r.blueprint.T.id : undefined,
    offsetM: r.T.offset, offsetCm: r.T.offset.map((v) => Math.round(v * 100)),
    originBuildingM: [K.round(r.R.cx, 3), K.round(r.R.cy, 3), r.T.ffl], originBuildingCm: [Math.round(r.R.cx * 100), Math.round(r.R.cy * 100), Math.round(r.T.ffl * 100)],
    originBuiltM: [K.round(r.R.cx, 3), K.round(Y2 - r.R.cy, 3), r.T.ffl],
    placements: placementsOf(r),
    sizeM: r.T.size, designerFoundations: r.dims, zRangeM: [r.T.z0, r.T.heightM?.zTop ?? r.T.z1], tallestMachine: r.T.heightM?.tallest ? { tag: r.T.heightM.tallest, topM: r.T.heightM.tallestTopM } : undefined,
    ...(nativeCosts ? { itemCosts: Object.fromEntries(r.parsed.header.itemCosts.map(([ref, qty]) => [K.short(ref.pathName), qty])) } : {}),
    elementCounts: elementCounts(r.T),
    objects: { entities: r.objects.filter(K.isEntity).length, total: r.objects.length, byClass: Object.fromEntries(Object.entries(r.objects.filter(K.isEntity).reduce((m, o) => { const k = K.short(o.typePath); m[k] = (m[k] ?? 0) + 1; return m; }, {})).sort()) },
    couplings: tileCouplings(r),
    externalEnds: externalEnds.filter((x) => x.r === r).map((x) => x.hand
      ? { kind: 'handPlaced', tag: x.hand.tag, port: x.hand.comp, end: desc(x.e), atTileM: rel(r, x.e.pos), atBuildingM: absB(r, x.e.pos), note: `${x.hand.tag} (hand-placed${(FLOORS[r.T.floor]?.machines ?? []).find((m) => m.tag === x.hand.tag)?.onSlab || (r.T.handPlaced ?? []).find((m) => m.tag === x.hand.tag)?.onSlab ? ', on this slab' : ''}) connects here with ${x.hand.comp}: place it, then snap ${desc(x.e)} onto it` }
      : x.e.handRouted
      ? { [x.e.kind]: x.e.kind === 'pipe' ? x.e.pipe : x.e.belt, kind: 'handRouted', end: x.e.end ?? x.e.role, tier: x.e.tier, atTileM: rel(r, x.e.pos), atBuildingM: absB(r, x.e.pos), handRouted: x.e.handRouted.id, note: `hand-built ${x.e.kind} run${x.e.handRouted.id.includes(',') ? 's' : ''} ${x.e.handRouted.id} continue${x.e.handRouted.id.includes(',') ? '' : 's'} from here (to ${x.e.handRouted.tags.join(', ') || 'the hand-placed buildings'})` }
      : x.e.kind === 'pipe'
      ? { pipe: x.e.pipe, kind: x.e.pkind, end: x.e.end, tier: x.e.tier, atTileM: rel(r, x.e.pos), atBuildingM: absB(r, x.e.pos), note: 'pipe handoff: the link pipeline continues from here (outside the facility)' }
      : x.e.kind === 'rail'
        ? { rail: x.e.rail ?? x.e.station?.m.tag, kind: 'rail', end: x.e.comp, atTileM: rel(r, x.e.pos), atBuildingM: absB(r, x.e.pos), note: x.e.station ? 'open end of the station/platform track: continue the line by hand' : 'open track end: continue the line by hand' }
        : { belt: x.e.belt, kind: x.e.bkind, role: x.e.role, atTileM: rel(r, x.e.pos), note: x.e.bkind === 'intake' ? 'feed from outside through the south wall opening' : x.e.bkind === 'handoff' ? 'belt handoff: the link continues from here' : 'product leaves through the south wall opening' }),
    handPlaced: r.R.handPlaced.map((hp) => hp.m.tag),
    facility: r.R.fac.machines + r.R.fac.pipes + r.R.fac.fluidNodes + r.R.fac.railPieces ? { buildings: r.R.fac.machines, pipes: r.R.fac.pipes, pipeM: K.round(r.R.fac.pipeLenM, 2), fluidNodes: r.R.fac.fluidNodes, railPieces: r.R.fac.railPieces, railM: K.round(r.R.fac.railLenM, 2), stations: r.R.stations.map((S0) => S0.m.tag), railNetworks: r.R.subsystems.length } : undefined,
  })),
  blueprints: BLUEPRINTS.map(({ r, uses }) => ({ name: r.name, sbp: path.basename(r.w.sbp), sbpcfg: path.basename(r.w.cfg), design: r.T.design, sizeM: r.T.size,
    tiles: uses.map((x) => x.T.id), placements: uses.length * SITE.offsetsM.length })),
  handPlaced: HAND,
  ...(handWired.length ? { handWired } : {}),
  ...(HAND_ROUTED.length ? { handRouted: HAND_ROUTED.map((x) => ({ kind: x.kind, id: x.id, floor: x.floor, startM: x.pts[0], endM: x.pts[x.pts.length - 1], from: x.from, to: x.to, note: 'terrain run to/from a hand-placed building: build it by hand (not in any blueprint)' })) } : {}),
  facility: L.facility ? { kind: L.meta.facility?.kind, id: L.meta.facility?.id, world: L.meta.facility?.world, ports: L.facility.ports, power: L.facility.power, storage: L.facility.storage } : undefined,
  asBuilt: AS_BUILT,
  assembled,
  site: { cells: SITE.cells, pitchM: SITE.pitchM, arrangement: SITE.arrangement, offsetsM: SITE.offsetsM,
    note: 'Every cell is the whole model. The tile files are shared: place each tile once per cell at placements[].originM (site frame = cell 1 frame; offsetM = cell offset + tile offset). Couplings repeat inside each cell; there are none between cells. The assembled blueprint is one cell.',
    placementCount: results.length * SITE.offsetsM.length,
    order: SITE.offsetsM.flatMap((o, k) => results.map((r) => { const p = placementsOf(r)[k]; return { cell: p.cell, tile: r.T.id, placeOrder: r.T.placeOrder, sbp: path.basename(r.blueprint.w.sbp), originM: p.originM, originCm: p.originCm, offsetM: p.offsetM }; })) },
};
fs.writeFileSync(path.join(outDir, 'manifest.json'), JSON.stringify(manifest, null, 1));
files.push('manifest.json');

// ------------------------------------------------------------ summary + verify
const tileVer = Object.entries(verifies).filter(([k]) => k !== 'ASSEMBLED');
const allErrors = Object.entries(verifies).flatMap(([k, v]) => v.errors.map((e) => `${k}: ${e}`));
const verify = {
  ok: allErrors.length === 0,
  tiles: tileVer.length, tilesOk: tileVer.filter(([, v]) => v.ok).length,
  assembledOk: verifies.ASSEMBLED ? verifies.ASSEMBLED.ok : null,
  errors: allErrors.slice(0, 50), errorCount: allErrors.length,
  perTile: Object.fromEntries(Object.entries(verifies).map(([k, v]) => [k, {
    ok: v.ok, objects: v.objects.reparsed, reparseMatches: v.objects.written === v.objects.reparsed, duplicateNames: v.duplicateNames,
    classCountsOk: v.classCounts?.ok ?? null, beltLengthM: v.beltLengthM,
    worstOvershootM: v.bounds.worstOvershootM.m, worstOvershootObject: v.bounds.worstOvershootM.object, designerCubeOvershootM: v.designerCube?.worstOvershootM.m ?? null,
    links: v.references.conveyorLinks / 2, wires: v.references.wires, snaps: v.references.snaps, referenceErrors: v.references.errors,
    connectorPairs: v.connectorGeometry.pairsChecked, flowDirectionBad: v.flowDirection.bad, worstConnectorGapM: v.connectorGeometry.worstGapM, misoriented: v.connectorGeometry.misoriented,
    recipesMissing: v.recipeReferences.missing, designerDimension: v.designerDimension, structTagErrors: v.structTagSizes.bad,
    openEnds: v.openEnds, unusedAttachmentPorts: v.unusedAttachmentPorts, bridged: v.bridged,
  }])),
};
if (optionalLeftOut.walls) warnings.push(`${optionalLeftOut.walls} shell walls left out: their classes are not unlocked in the basis (${BASIS?.basis ?? 'tier'})`);
if (optionalLeftOut.frame) warnings.push(`${optionalLeftOut.frame} frame and rack beams left out: Structural Beam Pack is not unlocked (AWESOME shop, 4 coupons)`);
if (optionalLeftOut.lights) warnings.push(`${optionalLeftOut.lights} ceiling lights left out: Indoor Lighting is not unlocked (AWESOME shop, 3 coupons)`);
{ const nl = tiles.reduce((n, t) => n + (t.lights?.length ?? 0), 0); if (nl) warnings.push(`${nl} ceiling lights are not wired in the blueprints: connect each tile's lights with power lines to a pole by hand (2 MW each)`); }
if (optionalLeftOut.doorways) warnings.push(`${optionalLeftOut.doorways} doors left as open doorways: no gate wall is unlocked (Gates, AWESOME shop)`);
if (wallFamily() === WALL_FAMILY.ficsit && (L.floors ?? []).some((f) => (f.walls ?? []).length)) warnings.push('shell walls are FICSIT walls: concrete walls are not unlocked (Concrete Wall Material, AWESOME shop)');
if (optionalLeftOut.columns) warnings.push(`${optionalLeftOut.columns} columns left out: Big Pillar Support is not unlocked (foundations need no support)`);
if (optionalLeftOut.stairs) warnings.push(`stair tower left out (${optionalLeftOut.stairs} flights): catwalks or railings are not unlocked; build access by hand`);
const summary = {
  layout: path.resolve(layoutPath), outDir: path.resolve(outDir), designer: DESIGNER, tiles: tiles.length, blueprints: BLUEPRINTS.length, saveVersion: VER,
  files, templates: usedTemplates,
  totals: { objects: results.reduce((s, r) => s + r.objects.length, 0), beltRuns: results.reduce((s, r) => s + r.R.made.beltRuns, 0), liftsFromBeltVerticals: results.reduce((s, r) => s + r.R.made.derivedLifts, 0), railings: results.reduce((s, r) => s + r.R.made.railings, 0), connections: results.reduce((s, r) => s + r.R.pairs.length, 0) },
  couplings: { total: COUPLINGS.length, extraNotInLayout: extraCouplings.map((c) => c.id), matched: couplings.filter((c) => (c.matched || c.handRouted) && !c.notInLayout).length,
    handRouted: couplings.filter((c) => c.handRouted).map((c) => c.id), byKind: COUPLINGS.reduce((m, c) => { m[c.kind] = (m[c.kind] ?? 0) + 1; return m; }, {}) },
  blocking: { codes: [...BLOCKING], count: problems.filter((p) => BLOCKING.has(p.code)).length, problems: problems.filter((p) => BLOCKING.has(p.code)).slice(0, 40) },
  asBuilt: { mirror: AS_BUILT.mirror, handRouted: AS_BUILT.handRouted.map(({ id, kind, drawnM, builtM, how }) => ({ id, kind, drawnM, builtM, how })) },
  basis: BASIS ? { source: BASIS.source, basis: BASIS.basis, belts: BASIS.belts, lifts: BASIS.lifts, pipes: BASIS.pipes, pumps: BASIS.pumps, storage: BASIS.storage,
    buildings: BASIS_B ? BASIS_B.size : null, slab: SLAB_CLS, signs: BASIS_B ? BASIS_B.has(SIGN_CLS) : null,
    classesChecked: BASIS_B ? 'every building class written is in the basis (class-locked otherwise)' : 'no building list in the basis: classes not checked' } : { slab: SLAB_CLS },
  // per blueprint file: entity classes, and the recipe and clock of every production machine as written
  blueprintClasses: Object.fromEntries(BLUEPRINTS.map(({ r }) => [path.basename(r.w.sbp), Object.fromEntries(Object.entries(r.objects.filter(K.isEntity).reduce((m, o) => { const k = K.short(o.typePath); m[k] = (m[k] ?? 0) + 1; return m; }, {})).sort())])),
  machinesWritten: BLUEPRINTS.flatMap(({ r }) => r.objects.filter((o) => K.isEntity(o) && o.properties?.mCurrentRecipe).map((o) => ({ blueprint: path.basename(r.w.sbp), class: K.short(o.typePath), recipe: o.properties.mCurrentRecipe.value?.pathName, clock: o.properties.mCurrentPotential?.value ?? 1 }))),
  facility: results.some((r) => r.R.fac.machines + r.R.fac.pipes + r.R.fac.railPieces + r.R.handPlaced.length) ? {
    buildings: results.reduce((s0, r) => s0 + r.R.fac.machines, 0), handPlaced: HAND.length,
    pipes: results.reduce((s0, r) => s0 + r.R.fac.pipes, 0), pipeM: K.round(results.reduce((s0, r) => s0 + r.R.fac.pipeLenM, 0), 2),
    fluidNodes: results.reduce((s0, r) => s0 + r.R.fac.fluidNodes, 0), railPieces: results.reduce((s0, r) => s0 + r.R.fac.railPieces, 0), railM: K.round(results.reduce((s0, r) => s0 + r.R.fac.railLenM, 0), 2),
    stations: results.flatMap((r) => r.R.stations.map((S0) => `${S0.m.tag} (${K.short(S0.m.class)})`)),
    beltJoinsMerged: results.reduce((s0, r) => s0 + (r.T.mergedJoins ?? 0), 0),
    pipeJoinsMerged: results.reduce((s0, r) => s0 + (r.T.mergedPipeJoins ?? 0), 0),
    handRouted: HAND_ROUTED.map((x) => `${x.kind} ${x.id}`),
    handWired: handWired.map((w) => `${w.from} -> ${w.to}`),
    uncalibrated: [...new Set(results.flatMap((r) => (r.T.machines ?? []).map((m) => m.class)).filter((c) => BUILD[c] && BUILD[c].calibrated === false))].map((c) => `${c}: ${BUILD[c].source ?? 'estimated'}`),
  } : undefined,
  layoutProblems: Object.values(problems.reduce((m, p) => { const k = p.code + '|' + p.msg.replace(/\(.*?\)/g, '()').replace(/[\d.]+/g, '#'); (m[k] ??= { code: p.code, count: 0, example: p.msg, where: [] }).count++; if (m[k].where.length < 8 && !m[k].where.includes(p.where)) m[k].where.push(p.where); return m; }, {})),
  warnings: [...warnings, ...fac.warnings.slice(0, 20)],
  colours: { palette: PALETTE, painted, note: 'custom colours (linear RGB) on walls, frame beams and racks; machines and pipes keep theirs' },
  calibration: CAL,
  offlineOnly: 'Verified offline: file round trip, counts, bounds, references, connection symmetry and geometry, recipes, header dims, struct sizes. Not verified: that the game accepts and builds these files, collisions, item flow, costs.',
  verify,
};
fs.writeFileSync(path.join(outDir, 'tile-bp-summary.json'), JSON.stringify(summary, null, 1));
for (const e of allErrors.slice(0, 40)) console.error('VERIFY ERROR', e);
console.log(`wrote ${files.length} files to ${path.resolve(outDir)} (${tiles.length} tiles in ${BLUEPRINTS.length} blueprints${assembled ? ' + assembled' : ''}); layout problems: ${summary.layoutProblems.length} kinds; verify ${verify.ok ? 'OK' : 'FAILED'}`);
console.log(JSON.stringify(verify));
if (!verify.ok) process.exit(1);
